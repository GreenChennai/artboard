//go:build windows

package main

import (
	"encoding/binary"
	"fmt"
	"path/filepath"
	"strings"
	"testing"
	"time"
	"unicode/utf16"
)

type clipboardBackup struct {
	hasHDROP bool
	hdrop    []string
	hasText  bool
	text     string
}

func saveClipboardState() clipboardBackup {
	var b clipboardBackup
	if _, err := openClipboardRetry(5, 20*time.Millisecond); err != nil {
		return b
	}
	defer procCloseClipboard.Call()
	if has, _, _ := procIsClipboardFormat.Call(CF_HDROP); has != 0 {
		if h, _, _ := procGetClipboardData.Call(CF_HDROP); h != 0 {
			if paths, perr := parseHDropGlobal(h); perr == nil {
				b.hasHDROP = true
				b.hdrop = paths
			} else if paths2, qerr := queryHDropViaShell(h); qerr == nil {
				b.hasHDROP = true
				b.hdrop = paths2
			}
		}
	}
	if has, _, _ := procIsClipboardFormat.Call(CF_UNICODETEXT); has != 0 {
		if h, _, _ := procGetClipboardData.Call(CF_UNICODETEXT); h != 0 {
			size := int(globalSize(h))
			if size > 0 {
				if ptr, lerr := lockHGlobal(h); lerr == nil {
					raw := readBytesAt(ptr, size)
					unlockHGlobal(h)
					var units []uint16
					for i := 0; i+1 < len(raw); i += 2 {
						u := binary.LittleEndian.Uint16(raw[i : i+2])
						if u == 0 {
							break
						}
						units = append(units, u)
					}
					b.hasText = true
					b.text = string(utf16.Decode(units))
				}
			}
		}
	}
	return b
}

func setClipboardRawFormats(hdropPaths []string, hasHDROP bool, text string, hasText bool) error {
	var pending []uintptr
	freePending := func() {
		for _, h := range pending {
			procGlobalFree.Call(h)
		}
		pending = nil
	}
	var hdropMem uintptr
	if hasHDROP && len(hdropPaths) > 0 {
		h, err := allocHDropGlobal(hdropPaths)
		if err != nil {
			return err
		}
		hdropMem = h
	}
	var textMem uintptr
	if hasText {
		u, err := syscallUTF16(text)
		if err != nil {
			if hdropMem != 0 {
				procGlobalFree.Call(hdropMem)
			}
			return err
		}
		payload := make([]byte, len(u)*2)
		for i, v := range u {
			binary.LittleEndian.PutUint16(payload[i*2:], v)
		}
		h, err := allocMoveableHGlobal(len(payload))
		if err != nil {
			if hdropMem != 0 {
				procGlobalFree.Call(hdropMem)
			}
			return err
		}
		ptr, lerr := lockHGlobal(h)
		if lerr != nil {
			procGlobalFree.Call(h)
			if hdropMem != 0 {
				procGlobalFree.Call(hdropMem)
			}
			return lerr
		}
		writeBytesAt(ptr, payload)
		unlockHGlobal(h)
		textMem = h
	}
	if _, err := openClipboardRetry(10, 25*time.Millisecond); err != nil {
		if hdropMem != 0 {
			procGlobalFree.Call(hdropMem)
		}
		if textMem != 0 {
			procGlobalFree.Call(textMem)
		}
		return err
	}
	emptyOK, _, _ := procEmptyClipboard.Call()
	if emptyOK == 0 {
		procCloseClipboard.Call()
		if hdropMem != 0 {
			procGlobalFree.Call(hdropMem)
		}
		if textMem != 0 {
			procGlobalFree.Call(textMem)
		}
		return fmt.Errorf("EmptyClipboard failed")
	}
	if hdropMem != 0 {
		res, _, _ := procSetClipboardData.Call(CF_HDROP, hdropMem)
		if res == 0 {
			pending = append(pending, hdropMem)
			if textMem != 0 {
				pending = append(pending, textMem)
			}
			procCloseClipboard.Call()
			freePending()
			return fmt.Errorf("SetClipboardData(CF_HDROP) failed")
		}
	}
	if textMem != 0 {
		res, _, _ := procSetClipboardData.Call(CF_UNICODETEXT, textMem)
		if res == 0 {
			pending = append(pending, textMem)
			procCloseClipboard.Call()
			freePending()
			return fmt.Errorf("SetClipboardData(CF_UNICODETEXT) failed")
		}
	}
	procCloseClipboard.Call()
	return nil
}

func syscallUTF16(s string) ([]uint16, error) {
	if strings.IndexByte(s, 0) >= 0 {
		return nil, fmt.Errorf("NUL in string")
	}
	u := utf16.Encode([]rune(s))
	u = append(u, 0)
	return u, nil
}

func restoreClipboardState(b clipboardBackup) error {
	if b.hasHDROP || b.hasText {
		return setClipboardRawFormats(b.hdrop, b.hasHDROP, b.text, b.hasText)
	}
	// Nothing to restore: clear our test file handle from the clipboard.
	if _, err := openClipboardRetry(5, 20*time.Millisecond); err != nil {
		return err
	}
	procEmptyClipboard.Call()
	procCloseClipboard.Call()
	return nil
}

func createLongChineseSpaceClipboardFile(t *testing.T) string {
	t.Helper()
	base := t.TempDir()
	segs := []string{"中文 空格 剪贴板 测试 根目录"}
	for i := 0; i < 12; i++ {
		segs = append(segs, fmt.Sprintf("长路径 分段 %02d 中文 空格 测试", i))
	}
	for {
		full := filepath.Join(append(append([]string{base}, segs...), "最终 文件 名称 带空格 中文.png")...)
		if len(full) > 275 {
			break
		}
		segs = append(segs, fmt.Sprintf("延伸 分段 %02d 中文 空格", len(segs)))
	}
	path := filepath.Join(append(append([]string{base}, segs...), "最终 文件 名称 带空格 中文.png")...)
	writeMinimalPNG(t, path, []byte("clipboard-long-path-payload-中文 空格"))
	if len(path) <= 260 {
		t.Fatalf("clipboard test path too short: %d %s", len(path), path)
	}
	return path
}

func readClipboardRawPaths(t *testing.T) []string {
	t.Helper()
	if _, err := openClipboardRetry(5, 20*time.Millisecond); err != nil {
		t.Fatalf("open clipboard for raw read: %v", err)
	}
	defer procCloseClipboard.Call()
	h, _, _ := procGetClipboardData.Call(CF_HDROP)
	if h == 0 {
		t.Fatal("GetClipboardData(CF_HDROP) returned 0")
	}
	size := int(globalSize(h))
	if size <= 0 {
		paths, _, err := readClipboardHDROP()
		if err != nil {
			t.Fatalf("readClipboardHDROP fallback: %v", err)
		}
		return paths
	}
	ptr, err := lockHGlobal(h)
	if err != nil {
		t.Fatalf("GlobalLock clipboard hdrop: %v", err)
	}
	raw := readBytesAt(ptr, size)
	unlockHGlobal(h)
	paths, perr := parseHDROPFiles(raw)
	if perr != nil {
		t.Fatalf("parse raw clipboard DROPFILES: %v", perr)
	}
	return paths
}

func TestEncodeParseHDROPFilesRoundTrip(t *testing.T) {
	long := `C:\中文 目录\带 空格\` + strings.Repeat("长路径 分段 ", 30) + `最终 文件.png`
	other := `D:\another dir\file with space 2.jpg`
	payload, err := encodeHDROPFiles([]string{long, other})
	if err != nil {
		t.Fatalf("encode: %v", err)
	}
	if len(payload) < dropfilesHeaderSize {
		t.Fatal("payload too short")
	}
	if binary.LittleEndian.Uint32(payload[0:4]) != dropfilesHeaderSize {
		t.Fatalf("pFiles = %d", binary.LittleEndian.Uint32(payload[0:4]))
	}
	if binary.LittleEndian.Uint32(payload[16:20]) != 1 {
		t.Fatalf("fWide = %d", binary.LittleEndian.Uint32(payload[16:20]))
	}
	// The wide list must end with two NUL code units (4 zero bytes).
	if payload[len(payload)-1] != 0 || payload[len(payload)-2] != 0 || payload[len(payload)-3] != 0 || payload[len(payload)-4] != 0 {
		t.Fatalf("payload does not terminate with double NUL: %x", payload[len(payload)-8:])
	}
	paths, err := parseHDROPFiles(payload)
	if err != nil {
		t.Fatalf("parse: %v", err)
	}
	if len(paths) != 2 || paths[0] != long || paths[1] != other {
		t.Fatalf("roundtrip mismatch: got %q", paths)
	}

	// Single path roundtrip exact byte-for-byte string.
	one, err := encodeHDROPFiles([]string{long})
	if err != nil {
		t.Fatal(err)
	}
	got, err := parseHDROPFiles(one)
	if err != nil || len(got) != 1 || got[0] != long {
		t.Fatalf("single roundtrip failed: %v %q", err, got)
	}

	// Error cases.
	if _, err := encodeHDROPFiles(nil); err == nil {
		t.Fatal("empty list should fail")
	}
	if _, err := encodeHDROPFiles([]string{"bad\x00path"}); err == nil {
		t.Fatal("NUL path should fail")
	}
	if _, err := parseHDROPFiles([]byte{1, 2, 3}); err == nil {
		t.Fatal("truncated header should fail")
	}
	ansi := append([]byte(nil), payload...)
	binary.LittleEndian.PutUint32(ansi[16:20], 0)
	if _, err := parseHDROPFiles(ansi); err == nil {
		t.Fatal("ANSI list should be rejected")
	}
	badOffset := append([]byte(nil), payload...)
	binary.LittleEndian.PutUint32(badOffset[0:4], 99999)
	if _, err := parseHDROPFiles(badOffset); err == nil {
		t.Fatal("invalid pFiles offset should fail")
	}
}

func TestClipboardCFHDROPRealRoundTripChineseLongPath(t *testing.T) {
	backup := saveClipboardState()
	defer func() {
		if rerr := restoreClipboardState(backup); rerr != nil {
			t.Logf("clipboard restore best-effort failed: %v", rerr)
		} else {
			t.Logf("clipboard restored (hasHDROP=%v hasText=%v)", backup.hasHDROP, backup.hasText)
		}
	}()

	path := createLongChineseSpaceClipboardFile(t)
	res := copyFileToClipboard(path)
	if !res.OK || res.Status != statusClipboardCopied || !res.Verified || res.Win32Error != 0 || res.ErrorCode != "" || res.Error != "" {
		t.Fatalf("copyFileToClipboard result = %+v", res)
	}
	if len(res.Paths) != 1 || res.Paths[0] != path {
		t.Fatalf("copy result paths = %q want %q", res.Paths, path)
	}

	paths, code, err := readClipboardHDROP()
	if err != nil {
		t.Fatalf("readClipboardHDROP: code=%d err=%v", code, err)
	}
	if len(paths) != 1 || paths[0] != path {
		t.Fatalf("clipboard readback mismatch: got %q want %q", paths, path)
	}
	rawPaths := readClipboardRawPaths(t)
	if len(rawPaths) != 1 || rawPaths[0] != path {
		t.Fatalf("raw DROPFILES clipboard mismatch: got %q want %q", rawPaths, path)
	}

	// Copy a second path (with spaces) and make sure replacement is exact.
	path2 := filepath.Join(t.TempDir(), "第二个 文件 with spaces.png")
	writeMinimalPNG(t, path2, []byte("second"))
	res2 := copyFileToClipboard(path2)
	if !res2.OK || len(res2.Paths) != 1 || res2.Paths[0] != path2 {
		t.Fatalf("second copy result = %+v", res2)
	}
	paths2, _, err := readClipboardHDROP()
	if err != nil || len(paths2) != 1 || paths2[0] != path2 {
		t.Fatalf("second readback: %v %q", err, paths2)
	}

	// Missing file must fail truthfully without touching the clipboard.
	missing := filepath.Join(t.TempDir(), "不存在 文件.png")
	bad := copyFileToClipboard(missing)
	if bad.OK || bad.Status != statusFailed || bad.ErrorCode != "FILE_NOT_FOUND" || bad.Verified {
		t.Fatalf("missing-file clipboard result = %+v", bad)
	}
	paths3, _, err := readClipboardHDROP()
	if err != nil || len(paths3) != 1 || paths3[0] != path2 {
		t.Fatalf("failed copy should not alter clipboard: %v %q", err, paths3)
	}
}
