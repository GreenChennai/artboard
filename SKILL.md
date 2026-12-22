---
name: artboard
description: Use when the user asks for a finished poster, banner, KV, cover, infographic or motion graphic, or says 做海报、出图、改稿、照图复刻、小红书封面、公众号图文、二次元周边、镭射票、吧唧、饭圈手幅、纯SVG笔触画、3D材质预览、展览、印刷、易拉宝、名片、PPT 页面、矢量工程文件、批量换尺寸、抠图融版、地图、营销 H5、动态海报、口播卡、片头转场、GIF、MP4、审片、逐帧返修。Not for application UI or general video editing.
version: 2.3.0
---

# Artboard 2.3.0 — 艺术总监级视觉创作引擎（统一 Studio 桌面工作台 × 二次元装饰体系 × 双轨精修）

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

### Step 3 · 一次写精成品（带 `data-ab-id` 锚点）+ 一键 2× 渲染机检
- 先锁定「导演创意火花」，再直接写出完整高审美 `src/index.html`（核心区块建议标注 `data-ab-id="hero-title"` 等语义锚点，方便后续 `patch.py` 与 `Artboard Studio` 无损微调；严禁画字体样张空转）。
- 按需调用重型质感工具（`acg_color.py --derive-system` 自动推导 OKLCH 色相墨/10% 冷暖反差色盘、`gradient_engine.py --shader` 真地平线镀铬/全息虹彩箔/五层宝石级晶莹渐变 `gem_*`、`title_forge.py --engine v9 --layout mini_poster` 10 大异质小海报花体标题、`character_stage.py` 主立绘破框截断/边缘逆光/漫格特写变体/宝石画框、`poster_craft.py` 含光斑焦散底图/对角半调/亚克力立牌/星形吧唧/社交卡/印章纹章/信息丝带条/华丽四层花框、`material_assets.py` 纸纹金属焦散、`procedural_fx.py` 撕纸颗粒、`typo_shaper.py` 精准字宽）拉高商业级完成度。
- **二次元 / 潮流陈列海报必守『5 层 Z 轴纵深三明治 + 四维 90+ 商业铁律』**：
  - **层次骨架**：`Z0` 低饱和暗场或奶油柔雾 + 12–22% 淡化主图底纹 + 光斑棱镜光束 (`poster_craft.py backdrop --bokeh`) + 对角渐隐半调网点 → `Z1` 实色/全息/四层花丝外框 (`ornate_frame`)、刊头页脚与垫后巨型衬线背景字 → `Z2` 物理周边载体/收藏卡/信息丝带条 (`rich_ribbon_bar` + `stamp_seal`) → `Z3` 破框截断角色 + V10 小海报花体主标 + Q版小人/道具多画风联动 → `Z4` 三阶四角凹星芒与前后穿插轨道流光。全程以色相深墨（暖可可棕/暖炭/深靛紫）取代纯黑 `#000000`。
  - **四维 90+ 商业铁律**：① **高密华丽拒留白**：借鉴参考图仅取大方位宏观落位，其余各区以编辑部排印、丝带条码、印章纹章、叠印字与折射光斑填实层次，绝不空洞寡淡；② **标题即独立小海报**：多词/长主标必启 `--engine v9 --layout mini_poster`，首字 1.5× 放大、虚词 0.6× 嵌套、双行咬合、单条纤细锥形花体尾迹贯通整组并自带星点替换；③ **角色截断破框 + 多画风生态**：禁止把单一立绘平贴当占位符，须用 `character_stage.py` 做局部截断破框 + 同色相逆光轮廓（Rim Light）+ 漫格眼部/剪影/双色小图变体，并与同世界观 Q 版小人/表情贴纸/随身道具穿插联动；④ **宝石级晶莹光学渐变**：主标、卡片与光效底图优先选用 `gem_*` 5 层宝石光学着色（双轴棱镜色散 + 菲涅尔深色吸收边 + 底部焦散反光 + 新月/露珠高光 + 内部棱面星芒）。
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
- **二次元装饰与风格化标题工具组**：`scripts/acg_color.py`（`--derive-system` OKLCH 12 槽和谐配色推导）、`scripts/title_forge.py`（`--engine v9 --layout mini_poster` 10 大异质小海报花体与宝石光学标题：全息果冻/真地平线镀铬/糖果泡泡/波普切纸/斜纹3D复古/网格半调块/霓虹花体/真像素/十字绣）、`scripts/character_stage.py`（主立绘破框截断 `popout`、边缘逆光 `rim_light`、多画风变体提取 `variants`、宝石折射画框 `gem_frame`）、`scripts/poster_craft.py`（含光斑焦散底图 `--bokeh` + 渐隐半调/外框刊头/亚克力立牌/星形吧唧/扇贝贴纸/社交卡/镭射票/CD盒/十字绣/曲字印章 `stamp_seal`/丝带条码 `rich_ribbon_bar`/四层花框 `ornate_frame`）、`scripts/board_splitter.py`（拼板拆图与主色提取）、`scripts/vector_ornaments.py`（丝带/极光/HUD/票券/棋盘格）、`scripts/annotations.py`（读取/核销 Studio 视觉批注）。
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
