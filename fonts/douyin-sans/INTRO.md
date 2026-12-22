# 抖音美好体

| 属性 | 值 |
|---|---|
| 字体文件 | DouyinSansBold.ttf |
| 字重/变体 | 名义 Bold 单字重，**实测 OS/2 usWeightClass=400**（仅此一重） |
| 分类 | 标题冲击 |
| 气质关键词 | 抖音,短视频,醒目,年轻 |
| 协议/来源 | SIL OFL 1.1 · github.com/bytedance/fonts |

> ⚠️ **元信息提示（实测 fontTools 4.68）**：文件名与子族名带 Bold，但 `OS/2.usWeightClass = 400`（内族名 `DouyinSans` / `抖音美好体`）。CSS 必须写 `font-weight: 400` 并在根容器设 `font-synthesis: none`；写 700 会触发浏览器伪粗体，字形发厚糊边。`title_forge.py --font douyin-sans` 按真实轮廓取字，不受影响。

## 气质描述
字节跳动开源的醒目粗黑,短视频封面辨识度高。字库补全版见 nano-tik-baz-hei。

## 适用
短视频封面、口播标题、年轻化活动。

## 慎用
长正文;生僻字多时换 nano-tik-baz-hei。

## 示例句
「海内存知己,天涯若比邻 0123456789」

> 本地缺失时:`python scripts/fetch_font.py douyin-sans`
