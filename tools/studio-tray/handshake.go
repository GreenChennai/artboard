//go:build windows

package main

import (
	"context"
	"crypto/sha256"
	"encoding/hex"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"net"
	"net/http"
	"os"
	"os/exec"
	"path/filepath"
	"strconv"
	"strings"
	"syscall"
	"time"
)

const (
	ProductVersion = "2.3.2"
	APIProtocol    = "studio-v2"
	TrayProtocol   = "tray-v2"

	serviceStudio = "artboard-studio"
	serviceTray   = "artboard-studio-tray"
)

type Handshake struct {
	ProductVersion     string          `json:"product_version"`
	BuildID            string          `json:"build_id"`
	APIProtocol        string          `json:"api_protocol"`
	TrayProtocol       string          `json:"tray_protocol"`
	PID                int             `json:"pid"`
	WorkspacePath      string          `json:"workspace_path"`
	Capabilities       json.RawMessage `json:"capabilities,omitempty"`
	RecentErrors       json.RawMessage `json:"recent_errors,omitempty"`
	WorkspaceAlignment json.RawMessage `json:"workspace_alignment,omitempty"`
}

type studioHealthResponse struct {
	OK        bool       `json:"ok"`
	Service   string     `json:"service"`
	Version   string     `json:"version"`
	Root      string     `json:"root"`
	Handshake *Handshake `json:"handshake"`
}

type ExpectedIdentity struct {
	ProductVersion string
	BuildID        string
	APIProtocol    string
	TrayProtocol   string
	WorkspacePath  string
}

func defaultExpectedIdentity(workspacePath, buildID string) ExpectedIdentity {
	return ExpectedIdentity{
		ProductVersion: ProductVersion,
		BuildID:        buildID,
		APIProtocol:    APIProtocol,
		TrayProtocol:   TrayProtocol,
		WorkspacePath:  workspacePath,
	}
}

type probeStatus string

const (
	probeFree      probeStatus = "free"
	probeMatched   probeStatus = "matched"
	probeMismatch  probeStatus = "mismatch"
	probeUnrelated probeStatus = "unrelated"
	probeError     probeStatus = "error"
)

type ProbeResult struct {
	Port          int         `json:"port"`
	Status        probeStatus `json:"status"`
	Reason        string      `json:"reason,omitempty"`
	MismatchCodes []string    `json:"mismatch_codes,omitempty"`
	Handshake     *Handshake  `json:"handshake,omitempty"`
	HTTPStatus    int         `json:"http_status,omitempty"`
	ErrorCode     string      `json:"error_code,omitempty"`
}

func newLoopbackHTTPClient(timeout time.Duration) *http.Client {
	return &http.Client{
		Timeout:       timeout,
		CheckRedirect: func(*http.Request, []*http.Request) error { return http.ErrUseLastResponse },
		Transport: &http.Transport{
			Proxy:             nil,
			DisableKeepAlives: true,
		},
	}
}

// MatchHandshake compares the Studio handshake against the tray expectation.
// Only an exact product/api/tray/build/workspace match is reusable.
func MatchHandshake(h *Handshake, expected ExpectedIdentity) (bool, []string, string) {
	if h == nil {
		return false, []string{"HANDSHAKE_MISSING"}, "handshake mismatch: HANDSHAKE_MISSING: health response has no handshake object"
	}
	var codes []string
	wantProduct := expected.ProductVersion
	if wantProduct == "" {
		wantProduct = ProductVersion
	}
	if h.ProductVersion != wantProduct {
		codes = append(codes, "PRODUCT_VERSION_MISMATCH")
	}
	wantAPI := expected.APIProtocol
	if wantAPI == "" {
		wantAPI = APIProtocol
	}
	if h.APIProtocol != wantAPI {
		codes = append(codes, "API_PROTOCOL_MISMATCH")
	}
	wantTray := expected.TrayProtocol
	if wantTray == "" {
		wantTray = TrayProtocol
	}
	if h.TrayProtocol != wantTray {
		codes = append(codes, "TRAY_PROTOCOL_MISMATCH")
	}
	if expected.BuildID != "" && h.BuildID != expected.BuildID {
		codes = append(codes, "BUILD_ID_MISMATCH")
	}
	if strings.TrimSpace(h.WorkspacePath) == "" {
		codes = append(codes, "WORKSPACE_MISSING")
	} else if strings.TrimSpace(expected.WorkspacePath) != "" &&
		canonicalPathKey(h.WorkspacePath) != canonicalPathKey(expected.WorkspacePath) {
		codes = append(codes, "WORKSPACE_MISMATCH")
	}
	if h.PID <= 0 {
		codes = append(codes, "PID_MISSING")
	}
	if len(codes) > 0 {
		return false, codes, "handshake mismatch: " + strings.Join(codes, ", ")
	}
	return true, nil, ""
}

func probeStudioHealth(port int, timeout time.Duration) (*studioHealthResponse, int, error) {
	if port <= 0 || port > 65535 {
		return nil, 0, fmt.Errorf("invalid port %d", port)
	}
	client := newLoopbackHTTPClient(timeout)
	url := fmt.Sprintf("http://127.0.0.1:%d/api/health", port)
	resp, err := client.Get(url)
	if err != nil {
		return nil, 0, err
	}
	defer resp.Body.Close()
	body, rerr := io.ReadAll(io.LimitReader(resp.Body, 256*1024))
	if rerr != nil {
		return nil, resp.StatusCode, rerr
	}
	if resp.StatusCode != http.StatusOK {
		return nil, resp.StatusCode, fmt.Errorf("health HTTP %d", resp.StatusCode)
	}
	var health studioHealthResponse
	if jerr := json.Unmarshal(body, &health); jerr != nil {
		return nil, resp.StatusCode, fmt.Errorf("health is not valid JSON: %w", jerr)
	}
	return &health, resp.StatusCode, nil
}

func ProbeStudio(port int, expected ExpectedIdentity, timeout time.Duration) ProbeResult {
	res := ProbeResult{Port: port}
	if timeout <= 0 {
		timeout = 800 * time.Millisecond
	}
	addr := net.JoinHostPort("127.0.0.1", strconv.Itoa(port))
	conn, dialErr := net.DialTimeout("tcp", addr, 300*time.Millisecond)
	if dialErr != nil {
		if errors.Is(dialErr, syscall.ECONNREFUSED) || strings.Contains(strings.ToLower(dialErr.Error()), "refused") || strings.Contains(dialErr.Error(), "10061") || strings.Contains(dialErr.Error(), "No connection could be made") {
			res.Status = probeFree
			res.Reason = "connection refused"
			return res
		}
		// A non-refused dial error (for example timeout) is treated as an
		// unresponsive occupant; negotiating a fresh port is safer.
		res.Status = probeUnrelated
		res.Reason = "port dial failed: " + dialErr.Error()
		res.ErrorCode = "PORT_DIAL_FAILED"
		return res
	}
	_ = conn.Close()

	health, status, herr := probeStudioHealth(port, timeout)
	res.HTTPStatus = status
	if herr != nil {
		if status == 0 {
			res.Status = probeUnrelated
			res.Reason = "port occupied but health endpoint did not respond: " + herr.Error()
			res.ErrorCode = "HEALTH_UNRESPONSIVE"
		} else {
			res.Status = probeUnrelated
			res.Reason = fmt.Sprintf("port occupied by unrelated HTTP service (status=%d): %s", status, herr.Error())
			res.ErrorCode = "HEALTH_UNRELATED"
		}
		return res
	}
	if health == nil || !health.OK || health.Service != serviceStudio {
		res.Status = probeUnrelated
		res.Reason = fmt.Sprintf("port occupied by non-studio service (service=%q)", func() string {
			if health == nil {
				return ""
			}
			return health.Service
		}())
		res.ErrorCode = "SERVICE_MISMATCH"
		return res
	}
	if health.Handshake == nil {
		res.Status = probeUnrelated
		res.Reason = "studio health response has no handshake object (legacy or unrelated build)"
		res.ErrorCode = "HANDSHAKE_MISSING"
		return res
	}
	res.Handshake = health.Handshake
	matched, codes, reason := MatchHandshake(health.Handshake, expected)
	if !matched {
		res.Status = probeMismatch
		res.MismatchCodes = codes
		res.Reason = reason
		res.ErrorCode = "HANDSHAKE_MISMATCH"
		return res
	}
	res.Status = probeMatched
	res.Reason = "handshake matched"
	return res
}

func negotiateFreePort(avoid ...int) (int, error) {
	used := map[int]bool{}
	for _, p := range avoid {
		used[p] = true
	}
	for attempt := 0; attempt < 16; attempt++ {
		l, err := net.Listen("tcp", "127.0.0.1:0")
		if err != nil {
			return 0, err
		}
		port := l.Addr().(*net.TCPAddr).Port
		_ = l.Close()
		if port <= 0 || used[port] {
			continue
		}
		return port, nil
	}
	return 0, fmt.Errorf("could not negotiate a free loopback port")
}

func computeBuildID(repoRoot string) string {
	if env := strings.TrimSpace(os.Getenv("ARTBOARD_BUILD_ID")); env != "" {
		return env
	}
	if repoRoot != "" {
		ctx, cancel := context.WithTimeout(context.Background(), 4*time.Second)
		defer cancel()
		cmd := exec.CommandContext(ctx, "git", "-C", repoRoot, "rev-parse", "--short", "HEAD")
		cmd.SysProcAttr = &syscall.SysProcAttr{HideWindow: true, CreationFlags: CREATE_NO_WINDOW}
		if out, err := cmd.Output(); err == nil {
			if s := strings.TrimSpace(string(out)); s != "" {
				if len(s) > 12 {
					s = s[:12]
				}
				return s
			}
		}
	}
	h := sha256.New()
	for _, name := range []string{"studio_server.py", "studio_scan.py"} {
		p := filepath.Join(repoRoot, "tools", "studio", name)
		if data, err := os.ReadFile(p); err == nil {
			_, _ = h.Write(data)
		}
	}
	return hex.EncodeToString(h.Sum(nil))[:12]
}

func resolveWorkspaceRoot(repoRoot string) string {
	// Same resolution order as the legacy tray: config.json studio_dir >
	// default user workspace > repo root, but only existing directories.
	var candidates []string
	seen := map[string]bool{}
	addCfg := func(p string) {
		if p == "" {
			return
		}
		key := canonicalPathKey(p)
		if seen[key] {
			return
		}
		seen[key] = true
		candidates = append(candidates, p)
	}
	if repoRoot != "" {
		addCfg(filepath.Join(repoRoot, "config.json"))
	}
	if home, err := os.UserHomeDir(); err == nil {
		addCfg(filepath.Join(home, ".artboard", "config.json"))
	}
	for _, cfgPath := range candidates {
		if dir, ok := readStudioDirFromConfig(cfgPath); ok {
			return dir
		}
	}
	var wsCandidates []string
	if home, err := os.UserHomeDir(); err == nil {
		wsCandidates = append(wsCandidates, filepath.Join(home, "artboard-studio"))
	}
	wsCandidates = append(wsCandidates, `C:\Users\Administrator\artboard-studio`)
	for _, cand := range wsCandidates {
		if fi, err := os.Stat(cand); err == nil && fi.IsDir() {
			return cand
		}
	}
	return repoRoot
}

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
	if dir == "~" || strings.HasPrefix(dir, `~\`) || strings.HasPrefix(dir, "~/") {
		if home, herr := os.UserHomeDir(); herr == nil {
			if len(dir) == 1 {
				dir = home
			} else {
				dir = filepath.Join(home, dir[2:])
			}
		}
	}
	if !filepath.IsAbs(dir) {
		dir = filepath.Join(filepath.Dir(cfgPath), dir)
	}
	if fi, err := os.Stat(dir); err == nil && fi.IsDir() {
		return dir, true
	}
	return "", false
}
