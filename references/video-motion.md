# artboard 视频动效(模式 V:片头/片尾/概括/章节/转场)

> **本册是"视频动效件"的唯一真相源**;`animation.md` 仍是"海报动图(模式 P)+
> 单张场景卡(模式 S)"的真相源。分工表见 §九。
> 与 CutFlow 的边界(**硬**):artboard **只产卡**——出画面件 + 分镜表 + 卡点表;
> 剪辑 / 配乐 / 变速 / 字幕烧录 / 时间线合成一律 **CutFlow** 的领域(§七)。

---

## 离线动效快速入口

参考样片：`docs/samples/v22/loop/src/index.html`（循环）与 `docs/samples/v22/scene/src/index.html`（章节定格）。按顺序引入 `motion_lib.js`、`artboard-clock.js`，并在 `project.json` 声明 `width`、`height`、`duration`、`fps`、`sampling`（与 `timeline` 的 `dur`、`sampling` 保持同步）。`loop` 采样不重复首帧，`hold` 在末帧定格终点。

用 `marks:{cut:'beat:6'}`、`at:'@cut'` 标切点，`keys:[[0,{x:0}],[1,{x:80}]]` 为轨道内相对秒数；镜头用 `scenes[].camera`，换场用 `wipe`、`fade`、`until`，组错峰用 `group`（拍）或 `stagger`（秒）。不同属性分轨，确保任意时刻往返 seek 的画面与 `EV` 事件一致。

校验与出片流程：运行 `python scripts/check_motion.py docs/samples/v22/scene/src/index.html` 取 `events` 数组交给 `sfx_synth.py --cues`，再用 `mux_video.py` 合轨；`python scripts/contact_sheet.py docs/samples/v22/scene/src/index.html --out sheet.png` 用于快速审阅过场与末帧。正式交付经 `export.py`（`--duration` 指定片长，`--max-wait-budget` 控制页面等待预算）。

## 〇、第一原则:视频动效服务"节奏",不是"炫技"

> 观众注意力以**秒**计。片头超过 5 秒 = 直接掉完播率(短视频实操共识)。
> 依据 Apple HIG《Motion》:动效**必须有明确目的**(传达层级 / 提供反馈 / 帮助预判 /
> 等待时分散注意力),不做装饰性动画,不得阻塞内容。

**一句话判据**:拿掉这个动效,观众少理解了什么?答不出来 → 删。
同屏动效 ≤2 组(承铁律 3 的特效上限);片头/片尾**不是必选项**——只有用户要或视频类型需要才做。

## 一、五类画面件 × 时长契约

> **时长全是经验值/工程取值,不是标准**;置信度列就是"打几分",用户与平台实测优先。

| 件 | 作用 | 时长 | 画幅 | 必含元素 | 置信度 |
|---|---|---|---|---|---|
| **片头 Opener** | 建立品牌/主题预期 | **3–5s**(短视频);**5–8s**(教程/短片) | 全画幅(可出血) | Logo 或主标 + 一句话主题 | 经验值(中文短视频实操:严控 3–5s) |
| **片尾 Outro** | 收束 + 引导 | **3–6s** | 全画幅 | 落版 + CTA + 账号信息 | 经验值(结尾留 5–10s 总结引导) |
| **内容概括 Summary** | 预告/回顾要点 | **5–15s**(每条 1.2–2s) | **安全区内** | 3–5 条要点逐个进场 | 工程取值 |
| **章节卡 Chapter** | 分段导航 | **1.5–3s** | **安全区内** | 编号 + 章节名(+一句话副题) | 工程取值 |
| **转场 Transition** | 镜头衔接 | **0.3–0.8s** | 全画幅 | 方向延续(进慢出快) | 工程取值(承 animation.md §九) |

**时长纪律**:片头短视频 ≤5s;转场**比入场短**且方向延续;概括稳定态要"一眼扫完"
(要点 ≤5);全片预算:Σ件时长 ≤ 目标总时长(用户给,或按 §二 类型默认)。

## 二、五类视频 × 动效配方矩阵

| 视频类型 | 节奏特征 | 片头 | 片尾 | 概括 | 章节 | 视觉密度 | 词法(优先) |
|---|---|---|---|---|---|---|---|
| **口播** | 语速主导,画面是补语 | 轻(3s,Logo+主标) | 轻(3s,CTA) | 少用(打断语流) | 可选 | **低** | 信息卡 / 关键词强调 / 下三分 / 逐词高亮 |
| **教程** | 步骤驱动 | 中(4–5s,标题+目录预览) | 中(4s,回顾+引导) | **必用**(开篇目录+结尾回顾) | **必用** | 中 | 图解渐进构建 / 步骤线 / 代码高亮 / 图表构建 |
| **vlog** | 情绪驱动、镜头碎 | 极轻或无 | 轻 | 不用 | 不用 | **低** | 手写批注 / 贴纸 / 转场擦除 / 轻视差 |
| **短片** | 叙事驱动 | 中(5–8s,氛围) | 中(5s,字幕卡) | 不用 | 可选 | 中 | 标题字卡 / 蒙版擦除 / 视差 / 光线流动 |
| **MV** | **音乐驱动** | 重(可 5–8s) | 中 | 不用 | 不用 | **高** | 动力排印 / 逐字节奏 / 形状变形 / 卡点切换 |

**用法**:先按视频类型查本表定"哪些件要做、密度多高",再进 §三 挑语法。
配图需求走 materials.md §0 判定表("视频动效件"=不需要照片,以排版/几何为主)。

## 三、动效语法库(7 式;每式带"导出注意")

> 底层 token/法则/白名单**一律引用不重复**:缓动与时长 token → `animation.md §三`;
> 十二法则 → §二;可动属性白名单 L1/L2/L3 → §十一;五段式 → §八。

| 语法 | 技术 | 适用 | 导出注意(必读) |
|---|---|---|---|
| **动力排印** | 逐字/逐词 `<span>` + stagger + 位移/旋转/缩放 | MV、片头、口号 | 逐字 span 必须过**语义断行**(`typography-rules.md §一`);不跨断行点 |
| **Logo 揭示** | `clip-path` 擦除 / mask 生长 / `stroke-dashoffset` 描边 | 片头、片尾 | 引擎对动画 clip-path 仅支持 **inset/circle/ellipse**;stroke-dashoffset 属 L2 白名单 |
| **数字滚动** | `@property` 注册整数 + counter | 概括、数据卡 | `tabular-nums` 防抖;**终值=文案数值**;时长 ≤1s(`animation.md §十`) |
| **图表构建** | ECharts 逐系列淡入 / SVG 描边画出 | 教程、概括 | **矢量交付时内联 SVG 会栅格化**(`vector-drawing.md §4.5`);位图/MP4 交付不受影响 |
| **蒙版擦除** | `clip-path: inset()` 推进 | 转场、章节 | 同上(仅 inset/circle/ellipse) |
| **视差** | 多层不同速 `translate` | 短片、vlog | 仅 `transform`(L1 白名单) |
| **形状变形** | clip-path polygon 近似 / 多层交叉溶解 | MV、片头 | polygon 动画**未实测** → 先做 5 分钟探针再定;不稳就退交叉溶解 |

## 四、时间轴契约:分镜表(Shot List;模式 V)

```
模式 S(单张卡,animation.md §八):P0静置 → 入场 → 持住 → 出场 → P1静置
模式 V(多镜头件,本册):shot-1 → [转场] → shot-2 → … → shot-N
                          每个 shot 内部仍守五段式;件间用"转场件"衔接
```

**输出物 = 分镜表**(交给 CutFlow 挂轨):

```
shot | 内容      | 时长(s) | 动效语法   | 转场(至下)   | 备注
  1  | 主标+Logo |  3.2    | Logo 揭示  | 蒙版擦除 0.4s | 前置静置 2.0s(吸收捕获起点偏移 ≈1.0s)
  2  | 三条卖点   |  6.0    | 图元 stagger| 淡出 0.4s    | 每项 +120ms
  3  | 落版 CTA  |  4.0    | 焦点收缩   | —            | 收尾静置 0.3s
```

**纪律**:
1. 每个 shot **单独一个 HTML**(`shot-01.html`…,便于重导单镜);同项目复用 tokens;
2. `--max-wait` = 五段总和 + 1.5s(承 `animation.md §八`);
3. **导出总长 = `--max-wait`**(帧数 = `--fps` × `--max-wait`);被"吃"的是**内容对齐**——
   开头 ≈1.0s 的动画进度被跳过(捕获起点偏移)、尾部余帧**冻结在终态**,长度不会被截
   (旧口径"导出片长 ≈ 时间轴总长 − 1.8s(前置静置被录制吃掉)"已作废);
4. 全 finite 禁 infinite、必须出入场(铁律 6;每个 shot 单独守)。

## 五、节奏接口:BPM → 帧(卡点表)

```
拍间隔(ms) = 60000 / BPM / 拍细分
例:120 BPM、细分 1 → 500ms/拍;25fps → 12.5 帧/拍 → 取整到 12 或 13 帧网格
```

```bash
python scripts/beat_sheet.py --bpm 120 --fps 25 --bars 16 [--subdiv 2]
python scripts/beat_sheet.py --list "0.5,1.0,1.6,2.4" --fps 25   # 短视频无 BPM:秒点直接对齐
```

- 输出单行 JSON `points[{index,t_ms,t_sec,frame}]` + stderr 可读表;
- 卡点表 = 每个 shot 出入点对齐帧网格,导出后**抽帧核对**;
- 只输出"画面在第几秒出现",**不做配乐**(§七)。

## 六、画幅与安全区、字幕带共存

| 画幅 | 场景 | 安全区(标准档) | 置信度 |
|---|---|---|---|
| 9:16 / 16:9 / 3:4 | 已有实测 | `video-safe-area.md §二` | 实测 |
| **1:1** | 朋友圈 / 信息流 | 四边 **8%** | **工程取值(未实测)** |
| **4:5** | IG / 小红书竖版 | 顶 8% / 底 **16%** / 左右 8% | **工程取值(未实测)** |
| **2.35:1** | 短片电影感 | 四边 **5%**;字幕带单独处理 | **工程取值(未实测)** |

- 数值已同步进机检(`check_overflow.py --safe-area 1x1|4x5|2.35x1`,auto 判画幅同支持);
- **复核纪律**:安全区数值每 **6 个月**或平台大改版后复核一次;方法 = 目标平台导出真机
  截图 + 量取按钮列/字幕带宽度,回填 `video-safe-area.md §七` 来源表。

**下三分 / 字幕带(lower third;06-C)**:概括/章节卡要跟烧录字幕共存时——
1. 画面件内容**整体让出底部字幕带**(9:16 标准档底 30% 已含;横屏底 16%);
2. 自带"下三分"信息条(人名条/标题条)时:宽度 ≤ 画布宽 70%,贴字幕带**上沿**之上,
   字号 ≥ 字幕字号(video-safe-area.md §四的 marginV 口径),入出场走擦除不盖字幕;
3. 中英双语字幕排版(断行/字号/行距)按 `bilingual-typography.md`,本册不重复。

## 七、与 CutFlow 的分工(边界声明,硬)

| 职责 | 归属 |
|---|---|
| 出画面件(片头/片尾/概括/章节/转场/信息卡/图解卡) | **artboard** |
| 剪辑 / 配乐 / 变速 / 字幕烧录 / 时间线合成 / 剪映草稿 | **CutFlow** |
| **交接物** | MP4 / GIF / **PNG 序列** + **分镜表**(§四)+ **卡点表**(§五) |

> 本册**不写任何剪辑指令**;用户要求剪辑 → 明确回复"这属 CutFlow 范围,artboard 只产卡"。

## 八、交付前自检(模式 V;逐条过)

1. 每个件都有**明确目的**吗?(§〇 判据:拿掉少理解了什么)
2. 时长符合 §一 契约吗?(片头短视频 ≤5s)
3. 全 finite、有出入场吗?(每个 shot 单独守)
4. 内容全在**对应画幅**安全区内吗?(`check_overflow.py <proj>/src --safe-area auto`)
5. 逐字动画过**语义断行**吗?(无词被劈开)
6. 转场"进慢出快"且方向延续吗?
7. 导出后**效果没丢**吗?(对照 §三"导出注意")
8. 分镜表 + 卡点表齐吗?
9. **无障碍**(06-A):有 ≥3 次/秒的闪动/频闪吗?(光敏性不适,删)台词关键信息只靠动画提示吗?
   (`prefers-reduced-motion` 用户降级为淡入淡出——导出产物不受此设置影响,但**同一 HTML 的网页版**必须带该媒体查询分支)

## 九、与 animation.md 的分工(不重复)

| 内容 | 归谁 |
|---|---|
| 缓动 token / 时长 token | `animation.md §三` |
| 迪士尼十二法则映射 | `animation.md §二` |
| 可动属性白名单 L1/L2/L3 | `animation.md §十一` |
| 五段式时间轴硬规范 | `animation.md §八` |
| 模式 P(海报循环) | `animation.md §一–§七` |
| 模式 S(单张场景卡) | `animation.md §八–§十三` |
| **模式 V(多镜头件:片头/尾/概括/章节/转场)** | **本册** |
| **五类视频 × 配方矩阵 / 时长契约 / 分镜表 / 卡点表** | **本册** |
| **画幅扩展(1:1 / 4:5 / 2.35:1)** | 本册提案 → `video-safe-area.md §二` 与机检落地 |

## 九·五、把它写清楚:分镜描述改写对照(出片质量的分水岭)

来源:上游 `_ref/hyperframes/docs/prompting/anatomy.mdx` 的 "Common rewrites" 六组(逐条对照原文);
前六行是**真实生产里反复出现的"写模糊 → 出廉价货"**,最后一行是形容词视角的补强。

| 别这么写 | 改成 | 为什么 |
|---|---|---|
| "then everything holds motionless"(然后一切静止不动) | "settles into a gentle ambient idle(呼吸式缩放 + 缓慢漂移)" | **整幅冻结是廉价感头号来源**(与 `animation.md §1.2` 红线 2 同源):主体可以静,但要有一处环境微动 |
| "12 秒视频"但只写了 5 秒的内容 | 补**尾拍**(收尾静置 + 落版信息)或明确"5 秒后循环回第 1 拍" | 时间轴填不满时,引擎不会替你编 —— 空出来的秒数会变成尴尬的静止 |
| 两个事件写在同一句里("logo 落定同时出现 Slogan") | **显式让位**:"logo fades out fully by 4.2s; at 4.2s READY stamps in" | 同帧两件事 = 观感上"撞车";写出**谁先结束、谁后开始**才有节奏 |
| 想控制最终画面上的字,却不加引号 | **把要出现在画面上的文案原样加引号** | 不加引号的文案会被"转述/改写";引号内的文字被逐字渲染 |
| "no external assets"(不要外部资源) | "**no image or media files**"(不要图片与媒体文件) | **模糊否定**制造歧义:"不要外部资源"连 CDN 运行时都算,而"不要图片/媒体文件"才是真意思(artboard 语境:直接写"零 CDN、字体本地化",见铁律 2) |
| "counts from $0 to $4.2M"(从 0 数到 420 万) | "counts **up to** $4.2M" | **格式盲数字**:位数固定的仪表盘从 `$0` 起步会先显示别扭的 `$0.0M` —— 说清"数到哪",不说"从哪开始" |
| 只写"要有高级感 / 节奏感"(形容词) | 翻成参数:缓动 + 时长 + stagger(`animation.md §3.1/3.2` 的对照表) | 形容词不是参数;"高级"= `0.6s` + 缓出 + 一处环境微动,写得出来才做得出来 |

## 九·六、分镜/简报的两套骨架(照抄,顺序不能乱)

**A. 简报六段式**(来源:上游 `_ref/hyperframes/docs/prompting/anatomy.mdx`;对应 artboard Step 1.5 的"生图式提示词"):

```
[route]      产物是什么、给谁看(artboard:品类 + 用途 + 尺寸)
[spec]       硬规格(画幅/时长/帧率/安全区/平台禁则)
[beats]      逐拍描述(见下面五槽公式)
[copy]       要出现在画面上的文案 —— 一律加引号,逐字渲染
[technique]  动效手法(查 animation.md / video-motion.md 的配方,别自造)
[negatives]  明确不要什么(写具体:"不要图片与媒体文件",不写"不要外部资源")
```

**B. 每一拍的五槽公式**:`[元素] + [动作] + [布局] + [风格] + [时间]`

```
Beat 2 (4–5s): 数据条三根 + 依次升起 48px 错峰入场 + 左对齐占版心 60% + 强调色只给第一根 + 0.4s 缓出
```

> **带时间戳的逐拍写法是原生语言**(`Beat 2 (4-5s): …`),比"然后……接着……"可靠得多 ——
> 它逼你把总时长摊到拍上,顺带避免"12 秒只写 5 秒内容"那类尾巴。

**C. 转场按能量三档选型**(来源:hyperframes `transitions/overview.md`;与本册 §三 动效语法库配套):

| 能量档 | 题材 | 转场候选 | 时长 | 缓动 |
|---|---|---|---|---|
| **Calm 静** | 康养 / 品牌故事 / 高奢 | 模糊交叉淡化 · 焦点拉移 | 0.5–0.8s | `sine.inOut` / `power1` |
| **Medium 中** | 企业 / SaaS / 讲解 | 推滑 · 错峰块 · 垂直推 | 0.3–0.5s | `power2` / `power3` |
| **High 高** | 促销 / 体育 / 音乐 / 发布 | 穿屏缩放 · 过曝 · 重力坠落 · 错峰块 | 0.15–0.3s | `power4` / `expo` |

> 选档的判据是**题材与情绪**,不是"哪个更炫":在安静段落用高速硬切,读起来像故障。
> 与本册 §六(BPM 卡点)配合:卡点决定"什么时候切",能量档决定"怎么切、多长"。

**MV 类长动效**(多镜头、跟歌走)另见 **`references/review-loop.md §六`**:音频→节拍→逐句时间轴的
数据链、多镜头工程的三个组织原则、`sat((t-t0)/w)` 窗口判断,以及交付后的审片闭环。

## 十、参考案例(可跑配方,已机检 + 已导出验证)

`assets/cases/video-opener.html`(片头)/ `video-outro.html`(片尾)/ `video-summary.html`
(概括)/ `video-chapter.html`(章节)/ `video-transition.html`(转场)——
各 9:16、全 finite、每 shot 守五段式;成品 MP4 在 `assets/cases/preview/`。

**验证记录(2026-09-26,机械出分)**:

| 案例 | `check_overflow --safe-area auto` | MP4 导出(browser-anim) | 抽帧三点 |
|---|---|---|---|
| opener | ok / 0 issues | 65f @10fps | 空场 → 全要素在片 → 出场后空 ✓ |
| outro | ok / 0 issues | 65f @10fps | 同上 ✓ |
| summary | ok / 0 issues | 95f @10fps | 同上;数字滚动终值=12 ✓ |
| chapter | ok / 0 issues(修过 1 次:编号越安全区左界 31px) | 52f @10fps | 1.5–2.1s 三要素同框 ✓ |
| transition | ok / 0 issues | 47f @10fps | A→B 擦除到位 ✓ |

> 实测注记:捕获起点在 CSS 时间轴 **≈1.0s** 处(200–400px 页面 0.9–1.0s / 1080×1920 交叉验证
> 1.0–1.25s,实测 2026-10-07;三组样例的推导见 `export.md` §已知行为 / `animation.md §八`)。
> 所以前置静置 ≥2.0s 是**留余量**、不是浪费;抽帧验证仍以"入场在片/出场发生/首尾静置干净"
> 三点为准,不逐帧比对时刻。

## 十四、纯代码电影级视频流水线(v2.1;确定性 seek,从精确第 0 帧起)

### 1. 五全局确定性契约

| 全局 | 含义 |
|---|---|
| `window.DUR` | 片长(秒),渲染器/质检缺省读它 |
| `window.render(t)` | 纯函数:给定 t 画出该帧(Canvas/DOM 均可);`artboard-clock.js` 自动注册 |
| `window.__ab.seek(t)` | 冻结实时钟,同步推进 CSS/WAAPI(`document.getAnimations()`)、GSAP `globalTimeline` 与 `render(t)` |
| `window.READY` | 置 `false` 期间渲染器等待(字体/图片/WebGL 就绪后置 `true`) |
| `window.EV` | 音效打点 `[{t, sfx, gain}]`,`sfx_synth.py --cues` 直接消费 |
| `window.TEXTS(t)` | 当前帧可见文字 `{id,text,x,y,w,h}`;缺省由 clock 内置采集器提供 |

> 与 Kiln 导出不同:seek 渲染**没有 ~1.0s 起播偏移**,前置静置不再需要。

### 2. 声明式时间轴 DSL

```html
<script src="assets/js/motion_lib.js"></script>      <!-- window.ABMotion -->
<script src="assets/vendor/artboard-clock.js"></script>
<script>
window.DUR = 3;
__ab.timeline({ dur: 3, bpm: 120, items: [
  { sel: '#title', at: 0, dur: .8, ease: 'spring', from: {y: 60, scale: .9}, to: {y: 0, scale: 1}, sfx: 'whoosh', gain: -6 },
  { sel: '.chip',  at: 'after:#title+0.1', dur: .5, stagger: .08, sfx: 'pop' },
  { sel: '#cta',   at: 'beat:4', dur: .6, out: { at: 'end-0.6', dur: .4 } },
]});
</script>
```

`at` 支持:秒数 / `beat:N` / `after:<sel>±s` / `end-s`。同元素多条轨道时,后一条在其起点前不生效。
弹簧缓动勿手搓:`python scripts/design_kit.py ease spring 1 180 18 --format css`。

### 3. 导演铁律(吸收 lemo-opuscar DIRECTOR.md)

- **声音优先**:先定节拍与打点,画面跟声音走;画面/音效/字幕**同一条时间轴**驱动。
- 一支片至少 **4 种镜头语言**(推/拉/摇/切/跟/特写),至少 **2 处真实静默呼吸**(≥0.4s 无新动作)。
- 用 **J-cut / L-cut**(声音先于/晚于画面切换),不要声画同切。
- 中文动态字体预设:`douyin-sans`(冲击标题)、`alimama-shuheiti`(信息标题)。
- 【硬】严禁带配音的「PPT 整页淡入淡出」——每屏必须有主次动作与节奏层次。

### 4. 绿幕分件 → Canvas 2D 骨骼/剪纸动画

`extract_parts.py` 把 AI 生成的绿幕分件表切成透明部件 → 在 `render(t)` 里按关节层级
(`ctx.translate/rotate`)用 `ABMotion.track` 关键帧驱动 → 走同一条 seek 流水线出片。

### 5. 完整流水线

```bash
python scripts/check_motion.py  src/index.html --step 0.2
python scripts/contact_sheet.py src/index.html --out sheet.png --strip-start 0 --strip-end 1.2
python scripts/sfx_synth.py     --cues ev.json --dur 3 --out mix.wav
python scripts/render_video_seek.py src/index.html --format mp4 --fps 30 --out v.mp4
python scripts/mux_video.py     --video v.mp4 --audio mix.wav --out film.mp4 --grain 2
```

阅读门禁:每条字幕连续清晰停留 `>= max(1.5, 汉字/4.5 + 拉丁字符/15 + 1.2)` 秒。

## 本册用到的脚本

| 脚本 | 何时用 | 一行示例 |
|---|---|---|
| `beat_sheet.py` | BPM→帧 卡点表 | `python scripts/beat_sheet.py --bpm 120 --fps 25` |
| `export.py` | 动效件 MP4 导出 | `python scripts/export.py … --format MP4 --max-wait 6.5` |
| `render_video_seek.py` | 确定性逐帧 seek 出片 | `python scripts/render_video_seek.py page.html --format mp4 --fps 30` |
| `check_motion.py` | 动效质检门禁 | `python scripts/check_motion.py page.html --step 0.2` |
| `contact_sheet.py` | 审片接触表/动作条 | `python scripts/contact_sheet.py page.html --out sheet.png` |
| `sfx_synth.py` | 程序化拟音 | `python scripts/sfx_synth.py --cues ev.json --dur 3` |
| `mux_video.py` | 音画混录 + 响度母带 | `python scripts/mux_video.py --video v.mp4 --audio mix.wav` |
| `design_kit.py` | 弹簧 linear() 缓动 | `python scripts/design_kit.py ease spring 1 180 18` |

> 参数的权威说明在脚本自身 `--help`(不在此复制);全量索引见 `docs/scripts.md`。
