//go:build windows

package main

import (
	"crypto/sha256"
	"encoding/hex"
	"encoding/json"
	"fmt"
	"io"
	"os"
	"path/filepath"
	"strings"
)

const (
	statusPending         = "pending"
	statusValidated       = "validated"
	statusWindowShown     = "window_shown"
	statusClipboardCopied = "clipboard_copied"
	statusDropAccepted    = "drop_accepted"
	statusDropCancelled   = "drop_cancelled"
	statusFailed          = "failed"
)

var allowedFormats = map[string]bool{
	"PNG": true, "JPG": true, "GIF": true, "MP4": true, "SVG": true,
	"AI": true, "PDF": true, "EPS": true, "PPTX": true, "HTML": true, "OTHER": true,
}

type FileIdentity struct {
	FilePath   string `json:"file_path"`
	ProjectID  string `json:"project_id,omitempty"`
	ArtifactID string `json:"artifact_id,omitempty"`
	Revision   *int64 `json:"revision,omitempty"`
	Format     string `json:"format,omitempty"`
	Title      string `json:"title,omitempty"`
}

type FileSnapshot struct {
	Path          string `json:"path"`
	Name          string `json:"name"`
	SizeBytes     int64  `json:"size_bytes"`
	MtimeUnix     int64  `json:"mtime"`
	MtimeUnixNano int64  `json:"mtime_unix_nano"`
	Format        string `json:"format"`
	SHA256        string `json:"sha256"`
	Readable      bool   `json:"readable"`
}

type ValidatedFile struct {
	Identity FileIdentity `json:"identity"`
	Snapshot FileSnapshot `json:"file"`
	Title    string       `json:"title"`
	Resolved bool         `json:"resolved"`
}

type ValidationError struct {
	Code       string `json:"code"`
	Message    string `json:"message"`
	Win32Error uint32 `json:"win32_error,omitempty"`
	Path       string `json:"path,omitempty"`
}

func (e *ValidationError) Error() string {
	if e.Win32Error != 0 {
		return fmt.Sprintf("%s: %s (win32_error=%d)", e.Code, e.Message, e.Win32Error)
	}
	return e.Code + ": " + e.Message
}

func formatFromPath(path string) string {
	switch strings.ToLower(filepath.Ext(path)) {
	case ".png":
		return "PNG"
	case ".jpg", ".jpeg":
		return "JPG"
	case ".gif":
		return "GIF"
	case ".mp4":
		return "MP4"
	case ".svg":
		return "SVG"
	case ".ai":
		return "AI"
	case ".pdf":
		return "PDF"
	case ".eps":
		return "EPS"
	case ".pptx":
		return "PPTX"
	case ".html", ".htm":
		return "HTML"
	default:
		return "OTHER"
	}
}

// sniffMagic returns a concrete format when the header carries a recognizable
// signature. An empty result means "unidentified"; callers then rely on the
// extension. A non-empty result that differs from the extension is rejected.
func sniffMagic(header []byte) string {
	if len(header) == 0 {
		return ""
	}
	if len(header) >= 8 && header[0] == 0x89 && header[1] == 'P' && header[2] == 'N' && header[3] == 'G' &&
		header[4] == 0x0D && header[5] == 0x0A && header[6] == 0x1A && header[7] == 0x0A {
		return "PNG"
	}
	if len(header) >= 3 && header[0] == 0xFF && header[1] == 0xD8 && header[2] == 0xFF {
		return "JPG"
	}
	if len(header) >= 6 && (string(header[:6]) == "GIF87a" || string(header[:6]) == "GIF89a") {
		return "GIF"
	}
	if len(header) >= 5 && string(header[:5]) == "%PDF-" {
		return "PDF"
	}
	if len(header) >= 12 && string(header[4:8]) == "ftyp" {
		return "MP4"
	}
	if len(header) >= 4 && header[0] == 'P' && header[1] == 'K' && header[2] == 3 && header[3] == 4 {
		return "ZIP"
	}
	trimmed := strings.TrimSpace(strings.ToLower(string(header)))
	if strings.HasPrefix(trimmed, "\xef\xbb\xbf") {
		trimmed = strings.TrimSpace(strings.TrimPrefix(trimmed, "\xef\xbb\xbf"))
	}
	if strings.Contains(trimmed, "<svg") {
		return "SVG"
	}
	if strings.HasPrefix(trimmed, "<!doctype html") || strings.HasPrefix(trimmed, "<html") || strings.Contains(trimmed, "<html") {
		return "HTML"
	}
	if strings.HasPrefix(trimmed, "%!ps") || strings.HasPrefix(trimmed, "%!") {
		return "POSTSCRIPT"
	}
	return ""
}

func magicMatchesFormat(actualFormat, magic string) bool {
	if magic == "" {
		return true
	}
	switch actualFormat {
	case "OTHER":
		return true
	case "PPTX":
		return magic == "ZIP"
	case "AI":
		return magic == "PDF" || magic == "POSTSCRIPT"
	case "EPS":
		return magic == "POSTSCRIPT"
	default:
		return magic == actualFormat
	}
}

func normalizeFormat(s string) string {
	f := strings.ToUpper(strings.TrimSpace(s))
	if f == "JPEG" {
		f = "JPG"
	}
	return f
}

func canonicalPathKey(p string) string {
	abs, err := filepath.Abs(p)
	if err != nil {
		abs = filepath.Clean(p)
	}
	if resolved, rerr := filepath.EvalSymlinks(abs); rerr == nil {
		abs = resolved
	} else {
		abs = filepath.Clean(abs)
	}
	return strings.ToLower(filepath.Clean(abs))
}

func canonicalProjectPath(p string) string {
	abs, err := filepath.Abs(p)
	if err != nil {
		abs = p
	}
	if resolved, rerr := filepath.EvalSymlinks(abs); rerr == nil {
		abs = resolved
	} else {
		abs = filepath.Clean(abs)
	}
	return strings.ToLower(filepath.Clean(abs))
}

func deriveProjectID(canonicalPath string) string {
	sum := sha256.Sum256([]byte(canonicalPath))
	return "proj_" + hex.EncodeToString(sum[:])[:12]
}

func deriveArtifactID(projectID, relPath string) string {
	norm := strings.ToLower(strings.TrimSpace(strings.ReplaceAll(relPath, "\\", "/")))
	sum := sha256.Sum256([]byte(projectID + ":" + norm))
	return "art_" + hex.EncodeToString(sum[:])[:12]
}

func isValidProjectID(s string) bool {
	if len(s) != len("proj_")+12 || !strings.HasPrefix(s, "proj_") {
		return false
	}
	for _, c := range s[len("proj_"):] {
		if !((c >= '0' && c <= '9') || (c >= 'a' && c <= 'f')) {
			return false
		}
	}
	return true
}

func isValidArtifactID(s string) bool {
	if len(s) != len("art_")+12 || !strings.HasPrefix(s, "art_") {
		return false
	}
	for _, c := range s[len("art_"):] {
		if !((c >= '0' && c <= '9') || (c >= 'a' && c <= 'f')) {
			return false
		}
	}
	return true
}

type flexInt64 int64

func (f *flexInt64) UnmarshalJSON(b []byte) error {
	s := strings.TrimSpace(string(b))
	if s == "" || s == "null" {
		return fmt.Errorf("null integer")
	}
	if len(s) >= 2 && s[0] == '"' && s[len(s)-1] == '"' {
		var str string
		if err := json.Unmarshal(b, &str); err != nil {
			return err
		}
		s = strings.TrimSpace(str)
		if s == "" {
			return fmt.Errorf("empty integer")
		}
	}
	var n json.Number
	if err := json.Unmarshal([]byte(s), &n); err != nil {
		return err
	}
	v, err := n.Int64()
	if err != nil {
		return err
	}
	*f = flexInt64(v)
	return nil
}

func int64PtrFromFlex(f *flexInt64) *int64 {
	if f == nil {
		return nil
	}
	v := int64(*f)
	return &v
}

type artifactMeta struct {
	ArtifactID         string
	ProjectID          string
	Name               string
	RelPath            string
	Format             string
	Role               string
	VerificationStatus string
	SizeBytes          int64
	SHA256             string
	RenderRevision     *int64
	SourceRevision     *int64
}

type artifactMetaJSON struct {
	ArtifactID         string     `json:"artifact_id"`
	ProjectID          string     `json:"project_id"`
	Name               string     `json:"name"`
	RelPath            string     `json:"rel_path"`
	Format             string     `json:"format"`
	Role               string     `json:"role"`
	VerificationStatus string     `json:"verification_status"`
	SizeBytes          int64      `json:"size_bytes"`
	SHA256             string     `json:"sha256"`
	RenderRevision     *flexInt64 `json:"render_revision"`
	SourceRevision     *flexInt64 `json:"source_revision"`
}

func (raw artifactMetaJSON) toMeta() artifactMeta {
	return artifactMeta{
		ArtifactID:         strings.TrimSpace(raw.ArtifactID),
		ProjectID:          strings.TrimSpace(raw.ProjectID),
		Name:               strings.TrimSpace(raw.Name),
		RelPath:            strings.ReplaceAll(strings.TrimSpace(raw.RelPath), "\\", "/"),
		Format:             normalizeFormat(raw.Format),
		Role:               strings.TrimSpace(raw.Role),
		VerificationStatus: strings.TrimSpace(raw.VerificationStatus),
		SizeBytes:          raw.SizeBytes,
		SHA256:             strings.ToLower(strings.TrimSpace(raw.SHA256)),
		RenderRevision:     int64PtrFromFlex(raw.RenderRevision),
		SourceRevision:     int64PtrFromFlex(raw.SourceRevision),
	}
}

type projectMetadata struct {
	DeclaredProjectID string
	Revision          *int64
	Artifacts         []artifactMeta
}

func normalizeRelKey(rel string) string {
	rel = strings.ReplaceAll(rel, "\\", "/")
	rel = strings.TrimSpace(rel)
	for strings.HasPrefix(rel, "./") {
		rel = strings.TrimPrefix(rel, "./")
	}
	return strings.ToLower(rel)
}

func (m *projectMetadata) findArtifact(relSlash string) *artifactMeta {
	if m == nil {
		return nil
	}
	want := normalizeRelKey(relSlash)
	base := want
	if idx := strings.LastIndex(want, "/"); idx >= 0 {
		base = want[idx+1:]
	}
	for i := range m.Artifacts {
		entry := &m.Artifacts[i]
		key := normalizeRelKey(entry.RelPath)
		if key != "" && key == want {
			return entry
		}
	}
	for i := range m.Artifacts {
		entry := &m.Artifacts[i]
		key := normalizeRelKey(entry.RelPath)
		if key != "" && key == base {
			return entry
		}
		if entry.Name != "" && strings.ToLower(entry.Name) == base && key == "" {
			return entry
		}
	}
	return nil
}

func readProjectMetadata(projectRoot string) projectMetadata {
	meta := projectMetadata{}
	data, err := os.ReadFile(filepath.Join(projectRoot, "project.json"))
	if err != nil {
		return meta
	}
	data = stripUTF8BOM(data)
	var raw struct {
		ProjectID string          `json:"project_id"`
		Revision  *flexInt64      `json:"revision"`
		Artifacts json.RawMessage `json:"artifacts"`
	}
	if json.Unmarshal(data, &raw) != nil {
		return meta
	}
	if isValidProjectID(raw.ProjectID) {
		meta.DeclaredProjectID = raw.ProjectID
	}
	meta.Revision = int64PtrFromFlex(raw.Revision)
	meta.Artifacts = parseArtifactsRaw(raw.Artifacts)
	return meta
}

func parseArtifactsRaw(raw json.RawMessage) []artifactMeta {
	trimmed := strings.TrimSpace(string(raw))
	if trimmed == "" || trimmed == "null" {
		return nil
	}
	var out []artifactMeta
	if strings.HasPrefix(trimmed, "[") {
		var list []artifactMetaJSON
		if json.Unmarshal(raw, &list) == nil {
			for _, item := range list {
				out = append(out, item.toMeta())
			}
		}
		return out
	}
	if strings.HasPrefix(trimmed, "{") {
		var obj map[string]artifactMetaJSON
		if json.Unmarshal(raw, &obj) == nil {
			for key, item := range obj {
				m := item.toMeta()
				if m.RelPath == "" {
					m.RelPath = key
				}
				out = append(out, m)
			}
		}
	}
	return out
}

func stripUTF8BOM(b []byte) []byte {
	if len(b) >= 3 && b[0] == 0xEF && b[1] == 0xBB && b[2] == 0xBF {
		return b[3:]
	}
	return b
}

func validateFormatAndRead(absPath string, identity FileIdentity) (*FileSnapshot, string, *ValidationError) {
	f, err := os.Open(absPath)
	if err != nil {
		if os.IsNotExist(err) {
			return nil, "", &ValidationError{Code: "FILE_NOT_FOUND", Message: "file does not exist: " + absPath, Win32Error: osErrCode(err), Path: absPath}
		}
		if os.IsPermission(err) {
			return nil, "", &ValidationError{Code: "FILE_UNREADABLE", Message: "permission denied: " + absPath, Win32Error: osErrCode(err), Path: absPath}
		}
		return nil, "", &ValidationError{Code: "FILE_UNREADABLE", Message: "cannot open file: " + err.Error(), Win32Error: osErrCode(err), Path: absPath}
	}
	defer f.Close()
	fi, err := f.Stat()
	if err != nil {
		return nil, "", &ValidationError{Code: "FILE_UNREADABLE", Message: "cannot stat file: " + err.Error(), Win32Error: osErrCode(err), Path: absPath}
	}
	if !fi.Mode().IsRegular() {
		return nil, "", &ValidationError{Code: "FILE_NOT_REGULAR", Message: "path is not a regular file: " + absPath, Path: absPath}
	}
	header := make([]byte, 512)
	n, rerr := f.Read(header)
	if rerr != nil && rerr != io.EOF {
		return nil, "", &ValidationError{Code: "FILE_UNREADABLE", Message: "cannot read file: " + rerr.Error(), Win32Error: osErrCode(rerr), Path: absPath}
	}
	header = header[:n]
	actualFormat := formatFromPath(absPath)
	supplied := normalizeFormat(identity.Format)
	if supplied != "" {
		if !allowedFormats[supplied] {
			return nil, "", &ValidationError{Code: "INVALID_FORMAT", Message: "unsupported format: " + identity.Format, Path: absPath}
		}
		if supplied != actualFormat {
			return nil, "", &ValidationError{
				Code:    "FORMAT_MISMATCH",
				Message: fmt.Sprintf("supplied format %s does not match file extension (%s)", supplied, actualFormat),
				Path:    absPath,
			}
		}
	}
	magic := sniffMagic(header)
	if !magicMatchesFormat(actualFormat, magic) {
		return nil, "", &ValidationError{
			Code:    "FORMAT_MISMATCH",
			Message: fmt.Sprintf("file content looks like %s but path/format is %s", magic, actualFormat),
			Path:    absPath,
		}
	}
	if _, serr := f.Seek(0, io.SeekStart); serr != nil {
		return nil, "", &ValidationError{Code: "FILE_UNREADABLE", Message: "seek failed: " + serr.Error(), Win32Error: osErrCode(serr), Path: absPath}
	}
	hasher := sha256.New()
	if _, herr := io.Copy(hasher, f); herr != nil {
		return nil, "", &ValidationError{Code: "FILE_UNREADABLE", Message: "read failed: " + herr.Error(), Win32Error: osErrCode(herr), Path: absPath}
	}
	snap := &FileSnapshot{
		Path:          absPath,
		Name:          filepath.Base(absPath),
		SizeBytes:     fi.Size(),
		MtimeUnix:     fi.ModTime().Unix(),
		MtimeUnixNano: fi.ModTime().UnixNano(),
		Format:        actualFormat,
		SHA256:        hex.EncodeToString(hasher.Sum(nil)),
		Readable:      true,
	}
	identity.Format = actualFormat
	return snap, actualFormat, nil
}

func registryCandidatePaths(projectRoot string) []string {
	var out []string
	seen := map[string]bool{}
	add := func(p string) {
		if strings.TrimSpace(p) == "" {
			return
		}
		key := canonicalPathKey(p)
		if seen[key] {
			return
		}
		seen[key] = true
		out = append(out, p)
	}
	if env := strings.TrimSpace(os.Getenv("ARTBOARD_ARTIFACT_REGISTRY")); env != "" {
		if fi, err := os.Stat(env); err == nil && fi.IsDir() {
			add(filepath.Join(env, "artifacts.json"))
		} else {
			add(env)
		}
	}
	if projectRoot != "" {
		add(filepath.Join(projectRoot, "artifacts.json"))
	}
	return out
}

func (v *IdentityValidator) lookupRegistryEntry(artifactID, projectRoot string) (*artifactMeta, string) {
	for _, p := range registryCandidatePaths(projectRoot) {
		data, err := os.ReadFile(p)
		if err != nil {
			continue
		}
		var reg struct {
			Artifacts []artifactMetaJSON `json:"artifacts"`
		}
		if json.Unmarshal(stripUTF8BOM(data), &reg) != nil {
			continue
		}
		for _, raw := range reg.Artifacts {
			entry := raw.toMeta()
			if entry.ArtifactID == artifactID {
				e := entry
				return &e, p
			}
		}
	}
	return nil, ""
}

func studioIndexProjectMatches(projectID, canonicalProject string) bool {
	var candidates []string
	if env := strings.TrimSpace(os.Getenv("ARTBOARD_STUDIO_INDEX")); env != "" {
		if fi, err := os.Stat(env); err == nil && fi.IsDir() {
			candidates = append(candidates, filepath.Join(env, "index.json"))
		} else {
			candidates = append(candidates, env)
		}
	} else {
		if dataDir := strings.TrimSpace(os.Getenv("ARTBOARD_STUDIO_DATA")); dataDir != "" {
			candidates = append(candidates, filepath.Join(dataDir, "index.json"))
		} else if local := strings.TrimSpace(os.Getenv("LOCALAPPDATA")); local != "" {
			candidates = append(candidates, filepath.Join(local, "ArtboardStudio", "index.json"))
		}
	}
	for _, p := range candidates {
		data, err := os.ReadFile(p)
		if err != nil {
			continue
		}
		var idx struct {
			Projects map[string]struct {
				CanonicalPath string `json:"canonical_path"`
			} `json:"projects"`
		}
		if json.Unmarshal(stripUTF8BOM(data), &idx) != nil {
			continue
		}
		ent, ok := idx.Projects[projectID]
		if !ok || ent.CanonicalPath == "" {
			continue
		}
		if canonicalPathKey(ent.CanonicalPath) == canonicalProject {
			return true
		}
	}
	return false
}
