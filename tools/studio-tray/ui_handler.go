//go:build windows

package main

import (
	"context"
	"embed"
	"encoding/json"
	"io/fs"
	"net/http"
	"os"
	"path/filepath"
	"strings"
)

//go:embed assets
var uiAssetsFS embed.FS

type uiCurrentFile struct {
	Path       string `json:"path"`
	Name       string `json:"name"`
	Title      string `json:"title"`
	Format     string `json:"format"`
	Size       int64  `json:"size"`
	SHA256     string `json:"sha256,omitempty"`
	ProjectID  string `json:"project_id,omitempty"`
	ArtifactID string `json:"artifact_id,omitempty"`
	IsImage    bool   `json:"is_image"`
}

type uiStateResponse struct {
	OK            bool           `json:"ok"`
	Version       string         `json:"version"`
	TrayProtocol  string         `json:"tray_protocol"`
	BuildID       string         `json:"build_id"`
	PID           int            `json:"pid"`
	TrayPort      int            `json:"tray_port"`
	WorkspacePath string         `json:"workspace_path"`
	StudioOnline  bool           `json:"studio_online"`
	StudioPort    int            `json:"studio_port"`
	StudioURL     string         `json:"studio_url,omitempty"`
	StudioOwned   bool           `json:"studio_owned"`
	StudioPID     int            `json:"studio_pid,omitempty"`
	StudioMode    string         `json:"studio_mode"`
	StudioError   string         `json:"studio_error,omitempty"`
	Current       *uiCurrentFile `json:"current,omitempty"`
	Receipt       *Receipt       `json:"receipt,omitempty"`
	RecentErrors  []string       `json:"recent_errors"`
}

func isImageExt(path string) bool {
	switch strings.ToLower(filepath.Ext(path)) {
	case ".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp", ".svg":
		return true
	default:
		return false
	}
}

func buildUIState() uiStateResponse {
	health := buildHealthResponse(ControlDeps{App: app, PID: os.Getpid()})
	resp := uiStateResponse{
		OK:            true,
		Version:       ProductVersion,
		TrayProtocol:  TrayProtocol,
		BuildID:       health.BuildID,
		PID:           health.PID,
		TrayPort:      health.TrayPort,
		WorkspacePath: health.WorkspacePath,
		StudioOnline:  health.StudioOnline,
		StudioPort:    health.StudioPort,
		StudioURL:     health.StudioURL,
		StudioOwned:   health.StudioOwned,
		StudioPID:     health.StudioPID,
		StudioMode:    health.StudioMode,
		StudioError:   health.StudioError,
		Receipt:       app.receipts.Current(),
		RecentErrors:  health.RecentErrors,
	}
	if cur := app.getCurrent(); cur != nil {
		resp.Current = &uiCurrentFile{
			Path:       cur.Snapshot.Path,
			Name:       cur.Snapshot.Name,
			Title:      cur.Title,
			Format:     cur.Snapshot.Format,
			Size:       cur.Snapshot.SizeBytes,
			SHA256:     cur.Snapshot.SHA256,
			ProjectID:  cur.Identity.ProjectID,
			ArtifactID: cur.Identity.ArtifactID,
			IsImage:    isImageExt(cur.Snapshot.Path),
		}
	}
	return resp
}

func newUIHandler() http.Handler {
	sub, err := fs.Sub(uiAssetsFS, "assets")
	if err != nil {
		panic(err)
	}
	static := http.FileServer(http.FS(sub))
	mux := http.NewServeMux()

	mux.HandleFunc("/api/ui/state", func(w http.ResponseWriter, r *http.Request) {
		writeJSON(w, http.StatusOK, buildUIState())
	})

	mux.HandleFunc("/api/ui/thumb", func(w http.ResponseWriter, r *http.Request) {
		cur := app.getCurrent()
		if cur == nil || cur.Snapshot.Path == "" || !isImageExt(cur.Snapshot.Path) {
			http.NotFound(w, r)
			return
		}
		w.Header().Set("Cache-Control", "no-store")
		http.ServeFile(w, r, cur.Snapshot.Path)
	})

	mux.HandleFunc("/api/ui/open-studio", func(w http.ResponseWriter, r *http.Request) {
		if r.Method != http.MethodPost {
			writeErrorJSON(w, http.StatusMethodNotAllowed, "METHOD_NOT_ALLOWED", "POST required", 0, "")
			return
		}
		if err := openStudioFromUI(); err != nil {
			writeErrorJSON(w, http.StatusServiceUnavailable, "STUDIO_UNAVAILABLE", err.Error(), 0, "")
			return
		}
		writeJSON(w, http.StatusOK, map[string]any{"ok": true})
	})

	mux.HandleFunc("/api/ui/open-workspace", func(w http.ResponseWriter, r *http.Request) {
		if r.Method != http.MethodPost {
			writeErrorJSON(w, http.StatusMethodNotAllowed, "METHOD_NOT_ALLOWED", "POST required", 0, "")
			return
		}
		if app.workspaceRoot == "" {
			writeErrorJSON(w, http.StatusBadRequest, "NO_WORKSPACE", "工作区目录未配置", 0, "")
			return
		}
		openURLOrPath(app.workspaceRoot)
		writeJSON(w, http.StatusOK, map[string]any{"ok": true})
	})

	mux.HandleFunc("/api/ui/start", func(w http.ResponseWriter, r *http.Request) {
		if r.Method != http.MethodPost {
			writeErrorJSON(w, http.StatusMethodNotAllowed, "METHOD_NOT_ALLOWED", "POST required", 0, "")
			return
		}
		if app.studio == nil {
			writeErrorJSON(w, http.StatusServiceUnavailable, "STUDIO_UNAVAILABLE", "Studio 管理器未初始化", 0, "")
			return
		}
		snap := app.studio.EnsureStudio(context.Background())
		if snap.Port <= 0 {
			writeErrorJSON(w, http.StatusServiceUnavailable, snap.ErrorCode, snap.Error, 0, "")
			return
		}
		writeJSON(w, http.StatusOK, map[string]any{"ok": true, "port": snap.Port, "mode": snap.Mode})
	})

	mux.HandleFunc("/api/ui/stop", func(w http.ResponseWriter, r *http.Request) {
		if r.Method != http.MethodPost {
			writeErrorJSON(w, http.StatusMethodNotAllowed, "METHOD_NOT_ALLOWED", "POST required", 0, "")
			return
		}
		if app.studio == nil {
			writeErrorJSON(w, http.StatusServiceUnavailable, "STUDIO_UNAVAILABLE", "Studio 管理器未初始化", 0, "")
			return
		}
		res := app.studio.StopOwned(context.Background())
		writeJSON(w, http.StatusOK, map[string]any{"ok": true, "result": res})
	})

	mux.HandleFunc("/api/ui/restart", func(w http.ResponseWriter, r *http.Request) {
		if r.Method != http.MethodPost {
			writeErrorJSON(w, http.StatusMethodNotAllowed, "METHOD_NOT_ALLOWED", "POST required", 0, "")
			return
		}
		if app.studio == nil {
			writeErrorJSON(w, http.StatusServiceUnavailable, "STUDIO_UNAVAILABLE", "Studio 管理器未初始化", 0, "")
			return
		}
		_ = app.studio.StopOwned(context.Background())
		snap := app.studio.EnsureStudio(context.Background())
		if snap.Port <= 0 {
			writeErrorJSON(w, http.StatusServiceUnavailable, snap.ErrorCode, snap.Error, 0, "")
			return
		}
		writeJSON(w, http.StatusOK, map[string]any{"ok": true, "port": snap.Port, "mode": snap.Mode})
	})

	mux.HandleFunc("/api/ui/copy", func(w http.ResponseWriter, r *http.Request) {
		if r.Method != http.MethodPost {
			writeErrorJSON(w, http.StatusMethodNotAllowed, "METHOD_NOT_ALLOWED", "POST required", 0, "")
			return
		}
		res, err := copyCurrentFileSync()
		if err != nil {
			writeErrorJSON(w, http.StatusBadRequest, res.ErrorCode, err.Error(), res.Win32Error, "")
			return
		}
		writeJSON(w, http.StatusOK, map[string]any{"ok": true, "result": res})
	})

	mux.HandleFunc("/api/ui/reveal", func(w http.ResponseWriter, r *http.Request) {
		if r.Method != http.MethodPost {
			writeErrorJSON(w, http.StatusMethodNotAllowed, "METHOD_NOT_ALLOWED", "POST required", 0, "")
			return
		}
		cur := app.getCurrent()
		if cur == nil || cur.Snapshot.Path == "" {
			writeErrorJSON(w, http.StatusBadRequest, "NO_FILE", "当前没有已同步的文件", 0, "")
			return
		}
		revealInExplorer(cur.Snapshot.Path)
		writeJSON(w, http.StatusOK, map[string]any{"ok": true})
	})

	mux.HandleFunc("/api/ui/hide", func(w http.ResponseWriter, r *http.Request) {
		if r.Method != http.MethodPost {
			writeErrorJSON(w, http.StatusMethodNotAllowed, "METHOD_NOT_ALLOWED", "POST required", 0, "")
			return
		}
		hideDesktopWindow()
		writeJSON(w, http.StatusOK, map[string]any{"ok": true})
	})

	mux.HandleFunc("/api/ui/resize", func(w http.ResponseWriter, r *http.Request) {
		if r.Method != http.MethodPost {
			writeErrorJSON(w, http.StatusMethodNotAllowed, "METHOD_NOT_ALLOWED", "POST required", 0, "")
			return
		}
		var req struct {
			Height int `json:"height"`
		}
		if err := json.NewDecoder(r.Body).Decode(&req); err != nil {
			writeErrorJSON(w, http.StatusBadRequest, "INVALID_JSON", "invalid body", 0, "")
			return
		}
		resizeDesktopWindow(req.Height)
		writeJSON(w, http.StatusOK, map[string]any{"ok": true, "height": req.Height})
	})

	mux.HandleFunc("/api/ui/quit", func(w http.ResponseWriter, r *http.Request) {
		if r.Method != http.MethodPost {
			writeErrorJSON(w, http.StatusMethodNotAllowed, "METHOD_NOT_ALLOWED", "POST required", 0, "")
			return
		}
		writeJSON(w, http.StatusOK, map[string]any{"ok": true})
		go quitDesktopApp()
	})

	mux.Handle("/", static)
	return mux
}
