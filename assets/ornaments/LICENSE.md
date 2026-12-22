# assets/ornaments — 许可与来源 (License & Provenance)

本目录资产按来源分为 4 类，逐条列明原始许可文件（同目录 `licenses/`）：

## 1. Alembic Ornaments — MIT License
- 来源仓库: https://github.com/lauriparonen/alembic-ornaments（main 分支 `docs/*-light.svg` 预览资产）
- 许可原文: `licenses/alembic-ornaments-MIT.txt` (MIT License, Copyright (c) 2026 Lauri Paronen)
- 文件: alembic_vine.svg / alembic_sprig.svg / alembic_garland.svg / alembic_frieze.svg /
  alembic_frame_border.svg / alembic_frame_corners.svg
- 修改: 根节点 `fill="#2b2620"` 改为 `fill="currentColor"` 以支持主题重着色；路径几何未改动。

## 2. Phosphor Icons (Fill weight) — MIT License
- 来源仓库: https://github.com/phosphor-icons/core（main 分支 `assets/fill/*.svg`）
- 许可原文: `licenses/phosphor-MIT.txt` (MIT License, Copyright (c) 2023 Phosphor Icons)
- 文件: ph_sparkle.svg / ph_star_four.svg / ph_flower_lotus.svg / ph_flower_tulip.svg /
  ph_butterfly.svg / ph_crown_simple.svg / ph_shooting_star.svg / ph_planet.svg /
  ph_orange_slice.svg / ph_star_crescent.svg / ph_heart.svg / ph_sparkle_small.svg
- 修改: 未改路径；`fill="currentColor"` 由调用方按主题 palette 替换。

## 3. 精密数学几何原语 — 项目原创 (Original geometry, no third-party license)
- 文件: math_*.svg（math_sparkle_trio / math_star_burst / math_orbit_ring / math_silk_bow /
  math_lace_medallion / math_ticket_flourish / math_leaf_spray / math_heart_gloss / math_crown_crest）
- 同目录 `scripts/vector_ornaments.py` 与本仓库生成脚本以确定性几何公式生成；
  色槽占位符 `__PRIMARY__/__SECONDARY__/__ACCENT__/__HIGHLIGHT__/__CREAM__/__LEAF__/__DEEP__/__SECONDARY__`
  在嵌入时由主题 palette 替换。

## 4. vtracer 矢量化道具 — 项目生成素材 + vtracer 输出 (Project-generated)
- 原始位图: `D:/Github/_v231_runs/run-20261219-v231/assets/gemini_v231/case1_cherry_tea.png`
  的局部高精道具（丝带尾、围裙樱桃），经 alpha/色相连通域隔离去背景。
- 矢量化: visioncortex VTracer 1.0.0（MIT / Apache-2.0 双许可工具），`hierarchical="stacked"`,
  `mode="spline"`, 未使用外部参考图；输出 SVG 为本项目生成物。
- 主 Agent 2K 道具表 (自动切分入库): 外部运行目录中的 `sheet1_cherry_tea_props.png` (9 props)、
  `sheet2_star_y2k_props.png` (9 props) -> prop_* .png/.svg 共 18 件。
- R2 端到端 vtracer 实测: vtracer_ribbon_tail.png/.svg / vtracer_cherry_pair.png/.svg /
  vtracer_cherry_mini.png/.svg（来自 case1 局部道具 + 2K 合成道具表自动切分）。
- 2K 合成道具表: `V2_TOOLS_R2/assets/ornament_sheets/ornament_sheet_2k.png`（自动切分入口已通过
  `scripts/svg_vectorize.py auto-ingest` 实测；主 Agent 后续放入正式 2K 道具表到
  `run-20261219-v231/assets/ornament_sheets/` 后会同样自动入库）。

## 已调研但未入库 (rejected for missing license)
- https://github.com/anup-a/svg.shapes — 仓库根目录无 LICENSE 文件、package.json 无 license 字段，
  按「严格核验许可」原则不纳入本资产库。
