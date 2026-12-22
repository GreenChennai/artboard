# 淘宝买菜体

| 属性 | 值 |
|---|---|
| 字体文件 | TaoBaoMaiCaiTi-Regular.ttf |
| 字重/变体 | Regular 单字重(OS/2 usWeightClass=400,仅此一重,别写 bold) |
| 分类 | 标题冲击·生活促销 |
| 气质关键词 | 生鲜,买菜,亲民,活泼,电商 |
| 协议/来源 | 免费商用(阿里巴巴字体授权)· alibabafonts.com |

> ⚠️ **元信息缺陷（实测 fontTools 4.68）**：该文件 `name` 表缺 family(1) 与 full name(4)，仅剩子族名 `Regular` 与 PostScript 名 **`TBMCYXT`**。因此：
> - CSS 里不能指望 `font-family: 'TaoBaoMaiCaiTi'` 命中系统/内嵌族名；必须用 `@font-face { font-family: 'TBMaiCai'; src: url('fonts/taobao-maicai/TaoBaoMaiCaiTi-Regular.ttf'); }` 自定义别名，或直接按文件路径（fontTools/PIL/`title_forge.py --font taobao-maicai`）加载。
> - 浏览器 `document.fonts` 只能按你声明的 `@font-face` 别名查询；排版时 `font-weight` 固定 400 + `font-synthesis: none`，禁止 700 伪粗体。

## 气质描述
手写感圆润黑,像菜市场手写价签,亲切接地气。

## 适用
生鲜/社区团购/外卖促销、价格标签、生活类标题。

## 慎用
正式/高端/文艺调性。

## 示例句
「海内存知己,天涯若比邻 0123456789」

> 本地缺失时:`python scripts/fetch_font.py taobao-maicai`
