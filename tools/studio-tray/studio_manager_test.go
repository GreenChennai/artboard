//go:build windows

package main

import (
	"context"
	"fmt"
	"net"
	"os"
	"path/filepath"
	"strconv"
	"strings"
	"testing"
	"time"
)

func TestExecChildGracefulHTTPShutdown(t *testing.T) {
	ws := t.TempDir()
	buildID := "helper-graceful"
	port := pickFreePort(t)
	launcher := &helperLauncher{mode: "graceful_http", buildID: buildID}
	m := newTestManager(port, ws, buildID, launcher, 3*time.Second)

	snap := m.EnsureStudio(context.Background())
	if snap.Mode != "owned" || !snap.Owned || snap.PID <= 0 || snap.Port != port {
		t.Fatalf("ensure snapshot = %+v", snap)
	}
	pid := snap.PID
	if !processAlive(pid) {
		t.Fatalf("owned helper child %d is not alive", pid)
	}

	res := m.StopOwned(context.Background())
	if !res.Owned || res.PID != pid || !res.GracefulExited || res.ForcedKill {
		t.Fatalf("stop result = %+v", res)
	}
	foundHTTP := false
	for _, a := range res.GracefulAttempts {
		if strings.HasPrefix(a, "http_shutdown_200") {
			foundHTTP = true
		}
	}
	if !foundHTTP {
		t.Fatalf("graceful attempts did not include HTTP 2xx: %v", res.GracefulAttempts)
	}
	if !waitProcessDead(pid, 3*time.Second) {
		t.Fatalf("owned child %d still alive after graceful stop", pid)
	}
	if ln, err := net.Listen("tcp", fmt.Sprintf("127.0.0.1:%d", port)); err != nil {
		t.Fatalf("port %d not released after stop: %v", port, err)
	} else {
		_ = ln.Close()
	}
	after := m.Snapshot()
	if after.Mode != "stopped" || after.Owned || after.LastShutdown == nil || !after.LastShutdown.GracefulExited {
		t.Fatalf("state after stop = %+v", after)
	}
}

func TestExecChildTimeoutForceKillsOwnedTree(t *testing.T) {
	ws := t.TempDir()
	buildID := "helper-force"
	port := pickFreePort(t)
	pidFile := filepath.Join(t.TempDir(), "grandchild.pid")
	launcher := &helperLauncher{
		mode:     "ignore_graceful",
		buildID:  buildID,
		extraEnv: []string{"TRAY_HELPER_GRANDCHILD_PIDFILE=" + pidFile},
	}
	m := newTestManager(port, ws, buildID, launcher, 450*time.Millisecond)

	snap := m.EnsureStudio(context.Background())
	if snap.Mode != "owned" || !snap.Owned || snap.PID <= 0 {
		t.Fatalf("ensure snapshot = %+v", snap)
	}
	childPID := snap.PID
	if !processAlive(childPID) {
		t.Fatalf("owned helper child %d not alive", childPID)
	}
	var grandPID int
	deadline := time.Now().Add(4 * time.Second)
	for {
		if data, err := os.ReadFile(pidFile); err == nil {
			if v, perr := strconv.Atoi(strings.TrimSpace(string(data))); perr == nil && v > 0 {
				grandPID = v
				break
			}
		}
		if time.Now().After(deadline) {
			t.Fatalf("grandchild pid file %s not written", pidFile)
		}
		time.Sleep(50 * time.Millisecond)
	}
	if !processAlive(grandPID) {
		t.Fatalf("grandchild %d should be alive before stop", grandPID)
	}

	start := time.Now()
	res := m.StopOwned(context.Background())
	elapsed := time.Since(start)
	if !res.Owned || res.PID != childPID {
		t.Fatalf("stop result = %+v", res)
	}
	if res.GracefulExited || !res.ForcedKill {
		t.Fatalf("expected timeout + forced kill tree, got %+v", res)
	}
	if elapsed < 400*time.Millisecond {
		t.Fatalf("stop returned after %s; expected graceful wait before force kill", elapsed)
	}
	if !waitProcessDead(childPID, 4*time.Second) {
		t.Fatalf("owned child %d still alive after forced kill", childPID)
	}
	if !waitProcessDead(grandPID, 4*time.Second) {
		t.Fatalf("grandchild %d still alive after forced process-tree kill", grandPID)
	}
	if ln, err := net.Listen("tcp", fmt.Sprintf("127.0.0.1:%d", port)); err != nil {
		t.Fatalf("port %d not released after forced kill: %v", port, err)
	} else {
		_ = ln.Close()
	}
}

func TestStopOwnedDoesNotKillBorrowedExternalService(t *testing.T) {
	ws := t.TempDir()
	buildID := "borrow-keep"
	port := pickFreePort(t)
	startRawHTTPServer(t, port, healthHandler(baseHandshake(ws, buildID, 9191)))
	launcher := &memoryLauncher{graceful: true, buildID: buildID}
	m := newTestManager(port, ws, buildID, launcher, 200*time.Millisecond)

	snap := m.EnsureStudio(context.Background())
	if snap.Mode != "reused" || snap.Owned {
		t.Fatalf("snapshot = %+v", snap)
	}
	res := m.StopOwned(context.Background())
	if res.Owned || !res.BorrowedKept || res.PID != 9191 {
		t.Fatalf("stop result = %+v", res)
	}
	launcher.mu.Lock()
	calls := len(launcher.calls)
	launcher.mu.Unlock()
	if calls != 0 {
		t.Fatalf("borrowed stop must not start/stop own child; launcher calls=%d", calls)
	}
	pr := ProbeStudio(port, defaultExpectedIdentity(ws, buildID), 400*time.Millisecond)
	if pr.Status != probeMatched {
		t.Fatalf("borrowed service stopped or unhealthy: %+v", pr)
	}
}

func TestSingleInstanceMutexDuplicateDetection(t *testing.T) {
	name := fmt.Sprintf(`Local\ArtboardStudioTrayUnit_%d_%d`, os.Getpid(), time.Now().UnixNano())
	h1, dup1, err := acquireSingleInstanceMutex(name)
	if err != nil {
		t.Fatalf("first acquire: %v", err)
	}
	if dup1 {
		t.Fatal("first acquire reported duplicate")
	}
	h2, dup2, err := acquireSingleInstanceMutex(name)
	if err != nil {
		t.Fatalf("second acquire: %v", err)
	}
	if !dup2 {
		t.Fatal("second acquire did not detect duplicate")
	}
	closeHandle(h2)
	closeHandle(h1)
	h3, dup3, err := acquireSingleInstanceMutex(name)
	if err != nil {
		t.Fatalf("third acquire: %v", err)
	}
	if dup3 {
		t.Fatal("third acquire after close should not be duplicate")
	}
	closeHandle(h3)
}
