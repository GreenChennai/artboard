---
name: artboard
description: Use when the user wants a finished graphic produced from copy or a reference image, or wants an existing design revised — 海报、banner、小红书封面、公众号封面、新中式/国潮/节气海报、新消费品牌画册、影视展演海报、主 KV、信息长图、数据图、名片、A4 海报、三折页、易拉宝、PPT 页、二维码物料; 动态海报、GIF、MP4、口播信息卡、图解动画卡、科普动画卡等视频场景卡; 片头动画、片尾动画、内容概括动画、章节卡、转场卡等视频动效件; 成片/长动效的审片(逐帧审阅、元素拾取、审片意见落盘、像素基线回归,子技能 references/review-loop.md + tools/review-station); H5 页面、移动端落地页、互动页、邀请函 H5(模式 H); 地图/城市地图/路网/区位图/2.5D/3D 城市与地图动画(子技能 references/map-studio.md); 印刷/打样/烫金/UV/模切/专色/裁切线等印前工艺; 公众号文章/微信图文/秀米排版(模式 W); SVG/EPS/AI/可编辑 PDF 等矢量工程文件交付; 智能抠图(去色溢/环境光融合/接触阴影)/调色/边缘渐隐/滤镜/压缩/水印/切片等位图工序; 主动 AI 生图素材协同或输出结构化生图提示词卡; 多稿同出; 品牌色/logo/VI 一致性; 把文案变成图片、复刻一张设计图、换风格重做、改稿但说不清哪里不满意. 风格像资深设计师用 Illustrator/Photoshop 精修的平面成品,偏向中国本土高审美商业设计. Not for 应用型网页 UI、视频剪辑. Create high-craft Chinese & international poster/banner/KV/social-cover/infographic images via AI visual assets + deterministic HTML/CSS rendering.
version: 2.0.0
---

# artboard · 平面视觉与排版工作室 (v2.0)

**核心定位**：**「AI 视觉素材造画魂 × 确定性 HTML/CSS 引擎造版骨」**。
- **排版、中文真文本、网格、数据图表与多格式交付**走 HTML/CSS + Kiln 引擎（支持 PNG/JPG/GIF/MP4/PDF/SVG/EPS/AI/PPTX 九格式；浏览器在位走系统 Edge/Chrome 高保真车道，缺席自动降级并声明）；
- **无字主视觉位图、氛围底图、定制插画与 3D 质感元素**支持双轨协同：当前 Agent 有生图能力时**主动生图**再抠图/融版；无生图能力时**主动输出即拷即用的结构化 AI 生图提示词卡**，待用户回传位图后无缝精修上版（详见 `references/ai-visual-assets.md`）。

**不适配，别接**：应用型网页 UI / SPA 原型（轻量营销 H5 走模式 H）、视频剪辑、用户只有自有产品实拍需求却未提供产品图（先追问，见 Step 1）。

---

## 一、五条工作分支(先判分支，再进主流程)

> **读取纪律(省 token)**：按「何时才读」按需打开命中分册，禁止开工前把 `references/` 扫一遍。

| 分支 | 触发词(用户话里出现即走) | 必读 | 交付物 | 机检 |
|---|---|---|---|---|
| **主流程** | 海报/封面/banner/KV/长图/新中式/品牌画册/展演/印刷/名片/GIF/矢量… | `references/design-core.md` + `guardrails.md` + `intake.md` | 图片/矢量/视频 | `check_slop.py` → `check_overflow.py` |
| **子技能 · 地图** | 地图/路网/区位图/街道底图/3D 城市/网点分布/地图动画 | **`references/map-studio.md`** | 平面图 / 2.5D / 3D / 播放器 H5 | `scripts/test_v7.py` |
| **模式 W · 公众号图文** | 公众号文章/微信图文/秀米排版 | **`references/wechat-article.md`** | 双封面(默认合一图) + 通用正文 HTML | `gzh_cover.py check` + `check_wechat_svg.py` + `check_mobile_width.py` |
| **模式 H · H5 交互页** | 移动端落地页/互动页/邀请函 H5/长滚动叙事 | **`references/h5-interactive.md`** | 可运行的 HTML 页面 | `check_h5.py` |
| **交付后审阅(审片台)** | 审片/挑问题/逐帧看/哪里不对劲 | **`references/review-loop.md`** | 审片意见 JSON(返修闭环) | `check_review_ui/cache/px_baseline.py` |

分支硬约束速记（细则均在各自专册，不在此重复展开）：
- **模式 W**：正文不走 Kiln，仅允许内联样式与内联 SVG+SMIL（禁用渐变/滤镜/`id`）；默认 `--with-cover` 出一张合一双封面（主题源 `scripts/_gzh_theme.py`，封面背景与素材层细则见 `references/gzh-cover-backgrounds.md` / `references/gzh-cover-assets.md` / `references/gzh-cover-layouts.md`，导出前必过 `gzh_cover.py check`）；135 中转仅用预览复制页，不克隆其私有 DOM。
- **模式 H**：豁免铁律 1（允许滚动与 `position:fixed`），遵守 `h5-interactive.md §〇/§二` 边界与铁律。
- **审片台**：交付后的返修闭环（`tools/review-station/review_station.py`），意见落盘 JSON 作为下轮定点改稿输入。
- **地图**：工具在 `scripts/`，运行产物落 `work/`，成品样张在 `assets/map/samples/`。

---

## 二、四大中枢资源路由(按需加载，结构统一)

### 中枢 1 · 审美内核、本土风格与创意决策(怎么想、怎么变惊艳)

| 资源 | 路径 | 何时才读 |
|---|---|---|
| **统一设计内核(70→95 分跃迁总纲)** | `references/design-core.md` | **每次新设计建议先看一次**(四层架构 + 7 大惊艳技法 + 全仓口径裁决) |
| **中国本土设计美学与中文进阶** | `references/china-aesthetic-system.md` | **中文商业/新中式/新消费/国内社媒与大促任务必读**(12 组本土色板 + 竖排/印章/框字) |
| **国际化设计与英文/双语高阶排版** | `references/international-design-system.md` | **全英文/中英双语/出海品牌/瑞士编辑风必读**(拉丁微排版 + 双语错位法则) |
| **纯文字海报背景与渐变美学系统** | `references/gradient-background-system.md` | **无图/纯文字海报必读**(24 套大师级渐变/Mesh 光晕配方 + 防发灰公式 + 6 种纯字骨架) |
| **光学修正 · Bento 信息图 · 套图规范** | `references/optical-craft-and-bento.md` | 精修光学微细节、做 Bento Grid 便当盒信息图、或出 3–9 张社媒连贯套图(Carousel)时必读 |
| **设计护栏(硬底线)** | `references/guardrails.md` | **每次出图必读**(画布纪律 + CRAP + 反 AI 味 12 条) |
| **需求追问(Brief Gate)** | `references/intake.md` | 每次新任务开工前(一次) |
| **设计思维(概念/主导动作/反套路)** | `references/design-thinking.md` | 需求很平、要"设计感/记忆点"时(选骨架之前) |
| **构图与版式骨架** | `references/composition.md` | 选完风格后、写 HTML 前;或画面发散没重点时 |
| **风格分册(8 大主力)** | `references/styles/<slug>.md` | 选定该风格时，只读命中的 1 份 |
| 风格系统 / 气质总表 / 新建指南 | `references/style-system.md` · `references/styles-catalog.md` · `references/style-guide.md` | 需匹配布局原型/方向词或新建风格分册时 |
| **改稿决策(模糊愿望)** | `references/revision-protocol.md` | 用户说"不够高级/太乱/做减法/说不出但不满"时(必读) |
| **设计评审打分表** | `references/design-review-rubric.md` | Step 6 自检(首版完成 / 用户要求) |
| 多稿同出 / 图片复刻 / 品牌一致 | `references/multi-draft.md` · `references/replicate.md` · `references/brand-system.md` | 分别在要多稿对比、复刻/换风格(B/C)、有品牌 VI 时读 |

### 中枢 2 · 中文排版、图形与视觉表现(怎么排、怎么画)

| 资源 | 路径 | 何时才读 |
|---|---|---|
| **中文排版 CSS 落地** | `references/cjk-typography-css.md` | 写中文标题/正文时(行高下限 ≥1.3 / 标点挤压 / 中西文间距 / 语义断行) |
| **排版表达 / 排版细则 / 标题手法** | `references/typographic-expression.md` · `references/typography-rules.md` · `references/title-fx.md` | 要超大冲击字、解决断行留白、或做描边/蒙版/错位标题时 |
| 中西文结合 / 数字单位日期 | `references/bilingual-typography.md` · `references/numeric-typography.md` | 出现双语层级或价格/百分比/统计/日期时 |
| 字体库 | `fonts/README.md` | 选字体时(两级筛查，≤3 款) |
| **对比度与色彩工程** | `references/color-contrast.md` | 定色、文字压图、对比度验收(WCAG 4.5:1 / 3:1) |
| 卡片容器 / 数据可视化 / 多尺寸重排 | `references/card-layout.md` · `references/dataviz.md` · `references/responsive-reflow.md` | 写带框容器、出现图表数据、或一稿多比例重排时 |
| **视觉特效 43 式 / 伪 3D / 材质 / Shader** | `references/effects.md` · `references/depth-3d.md` · `references/material-language.md` · `references/shader-fx.md` | 需要质感、空间纵深、纸/金属/玻璃材质或着色器特效时 |
| 矢量绘制 | `references/vector-drawing.md` | 自绘图标/几何图形/极简插画时 |

### 中枢 3 · AI 生图协同、位图融合与素材管线(怎么生图、找图、抠图、融版)

| 资源 | 路径 | 何时才读 |
|---|---|---|
| **AI 视觉素材协同与生图提示词工程** | `references/ai-visual-assets.md` | **Step 4.5 核心必读**(有生图能力主动生图；无能力输出结构化生图提示词卡) |
| **素材分册(判定/图库/爬虫/版权)** | `references/materials.md` | 任务涉及配图判定、图库检索、本地插画包与版权红线时 |
| **位图语言(角色/色调/裁切/光影融版)** | `references/image-language.md` | 照片/AI 图进版面做背景·主体·纹理，或统一多图色温与光影时 |
| **位图工序与像素配方引擎** | `references/imaging.md` · `references/pixel-pipeline.md` | 做裁切/压缩/边缘渐隐(`fade-edge`)/色温融合(`match-tone`)/PS 式调色滤镜时 |
| 取图 MCP 与素材 Bridge | `references/mcp-assets.md` | 需经 MCP 或浏览器 Bridge 取登录态站点素材时 |

### 中枢 4 · 多品类交付、动效与工程环境(怎么导出与排障)

| 资源 | 路径 | 何时才读 |
|---|---|---|
| 流水线细则 / 导出手册 / 矢量工程交付 | `references/pipeline.md` · `references/export.md` · `references/vector-export.md` | 流程细则、导出故障或用户明要 SVG/EPS/AI 可编辑文件时 |
| 动效 / 视频安全区 / 视频动效件 | `references/animation.md` · `references/video-safe-area.md` · `references/video-motion.md` | 动图(GIF/MP4)、口播场景卡(模式 S)或片头/片尾/章节/转场(模式 V)时 |
| 常用尺寸速查 / 物料总表 / 品类规范 | `references/sizes-common.md` · `references/material-catalog.md` · `references/formats/` | 定尺寸先查 `sizes-common.md`；印刷/PPT/公众号封面读 `formats/<品类>.md` |
| 印刷 CMYK / 印前工艺 | `references/print-cmyk.md` · `references/print-production.md` | 印刷定色、烫金/UV/模切/专色/裁切线时 |
| 公众号排版与实操 | `references/gzh-typography.md` · `docs/gzh-guide.md` · `docs/gzh-spec-summary.md` | 模式 W 排版与查微信白名单/步骤时 |
| 仓库总览 / 部署 / 故障 / 脚本表 / 术语 / 许可 | `README.md` · `docs/setup.md` · `docs/failures.md` · `docs/upstream-issues.md` · `docs/scripts.md` · `docs/glossary.md` · `docs/svg-licenses.md` | 环境排障、查全量脚本(`scripts/registry.json`)、术语消歧或素材许可核对时 |
| 组件库 / 案例 / 审片台 | `components/registry/` · `assets/cases/*.html` · `tools/review-station/README.md` | 按组件加载协议按需读取，不预读 |

---

## 三、组件库(按需加载协议)

Artboard 在 `components/registry/` 维护可复用组件注册表：
- 版式：`components/registry/layout/INDEX.md` ｜ 文字：`components/registry/typography/INDEX.md` ｜ 装饰：`components/registry/ornament/INDEX.md`
- 数据：`components/registry/data-display/INDEX.md` ｜ 状态反馈：`components/registry/feedback/INDEX.md` ｜ 风格预设：`components/registry/style-presets/INDEX.md`
- **加载协议**：先读对应类目 `INDEX.md` → 命中后**只读该组件 `<id>.md`** → 无命中查 `components/registry/MASTER.md`，确有缺口按 `components/registry/PIPELINE.md` 接入。

---

## 四、统一流水线(Step 0–7，含 1.5 / 4.5 子步，细则见 `references/pipeline.md`)

```
Step 0 预检       scripts/preflight.py — FATAL 才停(Kiln 缺失降级 WARN 可走兜底); 缺 ffmpeg 且要 MP4 先问用户
Step 1 追问+路由  references/intake.md — Brief Gate(9 字段三态标注)打包问完带推荐; 缺失 ≥1 补齐一轮;
                  用户明说「直接做」可跳闸(须列假设清单)
Step 1.5 简报+概念 读 references/design-core.md(及平淡需求读 design-thinking.md) → 定四层架构与 1 个主导动作
                  → 输出「设计简报」(画面/风格/配色/字体/位图与生图计划), 确认后动工
Step 2 选风格     下表 8 大主力风格 → 只读命中 1 份 references/styles/<slug>.md (中文叠加 china-aesthetic-system.md; 英文/双语叠加 international-design-system.md)
Step 3 选字体     fonts/README.md 两级筛查 → ≤3 款
Step 4 建项目     scripts/scaffold.py <slug> --size <预设> --fonts <款1,款2>
Step 4.5 位图与生图 references/ai-visual-assets.md + materials.md §0 判定表 → 写 image_plan:
                  · 有生图能力: 主动生成无字高审美主视觉/氛围图 → 落盘 src/img/
                  · 无生图能力: 输出「即拷即用结构化 AI 生图提示词卡」请用户生图回传(或经同意先出图库/纯排版版)
                  · 用户实拍产品/人像: 严格由用户提供, 绝不捏造
                  · 精修融版: cutout.py(三级引擎+去色溢+环境光+接触阴影) / imageops.py(fade-edge/match-tone/probe/dedupe)
Step 5 导出       scripts/export.py(Kiln 九格式) → 失败走 export_fallback.py(仅 PNG)
                  动图加 --max-wait <秒>; MP4 首帧防黑加 --gop 25 --bf 0; 超时调 --timeout(默认 900s)
Step 6 机检+自检  6.0 机检门禁(每次重导必跑,零 token):
                      scripts/check_slop.py <proj>/src                  # 纯静态 <0.3s: AI 味/铁律/中文行高
                      scripts/check_overflow.py <proj>/src [--safe-area auto] # 几何越框/安全区/断图/字体降级
                  6.1 视觉自检(仅首版完成 & 用户要求两时机): Read 成图 + 过 design-core.md 惊艳终审三问(≤2 轮)
                  用户改稿 → 定点修改现有 HTML(模糊愿望走 references/revision-protocol.md), 不重生成
Step 7 交付       汇报路径/尺寸/风格/反套路说明; 列出「版权风险-」素材并提醒更换
```

---

## 五、8 大主力视觉风格 & 6 大印刷/多页品类

### 视觉风格(`references/styles/<slug>.md`)

| 风格 | slug | 气质定位 | 推荐尺寸 |
|---|---|---|---|
| **新中式东方美学** | `new-chinese` | 宣纸留白、传统低饱和色、横竖对仗、朱砂方印、当代国潮 | xhs / a4p / kv / gzh |
| **新消费与杂志画册** | `brand-editorial` | 洞石暖白、出版信息细线、6:1 巨微字号差、摄影与留白呼吸感 | xhs / square / a4p |
| **影视与文化展演** | `cinema-event` | 胶片暗调、戏剧光影、底部演职员表、字图前后景穿插 | 9x16 / a4p / kv |
| **国际瑞士与现代编辑** | `swiss-editorial` | 12 列非对称网格、英文紧行高负字距与中英双语错位、纯字画廊感 | a4p / xhs / kv |
| **小红书图文封面** | `xhs-cover` | 3:4 干货与种草首屏，强首秒抓眼与高级手账/杂志感 | xhs 1080×1440 |
| **电商大促** | `ecommerce-promo` | 秩序大字报促销、暗红鎏金高级转化、价格锚点与紧迫感 | square / banner |
| **科技发布 KV** | `tech-kv` | 曜石深底、克制磨砂玻璃与 3D 质感、发布会级留白 | kv 1920×1080 |
| **数据长图** | `data-longform` | 2400 宽研究报告长图、ECharts 统一视觉主题 | long 2400×auto |

### 品类规范(`references/formats/<品类>.md`，与风格正交混搭)

| 品类 | `--size` | 规范分册 | 要点 |
|---|---|---|---|
| 公众号双封面 | `gzh`(`gzh_cover.py`) | `formats/gzh-cover.md` | 900×383 + 383×383 默认无缝合一图；次条大字方图 |
| 名片 90×54mm | `card` | `formats/card.md` | scale 1=300dpi；7pt 可读底线；双面双画布 |
| A4 海报 | `a4p` | `formats/a4p.md` | scale 2=300dpi；Z 动线；禁荧光色 |
| 三折页 | `trifold` | `formats/trifold.md` | 双面双画布；折线 x=585/1169；文字禁跨折线 |
| 易拉宝 80×200cm | `rollup` | `formats/rollup.md` | scale 2=150dpi；顶底盲区；短语化 |
| PPT 页 16:9 | `slide` | `formats/ppt.md` | scale 2=2560×1440；一页一主张；多页图序列+PDF |

> 尺寸先查 `references/sizes-common.md`，查无再翻 `references/material-catalog.md`；18 个预设真相在 `scripts/scaffold.py` 的 `SIZES`。

---

## 六、常用主线脚本(全量见 `docs/scripts.md`)

```bash
S="<skill 目录>/scripts"
python $S/preflight.py
python $S/design_kit.py gradient G09 --css                                       # 渐变/色板/生图提示词卡/光学与尺寸速查(省Token)
python $S/scaffold.py <slug> --size xhs --fonts 思源宋体,思源黑体
python $S/cutout.py <图> --defringe --rim-light '#F6F1E7' --contact-shadow --trim   # 三级智能抠图+融版
python $S/imageops.py fade-edge <背景图> --sides top,left --feather 0.3            # 背景图渐隐融底
python $S/export.py --source <proj>/src --output <proj>/export/o.png --width 1080 --scale 2 --height 1440
python $S/export_fallback.py --source <proj>/src/index.html --output <proj>/export/o.png --width 1080
python $S/check_slop.py <proj>/src
python $S/check_overflow.py <proj>/src
```

**三个时间量别混**：`--max-wait` = 动画总时长(默认 15s)；`--timeout` = 进程树墙钟上限(默认 900s)；`--max-wait-budget` = 引擎 settle 预算(默认 0 不下发，防重页面静默降级，见 `docs/upstream-issues.md`)。

---

## 七、铁律(违反任何一条 = 重做)

> 铁律 1 不适用于模式 H(H5 交互页)。

1. 固定画布 + `overflow:hidden`，禁滚动依赖/`100vh`/`position:fixed`。
2. 离线渲染：HTML 零 CDN 引用；字体/vendor 一律本地引用（默认目录联接零拷贝，打包迁移用 `pack.py`）。
3. 一图一个视觉焦点、层级 ≤3 层、强调 ≤2 处、特效 ≤3 种、字体 ≤3 款。
4. 文案逐字来自用户，不编造数据与促销条款。
5. **自检仅两时机**(首版完成 / 用户要求)；**机检每次重导必跑**(`check_slop.py` + `check_overflow.py`)。
6. 动图分两模式(`references/animation.md`)：模式 P 海报循环（静态版另出有限动画终态）；模式 S 视频场景卡（五段式一次性时间轴，禁 infinite，导 MP4）。
7. **素材与生图红线**：真实产品本体/真人实拍只能用户提供；氛围/创意/插画位图有生图能力时主动生图，无能力时输出结构化生图提示词卡；爬虫图保留 `版权风险-` 前缀并在交付时提醒更换；抠图严禁商用付费 `bria-rmbg`。
8. **开工前过 Brief Gate**(`intake.md` 9 字段三态标注)，缺失 ≥1 强制补齐；仅用户明说「直接做」可跳闸并附假设清单。
9. 二维码终稿前用 `scripts/qr.py generate` 换真码（码宽 ≥ 版面宽 8%，四周留白 ≥1 模块，内嵌 logo 用 H 级纠错）。
10. 矢量工程文件(`ai_export.py`)仅用户明确要求时才导出，默认不过度交付。

---

## 八、环境配置

路径与 key 统一在 `config.json`（模板 `config.example.json`，经 `scripts/_config.py` 读取）；环境变量 `ARTBOARD_KILN_CLI` / `ARTBOARD_FFMPEG` / `ARTBOARD_STUDIO` 可临时覆盖；依赖 `pip install -r requirements.txt`；本地模型/工具部署见 `docs/setup.md`（`scripts/fetch_model.py` / `scripts/setup_kiln.py` / `scripts/setup_ffmpeg.py`）。
