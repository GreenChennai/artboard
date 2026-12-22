//go:build windows

package main

import (
	"encoding/json"
	"net/http"
	"net/http/httptest"
	"testing"
	"time"
)

func TestControlHealthEndpointExposesHandshakeLifecycle(t *testing.T) {
	stamp := time.Now()
	a := &AppState{
		repoRoot:            `D:\Github\artboard`,
		workspaceRoot:       `C:\work\隔离 工作区`,
		trayPort:            18891,
		requestedStudioPort: 18890,
		buildID:             "build-test-xyz",
		expected:            defaultExpectedIdentity(`C:\work\隔离 工作区`, "build-test-xyz"),
		receipts:            newReceiptStore(),
		startedAt:           stamp,
		uiScale:             1,
		shutdownCh:          make(chan struct{}),
	}
	mgr := &StudioManager{
		cfg: StudioManagerConfig{RequestedPort: 18890, TrayPort: 18891},
		state: StudioSnapshot{
			Mode:              "owned",
			Port:              18895,
			RequestedPort:     18890,
			Negotiated:        true,
			NegotiationReason: "requested port 18890 not reusable (unrelated)",
			Owned:             true,
			PID:               5555,
			Handshake:         baseHandshake(`C:\work\隔离 工作区`, "build-test-xyz", 5555),
		},
	}
	a.studio = mgr
	shutdownCalled := 0
	quitCalled := 0
	activated := 0
	deps := ControlDeps{
		ShutdownToken: "test-secret",
		App:           a,
		PID:           1234,
		Activate: func() int {
			activated++
			return a.bumpActivation()
		},
		Shutdown: func() ShutdownResult {
			shutdownCalled++
			return ShutdownResult{Owned: true, PID: 5555, Port: 18895, GracefulExited: true}
		},
		RequestQuit: func() { quitCalled++ },
	}
	mux := newControlMux(deps)

	rec := httptest.NewRecorder()
	mux.ServeHTTP(rec, httptest.NewRequest(http.MethodGet, "/health", nil))
	if rec.Code != http.StatusOK {
		t.Fatalf("health HTTP %d", rec.Code)
	}
	var health healthResponse
	if err := json.Unmarshal(rec.Body.Bytes(), &health); err != nil {
		t.Fatalf("decode health: %v", err)
	}
	if !health.OK || health.Service != serviceTray || health.Version != ProductVersion ||
		health.ProductVersion != ProductVersion || health.APIVersion != APIProtocol ||
		health.TrayVersion != TrayProtocol || health.BuildID != "build-test-xyz" ||
		health.PID != 1234 || health.TrayPort != 18891 {
		t.Fatalf("health identity fields = %+v", health)
	}
	if !health.StudioOnline || !health.StudioOwned || health.StudioPort != 18895 ||
		health.StudioRequestedPort != 18890 || !health.StudioNegotiated ||
		health.StudioPID != 5555 || health.StudioURL != "http://127.0.0.1:18895/" ||
		health.WorkspacePath != `C:\work\隔离 工作区` {
		t.Fatalf("health studio lifecycle = %+v", health)
	}
	if health.StudioHandshake == nil || health.StudioHandshake.TrayProtocol != TrayProtocol || health.StudioHandshake.BuildID != "build-test-xyz" {
		t.Fatalf("health studio handshake = %+v", health.StudioHandshake)
	}

	rec = httptest.NewRecorder()
	mux.ServeHTTP(rec, httptest.NewRequest(http.MethodGet, "/api/studio-endpoint", nil))
	if rec.Code != http.StatusOK {
		t.Fatalf("studio-endpoint HTTP %d", rec.Code)
	}
	var ep map[string]any
	if err := json.Unmarshal(rec.Body.Bytes(), &ep); err != nil {
		t.Fatal(err)
	}
	if ep["studio_port"].(float64) != 18895 || ep["negotiated"].(bool) != true || ep["studio_owned"].(bool) != true {
		t.Fatalf("studio endpoint = %+v", ep)
	}

	for i := 1; i <= 2; i++ {
		rec = httptest.NewRecorder()
		mux.ServeHTTP(rec, httptest.NewRequest(http.MethodPost, "/activate", nil))
		if rec.Code != http.StatusOK {
			t.Fatalf("activate HTTP %d", rec.Code)
		}
		var act map[string]any
		if err := json.Unmarshal(rec.Body.Bytes(), &act); err != nil {
			t.Fatal(err)
		}
		if act["activated"].(bool) != true || int(act["activation_count"].(float64)) != i {
			t.Fatalf("activate response = %+v", act)
		}
	}
	if activated != 2 || a.activationSnapshot() != 2 {
		t.Fatalf("activation counters: activated=%d app=%d", activated, a.activationSnapshot())
	}
	rec = httptest.NewRecorder()
	mux.ServeHTTP(rec, httptest.NewRequest(http.MethodGet, "/health", nil))
	if err := json.Unmarshal(rec.Body.Bytes(), &health); err != nil {
		t.Fatal(err)
	}
	if health.ActivationCount != 2 || health.DuplicateLaunchCount != 2 {
		t.Fatalf("health activation_count = %d/%d", health.ActivationCount, health.DuplicateLaunchCount)
	}

	rec = httptest.NewRecorder()
	mux.ServeHTTP(rec, httptest.NewRequest(http.MethodPost, "/shutdown", nil))
	if rec.Code != http.StatusForbidden || shutdownCalled != 0 || quitCalled != 0 {
		t.Fatal("anonymous shutdown")
	}
	rec = httptest.NewRecorder()
	req := httptest.NewRequest(http.MethodPost, "/shutdown", nil)
	req.Header.Set("Authorization", "Bearer test-secret")
	mux.ServeHTTP(rec, req)
	if rec.Code != http.StatusOK {
		t.Fatalf("shutdown HTTP %d", rec.Code)
	}
	var shut map[string]json.RawMessage
	if err := json.Unmarshal(rec.Body.Bytes(), &shut); err != nil {
		t.Fatal(err)
	}
	var sr ShutdownResult
	if err := json.Unmarshal(shut["shutdown"], &sr); err != nil {
		t.Fatal(err)
	}
	if !sr.Owned || !sr.GracefulExited || shutdownCalled != 1 || quitCalled != 1 {
		t.Fatalf("shutdown result=%+v called=%d quit=%d", sr, shutdownCalled, quitCalled)
	}
}

func TestControlServerRejectsBadMethodsAndUnknownRoutes(t *testing.T) {
	env := newDeliveryTestEnv(t)
	for _, tc := range []struct {
		method string
		path   string
		want   int
	}{
		{http.MethodGet, "/show-drag", http.StatusMethodNotAllowed},
		{http.MethodPost, "/health", http.StatusMethodNotAllowed},
		{http.MethodPost, "/receipt", http.StatusMethodNotAllowed},
		{http.MethodGet, "/activate", http.StatusMethodNotAllowed},
		{http.MethodGet, "/shutdown", http.StatusMethodNotAllowed},
		{http.MethodGet, "/nope", http.StatusNotFound},
	} {
		rec := httptest.NewRecorder()
		env.mux.ServeHTTP(rec, httptest.NewRequest(tc.method, tc.path, nil))
		if rec.Code != tc.want {
			t.Fatalf("%s %s -> HTTP %d want %d", tc.method, tc.path, rec.Code, tc.want)
		}
	}
}
