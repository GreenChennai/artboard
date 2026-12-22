# artboard 字体库总目录(49 款)

> **按需下载**:GitHub 仓库只随附每类一款代表字体;其余字体本地缺失时,
> 从**技能根目录**跑 `python scripts/fetch_font.py <目录名>` 自动取回
> (在 fonts/ 下跑则写 `../scripts/fetch_font.py`;清单见 fonts/download.json;
> 网盘字体需按 manual 链接手动下载后 add_font 登记)。
> **阿里系 7 款**(淘宝买菜体 / 阿里妈妈数黑·方圆·东方大楷·灵动·刀隶 / 钉钉进步体)下载需 `Referer: https://www.alibabafonts.com/`,`download.json` 已内置,`fetch_font.py` 自动带上。

> 两级筛查法:先按「分类」选定大类 → 点进对应 `<目录>/INTRO.md` 细读气质与适用场景 → 定稿 ≤3 款(标题/正文/数字各司其职)。
> 中西文搭配矩阵见 `references/bilingual-typography.md`(中西文各算一款,合计仍 ≤3 款)。
> 新增字体:建目录放字体文件 + INTRO.md,然后跑 `scripts/add_font.py <目录名> --name 显示名 --category 分类 --tags 关键词`。

> ⚠️ **真字重列是防伪粗体的依据**:标「仅此一重,别写 bold」的字体,`h1–h6/strong/b/th` 必须显式 `font-weight: 400`(或该字体的唯一字重),否则浏览器合成伪粗体、笔画发糊。scaffold 模板已全局 `font-synthesis: none`;机检 `check_slop.py` 规则 `faux-bold`(P1)。

| 目录 | 字体 | 分类 | 气质关键词 | 字重/变体 | 真字重 |
|---|---|---|---|---|---|
| [source-han-sans]source-han-sans/INTRO.md | 思源黑体 | 正文可读·大标题 | 现代,中性,全能,数据感,可变字重 | 可变 100-900 | 100–900(VF) |
| [source-han-serif]source-han-serif/INTRO.md | 思源宋体 | 文艺人文·杂志标题 | 人文,书卷,高级,编辑部 | 可变 200-900 | 200–900(VF) |
| [smiley-sans]smiley-sans/INTRO.md | 得意黑 | 标题冲击 | 冲刺,动势,促销,竞技 | Oblique 单字重 | 400 · 仅此一重,别写 bold |
| [lxgw-wenkai]lxgw-wenkai/INTRO.md | 霞鹜文楷 | 文艺人文·手写批注 | 温润,手写,信笺,小清新 | Regular 单字重 | 400 · 仅此一重,别写 bold |
| [zcool-kuaile]zcool-kuaile/INTRO.md | 站酷快乐体 | 标题冲击·可爱手账 | 俏皮,圆润,零食感,童趣 | Regular 单字重 | 400 · 仅此一重,别写 bold |
| [misans]misans/INTRO.md | MiSans | 正文可读·标题 | 现代,圆润,中性,屏幕优化,小米生态 | Regular/Semibold/Bold(另 12 字重可加) | 400/600/700 |
| [alibaba-puhuiti]alibaba-puhuiti/INTRO.md | 阿里巴巴普惠体 3.0 | 正文可读·标题 | 现代,中性,电商,阿里生态,真字重 | Regular/Bold/Heavy(官方 9 字重可加) | 400/700/900 |
| [harmonyos-sans]harmonyos-sans/INTRO.md | HarmonyOS Sans SC | 正文可读·标题 | 现代,鸿蒙,可变字体,数字優美 | 可变字体 Regular~Bold 单文件 | 400/500/700 |
| [cheese-oolong-song]cheese-oolong-song/INTRO.md | 芝士奶盖乌龙宋 | 文艺人文·标题 | 宋体,奶酪感,圆头,食品,温暖,标题 | Bold(全量)/Lite-Bold(缩小字符集) | 700 · 仅此一重 |
| [chill-zhuo-kai]chill-zhuo-kai/INTRO.md | 寒蝉拙楷 | 文艺人文·手写 | 楷体,拙朴,手写,温润,笔记 | Regular 单字重 | 400 · 仅此一重,别写 bold |
| [yao-yuan-ti]yao-yuan-ti/INTRO.md | 耀圆体 | 标题冲击·圆体 | 圆润,可爱,寒蝉圆体改造,国标规范,标题 | Regular 单字重 | 400 · 仅此一重,别写 bold |
| [nano-tik-baz-hei]nano-tik-baz-hei/INTRO.md | 纳挼崩音黑 | 标题冲击 | 抖音感,硬朗,方正,短视频标题 | Bold 单字重 | 700 · 仅此一重 |
| [fanmei]fanmei/INTRO.md | 繁梅黑体/繁梅明体 | 正文可读·繁体专属 | 繁体,黑体,明体,书卷,0BSD | Hei/Ming 各单字重 | 400 · 各仅一重,别写 bold |
| [eqhi-sans]eqhi-sans/INTRO.md | 嗷呜等高体 | 正文可读·中英混排 | 等高,中英混排,可变字体,参数表 | 可变字体 Regular~Bold | VF(wght/wdth) |
| [insomnia-fangsong]insomnia-fangsong/INTRO.md | 不寐仿宋 | 文艺人文·仿宋 | 仿宋,古典,公文,引文,三字重 | Book/Bold/Demi | 400/600/700 |
| [yshi-new-hei]yshi-new-hei/INTRO.md | YShi新黑 | 正文可读·古籍补全 | 古籍,规范字,生僻字,庄重 | Regular 单字重 | 400 · 仅此一重,别写 bold |
| [black-sugar-plum]black-sugar-plum/INTRO.md | 黑糖话梅 | 标题冲击·可爱手写 | 可爱,手写,糖果,手账,霞鹜作者 | Bold 单字重 | 700 · 仅此一重 |
| [liyu-shoushu]liyu-shoushu/INTRO.md | 漓雨手书 | 文艺人文·书法 | 毛笔,楷书,国潮,书法标题 | Regular 单字重 | 400 · 仅此一重,别写 bold |
| [taobao-maicai]taobao-maicai/INTRO.md | 淘宝买菜体 | 标题冲击·生活促销 | 生鲜,买菜,亲民,活泼,电商 | Regular 单字重 | 400 · 仅此一重,别写 bold（name表缺family,仅PS名TBMCYXT,须@font-face别名） |
| [alimama-shuheiti]alimama-shuheiti/INTRO.md | 阿里妈妈数黑体 | 标题冲击·数字 | 数字感,硬朗,大促,价格,标题 | Bold 单字重 | 700 · 仅此一重 |
| [alimama-fangyuanti]alimama-fangyuanti/INTRO.md | 阿里妈妈方圆体 | 标题冲击·圆体 | 方圆,可变,圆角,亲和,科技 | VF(wght 200–700,BEVL 1–100) | 200–700(VF) |
| [alimama-dongfangdakai]alimama-dongfangdakai/INTRO.md | 阿里妈妈东方大楷 | 文艺人文·书法 | 大楷,国潮,东方,书法标题 | Regular 单字重 | 400 · 仅此一重,别写 bold |
| [alimama-agile]alimama-agile/INTRO.md | 阿里妈妈灵动体 | 英文点缀·可变(无汉字) | 灵动,可变多轴,斜度,衬线开关,数字,仅拉丁 | VF(wght 100–700,wdth 75–125,slnt 0–12,SRIF 0–1) | 100–700(VF) |
| [dingtalk-jinbuti]dingtalk-jinbuti/INTRO.md | 钉钉进步体 | 标题冲击·斜体 | 进步,斜体 7°,动势,办公,科技 | Regular 单字重(自带 7° 斜) | 400 · 仅此一重,别写 bold |
| [alimama-daoliti]alimama-daoliti/INTRO.md | 阿里妈妈刀隶体 | 文艺人文·隶书 | 刀刻,隶书,锐利,国潮,武侠 | Regular 单字重 | 400 · 仅此一重,别写 bold |
| [douyin-sans]douyin-sans/INTRO.md | 抖音美好体 | 标题冲击 | 抖音,短视频,醒目,年轻 | 名义 Bold 单字重(SIL OFL 1.1) | **400 · OS/2实测=400，勿写700**(文件名Bold) |
| [english-roboto-flex]english-roboto-flex/INTRO.md | Roboto Flex | 英文点缀·现代无衬线 | VF,现代,万能,数字,眉题 | 可变字体(多轴) | 100–1000(VF) |
| [english-shantell]english-shantell/INTRO.md | Shantell Sans | 英文点缀·手写圆润 | 手写,圆润,bouncy,轻松 | Bouncy Regular(多变体可加) | 400 · 仅此一重,别写 bold |
| [english-eb-garamond]english-eb-garamond/INTRO.md | EB Garamond | 英文点缀·古典衬线 | 古典,衬线,优雅,正文 | Regular+Italic | 400(含真斜体) |
| [english-rozha-one]english-rozha-one/INTRO.md | Rozha One | 英文点缀·奢华展示 | Didone,奢华,大标题,高对比 | Regular | 400 · 仅此一重,别写 bold |
| [english-sigmar]english-sigmar/INTRO.md | Sigmar | 英文点缀·海报重显示 | 重显示,海报,粗壮 | Regular | 400 · 仅此一重,别写 bold |
| [english-chewy]english-chewy/INTRO.md | Chewy | 英文点缀·趣味圆润 | 趣味,圆润,可爱 | Regular | 400 · 仅此一重,别写 bold |
| [english-ranchers]english-ranchers/INTRO.md | Ranchers | 英文点缀·窄体活力 | 窄体,活力,运动感 | Regular | 400 · 仅此一重,别写 bold |
| [english-frijole]english-frijole/INTRO.md | Frijole | 英文点缀·粗糙质感 | 粗糙,质感,街头 | Regular | 400 · 仅此一重,别写 bold |
| [english-trochut]english-trochut/INTRO.md | Trochut | 英文点缀·装饰几何 | 装饰,几何,艺术 | Regular | 400 · 仅此一重,别写 bold |
| [english-miss-fajardose]english-miss-fajardose/INTRO.md | Miss Fajardose | 英文点缀·优雅签名 | 签名,手写,优雅,花体 | Regular | 400 · 仅此一重,别写 bold |
| [zcool-qingke-huangyou]zcool-qingke-huangyou/INTRO.md | 站酷庆科黄油体 | 标题冲击·圆胖展示 | 圆胖,超粗,可爱,泡泡,食品 | Regular 单字重(OFL1.1) | 400 · 仅此一重,别写 bold |
| [ma-shan-zheng]ma-shan-zheng/INTRO.md | 马善政毛笔楷书 | 文艺人文·手写毛笔 | 毛笔,手写,书法,国潮,茶会 | Regular 单字重(OFL1.1) | 400 · 仅此一重,别写 bold |
| [english-pacifico]english-pacifico/INTRO.md | Pacifico | 英文点缀·连笔花体 | 连笔,圆润,手写,茶会,甜品 | Regular 单字重(OFL1.1) | 400 · 仅此一重,别写 bold |
| [english-lobster]english-lobster/INTRO.md | Lobster | 英文点缀·复古连笔 | 复古,连笔,粗花体,美式 | Regular 单字重(OFL1.1) | 400 · 仅此一重,别写 bold |
| [english-baloo-2]english-baloo-2/INTRO.md | Baloo 2 | 英文点缀·泡泡圆体 | 泡泡,圆胖,膨胀,糖果,可变 | VF(wght 400–800, OFL1.1) | 400–800(VF), 默认400 |
| [english-luckiest-guy]english-luckiest-guy/INTRO.md | Luckiest Guy | 英文点缀·美式展示 | 美式,海报,块面,复古,促销 | Regular 单字重(Apache 2.0) | 400 · 仅此一重,别写 bold |
| [english-great-vibes]english-great-vibes/INTRO.md | Great Vibes | 英文点缀·优雅花体 | 花体,手写,连笔,奢华,杂志,浪漫 | Regular 单字重(SIL OFL 1.1) | 400 · 仅此一重,别写 bold |
| [english-playfair-display]english-playfair-display/INTRO.md | Playfair Display | 英文点缀·高对比衬线 | Didone,杂志,高级,时尚,编辑部,斜体 | VF Regular+Italic(SIL OFL 1.1) | 400–900(VF含真斜体) |
| [english-syne]english-syne/INTRO.md | Syne | 英文点缀·Y2K宽体展示 | Y2K,宽体,镀铬,先锋,未来,展示 | VF 400–800(SIL OFL 1.1) | 400–800(VF) |
| [english-cherry-bomb-one]english-cherry-bomb-one/INTRO.md | Cherry Bomb One | 英文点缀·膨胀泡泡体 | 泡泡,可爱,糖果,膨胀,二次元,棉花糖 | Regular 单字重(SIL OFL 1.1) | 400 · 仅此一重,别写 bold |
| [english-bungee]english-bungee/INTRO.md | Bungee | 英文点缀·复古块面展示 | 块面,复古,波普,街头,粗体,贴纸 | Regular 单字重(SIL OFL 1.1) | 400 · 仅此一重,别写 bold |
| [english-press-start-2p]english-press-start-2p/INTRO.md | Press Start 2P | 英文点缀·8bit像素体 | 像素,8bit,街机,赛博,复古游戏 | Regular 单字重(SIL OFL 1.1) | 400 · 仅此一重,别写 bold |
| [fusion-pixel-12px]fusion-pixel-12px/INTRO.md | 缝合像素 12px | 标题冲击·中日韩像素 | 像素,中文像素,8bit,二次元,游戏,可爱 | 12px Proportional zh_hans(SIL OFL 1.1) | 400 · 仅此一重,别写 bold |

## 本册用到的脚本

| 脚本 | 何时用 | 一行示例 |
|---|---|---|
| `fetch_font.py` | 字体按需下载 | `python scripts/fetch_font.py` |
| `add_font.py` | 字体入库登记 | `python scripts/add_font.py --help` |

> 参数的权威说明在脚本自身 `--help`(不在此复制);全量索引见 `docs/scripts.md`。
