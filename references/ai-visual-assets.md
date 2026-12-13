# artboard AI 视觉素材协同与生图提示词工程

> **定位**:打通「**AI 生图造画魂 × HTML/CSS 造版骨**」的完整工作流。
> **何时读**:Step 4.5 判定需要视觉主体图、氛围背景图、定制插画、3D 质感元素或国风意境底图时（**所有分支通用，主流程与公众号封面统一口径**）。
> **分工**:图库/爬虫检索与版权规则见 `materials.md`；抠图与位图精修命令见 `imaging.md` / `cutout.py`；本册专注**何时主动生图、如何写出可直接上版的专业生图提示词、以及无生图能力时如何与用户无缝协作**。

---

## 一、核心原则：为什么必须"生图 + 排版"协同？

- **AI 生图的强项**：光影氛围、写实摄影质感、定制插画、3D 玻璃/金属/陶艺微缩物体、东方水墨/岩彩肌理；
- **AI 生图的致命弱点**：中文汉字笔画错误、精准多层级排版不可控、价格/日期/二维码改一个字要全图重抽；
- **HTML/CSS 引擎的强项**：100% 精准中文真文本、像素级网格对齐、随时定点改字改价、九格式（含矢量/动图/印刷）输出。

**铁律分工**：
1. **凡是用户自有真实产品、真人实拍、品牌真实 Logo** → 只能用户提供，绝不 AI 捏造（守 `materials.md` 红线）；
2. **凡是氛围背景、创意隐喻主体、国风插画、3D 装饰物、无品牌限制的场景静物** → 优先走 AI 生图（比在图库大海捞针快得多、审美高一个量级！）。

---

## 二、双轨能力路由(开工即自检，不等用户提醒)

在 Step 4.5 判定需要配图（且非用户实拍产品/真实人像）时，Agent 立即根据自身工具环境走对应轨道：

### 轨道 A：当前 Agent 具备生图工具（如 `generate_image` / DALL·E / Imagen / 即梦 MCP 等）
**主动意愿规则**：只要画面有了定制位图会明显更惊艳（海报主视觉、节气/新中式插画、发布会 3D 材质背景、活动氛围底图），**直接主动调用生图工具生成素材，不要等用户提醒"你帮我生张图"，更不要偷懒退回纯色块！**
- 生成后立刻落地到项目 `src/img/`；
- 若为独立主体物 → 自动走 `scripts/cutout.py <图> --defringe --rim-light <底色> --contact-shadow --trim`；
- 若为氛围背景图 → 视版式走 `scripts/imageops.py fade-edge` 渐隐融底，再用 `contrast-check` 验收压字对比度；
- 生图失败或构图跑偏 → 调整提示词重抽 1 次，最多不超过 2 次。

### 轨道 B：当前 Agent 无生图工具（纯文本/代码环境）
**绝不拿丑陋的纯色块或毫不搭调的图库图糊弄用户！** 按以下协作流程执行：
1. 先根据选定的构图与风格，向用户输出一张**「即拷即用 · AI 生图提示词卡」**（见 §四 标准格式）；
2. 明确告知用户：生成的图将放在画布哪个位置（主体/背景）、为什么需要该留白与底色，以及「生成后直接发给我，我会自动抠图/调色并完成最终排版导出」；
3. 如果用户说「先不用生图，直接先出一版」→ 降级为纯排版/矢量方案或免费图库图，并在交付说明中标注「后续补入该提示词生图即可进一步升级」。

---

## 三、上版级 AI 生图 6 条黄金构图纪律(写 Prompt 必带)

普通提示词生出来的图**根本没法做海报**（满屏塞满没地方写字、自带乱码文字、主体贴边切坏）。Artboard 专用提示词必须锁死以下 6 条：

1. **严禁图内文字（No Text Rule）**：永远在提示词末尾加 `no text, no typography, no watermark, no logo, no letters, no Chinese characters`（中文加「画面中严禁出现任何文字、水印、字母、Logo」），把文字 100% 留给 HTML 真文本！
2. **预留排字负空间（Negative Space Lock）**：明确指定主体位置与留白区！例如：
   - 顶部排大标题 → `subject positioned in lower half, clean minimal empty space in upper 40% for layout`；
   - 左文右图 → `subject on right third, clean uncluttered negative space on left 55%`；
   - 居中仪式感 → `small centered subject surrounded by vast clean margin`。
3. **抠图主体必用纯色无影底（Cutout-Ready Prompt）**：凡是要用 `cutout.py` 抠出来与文字穿插的独立物件，必须声明：
   `isolated single object on pure solid #FFFFFF white background, studio softbox lighting, no cast shadow on floor, crisp clean silhouette edges`（这样 `cutout.py --engine flat` 毫秒级就能抠出完美边缘，且可再用 `--contact-shadow` 统一全图真实投影！）。
4. **色板与海报 `:root` Tokens 强绑定**：把海报主色调（如「暖宣纸米色 `#F6F1E7` 与朱砂红点缀」或「深曜石黑 `#121316` 与冷银蓝边缘光」）直接写进提示词，保证位图一放进 HTML 就浑然天成。
5. **画幅严格匹配目标画布**：小红书 3:4 (`3:4`)、抖音/电影 9:16 (`9:16`)、发布会 KV 16:9 (`16:9`)、公众号主封 21:9 或 16:9 (`16:9`)、独立抠图件 1:1 (`1:1`)。
6. **材质与镜头语言具体化**：不说"高级、好看"，要说「微距静物摄影、85mm 镜头浅景深、柔光箱侧逆光、宣纸纤维肌理、3D 磨砂玻璃折射、胶片颗粒感」。

---

## 四、无生图能力时的「即拷即用提示词卡」标准模板

当 Agent 无法直接生图时，按以下结构直接输出给用户（用户复制即可在即梦 / 可灵 / Midjourney / Flux / GPT Image 中一键生成）：

```markdown
### 🎨 配套视觉素材生图提示词（生成后发给我即可自动抠图并合成排版）

- **素材角色**：[背景氛围层 / 独立可抠主体物 / 局部插画]
- **推荐比例**：`3:4`（或 `16:9` / `1:1`）
- **适配工具**：即梦 AI / 可灵 / Midjourney v6 / Flux / GPT Image
- **构图说明**：主体偏下/偏右，上方/左侧预留 40% 干净留白给 HTML 主标题排版

**中文提示词（即梦 / 可灵 / 豆包直用）：**
> [主体与场景具体描述]，[风格与材质细节]，[配色与海报主色对齐]，[构图与留白方位说明]，画面干净高级，电影级布光，严禁出现任何文字、水印、字母或 Logo。

**英文提示词（Midjourney / Flux / GPT Image 推荐）：**
> [Detailed subject & material], [lighting & mood], [color palette aligned with poster tokens], [composition with explicit negative space or pure #FFFFFF isolated background], ultra-clean editorial aesthetic, no text, no watermark, no logo, no letters --ar 3:4

**反向提示词（可选填）：**
> text, typography, Chinese characters, watermark, logo, busy background, cluttered, low quality, oversaturated neon
```

---

## 五、5 大高频海报场景黄金提示词公式

| 场景 | 素材角色 | 关键 Prompt 骨架 | 上版后处理链 |
|---|---|---|---|
| **1. 独立可抠主体物**（茶杯/礼盒/3D 图标/器物） | 主体 | `isolated single [物件], minimalist studio photography, crisp silhouette, pure solid #FFFFFF background, no floor shadow, soft rim lighting, no text` | `cutout.py --defringe --rim-light <海报底色> --contact-shadow --trim` |
| **2. 新中式 / 节气意境底图** | 背景 | `Chinese modern minimalism editorial art, [意象如青梅枝/远山云雾/宣纸水墨], muted celadon and warm rice paper tone, vast negative space in upper left 50%, subtle paper texture, no text, no seal` | `imageops.py fade-edge --sides top,left --feather 0.3` + 叠排竖/横中文大标 |
| **3. 科技发布 / 3D 质感 KV** | 背景/主体 | `sleek 3D abstract sculpted [磨砂玻璃/液态金属/光棱], dark obsidian background #121316, subtle directional rim light in [主色], clean dark negative space on left 55% for typography, Octane render, ultra crisp, no text` | 直接铺底 + `contrast-check` 过线 + 左侧精排大标 |
| **4. 新消费 / 咖啡烘焙静物** | 背景/主体 | `editorial lifestyle still life photography of [单品], warm morning sunlight casting soft architectural shadows on travertine stone, shallow depth of field, muted warm cream palette, generous empty space at top 40%, no text` | 顶部压极轻渐变遮罩或直接留白排杂志感宋体大标 |
| **5. 影视 / 文化展演海报** | 全幅氛围 | `cinematic film still aesthetic, [戏剧性剪影/光束切开暗场/城市雨夜倒影], moody teal and warm amber color grading, subtle 35mm film grain, large dark negative space in lower third for title and credits, no text` | `imageops.py fade-edge --sides bottom --feather 0.25` + 底部排大字与演职员表 |

---

## 六、本册用到的脚本

| 脚本 | 何时用 | 一行示例 |
|---|---|---|
| `cutout.py` | 抠出 AI 生图主体并做去色溢/环境光/接触阴影 | `python scripts/cutout.py src/img/hero.png --defringe --rim-light '#121316' --contact-shadow --trim` |
| `imageops.py` | 氛围图渐隐融底、色温统一、对比度验收 | `python scripts/imageops.py fade-edge src/img/bg.png --sides top --feather 0.3` |
| `capabilities.py` | 开工先探测本机生图能力,给出推荐素材路线(6 级) | `python scripts/capabilities.py` |
| `gen_image.py` | 统一生图入口;无能力时 exit 0 输出 `MANUAL_PROMPT_CARD` | `python scripts/gen_image.py --prompt "…" --aspect 3:4 --out src/img/hero.png` |
| `extract_parts.py` | AI 图集/贴纸板拆成逐件透明 PNG + index.json | `python scripts/extract_parts.py sheet.png --bg-color auto --outline 6` |

### v2.1 素材链路
`capabilities.py` → `gen_image.py`(或用户回传位图)→ `cutout.py` / `extract_parts.py` → `imageops.py match-tone` → 上版。参考图复刻先读 `prompt-reverse.md`。媒介分配见 `design-core.md §三·五`。

### 一键生成提示词卡（省 Token，免手写模板）
```bash
python scripts/design_kit.py ai-prompt --scene new-chinese --subject "青梅枝与白瓷茶杯" --ar 3:4 --space top --markdown
```
