//go:build windows

package main

import (
	"context"
	"crypto/rand"
	"encoding/hex"
	"fmt"
	"io"
	"net/http"
	"os"
	"os/exec"
	"path/filepath"
	"strconv"
	"sync"
	"syscall"
	"time"
)

type ManagedChild interface {
	PID() int
	Done() <-chan struct{}
	WaitError() error
	SendGracefulShutdown(port int) []string
	ForceKillTree() error
	Close()
}

type StudioLauncher interface {
	Start(ctx context.Context, port int, workspaceRoot, repoRoot string) (ManagedChild, error)
}

type ShutdownResult struct {
	Owned            bool     `json:"owned"`
	BorrowedKept     bool     `json:"borrowed_kept"`
	PID              int      `json:"pid,omitempty"`
	Port             int      `json:"port,omitempty"`
	GracefulAttempts []string `json:"graceful_attempts,omitempty"`
	GracefulExited   bool     `json:"graceful_exited"`
	ForcedKill       bool     `json:"forced_kill"`
	ForceError       string   `json:"force_error,omitempty"`
	ExitError        string   `json:"exit_error,omitempty"`
	ErrorCode        string   `json:"error_code,omitempty"`
	Error            string   `json:"error,omitempty"`
}

type StudioSnapshot struct {
	Mode              string          `json:"mode"`
	Port              int             `json:"port"`
	RequestedPort     int             `json:"requested_port"`
	Negotiated        bool            `json:"negotiated"`
	NegotiationReason string          `json:"negotiation_reason,omitempty"`
	Owned             bool            `json:"owned"`
	PID               int             `json:"pid,omitempty"`
	Handshake         *Handshake      `json:"handshake,omitempty"`
	ErrorCode         string          `json:"error_code,omitempty"`
	Error             string          `json:"error,omitempty"`
	LastShutdown      *ShutdownResult `json:"last_shutdown,omitempty"`
}

func (s StudioSnapshot) clone() StudioSnapshot {
	c := s
	if s.Handshake != nil {
		h := *s.Handshake
		c.Handshake = &h
	}
	if s.LastShutdown != nil {
		r := *s.LastShutdown
		r.GracefulAttempts = append([]string(nil), s.LastShutdown.GracefulAttempts...)
		c.LastShutdown = &r
	}
	return c
}

type StudioManagerConfig struct {
	RequestedPort int
	TrayPort      int
	WorkspaceRoot string
	RepoRoot      string
	Expected      ExpectedIdentity
	StartTimeout  time.Duration
	ShutdownGrace time.Duration
	ProbeTimeout  time.Duration
	Launcher      StudioLauncher
}

type StudioManager struct {
	cfg     StudioManagerConfig
	opMu    sync.Mutex
	mu      sync.Mutex
	state   StudioSnapshot
	child   ManagedChild
	watched map[ManagedChild]bool
}

func NewStudioManager(cfg StudioManagerConfig) *StudioManager {
	if cfg.StartTimeout <= 0 {
		cfg.StartTimeout = 20 * time.Second
	}
	if cfg.ShutdownGrace <= 0 {
		cfg.ShutdownGrace = 4 * time.Second
	}
	if cfg.ProbeTimeout <= 0 {
		cfg.ProbeTimeout = 800 * time.Millisecond
	}
	if cfg.Launcher == nil {
		cfg.Launcher = &execStudioLauncher{RepoRoot: cfg.RepoRoot}
	}
	m := &StudioManager{
		cfg: cfg,
		state: StudioSnapshot{
			Mode:          "idle",
			RequestedPort: cfg.RequestedPort,
			LastShutdown:  nil,
		},
		watched: make(map[ManagedChild]bool),
	}
	return m
}

func (m *StudioManager) Snapshot() StudioSnapshot {
	m.mu.Lock()
	defer m.mu.Unlock()
	return m.state.clone()
}

func (m *StudioManager) setStateLocked(s StudioSnapshot) {
	if s.RequestedPort == 0 {
		s.RequestedPort = m.cfg.RequestedPort
	}
	if s.LastShutdown == nil && m.state.LastShutdown != nil {
		s.LastShutdown = m.state.LastShutdown
	}
	if s.Handshake != nil {
		h := *s.Handshake
		s.Handshake = &h
	}
	m.state = s
}

func (m *StudioManager) watchChild(child ManagedChild, port int) {
	go func() {
		<-child.Done()
		m.mu.Lock()
		defer m.mu.Unlock()
		if m.child == child && m.state.Mode == "owned" {
			werr := child.WaitError()
			msg := "owned studio child exited unexpectedly"
			if werr != nil {
				msg = fmt.Sprintf("owned studio child exited: %v", werr)
			}
			m.state.Mode = "failed"
			m.state.ErrorCode = "CHILD_EXITED_UNEXPECTEDLY"
			m.state.Error = msg
			m.state.Owned = false
			m.state.PID = 0
			m.state.Handshake = nil
			m.child = nil
		}
	}()
}

func (m *StudioManager) EnsureStudio(ctx context.Context) StudioSnapshot {
	if ctx == nil {
		ctx = context.Background()
	}
	m.opMu.Lock()
	defer m.opMu.Unlock()

	// Already owned and alive?
	m.mu.Lock()
	if m.state.Mode == "owned" && m.child != nil {
		select {
		case <-m.child.Done():
			// fall through to fresh ensure
		default:
			snap := m.state.clone()
			m.mu.Unlock()
			return snap
		}
	}
	prevMode := m.state.Mode
	prevPort := m.state.Port
	m.mu.Unlock()

	if prevMode == "reused" && prevPort > 0 {
		pr := ProbeStudio(prevPort, m.cfg.Expected, m.cfg.ProbeTimeout)
		if pr.Status == probeMatched && pr.Handshake != nil {
			m.mu.Lock()
			s := m.state.clone()
			s.Mode = "reused"
			s.Handshake = pr.Handshake
			s.PID = pr.Handshake.PID
			s.Owned = false
			s.ErrorCode = ""
			s.Error = ""
			m.setStateLocked(s)
			snap := m.state.clone()
			m.mu.Unlock()
			return snap
		}
	}

	reqPort := m.cfg.RequestedPort
	m.mu.Lock()
	m.setStateLocked(StudioSnapshot{
		Mode:          "starting",
		Port:          reqPort,
		RequestedPort: reqPort,
		Negotiated:    false,
		Owned:         false,
	})
	m.mu.Unlock()

	probe := ProbeStudio(reqPort, m.cfg.Expected, m.cfg.ProbeTimeout)
	if probe.Status == probeMatched && probe.Handshake != nil {
		m.mu.Lock()
		m.setStateLocked(StudioSnapshot{
			Mode:          "reused",
			Port:          reqPort,
			RequestedPort: reqPort,
			Negotiated:    false,
			Owned:         false,
			PID:           probe.Handshake.PID,
			Handshake:     probe.Handshake,
		})
		snap := m.state.clone()
		m.mu.Unlock()
		return snap
	}

	port := reqPort
	negotiated := false
	reason := ""
	if probe.Status != probeFree {
		newPort, nerr := negotiateFreePort(reqPort, m.cfg.TrayPort)
		if nerr != nil {
			m.mu.Lock()
			m.setStateLocked(StudioSnapshot{
				Mode:          "failed",
				Port:          reqPort,
				RequestedPort: reqPort,
				ErrorCode:     "PORT_NEGOTIATION_FAILED",
				Error:         nerr.Error(),
			})
			snap := m.state.clone()
			m.mu.Unlock()
			return snap
		}
		port = newPort
		negotiated = true
		reason = fmt.Sprintf("requested port %d not reusable (%s): %s", reqPort, probe.Status, probe.Reason)
		m.mu.Lock()
		m.state.Port = port
		m.state.Negotiated = true
		m.state.NegotiationReason = reason
		m.mu.Unlock()
	}

	var lastCode, lastMsg string
	for attempt := 0; attempt < 3; attempt++ {
		if ctx.Err() != nil {
			lastCode = "CANCELLED"
			lastMsg = ctx.Err().Error()
			break
		}
		child, err := m.cfg.Launcher.Start(ctx, port, m.cfg.WorkspaceRoot, m.cfg.RepoRoot)
		if err != nil {
			lastCode = "SPAWN_FAILED"
			lastMsg = err.Error()
			break
		}
		matched, code, msg := m.waitForChildHealth(ctx, child, port)
		if matched != nil {
			m.mu.Lock()
			m.child = child
			m.setStateLocked(StudioSnapshot{
				Mode:              "owned",
				Port:              port,
				RequestedPort:     reqPort,
				Negotiated:        negotiated,
				NegotiationReason: reason,
				Owned:             true,
				PID:               child.PID(),
				Handshake:         matched,
			})
			snap := m.state.clone()
			m.mu.Unlock()
			m.watchChild(child, port)
			return snap
		}
		lastCode, lastMsg = code, msg
		// Kill and reap the failed child before retrying on a fresh port.
		_ = child.ForceKillTree()
		select {
		case <-child.Done():
		case <-time.After(2500 * time.Millisecond):
		}
		child.Close()
		if attempt < 2 {
			np, nerr := negotiateFreePort(reqPort, m.cfg.TrayPort, port)
			if nerr != nil {
				lastCode = "PORT_NEGOTIATION_FAILED"
				lastMsg = nerr.Error()
				break
			}
			port = np
			negotiated = true
			if reason == "" {
				reason = fmt.Sprintf("requested port %d not reusable (%s): %s", reqPort, probe.Status, probe.Reason)
			}
			reason = fmt.Sprintf("%s; retry on port %d after %s", reason, port, lastCode)
		}
	}

	m.mu.Lock()
	m.setStateLocked(StudioSnapshot{
		Mode:              "failed",
		Port:              port,
		RequestedPort:     reqPort,
		Negotiated:        negotiated,
		NegotiationReason: reason,
		ErrorCode:         lastCode,
		Error:             lastMsg,
	})
	snap := m.state.clone()
	m.mu.Unlock()
	return snap
}

func (m *StudioManager) waitForChildHealth(ctx context.Context, child ManagedChild, port int) (*Handshake, string, string) {
	deadline := time.Now().Add(m.cfg.StartTimeout)
	var lastProbe ProbeResult
	for {
		select {
		case <-child.Done():
			werr := child.WaitError()
			msg := "child exited before health handshake"
			if werr != nil {
				msg += ": " + werr.Error()
			}
			return nil, "CHILD_EXITED_EARLY", msg
		default:
		}
		if ctx.Err() != nil {
			return nil, "CANCELLED", ctx.Err().Error()
		}
		pr := ProbeStudio(port, m.cfg.Expected, m.cfg.ProbeTimeout)
		lastProbe = pr
		if pr.Status == probeMatched && pr.Handshake != nil {
			if pr.Handshake.PID == child.PID() {
				return pr.Handshake, "", ""
			}
			// Someone else answered on the port; do not accept it.
			lastProbe.Reason = fmt.Sprintf("health handshake pid=%d does not match child pid=%d", pr.Handshake.PID, child.PID())
			lastProbe.Status = probeMismatch
		}
		if time.Now().After(deadline) {
			msg := fmt.Sprintf("timed out waiting for studio health on port %d after %s (last probe=%s: %s)",
				port, m.cfg.StartTimeout, lastProbe.Status, lastProbe.Reason)
			return nil, "START_TIMEOUT", msg
		}
		select {
		case <-child.Done():
		case <-ctx.Done():
		case <-time.After(100 * time.Millisecond):
		}
	}
}

func (m *StudioManager) StopOwned(ctx context.Context) ShutdownResult {
	m.opMu.Lock()
	defer m.opMu.Unlock()

	m.mu.Lock()
	mode := m.state.Mode
	child := m.child
	port := m.state.Port
	pid := m.state.PID
	if child == nil || (mode != "owned" && mode != "starting") {
		res := ShutdownResult{
			Owned:        false,
			BorrowedKept: mode == "reused",
			PID:          pid,
			Port:         port,
		}
		if mode == "reused" {
			m.state.LastShutdown = &res
		}
		m.mu.Unlock()
		return res
	}
	m.state.Mode = "stopping"
	m.mu.Unlock()

	attempts := child.SendGracefulShutdown(port)
	grace := m.cfg.ShutdownGrace
	if grace <= 0 {
		grace = 4 * time.Second
	}
	gracefulExited := false
	select {
	case <-child.Done():
		gracefulExited = true
	case <-time.After(grace):
	}

	forced := false
	forceErr := ""
	if !gracefulExited {
		if err := child.ForceKillTree(); err != nil {
			forceErr = err.Error()
		} else {
			forced = true
		}
		select {
		case <-child.Done():
		case <-time.After(3 * time.Second):
		}
	}
	waitErr := ""
	if err := child.WaitError(); err != nil {
		waitErr = err.Error()
		gracefulExited = false
	}
	child.Close()

	res := ShutdownResult{
		Owned:            true,
		PID:              pid,
		Port:             port,
		GracefulAttempts: attempts,
		GracefulExited:   gracefulExited,
		ForcedKill:       forced,
		ForceError:       forceErr,
		ExitError:        waitErr,
	}
	m.mu.Lock()
	m.child = nil
	m.setStateLocked(StudioSnapshot{
		Mode:          "stopped",
		Port:          0,
		RequestedPort: m.cfg.RequestedPort,
		Owned:         false,
		LastShutdown:  &res,
	})
	m.mu.Unlock()
	return res
}

// --- real process launcher ---

type execStudioLauncher struct {
	Python      string
	DragToken   string
	ExtraArgs   []string
	RepoRoot    string
	CreateFlags uint32
}

type execChild struct {
	pid           int
	shutdownToken string
	cmd           *exec.Cmd
	done          chan struct{}
	waitMu        sync.Mutex
	waitErr       error
	job           uintptr
	closeOnce     sync.Once
}

func (c *execChild) PID() int              { return c.pid }
func (c *execChild) Done() <-chan struct{} { return c.done }
func (c *execChild) WaitError() error {
	c.waitMu.Lock()
	defer c.waitMu.Unlock()
	return c.waitErr
}

func (c *execChild) setWaitError(err error) {
	c.waitMu.Lock()
	c.waitErr = err
	c.waitMu.Unlock()
}

func (c *execChild) SendGracefulShutdown(port int) []string {
	var attempts []string
	client := newLoopbackHTTPClient(400 * time.Millisecond)
	url := fmt.Sprintf("http://127.0.0.1:%d/api/shutdown", port)
	req, rerr := http.NewRequest(http.MethodPost, url, nil)
	if rerr == nil {
		req.Header.Set("Authorization", "Bearer "+c.shutdownToken)
		resp, err := client.Do(req)
		if err == nil {
			_, _ = io.Copy(io.Discard, resp.Body)
			_ = resp.Body.Close()
			if resp.StatusCode >= 200 && resp.StatusCode < 300 {
				attempts = append(attempts, fmt.Sprintf("http_shutdown_%d", resp.StatusCode))
				return attempts
			} else {
				attempts = append(attempts, fmt.Sprintf("http_shutdown_unavailable_%d", resp.StatusCode))
			}
		} else {
			attempts = append(attempts, "http_shutdown_unreachable")
		}
	}
	ok, detail := tryConsoleCtrlBreak(c.pid)
	if ok {
		attempts = append(attempts, "console_ctrl_break_sent")
	} else {
		attempts = append(attempts, "console_ctrl_skipped:"+detail)
	}
	return attempts
}

func (c *execChild) ForceKillTree() error {
	var lastErr error
	if c.job != 0 {
		if err := terminateJob(c.job, 1); err != nil {
			lastErr = err
		} else {
			return nil
		}
	}
	if err := killProcessTreeFallback(c.pid); err != nil {
		lastErr = err
		if c.cmd != nil && c.cmd.Process != nil {
			if perr := c.cmd.Process.Kill(); perr != nil && lastErr != nil {
				return fmt.Errorf("%v; taskkill failed: %v; Process.Kill failed: %v", lastErr, err, perr)
			}
		}
		if lastErr != nil {
			return lastErr
		}
	}
	return nil
}

func (c *execChild) Close() {
	c.closeOnce.Do(func() {
		if c.job != 0 {
			closeHandle(c.job)
			c.job = 0
		}
	})
}

func ownerToken() string {
	var b [32]byte
	if _, err := rand.Read(b[:]); err != nil {
		panic(err)
	}
	return hex.EncodeToString(b[:])
}

func (l *execStudioLauncher) Start(ctx context.Context, port int, workspaceRoot, repoRoot string) (ManagedChild, error) {
	if repoRoot == "" {
		repoRoot = l.RepoRoot
	}
	if repoRoot == "" {
		repoRoot = detectRepoRoot()
	}
	script := filepath.Join(repoRoot, "tools", "studio", "studio_server.py")
	if _, err := os.Stat(script); err != nil {
		return nil, fmt.Errorf("studio_server.py not found: %w", err)
	}
	python := l.Python
	var pyPrefix []string
	if python == "" {
		if env := os.Getenv("ARTBOARD_TRAY_PYTHON"); env != "" {
			python = env
		} else if p, err := exec.LookPath("python"); err == nil {
			python = p
		} else if p, err := exec.LookPath("py"); err == nil {
			python = p
			pyPrefix = []string{"-3"}
		} else if p, err := exec.LookPath("python3"); err == nil {
			python = p
		} else {
			python = "python"
		}
	}
	args := append(pyPrefix, script, "--port", strconv.Itoa(port), "--no-open", "--workspace", workspaceRoot)
	args = append(args, l.ExtraArgs...)
	cmd := exec.Command(python, args...)
	cmd.Dir = repoRoot
	token := ownerToken()
	cmd.Env = append(os.Environ(), "ARTBOARD_STUDIO_SHUTDOWN_TOKEN="+token, "ARTBOARD_STUDIO_DRAG_TOKEN="+l.DragToken)
	flags := l.CreateFlags
	if flags == 0 {
		flags = CREATE_NO_WINDOW | CREATE_NEW_PROCESS_GROUP
	}
	cmd.SysProcAttr = &syscall.SysProcAttr{HideWindow: true, CreationFlags: flags}
	if err := cmd.Start(); err != nil {
		return nil, fmt.Errorf("start studio server: %w", err)
	}
	job, jerr := createKillOnCloseJob()
	if jerr == nil {
		if aerr := assignProcessToJob(job, cmd.Process.Pid); aerr != nil {
			// Keep going without a job; ForceKillTree falls back to taskkill /T.
			closeHandle(job)
			job = 0
		}
	}
	child := &execChild{
		pid:           cmd.Process.Pid,
		shutdownToken: token,
		cmd:           cmd,
		done:          make(chan struct{}),
		job:           job,
	}
	go func() {
		child.setWaitError(cmd.Wait())
		close(child.done)
	}()
	return child, nil
}
