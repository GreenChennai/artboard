//go:build windows

package main

import (
	"context"
	"flag"
	"fmt"
	"io"
	"net"
	"net/http"
	"os"
	"path/filepath"
	"runtime"
	"strings"
	"time"
	"unsafe"
)

func detectRepoRoot() string {
	if exe, err := os.Executable(); err == nil {
		dir := filepath.Dir(exe)
		cand := filepath.Clean(filepath.Join(dir, "..", ".."))
		if _, serr := os.Stat(filepath.Join(cand, "tools", "studio", "studio_server.py")); serr == nil {
			return cand
		}
	}
	if cwd, err := os.Getwd(); err == nil {
		if _, serr := os.Stat(filepath.Join(cwd, "tools", "studio", "studio_server.py")); serr == nil {
			return cwd
		}
	}
	return `D:\Github\artboard`
}

func activateExistingTray(trayPort int) error {
	client := newLoopbackHTTPClient(600 * time.Millisecond)
	url := fmt.Sprintf("http://127.0.0.1:%d/activate", trayPort)
	deadline := time.Now().Add(5 * time.Second)
	var lastErr error
	for {
		resp, err := client.Post(url, "application/json", nil)
		if err == nil {
			_, _ = io.Copy(io.Discard, resp.Body)
			_ = resp.Body.Close()
			if resp.StatusCode == http.StatusOK {
				return nil
			}
			lastErr = fmt.Errorf("activate HTTP %d", resp.StatusCode)
		} else {
			lastErr = err
		}
		if time.Now().After(deadline) {
			return lastErr
		}
		time.Sleep(120 * time.Millisecond)
	}
}

func main() {
	runtime.LockOSThread()

	studioPortFlag := flag.Int("studio-port", 8890, "desired Studio HTTP port (negotiates a free port if occupied)")
	trayPortFlag := flag.Int("tray-port", 8891, "tray control HTTP port")
	workspaceFlag := flag.String("workspace", "", "isolated Studio workspace root (default: configured workspace)")
	repoRootFlag := flag.String("repo-root", "", "artboard repo root containing tools/studio/studio_server.py")
	shutdownGraceFlag := flag.Int("shutdown-grace-ms", 4000, "graceful shutdown wait before force-killing owned Studio child tree")
	startTimeoutFlag := flag.Int("start-timeout-ms", 20000, "Studio child health handshake startup timeout")
	expectedBuildFlag := flag.String("expected-build-id", "", "override expected Studio build_id for handshake matching")
	noReviewFlag := flag.Bool("studio-no-review-station", false, "pass --no-review-station to spawned Studio child")
	flag.Parse()

	if *trayPortFlag <= 0 || *trayPortFlag > 65535 || *studioPortFlag <= 0 || *studioPortFlag > 65535 {
		fmt.Fprintln(os.Stderr, "invalid --tray-port/--studio-port")
		os.Exit(2)
	}

	repoRoot := strings.TrimSpace(*repoRootFlag)
	if repoRoot == "" {
		repoRoot = detectRepoRoot()
	}
	workspace := strings.TrimSpace(*workspaceFlag)
	if workspace == "" {
		workspace = resolveWorkspaceRoot(repoRoot)
	}
	if abs, err := filepath.Abs(workspace); err == nil {
		workspace = filepath.Clean(abs)
	}
	if fi, err := os.Stat(workspace); err != nil || !fi.IsDir() {
		if merr := os.MkdirAll(workspace, 0o755); merr != nil {
			fmt.Fprintf(os.Stderr, "workspace unavailable: %v\n", merr)
			os.Exit(2)
		}
	}

	buildID := strings.TrimSpace(*expectedBuildFlag)
	if buildID == "" {
		buildID = computeBuildID(repoRoot)
	}
	expected := defaultExpectedIdentity(workspace, buildID)

	mutexName := fmt.Sprintf(`Local\ArtboardStudioTray_v231_%d`, *trayPortFlag)
	mutexHandle, duplicate, merr := acquireSingleInstanceMutex(mutexName)
	if merr != nil {
		fmt.Fprintf(os.Stderr, "single-instance mutex failed: %v\n", merr)
		os.Exit(2)
	}
	if duplicate {
		closeHandle(mutexHandle)
		if err := activateExistingTray(*trayPortFlag); err != nil {
			fmt.Fprintf(os.Stderr, "tray already running on port %d; activation failed: %v\n", *trayPortFlag, err)
			os.Exit(3)
		}
		fmt.Fprintf(os.Stderr, "tray already running on port %d; activated existing instance\n", *trayPortFlag)
		os.Exit(0)
	}

	app.repoRoot = repoRoot
	app.workspaceRoot = workspace
	app.trayPort = *trayPortFlag
	app.requestedStudioPort = *studioPortFlag
	app.buildID = buildID
	app.expected = expected
	app.validator = &IdentityValidator{WorkspaceRoot: workspace}
	app.mutexHandle = mutexHandle

	shutdownToken := os.Getenv("ARTBOARD_TRAY_SHUTDOWN_TOKEN")
	os.Unsetenv("ARTBOARD_TRAY_SHUTDOWN_TOKEN")
	dragToken := ownerToken()
	extraArgs := []string{"--tray-port", fmt.Sprint(*trayPortFlag), "--archive", "", "--review-port", "0"}
	if *noReviewFlag {
		extraArgs = append(extraArgs, "--no-review-station")
	}
	app.studio = NewStudioManager(StudioManagerConfig{
		RequestedPort: *studioPortFlag,
		TrayPort:      *trayPortFlag,
		WorkspaceRoot: workspace,
		RepoRoot:      repoRoot,
		Expected:      expected,
		StartTimeout:  time.Duration(*startTimeoutFlag) * time.Millisecond,
		ShutdownGrace: time.Duration(*shutdownGraceFlag) * time.Millisecond,
		Launcher:      &execStudioLauncher{RepoRoot: repoRoot, ExtraArgs: extraArgs, DragToken: dragToken},
	})

	initDpiAwareness()
	if err := initGdiplus(); err != nil {
		app.addError("ui", "GDIPLUS_INIT_FAILED", err.Error())
	}

	hInst, _, _ := procGetModuleHandleW.Call(0)
	trayHwnd := createTrayWindow(hInst)
	if trayHwnd == 0 {
		app.addError("ui", "TRAY_WINDOW_CREATE_FAILED", "CreateWindowExW returned 0")
		cleanupProcessResources()
		os.Exit(4)
	}
	app.mu.Lock()
	app.trayHwnd = trayHwnd
	app.mu.Unlock()
	createMiniWindow(hInst)
	addTrayIcon(trayHwnd)

	ln, lerr := net.Listen("tcp", fmt.Sprintf("127.0.0.1:%d", *trayPortFlag))
	if lerr != nil {
		fmt.Fprintf(os.Stderr, "cannot listen on tray port %d: %v\n", *trayPortFlag, lerr)
		app.addError("http", "LISTEN_FAILED", lerr.Error())
		cleanupProcessResources()
		os.Exit(5)
	}
	deps := ControlDeps{
		ShutdownToken: shutdownToken, DragToken: dragToken,
		App:           app,
		PID:           os.Getpid(),
		ShowWindow:    showMiniWindow,
		RefreshUI:     refreshMiniWindow,
		CopyClipboard: copyFileToClipboard,
		Activate: func() int {
			n := app.bumpActivation()
			bringMiniToFront()
			return n
		},
		Shutdown: app.Shutdown,
		RequestQuit: func() {
			app.mu.Lock()
			hwnd := app.trayHwnd
			app.mu.Unlock()
			if hwnd != 0 {
				procPostMessageW.Call(hwnd, WM_CLOSE, 0, 0)
			}
		},
	}
	srv := &http.Server{
		Handler:           newControlMux(deps),
		ReadHeaderTimeout: 5 * time.Second,
	}
	app.mu.Lock()
	app.server = srv
	app.listener = ln
	app.mu.Unlock()
	go func() {
		if err := srv.Serve(ln); err != nil && err != http.ErrServerClosed {
			app.addError("http", "SERVE_ERROR", err.Error())
		}
	}()

	go func() {
		snap := app.studio.EnsureStudio(context.Background())
		if snap.Mode == "failed" {
			app.addError("studio", snap.ErrorCode, snap.Error)
		}
	}()

	msg := new(MSG)
	for {
		ret, _, _ := procGetMessageW.Call(uintptr(unsafe.Pointer(msg)), 0, 0, 0)
		if int32(ret) <= 0 {
			break
		}
		procTranslateMessage.Call(uintptr(unsafe.Pointer(msg)))
		procDispatchMessageW.Call(uintptr(unsafe.Pointer(msg)))
		runtime.KeepAlive(msg)
	}

	app.Shutdown()
	cleanupProcessResources()
}

func cleanupProcessResources() {
	app.mu.Lock()
	srv := app.server
	ln := app.listener
	mini := app.miniHwnd
	tray := app.trayHwnd
	mutex := app.mutexHandle
	app.mu.Unlock()
	if srv != nil {
		_ = srv.Close()
	}
	if ln != nil {
		_ = ln.Close()
	}
	if tray != 0 {
		removeTrayIcon(tray)
	}
	if mini != 0 {
		procDestroyWindow.Call(mini)
	}
	disposeThumbnail()
	deleteUIFonts()
	shutdownGdiplus()
	closeHandle(mutex)
}
