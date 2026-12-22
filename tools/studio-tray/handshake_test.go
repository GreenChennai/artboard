//go:build windows

package main

import (
	"context"
	"encoding/json"
	"fmt"
	"net"
	"net/http"
	"os"
	"path/filepath"
	"strings"
	"testing"
	"time"
)

func startRawHTTPServer(t *testing.T, port int, handler http.Handler) {
	t.Helper()
	ln, err := net.Listen("tcp", fmt.Sprintf("127.0.0.1:%d", port))
	if err != nil {
		t.Fatalf("listen port %d: %v", port, err)
	}
	srv := &http.Server{Handler: handler}
	go func() { _ = srv.Serve(ln) }()
	t.Cleanup(func() {
		_ = srv.Close()
		_ = ln.Close()
	})
}

func healthHandler(h *Handshake) http.Handler {
	mux := http.NewServeMux()
	mux.HandleFunc("/api/health", func(w http.ResponseWriter, r *http.Request) {
		w.Header().Set("Content-Type", "application/json")
		_ = json.NewEncoder(w).Encode(studioHealthResponse{
			OK:        true,
			Service:   serviceStudio,
			Version:   ProductVersion,
			Handshake: h,
		})
	})
	return mux
}

func baseHandshake(workspace, buildID string, pid int) *Handshake {
	return &Handshake{
		ProductVersion: ProductVersion,
		BuildID:        buildID,
		APIProtocol:    APIProtocol,
		TrayProtocol:   TrayProtocol,
		PID:            pid,
		WorkspacePath:  workspace,
	}
}

func newTestManager(port int, workspace, buildID string, launcher StudioLauncher, grace time.Duration) *StudioManager {
	return NewStudioManager(StudioManagerConfig{
		RequestedPort: port,
		TrayPort:      0,
		WorkspaceRoot: workspace,
		RepoRoot:      workspace,
		Expected:      defaultExpectedIdentity(workspace, buildID),
		StartTimeout:  5 * time.Second,
		ShutdownGrace: grace,
		ProbeTimeout:  400 * time.Millisecond,
		Launcher:      launcher,
	})
}

func TestMatchHandshakeTable(t *testing.T) {
	ws := t.TempDir()
	expected := defaultExpectedIdentity(ws, "build-abc123")
	mk := func() *Handshake { return baseHandshake(ws, "build-abc123", 4321) }

	tests := []struct {
		name      string
		mutate    func(h *Handshake)
		handshake *Handshake
		wantMatch bool
		wantCode  string
	}{
		{name: "exact match", mutate: func(h *Handshake) {}, handshake: mk(), wantMatch: true},
		{name: "nil handshake", handshake: nil, wantMatch: false, wantCode: "HANDSHAKE_MISSING"},
		{name: "product version mismatch", mutate: func(h *Handshake) { h.ProductVersion = "2.2.9" }, handshake: mk(), wantMatch: false, wantCode: "PRODUCT_VERSION_MISMATCH"},
		{name: "api protocol mismatch", mutate: func(h *Handshake) { h.APIProtocol = "studio-v1" }, handshake: mk(), wantMatch: false, wantCode: "API_PROTOCOL_MISMATCH"},
		{name: "tray protocol mismatch", mutate: func(h *Handshake) { h.TrayProtocol = "tray-v1" }, handshake: mk(), wantMatch: false, wantCode: "TRAY_PROTOCOL_MISMATCH"},
		{name: "build id mismatch", mutate: func(h *Handshake) { h.BuildID = "other-build" }, handshake: mk(), wantMatch: false, wantCode: "BUILD_ID_MISMATCH"},
		{name: "workspace mismatch", mutate: func(h *Handshake) { h.WorkspacePath = filepath.Join(ws, "elsewhere") }, handshake: mk(), wantMatch: false, wantCode: "WORKSPACE_MISMATCH"},
		{name: "workspace missing", mutate: func(h *Handshake) { h.WorkspacePath = "" }, handshake: mk(), wantMatch: false, wantCode: "WORKSPACE_MISSING"},
		{name: "pid missing", mutate: func(h *Handshake) { h.PID = 0 }, handshake: mk(), wantMatch: false, wantCode: "PID_MISSING"},
	}
	for _, tc := range tests {
		t.Run(tc.name, func(t *testing.T) {
			h := tc.handshake
			if h != nil && tc.mutate != nil {
				tc.mutate(h)
			}
			matched, codes, reason := MatchHandshake(h, expected)
			if matched != tc.wantMatch {
				t.Fatalf("matched=%v want %v (codes=%v reason=%s)", matched, tc.wantMatch, codes, reason)
			}
			if !tc.wantMatch && tc.wantCode != "" {
				found := false
				for _, c := range codes {
					if c == tc.wantCode {
						found = true
					}
				}
				if !found {
					t.Fatalf("expected code %s in %v", tc.wantCode, codes)
				}
				if !strings.Contains(reason, tc.wantCode) {
					t.Fatalf("reason %q should contain %s", reason, tc.wantCode)
				}
			}
		})
	}
}

func TestProbeStudioFreeMatchedAndUnrelated(t *testing.T) {
	ws := t.TempDir()
	expected := defaultExpectedIdentity(ws, "probe-build")

	freePort := pickFreePort(t)
	if pr := ProbeStudio(freePort, expected, 300*time.Millisecond); pr.Status != probeFree {
		t.Fatalf("free port probe = %+v, want free", pr)
	}

	matchedPort := pickFreePort(t)
	startRawHTTPServer(t, matchedPort, healthHandler(baseHandshake(ws, "probe-build", 7777)))
	pr := ProbeStudio(matchedPort, expected, 500*time.Millisecond)
	if pr.Status != probeMatched || pr.Handshake == nil {
		t.Fatalf("matched probe = %+v", pr)
	}
	if pr.Handshake.PID != 7777 || pr.Handshake.BuildID != "probe-build" || pr.HTTPStatus != 200 {
		t.Fatalf("unexpected matched handshake: %+v", pr.Handshake)
	}

	versionPort := pickFreePort(t)
	h := baseHandshake(ws, "probe-build", 7778)
	h.ProductVersion = "2.2.8"
	startRawHTTPServer(t, versionPort, healthHandler(h))
	pr = ProbeStudio(versionPort, expected, 500*time.Millisecond)
	if pr.Status != probeMismatch || pr.ErrorCode != "HANDSHAKE_MISMATCH" {
		t.Fatalf("version mismatch probe = %+v", pr)
	}
	if len(pr.MismatchCodes) != 1 || pr.MismatchCodes[0] != "PRODUCT_VERSION_MISMATCH" {
		t.Fatalf("mismatch codes = %v", pr.MismatchCodes)
	}

	protoPort := pickFreePort(t)
	h2 := baseHandshake(ws, "probe-build", 7779)
	h2.APIProtocol = "studio-v1"
	startRawHTTPServer(t, protoPort, healthHandler(h2))
	pr = ProbeStudio(protoPort, expected, 500*time.Millisecond)
	if pr.Status != probeMismatch {
		t.Fatalf("protocol mismatch probe = %+v", pr)
	}

	unrelatedPort := pickFreePort(t)
	startRawHTTPServer(t, unrelatedPort, http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		_, _ = w.Write([]byte("not artboard studio"))
	}))
	pr = ProbeStudio(unrelatedPort, expected, 500*time.Millisecond)
	if pr.Status != probeUnrelated {
		t.Fatalf("unrelated HTTP probe = %+v, want unrelated", pr)
	}

	legacyPort := pickFreePort(t)
	startRawHTTPServer(t, legacyPort, http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		_ = json.NewEncoder(w).Encode(map[string]any{"ok": true, "service": "artboard-studio", "version": "2.3.0"})
	}))
	pr = ProbeStudio(legacyPort, expected, 500*time.Millisecond)
	if pr.Status != probeUnrelated || pr.ErrorCode != "HANDSHAKE_MISSING" {
		t.Fatalf("legacy health probe = %+v", pr)
	}

	// A raw TCP listener that accepts and closes is an occupied non-HTTP port.
	rawPort := pickFreePort(t)
	rawLn, err := net.Listen("tcp", fmt.Sprintf("127.0.0.1:%d", rawPort))
	if err != nil {
		t.Fatalf("raw listener: %v", err)
	}
	t.Cleanup(func() { _ = rawLn.Close() })
	go func() {
		for {
			c, aerr := rawLn.Accept()
			if aerr != nil {
				return
			}
			_ = c.Close()
		}
	}()
	pr = ProbeStudio(rawPort, expected, 300*time.Millisecond)
	if pr.Status != probeUnrelated {
		t.Fatalf("raw TCP occupied probe = %+v, want unrelated", pr)
	}
}

func TestEnsureStudioReusesMatchedInstanceAndBorrowedStaysAlive(t *testing.T) {
	ws := t.TempDir()
	buildID := "reuse-build"
	port := pickFreePort(t)
	h := baseHandshake(ws, buildID, 4242)
	startRawHTTPServer(t, port, healthHandler(h))
	launcher := &memoryLauncher{graceful: true, buildID: buildID}
	m := newTestManager(port, ws, buildID, launcher, 300*time.Millisecond)

	snap := m.EnsureStudio(context.Background())
	if snap.Mode != "reused" || snap.Owned || snap.Port != port || snap.PID != 4242 || snap.Negotiated {
		t.Fatalf("reuse snapshot = %+v", snap)
	}
	if snap.Handshake == nil || snap.Handshake.BuildID != buildID {
		t.Fatalf("reuse handshake = %+v", snap.Handshake)
	}
	launcher.mu.Lock()
	calls := len(launcher.calls)
	launcher.mu.Unlock()
	if calls != 0 {
		t.Fatalf("launcher was called %d times for matching instance", calls)
	}

	res := m.StopOwned(context.Background())
	if res.Owned || !res.BorrowedKept || res.PID != 4242 || res.Port != port {
		t.Fatalf("stop toward borrowed instance = %+v", res)
	}
	if !processAlive(4242) && false {
		t.Fatal("unreachable")
	}
	// The external server must still be healthy and matching after tray stop.
	pr := ProbeStudio(port, defaultExpectedIdentity(ws, buildID), 400*time.Millisecond)
	if pr.Status != probeMatched {
		t.Fatalf("borrowed studio no longer healthy after StopOwned: %+v", pr)
	}
	snap2 := m.EnsureStudio(context.Background())
	if snap2.Mode != "reused" || snap2.Port != port {
		t.Fatalf("re-ensure should reuse again: %+v", snap2)
	}
}

func TestEnsureStudioNegotiatesOnVersionMismatch(t *testing.T) {
	ws := t.TempDir()
	buildID := "neg-build"
	targetPort := pickFreePort(t)
	old := baseHandshake(ws, buildID, 5555)
	old.ProductVersion = "2.2.9"
	startRawHTTPServer(t, targetPort, healthHandler(old))

	launcher := &memoryLauncher{graceful: true, buildID: buildID}
	m := newTestManager(targetPort, ws, buildID, launcher, 300*time.Millisecond)

	snap := m.EnsureStudio(context.Background())
	if snap.Mode != "owned" || !snap.Owned || snap.Port == targetPort || snap.RequestedPort != targetPort {
		t.Fatalf("negotiated snapshot = %+v", snap)
	}
	if !snap.Negotiated || !strings.Contains(snap.NegotiationReason, "not reusable") || !strings.Contains(snap.NegotiationReason, "PRODUCT_VERSION_MISMATCH") {
		t.Fatalf("negotiation reason = %q", snap.NegotiationReason)
	}
	if snap.Handshake == nil || snap.Handshake.ProductVersion != ProductVersion || snap.Handshake.BuildID != buildID {
		t.Fatalf("owned handshake = %+v", snap.Handshake)
	}
	launcher.mu.Lock()
	if len(launcher.calls) != 1 || launcher.calls[0] != snap.Port {
		t.Fatalf("launcher calls = %v, want [%d]", launcher.calls, snap.Port)
	}
	launcher.mu.Unlock()

	// Original mismatched service was not reused or killed.
	pr := ProbeStudio(targetPort, defaultExpectedIdentity(ws, buildID), 300*time.Millisecond)
	if pr.Status != probeMismatch {
		t.Fatalf("mismatched external service should stay untouched: %+v", pr)
	}

	res := m.StopOwned(context.Background())
	if !res.Owned || !res.GracefulExited || res.ForcedKill {
		t.Fatalf("stop owned result = %+v", res)
	}
	launcher.mu.Lock()
	child := launcher.lastChild
	launcher.mu.Unlock()
	if child == nil {
		t.Fatal("missing memory child")
	}
	child.mu.Lock()
	gracefulCall := child.gracefulCall
	forceCalls := child.forceCalls
	closeCalls := child.closeCalls
	child.mu.Unlock()
	if !gracefulCall || forceCalls != 0 || closeCalls == 0 {
		t.Fatalf("child lifecycle graceful=%v force=%d close=%d", gracefulCall, forceCalls, closeCalls)
	}
	// Negotiated port should be released after stopped child closed its server.
	if ln, err := net.Listen("tcp", fmt.Sprintf("127.0.0.1:%d", snap.Port)); err != nil {
		t.Fatalf("negotiated port %d not released: %v", snap.Port, err)
	} else {
		_ = ln.Close()
	}
}

func TestEnsureStudioNegotiatesOnUnrelatedPortOccupant(t *testing.T) {
	ws := t.TempDir()
	buildID := "neg-unrelated"
	targetPort := pickFreePort(t)
	startRawHTTPServer(t, targetPort, http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		w.WriteHeader(http.StatusOK)
		_, _ = w.Write([]byte("unrelated web server"))
	}))
	launcher := &memoryLauncher{graceful: true, buildID: buildID}
	m := newTestManager(targetPort, ws, buildID, launcher, 300*time.Millisecond)

	snap := m.EnsureStudio(context.Background())
	if snap.Mode != "owned" || !snap.Owned || !snap.Negotiated || snap.Port == targetPort {
		t.Fatalf("unrelated negotiation snapshot = %+v", snap)
	}
	if !strings.Contains(snap.NegotiationReason, "unrelated") && !strings.Contains(snap.NegotiationReason, "not reusable") {
		t.Fatalf("reason = %q", snap.NegotiationReason)
	}
	if res := m.StopOwned(context.Background()); !res.Owned || !res.GracefulExited {
		t.Fatalf("stop result = %+v", res)
	}
}

func TestEnsureStudioNegotiatesOnProtocolBuildWorkspaceMismatch(t *testing.T) {
	buildID := "neg-build-matrix"
	ws := t.TempDir()
	otherWS := t.TempDir()
	cases := []struct {
		name   string
		mutate func(h *Handshake)
		code   string
	}{
		{name: "api protocol", mutate: func(h *Handshake) { h.APIProtocol = "studio-v1" }, code: "API_PROTOCOL_MISMATCH"},
		{name: "tray protocol", mutate: func(h *Handshake) { h.TrayProtocol = "tray-v1" }, code: "TRAY_PROTOCOL_MISMATCH"},
		{name: "build id", mutate: func(h *Handshake) { h.BuildID = "unexpected-build" }, code: "BUILD_ID_MISMATCH"},
		{name: "workspace", mutate: func(h *Handshake) { h.WorkspacePath = otherWS }, code: "WORKSPACE_MISMATCH"},
	}
	for _, tc := range cases {
		t.Run(tc.name, func(t *testing.T) {
			targetPort := pickFreePort(t)
			h := baseHandshake(ws, buildID, 6600)
			tc.mutate(h)
			startRawHTTPServer(t, targetPort, healthHandler(h))
			launcher := &memoryLauncher{graceful: true, buildID: buildID}
			m := newTestManager(targetPort, ws, buildID, launcher, 300*time.Millisecond)
			snap := m.EnsureStudio(context.Background())
			if snap.Mode != "owned" || !snap.Negotiated || snap.Port == targetPort {
				t.Fatalf("snapshot = %+v", snap)
			}
			if !strings.Contains(snap.NegotiationReason, tc.code) {
				t.Fatalf("reason %q missing code %s", snap.NegotiationReason, tc.code)
			}
			if res := m.StopOwned(context.Background()); !res.Owned || !res.GracefulExited {
				t.Fatalf("stop result = %+v", res)
			}
		})
	}
}

func TestEnsureStudioFailureStates(t *testing.T) {
	ws := t.TempDir()
	buildID := "fail-build"
	port := pickFreePort(t)

	launcher := &memoryLauncher{startErr: fmt.Errorf("python missing")}
	m := newTestManager(port, ws, buildID, launcher, 200*time.Millisecond)
	snap := m.EnsureStudio(context.Background())
	if snap.Mode != "failed" || snap.ErrorCode != "SPAWN_FAILED" || snap.Owned {
		t.Fatalf("spawn failure snapshot = %+v", snap)
	}

	// Child that exits before answering health should fail fast.
	hlauncher := &helperLauncher{mode: "exit_early", buildID: buildID}
	m2 := newTestManager(pickFreePort(t), ws, buildID, hlauncher, 200*time.Millisecond)
	snap2 := m2.EnsureStudio(context.Background())
	if snap2.Mode != "failed" || snap2.Owned {
		t.Fatalf("early exit snapshot = %+v", snap2)
	}
	if snap2.ErrorCode != "CHILD_EXITED_EARLY" && snap2.ErrorCode != "START_TIMEOUT" {
		t.Fatalf("early exit code = %s (%s)", snap2.ErrorCode, snap2.Error)
	}
}

func TestNegotiateFreePortAvoidsListedPorts(t *testing.T) {
	p1 := pickFreePort(t)
	p2, err := negotiateFreePort(p1)
	if err != nil {
		t.Fatalf("negotiateFreePort: %v", err)
	}
	if p2 <= 0 || p2 == p1 {
		t.Fatalf("negotiated port invalid: p1=%d p2=%d", p1, p2)
	}
	ln, err := net.Listen("tcp", fmt.Sprintf("127.0.0.1:%d", p2))
	if err != nil {
		t.Fatalf("negotiated port %d not bindable: %v", p2, err)
	}
	_ = ln.Close()
	if os.Getenv("TRAY_TEST_HELPER") != "" {
		t.Fatal("should run in parent test process")
	}
}
