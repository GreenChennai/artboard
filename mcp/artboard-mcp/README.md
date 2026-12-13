# Artboard MCP 2.2.1

本地 stdio MCP 服务（基于技能目录与 Python 3.10+ 运行）。常用自检命令（从技能根目录执行）：

```bash
python -I -B mcp/artboard-mcp/src/artboard_mcp/server.py tools
python -I -B mcp/artboard-mcp/src/artboard_mcp/server.py docs
python -I -B mcp/artboard-mcp/src/artboard_mcp/server.py call assets_plan '{"brief":"发布会海报"}'
```

无参数运行时进入 stdio 服务模式。启动前由宿主设置 `ARTBOARD_MCP_ROOT` 为独立工作目录，详细参数与权限说明见 [MCP 手册](../../references/mcp-assets.md)。

快速调用示例：用 `artboard_compose` 传入 `{"brief":{"title":"沿江行走","layout":"type"},"output":"walk"}` 起稿，再用 `artboard_check_design`（`{"project":"walk"}`）复核，最后用 `artboard_export`（`{"project":"walk","output":"poster.png"}`）导出。深度手改 HTML 后直接用本机 CLI 重导即可。
