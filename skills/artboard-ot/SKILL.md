---
name: artboard-ot
description: Pure tool-only mode (Only Tool) for artboard — deterministic CLI scripts for HTML/PNG/JPG/PDF/SVG/MP4/GIF export, gradients, Three.js 3D, glyphs, textures, shaders, cutout, QR, fonts. ZERO design methodology.
version: 2.2.9
---

# artboard-ot — Only Tool Mode

本技能仅提供可执行脚本、离线库与 CLI 契约，版面构图、色彩、字体与创意决策完全交由调用方。脚本均为确定性命令行工具，输入输出路径可为绝对路径或相对当前工作目录。

## 路径解析与调用约定

```bash
# 解析顺序：环境变量 ARTBOARD_SCRIPTS → <skill_dir>/scripts（独立安装/符号链接）→ <skill_dir>/../../scripts（仓库内）
SKILL_DIR="/path/to/skills/artboard-ot"   # SKILL.md 所在目录
if [ -n "${ARTBOARD_SCRIPTS:-}" ]; then SCRIPTS="$ARTBOARD_SCRIPTS"
elif [ -d "$SKILL_DIR/scripts" ]; then SCRIPTS="$SKILL_DIR/scripts"
else SCRIPTS="$SKILL_DIR/../../scripts"; fi
python "$SCRIPTS/preflight.py"
python "$SCRIPTS/<tool>.py" --help   # 所有脚本完整参数以 --help 为准
```

**CLI 约定**：多数脚本 stdout 输出单行 JSON（`ok`、路径、尺寸/字节数）；失败返回非零退出码与 JSON 错误对象。核心脚本支持 `--schema` / `--example` / `--brief` 自解释契约。产物写入 `--out` / `--output`；标准输入 JSON 通过 `--rois`、`--stops`、`--script` 传入。批量调用先跑 `preflight.py` 检查 Kiln、浏览器、FFmpeg 与字体/vendor。

## 环境与工程脚手架

| 脚本 | 关键子命令 / 参数 | 用途与契约 |
|---|---|---|
| `preflight.py` | 无参数 | 检查 config、Kiln/兜底浏览器、FFmpeg、字体/资产；退出码 0 可开工，1 存在 FATAL |
| `configure.py` | `detect` / `import`、`--apply`、`--clear` | 探测并生成/更新 `config.json` |
| `calc_size.py` | `mm` / `px` / `inch` / `dpi`、`--dpi`、`--scale` | 物理/像素尺寸与导出倍率换算，输出 JSON |
| `scaffold.py` | `<slug>`、`--size`、`--fonts`、`--brief`、`--force`、`--embed-fonts` | 生成标准工程目录（`src/`、`assets/` 等） |
| `fetch_font.py` | `--help` 查看参数 | 下载并登记字体到 `fonts/` |
| `add_font.py` | `<folder>`、`--name`、`--category`、`--tags`、`--weights` | 将 `fonts/` 下字体目录登记进清单 |
| `offline_pack.py` | `--help` 查看参数 | 打包离线依赖/字体/vendor 资产 |
| `pack.py` | `--help` 查看参数 | 项目便携打包（资源自包含） |
| `patch.py` | `status` / `apply` / `undo`、`--project`、`--html-path`、`--if-revision`、`--replace-id`、`--set-token`、`--notify-review` | 修订乐观锁 + 锚点原位替换 + checkpoint 回滚（冲突退出码 4） |
| `arachne_bridge.py` | `probe` / `run` / `material` / `compare`、`--schema` / `--example` / `--brief` | 进程外调用本机 Arachne 3D CLI；缺失返回码 2 并降级 `three_studio.py` |

## 导出与机械核验

| 脚本 | 关键子命令 / 参数 | 用途与契约 |
|---|---|---|
| `export.py` | `--source` `--output` `--format` `--width` `--height` `--scale` `--profile` `--transparent` `--cmyk` | 9 格式导出：PNG / JPG / WebP / PDF / SVG / AI / EPS / GIF / MP4（经 Kiln 交付，输出结果 JSON） |
| `export_fallback.py` | `--source` `--output` `--width` `--height` `--scale` `--transparent`、`--slice-vertical N` | 独立 Playwright 兜底 PNG/JPG 草稿导出，支持垂直切片为 N 张 |
| `check_overflow.py` | `--help` 查看参数 | 仅做机械 DOM 溢出检测（元素越界/滚动尺寸） |
| `ai_export.py` | `--help` 查看参数 | AI 辅助交付/重导出封装 |
| `to_vector.py` | `--help` 查看参数 | 位图/工程转矢量（SVG/EPS/AI 通道） |
| `compare.py` | `--help` 查看参数 | 两图/两产物像素级对比，输出差异 JSON |
| `polish_slice.py` | `--help` 查看参数 | 切片后处理与局部精修 |

```bash
python "$SCRIPTS/export.py" --source ./src/index.html --output ./export/poster.png --format PNG --width 1080 --scale 2
```

## 感知渐变引擎（V2.2.3）

`gradient_engine.py`：8 种色彩空间 `oklch|lch|lchuv|okhsl|okhsv|hsl|hsv|srgb`，4 种色相路线 `short|long|increasing|decreasing`，8 种缓动。

| 子命令 | 关键参数 | 契约 |
|---|---|---|
| `generate` | `--stops "#A,#B"` 或 `--preset G01`、`--space`、`--route`、`--shape`、`--angle`、`--samples`、`--uniform-lightness`、`--dither`、`--format css\|svg\|png\|json\|all`、`--width` `--height`、`--out` | 输出感知均匀渐变（CSS/SVG/PNG/JSON）；`--fade-edge` 式 `#RRGGBBAA` 透明端色标可导出渐隐 PNG |
| `sample` | `--stops`、`--samples N`、`--space` | 输出 N 个采样色标及亮度/灰阶信息 |
| `extract` | `--in img`、`--stops-count N`、`--space`、`--direction auto\|horizontal\|vertical`、`--region`、`--out-css` | 从图片提取候选渐变色标 |
| `recolor` | `--in img`、`--stops`、`--mode skycolor\|tonal`、`--scope full\|top`、`--strength`、`--feather`、`--out` | 用渐变对图片重着色 |
| `presets` | 无 | 列出预设 `G01–G24` / `M01–M04` |

```bash
python "$SCRIPTS/gradient_engine.py" generate --stops "#9383CA,#F6E9BF" --space oklch --route short --uniform-lightness --dither --format all --width 1920 --height 1080 --out grad
python "$SCRIPTS/gradient_engine.py" extract --in cover.png --stops-count 5 --space oklch --out-css grad.css
```

## Three.js 3D Studio（V2.2.3）

`three_studio.py`：8 个内置预设 `text-3d` / `glass-ring` / `chrome-blob` / `clay-shapes` / `wireframe-vortex` / `podium-stage` / `crystal-prism` / `piano-stage`；全部使用离线 `vendor/three/` 运行时与扩展。

| 子命令 | 关键参数 | 契约 |
|---|---|---|
| `list` | 无 | 列出内置预设、灯光、材质、视角 JSON |
| `render` | `--preset`、`--model model.glb`、`--script scene.js`、`--text`、`--font`、`--lighting`、`--material`、`--colors`、`--camera azim,elev,dist`、`--width` `--height`、`--scale`、`--time`、`--transparent`、`--bg`、`--trim`、`--out` | 渲染高分辨率 PNG（默认透明底）；`--model` 自动居中取景；`--script` 提供 `export function buildScene(THREE, ctx)`；`--trim` 裁透明边 |
| `embed` | 上述场景参数 + `--project <dir>`、`--name`、`--dur` | 写入 `<project>/src/` 离线可嵌入 HTML 并复制 `vendor/three/` |

```bash
python "$SCRIPTS/three_studio.py" render --preset glass-ring --camera azim=25,elev=12,dist=5 --transparent --trim --scale 2 --out hero.png
python "$SCRIPTS/three_studio.py" render --preset text-3d --text "声波" --font zcool-kuaile --script ./custom_scene.js --model ./obj.glb --out text3d.png
python "$SCRIPTS/three_studio.py" embed --preset podium-stage --project ./my_project --dur 4
```

## 艺术字形与字体排印工具（V2.2.3）

| 脚本 | 子命令 / 参数 | 用途与契约 |
|---|---|---|
| `glyph_art.py` | `ransom`、`sticker`、`halftone-word`、`arch-extrude`、`stroke-split`；通用 `--font` `--text` `--out .svg\|.png` `--size` `--seed` `--bg` | 艺术字生成：拼贴/贴纸/半调点阵/弧形挤出/轮廓拆解 |
| `glyph.py` | `extract --font <f> --text <t> --size N --split-contours --out glyph.svg` | 提取字形轮廓 SVG 路径 |
| `typeset.py` | `fit` / `space` / `punct`（HTML 文件 + `--write` 写回，默认 dry-run） | 机械排版计算与修正（适配/间距/标点） |

```bash
python "$SCRIPTS/glyph_art.py" sticker --text "New*Drop*" --fill "#17130F" --highlight "#FF3B7F" --out sticker.svg
python "$SCRIPTS/glyph.py" extract --font ./fonts/demo.ttf --text "字" --size 240 --out glyph.svg
```

## 程序化纹理、笔触与半调（V2.2.3）

| 脚本 | 子命令 / 参数 | 用途与契约 |
|---|---|---|
| `procedural_fx.py` | `brush-stroke`、`torn-paper`（支持 `--in` 作为输入底图/遮罩参照）、`paper-crumple`、`riso-grain`、`tape`、`ascii-field`（`--in img`）、`rough-frame`（`--points N` 控制顶点数） | 程序化 PNG/SVG：干刷/马克笔笔画、撕纸边与纤维、皱纸、孔版颗粒、和纸胶带、ASCII 字符场、手绘抖动框；均支持 `--seed` 确定性 |
| `procedural_svg.py` | `--help` 查看参数 | 程序化 SVG 纹理/图案生成 |
| `shader_fx.py` | `--help` 查看参数 | WebGL/GLSL 着色器特效，离线运行时位于 `vendor/shaders/` |

```bash
python "$SCRIPTS/procedural_fx.py" torn-paper --out paper.png --edge bottom --roughness 1.2 --seed 7
```

## 多 ROI 像素着色器、抠图与破框合成（V2.2.3）

| 脚本 | 子命令 / 参数 | 用途与契约 |
|---|---|---|
| `roi_shader.py` | `apply --in img --shader <name> --out out.png`；`multi-roi --in img --rois rois.json --out out.png`；8 种着色器：`thermal` / `op-wave` / `halftone` / `dither` / `duotone` / `glitch-rgb` / `crt-scanlines` / `hud-tint` | ROI JSON 为 `{"rois":[{"x":0.08,"y":0.10,"w":0.40,"h":0.32,"shader":"thermal","params":{}}]}`（归一化或像素坐标）；确定性 numpy/PIL 向量化，离线可用 |
| `popout_compose.py` | `die-cut`：`--in` `--out` `--edge smooth\|deckled` `--border-width 0` `--offset-shadow "#COLOR,dx,dy"` `--contact-shadow`；`frame-popout`：`--frame polaroid\|browser\|card\|circle` `--tilt` `--popout-top` `--caption` | 模切贴纸/手撕纸边 + 波普偏移剪影阴影；画框破框景深合成，输出透明 RGBA PNG |
| `cutout.py` | `--trim`、`--defringe`、`--rim-light`、`--contact-shadow`、`--sticker`（其余见 `--help`） | 主体抠图、去边色、描边/阴影/贴纸化 |
| `imageops.py` | `fade-edge`、`tone`、`match-tone`、`blur-bg`、`card`、`watermark` 等子命令 | 像素级图像操作（如 `fade-edge --sides bottom --feather 0.28`） |
| `pixel.py` | `--help` 查看参数 | 像素级读取/采样/修改工具 |
| `extract_parts.py` | `--help` 查看参数 | 从参考图提取/拆解部件素材 |

```bash
python "$SCRIPTS/roi_shader.py" multi-roi --in photo.jpg --rois rois.json --out photo_roi.png
python "$SCRIPTS/popout_compose.py" die-cut --in subject.png --out diecut.png --edge smooth --border-width 0 --offset-shadow "#FF2E93,14,10"
python "$SCRIPTS/popout_compose.py" frame-popout --in subject.png --out framed.png --frame polaroid --caption "Hello"
python "$SCRIPTS/imageops.py" fade-edge src/bg.png --sides bottom --feather 0.28 --out bg_fade.png
```

## 工具、地图与确定性视频/音频

| 脚本 | 用途与契约 |
|---|---|
| `qr.py` | `generate --data <str> --out qr.png --size --fg --bg --logo`；`decode <image>`；本地/CLI 引擎 |
| `fetch_svg.py` | 下载/规范化 SVG 素材到工程 |
| `render_video_seek.py` | HTML → 确定性逐帧视频（`--format mp4\|gif`、`--out`）；同 `three_studio.py embed` 产物配套 |
| `contact_sheet.py` | 多帧/多图拼接触表 PNG，便于审片 |
| `sfx_synth.py` | 程序化合成音效 WAV（确定性参数） |
| `mux_video.py` | 视频 + 音频/字幕封装，输出 MP4 |
| `beat_sheet.py` | 节拍时间表生成/解析（JSON 输出驱动剪辑） |
| `check_motion.py` | 机械核验动效帧/时长/关键帧 |
| `map_tiles.py` | 地图瓦片抓取/拼接，`--points` 标注 |
| `render_3d.py` | 3D 地图/场景软件渲染，`--points` 标注 JSON |
| `render_3d_vec.py` | 矢量 3D 地图渲染，`--base` `--points` `--out` |
| `svg_map.py` | 生成 SVG 地图，`--theme` `--points` `--out` |

```bash
python "$SCRIPTS/qr.py" generate --data "https://example.com" --out qr.png --size 600
python "$SCRIPTS/svg_map.py" --theme dark-tech --points assets/map/points.cbd.json --out map.svg
```

## 离线本地 Vendor 库

| 路径 | 内容 |
|---|---|
| `vendor/three/` | Three.js 离线运行时与扩展（`three.min.js`、`three.module.min.js`、`RoomEnvironment.js`、几何/加载器工具） |
| `vendor/shaders/` | GLSL/WebGL 着色器离线运行时（`runtime.js`、`upstream.js`） |
| `assets/vendor/echarts.min.js` | ECharts 离线图表库 |
| `assets/vendor/gsap.min.js` | GSAP 动效库 |
| `assets/vendor/artboard-clock.js` | 确定性动画时钟 |
| `assets/vendor/motion_lib.js` | 动效辅助库 |
| `fonts/` | 本地字体集合（配合 `fetch_font.py` / `add_font.py` / `--font`） |

所有路径相对 artboard 仓库根；嵌入外部项目用 `three_studio.py embed` 或复制对应子目录，保持离线可用。
