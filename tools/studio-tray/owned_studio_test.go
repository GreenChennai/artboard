//go:build windows

package main

import (
	"bytes"
	"context"
	"encoding/json"
	"fmt"
	"io"
	"net"
	"net/http"
	"net/http/httptest"
	"path/filepath"
	"testing"
	"time"
)

// Exercise the launcher against the real Python server without a tray UI or browser.
func TestOwnedStudioRealShutdown(t *testing.T) {
	repo, err := filepath.Abs("../..")
	if err != nil {
		t.Fatal(err)
	}
	env := newDeliveryTestEnv(t)
	ws := env.ws
	fixture := createLongIdentityFixture(t, ws)
	env.deps.DragToken = ownerToken()
	srv := httptest.NewServer(newControlMux(env.deps))
	defer srv.Close()
	port := pickFreePort(t)
	trayPort := srv.Listener.Addr().(*net.TCPAddr).Port
	l := &execStudioLauncher{RepoRoot: repo, ExtraArgs: []string{"--archive", "", "--no-review-station", "--tray-port", fmt.Sprint(trayPort), "--index-path", filepath.Join(ws, ".index.json"), "--thumb-cache", filepath.Join(ws, ".thumbs")}}
	mgr := NewStudioManager(StudioManagerConfig{Launcher: l, RepoRoot: repo, WorkspaceRoot: ws, RequestedPort: port, TrayPort: trayPort, Expected: defaultExpectedIdentity(ws, computeBuildID(repo))})
	env.app.studio = mgr
	l.DragToken = env.deps.DragToken
	ctx := context.Background()
	defer mgr.StopOwned(ctx)
	s := mgr.EnsureStudio(ctx)
	if !s.Owned || s.Mode != "owned" {
		t.Fatalf("not owned: %+v", s)
	}
	url := fmt.Sprintf("http://127.0.0.1:%d/api/shutdown", s.Port)
	resp, err := newLoopbackHTTPClient(time.Second).Post(url, "application/json", nil)
	if err != nil {
		t.Fatal(err)
	}
	resp.Body.Close()
	if resp.StatusCode != http.StatusForbidden {
		t.Fatal(resp.StatusCode)
	}
	for _, tc := range []struct {
		revision int
		code     int
	}{{6, 409}, {7, 200}} {
		payload, _ := json.Marshal(map[string]any{"url": "/project/" + fixture.relSlash, "project_id": fixture.projectID, "artifact_id": fixture.artifactID, "revision": tc.revision, "format": "PNG"})
		r, err := newLoopbackHTTPClient(5*time.Second).Post(fmt.Sprintf("http://127.0.0.1:%d/api/export/tray-drag", s.Port), "application/json", bytes.NewReader(payload))
		if err != nil {
			t.Fatal(err)
		}
		b, _ := io.ReadAll(r.Body)
		r.Body.Close()
		t.Logf("drag revision=%d status=%d", tc.revision, r.StatusCode)
		if r.StatusCode != tc.code {
			t.Fatalf("unexpected response %s", b)
		}
	}
	if env.showCalls != 1 || env.clipCalls != 0 {
		t.Fatal("unexpected UI callbacks")
	}
	stopped := mgr.StopOwned(ctx)
	t.Logf("shutdown: %+v", stopped)
	if !stopped.GracefulExited || stopped.ForcedKill || stopped.ExitError != "" || len(stopped.GracefulAttempts) != 1 || stopped.GracefulAttempts[0] != "http_shutdown_200" {
		t.Fatal(stopped)
	}
	ln, err := net.Listen("tcp", fmt.Sprintf("127.0.0.1:%d", s.Port))
	if err != nil {
		t.Fatal(err)
	}
	ln.Close()
}
