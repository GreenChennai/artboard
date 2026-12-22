# Artboard V2.3.0 — 权威 PCCS 二次元配色体系 (ACG Color System)

> 适用版本：Artboard 2.3.0 产品线，V2.3.1 / ART-CORE-R3 起作为 `scripts/acg_color.py`、`scripts/title_forge.py` v4 与 `scripts/vector_ornaments.py` v4 的共享色彩权威。
> 证据标记沿用 `references/acg-decorative-design-system.md`：`[观察]` 案例目检、`[实测]` 程序化抽样/审计输出、`[设计判断]` 可被新证据推翻的参数取舍。
> 参考图集位置：`D:/Github/readme/案例/案例一`–`案例四`（每案 4 张，2026-12-19 用户提供）。参考图只用于色彩/构图研究，不复制其像素、水印、角色或素材。

## 1. 为什么 v3 会暗沉发灰（根因与硬约束）

`[观察 + 设计判断]` 旧 `title_forge.py` v3 的 `<feDiffuseLighting elevation="46">` 与 `<feComposite operator="arithmetic" k1="1.10" k2="0" k3="0" k4="0"/>` 把字面先乘以光照系数：平区约为 0.72，斜面和笔画下缘跌到 0.15–0.30，鲜亮糖果粉、奶油金、冰蓝因此变成灰炭泥色；贴纸白边在 `pathops.union` 轮廓上的 `stroke-width` 又直接使用了 em 值而非 canvas 像素，导致白刀模几乎消失；窄画布还裁掉了最右字符。

V4 起以下规则是**硬约束**，不是审美建议：

1. **禁止乘法压暗**：不得用 `k2=0,k3=0,k4=0` 的 `feDiffuseLighting` 或任何黑/灰叠加压暗字面；光照只能以 `k2=1, k3>0` 的加法白色高光存在（`data-lighting="additive-highlight-only"`）。
2. **彩影替黑灰**：投影、立体挤出、内阴影必须携带明确色相（色相偏移到邻近暖色或冷紫/莓红/矢车菊蓝）；不得用 `#000000`、纯灰 `#808080` 或低彩度暗色做标题主影。
3. **高明度字面**：主标字面由顶沿近白高光 → 中段高饱和清透主题色 → 底沿邻近亮色/反光色组成；像素审计平均 CIELAB `L* ≥ 68` 才算健康，`L* < 58` 或脏灰像素占比 >25% 直接 FAIL。
4. **高调背景也要边缘反差**：浅色主题的字面允许高明度（低 face/bg 对比），但必须有宽白贴纸外刀模 + 高饱和深彩描边（`outline` 对 `bg` 的 WCAG ≥ 2.4、APCA 绝对值 ≥ 28，建议 ≥3.0 / 40）；深底主题则字面自身必须足够明亮（`L*` 平均 85+）。

## 2. PCCS 12 色调框架与明度/彩度基线

`[设计判断]` PCCS（Practical Color Co-ordinate System）以「色调 = 明度 × 彩度」组织色彩感知。二次元商业物料常用以下 12 色调（本项目以 CIELAB 近似分桶，见 `acg_color.classify_tone`）：

| 色调 | 明度/彩度特征 | 二次元用途 | 本项目例子 |
|---|---|---|---|
| Pale | 高 L、低 C，粉彩奶感 | 大面积留白底、皮肤/云朵底 | `#FFF5F3`、`#FFD6E1` |
| Light | 高明度、中低 C | 次级色块、柔和阴影 | `#FFB9CD`、`#B8E8FA` |
| Bright | 高明度、中高 C | 通透主标中段、星灵光 | `#FF8EAF`、`#79D2F2` |
| Vivid | 中高 L、最高 C | 10% 聚焦点缀、描边/星芒 | `#E8315B`、`#FF6F98` |
| Strong | 中 L、高 C | 角色服饰结构、副标 | `#E16577`、`#B55374` |
| Deep | 低 L、中高 C | 夜空底、立体挤出远端 | `#1B1850`、`#2A206A` |
| Dark | 低 L、低中 C | 仅限深底，不作为字面/阴影脏色 | `#27333D`（只作分析记录，不入选） |

- **60-30-10 面积法则**：60% 澄澈基底（Pale/Light 底、奶油白留白）+ 30% 角色与构图结构色（主题主色/次色、服饰与结构带）+ 10% 高纯聚焦点缀色（Vivid 描边、星芒、金扣、奖品标）。案例四按主题指定为 **65% / 25% / 10%**，校验容差见 §5。
- **高明度优先**：在 v3 中 `#FF5C86` 这类 L≈60 的色直接铺满字面会显暗；V4 把同色相提升到 `face_mid`（L≈70–86）并以 `face_top`/`face_low` 夹住，保留色相识别同时抬高亮度。
- **彩影色相偏移**：亮面偏暖（白/奶油/香槟金），暗面偏冷（莓红/紫罗兰/矢车菊蓝/靛青）；同一物体的亮暗面通过色相偏移而非加黑来区分，避免「灰泥感」。

## 3. 参考案例程序化色彩抽样 `[实测]`

抽样方法：`case_color_sampling.json`（ART_CORE_R3 证据目录）中对案例一至四原图分别取 150×200 缩略逐像素 CIELAB，排除 L<4 与 L>97.5 后做 k-means（k=9, 18 iter），另按 8 个色相桶取高彩度 3.5 分位中位色。原始文件：`D:/Github/readme/案例/案例{一,二,三,四}/*.jpg`，产物只存数值和 `reference_cases_contact.jpg` 缩略联系表（不进入交付素材）。

| 案例 | 主导浅色（占比） | 主导高彩/深色 | 色相桶代表色 | 校准判断 |
|---|---|---|---|---|
| 案例一 樱桃茶会 | `#F9E6E6` (17%, Pale L92.7)、`#E9D1D3` (13%) | `#E16577` (11%, Strong L58.6 C51.9)、`#EFB5BA` (9%, Light L79.1) | 粉红 `#E64159`、暖金 `#E4AA56`、天蓝 `#91D3F7` | 奶白/草莓奶基底 + 樱桃红高纯点缀；阴影用覆盆子梅红，不用原图黑色卡框 |
| 案例二 星杖魔法 | `#F5E9EC` (30%, Pale L93.4)、`#E5C6D1` (23%) | `#F488A5` (10%, Strong L69.2 C44.4)、`#B55374` (5%)、`#BBE6EB` (5%, Pale L88.5) | 蜜桃粉 `#EC6D9B`、水青 `#67FAF9`、莓紫 `#DF6DB0`、莓紫深 `#584FA7` | 高调蜜桃粉底，薄荷青仅作斜切结构对比，避免大面积荧光绿淹没主体 |
| 案例三 双星夜航 | 暗底主导：`#584462` (20%, Dark L32.0)、`#3A3E53` (17%, Dark L26.7) | `#7AE6E5` (7%, Light L85.2 C32.7)、`#A5A9D8` (6%) | 冰蓝 `#44D1FA`、薄荷 `#71F4E8`、粉紫 `#FFA5F0`、淡紫 `#909BFA` | 深靛紫大块留暗，标题必须用冰白/粉紫/薄荷高明度发光跳出；避免照搬原图灰暗底噪 |
| 案例四 晴空结绳 | `#F5EEEC` (26%, Pale L94.5)、`#E6DCD6` (20%)、`#CEEDF5` (10%) | `#9BDEF3` (7%, Pale L84.8)、`#F9C1BF` (9%, Pale L83.1) | 晴空蓝 `#04BEFD`、浅青 `#91ECFF`、珊瑚 `#FE9B9A`、莓粉 `#6BC184` | 奶油白 + 晴空浅蓝 65%，草莓粉/柔紫 25%；彩影用清澈矢车菊蓝与樱花玫瑰粉 |

> 采样中的深灰（如 `#594646`、`#27333D`）只作为案例原图背景/边框噪声记录，**不进入**本项目主题色；V4 的 `pccs_*` 主题以抽样浅色与高彩强调色校准，保证所有色槽有明确色相。

## 4. 四套权威 PCCS 色盘（`scripts/acg_color.py: PCCS_PALETTES`）

每套色盘同时定义：60-30-10 角色色（审计用）、字面五段色 `face_top/face_mid/face_vivid/face_low/face_accent`、干扰与挤出彩槽、深彩描边 `outline`、彩影 `shadow`、发色和谐策略 `hair`。

| 主题 key | 案例/基调 | Base 60%（或65%） | Structure 30%（或25%） | Accent 10% | 字面梯度（顶→中→亮底） | 彩影/描边/挤出 | 发色和谐策略 |
|---|---|---|---|---|---|---|---|
| `pccs_cherry_tea` | 一 · Sweet Pale + Vivid Red Accent | `#FFF5F3` `#FFF9F1` `#FFD6E1` | `#FF6F95` `#FF8EAF` `#58B57A` | `#E8315B` `#F4C56B` `#FFFFFF` | `#FFF8FA` → `#FF8EAF` → `#FF6F98` → `#FFB9CD` | shadow `#D44870` / outline `#E83A62` / extrude `#D83A6A`→`#B92C5C` | 蓝紫发 `#8D8BFF` 与玫瑰粉/长春花紫邻近，香槟金与薄荷叶绿作分裂互补平衡 |
| `pccs_peach_mint` | 二 · High-Key Peach-Pink × Mint-Teal Pop | `#FFF7F3` `#FFFBF4` `#FFD9E3` | `#FF7FA5` `#FFB0C6` `#27B5A5` `#6FDBCB` | `#FFD585` `#9E437F` `#FFFFFF` | `#FFF9F6` → `#FF9AB8` → `#FF739E` → `#FFC5D8` | shadow `#D65C88` / outline `#2B9D92` / extrude `#2A9C91`→`#1E7D75` | 薄荷青与蓝紫发邻近呼应，蜜桃粉作暖色分裂互补；青绿只做结构色（≤15%） |
| `pccs_astral_violet` | 三 · Deep Indigo-Violet × Luminous Mint & Lilac Glow | `#1B1850` `#2A206A` `#33287C` | `#A798FF` `#79EFE7` `#C9B4FF` `#FFA6E5` | `#FFDD8E` `#FFFFFF` `#A6EFF6` | `#FFFFFF` → `#D9C8FF` → `#A6EFF6` → `#D3FAF3` | shadow `#33287C` / outline `#8F84FF` / extrude `#5A48C8`→`#4335A2` | 深靛紫与蓝紫发同族融版，冰蓝/薄荷提亮，暖星金与粉紫作互补跳色 |
| `pccs_sky_ribbon` | 四 · Airy Cream-White × Sky-Blue & Sakura-Pink | `#FFFBF6` `#FFFDF9` `#F4EFFF` | `#69C9EE` `#B8E8FA` `#FFD9E1` `#FFAEC3` | `#FFFFFF` `#F7D592` `#FF8FAE` | `#FFFFFF` → `#B8E8FA` → `#79D2F2` → `#FFDAE5` | shadow `#5B9FE0` / outline `#2F8FC8` / extrude `#4A9FD6`→`#327FB8` | 65% 奶油白/晴空留白衬托蓝紫发；草莓奶昔粉呼应暖肤色，柔紫过渡；矢车菊蓝+樱花粉双彩影 |

通用潮流/商业盘（同文件 `COMMERCIAL_PALETTES`）：`citrus_pop`（柑橘汽水）、`garden_checker`（花园茶会）、`retro_america`（复古汽水）、`pixel_arcade`（像素街机）、`neon_y2k`（Y2K 液态铬）、`matcha_milk`（抹茶牛乳）。兼容别名：`cherry_tea → pccs_cherry_tea`、`astral_night → pccs_astral_violet`、`candy_pop → pccs_peach_mint`、`y2k_chrome → pccs_sky_ribbon`。

## 5. 对比度门禁与自动化体检

### 5.1 色彩体检 API

```python
from scripts import acg_color as ac  # 或 sys.path.insert(0, "scripts"); import acg_color as ac

res = ac.audit_title_luminance_and_contrast("title.png", "#FFF5F3")
print(res["grade"], res["metrics"]["mean_L"], res["metrics"]["gray_mud_ratio"])
pal = ac.audit_palette_harmony("pccs_cherry_tea")   # 或直接传 flat palette dict / PCCS theme dict
```

CLI：

```bash
python scripts/acg_color.py --list-presets
python scripts/acg_color.py --audit-all
python scripts/acg_color.py --audit-palette pccs_peach_mint
python scripts/acg_color.py --audit-title artwork/title_face.png --bg "#FFF7F3"
```

### 5.2 `audit_title_luminance_and_contrast(png_path, bg_hex)` 指标与判定

- 掩码优先级：透明 alpha 通道（渲染字面层透明 PNG 最准确）→ 显式 `bg_hex` 色键 → 图角中位色键。
- 计算：CIELAB `mean_L / median_L / p10_L / p90_L`、`mean_chroma`、`high_saturation_ratio`（`C* ≥ 28`）、`bright_ratio`（`L* ≥ 75`）、`gray_mud_ratio`（`L*<72 且 C*<14` 的低彩灰泥像素占比）、`dark_mud_ratio`（`L*<45 且 C*<22`）、`delta_L`、WCAG 对比度、APCA 风格 Lc（带符号，深底亮字为负极性，报告取绝对值比较）。
- **FAIL 条件**（任一命中）：`mean_L < 58`、`gray_mud_ratio > 0.25`、或字面与底色 `WCAG < 1.35 且 |APCA| < 18 且 |ΔL| < 12`。
- **健康（healthy）条件**：未 FAIL、`mean_L ≥ 68`、`gray_mud_ratio ≤ 0.12`。浅色标题允许 `PASS_WITH_WARN`（提示依赖描边/白边保证显示对比），但只要 `outline`/贴纸边满足门禁即视为健康可用。

### 5.3 `audit_palette_harmony(palette)` 判定

1. 色值全部为合法 `#RRGGBB`；60-30-10 比例和为 100，base ∈ [55,70]、structure ∈ [20,35]、accent ∈ [8,15]（覆盖 `pccs_sky_ribbon` 的 65/25/10）。
2. 浅底主题 base 平均 `L* ≥ 78`；深底主题 base 平均 `L* ≤ 52` 且平均彩度 `≥ 8`（拒绝灰夜空）。
3. structure 平均 `C* ≥ 18`；accent 最大 `C* ≥ 26`；任何 `L*<72 且 C*<16` 的结构/点缀色直接报脏灰错误。
4. `shadow` 若存在于 flat palette，`C* < 10 且 L* < 75` 判为失败（彩影替黑灰）。
5. 字面 `face_mid/face_vivid/face_low` 平均 `L* ≥ 68`。
6. 描边 `outline` 对 `bg`：WCAG ≥ 2.4 且 `|APCA| ≥ 28`；低于 3.0 / 40 仅提示（依赖宽白贴纸边）。
7. 发色 `hair` 彩度 `≥ 18`，深底主题中与背景 `ΔE ≥ 10`；`hair_strategy` 必须在主题元数据中落盘。

### 5.4 文字对比度应用口径

- 正文/副标/按钮文字：WCAG AA `≥ 4.5:1`（大字号正文可 3:1），APCA 目标 `|Lc| ≥ 60`（display ≥45）。
- 装饰主标：优先 **WCAG ≥ 3.0** 或 **|APCA| ≥ 45**；高调浅底主题中 face 中段本身偏亮，此时由「白贴纸外刀模 + 高饱和描边层」承担边缘对比（palette 审计强制 outline/bg 门禁）。深底主题（`pccs_astral_violet` / `pixel_arcade`）必须字面自身高亮度，且 `edge`/`face` 对比与底色 `|APCA| ≥ 45`。

## 6. 与 `title_forge.py` v4 / `vector_ornaments.py` 的衔接

- `title_forge.py`：`THEME_PRESETS` 在模块加载时合并 `acg_color.all_theme_palettes()`；`_style_palette` 保留旧 5 套 legacy 主题的派生兜底（缺 `face_*` 时由 `_ensure_art_tokens` 推导），新主题直接携带完整字面/彩影/挤出槽。`_mesh_base_stops` 仅使用 `face_top / face_mid / face_vivid / face_low / highlight / glow`，不再把 `ink/deep` 放进字面渐变中段；`_bevel_filter` 只做加法白色高光（`k1=0,k2=1,k3>0`），`data-lighting="additive-highlight-only"`。
- `vector_ornaments.py`：`THEME_PRESETS` 同样合并 `acg_color` 色盘；新增/升级的 `flowing_ribbon`、`silk_bow_svg`、`gingham_checker_stage`、`halftone_fade`、`lace_scallop_frame`、`star_orbit_ring` 全部读取主题色槽，切换 `pccs_*` 即整组联动，不写死单色。
- 与蓝紫发角色同版的推荐组合：茶会 → `pccs_cherry_tea`；星杖魔法 → `pccs_peach_mint`；双星夜航 → `pccs_astral_violet`；晴空结绳 → `pccs_sky_ribbon`。如角色立绘占比 ≥55%，标题与边框颜色不抢角色主色：用互补/分裂互补只留在 10% 点缀与 outline/彩影，60% 基底保持无彩倾向的奶白/粉白/夜空蓝紫。
- 素材分工与配色一致：复杂角色/精致插画道具交付**原生 2K 透明 PNG**（干净白边 + 柔和彩色投影），严禁再经 `vtracer` 强转导致脏涂抹；丝带/蝴蝶结/格纹/半调/蕾丝/星环等精密结构与图形语言交 `vector_ornaments.py` 纯 SVG，颜色全部读上述色盘。

## 7. 自动复核与证据索引

- 4 套 PCCS 色盘审计：`python scripts/acg_color.py --audit-all`（ART_CORE_R3 实测 4/4 PASS，`pccs_audit.json`）。
- 案例抽样：`ART_CORE_R3/case_color_sampling.json`、`ART_CORE_R3/review_sheets/reference_cases_contact.jpg`。
- 标题 v4 指标：`ART_CORE_R3/metrics.json`、`ART_CORE_R3/after_v4/`、`ART_CORE_R3/review_sheets/title_v4_showcase.jpg`。
- 结构件实拍：`ART_CORE_R3/review_sheets/svg_structures_and_pccs.jpg`。

## 8. R5 补充：防偏心印刷红线与印刷安全配色（ART-CORE-R5）

### 8.1 【永久红线】马口铁吧唧 / 圆形徽章防偏心印刷
- **严禁**在圆形吧唧/徽章设计稿中使用**紧贴裁切边缘的同心圆边框、等宽环形装饰圈、严格同心环形文字框或绝对水平垂直居中对称的几何框**。
- **工艺原因**：实际徽章冲压包边存在 **±1.5–2.5mm 不可避免的物理机械套准偏差**；画稿一旦含同心圆框，哪怕仅偏 1mm 在实物上都会 100% 肉眼显歪（一边宽一边窄），造成「屏幕很精致、实物全翻车」。
- **正确设计范式**：**满出血无边界氛围底（渐变、斜纹、半调网点、散射星尘自然铺满至含 3–5mm 出血外沿）+ 破框/微动态偏心人物特写 + 局部非对称装饰（如单侧短弧星轨 / 右下角斜向主标 / 角落丝带结）**；即使物理包边偏移 2mm，成品依然平衡美观。

### 8.2 印刷配色执行口径
- **满出血氛围底**：60% 基底色（Pale/Light 渐变或满版半调）必须延伸至裁切线外 **3–5mm 出血**，不得在距边缘 2–3mm 内压细线、细环或小字；色彩由中心向边缘自然满铺无硬边。
- **非对称焦点**：10% Vivid 强调色锚定偏心主视觉（人物特写/斜向主标/角落丝带结），不依赖同心对称几何；主标与装饰可用 30% 结构色呼应，但禁止用深色细圈把画稿「框死」。
- **装饰色相纪律（R5 新增）**：星芒/珍珠/菱形/小爱心等微装饰的描边只允许无描边或取自自身填充主色的**同色相微深 18%–25%**（`_darken_same_hue(c, 0.22)`），线宽 ≤0.6–0.8px、透明度 0.40–0.55；禁止跨色相深品红/深紫粗描边。
- **深底像素主题**（`pixel_arcade` 等）：像素字内孔洞 / 笔内空隙直接透出深底形成高清晰负形，不得用外轮廓色填充；高光只用加法白/主题亮色阶梯，不压暗底色。
- 该红线与设计系统 `references/acg-decorative-design-system.md` §10.7 同步，并由 `tests/test_v231_art_core_r5.py` 断言守护。
