# 风格分册 · 二次元二创 / 同人谷子视觉语法（ACG Doujin & Editorial Pop）

> **何时读**：二次元角色二创海报、同人展/摊位品宣、偶像/游戏角色档案卡、谷子贩售宣发、吧唧/镭射票/色纸/手幅主视觉。配合 `references/formats/acg-merch.md`（实体规格与印前分色）、`references/formats/fandom-support.md`（饭圈应援物料）与 `scripts/acg_craft.py` 使用。
>
> **V2.2.7 基线**：本册八大流派来自 `D:\Github\readme` 全量 72 份素材（去重后 71 张独立样本）的逐张拆解与同类项归并。样本只提供**可迁移的语法证据**，不提供可照抄的版式；所有装饰必须从当前角色的 IP 设定重新推导。

---

## 0. 一页速查：先选流派，再定工艺

| 流派 | 识别一句话 | 主色纪律 | 字体骨架 | 首选工艺 / 工具 |
|---|---|---|---|---|
| **A 新艺术星月卷草双态** | 中轴拱窗、12 月相、八芒星盘、昼紫白/夜靛金 | 70 底 + 20 金线 + 10 点缀 | 新艺术衬线 + 手写英文 | `nouveau-frame`、`svg sparkles`、`holo prism`、`spot-plates` |
| **B 甜系异形邮票票根** | 齿孔、7:3 副券、双格拍立得、双层泡泡字 | 70 奶白/粉 + 20 薄荷/丁香 + 10 可可 | 圆润泡泡体 + 等宽小字 | `ticket-die stamp/scallop`、`sticker`、`svg halftone` |
| **C 次世代拟物 UI 电子设备** | 微倾设备框、快门/播放器/CD 槽、雾白樱粉薄荷 | 70 冷白 + 20 设备灰 + 10 荧光 | 压缩黑体 + 8–10px 等宽 | HTML/CSS、`badge-mockup`、`holo glitter` |
| **D 酸性机能斜切** | 白微网格、克莱因蓝大斜杠、荧光绿整圈描边 | 70 白 + 20 克莱因蓝 + 10 酸绿 | 压缩瑞士黑体、紧字距 | CSS `clip-path`、`dither-fx crt-slice`、`holo prism` |
| **E CG 剪贴蒙版时尚杂志** | 巨幅窄体字墙内嵌眼神特写、花体横贯、前景破框 | 75–85 纯白 + 1 CG 主色 + 黑字 | 超窄体 + Didot/花体 | `cutout`、CSS `background-clip:text`、`sticker --echo-out` |
| **F P5 战斗指令撕裂漫画** | 黑白网点、荧光紫闪电、撕纸瞳孔、尖角指令签 | 70 黑白 + 20 网点 + 10 荧光紫 | 重斜压缩体 + 剪报拼字 | `dither-fx halftone`、`svg sunburst`、`sticker --halftone-shadow` |
| **G Y2K Win98 像素窗口** | 98 窗口 chrome、像素底座、8-bit 粉蓝字、浏览器明信片 | 70 银灰/白 + 20 粉蓝 + 10 强调 | 像素字体、12px 整数倍 | `dither-fx bayer1bit`、`svg`、`badge-mockup` |
| **H 1-bit Bayer / 三色丝网** | 2–3 色、4×4 有序抖动、粗网点、套印错位 | 70 纸白 + 20 墨色 + 10 第二墨 | 衬线/位图字、零渐变 | `dither-fx bayer1bit/halftone` |

**选型纪律**：一张画面只允许一个主流派。可以借用相邻流派的**一个**工艺细节（例如新艺术骨架 + 1-bit 抖动底纹），但不得把两套完整版式语法叠在同一张画布上。

---

## 1. 五条不变式（所有流派共用）

### 1.1 70 / 20 / 10 亮彩控制

- **70–80% 画幅**保持冷静、透气、低彩度：冷白、珠光灰、暖米白、单色柔和粉彩。
- **15–25%** 交给角色原画与主视觉容器。
- **5–10%** 才是高饱和点缀色（异瞳、宝石、应援色、荧光描边）。
- 严禁把 3 种以上 100% 饱和色与重黑框同时轰炸整张画面；高饱和只做「针尖」，不做「墙纸」。

### 1.2 无黑框触感材质（Borderless Tactile Materiality）

- 抛弃网页新粗野主义的粗黑描边（`3px solid`）与实心硬偏移投影（`7px 7px 0`）。
- 优先使用：哑光瓷白、磨砂半透亚克力、珠光柔纸、精细 1px 建筑/星图线框 + 多层柔和弥散投影。
- 需要边界时，用**材质边界**（纸边、膜边、亚克力切边、烫金线）而不是黑色描边。

### 1.3 单一雕塑级视觉锚点 + 大胆人物尺度

- 每张海报只立**一个**雕塑级核心容器或结构：建筑拱窗、倾斜透明亚克力砖、巨幅 CG 蒙版字墙、登车票骨架、电子设备框。
- 人物以 **3/4 大半身出血**或**近景大脸特写**主动破框穿插；不要把中号人物僵硬摆在正中、再在四角贴满互不相关的方形小组件。
- 破框幅度：头部/发梢越出容器 8–15% 容器高度；前景饰物越出 5–10%。

### 1.4 高阶字效取代笨重三道黑描边

禁用 2010 年页游风「黑/白/黑」三道粗描边卡通字。按场景选择四类高阶字效（详见 §3）：

1. **图字蒙版（CG-Masked Display）**：巨幅窄体无衬线内嵌高光 CG 特写 + 细飘逸花体交错。
2. **零描边分体双色 / 衬线混排**：极紧字距几何体或优雅衬线靠明暗/双色对比立住，不靠黑边硬抠。
3. **无黑边珠光渐变手写体**：仅白晕内发光 + 同色弥散软影。
4. **单色柔边糖果字（仅限吧唧/Q 版）**：圆润胖体 + 柔和粉彩填色 + 纯白内晕 + **同色系低饱和外描边**。

### 1.5 世界观内文案与画廊级微排版

- 彻底清除 `ARTBOARD V2.2`、`UNIT // GM-04`、`图生图主视觉` 等开发者元文案。
- 全部使用符合角色世界观的设定语、星图/坐标/曲目/票务编号与干净画廊落款。
- 微排版三件套：1px 刻度线、双语字阶（中文主 + 英文小字）、精准对齐的编号/坐标；不靠堆框制造丰富感。

---

## 2. 八大二次元/二游视觉流派语法

### A. 新艺术星月卷草双态（Art Nouveau Astral Dual-State）

**样本证据**：`昔日的预言者` 全套（总览长图、6.5×10 拍立得、10×14 明信片、58mm 吧唧 + 方形背卡、14×21 色纸），昼/夜两套镜像配色。

**构图骨架**

| 部位 | 规则 |
|---|---|
| 中轴 | 严格左右对称；允许人物发梢/披风轻微不对称破框 |
| 拱窗 | 占画幅宽 60–68%、高 58–66%；拱顶圆心在画幅上 1/4 处 |
| 外框 | 双线内凹角框：外线 2.2px、内线 1.1px，间距 9–11px，边距 4–6% |
| 星盘 | 八芒星 + 5 层同心环 + 24 道细射线；12 月相沿 84% 半径排布 |
| 卷草 | 上下月桂/藤蔓对称弧线，线宽 1.8–2.4px，只走外圈，不压脸 |
| 信息带 | 底部 18–22% 留给规格/工艺/价格胶囊，字号 8–10pt |

**双态配色**

- **昼态**：底 `#F3EFF8` / `#E9DFF3`，珠光白 `#FBF8FF`，香槟金 `#C9A227`，冰蓝 `#A6C5DF`。
- **夜态**：底 `#13203F` / `#1A2652`，香槟金 `#DFBD75`，冰蓝 `#A6C5DF`，少量绯红 `#B4475A`。
- 金线覆盖率控制在 12–18%；超过 25% 会从「新艺术」滑向「土豪金」。

**字体**

- 主标：Didot / EB Garamond / NotoSerifSC，字距 `-10` 至 `-20`（1/1000 em）。
- 小标与坐标：全大写衬线，字距 `+80` 至 `+160`，字号 8–10pt。
- 手写英文只做副标，不承担长句；一行不超过 14 个字符。

**工具锚点**

```bash
python scripts/acg_craft.py nouveau-frame --kind tarot-compass \
  --width 1252 --height 1724 --bg "#13203F" --accent "#DFBD75" \
  --sub-accent "#A6C5DF" --out pc_back.svg

python scripts/acg_craft.py nouveau-frame --kind arch-card \
  --width 839 --height 1252 --bg "#F3EFF8" --accent "#C9A227" \
  --sub-accent "#A6C5DF" --out polaroid_front.svg

python scripts/acg_craft.py svg --kind sparkles --width 874 --height 2528 \
  --count 36 --exclude-r 0.46 --c1 "#DFBD75" --c2 "#A6C5DF" --seed 7 \
  --out astral_sparkles.svg
```

**失败样例**：金色满铺 + 纯黑底；直接复刻某套塔罗牌的 12 月相排列；月相直径小于 4mm 导致印刷糊成一圈。

---

### B. 甜系异形邮票票根（Sweet Die-Cut Stamp Ticket）

**样本证据**：`镭射票/0ad9e14b...HSGHmd.webp`（7:3 撕裂缺口 + UI 规则表单 + 双格拍立得 + 双层泡泡花体）、`1797142540725_d.jpg`（Galgame 窗口 + 气泡渐变标 + 真实白墨/UV 分色层）。

**构图骨架**

- 载体：70×210mm 或 210×70mm（1:3），齿孔/缺口见 `references/formats/acg-merch.md`。
- **上 68–72%**：画窗或双格拍立得（每格 1:1 或 4:5），格间距 4–6mm。
- **下 28–32%**：副券区，3–5 行 UI 规则表（field/value 两列），底部细条码。
- 分界线：半圆缺口半径 4–5mm；缺口中心距上下边 ≥10mm；虚线距缺口 ≥3mm。
- 邮票齿孔：半径 1.5–2.5mm，节距 5–7mm，只打短边或四边，不打在文字上。

**色彩**

- 奶白 `#F6E7D8`、樱花粉 `#F3B6C8`、薄荷 `#BFE3D0`、丁香 `#D9C8F0`、可可 `#5B3A2E`。
- 70% 奶白/浅粉底，20% 薄荷/丁香块面，10% 可可文字与细线。

**字体**

- 主标：圆润泡泡体或胖圆黑，双层结构 = 纯白内晕 + 同色系外描边；外描边禁止纯黑。
- 副标：手写花体，沿 `<textPath>` 弧线排布，弧半径 = 文字宽度 × 1.2–1.5。
- 信息：等宽小字 8–10px，字距 `+60` 至 `+120`，模拟票务打印。

**工具锚点**

```bash
python scripts/acg_craft.py ticket-die --kind stamp \
  --width 2528 --height 874 --split 0.72 --stroke "#D4A753" --fill none \
  --out die_ticket_h.svg

python scripts/acg_craft.py ticket-die --kind scallop \
  --width 874 --height 2528 --split 0.72 --stroke "#D4A753" --fill none \
  --out die_ticket_v.svg

python scripts/acg_craft.py sticker --in hero.png --out hero_sticker.png \
  --inner-color "#F3B6C8" --inner-px 6 --outer-color "#FFFFFF" --outer-px 13 \
  --shadow-color "#5B3A2E" --shadow-dx 8 --shadow-dy 12 --halftone-shadow
```

**失败样例**：齿孔半径 <1mm（模切刀做不出）；半圆缺口压在副券文字上；泡泡字用「黑/白/黑」三道边。

---

### C. 次世代拟物 UI 电子设备（Next-Gen Skeuomorphic Device UI）

**样本证据**：`海报 (1).jpg`（《绝区零》Aria 微倾科技拍立得 + 快门键 + 音乐播放器 + CD 槽 + 荧光涂鸦猫耳）、`cfe74524...bnKQYQ.webp`（漫展摊宣的标准化单品卡）。

**构图骨架**

- **一个**设备作为唯一锚点：微倾 3–6°、占画幅 55–65%；屏幕内容承载角色/主视觉。
- 设备外再放 4–6 枚半透明 UI chip（曲目、时间、电量、编号、摊位号），chip 不抢脸。
- 阴影：24–48px 弥散软影，`y` 偏移 8–14px；设备边缘 1px 高光 + 2–3mm 亚克力厚边折射。
- 背景保持 60% 以上负空间，允许极淡雾面渐变与 1 层细网点。

**色彩**

- 雾白 `#F2F4F6`、樱粉 `#F7C9D9`、薄荷 `#BFE8DD`、设备灰 `#D9DEE4`。
- 只允许 1 枚荧光强调色（荧光青 `#7EF2E8` 或荧光粉 `#FF8FC7`），面积 <8%。

**字体**

- 设备 UI：等宽/像素小字 8–10px，字距 `+40` 至 `+80`。
- 主标：压缩黑体或圆角科技体，字高比 6:2:1；主标可轻微 `scaleY(1.05)`。

**工具锚点**

```bash
python scripts/acg_craft.py badge-mockup --in device_art.png --out device_3d.png \
  --size 1100 --glitter 0.18 --seed 17

python scripts/acg_craft.py holo --kind glitter --width 1600 --height 1000 \
  --seed 42 --out device_glitter.png
```

**失败样例**：同屏堆 3 台以上设备；UI 里写乱码假英文；给设备加 3px 黑边。

---

### D. 酸性机能斜切（Acid Techwear Slash）

**样本证据**：`海报 (2).jpg`（《PJSK》草薙宁宁：白微网格 + 克莱因蓝大斜杠 + 荧光绿整圈描边 + 压缩瑞士黑体 + 模块化卡）、`1ShwIIib...jpg`（CRT 扫描线 + 青色 HUD 选框局部热成像）。

**构图骨架**

- 底色：纯白或 `#F7F7F5`，叠 8–12px 微网格，透明度 4–6%。
- 斜切：30–45° 大色块，从画面一侧切入，占 25–40%；切边保持 1 条直线，不做过多的锯齿。
- 人物：抠图半身，沿斜切边破框；身后压 1 层巨幅压缩字，字高 120–180% 人物高度。
- 模块化卡：2–4 枚，直角或 2px 圆角，仅用 1px 线框 + 色块，不用黑色重框。
- 描边：酸性荧光只描**主标或人物外轮廓**其中一处，不整页通描。

**色彩**

- 白 70%、克莱因蓝 `#002FA7` 20%、酸绿 `#C6FF00` 8%、黑 2%。
- 需要第二种酸色时，只允许作为 1 个小面积标签（<3%），不得与酸绿等面积对撞。

**字体**

- 压缩 grotesque（Archivo Black / 类似 Druk 的窄体重黑），全大写，字距 `-30` 至 `-60`。
- `transform: scaleY(1.08–1.15)`；行高 0.88–0.94。
- 小字用等宽体，字距 `+80`，字号不低于 10px。

**工具锚点**

```bash
python scripts/acg_craft.py dither-fx --in hero.png --kind crt-slice \
  --pixel-size 3 --seed 9 --out hero_crt.png

python scripts/acg_craft.py holo --kind prism --width 1200 --height 800 \
  --seed 42 --out slash_prism.png
```

**失败样例**：同屏 3 种酸色；每个元素都描边；8px 以下正文；斜切边做成手绘波浪。

---

### E. CG 剪贴蒙版时尚杂志（CG Masked Editorial）

**样本证据**：`海报 (3).jpg`（《鸣潮》Denia：纯白底 + 巨幅窄体 CG 眼神剪贴蒙版 + 花体横贯 + 前景破框双描边 + 极简资料栏）、`海报 (4).jpg`（初音未来赛博先锋杂志）、`海报 (5).jpg`（普莉希拉时尚杂志拼接）。

**构图骨架**

- 纯白/近白占 75–85%；字墙占画幅宽 60–80%，可上下出血。
- 字墙内部填充：角色眼部/发丝/高光特写 1:1 裁切，`background-clip: text`；特写分辨率不低于字墙像素尺寸的 1.5 倍。
- 花体横贯：一行细花体从字墙前/后穿过，形成 Z 轴；不与主标争字号。
- 前景破框：人物肩/手/发梢越出字墙 5–10%，加 2–4px 双色描边（内白外主色），不加黑边。
- 资料栏：右或左下角 8–9pt 三行以内；1 枚小尺寸圆角特写窗（宽 18–24%）。

**色彩**

- 白 + 1 枚 CG 主色（从角色瞳色/发色提取）+ 黑字；点缀色面积 <10%。
- 允许 1 层 4–6% 灰阶重影，制造印刷套准感；不允许彩虹渐变铺底。

**字体**

- 字墙：超窄体无衬线（`font-stretch: condensed` 或窄体字库），字距 `-20` 至 `-40`。
- 花体：Didot Italic / EB Garamond Italic / 手写英文，字距 `0` 至 `+20`。
- 资料栏：无衬线 8–9pt，字距 `+120` 至 `+160`。

**工具锚点**

```bash
python scripts/acg_craft.py cutout --in raw.png --out hero.png \
  --tol 16 --sat-tol 14 --split-islands stars --trim

python scripts/acg_craft.py sticker --in hero.png --out hero_echo.png \
  --inner-px 0 --outer-px 0 --echo-out hero_echo_layer.png \
  --echo-color "#9F88CD" --echo-opacity 0.28
```

**失败样例**：用低清全身图做字墙蒙版；字墙内部什么也看不清；白底上再堆 5 个装饰框。

---

### F. P5 战斗指令撕裂漫画（P5 Battle-Command Tear）

**样本证据**：`海报 (6).jpg`（Mori Calliope：黑白网点 + 荧光紫闪电 + 撕纸瞳孔裂口 + 6 枚尖角指令签 + 剪报勒索信名字）。

**构图骨架**

- 对角线构图：主视觉沿 30–45° 轴排布；人物脸部占 45–55%。
- 网点：45–65 lpi 等效粗网点，只压在暗部/背景，不压五官。
- 撕裂：2–4 处撕纸边，露出底色或第二张纸；撕口边缘 1–2px 白边。
- 指令签：5–7 枚尖角/斜切标签，扇形散开；每枚只放 1 个短词（2–6 字）。
- 名字：剪报拼字/勒索信风格，字块旋转 `-8°` 至 `+8°`，高低错落 2–6px。

**色彩**

- 黑白 70%、网点 20%、荧光紫 `#B026FF` 或荧光品红 `#FF2E88` 10%。
- 荧光色只用于闪电、描边、1–2 枚标签；严禁铺在脸上。

**字体**

- 主标：重斜压缩体，全大写，字距 `-20` 至 `-40`；可加 2–3px 单色偏移。
- 标签：粗黑/剪报体，字号 12–18px，字距 `0`。
- 网点底上的文字必须加 2–4px 纯白/纯黑衬底，保证可读。

**工具锚点**

```bash
python scripts/acg_craft.py dither-fx --in art.png --kind halftone \
  --pixel-size 5 --fg "#2B2B2B" --bg "#F5F5F5" --out art_halftone.png

python scripts/acg_craft.py svg --kind sunburst --width 1000 --height 1000 \
  --cx 0.5 --cy 0.45 --rays 24 --c1 "#111111" --c2 "#2B2B2B" --out p5_burst.svg

python scripts/acg_craft.py sticker --in hero.png --out hero_p5.png \
  --inner-color "#B026FF" --inner-px 4 --outer-color "#FFFFFF" --outer-px 8 \
  --shadow-color "#000000" --shadow-dx 10 --shadow-dy 10 --halftone-shadow
```

**失败样例**：直接复刻 P5 的菜单布局与角色站位；荧光紫压满整张脸；指令签超过 9 枚。

---

### G. Y2K Win98 像素窗口（Y2K Win98 Pixel Window）

**样本证据**：`8bef6f52...BZfZEY.png`（初音未来 Y2K Win98 窗口全套谷子宣图：双吧唧/学生证/像素底座立牌/浏览器明信片 + 8-bit 粉蓝像素字）。

**构图骨架**

- 主容器：Win98 窗口，占画幅 60–75%；标题栏高 24–28px，菜单栏 16–20px，边框 1–2px 双色 bevel。
- 窗口内：角色立绘/商品图；窗口外：像素图标、CD、软盘、鼠标指针、滚动条作为 2–4 枚小配件。
- 像素底座：立牌/吧唧放在 2–3 层阶梯像素台上，台阶高 8–12px。
- 扫描线：3px 周期，透明度 6–10%；可叠 1 层极淡 CRT 色差。

**色彩**

- 银灰 `#C0C0C0` / 白 `#FFFFFF` 70%、粉 `#FF9EC4` / 蓝 `#7EC8FF` 20%、强调色 10%。
- 阴影只用 2 色硬边（`#808080` / `#FFFFFF`），不用现代弥散阴影。

**字体**

- 像素字体（Zpix / Fusion Pixel / 同类 12px 点阵），字号必须为 12px 整数倍；关闭抗锯齿。
- 字距 `0`；不使用 `font-weight: 700` 伪粗体，改用字体自带粗体或 1px 偏移。
- 中文与英文可混排，但一行内只允许 1 套像素字。

**工具锚点**

```bash
python scripts/acg_craft.py dither-fx --in art.png --kind bayer1bit \
  --pixel-size 3 --fg "#FF9EC4" --bg "#1B1B2F" --seed 9 --out art_y2k.png

python scripts/acg_craft.py badge-mockup --in badge_flat.png --out badge_y2k.png \
  --size 720 --glitter 0.22 --seed 17
```

**失败样例**：像素字上做高斯模糊；混用 2 套以上像素字；给窗口加现代圆角与毛玻璃。

---

### H. 1-bit Bayer 抖动 / 三色丝网印刷（1-bit Bayer & Three-Ink Screenprint）

**样本证据**：`iXPzsMiRPE...jpg`（《Growth》1-bit Bayer 有序抖动：哑光炭黑 + 纯白 + 古典花体 × 8-bit 块状像素字）、`z7c2LzHpfc...jpg`（墨绿/砖红/炭黑三色丝网 + 套印错位 + 等轴测跳棋骰子破框）、`Op8aatYbp5...jpg`（Riso 粗圆点 Halftone）、`kygQPSju8T...jpg`（迷幻欧普 Riso 喷砂颗粒）。

**构图骨架**

- 2 色（纸白 + 墨黑）或 3 色（纸白 + 墨绿 + 砖红）；第 4 色只允许作为极小面积套印叠色。
- 4×4 Bayer 矩阵做有序抖动；`pixel-size` 2–4px；大图可到 5px。
- 粗网点 25–40 lpi 等效；网点角度：黑 45°、第二墨 75°、第三墨 15°。
- 套印错位 0.5–1.5mm；错位方向统一，不可每层随机。
- 纸纹：纤维麻纸/粗面白卡；可叠 1 层 4–8% 噪点与干笔飞白。

**色彩**

- 炭黑 `#2B2B2B`、纸白 `#F5F5F5`、墨绿 `#1F4D3A`、砖红 `#A6402D`。
- 70% 纸白、20% 主墨、10% 第二墨；禁止四色渐变与照片级肤色。

**字体**

- 衬线/古典花体与位图字并置时，两者字号差至少 4 倍，形成「古典 × 8-bit」冲突。
- 零渐变、零发光；字距 `0` 至 `+20`；小字不小于 9px。

**工具锚点**

```bash
python scripts/acg_craft.py dither-fx --in art.png --kind bayer1bit \
  --pixel-size 4 --fg "#F5F5F5" --bg "#2B2B2B" --seed 9 --out art_1bit.png

python scripts/acg_craft.py dither-fx --in art.png --kind halftone \
  --pixel-size 6 --fg "#1F4D3A" --bg "#F5F5F5" --out art_riso.png
```

**失败样例**：用 CMYK 平滑渐变冒充丝网；套印完全对齐（失去版画手感）；4 色以上还想叫「三色丝网」。

---

## 3. 日系标题字效改造法则

### 3.1 底座字改造六步

1. **选骨架**：粗宋、黑体或圆体；字面率控制在 85–95%，不要把字面拉满。
2. **转曲**：标题必须转曲/轮廓化后再变形，避免字体缺失与伪粗体。
3. **比例改造**：纵向拉伸 `1.05–1.15`，横向压缩 `0.92–0.98`；日系标题常见「瘦高 + 紧排」。
4. **双描边**：内白边 `0.6–1.2mm`（约字高 4–6%），外色边 `0.3–0.8mm`，外色用主色/应援色，**禁止纯黑**。
5. **偏移副本**：复制 1 层，偏移 `2–4mm`，填第二色，透明度 100% 或 55–65%；形成印刷错位感。
6. **弧形/压底**：弧形用 `<textPath>`，半径 = 文字宽度 × `1.2–1.8`；压底膨胀字放大到 `120–160%`，透明度 8–15%，置于人物之后。

### 3.2 字距与跳率

| 层级 | 字号（1080 宽画布） | 字距（1/1000 em） | 行高 | 说明 |
|---|---:|---:|---:|---|
| 主标 | 96–180px | `-20` 至 `-50` | 0.88–0.96 | 紧排，允许字与字轻微接触 |
| 副标 | 32–56px | `+20` 至 `+60` | 1.05–1.15 | 与主标形成 3–5 倍字号差 |
| 信息 | 12–18px | `+80` 至 `+160` | 1.5–1.7 | 双语/编号/规格 |
| 微字 | 8–10px | `+120` 至 `+200` | 1.4–1.6 | 票务/坐标/落款，最小不低于 8px |

**跳率法则**

- 主标 : 副标 : 信息 = `8 : 3 : 1` 或 `6 : 2 : 1`；不要出现 1.5 倍这种「不上不下」的层级。
- 同一行内可做「跳字」：字号在 `100% / 72% / 130%` 三档间交替，最多连续 2 次跳变，第 3 次必须回到 100%。
- 中英混排时，英文小字高度约为中文主字高度的 `32–38%`，基线对齐，不独立成行。

### 3.3 四类可执行字效

**（1）双描边（内白外色）**

```css
.title {
  font-synthesis: none;
  -webkit-text-stroke: 3px #ffffff;
  paint-order: stroke fill;
  text-shadow: 0 0 0 #8b90e0, 0 4px 14px rgba(26, 38, 82, .28);
}
```

- 描边总宽不超过字高的 6%；内白边与外色边比例约 `1.6 : 1`。

**（2）偏移叠字（错版感）**

```css
.title { text-shadow: 3px 3px 0 #b8cbff, 6px 6px 0 rgba(139, 144, 224, .35); }
```

- 偏移量 2–4mm；第二层透明度 35–65%；不要四向全描。

**（3）剪贴蒙版（图字）**

```css
.mask-type {
  background: url("hero_eye.jpg") center / cover;
  -webkit-background-clip: text;
  background-clip: text;
  color: transparent;
  font-stretch: condensed;
  letter-spacing: -.02em;
}
```

- 底图分辨率 ≥ 字墙像素尺寸的 1.5 倍；蒙版内必须保留可辨识的眼睛/高光。

**（4）压底膨胀字**

```css
.back-type {
  font-size: clamp(160px, 22vw, 280px);
  color: transparent;
  -webkit-text-stroke: 1.5px rgba(255, 255, 255, .55);
  opacity: .12;
}
```

- 只做 1 层；不要与主标同字号、同位置硬叠。

### 3.4 字效禁则

- 禁止「黑/白/黑」三道粗描边；禁止纯黑外描边。
- 禁止 `font-weight: 700` 伪造粗体；根容器必须 `font-synthesis: none;`，单字重显式写 `400`。
- 描边宽度不得超过字高的 6%；小字（<14px）不做描边，改用衬底色块。
- 小字不做负字距；中文负字距低于 `-30` 会出现粘连。
- 一张画面最多 2 套字体家族（1 套主标 + 1 套信息），第 3 套只能是 1 行手写签名。
- 文字不得压在人物发丝、飘带、网点密集区上；必须加 2–4px 纯白/纯黑衬底或柔和内发光。

---

## 4. IP 原生母题推导法

动笔前先填完这张四行「母题推导卡」，所有装饰、容器、微图形与排版纹理都只能从这四行里生长出来：

| 维度 | 推导问题 | 示例（星辉异瞳猫耳使魔） |
|---|---|---|
| **1. 核心容器隐喻** | 最贴合角色世界观的「物理载体」是什么？ | 天文台拱窗 / 透明棱镜亚克力砖 / 星轨列车登车票 / 珠宝级收藏背卡 |
| **2. 线稿纹样库** | 角色服饰或背景里有哪些几何特征可提炼成 1–2px 细线？ | 星盘轨道环、赤经/赤纬刻度、四角星棱镜菱形、双轨道交点 |
| **3. 双焦点色彩锚** | 从瞳色/宝石/发梢提取哪 1–2 枚微点缀色？ | 绯红右瞳 `#E24A78` + 琥珀左瞳 `#E89C32`（仅作小面积宝石/坐标） |
| **4. 材质与光线语言** | 画面最迷人的光学现象是什么？ | 棱镜色散光束、亚克力厚边折光、星幻细闪镀膜、柔和漫射画廊光 |

**使用纪律**

- 四行必须全部来自当前角色，不能从参考图直接搬。
- 第 2 行的纹样至少产出 3 个可复用 SVG 母题（环、星、刻度、结、徽章），后续所有装饰从这 3 个母题变形。
- 第 3 行只允许 1–2 枚色；第 3 枚以上必须删掉。

---

## 5. 人物抠图、细节精修与防粗糙自检

1. **精准白底抠图**：严禁全局色键（误抠白袜/荷叶边/袖口）或单次外围 floodfill（遗留手臂/发卷间闭合白洞）。必须用 `scripts/acg_craft.py cutout`：它按四角背景中位数 + 连通域只删「触边背景」，再用暗线环检测清理内部闭合白洞。
2. **浮空装饰拆分**：四角星、光点、飘带等与主体不相连的元素，用 `--split-islands` 单独导出，便于在版式中独立调 Z 轴与工艺；需要从主体删除时加 `--remove-islands`。
3. **柔边**：外轮廓默认 4–6px 干净纯白柔和边；街头波普/酸性风才用单色亮边。禁止重黑描边。
4. **文字与立绘避让**：杂志小传、坐标、主标题落点必须避开人物发丝与飘带尾端；正文不得压在杂乱彩色插画纹理上。
5. **细节丰度来源**：真正的「丰富好看」来自多层次微细节——1px 刻度线与坐标标尺、折射光带、纸纹/丝带阴影、精准对齐的双语字阶、角色专属纹章 SVG——而不是往四角堆 5 个黑框小组件。
6. **物理一致性**：同一画面只允许一个主光源方向；所有投影、高光、烫金反射方向一致；亚克力厚边折射与纸面哑光不能同时出现在同一材质上。

---

## 6. 反抄袭红线（Anti-Cloning Checklist）

读完任何参考图后，只抽象其**空间层级、光影质感、留白比例与字图关系**，禁止复制以下属于特定参考图的表层结构：

- 不可直接照抄别人的「顶部灰阶眼条 + 红方块 + 右下色块」组合。
- 不可照抄特定作品的「左栏 4 图标 + 拍立得快门 + 半露 CD 套」设备布局。
- 不可照抄「手账活页环 + 彩虹云朵 + 黄色五角星 + `Design` 顶标」的拼贴组合。
- 不可照抄 P5 的菜单指令布局、角色站位与红黑配色比例。
- 不可照抄某套塔罗牌的月相排列、星盘刻度与牌面构图。
- 不可把参考图的角色、Logo、签名、摊位号原样搬入成品。

**每次动笔前必须完成的三个动作**

1. 写下当前角色的 3 个 IP 原生母题（§4）。
2. 写下本张画面的 1 个主流派 + 1 个借用的工艺细节（§0）。
3. 写下 3 条「我绝对不会照抄参考图的地方」，写完再开始排版。

---

## 7. 工具索引（本册用到的真实脚本）

| 脚本 / 子命令 | 何时用 | 一行示例 |
|---|---|---|
| `scripts/acg_craft.py cutout` | 白底立绘抠图、清内部白洞、拆分浮空装饰 | `python scripts/acg_craft.py cutout --in raw.webp --out hero.png --split-islands stars --trim` |
| `scripts/acg_craft.py sticker` | 双层模切贴纸边、彩色/网点投影、单色残影 | `python scripts/acg_craft.py sticker --in hero.png --out hero_sticker.png --inner-px 6 --outer-px 13` |
| `scripts/acg_craft.py svg` | 放射光芒、径向网点、四角星、吧唧星环 | `python scripts/acg_craft.py svg --kind sunburst --width 827 --height 827 --out burst.svg` |
| `scripts/acg_craft.py holo` | 镭射虹彩、碎玻璃全息、双闪银葱 | `python scripts/acg_craft.py holo --kind broken-glass --width 874 --height 2528 --out holo.png` |
| `scripts/acg_craft.py spot-plates` | 印前白墨黑版 + 局部烫金/UV 红版 | `python scripts/acg_craft.py spot-plates --hero hero.png --white-out w.png --foil-out f.png` |
| `scripts/acg_craft.py ticket-die` | 邮票齿孔、欧式内凹框、波浪撕口票根刀模 | `python scripts/acg_craft.py ticket-die --kind stamp --width 2528 --height 874 --out die.svg` |
| `scripts/acg_craft.py nouveau-frame` | 新艺术星月卷草、塔罗星盘、吧唧背卡 | `python scripts/acg_craft.py nouveau-frame --kind tarot-compass --out back.svg` |
| `scripts/acg_craft.py badge-mockup` | 平面吧唧转 3D 球面高光 + 双闪 + 落地柔影 | `python scripts/acg_craft.py badge-mockup --in badge.png --out badge3d.png` |
| `scripts/acg_craft.py dither-fx` | 1-bit Bayer、半调网点、CRT 赛博切片 | `python scripts/acg_craft.py dither-fx --in art.png --kind bayer1bit --out art1bit.png` |
| `scripts/cutout.py` | rembg / grabcut 通用主体抠图（非二次元白底） | `python scripts/cutout.py --help` |
| `scripts/quick_render.py` | 2× 高清导出 + DOM 溢出/伪粗体/物理穿帮检测 | `python scripts/quick_render.py --source src/index.html --output out.png --width 1080 --height 1440 --scale 2` |
| `scripts/export.py` | 300DPI 印刷位图/PDF/SVG 导出 | `python scripts/export.py --help` |
| `tools/material-viewer/viewer_server.py` | 3D 分层材质预览（闪卡/镭射/炫彩/星点/烫金） | `python tools/material-viewer/viewer_server.py --layers "<proj>/layers" --port 8765 --no-open` |

> 各子命令的权威参数以脚本 `--help` 为准；本册示例只覆盖常用参数。

---

## 8. 交付前 12 项自检

1. 是否只有一个主流派？借用细节是否 ≤1 个？
2. 70/20/10 是否成立？高饱和色面积是否 ≤10%？
3. 是否存在粗黑框、`7px 7px 0` 硬投影或三道黑描边？
4. 是否只有一个雕塑级锚点？人物是否破框 5–15%？
5. 主标/副标/信息字号是否形成 8:3:1 或 6:2:1？
6. 是否 `font-synthesis: none;`？是否有伪粗体？
7. 标题描边是否 ≤字高 6%？外描边是否为非黑色？
8. 文字是否避开脸、发丝、飘带与网点密集区？
9. 抠图是否无白边、无内部白洞、无缺失手指/发梢？
10. 所有装饰是否来自 IP 母题推导卡，而非参考图搬运？
11. 是否残留 `ARTBOARD`、`UNIT`、`图生图` 等开发者元文案？
12. 若为实体周边，是否已按 `references/formats/acg-merch.md` 的出血/安全区/专色层检查？
