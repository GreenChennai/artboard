# 阿里妈妈灵动体(Alimama Agile)

| 属性 | 值 |
|---|---|
| 字体文件 | AlimamaAgileVF-Thin.ttf |
| 字重/变体 | 可变字体 wght 100–700、wdth 75–125、slnt 0–12、SRIF 0–1(衬线开关) |
| 分类 | 英文点缀·可变(**仅拉丁/数字/标点,0 个汉字**) |
| 气质关键词 | 灵动,可变多轴,斜度,衬线开关,数字,眉题 |
| 协议/来源 | 免费商用(阿里妈妈字体授权)· alibabafonts.com |

> ⚠️ fontTools 实测:字库仅含 123 个拉丁/数字/标点字形,**不含任何 CJK 字形**。中文会回退到后备字体 —— 不可作中文标题/正文字体,必须与中文字体搭配使用。

## 气质描述
多轴可变的拉丁/数字展示字:宽窄、斜度、粗细连续可调,SRIF 轴可一键开关衬线 —— 适合给中文版面配英文眉题、数字、价格与日期。

## 适用
英文眉题、数据/价格数字、日期期号、字重/字宽动画(轴可插值)。中文部分须另配中文字体:
`font-family: "Alimama Agile", "Source Han Sans SC", sans-serif;`
示例:font-variation-settings: "wdth" 90, "slnt" 8, "SRIF" 1。

## 慎用
不含汉字,勿单独用于中文;默认 Thin,须显式 font-weight;动效里别同时动 4 根轴,会显乱。

## 示例句
「DESIGN SYSTEM 2026 · 0123456789」

> 本地缺失时:`python scripts/fetch_font.py alimama-agile`
