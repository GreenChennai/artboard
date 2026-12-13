# artboard 2.2 矢量交付手册

> 从同一份 HTML 按格式分别导出（Kiln DOM 路线与交付核验需本机浏览器）。
> **触发规则：正常 artboard 流水线没有这一步——仅当用户明确要求“工程文件 / 矢量文件 / SVG / EPS / AI 可编辑”时才运行**（一键入口 `scripts/ai_export.py`）。
> 绘制侧（几何构成 / 图标语言 / 插画语言）见 `vector-drawing.md`；本册专注导出与交付质量。

## 0. 快速上手

```bash
# 一键:项目目录 → SVG + PDF(默认产物)
python scripts/ai_export.py <项目目录>

# 只出所选的三种格式
python scripts/ai_export.py <项目目录> --eps --ai --pptx

# 双面 A4：一个 AI 文件内两个画板（按参数顺序排列）
python scripts/ai_export.py --source front/index.html --source back/index.html --width 794 --height 1123 --ai

# 对照参考 PNG，未达到 97 分直接失败
python scripts/ai_export.py poster --ai --reference poster.png --similarity 97

# 细粒度控制(指定输出目录与格式清单)
python scripts/to_vector.py --source <项目>/src --outdir <项目>/export --formats svg,pdf,eps
```

引擎优先级：环境变量 `ARTBOARD_KILN_CLI` > 本机 `kiln_cli_exe` > 自动发现（可用 `python scripts/configure.py detect` 查看）。

两种入口均先暂存并核验产物后再发布。未指定格式时默认导出 SVG 与 PDF，指定时仅导出所选项；多源模式仅支持 `--ai`（按页核对画布与正文）。传入 `--reference` 时会用 `ai_fidelity.py` 将 PDF/AI 首页与同尺寸 PNG 比对，未达阈值则中止替换；其余页可用 `ai_fidelity.py --page <索引>` 逐页复查。

### Kiln 0.16 矢量路线（`dom-v2` 默认启用）

- Kiln 0.16 起，`--vector auto`（默认）导出 **PDF / AI 已自动走 `dom-v2`**，无需额外传参；如需显式对比或回退旧路线，传 `--vector dom` 即可（仅作用于 PDF/AI）。单文件示例：`python scripts/export.py --source poster.html --output poster.ai --width 1080 --height 1440`；批量或多画板使用 `ai_export.py` 同理。
- `dom` 保留为显式兼容路线；`dom-v2` 失败不会静默退回打印版。普通 SVG 输出为矢量，局部 mask/filter 可转透明图；背景滤镜、复杂字体和混合效果需检查告警与渲染对照。
- 使用本地 TTF 时，方圆体中文标题用 `font-weight: 200` 至 `700`，圆角用 `font-variation-settings: 'BEVL' 70`；灵动体只排拉丁文字与数字。Kiln 的本地静态服务针对已确认有异常 STAT 记录的方圆体版本，仅在内存中修正字体响应；直接打开 HTML、内联 data URL 或其他服务器不经过此修正。出现字体加载告警时同步核对实际渲染字形。
- 顶层 `data-layer` 指定共享图层，`data-group` 指定组件名；AI 采用 PDF 兼容流，最终交付前建议在 Illustrator 中复核图层分组、字体与可编辑性。

## 1. 格式能力矩阵（以实际文件为准）

| 格式 | 文本 | 图层 | 中文 | 适用 |
|---|---|---|---|---|
| SVG | 真文本 `<text>`/`<tspan>` | 分组 | ✅ | 网页/设计工具复用 |
| PDF | 真文本(CIDFontType2/Identity-H) | OCG | ✅ 可选中复制 | 打印/交付 |
| Ai | 同 PDF(PDF 兼容流,ADR-0008) | **背景 / 内容两层** | ✅ | Illustrator 打开；多源为多画板 |
| EPS | Latin 真文本;中文轮廓 | 无 | 轮廓化 | 老印厂 |
| PPTX | 真文本 shape | shape 树 | ✅ | 汇报/二次编辑 |

已知边界:中文在 EPS 中仍可能轮廓化(不可改字);可编辑交付请使用 AI/PDF，
AI 路线保留 CID 真文本、避免 Type3/逐元素剪切蒙版；`@property` 数字滚动为静态终值。

## 2. 文本保真与验收

- PDF/AI 保留 CID 真文本，交付前建议在 Illustrator 或目标软件中复核字体、图层与混合效果。
- EPS 中文可能转曲，文本渲染核验需配置 `ARTBOARD_GS` 指向 Ghostscript；含位图或外部背景图时优先使用 AI/PDF。

## 3. 逆向重维护(kiln-cli import)

外部矢量稿(设计师交付的 PDF/AI/SVG)→ 规范化 HTML:

```bash
Kiln-noGUI-CLI.exe import --source poster.pdf --output <项目目录>   # PDF/AI:需 pdfium.dll(PDFIUM_DLL 指定)
Kiln-noGUI-CLI.exe import --source poster.svg --output <项目目录>   # SVG:纯 Rust(usvg),零外部依赖
```

- 产出 index.html + styles/main.css(绝对定位规范化形态)+ assets/
- 文本可编辑(提取真实字符串,不转曲);路径/图像分别映射
- PDF v1 边界:pdfium 对象取色未暴露(统一近似色);路径以盒近似
- SVG v1 边界:矩形/圆角矩形(半径反推)/圆/椭圆/文本/嵌入位图逐对象
  精确映射;其余自由路径以包围盒矩形近似并给警告;渐变取中点色;
  filter/mask/clipPath 跳过

## 4. 矢量安全清单(原生矢量直出五条禁令)

以下 CSS 原语在 Kiln **原生矢量直出**(SVG / EPS / 旧 `--vector dom`)下无法忠实转矢量(要么丢弃要么脏色),
**目标产物含 SVG / EPS 或旧 `--vector dom` 时,源 HTML 应避免**(位图双车道与 PDF/AI 默认 `dom-v2` 路线均已支持或按需透明栅格化):

① 硬切透明渐变(`linear-gradient` 带 transparent 端点)——矢量端变实色,渐变断裂
② mix-blend-mode —— PDF/EPS 无对应混合语义,整层脏色
③ 渐变字(background-clip:text)——文字退回纯色
④ conic-gradient —— 解析为降级填充
⑤ alpha 渐变 stop 压圆角 —— 圆角外溢出杂边

## 5. 验收清单

- [ ] SVG 在浏览器/设计工具打开,文字可选中、中文无豆腐块
- [ ] PDF 文本可选中复制(中文逐字正确)
- [ ] .ai 在 Illustrator 打开不报错（无未知阴影/图像结构提示）、图层仅「背景/内容」
- [ ] 文本以单个 Text 对象保存，可整句编辑，不逐字断裂、不强制转曲
- [ ] 双面输入导出为单个 `.ai`，页数/画板数为 2
- [ ] AI 栅格化回 PNG 与参考图相似度 ≥ 97（运行 `scripts/ai_fidelity.py`）
- [ ] 与 PNG 导出视觉一致(排版无漂移)

## 本册用到的脚本

| 脚本 | 何时用 | 一行示例 |
|---|---|---|
| `ai_export.py` | 矢量/工程文件导出 | `python scripts/ai_export.py <项目>/src --svg` |
| `to_vector.py` | 指定格式清单的兼容入口 | `python scripts/to_vector.py --help` |
| `ai_fidelity.py` | 矢量保真对拍 | `python scripts/ai_fidelity.py --help` |

> 参数的权威说明在脚本自身 `--help`(不在此复制);全量索引见 `docs/scripts.md`。
