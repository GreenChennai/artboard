//go:build windows

package main

import (
	"encoding/json"
	"fmt"
	"net/http"
	"os"
	"os/exec"
	"path/filepath"
	"strings"
	"sync"
	"syscall"
	"time"
	"unsafe"
)

const (
	studioPort = 8890
	trayPort   = 8891

	cmdOpenStudio = 1001
	cmdOpenMini   = 1002
	cmdCopyLatest = 1003
	cmdHubStatus  = 1004
	cmdRestartSrv = 1005
	cmdQuit       = 1006

	btnCopyFile   = 2001
	btnRevealFile = 2002
	btnOpenStudio = 2003
	btnHideMini   = 2004

	miniWindowW = 460
	miniWindowH = 200
	miniCardX   = 12
	miniCardY   = 10
	miniCardW   = 420
	miniCardH   = 78
)

type AppState struct {
	mu           sync.Mutex
	repoRoot     string
	studioCmd    *exec.Cmd
	trayHwnd     uintptr
	miniHwnd     uintptr
	dragCardHwnd uintptr
	currentFile  string
	currentName  string
}

var app = &AppState{}

func studioURL(path string) string {
	return "http" + "://" + fmt.Sprintf("127.0.0.1:%d%s", studioPort, path)
}

func detectRepoRoot() string {
	exe, err := os.Executable()
	if err == nil {
		dir := filepath.Dir(exe)
		// tools/studio-tray -> repo root is 2 levels up
		cand := filepath.Clean(filepath.Join(dir, "..", ".."))
		if _, err := os.Stat(filepath.Join(cand, "tools", "studio", "studio_server.py")); err == nil {
			return cand
		}
	}
	if cwd, err := os.Getwd(); err == nil {
		if _, err := os.Stat(filepath.Join(cwd, "tools", "studio", "studio_server.py")); err == nil {
			return cwd
		}
	}
	return `D:\Github\artboard`
}

func isStudioOnline() bool {
	client := &http.Client{Timeout: 600 * time.Millisecond}
	resp, err := client.Get(studioURL("/api/health"))
	if err != nil {
		return false
	}
	defer resp.Body.Close()
	return resp.StatusCode == 200
}

func expandTilde(p string) string {
	if p == "~" || strings.HasPrefix(p, `~\`) || strings.HasPrefix(p, "~/") {
		home, err := os.UserHomeDir()
		if err == nil {
			if len(p) == 1 {
				return home
			}
			return filepath.Join(home, p[2:])
		}
	}
	return p
}

// readStudioDirFromConfig reads studio_dir from a config.json and returns it
// only when the configured directory actually exists.
func readStudioDirFromConfig(cfgPath string) (string, bool) {
	data, err := os.ReadFile(cfgPath)
	if err != nil {
		return "", false
	}
	var cfg struct {
		StudioDir string `json:"studio_dir"`
	}
	if json.Unmarshal(data, &cfg) != nil {
		return "", false
	}
	dir := strings.TrimSpace(cfg.StudioDir)
	if dir == "" {
		return "", false
	}
	dir = expandTilde(dir)
	if !filepath.IsAbs(dir) {
		dir = filepath.Join(filepath.Dir(cfgPath), dir)
	}
	if fi, err := os.Stat(dir); err == nil && fi.IsDir() {
		return dir, true
	}
	return "", false
}

// resolveStudioWorkspaceRoot picks the Studio workspace root instead of the
// git source repo: (a) studio_dir from config.json, (b) default user workspace
// folder, (c) repo root.
func resolveStudioWorkspaceRoot() string {
	var cfgPaths []string
	seen := map[string]bool{}
	addCfg := func(p string) {
		if p == "" {
			return
		}
		key := strings.ToLower(filepath.Clean(p))
		if seen[key] {
			return
		}
		seen[key] = true
		cfgPaths = append(cfgPaths, p)
	}
	if app.repoRoot != "" {
		addCfg(filepath.Join(app.repoRoot, "config.json"))
	}
	addCfg(`D:\Github\artboard\config.json`)
	if home, err := os.UserHomeDir(); err == nil {
		addCfg(filepath.Join(home, ".artboard", "config.json"))
	} else if up := os.Getenv("USERPROFILE"); up != "" {
		addCfg(filepath.Join(up, ".artboard", "config.json"))
	}
	for _, cp := range cfgPaths {
		if dir, ok := readStudioDirFromConfig(cp); ok {
			return dir
		}
	}

	workspaceCandidates := []string{`C:\Users\Administrator\artboard-studio`}
	if home, err := os.UserHomeDir(); err == nil {
		workspaceCandidates = append(workspaceCandidates, filepath.Join(home, "artboard-studio"))
	}
	for _, cand := range workspaceCandidates {
		if fi, err := os.Stat(cand); err == nil && fi.IsDir() {
			return cand
		}
	}
	return app.repoRoot
}

func ensureStudioRunning() {
	if isStudioOnline() {
		return
	}
	app.mu.Lock()
	defer app.mu.Unlock()

	script := filepath.Join(app.repoRoot, "tools", "studio", "studio_server.py")
	if _, err := os.Stat(script); err != nil {
		return
	}
	root := resolveStudioWorkspaceRoot()
	cmd := exec.Command("python", script, "--port", fmt.Sprintf("%d", studioPort), "--no-open", "--root", root)
	cmd.Dir = app.repoRoot
	cmd.SysProcAttr = &syscall.SysProcAttr{CreationFlags: 0x08000000} // CREATE_NO_WINDOW
	if err := cmd.Start(); err == nil {
		app.studioCmd = cmd
		for i := 0; i < 15; i++ {
			time.Sleep(200 * time.Millisecond)
			if isStudioOnline() {
				break
			}
		}
	}
}

func stopManagedStudio() {
	app.mu.Lock()
	defer app.mu.Unlock()
	if app.studioCmd != nil && app.studioCmd.Process != nil {
		_ = app.studioCmd.Process.Kill()
		app.studioCmd = nil
	}
}

func fetchLatestFinal() (string, string) {
	client := &http.Client{Timeout: 1200 * time.Millisecond}
	resp, err := client.Get(studioURL("/api/projects"))
	if err != nil {
		return "", ""
	}
	defer resp.Body.Close()
	var payload struct {
		Projects []struct {
			Name  string `json:"name"`
			Cover *struct {
				Name    string `json:"name"`
				AbsPath string `json:"abs_path"`
			} `json:"cover"`
		} `json:"projects"`
	}
	if err := json.NewDecoder(resp.Body).Decode(&payload); err != nil {
		return "", ""
	}
	for _, p := range payload.Projects {
		if p.Cover != nil && p.Cover.AbsPath != "" {
			return p.Cover.AbsPath, fmt.Sprintf("%s / %s", p.Name, p.Cover.Name)
		}
	}
	return "", ""
}

func startControlHTTPServer() {
	mux := http.NewServeMux()
	mux.HandleFunc("/health", func(w http.ResponseWriter, r *http.Request) {
		w.Header().Set("Content-Type", "application/json")
		_ = json.NewEncoder(w).Encode(map[string]any{
			"ok":            true,
			"service":       "artboard-studio-tray",
			"version":       "2.3.0",
			"runtime":       "go-win32-native",
			"studio_online": isStudioOnline(),
		})
	})

	mux.HandleFunc("/show-drag", func(w http.ResponseWriter, r *http.Request) {
		if r.Method != http.MethodPost {
			w.WriteHeader(http.StatusMethodNotAllowed)
			return
		}
		var body struct {
			Path string `json:"path"`
			Name string `json:"name"`
		}
		_ = json.NewDecoder(r.Body).Decode(&body)
		if body.Path != "" {
			app.mu.Lock()
			app.currentFile = body.Path
			app.currentName = body.Name
			app.mu.Unlock()
			_ = copyFileToClipboard(body.Path)
			showMiniWindow(body.Name, body.Path)
		}
		w.Header().Set("Content-Type", "application/json")
		_ = json.NewEncoder(w).Encode(map[string]any{"ok": true, "copied_cf_hdrop": true})
	})

	srv := &http.Server{
		Addr:    fmt.Sprintf("127.0.0.1:%d", trayPort),
		Handler: mux,
	}
	_ = srv.ListenAndServe()
}

func showMiniWindow(name, path string) {
	if app.miniHwnd == 0 {
		return
	}
	if name == "" {
		p, n := fetchLatestFinal()
		if p != "" {
			name, path = n, p
		}
	}
	if path != "" {
		app.mu.Lock()
		app.currentFile = path
		app.currentName = name
		app.mu.Unlock()
	}
	if app.dragCardHwnd != 0 {
		procInvalidateRect.Call(app.dragCardHwnd, 0, 1)
	}
	procShowWindow.Call(app.miniHwnd, SW_SHOW)
	procSetForegroundWindow.Call(app.miniHwnd)
	procUpdateWindow.Call(app.miniHwnd)
}

func showHubSummary() {
	ensureStudioRunning()
	client := &http.Client{Timeout: 1500 * time.Millisecond}
	resp, err := client.Get(studioURL("/api/hub/status"))
	if err != nil {
		showMessageBox("Artboard Studio 连通状态", "Studio 后端未响应，请尝试重启 Studio 服务。")
		return
	}
	defer resp.Body.Close()
	var data map[string]any
	_ = json.NewDecoder(resp.Body).Decode(&data)
	b, _ := json.MarshalIndent(data, "", "  ")
	msg := "Artboard 全链路连通状态：\n\n" + string(b)
	if len(msg) > 900 {
		msg = msg[:900] + "\n..."
	}
	showMessageBox("Artboard Studio Hub", msg)
}

func trayWndProc(hwnd uintptr, msg uint32, wParam, lParam uintptr) uintptr {
	switch msg {
	case WM_TRAYICON:
		switch lParam {
		case WM_LBUTTONDBLCLK:
			go func() {
				ensureStudioRunning()
				openURLOrPath(studioURL("/"))
			}()
		case WM_RBUTTONUP:
			menu, _, _ := procCreatePopupMenu.Call()
			procAppendMenuW.Call(menu, MF_STRING, cmdOpenStudio, uintptr(unsafe.Pointer(utf16Ptr("打开 Artboard Studio（主工作台）"))))
			procAppendMenuW.Call(menu, MF_STRING, cmdOpenMini, uintptr(unsafe.Pointer(utf16Ptr("唤起迷你速览与快捷复制窗"))))
			procAppendMenuW.Call(menu, MF_STRING, cmdCopyLatest, uintptr(unsafe.Pointer(utf16Ptr("一键复制最新成品（发微信/企微/QQ）"))))
			procAppendMenuW.Call(menu, MF_SEPARATOR, 0, 0)
			procAppendMenuW.Call(menu, MF_STRING, cmdHubStatus, uintptr(unsafe.Pointer(utf16Ptr("检查全链路连通状态（MCP / 浏览器）"))))
			procAppendMenuW.Call(menu, MF_STRING, cmdRestartSrv, uintptr(unsafe.Pointer(utf16Ptr("重启 Studio 服务"))))
			procAppendMenuW.Call(menu, MF_SEPARATOR, 0, 0)
			procAppendMenuW.Call(menu, MF_STRING, cmdQuit, uintptr(unsafe.Pointer(utf16Ptr("退出 Artboard Tray"))))

			var pt POINT
			procGetCursorPos.Call(uintptr(unsafe.Pointer(&pt)))
			procSetForegroundWindow.Call(hwnd)
			cmd, _, _ := procTrackPopupMenu.Call(menu, TPM_LEFTALIGN|TPM_BOTTOMALIGN|TPM_RETURNCMD, uintptr(pt.X), uintptr(pt.Y), 0, hwnd, 0)
			procDestroyMenu.Call(menu)

			switch cmd {
			case cmdOpenStudio:
				go func() {
					ensureStudioRunning()
					openURLOrPath(studioURL("/"))
				}()
			case cmdOpenMini:
				showMiniWindow(app.currentName, app.currentFile)
			case cmdCopyLatest:
				go func() {
					ensureStudioRunning()
					p, n := fetchLatestFinal()
					if p != "" {
						_ = copyFileToClipboard(p)
						showMessageBox("Artboard 快捷导出", "已复制真实文件对象：\n"+n+"\n\n直接 Ctrl+V 即可发到微信 / 企业微信 / QQ / 文件夹。")
					}
				}()
			case cmdHubStatus:
				go showHubSummary()
			case cmdRestartSrv:
				go func() {
					stopManagedStudio()
					ensureStudioRunning()
				}()
			case cmdQuit:
				procDestroyWindow.Call(hwnd)
			}
		}
		return 0

	case WM_DESTROY:
		procPostQuitMessage.Call(0)
		return 0
	}
	ret, _, _ := procDefWindowProcW.Call(hwnd, uintptr(msg), wParam, lParam)
	return ret
}

func miniWndProc(hwnd uintptr, msg uint32, wParam, lParam uintptr) uintptr {
	switch msg {
	case WM_CLOSE:
		procShowWindow.Call(hwnd, SW_HIDE)
		return 0
	case WM_COMMAND:
		id := wParam & 0xFFFF
		switch id {
		case btnCopyFile:
			app.mu.Lock()
			f := app.currentFile
			app.mu.Unlock()
			if f == "" {
				f, _ = fetchLatestFinal()
			}
			if f != "" {
				_ = copyFileToClipboard(f)
			}
		case btnRevealFile:
			app.mu.Lock()
			f := app.currentFile
			app.mu.Unlock()
			if f != "" {
				_ = exec.Command("explorer.exe", "/select,"+strings.ReplaceAll(f, "/", `\`)).Start()
			}
		case btnOpenStudio:
			go func() {
				ensureStudioRunning()
				openURLOrPath(studioURL("/"))
			}()
			procShowWindow.Call(hwnd, SW_HIDE)
		case btnHideMini:
			procShowWindow.Call(hwnd, SW_HIDE)
		}
		return 0
	}
	ret, _, _ := procDefWindowProcW.Call(hwnd, uintptr(msg), wParam, lParam)
	return ret
}

func createMiniWindow(hInst uintptr) {
	className := utf16Ptr("ArtboardMiniQuickWin")
	icon, _, _ := procLoadIconW.Call(0, IDI_APPLICATION)
	cursor, _, _ := procLoadCursorW.Call(0, IDC_ARROW)
	wc := WNDCLASSEXW{
		Size:       uint32(unsafe.Sizeof(WNDCLASSEXW{})),
		WndProc:    syscall.NewCallback(miniWndProc),
		Instance:   hInst,
		Icon:       icon,
		Cursor:     cursor,
		Background: COLOR_WINDOW + 1,
		ClassName:  className,
	}
	procRegisterClassExW.Call(uintptr(unsafe.Pointer(&wc)))

	dragClass := utf16Ptr("ArtboardMiniDragCard")
	handCursor, _, _ := procLoadCursorW.Call(0, uintptr(IDC_HAND))
	if handCursor == 0 {
		handCursor = cursor
	}
	wcDrag := WNDCLASSEXW{
		Size:      uint32(unsafe.Sizeof(WNDCLASSEXW{})),
		WndProc:   syscall.NewCallback(dragCardWndProc),
		Instance:  hInst,
		Cursor:    handCursor,
		ClassName: dragClass,
	}
	procRegisterClassExW.Call(uintptr(unsafe.Pointer(&wcDrag)))

	sw, _, _ := procGetSystemMetrics.Call(SM_CXSCREEN)
	sh, _, _ := procGetSystemMetrics.Call(SM_CYSCREEN)
	w, h := uintptr(miniWindowW), uintptr(miniWindowH)
	x, y := sw-w-24, sh-h-72

	hwnd, _, _ := procCreateWindowExW.Call(
		WS_EX_TOPMOST|WS_EX_TOOLWINDOW,
		uintptr(unsafe.Pointer(className)),
		uintptr(unsafe.Pointer(utf16Ptr("Artboard 快捷速览与导出"))),
		WS_CAPTION|WS_SYSMENU,
		x, y, w, h,
		0, 0, hInst, 0,
	)
	app.miniHwnd = hwnd
	font, _, _ := procGetStockObject.Call(DEFAULT_GUI_FONT)

	card, _, _ := procCreateWindowExW.Call(
		0, uintptr(unsafe.Pointer(dragClass)),
		uintptr(unsafe.Pointer(utf16Ptr(""))),
		WS_CHILD|WS_VISIBLE, miniCardX, miniCardY, miniCardW, miniCardH, hwnd, 0, hInst, 0,
	)
	app.dragCardHwnd = card

	addBtn := func(title string, id uintptr, bx, by, bw, bh uintptr) {
		b, _, _ := procCreateWindowExW.Call(
			0, uintptr(unsafe.Pointer(utf16Ptr("BUTTON"))),
			uintptr(unsafe.Pointer(utf16Ptr(title))),
			WS_CHILD|WS_VISIBLE|BS_PUSHBUTTON, bx, by, bw, bh, hwnd, id, hInst, 0,
		)
		procSendMessageW.Call(b, WM_SETFONT, font, 1)
	}
	addBtn("复制文件(Ctrl+V)", btnCopyFile, 12, 100, 118, 30)
	addBtn("打开所在目录", btnRevealFile, 136, 100, 118, 30)
	addBtn("打开 Studio", btnOpenStudio, 260, 100, 104, 30)
	addBtn("隐藏", btnHideMini, 370, 100, 50, 30)
}

func main() {
	app.repoRoot = detectRepoRoot()
	go ensureStudioRunning()
	go startControlHTTPServer()

	hInst, _, _ := procGetModuleHandleW.Call(0)
	className := utf16Ptr("ArtboardStudioTrayClass")
	icon, _, _ := procLoadIconW.Call(0, IDI_APPLICATION)

	wc := WNDCLASSEXW{
		Size:      uint32(unsafe.Sizeof(WNDCLASSEXW{})),
		WndProc:   syscall.NewCallback(trayWndProc),
		Instance:  hInst,
		Icon:      icon,
		ClassName: className,
	}
	procRegisterClassExW.Call(uintptr(unsafe.Pointer(&wc)))

	hwnd, _, _ := procCreateWindowExW.Call(
		0, uintptr(unsafe.Pointer(className)),
		uintptr(unsafe.Pointer(utf16Ptr("Artboard Studio Tray"))),
		0, 0, 0, 0, 0, 0, 0, hInst, 0,
	)
	app.trayHwnd = hwnd
	createMiniWindow(hInst)

	var nid NOTIFYICONDATAW
	nid.CbSize = uint32(unsafe.Sizeof(nid))
	nid.HWnd = hwnd
	nid.UID = 1
	nid.UFlags = NIF_MESSAGE | NIF_ICON | NIF_TIP
	nid.UCallbackMessage = WM_TRAYICON
	nid.HIcon = icon
	tip, _ := syscall.UTF16FromString("Artboard Studio v2.3.0 — 双击打开工作台 · 右键快捷菜单")
	copy(nid.SzTip[:], tip)
	procShellNotifyIconW.Call(NIM_ADD, uintptr(unsafe.Pointer(&nid)))
	defer func() {
		procShellNotifyIconW.Call(NIM_DELETE, uintptr(unsafe.Pointer(&nid)))
		stopManagedStudio()
	}()

	var msg MSG
	for {
		ret, _, _ := procGetMessageW.Call(uintptr(unsafe.Pointer(&msg)), 0, 0, 0)
		if int32(ret) <= 0 {
			break
		}
		procTranslateMessage.Call(uintptr(unsafe.Pointer(&msg)))
		procDispatchMessageW.Call(uintptr(unsafe.Pointer(&msg)))
	}
}
