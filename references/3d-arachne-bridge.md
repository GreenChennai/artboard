# 3D 精修：Arachne 原生 CLI 进程外桥接（V2.2.8）

`scripts/arachne_bridge.py` 把本机 Arachne（原生 Rust 3D CLI）接入 Artboard 慢轨 3D 精修场景。本分册只说明 Artboard 侧的调用边界、探测降级与命令范式。

## 一、协议边界（红线）

| 项 | Artboard | Arachne |
| :--- | :--- | :--- |
| 许可 | ACL-1.0 | GPL-3.0-only |
| 关系 | 独立进程的调用方 | 独立进程的被调用方 |
| 代码 | **纯 Python 独立编写** | **严禁复制、翻译、改写、链接或导入其源码** |

- `scripts/arachne_bridge.py` 与 Arachne 的唯一交互方式是 `subprocess` 进程外调用本机 `arachne` 可执行文件。
- 不把 Arachne 源码放进 `vendor/`、`scripts/` 或任何 Artboard 目录；不分发其二进制。
- 回执解析只读取 stdout 的 JSON 结构（`pngs` / `exrs` / `arcd` / `revision` / `error`），不依赖其内部实现细节。
- 未安装 Arachne 时 Artboard 全链路仍可用，桥接器返回 `ARACHNE_NOT_INSTALLED`（退出码 2），绝不静默失败或自动下载。

## 二、3D 路由铁律与分工（默认 Three.js，特殊需求优先 Arachne）

Artboard 的 3D 生产严格执行**两级路由**（可直接用 `python scripts/arachne_bridge.py route --task "<需求>" --brief` 判定）：

| 需求类型 | 推荐引擎 | 原因与典型场景 |
| :--- | :--- | :--- |
| 常规 3D 主视觉、3D 挤出字、透明玻璃/液态铬/黏土/棱镜/展台、普通 `.glb` 模型出图、视频逐帧 `window.__seek` 嵌入、谷子/包装实时预览 | **默认：`scripts/three_studio.py`（内置离线 Three.js）** | 零外部安装、启动极快、直接输出透明底 RGBA PNG 或离线 HTML，满足 80%+ 商业海报/KV/动效 3D 需求 |
| 原生路径追踪写实渲染 + OIDN 降噪、原生网格建模与 UV 展开打包、多材质槽 / UDIM 分层 PBR 涂装与曲面贴花、人机可反复交接的 `.arcd` 分层工程（含乐观锁修订与单步撤销）、STEP/IGES 导出、多材质变体对比图 | **优先升级：`scripts/arachne_bridge.py`（Arachne 3D CLI）** | Three.js 实时光栅难以达成电影级路径追踪、可编辑分层 PBR 贴图与非破坏式多槽工程；Arachne 通过 Rust CLI 确定性读写 `.arcd` 工程 |
| 仅需标题厚度/投影/透视卡片/遮挡纵深 | **纯 CSS/SVG 伪 3D（`references/depth-3d.md` Track B）** | 零引擎依赖、文字可编辑、矢量交付友好 |

| 阶段 | 负责方 | 产物 |
| :--- | :--- | :--- |
| 版式、字体、平面合成、海报/封面/长图 | Artboard（HTML → `quick_render.py` / `export.py`） | 2D 成品 PNG/JPG/PDF/SVG |
| 轻量/常规真 3D 与视频同轨 3D | Artboard 内置 `scripts/three_studio.py`、`tools/material-viewer/` | 离线透明底 RGBA PNG / 离线 HTML |
| 高阶 3D 建模、分层 PBR 涂装、路径追踪渲染、多材质对比 | Arachne CLI（`studio run` / `material inspect` / `material set` / `material preview` / `view --compare-materials`） | `pngs[]`、`exrs[]`、`arcd` 工程、`revision` |
| 一键部署与桥接 | `scripts/setup_arachne.py` + `scripts/arachne_bridge.py` | 本地 `~/artboard-tools/arachne/` + 单行 JSON 回执 |

原则：能用内置 Three.js 稳定解决的绝不额外拉起外部 3D 工具；一旦命中路径追踪、分层 PBR 涂装、UV/建模或 `.arcd` 人机协同精修等 Three.js 无法满足的需求，优先切到 Arachne CLI，并在完成后将输出的 PNG/EXR 贴入 Artboard 版式统一交付。

## 二·附、Artboard × 3D 实战工艺经验（避坑清单）

1. **光源方向锁死一致**：3D 渲染件（无论 Three.js 还是 Arachne）的主光方位角必须与 2D 海报的 `drop-shadow` / 环境光斑方向一致（常见左上 35°–45° 主光 + 右下投影），禁止 3D 物体左亮右暗但 2D 投影往左飘。
2. **接触阴影与落地感**：透明底 3D 渲染件贴入平面版式时，必须在底座处补一层**近距离高浓度接触影（ambient occlusion）+ 远距离柔散投影**，彻底消除“悬浮贴纸感”。
3. **曝光与色域衔接**：Arachne 路径追踪或 Three.js ACES Filmic 出图高光动态范围宽，贴入浅色奶油/白底版式时注意检查半透明边缘（Alpha premultiply），避免灰边；贴入暗底版式时可给 3D 边缘加一层同色系微弱外发光或轮廓光融底。
4. **先 `inspect` 再 `material set`**：操作 `.arcd` 工程前务必先跑 `arachne_bridge.py inspect` 读取 `editability` 与最新 `revision`，修改必带 `--if-revision`；收到退出码 `4`（`REVISION_CONFLICT`）说明设计师在工作台刚改过，必须重新 `inspect` 核对后再写，绝不盲目覆盖。
5. **多通道抽检防翻车**：复杂 PBR 涂装改色或贴花后，先用 `arachne_bridge.py preview --all-slots --channel all --size 256` 导出通道预览图检查接缝与粗糙度/金属度通道是否被误改，确认无误再跑高采样终版路径追踪出图。
6. **一键部署与手动兜底**：可在 **Artboard Studio → 设置 → 环境与路径** 点击「Arachne 3D CLI 一键下载」，或命令行运行 `python scripts/setup_arachne.py`（自动走 GitHub 加速镜像兜底）；未安装时自动回退至 `scripts/three_studio.py`，绝不阻塞交付。

## 三、探测与降级

探测顺序（`_runtime.discover()['arachne_cli']`）：

1. 环境变量 `ARTBOARD_ARACHNE_CLI`（Artboard 配置键 `arachne_cli`）
2. 环境变量 `ARACHNE_BIN`
3. `PATH` 上的 `arachne` / `arachne.exe`
4. 工作区相对路径 `artboard-tools/arachne.exe`
5. `arachne/target/release/arachne.exe`（及无扩展名 `arachne`）

```bash
python scripts/arachne_bridge.py probe          # 完整 JSON
python scripts/arachne_bridge.py probe --brief  # 紧凑 JSON
```

- 存在：`available: true, fallback: false`，并返回 `path`、`source`、`version`（`arachne --version`）。
- 缺失：`ok: true, available: false, fallback: true`，`fallbackTools` 指向 `scripts/three_studio.py`、`tools/material-viewer`、`references/depth-3d.md`。
- `preflight.py` 的 `Arachne 3D` 项缺失时只报 `WARN`，**绝不 FATAL**；`capabilities.py` 的 `bins.arachne` 反映可用性。

降级路线：

- 需要真 3D 透明元素 → `scripts/three_studio.py render --preset glass-ring ... --transparent --trim`
- 需要浏览器内多图层材质与打光检视 → `tools/material-viewer/viewer_server.py`
- 需要分层材质方法与版式融合规范 → `references/depth-3d.md`

## 四、命令范式

全部子命令支持 `--schema`（机器可读契约）、`--example`（调用示例）与 `--brief`（紧凑 JSON；同时透传给对应 Arachne 子命令）。

### 1. `run`：生成 3D 工程与渲染

```bash
python scripts/arachne_bridge.py run \
  --spec '{"object":"holo_card","layers":["front","back"]}' \
  --out-dir assets/3d --timeout 180 --brief
# 等价 arachne 调用：
# arachne studio run --spec <spec.json> --out-dir assets/3d --brief
```

- `--spec` 可传 JSON 文件路径或 JSON 字符串（字符串会落为临时 spec 文件并在结束后清理）。
- 成功回执：`ok: true`，含 `pngs`、`exrs`、`arcd`、`revision` 与原始 `receipt`。
- `--dry-run` 只返回计划命令，不执行。
- 未安装：退出码 `2`，`{"ok":false,"error":"ARACHNE_NOT_INSTALLED","fallback":true,...}`。

### 2. `material`：带乐观锁的材质参数修订

```bash
python scripts/arachne_bridge.py material \
  --project assets/3d/card.arcd --target front \
  --set foil=gold --set holo=0.6 \
  --if-revision 3 --out assets/3d/front.png --brief
# 等价 arachne 调用：
# arachne material set --project card.arcd --target front --set foil=gold --set holo=0.6 --if-revision 3 --out front.png --brief
```

- `--if-revision` 透传为 `--if-revision N`；当 CLI 返回退出码 `4` 或回执 `error=REVISION_CONFLICT` 时，桥接器返回**退出码 4** 且 `error: "REVISION_CONFLICT"`，带 `expected` / `actual`，调用方应重新 `probe`/读取最新 revision 后再试。
- 其他非零退出码原样透传，并附 `stderr`/`stdout` 尾部与结构化 `receipt`。

### 3. `compare`：多材质变体对比图

```bash
python scripts/arachne_bridge.py compare \
  --project assets/3d/card.arcd --variants holo,foil,matte \
  --out assets/3d/compare.png --brief
# 等价 arachne 调用：
# arachne view --compare-materials --project card.arcd --variants holo,foil,matte --out compare.png --brief
```

成功回执含 `pngs` / `out` / `revision`。`--dry-run` 仅返回计划命令。

## 五、退出码与错误约定

| 退出码 | 含义 |
| :--- | :--- |
| `0` | 成功（`probe` 即使未安装也返回 0，以 `available:false` 表达） |
| `2` | `ARACHNE_NOT_INSTALLED`、`BAD_SPEC`、`BAD_SET`、参数用法错误 |
| `4` | `REVISION_CONFLICT`（`material` 乐观锁冲突） |
| `124` | `ARACHNE_TIMEOUT`（超过 `--timeout`） |
| 其他 | 透传 Arachne 子进程退出码，`error` 取回执错误码或 `ARACHNE_CLI_ERROR` |

## 六、落地检查清单

1. 先 `probe --brief` 确认 `available`；未安装直接走降级路线，不要阻断平面交付。
2. 生成后把 Arachne 的 `pngs` 贴入 Artboard 版式，并记录 `arcd` 与 `revision` 便于复现。
3. 修改材质必带 `--if-revision`，收到退出码 `4` 时重新读取 revision，不盲目重试覆盖。
4. 任何情况下都不把 Arachne 源码或二进制拷入 Artboard 仓库。
