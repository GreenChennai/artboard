//go:build windows

package main

import (
	"encoding/json"
	"fmt"
	"os"
	"path/filepath"
	"strconv"
	"strings"
)

type showDragRequest struct {
	FilePath        string          `json:"file_path"`
	Path            string          `json:"path"`
	ProjectID       string          `json:"project_id"`
	ArtifactID      string          `json:"artifact_id"`
	Revision        json.RawMessage `json:"revision"`
	Format          string          `json:"format"`
	Title           string          `json:"title"`
	Name            string          `json:"name"`
	CopyToClipboard *bool           `json:"copy_to_clipboard"`
}

func parseRevisionRaw(raw json.RawMessage) (*int64, error) {
	s := strings.TrimSpace(string(raw))
	if s == "" || s == "null" {
		return nil, nil
	}
	if len(s) >= 2 && s[0] == '"' && s[len(s)-1] == '"' {
		var str string
		if err := json.Unmarshal(raw, &str); err != nil {
			return nil, err
		}
		s = strings.TrimSpace(str)
		if s == "" {
			return nil, nil
		}
	}
	v, err := strconv.ParseInt(s, 10, 64)
	if err != nil {
		return nil, err
	}
	return &v, nil
}

func decodeShowDragRequest(body []byte) (FileIdentity, bool, *ValidationError) {
	var req showDragRequest
	if err := json.Unmarshal(body, &req); err != nil {
		return FileIdentity{}, true, &ValidationError{Code: "INVALID_JSON", Message: "invalid JSON body: " + err.Error()}
	}
	path := strings.TrimSpace(req.FilePath)
	if path == "" {
		// Legacy Studio callers send {"path": "...", "name": "..."}, which is
		// still an explicit file path (never a directory "latest" guess).
		path = strings.TrimSpace(req.Path)
	}
	title := strings.TrimSpace(req.Title)
	if title == "" {
		title = strings.TrimSpace(req.Name)
	}
	rev, rerr := parseRevisionRaw(req.Revision)
	if rerr != nil {
		return FileIdentity{}, true, &ValidationError{Code: "INVALID_REVISION", Message: "revision must be an integer: " + rerr.Error()}
	}
	copyClipboard := true
	if req.CopyToClipboard != nil {
		copyClipboard = *req.CopyToClipboard
	}
	identity := FileIdentity{
		FilePath:   path,
		ProjectID:  strings.TrimSpace(req.ProjectID),
		ArtifactID: strings.TrimSpace(req.ArtifactID),
		Revision:   rev,
		Format:     strings.TrimSpace(req.Format),
		Title:      title,
	}
	return identity, copyClipboard, nil
}

type IdentityValidator struct {
	WorkspaceRoot string
}

type projectResolution struct {
	Root       string
	Canonical  string
	DeclaredID string
	DerivedID  string
	Meta       projectMetadata
	Found      bool
}

func buildProjectResolution(dir string) projectResolution {
	abs, err := filepath.Abs(dir)
	if err != nil {
		abs = filepath.Clean(dir)
	}
	canonical := canonicalProjectPath(abs)
	meta := readProjectMetadata(abs)
	return projectResolution{
		Root:       abs,
		Canonical:  canonical,
		DeclaredID: meta.DeclaredProjectID,
		DerivedID:  deriveProjectID(canonical),
		Meta:       meta,
		Found:      true,
	}
}

func (v *IdentityValidator) resolveProjectForFile(absPath string) projectResolution {
	ws := strings.TrimSpace(v.WorkspaceRoot)
	if ws != "" {
		wsAbs, err := filepath.Abs(ws)
		if err == nil {
			rel, rerr := filepath.Rel(wsAbs, absPath)
			if rerr == nil && rel != "." && rel != ".." && !strings.HasPrefix(rel, ".."+string(os.PathSeparator)) && !filepath.IsAbs(rel) {
				seg := strings.SplitN(filepath.ToSlash(rel), "/", 2)[0]
				if seg != "" && seg != "." && seg != ".." {
					cand := filepath.Join(wsAbs, filepath.FromSlash(seg))
					if fi, serr := os.Stat(cand); serr == nil && fi.IsDir() {
						return buildProjectResolution(cand)
					}
				}
			}
			// Case-insensitive fallback using canonical keys: recompute the
			// relative path from the canonical workspace spelling.
			canWs := canonicalPathKey(wsAbs)
			canFile := canonicalPathKey(absPath)
			if strings.HasPrefix(canFile, strings.TrimSuffix(canWs, string(os.PathSeparator))+string(os.PathSeparator)) {
				rest := strings.TrimPrefix(canFile, strings.TrimSuffix(canWs, string(os.PathSeparator))+string(os.PathSeparator))
				seg := strings.SplitN(rest, "/", 2)[0]
				if seg != "" {
					// Resolve actual case by scanning directory entries.
					if entries, rerr := os.ReadDir(wsAbs); rerr == nil {
						for _, ent := range entries {
							if ent.IsDir() && strings.ToLower(ent.Name()) == strings.ToLower(seg) {
								return buildProjectResolution(filepath.Join(wsAbs, ent.Name()))
							}
						}
					}
				}
			}
		}
	}
	// Fallback: climb a few ancestors looking for project.json.
	cur := filepath.Dir(absPath)
	for i := 0; i < 4; i++ {
		if fi, err := os.Stat(filepath.Join(cur, "project.json")); err == nil && !fi.IsDir() {
			return buildProjectResolution(cur)
		}
		parent := filepath.Dir(cur)
		if parent == cur {
			break
		}
		cur = parent
	}
	return projectResolution{}
}

func (v *IdentityValidator) ValidateIdentity(identity FileIdentity) (*ValidatedFile, *ValidationError) {
	rawPath := strings.TrimSpace(identity.FilePath)
	if rawPath == "" {
		return nil, &ValidationError{Code: "MISSING_FILE_PATH", Message: "file_path is required; tray never guesses the latest file"}
	}
	if strings.IndexByte(rawPath, 0) >= 0 {
		return nil, &ValidationError{Code: "INVALID_FILE_PATH", Message: "file_path contains NUL"}
	}
	absPath, err := filepath.Abs(rawPath)
	if err != nil {
		return nil, &ValidationError{Code: "INVALID_FILE_PATH", Message: "cannot resolve path: " + err.Error(), Win32Error: osErrCode(err), Path: rawPath}
	}
	absPath = filepath.Clean(absPath)

	snapshot, actualFormat, verr := validateFormatAndRead(absPath, identity)
	if verr != nil {
		return nil, verr
	}

	project := v.resolveProjectForFile(absPath)
	projectRoot := ""
	projectID := ""
	projectMeta := projectMetadata{}
	if project.Found {
		projectRoot = project.Root
		projectMeta = project.Meta
		if project.DeclaredID != "" {
			projectID = project.DeclaredID
		} else {
			projectID = project.DerivedID
		}
	}

	// --- project_id identity verification ---
	if identity.ProjectID != "" {
		if !isValidProjectID(identity.ProjectID) {
			return nil, &ValidationError{Code: "INVALID_PROJECT_ID", Message: "project_id must match proj_<12 lowercase hex>: " + identity.ProjectID, Path: absPath}
		}
		if !project.Found {
			return nil, &ValidationError{Code: "PROJECT_ID_UNVERIFIABLE", Message: "cannot resolve project directory for project_id " + identity.ProjectID, Path: absPath}
		}
		matched := false
		if project.DeclaredID != "" {
			matched = identity.ProjectID == project.DeclaredID
		} else {
			matched = identity.ProjectID == project.DerivedID
		}
		if !matched {
			matched = studioIndexProjectMatches(identity.ProjectID, project.Canonical)
		}
		if !matched {
			expected := project.DeclaredID
			if expected == "" {
				expected = project.DerivedID
			}
			return nil, &ValidationError{
				Code:    "PROJECT_ID_MISMATCH",
				Message: fmt.Sprintf("project_id %s does not match project %s (expected %s)", identity.ProjectID, project.Root, expected),
				Path:    absPath,
			}
		}
		projectID = identity.ProjectID
	}

	relKey := ""
	if projectRoot != "" {
		if rel, rerr := filepath.Rel(projectRoot, absPath); rerr == nil && rel != "." && rel != ".." && !strings.HasPrefix(rel, ".."+string(os.PathSeparator)) && !filepath.IsAbs(rel) {
			relKey = normalizeRelKey(filepath.ToSlash(rel))
		}
	}

	// --- artifact_id identity verification ---
	var regEntry *artifactMeta
	if identity.ArtifactID != "" {
		if !isValidArtifactID(identity.ArtifactID) {
			return nil, &ValidationError{Code: "INVALID_ARTIFACT_ID", Message: "artifact_id must match art_<12 lowercase hex>: " + identity.ArtifactID, Path: absPath}
		}
		localMatched := false
		localExpected := ""
		if projectRoot != "" && projectID != "" && relKey != "" {
			localExpected = deriveArtifactID(projectID, relKey)
			if m := projectMeta.findArtifact(relKey); m != nil && m.ArtifactID != "" {
				localExpected = m.ArtifactID
			}
			localMatched = identity.ArtifactID == localExpected
		}

		entry, regPath := v.lookupRegistryEntry(identity.ArtifactID, projectRoot)
		var conflict string
		registryMatched := false
		if entry != nil {
			registryMatched = true
			if projectID != "" && entry.ProjectID != "" && entry.ProjectID != projectID {
				conflict = fmt.Sprintf("registry %s project_id=%s does not match project_id=%s", regPath, entry.ProjectID, projectID)
			}
			if conflict == "" && projectRoot != "" && entry.RelPath != "" {
				expectedPath := filepath.Clean(filepath.Join(projectRoot, filepath.FromSlash(entry.RelPath)))
				if canonicalPathKey(expectedPath) != canonicalPathKey(absPath) {
					conflict = fmt.Sprintf("registry %s rel_path=%s resolves to %s, not %s", regPath, entry.RelPath, expectedPath, absPath)
				}
			}
			if conflict == "" && projectRoot == "" && entry.Name != "" && entry.Name != snapshot.Name {
				conflict = fmt.Sprintf("registry %s name=%s does not match file name %s", regPath, entry.Name, snapshot.Name)
			}
			if conflict == "" && entry.Format != "" && normalizeFormat(entry.Format) != actualFormat {
				conflict = fmt.Sprintf("registry %s format=%s does not match file format %s", regPath, entry.Format, actualFormat)
			}
			if conflict == "" && entry.SizeBytes > 0 && entry.SizeBytes != snapshot.SizeBytes {
				conflict = fmt.Sprintf("registry %s size_bytes=%d does not match file size %d", regPath, entry.SizeBytes, snapshot.SizeBytes)
			}
			if conflict == "" && entry.SHA256 != "" && !strings.EqualFold(entry.SHA256, snapshot.SHA256) {
				conflict = fmt.Sprintf("registry %s sha256 does not match file content", regPath)
			}
			if conflict == "" && (entry.VerificationStatus == "rejected" || entry.VerificationStatus == "unverified" || strings.Contains(strings.ToLower(entry.RelPath), ".unverified")) {
				return nil, &ValidationError{Code: "ARTIFACT_UNTRUSTED", Message: "artifact is unverified/rejected and cannot be delivered: " + identity.ArtifactID, Path: absPath}
			}
			if conflict == "" {
				regEntry = entry
			}
		}
		if conflict != "" {
			return nil, &ValidationError{Code: "ARTIFACT_METADATA_MISMATCH", Message: conflict, Path: absPath}
		}
		if !localMatched && !registryMatched {
			if localExpected == "" && entry == nil {
				return nil, &ValidationError{Code: "ARTIFACT_ID_UNVERIFIABLE", Message: "cannot verify artifact_id without project metadata or registry entry: " + identity.ArtifactID, Path: absPath}
			}
			msg := "artifact_id " + identity.ArtifactID + " does not match file identity"
			if localExpected != "" {
				msg += " (expected " + localExpected + ")"
			}
			return nil, &ValidationError{Code: "ARTIFACT_ID_MISMATCH", Message: msg, Path: absPath}
		}
	}

	// --- revision consistency ---
	if identity.Revision != nil {
		var expected []int64
		addRev := func(v *int64) {
			if v == nil {
				return
			}
			for _, e := range expected {
				if e == *v {
					return
				}
			}
			expected = append(expected, *v)
		}
		if regEntry != nil {
			addRev(regEntry.RenderRevision)
			addRev(regEntry.SourceRevision)
		}
		if projectMetaFound(projectRoot, projectMeta) && relKey != "" {
			if m := projectMeta.findArtifact(relKey); m != nil {
				addRev(m.RenderRevision)
				addRev(m.SourceRevision)
			}
		}
		if len(expected) == 0 && projectRoot != "" {
			addRev(projectMeta.Revision)
		}
		if len(expected) > 0 {
			ok := false
			for _, e := range expected {
				if *identity.Revision == e {
					ok = true
					break
				}
			}
			if !ok {
				return nil, &ValidationError{
					Code:    "REVISION_MISMATCH",
					Message: fmt.Sprintf("revision %d does not match metadata (expected %v)", *identity.Revision, expected),
					Path:    absPath,
				}
			}
		} else if *identity.Revision != 0 {
			return nil, &ValidationError{
				Code:    "REVISION_UNVERIFIABLE",
				Message: fmt.Sprintf("revision %d cannot be verified without project/registry metadata", *identity.Revision),
				Path:    absPath,
			}
		}
	}

	// --- title / display name ---
	title := strings.TrimSpace(identity.Title)
	if title == "" {
		if regEntry != nil && regEntry.Name != "" {
			title = regEntry.Name
		} else if projectRoot != "" && relKey != "" {
			if m := projectMeta.findArtifact(relKey); m != nil && m.Name != "" {
				title = m.Name
			}
		}
		if title == "" {
			title = snapshot.Name
		}
	}
	title = strings.ReplaceAll(title, "\x00", "")

	outIdentity := identity
	outIdentity.FilePath = absPath
	outIdentity.Format = actualFormat
	outIdentity.Title = title
	return &ValidatedFile{
		Identity: outIdentity,
		Snapshot: *snapshot,
		Title:    title,
		Resolved: true,
	}, nil
}

func projectMetaFound(projectRoot string, meta projectMetadata) bool {
	return projectRoot != "" && (meta.Revision != nil || len(meta.Artifacts) > 0 || meta.DeclaredProjectID != "")
}

func (v *IdentityValidator) Revalidate(prev *ValidatedFile) (*ValidatedFile, *ValidationError) {
	if prev == nil {
		return nil, &ValidationError{Code: "NO_CURRENT_FILE", Message: "no validated file selected"}
	}
	cur, verr := v.ValidateIdentity(prev.Identity)
	if verr != nil {
		return nil, verr
	}
	if cur.Snapshot.Path != prev.Snapshot.Path ||
		cur.Snapshot.SHA256 != prev.Snapshot.SHA256 ||
		cur.Snapshot.SizeBytes != prev.Snapshot.SizeBytes {
		return nil, &ValidationError{
			Code:    "FILE_CHANGED",
			Message: "file changed after selection (path/size/sha256 mismatch); refusing delivery",
			Path:    cur.Snapshot.Path,
		}
	}
	return cur, nil
}

type dragOutcome struct {
	Status      string `json:"status"`
	HRESULT     int32  `json:"hresult"`
	HRESULTText string `json:"hresult_text"`
	Effect      uint32 `json:"effect"`
	EffectName  string `json:"effect_name"`
	ErrorCode   string `json:"error_code,omitempty"`
	Error       string `json:"error,omitempty"`
	Win32Error  uint32 `json:"win32_error,omitempty"`
}

func dragEffectName(effect uint32) string {
	if effect == DROPEFFECT_NONE {
		return "NONE"
	}
	var parts []string
	if effect&DROPEFFECT_COPY != 0 {
		parts = append(parts, "COPY")
	}
	if effect&DROPEFFECT_MOVE != 0 {
		parts = append(parts, "MOVE")
	}
	if effect&DROPEFFECT_LINK != 0 {
		parts = append(parts, "LINK")
	}
	if effect&DROPEFFECT_SCROLL != 0 {
		parts = append(parts, "SCROLL")
	}
	if len(parts) == 0 {
		return fmt.Sprintf("0x%08X", effect)
	}
	return strings.Join(parts, "|")
}

// classifyDragResult implements the strict DoDragDrop receipt state machine.
func classifyDragResult(hr int32, effect uint32) dragOutcome {
	out := dragOutcome{
		HRESULT:     hr,
		HRESULTText: fmt.Sprintf("0x%08X", uint32(hr)),
		Effect:      effect,
		EffectName:  dragEffectName(effect),
	}
	switch uint32(hr) {
	case DRAGDROP_S_DROP:
		if effect != DROPEFFECT_NONE {
			out.Status = statusDropAccepted
		} else {
			out.Status = statusDropCancelled
			out.ErrorCode = "EFFECT_NONE"
			out.Error = "DoDragDrop returned DRAGDROP_S_DROP with DROPEFFECT_NONE"
		}
	case DRAGDROP_S_CANCEL:
		out.Status = statusDropCancelled
		out.ErrorCode = "CANCELLED_BY_USER"
		out.Error = "DoDragDrop returned DRAGDROP_S_CANCEL"
	default:
		out.Status = statusFailed
		if hr < 0 {
			out.ErrorCode = "HRESULT_ERROR"
			out.Error = fmt.Sprintf("DoDragDrop failed with HRESULT=0x%08X", uint32(hr))
		} else {
			out.ErrorCode = "UNEXPECTED_HRESULT"
			out.Error = fmt.Sprintf("DoDragDrop returned unexpected HRESULT=0x%08X", uint32(hr))
		}
	}
	return out
}
