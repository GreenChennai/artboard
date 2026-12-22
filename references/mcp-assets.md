# 本机 MCP 与素材 Bridge（2.2.1）

通过 `python -I -B mcp/artboard-mcp/src/artboard_mcp/server.py` 启动本地 stdio 服务（支持 MCP `2024-11-05`、`2025-11-25` 及 `2026-07-28`）。

## 工具

工具清单与参数约束见 `tools/list`（可用 `python -I -B mcp/artboard-mcp/src/artboard_mcp/server.py docs` 生成）：

| 工具 | 用途 | 参数（* 必填） |
|---|---|---|
| `assets_plan` | 判定是否配图，不联网 | brief*, category, style, need |
| `assets_search` | 检索公开图库（Pexels / Pixabay） | query*, sources, orientation, limit, image_type |
| `assets_fetch_page` | 经本机 Bridge 采集候选图 | url, scroll, pages, limit, min_px |
| `assets_download` | 下载图库素材至新主题目录并登记来源 | theme*, items* |
| `assets_cookie` | 返回本机配置器授权说明 | site* |
| `assets_dedupe` | 工作区内图片查重报告 | dir, files, threshold |
| `artboard_capabilities` | 探测本机依赖与工具状态 |  |
| `artboard_compose` | 在工作区新建可编辑版式工程 | brief*, output* |
| `artboard_check_design` | 检查工作区平面工程 | project* |
| `artboard_check_motion` | 检查动效样例工程 | project* |
| `artboard_export` | 导出至工程 `export/` 目录（`output` 仅填文件名） | project*, output*, overwrite |

## 工作区与权限配置

- 启动前由宿主设置 `ARTBOARD_MCP_ROOT` 为独立工作目录，工具内路径一律使用相对路径；默认保护同名成品不覆盖（确认替换时传 `overwrite:true`）。
- 平面工具支持 `compose.py`、`scaffold.py --brief` 或 MCP 创建的含 `brief.json` 工程（配图放置于 `src/visual.png`，上限 24 MiB / 2400 万像素）；动效工具支持 `docs/samples/v22/loop` 与 `scene` 副本。自定义手写 HTML 工程请直接用本机 CLI 处理。
- 素材联网检索需设置 `ARTBOARD_MCP_NETWORK=1`（支持 Pexels / Pixabay，单次最多下载 20 张至新主题目录并自动写入 `CREDITS`）；按 `references/materials.md` 核对版权，真实产品、人物与品牌素材需由用户提供。
- 使用页面采集需额外设置 `ARTBOARD_MCP_BRIDGE=1`，运行 `python -I -B mcp/artboard-mcp/src/artboard_mcp/bridge.py --serve` 并在本地浏览器扩展中完成连接（仅监听回环地址，会话信息存放在用户本地运行目录）。
- 网站授权统一通过 Artboard Studio「设置 → 密钥与集成」管理。
