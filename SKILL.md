---
name: artboard
description: Use when the user asks for a finished poster, banner, KV, cover, infographic or motion graphic, or says 做海报、出图、改稿、照图复刻、小红书封面、公众号图文、展览、印刷、易拉宝、名片、PPT 页面、矢量工程文件、批量换尺寸、抠图融版、地图、营销 H5、动态海报、口播卡、片头转场、GIF、MP4、审片、逐帧返修。Not for application UI or general video editing.
version: 2.2.6
---

# Artboard 2.2.6 — 极简动态设计引擎（第一性原理 × 丰富巧思 × 零穿帮）

用真实文字、本地字体与极速确定性工具，直出**风格统一、焦点突出、物理零穿帮、审美天然超越裸跑**的商业平面/长图成品。**禁止逐册翻读 `references/` 目录、禁止翻找 `fonts/` 目录、禁止阅读 `scripts/` 源码或手写 Playwright 截图脚本**。

## 一、极速 4 步工作流（目标 ≤10 轮干净完工）

### 1. 提炼 6 要素参数
从需求提炼：`--format`（`poster`/`gzh_long`/`xhs`/`kv`/`gzh`/`banner`/`vertical`）、`--size`、`--style`、`--mood`、`--assets`、`--exclude`（需求齐全或要求直接做时**立即开工，不反问**）。

### 2. 单条复合命令：动态拼装 + 自动备齐字体与二维码
运行本技能目录下的 `scripts/context_engine.py compile`（可同条命令顺手 `qr.py` 生成真二维码）：

```bash
python "<SKILL_DIR>/scripts/context_engine.py" compile \
  --brief "<一句话主题>" --format poster --size 1080x1440 \
  --style "<风格>" --assets "photo,logo,qr" \
  --copy-fonts "<proj>/src/fonts" \
  --state "<proj>/artboard_state.json"
```

### 3. 一次写精 HTML，直出 2× 高清成品 + 同页溢出检查
- 看完用户素材后直接写出完整高审美 `src/index.html`（严禁画字体样张或反复试探）。
- 静态 PNG/JPG 统一用 **`quick_render.py`** 一次完成「2× 高清导出 + DOM 溢出与断图检测」（约 6 秒，自动定位本机浏览器，零误报）：

```bash
python "<SKILL_DIR>/scripts/quick_render.py" \
  --source "<proj>/src/index.html" --output "<最终成品路径.png>" \
  --width 1080 --height 1440 --scale 2
```

### 4. 单次整图审片、修复物理/视觉硬伤即交付
- 必看 `quick_render.py` 返回的 `overflow_count`、`faux_bold_alerts`（单字重伪粗体发厚糊边，必清零！）、`physics_alerts`（主体悬浮跨缝穿帮/边缘硬切/压字）与 `orphan_risks`（窄列孤文寡字）；任一项非空必须先修！
- Read 导出的成品整图快速目检（**严禁切 4–6 张 `crop_*.png` 局部小图逐张空转**），重点核对 4 项：**① 主体物理落位与边界过渡有无穿帮/割裂；② 价格与二维码是否整合为醒目的核心转化焦点；③ 上下/左右留白体量是否均衡不空荡；④ 是否已删光边角无意义杂字**。
- 如有瑕疵集中精修一次 HTML 并重跑 `quick_render.py` 覆盖最终成品后**立即结束汇报**。
- 仅当需导出 PDF / AI / SVG / CMYK / MP4 / GIF 时改用 `scripts/export.py`（配合 `check_overflow.py`）。

## 二、中途增量热切换（改风格 / 改载体不重载全量）

用户中途修改风格、载体、尺寸或氛围时，执行 `patch` 仅获取差量变更补丁：

```bash
python "<SKILL_DIR>/scripts/context_engine.py" patch \
  --state "<proj>/artboard_state.json" \
  --style "蒸汽朋克复古风" --format gzh_long --copy-fonts "<proj>/src/fonts"
```

## 三、特殊专项入口（仅命中对应任务时查阅单册）

| 专项场景 | 按需查阅单册 |
| :--- | :--- |
| 地图、区位、城市三维 | `references/map-studio.md` |
| 公众号正文富文本排版 | `references/wechat-article.md`、`references/gzh-typography.md` |
| 交互式营销 H5 / 落地页 | `references/h5-interactive.md` |
| 动效视频 MP4 / GIF / 审片返修 | `references/animation.md`、`references/review-loop.md` |
| 纯工具零方法论模式 | `skills/artboard-ot/SKILL.md`（`/artboard-ot`） |
