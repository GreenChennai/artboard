//go:build windows

package main

import (
	"encoding/binary"
	"errors"
	"fmt"
	"os"
	"runtime"
	"strings"
	"syscall"
	"unsafe"
)

// This file isolates every interaction between Go values and raw Win32
// uintptr memory handles. All foreign memory is touched only through
// RtlMoveMemory with explicit lengths (never by casting a uintptr back to
// unsafe.Pointer), and Go buffers passed to Win32 are pinned with
// runtime.Pinner for the duration of the call.

type win32Error struct {
	Op   string
	Code uint32
}

func (e *win32Error) Error() string {
	return fmt.Sprintf("%s failed (win32_error=%d)", e.Op, e.Code)
}

func errnoCode(err error) uint32 {
	if err == nil {
		return 0
	}
	var errno syscall.Errno
	if errors.As(err, &errno) {
		return uint32(errno)
	}
	return 0
}

func lastErrorCode() uint32 {
	r, _, err := procGetLastError.Call()
	if r != 0 {
		return uint32(r)
	}
	return errnoCode(err)
}

func win32Err(op string, err error) *win32Error {
	code := errnoCode(err)
	if code == 0 {
		code = lastErrorCode()
	}
	return &win32Error{Op: op, Code: code}
}

func win32ErrCode(op string, code uint32) *win32Error {
	return &win32Error{Op: op, Code: code}
}

func readBytesAt(addr uintptr, n int) []byte {
	if addr == 0 || n <= 0 {
		return nil
	}
	b := make([]byte, n)
	var pin runtime.Pinner
	pin.Pin(&b[0])
	procRtlMoveMemory.Call(uintptr(unsafe.Pointer(&b[0])), addr, uintptr(n))
	pin.Unpin()
	runtime.KeepAlive(b)
	return b
}

func writeBytesAt(addr uintptr, b []byte) {
	if addr == 0 || len(b) == 0 {
		return
	}
	var pin runtime.Pinner
	pin.Pin(&b[0])
	procRtlMoveMemory.Call(addr, uintptr(unsafe.Pointer(&b[0])), uintptr(len(b)))
	pin.Unpin()
	runtime.KeepAlive(b)
}

func readU32At(addr uintptr) uint32 {
	if addr == 0 {
		return 0
	}
	var b [4]byte
	var pin runtime.Pinner
	pin.Pin(&b[0])
	procRtlMoveMemory.Call(uintptr(unsafe.Pointer(&b[0])), addr, 4)
	pin.Unpin()
	return binary.LittleEndian.Uint32(b[:])
}

func writeU32At(addr uintptr, v uint32) {
	if addr == 0 {
		return
	}
	var b [4]byte
	binary.LittleEndian.PutUint32(b[:], v)
	writeBytesAt(addr, b[:])
}

func readU64At(addr uintptr) uint64 {
	if addr == 0 {
		return 0
	}
	var b [8]byte
	var pin runtime.Pinner
	pin.Pin(&b[0])
	procRtlMoveMemory.Call(uintptr(unsafe.Pointer(&b[0])), addr, 8)
	pin.Unpin()
	return binary.LittleEndian.Uint64(b[:])
}

func writeU64At(addr uintptr, v uintptr) {
	if addr == 0 {
		return
	}
	var b [8]byte
	binary.LittleEndian.PutUint64(b[:], uint64(v))
	writeBytesAt(addr, b[:])
}

func fixedAlloc(n uintptr) (uintptr, error) {
	if n == 0 {
		n = 1
	}
	r, _, err := procGlobalAlloc.Call(GMEM_FIXED|GMEM_ZEROINIT, n)
	if r == 0 {
		return 0, win32Err("GlobalAlloc", err)
	}
	return r, nil
}

func fixedFree(addr uintptr) {
	if addr != 0 {
		procGlobalFree.Call(addr)
	}
}

func allocMoveableHGlobal(size int) (uintptr, error) {
	if size <= 0 {
		size = 1
	}
	r, _, err := procGlobalAlloc.Call(GMEM_MOVEABLE|GMEM_ZEROINIT, uintptr(size))
	if r == 0 {
		return 0, win32Err("GlobalAlloc", err)
	}
	return r, nil
}

func lockHGlobal(h uintptr) (uintptr, error) {
	if h == 0 {
		return 0, win32ErrCode("GlobalLock", 6) // ERROR_INVALID_HANDLE
	}
	r, _, err := procGlobalLock.Call(h)
	if r == 0 {
		return 0, win32Err("GlobalLock", err)
	}
	// GlobalLock clears last error per Win32 contract; capture explicitly via
	// the syscall error which is filled from GetLastError on failure only.
	if code := errnoCode(err); code != 0 {
		// A stale non-zero value can appear on some Wine-like layers; verify
		// a second lock-independent signal is not needed here since r != 0.
		_ = code
	}
	return r, nil
}

func unlockHGlobal(h uintptr) {
	if h != 0 {
		procGlobalUnlock.Call(h)
	}
}

func globalSize(h uintptr) uintptr {
	if h == 0 {
		return 0
	}
	r, _, _ := procGlobalSize.Call(h)
	return r
}

// pinnedUTF16 holds a UTF-16 string pinned for the lifetime of a Win32 call.
type pinnedUTF16 struct {
	pinner runtime.Pinner
	ptr    *uint16
}

func newPinnedUTF16(s string) (*pinnedUTF16, error) {
	u, err := syscall.UTF16FromString(s)
	if err != nil {
		return nil, err
	}
	if len(u) == 0 {
		return nil, fmt.Errorf("empty UTF-16 string")
	}
	p := &pinnedUTF16{ptr: &u[0]}
	p.pinner.Pin(&u[0])
	return p, nil
}

func (p *pinnedUTF16) raw() uintptr {
	if p == nil || p.ptr == nil {
		return 0
	}
	return uintptr(unsafe.Pointer(p.ptr))
}

func (p *pinnedUTF16) release() {
	if p != nil {
		p.pinner.Unpin()
	}
}

// utf16Ptr returns a NUL-terminated UTF-16 pointer for short-lived Win32
// calls. Callers must keep the result alive across the call (runtime.KeepAlive)
// or, preferably, use pinnedUTF16 / withUTF16.
func utf16Ptr(s string) *uint16 {
	p, err := syscall.UTF16PtrFromString(s)
	if err != nil {
		return nil
	}
	return p
}

func withUTF16(s string, fn func(ptr uintptr)) bool {
	p, err := newPinnedUTF16(s)
	if err != nil {
		return false
	}
	defer p.release()
	fn(p.raw())
	return true
}

func copyUTF16ToArray(dst []uint16, s string) {
	for i := range dst {
		dst[i] = 0
	}
	u, err := syscall.UTF16FromString(s)
	if err != nil {
		return
	}
	n := len(u)
	if n > 0 && u[n-1] == 0 {
		n--
	}
	if n > len(dst)-1 {
		n = len(dst) - 1
	}
	copy(dst[:n], u[:n])
	dst[n] = 0
}

func windowsTempPathClean(p string) string {
	return strings.TrimSpace(p)
}

func osErrCode(err error) uint32 {
	if err == nil {
		return 0
	}
	var errno syscall.Errno
	if errors.As(err, &errno) {
		return uint32(errno)
	}
	var pe *os.PathError
	if errors.As(err, &pe) {
		return errnoCode(pe.Err)
	}
	return 0
}
