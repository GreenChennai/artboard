//go:build windows

package main

import (
	"fmt"
	"runtime"
	"sync"
	"syscall"
	"unsafe"
)

var (
	user32   = syscall.NewLazyDLL("user32.dll")
	shell32  = syscall.NewLazyDLL("shell32.dll")
	kernel32 = syscall.NewLazyDLL("kernel32.dll")
	gdi32    = syscall.NewLazyDLL("gdi32.dll")
	ole32    = syscall.NewLazyDLL("ole32.dll")

	procRegisterClassExW    = user32.NewProc("RegisterClassExW")
	procCreateWindowExW     = user32.NewProc("CreateWindowExW")
	procDefWindowProcW      = user32.NewProc("DefWindowProcW")
	procDestroyWindow       = user32.NewProc("DestroyWindow")
	procPostQuitMessage     = user32.NewProc("PostQuitMessage")
	procGetMessageW         = user32.NewProc("GetMessageW")
	procTranslateMessage    = user32.NewProc("TranslateMessage")
	procDispatchMessageW    = user32.NewProc("DispatchMessageW")
	procLoadIconW           = user32.NewProc("LoadIconW")
	procLoadCursorW         = user32.NewProc("LoadCursorW")
	procCreatePopupMenu     = user32.NewProc("CreatePopupMenu")
	procAppendMenuW         = user32.NewProc("AppendMenuW")
	procTrackPopupMenu      = user32.NewProc("TrackPopupMenu")
	procDestroyMenu         = user32.NewProc("DestroyMenu")
	procGetCursorPos        = user32.NewProc("GetCursorPos")
	procSetForegroundWindow = user32.NewProc("SetForegroundWindow")
	procShowWindow          = user32.NewProc("ShowWindow")
	procUpdateWindow        = user32.NewProc("UpdateWindow")
	procMessageBoxW         = user32.NewProc("MessageBoxW")
	procSetWindowTextW      = user32.NewProc("SetWindowTextW")
	procSendMessageW        = user32.NewProc("SendMessageW")
	procOpenClipboard       = user32.NewProc("OpenClipboard")
	procEmptyClipboard      = user32.NewProc("EmptyClipboard")
	procSetClipboardData    = user32.NewProc("SetClipboardData")
	procCloseClipboard      = user32.NewProc("CloseClipboard")
	procGetSystemMetrics    = user32.NewProc("GetSystemMetrics")
	procShellNotifyIconW    = shell32.NewProc("Shell_NotifyIconW")
	procShellExecuteW       = shell32.NewProc("ShellExecuteW")
	procGetModuleHandleW    = kernel32.NewProc("GetModuleHandleW")
	procGlobalAlloc         = kernel32.NewProc("GlobalAlloc")
	procGlobalLock          = kernel32.NewProc("GlobalLock")
	procGlobalUnlock        = kernel32.NewProc("GlobalUnlock")
	procGlobalFree          = kernel32.NewProc("GlobalFree")
	procGetStockObject      = gdi32.NewProc("GetStockObject")
	procBeginPaint          = user32.NewProc("BeginPaint")
	procEndPaint            = user32.NewProc("EndPaint")
	procFillRect            = user32.NewProc("FillRect")
	procDrawTextW           = user32.NewProc("DrawTextW")
	procGetClientRect       = user32.NewProc("GetClientRect")
	procInvalidateRect      = user32.NewProc("InvalidateRect")
	procSetCapture          = user32.NewProc("SetCapture")
	procReleaseCapture      = user32.NewProc("ReleaseCapture")
	procCreateSolidBrush    = gdi32.NewProc("CreateSolidBrush")
	procDeleteObject        = gdi32.NewProc("DeleteObject")
	procSetBkMode           = gdi32.NewProc("SetBkMode")
	procSetTextColor        = gdi32.NewProc("SetTextColor")

	procOleInitialize   = ole32.NewProc("OleInitialize")
	procOleUninitialize = ole32.NewProc("OleUninitialize")
	procDoDragDrop      = ole32.NewProc("DoDragDrop")
)

const (
	WM_DESTROY        = 0x0002
	WM_PAINT          = 0x000F
	WM_CLOSE          = 0x0010
	WM_ERASEBKGND     = 0x0014
	WM_COMMAND        = 0x0111
	WM_MOUSEMOVE      = 0x0200
	WM_LBUTTONDOWN    = 0x0201
	WM_LBUTTONUP      = 0x0202
	WM_LBUTTONDBLCLK  = 0x0203
	WM_RBUTTONUP      = 0x0205
	WM_CAPTURECHANGED = 0x0215
	WM_APP            = 0x8000
	WM_TRAYICON       = WM_APP + 1

	NIM_ADD     = 0x00000000
	NIM_MODIFY  = 0x00000001
	NIM_DELETE  = 0x00000002
	NIF_MESSAGE = 0x00000001
	NIF_ICON    = 0x00000002
	NIF_TIP     = 0x00000004

	MF_STRING       = 0x00000000
	MF_SEPARATOR    = 0x00000800
	TPM_LEFTALIGN   = 0x0000
	TPM_BOTTOMALIGN = 0x0020
	TPM_RETURNCMD   = 0x0100

	WS_OVERLAPPEDWINDOW = 0x00CF0000
	WS_POPUP            = 0x80000000
	WS_CAPTION          = 0x00C00000
	WS_SYSMENU          = 0x00080000
	WS_VISIBLE          = 0x10000000
	WS_CHILD            = 0x40000000
	WS_EX_TOPMOST       = 0x00000008
	WS_EX_TOOLWINDOW    = 0x00000080
	BS_PUSHBUTTON       = 0x00000000

	SW_HIDE = 0
	SW_SHOW = 5

	IDI_APPLICATION  = 32512
	IDC_ARROW        = 32512
	IDC_HAND         = 32649
	COLOR_WINDOW     = 5
	DEFAULT_GUI_FONT = 17
	WM_SETFONT       = 0x0030
	TRANSPARENT      = 1

	DT_LEFT         = 0x0000
	DT_VCENTER      = 0x0004
	DT_SINGLELINE   = 0x0020
	DT_NOPREFIX     = 0x0800
	DT_END_ELLIPSIS = 0x8000

	CF_HDROP      = 15
	GMEM_MOVEABLE = 0x0002
	GMEM_ZEROINIT = 0x0040
	SM_CXSCREEN   = 0
	SM_CYSCREEN   = 1

	// OLE drag & drop
	DROPEFFECT_COPY  = 0x00000001
	DVASPECT_CONTENT = 0x00000001
	TYMED_HGLOBAL    = 0x00000001
	DATADIR_GET      = 0x00000001
	MK_LBUTTON       = 0x0001
	MK_RBUTTON       = 0x0002

	S_OK                         = 0x00000000
	S_FALSE                      = 0x00000001
	E_NOTIMPL                    = 0x80004001
	E_NOINTERFACE                = 0x80004002
	E_INVALIDARG                 = 0x80070057
	E_OUTOFMEMORY                = 0x8007000E
	DV_E_FORMATETC               = 0x80040064
	OLE_E_ADVISENOTSUPPORTED     = 0x80040003
	DATA_S_SAMEFORMATETC         = 0x00040130
	DRAGDROP_S_DROP              = 0x00040100
	DRAGDROP_S_CANCEL            = 0x00040101
	DRAGDROP_S_USEDEFAULTCURSORS = 0x00040102
)

type POINT struct {
	X, Y int32
}

type RECT struct {
	Left, Top, Right, Bottom int32
}

type PAINTSTRUCT struct {
	Hdc         uintptr
	FErase      int32
	RcPaint     RECT
	FRestore    int32
	FIncUpdate  int32
	RgbReserved [32]byte
}

type MSG struct {
	Hwnd    uintptr
	Message uint32
	WParam  uintptr
	LParam  uintptr
	Time    uint32
	Pt      POINT
}

type WNDCLASSEXW struct {
	Size       uint32
	Style      uint32
	WndProc    uintptr
	ClsExtra   int32
	WndExtra   int32
	Instance   uintptr
	Icon       uintptr
	Cursor     uintptr
	Background uintptr
	MenuName   *uint16
	ClassName  *uint16
	IconSm     uintptr
}

type NOTIFYICONDATAW struct {
	CbSize           uint32
	HWnd             uintptr
	UID              uint32
	UFlags           uint32
	UCallbackMessage uint32
	HIcon            uintptr
	SzTip            [128]uint16
	DwState          uint32
	DwStateMask      uint32
	SzInfo           [256]uint16
	UVersion         uint32
	SzInfoTitle      [64]uint16
	DwInfoFlags      uint32
}

type DROPFILES struct {
	PFiles uint32
	Pt     POINT
	FNC    int32
	FWide  int32
}

func utf16Ptr(s string) *uint16 {
	p, _ := syscall.UTF16PtrFromString(s)
	return p
}

func openURLOrPath(target string) {
	procShellExecuteW.Call(0, uintptr(unsafe.Pointer(utf16Ptr("open"))), uintptr(unsafe.Pointer(utf16Ptr(target))), 0, 0, SW_SHOW)
}

func showMessageBox(title, body string) {
	procMessageBoxW.Call(0, uintptr(unsafe.Pointer(utf16Ptr(body))), uintptr(unsafe.Pointer(utf16Ptr(title))), 0x40)
}

// copyFileToClipboard writes a real CF_HDROP file handle to the Windows clipboard,
// allowing direct Ctrl+V paste into WeChat, WeCom, QQ, and File Explorer.
func copyFileToClipboard(filePath string) error {
	utf16Path, err := syscall.UTF16FromString(filePath)
	if err != nil {
		return err
	}
	// Double null-terminated UTF-16LE path list
	utf16Path = append(utf16Path, 0)
	headerSize := int(unsafe.Sizeof(DROPFILES{}))
	totalBytes := headerSize + len(utf16Path)*2

	hMem, _, err := procGlobalAlloc.Call(GMEM_MOVEABLE|GMEM_ZEROINIT, uintptr(totalBytes))
	if hMem == 0 {
		return fmt.Errorf("GlobalAlloc failed: %v", err)
	}
	ptr, _, err := procGlobalLock.Call(hMem)
	if ptr == 0 {
		return fmt.Errorf("GlobalLock failed: %v", err)
	}

	df := (*DROPFILES)(unsafe.Pointer(ptr))
	df.PFiles = uint32(headerSize)
	df.FWide = 1

	dst := unsafe.Slice((*uint16)(unsafe.Pointer(ptr+uintptr(headerSize))), len(utf16Path))
	copy(dst, utf16Path)
	procGlobalUnlock.Call(hMem)

	ok, _, _ := procOpenClipboard.Call(0)
	if ok == 0 {
		return fmt.Errorf("OpenClipboard failed")
	}
	defer procCloseClipboard.Call()
	procEmptyClipboard.Call()
	res, _, _ := procSetClipboardData.Call(CF_HDROP, hMem)
	if res == 0 {
		return fmt.Errorf("SetClipboardData(CF_HDROP) failed")
	}
	return nil
}

// ---------------------------------------------------------------------------
// Real Windows OLE drag-out (DoDragDrop + CF_HDROP)
// ---------------------------------------------------------------------------

type GUID struct {
	Data1 uint32
	Data2 uint16
	Data3 uint16
	Data4 [8]byte
}

var (
	iidIUnknown       = GUID{Data1: 0x00000000, Data4: [8]byte{0xC0, 0, 0, 0, 0, 0, 0, 0x46}}
	iidIDataObject    = GUID{Data1: 0x0000010E, Data4: [8]byte{0xC0, 0, 0, 0, 0, 0, 0, 0x46}}
	iidIDropSource    = GUID{Data1: 0x00000111, Data4: [8]byte{0xC0, 0, 0, 0, 0, 0, 0, 0x46}}
	iidIEnumFORMATETC = GUID{Data1: 0x00000103, Data4: [8]byte{0xC0, 0, 0, 0, 0, 0, 0, 0x46}}
)

// FORMATETC (32 bytes on amd64)
type FORMATETC struct {
	CfFormat uint16
	Pad      uint16
	Ptd      uintptr
	DwAspect uint32
	Lindex   int32
	Tymed    uint32
	Pad2     uint32
}

// STGMEDIUM (24 bytes on amd64)
type STGMEDIUM struct {
	Tymed          uint32
	Pad            uint32
	HGlobal        uintptr
	PUnkForRelease uintptr
}

// COM objects only need a vtable pointer as their first field.
type oleDataObject struct {
	vtbl uintptr
}

type oleDropSource struct {
	vtbl uintptr
}

type oleEnumFORMATETC struct {
	vtbl  uintptr
	index int32
}

var (
	dataObjVtbl [12]uintptr
	dropSrcVtbl [5]uintptr
	enumVtbl    [7]uintptr

	gDataObject oleDataObject
	gDropSource oleDropSource

	enumMu    sync.Mutex
	liveEnums = map[uintptr]*oleEnumFORMATETC{}

	dragFilePath string
)

func init() {
	dataObjVtbl[0] = syscall.NewCallback(doQueryInterface)
	dataObjVtbl[1] = syscall.NewCallback(doAddRef)
	dataObjVtbl[2] = syscall.NewCallback(doRelease)
	dataObjVtbl[3] = syscall.NewCallback(doGetData)
	dataObjVtbl[4] = syscall.NewCallback(doGetDataHere)
	dataObjVtbl[5] = syscall.NewCallback(doQueryGetData)
	dataObjVtbl[6] = syscall.NewCallback(doGetCanonicalFormatEtc)
	dataObjVtbl[7] = syscall.NewCallback(doSetData)
	dataObjVtbl[8] = syscall.NewCallback(doEnumFormatEtc)
	dataObjVtbl[9] = syscall.NewCallback(doDAdvise)
	dataObjVtbl[10] = syscall.NewCallback(doDUnadvise)
	dataObjVtbl[11] = syscall.NewCallback(doEnumDAdvise)
	gDataObject.vtbl = uintptr(unsafe.Pointer(&dataObjVtbl[0]))

	dropSrcVtbl[0] = syscall.NewCallback(dsQueryInterface)
	dropSrcVtbl[1] = syscall.NewCallback(dsAddRef)
	dropSrcVtbl[2] = syscall.NewCallback(dsRelease)
	dropSrcVtbl[3] = syscall.NewCallback(dsQueryContinueDrag)
	dropSrcVtbl[4] = syscall.NewCallback(dsGiveFeedback)
	gDropSource.vtbl = uintptr(unsafe.Pointer(&dropSrcVtbl[0]))

	enumVtbl[0] = syscall.NewCallback(enumQueryInterface)
	enumVtbl[1] = syscall.NewCallback(enumAddRef)
	enumVtbl[2] = syscall.NewCallback(enumRelease)
	enumVtbl[3] = syscall.NewCallback(enumNext)
	enumVtbl[4] = syscall.NewCallback(enumSkip)
	enumVtbl[5] = syscall.NewCallback(enumReset)
	enumVtbl[6] = syscall.NewCallback(enumClone)
}

// allocHDropGlobal creates an HGLOBAL containing a wide DROPFILES block.
func allocHDropGlobal(filePath string) (uintptr, error) {
	utf16Path, err := syscall.UTF16FromString(filePath)
	if err != nil {
		return 0, err
	}
	utf16Path = append(utf16Path, 0) // double null terminator
	headerSize := int(unsafe.Sizeof(DROPFILES{}))
	totalBytes := headerSize + len(utf16Path)*2

	hMem, _, e := procGlobalAlloc.Call(GMEM_MOVEABLE|GMEM_ZEROINIT, uintptr(totalBytes))
	if hMem == 0 {
		return 0, fmt.Errorf("GlobalAlloc failed: %v", e)
	}
	ptr, _, _ := procGlobalLock.Call(hMem)
	if ptr == 0 {
		procGlobalFree.Call(hMem)
		return 0, fmt.Errorf("GlobalLock failed")
	}
	df := (*DROPFILES)(unsafe.Pointer(ptr))
	df.PFiles = uint32(headerSize)
	df.FWide = 1
	dst := unsafe.Slice((*uint16)(unsafe.Pointer(ptr+uintptr(headerSize))), len(utf16Path))
	copy(dst, utf16Path)
	procGlobalUnlock.Call(hMem)
	return hMem, nil
}

// --- IDataObject implementation ---

func doQueryInterface(this, riid, ppv uintptr) uintptr {
	if ppv == 0 || riid == 0 {
		return E_INVALIDARG
	}
	id := (*GUID)(unsafe.Pointer(riid))
	if *id == iidIUnknown || *id == iidIDataObject {
		*(*uintptr)(unsafe.Pointer(ppv)) = this
		return S_OK
	}
	*(*uintptr)(unsafe.Pointer(ppv)) = 0
	return E_NOINTERFACE
}

func doAddRef(this uintptr) uintptr  { return 1 }
func doRelease(this uintptr) uintptr { return 1 }

func formatEtcSupported(fe *FORMATETC) bool {
	if fe == nil {
		return false
	}
	return fe.CfFormat == CF_HDROP &&
		fe.DwAspect == DVASPECT_CONTENT &&
		(fe.Lindex == -1 || fe.Lindex == 0) &&
		(fe.Tymed&TYMED_HGLOBAL) != 0
}

func doGetData(this, pformatetc, pmedium uintptr) uintptr {
	if pformatetc == 0 || pmedium == 0 {
		return E_INVALIDARG
	}
	fe := (*FORMATETC)(unsafe.Pointer(pformatetc))
	if !formatEtcSupported(fe) {
		return DV_E_FORMATETC
	}
	hMem, err := allocHDropGlobal(dragFilePath)
	if err != nil {
		return E_OUTOFMEMORY
	}
	sm := (*STGMEDIUM)(unsafe.Pointer(pmedium))
	sm.Tymed = TYMED_HGLOBAL
	sm.Pad = 0
	sm.HGlobal = hMem
	sm.PUnkForRelease = 0
	return S_OK
}

func doGetDataHere(this, pformatetc, pmedium uintptr) uintptr { return E_NOTIMPL }

func doQueryGetData(this, pformatetc uintptr) uintptr {
	if pformatetc == 0 {
		return E_INVALIDARG
	}
	if !formatEtcSupported((*FORMATETC)(unsafe.Pointer(pformatetc))) {
		return DV_E_FORMATETC
	}
	return S_OK
}

func doGetCanonicalFormatEtc(this, pformatetcIn, pformatetcOut uintptr) uintptr {
	if pformatetcIn == 0 || pformatetcOut == 0 {
		return E_INVALIDARG
	}
	in := (*FORMATETC)(unsafe.Pointer(pformatetcIn))
	out := (*FORMATETC)(unsafe.Pointer(pformatetcOut))
	*out = *in
	out.Ptd = 0
	return DATA_S_SAMEFORMATETC
}

func doSetData(this, pformatetc, pmedium, fRelease uintptr) uintptr { return E_NOTIMPL }

func doEnumFormatEtc(this, dwDirection, ppenum uintptr) uintptr {
	if ppenum == 0 {
		return E_INVALIDARG
	}
	*(*uintptr)(unsafe.Pointer(ppenum)) = 0
	if dwDirection != DATADIR_GET {
		return E_NOTIMPL
	}
	e := &oleEnumFORMATETC{vtbl: uintptr(unsafe.Pointer(&enumVtbl[0])), index: 0}
	ptr := uintptr(unsafe.Pointer(e))
	enumMu.Lock()
	liveEnums[ptr] = e
	enumMu.Unlock()
	*(*uintptr)(unsafe.Pointer(ppenum)) = ptr
	return S_OK
}

func doDAdvise(this, pformatetc, advf, pAdvSink, pdwConnection uintptr) uintptr {
	return OLE_E_ADVISENOTSUPPORTED
}
func doDUnadvise(this, dwConnection uintptr) uintptr   { return OLE_E_ADVISENOTSUPPORTED }
func doEnumDAdvise(this, ppenumAdvise uintptr) uintptr { return OLE_E_ADVISENOTSUPPORTED }

// --- IEnumFORMATETC implementation ---

func enumObject(this uintptr) *oleEnumFORMATETC {
	enumMu.Lock()
	defer enumMu.Unlock()
	if e, ok := liveEnums[this]; ok {
		return e
	}
	return nil
}

func enumQueryInterface(this, riid, ppv uintptr) uintptr {
	if ppv == 0 || riid == 0 {
		return E_INVALIDARG
	}
	id := (*GUID)(unsafe.Pointer(riid))
	if *id == iidIUnknown || *id == iidIEnumFORMATETC {
		*(*uintptr)(unsafe.Pointer(ppv)) = this
		return S_OK
	}
	*(*uintptr)(unsafe.Pointer(ppv)) = 0
	return E_NOINTERFACE
}

func enumAddRef(this uintptr) uintptr { return 1 }

func enumRelease(this uintptr) uintptr {
	enumMu.Lock()
	delete(liveEnums, this)
	enumMu.Unlock()
	return 0
}

func enumNext(this, celt, rgelt, pceltFetched uintptr) uintptr {
	if celt == 0 {
		return S_OK
	}
	if rgelt == 0 {
		return E_INVALIDARG
	}
	e := enumObject(this)
	if e == nil {
		return E_INVALIDARG
	}
	enumMu.Lock()
	defer enumMu.Unlock()
	if e.index >= 1 {
		if pceltFetched != 0 {
			*(*uint32)(unsafe.Pointer(pceltFetched)) = 0
		}
		return S_FALSE
	}
	fe := (*FORMATETC)(unsafe.Pointer(rgelt))
	*fe = FORMATETC{
		CfFormat: CF_HDROP,
		DwAspect: DVASPECT_CONTENT,
		Lindex:   -1,
		Tymed:    TYMED_HGLOBAL,
	}
	e.index = 1
	if pceltFetched != 0 {
		*(*uint32)(unsafe.Pointer(pceltFetched)) = 1
	}
	if celt == 1 {
		return S_OK
	}
	return S_FALSE
}

func enumSkip(this, celt uintptr) uintptr {
	e := enumObject(this)
	if e == nil {
		return E_INVALIDARG
	}
	enumMu.Lock()
	defer enumMu.Unlock()
	if e.index == 0 && celt >= 1 {
		e.index = 1
		return S_OK
	}
	return S_FALSE
}

func enumReset(this uintptr) uintptr {
	e := enumObject(this)
	if e == nil {
		return E_INVALIDARG
	}
	enumMu.Lock()
	e.index = 0
	enumMu.Unlock()
	return S_OK
}

func enumClone(this, ppenum uintptr) uintptr { return E_NOTIMPL }

// --- IDropSource implementation ---

func dsQueryInterface(this, riid, ppv uintptr) uintptr {
	if ppv == 0 || riid == 0 {
		return E_INVALIDARG
	}
	id := (*GUID)(unsafe.Pointer(riid))
	if *id == iidIUnknown || *id == iidIDropSource {
		*(*uintptr)(unsafe.Pointer(ppv)) = this
		return S_OK
	}
	*(*uintptr)(unsafe.Pointer(ppv)) = 0
	return E_NOINTERFACE
}

func dsAddRef(this uintptr) uintptr  { return 1 }
func dsRelease(this uintptr) uintptr { return 1 }

func dsQueryContinueDrag(this, fEscapePressed, grfKeyState uintptr) uintptr {
	if fEscapePressed != 0 {
		return DRAGDROP_S_CANCEL
	}
	if (grfKeyState & (MK_LBUTTON | MK_RBUTTON)) == 0 {
		return DRAGDROP_S_DROP
	}
	return S_OK
}

func dsGiveFeedback(this, dwEffect uintptr) uintptr {
	return DRAGDROP_S_USEDEFAULTCURSORS
}

// performOleFileDrag drives a real OLE drag-and-drop session for filePath.
func performOleFileDrag(filePath string) bool {
	if filePath == "" {
		return false
	}
	dragFilePath = filePath
	runtime.LockOSThread()
	defer runtime.UnlockOSThread()

	hr, _, _ := procOleInitialize.Call(0)
	if int32(hr) < 0 {
		dragFilePath = ""
		return false
	}
	defer procOleUninitialize.Call()

	var effect uint32 = DROPEFFECT_COPY
	procDoDragDrop.Call(
		uintptr(unsafe.Pointer(&gDataObject)),
		uintptr(unsafe.Pointer(&gDropSource)),
		DROPEFFECT_COPY,
		uintptr(unsafe.Pointer(&effect)),
	)
	runtime.KeepAlive(&gDataObject)
	runtime.KeepAlive(&gDropSource)
	dragFilePath = ""
	return true
}

// ---------------------------------------------------------------------------
// Mini window drag card
// ---------------------------------------------------------------------------

var (
	dragTracking bool
	dragStartX   int32
	dragStartY   int32
)

func loWord(v uintptr) int32 { return int32(int16(v & 0xFFFF)) }
func hiWord(v uintptr) int32 { return int32(int16((v >> 16) & 0xFFFF)) }

func beginDragFromCard() {
	app.mu.Lock()
	f := app.currentFile
	app.mu.Unlock()
	if f == "" {
		p, n := fetchLatestFinal()
		if p != "" {
			f = p
			app.mu.Lock()
			app.currentFile = p
			app.currentName = n
			app.mu.Unlock()
		}
	}
	if f == "" {
		return
	}
	performOleFileDrag(f)
	if app.dragCardHwnd != 0 {
		procInvalidateRect.Call(app.dragCardHwnd, 0, 1)
	}
}

func paintDragCard(hwnd uintptr) {
	var ps PAINTSTRUCT
	hdc, _, _ := procBeginPaint.Call(hwnd, uintptr(unsafe.Pointer(&ps)))
	if hdc == 0 {
		return
	}
	defer procEndPaint.Call(hwnd, uintptr(unsafe.Pointer(&ps)))

	var rc RECT
	procGetClientRect.Call(hwnd, uintptr(unsafe.Pointer(&rc)))
	brush, _, _ := procCreateSolidBrush.Call(uintptr(0x00FFF6EE)) // RGB(238, 246, 255)
	if brush != 0 {
		procFillRect.Call(hdc, uintptr(unsafe.Pointer(&rc)), brush)
		procDeleteObject.Call(brush)
	}
	procSetBkMode.Call(hdc, TRANSPARENT)

	app.mu.Lock()
	name := app.currentName
	app.mu.Unlock()
	line1 := "当前成品：" + name
	if name == "" {
		line1 = "暂无最新成品图，等待 Studio 导出…"
	}
	line2 := "按住此处直接拖入微信 / 企微 / QQ / 文件夹"

	procSetTextColor.Call(hdc, uintptr(0x006E3C1E)) // RGB(30, 60, 110)
	r1 := RECT{Left: 16, Top: 10, Right: rc.Right - 16, Bottom: 40}
	procDrawTextW.Call(hdc, uintptr(unsafe.Pointer(utf16Ptr(line1))), ^uintptr(0),
		uintptr(unsafe.Pointer(&r1)), DT_LEFT|DT_SINGLELINE|DT_VCENTER|DT_END_ELLIPSIS|DT_NOPREFIX)

	procSetTextColor.Call(hdc, uintptr(0x008C6E5A)) // RGB(90, 110, 140)
	r2 := RECT{Left: 16, Top: 42, Right: rc.Right - 16, Bottom: 70}
	procDrawTextW.Call(hdc, uintptr(unsafe.Pointer(utf16Ptr(line2))), ^uintptr(0),
		uintptr(unsafe.Pointer(&r2)), DT_LEFT|DT_SINGLELINE|DT_VCENTER|DT_NOPREFIX)
}

func dragCardWndProc(hwnd uintptr, msg uint32, wParam, lParam uintptr) uintptr {
	switch msg {
	case WM_ERASEBKGND:
		return 1
	case WM_PAINT:
		paintDragCard(hwnd)
		return 0
	case WM_LBUTTONDOWN:
		dragTracking = true
		dragStartX = loWord(lParam)
		dragStartY = hiWord(lParam)
		procSetCapture.Call(hwnd)
		return 0
	case WM_MOUSEMOVE:
		if dragTracking {
			dx := loWord(lParam) - dragStartX
			dy := hiWord(lParam) - dragStartY
			if dx < 0 {
				dx = -dx
			}
			if dy < 0 {
				dy = -dy
			}
			if dx > 4 || dy > 4 {
				dragTracking = false
				procReleaseCapture.Call()
				beginDragFromCard()
			}
		}
		return 0
	case WM_LBUTTONUP:
		if dragTracking {
			dragTracking = false
			procReleaseCapture.Call()
		}
		return 0
	case WM_CAPTURECHANGED:
		dragTracking = false
		return 0
	}
	ret, _, _ := procDefWindowProcW.Call(hwnd, uintptr(msg), wParam, lParam)
	return ret
}
