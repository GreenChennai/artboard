//go:build windows

package main

import (
	"bytes"
	"encoding/json"
	"fmt"
	"net/http"
	"net/http/httptest"
	"os"
	"path/filepath"
	"strings"
	"sync"
	"testing"
	"time"
)

type deliveryTestEnv struct {
	t          *testing.T
	ws         string
	app        *AppState
	deps       ControlDeps
	mux        *http.ServeMux
	mu         sync.Mutex
	showCalls  int
	clipCalls  int
	showResult bool
	showDetail string
	showSeen   *ValidatedFile
	clipFunc   func(string) clipboardCopyResult
}

func newDeliveryTestEnv(t *testing.T) *deliveryTestEnv {
	t.Helper()
	ws := t.TempDir()
	a := &AppState{
		receipts:   newReceiptStore(),
		validator:  &IdentityValidator{WorkspaceRoot: ws},
		shutdownCh: make(chan struct{}),
		startedAt:  time.Now(),
		uiScale:    1,
	}
	env := &deliveryTestEnv{
		t:          t,
		ws:         ws,
		app:        a,
		showResult: true,
	}
	env.deps = ControlDeps{
		App: a,
		ShowWindow: func(v *ValidatedFile) (bool, string) {
			env.mu.Lock()
			defer env.mu.Unlock()
			env.showCalls++
			c := *v
			env.showSeen = &c
			return env.showResult, env.showDetail
		},
		RefreshUI: func() {},
		CopyClipboard: func(p string) clipboardCopyResult {
			env.mu.Lock()
			env.clipCalls++
			fn := env.clipFunc
			env.mu.Unlock()
			if fn != nil {
				return fn(p)
			}
			return clipboardCopyResult{OK: true, Status: statusClipboardCopied, Verified: true, Paths: []string{p}}
		},
	}
	env.mux = newControlMux(env.deps)
	return env
}

func (e *deliveryTestEnv) post(path string, payload any) (int, []byte) {
	e.t.Helper()
	var body []byte
	switch v := payload.(type) {
	case []byte:
		body = v
	case string:
		body = []byte(v)
	default:
		var err error
		body, err = json.Marshal(payload)
		if err != nil {
			e.t.Fatalf("marshal payload: %v", err)
		}
	}
	req := httptest.NewRequest(http.MethodPost, path, bytes.NewReader(body))
	req.Header.Set("Content-Type", "application/json")
	rec := httptest.NewRecorder()
	e.mux.ServeHTTP(rec, req)
	return rec.Code, rec.Body.Bytes()
}

func (e *deliveryTestEnv) get(path string) (int, []byte) {
	e.t.Helper()
	req := httptest.NewRequest(http.MethodGet, path, nil)
	rec := httptest.NewRecorder()
	e.mux.ServeHTTP(rec, req)
	return rec.Code, rec.Body.Bytes()
}

func (e *deliveryTestEnv) showCount() int {
	e.mu.Lock()
	defer e.mu.Unlock()
	return e.showCalls
}

func (e *deliveryTestEnv) clipCount() int {
	e.mu.Lock()
	defer e.mu.Unlock()
	return e.clipCalls
}

type identityFixture struct {
	projectID  string
	artifactID string
	relSlash   string
	absPath    string
	data       []byte
	projectDir string
}

func createLongIdentityFixture(t *testing.T, ws string) identityFixture {
	t.Helper()
	projectID := "proj_0123456789ab"
	projectDir := filepath.Join(ws, "项目 一 茶会 主视觉")
	segs := []string{
		"导出 成品",
		"茶会 主视觉 设计 终稿 高清 无水印 多语言 版本",
	}
	for i := 0; i < 12; i++ {
		segs = append(segs, fmt.Sprintf("层级 目录 %02d 中文 空格 长路径", i))
	}
	for len(filepath.Join(append([]string{projectDir}, append(segs, "临时 占位 文件 名称 测试 长路径.png")...)...)) <= 275 {
		segs = append(segs, fmt.Sprintf("延伸 层级 %02d 长路径 中文 空格", len(segs)))
	}
	segs = append(segs, "茶会 主视觉 最终 成品 带空格 中文 长文件名.png")
	rel := filepath.Join(segs...)
	absPath := filepath.Join(projectDir, rel)
	data := writeMinimalPNG(t, absPath, []byte("delivery-fixture-payload-中文-空格"))
	relSlash := filepath.ToSlash(rel)
	relKey := normalizeRelKey(relSlash)
	artifactID := deriveArtifactID(projectID, relKey)
	meta := map[string]any{
		"project_id": projectID,
		"revision":   7,
		"artifacts": []map[string]any{{
			"artifact_id":         artifactID,
			"project_id":          projectID,
			"name":                filepath.Base(absPath),
			"rel_path":            relSlash,
			"format":              "PNG",
			"render_revision":     7,
			"source_revision":     7,
			"size_bytes":          len(data),
			"sha256":              sha256Hex(data),
			"verification_status": "approved",
		}},
	}
	raw, _ := json.MarshalIndent(meta, "", "  ")
	if err := os.WriteFile(filepath.Join(projectDir, "project.json"), raw, 0o644); err != nil {
		t.Fatalf("write project.json: %v", err)
	}
	fi, err := os.Stat(absPath)
	if err != nil {
		t.Fatalf("stat long fixture: %v", err)
	}
	if fi.Size() != int64(len(data)) {
		t.Fatalf("fixture size mismatch")
	}
	if len(absPath) <= 260 {
		t.Fatalf("fixture path not long enough: %d chars", len(absPath))
	}
	if !strings.Contains(absPath, " ") || !strings.Contains(absPath, "茶会") {
		t.Fatalf("fixture path must contain Chinese and spaces: %s", absPath)
	}
	return identityFixture{
		projectID:  projectID,
		artifactID: artifactID,
		relSlash:   relSlash,
		absPath:    absPath,
		data:       data,
		projectDir: projectDir,
	}
}

func TestDecodeShowDragRequestFlexibleFields(t *testing.T) {
	id, copyClip, verr := decodeShowDragRequest([]byte(`{
		"file_path":"C:\\tmp\\a b 中文.png",
		"project_id":"proj_0123456789ab",
		"artifact_id":"art_0123456789ab",
		"revision":"7",
		"format":"png",
		"title":"茶会 主视觉",
		"copy_to_clipboard":false
	}`))
	if verr != nil {
		t.Fatalf("decode valid: %v", verr)
	}
	if id.FilePath != `C:\tmp\a b 中文.png` || id.ProjectID != "proj_0123456789ab" ||
		id.ArtifactID != "art_0123456789ab" || id.Revision == nil || *id.Revision != 7 ||
		id.Format != "png" || id.Title != "茶会 主视觉" || copyClip {
		t.Fatalf("decoded identity = %+v copy=%v", id, copyClip)
	}

	legacy, copyClip2, verr := decodeShowDragRequest([]byte(`{"path":"C:\\tmp\\legacy 文件.png","name":"legacy 文件.png"}`))
	if verr != nil {
		t.Fatalf("decode legacy: %v", verr)
	}
	if legacy.FilePath != `C:\tmp\legacy 文件.png` || legacy.Title != "legacy 文件.png" || legacy.Revision != nil || !copyClip2 {
		t.Fatalf("legacy identity = %+v copy=%v", legacy, copyClip2)
	}

	if _, _, verr := decodeShowDragRequest([]byte(`{"file_path":"x.png","revision":"abc"}`)); verr == nil || verr.Code != "INVALID_REVISION" {
		t.Fatalf("invalid revision should fail INVALID_REVISION, got %v", verr)
	}
	if _, _, verr := decodeShowDragRequest([]byte(`{not-json`)); verr == nil || verr.Code != "INVALID_JSON" {
		t.Fatalf("invalid JSON should fail INVALID_JSON, got %v", verr)
	}
}

func TestShowDragRejectsMissingFileAndRecordsFailure(t *testing.T) {
	env := newDeliveryTestEnv(t)
	missing := filepath.Join(env.ws, "不存在 目录", "missing 中文.png")
	code, body := env.post("/show-drag", map[string]any{"file_path": missing})
	if code != http.StatusBadRequest {
		t.Fatalf("HTTP %d body=%s", code, body)
	}
	var er errorResponse
	if err := json.Unmarshal(body, &er); err != nil {
		t.Fatalf("decode error response: %v body=%s", err, body)
	}
	if er.OK || er.Status != statusFailed || er.ErrorCode != "FILE_NOT_FOUND" {
		t.Fatalf("error response = %+v", er)
	}
	if env.showCount() != 0 || env.clipCount() != 0 {
		t.Fatalf("rejected request must not show window or copy; show=%d clip=%d", env.showCount(), env.clipCount())
	}

	// Missing file_path entirely.
	code2, body2 := env.post("/show-drag", map[string]any{"title": "无路径"})
	if code2 != http.StatusBadRequest || !strings.Contains(string(body2), "MISSING_FILE_PATH") {
		t.Fatalf("missing file_path response: HTTP %d body=%s", code2, body2)
	}

	// Create a valid receipt first, then reject a missing file and verify
	// /receipt truthfully reports the rejected state.
	valid := filepath.Join(env.ws, "ok 文件.png")
	writeMinimalPNG(t, valid, []byte("ok"))
	code3, body3 := env.post("/show-drag", map[string]any{"file_path": valid})
	if code3 != http.StatusOK {
		t.Fatalf("valid request failed: HTTP %d body=%s", code3, body3)
	}
	code4, _ := env.post("/show-drag", map[string]any{"file_path": missing})
	if code4 != http.StatusBadRequest {
		t.Fatalf("second missing file HTTP %d", code4)
	}
	rc, rbody := env.get("/receipt")
	if rc != http.StatusOK {
		t.Fatalf("GET /receipt HTTP %d", rc)
	}
	var receipt Receipt
	if err := json.Unmarshal(rbody, &receipt); err != nil {
		t.Fatalf("decode receipt: %v", err)
	}
	if receipt.OK || receipt.Status != statusFailed || receipt.ErrorCode != "FILE_NOT_FOUND" {
		t.Fatalf("receipt after rejection = %+v", receipt)
	}
	if len(receipt.Events) == 0 || receipt.Events[len(receipt.Events)-1].Status != statusFailed {
		t.Fatalf("receipt events missing failed: %+v", receipt.Events)
	}
}

func TestShowDragRejectsDirectoryAndFormatMismatch(t *testing.T) {
	env := newDeliveryTestEnv(t)
	dir := filepath.Join(env.ws, "a directory")
	if err := os.MkdirAll(dir, 0o755); err != nil {
		t.Fatal(err)
	}
	code, body := env.post("/show-drag", map[string]any{"file_path": dir})
	if code != http.StatusBadRequest || !strings.Contains(string(body), "FILE_NOT_REGULAR") {
		t.Fatalf("directory rejection: HTTP %d body=%s", code, body)
	}

	// .png extension with JPEG magic content -> content/format mismatch.
	bad := filepath.Join(env.ws, "伪装 图片.png")
	if err := os.WriteFile(bad, []byte{0xFF, 0xD8, 0xFF, 0xE0, 0x00, 0x10, 'J', 'F', 'I', 'F'}, 0o644); err != nil {
		t.Fatal(err)
	}
	code, body = env.post("/show-drag", map[string]any{"file_path": bad, "format": "PNG"})
	if code != http.StatusBadRequest || !strings.Contains(string(body), "FORMAT_MISMATCH") {
		t.Fatalf("magic mismatch rejection: HTTP %d body=%s", code, body)
	}

	good := filepath.Join(env.ws, "正常 图片.png")
	writeMinimalPNG(t, good, []byte("valid"))
	code, body = env.post("/show-drag", map[string]any{"file_path": good, "format": "JPG"})
	if code != http.StatusBadRequest || !strings.Contains(string(body), "FORMAT_MISMATCH") {
		t.Fatalf("supplied format mismatch rejection: HTTP %d body=%s", code, body)
	}
	code, body = env.post("/show-drag", map[string]any{"file_path": good, "format": "WEBP"})
	if code != http.StatusBadRequest || !strings.Contains(string(body), "INVALID_FORMAT") {
		t.Fatalf("invalid supplied format rejection: HTTP %d body=%s", code, body)
	}
	if env.showCount() != 0 || env.clipCount() != 0 {
		t.Fatalf("rejected requests must not show/copy")
	}
}

func TestShowDragValidIdentityLongChineseSpacePath(t *testing.T) {
	env := newDeliveryTestEnv(t)
	fixture := createLongIdentityFixture(t, env.ws)
	env.mu.Lock()
	env.showDetail = "shown in test"
	env.mu.Unlock()

	payload := map[string]any{
		"file_path":   fixture.absPath,
		"project_id":  fixture.projectID,
		"artifact_id": fixture.artifactID,
		"revision":    7,
		"format":      "PNG",
		"title":       "茶会 主视觉 · 长路径 空格",
	}
	code, body := env.post("/show-drag", payload)
	if code != http.StatusOK {
		t.Fatalf("HTTP %d body=%s", code, body)
	}
	var receipt Receipt
	if err := json.Unmarshal(body, &receipt); err != nil {
		t.Fatalf("decode receipt: %v body=%s", err, body)
	}
	if !receipt.OK || receipt.Status != statusClipboardCopied {
		t.Fatalf("receipt status: ok=%v status=%s error=%s/%s events=%+v", receipt.OK, receipt.Status, receipt.ErrorCode, receipt.Error, receipt.Events)
	}
	if !receipt.WindowShown || !receipt.Clipboard.Requested || !receipt.Clipboard.OK || receipt.Clipboard.Status != statusClipboardCopied || !receipt.Clipboard.Verified {
		t.Fatalf("receipt window/clipboard = %+v / %+v", receipt.WindowShown, receipt.Clipboard)
	}
	if len(receipt.Clipboard.Paths) != 1 || receipt.Clipboard.Paths[0] != fixture.absPath {
		t.Fatalf("clipboard paths = %v want %s", receipt.Clipboard.Paths, fixture.absPath)
	}
	if receipt.Identity.FilePath != fixture.absPath || receipt.Identity.ProjectID != fixture.projectID ||
		receipt.Identity.ArtifactID != fixture.artifactID || receipt.Identity.Revision == nil || *receipt.Identity.Revision != 7 ||
		receipt.Identity.Format != "PNG" || receipt.Identity.Title != "茶会 主视觉 · 长路径 空格" {
		t.Fatalf("receipt identity = %+v", receipt.Identity)
	}
	if receipt.File == nil || receipt.File.Path != fixture.absPath || receipt.File.Name != filepath.Base(fixture.absPath) ||
		receipt.File.Format != "PNG" || receipt.File.SizeBytes != int64(len(fixture.data)) ||
		receipt.File.SHA256 != sha256Hex(fixture.data) || !receipt.File.Readable {
		t.Fatalf("receipt file = %+v", receipt.File)
	}
	var eventStatuses []string
	for _, ev := range receipt.Events {
		eventStatuses = append(eventStatuses, ev.Status)
	}
	if strings.Join(eventStatuses, ",") != "window_shown,clipboard_copied" {
		t.Fatalf("event statuses = %v", eventStatuses)
	}
	if receipt.Drag.Status != statusPending || receipt.Drag.Attempted {
		t.Fatalf("drag should still be pending pre-drag: %+v", receipt.Drag)
	}

	env.mu.Lock()
	seen := env.showSeen
	env.mu.Unlock()
	if seen == nil || seen.Snapshot.Path != fixture.absPath || seen.Title != "茶会 主视觉 · 长路径 空格" {
		t.Fatalf("ShowWindow saw %+v", seen)
	}

	// GET /receipt returns the same receipt.
	rc, rbody := env.get("/receipt")
	if rc != http.StatusOK {
		t.Fatalf("GET /receipt HTTP %d", rc)
	}
	var got Receipt
	if err := json.Unmarshal(rbody, &got); err != nil {
		t.Fatalf("decode receipt GET: %v", err)
	}
	if got.ReceiptID != receipt.ReceiptID || got.Status != receipt.Status {
		t.Fatalf("receipt GET mismatch: %+v vs %+v", got, receipt)
	}
}

func TestShowDragIdentityMismatchesRejected(t *testing.T) {
	env := newDeliveryTestEnv(t)
	fixture := createLongIdentityFixture(t, env.ws)
	base := map[string]any{
		"file_path":   fixture.absPath,
		"project_id":  fixture.projectID,
		"artifact_id": fixture.artifactID,
		"revision":    7,
		"format":      "PNG",
		"title":       "茶会",
	}
	with := func(mut func(map[string]any)) map[string]any {
		m := map[string]any{}
		for k, v := range base {
			m[k] = v
		}
		mut(m)
		return m
	}
	cases := []struct {
		name string
		body map[string]any
		code string
	}{
		{name: "invalid project id", body: with(func(m map[string]any) { m["project_id"] = "proj_bad" }), code: "INVALID_PROJECT_ID"},
		{name: "project id mismatch", body: with(func(m map[string]any) { m["project_id"] = "proj_ffffffffffff" }), code: "PROJECT_ID_MISMATCH"},
		{name: "invalid artifact id", body: with(func(m map[string]any) { m["artifact_id"] = "art_bad" }), code: "INVALID_ARTIFACT_ID"},
		{name: "artifact id mismatch", body: with(func(m map[string]any) { m["artifact_id"] = "art_000000000000" }), code: "ARTIFACT_ID_MISMATCH"},
		{name: "revision mismatch", body: with(func(m map[string]any) { m["revision"] = 99 }), code: "REVISION_MISMATCH"},
	}
	for _, tc := range cases {
		t.Run(tc.name, func(t *testing.T) {
			code, body := env.post("/show-drag", tc.body)
			if code != http.StatusBadRequest {
				t.Fatalf("HTTP %d body=%s", code, body)
			}
			var er errorResponse
			if err := json.Unmarshal(body, &er); err != nil {
				t.Fatalf("decode: %v body=%s", err, body)
			}
			if er.OK || er.Status != statusFailed || er.ErrorCode != tc.code {
				t.Fatalf("error = %+v want code %s", er, tc.code)
			}
		})
	}
	if env.showCount() != 0 || env.clipCount() != 0 {
		t.Fatalf("mismatched identity must not be delivered")
	}
}

func TestShowDragLegacyPathAndClipboardSkipped(t *testing.T) {
	env := newDeliveryTestEnv(t)
	path := filepath.Join(env.ws, "旧版 调用 文件.png")
	writeMinimalPNG(t, path, []byte("legacy"))
	code, body := env.post("/show-drag", map[string]any{"path": path, "name": "旧版 调用 文件.png"})
	if code != http.StatusOK {
		t.Fatalf("legacy HTTP %d body=%s", code, body)
	}
	var r Receipt
	if err := json.Unmarshal(body, &r); err != nil {
		t.Fatal(err)
	}
	if !r.OK || r.Status != statusClipboardCopied || r.Title != "旧版 调用 文件.png" || r.Identity.Format != "PNG" {
		t.Fatalf("legacy receipt = %+v", r)
	}

	// copy_to_clipboard=false should only report window_shown.
	path2 := filepath.Join(env.ws, "仅显示 不复制.png")
	writeMinimalPNG(t, path2, []byte("no-copy"))
	env.mu.Lock()
	env.clipCalls = 0
	env.mu.Unlock()
	code, body = env.post("/show-drag", map[string]any{"file_path": path2, "copy_to_clipboard": false})
	if code != http.StatusOK {
		t.Fatalf("no-copy HTTP %d body=%s", code, body)
	}
	var r2 Receipt
	if err := json.Unmarshal(body, &r2); err != nil {
		t.Fatal(err)
	}
	if !r2.OK || r2.Status != statusWindowShown || !r2.WindowShown || r2.Clipboard.Requested || r2.Clipboard.Status != "skipped" {
		t.Fatalf("no-copy receipt = %+v clipboard=%+v", r2, r2.Clipboard)
	}
	if env.clipCount() != 0 {
		t.Fatalf("clipboard should not be called when copy_to_clipboard=false")
	}
}

func TestShowDragClipboardFailureIsTruthful(t *testing.T) {
	env := newDeliveryTestEnv(t)
	path := filepath.Join(env.ws, "剪贴板 失败.png")
	writeMinimalPNG(t, path, []byte("clip-fail"))
	env.mu.Lock()
	env.clipFunc = func(string) clipboardCopyResult {
		return clipboardCopyResult{
			OK:         false,
			Status:     statusFailed,
			Win32Error: 5,
			ErrorCode:  "OPEN_CLIPBOARD_FAILED",
			Error:      "OpenClipboard failed (win32_error=5)",
		}
	}
	env.mu.Unlock()
	code, body := env.post("/show-drag", map[string]any{"file_path": path, "title": "剪贴板失败测试"})
	if code != http.StatusOK {
		t.Fatalf("HTTP %d body=%s", code, body)
	}
	var r Receipt
	if err := json.Unmarshal(body, &r); err != nil {
		t.Fatal(err)
	}
	if r.OK || r.Status != statusFailed {
		t.Fatalf("clipboard failure must not report success: ok=%v status=%s", r.OK, r.Status)
	}
	if !r.WindowShown {
		t.Fatalf("window_shown should remain true independently: %+v", r)
	}
	if r.Clipboard.OK || r.Clipboard.Status != statusFailed || r.Clipboard.Win32Error != 5 ||
		r.Clipboard.ErrorCode != "OPEN_CLIPBOARD_FAILED" || r.Clipboard.Verified {
		t.Fatalf("clipboard receipt = %+v", r.Clipboard)
	}
	if r.ErrorCode != "OPEN_CLIPBOARD_FAILED" || r.Win32Error != 5 {
		t.Fatalf("top-level failure detail = code=%s win32=%d error=%s", r.ErrorCode, r.Win32Error, r.Error)
	}
	var statuses []string
	for _, ev := range r.Events {
		statuses = append(statuses, ev.Status)
	}
	if strings.Join(statuses, ",") != "window_shown,failed" {
		t.Fatalf("event statuses = %v", statuses)
	}
	if strings.Contains(string(body), `"status":"clipboard_copied"`) {
		t.Fatalf("response falsely claims clipboard_copied: %s", body)
	}
}

func TestShowDragWindowFailureIsTruthful(t *testing.T) {
	env := newDeliveryTestEnv(t)
	path := filepath.Join(env.ws, "窗口 失败.png")
	writeMinimalPNG(t, path, []byte("win-fail"))
	env.mu.Lock()
	env.showResult = false
	env.showDetail = "mini window could not be displayed"
	env.mu.Unlock()
	code, body := env.post("/show-drag", map[string]any{"file_path": path})
	if code != http.StatusOK {
		t.Fatalf("HTTP %d body=%s", code, body)
	}
	var r Receipt
	if err := json.Unmarshal(body, &r); err != nil {
		t.Fatal(err)
	}
	if r.OK || r.Status != statusFailed || r.WindowShown || r.ErrorCode != "WINDOW_SHOW_FAILED" {
		t.Fatalf("window failure receipt = %+v", r)
	}
	if !r.Clipboard.OK || r.Clipboard.Status != statusClipboardCopied {
		t.Fatalf("clipboard outcome should still be recorded truthfully: %+v", r.Clipboard)
	}
}

func TestClassifyDragResultStateMachine(t *testing.T) {
	cases := []struct {
		name         string
		hr           int32
		effect       uint32
		wantStatus   string
		wantErrCode  string
		wantEffectNm string
	}{
		{
			name:         "S_DROP + COPY -> accepted",
			hr:           hresultInt32(DRAGDROP_S_DROP),
			effect:       DROPEFFECT_COPY,
			wantStatus:   statusDropAccepted,
			wantEffectNm: "COPY",
		},
		{
			name:         "S_DROP + NONE -> cancelled",
			hr:           hresultInt32(DRAGDROP_S_DROP),
			effect:       DROPEFFECT_NONE,
			wantStatus:   statusDropCancelled,
			wantErrCode:  "EFFECT_NONE",
			wantEffectNm: "NONE",
		},
		{
			name:         "S_CANCEL -> cancelled",
			hr:           hresultInt32(DRAGDROP_S_CANCEL),
			effect:       DROPEFFECT_NONE,
			wantStatus:   statusDropCancelled,
			wantErrCode:  "CANCELLED_BY_USER",
			wantEffectNm: "NONE",
		},
		{
			name:         "S_CANCEL with COPY effect still cancelled",
			hr:           hresultInt32(DRAGDROP_S_CANCEL),
			effect:       DROPEFFECT_COPY,
			wantStatus:   statusDropCancelled,
			wantErrCode:  "CANCELLED_BY_USER",
			wantEffectNm: "COPY",
		},
		{
			name:         "error HRESULT -> failed",
			hr:           hresultInt32(E_FAIL),
			effect:       DROPEFFECT_NONE,
			wantStatus:   statusFailed,
			wantErrCode:  "HRESULT_ERROR",
			wantEffectNm: "NONE",
		},
		{
			name:         "unexpected S_OK -> failed",
			hr:           hresultInt32(S_OK),
			effect:       DROPEFFECT_COPY,
			wantStatus:   statusFailed,
			wantErrCode:  "UNEXPECTED_HRESULT",
			wantEffectNm: "COPY",
		},
	}
	for _, tc := range cases {
		t.Run(tc.name, func(t *testing.T) {
			out := classifyDragResult(tc.hr, tc.effect)
			if out.Status != tc.wantStatus {
				t.Fatalf("status=%s want %s (out=%+v)", out.Status, tc.wantStatus, out)
			}
			if tc.wantErrCode != "" && out.ErrorCode != tc.wantErrCode {
				t.Fatalf("error_code=%s want %s", out.ErrorCode, tc.wantErrCode)
			}
			if out.EffectName != tc.wantEffectNm {
				t.Fatalf("effect name=%s want %s", out.EffectName, tc.wantEffectNm)
			}
			if out.HRESULTText != fmt.Sprintf("0x%08X", uint32(tc.hr)) {
				t.Fatalf("hresult text=%s", out.HRESULTText)
			}
		})
	}
}

func TestReceiptDragCancelledNeverSuccess(t *testing.T) {
	store := newReceiptStore()
	ident := FileIdentity{FilePath: `C:\tmp\a b 中文.png`, Format: "PNG"}
	store.Begin(ident, &FileSnapshot{Path: ident.FilePath, Name: "a b 中文.png", SizeBytes: 10, Format: "PNG"}, "a b 中文.png")
	store.RecordWindowShown(true, "shown")
	store.RecordClipboard(clipboardCopyResult{OK: true, Status: statusClipboardCopied, Verified: true, Paths: []string{ident.FilePath}})

	cancelled := classifyDragResult(hresultInt32(DRAGDROP_S_CANCEL), DROPEFFECT_NONE)
	r := store.RecordDrag(cancelled)
	if r.Status != statusDropCancelled || r.OK {
		t.Fatalf("cancelled receipt must not succeed: status=%s ok=%v", r.Status, r.OK)
	}
	if r.Drag.Status != statusDropCancelled || r.Drag.ErrorCode != "CANCELLED_BY_USER" || r.Drag.HRESULTText != "0x00040101" {
		t.Fatalf("cancelled drag receipt = %+v", r.Drag)
	}
	if r.Events[len(r.Events)-1].Status != statusDropCancelled {
		t.Fatalf("last event = %+v", r.Events)
	}

	accepted := classifyDragResult(hresultInt32(DRAGDROP_S_DROP), DROPEFFECT_COPY)
	r2 := store.RecordDrag(accepted)
	if r2.Status != statusDropAccepted || !r2.OK || r2.Drag.Effect != DROPEFFECT_COPY || r2.Drag.EffectName != "COPY" {
		t.Fatalf("accepted receipt = %+v drag=%+v", r2, r2.Drag)
	}

	failedSvc := classifyDragResult(hresultInt32(0x80004005), DROPEFFECT_NONE)
	failedSvc.Win32Error = 1400
	r3 := store.RecordDrag(failedSvc)
	if r3.Status != statusFailed || r3.OK || r3.Drag.Win32Error != 1400 || r3.Win32Error != 1400 || r3.ErrorCode != "HRESULT_ERROR" {
		t.Fatalf("failed receipt = %+v drag=%+v", r3, r3.Drag)
	}
}

func TestRevalidateDetectsMissingAndChangedFile(t *testing.T) {
	env := newDeliveryTestEnv(t)
	path := filepath.Join(env.ws, "拖前 复核 文件.png")
	writeMinimalPNG(t, path, []byte("before"))
	v := &IdentityValidator{WorkspaceRoot: env.ws}
	first, verr := v.ValidateIdentity(FileIdentity{FilePath: path, Format: "PNG", Title: "复核"})
	if verr != nil {
		t.Fatalf("initial validate: %v", verr)
	}
	again, verr := v.Revalidate(first)
	if verr != nil || again.Snapshot.SHA256 != first.Snapshot.SHA256 {
		t.Fatalf("revalidate unchanged failed: %v", verr)
	}

	// Mutate file content after selection.
	if err := os.WriteFile(path, append(firstFileBytes(path), []byte("changed")...), 0o644); err != nil {
		t.Fatal(err)
	}
	if _, verr := v.Revalidate(first); verr == nil || verr.Code != "FILE_CHANGED" {
		t.Fatalf("revalidate changed file expected FILE_CHANGED, got %v", verr)
	}
	if err := os.Remove(path); err != nil {
		t.Fatal(err)
	}
	if _, verr := v.Revalidate(first); verr == nil || verr.Code != "FILE_NOT_FOUND" {
		t.Fatalf("revalidate deleted file expected FILE_NOT_FOUND, got %v", verr)
	}
	if _, verr := v.Revalidate(nil); verr == nil || verr.Code != "NO_CURRENT_FILE" {
		t.Fatalf("revalidate nil expected NO_CURRENT_FILE, got %v", verr)
	}
}

func firstFileBytes(path string) []byte {
	b, _ := os.ReadFile(path)
	return b
}

func TestValidateRevisionUnverifiableOutsideProject(t *testing.T) {
	ws := t.TempDir()
	dir := t.TempDir()
	path := filepath.Join(dir, "外部 文件.png")
	writeMinimalPNG(t, path, []byte("outside"))
	v := &IdentityValidator{WorkspaceRoot: ws}
	rev := int64(5)
	if _, verr := v.ValidateIdentity(FileIdentity{FilePath: path, Revision: &rev}); verr == nil || verr.Code != "REVISION_UNVERIFIABLE" {
		t.Fatalf("revision outside metadata should be unverifiable: %v", verr)
	}
	zero := int64(0)
	if _, verr := v.ValidateIdentity(FileIdentity{FilePath: path, Revision: &zero}); verr != nil {
		t.Fatalf("revision 0 outside metadata should pass: %v", verr)
	}
}

func hresultInt32(v uint32) int32 {
	return int32(v)
}
