# Artboard Material Viewer — 3D 分层材质浏览器

Artboard V2.2.7 内置的 Web 端 3D 分层材质工作台（Studio Workbench）：把透明 PNG 分层稿叠加到真实感 3D 实体周边上，逐层赋予特种印刷工艺、基底材质与局部遮罩，在 5 套物理打光环境下实时检视反光、镭射与烫金效果。

> **完全离线、零外链**：Three.js r187 由仓库根目录 `vendor/three/` 提供，页面通过 `index.html` 的 importmap 将 `three` 映射到 `/vendor/three/three.module.min.js`、`three/addons/` 映射到 `/vendor/three/`；本地服务器只使用 Python 标准库，不依赖任何第三方 Python 包，运行期不发起任何外网请求。

## 快速启动

在仓库根目录执行：

```bash
# 默认启动（不自动开浏览器，端口自动选择空闲端口）
python tools/material-viewer/viewer_server.py

# 启动并自动打开系统浏览器
python tools/material-viewer/viewer_server.py --open

# 指定端口（等价写法：--open / --no-open 可显式切换）
python tools/material-viewer/viewer_server.py --port 8765 --open

# 加载外部图层工程：目录（内含 layers.json）或直接指向 layers.json
python tools/material-viewer/viewer_server.py --layers D:/my-shop/laser-ticket
python tools/material-viewer/viewer_server.py --layers D:/my-shop/laser-ticket/layers.json
```

| 参数 | 默认值 | 说明 |
|---|---|---|
| `--port` | `0` | 监听端口；`0` 表示自动挑选空闲端口 |
| `--host` | `127.0.0.1` | 绑定地址 |
| `--layers` | 无 | 外部工程目录或 `layers.json` 路径；省略时使用内置 Demo |
| `--open` / `--no-open` | 不自动打开 | 是否用系统默认浏览器打开页面 |

首次零参数启动时，若 `demo/` 缺少内置示例分层，服务器会自动调用同目录 `gen_demo_layers.py` 生成 4 层 1:3 镭射票 Demo（`bg.png` 底纹、`hero.png` 角色立绘、`frame_foil.png` 烫金花框、`sparkles.png` 星点装饰 + `mask_foil.png` 局部遮罩 + `layers.json`）。

### 目录结构

```
tools/material-viewer/
├─ viewer_server.py     # 本地 HTTP 服务器（标准库）与 CLI
├─ index.html           # 页面骨架与 importmap（/vendor/three/）
├─ app.js               # 3D 场景、4 种载体、5 套灯光、分层与遮罩交互
├─ shaders.js           # WebGL2 材质/工艺 GLSL 着色器与共享 uniform
├─ style.css            # 深色摄影棚 UI 样式
├─ gen_demo_layers.py   # 内置 Demo 图层生成器
└─ demo/                # 内置示例分层资产与 layers.json
```

服务器路由：`/`、`/static/*`、`/vendor/three/*`、`/demo/*`、`/project/*`（`--layers` 外部工程）、`/presets/*`、`/api/manifest`、`/api/save-preset`（POST 保存材质/灯光预设）、`/api/health`。

## 材质体系

### 6 大特种工艺（另含「原始印面」）

| id | 名称 | 光学表现 |
|---|---|---|
| `flash-card` | 闪卡 | 银卡金属高光 + 清漆广角反光 + 细微特种纸纹 |
| `laser-holo` | 镭射全息 | 视角/倾角驱动彩虹光栅衍射；子纹样：`rainbow` 素面彩虹 / `broken-glass` 碎玻璃 / `pillar` 光柱 / `star-wave` 星幻波纹 |
| `iridescent` | 炫彩 | 薄膜干涉相位变色，粉紫 ↔ 冰青 ↔ 金绿流光 |
| `star-glitter` | 星点双闪 | 多层高频 Voronoi 微晶片银葱随机闪烁 + 离散十字星芒，随视角亮灭 |
| `shimmer` | 闪光拉丝 | 各向异性金属拉丝高光 + 柔和珠光漫反射 |
| `gold-foil` | 烫金烫银 | 法线梯度微凸浮雕 + 高金属度菲涅尔反射；金属色 `champagne` 香槟金 `#E2C275` / `rose` 玫瑰金 `#E8A8A0` / `silver` 炫银 `#DCE6F2` |

另有 `natural`（原始印面）：保留原画，仅响应基底与灯光，便于做工艺对照。

### 3 种基底材质

| id | 名称 | 说明 |
|---|---|---|
| `matte-paper` | 哑膜纸 | 低反射、柔和纸面漫反射 |
| `reverse-uv` | 逆向光油 | 局部光油/磨砂双粗糙度反差 |
| `acrylic-clear` | 透明亚克力 | 厚亚克力边缘高光与折射感 |

## 4 种 3D 实体载体

| id | 名称 | 形态 |
|---|---|---|
| `ticket` | 镭射票 | 1:3 竖版票面，带厚度侧边与立体倒角 |
| `badge` | 58mm 吧唧 | 圆形拱面马口铁，球面隆起 + 金属包边，正面覆膜弧形高光 |
| `poster` | 海报卡片 | 3:4 竖版，烫金色纸质感 |
| `acrylic` | 亚克力立牌 | 3mm 透光发光切边 + 底座 |

## 5 套物理打光环境

| id | 名称 | 光位特征 |
|---|---|---|
| `studio` | 商业柔光 | 柔光箱主光 + 冷调辅光 + 背部轮廓光 |
| `daylight` | 漫展日光 | 天光顶灯 + 大面积环境漫反射 + 轻微暖侧光 |
| `gallery` | 暖金展柜 | 窄角暖金射灯 + 琥珀反射 + 深色展柜 |
| `cyber` | 赛博霓虹 | 青色主光 + 洋红辅光 + 紫罗兰背部轮廓光 |
| `macro` | 暗室扫光 | 暗室检验：旋转点光源扫过卡面，观察微凸与星点闪灭 |

## 操作与分区材质遮罩绘制器

- **3D 交互**：左键拖拽 360° 轨道旋转（带阻尼）、滚轮缩放、右键平移；顶部可复位视角、开关自动巡航（Auto-Orbit）、自动扫光、导出 3D 预览 PNG、保存预设 JSON。
- **分层导入**：支持拖拽多张透明 PNG 图层或单张完整图；右侧图层列表可切换显隐、调整 Z 轴景深、为每层单独选择工艺与基底、调节金属度/强度/缩放/浮雕高度。
- **分区材质遮罩（Region Mask Studio）**：
  1. 在图层列表点击图层缩略图或「绘制遮罩」打开 2D 遮罩画板；画板底层以约 30% 透明度叠加当前完整合成画面作对齐参考，已绘制有效区以半透明着色罩层实时预览。
  2. 工具包含**画笔涂抹**（笔刷尺寸 4–220px）、**矩形框选**、**色彩魔棒吸取**、**反选**、**清空**、**撤销**。
  3. 白色区域生效当前层工艺材质；点击「应用遮罩」即写入该层 `uFoilMask`，实现单张印面任意分区独立赋予烫金/镭射/星点/哑膜。
  4. 亦可「上传遮罩」绑定外部黑白 PNG，或「解绑」清除遮罩；复制同一图层并分别绘制不同遮罩，可在单张印面上叠出烫金 + 镭射的分区组合。
- 保存的预设通过 `/api/save-preset` 写入 `presets/*.json`，下次可通过 `/presets/*` 复用。
