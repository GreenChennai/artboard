# 标题设计手法库(多重描边 · 剪切蒙版 · 模糊 · 重组)

> 与 effects.md 的关系:effects 是通用特效配方;本册专攻**标题的字形级处理**。
> 所有手法默认给标题加 `data-text="<标题全文>"` 属性(伪元素复制层需要)。

---

> 伪3D 标题配方(轻/中/重三套:落地投影 / 硬挤出 / 块状挤出)见 `depth-3d.md §三`;本册只管标题的字形级处理。

## 一、多重描边(综艺字/贴纸字/国潮细圈)

### 单层最优解:`paint-order: stroke fill`
默认 stroke 画在填充上且以轮廓为中心线,粗描边会"吃掉"字身;`paint-order` 让描边垫底:

```css
.t1 { -webkit-text-stroke: 8px #e63946; paint-order: stroke fill; color: #fff; }
```

### 双/三描边:伪元素叠层(attr 复制,粗的垫底)
```css
.t2 { position:relative; color:#fff; z-index:1; }
.t2::before { content:attr(data-text); position:absolute; left:0; top:0; z-index:-1;
  -webkit-text-stroke:12px #1d3557; }      /* 中圈 */
.t2::after  { content:attr(data-text); position:absolute; left:0; top:0; z-index:-2;
  -webkit-text-stroke:20px #f1faee; }      /* 最外圈 */
```

【硬】**中文细体禁用粗 stroke**(不打 paint-order 会打断笔画);多层伪元素行高必须完全一致。
兜底:8/16 方向 0 模糊 text-shadow(拐角圆润,只做细圈)。

## 二、剪切蒙版(background-clip: text 进阶)

三件套:`background-image` + `background-clip:text` + `-webkit-text-fill-color:transparent`,
并保留实色 `color` 兜底。

- **图片字**(标题内露出照片,电影感):`background:url(img/x.jpg) center/cover;`
- **金属/立体渐变字**:`linear-gradient(180deg,#fff 30%,#91a9cb 70%)`
- **双色拼接**(对抗/分屏主题):硬停靠 `linear-gradient(90deg,#fa0 50%,#08f 50%)`

【硬】**透明填充字禁用 text-shadow**(阴影从字底透出毁掉渐变)——阴影放 `z-index:-1` 伪元素层,或改 `filter: drop-shadow()`(作用于裁切后可见像素,结果正确)。
【硬】与描边同用时,描边画在渐变上面;要描边垫底就分层。

## 三、模糊类

- **光晕模糊字**:复制层 `filter:blur(14px)` + 高饱和色垫底,清晰层叠上(氛围感 KV):
  `.glow::before { content:attr(data-text); position:absolute; inset:0; z-index:-1; filter:blur(14px); color:#ff2d95; }`
- **下拉模糊投影**:`text-shadow:0 12px 28px rgba(0,0,0,.35)`;异形/透明字用 `filter:drop-shadow(...)`。
- 【硬】**毛玻璃标题条 backdrop-filter 按交付形态裁决**(口径见 `design-core.md §四`):位图交付(PNG/JPG/GIF/MP4,含浏览器道与 Kiln v0.16 自研光栅道)→ **可用**(均已像素实测正常),玻璃层背后必须有实色或图;原生矢量交付(SVG/EPS/PPTX/旧 `dom`)、模式 W(公众号)→ 禁用,改「预模糊背景图 + 半透明色块」。

## 四、重组/拆分(黄海式错位)

逐字 `<span>` 化(必须 `display:inline-block`,transform 对行内元素无效):

```css
h1 span { display:inline-block; }
h1 span:nth-child(odd) { transform:translateY(-.12em); }
h1 span:nth-child(3)   { font-size:1.3em; transform:rotate(6deg); color:var(--c-accent); }
```

- **错位纪律**:单字位移控制在**字高 10%–20%**,过大松散;配合个别字换色/旋转/字号差造节奏。
- **重复残影**:伪元素复制层同向偏移 .06em + 描边(残影),静态写死偏移,不依赖动画。

## 五、其他标题手法速查

| 手法 | 要点 | 坑 |
|---|---|---|
| 挤压变形 | 逐字 `transform:scale(.82,1.18)`;或选窄体字 | 整行统一 scale 横向露缝 |
| 字重混排 | 个别字 `font-weight:900; font-size:1.2em` | 中文字体混排=加载多文件,等全部加载完再导 |
| 双色拼接 | clip-path 叠反色层,或硬停靠渐变字 | PDF 导出需 `print-color-adjust:exact` |
| 背景色块压字 | 行内色块 `padding:.1em .3em` + `-webkit-box-decoration-break:clone` | 色块间距用 line-height 调 |

## 六、导出安全总则(无头截图)

1. **backdrop-filter 按交付形态裁决**:位图交付(浏览器道与 Kiln v0.16 自研道)可用;原生矢量/模式 W 禁用,改预模糊图+色块(能力矩阵见 `modern-css-craft.md`);
2. **透明填充字禁 text-shadow**,一律 drop-shadow 或伪元素分层;
3. glitch/flicker 类:把"抖动瞬间"**写死为默认态**(伪元素直接给偏移与 clip-path,不写动画);
4. PDF/打印需 `print-color-adjust:exact`;
5. RGB 分离偏移 ≤3–4px,超过糊成重影。

> 具体特效配方(下拉投影/荧光/渐变投影/轮廓/背景块/描边/镂空/霓虹/故障)见 effects.md「文字特效」节。

## 七、V2.2.3 艺术字形引擎(`scripts/glyph_art.py`)

常规 CSS 字体做不到的非规整标题字,直接路由给 `scripts/glyph_art.py`(输出按 `--out` 后缀决定:`.svg` 可编辑矢量 / `.png` 透明 RGBA;`--seed` 确定性,stdout 单行 JSON):

| 子命令 | 用途 | 一行示例 |
|---|---|---|
| `ransom` | 勒索信/撕纸片单字拼贴(独立旋转、错位、缩放、撕纸多边形) | `python scripts/glyph_art.py ransom --font zcool-kuaile --text "PUNK NIGHT" --patch torn --jitter-deg 6 --scale-min 0.86 --out title.png` |
| `sticker` | 平滑外扩圆润贴纸字(精确 EDT,`*高亮*` 语法、双环描边、硬投影) | `python scripts/glyph_art.py sticker --font source-han-sans --text "关于*音乐节*" --border 15 --border-color "#FFFFFF" --inner-border 0 --out sticker.png` |
| `halftone-word` | 变径半调点阵主标(字形距离场 + 外扩光晕) | `python scripts/glyph_art.py halftone-word --font zcool-kuaile --text "ASCII" --angle 45 --out halftone.svg` |
| `arch-extrude` | 弧形/波浪 + 3D 挤出复古漫画字(粗描边 + 多步挤出 + 渐变) | `python scripts/glyph_art.py arch-extrude --font zcool-kuaile --text "时光机" --arc-deg 35 --out arch.svg` |
| `stroke-split` | 轮廓拆解 / 散落 / 换色 / 故障切片 | `python scripts/glyph_art.py stroke-split --font english-ranchers --text "UNDEFINED" --size 220 --fill "#161412" --out anchor.svg` |

**四条硬避坑**:

1. **中文禁用粗 `-webkit-text-stroke` 造圆润贴纸字**:拐角 miter 会炸出尖刺、细笔画被吃掉;改走 `glyph_art.py sticker`(平滑外扩模切边),或退回 `paint-order: stroke fill` 的细圈 / 8 方向 text-shadow 兜底。
2. **全角括号 `「」` 不得双重渲染**:伪元素 `data-text` 与装饰角标二选一,不要在已有全角引号的标题外再叠手绘括号/复制层,否则出现重影双框;宽度按 1em 计。
3. **严禁过宽霓虹光晕**:主标发光半径过大(多级大 blur / 大 spread)会把笔画糊成色雾;亮色主标 glow 半径 ≤0.12em,仅暗底使用。
4. **禁止用粗横条/故障切片把锚点英文大词切碎**:`stroke-split --glitch-slices` 只给非锚点短字或细条装饰;核心锚点大字(如 `UNDEFINED`)必须保持完整可读,半透明白条不得横切字形主体。

> PNG 艺术字是位图层:放进 HTML 前必须按 `naturalHeight / naturalWidth × cssWidth` 推算占位高度,全套合成纪律见 `references/compositing-and-tactile-craft.md`。

## 本册用到的脚本

| 脚本 | 何时用 | 一行示例 |
|---|---|---|
| `glyph_art.py` | 复杂非规整艺术字:`ransom` / `sticker` / `halftone-word` / `arch-extrude` / `stroke-split` | `python scripts/glyph_art.py sticker --font source-han-sans --text "关于*音乐节*" --border 15 --border-color "#FFFFFF" --out sticker.png` |

> 参数的权威说明在脚本自身 `--help`(不在此复制);全量索引见 `docs/scripts.md`。
