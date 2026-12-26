---
name: artboard
description: Use when the user asks for a finished poster, banner, KV, cover, infographic or motion graphic, or says 做海报、出图、改稿、照图复刻、小红书封面、公众号图文、二次元周边、镭射票、吧唧、饭圈手幅、纯SVG笔触画、3D材质预览、展览、印刷、易拉宝、名片、PPT 页面、矢量工程文件、批量换尺寸、抠图融版、地图、营销 H5、动态海报、口播卡、片头转场、GIF、MP4、审片、逐帧返修。Not for application UI or general video editing.
version: 2.3.2
---

# Artboard 2.3.2 — 艺术总监级视觉创作引擎（统一 Studio 桌面工作台 × 宝石光学与排版工艺 × 双轨精修）

> **核心信条**：你的目标不是交出一张“零报错但平庸像模板”的安全稿，而是用真实文字、本地专业字体与确定性工艺工具，做出**第一眼就能让人停下来多看三秒、兼具惊喜感与商业落地精度的艺术总监级成品**。
>
> **自由与边界**：除了下方 5 条不可妥协的物理/事实底线外，**构图骨架、留白比例、字号反差、色彩张力、破格手法与材质对撞完全向你开放**——不要为了“安全”而自我阉割创意，敢于在红线内做出令人过目不忘的视觉决断。

---

## 一、创作前的「导演创意火花」（Director's Spark · 必做）

在动笔写第一行 HTML 之前，先花 15 秒在内心锁定以下三件事（不要跳过，这是超越“平庸模板感”的分水岭）：

1. **视觉装置与画面奇观（Visual Device）**：把抽象卖点翻译成一个**看得见的画面动作**——试问自己：“如果把主标题遮住，这张图本身还能让人一眼感受到情绪、气氛或主张吗？”
2. **唯一大胆的主导动作（One Dominant Move）**：整张图必须有**一处让人记住的冒险**（其余元素规整退让，衬托这一处高光）：
   - **超尺度巨字**：主标大到成为建筑级图形本身，与极细小字形成强烈体量戏剧情节；
   - **极端负空间**：大面积有意图的留白成为主角，把视线像聚光灯一样锁死在唯一焦点；
   - **戏剧光影与材质对撞**：用 `scripts/material_assets.py` / `procedural_fx.py` / `gradient_engine.py` 注入真实棉纸、拉丝金属、胶片颗粒、玻璃焦散或 OKLCH 光感，与极简排版形成触觉反差；
   - **破格出血与空间纵深**：主体大胆破框、斜置打破网格或用前景/中景/背景叠压造出电影级纵深。
3. **毙掉第一反应俗套**：如果脑海里浮现的是“居中标题 + 三等分圆角卡片 + 均匀留白 + 通用紫蓝渐变”，立刻推翻它，换一个更有个性的构图语言。

---

## 二、仅此 5 条物理与事实底线（其余全部自由发挥）

1. **零外链离线渲染**：字体（`@font-face`）、图片、Three.js 全部走本地路径；顶层容器固定逻辑像素宽高 + `overflow: hidden`（H5 交互页除外）；禁止 `position: fixed` / `100vh` / `100vw`。
2. **真字重零伪粗体**：根容器必写 `font-synthesis: none;`；单字重字体（含 `h1/h2/h3/b/strong`）显式写 `font-weight: 400`，严禁浏览器强行加粗糊笔画；可先用 `scripts/typo_shaper.py` 核验字宽与断行。
3. **忠实用户事实**：完整保留用户给出的标题、时间、地点、阵容、价格、主办方；绝不编造假网址、假参数或乱码英文角落装饰；二维码必须由 `scripts/qr.py` 生成真码。
4. **物理落位可信**：暗底 Logo 直接反白融底（禁白底贴纸框）；实体底座稳落台面不悬空；文字与核心 Logo 留在安全区内且高对比可读；背景/装饰/光效可自由满版出血。
5. **机检硬伤清零**：静态图一律用 `scripts/quick_render.py` 一次完成 2× 高清导出 + 溢出/伪粗体/物理穿帮/孤字机检（严禁手写 Playwright 截图脚本，严禁盲目通读整个 `references/` 或 `fonts/` 目录）。

---

## 三、快慢双轨与标准 4 步工作流

| 轨道 | 触发条件 | 执行方式 |
| :--- | :--- | :--- |
| **快轨（Fast Track，默认）** | 常规海报、公众号长图、小红书、KV 等条件清晰、目标 1–3 轮高水准交付 | `context_engine.py compile --mode fast`，注入「导演创意火花」+ 风格美学基因 + 本地字体，直出惊艳首稿 |
| **慢轨（Deep Track，深度分册）** | 深度定制、极高拟真复刻，或命中下方专项领域（二次元谷子、3D 材质、纯 SVG 笔触、公众号双封面、印刷整包、地图/动效/H5） | `context_engine.py compile --mode deep`（或先 `route`），精准精读命中的 1–3 份 `references/*.md` 完整分册 |

### Step 1 · 提炼 6 要素并定轨
提炼 `--format`（`poster`/`gzh_long`/`xhs`/`kv`/`gzh`/`acg_merch`/`fandom_banner`/`svg_painting`/`banner`/`vertical`）、`--size`、`--style`、`--mood`、`--assets`、`--exclude`（信息齐全直接开工，不反复反问）。不确定轨道时运行 `context_engine.py route --brief "<主题>" --format <载体> --style "<风格>" --json`。

### Step 2 · 动态拼装简报 + 备齐本地字体
```bash
python "<SKILL_DIR>/scripts/context_engine.py" compile --mode fast \
  --brief "<一句话主题>" --format poster --size 1080x1440 \
  --style "<风格>" --assets "photo,logo,qr" --copy-fonts "<proj>/src/fonts" --state "<proj>/artboard_state.json"
```
> 命中慢轨时改 `--mode deep`，仅精读输出的「深度分册路由清单」对应文档。

### Step 3 · 原生 CSS/SVG 一次写透 + 精准工具增效 + 一键 2× 渲染机检
- 先锁定「导演创意火花」，再直接写出完整高审美 `src/index.html`（核心区块标注 `data-ab-id` 语义锚点，方便后续 `patch.py` 与 `Artboard Studio` 无损微调；**严禁画字体样张空转、严禁连续试 5–8 个标题变体或切 4–6 张局部小图刷轮次**）。
- **原生 HTML/CSS/SVG 优先，脚本精准增效（拒绝机械堆外部脚本）**：
  - **优先用纯 CSS/SVG 一次写透**的视觉层次：多径向氛围光场 + 62px 垂直淡出坐标网 + `conic-gradient` 极光束（`mix-blend-mode: screen`）+ 局部渐隐半调微点阵 + 切角八边形棱镜画框（`clip-path: polygon` + 4px 虹彩流光描边 + 对角三角玻璃高光切面）+ 四向 2px 奶油描边模切贴纸（`drop-shadow` ×4）+ 带真实半圆打孔虚线撕口的票根与二维码区。
  - **立体晶莹主标双轨择优**：既可直接用 **CSS 原生两层光学主标**（逐字 `<span class="ch">` 微倾错落 + 顶光径向高光斑叠 6 站晶莹渐变 + 上下双行冷暖互补渐变 + `-webkit-text-stroke` 配合 `paint-order: stroke fill` + 3 阶色相硬偏移 3D 挤出），也可调用 `title_forge.py --engine v9 --layout mini_poster` 生成切割水晶/连笔花体曲线 SVG（按画面最合适者直选其一，勿反复试错）。
  - **高信息密度海报的「明暗极性节奏 × 四声部排版 × 微排版精密细节」**：当画面同时承载强氛围主视觉与高密度信息（会期/场馆/分区/阵容/票档/二维码）时，**严禁把全篇压在低对比暗透明块里**；应用**深色高饱和主视觉场 × 暖奶油/微色相切角信息卡（带 5px 顶部彩条、角部半调淡出与 `-webkit-text-stroke` 巨型空心序号水印）× 深色金属/宝石质感 VIP 焦点卡 × 纯白打孔虚线票根二维码区（大号斜向指向箭头 + 醒目扫码文案 + 等宽小字 URL）**制造强烈明暗呼吸；全幅以 **5px 虹彩顶条、顶部坐标刊头、竖排侧边微字、分节细线眉标与电光黄/鎏金切角胶囊标** 注入精密编辑部细节；字体坚持**四重声部**（雕塑展示主标 + 凝练粗黑/几何数字 + 衬线突出人名/专有名词 + 等宽字体承接编号/坐标/网址）。
  - **重型脚本精准调用**：真二维码必用 `scripts/qr.py`；按需选用 `acg_color.py --derive-system`、`gradient_engine.py --shader gem_*`、`title_forge.py --engine v9`、`character_stage.py`、`poster_craft.py`（注意 `ornament`/`card` 输出 SVG，请用 `.svg` 后缀）、`material_assets.py`、`procedural_fx.py`、`typo_shaper.py`。
- 静态 PNG/JPG 统一使用 **`quick_render.py`** 导出并机检：
```bash
python "<SKILL_DIR>/scripts/quick_render.py" --source "<proj>/src/index.html" --output "<最终.png>" --width 1080 --height 1440 --scale 2
```

### Step 4 · 双维审片（硬伤清零 + 惊艳度追问）与交付
1. **硬伤清零**：检查 `overflow_count`、`faux_bold_alerts`、`physics_alerts`、`orphan_risks`，非空必修。
2. **整图目检 + 惊艳度追问（Wow-Factor Gate）**：Read 成品整图（严禁切 4–6 张局部小图空转），问自己：**“如果把它放进 Behance / 站酷首页，它有没有让人停下来多看 3 秒的视觉记忆点？”**
   - 若只是“干净规整但平庸像模板”，主动做一轮**审美跃升**（拉大主副字号与体量对比、注入真实物理材质/光影景深、强化一处主导动作），再重跑 `quick_render.py` 交付。
3. **交付与轻编辑闭环**：PDF/AI/SVG/CMYK/MP4/GIF 走 `scripts/export.py`（印刷件可用 `scripts/check_gamut.py --soft-proof` 核验色域）；需要人工直观浏览成品对比、拖移元素微调或 3D 材质打光时，启动统一前端 **`tools/studio/studio_server.py`**。

---

## 四、中途热切换、原位修订与统一前端

- **中途改风格/载体/尺寸或升慢轨**：`context_engine.py patch --state "<proj>/artboard_state.json" --style "…" --format … --copy-fonts "<proj>/src/fonts"`。
- **锚点级原位修订与确定性回滚**：`scripts/patch.py`（`status`/`apply --if-revision N`/`undo`，`project.json` 乐观锁冲突退出码 4，支持 `data-ab-id` 精准替换与 `--notify-review` 实时推送）。
- **统一收口前端 `Artboard Studio V2.3.0` + Go 原生托盘**：推荐直接启动原生桌面托盘 `tools/studio-tray/artboard-studio-tray.exe`（或 `python "<SKILL_DIR>/tools/studio/studio_server.py" --root "<proj>" --open`），一站式集成六大工作区：**项目制 Miora 成品画廊（外层仅显成品、一键复制文件流直拖微信/企微/QQ）**、**轻编辑与图层树（挪位置/改文案/调图层顺序 + 点/框/位移目标视觉批注直写 `review/annotations.json`）**、**3D 材质台（支持谷子与商业海报/包装盒/礼盒/自立袋/瓶贴）**、**动画审片台**、**微信公众号一键复制（直贴 mp.weixin.qq.com）**、**Artboard 全局设置与 Hub 连通状态**。
- **首次安装 / 环境缺失时必须一次配齐**：若检测缺失依赖、Kiln 引擎或开源字体，依次执行 `python -m pip install -r requirements.txt`、`python "<SKILL_DIR>/scripts/setup_kiln.py"`（部署 Kiln v0.17.0）、`python "<SKILL_DIR>/scripts/fetch_font.py" --all`（下齐全部 47 款开源字体）、`python "<SKILL_DIR>/scripts/configure.py" detect` 与 `python "<SKILL_DIR>/scripts/preflight.py"`（预检并自动在桌面创建 **Artboard Studio** 快捷方式）。
- **通用商业视觉与特效工具组（海报 / KV / 封面 / 电商 / 社媒 / 二次元通用）**：`scripts/acg_color.py`（`--derive-system` OKLCH 12 槽色相墨和谐配色推导）、`scripts/gradient_engine.py`（`--shader gem_*` 欧泊极光晶/切割蓝宝石/熔融红宝石等零白雾宝石渐变）、`scripts/title_forge.py`（`--engine v9 --layout mini_poster` 10 大异质小海报花体与切割水晶标题）、`scripts/character_stage.py`（人物/主体大胆破框截断 `popout --crop-mode thigh|waist`、定向逆光 `rim_light`、多画风辅图 `variants`、45° 宝石画框 `gem_frame`）、`scripts/poster_craft.py`（光斑焦散底图 `--bokeh` + 渐隐半调/外框刊头/曲字印章 `stamp_seal`/色盘条码带 `rich_ribbon_bar`/四层花框 `ornate_frame`/物理周边与卡片）、`scripts/material_assets.py`（纸纹/亚麻/拉丝金属/焦散）、`scripts/typo_shaper.py`（fontTools 精准字宽）、`scripts/board_splitter.py`（拼板拆图与主色提取）、`scripts/vector_ornaments.py`（丝带/极光/HUD/票券/棋盘格）、`scripts/annotations.py`（读取/核销 Studio 视觉批注）。
- **3D 视觉双轨路由铁律（Three.js 默认优先，特殊需求升级 Arachne 3D CLI）**：
  - **默认首选内置离线 Three.js**：常规 3D 挤出字、玻璃/铬/黏土/水晶/展台主视觉、简单 `.glb/.gltf` 模型出图、与版式同轨的确定性视频（`window.__seek`）、谷子/包装材质预览，一律默认用 `scripts/three_studio.py`（零安装、秒出透明 PNG）与 `tools/material-viewer`。
  - **特殊任务升级 Arachne 3D CLI**：仅当任务超出 Three.js 实时光栅能力——如**原生路径追踪写实渲染 + OIDN 降噪、从零网格建模与 UV 展开打包、多材质槽 / UDIM 分层 PBR 表面涂装与贴花、需与人工在 3D 工作台反复交接的 `.arcd` 可编辑工程、或 STEP/IGES 导出**——时，优先调用 `scripts/arachne_bridge.py`（先 `route` / `probe --brief`，再按 `inspect` → `material --if-revision` → `preview` / `run` 推进）。未安装时可引导用户在 Artboard Studio「设置 → 环境与路径」一键下载部署，或自动降级回 `three_studio.py` 不阻断交付。
- **可选高配 AI 矢量引擎 OmniSVG（默认关闭）**：用户在 Artboard Studio「设置 → AI 矢量引擎」开启且探测就绪后，矢量图形 / 插画 / 图标**先走 `scripts/omnisvg_bridge.py route/generate`**（`route --task icon|ornament|illustration|text_to_svg|image_to_svg` 返回 `engine: "omnisvg"` 时调用 `generate --task text-to-svg --prompt "…" --out <svg_path>` 或 `image-to-svg --image <path>`）；未开启、未安装、未就绪或失败 / 超时自动无缝回退至 Artboard 原生 Agent + 知识库 + `scripts/vector_ornaments.py` 确定性 SVG 工具（`generate` 返回 `used_engine: "fallback_required"`，退出码 0）。详见 `references/vector-drawing.md` 与 `docs/setup.md`。
- **核心 CLI 自解释契约**：`compose.py`、`pixel.py`、`shader_fx.py`、`procedural_svg.py`、`check_design.py`、`check_overflow.py`、`check_slop.py`、`design_ledger.py`、`arachne_bridge.py`、`omnisvg_bridge.py`、`patch.py`、`check_gamut.py`、`typo_shaper.py`、`material_assets.py` 均支持 `--schema` / `--example` / `--brief`。

---

## 五、深度分册路由表（慢轨精准按需查阅）

| 高阶专项场景 | 按需精读完整分册 | 配套核心工具 |
| :--- | :--- | :--- |
| **缺乏灵感 / 想要更强设计感与记忆点** | `references/design-thinking.md`、`references/design-review-rubric.md` | `scripts/material_assets.py`、`scripts/typo_shaper.py` |
| **二次元海报 / 吧唧 / 镭射票 / 色纸 / 风格化标题** | `references/acg-decorative-design-system.md`、`references/styles/acg-doujin.md`、`references/formats/acg-merch.md` | `scripts/board_splitter.py`、`scripts/title_forge.py`、`scripts/vector_ornaments.py`、`scripts/acg_craft.py` |
| **饭圈应援手幅 / 偶像物料** | `references/acg-decorative-design-system.md`、`references/formats/fandom-support.md` | `scripts/title_forge.py`、`scripts/acg_craft.py` |
| **3D 分层材质与包装预览（谷子/海报/彩盒/礼盒/袋/瓶贴）** | `references/depth-3d.md`、`references/formats/acg-merch.md` | `tools/studio/studio_server.py`（统一从 Studio 启动） |
| **Arachne 原生 3D 材质精修（进程外 CLI）** | `references/3d-arachne-bridge.md`、`references/depth-3d.md` | `scripts/arachne_bridge.py`（缺失降级 `three_studio.py`） |
| **纯 SVG 笔触绘图 / 油画罩染矢量** | `references/svg-brushstroke-painting.md`、`references/vector-drawing.md` | `scripts/svg_painter.py` |
| **公众号双封面深度精修** | `references/formats/gzh-cover.md`、`references/gzh-cover-layouts.md` | `scripts/gzh_cover.py` |
| **高拟真照图复刻 / 复杂工艺精修** | `references/replicate.md`、`references/compositing-and-tactile-craft.md` | `scripts/compare.py` |
| **地图、区位、城市三维** | `references/map-studio.md` | `scripts/map_tiles.py`、`scripts/svg_map.py` |
| **公众号正文富文本排版** | `references/wechat-article.md`、`references/gzh-typography.md` | `scripts/gzh_article.py` |
| **交互式营销 H5 / 落地页** | `references/h5-interactive.md` | `scripts/check_h5.py` |
| **动效视频 MP4 / GIF / 审片返修** | `references/animation.md`、`references/review-loop.md` | `scripts/export.py`、`tools/studio/` / `tools/review-station/` |
| **印刷 CMYK / 刀模 / 展览整包** | `references/print-production.md`、`references/platform-print-specs.md` | `scripts/export.py`、`scripts/check_gamut.py` |
| **纯工具零方法论模式** | `skills/artboard-ot/SKILL.md`（`/artboard-ot`） | 仅调确定性 CLI 脚本 |
