# DESIGN.md 规范:把一套视觉系统锁成可移植文件

> **何时读**:用户说「锁定这套风格 / 给我 DESIGN.md / 别的项目也要用这套」;或同一品牌要出 ≥2 张物料。
> 单张出稿**不**自动写 DESIGN.md;已存在时只刷新 `## Exports`,不覆盖系统。
> 来源:awesome-design-md(YAML Token + 9 段结构)、hallmark `design-md.md`(锁定系统、永不覆盖)。

## 一、文件结构(约 60–90 行)

```markdown
---
name: <品牌/项目名>
version: 1
style: <new-chinese | brand-editorial | ... | custom>
tokens:
  color:
    bg: "#F6F1E7"        # 每个色同时给 OKLCH 注释,便于调色相
    surface: "#ECE4D4"
    ink: "#1F1A17"
    muted: "#6A6055"
    primary: "#244F4B"
    accent: "#A92B23"    # 用量上限写在 Do's/Don'ts
  font:
    display: "NotoSerifSC"
    body: "NotoSansSC"
    num: "RobotoFlex"
  scale: { base: 24, ratio: 1.425 }
  radius: { card: 4, pill: 999 }
  space: { pad: 44, gap: 28 }
---
```

其后 9 段,顺序固定:

1. **Visual Theme & Atmosphere**:3–5 句气质描述 + 4–8 个关键词。
2. **Color Palette & Roles**:每色的角色、OKLCH、用量上限(如 accent 全图 ≤2 处)。
3. **Typography Rules**:字体分工、字号阶、行高(中文标题 ≥1.3)、字距;真字重。外部规范里的商业/系统字体一律按下方「开源替代字体映射表」落到 `fonts/` 现有免费商用字体,并在本段写明「原字体 → 替代字体」。
4. **Layout & Grid**:画布、网格列数、安全边距、对齐线 ≤3 条。
5. **Components**:印章/标签/按钮/卡片等可复用件的配方。
6. **Depth & Material**:阴影、纸感、颗粒、渐变(须 `in oklch`)。
7. **Imagery**:照片/AI 生图/抠图规则,禁手绘 SVG 插画冒充主视觉。
8. **Do's and Don'ts**:各 5–8 条,写成可机检的句子。
9. **Agent Prompt Guide**:一段可直接喂给生图/排版 Agent 的风格提示词。

文末 `## Exports`:`design_kit.py tokens --style <slug> --format css` 的产物路径。

## 二、落地流程

1. 定稿后跑 `design_kit.py tokens --style <slug> --format json`,把结果写进 YAML 头;
2. 填 9 段(从实际 HTML 反推,不从风格分册抄);
3. `design_ledger.py record <final.html> --project <name>` 登记指纹;
4. 之后每次出稿先读 DESIGN.md:选型一律服从它;确需偏离时追加 `## Variants`,不在页面里局部覆盖。

## 三、开源替代字体映射表(Font Substitutes)

外部 DESIGN.md / 品牌规范常写商业或系统字体,本仓不分发也不假设本机已装。写 `tokens.font` 时按下表替换为 `fonts/<目录>` 中的免费商用字体(授权见各目录 `INTRO.md`):

| 外部字体 | 气质 | 替代(`fonts/` 目录) | 备注 |
|---|---|---|---|
| Inter / Helvetica Neue / Arial | 中性无衬线 | `english-roboto-flex`;中文配 `harmonyos-sans` 或 `misans` | Roboto Flex 可变轴可调宽度与视觉字号 |
| SF Pro / SF Pro Display | 系统 UI 无衬线 | `english-roboto-flex` + `harmonyos-sans` | 数字表格用 Roboto Flex 等宽数字 `tnum` |
| Georgia / Times New Roman | 书报衬线 | `english-eb-garamond`;中文配 `source-han-serif` | |
| Garamond / Adobe Garamond | 古典衬线 | `english-eb-garamond` + `source-han-serif` | |
| PingFang SC / 苹方 | 中文 UI 黑体 | `harmonyos-sans` / `misans` / `source-han-sans` | 正文首选 `source-han-sans`(字重全) |
| Microsoft YaHei / 微软雅黑 | 中文系统黑体 | `alibaba-puhuiti` / `source-han-sans` | |
| 方正兰亭黑 / 汉仪旗黑 | 现代黑体 | `alibaba-puhuiti` / `yshi-new-hei` | |
| DIN / DIN Pro | 工业几何数字 | `english-roboto-flex`(收窄宽度轴);中文标题配 `alimama-shuheiti` | |
| Futura / Avenir(圆润几何) | 友好几何 | `alimama-fangyuanti`(中文圆体)+ `english-roboto-flex` | |
| 方正粗黑 / 造字工房力黑 | 粗壮标题黑 | `alimama-shuheiti` / `douyin-sans` / `smiley-sans` | 仅标题,正文换 `source-han-sans` |
| 汉仪菱心 / 锐字(动感斜体) | 动感标题 | `alimama-agile`(阿里妈妈灵动体)/ `dingtalk-jinbuti` | `alimama-agile` 为可变字体,注意字重轴 |
| 方正楷体 / 华文楷体 | 楷书人文 | `lxgw-wenkai` / `chill-zhuo-kai` | |
| 方正仿宋 / 华文仿宋 | 仿宋公文 | `insomnia-fangsong` | |
| 宋体 / 思源宋体商业版 | 书刊宋体 | `source-han-serif` | |
| 手写/毛笔类商业字体 | 书法手写 | `alimama-dongfangdakai` / `liyu-shoushu` / `alimama-daoliti` | 仅大标题,先确认字库覆盖 |

规则:①替代后在 DESIGN.md 第 3 段保留「原字体 → 替代字体」一行;②不可在 CSS 回退链里写商业字体名指望本机碰巧装有(导出机与用户机不同);③映射表新增字体前先确认 `fonts/download.json` 已登记该目录。

## 四、与品牌系统的关系

`brand-system.md` 管**输入**(用户给的 logo/VI/品牌色);DESIGN.md 是**输出**(本仓定稿后锁定的系统)。冲突时用户 VI 优先。
