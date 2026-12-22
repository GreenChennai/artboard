# Artboard 2.2.1 本机设置

将技能目录放入 Agent 的技能加载路径后，在技能根目录使用同一个 Python 3.10+ 环境完成初始化。

## 环境检测

```bash
python -m pip install -r requirements.txt
python scripts/configure.py detect
python scripts/preflight.py
```

检测项涵盖工作目录、Kiln、浏览器与 FFmpeg。位图导出与核验需要 Pillow、NumPy、Playwright 和本机 Edge/Chrome；PDF/AI 核验需 `pypdfium2`；MP4 导出需 FFmpeg 与 FFprobe；地图联网功能需 `requests`。

## 在 Artboard Studio 中设置

统一在 **Artboard Studio →「设置」页** 管理全部环境路径、工具重定向、密钥与自定义字体。页面分为「环境与路径 / AI 矢量引擎 / 字体管理 / 密钥与集成 / 诊断与粘贴」五个分区：

- **环境与路径**：工作目录、Kiln、FFmpeg、浏览器、Arachne 3D CLI 均支持手动输入、文件/目录浏览、一键自动检测与实时路径校验；保存前即可看到 Kiln 完整 SemVer 与基线 `0.16.0` 判定、FFmpeg 版本及同目录 `ffprobe` 状态。
- **AI 矢量引擎（OmniSVG · 可选）**：默认关闭、零额外下载。开启并配置就绪后，矢量图形 / 插画 / 图标优先调用 OmniSVG（本地 GPU 或远端 HTTP 端点）；未开启、未安装、推理失败或超时自动无缝回退至 Artboard 原生 Agent + 知识库 + `scripts/vector_ornaments.py` 确定性 SVG 工具。详见下文「可选：OmniSVG 高配 AI 矢量引擎」。
- **字体管理**：浏览内置开放许可字体，也可拖拽上传或按本机绝对路径导入用户自购/商业字体（`.ttf / .otf / .woff2 / .ttc`）。导入前会校验字体结构、计算 SHA-256 去重并提取真实字族名、字重与中文/拉丁字符覆盖；实时试字、启用开关、`@font-face` 片段复制与删除都在同一面板完成。私有字体保存在 `fonts/user-custom/`（或被 `.gitignore` 排除）且默认不外传。
- **密钥与集成**：代理、视觉检查、MCP / Bridge、图库密钥统一管理；已有密钥只显示「已配置」不回显明文，点击「清除」并保存即可移除。
- **诊断与粘贴**：保留服务握手、能力与最近错误诊断；「重新检测」刷新本机推荐路径与版本，「粘贴配置」支持 JSON 或多行 `key=value` 预览后保存。

顶栏主操作按钮「保存设置」会在写入后立即刷新运行时探测并返回最新诊断；隔离测试可用 `ARTBOARD_CONFIG_PATH` 指向独立配置文件，避免触碰正式 `config.json`。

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

## 可选：OmniSVG 高配 AI 矢量引擎（默认关闭）

[OmniSVG](https://github.com/OmniSVG/OmniSVG)（Apache-2.0）是端到端文本 / 图片生成复杂 SVG 的矢量模型，提供 `OmniSVG1.1-4B`（建议 ≥17GB VRAM，舒适 24GB）与 `OmniSVG1.1-8B`（建议 ≥26GB VRAM，舒适 32GB）。Artboard 把它作为**可选高配矢量引擎**：默认关闭，不随仓库分发、不自动下载权重，无独显设备完全不受影响。

**开启方式**：Artboard Studio →「设置」→「AI 矢量引擎」卡片，勾选「开启 OmniSVG 优先矢量生成」，选择运行模式并点击「保存设置」：

- **本地 GPU 推理（`local`）**：填写 OmniSVG 仓库目录（须包含 `inference.py`）、模型权重目录（非空且含 `config.json` / `*.safetensors` 等模型文件）与独立 Python / Conda 解释器（如 `python.exe`），选择 `OmniSVG1.1-4B` 或 `OmniSVG1.1-8B`。每项路径都可「浏览 / 校验」实时验真。
- **远端推理端点（`endpoint`）**：填写 `http://` 或 `https://` 的 JSON / Gradio 推理端点，Artboard 会 `POST` 任务与提示词（或图片 base64）并从响应中提取 `<svg>` 内容。

点击卡片右上角「检测状态」会调用 `POST /api/omnisvg/probe` 做只读探测（路径 / 脚本 / 解释器 / GPU 提示 / 远端可达性），状态徽章显示「默认关闭 / 就绪可用 / 需配置路径 / 自动回退原生引擎」。全部 7 个扩展字段（既有 18 项保持兼容）：

| 字段 | 环境变量 | 默认 | 说明 |
|---|---|---|---|
| `omnisvg_enabled` | `ARTBOARD_OMNISVG_ENABLED` | `false` | 启用 OmniSVG 优先矢量生成 |
| `omnisvg_mode` | `ARTBOARD_OMNISVG_MODE` | `local` | `local`（本地 GPU 推理）或 `endpoint`（远端端点） |
| `omnisvg_repo_dir` | `ARTBOARD_OMNISVG_REPO` | `""` | 本地 OmniSVG 仓库目录（含 `inference.py`） |
| `omnisvg_weight_path` | `ARTBOARD_OMNISVG_WEIGHTS` | `""` | 模型权重目录（如 `OmniSVG1.1_4B` / `OmniSVG1.1_8B`） |
| `omnisvg_python` | `ARTBOARD_OMNISVG_PYTHON` | `""` | 独立 Python / Conda 解释器路径 |
| `omnisvg_model_size` | `ARTBOARD_OMNISVG_SIZE` | `4B` | `4B` 或 `8B` |
| `omnisvg_endpoint` | `ARTBOARD_OMNISVG_ENDPOINT` | `""` | 远端推理 / Gradio JSON API 地址 |

**Agent / CLI 调度**：矢量绘制前先探测路由，再决定是否生成；未启用、未就绪或运行失败时按同一 JSON 契约回退原生管线：

```bash
python scripts/omnisvg_bridge.py probe --brief
python scripts/omnisvg_bridge.py route --task illustration --brief
python scripts/omnisvg_bridge.py generate --task text-to-svg --prompt "lantern festival icon" --out assets/icon.svg --num-candidates 2
python scripts/omnisvg_bridge.py generate --task image-to-svg --image refs/sketch.png --out assets/vector.svg --strict-omnisvg
```

`route` 返回 `engine: "omnisvg"` 或 `engine: "artboard_native"`（附回退原因）；`generate` 非严格模式在不可用时返回 `{ok: true, used_engine: "fallback_required", fallback: "artboard_native"}`（退出码 0，调用方无缝改走原生 Agent + 知识库 + `scripts/vector_ornaments.py`），`--strict-omnisvg` 则返回错误码 2。所有产出 SVG 都会做 XML 验真、剥离 `<script>` 与 `on*=` 事件属性、补齐 `xmlns` / `viewBox` 后原子写入 `--out`。

## 本机 MCP 与工程便携导出

如需在宿主中接入本地 MCP，启动 `python -I -B mcp/artboard-mcp/src/artboard_mcp/server.py` 并设置 `ARTBOARD_MCP_ROOT` 为独立工作目录；联网素材与 Bridge 分别由 `ARTBOARD_MCP_NETWORK=1`、`ARTBOARD_MCP_BRIDGE=1` 开启，详见 [MCP 手册](../references/mcp-assets.md)。

工程内的 `导出.py` 可直接在技能环境下双击重导；脱离技能目录运行时可通过 `ARTBOARD_HOME` 指定技能路径。更新既有工程的导出脚本可运行 `python scripts/export.py --update-exporter <工程目录>`（自动备份原文件）。导出细节与排障见 [导出手册](../references/export.md)。
