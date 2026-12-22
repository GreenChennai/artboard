//go:build windows

package main

import (
	"syscall"
)

var (
	user32   = syscall.NewLazyDLL("user32.dll")
	shell32  = syscall.NewLazyDLL("shell32.dll")
	kernel32 = syscall.NewLazyDLL("kernel32.dll")
	gdi32    = syscall.NewLazyDLL("gdi32.dll")
	ole32    = syscall.NewLazyDLL("ole32.dll")
	gdiplus  = syscall.NewLazyDLL("gdiplus.dll")

	// user32
	procRegisterClassExW    = user32.NewProc("RegisterClassExW")
	procCreateWindowExW     = user32.NewProc("CreateWindowExW")
	procDefWindowProcW      = user32.NewProc("DefWindowProcW")
	procDestroyWindow       = user32.NewProc("DestroyWindow")
	procPostQuitMessage     = user32.NewProc("PostQuitMessage")
	procGetMessageW         = user32.NewProc("GetMessageW")
	procTranslateMessage    = user32.NewProc("TranslateMessage")
	procDispatchMessageW    = user32.NewProc("DispatchMessageW")
	procPostMessageW        = user32.NewProc("PostMessageW")
	procSendMessageW        = user32.NewProc("SendMessageW")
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
	procIsWindow            = user32.NewProc("IsWindow")
	procIsWindowVisible     = user32.NewProc("IsWindowVisible")
	procMessageBoxW         = user32.NewProc("MessageBoxW")
	procSetWindowTextW      = user32.NewProc("SetWindowTextW")
	procOpenClipboard       = user32.NewProc("OpenClipboard")
	procEmptyClipboard      = user32.NewProc("EmptyClipboard")
	procSetClipboardData    = user32.NewProc("SetClipboardData")
	procGetClipboardData    = user32.NewProc("GetClipboardData")
	procIsClipboardFormat   = user32.NewProc("IsClipboardFormatAvailable")
	procCloseClipboard      = user32.NewProc("CloseClipboard")
	procGetSystemMetrics    = user32.NewProc("GetSystemMetrics")
	procBeginPaint          = user32.NewProc("BeginPaint")
	procEndPaint            = user32.NewProc("EndPaint")
	procFillRect            = user32.NewProc("FillRect")
	procDrawTextW           = user32.NewProc("DrawTextW")
	procGetClientRect       = user32.NewProc("GetClientRect")
	procInvalidateRect      = user32.NewProc("InvalidateRect")
	procSetCapture          = user32.NewProc("SetCapture")
	procReleaseCapture      = user32.NewProc("ReleaseCapture")
	procSetWindowPos        = user32.NewProc("SetWindowPos")
	procMoveWindow          = user32.NewProc("MoveWindow")
	procAdjustWindowRectEx  = user32.NewProc("AdjustWindowRectEx")
	procGetDpiForWindow     = user32.NewProc("GetDpiForWindow")
	procGetDpiForSystem     = user32.NewProc("GetDpiForSystem")
	procSetDpiAwareCtx      = user32.NewProc("SetProcessDpiAwarenessContext")
	procSetDPIAware         = user32.NewProc("SetProcessDPIAware")

	// shell32
	procShellNotifyIconW = shell32.NewProc("Shell_NotifyIconW")
	procShellExecuteW    = shell32.NewProc("ShellExecuteW")
	procDragQueryFileW   = shell32.NewProc("DragQueryFileW")

	// kernel32 / gdi32
	procGetModuleHandleW   = kernel32.NewProc("GetModuleHandleW")
	procGlobalAlloc        = kernel32.NewProc("GlobalAlloc")
	procGlobalLock         = kernel32.NewProc("GlobalLock")
	procGlobalUnlock       = kernel32.NewProc("GlobalUnlock")
	procGlobalFree         = kernel32.NewProc("GlobalFree")
	procGlobalSize         = kernel32.NewProc("GlobalSize")
	procRtlMoveMemory      = kernel32.NewProc("RtlMoveMemory")
	procGetLastError       = kernel32.NewProc("GetLastError")
	procOpenProcess        = kernel32.NewProc("OpenProcess")
	procCloseHandle        = kernel32.NewProc("CloseHandle")
	procCreateJobObjectW   = kernel32.NewProc("CreateJobObjectW")
	procSetInfoJobObject   = kernel32.NewProc("SetInformationJobObject")
	procAssignProcessToJob = kernel32.NewProc("AssignProcessToJobObject")
	procTerminateJobObject = kernel32.NewProc("TerminateJobObject")
	procCreateMutexW       = kernel32.NewProc("CreateMutexW")
	procFreeConsole        = kernel32.NewProc("FreeConsole")
	procAttachConsole      = kernel32.NewProc("AttachConsole")
	procGenerateCtrlEvent  = kernel32.NewProc("GenerateConsoleCtrlEvent")
	procSetCtrlHandler     = kernel32.NewProc("SetConsoleCtrlHandler")
	procGetExitCodeProcess = kernel32.NewProc("GetExitCodeProcess")
	procGetConsoleWindow   = kernel32.NewProc("GetConsoleWindow")

	procGetStockObject   = gdi32.NewProc("GetStockObject")
	procCreateSolidBrush = gdi32.NewProc("CreateSolidBrush")
	procDeleteObject     = gdi32.NewProc("DeleteObject")
	procSetBkMode        = gdi32.NewProc("SetBkMode")
	procSetTextColor     = gdi32.NewProc("SetTextColor")
	procCreateFontW      = gdi32.NewProc("CreateFontW")
	procSelectObject     = gdi32.NewProc("SelectObject")

	// ole32
	procOleInitialize   = ole32.NewProc("OleInitialize")
	procOleUninitialize = ole32.NewProc("OleUninitialize")
	procDoDragDrop      = ole32.NewProc("DoDragDrop")

	// gdiplus
	procGdiplusStartup     = gdiplus.NewProc("GdiplusStartup")
	procGdiplusShutdown    = gdiplus.NewProc("GdiplusShutdown")
	procGdipCreateBmpFile  = gdiplus.NewProc("GdipCreateBitmapFromFile")
	procGdipDisposeImage   = gdiplus.NewProc("GdipDisposeImage")
	procGdipGetImageWidth  = gdiplus.NewProc("GdipGetImageWidth")
	procGdipGetImageHeight = gdiplus.NewProc("GdipGetImageHeight")
	procGdipGetThumbnail   = gdiplus.NewProc("GdipGetImageThumbnail")
	procGdipCreateFromHDC  = gdiplus.NewProc("GdipCreateFromHDC")
	procGdipDeleteGraphics = gdiplus.NewProc("GdipDeleteGraphics")
	procGdipDrawImageRectI = gdiplus.NewProc("GdipDrawImageRectI")
	procGdipSetInterpMode  = gdiplus.NewProc("GdipSetInterpolationMode")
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
	WM_DPICHANGED     = 0x02E0
	WM_APP            = 0x8000
	WM_TRAYICON       = WM_APP + 1
	WM_APP_SHOW       = WM_APP + 20
	WM_APP_REFRESH    = WM_APP + 21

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

	WS_POPUP         = 0x80000000
	WS_CAPTION       = 0x00C00000
	WS_SYSMENU       = 0x00080000
	WS_VISIBLE       = 0x10000000
	WS_CHILD         = 0x40000000
	WS_MINIMIZEBOX   = 0x00020000
	WS_EX_TOPMOST    = 0x00000008
	WS_EX_TOOLWINDOW = 0x00000080
	BS_PUSHBUTTON    = 0x00000000
	SWP_NOZORDER     = 0x0004
	SWP_NOACTIVATE   = 0x0010

	SW_HIDE = 0
	SW_SHOW = 5

	IDI_APPLICATION   = 32512
	IDC_ARROW         = 32512
	IDC_HAND          = 32649
	COLOR_WINDOW      = 5
	DEFAULT_GUI_FONT  = 17
	WM_SETFONT        = 0x0030
	TRANSPARENT       = 1
	DEFAULT_CHARSET   = 1
	CLEARTYPE_QUALITY = 5
	FW_NORMAL         = 400
	FW_SEMIBOLD       = 600
	FW_BOLD           = 700

	DT_LEFT          = 0x0000
	DT_TOP           = 0x0000
	DT_VCENTER       = 0x0004
	DT_WORDBREAK     = 0x0010
	DT_SINGLELINE    = 0x0020
	DT_NOPREFIX      = 0x0800
	DT_END_ELLIPSIS  = 0x8000
	DT_PATH_ELLIPSIS = 0x4000

	CF_HDROP       = 15
	CF_UNICODETEXT = 13
	GMEM_FIXED     = 0x0000
	GMEM_MOVEABLE  = 0x0002
	GMEM_ZEROINIT  = 0x0040
	SM_CXSCREEN    = 0
	SM_CYSCREEN    = 1

	// OLE drag & drop
	DROPEFFECT_NONE   = 0x00000000
	DROPEFFECT_COPY   = 0x00000001
	DROPEFFECT_MOVE   = 0x00000002
	DROPEFFECT_LINK   = 0x00000004
	DROPEFFECT_SCROLL = 0x80000000
	DVASPECT_CONTENT  = 0x00000001
	TYMED_HGLOBAL     = 0x00000001
	DATADIR_GET       = 0x00000001
	MK_LBUTTON        = 0x0001
	MK_RBUTTON        = 0x0002

	S_OK                         = 0x00000000
	S_FALSE                      = 0x00000001
	E_NOTIMPL                    = 0x80004001
	E_NOINTERFACE                = 0x80004002
	E_INVALIDARG                 = 0x80070057
	E_OUTOFMEMORY                = 0x8007000E
	E_FAIL                       = 0x80004005
	E_UNEXPECTED                 = 0x8000FFFF
	DV_E_FORMATETC               = 0x80040064
	OLE_E_ADVISENOTSUPPORTED     = 0x80040003
	DATA_S_SAMEFORMATETC         = 0x00040130
	DRAGDROP_S_DROP              = 0x00040100
	DRAGDROP_S_CANCEL            = 0x00040101
	DRAGDROP_S_USEDEFAULTCURSORS = 0x00040102

	// process / job / console / dpi
	CREATE_NO_WINDOW                           = 0x08000000
	CREATE_NEW_CONSOLE                         = 0x00000010
	CREATE_NEW_PROCESS_GROUP                   = 0x00000200
	PROCESS_ALL_ACCESS                         = 0x001F0FFF
	JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE         = 0x00002000
	JOB_OBJECT_EXTENDED_LIMIT_INFO             = 9
	ERROR_ALREADY_EXISTS                       = 183
	STILL_ACTIVE                               = 259
	CTRL_C_EVENT                               = 0
	CTRL_BREAK_EVENT                           = 1
	DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2 = ^uintptr(3) // (HANDLE)-4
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

type GUID struct {
	Data1 uint32
	Data2 uint16
	Data3 uint16
	Data4 [8]byte
}

// FORMATETC is 32 bytes on amd64. Fields are only serialized via explicit
// byte offsets in ole_windows.go so struct alignment never leaks into ABI.
type FORMATETC struct {
	CfFormat uint16
	Pad      uint16
	Ptd      uintptr
	DwAspect uint32
	Lindex   int32
	Tymed    uint32
	Pad2     uint32
}

// STGMEDIUM is 24 bytes on amd64.
type STGMEDIUM struct {
	Tymed          uint32
	Pad            uint32
	HGlobal        uintptr
	PUnkForRelease uintptr
}

type DROPFILES struct {
	PFiles uint32
	Pt     POINT
	FNC    int32
	FWide  int32
}

var (
	iidIUnknown       = GUID{Data1: 0x00000000, Data4: [8]byte{0xC0, 0, 0, 0, 0, 0, 0, 0x46}}
	iidIDataObject    = GUID{Data1: 0x0000010E, Data4: [8]byte{0xC0, 0, 0, 0, 0, 0, 0, 0x46}}
	iidIDropSource    = GUID{Data1: 0x00000111, Data4: [8]byte{0xC0, 0, 0, 0, 0, 0, 0, 0x46}}
	iidIEnumFORMATETC = GUID{Data1: 0x00000103, Data4: [8]byte{0xC0, 0, 0, 0, 0, 0, 0, 0x46}}
)

func loWord(v uintptr) int32 { return int32(int16(v & 0xFFFF)) }
func hiWord(v uintptr) int32 { return int32(int16((v >> 16) & 0xFFFF)) }
