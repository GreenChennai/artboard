# artboard 需求追问(开工前必过,防盲做)

---

## 触发规则

| 输入模式 | 追问强度 |
|---|---|
| A 文案直出 | **Brief Gate 全字段过一遍**(除非用户已给全必需要素,或明说「直接做 / 全按推荐」) |
| B 图片复刻 | 只核 用途 + 尺寸 两字段(视觉基准已在图里;风格配色跟随原图) |
| C 换风格 | 只核 用途 + 尺寸 两字段(风格配色是任务本身) |
| 同会话连做同需求多张 | 检查单只过一次,后续沿用 |

## 开工前检查单(Brief Gate,铁律 8 的落地形态)

> 把"要问什么"从隐性变显性:9 个字段、三态标注、缺项必问。
> **为什么**:用户常忘记给几项,Agent 又被允许"猜着补",结果交付后才发现 → 返工大修。
> 检查单的目的就是把"忘记提"拦在**开工前**。

| # | 字段 | 必需性 | 缺失时的追问话术 |
|---|---|---|---|
| 1 | 用途 / 投放在哪 | **必需** | "这张图发在哪?(小红书 / 公众号 / 电商 / 印刷…)" |
| 2 | 尺寸 / 比例 | **必需** | "尺寸用默认 1080×1440 还是指定?(mm/inch 也行)" |
| 3 | 视觉风格 / 气质 | **必需** | "给我 1–2 个气质词(如 克制 / 热烈 / 编辑感)" |
| 4 | 配色 / 品牌色 | 必需(可由风格推) | "有品牌色 hex 吗?没有我用该风格的默认 tokens" |
| 5 | 素材来源 + 是否需配图 | **必需** | "产品图你有吗?(产品本体只能你提供);另:要不要我找氛围图?" |
| 6 | 必含文案元素 | **必需** | "必须出现的元素有哪些?价格 / 日期 / 二维码 / 账号名 / 副标…逐条给我" |
| 7 | 交付格式 | 可推定 | "默认出 PNG;要不要 PDF / 矢量 / 动图?" |
| 8 | 明确禁忌(反参照) | 可选 | "有没有'不要出现'的?(如不要蓝紫渐变、不要人物)" |
| 9 | 期限 / 优先级 | 可选 | "有 deadline 吗?先要哪一版?" |

### 三态标注

每个字段标成三态之一:

- ✅ **已给**:用户明说了;
- 🟡 **可推定**:由其他字段或上下文推出来,**必须带依据**(写明"依据:你选了 XX"),依据不许是"我觉得";
- ❌ **缺失**:既没给也推不出 → 触发补齐。

### 三态汇报模板(问完即给,一张表看全)

```
【开工前检查单】
✅ 已给     用途=小红书封面 | 尺寸=1080×1440 | 禁忌=不要蓝紫渐变
🟡 可推定   配色=暖纸(依据:你选了"有质感手账风")
❌ 缺失     ① 必含文案元素  ② 是否要配图(初判:建议)
→ 请补这 2 项(其余我按上面的来):
   ① 必须出现的元素有哪些?(价格 / 日期 / 二维码 / 账号名…)
   ② 配图:我去图库找氛围图可以吗?还是纯排版?
```

**硬规则**:

1. ❌ 项**逐条列出并编号**;
2. **一次问完**(不挤牙膏);
3. 用户答复后**重新核一遍**检查单(答复可能引出新缺失);
4. **全部三态齐备(无 ❌)才允许进入 Step 1.5 / Step 4**;
5. 用户答"都行/你定" → 该字段转为"**已给(用户授权默认)**",并在假设清单里列出。

#### 封闭词表:用户给符号值时,不许猜

> 来源:open-design `skills/design-brief/SKILL.md`(Apache-2.0)的**封闭词表**机制。
> 它的价值不在"多一张表",而在两条硬规则 —— A 栏的取值是**封闭**的,表外的值必须**反问**。

| 维度 | 封闭取值(取自本技能既有真相源) | 真相源 |
|---|---|---|
| 风格 style | 52 套全谱系风格 `slug`(10 大美学集群,速查见 `references/styles-catalog.md`),或 9 个旧分册别名 `new-chinese / brand-editorial / cinema-event / swiss-editorial / xhs-cover / ecommerce-promo / tech-kv / data-longform / acg-doujin`(自动归一为新 slug) | `data/registries/styles-registry.json` |
| 气质/氛围 mood | 12 套氛围调制器 `slug`: `restrained-minimal`(简约/克制)、`luxury-elegant`(高雅/奢华)、`grand-opulent`(华丽/盛大)、`refined-delicate`(精致/细腻)、`abstract-avant`(抽象/先锋)、`healing-warm`(治愈/温暖)、`hardcore-industrial`(硬核/工业)、`mysterious-dark`(神秘/暗黑)、`playful-energy`(活泼/元气)、`professional-authority`(专业/权威)、`fresh-natural`(清新/自然)、`promo-conversion`(促销/强转化);也接受口语触发词(见 `references/mood-system.md`) | `data/registries/moods-registry.json` |
| 品类 format | 25 套物料预设:`xhs / long / banner / kv / square / vertical / card / a4p / trifold / rollup / gzh / yt / og / ig / channel / taobao / taobao34 / detail / a3p / slide / bili / splash / poster / book / badge58`(scaffold 直接支持的 18 项之外按注册表手写/延展) | `data/registries/formats-registry.json` |
| 配色 palette | 风格自带 palette tokens(`--c-bg/--c-surface/--c-ink/--c-primary/--c-accent/--c-muted`);**或**用户给的品牌 hex(走 `brand-system.md`) | `data/registries/styles-registry.json` 的 `styles[].palette` + `references/styles/<slug>.md` 的 `:root` |
| 字体调性 typography | 字体库里的族名(两级筛查见 `fonts/README.md`);"性格款 / 正文款 / 数字款"三类角色 | `fonts/README.md` |
| 密度 density | 稀 / 中 / 密(对应"密度目标 4/10"的留白刻度) | `guardrails.md §2` |
| 禁忌 exclude | 禁项清单(如"不要蓝紫渐变 / 不要人物 / 不要 emoji") | `guardrails.md §5` 反味清单 + `moods-registry.json` 冲突禁配 |
| 交付 deliver | 静态 PNG/JPG、动图 GIF/MP4、印刷 PDF/TIFF、矢量 SVG/EPS/AI/PPTX | `references/export.md` |

**硬规则 A · 未识别的值必须反问,不许猜**:

> 用户说 `palette=ocean_blue`、`风格=赛博国潮` 这类**表外值**时,标准回应是
> 「我不认识 `ocean_blue`;你是想要 ① 某风格自带的蓝 ② 品牌蓝(给我 hex)③ 我给你三个近似方向挑?」
> —— **不是**"我按大海蓝理解一下吧"。猜出来的配色一旦跑偏,整张图白做。

**硬规则 B · 末尾必须报告"哪些维度用了默认值、按哪条规则推的"**:

```
【默认值推导(未指定的维度)】
- 风格×氛围:style 取 routing top1、mood 默认 restrained-minimal(规则:style_router.py 路由 + 用户未提氛围)
- 配色:用该风格 palette tokens(规则:styles-registry.json 的 styles[].palette;旧别名 tech-kv → cinematic-tech-dark)
- 字体:主标走"性格款"、正文走"正文款"(规则:fonts/README 两级筛查,用户未指定族名)
- 密度:中(规则:静态海报默认档,用户未提留白偏好)
- 交付:PNG @2x(规则:未指定时按平台默认导出)
```

> 每条默认值都要能指到一条**规则**(风格分册 / 本册字段 / 平台默认),写不出规则的默认值
> 就是"我觉得"——那属于 ❌ 缺失,该去问(与三态标注的"可推定必须带依据"同一口径)。
> 这份报告放在三态汇报或假设清单**末尾**,别静默带过去。

### 「直接做」例外路径

用户明说「直接做 / 全按推荐 / 别问了」→ 跳过补齐,但**必须**输出:

```
【假设清单(请确认)】
用途=小红书封面 | 尺寸=1080×1440 | 风格=暖纸手账 | 配色=暖纸 tokens
素材=图库氛围图 1 张 | 必含元素=主标 + CTA(其余按你的文案) | 交付=PNG
→ 有异议现在说;无异议我按此开工(此后改需求按改稿走,不返工补齐)。
```

**关键差别**:这不是"复述",而是"**请确认**"——把不确定性显式摆到台面,让"忘记提"在开工前暴露。
用户仍不回复 → 按假设开工,并在交付汇报**首行再次列出假设清单**(留痕)。

## 五问(检查单的推荐问法,字段 1–5 的展开)

**Q1 · 用在哪?(决定品类 + 呈现骨架)** — 最重要,必问
- 线上内容(小红书/公众号/朋友圈)→ xhs/square 竖版骨架,Z 动线、首屏即全部
- 电商(主图/横幅/promo)→ square/banner,价格与卖点优先
- 线下印刷(易拉宝/海报/名片/三折页)→ 对应品类,按印刷字号阶与安全边距
- 发布会/品牌 → kv/vertical,深色克制骨架
➡️ 影响的不只是尺寸:骨架(单列/分栏/三段)、字号阶、留白策略全由用途反推。

**Q2 · 尺寸?** — 给默认防遗忘
➡️ 按用途给默认(如"小红书默认 1080×1440,2x 导出")并请确认;有特殊要求直接报 px/mm/inch,agent 换算进尺寸预设。**用户不改就用默认,但不许不问。**

**Q3 · 视觉风格与氛围?(两阶段动态路由)**
➡️ 不再从固定 9 套分册里硬挑,按**两阶段动态路由**走:
- **Stage 1 选 Style × Mood**:跑 `python scripts/style_router.py --brief "<需求>" --format <preset> --mood <氛围>` 从 `data/registries/styles-registry.json` 的 52 套全谱系风格 × `data/registries/moods-registry.json` 的 12 套氛围调制器中选定 `Style × Mood`(含 16 领域、exclude 反参照、9 旧别名归一、防垄断配额校验);看返回的 `top3[].style_slug / temperature / tier / score / reasons` 与 `quota_checks`,向用户推荐其一并给一句话理由。
- **Stage 2 生成 tokens**:锁定后跑 `python scripts/design_kit.py tokens --style <slug> --mood <mood>` 生成 `:root` 令牌(支持 52 套新 slug 与 9 套旧分册别名)。
- 用户描述气质("想要高级感")时按 `references/mood-system.md` 的口语触发词匹配最近 mood;`styles-catalog.md` 表外值按硬规则 A 反问,不许猜。

**Q4 · 配色?**
➡️ 有品牌色给 hex;没有 → 风格默认 tokens 或 style-system 八组色板选一组推荐。

**Q5 · 素材从哪来?(检查单字段 5:素材来源 + 是否需配图)**
➡️ **先判定,再问/再找**:按 materials.md §0 配图判定表给结论(写入 project.json.image_plan):
- 判定"必须"(电商/OOTD/食品)→ 声明"产品本体只能你供图",氛围图我主动去找;
- 判定"建议" → **不问即主动检索** 0–2 张氛围图(默认走图库干净 API;爬虫兜底自动带
  `版权风险-` 前缀并在交付时提醒更换);
- 判定"不需要" → 纯排版(这是**判定结论**,不是默认出口;交付时说明为什么不配图)。
依赖真实拍摄的品类(OOTD/菜品摆盘/探店环境)在 intake 时就声明"需要你供图",不许偷偷拿图库糊弄。
判定表与主动取图纪律的真相源在 materials.md §0;MCP/Bridge 通道见 mcp-assets.md。

**Q5.5 · 有没有明确「不想要」的?(反参照,可选)**
➡️ 一句话即可:"不要蓝紫渐变""不要出现人物""别太促销腔"。反参照直接写进分册禁则优先级最高位,
是消除 AI 默认味成本最低的手段。人格三词(软提示)与反参照一并写入项目 design-prompt.txt,
方法见 design-thinking.md §七。

### 分支:甲方奇思妙想(强硬偏离常规规则)

触发信号:「就要五彩斑斓的黑」「Logo 放大到占 1/3 屏」「8 个卖点全加粗加大标红」「红配绿荧光撞色」「定稿前改大红大黄促销风」等。按以下顺序处理,不硬顶拒单也不摆烂出丑图:

1. 先读 `references/client-override-rescue.md` 的 §1 双层底线 30 秒判定:
   - **触碰 P0(物理可读/不溢出/二维码可扫/关键信息不进盲区/导出不破版/字库版权与合规红线)** → 不让渡,改结构/载体/实现(拆页、折叠、加页、二维码跳转、换版式),用业务语言解释后果并给两个替代方案。
   - **仅触犯 P1 审美惯例** → 进入兜底模式,按 §2 的 10 大止损配方对应编号(`colorful-black` / `logo-one-third` / `all-eight-points` / `clashing-colors` / `bold-red-explosion` / `text-on-busy-photo` / `tacky-3d-gold` / `multi-qr-channels` / `style-mashup` / `last-minute-promo`)执行,保住高级感锚点。
2. 留痕与豁免:在 `project.json` 写 `client_override: true`、`override_recipes`、`override_reason`(≥12 字,含确认人与日期);`python scripts/check_slop.py <proj>/src --client-override` 与 `python scripts/check_compliance.py <proj>/src --client-override --override-reason "..."` 只定点豁免 P1,禁用通配;**P0 与《广告法》ADVISORY 永不豁免**。
3. 《广告法》命中仅 ADVISORY 提醒、不阻断出图:按 `references/compliance/ad-law-advisory.md` 做 HTML 注释 + 完工汇报双落盘,每条命中只给唯一修改方案。

**Q6 · 要不要一次给 4 个方向供你选?(可选,仅提议)**
➡️ 仅当任务适合多方向探索(风格未定/用户犹豫)且用户未表态时,**提议一次**:
"要不要一次出 A/B/C/D 四稿让你挑?"——**仅提议,用户答"要"才执行**(细则见 multi-draft.md);
答"不用"或未接话 → 单稿。**不默认问、不默认执行**:默认流水线永远单稿,多稿是用户点的那道菜,
主动执行会烧 token 并打乱交付节奏。

## 简报输出(问完即给,生图式)

**前置条件:检查单无 ❌**(或用户已明说「直接做」并确认了假设清单)才进入本步。
五问的答案汇总成一段「设计提示词」输出给用户(画面描述/风格/配色/字体/素材五行),
用户确认或修改后动工——这是与 AI 生图体验对齐的关键一步:**先看到要画什么,再看到画出来的**。
检查单本身写入项目 `design-prompt.txt` 头部,可用 `scripts/check_brief.py` 机检。

## 追问纪律

1. **一次打包问完**检查单要求的全部字段(或触发规则要求的子集),禁止挤牙膏式一问一答。
2. 每项带推荐;用户可整句回「全按推荐」。
3. **缺失 ≥1 → 强制补齐一轮,不许用推荐值静默补齐**:❌ 项逐条编号、一次问完;用户答复后**重核一遍检查单**(答复可能引出新缺失)。
4. 补齐**只一轮**;用户仍不答且未说「直接做」→ 停下来向用户说明"还差哪几项",**不许自行按推荐开工**。仅「直接做/全按推荐」可跳闸,跳闸时必须输出**假设清单并请确认**(见上节模板);用户不回复则按假设开工、交付汇报首行再列假设留痕。
5. 复刻/换风格任务的追问同样复述确认后再动工。

## 本册用到的脚本

| 脚本 | 何时用 | 一行示例 |
|---|---|---|
| `check_brief.py` | Brief Gate 检查单机检 | `python scripts/check_brief.py <项目>/design-prompt.txt` |
| `style_router.py` | Q3 两阶段路由 Stage 1:选 Style × Mood | `python scripts/style_router.py --brief "春季新品主图" --format taobao --mood playful-energy` |
| `design_kit.py` | Q3 Stage 2:按 Style × Mood 生成 tokens | `python scripts/design_kit.py tokens --style guochao-trendy --mood playful-energy` |
| `check_compliance.py` | 甲方兜底留痕后的 P0/P1 + ADVISORY 机检 | `python scripts/check_compliance.py <proj>/src --client-override --override-reason "..."` |

> 参数的权威说明在脚本自身 `--help`(不在此复制);全量索引见 `docs/scripts.md`。
