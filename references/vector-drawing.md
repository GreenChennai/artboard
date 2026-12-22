# artboard 矢量绘制分册(几何构成 · 图标语言 · 插画语言)

> **单一真相源声明(画 vs 导,互指不重叠)**:本册只管「**怎么画**」——CSS 形 vs SVG 路径的
> 选择判据、几何构成法、图标语言、插画语言;「**怎么导**」(九格式能力矩阵 / 矢量安全五条禁令 /
> 验收清单)是 `vector-export.md` 的地盘,本册一条不重复,只在 §4.5 做「画的时候就避开」的对齐。
> 与相邻分册的分工:`effects.md` 管几何**特效配方**(星芒/棋盘的 CSS 写法),本册管**构成语言**
> (这些几何为什么这样组织);`assets/icons/` 与 `assets/illustrations/` 是**素材本体**
> (找图与改色见 `references/materials.md`),本册讲**自绘时的语言规范**;版面骨架(动线/网格/留白)
> 归 `composition.md`;等距块/立方的伪3D 画法归 `depth-3d.md` 手法 4;图标实心 vs 描边的品牌纪律
> 归 `brand-system.md §五`。
> 节号 4.0–4.6 是**固定引用坐标**:其他文件指向本册一律用此节号(如「vector-drawing.md §4.2」),后续增补不重排。

> **R8 路线总览（R9 精修）**：复杂有机装饰默认先看 §4.9「四路矢量与图形素材生产决策矩阵」——有机丝带/蝴蝶结/道具走 AI 赛璐璐矢量风原画 + `svg_vectorize.py redraw/qa`，波普网点走 `halftone_craft.py`；纯几何/结构/文字轮廓继续走确定性数学 SVG。**VECTOR-HALFTONE-R9 定版**：半调小球全引擎统一 **纯平波普球（Pop Flat）**（无立体珠光/无径向渐变/无晶点）；普通造型 1–4 屏、素材类 3–5 屏（最低 3 屏）；Cel-Vector 内部色块改 **定向渐变 + 羽化不透明度（smooth）**，外轮廓仍 100% 锐利硬裁切。
>
> **可选高配 AI 矢量引擎（OmniSVG）**：若用户在 Artboard Studio「设置 → AI 矢量引擎」中开启 OmniSVG 且探测就绪，绘制矢量图形 / 插画 / 图标前**先走 `scripts/omnisvg_bridge.py route/generate`**：
> 先运行 `python scripts/omnisvg_bridge.py route --task illustration --brief`（任务类型可为 `icon` / `ornament` / `illustration` / `text_to_svg` / `image_to_svg`）；
> 返回 `engine: "omnisvg"` 时调用 `python scripts/omnisvg_bridge.py generate --task text-to-svg --prompt "…" --out <svg_path>`（或 `--task image-to-svg --image <path>`），产出 SVG 会经 XML 验真、剥离 `<script>` / `on*=` 危险属性并补齐 `xmlns` / `viewBox` 后原子写入。
> 未开启、未安装、探测未就绪或生成失败 / 超时（非严格模式返回 `used_engine: "fallback_required"`）时，**无缝回退至 Artboard 原生 Agent + 知识库 + `scripts/vector_ornaments.py` 确定性 SVG 工具**，按本册 §4.0–§4.8 的原生流程继续。

## 4.0 第一原则:矢量是用来"构造"的,不是"描摹"的

矢量图 = **几何关系的组合**。好的矢量图每一根线、每一个角都有理由:对齐某条网格线、
等分某个圆、落在一个比例点上。**说不出构成理由的线,就是噪音**——这是矢量绘制与
"随手放个装饰"的分界线。

**媒介判断**(先选对工具,再谈画法):

| 画面内容 | 用什么 | 理由 |
|---|---|---|
| 能用几何构造描述(圆/方/三角/网格/等分放射/负形) | **矢量**(本册) | 放大不糊、换色改一个 token、可进矢量交付 |
| 写实质感(光影/纹理/食品/人物照片) | **位图**(照片素材) | 写实感来自连续色调与不规则细节,贝塞尔曲线描述它们既低效又假 |
| 人物/吉祥物的插画感 | 素材包优先(`materials.md §4`);自绘走 §4.4 | 自绘只走极简几何/单线语言;写实人物交给照片 |

> **别用矢量硬画照片。**理由:这是工具错配,不是耐心问题——堆再多路径也换不来照片的
> 真实质感,只会得到一张塑料感仿品。一句话判断:**能用几何关系说清楚的,画;说不清楚的,拍。**

## 4.1 CSS 形还是 SVG 路径?(选择判据)

两者都能画几何,判据是**"谁表达这个形状更直接"**:

| 场景 | 用 | 理由 |
|---|---|---|
| 简单几何:矩形/圆/三角/线条 | **CSS**(`border-radius`/`border`/`transform`) | 零标记、tokens 直上、Kiln 支持好 |
| 重复图案底纹(条纹/网点/同心圆/棋盘) | **CSS 渐变**(`repeating-*`,配方见 `effects.md`) | 一行 background,天然平铺可缩放 |
| 复合路径 / 曲线 / 自定义形状 / 图标 | **内联 SVG**(`<path>`/`<circle>`) | 路径精确可控,`currentColor` 全局换装 |
| 真布尔运算(差集/交集/挖孔) | **SVG 原生**(`fill-rule`/`<clipPath>`) | CSS `mask`/`clip-path` 只能"覆盖式裁切",算不出形;仅限 SVG 作独立资产(图标文件/外部插画) |
| **目标产物含矢量交付**(SVG/EPS/AI) | **DOM 盒子几何**(实色/圆角/边框/不透明渐变) | 2026-09-21 实测(§4.5 探针):本管线 Kiln 矢量道把内联 `<svg>` 子树整体栅格化、`transform:rotate` 退化为包围盒;**轴对齐盒子(rect+rx)才是矢量道活下来的形状词汇** |
| conic 类放射/星芒,且要矢量交付 | 换构成:点环/方块放射(§4.2),或改位图交付 | `conic-gradient` 是五禁令第④条;楔形路径只有内联 SVG 能画,而内联 SVG 进矢量道会被栅格化(§4.5) |

> **首选 CSS,只在"CSS 表达不了这个形状"时才上 SVG。**理由:CSS 形零标记零文件,
> scaffold 的 tokens 直通;SVG 路径可读性成本高,别用它画一个 `border-radius` 就能画的圆。

## 4.2 几何构成法:基本形 → 布尔 → 变换

一切复杂几何都是三步:**基本形**(圆/方/三角/线)→ **布尔**(并/差/交)→ **变换**(旋转/复制/阵列)。
动手写码前先把目标形状拆成这三步;拆不出来,说明它多半不是矢量该干的事(回到 §4.0)。

### 布尔与变换:CSS / SVG 双列速查

| 操作 | CSS 写法 | SVG 写法 |
|---|---|---|
| 差集(挖孔) | `mask` / `clip-path: polygon()` | `<path fill-rule="evenodd">`(外形与孔写进同一条路径) |
| 交集 | 多层 `mask` 叠加 | `<clipPath>` + `<use>` |
| 并集 | 多层直接叠加(视觉合并) | 合并为一条 `<path>` 或同组 `<g>` |
| 旋转/复制/阵列 | `transform: rotate()` × N 个元素 | `<use href="#x" transform="rotate(30 12 12)">` |

> **要矢量交付的形状,布尔改用"负空间拼法"**:孔洞 = 盒子拼出的空底(方框挖圆孔 = 四条
> 边盒子围出框,中间空底就是孔)。理由:`evenodd`/`clipPath` 这些 SVG 原生布尔只活在
> "SVG 作独立资产"里;进本管线 HTML 矢量交付,内联 `<svg>` 会被整体栅格化(§4.5 实测),
> CSS mask/clip-path 也活不下去——负空间拼法是唯一全道通行的"差集"。

### 构成四法(让"画得出来"变成"画得好看")

1. **等分**:圆的 6/8/12 等分 → 放射/齿轮/花瓣。呼应 `composition.md` 放射动线(中心偏离
   几何中心 1/6–1/4,正中心=呆);**放射线 ≤24 根**,再多糊成一圈;
2. **栅格**:所有图形吸附同一网格(8/12/24/48px 系),圆心落格点。理由:差 3px 的"差不多
   对齐"读作失误,差 24px 的错位才读作节奏——半对齐是几何构图第一大杀手;
3. **黄金比**:主/次图形的尺寸与位置按 1:1.618(简化 3:5 / 5:8)分配。理由:精致感来自
   **关系可复算**,不是元素本身华丽;
4. **负形**:留白本身就是图形(与 §4.4 正负形同源)。理由:负形是最低成本的"巧"——不增加
   任何元素,只重新分配"什么不被画"。

```html
<!-- 例:等分点环 + 负空间拼框(完整案例见 assets/cases/vector-case.html)
     全部轴对齐 DOM 盒子 —— 矢量道唯一全存的几何词汇(§4.5 实测) -->
<div class="dot" style="left:518px;top:2px"></div>    <!-- 等分:12 枚点,圆心(528,240)
     半径 228,每 30° 一枚(三角函数算坐标,取整 px)…… -->
<div class="bar" style="left:96px;top:336px;width:192px;height:48px"></div>   <!-- 框·上 -->
<div class="bar" style="left:96px;top:480px;width:192px;height:48px"></div>   <!-- 框·下 -->
<div class="bar" style="left:96px;top:384px;width:48px;height:96px"></div>    <!-- 框·左 -->
<div class="bar" style="left:240px;top:384px;width:48px;height:96px"></div>   <!-- 框·右;中空 96×96 = 孔 -->
<!-- .dot{position:absolute;width:20px;height:20px;border-radius:50%;background:var(--c-primary)}
     .bar{position:absolute;background:var(--c-primary)} —— 颜色走 tokens -->
```

> 需要 `evenodd` / `<clipPath>` 真布尔的场景 = SVG 作**独立资产**(图标文件、外部插画)，
> 那里才写 `<path fill-rule="evenodd">`(双列速查表)——不要内联进要矢量交付的 HTML。

**构成纪律(3 条)**:

1. 放射线 ≤24 根(`composition.md` 既有红线);
2. 一张图只用**一套栅格、一个比例关系**——两套栅格 = 两个秩序打架,画面立刻散;
3. 单个图形只做**一次布尔**(外形 + 孔);更复杂的形状拆成多个图形叠放。理由:多层嵌套
   布尔读不出形,只读得出乱——观者不负责解谜。

## 4.3 图标语言统一(Tabler 基准 7 项 + 24px 并排校验)

混用不同来源的图标(有的实心有的描边、线宽 1.5 与 2.5 混排)= 一眼业余。
`assets/icons/` 的 63 枚全是 Tabler——统一到它的语言成本最低,**新画图标也按同一语言画**:

| # | 维度 | 规范(Tabler 基准) | 违反的后果 |
|---|---|---|---|
| 1 | **线宽** stroke-width | 统一 **2**(24 viewBox 基准),不混 1.5/2.5 | 粗细混排,整组发"花" |
| 2 | **圆头语言** | 端点 `stroke-linecap:round` + 拐角 `stroke-linejoin:round`(总是成对出现,合并记忆) | 方头圆头混排 = 两套字体 |
| 3 | **视觉补偿** | 同标称尺寸下,圆形类比方形**略大**(直径 +2%)才等大 | 圆图标永远看着"瘦一圈" |
| 4 | **像素对齐** | 关键坐标落整数 px(24 栅格),避免半像素坐标 | 导出后线条发虚发灰 |
| 5 | **颜色** | `stroke="currentColor"` + CSS `color`(tokens)上色 | 写死 hex,换主题全崩 |
| 6 | **实心 vs 描边** | 一套物料**只用一种**(同 `brand-system.md §五` 第 6 项) | 实心描边混排 = 两套系统 |
| 7 | **栅格框** | 统一 viewBox(24×24),图形四周留等量留白(内容区 ≈20×20) | 有的顶格有的缩一团,大小不一 |

内联模板(Tabler 原样即合规,不要手改属性):

```html
<svg width="24" height="24" viewBox="0 0 24 24" fill="none"
     stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
  <path d="…"/>
</svg>
```

**缩到 24px 并排校验法**(一组图标画完必做):把整组并排缩到 24px,看三件事——
线宽一致吗?视觉大小一致吗?有没有一枚"重"或"轻"的?
理由:图标缺陷在 48px 以上会被细节掩盖,24px 是图标的"素颜镜"——最小使用尺寸下站得住,图标才成立。

**混源禁令**:同屏不混第二来源的图标(FontAwesome / MD / 系统图标…)。理由:每个图标库的
线宽、端点、透视角度是一套私有语言,单枚再好看,混排整组必乱;缺图标时按 Tabler 语言
**补画一枚**,而不是引入第二套语言。

> **矢量交付注意**:内联图标进 Kiln 矢量道会被整体栅格化为小图(§4.5 实测)——视觉完整、
> 位置正确,但不再是可编辑路径;要"真矢量图标"需在设计工具里以原生路径交付,超出本管线;
> 位图交付(PNG/JPG)完全不受影响。

## 4.4 插画语言(5 种手法 + 与素材包的关系)

| 手法 | 做法 | 适用 | 关键纪律 |
|---|---|---|---|
| **正负形** | 图形与背景互为形状(脸与花瓶),主体与底色都参与造型 | 概念海报、隐喻 | 负形轮廓必须一眼可读;含糊的负形不如没有 |
| **极简几何插画** | 人物/物体拆成圆+方+三角拼装 | 科技/科普/扁平 | 形状词汇 ≤3 种基本形;颜色全走 tokens |
| **手势化** | 粗线条 + 轻微不规则(路径控制点 ±2% 抖动,**不用滤镜**) | 手账/亲切 | 不规则要"构造出来";滤镜糊出来的抖是假手绘 |
| **单线画** | 一笔画完、线宽均匀、不闭合 | 极简/文艺 | 线必须真"一笔"(连续 path);三段拼接的假一笔会被看穿 |
| **可拼装** | 部件化分组(发型/姿势/服装),换部件即换角色 | 吉祥物/人物 | `assets/illustrations/` 的 Open Peeps 就是这门语言的成品库 |

**与素材包的关系**:`assets/illustrations/` 三套(Open Peeps / Open Doodles / unDraw;找图与
改色用法见 `materials.md §4`)是**起点,不是终点**——优先改 fill 换品牌色直接用;素材缺元素时
**按同一语言补画**(如给 unDraw 场景补一枚同语言的几何道具),而不是引入第四套画风。
插画上版后的纪律(色调统一、数量上限)仍归 `materials.md §5`,本册不管上版。

## 4.5 与矢量交付对齐:画的时候就避开五禁令

> 本册所有画法都要能活着过 `vector-export.md §4` 的矢量安全清单。五禁令在**画的时候**避开,
> 比导出后救回来便宜十倍:

| `vector-export.md §4` 禁令 | 画法侧替代 | 为什么禁(理由) |
|---|---|---|
| ① 硬切透明渐变(transparent 端点) | 用不透明等价色(`color-mix` 调到底色),或拆成两段实色 | 矢量端渐变转实色,渐变断裂穿帮 |
| ② mix-blend-mode | 目标色直接算出来写进 tokens(`color-mix` + 对比度复核) | PDF/EPS 无混合语义,整层脏色 |
| ③ 渐变字(background-clip:text) | 文字纯色;渐变感由**背景几何层**承担(渐变在形状上,不在字上) | 矢量化丢字/退纯色 |
| ④ conic-gradient | 位图交付:`repeating-conic` / 楔形 `clip-path` 拼皆可(fx-starburst 原配方);**矢量交付:换构成——点环/方块放射(§4.2)**,内联 SVG 楔形也救不了(进矢量道同样栅格化,见下表) | conic 解析为降级填充,打印即丢 |
| ⑤ alpha 渐变 stop 压圆角 | 阴影/发光与圆角分层(软投影独立一层,不压圆角) | 圆角边界出杂边 |

**结论:矢量绘制三板斧——纯色 + 盒子几何 + 不透明渐变。**需要混合模式/透明渐变的富质感
画面,说明这张图该走位图交付(PNG),五禁令自然不再约束它。

### 矢量道几何边界(2026-09-21 探针实测)

> 探针:`scaffold` 冒烟项目 + 8 项单能力样例,`python scripts/ai_export.py <项目>/src --svg`
> 与 kiln-cli `export --engine native --format SVG` 各导一次、解析 SVG 源码。
> 与 `depth-3d.md §六`(clip-path/mask/text-shadow 的双道矩阵)拼起来是完整边界:

| 画法 | 浏览器 dom 道(auto 默认) | native 道(--engine native) |
|---|---|---|
| 文本 | ✅ 真文本 `<text>` | ❌ 整篇丢弃(输出标 degraded) |
| DOM 盒子实色 / 边框 | ✅ `rect` + stroke 双 rect | ✅ 同左 |
| `border-radius`(含 50% 圆) | ✅ `rect rx`(圆 = rx=宽/2) | ✅ 更好:真 `ellipse` |
| 不透明线性渐变 | ✅ `fill="url(#g)"` 矢量渐变 | ✅ 同左 |
| `transform:rotate` | ❌ 退化为轴对齐包围盒(旋转丢) | ✅ `transform="rotate()"` 保留 |
| `clip-path` / `mask` | ❌ 栅格化为 `<image>` / 丢失 | ❌ 丢失(退回完整矩形) |
| `box-shadow` | ❌ 原生 SVG 丢弃并告警(PDF/AI 默认 `dom-v2` 路线支持) | ❌ 原生 SVG 丢弃并告警(位图自研道已支持) |
| 内联 `<svg>`(几何 / 图标) | ❌ 整体栅格化为 `<image>` | ❌ 冻结占位块 |

**两道分工**:带文字的海报只有 dom 道可用(文字是海报主体)→ 矢量交付的几何词汇 =
**轴对齐盒子 + 圆角 + 边框 + 不透明渐变 + 真文本**;旋转 / 布尔 / 图标路径三样进矢量稿
要么丢、要么变图。纯几何无文字的资产可走 native 道拿到 `ellipse` 与旋转。
**画法结论**:要矢量交付的图,等分用点环不用旋转射线,挖孔用负空间拼法不用 evenodd,
图标接受"小图内嵌"或改位图交付——都在画的时候选,不到了导出才救。

## 4.6 矢量绘制自检(5 条)

1. **能几何描述吗?**——说不出构成关系(等分/栅格/比例/负形)的"矢量图",多半该换照片(§4.0);
2. **图标语言统一了吗?**——§4.3 七项过一遍;缩到 24px 并排,看不出任何一枚异类;
3. **布尔/遮罩安全吗?**——矢量交付的孔洞用负空间拼法(§4.2),没用 mask/clip-path/内联 SVG 拼形;
4. **颜色走 tokens 吗?**——`currentColor` / `var(--c-*)`,成图没有游离在 tokens 之外的裸 hex;
5. **矢量交付活下来了吗?**——跑 `python scripts/ai_export.py <项目>/src --svg`,打开 SVG 源码:
   盒子几何仍是 `rect`/`ellipse`(旋转/图标栅格化属已知边界,见 §4.5 表)、文字仍是真文本
   (再对拍 `vector-export.md §5` 验收清单)。

## 4.7 插画质量 rubric(自评 1–5 分,≥4 才交付)

> 机检(`check_svg.py`,9 项结构)管"不出低级错",本表管"画到什么程度算好"。
> 两者都过才算过质量门;总分按五项**最低分**计(短板决定观感)。

| 维度 | 5 分判据 | 3 分 | 1 分 |
|---|---|---|---|
| **构成有理由** | 每条线都能说出对齐/等分/比例依据 | 部分能说 | 说不出 |
| **负形可读** | 留白形状一眼可辨且服务于主体 | 可辨但弱 | 无负形意识 |
| **单一形状语言** | 形状词汇 ≤3 种且贯穿全图 | 4 种 | 混搭多种 |
| **缩小可辨** | 缩到 24px 仍能读懂主体 | 48px 可读 | 缩即糊 |
| **风格统一** | 与同屏其余元素同语言 | 略跳 | 明显两套 |

**自绘前的构成七步**(素材确实没有才画;先查素材源 `fetch_svg.py`,materials.md §4):
定网格(8/12/24/48 系,草稿层交付前删)→ 拆基本形(形状词汇 ≤3)→ 定关系(等分/黄金/负形,
一次一套,坐标取整 px)→ 上布尔(挖孔用负空间拼法,§4.2)→ 补语言(图标 7 规范/插画 5 手法)
→ 双排校验(48px/24px)→ 过质量门(`check_svg.py` 全绿 + 本表 ≥4)。

## 4.8 两条交付路线的画法决策树(画之前选,不在导出后救)

> 依据 §4.5 双道实测表 + `vector-export.md §4` 五条禁令。"反复修改才能用"的根治:
> **动笔前**先定路线,别按"好看"画完再被引擎墙吃掉。

```
目标产物含矢量(SVG / EPS / AI / 可编辑 PDF)?
├─ 否 →【位图路线】
│     内联 <svg> / clip-path / mask / box-shadow / 混合模式 全可用
│     → 按"好看"画;注意:动画 clip-path 仍限 inset/circle/ellipse(video-motion.md §三)
└─ 是 →【矢量安全路线】
      只用:轴对齐盒子 + border-radius + 边框 + 不透明渐变 + 真文本
      · 等分 → "点环",不用"旋转射线"(rotate 在 dom 道退化包围盒,§4.5)
      · 挖孔 → "负空间拼法",不用 evenodd / clipPath / mask
      · 图标 → 接受"小图内嵌"(栅格化),或该图改位图交付
      · 需要混合模式 / 透明渐变 → 说明走位图交付(五禁令自然不再约束)
```

---

## 附:参考案例与提示

案例:`assets/cases/vector-case.html`(几何构成四法 + Tabler 图标组 48px/24px 双排校验,
渲染机检通过;SVG 导出后盒子几何逐形可辨、文字真文本,图标按 §4.5 已知边界栅格化为小图)。

- **硬提示**:主视觉全部用轴对齐 DOM 盒子——主圆 `border-radius:50%`(384px),等分 =
  12 枚 20px 点环(圆心间距半径 228、每 30° 一枚,坐标取整 px),挖孔 = 四条边盒子拼出
  192 方框(中空 96×96,孔内透出 60px accent 圆点,96:60=1.6 即 φ),负形 = 3×3 块只填
  四角与中心、空格读作十字(右列越出画框 = 出血);颜色一律 tokens/currentColor;图标统一
  stroke-width 2 + round + currentColor;全图特效 0 种(几何本身就是主视觉)、字体 2 款、
  强调 2 处。
- **软提示**:品牌「构成实验室」,三词人格:理性、精密、克制;参照包豪斯基础课的构成练习与
  瑞士海报的网格秩序;深底紫夜的几何感,像一间深夜亮着灯的制图室。

## 4.9 R9 权威口径（承接 R8）：四路矢量与图形素材生产决策矩阵 · 纯平波普球 · Cel-Vector 内部柔化（VECTOR-HALFTONE-R9）

> 本节为 V2.3.1 VECTOR-PARADIGM-R8 确立、并由 **VECTOR-HALFTONE-R9** 精修定版的永久路线口径。**数学公式适合几何底纹、结构件与字形排版；复杂有机动漫丝带、蝴蝶结、魔法道具不要再用公式硬拧。** 遇到复杂有机装饰，默认走「AI 生成干净赛璐璐矢量风原画 → `svg_vectorize.py redraw` 重绘 → `qa` / `--auto-tune` 视觉检定微调 → `recolor` 换色」；潮流波普/印刷网点素材走 `halftone_craft.py` 多色半调小球引擎。
>
> **R9 两项用户定版硬口径**：① 半调小球**彻底移除立体感/晶透珠光球**，全引擎唯一输出 **纯平波普球（Pop Flat / `pop-flat`）**——纯单色实心 `<circle fill="#RRGGBB"/>`，绝不输出 `ht_grad_*` 径向球体渐变或 `data-role="glint"` 晶点；② Cel-Vector 默认 `--blend-mode smooth`：外轮廓用单一 `<clipPath id="{uid}_outer_clip">` 100% 锐利硬裁切，内部非线稿色块使用**真实原图定向 `linearGradient` 渐变 + 被裁切的 `feGaussianBlur` 内部羽化/不透明度过渡**，线稿 `slot=line` 在顶层保持零模糊。

### 4.9.1 四路决策矩阵（先选路，再动手）

| 优先级 | 路线 | 适用对象 | 标准管线 | 关键命令 / 参数 |
|---|---|---|---|---|
| 1 | **OmniSVG 高配路线** | 用户已在 Artboard Studio 开启且探测就绪 OmniSVG；图标 / 插画 / 图形生成 | `omnisvg_bridge.py route/generate`；失败或未就绪自动回退原生路线 | `python scripts/omnisvg_bridge.py route --task illustration --brief`；`generate --task text-to-svg|image-to-svg ...` |
| 2 | **Cel-Vector 洁净重绘（复杂有机装饰默认主力）** | 有机动漫丝带、蝴蝶结、花结、魔法杖、茶杯、星灵、角色小道具等 AI 生成的干净矢量风原画 | AI 原画（纯白/透明底、8–12 平涂色块、锐边）→ `svg_vectorize.py redraw --preset cel-vector --auto-tune`（`qa` 检定微调 1–2 轮，默认 `--blend-mode smooth` 内部渐变柔化）→ `recolor --theme pccs_*` 无损换色 | `python scripts/svg_vectorize.py redraw --input orig.png --output out.svg --preset cel-vector --colors 12 --blend-mode smooth --clean-bg auto --auto-tune --recolor-theme pccs_cherry_tea`；`redraw-auto` 等价；`--blend-mode flat` 复现 R8 硬切色块对照 |
| 3 | **多色半调小球构成（纯平波普球 Pop Flat）** | 潮流波普、印刷网点、Y2K/杂志感装饰元素：丝带、蝴蝶结、星芒、双轨星环、爱心，或任意 PNG 道具的多色网点化 | `halftone_craft.py preset` 内置 5 种造型（`--screens 1|2|3|4`），或 `from-image` 把真实透明/白底 PNG 道具用 CIELAB K-Means 分解为 `--screens 3|4|5`（素材类硬性最低 3 屏）；`--theme pccs_*`；唯一渲染形态 `--style pop`（旧 `glossy` 静默降级为 `pop` 并写 `style_coerced_from`） | `python scripts/halftone_craft.py preset --kind halftone_ribbon --theme pccs_cherry_tea --screens 3 --out ribbon.svg`；`from-image --input prop.png --theme auto --screens 4 --out prop_halftone.svg` |
| 4 | **确定性数学 SVG** | 纯几何/结构/文字轮廓：格子、维希格、斜纹、蕾丝框、齿孔、星环结构件、HUD 票根、标题字形（`skia-pathops`） | `vector_ornaments.py` / `title_forge.py` / 手写参数化几何；边缘无限锐利、可编辑、可换色 | `python scripts/vector_ornaments.py --kind flowing_ribbon --theme pccs_cherry_tea ...`；`python scripts/title_forge.py --text ...` |

**硬规则**：
- 复杂有机造型（尤其丝带/蝴蝶结/道具）**禁止再靠调数学公式死磕**；AI 生矢量风原画 + `svg_vectorize.py redraw` 是默认主力路线。
- `svg_vectorize.py` 的旧 `vectorize / auto-ingest` 仅保留作原型研究/纯平面图形分析；最终复杂道具用 **`redraw`（CIELAB K-Means 洁净量化 + 去白晕 + 语义色槽 + R9 内部渐变/羽化柔化）**，不再直接把 500+ 碎色路径的旧 vtracer 结果当交付。
- OmniSVG 仅在用户明确开启且探测就绪时优先；`--engine auto` 先探测，不满足条件自动 `vtracer` 回退，并在 JSON 中记录 `engine_used / fallback_reason`。
- 多色半调小球 SVG **仅含纯单色实心 `<circle fill="#RRGGBB"/>` 与可选背景柔光，不含球体径向渐变 `ht_grad_*`、晶点 `glint`、`<image>` 位图或 `<path>` 描摹**；普通造型 1–4 屏、素材类 3–5 屏，素材传 `<3` 屏必须返回结构化错误 `BAD_SCREENS_FOR_ASSET`；旧 `glossy` / Glossy Pearl 珠光球仅为兼容别名、已废弃并强制输出纯平波普球。

### 4.9.2 AI 生成「干净赛璐璐矢量风」原画：中英双语标准提示词模板

生图目标不是“带画笔纹理的插画”，而是**可以直接被程序高精度矢量重绘的有限平涂色块图**：

**中文模板**
> 单个【主体：如樱桃红缎面大蝴蝶结 / 魔法心形宝石杖 / 瓷器茶杯】，居中完整呈现、四周留白，**纯白背景（或透明背景）**，**干净赛璐璐矢量插画风（clean cel-vector illustration）**，有限平涂色块 **8–12 色**，封闭清晰的深色/同色系轮廓线，**锐利硬边**、二值化赛璐璐明暗，赛璐璐硬高光与硬影；**禁止喷枪柔边、禁止渐变模糊、禁止噪点/颗粒/纸张纹理、禁止写实光影、禁止 3D 渲染塑料反光、禁止复杂背景、禁止文字/水印/签名/边框/多余碎片**；主体与背景对比明确，2K 高清，适合后续矢量化。

**English template**
> A single isolated **[subject: e.g. crimson satin bow / heart-gem magic wand / porcelain teacup]**, centered with generous margin, on a **pure white background (or transparent background)**, **clean cel-vector illustration style**, limited **8–12 flat cel color blocks**, crisp closed contours, sharp hard edges, hard-edged cel shading and hard specular highlights; **no airbrush, no soft gradients, no noise/grain/paper texture, no photoreal lighting, no 3D-render gloss, no complex background, no text/watermark/signature/frame/stray fragments**; strong figure-ground separation, 2K resolution, ready for high-fidelity vector redraw.

**反向提示词（Negative）**：`airbrush, soft gradient, blurry edges, noise, grain, painterly brush strokes, watercolor bleed, photorealistic, 3D render, drop shadow, complex background, text, watermark, signature, stray specks`。
**输入检查**：AI 常输出白底而非透明底；`--clean-bg auto` 会检测不透明且四角近白时，从边界 flood-fill 精准抠白底并做边缘抗锯齿去白晕（同时保留被主体包围的内部白高光）；也可显式 `--clean-bg white|alpha`。透明 PNG 或白底 PNG/JPG 均支持。

### 4.9.3 `svg_vectorize.py` R9：`redraw` / `qa` / `redraw-auto`

**新子命令与关键参数**
- `redraw`：`--preset cel-vector|flat-icon|line-art`（默认 `cel-vector` 12 色；`flat-icon` 8 色；`line-art` 5 色，均可用 `--colors 8..16` 覆盖）；`--clean-bg auto|white|alpha`；`--recolor-theme <pccs_theme>`（别名 `--theme`）；`--engine auto|vtracer|omnisvg`；**R9 新增 `--blend-mode smooth|flat`（默认 `smooth`，仅 `cel-vector` 生效；`flat` 复现 R8 硬切色块对照）**；`--speckle`、`--length-threshold`、`--corner-threshold`、`--seed`、`--save-preprocessed`。
- `qa`：`--svg <svg> --reference <png> [--out report.json] [--min-iou 0.94] [--max-lat-delta 12] [--max-paths 160] [--max-colors 24] [--max-halo 0.08]`，输出 JSON 检定报告。
- `redraw-auto`（或 `redraw --auto-tune`）：首次 `qa` 未达阈值自动按检定反馈微调 **1–2 轮**参数并保留最优版本；`--max-rounds 2`、`--qa-out report.json`。

**洁净预处理链（实现要点）**
1. **背景处理**：透明 PNG 走 binary-alpha 清理；白底 PNG 用边界连通近白 flood-fill（只删与画面边界连通的白色，因此主体内部白高光不被误抠），抗锯齿带内的强白像素移除，剩余偏白灰边用最近主体色传播去污染（去白晕）→ 输出干净二值 alpha 的 RGBA。
2. **形态学小噪点清除**：移除孤立 1–6px 前景连通域（不碰主体边缘与较大细节）。
3. **感知色 CIELAB K-Means 量化**：sRGB → CIELAB D65，确定性 K-Means++（固定 `--seed`，默认 24 次迭代 / 最多 60k 采样），分配全部前景像素并取各簇 sRGB 均值得到 N 个干净赛璐璐色块；面积 <0.2% 的杂色簇并入最近主色；消除旧管线 500 条碎杂路径的涂抹脏感。
4. **高精矢量拟合**：`--engine auto` 且 OmniSVG 已启用就绪时委托 `omnisvg_bridge.py generate --task image-to-svg`；否则用精细调优 vtracer spline：`mode=spline`, `hierarchical=cutout`, `color_precision=8`, `layer_difference=1`, `max_colors=N`, `filter_speckle=--speckle`, 预设 `cel-vector`（12 色/speckle 16/corner 60/length 4.0）、`flat-icon`（8 色/speckle 18/corner 72/length 5.5）、`line-art`（5 色/speckle 6/corner 48/length 3.0）；输出颜色回贴近量化色板（CIELAB）并过滤退化小路径。
5. **语义色槽与分组**：为每个颜色层标注 `data-color-slot="highlight|primary|secondary|accent|shadow|line"`（按亮度 L* / 彩度 C* / 色相距离自动归类；vtracer 路径按色槽包进 `<g data-color-slot="..." data-color-layer="1">`），根节点带 `data-semantic-slots="1" data-color-slot-scheme="highlight,primary,secondary,accent,shadow,line"`。
6. **PCCS 无损换色**：`recolor_svg` 对带语义色槽的 SVG 按槽映射到主题 token（`highlight→highlight/cream`、`primary→primary`、`secondary→secondary`、`accent→accent`、`shadow→shadow`、`line→outline/line`）；同槽多级明暗以锚点色精确落 token，其余按亮度用主题 highlight/deep 派生，不混入原始残留色相。R9 起 `_slot_aware_recolor_map` 与 `recolor_svg` **同步重映射所有 `<linearGradient>` 的 `data-color-base` 与 `<stop stop-color>`**（按 `data-color-slot` + `data-stop-tone` 的明暗偏置派生，`<mask>` 结构黑白不被换色），保证 `smooth` 过渡版仍可 1 秒无损切换 `pccs_cherry_tea / pccs_peach_mint / pccs_astral_violet / pccs_sky_ribbon` 四套主题，路径/梯度/停点/语义槽数量与结构完全不变。直接支持全部 `acg_color.py` 主题/别名（旧 `THEME_PALETTES` 键保持兼容）。

7. **R9 内部色块渐变 + 柔化过渡（`--blend-mode smooth`，默认）**：
   - **外轮廓 100% 锐利硬裁切**：从预处理后的洁净原图轮廓拟合单一 `<clipPath id="{uid}_outer_clip" clipPathUnits="userSpaceOnUse">`（含外轮廓与孔洞，evenodd），所有内部过渡层均被它裁切；同时用同一轮廓做底层实色主基底（seamless base silhouette）消除块间亚像素白缝，并在外侧保留一圈未模糊、实色不透明的锐利边界环（crisp edge ring），保证外缘如刀、零白晕。
   - **真实原图定向渐变色块（Fitted Directional Gradients）**：对每个非线稿内部色块路径（`primary / secondary / highlight / shadow / accent`），在**未量化**的干净原图像素上对该色块覆盖区做亮度平面最小二乘拟合（CIELAB L* 的 $(\\nabla L_x, \\nabla L_y)$），沿真实受光方向生成专属 `<linearGradient gradientUnits="userSpaceOnUse">`（9 个分位停点，两端为亮侧/暗侧真实平滑过渡色，每个 `<stop>` 绑定 `data-color-slot` 与 `data-stop-tone`，`data-color-base` 记录底锚色，便于 PCCS 换色无损联动）。
   - **内部明暗交界羽化（Clipped Interior Feathering）**：对非线稿色块层组叠加 `feGaussianBlur stdDeviation=1.2–2.2`（按槽克制分配：primary 1.2 / secondary 1.45 / accent 1.6 / shadow 1.8 / highlight 2.1）与 `opacity=0.82–0.94`（实测 0.90–0.94），在其下方垫一层同轮廓的锐利实色骨架（sharp backbone）防止不透明度冲淡原色；所有羽化层被 `_outer_clip` 严密裁切，200% 放大时相邻明暗块呈丝滑渐变/柔化衔接。
   - **线稿顶层锐利**：`slot == "line"` 的线稿与极细深色结构轮廓独立放在最顶层 `<g data-color-slot="line" ... data-blur="none">`，**不加任何模糊滤镜**，并同样由 `_outer_clip` 收边保持 100% 锐利清晰。
   - **QA 检定**：5 件真实道具（`prop_bow_red / prop_ribbon_pastel / prop_wand_heart / prop_teacup / prop_star_wand`）实测 `IoU ≥ 0.96`、`edge_halo_ratio ≤ 2%`、`mean_lab_delta` 均低于同参数 R8 硬切色块（`flat`），证据见 `VECTOR_HALFTONE_R9/review_sheets/cel_vector_smooth_r9.jpg` 与 `VECTOR_HALFTONE_R9_report.md`。

**QA 报告字段（逐像素量化）**
- `iou`：SVG Playwright/Chromium 栅格化（透明背景）与预处理参考图的轮廓交并比，默认阈值 `>= 0.94`（验收底线实测 `>= 0.92` 必须全部通过）。
- `mean_lab_delta`：前景交集像素的平均 CIELAB ΔE76（`<= 12` 通过）。
- `path_count`（`<= 160` 通过）、`color_count`（`<= 24` 通过）、`edge_halo_ratio`（边缘带中低彩度灰白/脏灰像素占边缘带比例，`<= 0.08` 通过；用最近参考前景色对比检测白晕/去饱和灰边）。
- `pass`（全部 issues 为空）、`issues`、`suggestions`（中文调参建议：色差偏高→提高 `--colors`；碎路径过多→调高 `--speckle` 或 `length_threshold`；IoU 偏低→降低 speckle/length/corner；白晕偏高→`--clean-bg white` 等）、`suggested_params`、`thresholds`、`metrics`。
- **自动微调闭环**：`redraw-auto` 首次运行 `redraw → qa`；若未通过，按 `suggested_params/issues` 确定性地生成下一轮（色差高/色数超限 `colors+2`；路径超限 `speckle+6, length+1.2`；IoU 低且路径未超 `speckle-4, length-1.0, corner-8`；白晕高 `clean_bg=white` 或 `speckle+4`），默认最多 2 轮微调；每轮输出 `rounds_history[{round, params, qa, score}]`，按 `(pass, quality, -paths, -delta)` 保留最优版本。若带 `--recolor-theme`，QA 基于换色前的源色矢量做保真检定，再将最优版本换色输出（`recolor_theme` 字段说明），避免把“刻意换色”误判为色差错误。

### 4.9.4 `halftone_craft.py` R9：纯平波普半调小球构成引擎（Pop Flat）

- **纯离线 `numpy + PIL`（+ cv2 加速滤波可选）+ 纯矢量 `<circle>` SVG**，可选 `--png` 经 Chromium 透明栅格化输出高清 PNG（默认 `--png-scale 2`）。
- **唯一渲染形态——纯平波普球（Pop Flat / `pop-flat`）**：每个小球都是纯单色实心 `<circle data-role="ball" cx=... cy=... r=... fill="#RRGGBB"/>`；**彻底移除**径向球体渐变 `ht_grad_*`、球体内部高光晶点 `data-role="glint"` 与伪 3D 珠光感。默认 `--style pop`；外部兼容传入 `--style glossy`（旧 Glossy Pearl 珠光球已废弃）时**静默按 `pop` 纯平输出**，并在 JSON meta 记 `style_coerced_from: "glossy"`、SVG 根记 `data-style-coerced-from="glossy"`，绝不再输出假 3D 珠光球。可选 `--backglow` 仅作背景径向柔光底晕，不是球体表面效果。
- **错位印刷网角与半径调制**：`primary 15° / secondary 75° / highlight 45° / shadow 0° / accent 30°`（可用 `--angle-*` 覆盖）；`r = pitch * (r_min_ratio + (r_max_ratio - r_min_ratio) * coverage^gamma)`，默认 `0.11/0.52/gamma=0.9`，亮面/边缘小球平滑收缩消散；每屏组带 `data-screen`、`data-color-slot`、`data-screen-angle`、`data-color`、`data-ball-fill="solid-flat"`、`data-ball-count`、`data-radius-range`。
- **普通造型 1–4 屏（`preset` 子命令）**：支持 `--screens 1 | 2 | 3 | 4`（默认 3，最低允许 1 色）：
  - `1` 色：高雅单色网点渐隐波普风（15° 单屏，全部明暗体积由点径变化呈现）；
  - `2` 色：经典双色撞色印刷网点（15° 主色 + 75° 辅色）；
  - `3` 色：丰富三色网点（15° 主色 + 75° 辅色 + 45° 高光/点缀色）；
  - `4` 色：四色满彩波普网点（15° 主色 + 75° 辅色 + 45° 高光色 + 0° 深色结构暗部）。
- **素材类 3–5 屏硬门槛（`from-image` 子命令）**：`--screens 3 | 4 | 5`（默认 4，**硬性最低 3 色网屏**）；若传入 `--screens < 3`（1 或 2）必须明确拒绝并返回结构化错误 `BAD_SCREENS_FOR_ASSET`（JSON `error/code=BAD_SCREENS_FOR_ASSET`、`hint` 提示素材类最低需 3 色网屏以保留质感与色彩层次）。
  - **CIELAB K-Means 多色分解**：`_derive_source_colors` 用确定性 CIELAB K-Means（k ≥ 6）从原始道具抽取真实代表色与明暗层次，语义槽为 `primary`（主色）、`secondary`（辅色）、`highlight`（亮部高光）、`shadow`（深色结构/轮廓暗部 0°）、`accent`（第五色 30°）；`_from_image_fields` 按最近 CIELAB 代表色划分像素并叠加亮度调制的高斯覆盖场：
    - 3 屏 = 主色 15° + 辅色 75° + 亮部高光 45°；
    - 4 屏 = 主色 15° + 辅色 75° + 亮部高光 45° + 深色结构/轮廓暗部 0°；
    - 5 屏 = 再加第五色点缀 30°。
  - 实测「心形宝石杖」等 5 件真实道具 3 屏→4 屏后主/辅/高光/暗部层次齐全，既有纯平波普潮玩辨识度又能丰满还原原道具质感；`--theme pccs_*` 时保持源图 K-Means 分区结构不变、仅替换为目标主题色盘；支持 `--width`（默认 860，按比例自动高）、`--height`、`--clean-bg auto|white|alpha`。
- **PCCS 4 主题色盘联动**：前 3 屏保持权威 3 色映射——`pccs_cherry_tea`（樱桃粉 `#FF6F95` + 蜜桃金 `#F4C56B` + 白 `#FFFFFF`）、`pccs_peach_mint`（桃粉 `#FF7FA5` + 薄荷青 `#27B5A5` + 白）、`pccs_astral_violet`（星夜紫 `#A798FF` + 冰青 `#79EFE7` + 樱粉 `#FFA6E5`）、`pccs_sky_ribbon`（晴空蓝 `#69C9EE` + 草莓粉 `#FF8FAE` + 白）；第 4 屏 `shadow` 取主题 `shadow` 深色 token，第 5 屏 `accent` 取主题 `accent/gold` 等区分色；根节点 `data-theme` 记 canonical 名称。
- **内置 5 造型**：`halftone_ribbon`（飘逸大波浪丝带 + 远处辅色回声带）、`halftone_bow`（捏合根部/宽圆外耳 + 镂空耳洞 + 燕尾 V 缺口 + 结心褶皱）、`halftone_star_burst`（多尺度四角星芒群）、`halftone_orbit`（双轨星环 + 星珠/中心星）、`halftone_heart`（隐式心形 + 距离场圆角 + 高光/暗部分面）。
- **CLI 契约**：`preset / from-image / list-presets` 均支持 `--schema / --example / --brief`，stdout 仅单行 JSON；SVG 根写 `data-halftone-craft="multi-tone-halftone-balls"`、`data-halftone-style="pop-flat"`、`data-pop-flat="1"`、`data-screens`、`data-screen-angles="15,75,45"`（4 屏追加 `,0`、5 屏追加 `,30`）、`data-theme=...`；`list-presets` 声明 `styles=["pop"]`、`legacy_style_aliases=["glossy"]`、`screens=[1,2,3,4]`、`from_image_screens=[3,4,5]`、`asset_min_screens=3`。输出可直接嵌入海报/标题背景/装饰层（透明底、纯矢量圆）。
- **典型反例（R9 起禁止）**：半调球输出径向渐变/晶点/珠光立体球（旧 Glossy Pearl）；素材类 `from-image --screens 1|2`；把 `glossy` 保留为真实渲染分支；横平竖直 0°/90° 方格；所有球同半径；用 `<image>` 嵌 PNG 或迹线 `<path>` 冒充矢量；忽视 `--clean-bg` 把白底整块描进 SVG。

### 4.9.5 验收与回归入口
- R9 测试：`python -m unittest tests.test_v231_vector_halftone_r9 -v`（纯平波普球无 `ht_grad_*`/晶点、`glossy` 静默降级 meta、preset 1–4 屏角度与色盘、from-image 3–5 屏 CIELAB K-Means 与 `BAD_SCREENS_FOR_ASSET` 拒绝、Cel-Vector smooth 外轮廓 `_outer_clip` 硬裁切 / 9 停点定向 `linearGradient` / `feGaussianBlur` 1.2–2.2 与 opacity 0.82–0.94 / 线稿顶层无模糊、flat 对照、5 真实道具 IoU≥0.96 + ΔE 低于 flat + halo≤2%、PCCS 4 主题渐变无损换色与 mask 保护、CLI/auto、R9 文档同步）。
- R8 回归：`python -m unittest tests.test_v231_vector_paradigm_r8 -v`（保留历史基准；其中旧 `glossy` 晶点断言与 `from-image --screens 2` 预期按 R9 口径已变更，由主 Agent 统一对齐）。
- 回归：`python -m unittest tests.test_v231_v2_title_ornaments_fonts -v`；`python scripts/selfcheck.py --json`（须 `ok: true, fail: 0, warn: 0`）。
- R9 审片与报告：`D:/Github/_v231_runs/run-20261219-v231/VECTOR_HALFTONE_R9/review_sheets/halftone_pop_screens_r9.jpg`（2200px，纯平波普 1–4 色 + 5 件真实道具 3 vs 4 屏 + 100% 局部）、`cel_vector_smooth_r9.jpg`（2200px，5 件道具 200% 三列原图/R8 硬切/R9 渐变柔化对照 + PCCS 4 主题实拍 + IoU/ΔE 表），完整数据见 `VECTOR_HALFTONE_R9_report.md`。
- R8 历史审片：`VECTOR_PARADIGM_R8/review_sheets/vector_redraw_qa_r8.jpg` 与 `halftone_balls_style_r8.jpg`。

### 4.9.6 R10 权威口径（VECTOR-GRADIENT-R10）：Cel-Vector 三档过渡决策表 · 真零模糊高清 `gradient` 模式

> **R10 用户逐像素评审结论**：R9 `smooth` 对非线稿色块套了 `<feGaussianBlur stdDeviation="1.2..2.1"/>`，放大 200% 像“低清模糊素材”，并不是真正的「颜色渐变过渡边缘 / 不透明度过渡边缘」。R10 保留 R9 柔焦模式作为可选手法（**规范命名 `soft`，`smooth` 为完全兼容别名；`--blend-mode` 默认仍为 `smooth`，保护 R8/R9 既有脚本与测试 100% 零破坏**），并新增真正零模糊、放大 400% 依然刀锋级锐利的高清渐变过渡模式 **`--blend-mode gradient`**（推荐用于高清放大与印刷主稿）。

**【Cel-Vector 三档过渡决策表】**

| 模式 | `--blend-mode` | 输出特征 | `<feGaussianBlur>` | 适用场景 | 备注 |
|---|---|---|---|---|---|
| 硬边赛璐璐 | `flat` | R8 硬切平涂色块，0 渐变、0 模糊、无 `_outer_clip` | 0 | 完全平涂的赛璐璐动画感 / R8 对照基准 | 向后兼容 |
| 柔焦喷枪感 | `soft`（兼容别名 `smooth`） | R9 外轮廓 `_outer_clip` 硬裁切 + 9 停点 `linearGradient` + 内部 `feGaussianBlur stdDeviation 1.2–2.2` / `opacity 0.82–0.94` 羽化 | 有（每槽 1 个滤镜） | 需要柔焦喷枪/厚涂氛围的插画感；200% 放大允许轻微柔化 | **默认值仍为 `smooth`**；传 `soft` 时根节点 `data-blend-mode="soft"` + `data-blend-mode-alias-of="smooth"` |
| **真矢量零模糊高清渐变** | **`gradient`**（R10 主力推荐） | 0 滤镜纯矢量：跨界 `linearGradient` 颜色渐变拟合 + `stop-opacity` Alpha 渐隐（linear/radial）+ 3 层嵌套等值轮廓带；外轮廓 `_outer_clip` 硬裁切、顶层线稿 0 模糊 | **严格 = 0**（`data-blur-filter-count="0"`） | **高清放大（200%/400%）与印刷主稿**、专业矢量插画极清质感且需平滑色彩/透明度过渡 | 根节点 `data-blend-mode="gradient"`、`data-gradient-version="r10-zero-blur-cross-boundary-alpha-ramp"` |

**技术路线调研取舍（为什么落地 Cross-Boundary Gradient + Alpha-Ramp + Iso-Contour，而不是其它矢量渐变方案）**：
- **Diffusion Curves（Orzan et al., 2008）**：理论优雅（Bezier 曲线 + 曲线控制点颜色做拉普拉斯扩散求解），但扩散方程必须在渲染时逐像素求解，导出纯 SVG 只能栅格化成位图或退回渐变近似，无法保持纯 `<path>/<linearGradient>` 可编辑矢量结构 → **不采用**（仅作颜色拟合思想参考）。
- **Gradient Mesh（Illustrator 网格 / SVG 2 mesh）**：表现力最强，但 SVG 1.1 / 主流浏览器对 mesh 支持极差，离线 Python 端从有限色块自动生成高质量网格极不稳定、体积巨大、不可语义换色 → **不采用**。
- **Cross-Boundary Color-Match Gradient + Iso-Contour Alpha-Ramp（R10 落地路线）**：完全基于 SVG 1.1 标准能力（`userSpaceOnUse` `<linearGradient>/<radialGradient>`、`stop-opacity`、`<clipPath>`、纯贝塞尔 `<path>`），纯离线 NumPy/OpenCV/vtracer 可复现；每条轮廓、每个停点都是数学矢量，放大任意倍率都锐利；每个停点继续携带 `data-color-slot` / `data-stop-tone` 做 PCCS 4 主题无损换色 → **采用**。

**`gradient` 模式的三大零模糊高清机制（`scripts/svg_vectorize.py::_gradientify_cel_svg`）**：
1. **机制 1 · 精确外轮廓硬裁切 + 实色无缝底 + 顶层 100% 锐利线稿**：沿用 R9 的单一 `<clipPath id="{uid}_outer_clip">`（evenodd，外轮廓 + 孔洞）、`data-layer="base-silhouette"` 实色无缝底、`data-layer="crisp-edge-ring"` 外缘实色锐利环与顶层 `data-blend-role="crisp-line-top"` `slot=line` 线稿（`data-blur="none"`，无任何 `filter=`）。
2. **机制 2 · 真跨界颜色渐变拟合（Cross-Boundary Color-Match Gradient）**：对每个内部着色色块（`primary/secondary/accent/highlight/shadow`），在未量化高清原图上对色块内部做 CIELAB L* 亮度平面最小二乘拟合，得到受光梯度方向并采样 9 个分位 bin 的真实原图均值色；同时**采样色块边界外侧 2–4px 紧邻底层色块的真实原图颜色**（外环像素中位数，跳过 1px 抗锯齿缝），在**柔和过渡侧**把渐变端点跨界匹配到真实邻色（`data-gradient-fit="cross-boundary-color-match"`、`data-neighbor-soft`、`data-cross-boundary-weight`、`data-neighbor-low/high`、12 个 `<stop>`，其中跨界停点 `data-stop-role="cross-boundary"`，其余 `source-fit`）。**硬折痕侧**保持 source-fit 极值色，并按邻色与边缘色的 CIELAB ΔE 自动加权收敛跨界权重（ΔE ≤ 4 全量跨界、ΔE ≥ 10 自动回退 source-fit），既保证丝滑过渡又绝不牺牲赛璐璐硬折痕锐度与色准。所有 `<stop>` 仍带 `data-color-slot` 与 `data-stop-tone`。
3. **机制 3 · 真正的边缘不透明度渐隐（Zero-Blur Alpha-Ramp & Iso-Contour Bands）**：
   - **定向/径向 Alpha 渐隐梯度（Alpha-Ramp Gradient）**：依据原图连续亮度/色度梯度在色块边界两侧的梯度模长区分“**硬折痕边**”与“**柔过渡边**”；对 `highlight`、`shadow` 与处于柔和受光斜坡上的过渡面，绝不用 `feGaussianBlur`——在色块自身轮廓上叠加 `stop-opacity` 渐隐梯度：硬折痕侧 `stop-opacity="0.96"` 保持刀锋级高清，柔过渡侧沿渐变轴平滑降至 `0.52 → 0.18 → 0.0`（`data-gradient-fit="alpha-ramp-linear"`，紧凑高光用 `data-gradient-fit="alpha-ramp-radial"`，`data-alpha-stops="0.96-0.52-0.18-0"`，`data-blend-role="alpha-ramp-feather"`，`data-soft-side` / `data-hard-side` 标注判定方向）；边缘靠纯数学矢量透明度梯度无缝融进下层色块。
   - **多层无模糊等值轮廓渐隐带（Zero-Blur Iso-Contour Bands）**：对原未量化高清图中梯度平缓的柔光/柔影大块区域，用**距离场（平滑掩膜轮廓）+ 原始连续亮度分位阈值**在色块内拟合 **3 层嵌套光滑矢量贝塞尔轮廓**（`data-contour-level="outer|mid|inner"`，外层 `opacity=0.20` → 中层 `opacity=0.42` → 内核 `opacity=0.78`，`data-blend-role="iso-contour-band"`，`data-feather-method="vector-iso-contour"`，`data-contour-direction="light-glow|deep-shade"`，0 模糊纯矢量 `<path>`）。
   - **可复现纯离线**：全部由 NumPy + OpenCV（形态学/距离场/轮廓）+ vtracer + 纯 SVG 渐变数学完成，不依赖任何在线模型或位图嵌入。
4. **PCCS 4 主题一键无损换色（含 radial/linear + stop-opacity 保留）**：`recolor_svg` / `_slot_aware_recolor_map` / `_recolor_smooth_gradients` 扩展为同时识别 `<linearGradient>` 与 `<radialGradient>`；重映射每个 `<stop>` 的 `stop-color` 与 `data-color-base`（按 `data-color-slot` + 明暗偏置派生主题色），**完整保留 `stop-opacity` 渐隐曲线数值与停点顺序**，路径/渐变/停点/语义槽数量零损失；`<mask>` 结构黑白永不被换色。
5. **硬性量化验证（5 件真实道具 `prop_bow_red / prop_ribbon_pastel / prop_wand_heart / prop_teacup / prop_star_wand`，同色数 12/12/12/12/14）**：
   - `feGaussianBlur` 计数严格 **= 0**（`data-blur-filter-count="0"`，无任何 `<filter>`）；
   - 200% 放大 Laplacian 方差高频锐度**显著高于 R9 `soft/smooth` 模糊版**（实测约 **1.38×–5.22×**，并接近 `flat` 硬切版，拒绝低清感）；
   - `IoU ≥ 0.990`（实测 0.9944–0.9991）、平均 `ΔE Lab` 全部优于 R8 `flat`（如 `prop_bow_red` 6.383→约 6.12、`prop_wand_heart` 8.812→约 8.41、`prop_teacup` 7.447→约 7.17、`prop_star_wand` 10.656→约 10.42、`prop_ribbon_pastel` 5.803→约 5.76）、边缘白晕 ≤ 2%（实测 0.00%–1.20%），全部 5/5 QA PASS；
   - R10 审片图：`D:/Github/_v231_runs/run-20261219-v231/VECTOR_GRADIENT_R10/review_sheets/cel_vector_true_gradient_r10.jpg`（2200px：5 真实道具 200% 四列原图/flat/soft/gradient + 锐度/ΔE/IoU/0-blur 量化表 + gradient 版 PCCS 4 主题换色实拍 + 半调 secondary vs hero 并排对照）。
   - 验证入口：`python -m unittest tests.test_v231_vector_gradient_r10 -v`；回归 `tests.test_v231_vector_halftone_r9`、`tests.test_v231_vector_paradigm_r8`、`tests.test_v231_v2_title_ornaments_fonts` 全部通过。

### 4.9.7 R10 彩色半调强弱表现力分层法则（`halftone_craft.py --role`）

> **R10 用户评审规律**：对照 `halftone_pop_screens_r9.jpg` 的实测——
> - **弱表现（`secondary` / `--role secondary`，`screens ≤ 3`）**：1 / 2 / 3 色网屏**无 0° 深色阴影网屏**，整体清透轻盈，天然适合做**背景底纹、次要氛围点缀**；`preset` 默认 2–3 色（默认 3），`from-image` 自动用 3 色（绝不激活 0° 深色阴影层）；SVG 根节点输出 `data-halftone-role="secondary-subtle"`。
> - **强表现（`hero` / `--role hero`，`screens ≥ 4`）**：4 / 5 色网屏**显式激活 0° 深色阴影结构层（`shadow`）**，物体体积感与对比度瞬间立起来，天然适合做画面中的**主要 / 主次要视觉物体与视觉焦点**；`preset` 默认 4 色、`from-image` 默认 4 色（可 4|5）；SVG 根节点输出 `data-halftone-role="hero-strong"`。
> - **`auto`（默认，不破坏既有 `--screens` 显式调用）**：按实际 `screens` 自动判定（≤3 → `secondary-subtle`；≥4 → `hero-strong`）；根节点同时写 `data-halftone-role-requested="auto|secondary|hero"`，JSON 输出 `role / role_requested / role_token / expressive_tier / shadow_layer_active`。
> - **冲突组合硬报错**：显式同时传冲突参数（如 `--role secondary --screens 4` 或 `--role hero --screens 2|3`）必须返回结构化错误 `ROLE_SCREENS_MISMATCH`（含 `hint`），绝不静默妥协；未知 role 返回 `UNKNOWN_ROLE`。
> - **R9 底线零倒退**：纯平波普球（Pop Flat）唯一形态、0 晶点 / 0 球体径向渐变、`glossy` 静默降级、素材类 `<3` 屏 `BAD_SCREENS_FOR_ASSET` 全部保持不变；`list-presets` 追加 `roles / role_tokens / role_rules` 声明。

### 4.9.8 R11 权威口径（VECTOR-ANTITRACE-R11）：去描摹感引擎 `--blend-mode artist` · 结构梯度层分解 + 共享拓扑三次贝塞尔

> **R11 用户评审结论**：R10 `gradient` 零模糊高清已达标，但仍沿用 vtracer 直接描摹路径，填充面片 97–148 块像“碎拼图”、单道具控制点数万，放大后仍有“描摹感”。R11 新增 **`--blend-mode artist`**（`redraw` 与 `redraw-auto` 均支持，`scripts/_vector_artist.py` 独立核心模块 + `scripts/svg_vectorize.py` 轻量路由；`flat` / `soft`(别名 `smooth`，默认不变) / `gradient` 100% 零破坏）：用 GitHub SOTA 思路自建「结构梯度层分解 + 共享拓扑三次贝塞尔」纯矢量管线，最终填充大结构面 **18–55 块**、小杂点面片 **0**、共享拓扑三次贝塞尔曲线段较 R10 精简 **约 8–10×**（单条大结构面填充路径控制节点较 R10 平均精简约 3.5–4.5×）、`<feGaussianBlur>` 严格 = **0**。

**GitHub 开源矢量算法调研对比表（为什么不直接套壳 + 采纳了什么）**：

| 开源项目 / 论文算法 | 仓库来源 / 类型 | 核心做法 | 去描摹感适配判断 |
|---|---|---|---|
| **vtracer**（visioncortex） | GitHub `visioncortex/vtracer` · Rust | 像素聚类 + 4 层层次化样条描摹 | R8/R10 已用；直接描摹易产 120–160 碎面与上万控制点 → R11 **只借用其干净轮廓/图像清洗思路，artist 模式不再用其路径** |
| **potrace** | GitHub `sloria/potrace` / Peter Selinger · C | 位图→二值闭合样条，锯齿优化极强 | 只支持黑白二值，无颜色/渐变语义 → **不采用**（仅作轮廓平滑思想参考） |
| **ImageTracer.js** | GitHub `imagetracerjs` · JS | 逐像素颜色量化 + 曲线拟合 | 色块边界跟随像素噪点、无共享拓扑/无渐变 → **不采用** |
| **Primitive** | GitHub `fogleman/primitive` | 遗传算法叠几何图元近似原图 | 画意近似而非保真矢量化，IoU/文字/细节不达标 → **不采用** |
| **Diffusion Curves** | Orzan et al. 2008 · 论文 | 贝塞尔轮廓+控制点颜色做拉普拉斯扩散 | 需渲染期逐像素求解、SVG 只能栅格化近似 → **不采用**（仅借颜色拟合思想） |
| **Gradient Mesh** | Illustrator / SVG 2 mesh | 网格控制点连续渐变 | SVG 1.1/浏览器支持差、自动生成不稳、不可语义换色 → **不采用** |
| **SIGGRAPH 2023 梯度误差 RAG 合并** | 梯度域简化/RAG 合并论文路线 | 区域邻接图按梯度拟合误差贪心合并 | **采纳**：在未量化原图上拟合 2D 梯度平面残差，从约 180 过分割块 RAG 合并到 18–55 块大结构面 |
| **Philip Schneider 最小二乘贝塞尔拟合** | Graphics Gems `FitCurves` | 弦长参数化 + 最小二乘 + Newton 重参数化拟合 C 曲线 | **采纳**：共享拓扑边界每条只提取一次，相邻两面正反复用同一条光滑 `C` 曲线 |
| **Taubin 无收缩平滑** | Gabriel Taubin 1995 · 论文 | λ/μ 交替 Laplacian 平滑，不收缩体积 | **采纳**：`λ=0.48, μ=-0.50` 平滑 5 轮，锁定 ≥3 区域交汇点与转角 > 52° 真尖角 |

**`--blend-mode artist` 六步原理（`scripts/_vector_artist.py`）**：
1. **保边平滑消噪**：`cv2.pyrMeanShiftFiltering` + CIELAB 双边滤波压平位图颗粒，保持结构边界锐利。
2. **独立矢量线稿 + 线稿下底色内扩**：在原始 Lab 亮度上分离深色结构线稿（局部更暗 `ΔL≥7` 且 `L≤46`，粉彩类彩色包边扩展为 `L≤64 且 ΔL≥12`，连通域 ≥24px）置顶（`data-color-slot="line"`，0 模糊光滑轮廓），并用 `cv2.inpaint`（Telea）向线稿下方内扩底色，使底面颜色无缝延伸到线稿中心之下。
3. **边缘阻断分割 + 0 杂点吞并 + RAG 合并**：严禁传统 K-Means 切碎连续曲面；采用 proto3 已验证的边缘阻断分水岭思路（高梯度墙 + 线稿墙 + 平滑场标记分水岭，约 180 过分割块），所有面积 `< max(42 px², 0.18% * fg_area)` 的碎块按共享周长最长策略强制并入相邻大区直至 **杂点块 = 0**；随后在未量化原始高清 PNG 上做 2D 梯度平面拟合残差驱动的区域邻接图（RAG）贪心合并（强边边界禁止合并），收敛到 **18–55 块** 完整大结构面。
4. **共享拓扑边界平面图 + Taubin + Philip Schneider**：像素格唯一共享边图（边按区域标签在左/右定向，每条公共边只提取一次）；锁定 ≥3 区域交汇点与转角 > 52° 真尖角；无收缩 Taubin 平滑（5 轮，`λ=0.48, μ=-0.50`）；Philip Schneider 最小二乘三次贝塞尔拟合（`C` 曲线，内部共享边容差 `1.6px`；外轮廓锁边容差约 `0.45px` 保证 IoU≥0.985），相邻两面正反复用同一条光滑曲线，0 缝隙、0 毛刺；外轮廓单一 `<clipPath id="{uid}_outer_clip">` 硬裁切。
5. **零模糊双层渐变 + 残差 Alpha 渐隐子面 + PCCS 换色**：全程 `<feGaussianBlur>` = **0**、`data-blend-mode="artist"`、`data-artist-version="r11-antitrace-structure-gradient-shared-topology"`；每个大结构面做**双层 2D 线性/径向 10 停点渐变**（底层线性轮廓梯度 + 上层混合 `opacity=0.5` 的最优线性/径向轮廓梯度，交替最小二乘求解，显著提升多瓣赛璐璐明暗色准）；局部高光/核心暗影提取为光滑贝塞尔子面，填充中心→透明边缘的纯矢量 Alpha 渐隐梯度（`stop-opacity: 0.72 → 0.60 → 0.45 → 0.29 → 0.14 → 0.0`）；外轮廓彩色描边带用同一套共享轮廓曲线的零模糊调色板描边（`stroke-width 6px`、`data-blend-role="artist-rim-stroke"`）杜绝白晕/脏灰边；所有填充与 `<stop>` 完整携带 `data-color-slot` / `data-stop-tone`，`recolor_svg` 一键无损切换 PCCS 4 主题（完整保留全部 `stop-opacity` 与结构数量）。
6. **量化门禁（5 件真实道具 `prop_bow_red / prop_ribbon_pastel / prop_wand_heart / prop_teacup / prop_star_wand`，同色数 12/12/12/12/14）**：填充面片 **55 块**（18–55 内）、小杂点面片 **0**、`IoU ≥ 0.985`（实测 0.9909–0.9979）、平均 `ΔE Lab` 优秀（实测约 6.70–11.64，全部优于 QA 阈值且 5/5 QA PASS）、边缘白晕 ≤ 2%（实测 0.00%–0.40%）、`<feGaussianBlur>` = 0、200% 放大高频锐度高于 `soft` 模糊版（实测 1.43×–6.28×）；共享拓扑结构面 C 曲线段 1.4k–1.8k（R10 约 1.25 万–1.61 万，**8–10× 精简**），单条大结构面填充路径平均 75–101 节点对（R10 单 path 平均 295–406 节点对，约 **3.5–4.5× 精简**），含双层填充/外轮廓 clip/彩色描边带的 SVG 总节点 19.6k–31.7k（R10 37.8k–48.5k，1.5–2.3× 精简）且体积减少约 8%–35%；PCCS 4 主题无损换色约 60ms/主题。

**【Cel-Vector 四档选择指南（`flat / soft / gradient / artist`）】**

| 档位 | `--blend-mode` | 核心特征 | `<feGaussianBlur>` | 推荐场景 |
|---|---|---|---|---|
| 硬边赛璐璐 | `flat` | R8 硬切平涂色块，0 渐变 0 模糊 | 0 | 纯平涂动画感 / 对照基准 |
| 柔焦喷枪感 | `soft`（兼容别名 `smooth`，默认） | R9 内部 `feGaussianBlur` 羽化 + 9 停点渐变 | 有 | 柔焦/厚涂氛围；允许 200% 轻微柔化 |
| 真零模糊高清渐变 | `gradient` | R10 vtracer 色块 + 跨界渐变 + Alpha-Ramp + 等值轮廓带 | 0 | 高保真高清放大/印刷，追求丰富细节 |
| **去描摹感画师结构** | **`artist`**（R11 推荐） | **结构梯度层分解 + 共享拓扑三次贝塞尔 + 双层 2D 渐变 + Alpha 渐隐子面**；18–55 大结构面、0 杂点、控制点极少 | **0** | **旗舰道具/封面主视觉、要求“像画师手绘矢量而非自动描摹”且高色准/高清/可换色** |

- 审片图：`D:/Github/_v231_runs/run-20261219-v231/VECTOR_ANTITRACE_R11/review_sheets/vector_antitrace_artist_r11.jpg`（2200px：① 5 真实道具 200% 四列对照 原图 / 旧直接 vtracer / R10 gradient / R11 artist；② 红缎蝴蝶结 & 瓷釉茶杯纯路径线框 Wireframe 解剖对比 R10 vs R11；③ artist 版 PCCS 4 主题一键换色实拍 + 量化总表）。
- 验证入口：`python -m unittest tests.test_v231_vector_antitrace_r11 -v`；回归 `tests.test_v231_vector_gradient_r10`、`tests.test_v231_vector_halftone_r9`、`tests.test_v231_vector_paradigm_r8`、`tests.test_v231_v2_title_ornaments_fonts` 全部退出码 0；数据与报告见 `VECTOR_ANTITRACE_R11/VECTOR_ANTITRACE_R11_report.md`。

### 4.9.9 R12 权威口径（VECTOR-HYBRID-R12）：双轨精修 · `artist` 硬切面保护 + 连续顺滑线稿 & `gradient` 柔面去微碎块

> **R11 人工监审双向诊断**（用户亲审 `vector_antitrace_artist_r11.jpg`）：① `gradient` 在宝石/金属等明显棱角面上保真度极佳，但在柔面复杂细节上略偏色块拼贴；② `artist` 在柔面/复杂色彩上不错，但在宝石/金属棱角面表现差（RAG 梯度合并把宝石多面体切面当普通曲面合并，棱角糊掉），且线稿断断续续、有锯齿。综合画质 **`gradient` > `artist`**，仅部分柔面场景 `artist` > `gradient`。R12 据此双轨精修（`flat` / `soft` / `gradient` / `artist` 四档路由与回环零破坏，产品版本保持 2.3.0）。

**【矢量重绘权威选用铁律（R11/R12 实测 + 人工监审确立）】**

| 场景 | 首选档位 | 依据 |
|---|---|---|
| **综合首选 / 棱角与宝石金属首选** | **`--blend-mode gradient`**（R12 精修） | 切面锐利、细节保真度最高、零模糊高清（`<feGaussianBlur>` = 0）、支持 PCCS 无损换色；R12 增加柔面微碎块清理后仍是全能主力 |
| **柔面布料 / 丝带 / 瓷器插画质感专精** | **`--blend-mode artist`**（R12 精修） | 大面片极简渐变、0 杂点；R12 已补齐硬切面保护（宝石/金属多面体不糊）与连续顺滑线稿（0 锯齿、碎片显著下降） |
| 平涂赛璐璐 | `flat` | R8 硬边硬切，对照基准 |
| 喷枪柔焦 | `soft`（兼容别名 `smooth`，默认不变） | R9 内部 `feGaussianBlur` 羽化，允许轻微柔化 |

**R12 `artist` 三大根治（`scripts/_vector_artist.py`，`data-artist-revision="r12-hybrid-facet-line"`，R11 兼容属性 `data-artist-version="r11-antitrace-structure-gradient-shared-topology"` 保留）**：
1. **线稿双阈值滞后连接（hysteresis linking）（Hysteresis Linking）+ 形态学微桥续断**：高阈值锁定可靠深色骨架线（`ΔL≥6 且 L≤40`），低阈值沿暗谷延展（`ΔL≥3.5 且 L≤78`），低阈值连通域只要含 ≥4 个高阈值像素且面积 ≥30px² 即保留（补齐 1–3px 断裂细线）；3×3 椭圆核微闭运算（1 轮）续断、过滤孤立噪点。5 件真实道具线稿连通分量碎片数由 R11 的 23/48/71/74/26 降至 **21/12/45/24/6**（合计 242 → 108，下降约 55%）。根节点写 `data-line-components` / `data-line-fragments-r11`。
2. **高阶顺滑矢量线稿重建（告别锯齿）**：对连续线稿掩码做 2× 亚像素格点高斯轻柔抗锯齿（`σ=0.85`）→ 轮廓外推 0.38px 落回像素并集边界 → 保角 Taubin（**4 轮**，锁定 >52° 真尖角）→ Philip Schneider 最小二乘三次贝塞尔拟合（容差 0.55px，全部为闭合 `M + C + Z` 子路径，`fill-rule="evenodd"`）；线稿按 Lab 确定性 k-means 聚为 ≤4 个墨色簇（`LINE_INK_DARKEN=0.80` 加浓墨线对比）分层着色，既顺滑又保留原图暗部色相变化，200% Laplacian 锐度较 `soft` 仍达 1.30×–4.77×。
3. **棱角切面硬保护（Facet & Ridge Preservation）**：公共边界统计「边界均值梯度 / 跨边界 Lab 色差 ΔE / 边界 PCA 直线拟合直线性（rms/extent）」；硬切面判据 `ratio > 0.95` 或 `ΔE > 16 且边界直线性 rms_rel < 0.045 且边界 ≥10px` → 标记 **`hard_facet = True` 为 RAG 禁止合并壁垒**（宝石/金属多面体切面不再被合并）；共享拓扑拟合阶段 hard 边转角阈值自适应 **35°** 硬锁定，直棱边直接拟合为精准直线 `L` 段、弧边用紧贴锐角 `C`（容差 0.9px）；面片预算由死锁 55 改为自适应 **45–75 面**（基准 55 + 宝石多边棱边配额 `round(1.15 × hidden_poly_facets)`，上限 75；柔面道具仍 55 块）；实测 `prop_wand_heart` 64 面、`prop_star_wand` 75 面，其余 55 面，0 杂点；`prop_star_wand` 平均 `ΔE Lab` 由 11.64 降至 **9.68（< 9.8）**，`prop_wand_heart` 10.48 → 9.36。
4. **量化门禁（R12 实测）**：5/5 QA PASS；IoU 0.9924–0.9980；平均 `ΔE Lab` 6.58 / 7.67 / 9.36 / 8.31 / 9.68；边缘白晕 0.00%–0.87%；`<feGaussianBlur>` = 0；路径数 130–159（≤160）；PCCS 4 主题免损换色结构不变。
5. **`gradient` 柔面微碎块清理（Soft-Area Micro-Speckle Cleanup，`scripts/svg_vectorize.py`）**：在 `_gradientify_cel_svg` 中仅吸收**非线稿、非高光、非硬切面高梯度区**的极小孤立色斑（面积 `< 22 px²` 且与周围大面 `ΔE < 14`），由外围大面的 12 停点跨界渐变自然承载；`data-gradient-revision="r12-soft-micro-speckle-cleanup"`、`data-micro-speckle-rule="area-lt-22px2-and-dE-lt-14-and-not-hard-facet"`。保持 `<feGaussianBlur>` = 0、`IoU ≥ 0.994`（实测 0.9945–0.9991）与 R10 既有单测 **10/10 全绿**；默认 `cel-vector`（`speckle=16`）下 5 道具微碎块吸收数 0–2（star_wand 吸收 2 个、保护硬切面高光 4+ 处）。
6. **审片图**：`D:/Github/_v231_runs/run-20261219-v231/VECTOR_HYBRID_R12/review_sheets/vector_hybrid_r12_showcase.jpg`（2200px：① 5 真实道具 200% 四列正面对照 原图 / R11 旧 artist / R12 新 artist / R12 精修 gradient；② 300% 极端痛点特写 心形红宝石切面、星光法杖晶体棱角、红缎丝带细线稿、茶杯樱桃线稿；③ 量化对比表）。
7. **验证入口**：`python -m unittest tests.test_v231_vector_hybrid_r12 -v`；回归 `tests.test_v231_vector_antitrace_r11`（已对齐自适应 45–75 配额）、R10（10/10）、R9、R8；报告 `VECTOR_HYBRID_R12/VECTOR_HYBRID_R12_report.md`。

### 4.9.10 分层资产与矢量制作边界（R15 修订）

> **边界原则（R15 修订）**：装饰资产的矢量制作顺序不得机械扩展到整张商业海报。**原生 SVG** 适合可控几何图形、徽标框、星轨、刀模与标尺；**透明插画、实物商品素材、手工题字与背景光影**可分层制作，重点统一整图的透视、主光方向、边缘抗锯齿与交付分辨率。**矢量化仅在轮廓与材质损失可接受时采用**，不可强行将复杂反光或柔和氛围图转为低保真矢量。

**分层选型参考**
- **原生矢量 SVG**：几何结构、徽标框、星轨/轨道环、对称纹章、规则丝带、像素同网格饰件、UI 卡框、同心圆黑胶盘、刀模与渐变边框卡等可用数学描述的构件；遵守 §4.2 / §4.5 与 `check_svg.py` 门禁。
- **高分辨率透明位图（插画 / 实物商品 / 复杂道具）**：精细立绘、多视角商品结构、写实材质反光或带柔和氛围的道具，在分辨率 ≥ 成品显示尺寸 ×1.5 且 alpha 边缘干净时直接保留为透明 PNG 参与分层合成，无需强行矢量化。
- **按材质选择矢量化（仅当需要无限缩放、刀模或 PCCS 无损换色且损失可接受时）**：

| 材质 / 用途 | 引擎与参数 | 适用说明 |
|---|---|---|
| 棱角 / 宝石 / 金属切面 | `scripts/svg_vectorize.py redraw --preset cel-vector --blend-mode gradient` | 切面锐利、零模糊、支持 PCCS 换色 |
| 柔面布料 / 丝带 / 瓷器插画 | `... --blend-mode artist` | 硬切面保护 + 滞后连接线稿 |
| 柔焦喷枪 / 柔和体积 | `... --blend-mode soft`（别名 `smooth`） | 允许内部羽化 |
| 平涂赛璐璐 | `... --blend-mode flat` | 硬边硬切基准 |
| 波普网点 / 半调构成 | `scripts/halftone_craft.py preset --kind <组件> --theme <PCCS> --screens <n> --role secondary|hero` | 强弱需结合点径、网频、对比度与倍率综合评估 |
| 可选端到端矢量桥 | `scripts/omnisvg_bridge.py route --task illustration --brief` | 仅开启且就绪时可选，不覆盖上述分层原则 |

- 若执行矢量化并做 PCCS 换色，沿用 R12 工程自检（`<feGaussianBlur>` = 0、路径数 ≤160、透明边干净、换色后避让关系不变），并在交付中如实标注素材是原生矢量、透明位图还是矢量化产物。

## 本册用到的脚本

| 脚本 | 何时用 | 一行示例 |
|---|---|---|
| `check_svg.py` | SVG 质量门(9 项) | `python scripts/check_svg.py <目录>` |
| `fetch_svg.py` | Iconify 取图标+许可 | `python scripts/fetch_svg.py iconify --set tabler --query rocket` |
| `ai_export.py` | 矢量道存活验证 | `python scripts/ai_export.py <项目>/src --svg` |
| `omnisvg_bridge.py` | 可选 OmniSVG 矢量引擎路由/生成（仅开启且就绪时优先；否则回退原生） | `python scripts/omnisvg_bridge.py route --task illustration --brief` |
| `svg_vectorize.py` | Cel-Vector 洁净重绘 + QA 检定/自动微调 + 语义槽 + PCCS 换色（R11 新增 `--blend-mode artist` 去描摹感引擎；R10 `gradient` 零模糊真矢量高清渐变；保留 `soft`/`smooth` 柔焦与 `flat`） | `python scripts/svg_vectorize.py redraw --input orig.png --output out.svg --preset cel-vector --blend-mode artist --recolor-theme pccs_cherry_tea` |
| `halftone_craft.py` | 纯平波普半调小球构成引擎（丝带/蝴蝶结/星芒/星环/爱心 1–4 屏 / PNG 道具 3–5 屏；R10 新增 `--role secondary|hero` 强弱表现力分层） | `python scripts/halftone_craft.py preset --kind halftone_ribbon --theme pccs_cherry_tea --screens 3 --out ribbon.svg` |

> 参数的权威说明在脚本自身 `--help`(不在此复制);全量索引见 `docs/scripts.md`。
