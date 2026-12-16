---
name: artboard
description: Use when the user asks for a finished poster, banner, KV, cover, infographic or motion graphic, or says 做海报、出图、改稿、照图复刻、小红书封面、公众号图文、展览、印刷、易拉宝、名片、PPT 页面、矢量工程文件、批量换尺寸、抠图融版、地图、营销 H5、动态海报、口播卡、片头转场、GIF、MP4、审片、逐帧返修。Not for application UI or general video editing.
version: 2.2.3
---

# Artboard 2.2.3

交付能修改、能重导的作品。用真实文字排版，让每张画面有一个阅读起点。保留用户文案、事实和已确认的品牌元素；先确定看什么，再决定用什么技法。只读本次命中的分册，避免通读目录。

## 选入口

| 需求 | 先读 | 核对 |
|---|---|---|
| 平面、印刷、动效、矢量、复刻 | `references/intake.md`、`references/design-core.md`、`references/guardrails.md` | 主流程；细节见 `references/pipeline.md` |
| 地图、路线、区位、城市三维 | `references/map-studio.md` | 图层、坐标、版权和比例，`scripts/test_v7.py` |
| W 公众号图文 | `references/wechat-article.md`、`references/gzh-typography.md` | 正文走内联样式，不走 Kiln；默认合一双封面。用 `gzh_cover.py check`、`check_wechat_svg.py`、`check_mobile_width.py` |
| H 营销 H5、移动落地页 | `references/h5-interactive.md` | 交付可运行页面，用 `check_h5.py`；不套用固定画布规则 |
| 审片、圈选、返修 | `references/review-loop.md` | `tools/review-station/README.md`，按意见 JSON 定点改稿并回归 |
| 只要确定性工具、不要方法论 | `skills/artboard-ot/SKILL.md` | `/artboard-ot` 纯净工具模式（Only Tool）：零审美规则注入，仅 CLI/离线库契约 |

## 主流程

1. 运行 `python scripts/preflight.py`（FATAL 先排障）。本机环境用 `python scripts/configure.py detect` 查看，配置修改可双击快速设置或通过 `python scripts/configure.py import` 预览后加 `--apply` 写入，详见 `docs/setup.md`。
2. 按 intake 的九字段标注已知、可推断、缺失，一次补问缺口。明确要求直接做时列明假设。凝练一句主张，确定第一眼、第二眼分别读到什么，以及主图和标题如何共享留白。给出方向、尺寸、配色、字体、素材计划，按已确认简报开工。收到修改意见先读 `references/revision-protocol.md`，保留旧稿。
3. 风格选型走**两阶段动态路由**：① 跑 `python scripts/style_router.py --brief "<需求>" --format <preset> --mood <氛围>`，从 `data/registries/styles-registry.json` 的 52 套全谱系风格 × `data/registries/moods-registry.json` 的 12 氛围调制器中选定 `Style × Mood`（路由与禁配见 `references/mood-system.md`、全谱系速查见 `references/styles-catalog.md`）；② 用 `python scripts/design_kit.py tokens --style <slug> --mood <mood>` 生成令牌（支持 52 套新 slug 与 9 套旧分册别名）。选一种结构：文字本身是主角用 `type`；读者要比较图与文字用 `split`；有可避让的主视觉用 `cover`。按比例重新分行、裁切和安排副文，不把竖图直接拉宽。参考 `references/composition.md`、`references/responsive-reflow.md`。旧分册 `references/styles/<slug>.md` 仍可作深度参考。
4. 备齐本地素材。真实商品、人物实拍只用用户提供且可用的原图；缺失时明确索取，不合成替代。创意位图按 `references/ai-visual-assets.md`、`references/materials.md` 规划并生成；无生图能力时交付结构化提示词卡。素材保留出处和 `版权风险-` 标记，商用前复核许可，禁用 bria-rmbg 做商用抠图。
5. 建新目录，保留 `project.json`、`src/index.html` 和 `export/`。空白起稿用 `python scripts/scaffold.py demo --size xhs --fonts 思源黑体`；跨机带字体和 vendor 用 `--embed-fonts` 或 `pack.py`。有简报时走下文 `compose.py`。固定画布用 `overflow:hidden`，不依赖滚动、`100vh` 或固定定位；资源全部本地化，不引用 CDN。
6. 每次重导跑 `check_slop.py`、`check_overflow.py`，并加跑 `python scripts/check_compliance.py draft/src --annotate-html`：**P0 物理与字库版权阻断，P1 审美规范告警（`--client-override` 定点豁免），《广告法》仅 ADVISORY 双落盘提醒不阻断出图，完工必附唯一修改方案**；甲方强硬偏离规则时先读 `references/client-override-rescue.md`，用 `--client-override` 豁免审美 P1、严守物理 P0。首版和用户要求时看全图与缩略图，核查标题、正文字号、图文焦点、边距、换行、二维码和页脚，并用 `check_design.py` 对照成图与 HTML。有 P0、缺字或截断时逐项修正再重导，不以总分掩盖硬伤。
7. 用 `scripts/export.py` 正式导出，确认 `pass:true` 且 `blocking:[]`（未通过核验时另存的 `.unverified-…` 仅作预览）。交付时附源工程与成品路径、尺寸、引擎、字体和素材许可说明；导出细则见 `references/export.md`。

## 简报到成品

将以下内容作为 `brief.json`，文件名和路径按实际任务替换。`image` 相对简报定位，`focus` 为原图归一化坐标。需要实拍时设 `require_photo:true`，否则无图回到纯字。`brand` 用六位十六进制色；`texture`、`mask` 可关闭。

```json
{"title":"沿江行走","subtitle":"A walk along the river","body":"穿过桥下的阴影，在楼群之间重新遇见江面。","layout":"type","style":"swiss-international","width":1080,"height":1440}
```

```bash
python scripts/compose.py --brief brief.json --output draft
python scripts/check_slop.py draft/src
python scripts/check_overflow.py draft/src
python scripts/check_compliance.py draft/src --annotate-html
python scripts/export.py --source draft --output draft/export/poster.jpg
python scripts/check_design.py draft/export/poster.jpg --html draft/src/index.html
```

按 `project.json` 的 `lines`、`title_size`、`grid` 和 `crop` 复核。`TEXT_OVERFLOW` 时先扩大文字区、换结构或协商精简，不静默删字；`FOCUS_CLIPPED` 时调整锚点。样稿对照见 `docs/samples/v22/print/overview.png`，深度定制直接改源 HTML。

## 动效

- 模式 P 循环海报用 `--sampling loop`（从 0 采样，不重复终点）；模式 S 场景卡或 V 片头、转场用 `--sampling hold`（末帧定格终点）。工程 `project.json` 写明 `duration`、`fps`、`sampling`；需静态稿时固定相位另出。
- `--duration` 指定片长（`--max-wait` 为别名），`--max-wait-budget` 控制页面等待预算，`--timeout` 为进程超时。命令行参数优先于工程配置；确定性导出失败直接报错，不静默降级为实时录屏。
- 先定镜头与阅读停留，再用 `assets/js/motion_lib.js`、`assets/vendor/artboard-clock.js` 按属性分轨，按节拍对齐标记、换场和音效，确保任意时刻 seek 画面与事件确定一致。参考 `references/animation.md`、`references/video-motion.md`、`references/video-safe-area.md`，离线样例见 `docs/samples/v22/loop`、`docs/samples/v22/scene`。
- 运行 `python scripts/check_motion.py docs/samples/v22/scene/src/index.html`，用 `contact_sheet.py` 审首中尾和过场；全片冻结、空白末帧先修。用 `python scripts/export.py --source docs/samples/v22/scene --output scene.mp4 --duration 6 --sampling hold` 出片。按需用 `render_video_seek.py` 逐帧对照、`sfx_synth.py` 拟音、`mux_video.py` 合轨，复查解码帧数和音画起点。

## 按需查阅

- 设计概念：`references/design-thinking.md`。中国商业、英文双语、纯字、精修套图分别用 `references/china-aesthetic-system.md`、`references/international-design-system.md`、`references/gradient-background-system.md`、`references/optical-craft-and-bento.md`。扩展风格见 `references/style-system.md`、`references/styles-catalog.md`、`references/style-guide.md`。
- 氛围与治理：氛围调制 12 套速查见 `references/mood-system.md`；甲方奇思妙想兜底见 `references/client-override-rescue.md`；《广告法》ADVISORY 口径见 `references/compliance/ad-law-advisory.md`；平台与印刷硬指标见 `references/compliance/platform-and-print-standards.md`。
- 多稿、复刻、参考图反推、品牌一致性：`references/multi-draft.md`、`references/replicate.md`、`references/prompt-reverse.md`、`references/brand-system.md`、`references/design-md-spec.md`。评审用 `references/design-review-rubric.md`。
- 字体与行盒：`fonts/README.md`、`references/cjk-typography-css.md`、`references/typographic-expression.md`、`references/typography-rules.md`、`references/title-fx.md`、`references/bilingual-typography.md`、`references/numeric-typography.md`。中文标题行高至少 1.3，避免行首闭标点与行末开标点。一个焦点，最多三层、两处强调、三款字体、三种特效。
- 色彩、图片、图表：`references/color-contrast.md`、`references/image-language.md`、`references/imaging.md`、`references/pixel-pipeline.md`、`references/card-layout.md`、`references/dataviz.md`。压图检查局部对比；二维码用 `scripts/qr.py generate` 生成真码并复扫。
- 视觉特效 43 式：`references/effects.md`。材质和绘制查 `references/material-language.md`、`references/depth-3d.md`、`references/shader-fx.md`、`references/vector-drawing.md`、`references/modern-css-craft.md`。组件先读 `components/registry/` 命中分类的 INDEX，再读单项；缺项查 `components/registry/MASTER.md`。
- 尺寸、物料和印前：`references/sizes-common.md`、`references/material-catalog.md`、`references/formats/`（全量 15 份物料：a4p、acg-merch、banner-splash、book-brochure、card、ecommerce、exhibition-pack、gzh-cover、infographic、poster、ppt、rollup、trifold、video-cover、xhs-series）、`references/print-cmyk.md`、`references/print-production.md`。用户明确要求矢量工程时读 `references/vector-export.md`。
- 公众号：`docs/gzh-guide.md`、`docs/gzh-spec-summary.md`、`references/gzh-cover-backgrounds.md`、`references/gzh-cover-assets.md`、`references/gzh-cover-layouts.md`。本地素材 MCP：`references/mcp-assets.md`。索引、排障和许可：`docs/scripts.md`、`docs/failures.md`、`docs/upstream-issues.md`、`docs/glossary.md`、`docs/svg-licenses.md`。
- V2.2.3 合成与触感工艺：`references/compositing-and-tactile-craft.md`（真实素材合成、4 套高审美分层配方、无接缝多屏长图与防碰撞核查）。工具链：感知渐变 `scripts/gradient_engine.py`、真 3D `scripts/three_studio.py`（离线 `vendor/three/`，见 `references/depth-3d.md`）、非规整艺术字 `scripts/glyph_art.py`、程序化肌理 `scripts/procedural_fx.py`、多 ROI 像素后期 `scripts/roi_shader.py`、模切/破框合成 `scripts/popout_compose.py`。
- 纯净工具模式 `/artboard-ot`：只调确定性 CLI、零方法论注入时读 `skills/artboard-ot/SKILL.md`。
