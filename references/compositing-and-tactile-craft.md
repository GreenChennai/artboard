# 合成与触感工艺分册(真实素材 × 程序化后处理 × 非规整艺术字 · V2.2.3)

> **定位**:全仓唯一回答「怎么把真实素材、程序化后期图层与非规整艺术字合成一张高级成品」的方法论分册。源自 90 样本视觉审计 + R1–R6 复刻实测(其中 R2 赛博多 ROI 8.2/10、R3 朋克撕纸 8.4/10、R6 暗场体积光 8.5/10;R4/R5 沉淀流程与坑位)。
> **分工边界**:渐变数学与预设 → `gradient-background-system.md`;真 3D 参数全表 → `depth-3d.md` Track A;标题字形规则 → `title-fx.md`;通用特效货架 → `effects.md`;复刻测量流程 → `replicate.md`。本册只写**组合配方、素材替代纪律、防碰撞与验收口径**,不重复脚本 `--help`。

---

## 一、真实海报工作流铁律(严禁纯 HTML/SVG 硬画复杂视觉)

### 1.1 核心生产管线 = 三层合力,缺一层就廉价

**公式**:`真实摄影 / AI 独立主体素材 / Three.js 真 3D 资产` + `程序化后期滤镜与印刷肌理` + `非规整艺术字与精密版骨(HTML/CSS 真文本)`。

| 层 | 内容 | 首选工具 | 禁止 / 反例 |
|---|---|---|---|
| **素材层** | 真实摄影、AI 独立无字主体、真 3D 模型/场景 | 自有素材、`three_studio.py render`、合规 AI 生图 | 用 inline SVG 手绘人物、乐器、写实雕塑或空间装置冒充真实视觉;同一张扁平照片原样复用无差异化 |
| **后期与肌理层** | 撕纸边、揉皱纸、孔版颗粒、干刷、胶带、ROI 像素着色、偏移剪影、感知渐变底 | `procedural_fx.py`、`roi_shader.py`、`gradient_engine.py`、`popout_compose.py` | 用纯 CSS `filter` 硬凑撕纸/半调/复印颗粒;全幅纹理靠手写 SVG `<feTurbulence>` 拼 |
| **标题与版骨层** | 非规整艺术字(短展示标题)+ HTML/CSS 真文本信息层 + 1px 引导线/网格 | `glyph_art.py`、HTML/CSS | 让生图模型画字;把正文做成图片字;粗 `-webkit-text-stroke` 硬描中文 |

- **复杂视觉严禁 HTML/SVG 硬画**:人物、乐器、写实雕塑、服装材质、真实道具、空间装置必须来自真实摄影 / AI 独立主体 / 真 3D 资产;SVG 只承担几何装饰、引导线、简单图标与手绘抖动框(`rough-frame`)。
- **纹理必须是位图层**:撕边、纸纤维、揉皱明暗、复印颗粒、半调、干刷一律程序化生成透明 PNG / 不透明底图后叠放,混合模式与透明度在 HTML/CSS 里控制。
- **艺术字只服务展示型短标题**:正文、价格、日期、条款仍是 HTML 真文本;艺术字 PNG 放进 HTML 前必须按 §四 推算实际占位高度。

### 1.2 素材缺失替代层级(修正旧认知)

**参考图只取版式 / 节奏 / 色值 / 坐标 / 文案,不直接裁用其受版权保护的摄影**。缺素材时按以下顺位替代,不得跳级:

| 顺位 | 替代策略 | 适用场景 | 做法 |
|---|---|---|---|
| **①** | **自有素材多角度裁切 / 换色 / 镜像 / 倾角变体** | 人物、产品、演出阵容等主体 | 同一原图不同裁切框 + 水平镜像 + 不同 `--tilt` / `--popout-top` + 姓名胶带区分;在交付说明中标注「素材复用为资产受限下的已知妥协」 |
| **②** | **贴纸 / 符号 / 笔触 / 几何装饰替代次要道具** | 麦克风、喇叭、小配饰等缺失道具 | 复用已有素材的局部裁切或小尺寸贴纸(`die-cut`)、棋盘格 / 星爆 / 干刷 / 字标替代 |
| **③** | **留白重构** | 素材缺口严重、无法补齐 | 减元素、放大标题与版骨、用负空间承载节奏,不硬塞劣质替代物 |

- **【硬】严禁退回 SVG 手绘人物 / 乐器 / 写实雕塑**:缺道具时宁可走 ②/③,也不画写实 SVG。
- **【硬】多卡人物阵容必须差异化**:演出阵容等 5 张相框不得把同一张扁平黑白照原样重复贴满;至少改变裁切框、镜像、倾角、姓名胶带与相框类型,并让上游知悉复用事实。
- **备料阶段先出缺口表**:intake 时输出「参考图道具清单 vs 现有资产清单」,由上游决定补图或采用替身顺位(模板见 `§五`),不要等排版时才临时绕。

---

## 二、四套经实战验证的高级分层配方

### 配方 1 · 赛博多 ROI 像素着色科技展(R2 实测 8.2/10)

**适用**:科技展、发布会、AI/硬件主视觉、暗场科技 KV。

| z | 层 | 做法 / 工具 | 关键参数 | 坑 |
|---|---|---|---|---|
| 0 | 暗场等高线 / 扫描线底 | CSS 重复线或暗场底图 | 深色底 + 低对比细线,不抢主体 | 底纹压过 ROI 会让着色器边界糊 |
| 1 | 单一高反差 3D / 雕塑底图 | 真实素材 / `three_studio.py render` / 合规 AI 主体 | 全图只保留 **1 个**绝对主体;主体占画面 ≥50% | 多主体互相打架、主体填满无 ROI 落点 |
| 2 | ROI 像素着色 | `roi_shader.py multi-roi --in main.jpg --rois rois.json --out main_roi.png` | 在主体关键几何区用 `op-wave` / `thermal` / `halftone` / `hud-tint` | **ROI 切勿落在空白黑底**;ROI 之间不重叠;不压脸/不压关键文案 |
| 3 | 1px 引导线与锚点 | CSS/SVG hairline + 圆点 | 线宽 1px、锚点 ≤6px,低透明度 | 引导线穿过主体核心细节 |
| 4 | 克制发光汉字主标 | HTML 真文本 + 小半径光晕 | 发光半径 ≤ 0.12em;亮色字只做单层柔光 | **严禁过宽霓虹糊边**(多级大 blur 把笔画糊成色雾) |
| 5 | 局部环境反光叠色 | `mix-blend-mode: screen` / 低透明度径向渐变 | 仅在主体受光侧与 ROI 边缘补色 | 整幅叠色导致发灰、色温不统一 |

**ROI 规格示例**(支持归一化 0..1 或像素坐标;远离黑底空白):

```json
[
  {"x": 0.08, "y": 0.10, "w": 0.40, "h": 0.32, "shader": "thermal",
   "params": {"palette": ["#06031F", "#00E5FF", "#FF2E93", "#FFE14D"]},
   "border": "#F5F0E4,3", "label": "THERMAL"},
  {"x": 420, "y": 520, "w": 260, "h": 210, "shader": "op-wave",
   "params": {"angle": -8, "pitch": 9}, "border": "#FF2E93", "label": "OP"}
]
```

```bash
python scripts/roi_shader.py multi-roi --in src/img/main.jpg --rois build/rois.json \
  --out build/main_roi.png --meta build/roi_meta.json
```

---

### 配方 2 · 手作撕纸与朋克 Zine 拼贴(R3 实测 8.4/10,R4 复核)

**适用**:音乐节、独立杂志、潮牌快闪、 Underground 演出、手作市集长图。

| 层 | 做法 / 工具 | 实测参数 | 坑 |
|---|---|---|---|
| 复印颗粒底 | 炭黑/格纹底 + **双层** `procedural_fx.py riso-grain --style dust` | 底层 `#FFFFFF density 0.42` @ opacity `.62` + 次层 `#D8D8D8 density 0.18` @ opacity `.32` | 单层单像素尘点太稀太锐,必须大小颗粒叠两层 |
| 撕纸与揉皱 | `procedural_fx.py torn-paper` 纤维撕边 + `paper-crumple` multiply | `--edge all --roughness 1.0 --fringe 8 --crumple 0.35`;褶皱层 multiply | **白纸底必须保留白点下限**:揉皱阴影不得把白纸压成脏灰(见下) |
| 拼贴标题 | `glyph_art.py ransom --patch torn` | `--jitter-deg 5–7 --scale-min 0.86`,单字独立倾斜纸片 | 多词块不同配色需拆多次调用再在 HTML 拼回,自行核对总宽高 |
| 模切贴纸字 | `glyph_art.py sticker` | `--border 15 --border-color "#FFFFFF" --inner-border 0 --highlight "#FF3B7F"` | 替代锯齿 `-webkit-text-stroke`;字形用 `*高亮*` 语法;无 `--weight` 参数,粗黑字重需选合适字体 |
| 破框人像 | `popout_compose.py frame-popout --frame polaroid` | `--tilt -4 --popout-top 0.28 --caption "LIVE · 2026"` | 倾斜角被烘焙进输出、宽高比随 tilt 变化;逐张输出后按实际尺寸排版;同源 5 张需换裁切/镜像/倾角 |
| 手绘框与新粗野卡片 | `procedural_fx.py rough-frame --shape rect` + CSS 硬投影 | `--stroke-width 3 --roughness 1.1 --bowing 1.2`;卡片 `transform: rotate(±1.5deg~2deg); box-shadow: 13px 15px 0 #EAE827` | `rough-frame` 仅出 SVG;`--shape starburst` 固定 16 角,特定角数(如 11 角)需自算多边形并与文字内切安全区对齐 |

- **白点下限铁律**:`paper-crumple` 做 multiply 时,纸面最亮区不得低于 `#ECEAE4` 体感;可把褶皱不透明度压到 ≤0.35、用 `filter: brightness(1.08) contrast(.92)` 抬白场,或降低 `torn-paper --crumple` 强度。导出后 Read 成品图,白纸呈脏灰即返修。
- **【硬】粗糙有机质感优先用程序化位图层**,不要退回 CSS 硬画撕边/颗粒;`dry-brush` 笔触若发硬,改用撕纸片/riso 颗粒/胶带叠合造手作感。

```bash
python scripts/procedural_fx.py riso-grain --out build/grain_white.png --style dust \
  --color "#FFFFFF" --density 0.42 --width 640 --height 3200 --seed 42
python scripts/procedural_fx.py torn-paper --out build/paper_torn.png --width 640 --height 520 \
  --edge all --color "#F4EFE4" --roughness 1.0 --fringe 8 --crumple 0.35 --seed 7
python scripts/glyph_art.py ransom --font zcool-kuaile --text "PUNK NIGHT" \
  --patch torn --palette "#EAE827,#F6BCE3,#FDF6EC" --jitter-deg 6 --scale-min 0.86 \
  --size 150 --out build/title_ransom.png
python scripts/glyph_art.py sticker --font source-han-sans --text "关于*音乐节*" \
  --fill "#17130F" --highlight "#FF3B7F" --border 15 --border-color "#FFFFFF" \
  --inner-border 0 --out build/sticker_title.png
python scripts/popout_compose.py frame-popout --in src/img/singer.jpg --out build/frame_01.png \
  --frame polaroid --tilt -4 --popout-top 0.28 --caption "LIVE · 2026"
```

---

### 配方 3 · Y2K 混合媒介时尚编辑(R5 复盘)

**适用**:小红书/杂志内页时尚编辑、甜酷穿搭、美妆态度封面、复古 OS 拼贴图文。

**底纹对比度天花板铁律**:叠在正文/小字下方的倾斜报纸/微字纹理必须压淡至 **对比度 ≤ 18% / 不透明度 ≤ 0.45**;严禁高反差黑字底纹吃掉前景文案。小字叠在底纹或花体上时必须加 **2–4px 白色柔光 `text-shadow`**。

| 层 | 做法 / 工具 | 关键参数 | 坑 |
|---|---|---|---|
| 底材 | `procedural_fx.py paper-crumple` multiply + 撕边报纸条 | `--paper newsprint` 或白纸;multiply ≤ 50%;条带旋转 ±8° | 报纸条在正文下方 opacity 必须 ≤0.45;纯装饰边缘可放宽但不与正文重叠 |
| 报纸蒙版条 | `torn-paper --mask-only` 取撕边 alpha,再用自有淡色报纸纹理合成 | `--mask-only` 输出白色 alpha 形状;HTML 里用 mask 或 PIL 合成 | `torn-paper` 不直接接受纹理输入;纹理对比度过高压到 ≤18% 或叠白底 opacity ≤0.45 |
| 主体剪影 | `popout_compose.py die-cut --edge smooth --border-width 1 --border-color "#FF2E93" --offset-shadow "#FF2E93,22,16"`(目标形态 `die-cut --border-width 0 --offset-shadow "#FF2E93,22,16"` 纯色偏移剪影) | 纯色偏移剪影;目标形态无白边;当前 CLI 要求 `border-width ∈ (0,400]`,用 1px 与剪影同色等价关闭白边(支持 `--border-width 0` 的版本直接传 0) | 白边 >2px 会变成贴纸感,不是时尚剪影;偏移方向全图统一 |
| 复古 OS 局部微距窗 | 蓝色渐变标题栏 `•••` + 线框 + 真实照片微距裁切 | 标题栏标 `IMG_0909.JPG` 等文件名;照片取相机/眼睛/笑等微距 | 窗口过多抢主体;线框与照片比例失调 |
| 三层异质标题 | ① 花体英文 `english-miss-fajardose`(拆词错位叠压)② 纤细中文 `source-han-serif` 300 竖排堆叠 ③ 完整可读的超窄大字锚点 | 锚点 `UNDEFINED` 由 `glyph_art.py stroke-split --size 220` 生成(原始输出约 1448×197),CSS 非等比拉伸到约 `width:1198px; height:234px` + 半透明白色 glitch 细条 | **禁止用粗横条把锚点英文切碎成不可读残片**;花体不得压住中文正文;锚点必须完整可读 |
| 小字可读性 | 粉色衬线小字叠在报纸/花体上 | 2–4px 白色柔光 `text-shadow`;底纹 opacity ≤0.45 | 底纹太深导致小字发糊、对比度不足 |

```bash
python scripts/procedural_fx.py paper-crumple --out build/crumple.png --paper newsprint --strength 0.55 --folds 5
python scripts/procedural_fx.py torn-paper --out build/news_mask.png --width 900 --height 240 \
  --edge all --mask-only --seed 11
python scripts/popout_compose.py die-cut --in src/img/model.jpg --out build/cutout.png \
  --edge smooth --border-width 1 --border-color "#FF2E93" --offset-shadow "#FF2E93,22,16"
python scripts/glyph_art.py stroke-split --font english-ranchers --text "UNDEFINED" \
  --size 220 --fill "#161412" --out build/undefined.svg
```

---

### 配方 4 · 暗场体积光与真 3D 舞台长图(R6 实测 8.5/10)

**适用**:音乐会/艺术展暗场长图、发布会主 KV、太空/舞台主题竖版。

| z | 层 | 做法 / 工具 | 关键参数 | 坑 |
|---|---|---|---|---|
| 0 | 深空星云底 | `gradient_engine.py generate --shape mesh --space oklch --dither --format png` | `--width 640 --height 1600`;必须 `--dither` | 不抖动出现色带 |
| 1 | 彩色辉光 ×3 | `gradient_engine.py generate --shape radial --format png` | 4 档色标并在 `@0.66` 前将 alpha 归零(例见下);目标形态 `radial --fade-edge`,当前版本未内置 `--fade-edge` 时以透明归零色标为等价护栏 | 引擎按 farthest-corner 计半径,透明端不归零会在深底上露出**矩形硬边** |
| 2 | 斜向体积神光 | 软光束 PNG ×5–6(`gradient_engine.py --shape linear`)+ CSS `mask-image` | `mask-image:linear-gradient(to bottom,transparent 0%,#000 34%,#000 66%,transparent 100%)` + `filter:blur(1.4px)` + `mix-blend-mode:screen` + 左上 radial bloom | 遮罩边界切到文字/主体;光束过宽抢主标 |
| 3 | 星尘 | `procedural_fx.py riso-grain --style dust --color "#FFFFFF"` | `--density 0.42`,screen 叠层 | 颗粒过密像噪声雪花 |
| **7** | **真 3D 底座** | `three_studio.py render --preset piano-stage --lighting volumetric-stage --transparent`(目标形态 `three_studio.py --trim` 直接裁透明留白) | `--scale 2`;渲染后按 alpha bbox 收紧透明留白(带 `--trim` 时直接用;当前等价:`imageops.py trim --in raw.png --by alpha --pad 8 --out trim.png`) | 透明留白约占画布 59%,不裁直接定位会整体偏小/失准 |
| **9** | 底部暗场 scrim | `gradient_engine.py generate --shape linear --format png` 或 CSS 渐变 | 位于 3D 底座之上、胶片框之下,精确 z-index | 顺序错会把 3D 压暗或让前景发灰 |
| **10** | 35mm 齿孔胶片照片框压边 + 接触光辉光 | 深紫齿孔胶片框 + `object-fit:cover` 照片 + 内部径向品红 glow 伪元素;`.underglow` 径向光放在相框与键盘交界面 | 相框压住 3D 底座上沿、底座露在下沿;`.underglow` `mix-blend-mode:screen` | 压边太浅无接触感;光晕盖过照片主体 |
| **22** | 金边毛玻璃胶囊 | 金色细边 + `backdrop-filter: blur()` + 金色内/外微光 | 1px 金边;背板须有实色或图;仅位图交付可用 | 模式 W / 原生矢量交付禁用 `backdrop-filter`(见 `title-fx.md §六`) |

- **辉光透明归零命令**(当前版本无 `--fade-edge` 时的等价护栏,实测四边 alpha 归零):

```bash
python scripts/gradient_engine.py generate --shape radial --space oklch --format png \
  --stops "#FF44A8C8@0,#C23BD666@0.34,#3A187000@0.66,#00000000@1" \
  --width 640 --height 640 --out build/glow_pink.png
```

- **3D 底座渲染与收紧**:

```bash
python scripts/three_studio.py render --preset piano-stage --lighting volumetric-stage \
  --transparent --scale 2 --width 640 --height 420 --out build/piano_raw.png
python scripts/imageops.py trim --in build/piano_raw.png --by alpha --pad 8 --out build/piano_trim.png
```

- **透视统一纪律**:真 3D 底座用温和低机位,前景 2D 胶片框/玻璃胶囊只做 ±2° 微倾;避免 3D 强斜视与前景死平框互相冲突。z-index 严格按 `7 → 9 → 10 → 22` 叠放,底部可补深紫波浪剪影 SVG 收边。

---

## 三、跨载体无接缝多屏纯图长图规范(公众号纯图长图 / 竖版长图通用)

1. **必须建单张通高画板**:例如 `640×3200`(两屏)或 `640×(1600×N)`;全幅颗粒、渐变与跨屏笔触一次性渲染并定位在同一张页面里。**严禁拆成多个独立 HTML 各自出图**——纹理会断、色阶会跳、笔触接不上。
2. **切缝安全区**:每 `1600px` 为一条切缝线,切缝上下各留 **≥40px** 的文字 / 卡片安全区;仅装饰笔触或连续风光允许刻意跨缝,正文与关键信息不得贴缝。
3. **单次导出再均分切屏**:先导出整张 `full.png`,再均分:
   - 若当前导出器支持 `export_fallback.py --slice-vertical N`,直接按屏数均分;
   - 未内置时用已验证的等效命令:`python scripts/polish_slice.py full.png --viewport-h 1600 --out slices/`(输出 `slice_01.png`、`slice_02.png`…),或 `python scripts/imageops.py slice --in full.png --max-height 1600 --overlap 0 --out-dir slices`;
   - 切片之间不设重叠;两屏产物严格为 `640×1600`(scale 2 时按导出像素等比)。
4. **接缝带抽检**:导出后 Read 跨缝带 `y = 1500..1700`(每条切缝 ±100px),确认颗粒粒径、渐变走向、跨缝笔触连续;再用 `compare.py` 分别对参考各屏比对,并逐屏过 `§四` 6 项硬查。

```bash
python scripts/export_fallback.py --source src --output export/full.png --width 640 --height 3200
python scripts/polish_slice.py export/full.png --viewport-h 1600 --out export/slices
```

---

## 四、排版防碰撞与导出后 6 项视觉硬查清单

### 4.1 贴入前必须做的占位与字宽校验

- **PNG 占位推算**:贴入 PNG 艺术字 / 贴纸 / 3D 资产前,按 `实际占位高度 = naturalHeight / naturalWidth × cssWidth` 推算;同列下一元素 `top ≥ 上一元素 top + 推算高度 + gap`。旋转/倾斜素材(如 `--tilt` 的 `frame-popout`)按最终输出外框宽高比重新推算,不要按输入尺寸估。
- **清单化**:`build_assets` 结束时输出每个素材的最终 `width × height` 清单;HTML 绝对定位只引用清单尺寸。
- **中文大标题宽度校验**:含全角标点(如 `「」`、`，`、`。`)时,按 `字数 × fontSize + (n-1) × letterSpacing ≤ 可用宽` 校验;全角符号按 1em 计,不可按半角估算。拿不准就加 `white-space: nowrap` 并在导出图核验实际是否折行。
- **括号与角标去重**:避免手绘装饰角标与全角引号 `「」` 重复叠影;标题文案与伪元素 `data-text` 逐字一致。
- **几何件先定规格**:星爆点数、白边宽度、ROI 框坐标等必须与文字坐标同一套规格;点数不符时文字会落到形状外(例如按 11 角摆字却用了 16 角星爆)。

### 4.2 导出后 6 项视觉硬查(必须 Read 成品 PNG,不靠 ΔRGB)

| # | 硬查项 | 失败信号 | 修法 |
|---|---|---|---|
| 1 | **标题无意外折行 / 切碎** | 末字掉行、锚点英文被粗横条切碎 | 按字宽公式降字号/减字距/改断行;锚点去掉粗横切片 |
| 2 | **贴纸 / 花体 / 矢量线不压正文** | 贴纸盖住段落底部、花体压住中文小标 | 用 §4.1 占位公式重排 `top` 或缩小装饰;必要时删装饰 |
| 3 | **文字不越出卡片边框** | 标题或落款溢出卡片/画布 | 查 `getBoundingClientRect` 越界,改容器内边距或断行 |
| 4 | **底纹压淡不吃字** | 小字被报纸/颗粒底吃掉、对比度不足 | 底纹对比度压到 ≤18% / 不透明度 ≤0.45;小字加 2–4px 白色柔光 `text-shadow` |
| 5 | **多屏接缝连续** | 跨缝颗粒断裂、笔触错位、色阶跳变 | 回到单张通高画板重导;检查切缝 ±40px 无文字并抽检 `y=1500..1700` |
| 6 | **渐变透明边无硬矩形框** | 径向辉光四边露方形色块、软光束出现直边 | radial 色标在 `@0.66` 前 alpha 归零;光束加 CSS mask 羽化;必要时重导验证四边 alpha |

> `compare.py` 的 ΔRGB 只作辅助:材质/复印颗粒/褶皱会抬高数值(R4 51.3、R5 65.7、R6 47.0 均不能直接代表版式贴合度),发现的问题(折行、遮挡、透明硬边)必须靠 Read 成品图确认。

---

## 五、备料缺口表与验收口径(intake → 返修)

### 5.1 备料缺口表模板(intake 必填)

| 参考图道具 / 角色 | 数量 | 现有资产 | 缺口 | 处置(补图 / 替身顺位) | 验收备注 |
|---|---|---|---|---|---|
| 主唱人像 | 5 相框 | 1 张自有照片 | 4 个姿态 | 顺位①:不同裁切 + 镜像 + tilt + 姓名胶带 | 标注素材复用 |
| 复古麦克风 / 喇叭 | 2 | 无 | 2 | 顺位②:吉他小贴纸 + 棋盘格 + 字标替代 | 严禁 SVG 手绘乐器 |
| 舞台主视觉 | 1 | 无 | 1 | 顺位①/生图车道或 `three_studio.py` 真 3D | 加 NO TEXT 约束 |

### 5.2 验收与返修口径

- 布局偏差 >5% 或文案有误必修;素材复用、字体近似、缺道具替代方案必须在交付说明中如实列出。
- **素材相似度不直接判死刑**:ΔRGB 偏高先看是否由颗粒/褶皱/材质造成;以 §4.2 的 6 项硬查与分区并排图为准。
- **当前版本工具边界(写进排期,不写错命令)**:
  - `gradient_engine.py` 的 `radial` 尚无 `--fade-edge`,用 4 档色标 `@0.66` 透明归零;支持 `#RGB / #RRGGBB / #RRGGBBAA` 与 `@pos` 混用。
  - `three_studio.py render` 当前无 `--trim`,`piano-stage` 透明留白较大,用 `imageops.py trim --by alpha` 收紧;预设机位与 `--camera` 的实际覆盖以 `--help` 为准。
  - `popout_compose.py die-cut` 当前校验 `--border-width ∈ (0,400]`,纯色剪影用 `1px` 同色边等价;`frame-popout` 的 tilt 烘焙进输出、分辨率随 tilt 变化,多张需循环调用并逐张按输出尺寸排版。
  - `procedural_fx.py` 的 `torn-paper` 不接受底图纹理,加纹理用 `--mask-only` 取 alpha 再合成;`rough-frame --shape starburst` 固定 16 角、无 `--points`,特定角数需自算多边形。
  - `glyph_art.py` 的 `sticker` / `ransom` 无 `--weight` 与逐字配色;多色词块拆多次调用再拼;`stroke-split` 输出宽高比偏宽,需 CSS 非等比压窄/拉高并校验可读性。
  - `export_fallback.py` 当前无切片选项;多屏切分用 `polish_slice.py` 或 `imageops.py slice`。

---

## 六、参数基线速查(实测可用值)

| 配方 | 参数 | 实测基线 |
|---|---|---|
| R2 科技展 | `op-wave` / `thermal` 参数 | `op-wave: {"angle": -8, "pitch": 9}`;`thermal` 调色板 `["#06031F","#00E5FF","#FF2E93","#FFE14D"]`;ROI 边框 `"#F5F0E4,3"` |
| R3/R4 Zine | 炭黑底 + 复印颗粒 | 底色 `#1A1B1C`;`riso-grain dust` 白 `#FFFFFF density 0.42` @ `.62` + 灰 `#D8D8D8 density 0.18` @ `.32` |
| R3/R4 Zine | 拼贴字 / 贴纸字 / 手绘框 | `ransom --patch torn --jitter-deg 5–7 --scale-min 0.86`;`sticker --border 15 --border-color #FFFFFF --inner-border 0`;`rough-frame rect --stroke-width 3 --roughness 1.1 --bowing 1.2` |
| R3/R4 Zine | 新粗野卡片 | 倾角 `±1.5°–2°`;硬投影 `13px 15px 0 #EAE827`(薄荷 `#45BFA0`) |
| R5 Y2K | 底纹压淡上限 | 正文下方纹理 **对比度 ≤18% / opacity ≤0.45**;纯装饰边条 ≤0.6 但不压正文 |
| R5 Y2K | 字体与锚点 | 花体 `english-miss-fajardose`;细宋 `source-han-serif` 300;`stroke-split --size 220` 输出约 1448×197 → CSS `1198×234` |
| R5 Y2K | 偏移剪影 / 小字 | `--offset-shadow "#FF2E93,22,16"`;小字 `text-shadow` 白色柔光 2–4px |
| R6 暗场 | 底图与辉光 | `--shape mesh --space oklch --dither`;radial 4 档 `@0 → @0.34 → @0.66(alpha 0) → @1` |
| R6 暗场 | 光束与星尘 | mask 停靠 `0% / 34% / 66% / 100%`;`blur(1.4px)`;`mix-blend-mode: screen`;dust `#FFFFFF` |
| R6 暗场 | z-index 分层 | 3D 底座 `7` → 底部 scrim `9` → 胶片框 `10` → 金边玻璃胶囊 `22` |

---

## 本册用到的脚本

| 脚本 | 何时用 | 一行示例 |
|---|---|---|
| `gradient_engine.py` | 感知渐变底、径向辉光、软光束、PNG/CSS/SVG 导出(OKLCH + dither) | `python scripts/gradient_engine.py generate --shape mesh --space oklch --dither --format png --width 640 --height 1600 --out bg.png` |
| `three_studio.py` | 真 3D 底座/主视觉/3D 挤出字,透明 PNG 或离线嵌入 HTML | `python scripts/three_studio.py render --preset piano-stage --lighting volumetric-stage --transparent --scale 2 --out piano.png` |
| `glyph_art.py` | 非规整艺术字:`ransom` / `sticker` / `halftone-word` / `arch-extrude` / `stroke-split` | `python scripts/glyph_art.py sticker --font source-han-sans --text "关于*音乐节*" --border 15 --border-color "#FFFFFF" --out sticker.png` |
| `procedural_fx.py` | 撕纸、揉皱纸、孔版颗粒、干刷、胶带、ASCII 场、手绘抖动框 | `python scripts/procedural_fx.py riso-grain --style dust --color "#FFFFFF" --density 0.42 --width 640 --height 3200 --out grain.png` |
| `roi_shader.py` | 照片/3D 底图的多 ROI 像素着色后期(`apply` / `multi-roi`) | `python scripts/roi_shader.py multi-roi --in main.jpg --rois rois.json --out main_roi.png` |
| `popout_compose.py` | 破框人像(`frame-popout`)与模切贴纸/偏移剪影(`die-cut`) | `python scripts/popout_compose.py frame-popout --in singer.jpg --out frame.png --frame polaroid --tilt -4 --popout-top 0.28` |
| `export_fallback.py` | 主导出不可用时的整页 PNG/JPG 兜底导出;多屏切分若版本提供 `--slice-vertical N` 可直接调用 | `python scripts/export_fallback.py --source src --output export/full.png --width 640 --height 3200` |
| `imageops.py` | 3D/透明 PNG 裁 alpha bbox(`trim`)、长图切片(`slice`)、融底(`fade-edge`) | `python scripts/imageops.py trim --in piano_raw.png --by alpha --pad 8 --out piano_trim.png` |
| `polish_slice.py` | 通高 PNG 按屏高均分切片(`slice_01.png`…),并标出重复屏 | `python scripts/polish_slice.py export/full.png --viewport-h 1600 --out export/slices` |

> 参数的权威说明在脚本自身 `--help`(不在此复制);全量索引见 `docs/scripts.md`。
