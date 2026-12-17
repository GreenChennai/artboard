---
name: artboard
description: Use when the user asks for a finished poster, banner, KV, cover, infographic or motion graphic, or says 做海报、出图、改稿、照图复刻、小红书封面、公众号图文、二次元周边、镭射票、吧唧、饭圈手幅、纯SVG笔触画、3D材质预览、展览、印刷、易拉宝、名片、PPT 页面、矢量工程文件、批量换尺寸、抠图融版、地图、营销 H5、动态海报、口播卡、片头转场、GIF、MP4、审片、逐帧返修。Not for application UI or general video editing.
version: 2.2.8
---

# Artboard 2.2.8 — 快慢双轨动态设计引擎（极速快轨 × 深度分册慢轨）

用真实文字、本地字体与确定性工艺工具，直出**风格统一、焦点突出、物理零穿帮、审美天然超越裸跑**的商业/同人平面与视觉成品。**禁止盲目通读整个 `references/` 或 `fonts/` 目录、禁止手写 Playwright 截图脚本**。

## 一、先选轨道：快轨 vs 慢轨（Dual-Track Routing）

| 轨道 | 触发条件 | 执行方式 |
| :--- | :--- | :--- |
| **快轨（Fast Track，默认）** | 常规海报、公众号长图、小红书、KV 等条件清晰、目标 1–3 轮极速交付的轻量需求 | `context_engine.py compile --mode fast`，**零翻册**、低 Token、极速直出 |
| **慢轨（Deep Track，深度分册）** | 明确要求深度定制/精细打磨/高拟真复刻，或命中下表高阶专项领域（二次元谷子、3D 材质、纯 SVG 笔触、公众号双封面、地图/H5/动效/印刷整包） | `context_engine.py compile --mode deep`（或先 `route`），**仅精读命中的 1–3 份完整 `references/*.md` 分册** |

## 二、标准 4 步工作流

### 1. 提炼 6 要素并判定轨道
提炼 `--format`（`poster`/`gzh_long`/`xhs`/`kv`/`gzh`/`acg_merch`/`fandom_banner`/`svg_painting`/`banner`/`vertical`）、`--size`、`--style`、`--mood`、`--assets`、`--exclude`（需求齐全即开工，不反问）。不确定轨道时运行 `context_engine.py route --brief "<主题>" --format <载体> --style "<风格>" --json`。

### 2. 单条复合命令：动态拼装 + 自动备齐字体与分册清单
```bash
python "<SKILL_DIR>/scripts/context_engine.py" compile --mode fast \
  --brief "<一句话主题>" --format poster --size 1080x1440 \
  --style "<风格>" --assets "photo,logo,qr" --copy-fonts "<proj>/src/fonts" --state "<proj>/artboard_state.json"
```
> 命中慢轨时改 `--mode deep`，按输出「深度分册路由清单」精读对应分册（绝不漫游无关文件）。

### 3. 一次写精成品，直出 2× 高清图 + 同页机检
- 看完素材后直接写出完整高审美 `src/index.html`（严禁画字体样张或反复试探）。
- 静态 PNG/JPG 用 **`quick_render.py`** 一次完成「2× 高清导出 + 溢出/伪粗体/物理穿帮/孤字检测」：
```bash
python "<SKILL_DIR>/scripts/quick_render.py" --source "<proj>/src/index.html" --output "<最终.png>" --width 1080 --height 1440 --scale 2
```

### 4. 单次整图审片、清零硬伤即交付
- 必看 `overflow_count`、`faux_bold_alerts`（根容器写 `font-synthesis: none;`，单字重显式 `400`）、`physics_alerts`、`orphan_risks`；非空先修。
- Read 成品整图目检（严禁切 4–6 张局部小图空转）：物理落位、焦点/转化区、留白、边角杂字。
- 精修一次并重跑 `quick_render.py` 后交付；PDF/AI/SVG/CMYK/MP4/GIF 用 `scripts/export.py`（配合 `check_overflow.py`）。

## 三、中途增量热切换与精修

- 改风格/载体/尺寸/氛围或快轨→慢轨升级：`context_engine.py patch --state "<proj>/artboard_state.json" --style "…" --format … --copy-fonts "<proj>/src/fonts"`。
- 锚点级原位修订：`scripts/patch.py`（`status`/`apply`/`undo`，`project.json` revision 乐观锁、`data-ab-id` 语义锚点替换、自动 checkpoint 与确定性回滚；冲突退出码 4）。
- 核心 CLI 自解释契约：`scripts/compose.py`、`pixel.py`、`shader_fx.py`、`procedural_svg.py`、`check_design.py`、`check_overflow.py`、`check_slop.py`、`design_ledger.py`、`arachne_bridge.py`、`patch.py`、`check_gamut.py` 均支持 `--schema` / `--example` / `--brief`。

## 四、深度分册路由表（慢轨精准按需查阅）

| 高阶专项场景 | 按需精读完整分册 | 配套核心工具 |
| :--- | :--- | :--- |
| **二次元海报 / 吧唧 / 镭射票 / 色纸** | `references/styles/acg-doujin.md`、`references/formats/acg-merch.md` | `scripts/acg_craft.py` |
| **饭圈应援手幅 / 偶像物料** | `references/formats/fandom-support.md`、`references/styles/acg-doujin.md` | `scripts/acg_craft.py` |
| **3D 分层材质预览（闪卡/镭射/炫彩/星点/烫金）** | `references/depth-3d.md`、`references/formats/acg-merch.md` | `tools/material-viewer/viewer_server.py` |
| **Arachne 原生 3D 材质精修（进程外 CLI）** | `references/3d-arachne-bridge.md`、`references/depth-3d.md` | `scripts/arachne_bridge.py`（缺失降级 `three_studio.py`） |
| **纯 SVG 笔触绘图 / 油画罩染矢量** | `references/svg-brushstroke-painting.md`、`references/vector-drawing.md` | `scripts/svg_painter.py` |
| **公众号双封面深度精修** | `references/formats/gzh-cover.md`、`references/gzh-cover-layouts.md` | `scripts/gzh_cover.py` |
| **高拟真照图复刻 / 复杂工艺精修** | `references/replicate.md`、`references/compositing-and-tactile-craft.md` | `scripts/compare.py` |
| **地图、区位、城市三维** | `references/map-studio.md` | `scripts/map_tiles.py`、`scripts/svg_map.py` |
| **公众号正文富文本排版** | `references/wechat-article.md`、`references/gzh-typography.md` | `scripts/gzh_article.py` |
| **交互式营销 H5 / 落地页** | `references/h5-interactive.md` | `scripts/check_h5.py` |
| **动效视频 MP4 / GIF / 审片返修** | `references/animation.md`、`references/review-loop.md` | `scripts/export.py`、`tools/review-station/` |
| **印刷 CMYK / 刀模 / 展览整包** | `references/print-production.md`、`references/platform-print-specs.md` | `scripts/export.py` |
| **纯工具零方法论模式** | `skills/artboard-ot/SKILL.md`（`/artboard-ot`） | 仅调确定性 CLI 脚本 |
