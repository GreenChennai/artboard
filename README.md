<p align="center">
  <img src="assets/readme/hero-banner.png" alt="artboard v2.3.0 · 平面视觉与动态排版工作室" width="100%">
</p>

<p align="center">
  <a href="LICENSE"><img src="https://img.shields.io/badge/License-ACL--1.0-1f2328" alt="License: ACL-1.0"></a>
  <img src="https://img.shields.io/badge/version-2.3.0-d6402c" alt="version 2.3.0">
  <a href="https://github.com/GreenChennai/Kiln/releases"><img src="https://img.shields.io/badge/Kiln-v0.17.0-0088cc" alt="Kiln v0.17.0"></a>
  <img src="https://img.shields.io/badge/python-3.10%2B-1f2328" alt="python 3.10+">
</p>

<p align="center"><b>简体中文</b> · <a href="README.en.md">English</a></p>

# artboard

面向 AI Agent 的平面设计与代码动态视频/动态图制作技能。用标准 **HTML/CSS** 编写版骨与动效，由独立渲染引擎 **[Kiln](https://github.com/GreenChennai/Kiln) v0.17** 确定性直出 **PNG / JPG / GIF / MP4 / SVG / PDF / EPS / AI / PPTX** 九种格式。

它把一张商业成品拆为两条解耦轨道：

- **代码版骨与动效**：文字、网格、设计令牌、矢量图形与时间轴动画全部代码化；同一源文件每次导出结果一致，可机检、可 diff、可定点秒级改稿。
- **视觉素材协同**：角色插画、主视觉与摄影底图由 AI 生图或授权图库提供；环境具备生图能力时自动调用，不具备时输出中英双语提示词卡，回传后无缝合成。

入口路由与五条极简物理/事实底线见 [SKILL.md](SKILL.md)。

> **v2.3.0 重磅升级（商业海报 & 切割水晶宝石光学 & 统一工作台）**：
> - **切割水晶与液态宝石光学着色引擎**（`scripts/_gem_shader.py` + `scripts/gradient_engine.py` 6 款零白雾高彩度宝石着色器 + `scripts/acg_color.py` OKLCH 12 槽色相墨和谐推导）：彻底清除 `screen` 发雾发灰，落地 5 大物理宝石光学模式（`opal_aurora` 欧泊极光晶、`prism_facet` 硬地平线切割蓝宝石、`liquid_ruby` 比尔-朗伯熔融红宝石、`crystal_candy` 高彩糖果棱晶、`cloisonne` 松烟墨蓝翡翠珐琅）。
> - **V10.1 小海报花体与风格化标题引擎**（`scripts/_title_v9.py` + `scripts/title_forge.py --engine v9 --layout mini_poster`）：10 大异质商业原型，支持首字 1.5× 放大、虚词 0.6× 嵌套、双行咬合、单条纤细锥形花体连笔、`i/j` 星芒替换、繁字描边自适应防糊腔与逐字独立宝石光学渲染。
> - **角色破框截断与多画风生态舞台**（`scripts/character_stage.py` + `scripts/poster_craft.py`）：`popout --crop-mode thigh|waist` 杂志封面级大胆截断破框 + 定向菲涅尔逆光 `rim_light` + 零 AI 衍生 4 种异质辅图 `variants` + 45° 多棱面宝石画框 `gem_frame`，配合光斑底图 `--bokeh`、曲字印章 `stamp_seal`、色盘条码带 `rich_ribbon_bar` 与四层花丝框 `ornate_frame`，实现高密度商业排版与多画风联动（独立盲审 **92.4%**，零记忆新会话未见主题测试 **94.0%**）。
> - **统一桌面托盘 & `Artboard Studio` & Kiln v0.17.0**：Go 原生托盘（OLE 文件流直拖微信/企微/QQ）、3D 材质台新增流麻砖与 3D 视差闪卡、字体库扩充至 **49 款**开源中英文字体族、全仓升级 **140 个**脚本，对接 **[Kiln v0.17.0](https://github.com/GreenChennai/Kiln/releases/tag/v0.17.0)** 原子可取消写盘与 `--vector strict` 严格 PDF/AI 导出。

> **v2.2.9 新增**：**审美灵感激发体系**（解除 `SKILL.md` 65 行人为压缩限制，`SKILL.md` 与 `context_engine.py` 注入「导演创意火花」+ 5 条极简物理/事实底线 +「惊艳度追问」门禁，去模板化风格 DNA，兼顾商稿规范与惊艳创意）；**统一独立网页前端 `Artboard Studio`**（`tools/studio/`，Vite + React + TS + `moveable` 预编译静态托管，纯 Python 零 Node 依赖运行；简约高雅黑白亮暗双主题 + Gemini 渐变点缀，集成 **Miora 风格成品画廊/AB对比/框选批注**、**微调轻编辑台/写回/Undo/SSE跟随** 与 **3D 材质台**）；**该重则重专业引擎**（`check_gamut.py` 升级 LittleCMS 真实 ICC/CMYK 软打样与色域遮罩、新增 `typo_shaper.py` fontTools 排版测宽与 OpenType 分析、新增 `material_assets.py` 六大物理材质资产生成器及 `requirements-heavy.txt`）。

> **v2.2.8 新增**：任务 0 基线修复（清理残留日志、`SKILL.md` 精简至 65 行、版本 2.2.8、测试版本断言正则化）；**路径 A 接入 Arachne**（`scripts/arachne_bridge.py` 纯 Python 进程外调用原生 3D CLI，Artboard ACL-1.0 / Arachne GPL-3.0-only 零源码拷贝边界，缺失时降级 `three_studio.py` / `material-viewer` / `depth-3d.md`；**显式暂不接入 VellumBench**）；**五大工具链精华**——统一 CLI `--schema/--example/--brief` 契约 + MCP compact 4 聚合工具、`scripts/patch.py` 修订乐观锁/`data-ab-id` 嵌套安全锚点替换/检查点回滚、`procedural_svg.py` `ticks/grid/array/waveform` 声明式精密装饰 + `--spec`、审阅台 SSE 实时跟随/高亮/Keep-Undo、`design_ledger.py` SET 轨迹 + `scripts/check_gamut.py` 色域通道诊断；`tests/test_v223_craft_tools.py` 外部素材依赖改为 Pillow 确定性合成，全量测试独立通过。

> **v2.2.7 新增**：`--mode fast|deep` 快慢双轨路由（轻量任务秒级拼装，专项任务按需深读 12 册分册）；`tools/material-viewer/` 离线 Three.js 3D 分层材质浏览器（闪卡/镭射/炫彩/星点/闪光/烫金 6 大工艺 + 多光照预演）；`scripts/svg_painter.py` 纯 SVG 笔触引擎（Sfumato V2 残差罩染，零位图）；公众号 `1600×478` 手机端零缝隙一体双封面标准与 `seamless-proof` 真机缩略图实测；二次元/饭圈 9 项特种印刷工艺与三本权威手册。

---

## 成品展示

### v2.3.0 商业级二次元周边海报 · 切割水晶渐变 × 小海报花体 × 角色破框多画风生态

全程由泛化确定性引擎（`acg_color.py`、`character_stage.py`、`poster_craft.py`、`_gem_shader.py`、`title_forge.py --engine v9 --layout mini_poster`）生成：

<p align="center">
  <img src="assets/readme/v25-acg-showcase.jpg" alt="artboard v2.3.0 商业级二次元海报四风格陈列" width="100%"><br>
  <sub><b>四套异质商业美学实测</b>：暗可可红宝石茶会 · 电光波普破框票券 · 暗夜欧泊极光晶 · 晴空海蓝十字绣（2160×2880）</sub>
</p>

<table>
  <tr>
    <td width="54%" align="center"><img src="assets/readme/v25-titles-specimen.jpg" alt="V10.1 切割水晶与液态宝石风格化标题 14 样张" width="100%"></td>
    <td width="46%" align="center"><img src="assets/readme/v25-unseen-bakery.jpg" alt="零记忆新会话未见主题泛化实测：蜜糖可颂猫烘焙屋" width="100%"></td>
  </tr>
  <tr>
    <td align="center"><sub><b>V10.1 切割水晶 / 液态宝石标题引擎</b> · 10 大异质原型 14 样张（含欧泊极光晶、切割蓝宝石、液态红宝石、松烟墨蓝珐琅）</sub></td>
    <td align="center"><sub><b>零记忆新会话泛化实测（94.0 分）</b> · 《蜜糖可颂猫烘焙屋》未见主题原创主视觉（0 溢出 / 0 伪粗体 / 0 物理穿帮）</sub></td>
  </tr>
</table>

### v2.2.1 图生图协同 · 原创二次元主视觉与实体周边（Gemini 角色企划）

基于角色设定图做 AI 图生图创作专属姿态与插画，结合 `references/styles/acg-doujin.md` IP 原生母题推导与无黑框触感排版、`references/formats/acg-merch.md` 与 `scripts/acg_craft.py` × [Kiln v0.16.0](https://github.com/GreenChennai/Kiln/releases) 渲染：

<table>
  <tr>
    <td width="50%" align="center"><img src="assets/readme/v22-acg-kv.png" alt="双子星象馆特展 · 原创建筑展陈主视觉海报" width="100%"></td>
    <td width="50%" align="center"><img src="assets/readme/v22-acg-doujin.png" alt="星辉亚克力砖 · 光学透卡与磨砂磁带主视觉" width="100%"></td>
  </tr>
  <tr>
    <td align="center"><sub><b>《双子星象馆特展》</b> · 天文台拱窗 + 星盘轨道 + 双瞳光谱主视觉（1080×1440）</sub></td>
    <td align="center"><sub><b>《星辉亚克力砖》</b> · 12mm 光学折光亚克力砖 + 磨砂迷你磁带（1080×1440）</sub></td>
  </tr>
</table>

<p align="center">
  <img src="assets/readme/v22-acg-laser-ticket.png" alt="星轨登车票 1:3 双面流光镭射票与真实专色分版" width="100%"><br>
  <sub><b>《星轨登车票》</b> · 70×210mm 1:3 双面流光镭射票（半圆模切撕裂口 · 1:1 真实像素级红/黑专色分版）</sub>
</p>

<p align="center">
  <img src="assets/readme/v22-acg-badges.png" alt="星象收藏背卡 58mm 双闪马口铁吧唧三联套组" width="100%"><br>
  <sub><b>《星象背卡吧唧套组》</b> · 58mm 双闪银葱马口铁三联陈列（带飞机孔实体收藏背卡 · 单色柔线星象纹饰）</sub>
</p>

### 经典精选 · 电影、印刷、商业广告与社媒信息图

保留自 v2.0.0 精选样张，涵盖剧集/电影海报、A4 双面印刷、品牌 KV、PPT 封面与小红书图文：

<table>
  <tr>
    <td width="33%" align="center"><img src="docs/samples/film-longnight.jpg" alt="长夜将至 · 悬疑电影海报" width="100%"></td>
    <td width="33%" align="center"><img src="docs/samples/movie-poster.png" alt="开票的人 · 剧集主视觉" width="100%"></td>
    <td width="33%" align="center"><img src="docs/samples/ad-icedcoffee.jpg" alt="冰博客拿铁 · 品牌饮品广告" width="100%"></td>
  </tr>
  <tr>
    <td align="center"><sub><b>《长夜将至》</b> · 电影海报（9:16）</sub></td>
    <td align="center"><sub><b>《开票的人》</b> · 剧集主视觉（9:16）</sub></td>
    <td align="center"><sub><b>《冰博客拿铁》</b> · 商业饮品广告（9:16）</sub></td>
  </tr>
</table>

<table>
  <tr>
    <td width="25%" align="center"><img src="docs/samples/a4-concert-front.jpg" alt="城市之声室内乐 · A4 正面" width="100%"></td>
    <td width="25%" align="center"><img src="docs/samples/a4-concert-back.jpg" alt="城市之声室内乐 · A4 反面" width="100%"></td>
    <td width="25%" align="center"><img src="docs/samples/xhs-coffee.jpg" alt="月薪 6000 · 小红书数据卡" width="100%"></td>
    <td width="25%" align="center"><img src="docs/samples/xhs-morning.jpg" alt="秋日野餐 · 小红书清单攻略" width="100%"></td>
  </tr>
  <tr>
    <td align="center"><sub><b>城市之声</b> · A4 印刷正面</sub></td>
    <td align="center"><sub><b>曲目与导赏</b> · A4 印刷反面</sub></td>
    <td align="center"><sub><b>月薪 6000</b> · 小红书数据卡</sub></td>
    <td align="center"><sub><b>秋日野餐</b> · 图文攻略</sub></td>
  </tr>
</table>

<table>
  <tr>
    <td width="50%" align="center"><img src="docs/samples/kv-memberday.jpg" alt="88 会员日 · 品牌主视觉 KV" width="100%"></td>
    <td width="50%" align="center"><img src="docs/samples/slide-cover.jpg" alt="城市通勤图鉴 · 汇报封面" width="100%"></td>
  </tr>
  <tr>
    <td align="center"><sub><b>《88 会员日》</b> · 活动主视觉 KV（16:9）</sub></td>
    <td align="center"><sub><b>《城市通勤图鉴》</b> · 汇报 PPT 封面（16:9）</sub></td>
  </tr>
</table>

---

## v2.2.3 核心特性

- **感知渐变引擎（`scripts/gradient_engine.py`）**：8 种色彩空间（OKLCH / LCH / LChuv / OKHSL / OKHSV / HSL / HSV / sRGB）× 4 种色相路线，18+14 步二分均匀明度求解、OKLCH 色域映射与 257 点跨引擎烘焙；`generate` / `sample` / `extract` / `recolor` / `presets` 统一单行 JSON 契约，支持 `--fade-edge`、Alpha 透明色标与自动 WCAG 令牌；`scripts/design_kit.py gradient` 已集成 `--bake` / `--stops` 直通与 M01–M04 预设。

  ```bash
  python scripts/gradient_engine.py generate --stops "#9383CA,#F6E9BF" --space oklch --format css
  python scripts/design_kit.py gradient --bake --stops "#9383CA,#F6E9BF" --space lch --css
  ```

- **`/artboard-ot` 纯净工具模式**：`skills/artboard-ot/SKILL.md` 只暴露确定性 CLI、离线库与输入输出契约，零设计方法论/审美规则注入，由 `tests/test_artboard_ot_purity.py` 自动化纯度门禁守护。需要完整设计方法论时走主 `SKILL.md`；只要工具调用时用 `/artboard-ot`，不要混入分册规则。
- **Three.js 3D 工作室（`scripts/three_studio.py`）**：随仓离线 `vendor/three/`（Three.js 0.187.0，MIT，零 CDN）；8 类开箱预设（含中英文 `text-3d` 挤出字）、6 套棚拍布光、8 种 PBR 材质、5 组机位，支持 `--model` / `--script`、`--trim` 透明裁边与 `embed` 离线 HTML / `window.__seek(t)` 时间轴同步。

  ```bash
  python scripts/three_studio.py list
  python scripts/three_studio.py render --preset text-3d --text "声波" --material gold --trim --out text3d.png
  python scripts/three_studio.py embed --preset podium-stage --project ./my_project --dur 4
  ```

- **高审美工艺工具链**：新增 `scripts/glyph_art.py`（非规整艺术字）、`scripts/procedural_fx.py`（撕纸/揉皱/孔版颗粒/干刷/胶带/手绘框）、`scripts/roi_shader.py`（8 种多 ROI 像素着色）、`scripts/popout_compose.py`（模切贴纸/破框人像），`scripts/export_fallback.py` 补强 `--slice-vertical N` 无接缝长图切屏。方法论见 [`references/compositing-and-tactile-craft.md`](references/compositing-and-tactile-craft.md)：真实素材 + 后期合成铁律、4 套实测分层配方、无接缝多屏长图与底纹对比度上限。

---

## v2.2 核心特性

- **[独立引擎 Kiln v0.17](https://github.com/GreenChennai/Kiln)**：双车道全面补齐——浏览器高保真道与纯 Rust 自研光栅道均原生支持 `oklch`/`color-mix`、`backdrop-filter`、`clip-path`（含 `path()`/`shape()`）、渐变 `mask`、`box-shadow`、`conic-gradient`、`mix-blend-mode`、`squircle` 与 3D 透视；v0.17 新增全链路可取消原子写盘、结构化 JSON 参数报错与 `--vector strict` 严格矢量模式（PDF/AI 默认 `dom-v2` 11 页对拍 min SSIM `0.978`）。
- **[设置、环境重定向与字体管理](docs/setup.md)**：统一在 Artboard Studio「设置」页管理全部环境路径、Kiln/FFmpeg/浏览器/Arachne 工具重定向、密钥与自定义字体；支持实时版本校验、批量粘贴、自购/付费字体导入试字与开放许可字体库。
- **[简报跨比例构图](docs/samples/v22/print/overview.png)**：`scripts/compose.py` 从结构化简报一键生成纯字、分栏、满版跨比例可编辑工程。
- **[确定性动效与审片闭环](references/video-motion.md)**：`--duration` + `--sampling loop|hold` 确定性逐帧出片，支持镜头缓存、`draft/final` 档位与 `tools/review-station` 逐帧审片台。
- **[自动交付核验与本地 MCP](references/export.md)**：导出先暂存并核验编码、尺寸与文字完整度再原子替换；可选[本地 MCP](references/mcp-assets.md)接入工作区。

---

## 架构与目录结构

<p align="center">
  <img src="assets/readme/architecture-overview.png" alt="artboard v2.2 架构与目录全景" width="100%">
</p>

```text
artboard/
├── SKILL.md                     # Agent 唯一入口：流水线、路由表与十条硬铁律
├── config.example.json          # 本地工具路径 / API Key / 代理配置模板
├── requirements.txt             # Python 依赖（Playwright / Pillow / NumPy / pypdfium2 等）
├── references/                  # 88 份设计知识分册（按需加载）
│   ├── design-core.md           #   统一审美内核与全仓口径裁决表
│   ├── modern-css-craft.md      #   浏览器道 + Kiln v0.16 自研道双车道能力矩阵
│   ├── depth-3d.md              #   伪 3D / 透视 / 蒙版与导出安全矩阵
│   ├── vector-export.md         #   SVG / PDF / EPS / AI（dom-v2）/ PPTX 交付规范
│   ├── video-motion.md          #   确定性代码成片、程序化拟音与响度母带
│   ├── map-studio.md            #   城市地图、路网、区位图与 2.5D/3D 地图动画
│   ├── wechat-article.md        #   公众号双封面、正文排版与 320px 窄屏机检
│   ├── styles/ · formats/       #   9 套主力风格（含二次元二创/谷子）、52 风格方向速查与 40+ 规格
│   └── ...                      #   排版、配色、特效 43 式、审片、改稿协议、图片反推等
├── components/                  # 组件注册体系（TOKENS.md + 三层渐进披露 INDEX）
├── scripts/                     # 140 个 Python 脚本（含内部模块；全量索引见 docs/scripts.md）
│   ├── configure.py · preflight.py · setup_kiln.py
│   ├── scaffold.py · compose.py · export.py · ai_export.py · quick_render.py
│   ├── acg_color.py · character_stage.py · poster_craft.py · title_forge.py · gradient_engine.py
│   ├── check_slop.py · check_overflow.py · check_design.py · check_motion.py
│   ├── acg_craft.py · imageops.py · gzh_cover.py · gzh_article.py · shader_fx.py
│   └── map_tiles.py · svg_map.py · render_3d_vec.py · sfx_synth.py · contact_sheet.py
├── fonts/                       # 49 款开源/免费商用中英文字体族清单与按需下载
├── assets/                      # 离线本地资产（vendor / icons / illustrations / cases / map / readme）
├── vendor/shaders/              # WebGPU 11 效果本地运行时（MIT，SHA256 锁定）
├── tools/                       # review-station（审片台）· material-viewer（3D 材质台）· studio（工作台）· asset-bridge（MV3）
├── mcp/artboard-mcp/            # 可选本地工作区 MCP Server
├── docs/                        # setup / glossary / upstream-issues / scripts / samples
└── tests/                       # 51 项端到端交付、动效、配置与 MCP 自动化测试
```

---

## 快速开始

```bash
pip install -r requirements.txt
python scripts/setup_kiln.py              # 自动从 GreenChennai/Kiln 发行页部署 Kiln v0.17.0
python scripts/configure.py detect
python scripts/preflight.py
python scripts/export.py --source docs/samples/slop-good/clean-poster.html --output out.jpg --width 1080 --height 1440 --scale 1
```

将 `artboard/` 放入 Agent 技能目录后直接用自然语言描述需求即可（如「做一张二次元角色纪念镭射票」或「做一张 A4 双面音乐会海报，另出可编辑 AI 文件」）。

## 能力一览

| 方向 | 覆盖范围 |
|---|---|
| 风格与设计体系 | 9 套主力风格分册（含二次元二创/谷子）+ 52 风格方向速查（[styles-catalog.md](references/styles-catalog.md)）、52 套全谱系风格 × 12 氛围动态路由、DESIGN.md 规范与图片反推 |
| 视觉特效与工艺 | 视觉特效 43 式（[effects.md](references/effects.md)）、现代 CSS 双车道工艺（[modern-css-craft.md](references/modern-css-craft.md)）、WebGPU 11 款着色器底纹 |
| 物料与规格 | 40+ 规格：社媒、二次元周边/品宣、电商、A4/三折页/易拉宝印刷、PPT 与 H5（[material-catalog.md](references/material-catalog.md)） |
| 字体库 | 49 款开源中英文字体族（[fonts/README.md](fonts/README.md)），真字重防伪粗体 |
| 动效与审片 | 纯代码逐帧确定性成片、程序化拟音与响度母带、`tools/review-station` 逐帧审片台 |
| 矢量工程 | SVG / PDF / EPS / AI（默认 `dom-v2` 保留 CID 中文真文本）/ PPTX，支持逆向导入 HTML |
| 公众号与地图 | 公众号双封面/正文排版与 320px 白名单机检；城市地图、路网、区位图与 3D 地图动画 |

---

## 字体

<p align="center">
  <img src="assets/readme/fonts-v21-specimen.png" alt="新增 8 款免费商用字体样本" width="100%">
</p>

字体库共收录 **49 款**中英文字体族（含淘宝买菜体、阿里妈妈系列 5 款、钉钉进步体、抖音美好体、Great Vibes / Playfair Display / Syne / Cherry Bomb One / Bungee / Press Start 2P / Fusion Pixel 12px 等），按需通过 `python scripts/fetch_font.py` 拉取；完整授权与真字重表见 [fonts/README.md](fonts/README.md)（注：阿里妈妈灵动体仅含拉丁字母与数字）。

---

## 代码动效与纯代码 MV（`world.execute(me);`）

<p align="center">
  <img src="assets/readme/motion-demo.gif" alt="world.execute(me); 纯代码 4K 60fps MV 高光片段" width="76%">
</p>

<p align="center">
  <img src="assets/readme/motion-contact-sheet.png" alt="world.execute(me); 纯代码 MV 六幕关键分镜展示卡" width="100%">
</p>

以上动态片段与 6 幕分镜均取自实拍工程 **《world.execute(me);》**（4K `3840×2160` @ 60fps，全片 3 分 32 秒 / 12,715 帧纯代码驱动渲染）—— **[▶ 在 Bilibili 观看完整 4K 60fps 成片（BV1bMHk6WEgR）](https://www.bilibili.com/video/BV1bMHk6WEgR)**。动效通过确定性时钟从 `t=0` 逐帧求值（支持 `__ab.seek`、`render(t)` 及 CSS/WAAPI），配合 Kiln v0.16 镜头缓存与 `draft/final` 档位大幅缩短渲染耗时；交付后可启动 `tools/review-station/review_station.py` 逐帧拾取元素并将审片意见落盘为 JSON 回传 Agent 定点修改。

```bash
python scripts/check_motion.py docs/samples/v22/scene/src/index.html
python scripts/contact_sheet.py docs/samples/v22/scene/src/index.html --out sheet.png
python scripts/export.py --source docs/samples/v22/scene/src/index.html --output film.mp4 --duration 6 --fps 25 --sampling hold
```

---

## 质量控制与矢量交付

| 机检脚本 | 核验内容 |
|---|---|
| `check_slop.py` | 反 AI 味、十条硬铁律、中文行高、伪粗体、`keep-all` 滥用与渐变灰区（纯静态） |
| `check_overflow.py` | 文字越框、安全区越界与元素重叠 |
| `check_design.py` | 焦点、缩略图、留白、对齐、字号阶、压图对比、色彩与重心 8 项量化指标 |
| `check_motion.py` | 动效确定性驱动与时长契约 |

```bash
python scripts/ai_export.py docs/samples/slop-good/clean-poster.html --outdir export             # SVG + PDF（默认 dom-v2）
python scripts/ai_export.py docs/samples/slop-good/clean-poster.html --outdir export --ai --pptx # 可编辑 AI / PPTX
```

原生 SVG / EPS 矢量直出前请查阅[矢量交付的五条禁令](references/vector-export.md)（PDF / AI 默认 `dom-v2` 路线已原生支持或按需透明栅格化）；配置键详见 [docs/setup.md](docs/setup.md)（优先级：环境变量 > `config.json` > 自动探测 > 默认值），全量脚本参数见 [docs/scripts.md](docs/scripts.md) 与各脚本 `--help`。

---

## 素材与版权

- Pexels / Pixabay API 素材可免费商用；爬虫来源自动附加 `版权风险-` 前缀，任何环节不得移除，交付时提醒替换。
- 产品实拍图须由用户提供；AI 生图授权遵循所调用服务的协议条款。

---

## 致谢

### 渲染与编辑生态
- [GreenChennai/Kiln](https://github.com/GreenChennai/Kiln) · [GreenChennai/VellumBench](https://github.com/GreenChennai/VellumBench)

### GitHub 开源项目与代码参考
- 方法论、反 AI 味与工作流：[JimLiu/baoyu-skills](https://github.com/JimLiu/baoyu-skills) · [cathrynlavery/diagram-design](https://github.com/cathrynlavery/diagram-design) · [AnxForever/stylekit](https://github.com/AnxForever/stylekit) · [nexu-io/html-anything](https://github.com/nexu-io/html-anything) · [esthersjw/esther-design-system](https://github.com/esthersjw/esther-design-system) · [ReScienceLab/super-prototyping](https://github.com/ReScienceLab/super-prototyping) · [danielgatis/rembg](https://github.com/danielgatis/rembg) · [open-design](https://github.com/open-design) · Hyperframes · [LunarXuan/image-prompt-reverse](https://github.com/LunarXuan/image-prompt-reverse) · [nutlope/hallmark](https://github.com/nutlope/hallmark) · [lemomo-ai/lemo-opuscar](https://github.com/lemomo-ai/lemo-opuscar) · [VoltAgent/awesome-design-md](https://github.com/VoltAgent/awesome-design-md) · [alchaincyf/huashu-design](https://github.com/alchaincyf/huashu-design)
- 组件与视觉规范参考：[you-want/han-design](https://github.com/you-want/han-design) · [shuimo-design/shuimo-ui](https://github.com/shuimo-design/shuimo-ui) · [sebyx07/cybercore-css](https://github.com/sebyx07/cybercore-css) · [xvhuan/frostglass](https://github.com/xvhuan/frostglass) · [lumpenspace/puxel](https://github.com/lumpenspace/puxel) · [nolly-studio/cult-ui](https://github.com/nolly-studio/cult-ui) · [zhui-team/zhui](https://github.com/zhui-team/zhui) · [keinan21/gameboy-css-framework](https://github.com/keinan21/gameboy-css-framework) · [joangeldelarosa/pxlkit](https://github.com/joangeldelarosa/pxlkit) · [cjlaserna/y2k-ui-lib](https://github.com/cjlaserna/y2k-ui-lib) · [facebook/astryx](https://github.com/facebook/astryx) · [knadh/oat](https://github.com/knadh/oat) · [JassinAlSafe/NothingCN](https://github.com/JassinAlSafe/NothingCN) · [nregret/Neumorphism-UI](https://github.com/nregret/Neumorphism-UI) · [mrturck/neumorphic-react](https://github.com/mrturck/neumorphic-react) · [mianbeishiwole/Liquid-Glass-Vue](https://github.com/mianbeishiwole/Liquid-Glass-Vue) · [magicuidesign/magicui](https://github.com/magicuidesign/magicui) · [uiverse-io/galaxy](https://github.com/uiverse-io/galaxy)

### 直接集成运行时与开源资产
- [shader-effects-inc/shaders](https://github.com/shader-effects-inc/shaders)（MIT，直接打包于 `vendor/shaders/`）· [Three.js](https://threejs.org/)（MIT，0.187.0 离线打包于 `vendor/three/`）· [Apache ECharts](https://github.com/apache/echarts) · [GSAP](https://github.com/greensock/GSAP) · [MapLibre GL JS](https://github.com/maplibre/maplibre-gl-js) · [Tabler Icons](https://github.com/tabler/tabler-icons)（MIT）· [Open Doodles](https://www.opendoodles.com/)（CC0）· [Pexels](https://www.pexels.com/) · [Pixabay](https://pixabay.com/) · [OpenStreetMap](https://www.openstreetmap.org/)（ODbL）
- 算法参考与灵感：[rough.js](https://github.com/rough-stuff/rough)、[perfect-freehand](https://github.com/steveruizok/perfect-freehand)、[p5.riso](https://github.com/antiboredom/p5.riso)（相关算法已重新实现于 `procedural_fx.py` / `glyph_art.py` / `roi_shader.py` / `popout_compose.py`）

### 开源与免费商用字体（49 款）
- **中文（29 款）**：站酷庆科黄油体 · 马善政毛笔楷书 · 缝合像素 12px（Fusion Pixel）· 思源黑体 / 思源宋体（Noto CJK）· 得意黑（Smiley Sans）· 霞鹜文楷（LXGW WenKai）· 站酷快乐体（ZCOOL KuaiLe）· MiSans · 阿里巴巴普惠体 3.0 · HarmonyOS Sans SC · 芝士奶盖乌龙宋 · 寒蝉拙楷 · 耀圆体 · 纳挼崩音黑 · 繁梅黑体 / 繁梅明体 · 嗷呜等高体 · 不寐仿宋 · YShi新黑 · 黑糖话梅 · 漓雨手书 · 淘宝买菜体 · 阿里妈妈数黑体 · 阿里妈妈方圆体 · 阿里妈妈东方大楷 · 阿里妈妈灵动体 · 阿里妈妈刀隶体 · 钉钉进步体 · 抖音美好体
- **英文（20 款）**：Great Vibes · Playfair Display · Syne · Cherry Bomb One · Bungee · Press Start 2P · Pacifico · Lobster · Baloo 2 · Luckiest Guy · Roboto Flex · Shantell Sans · EB Garamond · Rozha One · Sigmar · Chewy · Ranchers · Frijole · Trochut · Miss Fajardose

---

## 更新记录与许可

完整更新记录见 [CHANGELOG.md](CHANGELOG.md)。

软件本体采用 **ACL-1.0（Artboard 社区开源协议）**，以 [LICENSE](LICENSE) 原文为准：
- 可免费使用、学习、修改、分发；衍生项目（含打包与在线服务）须整体按 ACL-1.0 开源；禁止转售软件本体。
- **使用 artboard 创作的产出物（海报、周边、PDF、视频等）归使用者所有，可自由商用，无开源义务。**
- 捆绑或引用的字体、图标与第三方库各随其原始许可。
