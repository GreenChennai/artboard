# 图片复刻协议(1:1 复刻 / 参考风格)

> 目标:用户丢来一张参考图,产出**布局、配色、字体气质、文案逐字还原**的 HTML 海报,
> 并通过「原图 vs 复刻图」分区比对自检。视觉识别优先级见 materials.md(Agent 视觉优先)。
>
> **核心纪律:每个颜色和度量都必须追溯到测量。**裸眼估的 hex、感觉出来的间距,一律不写进 CSS。
> 色彩靠采样证据,布局靠网格标注——这是复刻不失真的唯一保障(方法论致谢 super-prototyping)。
>
> **为什么必须"测量而非记忆"**:模型独自回忆"一张好看的图长什么样"时,会**均值回归**到
> 它见过最多的那种设计 —— 结果就是 Inter/sans 当标题 + indigo 强调色(反味清单第 1 条)。
> 复刻/换风格任务里,**每一个值都必须从参考图上量出来**(采样取色、标坐标、数栏宽),
> 不许"我记得这类风格大概是这样"。这也是 `references/guardrails.md §5.1` 第一条罪状的根因。

---

## Step R0 · 备料(参考图落盘 + 缩放比)

- 参考图复制进项目 `ref/reference.png`——**全程别丢**,后面裁切素材、比对都要用原图。
- 算一次缩放比 `K = 目标画布宽 ÷ 参考图宽`:参考图上量到的所有数值 ×K = 写进 CSS 的值。
- 用高度交叉验一次 K(宽高比对不上 → 参考图可能被裁过,先跟用户确认)。

## Step R1 · 读图拆解(先看后量,量必有据)

用自身视觉能力(或 vision_mode=local 时的本地 VQA/OCR)拆解,写成拆解笔记 `ref/notes.md`。

### R1a 网格先行:先命名,再测量

```bash
python scripts/inspect_ref.py grid ref/reference.png -o ref/grid.png --pitch 100
```

- Read 网格图,**先给每个分区命名**(「顶部主标区 / 中部产品区 / 底部条款区…」),
  再用网格坐标描述每区的位置与占比(如"标题区:x 0–1080,y 0–260,占高 18%");
- **没挂上名字的坐标不许进笔记**——盲量出来的数字没有归属,写进 CSS 就是瞎猜;
- 间距/行距/内边距/圆角全部从同一网格标注读出,记参考图坐标,R3 时统一 ×K。
- 小图把 `--pitch` 调小(50);量细部(某按钮的内边距)可对局部再出一张网格图。

### R1b 分区普查:tokens 必须带证据

对每个命名分区单独跑一次普查,按对象类型取对应输出:

```bash
python scripts/inspect_ref.py census ref/reference.png --box x0,y0,x1,y1
```

| 对象 | 看哪个输出 | 原因 |
|---|---|---|
| 底色/卡片/大面积色块 | **flat fills** 首条 | 与四邻全等的像素才是真填充,抗锯齿边不算 |
| 徽章/圆点/logo 底/小色块 | **all pixels** 首条(必要时缩小 box 只留核心) | 太小没有"内部",flat 会是空 |
| 文字颜色 | **ink core**(最暗 5% 均值) | 文字区的众数色是它的背景,不是文字色 |
| 渐变 | flat 为空即信号 | 分区两端各普查一次取两端点 |

1px 分隔线/发丝线:直接取色永远取不到 100% 覆盖(缩放采样下全覆盖不了)。
用 `bbox` 在线所在位置扫一条窄带;若反解出的线色与两侧底色差 ≤2,**这里就没有分隔线,别画蛇添足**。

- **产出:tokens 表写入 `ref/notes.md`,每行 = 色值 + 用途 + 采样位置 + 证据。**
- **没有证据的 token 不许写进 CSS。**

### R1c 字体判定:无把握不点名

- 按字体库两级筛查出 ≤2 候选,渲染对比字形(同一句话、同一字号);
- 前两名难分高下 → 笔记写气质结论(「黑体/特粗/微斜/圆角末端」),选最近似款;
- 交付时注明「字体为近似匹配」,不冒充原字体。

### R1 其余拆解项

1. **画布**:宽高比(量像素比例)→ 匹配尺寸预设(xhs/kv/…)。
2. **版式骨架**:分区数、每区位置占比、网格还是自由布局、视觉动线(Z/C/中轴)。
3. **逐字文案**:所有可见文字**逐字抄录**(OCR 环节;不确定的字标 ▲待确认)。
4. **装饰语言**:贴纸/线框/编号徽章/照片处理方式/噪点纹理…

## Step R2 · 素材:真实世界资产替代协议(Real-World Asset Substitution)

- **参考图只取版式 / 节奏 / 坐标 / 色值 / 文案;受版权保护的摄影默认不直接裁用**。
  只有用户明确确认参考图自有或已获授权时,才可按测得 bbox 裁切并登记:
  ```bash
  python scripts/inspect_ref.py crop ref/reference.png --box x0,y0,x1,y1 -o img/photo-01.png
  ```
  写入 `img/crops.json`(`{"photo-01": [x0,y0,x1,y1]}`,参考图坐标系),交付时标注授权确认。
- **默认替身顺位(不得跳级)**:
  1. **自有素材 / 已授权照片 / AI 独立主体素材 / `three_studio.py` 真 3D 资产** → 多角度裁切、换色、镜像、倾角变体;
  2. **缺次要道具(麦克风、喇叭等)** → 用已有素材局部裁切、贴纸/符号/小字标/笔触/几何装饰替代;
  3. **素材缺口严重** → 留白重构:减元素、放大大标题与版骨。
- **【硬】严禁用 HTML/CSS/inline SVG 手绘人物、乐器、写实雕塑或空间装置**;缺道具宁可替代或留白,不退回 SVG 硬画。
- **【硬】多卡人物阵容不得同图原样重复**:如 5 张演出阵容相框,不得把同一张扁平黑白照原样贴满;须改变裁切框、水平镜像、`--tilt` / `--popout-top`、相框类型与姓名胶带区分,并在交付说明标注「素材复用为资产受限下的已知妥协」。
- **intake 先出缺口表**:按「参考图道具/角色清单 vs 现有资产清单」列出补图或替身方案,模板与验收口径见 `references/compositing-and-tactile-craft.md` §五;不要等排版时临时绕。
- 参考**字**不许描:文字必须用真字体排,或展示型短标题走 `glyph_art.py` 生成(见 R3a);不做图片字。
- 品牌 logo:占位框 + 备注,不伪造(版权)。

## Step R3 · tokens 契约 + 构建

- `scaffold.py` 建项目(尺寸按 R1 匹配的预设)。
- **先写 `:root` 设计 tokens**(R1b 表 ×K 后的值)——它是后续所有分区的对照契约,
  每个色值/圆角/间距都能反查回 notes.md 的一行证据;
- 再写 HTML:分区结构(按 R1a 命名)→ tokens → 字体 → 逐字文案 → 装饰。
- 特效从 effects/title-fx 取配方;参考图有噪声/纸纹等质感别漏。

### R3a · V2.2.3 工艺工具接入(完整配方见 `references/compositing-and-tactile-craft.md`)

复刻里凡遇**复杂视觉、印刷肌理、照片后期、非规整艺术字**,一律走下列工具;它们产出的都是位图/矢量图层,由 HTML/CSS 排版合成,**严禁退回纯 HTML/SVG 硬画**:

| 需求 | 工具 | 一行示例 |
|---|---|---|
| 感知渐变底 / 深空 mesh / 辉光 / 软光束 | `gradient_engine.py` | `python scripts/gradient_engine.py generate --shape mesh --space oklch --dither --format png --width 640 --height 1600 --out src/img/bg_mesh.png` |
| 真 3D 主视觉 / 底座 / 3D 挤出字 | `three_studio.py` | `python scripts/three_studio.py render --preset piano-stage --lighting volumetric-stage --transparent --scale 2 --out src/img/stage.png` |
| 非规整艺术字(拼贴 / 贴纸 / 半调 / 弧形挤出 / 轮廓拆解) | `glyph_art.py` | `python scripts/glyph_art.py sticker --font source-han-sans --text "关于*音乐节*" --border 15 --border-color "#FFFFFF" --out src/img/sticker.png` |
| 撕纸 / 揉皱纸 / 复印颗粒 / 干刷 / 胶带 / 手绘抖动框 | `procedural_fx.py` | `python scripts/procedural_fx.py riso-grain --style dust --color "#FFFFFF" --density 0.42 --width 640 --height 1600 --out src/img/grain.png` |
| 照片 / 3D 底图多 ROI 像素后期 | `roi_shader.py` | `python scripts/roi_shader.py multi-roi --in src/img/main.jpg --rois rois.json --out src/img/main_roi.png` |
| 破框人像 / 模切贴纸 / 纯色偏移剪影 | `popout_compose.py` | `python scripts/popout_compose.py frame-popout --in src/img/singer.jpg --out src/img/frame.png --frame polaroid --tilt -4 --popout-top 0.28` |

- **占位先算**:PNG 艺术字/贴纸/3D 资产入版前按 `naturalHeight / naturalWidth × cssWidth` 推算实际占位高度;含全角标点 `「」` 的标题按 `字数 × fontSize + (n-1) × letterSpacing ≤ 可用宽` 校验,避免折行与装饰叠字。
- **底纹压淡与白点下限**:正文下面的报纸/微字底纹对比度 ≤18% / opacity ≤0.45;白纸揉皱 multiply 保留白点下限,不得把纸压成脏灰。
- **多屏纯图长图**:必须单张通高画板 `640×(1600×N)` 一次渲染,再整张导出均分切屏(当前可用 `polish_slice.py <full.png> --viewport-h 1600` 或 `imageops.py slice --max-height 1600 --overlap 0`;导出器支持 `--slice-vertical N` 时直接用),切缝上下各留 ≥40px 安全区;不要拆成多个独立 HTML。
- 完整分层配方(赛博多 ROI / 朋克撕纸 Zine / Y2K 混合媒介 / 暗场体积光 3D)与失败边界见 `references/compositing-and-tactile-craft.md`。

## Step R4 · 分区数字比对(复刻模式专属)

```bash
python scripts/compare.py ref/reference.png export/o.png -o compare.png            # 整图并排
python scripts/compare.py ref/reference.png export/o.png --region 0,0,1,0.25 -o compare-top.png   # 局部放大
```

- Read 并排图,**逐分区**核对:位置/占比、文案逐字、色值、字体气质、装饰件、动线;
  脚本输出 ΔRGB 均值——哪个区数字大先修哪个,两轮比对的数字变化就是修复进度的证据。
- **差异争议 → 回 R1 重新测量那个分区(拿证据),不是直接对 CSS 打补丁**。
  猜着改 CSS 是在错误答案上叠猜。
- **改了必须重导出再比对——没重导出的修正不算修正。**
- 偏差处理:布局偏差 >5% 或文案有误 → 必修;气质偏差 → 修一轮;细节纹理 → 列为已知差异。
- **导出后 6 项视觉硬查(必须 Read 成品 PNG)**:①标题无意外折行/切碎 ②贴纸/花体/矢量线不压正文 ③文字不越出卡片边框 ④底纹压淡不吃字 ⑤多屏接缝连续 ⑥渐变透明边无硬矩形框。ΔRGB 会被复印颗粒/褶皱抬高,仅作辅助,不能替代 Read 目检;清单细节见 `references/compositing-and-tactile-craft.md` §四。
- 比对上限 2 轮(同自检闭环);交付时附 compare.png 给用户自查。

## Step R5 · 归档交付

- 项目内保留三件套:`ref/reference.png`(原图)、`ref/notes.md`(拆解+tokens 证据)、
  `img/crops.json`(裁切登记)——换风格重做(C 模式)时直接复用。
- 交付说明列出:字体近似项、▲待确认文案、已知差异清单、素材来源/替身与复用说明(含授权确认)。

## 忠实度约定

- **默认高保真复刻**(本文档全部规则即为此设计)。
- 用户明说「可以改良/参考风格就行」→ 结构与层级跟随参考,配色字体可按用户品牌替换,
  R1b 普查仍要做(量出原图用色才知道往哪个方向换)。
- 参考图分辨率太低导致文字不可辨:逐字抄录改为「按上下文推断」并在交付时列出推断清单。

## 多车道分流(v2.1;V2.2.3 扩工艺车道):先判断每一块该用哪条路

| 画面成分 | 车道 | 工具 |
|---|---|---|
| 文字、网格、色块、数据、图标 | **Token 车道**:量数 → `:root` tokens → HTML/CSS | `ref_card.py measure` + `design_kit.py tokens` |
| 无字主视觉、插画、次要道具 | **生图 / 3D 车道**:反推提示词 → AI 生图,或真 3D 渲染 | `references/prompt-reverse.md` + `gen_image.py` / `three_studio.py render` |
| 氛围底、印刷肌理、照片后期 | **程序化工艺车道**:渐变/颗粒/撕纸/ROI 着色 | `gradient_engine.py` + `procedural_fx.py` + `roi_shader.py` |
| 用户给的真实产品/人物照片 | **素材车道**:抠图 → 调色融版 → 破框/剪影 | `cutout.py` + `imageops.py match-tone` + `popout_compose.py` |
| 展示型复杂标题字 | **艺术字车道**:非规整字形生成 | `glyph_art.py` |

一张参考图通常多车道并用:版骨走 Token、画魂走生图/3D、肌理走程序化、实物走素材、大字走 `glyph_art.py`。**任何车道都不得退回纯 HTML/SVG 手绘人物、乐器或写实雕塑**。交付前 `ref_card.py compare ref.png out.png --out board.png` 并排验收。

## 本册用到的脚本

| 脚本 | 何时用 | 一行示例 |
|---|---|---|
| `inspect_ref.py` | 参考图分区测量;仅在用户确认自有/授权时按 bbox 裁切 | `python scripts/inspect_ref.py census <参考图>` |
| `compare.py` | 复刻并排/分区比对 | `python scripts/compare.py <原> <复刻> --region …` |
| `gradient_engine.py` | 感知渐变底、径向辉光、软光束 PNG/SVG/CSS | `python scripts/gradient_engine.py generate --shape mesh --space oklch --dither --format png --width 640 --height 1600 --out bg.png` |
| `three_studio.py` | 真 3D 主视觉/底座/3D 挤出字透明 PNG 或离线嵌入 | `python scripts/three_studio.py render --preset piano-stage --lighting volumetric-stage --transparent --out stage.png` |
| `glyph_art.py` | 非规整艺术字:`ransom` / `sticker` / `halftone-word` / `arch-extrude` / `stroke-split` | `python scripts/glyph_art.py sticker --font source-han-sans --text "关于*音乐节*" --border 15 --border-color "#FFFFFF" --out sticker.png` |
| `procedural_fx.py` | 撕纸、揉皱纸、孔版颗粒、干刷、胶带、手绘抖动框 | `python scripts/procedural_fx.py riso-grain --style dust --color "#FFFFFF" --density 0.42 --out grain.png` |
| `roi_shader.py` | 照片/3D 底图多 ROI 像素着色(`apply` / `multi-roi`) | `python scripts/roi_shader.py multi-roi --in main.jpg --rois rois.json --out main_roi.png` |
| `popout_compose.py` | 破框人像(`frame-popout`)与模切贴纸/偏移剪影(`die-cut`) | `python scripts/popout_compose.py die-cut --in model.jpg --out cutout.png --border-width 28 --offset-shadow "#FF2E93,14,10"` |
| `export_fallback.py` | 主导出不可用时的兜底 PNG/JPG 导出;多屏切分见 `compositing-and-tactile-craft.md` | `python scripts/export_fallback.py --source src --output export/full.png --width 640 --height 3200` |

> 参数的权威说明在脚本自身 `--help`(不在此复制);全量索引见 `docs/scripts.md`。
