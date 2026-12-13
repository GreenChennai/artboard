# artboard 中文排版 CSS 落地

> **何时读**:写中文正文/标题的 HTML 时;或自检发现标点别扭、中西文挤在一起、标题断在词中间。
> 规则在 `typography-rules.md`,本册只给 **CSS 实现**(浏览器默认不做这些)。冲突时规则优先。
> 来源:MDN `text-spacing-trim` <https://developer.mozilla.org/zh-CN/docs/Web/CSS/Reference/Properties/text-spacing-trim> ·
> MDN `text-autospace` <https://developer.mozilla.org/zh-CN/docs/Web/CSS/Reference/Properties/text-autospace> · W3C clreq

---

## 〇、先认清:浏览器默认会做什么、不会做什么

| 你要的效果 | 浏览器默认 | 需要你做 |
|---|---|---|
| 句读点不出现在行首 | ✅ 会(`line-break` 默认 `auto` 已含禁则) | 用 `line-break: strict` 收紧 |
| 全角标点行尾挤压为半角 | ❌ 不会(永远占 1em) | `text-spacing-trim` |
| 连续两标点 2em → 1.5em | ❌ 不会 | `text-spacing-trim` |
| 中西文之间 1/4 em 空隙 | ❌ 不会(要手写空格) | 文本内写 U+2005(`typeset.py space` 自动插);`text-autospace` 在 Edge/Chrome 158 **实测不支持**,仅作渐进增强;手写兜底可用 `&thinsp;` |
| 中文标题按语义断行 | ❌ 不会(按任意字符断) | 手动 `<span class="tl">` + `<wbr>` |
| 破折号/省略号不拆行 | ⚠️ 部分 | `white-space: nowrap` 包裹 |
| 汉字不拉长压扁 | ✅ 默认不会(除非你写了 `transform`) | 别写 `transform: scaleX()` |

**结论**:禁则免费,挤压和间距要钱。所以下面的配方是必需的,不是可选优化。

---

## 一、行高与字距:三条数值铁律(先看这个)

> 来源:open-design `craft/typography.md`(Apache-2.0)的 **CJK overrides**。
> 这三条不是风格偏好,是**数值下限** —— 机检 `check_slop.py` 会拦(规则 id 标在括号里)。

### 1.1 中文行高下限:标题 ≥1.3,正文 1.7–1.8

| 文本 | 拉丁 | **中文** | 本技能落地值 |
|---|---|---|---|
| Display / H1(≥32px) | 1.0–1.2 | **1.3–1.4** | 主标 **1.3–1.4**(`guardrails.md §3` 的"标题 1.1–1.3"是**拉丁**口径;中文按本表) |
| Body(15–18px) | 1.5–1.6 | **1.7–1.8** | 正文 **1.75**(中文黄金组合) |

**中文没有"大字号豁免"**:96px 的封面主标配 `line-height:1.05`,两行中文肉眼可见地相撞 ——
字号越大越危险(字面更大,同样的行高比例留给字间的余量更小)。
**封面/hero 主标题第一个查**,这是最高频的违规点。

机检分级(`cjk-leading`):**强制换行**(`<br>` 或 `<span class="tl">` 排两行)按 **P0** 报;
单行中文标题按 P1 提醒(文案一改就可能撞行)。

### 1.2 负字距是拉丁专属:中文标题用 0

CJK 已经在固定 em 网格上,`letter-spacing:-0.02em` 只会**挤压字形**,而不是收紧字距 ——
中文 display 用 `0`(`cjk-negative-tracking` 会提醒)。锐利促销风确要负字距时,那是**风格决定**:
加 `<!-- slop-ignore: cjk-negative-tracking -->` 并在交付报告里说明依据。

### 1.3 字距方向:大写要松,中文大标题微松或零

| 场合 | 字距 |
|---|---|
| 全大写 ALL CAPS | **≥0.06em**(硬下限;本技能习惯 0.08em) |
| 英文小字(11–13px) | 0.01–0.02em(正值) |
| 中文正文 | `0`(禁负) |
| 中文大标题 | 0.02–0.06em(松弛大气);锐利促销风可 0 或负(见 1.2 的例外流程) |

> **中英混排(英文眉题压中文标题)是最常见的一组**:紧行高 / 负字距**只给拉丁那一层**,
> 别让它从公共父级继承到中文块上(继承是这类事故的唯一来源)。

---

## 二、标点挤压:`text-spacing-trim`

控制 CJK 标点的内部间距(把 1em 的全角标点按要求压到半角 / 1.5em→1em)。

```css
.poster {
  text-spacing-trim: space-first;      /* 推荐值,见下表 */
}
```

| 值 | 效果 |
|---|---|
| `normal` | 不挤压(默认,标点永远占满 1em) |
| `space-first` | 行首标点压到半角宽,连续标点压缩;**行尾不压**(最稳,推荐) |
| `space-all` | 行首行尾全压(更紧,但行尾可能显得空) |
| `trim-start` | 只处理行首 |

**降级写法**(引擎版本不可控时必须):
```css
.poster { text-spacing-trim: normal; }              /* 兜底 */
@supports (text-spacing-trim: space-first) {
  .poster { text-spacing-trim: space-first; }
}
```

> ⚠️ **导出验证是硬要求**:`text-spacing-trim` 的支持随 Chromium 版本变化,而 Kiln 的**浏览器车道**
> 用的就是**系统 Edge/Chrome**(自研车道另算,见 `references/export.md`)。写完后必须导出 PNG 肉眼确认标点位置;若确认不支持,退回手写方案(§六)。

---

## 三、中西文 / 数字间距:首选 U+2005,`text-autospace` 仅作渐进增强

> ⚠️ **实测(2026-11,Edge 158.0.4370 / Chrome 158.0.8127,Kiln 浏览器车道与 fallback 一致)**:
> `@supports (text-autospace: ideograph-alpha)` **为假**——写了也静默无效。

**首选:把间距写进文本,用 U+2005(四分之一 em 空格)**。实测 40px 思源黑「中A」:

| 插入字符 | 增宽 | 合 em |
|---|---|---|
| U+2009 thin space(`&thinsp;`) | +8px | 0.20em |
| **U+2005 四分之一 em 空格** | **+10px** | **0.25em ✅ 正好是 guardrails 要的 1/4** |
| 普通空格 U+0020 | +13.3px | 0.33em |

自动插入:`python scripts/typeset.py space <html> --write`(跳过 style/script/code/pre/title 与 `data-typeset-skip`,已有空白不重复加)。

下面的 `text-autospace` 仅作**将来引擎支持后自动生效的渐进增强**;**与 U+2005 二选一,不要同时开**(会双倍间距)。

原说明:`text-autospace` 会自动在中日韩文字与拉丁字母、数字之间插入 1/4 em 间距(即 `guardrails.md:46` 要的那个 1/4 空格)。

```css
.poster {
  text-autospace: ideograph-alpha ideograph-numeric;
}
```

| 值 | 作用 |
|---|---|
| `ideograph-alpha` | 汉字 ↔ 拉丁字母 之间自动加间距 |
| `ideograph-numeric` | 汉字 ↔ 数字 之间自动加间距 |
| `punctuation` | 标点处的间距优化 |
| `no-autospace` | 关闭 |

```css
/* 降级:先关,支持才开 */
.poster { text-autospace: normal; }
@supports (text-autospace: ideograph-alpha) {
  .poster { text-autospace: ideograph-alpha ideograph-numeric; }
}
```

**与手写空格的关系**:如果文案里已经手打了空格(`共计 24 帧`),`text-autospace` 会**再**加一份 → 间距翻倍。
→ **二选一**:要么全用 `text-autospace` 且文案不写空格,要么写空格且不开 `text-autospace`。**同一项目内必须统一。**

> 中西文**怎么搭**(搭配矩阵/密度匹配/双语层级)见 `bilingual-typography.md`;本节只管"间隔多大"。

---

## 四、断行控制:四件套

```css
.poster {
  word-break: normal;          /* 1. 容器必须 normal!keep-all 只给带 <wbr> 的标题(.t-keep) */
  line-break: strict;          /* 2. 严守禁则:句读点/收尾引号不落行首 */
  overflow-wrap: break-word;   /* 3. 西文长词兜底,防溢出 */
  text-wrap: pretty;           /* 4. 避免末行孤字(见下) */
}
```

| 属性 | 为什么 |
|---|---|
| `word-break: normal` | `normal` **本来就不劈英文单词**(劈词的是 `break-all`);`keep-all` 会把连续汉字当成一个「词」→ 正文溢出。**容器禁用 keep-all**,只在配了 `<wbr>` 的标题(`.t-keep`)上用。机检 `keepall-container`(P1) |

> **实测**(300px 宽盒、20px、同一句中文):`normal` 3 行 / scrollWidth 300 ✅;`keep-all`(无标点)**1 行 / 620 ❌ 溢出一倍多**;`keep-all`(带逗号)3 行但只能在标点处断、行尾参差;`normal` + `extraordinarily` 英文词**未被劈开**。
| `line-break: strict` | 收紧禁则。`auto` 会在某些情况下放松(比如允许逗号落行首),`strict` 不放 |
| `overflow-wrap: break-word` | 最后一道防线:URL、长英文词不溢出画布 |
| `text-wrap: pretty` | 优化末行,减少孤字;`balance` 只匀称不认语义,**标题不许单用**(见 §五) |

> ⚠️ `text-wrap: balance` 与 `pretty` 的区别:`balance` 让各行长度接近(好看但断点随机),`pretty` 只优化孤字(保守)。
> `guardrails.md` 的「孤字」是硬禁,所以**正文用 `pretty`,标题用手动断行**。

---

## 五、标题语义断行(沿用 `typography-rules.md` §一)

CSS 帮不了语义 —— 标题必须**手动给断点**。

```html
<h1 class="title">
  <span class="tl">新手摄影</span>
  <span class="tl">6 个避雷点</span>
</h1>
```
```css
.title .tl { display: block; }          /* 每个 span 一行 */
```

配套(让自动回退也安全):
```css
.title {
  word-break: keep-all;
  line-break: strict;
  text-wrap: balance;    /* 只在"没手动断行"时兜底;手动断行后它不起作用 */
}
```

**软断点**(允许但不强制断):
```html
<span class="t-keep">店群运营<wbr>被认定为<wbr>拆分收入</span>
```
`<wbr>`(U+200B 语义)告诉浏览器"这里可以断",比硬 `<br>` 灵活。

**验收**:每行独立成意。读一遍断好的标题,任意一行的最后一个词和下一行第一个词**不能组成一个词**。
- ✅ `新手摄影 / 6 个避雷点`
- ❌ `店群运营被认 / 定为拆分收入`(「认定」被劈开)

---

## 六、降级方案(引擎不支持新属性时)

若导出验证发现 `text-spacing-trim` / `text-autospace` 无效,用手工方案补足:

### 6.1 中西文 1/4 em 间距

```html
共计&thinsp;24&thinsp;帧
```
```css
.lat { margin-inline: .06em; }   /* 等价的类方案 */
```
- `&thinsp;` = 窄空格(1/6–1/5 em),接近 1/4 em
- 或精确点:`&#8288;` 不推荐;`&thinsp;` 最实用

### 6.2 标点挤压(手工)

只对**行尾紧邻边界**的标点做局部处理:
```html
<span class="squeeze">,</span>
```
```css
.squeeze { display: inline-block; width: .5em; text-align: center; }
```
⚠️ 只用于**确定的、少量**位置(如标题末尾的句号),不要全文套——全文手工挤压会引入更多错位。

### 6.3 决策顺序

```
1. 先试 text-spacing-trim + text-autospace(一行 CSS)
2. 导出 PNG 验证
3. 不支持 → 中西文用 &thinsp; 手写(便宜、可控)
4. 标点挤压放弃(手工代价 > 收益),改用 line-break: strict 保禁则即可
```

---

## 七、破折号 · 省略号 · 引号(Unicode 规范)

| 符号 | 正确 | 错误 | 码位 |
|---|---|---|---|
| 破折号 | `——`(两个 U+2014) | `――`、`--` | U+2014 ×2 |
| 省略号 | `……`(两个 U+2026) | `...`、`。。。` | U+2026 ×2 |
| 左双引号 | `"` | `"`(直引号) | U+201C |
| 右双引号 | `"` | `"` | U+201D |
| 单引号 | `' '` | `' '` | U+2018 / U+2019 |
| 书名号 | `《》` | `<>` | U+300A / U+300B |
| 间隔号 | `·` | `・`、`．` | U+00B7 |
| 连接/范围 | `–`(en dash) | `-`(hyphen) | U+2013 |

**不许拆行**:
```css
.nowrap { white-space: nowrap; }
```
```html
<span class="nowrap">——</span>  <span class="nowrap">……</span>
```
破折号/省略号占 2 字宽,**必须整体**,断到下一行会出现行首 `—` 的畸形。

---

## 八、字体特性(可选,按字体支持)

```css
.poster {
  font-feature-settings: "palt" 1;        /* 西文/标点比例宽度,收紧标点 */
  font-variant-east-asian: proportional-width;   /* 等价的标准属性,优先用这个 */
}
```
- `"palt"` 让全角标点在**非行首行尾**时按半角绘制,视觉上比 `text-spacing-trim` 更彻底
- **风险**:部分中文字体不支持 `palt`,开启后无变化;少数字体开启后标点贴太紧
- **用法**:先不开,导出对比一次,确认变好再开

数字相关(`font-variant-numeric`)见 `numeric-typography.md` §一,不在这里重复。

---

## 九、竖排(可选,特殊风格用)

```css
.vertical { writing-mode: vertical-rl; text-orientation: upright; }
```
- 竖排下 `text-spacing-trim` 依然生效
- 数字用 `text-combine-upright: digits 2` 让两位数横向合并
- ⚠️ 竖排 + 固定画布 + 长文 = 极易溢出,只在**短标题/书法风**用

---

## 十、可复制配方(整段抄)

```css
:root{
  --cjk-safe: 1;
}
.poster{
  /* ① 断行与禁则(免费,必开);容器不写 keep-all(§四) */
  word-break: normal;
  line-break: strict;
  overflow-wrap: break-word;

  /* ② 孤字优化(正文) */
  text-wrap: pretty;

  /* ③ 平滑与可读 */
  -webkit-font-smoothing: antialiased;
  text-rendering: optimizeLegibility;

  /* ④ 渐进增强:标点挤压 */
  text-spacing-trim: normal;
  text-autospace: normal;
}
@supports (text-spacing-trim: space-first){
  .poster{ text-spacing-trim: space-first; }
}
@supports (text-autospace: ideograph-alpha){
  .poster{ text-autospace: ideograph-alpha ideograph-numeric; }
}

/* ⑤ 标题手动断行 */
.title .tl{ display:block; word-break:keep-all; line-break:strict; }

/* ⑥ 不拆行的符号(破折号/省略号/数字+单位) */
.nowrap{ white-space:nowrap; }
```

对应 HTML:
```html
<h1 class="title">
  <span class="tl">新手摄影</span>
  <span class="tl">6 个避雷点</span>
</h1>
<p class="body">共计 24 帧,覆盖 <span class="nowrap">9–13 日</span>。</p>
<!-- 上面的空格是 U+2005;手写麻烦就跑 typeset.py space --write -->
```

---

## 十一、中文排版落地自检(9 条)

1. **中文标题行高 ≥1.3、正文 1.7–1.8?**(§1.1;大字号无豁免) 机检 `check_slop.py`
2. **中文没有负字距、大写 ≥0.06em 字距?**(§1.2/§1.3) 机检 `check_slop.py`
3. 容器(`.poster`/`body`/`p`)**没有** `keep-all`;keep-all 只在带 `<wbr>` 的标题上;`line-break: strict` 写了?(机检 `keepall-container`)
4. 导出的 PNG 上,**没有**句读点/收尾引号落在行首?(肉眼,不是看代码)
5. 中西文之间有间距?主方案:`python scripts/typeset.py space --write` 插入 `U+2005`(四分之一全角空格);手动备选:`&thinsp;`。**不要依赖 `text-autospace`** —— Edge/Chrome 158 不支持;**禁止双倍间距**(U+2005 与 `&thinsp;`/`text-autospace` 不得叠加)。
6. 标题是**手动断行**的?每行独立成意?没有词被劈开?
7. 正文末行不是孤字?
8. 破折号用 `——`、省略号用 `……`,且包了 `nowrap`?
9. 引号是弯引号 `""`,不是直引号 `""`?

> 打分走 `design-review-rubric.md`(并入「B 排版质量」25%;孤字/词中劈开直接判该维度 ≤2)。
> 规则条文(为什么这么规定)见 `typography-rules.md`。

## 本册用到的脚本

| 脚本 | 何时用 | 一行示例 |
|---|---|---|
| `check_overflow.py` | 中文排版落地复核(几何) | `python scripts/check_overflow.py <proj>/src` |
| `check_slop.py` | 中文行高/字距机检(§一 三条铁律) | `python scripts/check_slop.py <proj>/src` |

> 参数的权威说明在脚本自身 `--help`(不在此复制);全量索引见 `docs/scripts.md`。
