//go:build windows

package main

import (
	"encoding/binary"
	"fmt"
	"os"
	"path/filepath"
	"runtime"
	"strings"
	"time"
	"unicode/utf16"
	"unsafe"
)

const dropfilesHeaderSize = 20

type clipboardCopyResult struct {
	OK         bool     `json:"ok"`
	Status     string   `json:"status"`
	Paths      []string `json:"paths,omitempty"`
	Verified   bool     `json:"verified"`
	Win32Error uint32   `json:"win32_error"`
	ErrorCode  string   `json:"error_code,omitempty"`
	Error      string   `json:"error,omitempty"`
}

func encodeHDROPFiles(paths []string) ([]byte, error) {
	if len(paths) == 0 {
		return nil, fmt.Errorf("empty file list")
	}
	var wide []uint16
	for _, p := range paths {
		if p == "" {
			return nil, fmt.Errorf("empty path in file list")
		}
		if strings.IndexByte(p, 0) >= 0 {
			return nil, fmt.Errorf("NUL byte in path")
		}
		wide = append(wide, utf16.Encode([]rune(p))...)
		wide = append(wide, 0)
	}
	wide = append(wide, 0) // extra NUL terminates the double-NUL list

	header := make([]byte, dropfilesHeaderSize)
	binary.LittleEndian.PutUint32(header[0:4], dropfilesHeaderSize) // pFiles
	binary.LittleEndian.PutUint32(header[4:8], 0)                   // pt.x
	binary.LittleEndian.PutUint32(header[8:12], 0)                  // pt.y
	binary.LittleEndian.PutUint32(header[12:16], 0)                 // fNC
	binary.LittleEndian.PutUint32(header[16:20], 1)                 // fWide

	payload := make([]byte, dropfilesHeaderSize+len(wide)*2)
	copy(payload, header)
	for i, u := range wide {
		binary.LittleEndian.PutUint16(payload[dropfilesHeaderSize+i*2:], u)
	}
	return payload, nil
}

func parseHDROPFiles(data []byte) ([]string, error) {
	if len(data) < dropfilesHeaderSize {
		return nil, fmt.Errorf("DROPFILES header truncated: %d bytes", len(data))
	}
	pFiles := int(binary.LittleEndian.Uint32(data[0:4]))
	fWide := binary.LittleEndian.Uint32(data[16:20])
	if pFiles < dropfilesHeaderSize || pFiles > len(data) {
		return nil, fmt.Errorf("DROPFILES pFiles offset invalid: %d", pFiles)
	}
	if fWide == 0 {
		return nil, fmt.Errorf("DROPFILES is not wide (ANSI not supported)")
	}
	if pFiles == len(data) {
		return nil, nil
	}
	units := make([]uint16, 0, (len(data)-pFiles)/2)
	for off := pFiles; off+1 < len(data); off += 2 {
		units = append(units, binary.LittleEndian.Uint16(data[off:off+2]))
	}
	var paths []string
	start := 0
	for i := 0; i < len(units); i++ {
		if units[i] != 0 {
			continue
		}
		if i == start {
			// An empty entry after a terminator is the double-NUL end marker.
			if len(paths) > 0 || start == 0 {
				break
			}
			start = i + 1
			continue
		}
		paths = append(paths, string(utf16.Decode(units[start:i])))
		start = i + 1
		// If the next unit is also NUL, this is the final double-NUL marker.
		if i+1 < len(units) && units[i+1] == 0 {
			break
		}
	}
	return paths, nil
}

func allocHDropGlobal(paths []string) (uintptr, error) {
	payload, err := encodeHDROPFiles(paths)
	if err != nil {
		return 0, err
	}
	hMem, err := allocMoveableHGlobal(len(payload))
	if err != nil {
		return 0, err
	}
	ptr, err := lockHGlobal(hMem)
	if err != nil {
		procGlobalFree.Call(hMem)
		return 0, err
	}
	writeBytesAt(ptr, payload)
	unlockHGlobal(hMem)
	return hMem, nil
}

func allocHDropGlobalPath(filePath string) (uintptr, error) {
	return allocHDropGlobal([]string{filePath})
}

// parseHDropGlobal copies the raw HGLOBAL bytes out of Win32 memory and
// decodes the wide DROPFILES list without ever casting uintptr to unsafe.Pointer.
func parseHDropGlobal(hDrop uintptr) ([]string, error) {
	if hDrop == 0 {
		return nil, fmt.Errorf("null HDROP handle")
	}
	size := int(globalSize(hDrop))
	var ptr uintptr
	var err error
	if size > 0 {
		if ptr, err = lockHGlobal(hDrop); err == nil {
			raw := readBytesAt(ptr, size)
			unlockHGlobal(hDrop)
			if paths, perr := parseHDROPFiles(raw); perr == nil {
				return paths, nil
			}
		}
	}
	// Fallback to DragQueryFileW for clipboard/data objects whose allocation
	// size is unavailable through GlobalSize.
	return queryHDropViaShell(hDrop)
}

func queryHDropViaShell(hDrop uintptr) ([]string, error) {
	if hDrop == 0 {
		return nil, fmt.Errorf("null HDROP handle")
	}
	countR, _, _ := procDragQueryFileW.Call(hDrop, ^uintptr(0), 0, 0)
	count := int(countR)
	if count <= 0 {
		return []string{}, nil
	}
	out := make([]string, 0, count)
	for i := 0; i < count; i++ {
		lengthR, _, _ := procDragQueryFileW.Call(hDrop, uintptr(i), 0, 0)
		length := int(lengthR)
		if length <= 0 {
			out = append(out, "")
			continue
		}
		buf := make([]uint16, length+1)
		var pin runtime.Pinner
		pin.Pin(&buf[0])
		procDragQueryFileW.Call(hDrop, uintptr(i), uintptr(unsafe.Pointer(&buf[0])), uintptr(length+1))
		pin.Unpin()
		runtime.KeepAlive(buf)
		out = append(out, string(utf16.Decode(buf[:length])))
	}
	return out, nil
}

func openClipboardRetry(attempts int, delay time.Duration) (uint32, error) {
	for i := 0; i < attempts; i++ {
		ok, _, err := procOpenClipboard.Call(0)
		if ok != 0 {
			return 0, nil
		}
		if i == attempts-1 {
			code := errnoCode(err)
			if code == 0 {
				code = lastErrorCode()
			}
			return code, win32ErrCode("OpenClipboard", code)
		}
		time.Sleep(delay)
	}
	return lastErrorCode(), win32ErrCode("OpenClipboard", lastErrorCode())
}

func readClipboardHDROP() ([]string, uint32, error) {
	code, err := openClipboardRetry(6, 20*time.Millisecond)
	if err != nil {
		return nil, code, err
	}
	defer procCloseClipboard.Call()

	has, _, _ := procIsClipboardFormat.Call(CF_HDROP)
	if has == 0 {
		return nil, 0, fmt.Errorf("CF_HDROP not present on clipboard")
	}
	h, _, getErr := procGetClipboardData.Call(CF_HDROP)
	if h == 0 {
		c := errnoCode(getErr)
		if c == 0 {
			c = lastErrorCode()
		}
		return nil, c, win32ErrCode("GetClipboardData(CF_HDROP)", c)
	}
	paths, perr := parseHDropGlobal(h)
	if perr != nil {
		return nil, 0, perr
	}
	return paths, 0, nil
}

func setClipboardHDROPList(paths []string) (uint32, string, error) {
	payload, err := encodeHDROPFiles(paths)
	if err != nil {
		return 0, "ENCODE_FAILED", err
	}
	hMem, err := allocMoveableHGlobal(len(payload))
	if err != nil {
		code := uint32(0)
		if we, ok := err.(*win32Error); ok {
			code = we.Code
		}
		return code, "GLOBAL_ALLOC_FAILED", err
	}
	ptr, err := lockHGlobal(hMem)
	if err != nil {
		procGlobalFree.Call(hMem)
		code := uint32(0)
		if we, ok := err.(*win32Error); ok {
			code = we.Code
		}
		return code, "GLOBAL_LOCK_FAILED", err
	}
	writeBytesAt(ptr, payload)
	unlockHGlobal(hMem)

	if code, err := openClipboardRetry(10, 25*time.Millisecond); err != nil {
		procGlobalFree.Call(hMem)
		return code, "OPEN_CLIPBOARD_FAILED", err
	}
	// From here CloseClipboard must run exactly once on all paths.
	emptyOK, _, emptyErr := procEmptyClipboard.Call()
	if emptyOK == 0 {
		code := errnoCode(emptyErr)
		if code == 0 {
			code = lastErrorCode()
		}
		procCloseClipboard.Call()
		procGlobalFree.Call(hMem)
		return code, "EMPTY_CLIPBOARD_FAILED", win32ErrCode("EmptyClipboard", code)
	}
	res, _, setErr := procSetClipboardData.Call(CF_HDROP, hMem)
	if res == 0 {
		code := errnoCode(setErr)
		if code == 0 {
			code = lastErrorCode()
		}
		procCloseClipboard.Call()
		procGlobalFree.Call(hMem)
		return code, "SET_CLIPBOARD_DATA_FAILED", win32ErrCode("SetClipboardData(CF_HDROP)", code)
	}
	// Ownership of hMem transferred to the clipboard on success.
	resClose, _, closeErr := procCloseClipboard.Call()
	if resClose == 0 {
		code := errnoCode(closeErr)
		if code == 0 {
			code = lastErrorCode()
		}
		return code, "CLOSE_CLIPBOARD_FAILED", win32ErrCode("CloseClipboard", code)
	}
	return 0, "", nil
}

// copyFileToClipboard writes a real CF_HDROP file handle to the system
// clipboard and reads it back to verify the path list before reporting success.
// Any failure (including a failed read-back) is reported truthfully.
func copyFileToClipboard(filePath string) clipboardCopyResult {
	fail := func(code string, winCode uint32, msg string) clipboardCopyResult {
		if code == "" {
			code = "CLIPBOARD_FAILED"
		}
		return clipboardCopyResult{
			OK:         false,
			Status:     statusFailed,
			Win32Error: winCode,
			ErrorCode:  code,
			Error:      msg,
		}
	}
	if strings.TrimSpace(filePath) == "" {
		return fail("CLIPBOARD_EMPTY_PATH", 0, "file path is empty")
	}
	absPath, err := filepath.Abs(filePath)
	if err != nil {
		return fail("INVALID_FILE_PATH", osErrCode(err), err.Error())
	}
	absPath = filepath.Clean(absPath)
	fi, err := os.Stat(absPath)
	if err != nil {
		if os.IsNotExist(err) {
			return fail("FILE_NOT_FOUND", osErrCode(err), "file does not exist: "+absPath)
		}
		return fail("FILE_UNREADABLE", osErrCode(err), err.Error())
	}
	if !fi.Mode().IsRegular() {
		return fail("FILE_NOT_REGULAR", 0, "path is not a regular file: "+absPath)
	}
	// Verify readability before touching the clipboard.
	f, err := os.Open(absPath)
	if err != nil {
		return fail("FILE_UNREADABLE", osErrCode(err), err.Error())
	}
	_ = f.Close()

	winCode, code, err := setClipboardHDROPList([]string{absPath})
	if err != nil {
		msg := err.Error()
		if code == "" {
			code = "CLIPBOARD_COPY_FAILED"
		}
		return clipboardCopyResult{
			OK:         false,
			Status:     statusFailed,
			Win32Error: winCode,
			ErrorCode:  code,
			Error:      msg,
		}
	}
	got, readCode, rerr := readClipboardHDROP()
	if rerr != nil {
		return clipboardCopyResult{
			OK:         false,
			Status:     statusFailed,
			Win32Error: readCode,
			ErrorCode:  "CLIPBOARD_READBACK_FAILED",
			Error:      "clipboard read-back failed: " + rerr.Error(),
		}
	}
	if len(got) != 1 || got[0] != absPath {
		return clipboardCopyResult{
			OK:         false,
			Status:     statusFailed,
			Paths:      got,
			Win32Error: 0,
			ErrorCode:  "CLIPBOARD_READBACK_MISMATCH",
			Error:      fmt.Sprintf("clipboard read-back mismatch: got %q expected %q", got, absPath),
		}
	}
	return clipboardCopyResult{
		OK:       true,
		Status:   statusClipboardCopied,
		Paths:    got,
		Verified: true,
	}
}
