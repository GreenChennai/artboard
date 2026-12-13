# Artboard 2.2.0 导出手册

## 正式入口

在技能根目录先确认 `python scripts/configure.py detect` 与 `python scripts/preflight.py` 正常；环境配置见 `docs/setup.md`，排障见 `docs/upstream-issues.md`。

```bash
python scripts/export.py --source docs/samples/slop-good/clean-poster.html --output poster.jpg --width 1080 --height 1440 --scale 1 --jpeg-quality 92
python scripts/export.py --source docs/samples/v22/loop --output loop.gif --duration 3 --fps 10 --sampling loop
python scripts/export.py --source docs/samples/v22/scene --output scene.mp4 --duration 6 --fps 15 --sampling hold --render screenshot
```

- `--source` 接受工程目录、`src` 目录或 HTML 文件；命令行参数优先于 `project.json`。`--format` 默认按输出扩展名推断，冲突时报错；输出目录使用实体目录。
- 导出流程先在目标同卷暂存结果，核验退出码、编码格式、尺寸及正文/关键帧后再替换目标文件。
- 退出码 `0`、`ok:true`、`pass:true` 且 `blocking:[]` 表示通过自动核验；未通过核验的结果会另存为 `.unverified-<随机标识>` 预览并保留旧成品。
- 未配置 Kiln 或遇到兼容限制时，PNG/JPG 可自动回退至浏览器渲染（可用 `--no-auto-fallback` 关闭；`--webgpu` 强制不降级）。临时切换引擎可通过 `ARTBOARD_KILN_CLI` 指定。

## Kiln 0.16 参数

通过 `ARTBOARD_KILN_CLI` 或独立仓库 `Kiln` 构建产物使用 Kiln 0.16 时可用以下参数（PDF/AI 在 Kiln 0.16 默认已启用 `dom-v2`，传 `--vector dom` 可显式切回旧路线，详见 `vector-export.md`）。确定性视频示例：

```bash
python scripts/export.py --source scene.html --output preview.mp4 --width 2560 --height 1440 --fps 30 --duration 240 --sampling loop --render screenshot --profile draft --cpu-budget 70
```

`draft` 保留 CSS 视口，等比缩至长边 1280、短边 720 以内，最多 15fps，JPEG 质量上限 80。`final` 使用请求的分辨率和帧率。可指定 `--workers 1..4`、`--priority normal|below-normal`、`--encoder auto|x264|nvenc|amf|qsv`、`--img png|jpeg` 和 `--jpeg-q 95`。Windows 的系统配额不可用时会报告警告。确定性截图自动优先选本机的 chrome-headless-shell；显式指定的浏览器仍优先。默认 x264 正片为 faster、CRF 18，CLI 显式 `--bitrate` 可覆盖质量模式。

单时间轴、独立绝对定位场景可使用镜头缓存。自定义 render、连续画布、外部动画或非零 B 帧不会使用镜头缓存。`--no-cache` 禁止跨次复用，`--no-dedup` 同时禁用静帧复用和缓存。动态资源或自定义脚本无法由时钟完整描述时应禁用复用。默认缓存位置为 `%LOCALAPPDATA%/artboard/kiln-cache`，可用 `KILN_CACHE_DIR` 隔离。WebCodecs 和实时录制不使用这套镜头缓存。

缓存命中前要校验 SHA-256，并用 FFprobe 核对编码、画幅、帧率、时长和帧数。缺少 FFprobe、资源依赖不全或片段损坏时会重编。单层纯色背景的文字横移可能只截取文字所在的横带，再补全原画幅。带旋转、阴影或复杂背景的画面使用整屏截图。Kiln CLI 的 `capture_rect` 可查看实际截图区域，`timing_ms` 显示各阶段耗时（多个标签的耗时会重叠）。

直接运行 Kiln CLI 时，可在标准输入单独一行发送 `q` 取消。取消会返回 130；成功前目标 MP4 保留原内容。

## 画布与倍率

画布由 HTML 实体容器定义，保持固定画布、相对资源路径与本地字体，视口与导出画布一致。未显式声明画板时按几何自动推断（返回 `degraded_artboard:true`）。自由长图可省略高度，固定规格明确宽高；位图倍率支持 1、2、4、8。常用预设：

| 用途 | 预设 | CSS 像素 | 示例成品 |
|---|---|---|---|
| 社媒竖版 | xhs | 1080×1440 | 2160×2880 |
| 长图 | long | 2400×auto | 1 倍按内容 |
| 横幅 | banner | 1920×600 | 3840×1200 |
| 主视觉 | kv | 1920×1080 | 3840×2160 |
| 方图 | square | 1080×1080 | 2160×2160 |
| 竖屏 | vertical | 1080×1920 | 2160×3840 |
| 名片 | card | 1063×638 | 1 倍 1063×638 |
| A4 | a4p | 1240×1754 | 2480×3508 |
| 三折页 | trifold | 1754×1240 | 3508×2480 |
| 易拉宝 | rollup | 2362×5906 | 4724×11812 |

像素 = 毫米 ÷ 25.4 × DPI。按承印方要求核对出血和色彩，例 `python scripts/calc_size.py mm 210 297 --dpi 300`。`--cmyk` 只由本次通过的 PNG/JPG 衍生 PDF 和 TIFF，不等于完成印厂 ICC 打样。见 `references/print-cmyk.md`、`references/print-production.md`。

## 格式与核验范围

| 格式 | 核验内容 | 注意 |
|---|---|---|
| PNG、JPG | 解码、尺寸、浏览器逐文字区对照 | JPEG 不支持透明，透明区域默认白底 |
| GIF、MP4 | 解码、帧数、时长、首中尾关键帧对照 | 配合 `check_motion.py`、`contact_sheet.py` 复查节奏；MP4 需 FFmpeg 与 FFprobe |
| PDF、AI | 页结构、尺寸、文本或栅格对照；AI 同步核验标志 | AI 采用 PDF 兼容流，交付前建议在 Illustrator 复核 |
| SVG、PPTX | XML / 演示文稿结构、画布与文字节点 | 跨机复用建议随附字体或在目标软件复核版式 |
| EPS | EPSF 结构、BoundingBox、EOF | 文本渲染核验需配置 `ARTBOARD_GS` 指向 Ghostscript |

纯图无字静态稿按缩略图对照画面一致度。矢量交付细则见 `references/vector-export.md`；批量入口 `ai_export.py` 默认导出 SVG 与 PDF，显式指定格式时只导出所选项，`--reference` 可用 `ai_fidelity.py` 与同尺寸 PNG 做发布前保真比对（多源模式仅支持多画板 AI）。含位图或外部背景图时优先选 AI/PDF，避免 EPS 占位退化。

## 动画与时间

| 参数 | 含义 |
|---|---|
| `--duration` | 片长秒数（`--max-wait` 为兼容别名，不可与 `--duration` 冲突；默认 15 秒） |
| `--max-wait-budget` | 页面准备等待预算，映射为引擎 `--max-wait` |
| `--timeout` | 引擎进程超时，默认 900 秒 |
| `--sampling loop` | 从 0 采样至终点前，适合无缝循环 |
| `--sampling hold` | 多帧末帧定格终点，适合一次性镜头 |

帧率 `--fps` 支持 1–60 整数（默认 25）；帧数按 `round(duration * fps)` 计算（至少 1 帧，单帧取 `t=0`）。静态稿需先固定目标相位。

动效优先确定性驱动（依次支持 `__ab.seek`、`render(t)` 及 CSS/WAAPI）；显式 `--wall` 仅用于实时预览。`--render screenshot` 完整保留 DOM 文字，`--render auto` 在纯画布上可尝试 WebCodecs，编码不受支持或出现可见 DOM 字幕时回退到截图。`--render webcodecs` 强制页内编码，失败时直接报错。直接运行 Kiln CLI 时可加 `--no-gpu` 强制软件编码；实际编码器以输出报告中的 `encoder` 字段为准。长时间静止画面可用 `--allow-still` 跳过冻结告警。MP4 播放兼容性可按需配 `--gop 25 --bf 0`、`--pix-fmt` 与偶数宽高（`yuv420p`）。音效合轨与审片见 `references/video-motion.md`、`references/review-loop.md`。

## 故障处理与重导

- `KILN_UNAVAILABLE` / `KILN_*_UNSUPPORTED`：核对引擎路径与 `export --help` 支持的参数；`KILN_DEGRADED` 或 `KILN_WEBGPU_UNVERIFIED` 需先排障再导出。
- `KILN_CLI_TIMEOUT` / `TREE_CLEANUP_FAILED` / `LATE_CHILD_CLEANED`：检查页面死循环或超时上限；异常中断时原有成品自动保留。
- `TEXT_MISSING` / `TEXT_CLIPPED` / `P0_LOW_CONTRAST`：核对字体加载、行高与遮挡；`ASSET_MISSING` / `MISSING_IMAGE`：改用工程内相对路径并跑 `check_overflow.py`；`TIMING_MISMATCH`：核对帧率、片长与采样方式。
- `scaffold.py` 与 `compose.py` 会写入便携 `导出.py`，更新既有工程导出器可用 `python scripts/export.py --update-exporter <工程>`（自动备份 `.py.bak`）。批量单图脚本见 `make_bats.py`，跨机打包见 `pack.py`。
