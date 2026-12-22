//go:build windows

package main

import (
	"context"
	"encoding/json"
	"fmt"
	"io"
	"runtime"
	"strings"
	"syscall"
	"time"
	"unsafe"
)

const (
	cmdOpenStudio = 1001
	cmdOpenMini   = 1002
	cmdCopyLatest = 1003
	cmdHubStatus  = 1004
	cmdRestartSrv = 1005
	cmdQuit       = 1006

	btnCopyFile   = 2001
	btnRevealFile = 2002
	btnOpenStudio = 2003
	btnHideMini   = 2004

	// Logical (96 DPI) layout units. Scaled by app.uiScale at runtime.
	miniWindowW = 680
	miniWindowH = 246
	miniCardX   = 10
	miniCardY   = 10
	miniCardW   = 660
	miniCardH   = 176
)

func mustGlobalUTF16(s string) *pinnedUTF16 {
	p, err := newPinnedUTF16(s)
	if err != nil {
		return &pinnedUTF16{}
	}
	return p
}

var (
	trayClassUTF16     = mustGlobalUTF16("ArtboardStudioTrayClassV2")
	miniClassUTF16     = mustGlobalUTF16("ArtboardMiniQuickWinV2")
	dragCardClassUTF16 = mustGlobalUTF16("ArtboardMiniDragCardV2")
	buttonClassUTF16   = mustGlobalUTF16("BUTTON")
)

func initDpiAwareness() {
	if err := procSetDpiAwareCtx.Find(); err == nil {
		if r, _, _ := procSetDpiAwareCtx.Call(DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2); r != 0 {
			return
		}
	}
	if err := procSetDPIAware.Find(); err == nil {
		procSetDPIAware.Call()
	}
}

func systemDPI() int {
	if err := procGetDpiForSystem.Find(); err == nil {
		if r, _, _ := procGetDpiForSystem.Call(); int(r) >= 72 && int(r) <= 1000 {
			return int(r)
		}
	}
	return 96
}

func sc(n int) int {
	scale := app.uiScale
	if scale <= 0 {
		scale = 1
	}
	v := int(float64(n)*scale + 0.5)
	if v < 1 {
		v = 1
	}
	return v
}

func createUIFont(px int, weight uintptr) uintptr {
	if px < 8 {
		px = 8
	}
	face, err := newPinnedUTF16("Microsoft YaHei UI")
	if err != nil {
		return 0
	}
	defer face.release()
	neg := uintptr(uint32(int32(-px)))
	h, _, _ := procCreateFontW.Call(
		neg, 0, 0, 0, weight, 0, 0, 0,
		DEFAULT_CHARSET, 0, 0, CLEARTYPE_QUALITY, 0,
		face.raw(),
	)
	return h
}

func createUIFonts() {
	scale := app.uiScale
	if scale <= 0 {
		scale = 1
	}
	app.fontTitle = createUIFont(int(16*scale+0.5), FW_BOLD)
	app.fontBody = createUIFont(int(12.5*scale+0.5), FW_NORMAL)
	app.fontSmall = createUIFont(int(11*scale+0.5), FW_NORMAL)
}

func deleteUIFonts() {
	for _, h := range []uintptr{app.fontTitle, app.fontBody, app.fontSmall} {
		if h != 0 {
			procDeleteObject.Call(h)
		}
	}
	app.fontTitle = 0
	app.fontBody = 0
	app.fontSmall = 0
}

func createTrayWindow(hInst uintptr) uintptr {
	icon, _, _ := procLoadIconW.Call(0, IDI_APPLICATION)
	wc := &WNDCLASSEXW{
		Size:      uint32(unsafe.Sizeof(WNDCLASSEXW{})),
		WndProc:   syscall.NewCallback(trayWndProc),
		Instance:  hInst,
		Icon:      icon,
		ClassName: trayClassUTF16.ptr,
	}
	procRegisterClassExW.Call(uintptr(unsafe.Pointer(wc)))
	runtime.KeepAlive(wc)

	title, err := newPinnedUTF16("Artboard Studio Tray")
	if err != nil {
		return 0
	}
	defer title.release()
	hwnd, _, _ := procCreateWindowExW.Call(
		0,
		trayClassUTF16.raw(),
		title.raw(),
		0,
		0, 0, 0, 0,
		0, 0, hInst, 0,
	)
	return hwnd
}

func createButton(parent, hInst uintptr, text string, id uintptr, x, y, w, h int) uintptr {
	p, err := newPinnedUTF16(text)
	if err != nil {
		return 0
	}
	defer p.release()
	b, _, _ := procCreateWindowExW.Call(
		0,
		buttonClassUTF16.raw(),
		p.raw(),
		WS_CHILD|WS_VISIBLE|BS_PUSHBUTTON,
		uintptr(x), uintptr(y), uintptr(w), uintptr(h),
		parent, id, hInst, 0,
	)
	if b != 0 && app.fontBody != 0 {
		procSendMessageW.Call(b, WM_SETFONT, app.fontBody, 1)
	}
	return b
}

func createMiniWindow(hInst uintptr) {
	if app.uiScale <= 0 {
		app.uiScale = 1
	}
	app.uiScale = float64(systemDPI()) / 96.0
	if app.uiScale < 1 {
		app.uiScale = 1
	}
	createUIFonts()

	cursor, _, _ := procLoadCursorW.Call(0, IDC_ARROW)
	icon, _, _ := procLoadIconW.Call(0, IDI_APPLICATION)
	wc := &WNDCLASSEXW{
		Size:       uint32(unsafe.Sizeof(WNDCLASSEXW{})),
		WndProc:    syscall.NewCallback(miniWndProc),
		Instance:   hInst,
		Icon:       icon,
		Cursor:     cursor,
		Background: COLOR_WINDOW + 1,
		ClassName:  miniClassUTF16.ptr,
	}
	procRegisterClassExW.Call(uintptr(unsafe.Pointer(wc)))
	runtime.KeepAlive(wc)

	handCursor, _, _ := procLoadCursorW.Call(0, uintptr(IDC_HAND))
	if handCursor == 0 {
		handCursor = cursor
	}
	wcDrag := &WNDCLASSEXW{
		Size:      uint32(unsafe.Sizeof(WNDCLASSEXW{})),
		WndProc:   syscall.NewCallback(dragCardWndProc),
		Instance:  hInst,
		Cursor:    handCursor,
		ClassName: dragCardClassUTF16.ptr,
	}
	procRegisterClassExW.Call(uintptr(unsafe.Pointer(wcDrag)))
	runtime.KeepAlive(wcDrag)

	sw, _, _ := procGetSystemMetrics.Call(SM_CXSCREEN)
	sh, _, _ := procGetSystemMetrics.Call(SM_CYSCREEN)
	clientW, clientH := sc(miniWindowW), sc(miniWindowH)
	style := uint32(WS_CAPTION | WS_SYSMENU)
	exStyle := uint32(WS_EX_TOPMOST | WS_EX_TOOLWINDOW)
	wr := &RECT{Left: 0, Top: 0, Right: int32(clientW), Bottom: int32(clientH)}
	procAdjustWindowRectEx.Call(uintptr(unsafe.Pointer(wr)), uintptr(style), 0, uintptr(exStyle))
	runtime.KeepAlive(wr)
	outerW := int(wr.Right - wr.Left)
	outerH := int(wr.Bottom - wr.Top)
	if outerW <= 0 || outerH <= 0 {
		outerW, outerH = clientW, clientH
	}
	x := int(sw) - outerW - sc(24)
	y := int(sh) - outerH - sc(72)
	if x < 0 {
		x = 0
	}
	if y < 0 {
		y = 0
	}
	title, err := newPinnedUTF16("Artboard 快捷速览与导出")
	if err != nil {
		return
	}
	defer title.release()
	hwnd, _, _ := procCreateWindowExW.Call(
		uintptr(exStyle),
		miniClassUTF16.raw(),
		title.raw(),
		uintptr(style),
		uintptr(x), uintptr(y), uintptr(outerW), uintptr(outerH),
		0, 0, hInst, 0,
	)
	if hwnd == 0 {
		app.addError("ui", "MINI_WINDOW_CREATE_FAILED", "CreateWindowExW returned 0")
		return
	}
	app.mu.Lock()
	app.miniHwnd = hwnd
	app.mu.Unlock()

	empty, _ := newPinnedUTF16("")
	defer empty.release()
	card, _, _ := procCreateWindowExW.Call(
		0,
		dragCardClassUTF16.raw(),
		empty.raw(),
		WS_CHILD|WS_VISIBLE,
		uintptr(sc(miniCardX)), uintptr(sc(miniCardY)), uintptr(sc(miniCardW)), uintptr(sc(miniCardH)),
		hwnd, 0, hInst, 0,
	)
	app.mu.Lock()
	app.dragCardHwnd = card
	app.mu.Unlock()

	by := sc(196)
	bh := sc(32)
	createButton(hwnd, hInst, "复制文件 (Ctrl+V)", btnCopyFile, sc(12), by, sc(190), bh)
	createButton(hwnd, hInst, "打开所在目录", btnRevealFile, sc(214), by, sc(170), bh)
	createButton(hwnd, hInst, "打开 Studio", btnOpenStudio, sc(396), by, sc(140), bh)
	createButton(hwnd, hInst, "隐藏", btnHideMini, sc(548), by, sc(100), bh)
}

func addTrayIcon(hwnd uintptr) bool {
	if hwnd == 0 {
		return false
	}
	nid := new(NOTIFYICONDATAW)
	nid.CbSize = uint32(unsafe.Sizeof(NOTIFYICONDATAW{}))
	nid.HWnd = hwnd
	nid.UID = 1
	nid.UFlags = NIF_MESSAGE | NIF_ICON | NIF_TIP
	nid.UCallbackMessage = WM_TRAYICON
	icon, _, _ := procLoadIconW.Call(0, IDI_APPLICATION)
	nid.HIcon = icon
	copyUTF16ToArray(nid.SzTip[:], "Artboard Studio v2.3.0 — 双击打开工作台 · 右键快捷菜单")
	r, _, _ := procShellNotifyIconW.Call(NIM_ADD, uintptr(unsafe.Pointer(nid)))
	runtime.KeepAlive(nid)
	app.mu.Lock()
	app.trayIconAdded = r != 0
	app.mu.Unlock()
	return r != 0
}

func removeTrayIcon(hwnd uintptr) {
	if hwnd == 0 {
		return
	}
	nid := new(NOTIFYICONDATAW)
	nid.CbSize = uint32(unsafe.Sizeof(NOTIFYICONDATAW{}))
	nid.HWnd = hwnd
	nid.UID = 1
	procShellNotifyIconW.Call(NIM_DELETE, uintptr(unsafe.Pointer(nid)))
	runtime.KeepAlive(nid)
}

func appendMenuItem(menu, flags, id uintptr, text string) {
	if text == "" {
		procAppendMenuW.Call(menu, flags, id, 0)
		return
	}
	p, err := newPinnedUTF16(text)
	if err != nil {
		return
	}
	defer p.release()
	procAppendMenuW.Call(menu, flags, id, p.raw())
}

func trayWndProc(hwnd uintptr, msg uint32, wParam, lParam uintptr) uintptr {
	switch msg {
	case WM_TRAYICON:
		switch lParam {
		case WM_LBUTTONDBLCLK:
			go openStudioFromTray()
		case WM_RBUTTONUP:
			menu, _, _ := procCreatePopupMenu.Call()
			if menu == 0 {
				return 0
			}
			appendMenuItem(menu, MF_STRING, cmdOpenStudio, "打开 Artboard Studio（主工作台）")
			appendMenuItem(menu, MF_STRING, cmdOpenMini, "唤起迷你速览窗（当前成品）")
			appendMenuItem(menu, MF_STRING, cmdCopyLatest, "复制当前成品（显式选中项，Ctrl+V 发送）")
			appendMenuItem(menu, MF_SEPARATOR, 0, "")
			appendMenuItem(menu, MF_STRING, cmdHubStatus, "检查全链路连通状态")
			appendMenuItem(menu, MF_STRING, cmdRestartSrv, "重启 Studio 服务（仅自有实例）")
			appendMenuItem(menu, MF_SEPARATOR, 0, "")
			appendMenuItem(menu, MF_STRING, cmdQuit, "退出 Artboard Tray")

			pt := new(POINT)
			procGetCursorPos.Call(uintptr(unsafe.Pointer(pt)))
			runtime.KeepAlive(pt)
			procSetForegroundWindow.Call(hwnd)
			cmd, _, _ := procTrackPopupMenu.Call(menu, TPM_LEFTALIGN|TPM_BOTTOMALIGN|TPM_RETURNCMD, uintptr(pt.X), uintptr(pt.Y), 0, hwnd, 0)
			procDestroyMenu.Call(menu)

			switch cmd {
			case cmdOpenStudio:
				go openStudioFromTray()
			case cmdOpenMini:
				if cur := app.getCurrent(); cur != nil {
					showMiniWindow(cur)
				} else {
					go openStudioFromTray()
				}
			case cmdCopyLatest:
				go copyCurrentFile(true)
			case cmdHubStatus:
				go showHubSummary()
			case cmdRestartSrv:
				go restartStudioFromMenu()
			case cmdQuit:
				procDestroyWindow.Call(hwnd)
			}
		}
		return 0

	case WM_CLOSE:
		procDestroyWindow.Call(hwnd)
		return 0
	case WM_DESTROY:
		removeTrayIcon(hwnd)
		procPostQuitMessage.Call(0)
		return 0
	}
	ret, _, _ := procDefWindowProcW.Call(hwnd, uintptr(msg), wParam, lParam)
	return ret
}

func openStudioFromTray() {
	if app.studio == nil {
		return
	}
	snap := app.studio.EnsureStudio(context.Background())
	if snap.Port > 0 {
		openURLOrPath(fmt.Sprintf("http://127.0.0.1:%d/", snap.Port))
		return
	}
	msg := "Studio 启动失败"
	if snap.Error != "" {
		msg += "：" + snap.Error
	}
	showMessageBox("Artboard Studio", msg)
}

func restartStudioFromMenu() {
	if app.studio == nil {
		return
	}
	res := app.studio.StopOwned(context.Background())
	if res.BorrowedKept {
		showMessageBox("Artboard Studio", "当前 Studio 为外部启动的借用实例，托盘不会结束它；将继续复用该实例。")
	}
	snap := app.studio.EnsureStudio(context.Background())
	if snap.Port <= 0 {
		showMessageBox("Artboard Studio", "Studio 启动失败："+snap.Error)
	}
}

func showHubSummary() {
	if app.studio == nil {
		return
	}
	snap := app.studio.EnsureStudio(context.Background())
	if snap.Port <= 0 {
		showMessageBox("Artboard Studio 连通状态", "Studio 后端未就绪："+snap.Error)
		return
	}
	client := newLoopbackHTTPClient(1500 * time.Millisecond)
	resp, err := client.Get(fmt.Sprintf("http://127.0.0.1:%d/api/hub/status", snap.Port))
	if err != nil {
		showMessageBox("Artboard Studio 连通状态", "Studio 后端未响应，请尝试重启 Studio 服务。")
		return
	}
	defer resp.Body.Close()
	body, _ := io.ReadAll(io.LimitReader(resp.Body, 512*1024))
	var data any
	if json.Unmarshal(body, &data) != nil {
		showMessageBox("Artboard Studio 连通状态", "返回内容不是有效 JSON。")
		return
	}
	b, _ := json.MarshalIndent(data, "", "  ")
	msg := "Artboard 全链路连通状态：\n\n" + string(b)
	runes := []rune(msg)
	if len(runes) > 1200 {
		msg = string(runes[:1200]) + "\n..."
	}
	showMessageBox("Artboard Studio Hub", msg)
}

func copyCurrentFile(showSuccessDialog bool) {
	cur := app.getCurrent()
	if cur == nil {
		showMessageBox("Artboard 快捷导出", "当前没有已选中的成品。请在 Studio 中选择成品后点击“导出并拖拽”。")
		return
	}
	if app.validator == nil {
		return
	}
	validated, verr := app.validator.Revalidate(cur)
	if verr != nil {
		app.receipts.RecordFailure(verr.Code, verr.Message, verr.Win32Error)
		refreshMiniWindow()
		showMessageBox("Artboard 快捷导出", fmt.Sprintf("复制失败（%s，win32_error=%d）：\n%s", verr.Code, verr.Win32Error, verr.Message))
		return
	}
	app.setCurrent(validated)
	res := copyFileToClipboard(validated.Snapshot.Path)
	app.receipts.RecordClipboard(res)
	refreshMiniWindow()
	if !res.OK {
		showMessageBox("Artboard 快捷导出", fmt.Sprintf("复制失败（%s，win32_error=%d）：\n%s", res.ErrorCode, res.Win32Error, res.Error))
		return
	}
	if showSuccessDialog {
		showMessageBox("Artboard 快捷导出", "已复制真实文件对象：\n"+validated.Snapshot.Name+"\n\n直接 Ctrl+V 即可发到微信 / 企业微信 / QQ / 文件夹。")
	}
}

func showMessageBox(title, body string) {
	pt, err1 := newPinnedUTF16(title)
	pb, err2 := newPinnedUTF16(body)
	if err1 != nil || err2 != nil {
		if pt != nil {
			pt.release()
		}
		if pb != nil {
			pb.release()
		}
		return
	}
	defer pt.release()
	defer pb.release()
	procMessageBoxW.Call(0, pb.raw(), pt.raw(), 0x40)
}

func openURLOrPath(target string) {
	pOp, err1 := newPinnedUTF16("open")
	pTarget, err2 := newPinnedUTF16(target)
	if err1 != nil || err2 != nil {
		if pOp != nil {
			pOp.release()
		}
		if pTarget != nil {
			pTarget.release()
		}
		return
	}
	defer pOp.release()
	defer pTarget.release()
	procShellExecuteW.Call(0, pOp.raw(), pTarget.raw(), 0, 0, SW_SHOW)
}

func revealInExplorer(path string) {
	if strings.TrimSpace(path) == "" {
		return
	}
	pExe, err1 := newPinnedUTF16("explorer.exe")
	params := fmt.Sprintf(`/select,"%s"`, strings.ReplaceAll(path, `"`, ""))
	pParams, err2 := newPinnedUTF16(params)
	pOp, err3 := newPinnedUTF16("open")
	if err1 != nil || err2 != nil || err3 != nil {
		if pExe != nil {
			pExe.release()
		}
		if pParams != nil {
			pParams.release()
		}
		if pOp != nil {
			pOp.release()
		}
		return
	}
	defer pExe.release()
	defer pParams.release()
	defer pOp.release()
	procShellExecuteW.Call(0, pOp.raw(), pExe.raw(), pParams.raw(), 0, SW_SHOW)
}

// showMiniWindow asks the UI thread (via SendMessage) to refresh, show and
// report visibility truthfully.
func showMiniWindow(v *ValidatedFile) (bool, string) {
	if v != nil {
		app.setCurrent(v)
	}
	app.mu.Lock()
	hwnd := app.miniHwnd
	app.mu.Unlock()
	if hwnd == 0 {
		return false, "mini window handle unavailable"
	}
	r, _, _ := procSendMessageW.Call(hwnd, WM_APP_SHOW, 0, 0)
	if r == 0 {
		return false, "mini window shown message returned false"
	}
	return true, "mini window displayed"
}

func refreshMiniWindow() {
	app.mu.Lock()
	hwnd := app.miniHwnd
	app.mu.Unlock()
	if hwnd != 0 {
		procPostMessageW.Call(hwnd, WM_APP_REFRESH, 0, 0)
	}
}

func bringMiniToFront() {
	app.mu.Lock()
	mini := app.miniHwnd
	tray := app.trayHwnd
	app.mu.Unlock()
	if cur := app.getCurrent(); cur != nil && mini != 0 {
		showMiniWindow(cur)
		return
	}
	if tray != 0 {
		procSetForegroundWindow.Call(tray)
	}
}

// --- GDI+ thumbnail loading (UI thread only) ---

type gdiplusStartupInput struct {
	GdiplusVersion           uint32
	DebugEventCallback       uintptr
	SuppressBackgroundThread int32
	SuppressExternalCodecs   int32
}

func initGdiplus() error {
	if err := gdiplus.Load(); err != nil {
		return fmt.Errorf("gdiplus.dll load failed: %w", err)
	}
	input := &gdiplusStartupInput{GdiplusVersion: 1}
	token := new(uintptr)
	status, _, _ := procGdiplusStartup.Call(
		uintptr(unsafe.Pointer(token)),
		uintptr(unsafe.Pointer(input)),
		0,
	)
	runtime.KeepAlive(input)
	runtime.KeepAlive(token)
	if uint32(status) != 0 || *token == 0 {
		return fmt.Errorf("GdiplusStartup status=%d", uint32(status))
	}
	app.mu.Lock()
	app.gdiplusToken = *token
	app.mu.Unlock()
	return nil
}

func shutdownGdiplus() {
	app.mu.Lock()
	token := app.gdiplusToken
	app.gdiplusToken = 0
	app.mu.Unlock()
	if token != 0 {
		procGdiplusShutdown.Call(token)
	}
}

func disposeThumbnail() {
	app.mu.Lock()
	img := app.thumbImage
	app.thumbImage = 0
	app.thumbPath = ""
	app.thumbW = 0
	app.thumbH = 0
	app.mu.Unlock()
	if img != 0 {
		procGdipDisposeImage.Call(img)
	}
}

func loadThumbnailForPath(path string) {
	app.mu.Lock()
	same := app.thumbPath == path
	app.mu.Unlock()
	if same {
		return
	}
	disposeThumbnail()
	if path == "" || app.gdiplusToken == 0 {
		return
	}
	gp := path
	if len(gp) >= 248 && !strings.HasPrefix(gp, `\\?\`) {
		gp = `\\?\` + gp
	}
	u, err := syscall.UTF16FromString(gp)
	if err != nil || len(u) == 0 {
		return
	}
	var pin runtime.Pinner
	pin.Pin(&u[0])
	bitmap := new(uintptr)
	status, _, _ := procGdipCreateBmpFile.Call(
		uintptr(unsafe.Pointer(&u[0])),
		uintptr(unsafe.Pointer(bitmap)),
	)
	pin.Unpin()
	runtime.KeepAlive(u)
	runtime.KeepAlive(bitmap)
	if uint32(status) != 0 || *bitmap == 0 {
		return
	}
	imgW := new(uint32)
	imgH := new(uint32)
	procGdipGetImageWidth.Call(*bitmap, uintptr(unsafe.Pointer(imgW)))
	procGdipGetImageHeight.Call(*bitmap, uintptr(unsafe.Pointer(imgH)))
	runtime.KeepAlive(imgW)
	runtime.KeepAlive(imgH)
	if *imgW == 0 || *imgH == 0 {
		procGdipDisposeImage.Call(*bitmap)
		return
	}
	box := sc(112)
	if box < 32 {
		box = 32
	}
	tw := int(*imgW)
	th := int(*imgH)
	if tw > box || th > box {
		if tw >= th {
			th = int(float64(th) * float64(box) / float64(tw))
			tw = box
		} else {
			tw = int(float64(tw) * float64(box) / float64(th))
			th = box
		}
	}
	if tw < 1 {
		tw = 1
	}
	if th < 1 {
		th = 1
	}
	thumb := new(uintptr)
	tstatus, _, _ := procGdipGetThumbnail.Call(
		*bitmap,
		uintptr(tw),
		uintptr(th),
		uintptr(unsafe.Pointer(thumb)),
		0,
		0,
	)
	runtime.KeepAlive(thumb)
	procGdipDisposeImage.Call(*bitmap)
	if uint32(tstatus) != 0 || *thumb == 0 {
		app.mu.Lock()
		app.thumbPath = path // remember attempt to avoid reload loops
		app.mu.Unlock()
		return
	}
	app.mu.Lock()
	app.thumbImage = *thumb
	app.thumbW = tw
	app.thumbH = th
	app.thumbPath = path
	app.mu.Unlock()
}
