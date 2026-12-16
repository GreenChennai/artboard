# 风格气质总表(52 方向 · 10 大美学集群)

> 真相源：`data/registries/styles-registry.json`（v2.2.2），本表与注册表 **52 个 `slug` 严格一一对应**。旧版「123 方向速查」已收敛为 52 套全谱系风格，按 10 大美学集群组织；`temperature` 取 `bold / neutral / quiet`，`还原度` 为纯代码还原度 `code_fidelity`（<80% 时关键肌理需位图/真图协同，见 `bitmap_assist`），`tier` 取 `core / longtail`。
>
> 统计口径：bold 31 / neutral 13 / quiet 8；core 13 / longtail 39；纯代码还原度 ≥90% 19 套、70–89% 28 套、<70% 5 套；位图协同 required 5 / optional 28 / none 19。

## 使用规则

- **两阶段动态路由**：先用 `style_router.py` 从 52 套 × 12 氛围（`data/registries/moods-registry.json`）选 `Style × Mood`，再用 `design_kit.py tokens --style <slug> --mood <mood>` 生成 `:root` 令牌；风格详见 `references/mood-system.md`。
- **封闭词表**：表外值必须反问用户（见 `references/intake.md`），不许猜；用户给旧分册 `slug` 时按下方别名映射表归一为新 `slug`。
- **`avoid_when` 同权过滤**：命中 `avoid_when` 或 mood 冲突禁配即路由 `-∞`，不是降权。
- **主题封闭**：一个项目只用一套 `palette` tokens，禁跨风格拼配（沿用 `style-guide.md §2.5(2)`）；原子化混搭一次最多借 1–2 个原子。
- **深度分册**：9 套旧分册仍保存在 `references/styles/<slug>.md`，通过下表别名映射到新 `slug`；其余 43 套以注册表 `signature_dna / palette / fonts / layouts` 与生成为准。

## C1 现代编辑(4)

| slug | 中文名 | 温度 | 还原度 | tier | 核心视觉锚点 | avoid_when 简版 |
|---|---|---|---:|---|---|---|
| `editorial-brutalism` | 媒体级粗野主义 | bold | 98% | core | 120px+ 巨号左对齐 headline、字距 -0.03em 压 14px 小正文，1px 规则线 + 12 栏网格，零圆角零阴影 | 巨字写成 4 行空口号；正文加卡片/投影/渐变；正文 <12px |
| `magazine-grid` | 杂志编辑网格 | neutral | 95% | core | 12 栏模块网格 + 严格吸附，1 个衬线大标题 + 细分割线 + 拉页数字，允许 1 块满版出血图 | 每栏等宽文字迷宫；>4 套字体或 >3 有彩色；居中大段正文 |
| `lu-jingren-bookcraft` | 吕敬人式书籍装帧 | quiet | 85% | longtail | 版心上提靠订口、天头小地脚大，切口留窄旁注栏；扉页一个大字加一行书名，朱砂红全页只一处，行高 ≥2.0 | 朱砂红同时用于标题/页码/边框/印章；黑体大标题或彩底块/阴影 |
| `oversized-type` | 超尺度字体排印 | bold | 96% | longtail | 单个词组放大占画面 50%–70%，按字面切边/跨行/叠压图片，字距 -0.04em，其余信息 10–14px，有彩色 ≤1 | 巨字位塞 >8 汉字整句；巨字压价格/时间/Logo；满版渐变/花纹填充巨字 |

## C2 瑞士/包豪斯理性(5)

| slug | 中文名 | 温度 | 还原度 | tier | 核心视觉锚点 | avoid_when 简版 |
|---|---|---|---:|---|---|---|
| `swiss-international` | 瑞士国际主义 | neutral | 97% | core | 8/12 栏非对称网格 + 左对齐右不齐 + 标题:正文 ≥8:1，黑白灰 + 1 个高纯功能色（<10%），0 圆角 0 阴影 | 为填空加粗边框/渐变/投影/居中正文；瑞士红铺成 30%+ 促销底 |
| `bauhaus` | 包豪斯 | bold | 90% | longtail | 圆/方/三角三原形 + 降明度红黄蓝 + 45° 斜构图或正交拼块，文字可旋转 90° 当几何体，几何块 ≤5 组 + ≥30% 暖米底 | 直接用 #FF0000/#0000FF/#FFFF00 满饱和原色 + 柔影；几何块 >5 组 |
| `constructivism` | 构成主义 | bold | 88% | longtail | 30°–45° 锐角斜构图 + 红/黑/旧报纸米黄三色 + 高反差摄影蒙太奇，粗黑无衬线沿对角线推进 | 正文也倾斜到读不出；红色 >25%；柔光渐变或圆角软化 |
| `ikko-tanaka-geometric` | 田中一光几何构成 | neutral | 90% | longtail | 560px 方阵（70px 模数）用方/圆/1/4 圆/条纹拼抽象主图；竖排粗宋标题 + 右侧会期/会场小红标签 | 无来源几何随机拼贴；3D 渐变/投影替代平涂；信息栏塞满无留白 |
| `transit-wayfinding` | 交通导视系统 | neutral | 96% | longtail | 高对比色带 + 箭头/编号圆点 + 粗体无衬线三件套；线路/分区固定一色，方向→终点→站名层级，圆角 0–4px、线宽 2–3px | 线路色铺满背景当装饰；>6 种线路色；书法/装饰字体写站名 |

## C3 极简/东方留白(5)

| slug | 中文名 | 温度 | 还原度 | tier | 核心视觉锚点 | avoid_when 简版 |
|---|---|---|---:|---|---|---|
| `wabi-sabi` | 侘寂 | quiet | 84% | core | 暖灰陶土底 + 低饱和苔绿/赭石，留白 60%–75%，1 个粗陶质感主物 + 1 行小字，1px 细线 + 不完全对称 | 脏旧发霉黄褐滤镜（B<70%）；金色描边/书法大字/假枯枝；留白不对齐 |
| `zen-garden` | 枯山水 | quiet | 82% | longtail | 极低饱和砂白/灰绿，7–9 条同心细线耙纹 + 2–3 块深苔石组作为唯一图形，留白 65%+，文字贴边 1 行 ≤14px | 全屏密集耙纹或锦鲤/水滴素材；纯黑与高饱和绿；石组 >3 块 |
| `song-minimal` | 宋代极简 | quiet | 88% | longtail | 宣纸暖白底 + 墨色 + 一方朱砂印，竖排宋体大字 + 极细界栏，1 主物 + 1 印章，留白 60%–75%，字距 +0.12em | 祥云/龙纹/水墨笔刷/朱印/飞溅墨点全堆；粗黑体配洋红/荧光；假宣纸 JPG |
| `sato-minimal-symbol` | 佐藤可士和极简符号 | bold | 92% | core | 高饱和纯色块满铺左/上半版约 45%，内放超大白色汉字/符号；另半纯白放 3–5 行信息 + 1 条色带，≤3 色零图片零渐变 | 两种高饱和色各占半版像国旗；复杂笔画生僻字放大糊；3D 立体与发光 |
| `gallery-white` | 白盒画廊策展 | quiet | 80% | core | 近全白 #FAFAFA + 纯黑小字 + #EFEFEF 细分隔；图像承担全部色彩，字号 11–14px、大留白、单列大图 + EXIF 式图注 | 留白做成空白页无主角图；图片加圆角卡片/投影/彩签；图注 <10px |

## C4 高能/潮流表现(6)

| slug | 中文名 | 温度 | 还原度 | tier | 核心视觉锚点 | avoid_when 简版 |
|---|---|---|---:|---|---|---|
| `neo-brutalism` | 新丑风 | bold | 95% | core | 2–4px 纯黑粗描边 + 硬偏移投影 4px 4px 0 #08080D + 高饱和撞色块 + 0–4px 小圆角，硬投影只给主卡/按钮/价签 | 硬投影换柔化高斯模糊；一屏 >4 种高饱和撞色；正文也加硬描边投影 |
| `memphis` | 孟菲斯 | bold | 72% | longtail | 水磨石斑点、锯齿/波浪、波点、几何块与高饱和粉黄蓝绿并置，物体错位旋转 5°–15°，暖米底，母题 3–5 个 | 母题贴满整页主标失焦；波浪/锯齿加立体浮雕；水磨石/纸纹纯 CSS 需降级 |
| `maximalism` | 极繁主义 | bold | 80% | longtail | 暗紫/酒红深底叠 3 层以上高饱和色块、超大字、贴纸、花纹与装饰框，1 个占版 40% 主标题 + 暗场径向垫底 | 所有装饰等权重无焦点；细轻字体压花纹；高饱和 >5 色无中性压阵 |
| `collage-zine` | 拼贴 Zine | bold | 74% | longtail | 撕纸边、复印噪点、错位胶带、手剪照片与粗黑手写字叠贴；无网格保留 3 条隐形对齐线，剪报拼标题，3 色 + 黑白 | Emoji/剪贴画代替真实手绘/照片；CSS 锯齿冒充撕纸；正文也拼字 |
| `dopamine-genz` | 多巴胺 Gen-Z | bold | 92% | core | 高明度柠檬黄/珊瑚粉/薄荷青/电蓝大圆角色块与贴纸，微倾斜 ±8°、Q 弹过冲；纯白隔断 + #18181B 深字，撞色 ≤3 | 红橙黄绿青蓝紫等面积铺满；亮色叠浑浊黑高斯影；正文粗圆体大字 |
| `graffiti-street` | 街头涂鸦 | bold | 80% | longtail | 喷漆滴落、粗黑 tag 字、撕纸海报与胶带层叠；暗底/水泥灰墙用警示黄/涂鸦红喷溅视觉锤 + 报纸剪贴副文 | 涂鸦字用于 >6 汉字信息句；干净矢量 + 柔光冒充喷漆；满屏飞溅无干净信息区 |

## C5 复古/年代印刷(9)

| slug | 中文名 | 温度 | 还原度 | tier | 核心视觉锚点 | avoid_when 简版 |
|---|---|---|---:|---|---|---|
| `risograph` | Risograph 孔版套印 | neutral | 78% | longtail | 2–3 色专色叠印（蜜桃粉+群青+荧光橙）带 1–2px 错版；网点渐变替代连续渐变，米白纸纹底 + 单色线稿，轻微油墨溢出 | 四色全彩照片直接贴入；错位 >2–3px；纯 CSS 纸纹/油墨需 SVG/位图协同 |
| `art-deco` | 装饰艺术 Art Deco | bold | 85% | longtail | 中轴对称 + 放射扇形/阶梯塔/人字纹 + 黑金/深墨绿/香槟金；细双线金框、太阳纹、宽字距 ≥0.18em 衬线大字，金色 5%–15% | 大面积 #FFD700 金色 + 浮雕斜面星芒；卡通圆体/跳脱撞色；省略对称与装饰线 |
| `art-nouveau` | 新艺术运动 Art Nouveau | neutral | 76% | longtail | 有机植物藤蔓鞭线/漩涡构成边框与分隔，彩窗感低饱和橄榄绿/赭金/淡紫，斜体衬线标题 + 拱形窗框裁切主图 | 藤蔓过粗过满变藤椅；与霓虹/赛博混用；8 个方向同时生长；手绘线需精描/位图 |
| `republican-shanghai` | 民国月份牌 / 老上海 | bold | 68% | longtail | 深墨绿 #17352F / 米黄纸底 + 朱红烫金；放射太阳 + 阶梯塔楼对称、双线框广告 + 日历竖排、带错位投影粗美术字；人物擦笔水彩走位图 | 简化成红底金字+灯笼；现代无衬线做标题；纯代码只有 68% 需位图协同并写明降级层 |
| `hk-street-signs` | 港风街招霓虹 | bold | 78% | longtail | 深夜墙面竖招/横招层层压叠，高饱和纯底招牌 + 奶白边框 + 灯箱外发光，粗黑繁体字硬投影，电线与手写价目表 | 均匀粉紫渐变；简体细黑体写招牌；灯箱过曝字看不清；北魏体/灯管需降级说明 |
| `film-noir` | 黑色电影 Film Noir | quiet | 84% | longtail | 90% 画面深黑/墨蓝 #07080C–#141824，一束硬侧光切 20% 轮廓；百叶窗条纹投影 + 暗红/金单点，字重 Light–Regular，字距 +0.18–0.30em | 暗部死黑无高光锚点；粗黑大字/卡通体；做成紫红霓虹变赛博朋克 |
| `y2k-chrome` | Y2K 千禧铬金属 | bold | 68% | longtail | 液态铬/水银球高反射伪色 + 冰蓝/银白半透明果冻面板 + 星星/泡泡/鱼眼网格；宽体圆角无衬线标题 + 等宽小标签 | 银灰渐变 + 黑描边冒充艺术字；星星爱心笑脸蝴蝶结 >4 种；铬金属需 AI 位图 |
| `vaporwave` | 蒸汽波 Vaporwave | bold | 82% | longtail | 粉紫落日渐变 + 低像素石膏像/罗马柱 + 蓝紫网格地面 + 片假名/英文小字 + VHS 扫描线与故障错位，低对比朦胧 | 高饱和霓虹夜店招牌；全屏 VHS 噪点盖住文字；片假名当核心信息 |
| `synthwave` | 合成波 Synthwave | bold | 86% | longtail | 80 年代洋红→橙→紫霓虹渐变 + 透视网格地平线 + 条纹落日 + 铬金属斜体大字；逆光与扫描线，网格占下部 1/3 | 与 cyberpunk 雨夜废土混用；细无衬线标题；地平线铺满无文字立足点 |

## C6 科技/机能暗场(5)

| slug | 中文名 | 温度 | 还原度 | tier | 核心视觉锚点 | avoid_when 简版 |
|---|---|---|---:|---|---|---|
| `cyberpunk-neon` | 赛博朋克霓虹 | bold | 85% | core | 午夜蓝紫底 + 洋红 #FF007F / 青 #00F0FF 互补霓虹；湿滑街道 + 中英日灯牌叠压，霓虹字三层发光 + 扫描线 + RGB 色差，霓虹仅占亮点 20% | 整屏平均发亮大红大紫；无位图能力伪造湿滑反射；霓虹对撞 ≥3 组无暗场 |
| `acid-graphics` | 酸性设计 | bold | 82% | longtail | 纯黑底托酸性荧光绿 #B4FF00 / 电光紫 / 镭射银；液态铬、荆棘铁丝网、哥特黑体 + 极端拉伸无衬线，中心漩涡/放射 + 全息虹彩 | 无构图堆铬/荆棘；变形字覆盖时间地点品牌名；荧光绿 >15%；金属体需位图 |
| `techwear-hud` | 科幻机能 HUD | bold | 86% | longtail | 45° 切角容器 12–24px、十字准星、刻度尺、条形码、警示斜纹与微缩等宽参数；哑光炭黑/钛灰 + 高纯警示橙/酸绿 5%–10%，1–1.5px 细线 | 满屏乱码和无意义数字条；圆润卡通字体；警示色 >15%；切角容器再倒圆角 |
| `blueprint` | 工程蓝图 | neutral | 92% | longtail | 藏青底 + 浅蓝细网格（20px/100px 双层）+ 白色细线工程图与尺寸标注；橙 #FF8A3D 只标 1 处重点，等宽字体图框/标题栏/比例尺 | 深蓝底 + 白字 + 随机线框；网格线压过主图线宽；多种高饱和彩色标注 |
| `cinematic-tech-dark` | 电影级科技暗场 | bold | 90% | core | 深空黑/炭黑底 + 单一电影级聚光渐变 + 超大无衬线标题；1px 渐变描边面板与 <20% 光晕，主体居中四周留黑，发光强调色 ≤2 | 紫蓝渐变 + 星星 Sparkle + 发光球 AI Slop；光晕饱和度 >25% 或铺满；伪光效硬撑 |

## C7 数据/学术科普(3)

| slug | 中文名 | 温度 | 还原度 | tier | 核心视觉锚点 | avoid_when 简版 |
|---|---|---|---:|---|---|---|
| `distill-style` | 学术科普 Distill | neutral | 95% | core | 白底 + 深墨正文 + 交互蓝 #2A7AE2 / 橙红 #E4572E 标注；无衬线标题 + 等宽图注 + 图表主角，侧栏术语表与引用，去网格去装饰 | 卡片+阴影+渐变 hero 的 SaaS 壳；3D 饼图/无标注彩虹色；交互 >2 种；花体标题 |
| `tufte-data-broadsheet` | 数据研报 / Tufte | neutral | 93% | longtail | 白纸底 + 极细坐标/无网格，标注直贴数据点；结论式标题、小倍数矩阵与 sparkline，高数据墨水比，单一蓝阶梯 + 墨黑 | 默认网格线/图例框/3D/阴影；图表色 >3 种；大色块仪表盘；标题写空词 |
| `latex-paper` | 论文排版 / 白皮书 | neutral | 96% | longtail | 单/双栏论文排版：标题+作者单位+摘要关键词+编号章节/定理公式块+图注表注+参考文献；宽页边距、无装饰、黑白 + 单一深蓝链接色 | 低分辨率公式截图；彩色卡片/emoji/渐变；丢 Figure/Table 编号；中文混英文标点 |

## C8 奢华/文化展演(4)

| slug | 中文名 | 温度 | 还原度 | tier | 核心视觉锚点 | avoid_when 简版 |
|---|---|---|---:|---|---|---|
| `luxe-didone` | 奢华画册 Didone | bold | 90% | longtail | 高对比 Didone 衬线全大写大标题 + 字距 +0.18–0.30em + 大片黑/米白留白；单一低饱和香槟金/裸色 <10%，1 张满版摄影或纯文字 | 渐变发光/浮雕星芒土豪金；塞价格/倒计时/大段卖点；Didone 字距为 0 或负 |
| `quiet-luxury-beauty` | 静奢美妆 / 高定护肤 | quiet | 92% | core | 燕麦奶白/羊绒米底 + 莫兰迪裸粉/鼠尾草灰绿 + 可可褐正文（非纯黑）；0.5–1px 细线框、拱窗裁切、留白 55%–70%、漫射柔影，字距 +0.08–0.18em | 裸粉/莫兰迪饱和度 >40%；3px 粗黑框/特粗黑体；大促标签价格爆炸贴；底色发黄 |
| `exhibition-poster` | 文化展演海报 | bold | 86% | longtail | 巨字 + 高反差摄影或纯色几何主图，红 #E0231B / 黑 / 纸白 / 少量钢蓝；竖排粗宋或超粗无衬线，时间/地点/主题/主办四块，对角或中轴张力 | 模板化舞台光束 + 3D 立体字；对齐轴 >3 种；花体手写时间；红色满版铺 |
| `baroque-opulent` | 巴洛克华丽盛典 | bold | 66% | longtail | 暗酒红/皇家深紫底 + 鎏金 #E6B85C / 香槟高光 + 朱砂红；中心放射体积光、镜面阶梯、鎏金丝带星尘，粗衬线雕塑感标题，前中后三层景深 + 暗角 | 红黄蓝绿紫五彩光效同屏；透明底灯笼烟花 PNG 无环境光；体积光/粒子纯代码仅 66% 需位图 |

## C9 国风/东亚新中式(6)

| slug | 中文名 | 温度 | 还原度 | tier | 核心视觉锚点 | avoid_when 简版 |
|---|---|---|---:|---|---|---|
| `neo-chinese` | 新中式 | neutral | 90% | core | 米纸底 + 朱砂红 #C8372D + 藤黄/鎏金小面积；竖排宋体标题 + 圆形拱窗/月洞门裁切 + 留白 55%–70%；印章/细线栏/单色水墨剪影 1–2 个点缀 | 龙凤祥云山水印章灯笼折扇全堆；高饱和正红+亮黄+荧光绿；粗金边；竖排 >40% 宽 |
| `guochao-trendy` | 国潮快消 | bold | 88% | longtail | 米纸底 + 朱红 #D42A20 + 亮黄 #FFD23F 撞色 + 粗黑描边；虎头/锦鲤/祥云/门神简化扁平矢量 IP + 1.5px 粗描边，粗宋/黑体标题 + 倾斜贴纸块 | 传统纹样无原创 IP 的模板；赛博霓虹紫粉；亮黄 >25% 无纯黑描边；潦草书法当 Logo |
| `dunhuang-heavycolor` | 敦煌重彩 | bold | 64% | longtail | 石青 #2B5BA8、石绿 #2D7A5A、朱砂 #C43B2A、土黄、泥金在深赭底厚涂并置；飞天/藻井/卷草对称拱形构图 + 矿彩颗粒，粗宋/书法标题 + 窟壁画框 | 高饱和荧光红蓝绿替矿物色；飞天画成卡通仙侠；纹样无序铺满；纯代码仅 64% 必须位图 |
| `ukiyo-e-digital` | 浮世绘 | neutral | 85% | longtail | 米纸底 + 普鲁士蓝 #1A4B7A + 朱红 #C43B2A + 平涂色块；2–3px 统一粗黑轮廓 + 均匀色面，波浪/云/富士平面母题，竖排标题 + 错落短句 | 红日+海浪+樱花老三样；3D 渐变/柔影破坏平涂；轮廓线粗细不一；套色错位与纸纹需位图 |
| `cyber-chinese` | 赛博中华 | bold | 84% | longtail | 黑底 + 朱砂红 #D4553A / 鎏金 #C9A227 / 青蓝 #00D4FF 霓虹；殿宇/门神/篆书/窗棂线框或半透明网格重绘 + 扫描线/数据标注/故障错位，900 粗宋斜切 | 仅黑底红字+扫描线无传统母题重绘；青紫霓虹+朱红+金三组色系；故障切碎正文 |
| `papercut` | 纸艺剪纸 | bold | 86% | longtail | 正红 #C8102E 单色剪影、锯齿/月牙纹、多层镂空（窗花/生肖/花鸟）在米白或暖光背板做两层投影；对称团花骨架，粗宋/隶书气质 | 剪纸与扁平矢量混用失去镂空连体；渐变/3D 浮雕替两层投影；红配荧光粉紫；纸纹需位图/纹理 |

## C10 二次元/插画拼贴(5)

| slug | 中文名 | 温度 | 还原度 | tier | 核心视觉锚点 | avoid_when 简版 |
|---|---|---|---:|---|---|---|
| `cel-shading-anime` | 赛璐璐动漫 | bold | 88% | longtail | 硬边赛璐璐二分阴影（受光/背光两色块）+ 3–4px 外轮廓线 + 高纯度平涂；速度线/爆炸框/网点，对角冲势与角色特写，斜体粗黑标题 + 2px 白边偏移投影 | 无生图时 CSS 硬画角色；阴影做高斯渐变；速度线压脸/标题；高纯色 >4 个；角色需位图协同 |
| `shoujo-manga` | 少女漫画 | neutral | 85% | longtail | 粉白/奶油底 + 淡紫/薄荷点缀；细线花边、缎带蝴蝶结、蕾丝格纹、星星花瓣散点 + 网点背景；细衬线斜体标题 + 竖排对白框 | 荧光芭比粉 + 大红大紫；花边/星星母题 >2 种；粗黑无衬线大标题；人物插画需位图协同 |
| `acg-goods` | ACG 同人谷子 | bold | 86% | longtail | 高饱和糖果色底（粉蓝/薄荷/柠檬黄）+ 角色吧唧圆形主视觉与烫金描边 + 贴纸/立牌叠放；粗圆体标题 + 价格/规格条码吊牌，主角 1 + 配角 ≤2 | >6 角色同屏人物大全；低清抠图 + 彩虹外发光；限定/价格标签同色底看不见；金属边与高光需位图协同 |
| `watercolor-picturebook` | 水彩绘本 | quiet | 62% | longtail | 米白水彩纸底 + 湿画晕染边缘（低饱和鼠尾草绿/淡赭/雾蓝）+ 手绘线稿轻勾；绘本跨页感，留白 50%–65%，手写体 1 行标题 + 邮票小图注 | CSS 径向渐变假装水彩；莫兰迪加灰发脏；插画塞满页；儿童向高饱和塑料色；必须位图协同 |
| `pixel-8bit` | 像素 8-bit | bold | 92% | longtail | 低分辨率像素网格（8/16px 整数倍）+ 有限调色板 ≤16 色 + 1px 硬边描边与阶梯阴影；像素字体标题 + 对话框/血条/道具栏信息框，禁抗锯齿模糊圆角 | 平滑/抗锯齿缩放或高斯发光；3D 斜面与渐变；中文像素字号 <12px 网格；像素素材需真像素图或位图协同 |

## 旧分册别名映射（9 套）

| 旧分册 slug（输入别名） | 新全谱系 slug | 旧分册文件（深度参考） | 归一说明 |
|---|---|---|---|
| `new-chinese` | `neo-chinese` | `references/styles/new-chinese.md` | 新中式主分册 |
| `brand-editorial` | `magazine-grid` | `references/styles/brand-editorial.md` | 杂志编辑网格 |
| `cinema-event` | `exhibition-poster` | `references/styles/cinema-event.md` | 文化展演海报 |
| `swiss-editorial` | `swiss-international` | `references/styles/swiss-editorial.md` | 瑞士国际主义 |
| `xhs-cover` | `dopamine-genz` | `references/styles/xhs-cover.md` | 小红书多巴胺封面 |
| `ecommerce-promo` | `guochao-trendy` | `references/styles/ecommerce-promo.md` | 国潮快消主图 |
| `tech-kv` | `cinematic-tech-dark` | `references/styles/tech-kv.md` | 电影级科技暗场 |
| `data-longform` | `tufte-data-broadsheet` | `references/styles/data-longform.md` | 数据研报长图 |
| `acg-doujin` | `acg-goods` | `references/styles/acg-doujin.md` | ACG 同人谷子 |

> 注册表 `legacy_aliases` 与本表一一对应；9 套旧分册仍可作深度参考，路由与 tokens 生成统一接受旧 `slug`（自动归一为新 `slug`）。

## 路由命令（style_router.py / design_kit.py）

```bash
# 两阶段路由 Stage 1：brief + format + mood → Top-3 Style × Mood（路由与配额校验）
python scripts/style_router.py --brief "新茶饮春季新品小红书封面,要年轻有元气,别太冷淡" --format xhs --mood playful-energy
# 等价子命令形式（含反参照与位图预算）
python scripts/style_router.py route --brief "春季新品主图" --mood playful-energy --exclude 冷淡风 --format taobao --bitmap-budget 0
# 查看 12 套氛围调制器（黄金混搭 + 冲突禁配）
python scripts/style_router.py list --moods
# 两阶段路由 Stage 2：锁定 Style × Mood → :root tokens（支持 52 新 slug 与 9 旧别名）
python scripts/design_kit.py tokens --style guochao-trendy --mood playful-energy
python scripts/design_kit.py tokens --style tech-kv --mood mysterious-dark
```

> 精确参数以脚本自身 `--help` 为准；氛围调制规则、黄金混搭与冲突禁配见 `references/mood-system.md`。
