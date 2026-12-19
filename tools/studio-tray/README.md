# Artboard Studio Native Windows Tray (`artboard-studio-tray.exe`)

纯 Go + Win32 原生 API 编写的轻量级 Windows 托盘与迷你速览助手（零 Python 桌面依赖，单文件 ~3 MB）。

## 核心能力
- **系统托盘常驻**：双击图标一键打开 Artboard Studio 主工作台，右键可唤起迷你速览窗、一键复制最新成品、检测全链路连通状态（Studio / MCP / 浏览器扩展 `asset-bridge`）、重启后端服务。
- **迷你速览与快捷导出窗**：置顶小窗接收 Studio 的「拖出/快捷导出」请求，直接调用 Win32 `CF_HDROP` 写入系统剪贴板，切到微信 / 企业微信 / QQ / 文件夹 `Ctrl+V` 即发原图。
- **自动闭环管理**：启动时自动探测并托管 `tools/studio/studio_server.py`（隐藏控制台窗口），退出托盘时自动清理。

## 编译方式
```powershell
cd tools/studio-tray
go build -ldflags="-H=windowsgui -s -w" -o artboard-studio-tray.exe .
```
