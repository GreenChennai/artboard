//go:build windows

package main

import (
	"crypto/hmac"
	"crypto/sha256"
	"crypto/subtle"
	"encoding/hex"
	"encoding/json"
	"fmt"
	"io"
	"net/http"
	"time"
)

func authorized(r *http.Request, token string) bool {
	return token != "" && subtle.ConstantTimeCompare([]byte(r.Header.Get("Authorization")), []byte("Bearer "+token)) == 1
}

type ControlDeps struct {
	ShutdownToken string
	DragToken     string
	App           *AppState
	PID           int
	ShowWindow    func(*ValidatedFile) (bool, string)
	RefreshUI     func()
	CopyClipboard func(string) clipboardCopyResult
	Activate      func() int
	Shutdown      func() ShutdownResult
	RequestQuit   func()
}

type deliverySummary struct {
	ReceiptID       string `json:"receipt_id,omitempty"`
	Status          string `json:"status,omitempty"`
	WindowShown     bool   `json:"window_shown"`
	ClipboardStatus string `json:"clipboard_status,omitempty"`
	ClipboardOK     bool   `json:"clipboard_ok"`
	DragStatus      string `json:"drag_status,omitempty"`
}

type healthResponse struct {
	OK                      bool             `json:"ok"`
	Service                 string           `json:"service"`
	Version                 string           `json:"version"`
	ProductVersion          string           `json:"product_version"`
	APIVersion              string           `json:"api_protocol"`
	TrayVersion             string           `json:"tray_protocol"`
	BuildID                 string           `json:"build_id"`
	Runtime                 string           `json:"runtime"`
	PID                     int              `json:"pid"`
	TrayPort                int              `json:"tray_port"`
	StudioOnline            bool             `json:"studio_online"`
	StudioPort              int              `json:"studio_port"`
	StudioRequestedPort     int              `json:"studio_requested_port"`
	StudioURL               string           `json:"studio_url,omitempty"`
	StudioOwned             bool             `json:"studio_owned"`
	StudioPID               int              `json:"studio_pid,omitempty"`
	StudioMode              string           `json:"studio_mode"`
	StudioNegotiated        bool             `json:"studio_negotiated"`
	StudioNegotiationReason string           `json:"studio_negotiation_reason,omitempty"`
	StudioHandshake         *Handshake       `json:"studio_handshake,omitempty"`
	StudioErrorCode         string           `json:"studio_error_code,omitempty"`
	StudioError             string           `json:"studio_error,omitempty"`
	LastShutdown            *ShutdownResult  `json:"last_shutdown,omitempty"`
	WorkspacePath           string           `json:"workspace_path"`
	ActivationCount         int              `json:"activation_count"`
	DuplicateLaunchCount    int              `json:"duplicate_launch_count"`
	Delivery                *deliverySummary `json:"delivery,omitempty"`
	RecentErrors            []string         `json:"recent_errors"`
	StartedAt               string           `json:"started_at"`
}

type errorResponse struct {
	OK         bool   `json:"ok"`
	Status     string `json:"status"`
	ErrorCode  string `json:"error_code,omitempty"`
	Error      string `json:"error"`
	Win32Error uint32 `json:"win32_error,omitempty"`
	Path       string `json:"path,omitempty"`
}

func writeJSON(w http.ResponseWriter, status int, v any) {
	w.Header().Set("Content-Type", "application/json; charset=utf-8")
	w.Header().Set("Cache-Control", "no-store")
	w.WriteHeader(status)
	_ = json.NewEncoder(w).Encode(v)
}

func writeErrorJSON(w http.ResponseWriter, status int, code, message string, winCode uint32, path string) {
	writeJSON(w, status, errorResponse{
		OK:         false,
		Status:     statusFailed,
		ErrorCode:  code,
		Error:      message,
		Win32Error: winCode,
		Path:       path,
	})
}

func buildHealthResponse(deps ControlDeps) healthResponse {
	a := deps.App
	var snap StudioSnapshot
	if a != nil && a.studio != nil {
		snap = a.studio.Snapshot()
	}
	online := snap.Mode == "owned" || snap.Mode == "reused"
	url := ""
	if snap.Port > 0 {
		url = fmt.Sprintf("http://127.0.0.1:%d/", snap.Port)
	}
	resp := healthResponse{
		OK:                      true,
		Service:                 serviceTray,
		Version:                 ProductVersion,
		ProductVersion:          ProductVersion,
		APIVersion:              APIProtocol,
		TrayVersion:             TrayProtocol,
		Runtime:                 "go-win32-native",
		PID:                     deps.PID,
		StudioOnline:            online,
		StudioPort:              snap.Port,
		StudioRequestedPort:     snap.RequestedPort,
		StudioURL:               url,
		StudioOwned:             snap.Owned,
		StudioPID:               snap.PID,
		StudioMode:              snap.Mode,
		StudioNegotiated:        snap.Negotiated,
		StudioNegotiationReason: snap.NegotiationReason,
		StudioHandshake:         snap.Handshake,
		StudioErrorCode:         snap.ErrorCode,
		StudioError:             snap.Error,
		LastShutdown:            snap.LastShutdown,
	}
	if a != nil {
		resp.BuildID = a.buildID
		resp.TrayPort = a.trayPort
		resp.WorkspacePath = a.workspaceRoot
		resp.ActivationCount = a.activationSnapshot()
		resp.DuplicateLaunchCount = resp.ActivationCount
		resp.StartedAt = a.startedAt.UTC().Format(time.RFC3339)
		resp.RecentErrors = a.recentErrorsCopy()
		if r := a.receipts.Current(); r != nil {
			resp.Delivery = &deliverySummary{
				ReceiptID:       r.ReceiptID,
				Status:          r.Status,
				WindowShown:     r.WindowShown,
				ClipboardStatus: r.Clipboard.Status,
				ClipboardOK:     r.Clipboard.OK,
				DragStatus:      r.Drag.Status,
			}
		}
	}
	if resp.RecentErrors == nil {
		resp.RecentErrors = []string{}
	}
	return resp
}

func newControlMux(deps ControlDeps) *http.ServeMux {
	mux := http.NewServeMux()

	mux.HandleFunc("/health", func(w http.ResponseWriter, r *http.Request) {
		if r.Method != http.MethodGet && r.Method != http.MethodHead {
			writeErrorJSON(w, http.StatusMethodNotAllowed, "METHOD_NOT_ALLOWED", "GET /health required", 0, "")
			return
		}
		health := buildHealthResponse(deps)
		if nonce := r.Header.Get("X-Studio-Nonce"); len(nonce) == 32 && deps.DragToken != "" && health.StudioOwned {
			mac := hmac.New(sha256.New, []byte(deps.DragToken))
			fmt.Fprintf(mac, "%s:%d:%d", nonce, health.StudioPID, health.StudioPort)
			w.Header().Set("X-Tray-Proof", hex.EncodeToString(mac.Sum(nil)))
		}
		writeJSON(w, http.StatusOK, health)
	})

	mux.HandleFunc("/api/studio-endpoint", func(w http.ResponseWriter, r *http.Request) {
		if r.Method != http.MethodGet {
			writeErrorJSON(w, http.StatusMethodNotAllowed, "METHOD_NOT_ALLOWED", "GET required", 0, "")
			return
		}
		var snap StudioSnapshot
		if deps.App != nil && deps.App.studio != nil {
			snap = deps.App.studio.Snapshot()
		}
		online := snap.Mode == "owned" || snap.Mode == "reused"
		url := ""
		if snap.Port > 0 {
			url = fmt.Sprintf("http://127.0.0.1:%d/", snap.Port)
		}
		writeJSON(w, http.StatusOK, map[string]any{
			"ok":                 true,
			"service":            serviceTray,
			"studio_online":      online,
			"studio_port":        snap.Port,
			"requested_port":     snap.RequestedPort,
			"studio_url":         url,
			"studio_mode":        snap.Mode,
			"studio_owned":       snap.Owned,
			"studio_pid":         snap.PID,
			"negotiated":         snap.Negotiated,
			"negotiation_reason": snap.NegotiationReason,
			"handshake":          snap.Handshake,
			"error_code":         snap.ErrorCode,
			"error":              snap.Error,
		})
	})

	mux.HandleFunc("/show-drag", func(w http.ResponseWriter, r *http.Request) {
		if deps.DragToken != "" && r.Method == http.MethodPost && !authorized(r, deps.DragToken) {
			writeErrorJSON(w, http.StatusForbidden, "NOT_OWNER", "owner authentication required", 0, "")
			return
		}
		handleShowDrag(w, r, deps)
	})

	mux.HandleFunc("/receipt", func(w http.ResponseWriter, r *http.Request) {
		if r.Method != http.MethodGet {
			writeErrorJSON(w, http.StatusMethodNotAllowed, "METHOD_NOT_ALLOWED", "GET required", 0, "")
			return
		}
		if deps.App == nil || deps.App.receipts == nil {
			writeErrorJSON(w, http.StatusNotFound, "NO_RECEIPT", "no delivery receipt yet", 0, "")
			return
		}
		cur := deps.App.receipts.Current()
		if cur == nil {
			writeErrorJSON(w, http.StatusNotFound, "NO_RECEIPT", "no delivery receipt yet", 0, "")
			return
		}
		if id := r.URL.Query().Get("id"); id != "" && id != cur.ReceiptID {
			writeErrorJSON(w, http.StatusNotFound, "RECEIPT_NOT_FOUND", "receipt id does not match current receipt", 0, "")
			return
		}
		writeJSON(w, http.StatusOK, cur)
	})

	mux.HandleFunc("/activate", func(w http.ResponseWriter, r *http.Request) {
		if r.Method != http.MethodPost {
			writeErrorJSON(w, http.StatusMethodNotAllowed, "METHOD_NOT_ALLOWED", "POST required", 0, "")
			return
		}
		n := 0
		if deps.Activate != nil {
			n = deps.Activate()
		} else if deps.App != nil {
			n = deps.App.bumpActivation()
		}
		writeJSON(w, http.StatusOK, map[string]any{
			"ok":               true,
			"service":          serviceTray,
			"activated":        true,
			"activation_count": n,
			"product_version":  ProductVersion,
			"tray_protocol":    TrayProtocol,
		})
	})

	mux.HandleFunc("/shutdown", func(w http.ResponseWriter, r *http.Request) {
		if r.Method != http.MethodPost {
			writeErrorJSON(w, http.StatusMethodNotAllowed, "METHOD_NOT_ALLOWED", "POST required", 0, "")
			return
		}
		if !authorized(r, deps.ShutdownToken) {
			writeErrorJSON(w, http.StatusForbidden, "NOT_OWNER", "owner authentication required", 0, "")
			return
		}
		var res ShutdownResult
		if deps.Shutdown != nil {
			res = deps.Shutdown()
		} else if deps.App != nil {
			res = deps.App.Shutdown()
		}
		writeJSON(w, http.StatusOK, map[string]any{
			"ok":       true,
			"service":  serviceTray,
			"shutdown": res,
		})
		if deps.RequestQuit != nil {
			deps.RequestQuit()
		}
	})

	mux.HandleFunc("/", func(w http.ResponseWriter, r *http.Request) {
		writeErrorJSON(w, http.StatusNotFound, "NOT_FOUND", "unknown endpoint: "+r.URL.Path, 0, "")
	})
	return mux
}

func handleShowDrag(w http.ResponseWriter, r *http.Request, deps ControlDeps) {
	if r.Method != http.MethodPost {
		writeErrorJSON(w, http.StatusMethodNotAllowed, "METHOD_NOT_ALLOWED", "POST required", 0, "")
		return
	}
	if deps.App == nil || deps.App.validator == nil || deps.App.receipts == nil {
		writeErrorJSON(w, http.StatusInternalServerError, "TRAY_NOT_INITIALIZED", "delivery subsystem unavailable", 0, "")
		return
	}
	body, err := io.ReadAll(io.LimitReader(r.Body, 1<<20))
	if err != nil {
		writeErrorJSON(w, http.StatusBadRequest, "INVALID_BODY", "cannot read request body: "+err.Error(), 0, "")
		return
	}
	identity, copyClipboard, verr := decodeShowDragRequest(body)
	if verr != nil {
		if deps.App != nil {
			deps.App.addError("delivery", verr.Code, verr.Message)
			if deps.App.receipts != nil && deps.App.receipts.Current() != nil {
				deps.App.receipts.RecordRejected(FileIdentity{}, verr.Code, verr.Message, verr.Win32Error)
			}
		}
		writeJSON(w, http.StatusBadRequest, errorResponse{
			OK:         false,
			Status:     statusFailed,
			ErrorCode:  verr.Code,
			Error:      verr.Message,
			Win32Error: verr.Win32Error,
			Path:       verr.Path,
		})
		return
	}
	validated, verr := deps.App.validator.ValidateIdentity(identity)
	if verr != nil {
		if deps.App != nil {
			deps.App.addError("delivery", verr.Code, verr.Message)
			if deps.App.receipts != nil && deps.App.receipts.Current() != nil {
				deps.App.receipts.RecordRejected(identity, verr.Code, verr.Message, verr.Win32Error)
			}
		}
		writeJSON(w, http.StatusBadRequest, errorResponse{
			OK:         false,
			Status:     statusFailed,
			ErrorCode:  verr.Code,
			Error:      verr.Message,
			Win32Error: verr.Win32Error,
			Path:       verr.Path,
		})
		return
	}

	deps.App.setCurrent(validated)
	deps.App.receipts.Begin(validated.Identity, &validated.Snapshot, validated.Title)

	shown := false
	detail := ""
	if deps.ShowWindow != nil {
		shown, detail = deps.ShowWindow(validated)
	} else {
		detail = "window callback unavailable"
	}
	if shown && detail == "" {
		detail = "mini window displayed"
	}
	if !shown && detail == "" {
		detail = "mini window could not be displayed"
	}
	deps.App.receipts.RecordWindowShown(shown, detail)

	if copyClipboard {
		var clip clipboardCopyResult
		if deps.CopyClipboard != nil {
			clip = deps.CopyClipboard(validated.Snapshot.Path)
		} else {
			clip = clipboardCopyResult{
				OK:        false,
				Status:    statusFailed,
				ErrorCode: "CLIPBOARD_UNAVAILABLE",
				Error:     "clipboard callback unavailable",
			}
		}
		deps.App.receipts.RecordClipboard(clip)
	} else {
		deps.App.receipts.RecordClipboardSkipped()
	}
	if deps.RefreshUI != nil {
		deps.RefreshUI()
	}
	final := deps.App.receipts.Current()
	writeJSON(w, http.StatusOK, final)
}
