# 氛围调制系统(Style × Mood 正交调制 · 12 套速查)

> **何时读**:已选定风格 slug,需要按用户口语氛围调节留白/光影/纯度/节奏;或使用 `style_router.py` 与 `design_kit.py tokens --mood` 查参数与禁配时。
> **口径**:本册是 `1.3B 板块三 · 12 大氛围调制器` 的工程速查;Style 基因见 `references/styles/`,全量参数 JSON 源为 `mood-modulators.v1.json`(与 `data/registries/` 对齐)。

---

## 1. 正交关系与优先级:Style 定骨架,Mood 定呼吸

```text
Final = Format.constraints ⊗ [ Style.tokens ⊕ (w_mood · Mood.delta) ]   # 默认 w_mood = 0.6
```

| 优先级(高 → 低) | 层 | 管什么 | 边界 |
| :--- | :--- | :--- | :--- |
| **P0** | **Format 硬约束** | 安全区 / 最低字号 / 比例 / 输出链路 / `bitmap_budget` / `motion_budget` | 最高优先;可裁剪留白、字号、动效与还原度策略 |
| **P1** | **Style.signature_dna** | 几何母题、版式骨架、字体角色栈、硬边属性 | 不可被 Mood 抹掉;冲突时 Style 优先 |
| **P2** | **Mood.delta** | 留白、光影、HSB 的 S/B、圆角、线宽、字重/字距/行高、动效节奏 | 只在 P0 允许范围内做增量,越界 clamp |
| **P3** | **全局默认变量** | 8px 间距基准、60-30-10 面积比、WCAG AA 对比度 | 兜底默认值 |

**七条调制铁律:**

1. **不改图形语法**:Mood 只改「呼吸、光影、纯度、节奏」;换 mood 不换几何母题、字体家族角色与版式骨架。
2. **区间 + 中点**:每个 mood 同时给区间与中点;区间用于 clamp 防翻车,中点用于从 Style 当前值 lerp。
3. **硬边保护**:`swiss-international / constructivism / neo-brutalism / techwear-hud / transit-wayfinding / blueprint / pixel-8bit` 的 `radius = 0` 属 Signature,不被圆角类 mood 覆盖。
4. **禁配即硬过滤**:§4 冲突禁配与 `avoid_when` 同权,路由阶段命中即 `-∞`,不是降权。
5. **色彩只动 S/B 与色温**:保留 Style 五角色色板(`bg/surface/ink/primary/accent`);强调色面积 clamp 5%–15%。
6. **Format 永远最高**:`motion_budget = 0` → 所有时长归零;`min_font_px` 高于 mood 建议 → 按 Format 执行并减少信息密度。
7. **冲突打标**:clamp 后若与 Style 的 `avoid_when` 冲突,保留 Style 骨架,`w_mood` 降为 0.3,输出带 `conflict_flag: true` 与原因。

---

## 2. 12 套氛围调制器速查表(全字段)

### 2.1 场景识别 · 留白 · 色彩(HSB 与色温)

| # | `slug` | 中文名 | 口语触发词 | 留白占比 | S / B 目标区间 | 色温倾向 |
| :--- | :--- | :--- | :--- | :---: | :--- | :--- |
| M1 | `restrained-minimal` | 简约 / 克制 | 极简、留白、克制、性冷淡、高级感、干净利落、别太满、去装饰、大牌感、像苹果、像无印良品 | 0.60–0.80 | S 0–12% / B 88–98%(浅)或 8–18%(深) | 中性 5500–6500K |
| M2 | `luxury-elegant` | 高雅 / 奢华 | 贵气、高级、高端、奢华、轻奢、高定、奢牌感、显贵、老钱风、静奢、珠宝感、有质感 | 0.55–0.75 | S 5–35% / B 5–20%(黑金)或 85–95%(静奢) | 暖 3000–3800K / 静奢 4500–5000K |
| M3 | `grand-opulent` | 华丽 / 盛大 | 隆重、大气、盛大、庆典、年会、盛典、颁奖礼、仪式感、史诗感、宏大、春节大片、周年庆 | 0.15–0.30 | S 65–90% / B 35–75%(高光 85–100%) | 暖金光 3000–3500K |
| M4 | `refined-delicate` | 精致 / 细腻 | 精致、细腻、温柔、柔光、莫兰迪、奶油风、呼吸感、讲究、法式、轻奢质感、小红书质感 | 0.45–0.60 | S 10–30% / B 78–96% | 中性偏暖 4500–5500K |
| M5 | `abstract-avant` | 抽象 / 先锋 | 前卫、先锋、艺术感、实验、酷、不走寻常路、怪一点、概念、解构、画廊感、叛逆 | 0.30–0.65 | S 0% 或 85–100% / B 10–95%(两极) | 冷白混合 5000–7000K 或反自然光 |
| M6 | `healing-warm` | 治愈 / 温暖 | 治愈、温暖、松弛、慢生活、烟火气、暖阳、奶油、日系、手作、疗愈、松弛感 | 0.45–0.65 | S 15–40% / B 75–96% | 暖 3500–4500K(黄金时刻) |
| M7 | `hardcore-industrial` | 硬核 / 工业 | 硬核、机甲、机能、工业感、力量感、军事、科技重工、机械、速度、赛博装备、性能 | 0.20–0.35 | S 0–15%(警示色 85–100%) / B 8–30% | 冷 6500–8000K(金属冷光) |
| M8 | `mysterious-dark` | 神秘 / 暗黑 | 高级黑、神秘、悬疑、暗黑、冷感、电影感、深邃、未知、沉浸、暗调 | 0.50–0.70(留黑) | S 15–50% / B 2–18%(微光点缀 60–85%) | 冷 6500–9000K(月光)+ 暗红点缀 |
| M9 | `playful-energy` | 活泼 / 元气 | 年轻、元气、可爱、多巴胺、活力、潮、少女、减龄、有趣、热闹、蹦跳、多巴胺配色 | 0.25–0.40 | S 70–95% / B 85–100% | 中性明亮 5200–6000K |
| M10 | `professional-authority` | 专业 / 权威 | 专业、靠谱、权威、正式、信任、金融感、白皮书、咨询、机构、严谨、商务、政企 | 0.40–0.55 | S 35–75%(H 175°–225° 蓝青系) / B 18–45%(配白底 96–100%) | 冷中性 6000–6500K |
| M11 | `fresh-natural` | 清新 / 自然 | 清新、自然、植物系、环保、有机、氧气感、森系、干净、透气、天然、无添加 | 0.45–0.65 | S 20–55% / B 70–96% | 中性偏暖 5000–5600K(清晨日光) |
| M12 | `promo-conversion` | 促销 / 强转化 | 大促、爆款、直降、限时、秒杀、618、双11、热卖、抢、福利、低价、转化、主图、种草 | 0.15–0.25(结构化分区) | S 80–100% / B 75–98% | 暖高能 3200–4000K |

### 2.2 形态 · 字体参数(圆角 / 线宽 / 阴影 / 字重 / 字距 / 行高)

| # | `slug` | 圆角阶梯 sm/md/pill(px) | 描边线宽(px) | 阴影模式 | 字重区间 | 标题字距(em) | 正文行高 |
| :--- | :--- | :---: | :---: | :--- | :---: | :---: | :---: |
| M1 | `restrained-minimal` | 0 / 2 / 4 | 0.5–1 | 无(或 4–8% AO 微弥散) | 300–500 | +0.04 ~ +0.10(EN caps +0.08 ~ +0.12) | 1.65–1.80 |
| M2 | `luxury-elegant` | 0 / 2 / 6 | 0.5–1(金色细双线) | 边缘光 / low-key 侧逆光(无柔黑影) | 300–500 | +0.15 ~ +0.30(CN +0.10 ~ +0.20) | 1.60–1.75 |
| M3 | `grand-opulent` | 0 / 2 / 4 | 1–2(金线) | 体积光 / 放射光束 + 边缘光 | 700–900 | +0.04 ~ +0.10 | 1.50–1.60(标题 1.15–1.30) |
| M4 | `refined-delicate` | 2 / 8 / 16 | 0.5–0.75 | 微弥散柔光(低透明暖灰) | 200–400 | +0.08 ~ +0.18 | 1.60–1.80 |
| M5 | `abstract-avant` | 0 / 0 / 999(胶囊仅点缀) | 1–3 | 硬投影 / 色散重影 | 200 + 900 极端混搭 | -0.04 ~ +0.25(两极) | 1.50–1.65(标题 1.00–1.20) |
| M6 | `healing-warm` | 8 / 16 / 24(另 999 可选) | 1–2(圆头) | 微弥散暖影 / 无 | 400–500 | +0.03 ~ +0.08 | 1.70–2.00 |
| M7 | `hardcore-industrial` | 0 / 0 / 0(45° 切角代替圆角) | 1–1.5(锚点块 3×12) | 硬边投影 / 金属冷高光 + 边缘光 | 700–900 | +0.15 ~ +0.25(微缩参数) | 1.25–1.40(正文 1.50) |
| M8 | `mysterious-dark` | 0 / 2 / 4 | 0.5–1 | 极低调聚光 / 迷雾轮廓光 + 暗角 | 300–400 | +0.18 ~ +0.35 | 1.50–1.70 |
| M9 | `playful-energy` | 12 / 24 / 999 | 2–4(粗黑硬描边) | 硬投影(0 blur 偏移)或糖果软高光 | 700–900 | -0.01 ~ +0.02 | 1.40–1.55 |
| M10 | `professional-authority` | 4 / 8 / 12(胶囊 999 仅按钮) | 1–1.5(图标 1.5–2) | 微弥散 elevation `0 4px 16px rgba(15,23,42,.08)` | 400–700 | 0 ~ +0.02 | 1.50–1.60 |
| M11 | `fresh-natural` | 6 / 12 / 20 | 1–1.5 | 微弥散(自然光柔影) | 300–500 | +0.04 ~ +0.10 | 1.60–1.80 |
| M12 | `promo-conversion` | 4 / 12 / 999(价签胶囊) | 2–4(硬分区 / 粗描边) | 硬投影(0 blur)或强主光聚焦 | 800–900 | -0.02 ~ 0(价格数字收紧,标签 +0.02) | 1.15–1.30(正文 1.45) |

### 2.3 动效参数(缓动曲线与时长)

| # | `slug` | 动效缓动曲线 | 时长(ms) |
| :--- | :--- | :--- | :---: |
| M1 | `restrained-minimal` | `cubic-bezier(0.22, 1, 0.36, 1)` | 450–700 |
| M2 | `luxury-elegant` | `cubic-bezier(0.16, 1, 0.3, 1)` | 700–1200 |
| M3 | `grand-opulent` | `cubic-bezier(0.16, 1, 0.3, 1)`(叠加视差) | 600–1000 |
| M4 | `refined-delicate` | `cubic-bezier(0.25, 0.46, 0.45, 0.94)` | 380–600 |
| M5 | `abstract-avant` | `cubic-bezier(0.77, 0, 0.175, 1)` 或 `steps(6)` | 250–500 |
| M6 | `healing-warm` | `cubic-bezier(0.33, 1, 0.68, 1)` | 600–900 |
| M7 | `hardcore-industrial` | `cubic-bezier(0.2, 0.9, 0.1, 1)`(急停硬切) | 120–220 |
| M8 | `mysterious-dark` | `cubic-bezier(0.22, 0.61, 0.36, 1)` | 800–1400 |
| M9 | `playful-energy` | `cubic-bezier(0.34, 1.56, 0.64, 1)`(过冲) | 250–450 |
| M10 | `professional-authority` | `cubic-bezier(0.2, 0, 0, 1)`(M3 Standard) | 200–300 |
| M11 | `fresh-natural` | `cubic-bezier(0.4, 0, 0.2, 1)` | 400–650 |
| M12 | `promo-conversion` | 入场 `cubic-bezier(0.34, 1.56, 0.64, 1)`;按钮呼吸 `ease-in-out` | 入场 150–250;呼吸 900–1200 |

---

## 3. 黄金混搭表(`golden_with`:fit_mood = 1.0)

| # | `slug` | 推荐 Style slug |
| :--- | :--- | :--- |
| M1 | `restrained-minimal` | `swiss-international`、`wabi-sabi`、`gallery-white`、`magazine-grid`、`sato-minimal-symbol`、`song-minimal` |
| M2 | `luxury-elegant` | `luxe-didone`、`quiet-luxury-beauty`、`art-deco`、`neo-chinese`、`song-minimal`、`exhibition-poster` |
| M3 | `grand-opulent` | `baroque-opulent`、`dunhuang-heavycolor`、`art-deco`、`guochao-trendy`、`exhibition-poster`、`papercut`、`neo-chinese` |
| M4 | `refined-delicate` | `quiet-luxury-beauty`、`art-nouveau`、`wabi-sabi`、`watercolor-picturebook`、`magazine-grid`、`lu-jingren-bookcraft`、`shoujo-manga` |
| M5 | `abstract-avant` | `acid-graphics`、`collage-zine`、`maximalism`、`constructivism`、`oversized-type`、`cyber-chinese`、`exhibition-poster`、`vaporwave` |
| M6 | `healing-warm` | `watercolor-picturebook`、`wabi-sabi`、`risograph`、`zen-garden`、`art-nouveau`、`papercut`、`shoujo-manga` |
| M7 | `hardcore-industrial` | `techwear-hud`、`blueprint`、`constructivism`、`cyberpunk-neon`、`neo-brutalism`、`cinematic-tech-dark`、`synthwave`、`graffiti-street` |
| M8 | `mysterious-dark` | `film-noir`、`cinematic-tech-dark`、`cyberpunk-neon`、`art-deco`、`exhibition-poster`、`hk-street-signs`、`synthwave` |
| M9 | `playful-energy` | `dopamine-genz`、`memphis`、`graffiti-street`、`y2k-chrome`、`guochao-trendy`、`acg-goods`、`cel-shading-anime`、`papercut`、`shoujo-manga` |
| M10 | `professional-authority` | `swiss-international`、`tufte-data-broadsheet`、`latex-paper`、`distill-style`、`transit-wayfinding`、`magazine-grid`、`blueprint`、`lu-jingren-bookcraft` |
| M11 | `fresh-natural` | `wabi-sabi`、`zen-garden`、`watercolor-picturebook`、`risograph`、`art-nouveau`、`papercut` |
| M12 | `promo-conversion` | `neo-brutalism`、`dopamine-genz`、`oversized-type`、`guochao-trendy`、`memphis`、`graffiti-street`、`cel-shading-anime` |

---

## 4. 冲突禁配表(`forbidden_with`:路由命中即 `-∞`)

| # | `slug` | 禁配 Style slug |
| :--- | :--- | :--- |
| M1 | `restrained-minimal` | `maximalism`、`baroque-opulent`、`dopamine-genz`、`memphis`、`graffiti-street`、`neo-brutalism` |
| M2 | `luxury-elegant` | `dopamine-genz`、`memphis`、`pixel-8bit`、`neo-brutalism`、`graffiti-street`、`vaporwave` |
| M3 | `grand-opulent` | `wabi-sabi`、`zen-garden`、`gallery-white`、`swiss-international`、`blueprint`、`latex-paper` |
| M4 | `refined-delicate` | `neo-brutalism`、`techwear-hud`、`graffiti-street`、`pixel-8bit`、`acid-graphics`、`memphis` |
| M5 | `abstract-avant` | `transit-wayfinding`、`latex-paper`、`quiet-luxury-beauty`、`wabi-sabi`、`zen-garden`、`tufte-data-broadsheet` |
| M6 | `healing-warm` | `cyberpunk-neon`、`techwear-hud`、`film-noir`、`acid-graphics`、`baroque-opulent`、`synthwave` |
| M7 | `hardcore-industrial` | `watercolor-picturebook`、`quiet-luxury-beauty`、`art-nouveau`、`shoujo-manga`、`papercut`、`zen-garden` |
| M8 | `mysterious-dark` | `dopamine-genz`、`memphis`、`watercolor-picturebook`、`papercut`、`risograph`、`guochao-trendy` |
| M9 | `playful-energy` | `film-noir`、`latex-paper`、`tufte-data-broadsheet`、`quiet-luxury-beauty`、`wabi-sabi`、`cinematic-tech-dark` |
| M10 | `professional-authority` | `acid-graphics`、`vaporwave`、`graffiti-street`、`maximalism`、`dopamine-genz`、`memphis`、`y2k-chrome` |
| M11 | `fresh-natural` | `cyberpunk-neon`、`techwear-hud`、`baroque-opulent`、`y2k-chrome`、`synthwave`、`acid-graphics` |
| M12 | `promo-conversion` | `wabi-sabi`、`zen-garden`、`quiet-luxury-beauty`、`art-nouveau`、`film-noir`、`gallery-white` |

---

## 5. 合成算例(照抄判定口径)

| 输入(Style × Mood × Format) | 合成关键参数 | 判定 |
| :--- | :--- | :--- |
| `risograph` × `healing-warm` × 小红书 3:4(纯代码) | 留白 `lerp(0.42, 0.55, 0.6)=0.50`;S 15–40%;暖 3500–4500K;圆角 8/16/24px;描边 1–2px 柔暖影;字重 400–500;`cubic-bezier(0.33,1,0.68,1)` 600–900ms;`bitmap_assist=false`(还原度 78%) | 通过 |
| `swiss-international` × `promo-conversion` × 电商主图 1:1 | 硬边保护 `radius=0`;留白压到 0.40 硬分区;瑞士红扩大到 30% 利益块;字重 800–900;价格数字 4× 级差;入场 180ms 过冲 | 通过(硬边与 Format 优先) |
| `maximalism` × `professional-authority` × 白皮书封面 | mood 禁配表命中 `maximalism` → Stage 2 置 `-∞`;改派 `tufte-data-broadsheet` × `professional-authority` | 拒绝并重路由 |

---

## 6. CLI 用法

```bash
# 1) 两阶段路由:自然语言 brief → Top-3(style_slug × mood_slug × format)+ reasons
python scripts/style_router.py route --brief "新茶饮春季新品小红书封面,要年轻有元气,别太冷淡" --format xhs_cover --bitmap-budget 0

# 2) 指定 mood / 反参照过滤
python scripts/style_router.py route --brief "春季新品主图" --mood playful-energy --exclude 冷淡风 --format ecommerce_main

# 3) 锁定组合后输出调制后的 :root tokens(mood 可传 slug 或中文口语词)
python scripts/design_kit.py tokens --style guochao-trendy --mood playful-energy --format css

# 4) 查看 12 个 mood 的完整参数与黄金/禁配清单
python scripts/style_router.py list --moods
```

> `style_router.py` 输出必须带 `top3[].style_slug / temperature / tier / score / reasons`、`mood`、`quota_checks` 与 `bitmap_assist`;`conflict_flag: true` 时须附原因。精确参数以各脚本 `--help` 为准。

---

## 本册用到的脚本

| 脚本 | 何时用 | 一行示例 |
| :--- | :--- | :--- |
| `style_router.py` | brief → Style × Mood × Format 两阶段路由、禁配过滤与配额选择 | `python scripts/style_router.py route --brief "..." --format xhs_cover` |
| `design_kit.py` | 锁定 style + mood 后直出 `:root` tokens(`--c-*` + `--ab-*`) | `python scripts/design_kit.py tokens --style swiss-international --mood restrained-minimal` |

> 参数的权威说明在脚本自身 `--help`(不在此复制);全量索引见 `docs/scripts.md`。
