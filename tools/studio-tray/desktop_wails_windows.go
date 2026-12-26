//go:build windows

package main

import (
	"context"
	_ "embed"
	"errors"
	"fmt"
	"os"
	"path/filepath"
	"strings"
	"time"
	"unsafe"

	"github.com/wailsapp/wails/v3/pkg/application"
	"github.com/wailsapp/wails/v3/pkg/events"
	"golang.org/x/sys/windows"
)

const (
	webView2DownloadPage = "https://developer.microsoft.com/microsoft-edge/webview2/"
	mbYesNo              = 0x00000004
	mbIconError          = 0x00000010
	mbIconInfo           = 0x00000040
	mbSetForeground      = 0x00010000
	mbTopmost            = 0x00040000
	idYes                = 6
)

var (
	user32DLL             = windows.NewLazySystemDLL("user32.dll")
	procMsgBoxW           = user32DLL.NewProc("MessageBoxW")
	procLoadImageW        = user32DLL.NewProc("LoadImageW")
	procCreateIconFromRes = user32DLL.NewProc("CreateIconFromResourceEx")
)

func applyWindowIcon(hwnd uintptr) {
	if hwnd == 0 {
		return
	}
	const (
		imageIcon      = 1
		lrDefaultColor = 0x0000
		wmSetIcon      = 0x0080
		iconSmall      = 0
		iconBig        = 1
	)
	hInst, _, _ := procGetModuleHandleW.Call(0)
	hBig, _, _ := procLoadImageW.Call(hInst, 1, imageIcon, 64, 64, lrDefaultColor)
	hSmall, _, _ := procLoadImageW.Call(hInst, 1, imageIcon, 32, 32, lrDefaultColor)
	if hBig == 0 && len(embeddedTrayIconPNG) > 0 {
		hBig, _, _ = procCreateIconFromRes.Call(
			uintptr(unsafe.Pointer(&embeddedTrayIconPNG[0])),
			uintptr(len(embeddedTrayIconPNG)),
			1, 0x00030000, 64, 64, lrDefaultColor,
		)
	}
	if hSmall == 0 {
		hSmall = hBig
	}
	if hBig != 0 {
		_, _, _ = procSendMessageW.Call(hwnd, wmSetIcon, iconBig, hBig)
	}
	if hSmall != 0 {
		_, _, _ = procSendMessageW.Call(hwnd, wmSetIcon, iconSmall, hSmall)
	}
}

func nativeMessageBox(title, body string, style uintptr) int {
	r, _, _ := procMsgBoxW.Call(0,
		uintptr(unsafe.Pointer(windows.StringToUTF16Ptr(body))),
		uintptr(unsafe.Pointer(windows.StringToUTF16Ptr(title))),
		style)
	return int(r)
}

func showMessageBox(title, body string) {
	nativeMessageBox(title, body, mbIconInfo|mbSetForeground)
}

func openURLOrPath(target string) {
	if strings.TrimSpace(target) == "" {
		return
	}
	_ = windows.ShellExecute(0,
		windows.StringToUTF16Ptr("open"),
		windows.StringToUTF16Ptr(target),
		nil, nil, windows.SW_SHOWNORMAL)
}

func revealInExplorer(path string) {
	if strings.TrimSpace(path) == "" {
		return
	}
	params := fmt.Sprintf(`/select,"%s"`, strings.ReplaceAll(path, `"`, ""))
	_ = windows.ShellExecute(0,
		windows.StringToUTF16Ptr("open"),
		windows.StringToUTF16Ptr("explorer.exe"),
		windows.StringToUTF16Ptr(params),
		nil, windows.SW_SHOWNORMAL)
}

//go:embed assets/tray-icon.png
var embeddedTrayIconPNG []byte

func buildTrayIconPNG() []byte {
	return embeddedTrayIconPNG
}

// --- WebView2 compatibility guards (ported from AXD-Tool-Hub) ---

func webView2Missing(info map[string]any) bool {
	v, ok := info["WebView2"]
	return ok && fmt.Sprint(v) == ""
}

func webView2Free(dir string) bool {
	if dir == "" {
		return true
	}
	f, err := os.OpenFile(filepath.Join(dir, "EBWebView", "lockfile"), os.O_RDWR, 0)
	if err != nil {
		return !errors.Is(err, windows.ERROR_SHARING_VIOLATION) && !errors.Is(err, windows.ERROR_ACCESS_DENIED)
	}
	_ = f.Close()
	return true
}

func waitWebView2Folder(dir string, max, step time.Duration) {
	for waited := time.Duration(0); waited < max; waited += step {
		if webView2Free(dir) {
			return
		}
		time.Sleep(step)
	}
}

func splitArgsEnv(s string) []string {
	var out []string
	var cur strings.Builder
	quoted := false
	for _, r := range s {
		switch {
		case r == '"':
			quoted = !quoted
			cur.WriteRune(r)
		case (r == ' ' || r == '\t' || r == '\n' || r == '\r') && !quoted:
			if cur.Len() > 0 {
				out = append(out, cur.String())
				cur.Reset()
			}
		default:
			cur.WriteRune(r)
		}
	}
	if cur.Len() > 0 {
		out = append(out, cur.String())
	}
	return out
}

func addFeature(list []string, feature string) []string {
	f := strings.TrimSpace(strings.Trim(feature, `"`))
	if f == "" {
		return list
	}
	for _, x := range list {
		if x == f {
			return list
		}
	}
	return append(list, f)
}

func addFeatures(list []string, csv string) []string {
	for _, f := range strings.Split(strings.Trim(csv, `"`), ",") {
		list = addFeature(list, f)
	}
	return list
}

func browserArgs(env string) (disabled, enabled, other []string) {
	for _, a := range splitArgsEnv(env) {
		k, v, _ := strings.Cut(a, "=")
		switch k {
		case "--disable-features":
			disabled = addFeatures(disabled, v)
		case "--enable-features":
			enabled = addFeatures(enabled, v)
		default:
			other = append(other, a)
		}
	}
	has := false
	for _, f := range enabled {
		if f == "CalculateNativeWinOcclusion" {
			has = true
		}
	}
	if !has {
		disabled = addFeature(disabled, "CalculateNativeWinOcclusion")
	}
	return disabled, enabled, other
}

// --- Shared actions ---

func openStudioFromUI() error {
	if app.studio == nil {
		return errors.New("Studio 管理器未初始化")
	}
	snap := app.studio.EnsureStudio(context.Background())
	if snap.Port > 0 {
		openURLOrPath(fmt.Sprintf("http://127.0.0.1:%d/", snap.Port))
		return nil
	}
	if snap.Error != "" {
		return errors.New(snap.Error)
	}
	return errors.New("Studio 后端未能启动")
}

func openStudioFromTray() {
	if err := openStudioFromUI(); err != nil {
		showMessageBox("Artboard Studio", "Studio 启动失败："+err.Error())
	}
}

func copyCurrentFileSync() (clipboardCopyResult, error) {
	cur := app.getCurrent()
	if cur == nil {
		return clipboardCopyResult{ErrorCode: "NO_FILE"}, errors.New("当前没有已同步的成品，请在网页工作台点击「复制」")
	}
	if app.validator == nil {
		return clipboardCopyResult{ErrorCode: "VALIDATOR_UNAVAILABLE"}, errors.New("文件校验器未就绪")
	}
	validated, verr := app.validator.Revalidate(cur)
	if verr != nil {
		app.receipts.RecordFailure(verr.Code, verr.Message, verr.Win32Error)
		refreshDesktopWindow()
		return clipboardCopyResult{ErrorCode: verr.Code, Win32Error: verr.Win32Error}, errors.New(verr.Message)
	}
	app.setCurrent(validated)
	res := copyFileToClipboard(validated.Snapshot.Path)
	app.receipts.RecordClipboard(res)
	refreshDesktopWindow()
	if !res.OK {
		return res, errors.New(res.Error)
	}
	return res, nil
}

// --- Desktop window lifecycle helpers ---

func showDesktopWindow() bool {
	app.mu.Lock()
	fn := app.showWinFn
	app.mu.Unlock()
	if fn == nil {
		return false
	}
	return fn()
}

func hideDesktopWindow() {
	app.mu.Lock()
	fn := app.hideWinFn
	app.mu.Unlock()
	if fn != nil {
		fn()
	}
}

func refreshDesktopWindow() {
	app.mu.Lock()
	fn := app.refreshWinFn
	app.mu.Unlock()
	if fn != nil {
		fn()
	}
}

func resizeDesktopWindow(height int) {
	if height < 320 {
		height = 320
	}
	if height > 860 {
		height = 860
	}
	app.mu.Lock()
	fn := app.resizeWinFn
	app.mu.Unlock()
	if fn != nil {
		fn(height)
	}
}

func quitDesktopApp() {
	app.quitting.Store(true)
	app.mu.Lock()
	fn := app.quitAppFn
	app.mu.Unlock()
	if fn != nil {
		fn()
	}
}

func runDesktopWails(workspaceDir string) error {
	profileBase := filepath.Join(os.TempDir(), "artboard-studio-webview2")
	if localApp := os.Getenv("LOCALAPPDATA"); localApp != "" {
		profileBase = filepath.Join(localApp, "ArtboardStudio", "webview2")
	}
	_ = os.MkdirAll(profileBase, 0o755)
	waitWebView2Folder(profileBase, 10*time.Second, 200*time.Millisecond)

	disabled, enabled, other := browserArgs(os.Getenv("WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS"))
	wailsApp := application.New(application.Options{
		Name:        "Artboard Studio",
		Description: "Artboard Studio 本地服务管理与剪贴板联动中心",
		Icon:        buildTrayIconPNG(),
		Assets: application.AssetOptions{
			Handler:        newUIHandler(),
			DisableLogging: true,
		},
		Windows: application.WindowsOptions{
			DisableQuitOnLastWindowClosed: true,
			WebviewUserDataPath:           profileBase,
			DisabledFeatures:              disabled,
			EnabledFeatures:               enabled,
			AdditionalBrowserArgs:         other,
		},
		ErrorHandler: func(err error) {
			if err != nil {
				app.addError("wails", "WAILS_ERROR", err.Error())
			}
		},
	})

	if webView2Missing(wailsApp.Env.Info().PlatformInfo) {
		app.addError("ui", "WEBVIEW2_MISSING", "Microsoft Edge WebView2 Runtime not installed")
		body := "Artboard Studio 桌面窗口需要 Microsoft Edge WebView2 运行时，但当前电脑未检测到。\r\n\r\n" +
			"现在将直接用浏览器为您打开 Artboard Studio 网页工作台。\r\n" +
			"是否同时打开 WebView2 下载页？"
		if nativeMessageBox("Artboard Studio 需要 WebView2", body, mbYesNo|mbIconError|mbSetForeground|mbTopmost) == idYes {
			openURLOrPath(webView2DownloadPage)
		}
		_ = openStudioFromUI()
		return errors.New("WebView2 runtime missing")
	}

	win := wailsApp.Window.NewWithOptions(application.WebviewWindowOptions{
		Name:                "main",
		Title:               "Artboard Studio",
		URL:                 "/",
		Width:               360,
		Height:              560,
		MinWidth:            360,
		MinHeight:           320,
		MaxWidth:            360,
		MaxHeight:           860,
		DisableResize:       true,
		Frameless:           true,
		Hidden:              true,
		BackgroundType:      application.BackgroundTypeSolid,
		BackgroundColour:    application.NewRGB(0xf4, 0xf4, 0xf6),
		MinimiseButtonState: application.ButtonHidden,
		MaximiseButtonState: application.ButtonHidden,
		CloseButtonState:    application.ButtonHidden,
		Windows: application.WindowsWindow{
			Theme:                  application.SystemDefault,
			NonClientRegionSupport: true,
		},
	})

	win.RegisterHook(events.Common.WindowClosing, func(e *application.WindowEvent) {
		if !app.quitting.Load() {
			e.Cancel()
			win.Hide()
		}
	})

	tray := wailsApp.SystemTray.New()
	tray.SetTooltip("Artboard Studio v" + ProductVersion + " — 单击打开控制面板 · 右键菜单")
	tray.SetIcon(buildTrayIconPNG())
	menu := application.NewMenu()
	menu.Add("打开本地控制面板").OnClick(func(_ *application.Context) {
		showDesktopWindow()
	})
	menu.Add("打开 Artboard Studio（浏览器）").OnClick(func(_ *application.Context) {
		go openStudioFromTray()
	})
	menu.Add("打开工作区目录").OnClick(func(_ *application.Context) {
		if app.workspaceRoot != "" {
			openURLOrPath(app.workspaceRoot)
		}
	})
	menu.AddSeparator()
	menu.Add("启动 Studio 服务").OnClick(func(_ *application.Context) {
		go func() {
			if app.studio == nil {
				return
			}
			snap := app.studio.EnsureStudio(context.Background())
			refreshDesktopWindow()
			if snap.Port <= 0 {
				showMessageBox("Artboard Studio", "Studio 启动失败："+snap.Error)
			}
		}()
	})
	menu.Add("停止 Studio 服务").OnClick(func(_ *application.Context) {
		go func() {
			if app.studio == nil {
				return
			}
			_ = app.studio.StopOwned(context.Background())
			refreshDesktopWindow()
		}()
	})
	menu.Add("重启 Studio 服务").OnClick(func(_ *application.Context) {
		go func() {
			if app.studio == nil {
				return
			}
			_ = app.studio.StopOwned(context.Background())
			snap := app.studio.EnsureStudio(context.Background())
			refreshDesktopWindow()
			if snap.Port <= 0 {
				showMessageBox("Artboard Studio", "Studio 启动失败："+snap.Error)
			}
		}()
	})
	menu.AddSeparator()
	menu.Add("重新复制最近成品 (Ctrl+V)").OnClick(func(_ *application.Context) {
		go func() {
			if _, err := copyCurrentFileSync(); err != nil {
				showMessageBox("Artboard 剪贴板", err.Error())
			}
		}()
	})
	menu.AddSeparator()
	menu.Add("退出 Artboard Studio").OnClick(func(_ *application.Context) {
		go quitDesktopApp()
	})
	tray.SetMenu(menu)
	tray.OnClick(func() {
		showDesktopWindow()
	})
	tray.OnDoubleClick(func() {})

	win.RegisterHook(events.Common.WindowShow, func(_ *application.WindowEvent) {
		applyWindowIcon(uintptr(win.NativeWindow()))
	})

	app.mu.Lock()
	app.showWinFn = func() bool {
		win.Show()
		applyWindowIcon(uintptr(win.NativeWindow()))
		win.UnMinimise()
		win.Focus()
		win.ExecJS("window.__artboardRefresh && window.__artboardRefresh()")
		return true
	}
	app.hideWinFn = func() {
		win.Hide()
	}
	app.refreshWinFn = func() {
		win.ExecJS("window.__artboardRefresh && window.__artboardRefresh()")
	}
	app.resizeWinFn = func(height int) {
		win.SetSize(360, height)
	}
	app.quitAppFn = func() {
		app.quitting.Store(true)
		app.Shutdown()
		wailsApp.Quit()
	}
	app.mu.Unlock()

	return wailsApp.Run()
}
