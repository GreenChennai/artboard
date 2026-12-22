# artboard 脚本总表(生成物)

> 由 `scripts/gen_script_index.py` 生成 @ 2026-12-22;**不要手改**。
> 权威参数 = 各脚本 `--help`;少数无 argparse 的脚本(junction/preflight/export_local 等)打印模块说明与用法;分册末尾「本册用到的脚本」是就近索引。

## 脚本(104个)

| 脚本 | 用途(=docstring 首行) | 被哪些文档提到 |
|---|---|---|
| acg_color.py | Artboard V2.3.0 — 权威 PCCS 二次元配色体系与色彩体检工具。 | README.md、SKILL.md、docs/scripts.md、references/acg-case-playbook.md、references/acg-color-system.md、references/acg-decorative-design-system.md… |
| acg_craft.py | 二次元二创海报与谷子周边图像处理工具箱（抠图 / 双层贴纸描边 / 残影 / 装饰 SVG / 镭射与专色分版 / 邮票刀模 / 新艺术星盘 / 吧唧3D拱面  | README.md、SKILL.md、docs/scripts.md、references/formats/acg-merch.md、references/formats/fandom-support.md、references/styles/acg-doujin.md |
| add_font.py | artboard 字体登记:把 fonts/<目录> 注册进字体总目录 fonts/README.md。 | docs/scripts.md、fonts/README.md、references/brand-system.md |
| ai_export.py | 矢量批量交付：默认 SVG + PDF，重复 --source 生成多画板 AI。 | README.md、docs/scripts.md、references/depth-3d.md、references/export.md、references/formats/ppt.md、references/print-production.md… |
| ai_fidelity.py | PNG ↔ 可编辑 AI/PDF 相似度门禁。 | docs/glossary.md、docs/scripts.md、references/export.md、references/vector-export.md |
| annotations.py | Artboard Agent Visual Annotations CLI & shared protocol (V2.3.1). | SKILL.md、docs/scripts.md |
| arachne_bridge.py | Arachne 3D 进程外 CLI 桥接器（Artboard ACL-1.0 / Arachne GPL-3.0-only）。 | README.md、SKILL.md、docs/scripts.md、references/3d-arachne-bridge.md |
| asset_hunt.py | artboard 全自动素材搜索(asset_hunt):一条命令 = 开页→搜词→筛→下→去重→关页→JSON 报告。 | docs/glossary.md、docs/scripts.md、references/materials.md |
| beat_sheet.py | artboard 卡点表:BPM → 帧网格(模式 V · 视频动效件;细则见 references/video-motion.md §五)。 | docs/glossary.md、docs/scripts.md、references/review-loop.md、references/video-motion.md |
| board_splitter.py | Artboard Showcase Board Splitter & Visual Analyzer (V2.3.1 / V1). | SKILL.md、docs/scripts.md、references/acg-case-playbook.md、references/acg-decorative-design-system.md |
| build_player.py | Build the map player HTML (assets/map/demo/map-player.html) from template + SVG  | docs/scripts.md、references/map-studio.md |
| calc_size.py | artboard 尺寸计算器:px / mm / inch / DPI 互转,印刷导出一把算清。 | docs/scripts.md、references/export.md、references/material-catalog.md、references/platform-print-specs.md、references/print-cmyk.md、references/print-production.md… |
| capabilities.py | artboard 能力探测:1 次输出本机可用的生图/素材/渲染能力 + 推荐素材路线(stdout 单行 JSON)。 | docs/scripts.md、references/3d-arachne-bridge.md、references/ai-visual-assets.md |
| character_stage.py | 角色破框截断、边缘逆光、多画风变体与宝石画框舞台引擎（V2.5）。 | README.md、SKILL.md、docs/scripts.md、references/acg-decorative-design-system.md |
| check_brief.py | artboard 开工前检查单(Brief Gate)机检。 | docs/glossary.md、docs/scripts.md |
| check_component_registry.py | 组件注册体系机检:三层索引一致性 + token 契约 + 来源红线。 | components/registry/PIPELINE.md、docs/gzh-cover-v2-plan.md、docs/scripts.md |
| check_credits.py | artboard 素材版权复核:img 目录 ↔ CREDITS.md 逐条对账。 | docs/scripts.md、references/materials.md、references/pipeline.md |
| check_design.py | artboard 渲染后量化审美质检(PIL + numpy 像素指标 + 可选 Playwright DOM 指标)。 | README.md、SKILL.md、docs/scripts.md |
| check_gamut.py | artboard 2D 色域 / 通道诊断（V2.2.9 真实 LittleCMS 色彩管理；支持 --schema / --example / --brief | README.md、SKILL.md、docs/scripts.md |
| check_h5.py | artboard H5 交互页机检(模式 H;规范见 references/h5-interactive.md)。 | SKILL.md、docs/scripts.md、references/h5-interactive.md |
| check_mobile_width.py | check_mobile_width.py — 手机窄屏「横向溢出」机检(零 token) | docs/scripts.md、references/wechat-article.md |
| check_motion.py | 动态视频阅读时长与运动质检门禁:按 --step 扫全片,查越界/阅读时长/并发运动/首尾帧。 | README.md、docs/scripts.md、references/export.md、references/pipeline.md、references/video-motion.md |
| check_overflow.py | artboard 溢出与安全区机检。 | README.md、SKILL.md、docs/glossary.md、docs/gzh-guide.md、docs/scripts.md、references/animation.md… |
| check_px_baseline.py | 成片像素基线回归:改过影片/动效代码后,确认出图与冻结基线**没被动到别处**。 | docs/scripts.md、references/animation.md、references/review-loop.md |
| check_review_cache.py | 缓存隔离审计:证明"缓存/抽稀只影响预览,不影响成片内容与预览完整性"。 | docs/scripts.md、references/review-loop.md |
| check_review_ui.py | 审片台页面自检(不用浏览器):id 引用 / 页签配对 / 与影片页 DOM 是否一致。 | docs/scripts.md、references/review-loop.md |
| check_slop.py | artboard AI 味与铁律机检(静态,零渲染)。 | README.md、SKILL.md、components/registry/PIPELINE.md、docs/gzh-cover-v2-plan.md、docs/scripts.md、fonts/README.md… |
| check_svg.py | artboard SVG 质量门(9 项结构机检;细则见 references/vector-drawing.md §4.7)。 | docs/glossary.md、docs/scripts.md、references/acg-case-playbook.md、references/materials.md、references/vector-drawing.md |
| check_wechat_svg.py | check_wechat_svg.py — 微信公众号图文/内联 SVG 动效机检(零 token) | docs/gzh-guide.md、docs/scripts.md、references/wechat-article.md |
| compare.py | artboard 复刻比对:参考图 vs 复刻导出图并排拼接,供视觉逐项核对。 | SKILL.md、docs/glossary.md、docs/scripts.md、references/compositing-and-tactile-craft.md、references/pipeline.md、references/replicate.md… |
| compose.py | 离线简报构图：生成可编辑的纯字、图文分栏或满版海报和缩略图。 | README.md、SKILL.md、docs/failures.md、docs/scripts.md、references/compositing-and-tactile-craft.md、references/effects.md… |
| compute_route.py | Compute real shortest paths on the OSM road network (A*, spatial-hash snap). | docs/scripts.md、references/map-studio.md |
| configure.py | 检测本机依赖，或从标准输入批量导入配置；默认只预览键名。 | README.md、docs/scripts.md、docs/setup.md、references/export.md、references/pipeline.md、references/vector-export.md |
| contact_sheet.py | 审片接触表与逐帧动作条生成器:动态 HTML → 带时间戳网格 PNG(全景)/ 高密度动作条 PNG。 | README.md、docs/scripts.md、references/export.md、references/pipeline.md、references/video-motion.md |
| context_engine.py | artboard V2.2.7 快慢双轨动态上下文拼装、深度分册路由与增量热切换引擎。 | README.md、SKILL.md、docs/scripts.md、references/design-core.md、references/intake.md |
| cutout.py | artboard 智能抠图引擎(v2):三级引擎(rembg / grabcut / flat) + 专业海报融合后处理。 | docs/scripts.md、references/ai-visual-assets.md、references/gzh-cover-assets.md、references/image-language.md、references/imaging.md、references/materials.md… |
| design_kit.py | artboard 设计速查与参数计算引擎(纯 stdlib, <25ms, 为 Agent 省 Token 且零手抄误差)。 | README.md、docs/scripts.md、references/ai-visual-assets.md、references/animation.md、references/china-aesthetic-system.md、references/design-md-spec.md… |
| design_ledger.py | artboard 设计台账:记录每稿视觉指纹,防止连续出稿撞脸(stdout 单行 JSON)。 | README.md、SKILL.md、docs/scripts.md、references/brand-system.md、references/design-md-spec.md |
| doctor.py | artboard 项目体检:扫 studio 目录,核对 project.json 与 HTML 真值。 | docs/scripts.md |
| export.py | Artboard 九格式导出：同卷暂存，核验协议、编码、画布和正文，再交付。 | README.md、SKILL.md、docs/gzh-guide.md、docs/scripts.md、docs/setup.md、docs/upstream-issues.md… |
| export_fallback.py | artboard 兜底导出:独立 Playwright → 静态 PNG/JPG 草稿。 | README.md、docs/gzh-guide.md、docs/scripts.md、references/compositing-and-tactile-craft.md、references/formats/gzh-cover.md、references/guardrails.md… |
| export_local.py | 投放到项目 src：双击重导当前 HTML。脱离技能只生成独立草稿。 | docs/scripts.md |
| extract_parts.py | artboard 素材拆件:AI 图集/贴纸板 → 逐件透明 PNG(PIL + numpy,不依赖 rembg;stdout 单行 JSON)。 | docs/scripts.md、references/ai-visual-assets.md、references/video-motion.md |
| fetch_asset.py | artboard 素材获取:图库 API(授权干净)+ 爬虫兜底 + 剪贴板入库 + CREDITS 登记。 | docs/scripts.md、references/materials.md、references/pipeline.md |
| fetch_font.py | artboard 字体按需下载:读 fonts/download.json,把本地缺失的字体取回。 | README.md、docs/scripts.md、docs/setup.md、fonts/README.md、references/brand-system.md |
| fetch_model.py | artboard 模型分发:VQA / OCR 模块打包与下载部署。 | docs/scripts.md、docs/setup.md、references/materials.md |
| fetch_osm_data.py | Fetch OSM vector layers (buildings/roads/water/green/rail) for a bbox via ONE | docs/scripts.md、references/map-studio.md |
| fetch_svg.py | artboard 矢量素材获取:Iconify 图标(按需 + 离线缓存 + 逐集许可)。 | docs/scripts.md、docs/svg-licenses.md、references/materials.md、references/vector-drawing.md |
| gen_image.py | artboard AI 生图统一入口(stdlib urllib;stdout 单行 JSON)。 | docs/scripts.md、references/ai-visual-assets.md、references/prompt-reverse.md、references/replicate.md |
| glyph.py | artboard 字形轮廓导出(fontTools;stdout 单行 JSON)。 | docs/scripts.md |
| glyph_art.py | artboard V2.2.3 艺术字形引擎（稳定 --seed；stdout 单行 JSON）。 | README.md、docs/scripts.md、references/compositing-and-tactile-craft.md、references/formats/gzh-cover.md、references/formats/xhs-series.md、references/replicate.md… |
| gradient_engine.py | artboard 感知渐变引擎 v2.2.3 —— 感知色彩空间插值 / 统一色域映射 / 跨引擎烘焙 / 图像取色与染色。 | README.md、SKILL.md、docs/scripts.md、references/acg-case-playbook.md、references/acg-decorative-design-system.md、references/compositing-and-tactile-craft.md… |
| gzh_article.py | 公众号文章排版器:Markdown → 微信公众号编辑器可直接粘贴的全内联样式 HTML。 | README.md、SKILL.md、docs/gzh-cover-v2-plan.md、docs/gzh-guide.md、docs/gzh-spec-summary.md、docs/scripts.md… |
| gzh_cover.py | 微信公众号双封面工作站:一次设计,三张产物(主封面/次条/合并预览图)。 | README.md、SKILL.md、docs/gzh-cover-v2-plan.md、docs/gzh-guide.md、docs/scripts.md、references/acg-case-playbook.md… |
| gzh_preview_copy.py | Build a self-contained WeChat Official Account (微信公众号) article preview-and-copy  | docs/gzh-guide.md、docs/scripts.md、references/wechat-article.md |
| halftone_craft.py | Artboard V2.3.1 — 多色纯平波普半调小球构成引擎（Halftone Craft R10）. | docs/scripts.md、references/acg-decorative-design-system.md、references/vector-drawing.md |
| imageops.py | 位图工序唯一入口(指导书 §1.3/附录 D.2):只做参数分发与结果汇总,不含算法。 | README.md、docs/failures.md、docs/gzh-guide.md、docs/scripts.md、references/ai-visual-assets.md、references/compositing-and-tactile-craft.md… |
| inspect_ref.py | artboard 复刻测量:参考图像素普查工具(证据链协议,见 references/replicate.md)。 | docs/glossary.md、docs/scripts.md、references/imaging.md、references/pipeline.md、references/replicate.md |
| make_bats.py | artboard 一键导出批处理生成:给 src/ 下每个 HTML 生成一个双击即出图的 .bat。 | docs/scripts.md、references/export.md、references/pipeline.md |
| map_tiles.py | Stitch a flat map PNG from XYZ raster tiles — artboard map asset generator. | README.md、SKILL.md、docs/scripts.md、references/map-studio.md |
| material_assets.py | artboard V2.2.9 高分辨率物理材质与光效资产生成器（numpy + cv2 + Pillow，确定性 seed）。 | README.md、SKILL.md、docs/scripts.md、references/design-review-rubric.md |
| mux_video.py | 跨平台音画混录与响度母带:视频 + WAV → 双遍 EBU R128 loudnorm(-14 LUFS / -1 dBTP)成片。 | docs/scripts.md、docs/v2.2-validation.md、references/video-motion.md |
| offline_pack.py | artboard 离线单文件打包:把 HTML 引用的本地 CSS/JS/图片/字体内联为 data URI(stdlib;stdout 单行 JSON)。 | docs/scripts.md |
| omnisvg_bridge.py | OmniSVG 可选高配矢量引擎桥接（本地 GPU / 远端端点；未启用或失败时回退 Artboard 原生矢量管线）。 | SKILL.md、docs/scripts.md、docs/setup.md、references/acg-decorative-design-system.md、references/vector-drawing.md |
| pack.py | artboard 工程打包:把瘦身影子项目引用的所有外部文件收集进 zip,可迁移交付。 | docs/glossary.md、docs/scripts.md、references/export.md、references/h5-interactive.md、references/shader-fx.md |
| patch.py | Artboard 修订补丁引擎：乐观锁 + data-ab-id 语义锚点原位替换 + 线性历史与确定性回滚。 | README.md、SKILL.md、docs/scripts.md、tools/studio/README.md |
| perfect_pixel.py | Artboard V2.3.0 — Perfect Pixel (像素资产精修引擎). | docs/scripts.md、references/acg-decorative-design-system.md |
| pixel.py | artboard 位图配方引擎(pixel):声明式配方 + PS 对照的调整/滤镜/图层能力。 | SKILL.md、docs/glossary.md、docs/scripts.md、references/acg-decorative-design-system.md、references/image-language.md、references/imaging.md… |
| polish_slice.py | artboard 长图/H5 分屏精修切片(PIL + numpy;HTML 需 Playwright;stdout 单行 JSON)。 | docs/scripts.md、references/compositing-and-tactile-craft.md、references/formats/gzh-cover.md、references/replicate.md |
| popout_compose.py | artboard V2.2.3 Z 轴破框与模切贴纸合成器（单行 JSON stdout，失败退出码 1）。 | README.md、docs/scripts.md、references/compositing-and-tactile-craft.md、references/effects.md、references/formats/gzh-cover.md、references/formats/xhs-series.md… |
| poster_craft.py | Theme-agnostic tactile poster & collectible merch craft engine. | README.md、SKILL.md、docs/scripts.md、references/acg-decorative-design-system.md |
| preflight.py | artboard 任务预检:渲染环境一次查清,输出人类可读清单 + 单行 JSON。 | README.md、docs/scripts.md、docs/setup.md、references/3d-arachne-bridge.md、references/depth-3d.md、references/export.md… |
| probe_tiles.py | Probe reachable basemap tile sources with CORRECT slippy-map tile math. | docs/scripts.md、references/map-studio.md |
| procedural_fx.py | artboard V2.2.3 手工印刷质感与程序化纹理工具箱（稳定 --seed；stdout 单行 JSON）。 | README.md、SKILL.md、docs/scripts.md、references/compositing-and-tactile-craft.md、references/effects.md、references/formats/gzh-cover.md… |
| procedural_svg.py | artboard 程序化 SVG 纹理/装饰生成器(纯 stdlib,--seed 可复现;stdout 单行 JSON)。 | README.md、SKILL.md、docs/scripts.md |
| qr.py | artboard 二维码工具:生成(品牌色/内嵌 logo)+ 解析(本地 zxing,URL 走草料 API)。 | SKILL.md、docs/scripts.md、references/china-aesthetic-system.md、references/formats/a4p.md、references/formats/card.md、references/formats/rollup.md… |
| quick_render.py | artboard V2.2.4 极速高清渲染 + 同页 DOM 溢出检测合体工具。 | README.md、SKILL.md、docs/scripts.md、references/3d-arachne-bridge.md、references/acg-decorative-design-system.md、references/styles/acg-doujin.md… |
| ref_card.py | artboard 参考卡:把参考图量成数,做完并排对回去(PIL + numpy;stdout 单行 JSON)。 | docs/scripts.md、references/prompt-reverse.md、references/replicate.md |
| render_3d.py | Render a pitched 2.5D/3D map (raster basemap + OSM building extrusions) to PNG. | docs/scripts.md、references/map-studio.md |
| render_3d_vec.py | Fully vector, theme-driven true-3D render (no raster basemap at all). | README.md、docs/scripts.md、references/map-studio.md |
| render_video_seek.py | 确定性帧级 Seek 视频渲染器:HTML 动效 → MP4/WebM/GIF/序列帧(从精确第 0 帧起,同输入同输出)。 | docs/scripts.md、references/depth-3d.md、references/video-motion.md |
| roi_shader.py | artboard V2.2.3 多 ROI 像素着色器与照片后期合成器（单行 JSON stdout，失败退出码 1）。 | README.md、docs/scripts.md、references/compositing-and-tactile-craft.md、references/effects.md、references/replicate.md |
| scaffold.py | artboard 项目脚手架:在 artboard-studio/ 下生成海报项目(src/ + export/)。 | README.md、docs/glossary.md、docs/scripts.md、references/depth-3d.md、references/export.md、references/formats/a4p.md… |
| setup_ffmpeg.py | artboard 环境部署:一键下载部署 FFmpeg(Windows)。 | docs/scripts.md、docs/setup.md、docs/upstream-issues.md |
| setup_kiln.py | Kiln 引擎一键部署(v1.9.0 起,WPI 已退役)。 | README.md、docs/gzh-guide.md、docs/scripts.md、docs/setup.md、docs/upstream-issues.md、references/formats/gzh-cover.md |
| sfx_synth.py | 程序化拟音合成器:纯 numpy + stdlib wave,消费 window.EV 打点或单个预设 → 48kHz 16-bit WAV。 | README.md、docs/scripts.md、docs/v2.2-validation.md、references/video-motion.md |
| shader_fx.py | Artboard's offline helper for the official upstream WebGPU shader bundle. | README.md、SKILL.md、docs/scripts.md、references/shader-fx.md |
| slim_project.py | artboard 项目瘦身:把项目里"实体拷贝"的 fonts/vendor 目录换成 Skill 资产库的目录联接。 | docs/scripts.md |
| style_router.py | 两阶段动态风格路由引擎（Stage 1 题材锁定候选池 → Stage 2 氛围/反垄断/MMR 配额选 Top-N）。 | docs/scripts.md、references/mood-system.md、references/styles-catalog.md |
| svg_iso.py | GeoJSON vector layers -> axonometric 2.5D SVG (buildings extruded, themeable). | docs/scripts.md、references/map-studio.md |
| svg_map.py | GeoJSON vector layers -> fully classed, themeable SVG map (1:1 to OSM data). | README.md、SKILL.md、docs/scripts.md、references/map-studio.md |
| svg_painter.py | artboard 纯 SVG 笔触绘图程序（v2.2.7）。 | README.md、SKILL.md、docs/scripts.md、references/svg-brushstroke-painting.md |
| svg_preview.py | Render an SVG (or HTML) to PNG via headless browser — QA preview + PNG delivery. | docs/scripts.md、references/map-studio.md |
| svg_vectorize.py | Artboard V2.3.1 — SVG Vectorize & Sticker Pipeline (vtracer + skia-pathops + rec | docs/scripts.md、references/acg-decorative-design-system.md、references/vector-drawing.md |
| test_v7.py | 地图播放器自动化验收 V1-V12(依据 docs/map/research-v7-route-ants.md §四)。 | docs/scripts.md、references/map-studio.md |
| three_studio.py | artboard 真 3D 工作台：离线 Three.js 渲染 / 嵌入 / 预设目录。 | README.md、SKILL.md、docs/scripts.md、references/3d-arachne-bridge.md、references/compositing-and-tactile-craft.md、references/depth-3d.md… |
| title_forge.py | Artboard V2.3.0 — Title Forge (风格化标题矢量生成器) | README.md、SKILL.md、docs/scripts.md、references/acg-case-playbook.md、references/acg-color-system.md、references/acg-decorative-design-system.md… |
| to_vector.py | 按 --formats 清单批量导出矢量并输出核验结果。 | docs/scripts.md、references/vector-export.md |
| typeset.py | artboard 排版烘焙器(stdlib + Playwright;stdout 单行 JSON;默认 dry-run,--write 才写回)。 | docs/scripts.md、references/cjk-typography-css.md、references/modern-css-craft.md |
| typo_shaper.py | artboard V2.2.9 专业排版测宽与字形特征分析引擎（fontTools + 可选 uharfbuzz）。 | README.md、SKILL.md、docs/scripts.md |
| upload_imgchr.py | upload_imgchr.py — 上传图片到图床(imgchr / 路过图床, Chevereto 内核)并拿到直链 | docs/scripts.md、references/wechat-article.md |
| vector_ornaments.py | Artboard V2.3.0 — Vector Ornaments Generator (二次元装饰矢量元件生成器) | SKILL.md、docs/scripts.md、docs/setup.md、references/acg-case-playbook.md、references/acg-color-system.md、references/acg-decorative-design-system.md… |
| verify_v22.py | 九格式导出回归验收；支持与基线脚本和引擎做同输入对照。 | docs/scripts.md、docs/v2.2-validation.md |
| vqa.py | artboard VQA:调用本地 VQA 项目解释图片内容(离线,CPU)。 | docs/scripts.md、references/materials.md |

## 内部 / 维护(白名单,不进 Agent 上下文)(36个)

| 脚本 | 用途(=docstring 首行) | 被哪些文档提到 |
|---|---|---|
| _artifact_registry.py | Artboard 成品与交付登记表（共享契约 artifact_identity_v1 第 2 节）。 | docs/scripts.md |
| _cli_contract.py | 统一 CLI 自解释契约：--schema / --example / --brief。 | docs/scripts.md |
| _collision_layout.py | Artboard V2.3.1 (R15) — Real-Alpha SDF, Per-Glyph & Multi-Candidate Collision En | docs/scripts.md、references/acg-case-playbook.md、references/acg-decorative-design-system.md |
| _config.py | 共享配置：环境覆盖只读，损坏的原文件不允许被写回。 | docs/scripts.md |
| _delivery.py | 工程参数、离线产物解码和正文核验。验证失败不修改目标。 | docs/scripts.md、docs/v2.2-validation.md |
| _download.py | artboard 共享下载器:带超时、带重试、带进度、临时文件必清理。 | docs/scripts.md |
| _evidence_schema.py | Artboard V2.3.1 (R15) — Strict Evidence, Provenance & Measurement Semantics | docs/scripts.md、references/acg-case-playbook.md、references/acg-decorative-design-system.md |
| _gem_shader.py | Artboard V2.5.1 — True Cut-Crystal & Liquid-Gemstone Optical Shader Engine. | README.md、docs/scripts.md、references/acg-decorative-design-system.md |
| _gzh_assets.py | 公众号封面 · 素材层(v1.27):AI 生图插画/图案 → 自动抠图 → 按版式落位 → 内联。 | docs/scripts.md |
| _gzh_layouts.py | 微信公众号双封面 · 版式族库(gzh_cover.py 的渲染后端)。 | docs/gzh-cover-v2-plan.md、docs/scripts.md、references/formats/gzh-cover.md |
| _gzh_theme.py | 公众号统一主题真相源(图文 gzh_article + 双封面 gzh_cover 共用;v2.0 扩容至 10 套)。 | docs/glossary.md、docs/gzh-guide.md、docs/gzh-spec-summary.md、docs/scripts.md、references/formats/gzh-cover.md、references/gzh-cover-assets.md… |
| _img_compose.py | C 组(合成层)实现(指导书 §5.4,批次二核心项提前落地): | docs/failures.md、docs/scripts.md |
| _img_core.py | imageops 公共契约(《artboard-位图脚本库扩充-迭代指导书》§4): | docs/failures.md、docs/scripts.md、references/imaging.md |
| _img_encode.py | E 组(编码与体积)实现(指导书 §5.2):convert / compress / optimize / strip-meta。 | docs/scripts.md |
| _img_geom.py | G 组(几何与尺寸)+ D 组(派生与切片)实现(指导书 §5.1/§5.3)。 | docs/failures.md、docs/scripts.md |
| _img_probe.py | P 组(检测与体检)实现(指导书 §5.5):零 token 机检,只出 JSON 不写图。 | docs/failures.md、docs/scripts.md |
| _map_common.py | 地图模块公共层:浏览器内核 / 代理 / 瓦片缓存 / 临时页服务。 | docs/scripts.md、references/map-studio.md |
| _map_mercator.py | Web-mercator tile math + China datum (GCJ-02) conversion. | docs/scripts.md、references/map-studio.md |
| _paths.py | artboard 共享路径探测:浏览器内核 / 7-Zip 的候选路径单点定义。 | docs/scripts.md |
| _proc.py | 子进程助手:**进程树**超时 + 安全的管道收口(共享模块)。 | docs/scripts.md |
| _px_adjust.py | P0-A 调整类 18 项(对标 PS Adjustments;全 Pillow+numpy 自实现,无可选依赖)。 | docs/scripts.md |
| _px_core.py | pixel 引擎公共层:JSON 契约、图像 IO(float32 归一)、蒙版解析。 | docs/scripts.md |
| _px_filter.py | P0-B 滤镜类 12 项(对标 PS Filter;依赖分级:纯 Pillow 可跑,cv2 提速/增强)。 | docs/scripts.md |
| _px_layer.py | P0-C 图层与合成:混合模式 25 种 / 图层栈 / 填充 / 描边 / 投影。 | docs/scripts.md |
| _px_recipe.py | 配方引擎:recipe.json 解析 / 校验(未知 op·参数·乱序·缺依赖)/ 单图重放 / 目录批量。 | docs/scripts.md |
| _runtime.py | 本地工具路径探测（工作目录、Kiln、浏览器与 FFmpeg）与 Kiln 能力握手。 | docs/scripts.md |
| _title_v9.py | Artboard V2.4 Stylized Title Engine V9 (commercial agency typography & material  | README.md、docs/scripts.md、references/acg-decorative-design-system.md |
| _vector_artist.py | R11 anti-trace vector engine for Artboard (`--blend-mode artist`). | docs/scripts.md、references/acg-decorative-design-system.md、references/vector-drawing.md |
| check_gzh_article_cover.py | Regression checks for article-to-cover layout and image forwarding. | docs/gzh-cover-v2-plan.md、docs/scripts.md |
| check_gzh_layout_tokens.py | Regression checks for cover layout tokens and fail-closed title export. | docs/gzh-cover-v2-plan.md、docs/scripts.md |
| check_gzh_preview_copy.py | Offline regression test for the standalone public-account preview/copy page. | docs/scripts.md |
| check_gzh_shader_vendor.py | Verify shader-enabled projects fail closed when local vendor assets cannot link. | docs/scripts.md |
| check_webgpu_atomic.py | WebGPU 引擎/像素验收失败不得覆盖旧输出的本地回归检查。 | docs/scripts.md、docs/v2.2-validation.md |
| gen_script_index.py | artboard 脚本索引生成器(08 迭代 D-08-3):registry.json + docs/scripts.md。 | docs/glossary.md、docs/scripts.md、docs/v2.2-validation.md |
| junction.py | NTFS 目录联接(junction)创建/检测。 | docs/scripts.md |
| selfcheck.py | artboard 仓库自检:拦住"文档说有、代码没有"与"同一事实多处不一致"这一类缺陷。 | docs/scripts.md、docs/v2.2-validation.md、references/acg-case-playbook.md、references/acg-decorative-design-system.md、references/vector-drawing.md |
