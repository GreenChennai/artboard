# artboard 纯文字海报背景与大师级渐变美学系统

> **何时读**:**无图片/纯文字海报、态度金句图、活动通知、公众号封面、发布会大字报、小红书纯干货封面**——当画面没有照片或插画，必须靠**背景美学 + 排版建筑感**撑起整个画面的高级感时（**必读**）。
> **省 Token 工作法**:24 套完整 CSS 渐变代码与配对文字 tokens 已内置在 `scripts/design_kit.py` 中，**不要把整套代码背在上下文里**——按需执行一行命令直接取用命中那 1 套即可。

---

## 一、为什么普通渐变看起来廉价？三条黄金原理

1. **拒绝直连互补色导致的「灰色死区」**：在 sRGB 空间直连互补色，中段 50% 会发灰发脏。**首选一行解法：`linear-gradient(90deg in oklch, …)`**——色相走弧线、彩度不塌(实测 `#f5c400 → #1a4fd6` 中点:sRGB (134,137,107) 灰橄榄 → `in oklch` (0,182,146) 饱满青绿)。注意黄→蓝会**经过绿**,不要绿时用 `in oklch longer hue` 走另一侧;`in oklab` 走直线,互补色中点依然发灰,**解决不了**死区。备选:走 **30°–60° 邻近色移**,或在 35%–65% 手动插入高纯度过渡色停靠点。机检 `gradient-gray-zone`(P1)。
2. **用多层径向光团（Mesh / Aurora）替代单调双色斜线**：高级背景由 **1 层底色 + 2–3 个大半径柔和 `radial-gradient` 光源团** 叠加出空气感与景深。
3. **渐变必配 3%–5% 防断层微噪点（`bg-grain`）**：消除 PNG/JPG 色带条纹（Banding）与塑料网页感，立刻拥有纸面/胶片触感。

---

## 二、24 套大师级渐变与氛围背景速查（完整 CSS 由 `design_kit.py` 直出）

```bash
python scripts/design_kit.py gradient --list          # 列出 G01–G24 + 木东经典 M01–M04
python scripts/design_kit.py gradient --mood 国风     # 按场景/色系关键词筛选
python scripts/design_kit.py gradient G09 --css       # 直出 :root tokens + 渐变 CSS + bg-grain
python scripts/design_kit.py gradient M01 --css       # 紫黄夕阳(M01–M04 木东经典预设)
```

| 系列 | 编号与名称 | 典型适用场景 |
|---|---|---|
| **A · 暖调纸感** | `G01` 晨雾杏仁 · `G02` 宣纸日光 · `G03` 奶油青提 · `G04` 玫瑰盐雾 | 小红书干货、手账、轻食、美妆、新中式暖底 |
| **B · 东方雅色** | `G05` 天青汝窑 · `G06` 远山黛雾 · `G07` 松烟墨金 · `G08` 故宫宫墙 | 茶空间、宋代美学、节气、白酒年礼、红金喜报 |
| **C · 深色发布** | `G09` 曜石冷银 · `G10` 暗夜琥珀 · `G11` 深海松石 · `G12` 碳素焦糖 | 科技发布 KV、电影展演、国际峰会、咖啡杂志（零紫蓝 AI 味） |
| **D · 年轻撞色** | `G13` 落日柑橘 · `G14` 克莱因日光 · `G15` 赤陶热浪 · `G16` 电光青柠 | 夏日饮品、设计展、潮牌快闪、市集、活力招新 |
| **E · 国际商务** | `G17` 瑞士冷纸 · `G18` 冰川微光 · `G19` 雾霾牛仔蓝 · `G20` 铂金灰雾 | 瑞士国际海报、B2B 白皮书、英文封面、工业极简 |
| **F · 极光流体** | `G21` 粉橘晨曦极光 · `G22` 翡翠暖金流光 · `G23` 丝绸酒红暗光 · `G24` 微光棱镜白 | 高点赞小红书纯字、年度复盘、晚宴、创意工作室 |
| **M · 木东经典** | `M01` 紫黄夕阳 · `M02` 蓝橙时刻 · `M03` 粉紫微光 · `M04` 青柠清晨 | 感知渐变实验室同源配色、柔和过渡、晨昏氛围 |

> 每套配方均已预设/自动配对通过 WCAG 4.5:1 对比度的 `--c-ink` / `--c-muted` / `--c-accent`，无需手动试色。

---

## 三、纯文字海报如何用背景撑起整张画面？6 种高审美骨架

1. **Mesh 渐变 + 超大单字/年份水印底**：背景层叠 1 个超大汉字或年份（`opacity: 0.06–0.10`，出血裁切），再叠清晰主标。
2. **建筑 1px 网格细线**：用 `1px solid rgba(ink, 0.12)` 画出顶栏、底栏与中轴坐标线，纯字立刻像画廊展签。
3. **聚光灯聚焦（Spotlight）**：深色背景（`G09`/`G10`/`G11`）把径向高光精准对准主标或核心数字背后。
4. **色块切分（Split Color-Block）**：上部 65% 深色渐变放大字，下部 35% 暖白纸块放时间/地点/二维码。
5. **单张磨砂玻璃核心卡**：丰富渐变底上只放 **1 张**高质感毛玻璃卡（`backdrop-filter: blur(20px)` + 1px 亮边框），绝不铺卡片墙。
6. **对角光带 + 35mm 噪点**：暗底叠斜向柔和光束 + `bg-grain` 颗粒，电影海报感拉满。

## 四、感知渐变引擎工作流(`scripts/gradient_engine.py`)

当 sRGB/OKLCH 直插仍不够细腻，或需要输出 SVG / PNG、从照片取色、给照片重新染色时，用感知引擎;一切输出为单行 JSON(错误同样 JSON + 非零退出码)。

- **颜色空间与色相路线**:`--space oklch|lch|lchuv|okhsl|okhsv|hsl|hsv|srgb` 决定插值空间;`--route short|long|increasing|decreasing` 决定色相绕行方向(互补色走 `long` 避开灰区);`--easing` 可选 `smoothstep`/`smootherstep`/`ease-in`/`ease-out`。
- **均匀感知亮度**:`--uniform-lightness`(默认开)在每段按 WCAG 相对亮度 → CIE L* 线性插值并反解通道，渐变更通透明亮;端点色标精确保留，重复位置即硬停靠，`rgba()` 色标支持透明淡出遮罩。
- **跨引擎密集烘焙**:引擎把渐变烘焙成密集 sRGB 色标(CSS 默认 64 / PNG 257，`--samples` 可调)，CSS 显式 `in srgb`、SVG 原生 `<linearGradient>/<radialGradient>`(conic/mesh 内嵌 PNG)、PNG 走 65536 级 LUT + 可选 Bayer 抖动，保证 Kiln / Chromium / SVG / PDF 渲染一致。`design_kit.py gradient` 也支持 `--bake` / `--stops` / `--space` / `--route` / `--uniform-lightness` 直通。
- **形状**:`linear`、`radial`(farthest-corner 椭圆)、`conic`、`mesh`(多光团极光流体背景);`--angle`、`--cx/--cy` 控制几何。
- **自动 WCAG tokens**:每次生成都会按密集采样点计算平均/最差对比度并自动给出 `--c-ink`、`--c-muted`、`--c-accent` 与 `min_contrast`。
- **图片取色 / 保亮度染色**:`extract --in photo.png --stops-count 5` 自动判别横/纵向并提取色标;`recolor --in photo.png --stops "..." --mode skycolor` 保留原图线性亮度只注入渐变彩度(适合天空/氛围换色)，`--mode tonal` 则按灰度映射渐变，`--scope top --feather 0.45` 支持垂直羽化。

```bash
python scripts/gradient_engine.py generate --stops "#9383CA,#F6E9BF" --space lch --route long --uniform-lightness --format css
python scripts/gradient_engine.py generate --preset M01 --shape radial --format svg --out out.svg
python scripts/gradient_engine.py presets
python scripts/gradient_engine.py extract --in photo.png --stops-count 5 --space oklch --out-css extracted.css
python scripts/gradient_engine.py recolor --in photo.png --stops "#1E4CF5,#F6E9BF" --mode skycolor --strength 0.85 --out recolored.png
python scripts/design_kit.py gradient --bake --stops "#9383CA,#F6E9BF" --space lch --route short --css
```

## 本册用到的脚本

| 脚本 | 何时用 | 一行示例 |
|---|---|---|
| `design_kit.py` | 按需直出 24 套大师渐变 + 4 套木东经典预设 CSS 与配对文字 tokens;支持 `--bake` 感知烘焙 | `python scripts/design_kit.py gradient G09 --css` |
| `gradient_engine.py` | 感知渐变数学引擎:多空间插值、均匀亮度、密集烘焙 CSS/SVG/PNG、预设、图片取色与保亮度染色 | `python scripts/gradient_engine.py generate --stops "#9383CA,#F6E9BF" --space lch --route long --format css` |
