# artboard 视觉特效分册(43 式:fx- 34 + tx- 9,纯 CSS/SVG,静态渲染安全)

> **使用纪律:一图 ≤3 种特效;特效服务层级,不堆砌。**
> 纵深/厚度/伪3D(挤出/透视/遮挡造空间)→ `depth-3d.md`,本册不收纵深类配方。
> 全部为静态形态(**静态导出 = 快进到有限动画的终态**再截;`infinite` 动画的静态相位不确定——
> 实测依据见 `export.md` §已知行为。勿依赖动画中间帧)。

---

## 〇、货架格式:每条配方该带什么(选用速查在 §〇.2)

> 来源:hyperframes 的组件货架写法(见 `docs/adr/0028` 的资产说明)。它的价值在于:
> 配方不只有"怎么做",还要有"**什么时候用 / 什么时候千万别用**"——
> 后者的每一条都应是**QA 里真实发生过的误用**,不是理论禁忌。

**六个字段(新条目必须写全;既有条目按批次增量补)**:

| 字段 | 含义 | 反例(写得不合格的样子) |
|---|---|---|
| `what` | 它是什么(一句) | "很好看的效果" |
| `use_when` | 什么场合该用 | "想炫的时候" |
| `avoid_when` | **真实踩坑型**禁用场(一句) | "不要滥用"(不算,要说清什么情况会坏) |
| `variables` | 可调参数与默认值 | "颜色可调"(要说 default 值) |
| `pairs_with` | 常与什么搭 | 空着 |
| `cues` | 与哪条铁律/机检相关 | 空着 |

> 另外两条**全局护栏**(每条配方都受此限,不再逐条重复):**① 一图 ≤3 种特效**;
> **② 调色从本风格的 tokens 里 N 选 1,不做彩虹**。

**四条来自货架文件级的约定(照抄 hyperframes CATALOG 的用法说明,按 artboard 口径改写)**:

1. **先查货架再自造**:机制与某配方的 `use_when` 对上了就直接用它 —— **不要重写一遍**;
   只有货架上没有服务这个机制的组合,才自己写(并考虑把它补进货架);
2. **`avoid_when` 是硬约束,不是建议**:那些是 QA 里**真实发生过的误用模式**
   (`treat them as hard steers, not suggestions`)—— 撞上了就换配方,别"注意一点就行";
3. **弹性时长:多出来的时长是"持住",不是"放慢"**:一个 3.5s 的入场配方挂在 6s 的时间轴上,
   多出的 2.5s 应当变成**静止持住**,而不是把动画拉长 —— 拉长是廉价感的直接来源;
4. **变量只传你要改的**:每个变量都有默认值,只覆盖需要改的那几个;
   调色枚举(如 `accent`)必须映射到**本风格的 token 角色**上,不直接写 hex。

### 〇.2 选用速查(use_when / avoid_when / pairs_with)

| 配方 | use_when | avoid_when(真实误用) | pairs_with |
|---|---|---|---|
| `fx-noise` 噪点颗粒 | 数字感太干净、要胶片/印刷味 | **已叠加 2 层以上纹理时再加** → 画面发脏、导出后细点糊成灰雾 | fx-paper / fx-newsprint |
| `fx-halftone` 半调网点 | 波普/复古印刷底 | **网点尺寸 < 2px 时用于印刷交付** → 出片网点糊成灰 | fx-duotone / fx-newsprint |
| `fx-riso` 孔版错版 | 复古海报主标 | **可读性优先的标题** → 双色错位让字"重影",小字直接读不出 | fx-misprint / fx-noise |
| `fx-misprint` 文字错版 | 主标轻量复古 | 用在正文/小字 → 1px 错影把字糊掉;小字号别用 | fx-riso / tx-stroke |
| `fx-paper` 纸感底色 | 手账/杂志底 | 深色主题海报 → 暖底与暗色 tokens 冲突 | fx-noise |
| `fx-mesh` 网格渐变 | 当代海报底色 | **与 fx-aurora 同图** → 两级彩色底互相盖,谁都不清楚 | fx-noise / tx-knockout |
| `fx-aurora` 极光帷幕 | 大标题背后的氛围层 | **把内容包进模糊层** → 文字一起糊(模糊层必须独立放背景) | fx-mesh(二选一) |
| `fx-glass` 玻璃拟态卡 | 深色底 + 发布级克制 | **深色底上做玻璃卡** → 透明感丢失,只剩一块脏灰 | fx-frosted(二选一) |
| `fx-frosted` 磨砂白卡 | 浅底分层信息卡 | 深色主题 → 白卡突兀 | fx-glass(二选一) |
| `fx-neon` / `tx-neon` 霓虹 | 夜场/科技活动 | **与紫蓝渐变同时出现** → 一眼 AI(反味清单第 1 条) | fx-halation |
| `tx-glitch` 故障风 | 科技/赛博标题 | **中文小字或长句** → 错位后不可读;只给短标题 | fx-noise |
| `tx-knockout` 镂空字 | 字压图且图是主角 | 底图无对比细节 → 镂空后字读不出(先验证底图明暗) | fx-duotone |
| `fx-duotone` 图片双色调 | 多图色调不统一 | 产品图(要真实颜色) → 色偏让商品失真 | fx-noise |
| `fx-longshadow` 长投影 | 扁平图标/贴纸立体 | 大标题 → 长影抢视觉重量,压过内容 | fx-sticker |
| `fx-sticker` 贴纸白边 | 手账/社交封面 | **贴得四平八稳** → 失去"人贴上去的"松弛(要 -3°~3°) | fx-tape / fx-highlight |
| `fx-tape` 胶带 | 拼贴固定角 | 用在正式商务物料 → 廉价感(风格不符) | fx-sticker |
| `fx-highlight` 荧光笔划线 | 要点强调 | 划满整段 → 强调失效(强调色纪律:≤2 处) | fx-paper |
| `fx-emboss` 浮雕压印 | 名片/卡面质感 | 纯屏幕交付(小红书) → 细节在手机上丢失 | fx-frosted |
| `fx-chrome` / `fx-foil` 铬金/烫金 | 精品/发布主视觉 | **一图用两种金属** → 廉价堆砌;且一图 ≤1 处 | fx-glass |
| `tx-outline` / `fx-outline-stroke` 空心描边 | 超大标题、字压图 | **笔画细的字体 + 细描边** → 描边吃掉字形(中文空心字需 ≥4px 描边) | fx-mesh |
| `fx-grid` 网格坐标纸 | 工程/技术图纸感 | 与 halftone 同图 → 两种"格"打架 | fx-double-frame |
| `fx-double-frame` 双线框 | 版心卡 | 与 `fx-ticket` 同图 → 都是"框",重复 | fx-grid |
| `fx-newsprint` 报纸灰调 | 编辑/日报感版面 | 彩色主视觉上铺灰度 → 把主图也做灰,主角丢了 | fx-halftone / fx-noise |
| `fx-iridescent` 虹彩薄膜 | 潮牌/未来感小面积点缀 | 大面积铺 → 满屏油污感(它适合 ≤15% 面积) | fx-halation |
| `fx-halation` 光晕 | 发光体周围的柔光 | **给无光源的元素加光晕** → 光从哪来?逻辑不通就显假 | fx-neon / fx-lightleak |
| `fx-lightleak` 光斑漏光 | 胶片漏光/情绪化边缘 | 压在中文字面上 → 光斑吃掉笔画(只走边缘/角落) | fx-noise |
| `fx-velvet` 丝绒 | 高奢/夜间质感底 | 浅色主题 → 丝绒的暗部逻辑失效 | fx-glass |
| `fx-plasma` 星云等离子 | 太空/科幻底 | 与 `fx-aurora`/`fx-mesh` 同图 → 三套彩色底互相盖 | fx-mesh(二选一) |
| `fx-candy` 糖果条纹 | 儿童/甜品/夏日促销 | 用于商务或高端物料 → 风格完全不符 | fx-checker |
| `fx-checker` 棋盘格 | 潮流/像素、格纹底 | 与 `fx-grid` 同图 → 两种"格"打架 | fx-candy |
| `fx-starburst` 星芒爆炸贴 | 价格/上新这类"爆点"标记 | **一图两处以上** → 到处爆炸 = 没有重点 | fx-sticker |
| `fx-rings` 同心圆靶心 | 聚焦/仪式感背景 | 放在文字正后方 → 圆环与笔画互相干扰 | fx-grid |
| `fx-gradient-border` 渐变描边框 | 卡片/按钮的当代描边 | 连用两根以上 → 满屏描边,层级糊 | fx-glass |
| `fx-ticket` 票券打孔边 | 活动票根/优惠券 | 非票券语义的卡片也套 → 装饰无来由 | fx-double-frame |
| `fx-table-stripe` 表格行交替底 | 长表格可读性 | 行数 <5 时用 → 交替底反而更乱 | (纯排版,无配对) |
| `tx-shadow-drop` 下拉式模糊投影 | 标题下坠的重量感 | 小字用 → 影子比字还重 | tx-grad-shadow |
| `tx-glow` 荧光 | 灯管/夜场标题 | 与 `fx-neon` 同时用 → 两套发光叠加成糊边 | fx-neon |
| `tx-grad-shadow` 渐变投影 | 主标的"陷进纸面"感 | 正文/标签用 → 小字号看不清投影方向 | tx-shadow-drop |
| `tx-chip` 文字背景块 | 标签/分类/关键词锚定 | 一句完整文案也加块 → 阅读被切成碎片 | fx-highlight |
| `tx-stroke` 描边 | 字压图时的可读性兜底 | **描边宽度 ≥字重的 1/4** → 字形被吃掉(中文细体尤其) | tx-outline / fx-outline-stroke |

> **全 43 式已覆盖**(40 行,部分行合并了成对配方)。后续新增配方一律按 §〇 六字段写全;
> 补 `avoid_when` 时先在 `docs/review/` 记一条"哪次 QA 出的问题"——有出处的 avoid_when 才是真避免。

## 一、印刷质感

### fx-noise 噪点颗粒
万能"胶片感"顶层,压住数字味的平底。**叠最上层,`pointer-events:none`**。
```css
.fx-noise { position:absolute; inset:0; opacity:.06; mix-blend-mode:multiply; pointer-events:none;
  background-image:url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='120' height='120'%3E%3Cfilter id='n'%3E%3CfeTurbulence type='fractalNoise' baseFrequency='0.9' numOctaves='2'/%3E%3C/filter%3E%3Crect width='120' height='120' filter='url(%23n)'/%3E%3C/svg%3E"); }
```

### fx-halftone 半调网点
波普/印刷感背景。网点由密到疏。
```css
.fx-halftone { position:absolute; inset:0; pointer-events:none;
  background-image:radial-gradient(circle, var(--c-ink) 1.2px, transparent 1.3px);
  background-size:12px 12px;
  -webkit-mask-image:linear-gradient(115deg, #000 15%, transparent 60%); }
```

### fx-riso 孔版印刷错版
两色错位叠印,复古印刷的灵魂。双元素或双背景 + `multiply`。
```css
.fx-riso { position:relative; }
.fx-riso::before, .fx-riso::after { content:attr(data-text); position:absolute; inset:0; }
.fx-riso::before { color:var(--c-primary); transform:translate(-3px,-2px); mix-blend-mode:multiply; }
.fx-riso::after  { color:var(--c-accent); transform:translate(3px,2px);  mix-blend-mode:multiply; }
```

### fx-misprint 文字错版(单层版)
riso 的轻量版:主文字 + 1px 错位色影。
```css
.fx-misprint { text-shadow: 3px 3px 0 var(--c-accent), -2px -2px 0 var(--c-primary); }
```

### fx-paper 纸感底色
暖底 + 细噪(配合 fx-noise)。
```css
.fx-paper { background:
  radial-gradient(120% 90% at 20% 10%, #fffdf8 0%, var(--c-bg) 55%, #efe7da 100%); }
```

### fx-newsprint 报纸灰调
```css
.fx-newsprint { background:#ece9e2; color:#2b2a26; }
.fx-newsprint img { filter:grayscale(1) contrast(1.05); }
```

## 二、渐变与光学

### fx-mesh 网格渐变(Asymmetric Mesh)
多层 radial 叠加,当代海报底色之王。色值换 tokens。
```css
.fx-mesh { background:
  radial-gradient(60% 55% at 18% 22%, var(--c-primary) 0%, transparent 62%),
  radial-gradient(50% 45% at 82% 18%, var(--c-accent) 0%, transparent 58%),
  radial-gradient(70% 65% at 70% 88%, color-mix(in srgb, var(--c-primary) 55%, #fff) 0%, transparent 60%),
  var(--c-bg); }
```

### fx-aurora 极光帷幕
conic 大尺度色带 + 大模糊。**模糊层独立放背景,别包内容**。
```css
.fx-aurora { position:absolute; inset:-20%; filter:blur(60px); opacity:.75; pointer-events:none;
  background:conic-gradient(from 210deg at 30% 40%,
    transparent 0deg, var(--c-primary) 60deg, transparent 130deg,
    var(--c-accent) 200deg, transparent 280deg); }
```

### fx-iridescent 虹彩薄膜
多色相线性渐变 + 低对比,科技感文字块。
```css
.fx-iridescent { background:linear-gradient(100deg,
  #8ec5ff, #e0c3fc 30%, #ffd3e0 55%, #c3f0e0 80%, #fff3b0);
  filter:saturate(1.1); }
```

### fx-chrome 液态铬金文字
bg-clip 双渐变 + 高光切线。大标题专属。
```css
.fx-chrome { background:
  linear-gradient(175deg, #fdfdfd 8%, #a8b2bd 28%, #4d565f 46%,
                  #e8edf2 52%, #6b7480 68%, #22262b 88%);
  -webkit-background-clip:text; background-clip:text; color:transparent; }
```

### fx-foil 烫金箔
```css
.fx-foil { background:
  linear-gradient(100deg, #7a5a1e 0%, #d8b45a 22%, #fff0c2 38%,
                  #c9992e 55%, #8a6a24 72%, #e8c96a 100%);
  -webkit-background-clip:text; background-clip:text; color:transparent; }
```

### fx-halation 光晕
层叠 box-shadow,给主标或焦点图标。
```css
.fx-halation { box-shadow:
  0 0 18px  color-mix(in srgb, var(--c-accent) 55%, transparent),
  0 0 60px  color-mix(in srgb, var(--c-accent) 30%, transparent),
  0 0 140px color-mix(in srgb, var(--c-accent) 18%, transparent); }
```

### fx-lightleak 光斑漏光
```css
.fx-lightleak { position:absolute; inset:0; pointer-events:none; mix-blend-mode:screen;
  background:radial-gradient(42% 34% at 86% 8%, rgba(255,214,140,.55), transparent 70%),
             radial-gradient(30% 26% at 6% 92%, rgba(255,140,160,.35), transparent 70%); }
```

## 三、材质

### fx-glass 玻璃拟态卡片
深底 KV 的信息卡片标准件。**需要背后有色块才成立**。
```css
.fx-glass { background:rgba(255,255,255,.08); border:1px solid rgba(255,255,255,.22);
  border-radius:20px; backdrop-filter:blur(18px);
  box-shadow:0 8px 32px rgba(0,0,0,.35), inset 0 1px 0 rgba(255,255,255,.25); }
```

### fx-frosted 磨砂白卡
浅底版玻璃。
```css
.fx-frosted { background:rgba(255,255,255,.72); backdrop-filter:blur(14px);
  border:1px solid rgba(0,0,0,.06); border-radius:16px; }
```

### fx-neon 霓虹描字
深底 + 单色霓虹(强调色纪律:全图只给一个霓虹元素)。
```css
.fx-neon { color:#fff;
  text-shadow:0 0 6px #fff, 0 0 14px var(--c-accent),
              0 0 34px var(--c-accent), 0 0 80px var(--c-accent); }
```

### fx-velvet 丝绒
```css
.fx-velvet { background:
  radial-gradient(80% 60% at 50% 0%, color-mix(in srgb, var(--c-primary) 70%, #fff) 0%,
                  var(--c-primary) 45%, color-mix(in srgb, var(--c-primary) 55%, #000) 100%);
  box-shadow:inset 0 0 60px rgba(0,0,0,.45); }
```

### fx-plasma 星云等离子
conic + radial 混合,科技底纹。
```css
.fx-plasma { background:
  radial-gradient(40% 30% at 70% 30%, rgba(46,230,168,.5), transparent 70%),
  conic-gradient(from 90deg at 30% 70%, #2b1b5e, #7c5cff 90deg, #2b1b5e 200deg, #133 300deg, #2b1b5e); }
```

## 四、图形图案

> 本节配方是「怎么写」;这些几何背后的**构成语言**(等分/栅格/布尔/负形怎么想)见
> `vector-drawing.md §4.2`;要矢量交付时 conic 类配方(如 fx-starburst)的替代画法
> (点环/方块放射,内联 SVG 会栅格化)见 `vector-drawing.md §4.5`。

### fx-candy 糖果条纹
```css
.fx-candy { background:repeating-linear-gradient(45deg,
  var(--c-primary) 0 14px, transparent 14px 28px); }
```

### fx-checker 棋盘格
```css
.fx-checker { background:
  conic-gradient(var(--c-ink) 90deg, transparent 90deg 180deg,
                 var(--c-ink) 180deg 270deg, transparent 270deg);
  background-size:32px 32px; opacity:.08; }
```

### fx-starburst 星芒爆炸贴
促销爆炸贴主体。conic 硬停角等分。
```css
.fx-starburst { background:repeating-conic-gradient(var(--c-accent) 0 11.25deg, transparent 11.25deg 22.5deg);
  border-radius:50%; }
/* 用法:圆形色块垫底 + 此层旋转 11.25deg 叠加 */
```

### fx-rings 同心圆靶心
```css
.fx-rings { background:repeating-radial-gradient(circle at 50% 50%,
  var(--c-primary) 0 10px, transparent 10px 26px); }
```

### fx-grid 网格坐标纸
科技/工程感底纹。
```css
.fx-grid { background:
  linear-gradient(rgba(255,255,255,.07) 1px, transparent 1px) 0 0/ 48px 48px,
  linear-gradient(90deg, rgba(255,255,255,.07) 1px, transparent 1px) 0 0/ 48px 48px,
  var(--c-bg); }
```

### fx-gradient-border 渐变描边框
```css
.fx-gradient-border { border:2px solid transparent; border-radius:18px;
  background:linear-gradient(var(--c-bg), var(--c-bg)) padding-box,
             linear-gradient(120deg, var(--c-primary), var(--c-accent)) border-box; }
```

## 五、边框与装饰件

### fx-ticket 票券打孔边
优惠券标准件。两侧半圆挖孔。
```css
.fx-ticket { --r:14px; position:relative; background:var(--c-bg);
  -webkit-mask:radial-gradient(circle var(--r) at left 50%, transparent 97%, #000) left / 51% 100% no-repeat,
               radial-gradient(circle var(--r) at right 50%, transparent 97%, #000) right / 51% 100% no-repeat; }
```

### fx-sticker 贴纸白边
```css
.fx-sticker { background:var(--c-accent); border-radius:14px; padding:8px 18px;
  color:#fff; transform:rotate(-2deg);
  box-shadow:0 0 0 5px #fff, 0 6px 18px rgba(0,0,0,.18); }
```

### fx-tape 胶带
```css
.fx-tape { position:absolute; width:150px; height:36px; left:50%; top:-14px;
  transform:translateX(-50%) rotate(-3deg);
  background:rgba(255,255,255,.5); border-left:2px dashed rgba(0,0,0,.12);
  border-right:2px dashed rgba(0,0,0,.12); box-shadow:0 2px 6px rgba(0,0,0,.08); }
```

### fx-double-frame 双线框
```css
.fx-double-frame { outline:2px solid var(--c-ink); outline-offset:6px;
  border:1px solid var(--c-ink); }
```

## 六、文字效果

### fx-outline-stroke 空心描边大字
```css
.fx-outline-stroke { color:transparent; -webkit-text-stroke:2.5px var(--c-ink); }
```

### fx-longshadow 长投影
```css
.fx-longshadow { text-shadow:2px 2px 0 var(--c-accent), 4px 4px 0 var(--c-accent),
  6px 6px 0 var(--c-accent), 8px 8px 0 var(--c-accent), 10px 10px 0 var(--c-accent); }
```

### fx-duotone 图片双色调
```css
.fx-duotone { position:relative; overflow:hidden; }
.fx-duotone img { filter:grayscale(1) contrast(1.1); }
.fx-duotone::after { content:""; position:absolute; inset:0; mix-blend-mode:screen;
  background:var(--c-primary); }
.fx-duotone::before { content:""; position:absolute; inset:0; z-index:1; mix-blend-mode:multiply;
  background:var(--c-accent); }
```

### fx-emboss 浮雕压印
```css
.fx-emboss { color:var(--c-bg);
  text-shadow:1px 1px 0 rgba(255,255,255,.6), -1px -1px 1px rgba(0,0,0,.35); }
```

### fx-highlight 荧光笔划线
关键词高亮标准件(小红书知识卡常用,比整块底色更"手写感")。
```css
.fx-highlight { background:linear-gradient(transparent 60%, var(--c-accent) 60%);
  padding:0 4px; border-radius:3px; }
```

### fx-table-stripe 表格行交替底
对比/分级型知识卡的行分隔(比边框线更轻)。
```css
.fx-table-stripe tr:nth-child(even) { background:rgba(0,0,0,.035); }
```

---

## 七、文字特效九式(全部假设标题带 data-text 属性;导出安全见 title-fx.md)

### tx-shadow-drop 下拉式模糊投影
```css
.tx-drop { text-shadow:0 12px 28px rgba(0,0,0,.35); }
/* 透明填充字改用: filter:drop-shadow(0 12px 28px rgba(0,0,0,.35)); */
```

### tx-glow 荧光
```css
.tx-glow { color:#fff; text-shadow:0 0 7px #fff, 0 0 10px #fff, 0 0 21px #fff,
  0 0 42px var(--c-accent), 0 0 82px var(--c-accent), 0 0 102px var(--c-accent); }
```
灯芯白色小模糊 + 主色逐级大模糊;**仅深底可用**(浅底发灰)。

### tx-grad-shadow 渐变投影
text-shadow 不支持渐变——伪元素垫层:
```css
.tx-gs { position:relative; z-index:1; }
.tx-gs::before { content:attr(data-text); position:absolute; left:.04em; top:.04em;
  z-index:-1; color:var(--c-primary); }
```
两层字号字重必须严格一致。

### tx-outline 轮廓(空心字)
```css
.tx-outline { color:transparent; -webkit-text-stroke:2px var(--c-ink); }
```
中文细体配 `paint-order:stroke fill`;杂乱背景上加半透明底色块。

### tx-chip 文字背景块
```css
.tx-chip { display:inline; background:var(--c-ink); color:#fff;
  padding:.08em .25em; -webkit-box-decoration-break:clone; box-decoration-break:clone; }
```
多行断开逐行补块;行高 ≥1.6。

### tx-stroke 描边
见 title-fx.md 第一节(paint-order 方案/伪元素多层方案/阴影兜底)。

### tx-knockout 镂空(透明字露底图)
```css
.tx-knockout { background:url(img/hero.jpg) center/cover;
  -webkit-background-clip:text; background-clip:text;
  -webkit-text-fill-color:transparent; color:#888; }
```
字内必须"有东西可露";真挖洞露页面背景用 `mix-blend-mode:screen`(黑底白字)。

### tx-neon 霓虹
```css
.tx-neon { color:#fff; border:2px solid #fff; border-radius:8px; padding:.2em .5em;
  text-shadow:0 0 7px #fff, 0 0 14px var(--c-accent), 0 0 34px var(--c-accent);
  box-shadow:0 0 8px #fff, inset 0 0 8px #fff, 0 0 24px var(--c-accent), inset 0 0 24px var(--c-accent); }
```
灯管=描边+内外发光;暗底专属;flicker 动画导出时禁用定格。

### tx-glitch 故障风
```css
.tx-glitch { position:relative; color:var(--c-ink); }
.tx-glitch::before, .tx-glitch::after { content:attr(data-text); position:absolute; left:0; top:0; }
.tx-glitch::before { color:var(--c-ink); text-shadow:-2px 0 #f0f;
  clip-path:inset(0 0 55% 0); transform:translateX(-3px); }
.tx-glitch::after  { color:var(--c-ink); text-shadow:2px 0 #0ff;
  clip-path:inset(55% 0 0 0); transform:translateX(3px); }
```
【硬】**把"抖动瞬间"写死为默认态**(不写 clip-path:inset(0 0 0 0) 的普通态);RGB 偏移 ≤4px。

## 八、V2.2.3 程序化与 ROI 后期特效索引(位图层)

> 纯 CSS/SVG 特效货架到此 43 式为止(上方 §〇–§七);**纸张肌理、撕边、印刷颗粒、照片局部着色、破框与模切**必须走向量/位图程序化生成器,不要把复杂材质硬写成 CSS/SVG。合成配方与实测参数见 `references/compositing-and-tactile-craft.md`。

| 脚本 | 子命令 / 能力 | 典型用途 | 一行示例 |
|---|---|---|---|
| `procedural_fx.py` | `brush-stroke`(highlighter / dry-brush / underline / scribble)、`torn-paper`(纤维撕边,支持 `--mask-only`)、`paper-crumple`(white / kraft / xuan / newsprint)、`riso-grain`(chromatic / dust / roller-skip / halftone-burst)、`tape`、`ascii-field`、`rough-frame`(SVG 手绘抖动框) | 复印颗粒、撕纸蒙版、揉皱纸、胶带、干刷、半调放射 | `python scripts/procedural_fx.py riso-grain --style dust --color "#FFFFFF" --density 0.42 --width 640 --height 3200 --out grain.png` |
| `roi_shader.py` | `apply` / `multi-roi`;8 种着色器:`thermal`、`op-wave`、`halftone`、`dither`、`duotone`、`glitch-rgb`、`crt-scanlines`、`hud-tint` | 照片/3D 底图多 ROI 后期;ROI 落在主体几何区、不重叠、不落空白黑底 | `python scripts/roi_shader.py multi-roi --in main.jpg --rois rois.json --out main_roi.png` |
| `popout_compose.py` | `die-cut`(smooth 平滑外扩 / deckled 手撕边 + `--offset-shadow` + `--contact-shadow`)、`frame-popout`(polaroid / browser / card / circle + `--tilt` / `--popout-top` / `--caption`) | 模切贴纸、波普偏移剪影、破框人像 Z 轴景深 | `python scripts/popout_compose.py frame-popout --in singer.jpg --out frame.png --frame polaroid --tilt -4 --popout-top 0.28` |
| `gradient_engine.py` | `generate`(`linear` / `radial` / `conic` / `mesh`,OKLCH 等 8 空间,`--dither` 输出 PNG/CSS/SVG)、`extract`、`recolor` | 深空 mesh 底、彩色辉光、体积光束、照片取色/染色 | `python scripts/gradient_engine.py generate --shape mesh --space oklch --dither --format png --width 640 --height 1600 --out bg.png` |

**两条跨配方硬规则**:

1. **底纹压淡天花板**:叠在正文/小字下方的倾斜报纸、微字或复印底纹,对比度必须压至 **≤18% / 不透明度 ≤0.45**,严禁高反差黑字底纹吃掉前景文案;小字叠在底纹上补 2–4px 白色柔光 `text-shadow`。
2. **白纸白点下限**:`paper-crumple` multiply 或撕纸褶皱层不得把白纸压成脏灰;纸面最亮区应保持 `#ECEAE4` 以上体感(压低褶皱不透明度 ≤0.35、提亮/降温对比度,或降低 `torn-paper --crumple` 强度)。渐变透明边须在 `@0.66` 前把 alpha 归零,防止径向辉光出现硬矩形框。

## 附:导出适配注意

1. `backdrop-filter`:位图交付双车道(浏览器道 + Kiln v0.16 自研道)均可用(原生矢量 SVG/EPS/旧 `dom` 与模式 W 禁用,口径见 `design-core.md §四`);玻璃层背后必须有实际色块,纯白底上等于隐身。引擎能力全表见 `modern-css-craft.md`。
2. `mix-blend-mode` 叠层导出稳定;**避免 `filter: blur()` 直接包文字**(会糊)。
3. 细密纹理(halftone 12px 以下)在 scale=1 长图上可能出现摩尔纹——长图用 ≥14px 网距或 scale=2。
4. 所有特效层一律 `pointer-events:none`(虽然没有交互,保持习惯)。

## 本册用到的脚本

| 脚本 | 何时用 | 一行示例 |
|---|---|---|
| `procedural_fx.py` | 撕纸边/揉皱纸/孔版颗粒/干刷/胶带/ASCII 场/手绘抖动框 | `python scripts/procedural_fx.py torn-paper --out torn.png --edge all --seed 7` |
| `roi_shader.py` | 照片与 3D 底图的多 ROI 像素着色后期 | `python scripts/roi_shader.py apply --in main.jpg --shader duotone --out out.png` |
| `popout_compose.py` | 模切贴纸、偏移剪影、破框人像景深合成 | `python scripts/popout_compose.py die-cut --in model.jpg --out cutout.png --border-width 28 --offset-shadow "#FF2E93,14,10"` |
| `gradient_engine.py` | 感知渐变底图、径向辉光、网格渐变 PNG/SVG/CSS | `python scripts/gradient_engine.py generate --stops "#9383CA,#F6E9BF" --space oklch --format png --width 640 --height 1600 --out bg.png` |

> 参数的权威说明在脚本自身 `--help`(不在此复制);全量索引见 `docs/scripts.md`。
