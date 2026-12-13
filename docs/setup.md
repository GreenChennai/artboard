# Artboard 2.2.1 本机设置

将技能目录放入 Agent 的技能加载路径后，在技能根目录使用同一个 Python 3.10+ 环境完成初始化。

## 环境检测

```bash
python -m pip install -r requirements.txt
python scripts/configure.py detect
python scripts/preflight.py
```

检测项涵盖工作目录、Kiln、浏览器与 FFmpeg。位图导出与核验需要 Pillow、NumPy、Playwright 和本机 Edge/Chrome；PDF/AI 核验需 `pypdfium2`；MP4 导出需 FFmpeg 与 FFprobe；地图联网功能需 `requests`。

## 快速设置

双击 `tools/config-editor/artboard-config-editor.exe` 或运行 `python scripts/config_gui.py`。自动识别到的路径无需手填，高级设置包含代理、视觉模式、图库、MCP 与 Bridge。点击「粘贴配置」可批量导入 JSON 或多行 `key=value`，预览确认后保存；已有密钥默认脱敏不回显，点击「清除」再保存即可移除。

命令行支持同样的批量导入（默认预览，加 `--apply` 写入）：

```bash
printf 'bridge_port=0\nproxy_enabled=false\n' | python scripts/configure.py import
printf 'bridge_port=0\nproxy_enabled=false\n' | python scripts/configure.py import --apply
```

用 `--clear <键名>` 清除指定字段，用 `--config <路径>` 指向独立配置文件。配置文件 `config.json` 位于技能根目录（字段参考 `config.example.json`），优先级为环境变量 > `config.json` > 自动探测 > 默认值。

## 引擎与可选组件

环境变量 `ARTBOARD_KILN_CLI`、`ARTBOARD_CHROMIUM`、`ARTBOARD_FFMPEG`、`ARTBOARD_STUDIO` 优先于本地配置生效。按需运行以下命令安装或拉取对应组件：

- `python scripts/setup_kiln.py`：从 [Kiln 仓库发行页](https://github.com/GreenChennai/Kiln/releases) 下载并校验 Kiln v0.16.0 引擎
- `python scripts/setup_ffmpeg.py`：安装 FFmpeg
- `python scripts/fetch_font.py`：按需下载商用字体
- `python scripts/fetch_model.py vqa`：拉取本地视觉质检模型

如需对含文字的 EPS 做渲染核验，将 `ARTBOARD_GS` 指向本机 Ghostscript 控制台程序路径。

## 本机 MCP 与工程便携导出

如需在宿主中接入本地 MCP，启动 `python -I -B mcp/artboard-mcp/src/artboard_mcp/server.py` 并设置 `ARTBOARD_MCP_ROOT` 为独立工作目录；联网素材与 Bridge 分别由 `ARTBOARD_MCP_NETWORK=1`、`ARTBOARD_MCP_BRIDGE=1` 开启，详见 [MCP 手册](../references/mcp-assets.md)。

工程内的 `导出.py` 可直接在技能环境下双击重导；脱离技能目录运行时可通过 `ARTBOARD_HOME` 指定技能路径。更新既有工程的导出脚本可运行 `python scripts/export.py --update-exporter <工程目录>`（自动备份原文件）。导出细节与排障见 [导出手册](../references/export.md)。
