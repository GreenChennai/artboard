# Artboard Studio — 统一独立 Web 前端（V2.2.9）

> **简约高雅 · 黑白双主题 · Gemini 渐变色点缀 · 零运行期 Node 依赖**

Artboard Studio 将成品画廊、轻量 DOM 微调审阅台与 3D 材质工作台整合为一个独立网页应用：前端采用 **Vite + React + TypeScript + Moveable（MIT）** 预编译为静态产物（`tools/studio/dist/`），后端由纯 Python 标准库服务 `studio_server.py` 托管，无需安装 Node 即可直接启动。

## 快速启动

```bash
# 启动并自动打开浏览器（默认自动探测归档画廊）
python tools/studio/studio_server.py --root <项目目录> --open

# 指定归档画廊与端口
python tools/studio/studio_server.py --root <项目目录> --archive D:/Github/_research/artboard_showcase_archive --port 8890 --open
```

## 三大集成视图

1. **成品画廊（Miora 风格 Gallery & Compare）**
   - 自动扫描当前项目输出（`export/`、`work/`）与历史归档画廊，瀑布流陈列。
   - 支持 **AB 滑杆叠图 / 左右并排硬对比**。
   - 支持 **Miora 风格框选批注**：直接在成品图上拖拽框选局部区域并输入修改意见，原子落盘至 `<root>/review/审片意见.json` 供 Agent 读取返修。
2. **轻编辑台（Micro-Edit & SSE Live Follow）**
   - 在等比缩放的真实画布 `iframe` 中直接点击任意元素，通过 `moveable` 拖拽挪位、缩放与智能参考线磁吸对齐，双击纯文本行内改文案，右侧微调字号/颜色/不透明度或隐藏元素。
   - **保存写回源码**自动生成 revision checkpoint（兼容 `scripts/patch.py` 乐观锁与一键确定性撤销），并可一键触发 `quick_render.py` 2× 高清重渲。
   - 内置 **SSE 实时联动**（`/api/events`），实时接收 Agent 修订事件、`[data-ab-id]` 脉冲高亮及一键 Keep / Undo。
3. **3D 材质台（Material Lab）**
   - 无缝内嵌离线 Three.js r187 `material-viewer`（闪卡/镭射/炫彩/星点/拉丝/烫金 + 分区遮罩绘制器），并实时探测本机 Arachne CLI 状态。

## 前端二次开发

```bash
cd tools/studio/frontend
npm install
npm run dev    # 本地热更新调试（默认代理到 :8890）
npm run build  # 重新生成 ../dist 静态托管产物
```
