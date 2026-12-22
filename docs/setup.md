# Artboard 2.3.1 安装与本机设置指南

将 `artboard/` 放入 AI Agent 的技能目录后，在同一 Python 3.10+ 环境中完成首次完整初始化。

## 一、交给 AI Agent 一键完整安装（推荐）

首次安装时，直接把下面这段指令发给你的 AI Agent，它会自动配齐 **Python 运行库 + Kiln v0.17.0 渲染引擎 + 全部 47 款开源字体 + 桌面 Artboard Studio 快捷方式**：

> 请帮我完整安装并初始化 `artboard` 技能（路径：`<你的 artboard 路径>`）：
> 1. 在技能根目录执行 `python -m pip install -r requirements.txt` 安装全部 Python 运行库；
> 2. 执行 `python scripts/setup_kiln.py` 下载并校验 Kiln v0.17.0 渲染引擎；
> 3. 执行 `python scripts/fetch_font.py --all` 下载全部 47 款开源中英文字体；
> 4. 执行 `python scripts/configure.py detect` 自动写入本机工具路径；
> 5. 执行 `python scripts/preflight.py` 做完整环境预检，并确认桌面已自动生成 **Artboard Studio** 快捷方式（如缺 `ffmpeg` 或浏览器请提示补装）。

## 二、手动完整安装命令

```bash
cd <artboard 技能根目录>
python -m pip install -r requirements.txt
python scripts/setup_kiln.py          # 下载并校验 Kiln v0.17.0（GreenChennai/Kiln Releases）
python scripts/fetch_font.py --all    # 一键下齐全部 47 款开源中英文字体
python scripts/configure.py detect    # 探测工作目录、Kiln、浏览器与 FFmpeg
python scripts/preflight.py           # 环境自检 + 自动在桌面放置「Artboard Studio」快捷方式
```

- `preflight.py` 会在用户桌面自动生成 **Artboard Studio** 快捷方式（Windows 为 `Desktop\Artboard Studio.lnk`，优先指向原生托盘 `artboard-studio-tray.exe`；macOS 为 `.command`；Linux 为 `.desktop`），方便随时双击拉起工作台。自动化或无桌面环境可传 `--no-shortcut` 或设环境变量 `ARTBOARD_SKIP_SHORTCUT=1` 跳过。
- 位图导出与核验需要 Pillow、NumPy、Playwright 与本机 Edge/Chrome；PDF/AI 核验需 `pypdfium2`；MP4 导出需 FFmpeg/FFprobe（可运行 `python scripts/setup_ffmpeg.py`）；地图联网功能需 `requests`。

## 三、在 Artboard Studio 中设置

统一在 **Artboard Studio →「设置」页** 管理全部环境路径、工具重定向、密钥与自定义字体。页面分为「环境与路径 / AI 矢量引擎 / 字体管理 / 密钥与集成 / 诊断与粘贴」五个分区：

- **环境与路径**：工作目录、Kiln、FFmpeg、浏览器、Arachne 3D CLI 均支持手动输入、文件/目录浏览、一键自动检测与实时路径校验；保存前即可看到 Kiln 完整 SemVer 与基线 `0.16.0`（当前推荐 `0.17.0`）判定、FFmpeg 版本及同目录 `ffprobe` 状态。
- **AI 矢量引擎（OmniSVG · 可选）**：默认关闭、零额外下载。开启并配置就绪后，矢量图形 / 插画 / 图标优先调用 OmniSVG（本地 GPU 或远端 HTTP 端点）；未开启、未安装、推理失败或超时自动无缝回退至 Artboard 原生 Agent + 知识库 + `scripts/vector_ornaments.py` 确定性 SVG 工具。
- **字体管理**：浏览内置开放许可字体，也可拖拽上传或按本机绝对路径导入用户自购/商业字体（`.ttf / .otf / .woff2 / .ttc`）。导入前会校验字体结构、计算 SHA-256 去重并提取真实字族名、字重与中文/拉丁字符覆盖；私有字体保存在 `fonts/user-custom/` 且被 `.gitignore` 排除，默认不外传。
- **密钥与集成**：代理、视觉检查、MCP / Bridge、图库密钥统一管理；已有密钥只显示「已配置」不回显明文，点击「清除」并保存即可移除。
- **诊断与粘贴**：查看服务握手、能力与最近错误诊断；「重新检测」刷新本机推荐路径与版本，「粘贴配置」支持 JSON 或多行 `key=value` 预览后保存。

命令行支持批量导入配置（默认预览，加 `--apply` 写入）：

```bash
printf 'bridge_port=0\nproxy_enabled=false\n' | python scripts/configure.py import
printf 'bridge_port=0\nproxy_enabled=false\n' | python scripts/configure.py import --apply
```

用 `--clear <键名>` 清除指定字段，用 `--config <路径>` 指向独立配置文件。优先级：**环境变量 > `config.json` > 自动探测 > 默认值**。

## 四、可选组件与环境变量

环境变量 `ARTBOARD_KILN_CLI`、`ARTBOARD_CHROMIUM`、`ARTBOARD_FFMPEG`、`ARTBOARD_STUDIO` 优先于本地配置生效：

- `python scripts/setup_ffmpeg.py`：安装 FFmpeg（MP4 视频与高质量两 pass GIF 必需）
- `python scripts/fetch_model.py vqa`：拉取本地视觉质检模型（可选，默认由 Agent 视觉能力承担）
- `ARTBOARD_GS`：指向本机 Ghostscript 控制台程序路径，用于含文字的 EPS 渲染核验

### 可选：OmniSVG 高配 AI 矢量引擎（默认关闭）

[OmniSVG](https://github.com/OmniSVG/OmniSVG)（Apache-2.0）为端到端文本/图片生成 SVG 模型（`OmniSVG1.1-4B` / `8B`），默认关闭且不随仓分发。可在 Artboard Studio →「设置」→「AI 矢量引擎」启用本地 GPU（`local`）或远端推理端点（`endpoint`），对应扩展配置键：`omnisvg_enabled` / `omnisvg_mode` / `omnisvg_repo_dir` / `omnisvg_weight_path` / `omnisvg_python` / `omnisvg_model_size` / `omnisvg_endpoint`。CLI 探测与调用：

```bash
python scripts/omnisvg_bridge.py probe --brief
python scripts/omnisvg_bridge.py route --task illustration --brief
python scripts/omnisvg_bridge.py generate --task text-to-svg --prompt "lantern festival icon" --out assets/icon.svg
```

## 五、本机 MCP 与工程便携导出

- 如需在宿主中接入本地 MCP，启动 `python -I -B mcp/artboard-mcp/src/artboard_mcp/server.py` 并设置 `ARTBOARD_MCP_ROOT` 为独立工作目录；联网素材与 Bridge 分别由 `ARTBOARD_MCP_NETWORK=1`、`ARTBOARD_MCP_BRIDGE=1` 开启，详见 [MCP 手册](../references/mcp-assets.md)。
- 工程内的 `导出.py` 可直接在技能环境下双击重导；脱离技能目录运行时通过 `ARTBOARD_HOME` 指定技能路径。导出排障详见 [导出手册](../references/export.md)。
