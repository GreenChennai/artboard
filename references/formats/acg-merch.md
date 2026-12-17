# 物料规范 · 二次元谷子周边（吧唧 / 镭射票 / 拍立得 / 明信片 / 色纸 / 立牌）

> **何时读**：设计马口铁吧唧、1:3 镭射票/异形票根、烫色拍立得、逆向对裱明信片、亚克力双闪色纸与立牌，或制作谷子贩售宣发套图。配合 `references/styles/acg-doujin.md`（视觉语法）与 `scripts/acg_craft.py`（9 项工艺子命令）使用。
>
> **单位约定**：除特别注明外，所有尺寸为**成品毫米（mm）**；括号内为 **300DPI** 像素；出血/展开尺寸单独标注。印刷文件统一 **CMYK**，图片嵌入 ≥300DPI，文字转曲或嵌入字体。

---

## 0. 选型与尺寸总表

| 品类 | 成品尺寸 | 含出血/展开尺寸 | 300DPI 像素 | 关键安全区 | 必做工艺层 | 首选工具 |
|---|---|---|---|---|---|---|
| **58mm 圆吧唧** | Ø58 | Ø70（单边卷边 6mm） | 827×827 | 面部/文字锁 Ø50–54 | 白墨、专色/双闪 | `badge-mockup`、`svg badge-ring` |
| **75mm 大圆吧唧** | Ø75 | Ø87（单边卷边 6mm） | 1028×1028 | 面部锁 Ø68 | 白墨、专色/双闪 | 同上 |
| **吧唧方形背卡** | 70×70 / 90×90 | 76×76 / 96×96 | 898×898 / 1134×1134 | 圆形开窗 Ø58/Ø75；飞机孔 Ø5 | 烫金/专色 | `nouveau-frame badge-back` |
| **1:3 竖版镭射票** | 70×210 | 74×214 | 874×2528 | 四边 4mm；缺口距边 ≥10mm | 白墨、烫金/UV、刀模 | `ticket-die scallop`、`spot-plates` |
| **1:3 横版镭射票** | 210×70 | 214×74 | 2528×874 | 四边 4mm；缺口距边 ≥10mm | 白墨、烫金/UV、刀模 | `ticket-die stamp`、`spot-plates` |
| **烫色拍立得** | 65×100 | 71×106 | 839×1252 | 画面窗 54×62；四边 4mm | 烫金/烫银、白墨 | `nouveau-frame arch-card` |
| **逆向对裱明信片** | 100×140 | 106×146 | 1252×1724 | 四边 5mm；地址区 90×45 | 逆向UV、白墨、烫金 | `nouveau-frame tarot-compass` |
| **亚克力双闪色纸** | 140×210 | 146×216 | 1724×2551 | 四边 5mm；透明边 2–3mm | 白墨、双闪膜、镭射 | `holo broken-glass`、`cutout` |
| **亚克力立牌** | 人物 100×150 / 底座 60×40 | 四边 +3 | 1181×1772 / 709×472 | 插槽两侧 3mm 禁放细节 | 白墨、双闪膜 | `cutout`、`holo glitter` |

**共通底线**

- 核心人脸、眼睛、主标题不得进入卷边区、包边缝份、打孔区、插槽区。
- 300DPI 是照片级下限；纯色块/矢量线稿可用 600DPI 导出后降采样，但不得低于 300DPI。
- 小字（<12pt）与细线（<0.3mm）一律单色黑 K100，不用四色富黑。

---

## 1. 马口铁吧唧（58mm / 75mm）

### 1.1 尺寸、卷边与安全区

| 项目 | 58mm | 75mm |
|---|---|---|
| 成品直径 | Ø58 | Ø75 |
| 印刷展开直径 | Ø70（单边 6mm 卷边） | Ø87（单边 6mm 卷边） |
| 300DPI 画布 | 827×827 | 1028×1028 |
| 面部安全区 | Ø50–54 | Ø68 |
| 主标题基线 | 距外缘 ≥8mm | 距外缘 ≥10mm |
| 人物头部宽度 | 圆径的 38–46% | 圆径的 38–46% |
| 材料 | 马口铁 0.25–0.3mm | 马口铁 0.25–0.3mm |
| 表面 | 亮膜 / 哑膜 / 银葱双闪 / 浮雕 | 同左 |

**卷边规则**：外圈 6mm 会被铁壳卷边包住，任何文字、眼睛、手指、Logo 不得进入；允许底纹、放射线、花藤延伸进去，形成「印到边」的饱满感。

### 1.2 标准四层拆解（从下到上）

| 层 | 内容 | 占比/位置 | 关键规则 |
|---|---|---|---|
| **1 底纹** | 单色系径向渐变 + 柔和放射线 + 半调网点 | 满圆；放射中心下移 10–15% | 放射线 24–40 条，线宽 1–2px，透明度 10–18%；网点只压暗部，不压脸 |
| **2 人像** | 饱满半身/特写立绘 | 头部占圆径 38–46%；身体占下方 55–65% | 4–6px 纯白柔边 + 同色系轻薄投影；禁止重黑描边 |
| **3 贴纸字** | 弧形主标 + 小标签 | 顶部小、底部大；基线距边 8–10mm | 圆润胖体/优雅衬线；纯白内晕 + 同色系外描边；可压人物 10–15% |
| **4 前景饰** | 星盘环、晶石、丝带、专属徽章 | 外环 C 形，占 60–75% 圆周 | 线宽 2–2.5px；中心面部区 100% 留净；不得环绕成闭合黑框 |

**单色系纪律**：一枚吧唧锁定一个柔和粉彩色相（冰蓝 / 丁香 / 樱桃 / 奶杏 / 深靛金）。同套多枚可以换色相，但**头部占比、光源方向、白边宽度**必须一致，否则陈列时像不同批次。

### 1.3 外方内圆背卡联动

- 背卡尺寸：58mm 吧唧配 70×70mm；75mm 配 90×90mm；350g 白卡双面印刷。
- 圆形开窗：比吧唧成品大 0.5mm（Ø58.5 / Ø75.5），保证卡入不露白。
- 图案联动：背卡花藤/星轨必须与吧唧底纹**同圆心、同角度**；背卡图案向圆窗内延伸 3mm，被吧唧压住后形成无缝连续。
- 飞机孔：Ø5mm，位于顶边中心内 6mm；孔周 8mm 内不放关键信息。
- 昼/夜对偶：同一套坐标，只交换底色与金属色；吧唧与背卡的明暗必须同态，不能一昼一夜混搭。
- 背卡底部：款号、材质、尺寸、角色名，字号 6–8pt；不要写开发者元文案。

### 1.4 色彩与工艺

- 深色/银卡底上的人物与浅色文字，必须铺 **100% 白墨**；白墨范围比人物外轮廓外扩 0.2–0.3mm（补漏白）。
- 双闪 = 银葱底 + 局部镭射；镭射图案优先 `broken-glass`（碎玻璃）或 `star-wave`（星幻波纹），覆盖 15–30%。
- 烫金/烫银只用于外环、星盘线、主标描边；**不得覆盖眼睛、皮肤、主标题字面**。
- 亮膜饱和度高、哑膜更高级；同套系列必须统一膜种。

### 1.5 制作命令

```bash
# 1) 白底立绘抠图：保留白衣白袜，清理发卷内白洞，拆出浮空星光
python scripts/acg_craft.py cutout --in raw.png --out hero.png \
  --tol 16 --sat-tol 14 --split-islands stars --trim

# 2) 吧唧底纹：柔和放射 + 径向网点（827×827 = 70mm @300DPI）
python scripts/acg_craft.py svg --kind sunburst --width 827 --height 827 \
  --cx 0.5 --cy 0.62 --rays 32 --c1 "#EAF2FF" --c2 "#D6E4FF" --out badge_burst.svg

# 3) 外环星饰（不压脸）
python scripts/acg_craft.py svg --kind badge-ring --width 827 --height 827 \
  --c1 "#8B90E0" --c2 "#FFFFFF" --out badge_ring.svg

# 4) 双层贴纸边 + 同色系投影（内 6px 丁香、外 13px 纯白）
python scripts/acg_craft.py sticker --in hero.png --out hero_sticker.png \
  --inner-color "#8B90E0" --inner-px 6 --outer-color "#FFFFFF" --outer-px 13 \
  --shadow-color "#5B5F9E" --shadow-dx 10 --shadow-dy 14

# 5) 平面稿转 3D 球面高光 + 双闪银葱 + 落地柔影
python scripts/acg_craft.py badge-mockup --in badge_flat.png --out badge_3d.png \
  --size 900 --glitter 0.35 --seed 17
```

### 1.6 验收

- 827/1028 画布中，人脸与主标是否全部落在安全圆内？
- 卷边 6mm 内是否只有底纹，没有文字/眼睛/手指？
- 同套多枚的头部占比是否在 38–46% 区间且一致？
- 贴纸字外描边是否为同色系而非纯黑？
- `badge-mockup` 输出是否有左上高光弧、右下环境反光、银葱星点、落地软影四项？

---

## 2. 1:3 镭射票 / 异形票根

### 2.1 尺寸与刀模

| 项目 | 竖版 | 横版 |
|---|---|---|
| 成品 | 70×210 | 210×70 |
| 含出血 | 74×214 | 214×74 |
| 300DPI | 874×2528 | 2528×874 |
| 安全区 | 四边 4mm | 四边 4mm |
| 副券分界 | 距底 25–30% | 距右 20–25% |
| 半圆缺口 | 半径 4–5mm，圆心在分界线，距上下边 ≥10mm | 半径 4–5mm，圆心在分界线，距左右边 ≥10mm |
| 邮票齿孔 | 半径 1.5–2.5mm，节距 5–7mm | 同左 |

**刀模对应关系（`ticket-die`）**

- `--kind stamp`：横版票，左右短边打邮票齿孔，分界竖线在 `--split`（x 比例），上下边各一个半圆缺口。用 `2528×874`。
- `--kind scallop`：竖版票，左右长边各一个半圆缺口，分界横线在 `--split`（y 比例），并带波浪撕线。用 `874×2528`。
- `--kind concave`：欧式内凹双线框 + 四角菱形星，适合明信片/拍立得，不负责齿孔。

### 2.2 正面结构（浅色工艺面）

- 底：珠光浅底或银卡 + 角色专属细线底纹（星图/拱门/乐谱/网格），线宽 1–1.5px。
- 主视觉：角色 3/4 半身破框，头部越出画窗 8–15%；人物外轮廓 4–6px 白边。
- 票务信息：始发/终点、班次、座位、日期、6–8 位编号、细条码；字号 6–9pt。
- 副券：与正面同底，放编号、座位、一句世界观短句；撕裂线用虚线，不用粗黑实线。
- 工艺：斜向珠光镭射光带 1–2 条，透明度 8–15%；不压脸。

### 2.3 背面结构（深色氛围面 / 信息面）

- 方案 A：全出血场景原画 + 双线礼框 + 副券收藏联；适合演唱会/展览票。
- 方案 B：中心对称八芒星 + 12 月相塔罗星盘 + 规则表；适合纪念票/明信片。
- 方案 C：深靛底 + 烫金几何线 + 大字号角色名/日期；适合夜场。
- 正反关系：**浅正深背**或**白正黑背**；两面必须共享同一套边距、同一分界位置、同一缺口坐标。
- 套准：正反 ±0.5mm；对裱票 ±1mm。

### 2.4 印前专色分版（红/黑双版）

`spot-plates` 基于角色透明立绘的真实 Alpha 生成 1:1 分版图：

- **黑版（白墨遮底）**：人物剪影填黑（脚本输出 `18,18,18`，视觉上接近 K100），表示该区域铺 100% 白墨；背景保持白色，表示透出银卡/镭射卡本体。
- **红版（局部烫金 / 逆向 UV）**：朱红 `#D62828` 表示烫金/UV 区域；人物 Alpha 区域 100% 镂空，保证金属不糊脸。
- **防糊脸**：`--keepout-px 8–12`（300DPI 约 0.7–1.0mm）；眼睛、皮肤、主标题必须完全在红版之外。
- **输出定位**：脚本输出的是**像素级分版参考图/合同图**，不是可直接上机的分色 PDF。上机前必须在 Illustrator/Photoshop 中转为专色通道（`White`、`Foil Gold`、`UV Gloss`），并保持 1:1 对齐。

```bash
# 竖版 70×210mm 票：白墨黑版 + 烫金/UV 红版（人物 100% 镂空）
python scripts/acg_craft.py spot-plates --hero hero.png \
  --width 874 --height 2528 --hero-box "90,760,694,1560" \
  --keepout-px 10 --white-out plate_white.png --foil-out plate_foil.png

# 用装饰蒙版限定烫金区域（可选）
python scripts/acg_craft.py spot-plates --hero hero.png \
  --width 874 --height 2528 --deco-mask deco_foil_mask.png \
  --keepout-px 10 --white-out plate_white.png --foil-out plate_foil.png
```

脚本会输出 `hero_coverage_pct`、`foil_coverage_pct`、`hero_foil_overlap_px`；最后一项必须为 **0**，否则说明红版压到了人物。

### 2.5 条码与编号

- 条码：Code128，模块宽 ≥0.25mm，条高 8–10mm，静区 2mm；放在副券，不压分界线/缺口。
- 编号：6–8 位等宽数字，字距 `+80` 至 `+120`，字号 6–8pt；不要用花体。
- 二维码（如需）：最小 15×15mm，静区 4 模块，不放在折线/缺口 3mm 内。

### 2.6 制作命令

```bash
# 横版刀模：左右齿孔 + 竖分界 + 上下半圆缺口
python scripts/acg_craft.py ticket-die --kind stamp \
  --width 2528 --height 874 --split 0.72 --stroke "#D4A753" --fill none \
  --out die_ticket_h.svg

# 竖版刀模：左右半圆缺口 + 横分界 + 波浪撕线
python scripts/acg_craft.py ticket-die --kind scallop \
  --width 874 --height 2528 --split 0.72 --stroke "#D4A753" --fill none \
  --out die_ticket_v.svg

# 背面塔罗星盘（10×14 明信片或票背）
python scripts/acg_craft.py nouveau-frame --kind tarot-compass \
  --width 1252 --height 1724 --bg "#13203F" --accent "#DFBD75" \
  --sub-accent "#A6C5DF" --out ticket_back.svg

# 碎玻璃镭射底纹（透明 PNG，叠加在银卡上）
python scripts/acg_craft.py holo --kind broken-glass \
  --width 874 --height 2528 --seed 42 --out holo_ticket.png
```

### 2.7 验收

- 出血 74×214 / 214×74 是否齐全？四边安全 4mm 内是否无关键信息？
- 缺口半径 4–5mm、距边 ≥10mm？齿孔半径 ≥1.5mm？
- 正反分界、缺口、边距是否 1:1 对齐？套准是否 ≤0.5mm？
- `spot-plates` 的 `hero_foil_overlap_px` 是否为 0？
- 条码静区、模块宽、条高是否达标？

---

## 3. 烫色拍立得（65×100mm）

### 3.1 结构与尺寸

| 部位 | 尺寸 | 说明 |
|---|---|---|
| 成品 | 65×100 | 圆角 R2 |
| 含出血 | 71×106 | 300DPI 839×1252 |
| 画面窗 | 54×62 | 左/右 5.5mm，上 5mm，下 33mm |
| 底部题字区 | 54×28 | 烫金/烫银文字，最小字高 3mm |
| 安全区 | 四边 4mm | 题字距边 ≥5mm |

### 3.2 设计语法

- 底：深靛 `#13203F` / 浅紫白 `#F3EFF8`；可叠 45° 暗斜纹（透明度 6–10%）。
- 框：凹弧月桂金框或新艺术拱窗；线宽 2–2.4px；四角四角星。
- 人物：画面窗内半身/特写，头部占窗宽 45–55%；外轮廓 4–6px 白边。
- 题字：底部 28mm 区，烫金英文/日期/角色名；字距 `+80` 至 `+160`；一行不超过 16 字符。
- 渐变烫：昼态可用粉紫→冰蓝渐变烫印；渐变方向统一 90° 或 45°，不做过密多色渐变。

### 3.3 工艺

- 烫金/烫银最小线宽 **0.1mm**，最小字高 **3mm**，最小间隙 0.3mm；不足则改烫色块或加粗。
- 深色纸上烫金需先打白墨底，否则金属色发暗；白墨比烫金区域外扩 0.2mm。
- 拍立得纸 300g 白卡/珠光卡；边缘可做 1 色包边或留白。
- 逆向 UV 可做在题字区外围，形成哑膜/亮油对比；不压题字字面。

### 3.4 制作命令

```bash
# 新艺术拱窗框（839×1252 = 71×106mm @300DPI）
python scripts/acg_craft.py nouveau-frame --kind arch-card \
  --width 839 --height 1252 --bg "#13203F" --accent "#DFBD75" \
  --sub-accent "#A6C5DF" --out polaroid_frame.svg

# 抠图 + 白边
python scripts/acg_craft.py cutout --in raw.png --out hero.png --trim

# 双闪细闪（可选，叠在深色底上）
python scripts/acg_craft.py holo --kind glitter --width 839 --height 1252 \
  --seed 42 --out polaroid_glitter.png
```

### 3.5 验收

- 画面窗是否 54×62、上下左右边距是否准确？
- 烫金文字是否 ≥3mm 字高、线宽 ≥0.1mm、间隙 ≥0.3mm？
- 深色底烫金是否已加白墨底？
- 题字是否避开人物下巴/手部？

---

## 4. 逆向对裱明信片（100×140mm）

### 4.1 结构与尺寸

| 项目 | 尺寸 |
|---|---|
| 成品 | 100×140 |
| 含出血 | 106×146 |
| 300DPI | 1252×1724 |
| 安全区 | 四边 5mm |
| 材料 | 300g 白卡 + 300g 白卡对裱（总厚约 0.6–0.7mm） |
| 表面 | 正面哑膜 + 局部逆向 UV；背面可烫金 |

### 4.2 正面

- 拱窗占宽 78%、高 64%；拱顶圆心在上 1/4；人物头部越出拱顶 8–15%。
- 双线礼框：外线 2.2px、内线 1.1px，间距 9–11px；四角四角星。
- 底部 18–22% 放角色名/日期/一句设定语；字号 9–11pt。
- 逆向 UV：只做在花框、星轨、主标外轮廓；不压脸、不压小字。

### 4.3 背面

- 中心对称八芒星 + 5 层同心环 + 24 射线 + 12 月相；月相直径 ≥4mm。
- 左/下角放 3–5 行规则表（材质/尺寸/工艺/编号）；字号 7–9pt。
- 右上角若用于邮寄：邮票位 20×20mm，地址区 90×45mm，距边 5mm；不邮寄则放编号/条码。
- 背面底色可比正面深 2–3 个明度阶；烫金线宽 ≥0.1mm。

### 4.4 对裱与套准

- 两张 300g 对裱，纹理方向一致；对裱后裁切，四边出血 3mm 被裁掉。
- 正反套准 ±0.5mm；对裱偏移 ±1mm；裱后不得有明显卷曲。
- 逆向 UV 在哑膜上做，光泽对比最明显；UV 线宽 ≥0.3mm，最小字高 4mm。

### 4.5 制作命令

```bash
# 背面塔罗星盘（1252×1724 = 106×146mm @300DPI）
python scripts/acg_craft.py nouveau-frame --kind tarot-compass \
  --width 1252 --height 1724 --bg "#1A2652" --accent "#DFBD75" \
  --sub-accent "#A6C5DF" --out postcard_back.svg

# 正面拱窗
python scripts/acg_craft.py nouveau-frame --kind arch-card \
  --width 1252 --height 1724 --bg "#F3EFF8" --accent "#C9A227" \
  --sub-accent "#A6C5DF" --out postcard_front.svg

# 白墨/烫金分版
python scripts/acg_craft.py spot-plates --hero hero.png \
  --width 1252 --height 1724 --keepout-px 10 \
  --white-out postcard_white.png --foil-out postcard_foil.png
```

### 4.6 验收

- 正反出血、边距、圆心是否 1:1 对齐？
- 月相直径 ≥4mm？规则表字号 ≥7pt？
- UV 线宽 ≥0.3mm、字高 ≥4mm？
- 对裱后四角是否翘曲？裁切是否露白？

---

## 5. 亚克力双闪色纸（140×210mm）与立牌

### 5.1 亚克力色纸

| 项目 | 规格 |
|---|---|
| 成品 | 140×210 |
| 含出血 | 146×216 |
| 300DPI | 1724×2551 |
| 板材 | 透明亚克力 2–3mm |
| 印刷 | 背面 UV 印刷 + 白墨 + 双闪膜/镭射膜 |
| 边缘 | 2–3mm 透明边（折射光带） |
| 圆角 | R3–5 |

**设计规则**

- 画面四周留 2–3mm 透明边，不印满；这圈透明边就是亚克力的「厚边折射」，是质感来源。
- 人物/主标距透明边 ≥5mm；白墨比人物外轮廓外扩 0.2–0.3mm。
- 双闪 = 银葱 + 镭射；镭射只做背景/服饰/边框，**不压脸**；脸部区域白墨 100%，镭射 0%。
- 背面印刷要镜像排版；正反套准 ±0.5mm。
- 金属包边款：包边宽 4–6mm，包边内缩 2mm 不放关键信息。

### 5.2 亚克力立牌

- 人物牌：100×150mm；底座：60×40mm；板材 3mm。
- 插槽：宽 = 板厚 + 0.2mm（3.2mm），长 40mm；槽两侧 3mm 内不放眼睛/文字。
- 人物脚下留 8–10mm 透明插接区；底座可做双层（前片+后片）夹住。
- 双面印刷时，正面人物、背面可做剪影/花纹；两面套准 ±0.5mm。
- 出厂保护膜：交付前提醒客户撕膜；样品拍摄时保留一角保护膜作为质感证据。

### 5.3 制作命令

```bash
# 抠图（立牌/色纸共用）
python scripts/acg_craft.py cutout --in raw.png --out hero.png \
  --tol 16 --sat-tol 14 --trim

# 碎玻璃镭射底（只铺背景/边框，人物区域后续用蒙版挖掉）
python scripts/acg_craft.py holo --kind broken-glass \
  --width 1724 --height 2551 --seed 42 --out acrylic_holo.png

# 双闪细闪（低强度，避免满脸星点）
python scripts/acg_craft.py holo --kind glitter \
  --width 1724 --height 2551 --seed 42 --out acrylic_glitter.png
```

### 5.4 验收

- 四周是否有 2–3mm 透明边？关键信息是否距边 ≥5mm？
- 脸部镭射是否为 0%？白墨是否 100%？
- 立牌插槽 3.2mm、槽侧 3mm 是否净空？
- 背面是否镜像？正反套准 ≤0.5mm？

---

## 6. 印前工艺规范（权威）

### 6.1 图层与专色命名

| 图层/专色 | 命名 | 颜色/线宽 | 规则 |
|---|---|---|---|
| 底纹 | `01_BG` | CMYK | 可含 4 色 |
| 人像 | `02_HERO` | CMYK | 白边单独建层 |
| 文字 | `03_TYPE` | K100 / 专色 | 小字单色黑 |
| 前景饰 | `04_DECO` | CMYK/专色 | 与主图同套准 |
| 白墨 | `SPOT_WHITE` | 专色 `White`，100% | 叠印，不可用透明度 |
| 烫金 | `SPOT_FOIL_GOLD` | 专色 `Foil Gold`，100% | 叠印，无渐变 |
| 烫银 | `SPOT_FOIL_SILVER` | 专色 `Foil Silver`，100% | 叠印，无渐变 |
| 逆向UV | `SPOT_UV` | 专色 `UV Gloss`，100% | 叠印，线宽 ≥0.3mm |
| 刀模 | `DIE_CUT` | 100% 洋红或专色 `DieCut`，0.25pt | 叠印，无填充，最上层 |
| 辅助线 | `GUIDE` | 非印刷色 | 安全线/折线/缺口，输出前隐藏 |

**文件命名**：`项目_品类_尺寸_面_版本_日期.pdf`，例如 `Astral_58badge_front_v3_20261217.pdf`。中文名可用，但必须同时提供 ASCII 文件名，避免工厂 RIP 乱码。

### 6.2 富黑 vs 小字单色黑

- **大面积黑**（>20mm 宽，或整块背景）：富黑 `C40 M30 Y30 K100`；总墨量控制在 240–300%，不超过 320%。
- **小字**（<12pt）、**细线**（<0.3mm）、**条码**：单色黑 `C0 M0 Y0 K100`；四色黑会因套准偏差出现彩边。
- **反白小字**：底色需足够深；反白字最小字高 3mm、最小线宽 0.15mm；低于此值改印黑字或加粗。
- **黑色渐变**：从富黑到 K100 的渐变容易出现脏边；改用 K100 + 网点百分比过渡，或直接做纯色块。

### 6.3 白墨（White Ink）

- 适用：深色纸、银卡、镭射卡、亚克力、透明膜；人物肤色、浅色文字、浅色 Logo 下方必须铺白墨。
- 白墨比目标图形外扩 **0.2–0.3mm**（补漏白）；人物与背景交界处可外扩 0.3mm。
- 白墨与烫金/UV 之间留 **1–2mm 避让**，避免金属/光油压在白墨边缘产生锯齿。
- 白墨不可出现在折线、压痕线、模切刀线上；否则折/切后爆墨。
- 白墨层用 100% 专色，不用 CMYK 模拟；不要给白墨加透明度或渐变。

### 6.4 逆向 UV（Reverse UV）

- 原理：哑膜上局部印光油，形成「哑底亮纹」；适合花框、星轨、主标外轮廓。
- 最小线宽 **0.3mm**，最小字高 **4mm**，最小间隙 0.3mm；低于此值光油会糊成一片。
- 套准 ±0.3mm；UV 层与烫金层之间留 0.5mm 间隙，避免叠加工艺起泡。
- 不压脸、不压小字、不压条码；大面积 UV 会抢人物焦点，覆盖率建议 10–25%。

### 6.5 烫金 / 烫银

- 最小线宽 **0.1mm**，最小字高 **3mm**，最小间隙 **0.3mm**；低于此值改烫色块或取消。
- 烫金/烫银专色层必须 100% 实色、无渐变、无透明度、无羽化；渐变烫需分版多次烫，成本高且易错位。
- 深色纸/银卡上烫金需先打白墨底；白墨比烫金外扩 0.2mm。
- 烫金不压折线/模切线；距刀线 ≥2mm，否则烫层会裂。
- 细花体、发丝线、0.1mm 以下描边不适合烫金；改用烫色块 + 印刷细线。

### 6.6 底纹选配（方碎 / 星沙 / 水波纹）

| 底纹 | 视觉 | 覆盖率 | 适用 | 禁用 |
|---|---|---:|---|---|
| **方碎** | 方形微晶片、冷冽科技 | 8–15% | 酸性机能、赛博、Y2K、银卡 | 甜系、复古纸品 |
| **星沙** | 细密星点、柔和珠光 | 6–12% | 新艺术、塔罗、夜色、礼服 | 高密度文字区 |
| **水波纹** | 流动波纹、音乐感 | 10–18% | 演唱会、国风、水墨、流体 | 硬边几何、科技 UI |
| **碎玻璃** | 不规则虹彩切面 | 15–30% | 镭射票、亚克力、双闪吧唧 | 人脸、小字、条码 |
| **光柱** | 纵向彩虹光带 | 10–20% | 舞台、票根、长条手幅 | 横向构图的主体 |
| **星幻波纹** | 星点+波纹复合 | 12–22% | 梦幻、魔法、星空 | 极简白底 |

- 所有底纹不得覆盖眼睛、主标题字面、条码；需要覆盖时用蒙版挖空，并羽化 0.5–1mm。
- 底纹与人物之间加 1 层 5–10% 的同色柔光，避免「贴上去」的割裂感。

### 6.7 实拍打样避坑

1. **必须在 5000K 标准光源下看样**，不要在暖光/手机屏幕单独确认。
2. 先看**人脸肤色**：白墨不足会发灰/发蓝；白墨过厚会失去纸纹。
3. 再看**烫金边缘**：是否有锯齿、糊边、露底；0.1mm 线是否连续。
4. 再看**UV 光泽**：哑底亮纹是否清晰；有没有压到小字。
5. 检查**刀模/缺口**：齿孔是否通透、缺口是否圆滑、票根是否能干净撕开。
6. 检查**卷边/包边**：吧唧卷边是否露白、手幅包边是否吃字。
7. 检查**套准**：正反、专色、白墨是否偏移；小字是否有彩边。
8. 检查**耐刮/耐折**：烫金/UV 是否一刮就掉；对裱是否开胶；亚克力是否有划痕。
9. 色差：与屏幕稿对比 ΔE ≤3；应援色/品牌色必须提供 Pantone 或实物色卡。
10. **不要只看电子稿签字**；实体打样通过后再批量。

---

## 7. `scripts/acg_craft.py` 九项子命令全表

| 子命令 | 作用 | 关键参数 | 典型输出 |
|---|---|---|---|
| `cutout` | 白底动漫立绘智能抠图，保护白衣白袜、清理内部白洞、拆分浮空星光 | `--in --out --tol 16 --sat-tol 14 --no-clear-holes --split-islands DIR --remove-islands --trim` | 透明 RGBA PNG + 可选 island PNG |
| `sticker` | 双层模切贴纸边、彩色/网点投影、单色残影 | `--in --out --inner-color --inner-px 6 --outer-color --outer-px 13 --shadow-color --shadow-dx 14 --shadow-dy 14 --halftone-shadow --echo-out --echo-color --echo-opacity` | 带边/影 PNG + 可选残影 PNG |
| `svg` | 放射光芒、径向网点、四角星、吧唧星环 | `--kind sunburst\|halftone\|sparkles\|badge-ring --width --height --cx --cy --rays --c1 --c2 --count --exclude-r --seed --out` | SVG |
| `holo` | 镭射虹彩、碎玻璃全息、双闪银葱 | `--kind prism\|glitter\|broken-glass --width --height --seed --out` | 透明/半透明 PNG |
| `spot-plates` | 基于角色 Alpha 生成白墨黑版与烫金/UV 红版 | `--hero --width --height --hero-box x,y,w,h --deco-mask --keepout-px 4 --white-out --foil-out` | 两张 1:1 分版 PNG + 覆盖率 JSON |
| `ticket-die` | 邮票齿孔、欧式内凹框、波浪撕口票根刀模 | `--kind stamp\|concave\|scallop --width --height --split 0.72 --stroke --fill --out` | 刀模 SVG |
| `nouveau-frame` | 新艺术星月卷草、八芒星十二月相塔罗星盘、吧唧背卡 | `--kind tarot-compass\|badge-back\|arch-card --width --height --bg --accent --sub-accent --out` | 矢量 SVG |
| `badge-mockup` | 平面吧唧转 3D 球面高光 + 双闪银葱 + 落地柔影 | `--in --out --size 900 --glitter 0.35 --seed 17` | 带透明边距的 PNG |
| `dither-fx` | 1-bit Bayer、半调网点、CRT 赛博切片 | `--in --kind bayer1bit\|halftone\|crt-slice --pixel-size 3 --fg --bg --seed --out` | PNG |

**退出码约定**：成功 `0`，输入文件不存在 `2`（stdout JSON 含 `ok:false` / `error`）；脚本只依赖 `numpy` 与 `Pillow`。

### 7.1 常用完整示例

```bash
# A. 58mm 吧唧：抠图 → 星环 → 贴纸边 → 3D Mockup
python scripts/acg_craft.py cutout --in raw.png --out hero.png --trim
python scripts/acg_craft.py svg --kind badge-ring --width 827 --height 827 \
  --c1 "#8B90E0" --c2 "#FFFFFF" --out ring.svg
python scripts/acg_craft.py sticker --in hero.png --out hero_sticker.png \
  --inner-color "#8B90E0" --inner-px 6 --outer-color "#FFFFFF" --outer-px 13 \
  --shadow-color "#5B5F9E" --shadow-dx 10 --shadow-dy 14
python scripts/acg_craft.py badge-mockup --in badge_flat.png --out badge_3d.png \
  --size 900 --glitter 0.35 --seed 17

# B. 竖版镭射票：刀模 → 白墨/烫金分版 → 碎玻璃底纹
python scripts/acg_craft.py ticket-die --kind scallop \
  --width 874 --height 2528 --split 0.72 --out die_ticket.svg
python scripts/acg_craft.py spot-plates --hero hero.png \
  --width 874 --height 2528 --keepout-px 10 \
  --white-out plate_white.png --foil-out plate_foil.png
python scripts/acg_craft.py holo --kind broken-glass \
  --width 874 --height 2528 --seed 42 --out holo_ticket.png

# C. 1-bit 丝网海报
python scripts/acg_craft.py dither-fx --in art.png --kind bayer1bit \
  --pixel-size 4 --fg "#F5F5F5" --bg "#2B2B2B" --seed 9 --out art_1bit.png

# D. 吧唧背卡
python scripts/acg_craft.py nouveau-frame --kind badge-back \
  --width 827 --height 827 --bg "#1A2652" --accent "#DFBD75" \
  --sub-accent "#A6C5DF" --out badge_back.svg
```

---

## 8. `tools/material-viewer/` 3D 分层材质验收

### 8.1 启动与路由

```bash
# 1) 默认演示（ticket 载体，4 层：底纹/人像/烫金框/星尘）
python tools/material-viewer/viewer_server.py --port 8765 --no-open

# 2) 加载自己的分层工程目录（含 layers.json）
python tools/material-viewer/viewer_server.py \
  --layers "<proj>/layers" --port 8765 --no-open

# 3) 或直接指定 layers.json
python tools/material-viewer/viewer_server.py \
  --layers "<proj>/layers/layers.json" --port 8765 --no-open

# 4) 启动后自动打开浏览器
python tools/material-viewer/viewer_server.py --layers "<proj>/layers" --open
```

| 路由 | 作用 |
|---|---|
| `/` | 3D 分层工作台（`index.html`） |
| `/api/health` | 健康检查：`{"ok":true,"version":"2.2.7","layers":4}` |
| `/api/manifest` | 归一化后的图层清单 |
| `/api/save-preset` | POST 当前材质/灯光状态，保存到 `tools/material-viewer/presets/` |
| `/demo/*` | 内置演示图层 |
| `/project/*` | `--layers` 指定的外部工程图层 |
| `/static/*` | 工作台静态资源 |
| `/vendor/three/*` | 离线 Three.js 资产 |

**验收命令**

```bash
curl -s http://127.0.0.1:8765/api/health
curl -s http://127.0.0.1:8765/api/manifest
```

> **前置检查**：`index.html` 通过 `<script type="module" src="/static/app.js">` 初始化前端。若 `/static/app.js` 返回 404，`/api/health` 仍正常，但工作台不会渲染；V2.2.7 发布包必须包含该文件。可用 `curl -o /dev/null -w "%{http_code}" http://127.0.0.1:8765/static/app.js` 自检。

### 8.2 `layers.json` 清单格式

```json
{
  "version": 1,
  "title": "Astral Ticket · Midnight",
  "carrier": "ticket",
  "size": [874, 2528],
  "background": "#060814",
  "layers": [
    {
      "id": "bg",
      "name": "Midnight Atlas",
      "nameZh": "午夜星图底纹",
      "file": "bg.png",
      "z": 0.0,
      "material": "matte-paper",
      "opacity": 1.0,
      "strength": 0.3,
      "metalness": 0.1,
      "scale": 1.0,
      "relief": 0.1,
      "visible": true
    },
    {
      "id": "hero",
      "name": "Astral Envoy",
      "nameZh": "星界使者立绘",
      "file": "hero.png",
      "z": 0.34,
      "material": "shimmer",
      "opacity": 1.0,
      "strength": 0.46,
      "metalness": 0.05,
      "scale": 1.0,
      "relief": 0.18
    },
    {
      "id": "foil",
      "name": "Champagne Filigree",
      "nameZh": "香槟金花框",
      "file": "frame_foil.png",
      "z": 0.7,
      "material": "gold-foil",
      "opacity": 1.0,
      "strength": 0.82,
      "metalness": 0.96,
      "scale": 1.0,
      "relief": 0.55,
      "mask": "mask_foil.png",
      "metal": "champagne",
      "processOptions": { "holoPattern": "rainbow" }
    },
    {
      "id": "sparkles",
      "name": "Star Dust",
      "nameZh": "星尘双闪",
      "file": "sparkles.png",
      "z": 1.0,
      "material": "star-glitter",
      "opacity": 1.0,
      "strength": 0.86,
      "metalness": 0.3,
      "scale": 1.0,
      "relief": 0.12,
      "metal": "silver"
    }
  ]
}
```

**字段说明**

| 字段 | 取值 | 说明 |
|---|---|---|
| `size` | `[w,h]` | 画布像素；缺省取第一层尺寸 |
| `carrier` | `ticket` / `card` / `sticker` / 自定义 | 载体提示，供工作台选择展示角度 |
| `z` | 0–1 | 图层深度；0 最远，1 最近 |
| `material` | 见 8.3 | 图层工艺材质 |
| `strength` | 0–1 | 工艺强度（镭射/闪点/浮雕） |
| `metalness` | 0–1 | 金属度；烫金建议 0.9–1.0 |
| `relief` | 0–1 | 浮雕高度；烫金 0.4–0.6，UV 0.2–0.3 |
| `mask` | 文件名 | 局部工艺遮罩；白色区域应用材质 |
| `metal` | `champagne` / `rose` / `silver` | 烫金/烫银色 |
| `processOptions.holoPattern` | `rainbow` / `broken-glass` / `pillar` / `star-wave` | 镭射纹理 |

### 8.3 可用材质与载体

**工艺材质（`material`）**

| id | 中文 | 适用 |
|---|---|---|
| `flash-card` | 闪卡 | 银卡高光 + 清漆广角反光 |
| `laser-holo` | 镭射全息 | 视角驱动彩虹光栅衍射 |
| `iridescent` | 炫彩 | 薄膜干涉物理相位变色 |
| `star-glitter` | 星点双闪 | 微晶片银葱 + 十字星芒 |
| `shimmer` | 闪光珠光 | 各向异性拉丝 + 柔滑珠光 |
| `gold-foil` | 烫金烫银 | 浮雕微凸 + 金属菲涅尔 |
| `natural` | 原始印面 | 保留原画，仅响应基底与灯光 |

**基底（`substrate`）**：`matte-paper`（哑膜纸）、`reverse-uv`（逆向光油）、`acrylic-clear`（透明亚克力）。

**镭射纹理（`holoPattern`）**：`rainbow`（素面彩虹）、`broken-glass`（碎玻璃）、`pillar`（光柱）、`star-wave`（星幻波纹）。

**金属色（`metal`）**：`champagne`（香槟金 `#E2C275`）、`rose`（玫瑰金 `#E8A8A0`）、`silver`（炫银 `#DCE6F2`）。

### 8.4 验收流程

1. 按实物层序准备 PNG：底纹、人像、文字、烫金/UV、前景饰；每层透明底。
2. 写 `layers.json`，`z` 从 0 到 1 递增；烫金层设 `gold-foil` + `metal` + `mask`。
3. 启动 viewer，`/api/health` 返回 `layers` 数量正确。
4. 在浏览器中逐层开关，检查：① 镭射是否压脸；② 白墨区域是否透底；③ 烫金浮雕是否过强；④ 投影方向是否与主光源一致；⑤ 亚克力透明边是否出现折射。
5. 调参合格后，用 `/api/save-preset` 保存状态；或直接记录 `strength`/`metalness`/`relief` 数值回写到 `layers.json`。
6. 最终以实体打样为准；viewer 只做材质方向与强度的**方向性验收**，不替代印刷打样。

---

## 9. 常见故障排查

| 现象 | 原因 | 修正 |
|---|---|---|
| 吧唧人脸被卷边切到 | 安全区按 Ø58 而非 Ø50–54 排 | 人脸/文字内缩到 Ø50–54；外圈只放底纹 |
| 镭射票人物脸部发花 | 红版/镭射压到人物 Alpha | `spot-plates --keepout-px 10`；检查 `hero_foil_overlap_px=0` |
| 小字印刷有彩边 | 用了四色富黑 | 小字改 `C0 M0 Y0 K100` |
| 深色纸人物发灰 | 缺白墨或白墨不足 | 人物下方铺 100% 白墨，外扩 0.2–0.3mm |
| 烫金线条断断续续 | 线宽 <0.1mm 或深色纸未打白墨 | 加粗到 ≥0.1mm；先白墨后烫金 |
| UV 纹理糊成一片 | 线宽 <0.3mm / 字高 <4mm | 加粗/放大；或改烫金 |
| 票根撕不开 | 缺口太小/虚线未切透 | 缺口半径 4–5mm；刀模虚线深度确认 |
| 对裱后正反错位 | 两张纸分别裁切 | 先对裱再统一裁切；套准 ±1mm |
| 亚克力边缘露白 | 画面印到边，没有透明边 | 四周留 2–3mm 透明边 |
| 立牌插不进去 | 槽宽 = 板厚，无余量 | 槽宽 = 板厚 + 0.2mm |
| `badge-mockup` 输出被裁 | 输入非正方形 | 先裁成 1:1 或让脚本中心裁切 |
| `spot-plates` 报 `HERO_NOT_FOUND` | 路径错误/未先抠图 | 先跑 `cutout`，再传透明 PNG |

---

## 10. 交付清单

- [ ] 成品/出血/安全区三套尺寸齐全，300DPI。
- [ ] 图层按 `01_BG / 02_HERO / 03_TYPE / 04_DECO` 命名。
- [ ] 专色层 `SPOT_WHITE / SPOT_FOIL_* / SPOT_UV / DIE_CUT` 独立、100%、叠印。
- [ ] 小字/细线为 K100；大面积黑为富黑且总墨量 ≤300%。
- [ ] 白墨外扩 0.2–0.3mm；与烫金/UV 避让 1–2mm。
- [ ] 烫金线宽 ≥0.1mm、字高 ≥3mm；UV 线宽 ≥0.3mm、字高 ≥4mm。
- [ ] 刀模/缺口/齿孔/插槽尺寸与工厂确认。
- [ ] 正反/专色套准 ≤0.5mm（对裱 ≤1mm）。
- [ ] 人脸、眼睛、主标避开卷边/包边/打孔/插槽。
- [ ] 已做实体打样，5000K 光源下检查肤色、烫金、UV、刀模、耐刮。
- [ ] 文件命名含项目/品类/尺寸/面/版本/日期，并提供 ASCII 文件名。
- [ ] 删除 `GUIDE` 辅助线，隐藏未使用的专色层。
