---
name: artboard-ot
description: Pure tool-only mode (Only Tool) for artboard — deterministic CLI scripts for HTML/PNG/JPG/PDF/SVG/MP4/GIF export, gradients, cut-crystal titles, character pop-out stages, poster ornaments, Three.js 3D, textures, shaders, cutout, QR, fonts. ZERO design methodology.
version: 2.3.2
---

# artboard-ot — Only Tool Mode

本技能仅提供可执行脚本、离线库与 CLI 契约，版面构图、色彩、字体与创意决策完全交由调用方。脚本均为确定性命令行工具，路径支持绝对或相对当前工作目录。

## 路径解析与调用约定

```bash
# 解析顺序：ARTBOARD_SCRIPTS → <skill_dir>/scripts → <skill_dir>/../../scripts
SKILL_DIR="/path/to/skills/artboard-ot"
if [ -n "${ARTBOARD_SCRIPTS:-}" ]; then SCRIPTS="$ARTBOARD_SCRIPTS"
elif [ -d "$SKILL_DIR/scripts" ]; then SCRIPTS="$SKILL_DIR/scripts"
else SCRIPTS="$SKILL_DIR/../../scripts"; fi
python "$SCRIPTS/preflight.py"
python "$SCRIPTS/<tool>.py" --help
```

**CLI 约定**：stdout 输出单行 JSON（`ok`、路径、尺寸/字节数）；失败返回非零退出码与 JSON 错误。核心脚本支持 `--schema` / `--example` / `--brief` 自解释契约。产物写 `--out` / `--output`；JSON 参数经 `--rois` / `--stops` / `--script` 传入。首次部署可一次跑完 `pip install -r requirements.txt`、`setup_kiln.py`、`fetch_font.py --all`、`configure.py detect` 与 `preflight.py`（自动生成桌面 Artboard Studio 快捷方式）。

## 环境与工程脚手架

| 脚本 | 关键子命令 / 参数 | 用途与契约 |
|---|---|---|
| `preflight.py` | `[--no-shortcut]` | 检查 config、Kiln/浏览器、FFmpeg、字体/资产并在桌面创建 Artboard Studio 快捷方式；退出码 0/1 |
| `configure.py` | `detect` / `import`、`--apply`、`--clear` | 探测并生成/更新 `config.json` |
| `setup_kiln.py` | `[--force] [--from <url>] [--exe <path>]` | 下载并 SHA-256 校验 Kiln CLI 引擎（含 4 道门禁与原子替换） |
| `calc_size.py` | `mm` / `px` / `inch` / `dpi`、`--dpi`、`--scale` | 物理/像素尺寸与导出倍率换算，输出 JSON |
| `scaffold.py` | `<slug>`、`--size`、`--fonts`、`--brief`、`--force`、`--embed-fonts` | 生成标准工程目录（`src/`、`assets/`） |
| `fetch_font.py` | `--all` 或 `<目录名>...` | 一键下载全部或指定开源字体到 `fonts/` |
| `add_font.py` | `<folder>`、`--name`、`--category`、`--tags`、`--weights` | 将 `fonts/` 下字体目录登记进清单 |
| `offline_pack.py` | `--help` | 打包离线依赖/字体/vendor 资产 |
| `pack.py` | `--help` | 项目便携打包（资源自包含） |
| `patch.py` | `status` / `apply` / `undo`、`--if-revision`、`--replace-id`、`--set-token` | 修订乐观锁 + 锚点原位替换 + checkpoint 回滚（冲突码 4） |
| `arachne_bridge.py` | `probe` / `run` / `material` / `compare`、`--schema/--example/--brief` | 进程外调用本机 Arachne 3D CLI；缺失退出码 2 |
| `omnisvg_bridge.py` | `probe` / `route` / `generate` | 可选 AI 矢量引擎桥接，不可用时返回 `fallback_required` |

## 导出与机械核验

| 脚本 | 关键子命令 / 参数 | 用途与契约 |
|---|---|---|
| `quick_render.py` | `--source` `--output` `--width` `--height` `--scale 2` | 单次无头浏览器 2× 高清 PNG/JPG 导出 + 溢出/断图/伪粗体机械检测 |
| `export.py` | `--source` `--output` `--format` `--width` `--height` `--scale` `--profile` `--transparent` `--cmyk` | 9 格式导出：PNG / JPG / WebP / PDF / SVG / AI / EPS / GIF / MP4（经 Kiln 交付） |
| `export_fallback.py` | `--source` `--output` `--width` `--height` `--scale` `--transparent`、`--slice-vertical N` | 独立 Playwright 兜底 PNG/JPG 导出，支持垂直切片为 N 张 |
| `check_overflow.py` | `--help` | 机械 DOM 溢出检测（元素越界/滚动尺寸） |
| `check_gamut.py` | `--in` `--soft-proof` `--gamut-mask` `--print-check` | LittleCMS ICC/CMYK 软打样与色域通道诊断 |
| `ai_export.py` | `--help` | 可编辑 SVG/PDF/AI/PPTX 交付封装 |
| `to_vector.py` | `--help` | 位图/工程转矢量（SVG/EPS/AI 通道） |
| `compare.py` | `--help` | 两图/两产物像素级对比，输出差异 JSON |
| `polish_slice.py` | `--help` | 切片后处理与局部精修 |

## 感知渐变、宝石光学与色彩工具

| 脚本 | 子命令 / 参数 | 用途与契约 |
|---|---|---|
| `gradient_engine.py` | `generate`（`--stops` / `--preset` / `--shader gem_*`、`--space oklch\|lch\|lchuv\|okhsl\|okhsv\|hsl\|hsv\|srgb`、`--route short\|long\|increasing\|decreasing`、`--uniform-lightness`、`--dither`、`--fade-edge`、`--format css\|svg\|png\|json\|all`）、`sample`、`extract`、`recolor`、`presets` | 感知均匀渐变与 6 套切割水晶宝石渐变（CSS/SVG/PNG/JSON） |
| `acg_color.py` | `--derive-system "#A,#B"` `--mode`、`--palette` | OKLCH 12 槽色盘推导与对比度核验，输出 JSON |
| `material_assets.py` | `generate --preset fine-paper\|linen-weave\|brushed-foil-normal\|film-grain\|glass-caustics\|holo-diffraction --width --height --seed --out` | 确定性物理材质与光效贴图生成器 |

```bash
python "$SCRIPTS/gradient_engine.py" generate --stops "#9383CA,#F6E9BF" --space oklch --route short --uniform-lightness --dither --format all --width 1920 --height 1080 --out grad
python "$SCRIPTS/gradient_engine.py" generate --shader gem_prism_holo --format css
```

## 风格化标题、字形与排印工具

| 脚本 | 子命令 / 参数 | 用途与契约 |
|---|---|---|
| `title_forge.py` | `--text` `--subtitle` `--style` `--engine v9` `--layout mini_poster` `--font-slug` `--out title.svg` | 10 类矢量艺术标题与切割水晶/液态宝石 SVG 渲染 |
| `glyph_art.py` | `ransom`、`sticker`、`halftone-word`、`arch-extrude`、`stroke-split`；`--font` `--text` `--out .svg\|.png` `--size` `--seed` `--bg` | 艺术字生成：拼贴/贴纸/半调点阵/弧形挤出/轮廓拆解 |
| `glyph.py` | `extract --font <f> --text <t> --size N --split-contours --out glyph.svg` | 提取字形轮廓 SVG 路径 |
| `typo_shaper.py` | `features` / `measure` / `balance`、`--font` `--text` `--size` `--max-width` | fontTools 字宽、OpenType 特性与多行平衡测算 |
| `typeset.py` | `fit` / `space` / `punct`（HTML + `--write`，默认 dry-run） | 机械排版计算与修正（适配/间距/标点） |

## 破框舞台、周边载体与矢量装饰

| 脚本 | 子命令 / 参数 | 用途与契约 |
|---|---|---|
| `character_stage.py` | `popout`（`--frame-style` `--crop-mode thigh\|waist\|full` `--bg-text` `--gem-preset`）、`rim_light`、`variants`、`gem_frame` | 主体截断破框舞台、定向边缘逆光、4 类衍生态图与宝石棱面画框（透明 PNG） |
| `poster_craft.py` | `backdrop`（`--bokeh` `--halftone-corners`）、`shell`、`merch`、`card`、`ornament`（`stamp_seal`/`rich_ribbon_bar`/`ornate_frame`/`sparkles`/`orbital_swoosh`） | 程序化氛围底图、外框刊头、实体载体、曲字印章与条码信息带 |
| `vector_ornaments.py` | `--kind` `--theme` `--uid` `--out`、`--list-presets` | 纯矢量丝带、极光、格纹、票券与星轨装饰 SVG |
| `svg_painter.py` | `paint` / `verify`、`--in` `--out` `--strokes` | 纯矢量笔触 SVG 绘板生成与零位图校验 |
| `board_splitter.py` | `--in` `--out-dir` | 拼板参考图自动拆片与主色提取 |

## Three.js 3D Studio

`three_studio.py`：8 个预设 `text-3d` / `glass-ring` / `chrome-blob` / `clay-shapes` / `wireframe-vortex` / `podium-stage` / `crystal-prism` / `piano-stage`（离线 `vendor/three/`）。

| 子命令 | 关键参数 | 契约 |
|---|---|---|
| `list` | 无 | 列出预设、灯光、材质、视角 JSON |
| `render` | `--preset`、`--model model.glb`、`--script scene.js`、`--text`、`--font`、`--lighting`、`--material`、`--colors`、`--camera azim,elev,dist`、`--width` `--height` `--scale` `--time` `--transparent` `--bg` `--trim` `--out` | 高分辨率透明 PNG 渲染；`--trim` 裁透明边 |
| `embed` | 上述参数 + `--project <dir>` `--name` `--dur` | 写入离线可嵌入 HTML 并同步 `vendor/three/` |

## 程序化纹理、多 ROI 着色与图像工具

| 脚本 | 子命令 / 参数 | 用途与契约 |
|---|---|---|
| `procedural_fx.py` | `brush-stroke`、`torn-paper`、`paper-crumple`、`riso-grain`、`tape`、`ascii-field`、`rough-frame`（均支持 `--seed`） | 程序化纹理/笔触/撕纸 PNG/SVG |
| `procedural_svg.py` | `--spec`、`ticks` / `grid` / `array` / `waveform` 等 | 声明式程序化 SVG 图案生成 |
| `shader_fx.py` | `--help` | WebGL/GLSL 着色器底图（离线 `vendor/shaders/`） |
| `roi_shader.py` | `apply` / `multi-roi --in img --rois rois.json --out out.png`；8 着色器：`thermal`/`op-wave`/`halftone`/`dither`/`duotone`/`glitch-rgb`/`crt-scanlines`/`hud-tint` | 多区域离线像素着色器 |
| `popout_compose.py` | `die-cut`（`--edge smooth\|deckled` `--border-width 0` `--offset-shadow`）、`frame-popout`（`--frame polaroid\|browser\|card\|circle`） | 模切贴纸与画框破框合成 |
| `cutout.py` | `--trim` `--defringe` `--rim-light` `--contact-shadow` `--sticker` | 主体抠图、去边色与贴纸化 |
| `imageops.py` | `fade-edge`、`tone`、`match-tone`、`blur-bg`、`card`、`watermark` | 像素级图像处理 |
| `pixel.py` / `extract_parts.py` | `--help` | 像素采样修改与部件提取 |

## 工具、地图与确定性视频/音频

| 脚本 | 用途与契约 |
|---|---|
| `qr.py` / `fetch_svg.py` | 二维码生成解码（`generate`/`decode`）；SVG 素材拉取规范化 |
| `render_video_seek.py` / `contact_sheet.py` / `sfx_synth.py` / `mux_video.py` / `beat_sheet.py` / `check_motion.py` | 确定性逐帧视频、接触表、程序化音效 WAV、音视频封装、节拍表与动效核验 |
| `map_tiles.py` / `render_3d.py` / `render_3d_vec.py` / `svg_map.py` | 地图瓦片、3D/矢量地图渲染与 SVG 地图（`--points`） |

## 离线本地 Vendor 库

`vendor/three/`（Three.js）· `vendor/shaders/`（GLSL 着色器）· `assets/vendor/echarts.min.js` · `assets/vendor/gsap.min.js` · `assets/vendor/artboard-clock.js` · `assets/vendor/motion_lib.js` · `assets/icons/`
