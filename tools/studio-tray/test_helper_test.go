//go:build windows

package main

import (
	"bytes"
	"context"
	"crypto/sha256"
	"encoding/hex"
	"encoding/json"
	"fmt"
	"net"
	"net/http"
	"os"
	"os/exec"
	"path/filepath"
	"strconv"
	"strings"
	"sync"
	"syscall"
	"testing"
	"time"
)

func TestMain(m *testing.M) {
	if mode := os.Getenv("TRAY_TEST_HELPER"); mode != "" {
		os.Exit(runTestHelper(mode))
	}
	os.Exit(m.Run())
}

func runTestHelper(mode string) int {
	port, _ := strconv.Atoi(os.Getenv("TRAY_HELPER_PORT"))
	workspace := os.Getenv("TRAY_HELPER_WORKSPACE")
	buildID := os.Getenv("TRAY_HELPER_BUILD")
	switch mode {
	case "exit_early":
		return 3
	case "sleeper":
		if pf := os.Getenv("TRAY_HELPER_GRANDCHILD_PIDFILE"); pf != "" {
			_ = os.WriteFile(pf, []byte(strconv.Itoa(os.Getpid())), 0o644)
		}
		time.Sleep(120 * time.Second)
		return 0
	case "graceful_http", "ignore_graceful":
		if mode == "ignore_graceful" {
			// Ignore console control events (including CTRL_BREAK) so only
			// ForceKillTree can stop this process tree.
			procSetCtrlHandler.Call(syscall.NewCallback(func(ctrlType uintptr) uintptr { return 1 }), 1)
			if exe, err := os.Executable(); err == nil {
				gc := exec.Command(exe)
				var env []string
				for _, kv := range os.Environ() {
					if strings.HasPrefix(kv, "TRAY_TEST_HELPER=") {
						continue
					}
					env = append(env, kv)
				}
				env = append(env, "TRAY_TEST_HELPER=sleeper")
				gc.Env = env
				gc.SysProcAttr = &syscall.SysProcAttr{
					HideWindow:    true,
					CreationFlags: CREATE_NO_WINDOW | CREATE_NEW_PROCESS_GROUP,
				}
				_ = gc.Start()
			}
		}
		mux := http.NewServeMux()
		mux.HandleFunc("/api/health", func(w http.ResponseWriter, r *http.Request) {
			_ = json.NewEncoder(w).Encode(studioHealthResponse{
				OK:      true,
				Service: serviceStudio,
				Version: ProductVersion,
				Handshake: &Handshake{
					ProductVersion: ProductVersion,
					BuildID:        buildID,
					APIProtocol:    APIProtocol,
					TrayProtocol:   TrayProtocol,
					PID:            os.Getpid(),
					WorkspacePath:  workspace,
					Capabilities:   json.RawMessage(`{"studio":{"ready":true}}`),
				},
			})
		})
		mux.HandleFunc("/api/shutdown", func(w http.ResponseWriter, r *http.Request) {
			w.WriteHeader(http.StatusOK)
			_, _ = w.Write([]byte(`{"ok":true}`))
			if f, ok := w.(http.Flusher); ok {
				f.Flush()
			}
			if mode == "graceful_http" {
				go func() {
					time.Sleep(120 * time.Millisecond)
					os.Exit(0)
				}()
			}
		})
		ln, err := net.Listen("tcp", fmt.Sprintf("127.0.0.1:%d", port))
		if err != nil {
			fmt.Fprintln(os.Stderr, "helper listen failed:", err)
			return 4
		}
		srv := &http.Server{Handler: mux}
		_ = srv.Serve(ln)
		return 0
	}
	return 1
}

func pickFreePort(t *testing.T) int {
	t.Helper()
	l, err := net.Listen("tcp", "127.0.0.1:0")
	if err != nil {
		t.Fatalf("pickFreePort listen: %v", err)
	}
	port := l.Addr().(*net.TCPAddr).Port
	_ = l.Close()
	return port
}

func writeMinimalPNG(t *testing.T, path string, extra []byte) []byte {
	t.Helper()
	data := append([]byte{0x89, 'P', 'N', 'G', 0x0D, 0x0A, 0x1A, 0x0A, 0x00, 0x00, 0x00, 0x0D}, extra...)
	if err := os.MkdirAll(filepath.Dir(path), 0o755); err != nil {
		t.Fatalf("mkdir: %v", err)
	}
	if err := os.WriteFile(path, data, 0o644); err != nil {
		t.Fatalf("write png: %v", err)
	}
	return data
}

func sha256Hex(b []byte) string {
	sum := sha256.Sum256(b)
	return hex.EncodeToString(sum[:])
}

func readFileBytes(t *testing.T, path string) []byte {
	t.Helper()
	b, err := os.ReadFile(path)
	if err != nil {
		t.Fatalf("read file %s: %v", path, err)
	}
	return b
}

func postJSON(t *testing.T, client *http.Client, url string, body []byte) (int, []byte) {
	t.Helper()
	req, err := http.NewRequest(http.MethodPost, url, bytes.NewReader(body))
	if err != nil {
		t.Fatalf("new request: %v", err)
	}
	req.Header.Set("Content-Type", "application/json")
	resp, err := client.Do(req)
	if err != nil {
		t.Fatalf("POST %s: %v", url, err)
	}
	defer resp.Body.Close()
	buf := new(bytes.Buffer)
	_, _ = buf.ReadFrom(resp.Body)
	return resp.StatusCode, buf.Bytes()
}

// --- in-memory studio launcher for manager tests ---

type memoryChild struct {
	mu           sync.Mutex
	pid          int
	done         chan struct{}
	finishOnce   sync.Once
	waitErr      error
	graceful     bool
	gracefulCall bool
	forceCalls   int
	forceKillOK  bool
	closeCalls   int
	onGraceful   func()
	onForce      func()
	onClose      func()
}

func newMemoryChild(pid int, graceful bool, onGraceful, onForce, onClose func()) *memoryChild {
	return &memoryChild{
		pid:         pid,
		done:        make(chan struct{}),
		graceful:    graceful,
		forceKillOK: true,
		onGraceful:  onGraceful,
		onForce:     onForce,
		onClose:     onClose,
	}
}

func (c *memoryChild) PID() int              { return c.pid }
func (c *memoryChild) Done() <-chan struct{} { return c.done }

func (c *memoryChild) WaitError() error {
	c.mu.Lock()
	defer c.mu.Unlock()
	return c.waitErr
}

func (c *memoryChild) finish(err error) {
	c.mu.Lock()
	c.waitErr = err
	c.mu.Unlock()
	c.finishOnce.Do(func() { close(c.done) })
}

func (c *memoryChild) SendGracefulShutdown(port int) []string {
	c.mu.Lock()
	c.gracefulCall = true
	graceful := c.graceful
	c.mu.Unlock()
	attempts := []string{"http_shutdown_unavailable_404", "console_ctrl_skipped:test"}
	if graceful {
		c.finish(nil)
		if c.onGraceful != nil {
			c.onGraceful()
		}
	}
	return attempts
}

func (c *memoryChild) ForceKillTree() error {
	c.mu.Lock()
	c.forceCalls++
	ok := c.forceKillOK
	c.mu.Unlock()
	if c.onForce != nil {
		c.onForce()
	}
	if ok {
		c.finish(fmt.Errorf("forced kill"))
		return nil
	}
	return fmt.Errorf("force kill failed")
}

func (c *memoryChild) Close() {
	c.mu.Lock()
	c.closeCalls++
	c.mu.Unlock()
	if c.onClose != nil {
		c.onClose()
	}
}

type memoryLauncher struct {
	mu         sync.Mutex
	calls      []int
	graceful   bool
	startErr   error
	nextPID    int
	buildID    string
	lastChild  *memoryChild
	serverURLs []string
}

func (l *memoryLauncher) Start(ctx context.Context, port int, workspaceRoot, repoRoot string) (ManagedChild, error) {
	l.mu.Lock()
	l.calls = append(l.calls, port)
	startErr := l.startErr
	graceful := l.graceful
	buildID := l.buildID
	if l.nextPID == 0 {
		l.nextPID = 41000
	}
	pid := l.nextPID
	l.nextPID++
	l.mu.Unlock()
	if startErr != nil {
		return nil, startErr
	}

	var child *memoryChild
	mux := http.NewServeMux()
	mux.HandleFunc("/api/health", func(w http.ResponseWriter, r *http.Request) {
		child.mu.Lock()
		cpid := child.pid
		child.mu.Unlock()
		_ = json.NewEncoder(w).Encode(studioHealthResponse{
			OK:      true,
			Service: serviceStudio,
			Version: ProductVersion,
			Handshake: &Handshake{
				ProductVersion: ProductVersion,
				BuildID:        buildID,
				APIProtocol:    APIProtocol,
				TrayProtocol:   TrayProtocol,
				PID:            cpid,
				WorkspacePath:  workspaceRoot,
			},
		})
	})
	ln, err := net.Listen("tcp", fmt.Sprintf("127.0.0.1:%d", port))
	if err != nil {
		return nil, err
	}
	srv := &http.Server{Handler: mux}
	go srv.Serve(ln)
	var closeOnce sync.Once
	closeFn := func() {
		closeOnce.Do(func() {
			_ = srv.Close()
			_ = ln.Close()
		})
	}
	child = newMemoryChild(pid, graceful, closeFn, closeFn, closeFn)
	l.mu.Lock()
	l.lastChild = child
	l.serverURLs = append(l.serverURLs, fmt.Sprintf("http://127.0.0.1:%d", port))
	l.mu.Unlock()
	return child, nil
}

// --- real helper-process launcher (exercises execChild / Job Object) ---

type helperLauncher struct {
	mu        sync.Mutex
	mode      string
	buildID   string
	extraEnv  []string
	calls     []int
	lastChild *execChild
}

func (l *helperLauncher) Start(ctx context.Context, port int, workspaceRoot, repoRoot string) (ManagedChild, error) {
	l.mu.Lock()
	l.calls = append(l.calls, port)
	mode := l.mode
	buildID := l.buildID
	extra := append([]string(nil), l.extraEnv...)
	l.mu.Unlock()
	exe, err := os.Executable()
	if err != nil {
		return nil, err
	}
	cmd := exec.Command(exe)
	cmd.Env = append(os.Environ(),
		"TRAY_TEST_HELPER="+mode,
		"TRAY_HELPER_PORT="+strconv.Itoa(port),
		"TRAY_HELPER_WORKSPACE="+workspaceRoot,
		"TRAY_HELPER_BUILD="+buildID,
	)
	cmd.Env = append(cmd.Env, extra...)
	cmd.SysProcAttr = &syscall.SysProcAttr{
		HideWindow:    true,
		CreationFlags: CREATE_NO_WINDOW | CREATE_NEW_PROCESS_GROUP,
	}
	if err := cmd.Start(); err != nil {
		return nil, err
	}
	job, jerr := createKillOnCloseJob()
	if jerr == nil {
		if aerr := assignProcessToJob(job, cmd.Process.Pid); aerr != nil {
			closeHandle(job)
			job = 0
		}
	}
	child := &execChild{pid: cmd.Process.Pid, cmd: cmd, done: make(chan struct{}), job: job}
	l.mu.Lock()
	l.lastChild = child
	l.mu.Unlock()
	go func() {
		child.setWaitError(cmd.Wait())
		close(child.done)
	}()
	return child, nil
}

func waitProcessDead(pid int, timeout time.Duration) bool {
	deadline := time.Now().Add(timeout)
	for {
		if !processAlive(pid) {
			return true
		}
		if time.Now().After(deadline) {
			return false
		}
		time.Sleep(50 * time.Millisecond)
	}
}
