---
name: artboard
description: Use when the user asks for a finished poster, banner, KV, cover, infographic or motion graphic, or says 做海报、出图、改稿、照图复刻、小红书封面、公众号图文、展览、印刷、易拉宝、名片、PPT 页面、矢量工程文件、批量换尺寸、抠图融版、地图、营销 H5、动态海报、口播卡、片头转场、GIF、MP4、审片、逐帧返修。Not for application UI or general video editing.
version: 2.2.4
---

# Artboard 2.2.4 — 极简动态设计引擎

用真实文字、本地字体与极速确定性工具，直出兼具**顶尖审美灵气与商稿完成度**的平面/长图/动效成品。**禁止逐册翻读 `references/` 目录、禁止翻找 `fonts/` 目录、禁止阅读 `scripts/` 源码或手写 Playwright 截图脚本**。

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

### 4. 单次整图审片、至多 1 轮精修即交付
- Read 导出的成品整图快速目检（**严禁切 4–6 张 `crop_*.png` 局部小图逐张空转**）。
- 若 `overflow_count > 0` 或目检发现明显压字/截断/失衡，集中精修一次 HTML 并重跑 `quick_render.py` 覆盖最终成品后**立即结束汇报**。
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
