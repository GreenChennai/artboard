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

## 二、分工

| 阶段 | 负责方 | 产物 |
| :--- | :--- | :--- |
| 版式、字体、平面合成、海报/封面/长图 | Artboard（HTML → `quick_render.py` / `export.py`） | 2D 成品 PNG/JPG/PDF/SVG |
| 原生 3D 材质建模、材质参数调整、多材质对比渲染 | Arachne CLI（`studio run` / `material set` / `view --compare-materials`） | `pngs[]`、`exrs[]`、`arcd` 工程、`revision` |
| 桥接、参数校验、回执归一化、降级与错误透传 | `scripts/arachne_bridge.py` | 单行 JSON 回执 |
| 轻量 3D 兜底 | `scripts/three_studio.py`、`tools/material-viewer/`、`references/depth-3d.md` | 离线透明底 3D PNG / Web 材质预览 |

原则：Arachne 负责它擅长的 3D 材质工程（`.arcd`），Artboard 负责把其输出的 PNG/EXR 贴入平面版式并完成最终交付；两边通过文件与 CLI 回执交接，不共享进程内状态。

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
