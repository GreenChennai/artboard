# Artboard Studio Desktop Companion (`artboard-studio-tray.exe`)

基于 **Go + Wails v3 + WebView2**（沿用 `AXD-Tool-Hub` 同款 Magpie 风格嵌入式前端）编写的 Artboard Studio Windows 托盘与悬浮交付窗口（单文件约 13 MB，保留全部 `:8891` 本地控制协议与 Windows 原生 `CF_HDROP` 剪贴板 / OLE `DoDragDrop` 拖拽能力）。

## 核心能力
- **即点即显**：双击桌面快捷方式或托盘图标立即显示 Magpie 风格悬浮窗（支持浅色/深色/跟随系统主题），关闭窗口时最小化到系统托盘常驻。
- **速览与交付**：展示当前选中成品缩略图与交付路径，支持「一键复制成品（`CF_HDROP`）」切到微信 / 企微 / QQ / 文件夹 `Ctrl+V` 直接发原图，或直接按住缩略图拖拽触发 Windows 原生 OLE 文件拖出。
- **服务诊断与自动托管**：启动时自动探测/拉起并校验 `tools/studio/studio_server.py`（v2.3.2 握手协议，自动回退 `python` / `py -3` / `python3`），实时查看 Studio 状态与重启/打开本地 Web 工作台。

## 编译方式
```powershell
cd tools/studio-tray
go build -trimpath -ldflags="-H=windowsgui -s -w" -o artboard-studio-tray.exe .
```
