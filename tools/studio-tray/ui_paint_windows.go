//go:build windows

package main

import (
	"encoding/binary"
	"fmt"
	"runtime"
	"strings"
	"unsafe"
)

const dtCenter = 0x0001

var (
	dragTracking bool
	dragStartX   int32
	dragStartY   int32
)

func colorRef(r, g, b uint32) uintptr {
	return uintptr(r&0xFF | (g&0xFF)<<8 | (b&0xFF)<<16)
}

func humanSize(n int64) string {
	if n < 1024 {
		return fmt.Sprintf("%d B", n)
	}
	units := []string{"KB", "MB", "GB", "TB"}
	v := float64(n)
	idx := 0
	for v >= 1024 && idx < len(units) {
		v /= 1024
		idx++
	}
	return fmt.Sprintf("%.1f %s", v, units[idx-1])
}

func deliveryStatusDisplay(r *Receipt) (string, uintptr) {
	green := colorRef(20, 130, 80)
	red := colorRef(190, 45, 45)
	orange := colorRef(175, 95, 15)
	blue := colorRef(35, 75, 150)
	muted := colorRef(95, 105, 120)
	if r == nil {
		return "状态：待校验 (pending)", muted
	}
	switch r.Status {
	case statusClipboardCopied:
		msg := "状态：已复制到剪贴板，可直接 Ctrl+V (clipboard_copied)"
		if !r.Clipboard.OK {
			return "状态：失败 (failed) · " + r.Clipboard.ErrorCode, red
		}
		return msg, green
	case statusWindowShown:
		return "状态：悬浮窗已显示 (window_shown)", blue
	case statusDropAccepted:
		return fmt.Sprintf("状态：拖放已接收 (drop_accepted · %s)", r.Drag.EffectName), green
	case statusDropCancelled:
		msg := "状态：拖放已取消，未发送 (drop_cancelled)"
		if r.Drag.ErrorCode != "" {
			msg += " · " + r.Drag.ErrorCode
		}
		return msg, orange
	case statusFailed:
		code := r.ErrorCode
		msg := r.Error
		win := r.Win32Error
		if r.Drag.Status == statusFailed {
			if code == "" {
				code = r.Drag.ErrorCode
			}
			if msg == "" {
				msg = r.Drag.Error
			}
			if win == 0 {
				win = r.Drag.Win32Error
			}
		}
		if code == "" && r.Clipboard.ErrorCode != "" {
			code = r.Clipboard.ErrorCode
		}
		if msg == "" && r.Clipboard.Error != "" {
			msg = r.Clipboard.Error
		}
		if win == 0 && r.Clipboard.Win32Error != 0 {
			win = r.Clipboard.Win32Error
		}
		text := "状态：失败 (failed)"
		if code != "" {
			text += " · " + code
		}
		if win != 0 {
			text += fmt.Sprintf(" · win32_error=%d", win)
		}
		if msg != "" {
			text += " — " + msg
		}
		return text, red
	case statusPending, statusValidated:
		return "状态：已校验，等待显示/复制", muted
	default:
		return "状态：" + r.Status, muted
	}
}

func drawTextRect(hdc uintptr, font uintptr, color uintptr, text string, left, top, right, bottom int32, flags uintptr) {
	if text == "" || right <= left || bottom <= top {
		return
	}
	p, err := newPinnedUTF16(text)
	if err != nil {
		return
	}
	defer p.release()
	old := uintptr(0)
	if font != 0 {
		old, _, _ = procSelectObject.Call(hdc, font)
	}
	procSetBkMode.Call(hdc, TRANSPARENT)
	procSetTextColor.Call(hdc, color)
	r := new(RECT)
	r.Left, r.Top, r.Right, r.Bottom = left, top, right, bottom
	procDrawTextW.Call(hdc, p.raw(), ^uintptr(0), uintptr(unsafe.Pointer(r)), flags)
	runtime.KeepAlive(r)
	if font != 0 && old != 0 {
		procSelectObject.Call(hdc, old)
	}
}

func fillRectColor(hdc uintptr, rc *RECT, color uint32) {
	brush, _, _ := procCreateSolidBrush.Call(uintptr(color))
	if brush == 0 {
		return
	}
	procFillRect.Call(hdc, uintptr(unsafe.Pointer(rc)), brush)
	runtime.KeepAlive(rc)
	procDeleteObject.Call(brush)
}

func paintMiniBackground(hwnd uintptr) {
	ps := new(PAINTSTRUCT)
	hdc, _, _ := procBeginPaint.Call(hwnd, uintptr(unsafe.Pointer(ps)))
	if hdc == 0 {
		runtime.KeepAlive(ps)
		return
	}
	rc := new(RECT)
	procGetClientRect.Call(hwnd, uintptr(unsafe.Pointer(rc)))
	runtime.KeepAlive(rc)
	fillRectColor(hdc, rc, 0x00F8F7F6) // RGB(246,247,248)
	procEndPaint.Call(hwnd, uintptr(unsafe.Pointer(ps)))
	runtime.KeepAlive(ps)
}

func paintDragCard(hwnd uintptr) {
	ps := new(PAINTSTRUCT)
	hdc, _, _ := procBeginPaint.Call(hwnd, uintptr(unsafe.Pointer(ps)))
	if hdc == 0 {
		runtime.KeepAlive(ps)
		return
	}
	defer func() {
		procEndPaint.Call(hwnd, uintptr(unsafe.Pointer(ps)))
		runtime.KeepAlive(ps)
	}()

	rc := new(RECT)
	procGetClientRect.Call(hwnd, uintptr(unsafe.Pointer(rc)))
	runtime.KeepAlive(rc)
	fillRectColor(hdc, rc, 0x00FCFBF9) // RGB(249,251,252)

	app.mu.Lock()
	cur := app.current
	var curCopy *ValidatedFile
	if cur != nil {
		v := *cur
		if cur.Identity.Revision != nil {
			rv := *cur.Identity.Revision
			v.Identity.Revision = &rv
		}
		curCopy = &v
	}
	thumbImg := app.thumbImage
	thumbW := app.thumbW
	thumbH := app.thumbH
	fontTitle := app.fontTitle
	fontBody := app.fontBody
	fontSmall := app.fontSmall
	scale := app.uiScale
	app.mu.Unlock()
	if scale <= 0 {
		scale = 1
	}
	receipt := app.receipts.Current()

	pad := int32(float64(14) * scale)
	thumbBox := int32(float64(112) * scale)
	thumbX := pad
	thumbY := int32(float64(14) * scale)
	box := RECT{Left: thumbX, Top: thumbY, Right: thumbX + thumbBox, Bottom: thumbY + thumbBox}
	fillRectColor(hdc, &box, 0x00F0EEEB) // RGB(235,238,240)

	if thumbImg != 0 && thumbW > 0 && thumbH > 0 {
		drawW := int32(thumbW)
		drawH := int32(thumbH)
		if drawW > thumbBox {
			drawW = thumbBox
		}
		if drawH > thumbBox {
			drawH = thumbBox
		}
		dx := thumbX + (thumbBox-drawW)/2
		dy := thumbY + (thumbBox-drawH)/2
		g := new(uintptr)
		st, _, _ := procGdipCreateFromHDC.Call(hdc, uintptr(unsafe.Pointer(g)))
		if uint32(st) == 0 && *g != 0 {
			procGdipSetInterpMode.Call(*g, 7)
			procGdipDrawImageRectI.Call(*g, thumbImg, uintptr(dx), uintptr(dy), uintptr(drawW), uintptr(drawH))
			procGdipDeleteGraphics.Call(*g)
		}
		runtime.KeepAlive(g)
	} else {
		ph := "无预览"
		if curCopy != nil {
			ph = curCopy.Snapshot.Format
		}
		drawTextRect(hdc, fontSmall, colorRef(120, 128, 140), ph,
			box.Left, box.Top, box.Right, box.Bottom,
			dtCenter|DT_VCENTER|DT_SINGLELINE|DT_NOPREFIX)
	}

	rightX := thumbX + thumbBox + int32(float64(16)*scale)
	right := int32(rc.Right) - int32(float64(14)*scale)
	if right <= rightX+10 {
		right = rightX + 10
	}
	dark := colorRef(26, 30, 38)
	muted := colorRef(96, 106, 120)

	lineH := func(v float64) int32 { return int32(v * scale) }
	drawTextRect(hdc, fontSmall, muted, "Artboard 文件交付", rightX, lineH(0), right, lineH(13), DT_SINGLELINE|DT_VCENTER|DT_NOPREFIX)

	if curCopy == nil {
		drawTextRect(hdc, fontTitle, dark, "暂无选中成品", rightX, lineH(16), right, lineH(44), DT_SINGLELINE|DT_VCENTER|DT_END_ELLIPSIS|DT_NOPREFIX)
		drawTextRect(hdc, fontBody, muted, "请在 Studio 中选择成品并点击“导出并拖拽”；托盘不会猜测目录中的“最新文件”。",
			rightX, lineH(46), right, lineH(96), DT_WORDBREAK|DT_NOPREFIX)
		drawTextRect(hdc, fontSmall, muted, "可将文件复制到剪贴板或打开所在目录。",
			rightX, lineH(100), right, lineH(122), DT_WORDBREAK|DT_NOPREFIX)
		drawTextRect(hdc, fontSmall, colorRef(60, 90, 150), "等待 Studio 交付显式文件身份 (file_path / project_id / artifact_id / revision / format / title)",
			rightX, lineH(126), right, lineH(158), DT_WORDBREAK|DT_NOPREFIX)
		return
	}

	title := curCopy.Title
	if strings.TrimSpace(title) == "" {
		title = curCopy.Snapshot.Name
	}
	metadata := fmt.Sprintf("格式 %s · 大小 %s", curCopy.Snapshot.Format, humanSize(curCopy.Snapshot.SizeBytes))
	if curCopy.Identity.Revision != nil {
		metadata += fmt.Sprintf(" · 修订 %d", *curCopy.Identity.Revision)
	}
	if curCopy.Identity.ArtifactID != "" {
		metadata += " · " + curCopy.Identity.ArtifactID
	}
	pathText := "路径：" + curCopy.Snapshot.Path
	statusText, statusColor := deliveryStatusDisplay(receipt)
	hint := "按住此卡片拖入微信 / 企业微信 / QQ / 文件夹（Esc 取消）"

	drawTextRect(hdc, fontTitle, dark, title, rightX, lineH(14), right, lineH(38), DT_SINGLELINE|DT_VCENTER|DT_END_ELLIPSIS|DT_NOPREFIX)
	drawTextRect(hdc, fontBody, dark, metadata, rightX, lineH(40), right, lineH(60), DT_SINGLELINE|DT_VCENTER|DT_END_ELLIPSIS|DT_NOPREFIX)
	drawTextRect(hdc, fontSmall, muted, pathText, rightX, lineH(62), right, lineH(84), DT_SINGLELINE|DT_VCENTER|DT_PATH_ELLIPSIS|DT_NOPREFIX)
	statusFlags := uintptr(DT_NOPREFIX)
	if !strings.Contains(statusText, "——") && len(statusText) > 42 {
		statusFlags = DT_WORDBREAK | DT_NOPREFIX
	} else {
		statusFlags = DT_SINGLELINE | DT_VCENTER | DT_END_ELLIPSIS | DT_NOPREFIX
	}
	drawTextRect(hdc, fontBody, statusColor, statusText, rightX, lineH(88), right, lineH(122), statusFlags)
	drawTextRect(hdc, fontSmall, muted, hint, rightX, lineH(130), right, lineH(152), DT_SINGLELINE|DT_VCENTER|DT_END_ELLIPSIS|DT_NOPREFIX)
}

func miniWndProc(hwnd uintptr, msg uint32, wParam, lParam uintptr) uintptr {
	switch msg {
	case WM_CLOSE:
		procShowWindow.Call(hwnd, SW_HIDE)
		return 0
	case WM_ERASEBKGND:
		return 1
	case WM_PAINT:
		paintMiniBackground(hwnd)
		return 0
	case WM_COMMAND:
		id := wParam & 0xFFFF
		switch id {
		case btnCopyFile:
			copyCurrentFile(false)
		case btnRevealFile:
			cur := app.getCurrent()
			if cur == nil {
				showMessageBox("Artboard 快捷导出", "当前没有已选中的成品。")
			} else {
				revealInExplorer(cur.Snapshot.Path)
			}
		case btnOpenStudio:
			go openStudioFromTray()
			procShowWindow.Call(hwnd, SW_HIDE)
		case btnHideMini:
			procShowWindow.Call(hwnd, SW_HIDE)
		}
		return 0
	case WM_APP_SHOW:
		cur := app.getCurrent()
		if cur == nil {
			return 0
		}
		loadThumbnailForPath(cur.Snapshot.Path)
		procShowWindow.Call(hwnd, SW_SHOW)
		procUpdateWindow.Call(hwnd)
		procSetForegroundWindow.Call(hwnd)
		app.mu.Lock()
		card := app.dragCardHwnd
		app.mu.Unlock()
		if card != 0 {
			procInvalidateRect.Call(card, 0, 1)
			procUpdateWindow.Call(card)
		}
		procInvalidateRect.Call(hwnd, 0, 1)
		vis, _, _ := procIsWindowVisible.Call(hwnd)
		if vis != 0 {
			return 1
		}
		return 0
	case WM_APP_REFRESH:
		if cur := app.getCurrent(); cur != nil {
			loadThumbnailForPath(cur.Snapshot.Path)
		}
		app.mu.Lock()
		card := app.dragCardHwnd
		app.mu.Unlock()
		if card != 0 {
			procInvalidateRect.Call(card, 0, 0)
		}
		procInvalidateRect.Call(hwnd, 0, 0)
		return 0
	case WM_DPICHANGED:
		dpi := loWord(wParam)
		if dpi >= 72 {
			app.uiScale = float64(dpi) / 96.0
			deleteUIFonts()
			createUIFonts()
		}
		if lParam != 0 {
			raw := readBytesAt(lParam, 16)
			if len(raw) == 16 {
				left := int32(binary.LittleEndian.Uint32(raw[0:4]))
				top := int32(binary.LittleEndian.Uint32(raw[4:8]))
				right := int32(binary.LittleEndian.Uint32(raw[8:12]))
				bottom := int32(binary.LittleEndian.Uint32(raw[12:16]))
				w := right - left
				h := bottom - top
				if w > 0 && h > 0 {
					procSetWindowPos.Call(hwnd, 0, uintptr(left), uintptr(top), uintptr(w), uintptr(h), SWP_NOZORDER|SWP_NOACTIVATE)
				}
			}
		}
		app.mu.Lock()
		card := app.dragCardHwnd
		app.mu.Unlock()
		if card != 0 {
			procMoveWindow.Call(card, uintptr(sc(miniCardX)), uintptr(sc(miniCardY)), uintptr(sc(miniCardW)), uintptr(sc(miniCardH)), 1)
		}
		procInvalidateRect.Call(hwnd, 0, 0)
		return 0
	}
	ret, _, _ := procDefWindowProcW.Call(hwnd, uintptr(msg), wParam, lParam)
	return ret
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
			threshold := int32(sc(4))
			if dx > threshold || dy > threshold {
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

// beginDragFromCard revalidates the explicit file identity right before OLE
// drag-out and records the exact DoDragDrop outcome.
func beginDragFromCard() {
	cur := app.getCurrent()
	if cur == nil {
		return
	}
	if app.validator == nil {
		return
	}
	validated, verr := app.validator.Revalidate(cur)
	if verr != nil {
		app.receipts.RecordDragPreflightFailure(verr.Code, verr.Message, verr.Win32Error)
		refreshMiniWindow()
		return
	}
	app.setCurrent(validated)
	res := performOleFileDrag(validated.Snapshot.Path)
	if res.DragAttempted {
		app.receipts.RecordDrag(res.Outcome)
	} else {
		app.receipts.RecordDragWin32Failure(res.Outcome.ErrorCode, res.Outcome.Error, res.Outcome.Win32Error)
	}
	refreshMiniWindow()
}
