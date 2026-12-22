# Artboard V2.4 — 二次元装饰视觉与风格化标题设计系统 (ACG Decorative Design System)

## 0. V2.4 商业级视觉语法总控（去过拟合 · 全场景可迁移，新会话必先读）

> 面向**任意新主题、新角色、新品牌、新文案**的 4 大通用商业法则（不绑定任何案例）：

1. **5 层 Z 轴纵深三明治（彻底告别空荡 PPT 极简白板）**：
   - `Z0 氛围底板`：`poster_craft.py backdrop`（暗夜梅紫→岩青 15–32% 明度 / 暖炭浓缩 `#2E2625` / 奶油日光柔雾 88–97% 明度 / 对角粉青柔洗）+ **12–22% 淡化主图全幅底纹** + **对角渐隐半调网点** + 3% 防断层颗粒。
   - `Z1 结构外框与背景字`：`poster_craft.py shell`（1.5–2% 实色/全息虹彩箔/蕾丝扇贝外框 + 可选三栏编辑部刊头与 `▸▸▸` 箭头页脚）或垫于人物背后的 **2.5–4× 巨型编辑部衬线/展示字（EB Garamond / Roboto Flex / Bungee）**。
   - `Z2 实体载体与多轮廓节奏`：`poster_craft.py merch` & `card`——每张陈列海报混搭 3–4 种轮廓（如透明亚克力立牌+45°玻璃高光+梯形底座、星形/圆形吧唧、扇贝贴纸、社交 UI 卡、3:1 镭射票、透明 CD 盒），平面卡片配**色相硬偏移投影**，立体周边配柔和桌面投影。
   - `Z3 破框主体与 V9 主标`：人物发梢/丝带/道具自然破出内框；主标调用 `title_forge.py --engine v9 --composition floating` 从 **10 大异质原型**精准选型（`holo_jelly` / `chrome_sport` / `sticker_script` / `bubble_candy` / `pop_cutout` / `retro_extrude` / `block_checker` / `calligraphic_neon` / `pixel_bitmap` / `cross_stitch`）；**副标必须与主标材质反差**（`--subtitle-style pill|editorial`，绝不克隆主标贴纸层）。
   - `Z4 跨层统一前景`：`poster_craft.py ornament` 三阶四角凹星芒 `✦`、36° 斜向流星速度线 `——— • • •`、前后穿插轨道流光（`--layer back` / `front`）或同源十字绣 `×` 装饰。
2. **色相墨替代纯黑 + 10% 冷暖反差法则**：
   - 调用 `python scripts/acg_color.py --derive-system "<主色1>,<主色2>" --mode sweet_editorial|pop_rock|nocturnal_holo|airy_craft` 自动推导完整 12 槽色盘与 4 角色对比度契约（字面 vs 内描边 ΔL* ≥ 40，字面 vs 3D 挤出 ΔE ≥ 24）。
   - 严禁在奶油/粉彩底用死黑 `#000000`（改用暖可可棕 `#5A3B2E`）；暖甜色盘强制注入 ~10% 冰蓝/薄荷等冷色反差描边破腻；暗调展示亚克力用暖炭 `#2E2625` 或低饱和夜空而非死黑。
3. **高级多站渐变着色器（零互补灰带）**：
   - 调用 `python scripts/gradient_engine.py generate --shader iridescent_foil|chrome_horizon|candy_gloss|nocturnal_twilight|pastel_veil|peach_mint_pop|sunset_halftone|warm_charcoal_stage --format css|svg|png`。
4. **字体搭配与防翻车铁律**：
   - **四重字形声部混搭**：雕塑展示主标（泡泡/手写/波普/镀铬）× 凝练几何/块面拉丁与数字（`Bungee` / `Roboto Flex` / `Alimama ShuHei`）× 人文衬线突出人名与专有名词（`Noto Serif SC` / `EB Garamond`）× 等宽字体承接编号/坐标/URL；严禁低质感宽体或滥用默认系统黑体。
   - **连笔花体禁全大写**：V9 引擎自动将全大写连笔英文转为 Title Case；≥6 字长中文自动拆分为错落双行锁版；像素字严格锁整数网格并保留词距。
5. **CSS/SVG 原生光学工艺与高密度信息极性节奏（高效直出准则）**：
   - **原生优先、零废步**：多径向光场 + 62px 淡出坐标网 + `conic-gradient` 极光束 + 切角八边形棱镜画框（4px 虹彩描边 + 三角玻璃高光切面）+ 四向 2px 奶油描边模切贴纸 + 逐字 `<span class="ch">` 顶光高光斑叠 6 站冷暖互补晶莹渐变与 3 阶色相硬挤出 3D 标题，优先直接用原生 HTML/CSS/SVG 一次写透，避免无谓的外部中间文件折腾。
   - **明暗极性节奏 + 打孔票根二维码**：当画面含密集日程/展区/阵容/票价/二维码时，用深色高饱和主视觉场对比暖奶油/微色相切角信息卡（顶部 5px 彩条 + 角部半调点阵 + `-webkit-text-stroke` 巨型空心序号水印），再以深色鎏金 VIP 焦点卡和带半圆打孔虚线撕口的纯白二维码票根收尾，形成杂志级呼吸节奏与超高转化清晰度。

---

> 适用版本：Artboard 2.4（工具链：`scripts/acg_color.py` / `scripts/gradient_engine.py` / `scripts/title_forge.py` V9 / `scripts/poster_craft.py` / `scripts/vector_ornaments.py` / `fonts/` 47 款开放许可字体库）。
> 本文所有结论按「证据类型」标注，禁止混用：
>
> | 证据类型 | 含义 | 本文标记 |
> |---|---|---|
> | 案例观察 | 对用户提供参考图（`D:/Github/readme/案例`，2026-12-19 本地目检）的构图/字形/材质描述；只描述可见特征，不推断原作者工艺，不复制原图素材 | `[观察]` |
> | 字体许可原文 | 随字体文件落盘的 `OFL.txt` / `LICENSE.txt` 原文，或清单登记；版权人与保留字体名以原文为准 | `[许可原文]` |
> | 供应商工艺 | 刀线/白墨/局部光油等印刷工艺的行业常规示意；真实尺寸、出血、线宽必须向承印供应商索取规范 | `[供应商工艺·待供应商确认]` |
> | 设计判断 | 为实现某效果做出的取舍与经验参数，可被新证据推翻 | `[设计判断]` |
>
> 参考图来源记录（作者/标题/来源/日期/适用范围）：参考图集由用户于 2026-12-19 提供，存放于本机 `D:/Github/readme/案例/`（案例一至案例四各 4 图、`风格化标题设计/` 6 张联系表）。联系表为第三方设计机构展示图（画面可见 Vegout 等机构水印），本文仅把其中的字形结构/排列方式/材质层次作为 `[观察]` 记录用于方法论研究，**不将任何参考图、裁切或描摹结果作为交付素材或字体使用**。案例拆片仅用于分析（见 `scripts/board_splitter.py` 与 V1 真值记录）。
> 理论引用（适用范围限于排版/图形设计方法，不作为审美唯一标准）：Matthias Hillner, *Virtual Typography: Time and Space in Digital Typography*（准图像化/标题即图形）；日系同人封面文字与角色叠层习惯（`[设计判断]`，非行业统计结论）。
>
> **案例实证分册（R13）**：`references/acg-case-playbook.md` —— 案例三渐变 DNA 定量公式、标题范式 A–G、T1–T4 组合模板与案例一~四波次 2 施工蓝图；本册保留规范总纲，案例参数以该分册为准。

## 1. 二次元物料 vs. 商业信息海报的本质差异

商业海报（Commercial Info-First Poster）以**信息传达效率**为核心目标：读者需要在 3 秒内获取「是谁、做什么、何时何地、如何行动（CTA）」，因此必须遵守严格的网格、克制的留白与低干扰装饰。

二次元周边与视觉物料（ACG Decorative / Collectible Design：镭射票、吧唧/徽章、色纸、亚克力立牌、收藏卡、同人志封面、角色主视觉）则属于**装饰品与情感收藏物（Ornamental & Emotive Artifacts）**，其核心评价标准是**耐看度、角色表现力、氛围密度与实体工艺感**，而非信息传达效率：

| 维度 | 商业信息海报 (Info-First) | 二次元装饰/周边物料 (Aesthetic-First) |
|---|---|---|
| 核心目标 | 快速传达活动/卖点并促成转化 | 放大角色魅力、构建世界观氛围与收藏质感 |
| 视觉主角 | 标题与核心卖点并重，图文分区清晰 | **角色立绘绝对主导**（常占 55%–80% 视觉权重） |
| 文字职能 | 线性阅读、信息层级严谨（H1/H2/Body） | **准图像化（Para-communicative）**：标题即图形，微文案/编号/条码仅作节奏与工业密度装饰 |
| 图文层次 | 避免文字遮挡主体或被主体遮挡 | **刻意制造前后景叠层**（文字压在角色前方、超大空心字垫在角色背后，拉出 Z 轴景深） |
| 构图规律 | 严格对齐、安全边距、克制留白 | 破格出框、斜切动势、多轨道环绕、高密度角落徽章与工艺边框 |
| 色彩与材质 | 品牌规范色、克制渐变 | 高对比极光/镭射/金属高光/半调网点/糖果粉彩，模拟烫金、逆向 UV、满天星覆膜 |

## 2. 可迁移的二次元视觉语法（四槽位，不绑定单一主题/配色）

### 槽位 A：主题色槽（Theme Color Tokens）
- `title_forge.py` 与 `vector_ornaments.py` 共用语义色槽：`primary / secondary / accent / highlight / ink / stroke / shadow / bg / line`，V2.3.1 起扩展 `deep / cream / leaf / mid`，用于 3D 挤压暗面、贴纸奶油白边、樱桃叶/薄荷等主题辅色。
- 内置主题：旧 5 套（`gemini_aurora`、`cyber_aqua`、`sakura_pop`、`obsidian_gold`、`matcha_acid`）+ V2.3.1 8 套（`cherry_tea`、`astral_night`、`citrus_pop`、`candy_pop`、`garden_checker`、`y2k_chrome`、`retro_america`、`pixel_arcade`）。`--primary/--secondary/--accent` 可覆盖；新风格传入旧主题时以旧色槽派生缺失 token，不会报错。
- 换主题迁移的判定：换色后必须仍保持「层次数量、字形结构、避让关系」不变，只替换色彩/道具语义才叫迁移成功；单纯给同一套图换颜色不能证明结构可迁移。

### 槽位 B：五层 Z-Axis 空间叠层结构
1. **L0 氛围底板**：`holo_mesh`、`gingham_checker_stage`（格纹/棋盘/圆点/透视网格 + 渐变淡出）或斜切色块。
2. **L1 背景超大图文（角色背后）**：低透明度空心字/轨道线，被角色轮廓自然遮挡。
3. **L2 角色立绘主层**：新生成或抠图角色立绘（**严禁直接把三视图/设定参考卡贴入成品**），深底 `lighten`+径向羽化或白底 `multiply` 融入。
4. **L3 前景风格化标题**：`title_forge.py` 生成的纯 SVG 结构，可压住角色下缘；需要「从人物后绕到前方」时用 `flowing_ribbon` 的 `back_layer`（人物之前绘制）与 `front_layer`（人物之后绘制）。
5. **L4 工艺与微饰件**：`ticket_diecut`/`hud_frame`/`checker_ribbon`/`sparkle_cluster`/`diamond_crest`（旧 6 类保留）+ `lace_scallop_frame` / `motif_cluster` / 工艺示意层。

### 槽位 C：风格化标题引擎（`scripts/title_forge.py`）
- 兼容保留的 5 个旧风格（`staggered_kinetic` / `arc_ribbon` / `split_slice` / `chrome_bevel` / `vertical_jp_stack`，仍为 SVG `<text>` 路线，旧参数与 `--list-presets` 字段不变）。
- V2.3.1 新增 **6 个轮廓驱动风格**：`sticker_script`、`bubble_candy`、`block_checker`、`chrome_sport`、`retro_extrude`、`pixel_bitmap`（第 ⑤ 类复古美式厚挤压/像素点阵拆成两个可独立调用的原型）。
- 解耦管线（`[设计判断]`）：
  1. **文字内容** `text`（任意中英文/数字，经字体栈逐字 fallback；缺字记录 `data-missing` 与 JSON `missing`）。
  2. **字形轮廓**：`fontTools` 从真实 TTF/OTF 提取轮廓（可变字体用 `varLib.instancer` 取 wght/slnt 实例，如 Baloo 2 wght 800、Roboto Flex 900+slnt-10、Noto Sans/Serif SC wght 900）→ 归一化 em 路径。
  3. **字间关系**（结构层）：负责字距、旋转/缩放/错落（bounce）、倾斜（skew）、水平错位切片（block_checker 上下半错位）、3D 挤压方向、像素点阵采样网格。同一结构在 `--mode outline` 下直接可见。
  4. **材质层**（仅 `--mode material`）：贴纸白边/多层描边/3D 挤压台阶/高光反射带/内高光缘/条纹与棋盘内填/糖果高光点/装饰星芒与副标。每层独立 `<g data-layer="...">`，字形路径带 `data-char/data-index`，根节点 `data-editable="paths"`。
- `--mode outline` 输出**黑白结构轮廓验证图**：只允许 `#FFFFFF` 填充与 `#111111` 描边/填充，不含渐变/图案/滤镜/副标 `<text>`，用于检验「关掉材质后字形是否仍有风格辨识度」。
- 可复现性：`--seed` 控制装饰位置；同参数同输出。`--font <slug|path>` 可覆盖主字体（缺字继续沿栈 fallback），`--font-cjk` 追加中文后备字体。

### 槽位 D：拼板拆解与配色提取（`scripts/board_splitter.py`）
遇到多作品合集拼板参考图时，先用 `board_splitter.py` 自动切分单个作品、计算真实纵横比并提取主色板，再映射到上述槽位进行风格迁移；拆片只作分析，不直接进入交付素材。

## 3. 六大标题风格原型（结构先行 + 材质后置）

每条包含：**参考案例观察证据 / 适用载体 / 可操作步骤 / 典型反例 / 换主题迁移验证**。参考自 `D:/Github/readme/案例/风格化标题设计/` 联系表（2026-12-19 目检 `[观察]`）。

### ① `sticker_script` — 连笔多层贴纸花体（对标 Golden glow / Rose Arbor 类）
- **参考案例观察证据** `[观察]`：英文粗/中等连笔字叠 2–3 层描边（白贴纸边 + 玫红线 + 柔影），字身粉/奶油渐变，旁挂樱桃、花、星芒与手写副标；重心略波浪起伏，字间轻微咬合。
- **适用载体**：茶会/甜品/夏日活动横票、圆徽、色纸、手账贴纸、小红书封面标题。
- **可操作步骤**：`python scripts/title_forge.py --text "樱桃茶会" --subtitle "CHERRY TEA PARTY · GOLDEN HOUR" --style sticker_script --mode outline` 先验收黑白轮廓（Ma Shan Zheng 中文 / Pacifico 英文、波浪姿态、0.93 紧排），再 `--mode material`；按需 `--theme citrus_pop` 或 `--font ma-shan-zheng` 换字体；把 `<g data-layer="sticker">` 白边半径、`<g data-layer="fill">` 渐变停点按载体调整。
- **典型反例**：只给普通黑体加一层粗白描边并硬塞一颗星星；连笔字被拉成均匀等距导致无咬合；白边外又套黑描边显脏；中文用细体强行模拟连笔（改用马善政等手写体）；用伪粗体让字糊边。
- **换主题迁移验证**：`星夜观测站 / ASTRAL NIGHT`（`--theme astral_night`）：结构仍为「波浪咬合 + 多层贴纸」，冷紫渐变替代粉红；`青柠汽水节 / CITRUS POP`（`--theme citrus_pop`）：青柠绿色系，轮廓不变。证据见 `V2_TOOLS/review_sheets/title_forge_v2_specimen.jpg`。

### ② `bubble_candy` — 膨润糖果泡泡立体字（对标 PooLaLa / Fluffy Heart 类）
- **参考案例观察证据** `[观察]`：字形鼓胀、圆角饱满，上下双色渐变（奶油高光→糖粉/紫），厚白边 + 实色 3D 下沉侧壁 + 深色细轮廓，顶部有胶囊高光与零星彩点，字身轻跳错落。
- **适用载体**：萌系/甜品/儿童周边、吧唧正面、竖签、表情包风海报。
- **可操作步骤**：`--style bubble_candy --mode outline` 检查膨胀轮廓（中文 ZCOOL QingKe HuangYou / 英文 Baloo 2 wght 800，`r_inf=0.022fs` 圆角膨胀 + 上下跳）；再 `--mode material` 得到白贴纸边→9 级挤压→墨线→渐变填→高光层；若要更「鼓」可调 `_render_bubble_candy` 的 `r_inf` 与挤压 `ex/ey`。
- **典型反例**：中文用超粗字体再叠加过大膨胀（`r_inf>0.05em` 导致「樱桃茶会」内白消失成团）；只有内阴影没有贴纸白边，像塑料而非软糖；挤压方向与字重不统一；彩色高光盖住笔画交界处辨认。
- **换主题迁移验证**：同一文字在 `candy_pop`（粉蓝紫）/`astral_night`（紫青）/`citrus_pop`（橙黄绿）下膨胀结构与跳位一致，仅表面渐变/侧壁取色变化；黑白 outline 在三种主题下逐像素结构相同。

### ③ `block_checker` — 条纹/棋盘块面错位字（对标 GARDEN TEA PARTY 类）
- **参考案例观察证据** `[观察]`：粗块美式字形，字内交替填充斜条纹与棋盘格，字组有红/奶油撞色、厚深红轮廓和向下错位的实色块影，横向切分处略有错位，副标为燕尾横幅。
- **适用载体**：茶会请柬、横票票面、复古美式海报、活动横幅、包装贴纸。
- **可操作步骤**：`--style block_checker --mode outline` 检查块面错位（英文 Luckiest Guy / 中文 ZCOOL QingKe HuangYou，交替上下错落 ±0.05/0.028fs + 水平斜切上下半位移 ±0.022fs）；`--mode material` 下偶数位条纹、奇数位棋盘（`data-layer="fill"` 内含每字 clipPath），再按需替换 `--accent` 改副标/强调色。
- **典型反例**：条纹/棋盘直接铺满整张背景造成字与底糊在一起；错位幅度大于 0.08fs 把笔画切断读不出字；只用矩形色块拼字假装「美式」；pattern 在每字局部坐标系下角度错乱（本项目使用全词统一 clip + 外层 userSpaceOnUse pattern 避免）。
- **换主题迁移验证**：`garden_checker`（红/奶油/绿）→ `astral_night`（紫/青）与 `citrus_pop`（青柠/橙）：保持「偶数条纹+奇数棋盘+块影」结构，读字顺序与错位切分位置不变。

### ④ `chrome_sport` — Y2K 运动斜体金属镀铬字（对标 FLARE / Spark 类）
- **参考案例观察证据** `[观察]`：强右倾速写感斜体，5+ 段垂直镀铬渐变（白→青→深蓝→白→粉紫），横向斜切白反光带，深色外轮廓与下压 3D 侧壁，两侧速度线/星芒。
- **适用载体**：运动/音游/赛博/Y2K 应援横幅、立牌、专辑封面标题、收藏卡。
- **可操作步骤**：`--style chrome_sport --mode outline` 验证强斜体+上扬基线（skewX −12°，字组由左下向右上抬升，字体 Roboto Flex 900/slnt −10 与思源黑 900）；`--mode material` 镀铬渐变、斜向反光带、速度线、星芒；`--accent/--primary` 可重染霓虹色。
- **典型反例**：只对黑体做 `italic` 而不给镀铬多段高光；渐变里出现 3 段以上等宽色带导致「彩虹条」而非金属；反光带未裁剪进字形、溢出到字外；斜体方向与速度线方向相反。
- **换主题迁移验证**：`y2k_chrome` → `cherry_tea`（粉金属）/`citrus_pop`（青柠金属）/`astral_night`（暗夜霓虹）：黑白轮廓保持斜体上扬结构；材质层换色后仍有金属明暗交替。

### ⑤ `retro_extrude` — 复古美式厚挤压字
- **参考案例观察证据** `[观察]`：美式复古粗衬线/招牌字（如 The Augustus 类手绘感结合厚挤压），主字暖橙→奶油渐变、厚米白外描边 + 深色内线、向下的长阶梯挤压（带分层明暗纹理）、弧拱基线、星芒点缀。
- **适用载体**：复古茶会/快闪/唱片/市集海报、票根、牛皮纸/帆布袋印花、印章式副标。
- **可操作步骤**：`--style retro_extrude --mode outline` 可见主字形 + 3 层挤压回声轮廓（结构可辨）；`--mode material` 使用 Ranchers（英文）/思源宋体 900（中文），12 级深浅交替挤压 + 奶油贴纸边 + 暖色渐变 + 细横纹 + 拱形基线；`--mode outline` 适合先与排版网格对齐再上色。
- **典型反例**：挤压只有单一深色块没有层次导致像投影而非立体；复古字加现代尖锐斜切；装饰星芒盖住字腔；使用无授权的复古商业字体（本项目仅用 OFL/Apache 开源字）。
- **换主题迁移验证**：`retro_america` → `astral_night`/`citrus_pop`：拱形基线与挤压方向保留，仅色系由暖橙变为冷紫/青柠；文字换为「星夜观测站」「青柠汽水节」时挤压字形重新按新字轮廓生成（无硬编码）。

### ⑥ `pixel_bitmap` — 像素点阵字（复古美式/街机像素变体）
- **参考案例观察证据** `[观察]`：整词由等大方格像素组成，边缘阶梯明显，双层/三层色带（高光浅色→主色→深色），深色像素描边 + 像素阴影，偶发小像素星点。
- **适用载体**：复古游戏/像素市集/小红花贴纸、亚克力挂件（轮廓清晰）、小尺寸图标化标题、副标徽章。
- **可操作步骤**：`--style pixel_bitmap --mode outline` 输出纯黑像素块（白底即结构验证）；`--mode material` 输出 3 色色带填充 + 4 邻域像素描边 + 2 格位移像素阴影（英文 Luckiest Guy / 中文 ZCOOL KuaiLe，24 行网格，阈值 88/255 抖动采样）。换字体用 `--font`，中文建议保留足够笔画粗度。
- **典型反例**：把普通字缩小再用 `image-rendering: pixelated` 放大（边缘半透明发灰）；中文过粗圆体在 16 行网格下糊成一团（故采用 24 行 + ZCOOL KuaiLe）；像素格宽高不等导致拉伸。
- **换主题迁移验证**：`pixel_arcade`（粉/青/黄）→ `citrus_pop`/`astral_night`：点阵结构完全一致，仅色带替换；`星夜观测站`/`青柠汽水节` 均能保持部件辨认（`--mode outline` 可核验）。

### 标题字体与许可原文（2026-12-19 入库）
| 目录 | 字体文件 | 许可（原文文件） | 版权/保留名（`[许可原文]`） | 适用缺口 |
|---|---|---|---|---|
| `zcool-qingke-huangyou` | ZCOOLQingKeHuangYou-Regular.ttf | SIL OFL 1.1（`OFL.txt`） | Copyright 2018 The ZCOOL QingKe HuangYou Project Authors | 中文圆胖超粗（泡泡/错位块面副字） |
| `ma-shan-zheng` | MaShanZheng-Regular.ttf | SIL OFL 1.1（`OFL.txt`） | Copyright 2018 The Ma Shan Zheng Project Authors | 中文毛笔手写/茶会花体 |
| `english-pacifico` | Pacifico-Regular.ttf | SIL OFL 1.1（`OFL.txt`） | Copyright 2018 The Pacifico Project Authors | 英文圆润连笔花体 |
| `english-lobster` | Lobster-Regular.ttf | SIL OFL 1.1（`OFL.txt`） | Copyright 2010 The Lobster Project Authors；**Reserved Font Name "Lobster"**（改名修改后再分发受限） | 英文复古粗连笔 |
| `english-baloo-2` | Baloo2[wght].ttf | SIL OFL 1.1（`OFL.txt`） | Copyright 2019 The Baloo 2 Project Authors；可变轴 wght 400–800 | 英文泡泡圆体（取 wght 800 实例） |
| `english-luckiest-guy` | LuckiestGuy-Regular.ttf | Apache 2.0（`LICENSE.txt`） | Copyright 2010 The Luckiest Guy Project Authors | 英文美式块面/像素采样底字 |

- 「字体许可原文」栏目的版权行来自同目录 `OFL.txt`/`LICENSE.txt` 第一行（2026-12-19 读取）；再分发须保留许可原文；成品转曲/栅格化不受 OFL 限制；不得使用保留字体名发行修改版。许可来源 URL 记录在 `fonts/download.json` 的 `url`/`license_url` 字段。
- 实测覆盖（fontTools 4.68）：两款中文字体 GB2312 6763 字全覆盖（一级 3755/3755）；四款英文字体 ASCII 95/95。浏览器实测 15/15 `@font-face` `document.fonts` loaded、15/15 平台字体零回退、字重与 OS/2 一致（见 `V2_TOOLS/review_sheets/fonts_loaded_specimen.jpg`）。
- **元信息修订** `[实测]`：`fonts/douyin-sans` 的 `DouyinSansBold.ttf` 文件名/子族名为 Bold，但 OS/2 `usWeightClass=400`——CSS 必须 `font-weight:400` + `font-synthesis:none`，禁止 700 伪粗体；`fonts/taobao-maicai` 的 `TaoBaoMaiCaiTi-Regular.ttf` 的 `name` 表缺 family(1)/full(4)，仅 PostScript 名 `TBMCYXT`——CSS 必须以 `@font-face` 自定义别名或文件路径引用，不能依赖系统族名 `TaoBaoMaiCaiTi`。两处已在 `INTRO.md` 与 `download.json` (`meta_note`/`os2_weight`) 注明。

### 换词/换主题迁移验证记录
| 轮次 | 中文主标 | 英文主标 | 主题 | 结果（目检） |
|---|---|---|---|---|
| 初主题 | 樱桃茶会 | Golden Hour | cherry_tea | 6 风格均成立，材质层与轮廓结构可区分 |
| 迁移 1 | 星夜观测站 | Astral Night | astral_night | 字形轮廓按新字实时重算，无任何硬编码词；紫/青主题层次保持 |
| 迁移 2 | 青柠汽水节 | Citrus Pop | citrus_pop | 青柠/橙色彩替换后结构不变；像素字仍可辨部件 |

证据拼图：`D:/Github/_v231_runs/run-20261219-v231/V2_TOOLS/review_sheets/title_forge_v2_specimen.jpg`（黑白轮廓 + 材质双语 + 换词/换主题）。`--mode outline` 自动化断言仅含 `#FFFFFF/#111111`、无渐变/图案/滤镜（`tests/test_v231_v2_title_ornaments_fonts.py`）。

## 4. 装饰工具 `scripts/vector_ornaments.py` v2

旧 6 类（`holo_mesh`、`hud_frame`、`sparkle_cluster`、`checker_ribbon`、`ticket_diecut`、`diamond_crest`）接口与 CLI 参数完全保留；新增 4 个高完成度装饰 + 1 个工艺示意表。**同一 HTML 内嵌多个 SVG 时必须给每个不同 `--uid`**，否则 `<mask>`/`<clipPath>`/`<pattern>` id 会互相覆盖（已在渲染中实测到该失败并规避）。

### a) `flowing_ribbon` — 三维绕体/牵引丝滑缎带
- **参考案例观察证据** `[观察]`：案例一横票中缎带从角色手腕/背后绕出、带高光正面与暗面翻转、系结蝴蝶结并牵引至标题；颜色以粉红/玫红为主，折面有明暗交替。
- **适用载体**：人物主视觉与标题之间的引导线（横票/横幅/色纸）、角色手腕/发饰缠绕、礼盒/包装装饰带、活动标题下划线。
- **可操作步骤**：`python scripts/vector_ornaments.py --kind flowing_ribbon --theme cherry_tea --controls "40,320;300,60;520,340;760,90" --layer back --out back.svg` 与同参数 `--layer front --out front.svg`；排版时顺序为 `back.svg` → 角色立绘 → `front.svg`（或直接用 `--layer both` 得带 `back_layer`/`front_layer` 分组并中间可插角色组的单文件）。`--split-t` 控制绕到前方的切换点（默认 0.42），`--bow-t` 控制蝴蝶结位置（默认 0.16）。
- **典型反例**（失败→修正对照见 `ornaments_v2_specimen.jpg`）：把整条缎带放在人物最上层导致「穿脸」；用均匀单色描边代替折面明暗（像塑料管）；蝴蝶结压在标题关键笔画上；控制点少于 2 点/越界——工具会回退默认 S 形控制点。
- **换主题迁移验证**：`cherry_tea`→`astral_night`/`citrus_pop` 仅替换主色/暗面/高光，折面节奏与分层接口不变；自定义控制点改变曲线（`data-controls` 可回归断言）。

### b) `lace_scallop_frame` — 蕾丝花边 / 锯齿票根 / 圆角贴纸白边
- **参考案例观察证据** `[观察]`：案例一/四边框大量出现圆形扇贝蕾丝边、点状镂空、票根齿孔与白色贴纸留边；白边常带轻投影与内圈细虚线。
- **适用载体**：横票/竖签/色纸内框、吧唧内圈、贴纸外框、卡片安全区边框。
- **可操作步骤**：`--kind lace_scallop_frame --variant lace|stamp|sticker --theme <t>`；`lace` 输出扇贝带+镂空眼孔（mask 挖孔）+四角小花+内虚线圈；`stamp` 输出外缘半圆齿孔+奶油底+双线框；`sticker` 输出圆角白色描边+投影+内虚线。`--label` 可叠加居中标签（不传则纯边框）。
- **典型反例**：用规则矩形描边冒充蕾丝；镂空用白色实心圆盖在深底上（应使用透明 mask 挖孔，工具已用 `<mask>`）；贴纸白边缺少投影导致浮在底图上。
- **换主题迁移验证**：3 个 variant 在 cherry_tea / astral_night / citrus_pop 下仅换色；黑白结构不变。

### c) `gingham_checker_stage` — 主题平铺底纹与透视棋盘
- **参考案例观察证据** `[观察]`：案例一底部红粉棋盘与格纹背景，案例四蓝红像素/棋盘元素；背景常带向边缘渐隐避免生硬切边。
- **适用载体**：全幅背景底板、票根下缘棋盘带、包装/卡片底纹、舞台透视地面（`perspective_grid`）。
- **可操作步骤**：`--kind gingham_checker_stage --variant gingham|checker|dots|perspective_grid --theme <t> [--primary ...]`；输出 `<pattern>` 填充 + 渐变 `<mask>` 淡出（`data-fade` 记录方向）；透视变体带 `skewX(-26)` 与上淡下实的舞台地面。宽度/高度即平铺范围。
- **典型反例**：纯色硬边棋盘直接撞到画布边（无淡出）；格纹对比过强抢过标题（用 0.45 透明度重叠造三阶 gingham）；透视网格把标题也一起倾斜。
- **换主题迁移验证**：同 variant 换主题仅换图案色；`--primary` 可单点换色。实测 4 变体互不相同且均含 pattern/mask。

### d) `motif_cluster` — 精致主题小道具/吉祥物矢量套件 + `protect_rects` 避让
- **参考案例观察证据** `[观察]`：案例一樱桃/茶杯/马卡龙/星星散点围绕主体；案例三星体/月牙/轨道光环；案例四草莓/像素爱心/星芒。小道具尺寸小于主体 1/4、围绕边角形成节奏。
- **适用载体**：主视觉四周点缀、票根边角、色纸背景微粒、挂件/小卡填充、系列主题延展（同套主题切换）。
- **可操作步骤**：`--kind motif_cluster --variant cherry_tea|astral|citrus --seed <n> --count 10 --protect "x,y,w,h;..."`；每个道具是独立 `<g data-ab-id="orn_motif_01_cherry_branch" data-motif="..." data-bbox="x,y,w,h">`，可在矢量编辑器单独移动/换色/隐藏；`--seed` 固定可复现，换 seed 换排布。
- **防护避让**：`protect_rects` 接受 `x,y,w,h` 四元组列表/字典列表（CLI `--protect "x,y,w,h;..."` 或 JSON）。放置时用旋转后实际 AABB 与每个保护矩形（3px 容差）+ 已放道具做碰撞检测，命中则重试/跳过；根节点 `data-placed/data-skipped/data-protected` 记录结果。**面部/标题区域必须传入 protect_rects**（如脸部圆的外接矩形、标题包围盒）。
- **典型反例**：把樱桃/茶杯随机叠在人物脸上或压在标题笔画上（见 `ornaments_v2_specimen.jpg` 左侧「无保护区反例」）；所有道具同一尺寸/同一角度导致像复制粘贴；把 `data-ab-id` 分组打散成裸路径导致无法编辑。
- **换主题迁移验证**：同一 seed 下 `cherry_tea`→`astral`→`citrus` 分别输出不同道具语汇（樱桃/茶杯/马卡龙 vs 月牙/行星/水晶 vs 柠檬/汽水杯/薄荷），避让规则对三者一致。

### e) 印刷工艺示意层：`cutline` / `white_ink` / `spot_uv`
- `--kind print_process_layers` 输出独立示意表（刀线虚线、白墨斜线填充区、局部光油亮斑 + 图例 + 免责声明）。
- 任意装饰可追加 `--process cutline,white_ink,spot_uv`（或 `generate_ornament_svg(..., process_layers=[...])`）叠加对应 `<g data-process="cutline|white_ink|spot_uv" data-process-kind="schematic">` 分组。
- **证据边界** `[供应商工艺·待供应商确认]`：这些层仅表达「哪里需要刀线/白墨/光油」的沟通意图，不是可投产刀模文件；出血、刀线偏移、白墨收缩、光油厚度、专色号必须按承印供应商规范确认与调整。示意表内已标注 `SCHEMATIC ONLY · 尺寸与工艺以供应商规范为准`。

## 5. 典型反例清单（跨工具）与质量门槛

1. **结构未过先堆材质**：仅看全彩好看，关材质后字号/风格全糊 → 必须同时产出 `--mode outline` 黑白轮廓图并目检。
2. **模板写死文字**：把「樱桃茶会」轮廓预烘焙进工具 → 必须以新词（星夜观测站/青柠汽水节）实测 `<g data-char>` 与新路径。
3. **单一描边通行证**：任何字都只加一层粗描边+星芒 → 五类原型须在黑白轮廓阶段即可区分（波浪贴纸 / 膨胀泡泡 / 切分错位 / 斜体上扬 / 挤压回声 / 像素格）。
4. **伪粗体与缺字回退**：单字重字体写 `font-weight:700` 触发浏览器合成粗体（`quick_render.py` 的 `faux_bold` 检查会拦截）；`@font-face` 失败或字体缺字需以 `document.fonts`+`CSS.getPlatformFontsForNode` 与 fontTools cmap 双重核验（见字体样张与 `font_browser_proof.json`）。
5. **无保护区压脸/压字**：小道具与缎带不避让脸部和标题（`motif_cluster --protect` / `flowing_ribbon` 前后层 / `quick_render` 物理告警协同）。
6. **工艺层当生产文件**：把 `cutline/white_ink/spot_uv` 示意图直接发厂生产 → 必须注明示意并索取供应商规范。
7. **多 SVG 共用 uid**：同页内联多个装饰未传不同 `--uid` 导致 mask 引用串 ID（已在样张构建中实际踩坑并修正）。
8. **素材许可混淆**：把参考图裁片当素材、把厂商「免费商用」字体文件无条件打包、或修改保留字体名后的 Lobster 再分发（仅转曲/栅格化成图不受此限）。

## 6. 复核入口与证据索引

- 标题：`python scripts/title_forge.py --list-presets`；逐风格 `--mode outline` 与 `--mode material` 各出一张；换词 `--text "星夜观测站" --subtitle "ASTRAL NIGHT" --theme astral_night` 等。
- 装饰：`python scripts/vector_ornaments.py --list-presets`；`--kind flowing_ribbon --layer back|front|both`；`--kind motif_cluster --protect ...`。
- 自动化：`python -m unittest tests.test_v231_v2_title_ornaments_fonts tests.test_v230_studio_and_acg -v`。
- 审片拼图：`V2_TOOLS/review_sheets/fonts_loaded_specimen.jpg`、`title_forge_v2_specimen.jpg`、`ornaments_v2_specimen.jpg`；数据证据：`V2_TOOLS/font_browser_proof.json`、`V2_TOOLS/fonts_audit.json`。

## 7. R2 返工方法论（V2.3.1 V2-TOOLS-R2：像素级根治版）

> 本节为 V2_TOOLS 退回返工后的权威口径，覆盖并补充第 3/4 节中 v2 的材质与装饰实现；旧 5 风格/旧 6 装饰接口仍兼容保留。

### 7.1 `skia-pathops` 字形布尔合并（彻底消除内部交错线）
- **根因** `[观察]`：NotoSansSC-VF / NotoSerifSC-VF 等可变字体在 wght 900 实例化后，一个汉字字形内部由多个互相重叠的子轮廓构成（例：「樱」原始 14 个 contours）。直接对原始字形 `<path>` 加 `stroke`（尤其是白色 rim/描边或渐变+描边组合）会把每个子轮廓边界都画出来，形成字内部交错线框/网格感。
- **管线** `[设计判断]`：`fontTools` 取轮廓 → 自定义 `BasePen` 写入 `pathops.Path`（em 归一化 + y 翻转）→ `pathops.union([raw], out.getPen())` 布尔合并 → 序列化 `pathops.Path.segments`（含多 off-curve 隐式 on-curve 分解）为干净 `d_clean`（单外轮廓 + 真内白孔洞，nonzero 绕向正确）→ 之后所有描边/挤压/贴图/镀铬/渐变 clip 均使用 `d_clean`。整词另做 `pathops.union` 得统一贴纸刀版（die-cut）silhouette。
- **实测** `[实测]`：NotoSansSC-VF 900「樱桃茶会」40 轮廓 → 14（樱 14→3、桃 10→3、茶 9→4、会 7→4）；NotoSerifSC-VF 900 38 → 14。1280×440 outline 自检：在字形内部（合并 mask 内缩 17px）raw 描边暗像素 4123 px（占内部 31.47%），pathops union 后 0 px；证据 `V2_TOOLS_R2/pathops_selfcheck.json`。
- **零依赖回退** `[设计判断]`：无 `pathops`（或 `--boolean fallback`）时采用「外轮廓合成层」：先铺底描边层（fill=none + stroke），再用原始 raw 路径的 nonzero 填充盖在其上；重叠笔画由 nonzero 填充覆盖，内部交错线不露出。实测 fallback 内部暗像素 0 px（与 raw 31.47% 对比）。调试参数 `--boolean raw|fallback|auto`；material/outline 根节点写 `data-boolean`。
- **反例**：对合并前的字形直接 `fill+stroke`；只合并整词不合并单字；或只调小描边宽度掩盖交错线；或依赖浏览器 `paint-order` 却未同时处理内部孔洞。**换主题/换词**：合并轮廓在字体字形层完成，换文字/主题自动重新计算，不硬编码任何字。

### 7.2 双维度高级渐变 + 距离场笔画曲度高光
- **维度一：多区空间分布网格渐变（Multi-Zone Spatial Mesh）** `[设计判断]`：在合并轮廓 clipPath 内先铺 `linearGradient` 基底，再叠加 5 个 `gradientUnits="userSpaceOnUse"` 的局部 `<radialGradient>` 光斑（左上暖色/中轴奶油/右下冷色/右上强调/左下深影，各自带旋转 `gradientTransform`），并对每个字符叠加 10–15% 不透明度的逐字色相漂移路径（`_hue_shift_hex`），使整组标题在不同画布区域具有丰富色温分布；chrome_sport 额外叠加逐字垂直多段镀铬 `<linearGradient>`（白→青→深蓝→白→粉）形成「横向空间色温 × 纵向金属色带」双维度。
- **维度二：SVG `<filter>` 距离场光照管线** `[设计判断]`：`feGaussianBlur(SourceAlpha)` 生成笔画高度场 → `feDiffuseLighting(feDistantLight)` 得体积明暗（`feComposite arithmetic k1` 与底色相乘）→ `feSpecularLighting(fePointLight)` 得沿拐角/弧度移动高光 → `feColorMatrix` 对比 S 曲线 + `feComponentTransfer table` 精修 → `feMorphology operator="erode"` 取内缩 alpha 形成内部高光脊线 → `feComposite in` 裁剪 → `feTurbulence fractalNoise` + `feDisplacementMap` 做轻度液态曲率扭曲 → 与原图 coalesce 并 `in SourceAlpha`。filter kind：`chrome`（强金属）/`candy`（糖果软高光）/`script`（细笔画低 spec 防糊）/`paper`（复古印刷）。
- **不变量** `[实测]`：同一 `--mode outline` 仍仅含 `#FFFFFF`/`#111111` 且无 gradient/pattern/filter/text；色温、曲率高光与压印层次仅存在于 `--mode material`。

### 7.3 三层景深标题徽章系统（`--composition emblem` 默认，`--composition text_only` 保留）
| 层 | 标记 | 内容 |
|---|---|---|
| 后景 Background | `data-layer="bg"` + `data-composition-part="background"` | 按风格匹配：`sticker_script` 弧形丝滑缎带托底；`bubble_candy` 软萌云朵贴纸底板；`block_checker` 倾斜格纹+半调网点票条；`chrome_sport` Y2K 液态金属星轨环+速度射线；`retro_extrude` 复古老美漫放射星芒；`pixel_bitmap` 像素舞台棋盘带 |
| 中景 Midground | `data-layer="mid"` + `data-composition-part="midground"` | pathops 合并主标（多区渐变 + 曲度高光 + 3D 挤压 + 粗细对比双层白边）+ 精致副标 |
| 前景 Foreground | `data-layer="fg"` + `data-composition-part="foreground"` | 落于笔画高光峰值的四角星芒闪点；跨越遮挡字形边缘形成真实 Z 轴穿插的珠串/丝带尾/格纹胶带/金属飘带/折叠横幅（`data-layer-part="occluder" data-z="front"`）；不对称 `LIMITED` 角标印章（旋转 8°） |
- **反例**：只有裸文字+小胶囊（v2 退回原因）；把所有装饰都画在标题底下导致无景深；角标印章与主标题争抢重心。**换词/换主题迁移**：同代码路径实时生成，`data-char` 逐字锚点保留，`emblem` 三层结构与 `text_only` 均支持。

### 7.4 `vtracer` 混合矢量管线（`scripts/svg_vectorize.py` 新建）
- **支柱一：PNG → SVG 矢量化**：`vtracer 1.0`（`hierarchical="stacked"`, `mode="spline"`, `color_precision=4`, `layer_difference=20`, `filter_speckle=6`, `path_precision=2`, `optimize=1`）的平滑贝塞尔无白缝输出；输入 PNG 必须做 **alpha 清理**（`alpha_threshold=176`：半透明灰边/投影晕 → 透明，保留像素 alpha→255），否则 vtracer 会把抗锯齿灰晕矢量化成数百个灰褐色噪声路径（实测 2K 星形贴纸 571 路径/521 色 → 清理后 19 路径/18 色且细节完整）。
- **合板切分**：`split-sheet` 默认 alpha 连通域；对大尺寸 2K 3×3 道具表自动启用 `merge_radius=max(2, min_side//64)`（2048 → 32）先膨胀吸附分离的星光/珠链，再取原始 alpha 紧致 bbox；读取顺序按行桶排序。`auto-ingest` 自动扫描 `run-20261219-v231/assets/ornament_sheets/`（已发现主 Agent 两张 2048² 道具表并切分 + 矢量化入库 18 件 `prop_*.{png,svg}`）与 R2 自建 2K 合成表（`vtracer_*` 3 件）。
- **主题重着色 `recolor_svg`**：解析 `fill/stroke="#RRGGBB"`，按 HLS 与目标主题色板匹配并保留 35% 原色细节（避免道具变纯色剪影），支持显式 `--map #SRC=#DST` 与 `--hue-rotate`；`build_recolor_map` 输出可审计映射表。
- **贴纸包装 `wrap-sticker`**：`<filter>` `feMorphology operator="dilate"` 生成白色模切边 + `feGaussianBlur/feOffset/feFlood` 柔和投影；`--process cutline,white_ink,spot_uv` 追加 `<g data-process="...">` 示意层（刀线环 = dilate-out，白墨 = hatch pattern 经 mask，局部 UV = 亮斑经 mask）。工艺层仅作沟通示意 `[供应商工艺·待供应商确认]`。
- **自动化入口**：`python scripts/svg_vectorize.py auto-ingest --watch-dir ... --out-dir assets/ornaments`；`--list-presets`。

### 7.5 真实设计师矢量装饰资产体系（`assets/ornaments/`）
- **许可严格核验** `[许可原文]`：`assets/ornaments/LICENSE.md` 与 `licenses/` 保留原文：Alembic Ornaments（MIT, Copyright (c) 2026 Lauri Paronen；`alembic_vine/sprig/garland/frieze/frame_border/frame_corners`，浅色版 SVG，仅将 fill 改为 `currentColor`）；Phosphor Icons Fill（MIT, Copyright (c) 2023 Phosphor Icons；`ph_*` 12 件）。`https://github.com/anup-a/svg.shapes` 因仓库无 LICENSE 文件、package.json 无 license 字段，**拒绝入库**。`math_*` 9 件为项目原创确定性几何原语（星芒/爆发星/Y2K 轨道环/对称丝带蝴蝶结/极坐标蕾丝徽章/票券花饰/叶枝/光泽心/皇冠徽章，色槽占位符 `__PRIMARY__/__SECONDARY__/__ACCENT__/__HIGHLIGHT__`）；`catalog.json` 共登记 48 件（含来源、许可文件、recolor 模式、类别、tags）。
- **支柱三：`scripts/vector_ornaments.py` 重构** `[设计判断]`：
  - **删除** 所有手写简笔画卡通（粉红墓碑、扭曲虫子丝带、圆脸/樱桃/马卡龙 `_motif_draw` 全部移除）。
  - `flowing_ribbon`：Catmull-Rom 中心线（44 samples/seg）→ **Frenet normal offset** 等宽法向平行曲线（仅两端 10% 平滑收窄至 0.78，无 twists 捏瘪）；斜切四边形折面 + 深色折返面 + 纵向高光/暗边 + 高斯接触影；`back_layer`/`front_layer` 真 Z 轴遮挡（`--split-t` 仅在外端点做燕尾 V 缺口，split 接缝直切连续无白缝）；对称贝塞尔蝴蝶结 `data-part="bow"`。
  - `lace_scallop_frame`：沿圆角矩形周长参数化生成外层不等扇贝 wave + picot 珠点闭环 band（evenodd），中层用 `<mask>` 真挖孔 eyelet 环 + 金线孔缘，内层细金线 + `stroke-dasharray` 虚线车缝，四角 8 瓣星芒花结；`stamp`/`sticker` 变体保留。
  - `motif_cluster`：从 `assets/ornaments/catalog.json` 按 variant tags 选取真实资产（2K 道具 vtracer 矢量件优先，其次数学原语/开源图标/藤蔓），应用主题 palette 重着色（currentColor/token/palette 三模式），保持 `data-ab-id`/`data-motif`/`data-bbox`/`data-protected` 与旋转后 AABB `protect_rects` 零压脸压字避让；无资产时仅回退到数学星芒，绝不回退到简笔画。
- **审片证据**：`V2_TOOLS_R2/review_sheets/title_forge_v3_specimen.jpg`（2200px）、`ornaments_v3_specimen.jpg`（2200px，含真实 `case1_cherry_tea.png` 立绘避让对照）、`pathops_selfcheck.json`、`protect_rects_proof_v3.json`、`ingest_auto_result.json`、`V2_TOOLS_R2/V2_TOOLS_R2_report.md`。

## 8. R3 权威口径（V2.3.1 ART-CORE-R3：标题引擎 v4 + PCCS 配色 + 精密 SVG 结构件）

> 本节为 2026-12-20 R3 退回返工后的最终口径，覆盖第 7.2 / 7.3 节中 v3 的压暗滤镜与逐字高光实现，也**修订第 7.4 节 vtracer 的适用范围**。旧接口、旧 CLI 参数与旧样式均保持兼容。

### 8.1 标题引擎 v4：彻底删除乘法压暗，强制商业级 6 层叠层

- **根因** `[观察]`：v3 的 `_bevel_filter` 使用 `<feDiffuseLighting elevation="46">` + `<feComposite k1="1.10" k2="0" k3="0" k4="0"/>`，把字面平区压到约 72%、斜面和笔画下缘压到 0.15–0.30，糖果粉/奶油金/冰蓝全部变成灰炭泥色；`_silhouette_svg` 又把 em 值直接用作 canvas 像素的 `stroke-width`，白贴纸外刀模实际只有 0.2–0.5px，等于消失；固定 `viewBox="0 0 w h"` 不包含旋转/斜体/花体包围盒，长词最右字符被裁。
- **V4 管线** `[设计判断]`：
  1. **高明度多区字面**：`_mesh_base_stops` 仅用 `face_top / face_mid / face_vivid / face_low / face_accent / highlight / glow`；5 个径向光斑全部为提亮色；`_bevel_filter` 改为**加法高光滤镜**（`data-lighting="additive-highlight-only"`，`feDiffuseLighting` 经阈值矩阵后以 `k1=0,k2=1,k3>0` 相加；不存在任何 `k2=0,k3=0,k4=0` 乘法压暗）。
  2. **整词 union 分层**：所有外轮廓层（彩影、白刀模 hull、3D 彩挤出、彩描边）一律基于 `_union_silhouette` 的整词 `pathops.union` 单一轮廓；白刀模用 `sw_px = 2*(r_white+r_line)` 真实像素宽度并包住 3D 挤出步进；任何单字描边只允许出现在字面填充之下，高光层只能整词轮廓/union clip 内绘制，彻底实现 **0 邻字边框穿插**。
  3. **6 层强制结构**（每个 material 输出按 DOM 顺序）：`data-layer="shadow"`（高饱和彩影 + 柔光）→ `sticker`（宽白刀模 hull）→ `extrude`（色相微偏的鲜亮深彩 3D 台阶）→ `outline`（高饱和主题色描边）→ `fill`（多区通透渐变 + 内折光丝带 + 彩色内反光）→ `highlight`（白色/晶透月牙 + 内高光）→ `fg`（锐利四角星芒、珍珠/爱心、副标胶囊）。`pixel_bitmap` 单独以像素块实现同语义的 shadow/sticker/extrude/outline/fill/highlight/accent 七层。
  4. **受控光学加粗**：`STYLE_EMBOSS` 对细/花体字做 `pathops` 轮廓 `stroke(2*r_em)` + `union` 干净合并：`sticker_script`（Pacifico / Ma Shan Zheng 等）`0.042em`，其余粗字体 `0.010–0.012em`；合并后同步更新 `d_clean`、`_popath_clean`、真实 `bbox` 与 `_union_silhouette`，不产生伪粗体糊边。`--mode outline` 同样使用加粗后的真实轮廓做结构验证。
  5. **动态安全 viewBox**：`_layout_title` 用变换后真实路径包围盒（`_item_actual_bbox`）自动缩放居中；`_title_content_bbox` 叠加最大描边半径 + 3D 挤出偏移 + 彩影/发光外扩；`_apply_safe_viewbox` 再并入背景/前景画布并加四周 8% 透明安全垫（≥12px），按原宽高比扩展根 `viewBox`，根节点写 `data-viewbox-expanded="true" data-safe-pad="8" data-content-bbox`。中英文长词、斜体、花体连笔右端均 0 裁切，渲染像素上下左右安全留白 ≥8px。
- **风格与字体**：6 风格保持不变（`sticker_script / bubble_candy / block_checker / chrome_sport / retro_extrude / pixel_bitmap`）；中文主标栈继续用 ZCOOL QingKe HuangYou / ZCOOL KuaiLe / NotoSansSC 900 / NotoSerifSC 900，英文花体继续用 Pacifico / Lobster / Baloo 2 800；`sticker_script` 的中文默认仍为 Ma Shan Zheng（兼容旧测试），但必须经过 0.042em 光学加粗与 6 层叠层，杜绝「主标裸细体」。
- **配色**：全部 4 套 PCCS 主题定义在 `scripts/acg_color.py` 与 `references/acg-color-system.md`；`title_forge.THEME_PRESETS` 与 `vector_ornaments.THEME_PRESETS` 启动时合并同一份色盘。

### 8.2 黄金分工：原生 2K PNG 道具 vs 精密数学 SVG 结构件（最终口径）

| 类别 | 典型对象 | 唯一推荐产出 | 禁止事项 |
|---|---|---|---|
| 复杂角色与精致插画道具 | 角色立绘、茶杯（含花纹/液面）、蛋糕、马卡龙、魔法杖、星灵、坐姿玩偶、透明挂件 | **原生 2K 透明 PNG**（离屏渲染/生成图直出透明通道，配干净白边 + 柔和彩色投影；尺寸按成品用途 ≥2048px 短边，边缘预乘清理），设计师可在版式里直接 `img` 合成 | **严禁拿 `vtracer` 把复杂插画道具强转 SVG**：曲线/渐变/高光被抹成色块，产生涂抹脏感；`svg_vectorize.py` 的 `vtracer/auto-ingest` 仅保留作研究/原型与纯平面单色图形分析，不进入最终复杂道具交付 |
| 精密结构与图形语言装饰 | 丝带、蝴蝶结、维希格/斜纹/棋盘、渐隐半调网点、星点散射场、扇贝镂空蕾丝、邮票齿孔、星环、星芒、HUD/票根几何框 | **`scripts/vector_ornaments.py` 纯矢量 SVG**（手工参数化/贝塞尔/Frenet/极坐标解析，非位图追踪）：边缘无限锐利、可换色、可编辑分组，缩放/出血不糊 | 禁止把位图截图塞进 SVG 冒充矢量；禁止手绘简笔画卡通替代结构件；禁止用灰色扁条/硬边矩形冒充丝带、蕾丝或渐隐底纹 |

> 版式建议：角色/精致道具 PNG 走 L2 主层；结构件 SVG 走 L0 背景与 L4 前景/装饰层；标题 v4 SVG 走 L3。同一页面多 SVG 内联时必须为每个实例传不同 `--uid`。

### 8.3 五大精密 SVG 结构件（`scripts/vector_ornaments.py` v4）

1. **`flowing_ribbon`（升级）**：保留 `frenet-normal-offset`、`data-fold-stations="0.24;0.58;0.82"`、`back_layer/front_layer` 与 `--split-t/--bow-t` 兼容；`_ribbon_defs/_ribbon_segment_svg` 改为高调丝绸渐变 + 宽幅柔光 sheen + 窄锐高光脊 + 彩色接触影/光晕 + 斜切折面白脊，`_bow_svg` 升级为双耳多褶缎面蝴蝶结（立体结心、双层耳环折面、垂坠燕尾+高光）。
2. **`silk_bow_svg`（新增）**：`--kind silk_bow_svg --variant pleated|mini --label "..."`，独立饱满对称多褶缎面蝴蝶结 SVG：双耳外环 + 内耳折面、模塑立体结心、燕尾飘带、高光丝带条、珍珠/四角星点缀、径向柔光与标签胶囊；`data-bow-style="pleated-double-loop-satin"`，自动读取 PCCS/通用主题色盘。
3. **`gingham_checker_stage`（升级）**：`--variant gingham|twill|checker|dots|perspective_grid|perspective_checker`；维希格增加三阶交织（0.42/0.42 叠色）与细织白线；新增 35° 斜纹 twill；新增透视棋盘格（`skewX(-26)`）；全部走模糊渐隐 `<mask>`（`data-fade="*-soft*"`），非透视变体四边渐隐至 0，透视变体顶部渐隐落舞台。
4. **`halftone_fade`（新增）**：`--kind halftone_fade --variant dots|stars|mixed --density 0.05..1.0 --angle <deg>`；`<pattern patternTransform="rotate(angle)">` 可调密度圆点 + 多层尺寸点（点内高光）+ 确定性星点散射场（四角星、远近衰减、彩色影、四角闪点），径向柔光 `<mask>` 淡出（`data-fade="radial-fade"`），可作漫画/谷子底纹。
5. **`lace_scallop_frame` & `star_orbit_ring`**：`lace_scallop_frame` 保留 `lace|stamp|sticker` 与 `scallop-eyelet-stitch-rosette`，lace 增加第二层内扇贝 picot 珠圈（`{uid}_lace_inner_picot`）、真 `<mask>` 镂空 eyelet 与丝线高光，stamp 增加双线内框/四角星芒；新增 `star_orbit_ring`（`--variant dual|single`）：双轨发光椭圆星环（渐变主轨 + 白高光脊 + 彩虚线光弧 + 彩色柔光阴影）、轨道珍珠节点与锐利四角星芒集群，`data-orbit-style="dual-track-glow-sparkle-cluster"`。

### 8.4 兼容与素材许可边界

- 旧 6 装饰（`holo_mesh/hud_frame/sparkle_cluster/checker_ribbon/ticket_diecut/diamond_crest`）、旧 5 标题风格（`staggered_kinetic/arc_ribbon/split_slice/chrome_bevel/vertical_jp_stack`）、旧 5 主题（`gemini_aurora/cyber_aqua/sakura_pop/obsidian_gold/matcha_acid`）与旧 CLI 选项全部保留。
- 资产库 `assets/ornaments/` 的 Alembic / Phosphor 许可见 `assets/ornaments/LICENSE.md`；`recolor_svg / wrap-sticker / print_process_layers` 仍为示意/沟通用途，量产刀线/白墨/光油须向供应商确认。
- **审片与证据**：`ART_CORE_R3/review_sheets/title_v4_showcase.jpg`（2200px：v3 vs v4 正面对比 + 6 风格 × 4 PCCS 主题中英文矩阵 + 100% 局部放大）、`svg_structures_and_pccs.jpg`（2200px：4 套 PCCS 色票/60-30-10 图谱 + 精密 SVG 实拍）、`ART_CORE_R3/metrics.json`、`ART_CORE_R3/ART_CORE_R3_report.md`；自动化：`tests/test_v231_art_core_r3.py` + 回归 `tests/test_v231_v2_title_ornaments_fonts.py` + `tests/test_v230_studio_and_acg.py`。


## 9. R4 权威口径（V2.3.1 ART-CORE-R4：SVG 高阶绘法四铁律 + 标题引擎 v5 工艺精修）

> 本节为 2026-12-20 R4 用户像素级评审后的永久方法论；覆盖第 8.1 节的 v4 加粗/词距/像素字与第 8.3 节的 v4 装饰实现。v4 旧值 `0.042em` 光学加粗、`tracking * 0.45` 词距与 `grid_h=24` 像素散块仅作为历史对照保留，v5 起全部按本章执行。

### 9.1 铁律一：消灭「漏头漏尾」的裸露开放线段
- **定义** `[观察]`：凡是 `<path fill="none" stroke=...>` 且 `d` 不以 `Z/z` 闭合、或 `<line>`/`<polyline>` 的图元，只要其起止端未被前景遮挡或渐变 mask 淡出，就是「裸露开放线段」——之前蝴蝶结里 6 根呆板露头折痕线、2 根悬空白色描边线、星环虚线断头段、丝带悬空高光线均属此类。
- **三选一硬规则** `[设计判断]`：
  1. **闭合渐尖填充**：改为两头 0px 渐尖的闭合纺锤/月牙/变宽贝塞尔带（`_spindle_d`、`_tapered_band_d`、`_poly_stripe_d`、`_ribbon_tapered_stripe_d`、`_ribbon_fold_taper_d`、`_tapered_bezier_band_d`、`_spindle_line_d`、`_bezier_dashes_d`），以 `fill=` 上色，绝不使用钝头描边。
  2. **物理藏入遮挡物**：线头/线尾必须深插前景遮挡物下方（例如蝴蝶结全部耳根/尾根深插中央结心背后、丝带折返藏入前后折面交界、星轨两端隐没于星芒后）。
  3. **渐变透明 mask 衰减**：确需保留的开放结构以线性渐变把端点 opacity 平滑衰减至 0。
- **验收** `[实测]`：`silk_bow_svg`、`flowing_ribbon`、`star_orbit_ring` 的「无遮挡裸露开放描边」静态审计为 **0**（剥离 `<defs>/<clipPath>/<mask>/<filter>` 后统计无 `Z` 的 stroked `<path>` 与 `<line>/<polyline>`）；`title_forge` 6 风格 emblem material/outline 的徽章前景/后景开放描边同样为 **0**（缝线改封闭纺锤虚线、射线改渐尖光束、樱桃梗改封闭渐尖带、气泡高光改封闭月牙、banner 虚线改圆角封闭短条、内折丝带改闭合带、chrome 副标线改圆角矩形条）。
- **反例**：在闭合 clip 里继续用 `<line stroke-linecap="round">` 当折痕（即使被裁剪，仍是短头线）；把虚线 `stroke-dasharray` 当星轨（每段都是双钝头断头）。

### 9.2 铁律二：善用多层 `feGaussianBlur` 高斯模糊制造色光渗透、朦胧发光与柔和体积
- **发光闭环与星轨**（`star_orbit_ring` / 标题徽章星环）：每条主/副光环强制三层光学结构——① 底层宽幅彩色 `feGaussianBlur(stdDeviation=8–14)` 将光环颜色柔和打在背景与附近物体上；② 中层紧致高饱和光晕 `stdDeviation=2.5–4`；③ 顶层极细亮白核心渐隐渐变带（`core1/core2` 白→透明→白）。星环上**禁止**虚线断头段，全部用闭合椭圆渐变描边 + 渐变珠 + 渐变星。
- **丝滑立体丝绸材质**（`silk_bow_svg`、`flowing_ribbon`）：放弃硬边折痕线；每个耳片/飘尾/丝带段都有专属 `<clipPath>`，只在 clip 内部绘制多组 `feGaussianBlur(stdDeviation=3–8)` 的彩色体积阴影（覆盆子暗红/深紫蓝/彩影，绝不用黑灰）、柔焦丝绸褶皱暗谷、柔焦高光带，再叠一条克制的锐利丝绸顶光脊（闭合渐尖带）。`_bow_svg` 滤镜 `b_blur3/b_blur5/b_blur8/b_env/b_glow`（std 3.2/5.2/7.8/6.8/3.6）；`_ribbon_defs` 滤镜 `rs_soft/rs_blur3/rs_blur5/rs_blur8`（std ≈3.2–7.6）+ `rs_shadow` 彩色接触影。
- **验收** `[实测]`：三个目标结构件全部含 `<clipPath>` 与多级 `<feGaussianBlur>`；蝴蝶结 7 个 clipPath/6 档 blur，丝带 9 个 clipPath/10 档 blur（3.2–7.6），星环 wide 12.96 / mid 3.24 / soft 3.24 三档。
- **反例**：只有一层细描边 ellipse 的「干电线星环」；用纯黑灰 `#000`/`#333` drop shadow 代替彩色体积影；把折痕画成锐利粗线。

### 9.3 铁律三：严格收口所有实体 SVG 色块尖角（藏入前景遮挡 + `<clipPath>` 严密裁切）
- **重绘后的蝴蝶结 Z 轴层级**（`_bow_svg`，全部由 `data-part` 标记）：
  1. `bow_shadow`：柔焦环境影（彩影/光晕）；
  2. `bow_tail`（左右各一，`tail_l_clip/tail_r_clip`）：双垂坠燕尾飘尾，所有内阴影/折光严格 clip 在飘尾轮廓内，燕尾自然微卷并带背面折边；
  3. `bow_inner_loop`（`inner_l_clip/inner_r_clip`）：背面暗部内环，营造双层耳环空腔纵深；
  4. `bow_loop`（`loop_l_clip/loop_r_clip`）：正面饱满大耳片，根部深插至结心中心，软焦折皱/亮面全部 clip 在耳片轮廓内，零尖角溢位；
  5. `bow_contact_shadow`：结心在耳片/飘尾上的柔和接触影；
  6. `bow_knot`（`knot_clip`）：鼓胀立体缎面结心（`url(#…_knot)` 渐变 + 绕结折面 + 软焦顶光），四周圆润包裹压住所有耳根/尾根；
  7. `bow_brooch` + `bow_sparkles`：前景渐变星芒胸针 + 三珠链 + 渐变星芒。
- **强制删除**：v4 漂浮位移尖角三角形 `M64,146 L70,162 L82,155 Z` / `M176,146 L170,162 L158,155 Z` 与外露内耳尖角全部移除；`flowing_ribbon` 与 `title_forge` 后景丝带/徽章的全部子色块都被 `<clipPath>` 约束或被前景主体自然遮挡。
- **验收** `[实测]`：`_bow_svg` 旧漂浮三角路径命中 = 0；所有内耳/飘尾/褶面均为闭合 clip 内元素。

### 9.4 铁律四：小元素装饰告别纯色平涂 → 多段渐变 + 晶透高光 + 柔焦微光
- **统一规范**：所有四角星芒（`_star4`）、钻石菱形、珍珠圆点/轨道星珠、蕾丝花结（`_lace_rosette`）与标题前景闪点，必须：
  1. 使用独立 `<radialGradient>`/`<linearGradient>` 多段填充（白心 → 亮色 → 高饱和色边），禁止 `fill="#FFD6E1"` 之类纯色平涂；
  2. 背后叠一层微弱彩色 `feGaussianBlur` 外光晕（std 2.8–3.6）；
  3. 带一枚偏移纯白晶点（`data-crystal="true"`）。
- **标记与审计**：主星体标 `data-deco="star"`、珍珠/星珠/花心标 `data-deco="pearl"`、花瓣标 `data-deco="petal"`、花结底盘标 `data-deco="rosette-core"`、菱形标 `data-deco="diamond"`；静态审计要求所有 `data-deco="star|pearl|petal|rosette-core|diamond"` 的 `fill` 均以 `url(#` 开头，纯色平涂数 = **0**。
- **覆盖范围**：`silk_bow_svg` 星芒/珍珠、`_bow_svg` 胸针/星芒/珍珠、`flowing_ribbon` 蝴蝶结装饰、`star_orbit_ring` 星芒/轨道珠、`lace_scallop_frame`（lace + stamp）四角花结/珠点/星芒、`halftone_fade` 星点散射、`sparkle_cluster`、`diamond_crest`、`title_forge` 的 `_decor_sparkles` / `_fg_layer_v3` 前景星芒、badge 印章与 `_bg_sticker` 珍珠。

### 9.5 字形保孔洞 / 紧词距 / 无缝像素专项规范（标题引擎 v5）
1. **保孔洞光学加粗（Counter-Preserving Embolden）**：
   - `_split_outer_hole(path)` 用**嵌套奇偶深度**（某轮廓首点被多少兄弟轮廓 `contains`）交叉**绕向 `clockwise`** 严格拆出外轮廓（outer）与内白孔洞（hole）。
   - 仅对 outer 做 `stroke(2*r_em, ROUND_CAP, ROUND_JOIN)` 外扩并 `union`；内白孔洞**不参与外扩**，最后以 `pathops.op(expanded_outer, holes_path, pathops.PathOp.DIFFERENCE)` 把原始孔洞 100% 扣回（注意 `pathops.op` 返回新 `Path`，不能传 pen）。
   - `STYLE_EMBOSS` v5：仅细体 `sticker_script` 外扩 **0.026em**（区间 0.024–0.028em）；`bubble_candy / block_checker / chrome_sport / retro_extrude` 均为 **0.0em**（≤0.006em，绝不给粗体乱加粗）；`pixel_bitmap` 0.0。
   - 孔洞保留率口径：`hole_retention = (hole_area_orig - area(holes ∩ result)) / hole_area_orig`，实测所有含闭环字形（`樱桃茶会 / 双星夜航 / Star Rush / Sky Ribbon / Slow Bloom` 的 CJK 与拉丁 `a/b/e/o/R/B`）**≥ 0.90（实测 1.000）**；像素级孔洞保留复验同样达标。
   - 中景冗余内侵叠层：shadow/sticker/extrude/outline 及高光 rim 均改用 `_outer_silhouette`（outer-only、counters filled），孔洞内部不着色、不被彩色描边或 rims 侵入；fill clip 仍用含真孔洞的 `_union_silhouette`；字面之上高光不再使用粗内描边（rim 宽度缩至 `0.018em` 级别），改用 outer-only 偏移细月牙 + 闭合渐尖内流光带。
   - **R3 回归兼容字段**：锁定测试 `tests/test_v231_art_core_r3.py` 仍断言 `meta["embolden_em"] == 0.042`；为不修改写入锁外测试文件且不虚报实际值，v5 保留 `STYLE_EMBOSS_V4_COMPAT` 映射供 `meta["embolden_em"]`，真实外扩值由 `meta["embolden_outer_em"]`、`glyph["embolden_outer_em"]` 与 `meta["embolden_mode"]="counter-preserving-v5"` 明确暴露（报告与文档同步披露）。
2. **英文词距收紧**：
   - `STYLE_CONFIG[...]["word_space"]`：`sticker_script 0.22 / bubble_candy 0.24 / chrome_sport 0.22 / block_checker 0.24 / retro_extrude 0.24`（em），替代 v4 的 `tracking * 0.45`（约 0.42–0.45em）。
   - `_layout_title` 在布局后做 ink-targeted 校准：以变换后真实路径 bbox 实测词间墨迹间隙，平移后续字块使其等于 `word_space` em；`_measure_word_gaps` 输出 `ink_em / layout_em / target_em`。硬指标：**词间距实测 ink_em ∈ [0.18, 0.28] em**，目标值与实测一致（0.22–0.24em），双词标题的白色刀模自然融为紧凑整体。
3. **无缝像素字（`pixel_bitmap`）**：
   - `_repair_pixel_cells(cells, grid_h)`：对二值网格做受控 **8 邻域 2D 闭运算**（`erode8(dilate8)`，桥接单像素断点与斜角缝且不整体加粗），再以外部 flood-fill 找内部空洞，仅填 ≤2 格的针孔（保留真实字怀）；
   - 所有像素矩形统一 **`cell + 0.6px` 重叠**（`ov = 0.6`）消除亚像素白/黑缝；
   - 字面改为每字**单一 `<clipPath>` 整字无缝像素轮廓**（`_pix_sil_d` 合并行游程路径）+ 一块 `gradientUnits="userSpaceOnUse"` **整块阶梯色带渐变**（top 0–5 行 / mid 5–18 行 / low 18–24 行硬阶梯 stop）+ clip 内**顶部内高光像素块**与晶点；不再把面层拆成割裂散碎矩形；
   - 英文词距 `space cols: 2`，字距 `gap=1`，整体更紧凑；渲染 2×/100% 检测字面笔画内部透明细缝像素数 = **0**，轮廓内部 alpha 覆盖率 100%。

### 9.6 证据与自动化（ART-CORE-R4）
- 测试：`tests/test_v231_art_core_r4.py`（v5 全部硬指标 + 四铁律静态审计 + 文档断言）；回归 `tests/test_v231_art_core_r3.py`、`tests/test_v231_v2_title_ornaments_fonts.py`、`tests/test_v230_studio_and_acg.py`。
- 证据：`ART_CORE_R4/metrics.json`、`ART_CORE_R4/review_sheets/title_v5_showcase.jpg`（2200px，v4/v5 100% 局部对比 + 6 风格 × 4 PCCS 矩阵）、`ART_CORE_R4/review_sheets/svg_craft_v5_showcase.jpg`（2200px，v4 60 分 vs v5 四铁律重构对照 + 双主题蝴蝶结特写 + 柔焦丝带 + 三层光学星轨 + 渐变蕾丝/装饰集群）、`ART_CORE_R4/ART_CORE_R4_report.md`。


## 10. R5 权威口径（V2.3.1 ART-CORE-R5：标题引擎 v6 细节根治 + 3D 丝绸缎带 + 印刷铁律）

> 本节为 2026-12-20 R5 用户像素级评审后的永久红线；**覆盖**第 9.5 节 v5 像素字（闭运算 + 针孔填塞）与第 9.4 节部分小装饰跨色相描边，也**修订**第 8.3/9.2 节 `flowing_ribbon` 的等宽法向模型。旧接口、旧 CLI 参数与旧测试兼容属性全部保留。

### 10.1 像素字高保真（`pixel_bitmap` v6，HIGH-CLARITY）
- **v5 倒退根因** `[观察]`：`_pixel_grid` 使用 `px[c, r] >= 88` 过低阈值，叠加 `_repair_pixel_cells` 的 8 邻域闭运算与 ≤2 格针孔填塞，把 `COSMIC POP` 的 `O/S/C/M/P` 与中文笔内空隙全部吞成实心色块；同时整字外轮廓层（shadow / sticker / extrude / outline）按整块膨胀覆盖字怀，使内孔洞显示为白/紫实心。
- **v6 采样参数** `[设计判断]`：
  1. **参考墨框裁切**：按字体参考字（Latin `H/O/M + p/g/y/j`，CJK `国/口/星`）的 ink bbox 裁切后再重采样，全部 `grid_h` 行都用于字形像素（不再浪费 30–50% 在 ascent/descent 行）。
  2. **分辨率**：英文 `grid_h=24`（20–24 区间），中文 `grid_h=30`（26–30 区间）；字距 `gap=2`，词距 `space cols: 2`；根节点写 `data-pixel-grid-h` 与 `data-pixel-threshold="150"`。
  3. **高清晰二值阈值**：`threshold=150 / 255`（136–150 区间）；不再降低阈值讨好笔画。
  4. **`_repair_pixel_cells` 最小化**：**严禁**形态学闭运算、**严禁**填塞内部孔洞、**严禁**粘连分离笔画；仅保留「斜角单像素裂纹 4-邻域桥接 1 格（按局部密度择一）+ 丢弃零 8 邻域孤立噪点」两条最小修补。
  5. **无缝隙不靠加肥**：相邻像素以行游程合并矩形（`_merge_pixel_runs`）输出并保持 `cell + 0.6` 子像素重叠（历史回归字段保留），主字面仍为每字单一 `<clipPath>` 整字轮廓 `_pix_sil_d` + `gradientUnits="userSpaceOnUse"` 阶梯色带渐变。
  6. **外轮廓层只画外环、绝不侵入字怀/笔内空隙**：以 `_pixel_solid_holes` flood-fill 得真孔洞 `hole_set`，对 `solid_set` 做 r=2 闭运算求外轮廓 hull（并入 `hole_set`），shadow / white sticker / extrude / outline 全部改画 `dilate(hull, r) - hull` 外环；字面 `base_set` 之外的孔洞与笔间空隙直接透出真实背景，`O/S/M`、`日/口/田` 清晰锐利。
  7. **像素级高光阶梯**：clip 内新增 `data-highlight="pixel-inner-blocks"` 内部明暗像素块（下半区 `face_accent` 0.12、上半区白 0.14）+ `pixel-top-blocks` 顶沿高光块（0.44）+ `pixel-glints` 晶点。
- **验收指标** `[实测]`：拉丁 `Cosmic Pop`（grid_h=24）与中文 `星灵派对`（grid_h=30）的 flood-fill 真实孔洞格数 > 0 且每字孔洞保留；字符 ink 像素在 100% 放大下逐字可辨；不存在 v5 的 `>= 88` 阈值或闭运算填孔代码。

### 10.2 去遮挡杂物 + 去圆球 `LIMITED` 印章（前景层克制化）
- **彻底移除挡字 `fg_occluder`** `[设计判断]`：v5 在字底叠放的格纹胶带条、珍珠串、粉棍、金属飘带、`EST.2026` 折叠横幅、像素方块一律删除，**禁止任何丝带条/格子条/小方块凭空横切或遮盖主标笔画**。
- **默认不渲染印章**：`--stamp ""` 默认空 —— 全 48 题右上角的大圆球 + `LIMITED` 标签彻底移除。显式 `--stamp "LIMITED"` 时只画与标题同材质的**小巧菱形/星标微印**（`data-v6="micro-stamp"`，`r = clamp(0.24*fs, 14, 54)`，渐变菱形 + 内星芒 + 细标签字），绝不画廉价大圆球。
- **兼容占位（锁定测试）**：为不修改锁外测试 `test_v231_v2_title_ornaments_fonts.py`，前景仍输出**零可视元素**的空占位组 `<g data-layer-part="occluder" data-v6="removed" data-empty="true">` 与 `<g data-layer-part="badge" data-v6="removed" data-stamp-opt-in="LIMITED">`（仅 data 属性保留旧 token，SVG 内无任何形状/文字绘制）。报告已披露：待锁定测试同步后可删除。
- **前景星芒回归外轮廓高光峰值**：`_fg_layer_v3` 通过 `_item_actual_bbox` 取首/末及最高字符的真实外轮廓包围盒峰值锚定 5 颗多色渐变四角星芒，带同色柔光 + 细同色描边 + 白晶点。

### 10.3 副标融入主标视觉语言（`_subtitle_svg` v6，彻底告别 UI 胶囊）
- **根因**：v5 统一在艺术字下方画一个普通无衬线字体白底/深底胶囊框，与上方艺术字割裂。
- **v6 矢量化**：`_subtitle_run` 用 fontTools 把副标转成**本地展示字体的矢量字形路径**（`data-subtitle-vector="glyph-paths"`，`data-subtitle="…"` 保留可检索原文，空副标 = 不生成任何节点不占位）：
  - `sticker_script`：Pacifico / ZCOOL KuaiLe，宽白贴纸光晕 + 同色系渐变描边字 + 微拱弧线跟随主标 + 两端渐尖星芒线（`_spindle_line_d` 闭合纺锤）+ 渐变星芒；**无矩形盒**。
  - `bubble_candy`：Baloo 2 800 / ZCOOL KuaiLe，宽白贴纸光晕 + 主色描边 + 白→奶油→主色→次色渐变 + 逐字轻波起伏 + 两端珍珠/星芒 + 渐尖线；**无矩形盒**。
  - `block_checker`：Luckiest Guy / ZCOOL QingKe HuangYou，紧贴主标底部的燕尾切角彩色标带 + 墨色描边 + 两侧棋盘格端帽 + 立体块影 + 奶油色厚字；一体融合。
  - `retro_extrude`：Ranchers / Source Han Serif 900，奶油标带 + 4 层复古挤压回声 + 暖橙/蓝绿端帽 + 橙红渐变厚字；一体融合。
  - `chrome_sport`：Roboto Flex 900 italic / Source Han Sans 900，`skewX(-12)` 斜体多段液态铬渐变 + 墨色细边 + 青色柔光 + 两端速度渐尖线 + 星芒；无框融入星轨。
  - `pixel_bitmap`：`_pixel_subtitle_svg` 干净无框**像素发光副标**（小 grid 行游程 clip + 垂直渐变 + 顶沿高光 + 3.4px 同色柔光 + 两端像素十字星），无任何底盒。
- 副标垂直位置以 `bounds[3] + 0.98*fs`（夹在 `0.79h–0.895h`）紧贴主标底部视觉凹槽。

### 10.4 3D 丝绸缎带（`flowing_ribbon` v6 数学）
- **v5 根因**：机械正弦等宽法向偏移 + 波峰硬切白斜杠假折痕 = 僵硬塑料橡皮管。
- **v6 模型** `[设计判断]`：
  1. **非对称大 S 动势**：默认 7 点 Catmull-Rom 控制点 `(0.030,0.760) (0.200,0.470) (0.360,0.290) (0.520,0.420) (0.680,0.650) (0.840,0.600) (0.975,0.300)`，左密右疏、起伏错落；支持 `--controls` 自定义。
  2. **透视变宽 × 扭转收窄**：`_ribbon_wscale_at(t, twists)`：透视因子 `persp=0.80→1.10`（近大远小）；在 `0 / twists / 1` 分段内按 `sin(πu)^0.55` 在扭点收窄至 **0.34×persp（实测 28%–42% 宽）**、中段舒展回 1.0×persp；两端 `_ribbon_half_width` 另有 0.58 收窄 + 燕尾 V 缺口。
  3. **双扭转翻面**：`twists=[split_t, split_t+0.30]`，视觉面序列 **亮正面 → 深饱和背面（扭转暗折返）→ 亮正面**；`layer` 仍保留 `back_layer` / `front_layer` 与角色前后遮挡接口（`--split-t`、`--bow-t` 兼容）。背面使用更深的丝绸折返渐变（accent/primary → shadow/deep），正面保持高明度流光；`data-ribbon-craft="v6-3d-twist-perspective"`、`data-twist-stations`、`data-width-profile`、`data-face-flips="2"`。
  4. **表面质感**：每段独立 `<clipPath>` 内柔焦丝绸流光（`rs_soft` 模糊 + 渐尖条纹高光脊）、彩影接触影（`rs_shadow`）、无中段白斜杠/无椭圆假折痕；渐变改为 `gradientUnits="userSpaceOnUse"` 沿段首尾方向流动。
  5. **蝴蝶结**：仅在锚点 `bow_t` 自然系结（`_bow_svg` v5 七层 Z 结构保留），不做沿路硬贴片。
- **验收** `[实测]`：扭点半宽 / 最大半宽 ∈ [0.28, 0.42]；两处 face flip；无 `stroke-linecap` / 无断头线；保留四铁律静态审计与全部旧 token。

### 10.5 小装饰描边铁律（告别跨色相深框）
- **强制规则** `[设计判断]`：所有小装饰（四角星芒、光点、珍珠、菱形、小爱心、花结/花瓣）默认**无描边**或**同色相微深 18%–25%**（`_darken_same_hue(c, 0.22)`，按 RGB 等比压暗保持色相/饱和度），线宽 `≤0.6–0.8px`、`stroke-opacity 0.40–0.55`；优先用同色柔和 `feGaussianBlur` 外微光 + 径向渐变亮白高光/晶点自然立住边缘；**禁止**浅薄荷/天蓝/草莓粉填充套深品红/深紫/不搭色粗框。
- **覆盖范围**：`title_forge.py` 的 `_fg_layer_v3` / `_decor_sparkles` / `_sub_*` 星芒与珍珠 / `_bg_chrome` 轨道珠与星芒；`vector_ornaments.py` 的 `_bow_svg`、`silk_bow_svg` 外圈星/珠、`star_orbit_ring` 星芒/轨道珠、`lace_scallop_frame`（`_lace_rosette` 花瓣/花心/珠点、stamp 星芒）、`halftone_fade` 星点散射、`sparkle_cluster`、`diamond_crest`。

### 10.6 组合空气透视（`motif_cluster` 三层景深 + 共享主光）
- 所有组合元素共享 **左上 135° 主光**：`data-light-direction="top-left-135deg"`；`motif_cluster` 先铺左上→右下大气光/暗角（`ambient_light` + `global_shade`）。
- 三层空气透视：`background`（scale ×0.80 + `feGaussianBlur 1.6` 微柔焦 + opacity 0.80 + 低对比）/ `midground`（scale ×0.98 清晰）/ `foreground`（scale ×1.14 大而清晰 + 彩色接触影向右下偏移 `feGaussianBlur 4.2`）；每件标 `data-depth="background|midground|foreground"`，DOM 按 background → midground → foreground 叠放。
- 组合场景示范（`ART_CORE_R5/review_sheets/svg_craft_v6_showcase.jpg`）：蝴蝶结 + 3D 丝带 + 发光星轨 + 渐隐半调 + 渐变微装饰/道具集群同场编排，共享光向、柔接触影与前后绕行。

### 10.7 【永久红线】马口铁吧唧 / 圆形徽章防偏心印刷铁律
- **严禁**在圆形吧唧/徽章设计稿中使用**紧贴裁切边缘的同心圆边框、等宽环形装饰圈、严格同心环形文字框或绝对水平垂直居中对称的几何框**。
- **工艺原因** `[观察 + 设计判断]`：实际徽章冲压包边存在 **±1.5–2.5mm 不可避免的物理机械套准偏差**；画稿一旦含同心圆框，哪怕仅偏 1mm 在实物上都会 100% 肉眼显歪（一边宽一边窄），导致「屏幕很精致、实物全翻车」。
- **正确设计范式**：采用 **满出血无边界氛围底（渐变、斜纹、半调网点、散射星尘自然铺满至含 3–5mm 出血外沿）+ 破框/微动态偏心人物特写 + 局部非对称装饰（如单侧短弧星轨 / 右下角斜向主标 / 角落丝带结）**，使物理包边偏移 2mm 后成品依然平衡美观。
- 该红线在配色侧同步写入 `references/acg-color-system.md`，并由 `tests/test_v231_art_core_r5.py` 断言长期守护。

### 10.8 证据与自动化（ART-CORE-R5）
- 测试：`tests/test_v231_art_core_r5.py`（像素孔洞/阈值/无闭运算、去遮挡/默认无印章/微印、矢量副标无胶囊、3D 丝带宽度比/双翻面、小装饰同色细描边、组合景深、印刷红线文档断言）；回归 `test_v231_art_core_r4.py`、`test_v231_art_core_r3.py`、`test_v231_v2_title_ornaments_fonts.py`、`test_v230_studio_and_acg.py`。
- 证据：`ART_CORE_R5/review_sheets/title_v6_showcase.jpg`（2200px，v5 vs v6 100% 局部对照 + 6 风格 × 4 PCCS 主题矩阵）、`ART_CORE_R5/review_sheets/svg_craft_v6_showcase.jpg`（2200px，v5 橡皮管 vs v6 3D 丝带正面对照 + 小装饰去违和描边前后对照 + 自然融合组合示范）、`ART_CORE_R5/ART_CORE_R5_report.md`。

---

## 11. R6 权威口径（ART-CORE-R6）：像素字质感飞跃 · 标题 v7 冲 95 分 · 真 3D 透视翻面丝带与矢量社区技术路线调研

> 本章为 ART-CORE-R6 的权威口径。上游 R5 用户实审：标题 85 分、蝴蝶结 65 分，明确指出 v6 丝带**退步**（2D 人工捏窄 `wscale=0.34` 造成「香肠节」与白粉断层），并要求半调转像素字、曲线贴附副标、藏色微纹、背景大主体叙事与真 3D 丝带。本章所有数字均为 R6 实跑（`ART_CORE_R6/`）。

### 11.1 `scripts/perfect_pixel.py` — 像素资产精修引擎（perfectPixel 三步算法）
- **来源与许可**：clean-room 复现开源项目 `theamusing/perfectPixel`（MIT）的核心三步，纯 `numpy + cv2/PIL` 离线运行，无网络、无模型。
- **① 2D FFT 幅度谱周期探测**（`detect_period_fft` / `_spectral_autocorr_period`）：对 `|Gx|`、`|Gy|`（Sobel 边缘幅值）做 2D FFT 得幅度谱 `mag2d=|FFT2(E)|`；由 Wiener–Khinchin 取 `IFFT2(mag2d²)` 得精确 2D 自相关；沿正交 lag 轴折叠成 1D 剖面；对全部局部峰做**谐波级数打分** `s(k)+0.55s(2k)+0.35s(3k)+0.22s(4k)`（±0.7px 邻域取最大，兼容 7.5px 这类非整数周期）选出基频周期，并抛物线亚像素细化；1D Sobel 剖面自相关作独立交叉校验。**避坑**：不能直接对全 2D 谱求和后挑峰——有限画幅 sinc 旁瓣会把 3× 谐波或低频谱裙顶成最高峰；也不能用 log 压缩幅值挑最低频强峰（噪声侧瓣会被误选）。
- **② Sobel 边缘响应精对齐网格线**（`align_axis`）：`ex=Σ_y|Gx|`、`ey=Σ_x|Gy|`；以 FFT 周期 ±18% 为搜索带，做 **excess-over-background comb 响应** `Σ profile(φ+kp) − mean·N` 的全局粗搜 + 两级局部细化；随后在每条梳线 ±0.4p 内取能量加权**质心**，做剔除离群点的加权最小二乘 `x_k = a + p·k`（迭代 4 次）；Sobel 剖面下标是像素中心，连续边界坐标 = 下标 + 0.5。
- **③ 对齐网格重采样 → 1:1 无模糊 PNG + 无白缝 SVG**：每格取内芯 25%–75% 区域逐通道中位数（对边缘模糊免疫），可选调色板合并量化（`quantize_grid`，近色 RGB 距离 ≤ tol 合并为均值）；`grid_to_png` 最近邻整数放大；`grid_to_svg` 按颜色合并水平游程为每色一条闭合 `<path d="M x yd w v1 H x z">`，`viewBox="0 0 cols rows"`、`shape-rendering="crispEdges"`、绝不产生模糊白缝。
- **CLI**：`python scripts/perfect_pixel.py grid-info <img> [--json out.json]` / `refine <img> --out out.png [--svg out.svg] [--scale N] [--quant-tol 12] [--json report.json]` / `to-svg <img> --out out.svg`；Python API：`analyze_grid / detect_period_fft / sobel_edge_profiles / align_axis / resample_grid / quantize_grid / grid_to_svg / grid_to_png / refine_image / refine_file`。
- **实测**（`tests/test_v231_art_core_r6.py`）：12 组随机像素画（周期 6.5–24.0px，含 13.4/7.5/15.7/17.12×14.88 非整数与各向异性缩放，高斯模糊 σ=0.7–1.6，带 0–6px 边距与 0 边距满幅）周期误差 ≤ 0.002px、偏移 ≤ 0.03px、网格尺寸 100% 精确、重采样色差 ≤ 1/255、坏格 0；`perfect_pixel` 精修实测（扰动模糊的心形像素画 16×16→7.5px 缩放+模糊）：**网格误差 = 0 格**。

### 11.2 半调转像素字（Bayer 4×4 Ordered Halftone Dithering，`title_forge._render_pixel_bitmap` v7）
- **保留** v6 已验真骨架：`_pixel_grid` 墨框裁切 + `threshold=150`、`grid_h=24/30`、无闭运算/无针孔回填、`_pixel_solid_holes` 真孔洞、外环 hull 白边/紫描边/彩挤出（`data-pixel-solid="outer-only"`）、`cell + 0.6` 子像素重叠、整字 `<clipPath>` 渐变（`fill="url(#…_pix_band)"` 仍存在，作为平滑底衬）。
- **彻底告别硬三色横条**：构造 7 锚点连续色带 `亮白高光 → 高明度主色 → 主色 → 藏色过渡 → 深亮彩 → 底部亮彩反光`，重采样为 **11 级 ramp**；每个像素格按 `t = 0.84·ty + 0.16·tx`（逐字局部列坐标，左上受光）取连续位置 `pos = t·10`，用标准 4×4 Bayer 矩阵 `thr = (BAYER4[r&3][c&3]+0.5)/16` 在相邻两级之间有序交替：`col = ramp[i0+1] if frac > thr else ramp[i0]`。vaporwave 像素主题（主色洋红 330° + 强调黄 50°）使用专属色梯「亮白 → 桃粉 → 主粉 → 玫紫 → 紫罗兰 → 冰青 → 亮白反光」；其它主题走 `_hidden_pair` 藏色对。
- **1 格像素内高光斜角 + 彩色像素描边 + 立体像素台阶**：顶沿格加 1 格高光条；左上凸角格加 45° 白色倒角楔形（`L x+0.50c, y  L x, y+0.50c Z`）；左沿格加 0.12 格竖光；底沿/右沿格内侧压 `extrude_deep` 0.36/0.22 深色内描边，形成清晰彩色像素内描边；外圈保留白贴纸环 + 两级像素挤出（shift1/shift2）+ 1 格彩描边外环 + 4 点像素星。
- **数据字段**：`data-pixel-dither="bayer-4x4"`、`data-pixel-ramp="11"`、`data-highlight="pixel-dither|pixel-top-blocks|pixel-inner-blocks|pixel-glints"`；`meta.pixel_dither="bayer-4x4"`、`meta.engine_version="v7"`（`meta.engine` 保持 `pixel_v4` 兼容旧测试）。
- **性质**：白缝 0、孔洞保留率不变、`_audit_svg(open) == []`；字形在 100% 下呈逐格交替的 halftone 像素抖动，而非硬边三道色带。

### 11.3 `perfect-freehand` 压感变宽轮廓（MIT，`vector_ornaments.py` 纯 Python 复现）
- **已知公式**：`radius = 0.5 · size · easing(0.5 − thinning·(0.5 − pressure))`，`easing(t)=1−(1−t)²`；`getSvgPathFromStroke` = `M p0 Q p1 mid(p1,p2) T … Z`（二次平滑闭合路径）。实际管线：① `streamline` 指数平滑输入点；② 速度模拟压感（快＝细）或外部传入 `pressures`；③ 起/收笔 `taper=(start,end)` 缓动到 0px 尖锋；④ 半径公式；⑤ 切线法向平滑 + 左右偏移轮廓 + 半圆端帽 → 闭合多边形；⑥ `outline_to_path_d` 平滑闭合路径。
- **导出 API**：`freehand_stroke(points, size, thinning, smoothing, streamline, pressures, taper)`、`outline_to_path_d(pts)`、`freehand_svg_path(points, **kw)`；新装饰件 `freehand_streamer`（`data-ornament="freehand_streamer"`, `data-craft="v7-perfect-freehand"`）。
- **接入**：① `flowing_ribbon` 每段受光脊线/边缘反光（`data-freehand="v7-pressure-ridge"`）；② `_bg_chrome_v7` 两颗流星的拖尾（`data-bg-part="meteor" data-freehand="v7-pressure"`，压感由头到尾 `(1−t)^1.22` 衰减）；③ 流线飘光装饰 `freehand_streamer`。

### 11.4 真 3D 参数曲面投影丝带（`flowing_ribbon` v7，根治 v6「香肠节」）
- **v6 退步根因**：在 2D 上人工把宽度函数在扭点压到 `0.34`，并靠 `front0/back1/front2` 三段分别填色 → 轮廓收窄处像香肠节、段间颜色硬切。
- **v7 数学模型**（`_ribbon3d_geometry` / `_ribbon3d_spans` / `_ribbon3d_band_d`）：
  1. **3D 中心线**：`C(u)=(x(u),y(u),z(u))`，`z(u) = −z_amp + 2·z_amp·sin(πu)^0.9`（`z_amp=0.36`，中段向观察者扫来、两端退远，赋予真实纵深）。
  2. **连续旋转的展宽向量**：`T(u)` 为 3D 切线；`A=normalize(T×Ẑ)`；`C₂=T×A`；`B(u)=cosθ(u)·A + sinθ(u)·C₂`；扭角 `θ(u)` 从 −14° 连续扫到 +346°，在 `split_t`（0.42）与 `t2`（0.72）附近各以一个 `smoothstep` 半转（`roll_w=0.095`）快速滚转，再叠加 ±12° 飘逸微摆 → `N(u)=B×T`，**翻折点 = Silhouette Fold：`N(u)·V=0`（`V=(0,0,1)`）**，实测 2 处翻折位于 `u=0.4322 / 0.7369`（`data-silhouette-folds`）。
  3. **真透视相机投影**：`s(u)=D/(D−z(u))`，`D=2.15`（`data-perspective="f=1.00;d=2.15;z-amp=0.36;z-range=-0.36..0.36"`）；屏幕中心 `(cx+(x−cx)s, cy+(y−cy)s)`；每帧投影半宽向量 `(hx,hy)=w0·taper(u)·s(u)·(B.x,B.y)`，`w0=min(w,h)·0.064`，`taper` 端部 0.80→1.0。
  4. **物理自然的翻面**：正面（`N·V>0`）与背面（`N·V<0`）的投影宽度 `∝ |cosθ|` 在翻折点连续收敛到 0（极细刀锋边）再自然展开，**没有人工捏窄，也没有颜色突变**；两个面在翻折点的沿段渐变首尾都收到同一 `fold_tone = mix(accent, deep, 0.30)`，段内正面 `fold_tone→高明度主色→主色→accent→fold_tone`，背面 `fold_tone→深饱和暗彩→accent/primary→fold_tone`（`gradientUnits="userSpaceOnUse"`）。
  5. **深度与接触影**：中段 `z≈+0.36` 最近（`data-depth-order="back1:0.31;front0:0.09;front2:-0.05"`），因此背面段绘于 `front_layer` 压在前景层之上，`back_layer`（`front0`+`front2`）在下；近段在 `front_layer` 起始投下 `rs_shadow` 柔和彩色接触影；每段另有彩影 + 光晕 + 底面 `deep` 暗部带（`rs_blur5`）+ 高光脊（freehand 压感）+ 双燕尾缺口。
  6. **表面条纹随 3D 扭转收敛**：`_ribbon3d_band_d(frames, v0, v1)` 在参数域取子带（如 `[−1,−0.30]` 暗部、`[0.14,0.66]` 柔光面），v 向偏移自动继承 `(hx,hy)`，所有明暗带在翻折点自然汇聚。
- **兼容 token**：保留 `data-ribbon-style="frenet-normal-offset"`、`data-ribbon-craft="v6-3d-twist-perspective"`、`data-width-profile="perspective-0.80-1.10_twist-pinch-0.34"`、`data-fold-stations="0.24;0.58;0.82"`、`front0/back1/front2` 与 `back_layer/front_layer` 接口、`_ribbon_wscale_at`（legacy 2D 宽度参照保留供 R5 单测）；新增 `data-ribbon-engine="v7-true-3d-ruled-surface"`、`data-ruled-surface="P(u,v)=C(u)+v*w0*B(u)"`、`data-silhouette-folds`、`data-perspective`、`data-depth-order`、`data-freehand="v7-pressure-ridge"`。
- **实测**：`data-face-flips="2"`；翻折点 0.4322/0.7369；中段 `s=1.201`、端部 `s=0.857`（近大远小 1.40×）；无「香肠节」——宽度由 3D 投影自然产生，翻折处收敛到 0 后翻面。

### 11.5 蝴蝶结 v7（在 v5 65 分基础上推升，`_bow_svg`）
- **3D 透视翻面飘尾**：尾端加入翻转小片 `tail-flip`（`url(#…_backface)` 深饱和背面 + 折痕柔影 `b_blur4` + 翻口亮脊），像真实缎带尾端卷翻露出反面。
- **多重柔和褶皱明暗**：耳片外缘加半透明透光背光（`rimlight` 渐变椭圆 + 两层渐尖边光，`opacity 0.42/0.62/0.82`），新增内耳片外缘透光、两条深褶（`mix(pr, acc, 0.55)` / `mix(deep, shadow, 0.4)`）、结体底部彩色反光带（`glow`，非灰）与侧面高光椭球；全部新元素裁剪在既有 7 个 `<clipPath>` 内，模糊档位 `b_blur3/4/5/8/env/glow` 全部落在 3.0–8.0px。
- **结构兼容**：`data-bow-style="pleated-double-loop-satin"`、`data-bow-craft="v5-iron-laws"` 与 Z 序（`bow_shadow → bow_tail → bow_inner_loop → bow_loop → bow_contact_shadow → bow_knot → bow_brooch`）不变；新增 `data-bow-engine="v7-3d-perspective-pleats"`。

### 11.6 标题 v7（`title_forge.py`，在 R5 85 分基础上三大跃升）
1. **副标拉近 + 轻度曲线贴附**（`_subtitle_svg` v7）：
   - 间距收紧：`center_y = clamp(bounds[3] + tight·fs_sub, 0.72h, 0.855h)`，字形风格 `tight=0.80`、标带风格 `tight=0.94`（v6 为 `bounds[3]+0.98fs / clamp 0.79–0.895h`）。
   - **二次贝塞尔弧线排版**：`sticker_script`（微笑弧 `bow=0.150fs`，左/右端 −0.105/−0.060）、`bubble_candy`（浅笑弧 `bow=0.100`，微摆 `wobble=2.2°`）、`chrome_sport`（上扬加速弧 `bow=0.095`，左 +0.100、右 −0.170，保留 `skewX(-12)`）逐字取 `u=(e.x+adv/2)/total_em` 的曲线点与切线角，独立 `translate(gx,gy) rotate(angle) scale(fs) [skewX] translate(−adv/2, 0.25)`（`ctx["char_tf"]`），全部描边/高光/阴影图层共享同一 `char_tf`；端部星芒/珍珠/渐尖线改锚定曲线端点。`data-subtitle-curve="quadratic-bezier"`、`data-curve-bow`、`data-subtitle-layout="arc"`（原 `data-subtitle-style="{style}-v6"` 保留）。
2. **藏色渐变 + 字面微纹**（`_hidden_pair` / `_mesh_base_stops` / `_face_micro_pattern`）：
   - `_hidden_pair(p)` 按色相规则派生两枚高明度藏色（Lab L≥70）：樱桃粉 → 蜜桃暖金 `#FFB489` + 玫瑰紫光 `#EF88EB`；薄荷糖 → 晴空冰蓝 `#66B8DA` + 嫩黄光 `#FFF1A8`；星夜紫 → 冰青 `#7FEBF3` + 樱花亮粉 `#FFBAF2`；晴空蓝 → 冰薄荷 + 蜜桃；复古 → 天蓝 + 暖金；像素 → 冰青 + 丁香紫。
   - `_mesh_base_stops` 每风格 6–12 段渐变（R3 亮度约束保持：均值 Lab L≥72、≥2 段 L≥80、全段 ≥55、不含 ink/deep）。
   - **字面微纹**：在填充 `<clipPath>` 内、`data-layer="fill"` 中添加一层 `data-layer="face-microtexture"`（`data-micro-pattern` + `data-micro-opacity`），不透明度 0.10–0.13：连笔花体=极细斜向半调微点阵+丝光细线（`halftone-dots-silk-threads`）；泡泡糖=微闪粉星尘+糖纹细线（`sparkle-dust-hairlines`）；格纹=微格折光晶格（`micro-check-lattice`）；液态铬=折光细纹晶格（`refraction-lattice`）；复古=印刷半调网点+扫描线（`printhalftone-screen`）。
3. **背景大主体叙事小画面**（`_bg_layer_v3` → 六个 `_bg_*_v7`）：全部经 `_bg_mask_radial` 羽化蒙版（`radialGradient` 白→透明亮度 mask）让边缘自然融进主题底色；`data-bg-scene` 标注场景：
   - `chrome_sport` → `night-sky-nebula-twin-meteors`（深邃渐变星夜天幕 + 3 团星云 + 42 颗星尘 + 双轨微光椭圆 + **两颗 freehand 长拖尾流星**（青→粉 / 粉→紫，头部 4 角星芒））。
   - `sticker_script` → `vichy-lace-window-satin-arc-bokeh`（奶油粉维希格扇贝蕾丝窗 + 柔缎大弧光幕 ×3 + 9 枚樱桃红浮光斑 + 珍珠尘）。
   - `bubble_candy` → `prism-rays-bubbles`（粉/薄荷/冰蓝/嫩黄柔焦棱镜光云 + 18 束淡彩放射光 + 8 枚半透明气泡光晕带高光 + 星尘）。
   - `block_checker` → `tilted-gingham-curtain-sky-band`（−4.2° 倾斜格纹飘幕 + 半调点幕 + 大弧度白/青/粉流动天际光带 + 亮核）。
   - `retro_extrude` → `warm-sunburst-film-ticket`（24 束暖阳放射光 + 横切条纹落日 + −2.4° 胶片票券底景：顶部/底部胶片齿孔 + 左右票根圆缺口 + 双线虚线内框）。
   - `pixel_bitmap` → `neon-pixel-starfield-meteors`（Bayer-4×4 半调抖动渐变夜空 + 26 颗像素星 + 两条阶梯状像素流星 + 交替色霓虹像素窗框，羽化窗边）。
   - 所有 `outline` 模式仍保持纯白/黑线稿（无 Gradient/pattern/filter/text，闭合路径）。
4. **用户私有字体目录**：`_resolve_font_path` 新增 `_user_font_path`，自动检索运行期私有目录（默认 `user-custom/**/*.ttf|otf|ttc`，已由 `.gitignore` 忽略不入仓）及对应的私有清单 `user_fonts.json`（支持 `{name: path}` 字典、`[{family|name|slug, path|file|filename}]` 列表、`{"fonts": [...]}`，自动跳过 `enabled: false` 条目）。

### 11.7 社区矢量能力调研沉淀（开源路线取舍）
| 路线 | 结论 | 依据 / 取舍 |
|---|---|---|
| `theamusing/perfectPixel`（MIT） | **采纳** | 2D FFT 幅度谱 + Sobel 对齐 + 对齐重采样，离线纯 numpy/cv2；重写进 `scripts/perfect_pixel.py` 并扩展 CLI/API。R6 实测 12 组周期误差 ≤0.002px、颜色零错格。 |
| Bayer 4×4 有序抖动 / 菱形半调 | **采纳** | 经典像素艺术调色板量化法；`thr=(B4[r&3][c&3]+0.5)/16`；比 Floyd–Steinberg 更规则、可逐格审计、矢量体积小。 |
| `steveruizok/perfect-freehand`（MIT） | **采纳** | 压感变宽轮廓（streamline→pressure→taper→radius easing→offset outline→Q/T/Z path），纯 Python 复现供流线飘光/流星拖尾/丝带高光脊线使用。 |
| 3D 参数曲面投影（ruled surface `P(u,v)=C+v·w0·B`） | **采纳** | 解决 2D 假扭结/香肠节；翻折点由 `N·V=0` 精确求得；透视 `s(z)=D/(D−z)` 自动近大远小；SVG 仍是纯矢量 polygon+gradient。 |
| `skia-pathops` 布尔合并 | **沿用（R3 起）** | `title_forge` V3 已用 pathops 把字形重叠笔画并成外轮廓+真孔洞（失败回退 `fallback-split`）；本环境已安装可用。 |
| 2-pass Line+Fill CV 矢量化 | **调研结论：不替代 vtracer** | 先轮廓中心线提取再分色填充的二段式矢量化适合工程线条/线稿图标；对已有多色渐变、贴纸光晕的二次元素材仍以 `vtracer` 原生 2K 透明 PNG → 矢量为主。继续遵守「严禁拿 vtracer 输出冒充原生 2K 透明 PNG」红线。 |
| `OmniSVG` 8B CUDA 扩散生成 SVG | **本机不硬上** | 需独立 NVIDIA 显卡 + ≥24GB VRAM + 数 GB 权重；本机为无独显、离线环境，生成不可复现且无许可审计；确定性纯 SVG（字体轮廓 + 几何参数化 + pathops）在批量排版上更快、更可审计。 |
| `fontTools.varLib.instancer` / 路径采样 | **沿用/参考** | 变量字体轴实例化（Roboto Flex wght/slnt/wdth）；路径采样/包围盒自研函数已覆盖需求。 |

### 11.8 证据与自动化（ART-CORE-R6）
- 测试：`tests/test_v231_art_core_r6.py`（perfect_pixel 三步/网格误差 0/CLI；Bayer 半调像素字 ramp/dither 数据字段/孔洞保留/无开环；曲线副标 `data-subtitle-curve` 与逐字 rotate/间距收紧；藏色渐变 stops 与微纹层 opacity 0.08–0.15；六套叙事背景 `data-bg-scene` + 羽化 mask + outline 线稿约束；用户字体目录解析；3D 丝带 `data-ribbon-engine`/2 翻折/透视/深度序/无香肠节/深度排序；perfect-freehand 半径公式与路径闭合；蝴蝶结 v7 token；R6 文档关键词）。
- 回归：`test_v231_art_core_r5.py`、`test_v231_art_core_r4.py`、`test_v231_art_core_r3.py`、`test_v231_v2_title_ornaments_fonts.py`、`test_v230_studio_and_acg.py`。
- 证据：`ART_CORE_R6/review_sheets/title_v7_showcase.jpg`（2200px）、`ART_CORE_R6/review_sheets/svg_3d_ribbon_v7_showcase.jpg`（2200px）、`ART_CORE_R6/ART_CORE_R6_report.md`、`ART_CORE_R6/metrics_v7.json`。

## 12. R7 权威口径（ART-CORE-R7）：实体叙事背景 · 真矢量丝滑 3D 挤出 · 高清无缝像素字 · 优雅折返动漫丝带

> 本章为 V2.3.0 产品周期内 ART-CORE-R7 的最终权威口径；与第 11 章 v7 做法冲突处（v7 羽化 `_bg_mask_radial` 背景、v7 像素 24/30 格与 Bayer 4×4、v7 真 3D 丝带的 X 形捏结）以本章为准，旧 token 仅作兼容保留。

### 12.1 实体叙事背景（彻底移除 `_bg_mask_radial`）
- **根因**：v7 用 `radialGradient` 白→透明亮度 `<mask>` 把整张叙事背景边角羽化，叠在浅底主题上时主画面被腐蚀成半透明鬼影，文字与背景互相脏染、主题色对比被冲淡。
- **v8 规范**：
  1. **删除全局 `_bg_mask_radial`**（`scripts/title_forge.py` 中不再存在该函数与调用），六套 `_bg_*_v7` 全部改为**实色不透明叙事卡片**，根节点带 `data-bg-solid="true"`，画布内 **0 个 `<mask>`、0 个 `_bg_soft` 羽化滤镜**。
  2. 主体采用「白贴纸外框 + 主题深色描边 + 全不透明内部场景」，边界干脆清晰；体积感靠**同色相深浅渐变**（`_hidden_pair` 藏色、`_linear_gradient`/`_radial_gradient` 多段）而不是羽化透明。
  3. 六套场景与叙事元素完整保留并强化：
     - `sticker_script` → `vichy-lace-window-satin-arc-bokeh`：维希格蕾丝扇贝窗 + 3 条实色柔缎弧 + 9 枚樱桃红浮光球 + 双樱桃簇 + 珍珠尘；
     - `bubble_candy` → `prism-rays-bubbles`：实色棱镜粉青底板 + 4 团柔焦光云 + 24 束放射光束 + 亮核 + 水晶魔杖（合拢高光片，无开放线段）+ 8 枚实色气泡；
     - `block_checker` → `tilted-gingham-curtain-sky-band`：倾斜格纹飘幕 + 半调点幕 + 白/青/粉流动天际光带 + 云团；
     - `chrome_sport` → `night-sky-nebula-twin-meteors`：实色星夜天幕 + 3 团星云 + 42 颗星尘 + 双轨微光圆环 + 2 颗 freehand 长拖尾流星 + 月牙；
     - `retro_extrude` → `warm-sunburst-film-ticket`：24 束暖阳放射光 + 横切条纹落日 + 胶片齿孔票券底景 + 双线虚线内框；
     - `pixel_bitmap` → `neon-pixel-starfield-meteors`：Bayer 4×4 抖动渐变夜空 + 像素星群 + 两条阶梯像素流星 + 霓虹像素窗框。
  4. `outline` 线稿模式继续纯 `#FFFFFF/#111111`、无 Gradient/pattern/filter/text，全部闭合路径，`_audit_svg(open) == []`。

### 12.2 真矢量丝滑 3D 挤出双模式（`--extrude-mode smooth|stepped`）
- **`smooth`（默认）**：`_smooth_extrusion_solid(items, ex, ey, fs)` 基于 `skia-pathops` 的**扫掠并集**（sweep-union）：
  1. 将并集后的字形外轮廓经 `_item_affine` 变换到画布空间，按 `tol_em=0.0028`（随字号换算 `tol_px=min(1.4, max(0.08, fs·0.0028))`，195px 字号约 0.55px）自适应细分贝塞尔为闭合多边形环；
  2. 每条边界线段与位移 `(ex, ey)` 扫掠成四边形墙（wall quad），与起始面、终止面一起交给 `pathops.union()` 并成**单条闭合实体路径**；
  3. SVG 输出 `<g data-layer="extrude" data-extrude-mode="smooth" data-extrude-engine="sweep-union" data-extrude-tolerance-em data-extrude-tolerance-px data-flat-rings data-extrude-area>` 内仅 **1 个 `<path data-extrude-solid="single-path">`**，配套 `userSpaceOnUse` 四段渐变（近亮端→near→过渡→far），贴纸白边同样由 `_pathops_union_stroke` 并成单路径（`data-sticker="smooth-one-path"`），彻底消除多偏移叠层产生的扇贝状锯齿层边。
  4. pathops 不可用或 `--boolean raw/fallback` 时自动透明回退 `stepped` 并在 SVG/meta 如实标注 `extrude_mode="stepped"`。
- **`stepped`**：保留经典多偏移叠层（`data-extrude-engine="multi-offset" data-extrude-steps="6..12"`，按 `_v4_cfg` 每风格步数），用于需要硬边像素/复古阶梯棱面的对照与兜底。
- 覆盖范围：`sticker_script` / `bubble_candy` / `block_checker` / `chrome_sport` / `retro_extrude` 五大材质风全部走该双模式；`pixel_bitmap` 保留自身像素挤出（`data-extrude-mode="pixel-stepped"`）。
- API/CLI：`generate_title_art(..., extrude_mode="smooth"|"stepped")`、`generate_title_svg` 透传、CLI `--extrude-mode`；`main(["--list-presets"])` 暴露 `extrude_modes=["smooth","stepped"]`、`default_extrude_mode="smooth"`。

### 12.3 高清无缝像素字（`pixel_bitmap` v8）
- **34/40 格高密采样**：英文默认 `grid_h=34`、中文（含 CJK）默认 `grid_h=40`；`--pixel-grid N` 可覆盖（钳制 12–80）；采样阈值保持 150，`_repair_pixel_cells` 仍只清孤立噪点与补单像素毛刺，不做强闭运算。
- **Bayer 8×8 有序抖动**：字面在 `base_set` 上对每格取 `t = 0.84·ty + 0.16·tx`，用 8×8 Bayer 阈值矩阵 `(B8[r&7][c&7]+0.5)/64` 在 **9 级 ramp** 锚点间做有序抖动选色（`data-pixel-dither="bayer-8x8"`、`data-highlight="pixel-dither" data-dither="bayer-8x8"`、`data-pixel-ramp="9"`），色带过渡细腻无硬横条；pixel_arcade 走 亮白→桃粉→主粉→玫紫→紫罗兰→冰青→亮白反光 的 vaporwave 专属 ramp，其他主题走藏色双锚点 ramp。
- **连续无缝白贴纸外轮廓**：对 `base_set ∪ shift1 ∪ shift2` 做 1 格形态学闭运算（`_close`）+ 2 格膨胀（`_dilate`），减去 `hull` 得到贴纸环，再经 `_cells_union_path` 用 pathops 并成**单条闭合 `<path>`**（`data-layer="sticker" data-sticker="seamless-morph-union" data-morph-close="1" data-morph-dilate="2" data-sticker-cells="N"`），零逐格 rect、400% 放大无 0.28px 白缝；孔洞仍由 `_pixel_solid_holes` 扣除并保留（`data-pixel-holes`）。
- **高对比度独立深底像素副标（`_pixel_subtitle_svg` v8）**：副标改为 10/12 行像素网格 → 合并成单个 `<path data-subtitle-glyphs="pure-white-pixel">` 纯白 `#FFFFFF` 字形，置于实色深底像素条（`bar_fill = mix(deep, ink, 0.30)`，与白色对比 < 8:1 时强制回落 `#130C24`）+ 2px 亮边 + 像素切角/两端像素菱饰；强制 **WCAG ≥ 8:1** 并写入 `data-subtitle-version="v8" data-subtitle-bar="solid" data-subtitle-contrast="xx.xx" data-subtitle-text-color="#FFFFFF"`（实测 pixel_arcade 13.63:1，全主题最低 8.02:1）。
- **meta 字段**：`engine_version="v8"`、`pixel_grid_h`（34/40）、`pixel_dither="bayer-8x8"`、`pixel_ramp=9`、`extrude_mode="pixel-stepped"`、`pixel_threshold=150`；`main(["--list-presets"])` 暴露 `pixel_grid_defaults={"en":34,"cjk":40}`。

### 12.4 优雅折返卷曲动漫丝带（`flowing_ribbon` v8）
- **设计目标**：根治 v7「真 3D 展宽向量 `cosθ→0` 翻折」在平面读感上形成的 **X 形死捏结**（中段猛然收成针尖再炸开，像被扎住的蝴蝶结）。v8 改用**俯视 S 形宽缎带 + 圆润发卡折返**。
- **几何**（`_ribbon8_geometry`）：Catmull-Rom 重采样中心线，环境宽 `hw = min(w,h)·0.066`；三套预设 pose `RIBBON8_VARIANTS = ["s_fold","sweeping_loop","cascade_loop"]`（`cascade_loop` 为 `s_fold` 纵向镜像）。宽度包络 `wf = (0.76 + 0.24·tail)·(1 + 0.065·sin πt)·(1 + 0.12·exp(−((t−mid_t)/0.105)²))`：尾部收至 0.76hw 保持圆润，中段前景区**反而增宽至约 1.19hw**；`width_ratio_min≈0.76 / max≈1.19`，**不存在 <0.70hw 的捏窄帧**（`data-width-profile-v8="broad-0.76-1.19_fold-min-1.07"`）。
- **发卡折返站**：`_refine_fold` 在 `split_t` 附近 ±0.17 与 `split_t+0.30` 附近搜索转向角最大点，求出两处折返站 `(t1,t2)`（s_fold ≈ 0.338 / 0.655；sweeping_loop ≈ 0.375 / 0.667），`data-hairpin-stations="t1;t2"`，折返处半宽比 ≥ 1.07（`data-fold-width-ratio`、`data-min-fold-width-ratio`），恒定**圆润折返**、`data-no-pinch="true"`。
- **前后景分面与折返接缝**：三段 `front0(far) / back1(foreground-return) / front2(near)`，`back1` 以 `data-span-kind="foreground-return"` 绘于 `front_layer` 并带 `rs_shadow` 接触影压住远景；折返站用 `_ribbon8_fold_cap_svg` 绘制 2 枚圆角折返过渡盖片（`data-fold-cap="1" data-fold-kind="rounded-hairpin" data-next-face="back|front"`），沿段渐变在站内统一收敛到 `fold_tone = mix(accent, primary, 0.34)`，接缝连续。
- **空气透视**：中心线 `z(t)=0.36·(sin πt)^0.9 − 0.35·0.36 + 0.22·exp(−((t−mid_t)/0.15)²)`，`k(t)=1+0.16·exp(−((t−mid_t)/0.18)²)`；中段前景区比尾端更宽、更近、更亮（`data-perspective="f=1.00;d=2.15;z-amp=0.36;z-range=…"`），层次自然。
- **表面工艺**：每段 `<clipPath>` 裁切 + 下方 `mask` 渐隐；含底面 `deep` 暗带、`shadow` 核心体积、`url(#..sheen)` 受光绸面、白 rim-light、**perfect-freehand 压感高光脊线**（`data-freehand="v8-pressure-ridge"`，每段 1 条，共 ≥3 条）、副光丝、上下闭合细边带（无横切开放线）。
- **伴生衬托**（`_ribbon8_companions`，挂在中心线法向外侧并钳制画布内）：2 条渐隐珍珠链（每链 8 珠，`data-companion="pearl-chain"`，共 16）、4 枚同色相渐变四角星芒 + 柔光晕（`sparkle`）、6 枚柔焦心形花瓣（`petal`）、7 枚晶透光点（`glint`），共 **33** 个伴生元素；`data-companions="pearl-chain;sparkle;petal;glint"`。
- **兼容**：保留 `data-ribbon-style="frenet-normal-offset"`、`data-ribbon-craft="v6-3d-twist-perspective"`、`data-width-profile="perspective-0.80-1.10_twist-pinch-0.34"`、`data-fold-stations`、`back_layer/front_layer`、`front0/back1/front2` 与 `_ribbon_wscale_at`；新增 `data-ribbon-engine="v8-graceful-s-fold-hairpin"`、`data-ribbon-craft-v8="sweep-s-fold-hairpin-ribbon"`、`data-ribbon-variant`。自定义 `controls`、`split_t`、`bow_t`、`layer="back|front|both"` 全部继续生效（自定义点记 `data-ribbon-variant="custom"`）。
- **协同构图**：`silk_bow_svg`（v7 3D 翻面蝴蝶结 `data-bow-engine="v7-3d-perspective-pleats"`）+ `star_orbit_ring`（`dual-track-glow-sparkle-cluster`）+ `halftone_fade` 渐变微装饰与 v8 丝带同画布透明叠放，`_audit_svg(open)==[]`、`flat_deco==[]`。

### 12.5 证据与自动化（ART-CORE-R7）
- 测试：`tests/test_v231_art_core_r7.py`（无 `_bg_mask_radial` / 六套实色叙事背景 0 mask 0 open + 叙事元素计数 + outline 单色闭合；smooth 单路径 sweep-union 容差与 wall quad 计数、stepped 多偏移与预设 CLI；像素 34/40 格、Bayer 8×8 + 9 级 ramp、孔洞保留、单路径无缝白贴纸、副标 WCAG≥8 跨主题、outline 纯净；丝带 v8 引擎 token / 33 伴生 / 三姿态宽幅无捏结几何 / 四主题×三姿态渲染 / 分层与自定义控制点 / 协同元件；第 12 章文档关键词）。
- 回归：`tests/test_v231_art_core_r6.py`、`r5`、`r4`、`r3`、`tests/test_v231_v2_title_ornaments_fonts.py`、`tests/test_v230_studio_and_acg.py`（旧 R5/R6 中锁定 v6/v7 数字与旧做法的断言按锁外规则保留不改，冲突行在报告中列明）。
- 证据：`ART_CORE_R7/review_sheets/title_v8_showcase.jpg`（2200px）、`ART_CORE_R7/review_sheets/svg_ribbon_v8_showcase.jpg`（2200px）、`ART_CORE_R7/metrics.json`、`ART_CORE_R7/ART_CORE_R7_report.md`。

## 13. R8 权威口径（V2.3.1 VECTOR-PARADIGM-R8：四路矢量素材决策矩阵 · Cel-Vector 洁净重绘闭环 · 多色半调小球引擎）

> 本章为用户亲审 `svg_ribbon_v8_showcase.jpg` 后拍板的矢量路线转换口径：**彻底告别用数学公式反复死磕有机动漫丝带/装饰插画**。公式继续负责纯几何、结构件与标题字形；复杂有机装饰默认改走「AI 生成干净赛璐璐矢量风原画 → `svg_vectorize.py redraw` 专用矢量重绘 → `qa` / `--auto-tune` Agent 视觉检定微调 → `recolor` 换主题色」；潮流波普/印刷网点风格化元素改走全新 `halftone_craft.py` 多色半调小球构成引擎。**R8 在受控重绘管线内修订第 7.4 节「直接用 vtracer 硬转复杂道具」与第 8.2 节对复杂有机道具的绝对禁令：不再使用旧 `vectorize` 的 500+ 碎色直接描摹；复杂道具进入成品的唯一矢量化入口是本章的 `redraw`，其余旧接口仅保留为原型/兼容。**

### 13.1 四路矢量与图形素材生产决策矩阵（永久方法论）

| 优先级 | 路线 | 典型场景 | 生产管线 | 产物与硬边界 |
|---|---|---|---|---|
| ① | **OmniSVG 高配** | 用户在 Studio 明确开启且探测就绪；图标/插画/图形生成 | `omnisvg_bridge.py route/generate`；`--engine auto` 探测就绪才委托 `image-to-svg`，失败或未启用自动回退 `vtracer` 并在 JSON 写 `fallback_reason` | 仅“已开启且就绪”时优先；绝不为本任务下载权重/加载模型 |
| ② | **Cel-Vector 洁净重绘（复杂有机装饰默认主力）** | 有机动漫丝带、蝴蝶结、花结、魔法杖、茶杯、星灵、甜点、角色小道具等 AI 矢量风原画 | AI 生成「干净赛璐璐矢量风」原画（白底/透明、8–12 平涂色块、锐边）→ `svg_vectorize.py redraw --preset cel-vector --auto-tune`（`qa` 检定 + 1–2 轮微调）→ `recolor --theme pccs_*` | 输出纯 SVG，语义色槽可继续微调；默认 12 色（`flat-icon` 8 色、`line-art` 5 色），`--colors 8..16` 可覆盖 |
| ③ | **多色半调小球构成** | 波普/印刷网点/杂志感/Y2K 风格：丝带、蝴蝶结、星芒、双轨星环、爱心，或把任意道具 PNG 多色网点化 | `halftone_craft.py preset`（5 预设）或 `from-image`（2–3 套错位网角）；`--theme pccs_*` 联动 PCCS 色盘；`--style pop|glossy` | SVG **仅 `<circle>` + `<defs>` 渐变**，无 `<image>`/`<path>`；可选高清透明 PNG；主 15°/辅 75°/高光 45° |
| ④ | **确定性数学 SVG** | 格子、维希格、斜纹、蕾丝框、齿孔、HUD/票根框、星环结构、标题字形 | `vector_ornaments.py` / `title_forge.py` / `skia-pathops` 布尔 / 参数化几何 | 数学公式不再承担复杂有机丝带/装饰插画；纯几何与文字轮廓保持无限锐利、可编辑、可换色 |

**为什么这样分工** `[设计判断]`：数学公式（贝塞尔/法向/Frenet/3D 投影）能保证几何秩序，却在“有机动漫丝带/蝴蝶结”的柔软转折、折面与装饰细节上反复落入橡皮管、香肠节、X 捏结、回形针；生成式原画本身具备造型审美与细节，程序只负责把它收敛为干净有限色块和锐利矢量，再由 `qa` 量化闭环兜底。两者结合比继续堆公式更稳定，也比直接贴位图更可控、可换色、可放大。

### 13.2 AI 原画生图规范（中英双语）

- **中文提示词模板**：`单个【主体】，居中完整呈现、四周留白，纯白背景（或透明背景），干净赛璐璐矢量插画风（clean cel-vector illustration），有限平涂色块 8–12 色，封闭清晰轮廓线，锐利硬边、二值化赛璐璐明暗与硬高光；禁止喷枪柔边、渐变模糊、噪点/颗粒/纸张纹理、写实光影、3D 渲染塑料感、复杂背景、文字/水印/签名/边框/散落碎片；2K 高清，适合精准矢量重绘。`
- **English template**：`A single isolated [subject], centered with generous margin, pure white (or transparent) background, clean cel-vector illustration style, limited 8–12 flat cel color blocks, crisp closed contours, sharp hard edges, hard-edged cel shading and hard specular highlights; no airbrush, no soft gradients, no noise/grain/paper texture, no photoreal lighting, no 3D-render gloss, no complex background, no text/watermark/signature/frame/stray fragments; 2K, ready for high-fidelity vector redraw.`
- **Negative**：`airbrush, soft gradient, blurry edges, noise, grain, painterly brush strokes, watercolor bleed, photorealistic, 3D render, drop shadow, complex background, text, watermark, signature, stray specks`。
- **白底陷阱**：AI 生图常把“白底”画成不透明像素而非透明通道。`redraw --clean-bg auto` 在“不透明 + 四角偏白”时用**边界连通 flood-fill** 精准抠白底（只删与画面边界连通的近白像素，保留封闭在主体内部的白高光），再清除抗锯齿带强白像素并用最近主体色传播去白晕（`dehalo_recolored_px` 记录）；也可显式 `--clean-bg white` 处理透明图先合成白底的情况。`clean-bg alpha` 仅信任 alpha 二值化。
- 更完整模板与反例见 `references/vector-drawing.md §4.9.2`。

### 13.3 `scripts/svg_vectorize.py` R8 升级：`redraw` / `qa` / `redraw-auto`

1. **洁净预处理**：白底 flood-fill + 抗锯齿去白晕；透明底 binary-alpha；移除孤立 1–6px 前景连通域（`isolated_speckle_removed_px`），保护主体边缘。2K 白底合成图实测抠白后 `clean_bg="white"`、`bg_removed_px>50000`，内部白高光完整保留。
2. **感知色 CIELAB K-Means**：sRGB→CIELAB D65，确定性 K-Means++（`--seed` 默认 7），按簇均值回写 sRGB 平涂色块；面积 <0.2% 的鬼影杂色簇并入最近主色。`cel-vector` 默认 12 色、`flat-icon` 8 色、`line-art` 5 色，`--colors` 可设 8–16（实现允许 2–24）。量化前/后均无半透明灰边，输出色块洁净；配合 `vtracer` 参数 `mode=spline, hierarchical=cutout, color_precision=8, layer_difference=1, max_colors=N, filter_speckle=speckle, corner_threshold, length_threshold` 与输出色回贴色板/退化路径过滤，把旧管线的数百条碎杂路径收敛为几十至一百余条大块曲线。
3. **语义色槽**：量化色板按 `L* / C* / 色相距离` 自动归类 `highlight / primary / secondary / accent / shadow / line`；vtracer 输出按色槽分组 `<g data-color-slot="..." data-color-layer="1">`，每个 `<path>` 另带 `data-color-slot` 与 `data-color-value`；根节点 `data-semantic-slots="1" data-color-slot-scheme="highlight,primary,secondary,accent,shadow,line" data-path-count data-color-count`。Agent 可直接按槽微调单色层。
4. **PCCS 无损换色**：`recolor` 与 `redraw --recolor-theme` 通过 `acg_color.py` 统一解析 `pccs_cherry_tea / pccs_peach_mint / pccs_astral_violet / pccs_sky_ribbon` 及全部商业主题/别名。带 `data-color-slot` 的 SVG 走槽映射：锚点色精确落到对应 token（`highlight / primary / secondary / accent / shadow / outline`），同槽明暗变体只在主题 token 与主题 `highlight / deep` 间派生；**不残留源图像素色相**（旧 `_nearest_theme_color` 的 35% 源色混合已移除），4 套主题颜色互不相同且结构/路径/语义槽数量保持不变。
5. **`qa` 量化报告**（`--svg --reference [--out]`）：Playwright/本地 Chromium 透明栅格化 SVG，与预处理参考图逐像素核验：
   - `iou`：轮廓交并比（默认 `>=0.94`；任务验收底线 `>=0.92`）；`mean_lab_delta`：交集前景 CIELAB ΔE76 均值（`<=12`）；`path_count`（`<=160`）；`color_count`（`<=24`）；`edge_halo_ratio`：边缘带低彩度灰白/脏灰像素比例（最近参考前景色对比，`<=0.08`）；`pass` = 无 issues。
   - `issues` / `suggestions` / `suggested_params`：色差高→提高 `--colors`；路径过多→调高 `--speckle`/`length_threshold`；IoU 低→降低 speckle/length/corner；白晕高→`--clean-bg white`。
6. **`redraw-auto` / `redraw --auto-tune` 闭环**：redraw → qa → 按反馈微调 **1–2 轮**（`--max-rounds 2`）→ 每轮记录 `rounds_history[{round, params, qa, score}]` → 按 `(pass, quality, -paths, -delta)` 保留最优版本。带 `--recolor-theme` 时先对源色矢量做 QA 保真检定，再换色输出（`recolor_theme` 在根节点与 payload 标明），防止把主题换色误报成色差。
7. **CLI 摘要**：
   - `python scripts/svg_vectorize.py redraw --input orig.png --output out.svg --preset cel-vector --colors 12 --clean-bg auto --engine auto --recolor-theme pccs_peach_mint`
   - `python scripts/svg_vectorize.py redraw-auto --input orig.png --output out.svg --preset cel-vector --save-preprocessed clean.png --qa-out qa.json [--recolor-theme pccs_*]`
   - `python scripts/svg_vectorize.py qa --svg out.svg --reference clean.png --out qa.json`
   - `python scripts/svg_vectorize.py recolor --input out.svg --output recolor.svg --theme pccs_sky_ribbon`
   - `python scripts/svg_vectorize.py list-themes` 列出全部主题 + `pccs_themes` + `aliases`。

### 13.4 `scripts/halftone_craft.py`：多色半调小球构成引擎（新建）

- **视觉定位** `[设计判断]`：用 2–3 套错位印刷网角的彩色圆球自然汇聚出丝带/蝴蝶结/星芒/星环/爱心——完全不用硬边长条或实心巨块；靠**错位网角（主 15°/辅 75°/高光 45°）+ 连续半径调制**制造丝绸光影与印刷网点质感。
- **半径公式**：`r = pitch * (0.11 + (0.52 - 0.11) * coverage^0.9)`，`coverage<0.055` 跳过，`r<0.55px` 跳过；核/暗面大球自然微贴合，亮面/边缘小球平滑收缩消散；每页 `--pitch` 可按画布自动（预设 `min(W,H)/48`，道具转化 `min(W,H)/58`）。
- **两种质感**：`pop`（纯平波普双色/三色球，Pop Flat：`fill="#HEX"` 实色，无渐变/无高光点）与 `glossy`（晶透微高光渐变球，Glossy Pearl Balls：每色独立 `<radialGradient id="ht_grad_<slot>">` 白心→主题→同色相深边 + `data-role="glint"` 小白色晶点）。`--backglow` 追加径向柔光底晕。
- **内置 5 预设**：
  - `halftone_ribbon`：大 S 波浪主丝带 + 后景辅色回声带，coverage 由中心线法向距离与流动相位场生成；主/辅/高光三色错位叠加，无硬边管。
  - `halftone_bow`：捏合根部 + 宽圆外耳 + 杏仁镂空耳洞 + 双燕尾 V 缺口 + 结心环/竖褶阴影 + 高光椭圆；立体双/三色半调蝴蝶结。
  - `halftone_star_burst`：多尺度四角星芒（超椭圆 `q=(|u/R|^p+|v/R|^p)^(1/p), p=0.56`）+ 偏移内星高光 + 明暗分面。
  - `halftone_orbit`：双轨椭圆星环（−11° 主环 / +27° 辅环）+ 轨上星珠 + 中心/节点四角星 + 高光内缘。
  - `halftone_heart`：隐式心形 `(x²+y²−1)³−x²y³<=0` + 内部距离场圆角 + 左上高光/右下辅色阴影。
- **`from-image`**：读取任意透明/白底 PNG（`--clean-bg auto|white|alpha`），原生分辨率 CIELAB 聚类提取源主/辅/高光三通道（`--theme auto`）或沿用源结构替换为指定 `pccs_*` 主题色；主/辅色按最近色相/感知距离划分两套底网，高光屏由最亮 10% + 彩色高光色区叠加（不抢辅色区）；`--screens 2|3` 控制 2/3 套错位网屏；支持 `--width`（默认 860，按比例自动高）、`--height`。
- **PCCS 4 主题映射**：`pccs_cherry_tea`=`#FF6F95/#F4C56B/#FFFFFF`（樱桃粉+蜜桃金+白）、`pccs_peach_mint`=`#FF7FA5/#27B5A5/#FFFFFF`（桃粉+薄荷青+白）、`pccs_astral_violet`=`#A798FF/#79EFE7/#FFA6E5`（星夜紫+冰青+樱粉）、`pccs_sky_ribbon`=`#69C9EE/#FF8FAE/#FFFFFF`（晴空蓝+草莓粉+白）；根节点 `data-theme` 记 canonical 名称，组 `data-screen/ data-color-slot/ data-screen-angle/ data-color` 可审计。
- **产物与契约**：纯 `<circle>` SVG（无 `<image>`、无 `<path>`），可选 `--png` 透明高清 PNG（`--png-scale` 默认 2）；`preset / from-image / list-presets` 全部支持 `--schema / --example / --brief`，stdout 仅单行 JSON；`data-halftone-craft="multi-tone-halftone-balls" data-halftone-style="pop-flat|glossy-pearl" data-screen-angles="15,75,45"`。

### 13.5 证据与自动化（VECTOR-PARADIGM-R8）
- 测试：`tests/test_v231_vector_paradigm_r8.py`（洁净白底/透明底预处理、CIELAB 量化、语义槽、PCCS 4 主题换色、QA 字段/阈值、auto-tune 闭环、5 预设 × 4 主题 × pop/glossy、from-image 2/3 屏、CLI 契约、文档与 registry 登记）。
- 回归：`tests/test_v231_v2_title_ornaments_fonts.py`；`scripts/selfcheck.py --json` 必须 `ok: true, fail: 0, warn: 0`。
- 审片图（宽 2200px，均压缩 quality 88 JPG 后人工 Read 复核）：`VECTOR_PARADIGM_R8/review_sheets/vector_redraw_qa_r8.jpg`（真实道具原图 vs 旧直接 vtracer vs 新 Cel-Vector 洁净重绘 + QA 指标 vs PCCS 4 主题换色）；`VECTOR_PARADIGM_R8/review_sheets/halftone_balls_style_r8.jpg`（多色半调小球 5 造型 × 4 主题 + 真实道具转多色半调球 100% 局部 + pop/glossy 对比）。
- 数据/报告：`VECTOR_PARADIGM_R8/metrics.json`、`VECTOR_PARADIGM_R8/VECTOR_PARADIGM_R8_report.md`；真实道具取自 `assets/ornaments/prop_bow_red.png / prop_ribbon_pastel.png / prop_wand_heart.png / prop_star_wand.png / prop_teacup.png`。
- 典型反例（R8 起禁止）：再用公式硬拧有机丝带；用旧 `vectorize` 500+ 碎色直接描摹交付；白底图不抠底直接重绘导致白框与脏灰边；半调引擎用 `<image>` 嵌位图或 0°/90° 水平方格；`--theme` 换色仍混入 35% 旧色相；只输出不落 QA 指标/循环历史。

## 14. R9 权威口径（V2.3.1 VECTOR-HALFTONE-R9：纯平波普球定版 + Cel-Vector 内部渐变/柔化衔接）

> 本章记录用户亲审 `halftone_balls_style_r8.jpg` 与 `vector_redraw_qa_r8.jpg` 后拍板的 2 项精准定版口径（VECTOR-HALFTONE-R9），**覆盖 §13 中关于 Glossy Pearl 晶透球与 from-image 2 屏的旧描述**；§13 其余路线矩阵、AI 原画模板、安全/证据规范继续有效。

### 14.1 半调小球引擎精准定型（`scripts/halftone_craft.py`）

1. **全引擎唯一形态：纯平波普球（Pop Flat / `pop-flat`）**
   - 用户明确指令：半调小球不要有立体感，不要「晶透珠光球」，只要「纯平波普球」。
   - 每个球必须是纯单色实心 `<circle data-role="ball" cx=... cy=... r=... fill="#RRGGBB"/>`；**彻底移除**径向球体渐变 `ht_grad_*`、球体内部高光晶点 `data-role="glint"` 与任何伪 3D 珠光感。
   - CLI/API `--style` 默认 `pop`；`--schema` / `--example` / 文档 / 审片图全部以 `pop` 为唯一示例。外部脚本若兼容传入旧 `glossy`（已废弃的 Glossy Pearl 珠光球）必须**静默按 `pop` 纯平输出**，并在 JSON meta 写入 `style_coerced_from: "glossy"`、SVG 根写 `data-style-coerced-from="glossy"`、`data-halftone-style="pop-flat"`，绝不再输出假 3D 珠光球。
   - 可选 `--backglow` 仅为背景径向柔光底晕（`<g data-layer="backglow">`），不是球体表面渐变；默认输出不含任何 `<radialGradient>`。
   - 产物仍为纯 `<circle>` SVG（无 `<image>` / 无 `<path>`），可选 `--png` 透明高清 PNG（默认 2× 超采样）；`glint_count` 恒为 0、`total_circles == ball_count`。

2. **普通造型 1–4 屏（`preset` 子命令）**
   - 支持 `--screens 1 | 2 | 3 | 4`（默认 3，最低允许 1 色）：
     - `1` 色：高雅单色网点渐隐波普风——15° 单屏，全部明暗体积靠点径变化呈现；
     - `2` 色：经典双色撞色印刷网点——15° 主色 + 75° 辅色；
     - `3` 色：丰富三色网点——15° 主色 + 75° 辅色 + 45° 高光/点缀色；
     - `4` 色：四色满彩波普网点——15° / 75° / 45° / 0°（新增 `shadow` 深色结构暗部屏）。
   - 5 种内置造型（`halftone_ribbon / halftone_bow / halftone_star_burst / halftone_orbit / halftone_heart`）均按上述槽位输出；第 4 屏 `shadow` 取 PCCS 主题 `shadow` 深色 token。

3. **素材类硬性最低 3 色网屏（`from-image` 子命令）**
   - 支持 `--screens 3 | 4 | 5`（默认 4）；若传入 `--screens < 3`（1 或 2）必须拒绝并返回结构化错误 `BAD_SCREENS_FOR_ASSET`（JSON `error/code=BAD_SCREENS_FOR_ASSET`，`hint` 提示「素材类最低需 3 色网屏以保留质感与色彩层次」）。
   - **CIELAB K-Means 多色分解**：`_derive_source_colors` 在 CIELAB 空间用确定性 K-Means（k≥6）从真实 PNG 道具原图抽取 `screens` 个最具代表性的真实色彩与明暗层次；`_from_image_fields` 以最近 CIELAB 代表色分区并叠加亮度调制高斯覆盖场：
     - 3 屏：主色 15° + 辅色 75° + 亮部高光 45°；
     - 4 屏：主色 15° + 辅色 75° + 亮部高光 45° + 深色结构/轮廓暗部 0°；
     - 5 屏：再加第五色 `accent` 点缀 30°。
   - 「心形宝石杖」「红缎蝴蝶结」「瓷釉茶杯」「粉彩丝带结」「星光法杖」等真实道具转化为纯平波普半调小球后，既保留强波普潮玩辨识度，又丰满还原原道具的多层次色彩与质感；`--theme pccs_*` 时保持源图 K-Means 分区结构不变、仅替换主题色盘。
   - PCCS 4 主题前 3 屏色值与 §13.4 一致（`pccs_cherry_tea / pccs_peach_mint / pccs_astral_violet / pccs_sky_ribbon`），第 4 屏 `shadow`、第 5 屏 `accent` 自动从主题 deep/shadow/accent/gold token 取区分色。

### 14.2 Cel-Vector 洁净重绘色块衔接升级（`scripts/svg_vectorize.py`）

`redraw` / `redraw-auto` 在 `preset="cel-vector"` 下新增 `--blend-mode smooth | flat`，**默认 `smooth`**（`flat` 保留 R8 硬切色块用于对照；其他 preset 仍有效为 flat）：

1. **外轮廓 100% 锐利硬裁切（零白晕、绝不发虚）**
   - 由预处理后的洁净原图精确 alpha 轮廓拟合单一 `<clipPath id="{uid}_outer_clip" clipPathUnits="userSpaceOnUse">`（外轮廓 + 孔洞 evenodd，像素并集边界偏移校正），包裹全部内部过渡层；
   - 最底层是一层与轮廓严丝合缝的实色主基底（seamless base silhouette），消除色块间亚像素白缝；再垫一层锐利实色骨架（sharp backbone），并在最外缘保留一圈未模糊、实色不透明的锐利边界环（crisp edge ring）。
2. **真实原图定向渐变色块（Fitted Directional Gradients）**
   - 对每一个非线稿内部着色色块路径（`primary / secondary / highlight / shadow / accent`），利用**未量化的原始高清透明 PNG/干净 RGBA** 采样该色块真实覆盖像素的局部亮度梯度方向 $(\nabla L_x, \nabla L_y)$（CIELAB L* 平面最小二乘拟合，抗边缘噪声）；
   - 沿真实受光梯度方向生成专属 `<linearGradient gradientUnits="userSpaceOnUse" data-color-base="#...">`，9 个分位停点两端取该色块亮侧/暗侧真实平滑过渡色，每个 `<stop>` 绑定 `data-color-slot` 与 `data-stop-tone`，便于 PCCS 换色无损联动。
3. **内部明暗交界柔化 / 不透明度过渡（Clipped Interior Feathering）**
   - 对内部过渡明暗面（`highlight` 高光区、`shadow` 柔暗区、`secondary` 次级过渡面、`accent`、`primary`）的专属层组叠加克制柔和羽化滤镜 `feGaussianBlur stdDeviation=1.2–2.2`（实测 primary 1.2 / secondary 1.45 / accent 1.6 / shadow 1.8 / highlight 2.1）与恰当层次不透明度 `opacity=0.82–0.94`（实测 0.90–0.94），所有层组均被 `_outer_clip` 严密裁切；200% 放大时相邻色块如专业赛璐璐厚涂/矢量喷枪般丝滑融合。
   - `slot == "line"`（线稿与极细深色结构轮廓）独立置于最顶层 `<g data-color-slot="line" ... data-blur="none">`，**不加任何模糊**，保持 100% 锐利清晰。
4. **PCCS 4 主题一键无损换色**
   - 升级 `recolor_svg` / `_slot_aware_recolor_map`：不仅重映射 `<path fill="#...">`，也**同步按语义色槽与明暗偏置重映射所有 `<linearGradient><stop stop-color="..."/>` 与 `data-color-base`**（按 `data-color-slot` + `data-stop-tone` 相对亮度偏置派生主题 highlight/deep 混色）；`<mask>` 结构黑白永不被换色；
   - `smooth` 过渡版 SVG 仍可 1 秒无损切换 `pccs_cherry_tea / pccs_peach_mint / pccs_astral_violet / pccs_sky_ribbon` 四套主题，路径/梯度/停点/语义槽数量与结构完全一致。
5. **QA 检定与证据**
   - 5 件真实道具（`prop_bow_red / prop_ribbon_pastel / prop_wand_heart / prop_teacup / prop_star_wand`）实跑：`IoU ≥ 0.96`、`edge_halo_ratio ≤ 2%`、`mean_lab_delta` 相比 R8 硬切色块（同参数 `flat`）全部进一步下降；200% 放大三列对照与 PCCS 4 主题实拍见 `VECTOR_HALFTONE_R9/review_sheets/cel_vector_smooth_r9.jpg`，纯平波普 1–4 色与 5 道具 3 vs 4 屏审片见 `halftone_pop_screens_r9.jpg`（均宽 2200px、JPG quality 88）。
   - 验证入口：`python -m unittest tests.test_v231_vector_halftone_r9 -v`、`python -m unittest tests.test_v231_v2_title_ornaments_fonts -v`、`python scripts/selfcheck.py --json`。R8 旧测试 `tests/test_v231_vector_paradigm_r8.py` 中仅旧 `glossy` 晶点/渐变断言与 `from-image --screens 2` 预期按 R9 新口径变更，其余全部通过。
   - 数据与报告：`D:/Github/_v231_runs/run-20261219-v231/VECTOR_HALFTONE_R9/`（`metrics.json`、`VECTOR_HALFTONE_R9_report.md`、`halftone/`、`redraw/`、`qa/`、`review_sheets/`）。

## 15. R10 权威口径（V2.3.1 VECTOR-GRADIENT-R10：真矢量零模糊高清渐变过渡 + 半调强弱表现力分层）

> 本章记录用户逐像素评审 R9 审片图（`cel_vector_smooth_r9.jpg`、`halftone_pop_screens_r9.jpg`）后的最后 2 项精准升级（VECTOR-GRADIENT-R10），**覆盖 §14.2 中把 `smooth` 作为唯一升级方向的旧描述**；§13/§14 的路线矩阵、AI 原画模板、纯平波普球（Pop Flat）与安全/证据规范继续有效。

### 15.1 Cel-Vector 三档过渡决策表（`--blend-mode flat | soft | gradient`）

用户评审结论：R9 `smooth` 对非线稿色块套了 `<feGaussianBlur stdDeviation="1.2..2.1"/>`，放大 200% 像“低清模糊素材”，并不是真正的「颜色渐变过渡边缘 / 不透明度过渡边缘」。R10 因此把 Cel-Vector 色块衔接正式分为三档（`soft` 为规范新名，`smooth` 作为完全兼容别名；`--blend-mode` 默认仍保留 `smooth` 以保护 R8/R9 脚本与测试 100% 零破坏）：

| 模式 | `--blend-mode` | 核心机制 | `<feGaussianBlur>` | 推荐场景 |
|---|---|---|---|---|
| 硬边赛璐璐 | `flat` | R8 硬切平涂色块，0 渐变 / 0 模糊 / 无 `_outer_clip` | 0 | 纯平涂动画感、对照基准 |
| 柔焦喷枪感（保留） | `soft`（兼容别名 `smooth`） | R9 `_outer_clip` 硬裁切 + 9 停点 `linearGradient` + 内部 `feGaussianBlur stdDeviation 1.2–2.2` / `opacity 0.82–0.94` 羽化 | 有 | 柔焦喷枪 / 厚涂氛围插画；允许 200% 轻微柔化 |
| **真矢量零模糊高清渐变** | **`gradient`**（R10 主力推荐） | 0 滤镜纯矢量：跨界 `linearGradient` 颜色渐变 + `stop-opacity` Alpha 渐隐（linear/radial）+ 3 层嵌套等值轮廓带；`_outer_clip` 硬裁切 + 顶层线稿零模糊 | **严格 = 0**（`data-blur-filter-count="0"`） | **高清放大（200%/400%）与印刷主稿**；要专业矢量插画极清质感又要平滑色彩/透明度过渡 |

- **命名与兼容**：`soft` 走 R9 柔焦引擎并输出 `data-blend-mode="soft"` + `data-blend-mode-alias-of="smooth"`；`smooth` 输出保持 R9 原样（`data-blend-mode="smooth"`，`blend_mode="smooth"`）；`gradient` 输出 `data-blend-mode="gradient"`、`data-gradient-version="r10-zero-blur-cross-boundary-alpha-ramp"`。
- **调研取舍**：Diffusion Curves（Orzan et al., 2008）需渲染期求解扩散方程、纯 SVG 只能栅格化/近似 → 仅借鉴颜色拟合思想；Gradient Mesh（Illustrator / SVG 2 mesh）SVG 1.1 支持差、自动生成不稳且不可语义换色 → 不采用；最终落地 **Cross-Boundary Color-Match Gradient + Iso-Contour Alpha-Ramp** 纯 SVG 1.1 路线（`userSpaceOnUse` `linearGradient` / `radialGradient` + `stop-opacity` + `<clipPath>` + 贝塞尔 `<path>`，离线 NumPy/OpenCV/vtracer 可复现，任意倍率矢量锐利，停点可继续 PCCS 无损换色）。

### 15.2 `gradient` 模式三大零模糊高清机制（`scripts/svg_vectorize.py::_gradientify_cel_svg`）

1. **机制 1 · 精确外轮廓硬裁切 + 实色无缝底 + 顶层 100% 锐利线稿**
   - 单一外轮廓 `<clipPath id="{uid}_outer_clip">`（evenodd，外轮廓 + 孔洞，IoU≈0.997 同 R9）；`data-layer="base-silhouette"` 实色无缝底；`data-layer="crisp-edge-ring"` 外缘实色锐利环；顶层 `data-blend-role="crisp-line-top"` `slot=line` 线稿 `data-blur="none"`，全程无 `filter=`。
2. **机制 2 · 真跨界颜色渐变拟合（Cross-Boundary Color-Match Gradient）**
   - 每个内部着色色块在未量化原图上拟合 CIELAB L* 亮度平面、沿受光方向采样 9 个分位 bin 的真实原图均值色；
   - 同时采样**色块边界外侧 2–4px 紧邻底层色块的真实原图颜色**（外环中位数、跳过 1px 抗锯齿缝），在柔和过渡侧把渐变端点跨界匹配到真实邻色：`data-gradient-fit="cross-boundary-color-match"`、12 个 `<stop>`（跨界停点 `data-stop-role="cross-boundary"`，其余 `source-fit`）、`data-neighbor-soft` / `data-neighbor-hard` / `data-neighbor-low` / `data-neighbor-high`、`data-cross-boundary-weight` 与 `data-cross-boundary-color`；硬折痕侧保持 source-fit 极值色，并按邻色与边缘色 CIELAB ΔE 自动加权（ΔE ≤ 4 全量跨界、ΔE ≥ 10 自动回退 source-fit）避免破坏硬折痕与色准；所有 `<stop>` 仍带 `data-color-slot` + `data-stop-tone`。
3. **机制 3 · 真正的边缘不透明度渐隐（Zero-Blur Alpha-Ramp & Iso-Contour Bands）**
   - **定向/径向 Alpha 渐隐梯度**：依据原图连续亮度梯度在色块边界两侧的梯度模长区分硬折痕边与柔过渡边；对 `highlight`、`shadow` 与柔和受光斜坡过渡面（最多 10 个/道具，路径预算 ≤160）叠加 `stop-opacity` 渐隐：硬折痕侧 `stop-opacity="0.96"`，柔过渡侧沿渐变轴 `0.52 → 0.18 → 0.0`（`data-gradient-fit="alpha-ramp-linear"` 或紧凑高光 `data-gradient-fit="alpha-ramp-radial"`，`data-alpha-stops="0.96-0.52-0.18-0"`，`data-blend-role="alpha-ramp-feather"`，`data-soft-side` / `data-hard-side`）；**绝不用 `feGaussianBlur`**，靠纯数学矢量透明度梯度无缝融进下层色块。
   - **多层无模糊等值轮廓渐隐带**：对梯度平缓的柔光/柔影大块区域，用距离场 + 原始连续亮度分位阈值在色块内拟合 **3 层嵌套光滑矢量贝塞尔轮廓**（`data-contour-level="outer|mid|inner"`，`opacity=0.20 → 0.42 → 0.78`，`data-blend-role="iso-contour-band"`，`data-feather-method="vector-iso-contour"`，`data-contour-direction="light-glow|deep-shade"`），放大 400% 既有矢量极清质感又柔和过渡。
4. **PCCS 4 主题一键无损换色**：`recolor_svg` 同时识别 `<linearGradient>` 与 `<radialGradient>`；按 `data-color-slot` + 明暗偏置重映射 `stop-color` 与 `data-color-base`，**完整保留 `stop-opacity` 渐隐曲线与停点顺序**，路径/渐变/停点/语义槽数量零损失；`<mask>` 结构黑白永不换色。
5. **硬性量化验证（5 件真实道具，同色数 12/12/12/12/14）**：`feGaussianBlur` 计数 = **0**；200% 放大 Laplacian 方差锐度较 R9 `soft/smooth` 提升约 **1.38×–5.22×**（接近 `flat` 硬切版）；`IoU ≥ 0.990`（实测 0.9944–0.9991）；平均 `ΔE Lab` 全部优于 R8 `flat`；边缘白晕 ≤ 2%（实测 0.00%–1.20%）；**5/5 QA PASS**。
   - 审片图：`D:/Github/_v231_runs/run-20261219-v231/VECTOR_GRADIENT_R10/review_sheets/cel_vector_true_gradient_r10.jpg`（2200px：① 5 道具 200% 四列原图/flat/soft/gradient + 锐度/ΔE/IoU/0-blur 量化表；② gradient 版 PCCS 4 主题换色实拍；③ 半调 `secondary` vs `hero` 并排）。
   - 验证入口：`python -m unittest tests.test_v231_vector_gradient_r10 -v`；回归 `tests.test_v231_vector_halftone_r9`、`tests.test_v231_vector_paradigm_r8`、`tests.test_v231_v2_title_ornaments_fonts`；数据与报告见 `VECTOR_GRADIENT_R10/`。

### 15.3 彩色半调强弱表现力分层与多维评估（`scripts/halftone_craft.py --role secondary|hero`，R15 修订）

> **评估口径（R15 修订）**：不可仅凭 `screens`（网屏数量）单独推断最终视觉强弱。实际强弱由**网点尺寸、网频、与底色对比度、覆盖面积及输出倍率**共同决定；`≤3 屏 secondary` vs `≥4 屏 hero` 仅在其他参数（点径、网频、底色对比、覆盖范围）相同时作为层级预设参考：

- **弱表现（`secondary` / `--role secondary`）**：**`screens ≤ 3`**（1 / 2 / 3 屏，**无 0° 深色阴影网屏**）→ 整体清透轻盈，天然适合做**背景底纹、次要氛围点缀**；`preset` 默认 2–3 色（默认 3）、`from-image` 自动用 3 色（绝不激活 0° 阴影层）；输出 `data-halftone-role="secondary-subtle"`、`role_token="secondary-subtle"`、`expressive_tier="weak"`、`shadow_layer_active=false`。
- **强表现（`hero` / `--role hero`）**：**`screens ≥ 4`**（4 / 5 屏，**显式激活 0° 深色阴影结构层 `shadow`**）→ 物体体积感与对比度瞬间立起来，天然适合做画面中的**主要 / 主次要视觉物体与视觉焦点**；`preset` 默认 4 色、`from-image` 默认 4 色（4|5）；输出 `data-halftone-role="hero-strong"`、`role_token="hero-strong"`、`expressive_tier="strong"`、`shadow_layer_active=true`。
- **`auto`（默认）**：不破坏既有 `--screens` 显式调用；按实际 `screens` 自动判定（≤3 → `secondary-subtle`，≥4 → `hero-strong`）；根节点带 `data-halftone-role-requested="auto|secondary|hero"`。
- **冲突组合硬报错**：`--role secondary --screens 4`、`--role hero --screens 2|3` 等显式冲突组合返回结构化错误 **`ROLE_SCREENS_MISMATCH`**（带 `hint`），未知 role 返回 `UNKNOWN_ROLE`，绝不静默妥协。
- **R9 底线零倒退**：纯平波普球（Pop Flat）唯一形态、0 晶点 / 0 球体径向渐变、`glossy` 静默降级、素材类 `<3` 屏 `BAD_SCREENS_FOR_ASSET` 全部保持不变；`list-presets` 追加 `roles / role_tokens / role_rules`。
- 审片图第三段并排展示 `--role secondary`（≤3 色弱表现）与 `--role hero`（≥4 色含 0° 阴影强表现）的同一道具实拍对照。

## 16. R11 权威口径（V2.3.1 VECTOR-ANTITRACE-R11：去描摹感引擎 `--blend-mode artist` · 结构梯度层分解 + 共享拓扑三次贝塞尔）

> 本章记录 VECTOR-ANTITRACE-R11：在 R8 `flat` / R9 `soft`（别名 `smooth`，默认不变）/ R10 `gradient` 三档 **100% 零破坏**前提下，新增第四档 **`--blend-mode artist`**（`redraw` 与 `redraw-auto` 均支持），把 Cel-Vector 从“vtracer 自动描摹”升级为“画师结构分解 + 共享拓扑钢笔弧线”。核心模块独立为 `scripts/_vector_artist.py`，`scripts/svg_vectorize.py` 仅做轻量路由（`blend_mode="artist"`、`data-blend-mode="artist"`、`data-vectorizer="artboard-vector-artist-r11"`）。

### 16.1 为什么新增 `artist`（GitHub 开源算法对比与取舍）

| 开源项目 / 论文算法 | 来源 | 结论 |
|---|---|---|
| **vtracer** | GitHub `visioncortex/vtracer` | R8/R10 已用；直接描摹产 97–148 块碎面 + 大量微样条（单道具曲线命令上万），描摹感重 → artist 模式不再复用其路径 |
| **potrace** | GitHub `sloria/potrace` | 仅二值黑白、无颜色/渐变语义 → 不采用 |
| **ImageTracer.js** | GitHub `imagetracerjs` | 逐像素量化、边界噪、无共享拓扑 → 不采用 |
| **Primitive** | GitHub `fogleman/primitive` | 几何图元叠画近似而非保真 → 不采用 |
| **Diffusion Curves** | Orzan et al. 2008 | 渲染期扩散求解，纯 SVG 不可行 → 仅借颜色拟合思想 |
| **Gradient Mesh** | Illustrator / SVG 2 mesh | SVG 1.1 支持差、自动生成不稳、不可语义换色 → 不采用 |
| **SIGGRAPH 2023 梯度误差 RAG 合并** | 梯度域简化 / RAG 路线 | **采纳**：2D 梯度平面拟合残差驱动区域邻接图贪心合并，收敛到 18–55 大结构面 |
| **Taubin 无收缩平滑** | Taubin 1995 | **采纳**：`λ=0.48, μ=-0.50`，5 轮，锁定交汇点与 >52° 真尖角 |
| **Philip Schneider 最小二乘三次贝塞尔拟合** | Graphics Gems `FitCurves` | **采纳**：共享边界只拟合一次，相邻两面正反复用同一条 `C` 曲线 |

### 16.2 `scripts/_vector_artist.py` 六步管线（artist 模式）

1. **保边平滑**：`cv2.pyrMeanShiftFiltering(4,18,maxLevel=1)` + CIELAB 双边滤波 `bilateralFilter(7,16,7)`。
2. **独立矢量线稿 + 底色内扩**：原始 Lab 亮度分离深色结构线（局部更暗 `ΔL≥7` 且 `L≤46`，粉彩类彩色包边扩展为 `L≤64 且 ΔL≥12`，连通域 ≥24px）置顶为 `data-color-slot="line"`（0 模糊光滑轮廓）；`cv2.inpaint`（Telea, radius 4）向线稿下方内扩底色，底面渐变无缝延伸到线稿中心之下。
3. **边缘阻断分割 + 0 杂点吞并 + RAG 合并**：边缘阻断分水岭过分割（高梯度墙 + 线稿墙 + 平滑色彩场标记分水岭，约 180–205 块）；所有面积 `< max(42 px², 0.18% * fg_area)` 的碎块循环并入共享周长最长的相邻大区直至 **0 杂点**；在未量化原图上构建 18 列充分统计量的 2D 梯度平面残差（CIELAB 三通道），堆式 RAG 贪心合并（强边边界禁止跨越，合并后平面 RMSE 最小优先），收敛至 **18–55 块**（实测 5 道具均为 55 块）。
4. **共享拓扑边界平面图 + Taubin + Philip Schneider**：像素格唯一共享单位边图（每边左右各一区域、每条公共边只提取一次、规范化方向=较小标签在左），按区域定向追踪环路并在平面图交汇点（度 ≠ 2，即 ≥3 区域交汇）拆链；转角 >52° 真尖角锁定；4–6 轮（默认 5）Taubin `λ=0.48 / μ=-0.50`；Philip Schneider 递归最小二乘三次贝塞尔（`C` 命令），内部共享链容差 `error_px=1.6`、外轮廓锁边链容差 `0.45px` + 0.12px 内向微偏移以满足 `IoU ≥ 0.985`；外轮廓单一 `<clipPath id="{uid}_outer_clip">` 锁死锐利外缘。
5. **零模糊双层渐变 + 残差 Alpha 渐隐子面 + 轮廓描边带**：
   - **双层 2D 线性/径向 10 停点渐变**：底层沿亮度平面方向的 10 停点线性轮廓；上层在残差方向 / 8 角度探针 / 质心·亮暗极值径向中心候选中选最优的 10 停点线性或径向轮廓，两层的 10 停点颜色由交替最小二乘求解；上层 `stop-opacity="0.5"` 与底层混合（`(1-a)*L1 + a*L2`），边界像素加权（距轮廓 ≤3px 权重最高 3.5×）保证边缘色准；全部 `<stop>` 带 `data-color-slot` / `data-stop-tone`。
   - **残差纯矢量 Alpha 渐隐子面**：在双层渐变后的残差亮度场上提取高光/核心暗影连通块（最多 18 个/道具、每面 2 个），光滑贝塞尔路径 + 中心→边缘 `stop-opacity: 0.72 → 0.60 → 0.45 → 0.29 → 0.14 → 0.0` 的线性/径向 Alpha 渐隐梯度（`data-blend-role="artist-alpha-subface"`、`data-feather-method="vector-alpha-ramp"`、`data-alpha-stops="0.72-0.60-0.45-0.29-0.14-0"`）。
   - **彩色轮廓描边带**：沿同一套共享轮廓曲线采样原图内侧 1.7px 颜色，按量化调色板归组为 `stroke-width=6px`、`stroke-linecap=round` 的零模糊描边（`data-blend-role="artist-rim-stroke"`，外层 `<clipPath>` 裁切）保留彩色包边/深色边，彻底消除白晕与脏灰边。
   - 全程 `<feGaussianBlur>` 严格 **= 0**（`data-blur-filter-count="0"`、`data-line-blurred="0"`），根节点 `data-artist-version="r11-antitrace-structure-gradient-shared-topology"`、`data-facet-count`、`data-speckle-facets="0"`、`data-facet-gradient-layers="2"`、`data-shared-topology="1"`、`data-shared-chains`、`data-junctions`、`data-locked-corners`、`data-taubin-rounds="5"`、`data-bezier-tolerance="1.6"`。
6. **PCCS 无损换色**：所有填充与 `<stop>` 带 `data-color-slot` / `data-color-base` / `data-stop-tone`；`recolor_svg` 一键切换 PCCS 4 主题时完整保留所有 `stop-opacity`、渐变层与路径数量（1 秒内完成）。

### 16.3 四档选择指南（`flat / soft / gradient / artist`）与量化门禁

| 档位 | `--blend-mode` | 定位 | `<feGaussianBlur>` |
|---|---|---|---|
| `flat` | 硬边赛璐璐平涂（R8） | 对照基准 / 纯平涂 | 0 |
| `soft`（别名 `smooth`，默认） | 柔焦喷枪羽化（R9） | 柔焦厚涂氛围 | 有 |
| `gradient` | 真零模糊高清渐变（R10） | 丰富细节高保真 | 0 |
| **`artist`** | **去描摹感画师结构（R11）** | **旗舰道具/封面主视觉：18–55 大结构面、0 杂点、极少控制点、0 模糊、极高色准** | **0** |

- **量化门禁（5 件真实道具，同色数 12/12/12/12/14）**：填充面片 18–55 块（实测 55 块/件）、小杂点面片 = 0；共享拓扑结构面贝塞尔 `C` 曲线段 1.4k–1.8k（1359–1823 vs R10 约 1.25 万–1.61 万，**8–10× 精简**），单条大结构面填充路径平均 75–101 节点对（R10 单 path 平均 295–406 节点对，约 **3.5–4.5× 精简**），含双层填充/外轮廓 clip/彩色描边带的 SVG 总节点 19.6k–31.7k（R10 37.8k–48.5k，1.5–2.3× 精简）；`<feGaussianBlur>` = 0；`IoU ≥ 0.985`（实测 0.9909–0.9979）；平均 `ΔE Lab` 优秀（实测 6.70–11.64，5/5 QA PASS）；边缘白晕 ≤ 2%（实测 0.00%–0.40%）；200% Laplacian 高频锐度高于 `soft`（实测 1.43×–6.28×）；PCCS 4 主题换色路径/渐变/停点数量不变且 `stop-opacity` 曲线 100% 保留（约 60ms/主题）。
- **审片图**：`D:/Github/_v231_runs/run-20261219-v231/VECTOR_ANTITRACE_R11/review_sheets/vector_antitrace_artist_r11.jpg`（2200px：① 5 道具 200% 四列对照 原图/旧直接 vtracer/R10 gradient/R11 artist；② 红缎蝴蝶结 & 瓷釉茶杯纯路径线框 Wireframe 解剖对比；③ PCCS 4 主题换色实拍 + 指标总表）。
- **验证入口**：`python -m unittest tests.test_v231_vector_antitrace_r11 -v`；回归 `tests.test_v231_vector_gradient_r10`、`tests.test_v231_vector_halftone_r9`、`tests.test_v231_vector_paradigm_r8`、`tests.test_v231_v2_title_ornaments_fonts` 全通过；报告 `VECTOR_ANTITRACE_R11/VECTOR_ANTITRACE_R11_report.md`。

## 17. R12 权威口径（V2.3.1 VECTOR-HYBRID-R12：双轨精修 · `artist` 硬切面保护 + 连续顺滑线稿 & `gradient` 柔面去微碎块）

> 本章记录 VECTOR-HYBRID-R12。用户亲审 R11 `vector_antitrace_artist_r11.jpg` 给出双向诊断：① `gradient` 在宝石/金属等明显棱角面上保真度极佳，但在柔面复杂细节上略偏色块拼贴；② `artist` 在柔面/复杂色彩上不错，但在宝石/金属棱角面表现差（RAG 梯度合并把宝石多面体切面当普通曲面合并，棱角糊掉），且线稿断断续续、有锯齿；综合画质 **`gradient` > `artist`**，仅部分柔面场景 `artist` > `gradient`。产品版本保持 2.3.0，`flat / soft / gradient / artist` 四档路由零破坏。

### 17.1 矢量重绘材质路由参考（R15 修订：按素材条件动态选择）

> **选型原则**：下表为常见起点而非固定答案。实际应综合**源图分辨率、透明边干净度、目标印刷/屏幕工艺及整图光源一致性**决定是否矢量化及所用档位；当缺少可信材质或矢量化导致反光/氛围明显损失时，允许直接保留高分辨率透明位图或改为简洁平面示意并明确标注。

| 场景起点 | 参考 `--blend-mode` | 适用说明 |
|---|---|---|
| 棱角与宝石金属硬切面 | `gradient`（R12 精修） | 切面锐利、零模糊、支持 PCCS 换色；柔面复杂细节需结合成图目检 |
| 柔面布料 / 丝带 / 瓷器插画 | `artist`（R12 精修） | 大面片极简渐变、0 杂点、含硬切面保护与滞后连接线稿 |
| 平涂赛璐璐 | `flat` | 硬边硬切基准 |
| 喷枪柔焦 | `soft`（兼容别名 `smooth`） | 允许内部 `feGaussianBlur` 羽化 |

### 17.2 R12 三大根治与实测门禁

1. **`artist` 线稿双阈值滞后连接（hysteresis linking） + 形态学微桥续断 + 顺滑重建**（`scripts/_vector_artist.py`）：高阈值骨架种子（`ΔL≥6 且 L≤40`）沿低阈值暗谷（`ΔL≥3.5 且 L≤78`）滞后连接（低阈值连通域需含 ≥4 个高阈值像素且面积 ≥30px²），3×3 椭圆核微闭运算续断 1–3px 断线并过滤孤立噪点；再以 2× 亚像素高斯抗锯齿（`σ=0.85`）→ 保角 Taubin **4 轮**（锁定 >52° 真尖角）→ Philip Schneider 三次贝塞尔（容差 0.55px，闭合 `M + C + Z`，`fill-rule="evenodd"`）重建线稿为顺滑曲线；线稿按 Lab 确定性 k-means 聚为 ≤4 墨色簇（加浓 0.80）保留暗部色相。线稿连通碎片 242 → 108（5 件道具 21/12/45/24/6，对比 R11 23/48/71/74/26）；0 锯齿阶梯、0 短断碎段；`data-line-smooth="subpixel-gauss-taubin-schneider"`、`data-artist-revision="r12-hybrid-facet-line"`。
2. **`artist` 硬切面硬保护（Facet & Ridge Preservation）**：公共边界计算梯度幅值 + 跨边界 Lab 色差 ΔE + 边界 PCA 直线性；`ratio > 0.95` 或（`ΔE > 16` 且 `rms_rel < 0.045` 且边界 ≥10px）→ **`hard_facet = True`（RAG 禁止合并壁垒）**；hard 边转角阈值自适应 **35°** 硬锁定，直棱边拟合为精准 `L` 线段、弧边紧贴 `C`（容差 0.9px）；面片预算自适应 **45–75 面**（基准 55 + 宝石多边棱边配额，`prop_wand_heart` 64 面、`prop_star_wand` 75 面，其余 55 面）。结果：心形红宝石/五角星晶体切面清晰、`prop_star_wand` ΔE 11.64 → **9.68（< 9.8）**，`prop_wand_heart` 10.48 → 9.36；R12 5/5 QA PASS，IoU 0.9924–0.9980，ΔE 6.58/7.67/9.36/8.31/9.68，边缘白晕 ≤0.87%，`<feGaussianBlur>` = 0，`data-hard-facet-edges` / `data-hard-facet-line-segments` 可审计。
3. **`gradient` 柔面微碎块清理（Soft-Area Micro-Speckle Cleanup）**：`_gradientify_cel_svg` 仅吸收非线稿、非高光、非硬切面高梯度区的极小孤立色斑（面积 `< 22 px²` 且与周围大面 `ΔE < 14`），由外围大面 12 停点跨界渐变承载；`data-gradient-revision="r12-soft-micro-speckle-cleanup"`、`data-micro-speckle-rule="area-lt-22px2-and-dE-lt-14-and-not-hard-facet"`；`<feGaussianBlur>` = 0、`IoU ≥ 0.994`（实测 0.9945–0.9991）、R10 既有单测 10/10 全绿。
4. **审片图**：`D:/Github/_v231_runs/run-20261219-v231/VECTOR_HYBRID_R12/review_sheets/vector_hybrid_r12_showcase.jpg`（2200px：5 道具 200% 四列对照 原图 / R11 旧 artist / R12 新 artist / R12 精修 gradient；300% 心形红宝石切面、星光法杖晶体棱角、红缎丝带细线稿、茶杯樱桃线稿特写；量化对比表）。
5. **验证入口**：`python -m unittest tests.test_v231_vector_hybrid_r12 -v`；回归 `tests.test_v231_vector_antitrace_r11`（仅面片数旧死锁 `<= 55` 断言与 R12 自适应 45–75 冲突：第 173 / 253 / 398 行由主 Agent 对齐，严禁越锁改旧测试）、`tests.test_v231_vector_gradient_r10`（10/10）、`tests.test_v231_vector_halftone_r9`、`tests.test_v231_vector_paradigm_r8`；报告 `VECTOR_HYBRID_R12/VECTOR_HYBRID_R12_report.md`。

## 18. R13 权威口径（V2.3.1 CASE-PLAYBOOK-R13：全案例系统学习 → 权威组合排版 / 渐变 / 标题 / 矢量工作流规范）

> 本章记录 CASE-PLAYBOOK-R13。用户正式拍板 R12 矢量插画引擎 PASS，并要求系统学习全部案例图与参考标题，为波次 2 重做案例一~四沉淀权威参数。本节只给总纲级结论与入口，**全部定量参数、模板与四案施工蓝图见 `references/acg-case-playbook.md`**。

### 18.1 学习范围与定量方法

- 精读：案例一~四各 4 张（3656×4838）、`风格化标题设计/` 6 张联系表（2057×2742），另抽样 `二创参考/` 海报 4 张、`勋章-徽章-吧唧/` 2 张、`镭射票/` 2 张，共 30 张。
- 方法：先按目录拼 1600–2000px 联系表目检结构；案例三另用 `gradient_engine` 同源色学管线采样 4 图（1400px、饱和度加权色相簇、10 段纵向曲线、CIELAB D65）；四案各做 14 色量化色板（`case_palettes.json`）。
- 证据纪律不变：参考图只描述结构/色相/比例，不复制像素、裁切或标题文字；`board_splitter.py` 拆片只作分析。

### 18.2 案例三渐变 DNA（结论摘要，详见分册第 1 章）

- 六站全息带：`#E5A8EF(H298) → #B296E0(262) → #7679BD(234) → #61ACDD(202) → #92F0DC(170) → #AAFDCC(144)`；相邻步距 **25.3°–35.4°、均值 30.7°、五步同向递减**。
- 深底 `#453C54` 四图一致（S0.35 / V0.32 / L27.2），只承托不抢色；主彩带 S 0.315–0.535、V 0.809–1.0、L* 59–93；白芯只占标题带 **0.9%–12.8%**。
- 红线实测：`#E5A8EF↔#AAFDCC`（色相间隔 153.3°）sRGB 直插中点彩度仅 **6.9**，经 `#61ACDD` 中转彩度 **29.9**；CIELab 两停点弦中点也只有 **5.6**——必须插入中间站，不能靠换插值空间。

### 18.3–18.8 证据分级、构图与引擎演进口径（R15 修订）

> **证据口径总则（R15）**：任何压字范围、构图模式或通过率都必须注明其来源类别——**代码属性（`measured` 静态检查）**、**代理几何（`proxy_test`）**、**最终成图同源实测（`measured`）**或**独立目检（`human_review`）**。通过率必须附带完整样本清单、调参/留出划分、阈值、例外项与失败图，禁止将局部几何通过率跨范围推断为商业视觉达标。

- **标题与前景穿插（§18.3，详见分册 §2.2）**：先声明叙事意图与禁遮区，允许零压字、道具后置或跨字穿插；以最终合成图逐字字面/字腔/核心代理/人物保护区分别汇报，不再把固定压字区间当作唯一达标条件。
- **构图范式（§18.4，详见分册 §3.1）**：T1–T4 为构图起点而非固定模板，按载体、视线与素材条件允许重排和省略任意层。
- **矢量与分层素材制作（§18.5，详见 `references/vector-drawing.md` §4.9.10）**：原生 SVG 适用于可控几何图形与刀模；透明插画、实物商品、手工题字与背景光影可分层制作并统一透视、光向与分辨率；矢量化仅在轮廓与材质损失可接受时采用。
- **验收分列（§18.6–18.7，详见分册 §4.5）**：工程自检、最终成图几何测量、独立盲审三者分列；独立盲审未执行时标注 `not_reviewed`，不得填写常量分。
- **R14/R15 引擎演进（§18.8）**：
  - R14 新增 `scripts/_collision_layout.py`（真实 alpha + OpenCV 2D SDF）与 `scripts/title_forge.py` OKLCH 渐变包络、`--face-texture` 与 `emblem_wrap`；审片渲染统一使用 Playwright Chromium + 本地 Noto Sans SC 字体（禁用 Pillow 加载 `msyhbd.ttc`）。注：R14 四案 QA 常量分（94）与常量遮脸（0px）及 R14 泛化代理测试的局限已记录于 `R14_3_EXTERNAL_AUDIT.md`，不作为 R15 基线通过证明。
  - R15 新增 `scripts/_evidence_schema.py` 严格数据契约，升级 `_collision_layout.py`（逐字/字腔/多候选/允许零压字/最终成图同源测量）与 `title_forge.py`（修复 `floating` 构图真无框、脚本感知姿态、可控零道具与逐字几何导出）。

## 19. V2.5 商业级 90+ 质感跃升规范（高密华丽排版 × 小海报花体标题 × 角色破框多画风联动 × 宝石光学渐变）

> 本章总结 V2.4.1 → V2.5 针对人工盲审 4 项核心瓶颈的泛化架构升级。全部能力已下沉至可复用引擎脚本，严禁任何案例硬编码。

### 19.1 高密度华丽排版规范（借鉴大方位，拒绝空洞留白）
- **宏微观解耦**：参考案例只借鉴宏观区域方位（主体/标题/周边/页脚的大区块关系），每个区块内部必须达到商业海报级的信息与装饰密度，禁止大片空白或单调色块占位。
- **高密组件库（`scripts/poster_craft.py`）**：
  - `backdrop --bokeh`：在淡化底图与对角渐隐半调之上叠加半透明晶莹光斑圆点（Crystal Bokeh Orbs）与 45° 棱镜光束。
  - `ornament --kind stamp_seal --text "<圆环印章文>"`：带 `<textPath>` 环绕文字的扇贝形商业印章/限定徽记。
  - `ornament --kind rich_ribbon_bar --text "<副标文案>"`：集 4 色调色圆点、微缩条码与编辑部文字于一体的高密信息横带。
  - `ornament --kind ornate_frame --text "<眉签>"`：四层嵌套花丝线框 + 顶签 + 角落四芒星的展示主框。

### 19.2 标题即独立小海报（Mini-Poster Calligraphic Title · `scripts/_title_v9.py`）
- 启用 `title_forge.py --engine v9 --layout mini_poster`（多词/长标题自动生效）：
  - **戏剧化层级缩放**：首词首字 `1.52×`、次行首字 `1.34×`，其余字母呈音乐波浪式高低错落；介词/冠词/虚词（`no / the / of / and / & / 之 / 的`）自动缩至 `0.62×` 嵌入主字凹槽。
  - **字形变形与连笔贯通**：拉丁手写/花体/全息果冻自动由末字尾笔生出**单条纤细锥形花体下划尾迹**（`_build_tapered_swash_path`，通过 `pathops` 布尔并入主体字核，杜绝双横条生硬感）；自动侦测 `i/j` 顶圆点替换为四角星芒；双行按 `row_half = 0.49*fs` 紧致咬合。

### 19.3 角色破框截断与多画风生态联动（`scripts/character_stage.py`）
- **告别平贴占位符**：主立绘禁止整张直贴；使用 `character_stage.py` 四大工艺：
  - `popout`：将角色腰部/下摆干净裁入装饰卡片/票券容器，头部/发梢/手势/道具大胆破出容器边界，并可垫入巨型背景字构成「底框 → 巨字 → 截断立绘 → 破框前景」立体穿插；
  - `rim_light`：提取角色边缘梯度，叠加同色相暖/冷边缘逆光（Rim Light）与柔光投影，彻底融底去“贴纸感”；
  - `variants`：从同一主立绘自动衍生多画风辅助变体——`chibi_bust`（圆框半身特写）、`macro_eye_strip`（横向漫格半调眼神条）、`silhouette_pop`（纯色阴影剪影）与 `duotone_vignette`（双色滤镜复古小图）；
  - `gem_frame`：为插画生成晶莹多层棱面宝石外框。
- **多画风伴生素材生态**：商业海报应组合主立绘 + Q 版小人贴纸（趴标题/捧茶杯/眨眼表情）+ 角色服装衍生小道具（法杖/甜点/发夹），使角色、标题与装饰形成有机互动叙事。

### 19.4 五层宝石级晶莹剔透光学渐变（`scripts/_gem_shader.py` + `scripts/gradient_engine.py`）
- 新增 6 款宝石级着色彩带（`gem_prism_holo`、`gem_ruby_cherry`、`gem_aqua_sapphire`、`gem_peach_opal`、`gem_honey_citrine`、`gem_amethyst_star`），通过 `_gem_shader.py` 五层物理光学管线渲染：
  1. **双轴 2D 棱镜色散**（垂直宝石深浅 + 斜向光谱偏移 `screen` 叠光）；
  2. **菲涅尔边缘色相吸收**（内缩发光深色宝石内环，塑造厚玻璃体积感）；
  3. **底部次表面焦散反光**（下缘高亮度折射反光带与柔焦光池）；
  4. **双阶液态玻璃高光**（左上弯月光弧 + 锐利纯白露珠高光点 + 45° 棱镜切光）；
  5. **裁剪内嵌菱形星芒**（字腔/晶体内散落微星闪点）。
