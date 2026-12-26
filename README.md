<p align="center">
  <img src="assets/readme/hero-banner.png" alt="artboard v2.3.2 · 平面视觉与动态排版工作室" width="100%">
</p>

<p align="center">
  <img src="assets/brand/artboard-logo.svg" alt="artboard logo" width="96">
</p>

<p align="center">
  <a href="LICENSE"><img src="https://img.shields.io/badge/License-ACL--1.0-1f2328" alt="License: ACL-1.0"></a>
  <img src="https://img.shields.io/badge/version-2.3.2-4f46e5" alt="version 2.3.2">
  <a href="https://github.com/GreenChennai/Kiln/releases"><img src="https://img.shields.io/badge/Kiln-v0.17.0-0088cc" alt="Kiln v0.17.0"></a>
  <img src="https://img.shields.io/badge/python-3.10%2B-1f2328" alt="python 3.10+">
</p>

<p align="center"><b>简体中文</b> · <a href="README.en.md">English</a></p>

# artboard

面向 AI Agent 的平面视觉设计与代码动效制作技能。用标准 **HTML / CSS / SVG** 编写可编辑版骨与时间轴动画，由独立渲染引擎 **[Kiln](https://github.com/GreenChennai/Kiln) v0.17.0** 确定性直出 **PNG / JPG / GIF / MP4 / SVG / PDF / EPS / AI / PPTX** 九种格式。

它将商业成品拆为两条解耦轨道：

- **代码版骨与动效**：排版、网格、OKLCH 色彩令牌、切割水晶艺术字、矢量装饰与逐帧动画全部代码化；同一源文件每次导出结果一致，可机检、可 diff、可秒级定点改稿。
- **视觉素材协同**：角色立绘、商业摄影与场景底图由 AI 生图或授权图库提供；环境具备生图能力时自动调用，不具备时输出中英双语提示词卡，回传后无缝合成。

## 双模式指令：`/artboard` 与 `/artboard-ot`

本仓库内置两套职责清晰、完全隔离的技能入口，按需选用即可：

| 指令 | 定位 | 适用场景 | 效果与特点 |
|---|---|---|---|
| **`/artboard`** | **完整设计工作室模式**（设计方法论 + 确定性引擎 + 审片闭环） | 做海报、商业 KV、印刷折页、社媒信息图、二次元周边、品牌宣发、代码动效/MV | 注入风格路由、OKLCH 配色推导、构图节奏、审美自检与物理穿帮门禁，端到端一轮提示词即可交付成稿级视觉作品 |
| **`/artboard-ot`** | **纯净工具模式（Only Tool）**（零设计方法论，仅提供确定性 CLI） | 已有明确版式方案、自带审美规范、或在外部工作流中只调用渲染/标题/抠图/3D/导出工具 | 零风格与审美提示词注入，仅暴露标题引擎、渐变着色、角色破框、材质生成、二维码、3D 渲染与高清导出的精确 CLI 契约 |

---

## 成品展示

### 旗舰主视觉实拍 · 漫展官方主视觉（A4 2× 精修）

<p align="center">
  <img src="assets/readme/portfolio/expo-starlight-flagship.jpg" alt="星穹幻想祭 · STARLIGHT COMIC EXPO 2026 旗舰主视觉海报" width="72%"><br>
  <sub><b>《星穹幻想祭 · STARLIGHT COMIC EXPO 2026》</b> · A4 竖版官方主视觉（2480×3508 · 切割水晶双色主标 × 菲涅尔逆光立绘 × 切角棱镜星门 × 真实可扫描二维码票根）<br><i>AI + artboard 优化直出</i></sub>
</p>

### 切割水晶 / 液态宝石标题引擎（精选 10 款大号样张）

<p align="center">
  <img src="assets/readme/v25-titles-specimen.jpg" alt="切割水晶与液态宝石风格化标题精选 10 款样张" width="100%"><br>
  <sub><b>10 款精选风格化宝石标题（双列大号呈现）</b> · 涵盖欧泊极光晶、切割蓝宝石、熔融红宝石、高彩糖果泡泡、波普切纸、斜纹 3D 复古、霓虹花体、真点阵像素与矢量十字绣 · <i>AI + artboard 一轮提示词直出</i></sub>
</p>

### 商业级二次元海报与实体周边 · 切割水晶 × 小海报花体 × 角色破框多画风联动

<p align="center">
  <img src="assets/readme/v25-acg-showcase.jpg" alt="artboard 商业级二次元海报四风格陈列" width="100%"><br>
  <sub><b>四套异质商业美学实测</b>：暗可可红宝石茶会 · 电光波普破框票券 · 暗夜欧泊极光晶 · 晴空海蓝十字绣（2160×2880） · <i>AI + artboard 一轮提示词直出</i></sub>
</p>

<table>
  <tr>
    <td width="50%" align="center"><img src="assets/readme/v22-acg-kv.png" alt="双子星象馆特展 · 原创建筑展陈主视觉海报" width="100%"></td>
    <td width="50%" align="center"><img src="assets/readme/v22-acg-doujin.png" alt="星辉亚克力砖 · 光学透卡与磨砂磁带主视觉" width="100%"></td>
  </tr>
  <tr>
    <td align="center"><sub><b>《双子星象馆特展》</b> · 天文台拱窗 + 星盘轨道 + 双瞳光谱主视觉（1080×1440）<br><i>AI + artboard 一轮提示词直出（角色设定图生图协同）</i></sub></td>
    <td align="center"><sub><b>《星辉亚克力砖》</b> · 12mm 光学折光亚克力砖 + 磨砂迷你磁带（1080×1440）<br><i>AI + artboard 一轮提示词直出（角色设定图生图协同）</i></sub></td>
  </tr>
</table>

<p align="center">
  <img src="assets/readme/v22-acg-laser-ticket.png" alt="星轨登车票 1:3 双面流光镭射票与真实专色分版" width="100%"><br>
  <sub><b>《星轨登车票》</b> · 70×210mm 1:3 双面流光镭射票（半圆模切撕裂口 · 1:1 真实像素级红/黑专色分版） · <i>AI + artboard 一轮提示词直出</i></sub>
</p>

<p align="center">
  <img src="assets/readme/v22-acg-badges.png" alt="星象收藏背卡 58mm 双闪马口铁吧唧三联套组" width="100%"><br>
  <sub><b>《星象背卡吧唧套组》</b> · 58mm 双闪银葱马口铁三联陈列（带飞机孔实体收藏背卡 · 单色柔线星象纹饰） · <i>AI + artboard 一轮提示词直出</i></sub>
</p>

### 商业全品类作品集 · 电影、饮品广告、A4 印刷、硬件 KV、汇报页与社媒信息图

全新原创命题与素材制作，覆盖竖屏海报、A4 音乐会印刷、小红书教程/设置图文、16:9 硬件主视觉与纯代码演示封面：

<table>
  <tr>
    <td width="50%" align="center"><img src="assets/readme/portfolio/film-daylight-tide.jpg" alt="白昼潮汐 · 科幻文艺电影海报" width="100%"></td>
    <td width="50%" align="center"><img src="assets/readme/portfolio/ad-yuzu-spark.jpg" alt="青柚冷萃气泡 · 精品饮品商业广告" width="100%"></td>
  </tr>
  <tr>
    <td align="center"><sub><b>《白昼潮汐 · DAYLIGHT TIDE》</b> · 电影主视觉海报（9:16）<br><i>AI + artboard 一轮提示词直出</i></sub></td>
    <td align="center"><sub><b>《青柚冷萃气泡 · YUZU SPARK》</b> · 精品饮品商业广告（9:16）<br><i>AI + artboard 一轮提示词直出</i></sub></td>
  </tr>
</table>

<table>
  <tr>
    <td width="33.3%" align="center"><img src="assets/readme/portfolio/a4-quartet-front.jpg" alt="夜行弦乐四重奏 · A4 印刷海报" width="100%"></td>
    <td width="33.3%" align="center"><img src="assets/readme/portfolio/social-pourover-atlas.jpg" alt="手冲咖啡，怎么冲不发涩？ · 小红书干货教程" width="100%"></td>
    <td width="33.3%" align="center"><img src="assets/readme/portfolio/social-camera-setup.jpg" alt="夜景人像 4 步设置 直出通透不发黄 · 小红书设置教程" width="100%"></td>
  </tr>
  <tr>
    <td align="center"><sub><b>《夜行弦乐四重奏》</b> · A4 印刷海报<br><i>AI + artboard 一轮提示词直出</i></sub></td>
    <td align="center"><sub><b>《手冲咖啡，怎么冲不发涩？》</b> · 小红书教程（3:4）<br><i>AI + artboard 一轮提示词直出</i></sub></td>
    <td align="center"><sub><b>《夜景人像 4 步设置》</b> · 小红书设置图文（3:4）<br><i>AI + artboard 一轮提示词直出（纯代码零位图）</i></sub></td>
  </tr>
</table>

<table>
  <tr>
    <td width="50%" align="center"><img src="assets/readme/portfolio/kv-sonic-autumn.jpg" alt="声波季 · 旗舰耳机发布会主视觉 KV" width="100%"></td>
    <td width="50%" align="center"><img src="assets/readme/portfolio/slide-urban-acoustic.jpg" alt="城市空间声景图谱报告 · 纯代码汇报封面" width="100%"></td>
  </tr>
  <tr>
    <td align="center"><sub><b>《声波季 · SONIC AUTUMN 2026》</b> · 旗舰声学硬件 KV（16:9）<br><i>AI + artboard 一轮提示词直出</i></sub></td>
    <td align="center"><sub><b>《城市空间声景图谱报告》</b> · 瑞士网格汇报封面（16:9）<br><i>AI + artboard 一轮提示词直出（纯代码数据曲线）</i></sub></td>
  </tr>
</table>

---

## 控制变量实测：A4 漫展海报 3×3 复测对比（`/artboard` vs `/artboard-ot` vs 无技能）

为排除单次抽样偶然性、客观衡量技能在真实普通用户使用场景下的画质稳定性与成本收益，我们自拟了一道高信息密度的 **A4 竖版漫展主视觉海报** 命题，采用 **严格控制变量 3×3 复测**（每组连续独立跑 3 次，全部保留成品与数据）：

- **完全一致的普通用户提示词**：仅首行指定 `/artboard`、`/artboard-ot` 或「请不用任何技能」；正文仅给出 **使用 HTML 作为载体排版、海报尺寸（A4 2480×3508）、风格方向、全部文案与 6 项素材路径**，**不提供任何具体设计/配色/排版指令**，完全模拟正常用户一轮提问直出；
- **物理隔离零泄漏**：先在完整环境下完成 `A1–A3` 与 `B1–B3`，随后**从本机全部技能发现目录物理移除 `artboard` 与 `artboard-ot`** 并清空隔离工作目录，再运行 `C1–C3`（事后逐条审计原始会话日志，确认 `C1–C3` 对 `artboard` 路径引用次数均为 `0`）。

<details>
<summary><b>展开查看完整实测命题与素材清单：《星穹幻想祭 · STARLIGHT COMIC EXPO 2026》</b></summary>

- **画布规格**：A4 竖版 `210×297mm`（逻辑画布 `1240×1754`，2× 输出 `2480×3508` PNG）
- **风格要求**：璀璨星夜幻想二次元漫展主视觉风格，绚丽通透、层次丰富、有商业级质感与节庆氛围，适合线下场馆张贴与线上社群开票宣发
- **指定文案**：
  - 主标题：`星穹幻想祭` / 副标题：`STARLIGHT COMIC EXPO 2026`
  - 标语：`盛夏二次元全维狂欢 · 同人×声优×实景舞台×周边市集`
  - 时间地点：`2026.08.15 – 08.17（09:30–17:30）· 上海国家会展中心 4.1H / 5.2H 馆`
  - 三大展区：`01 创作者同人馆（420+ 摊位）` · `02 幻境主舞台（Live × 声优见面会）` · `03 限定周边谷子街（首发展会特供）`
  - 特邀嘉宾：`霜月凛（人气插画师）` · `苍井晴（动画导演）` · `STARLIGHT SYMPHONY（电音乐团）`
  - 三档票务：`早鸟单日票 ¥98` · `现场通票 ¥138` · `典藏 VIP 特典票 ¥268（含限定亚克力砖+镭射票）`
  - 真实购票二维码：`https://starlight-expo.example/2026/tickets`
  - 落款：`主办：星穹文化企划委员会 · 协办：上海二次元创意联盟`
- **统一提供的 6 项设计素材**：主视觉星夜偶像立绘（RGBA 抠图）、Q 版应援棒立绘（RGBA）、Q 版抱同人志立绘（RGBA）、星辉魔杖道具（RGBA）、猫耳全息耳机道具（RGBA）、星夜漫展主舞台实景摄影底图（JPG）

</details>

### 3 次复测均值对比（共 9 次独立运行）

| 评测维度（3 次复测均值） | `/artboard`（A1–A3 均值） | `/artboard-ot`（B1–B3 均值） | 无 `artboard`（C1–C3 物理隔离均值） |
|---|---:|---:|---:|
| **平均端到端耗时** | `15m 46s`（最快 `12m 50s`） | `16m 24s`（最快 `12m 55s`） | `15m 11s`（最快 `12m 54s`） |
| **用户提示轮次** | 1 轮直出（3/3） | 1 轮直出（3/3） | 1 轮直出（3/3） |
| **平均内部推理步 / 工具调用** | **39.0 步** / 55.0 次 | 45.3 步 / 62.3 次 | 47.7 步 / 55.0 次 |
| **平均未缓存输入 / 输出 Token** | `290.5K` / `80.1K` | `408.4K` / `80.5K` | `193.7K` / `68.5K` |
| **平均总吞吐 Token（含缓存读）** | **`6.42M`**（最低，较裸模型 `-10.1%`） | `7.59M` | `7.14M` |
| **技能文件引用 / 二维码真码** | 按需调用 · 3/3 真码通过 | 仅脚本调用 · 3/3 真码通过 | **0 次泄漏** · 3/3 真码通过 |
| **3 次稳定性与视觉简评** | **3/3 商业级一致高水准**：全部呈现高通透流光/宝石主标 + 立体星门破框 + 暖白切角编排信息甲板 + 黑金 VIP 票根，标题字形、配色与远观辨识度全面领跑 | **3/3 工具稳健交付**：可调用 47 款字体库与机检脚本，但因零方法论指引，3 次风格在亮底/暗底间波动较大 | **受限系统字体与暗底对比波动**：仅能调用 Windows 系统宋体/黑体，C1 表现尚可但耗尽 9.53M Token，C2/C3 退化为暗底压暗卡片、主标质感明显偏平 |

<details>
<summary><b>展开查看全部 9 次独立运行完整明细表（A1–A3 / B1–B3 / C1–C3）</b></summary>

| 组别 | 模式 | 耗时 | 内部步数 | 工具调用 | 未缓存输入 | 输出 Token | 缓存读取 | 总吞吐 Token | 技能路径引用 | 二维码真码 |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|:---:|
| **A1** | `/artboard` | `17m 33s` | 53 | 73 | `545.3K` | `75.0K` | `8.24M` | `8.86M` | 40 | 通过 |
| **A2** | `/artboard` | `16m 56s` | 40 | 56 | `140.1K` | `98.0K` | `6.68M` | `6.92M` | 24 | 通过 |
| **A3** | `/artboard` | `12m 50s` | 24 | 36 | `186.0K` | `67.3K` | `3.23M` | `3.48M` | 15 | 通过 |
| **B1** | `/artboard-ot` | `12m 55s` | 33 | 45 | `201.5K` | `68.1K` | `4.92M` | `5.19M` | 15 | 通过 |
| **B2** | `/artboard-ot` | `16m 02s` | 51 | 64 | `419.2K` | `73.8K` | `7.91M` | `8.40M` | 28 | 通过 |
| **B3** | `/artboard-ot` | `20m 15s` | 52 | 78 | `604.5K` | `99.5K` | `8.49M` | `9.19M` | 23 | 通过 |
| **C1** | 无 `artboard` | `18m 28s` | 63 | 67 | `404.7K` | `79.2K` | `9.04M` | `9.53M` | 0 | 通过 |
| **C2** | 无 `artboard` | `14m 12s` | 39 | 50 | `94.1K` | `67.2K` | `5.80M` | `5.97M` | 0 | 通过 |
| **C3** | 无 `artboard` | `12m 54s` | 41 | 48 | `82.3K` | `59.1K` | `5.78M` | `5.92M` | 0 | 通过 |

</details>

### 9 幅成品实拍全量展示（每组 3 次复测全部保留）

<table>
  <tr>
    <td width="33.3%" align="center"><img src="assets/readme/benchmark/a1.jpg" alt="A1 /artboard 第1次实测" width="100%"></td>
    <td width="33.3%" align="center"><img src="assets/readme/benchmark/a2.jpg" alt="A2 /artboard 第2次实测" width="100%"></td>
    <td width="33.3%" align="center"><img src="assets/readme/benchmark/a3.jpg" alt="A3 /artboard 第3次实测" width="100%"></td>
  </tr>
  <tr>
    <td align="center"><sub><b>A1 · `/artboard`</b>（17m 33s · 8.86M Token）<br><i>AI + artboard 一轮提示词直出</i></sub></td>
    <td align="center"><sub><b>A2 · `/artboard`</b>（16m 56s · 6.92M Token）<br><i>AI + artboard 一轮提示词直出</i></sub></td>
    <td align="center"><sub><b>A3 · `/artboard`</b>（12m 50s · 3.48M Token）<br><i>AI + artboard 一轮提示词直出</i></sub></td>
  </tr>
  <tr>
    <td width="33.3%" align="center"><img src="assets/readme/benchmark/b1.jpg" alt="B1 /artboard-ot 第1次实测" width="100%"></td>
    <td width="33.3%" align="center"><img src="assets/readme/benchmark/b2.jpg" alt="B2 /artboard-ot 第2次实测" width="100%"></td>
    <td width="33.3%" align="center"><img src="assets/readme/benchmark/b3.jpg" alt="B3 /artboard-ot 第3次实测" width="100%"></td>
  </tr>
  <tr>
    <td align="center"><sub><b>B1 · `/artboard-ot`</b>（12m 55s · 5.19M Token）<br><i>AI + artboard-ot 一轮提示词直出</i></sub></td>
    <td align="center"><sub><b>B2 · `/artboard-ot`</b>（16m 02s · 8.40M Token）<br><i>AI + artboard-ot 一轮提示词直出</i></sub></td>
    <td align="center"><sub><b>B3 · `/artboard-ot`</b>（20m 15s · 9.19M Token）<br><i>AI + artboard-ot 一轮提示词直出</i></sub></td>
  </tr>
  <tr>
    <td width="33.3%" align="center"><img src="assets/readme/benchmark/c1.jpg" alt="C1 无artboard 第1次实测" width="100%"></td>
    <td width="33.3%" align="center"><img src="assets/readme/benchmark/c2.jpg" alt="C2 无artboard 第2次实测" width="100%"></td>
    <td width="33.3%" align="center"><img src="assets/readme/benchmark/c3.jpg" alt="C3 无artboard 第3次实测" width="100%"></td>
  </tr>
  <tr>
    <td align="center"><sub><b>C1 · 无 `artboard`</b>（18m 28s · 9.53M Token）<br><i>裸模型物理隔离一轮提示词直出</i></sub></td>
    <td align="center"><sub><b>C2 · 无 `artboard`</b>（14m 12s · 5.97M Token）<br><i>裸模型物理隔离一轮提示词直出</i></sub></td>
    <td align="center"><sub><b>C3 · 无 `artboard`</b>（12m 54s · 5.92M Token）<br><i>裸模型物理隔离一轮提示词直出</i></sub></td>
  </tr>
</table>

<p align="center"><sub>注：以上 9 次控制变量复测统一使用 <b>DeepSeek V4.1 Flash 1214</b>（相同普通用户提示词、相同 6 项素材、单轮用户输入自动完成，无人工中途干预；C1–C3 运行前已物理移除全部本地 artboard 技能目录）。</sub></p>

---

## 快速开始与首次完整安装

### 方式一：交给 AI Agent 一键完整安装（推荐）

如果希望由你的 AI Agent 帮你一次性配齐 **全部 Python 运行库 + Kiln v0.17.0 渲染引擎 + 全部 47 款开源字体 + 桌面 Artboard Studio 快捷方式**，把仓库放到技能目录后，直接发送下面这段提示词即可：

> 请帮我完整安装并初始化 `artboard` 技能（目录：`<你的 artboard 路径>`）：
> 1. 执行 `python -m pip install -r requirements.txt` 安装完整 Python 运行库；
> 2. 执行 `python scripts/setup_kiln.py` 下载并校验 Kiln v0.17.0 渲染引擎；
> 3. 执行 `python scripts/fetch_font.py --all` 下载全部 47 款开源中英文字体；
> 4. 执行 `python scripts/configure.py detect` 自动写入本机工具路径；
> 5. 执行 `python scripts/preflight.py` 完成环境预检，并确认桌面已自动创建 **Artboard Studio** 快捷方式（如缺少 `ffmpeg` 或浏览器请提示补装）。

### 方式二：手动命令行完整安装

```bash
python -m pip install -r requirements.txt
python scripts/setup_kiln.py              # 自动从 GreenChennai/Kiln 发行页部署 Kiln v0.17.0
python scripts/fetch_font.py --all        # 一键下齐全部 47 款开源中英文字体族
python scripts/configure.py detect        # 探测工作目录、Kiln、浏览器与 FFmpeg
python scripts/preflight.py               # 环境预检 + 自动在桌面放置「Artboard Studio」快捷方式
```

快速验证单图导出：

```bash
python scripts/export.py --source docs/samples/slop-good/clean-poster.html --output out.jpg --width 1080 --height 1440 --scale 1
```

安装完成后，在对话中直接输入自然语言需求即可（如「做一张二次元角色纪念镭射票」或「做一张 A4 双面音乐会海报，另出可编辑 AI 文件」）；桌面上的 **Artboard Studio** 快捷方式可随时双击拉起可视化画廊、轻编辑台、3D 材质台与「设置 / 字体管理」面板。更多配置细节见 [安装与配置指南](docs/setup.md)。

---

## 架构与目录结构

<p align="center">
  <img src="assets/readme/architecture-overview.png" alt="artboard v2.3.2 架构与目录全景" width="100%">
</p>

```text
artboard/
├── SKILL.md                     # /artboard 完整设计技能入口：路由表、创意框架与物理底线
├── skills/artboard-ot/SKILL.md  # /artboard-ot 纯净工具入口（零设计方法论，纯 CLI 契约）
├── config.example.json          # 本地工具路径 / API Key / 代理配置模板
├── requirements.txt             # 核心 Python 依赖（Playwright / Pillow / NumPy / OpenCV / fontTools 等）
├── references/                  # 按需加载的设计知识分册（风格 / 规格 / 排版 / 特效 / 矢量 / 动效 / 地图）
│   ├── design-core.md           #   统一审美内核与全仓口径裁决表
│   ├── modern-css-craft.md      #   浏览器道 + Kiln 双车道现代 CSS 能力矩阵
│   ├── depth-3d.md              #   真 3D（Three.js）/ 伪 3D / 透视与导出安全矩阵
│   ├── vector-export.md         #   SVG / PDF / EPS / AI（dom-v2）/ PPTX 交付规范与五条禁令
│   ├── video-motion.md          #   确定性代码成片、程序化拟音与响度母带
│   ├── map-studio.md            #   城市地图、路网、区位图与 2.5D/3D 地图动画
│   ├── wechat-article.md        #   公众号零缝隙双封面、正文排版与 320px 窄屏机检
│   └── styles/ · formats/       #   9 套主力风格（含二次元二创/谷子）、52 风格方向速查与 40+ 规格
├── scripts/                     # 139 个确定性 Python 脚本（全量索引见 docs/scripts.md）
│   ├── configure.py · preflight.py · setup_kiln.py · fetch_font.py
│   ├── context_engine.py · scaffold.py · compose.py · quick_render.py · export.py · ai_export.py
│   ├── acg_color.py · gradient_engine.py · title_forge.py · character_stage.py · poster_craft.py
│   ├── acg_craft.py · procedural_fx.py · glyph_art.py · material_assets.py · three_studio.py
│   ├── check_slop.py · check_overflow.py · check_design.py · check_gamut.py · check_motion.py
│   └── gzh_cover.py · gzh_article.py · svg_painter.py · map_tiles.py · sfx_synth.py
├── fonts/                       # 47 款开源/免费商用中英文字体族清单与一键下载
├── assets/                      # 离线本地资产（vendor / icons / illustrations / cases / map / readme）
├── vendor/                      # 离线运行时（Three.js 0.187.0 + WebGPU 11 款着色器，MIT）
├── tools/                       # studio（统一工作台与托盘）· review-station · material-viewer · asset-bridge
├── mcp/artboard-mcp/            # 可选本地工作区 MCP Server（支持 full / compact 4 工具模式）
└── docs/                        # 精简整理后的用户与参考文档（入口见 docs/README.md）
```

---

## 能力一览

| 方向 | 覆盖范围 |
|---|---|
| 风格与设计体系 | 9 套主力风格分册（含二次元二创/谷子）+ 52 风格方向速查（[styles-catalog.md](references/styles-catalog.md)）、52 风格 × 12 氛围动态路由、DESIGN.md 规范与图片反推 |
| 光学着色与艺术字 | OKLCH 12 槽色相深墨推导、6 款切割水晶/液态宝石着色器、8 色彩空间感知渐变、10 类小海报级花体/宝石标题原型 |
| 视觉特效与工艺 | 视觉特效 43 式（[effects.md](references/effects.md)）、现代 CSS 双车道工艺（[modern-css-craft.md](references/modern-css-craft.md)）、WebGPU 11 款着色器、6 大程序化物理材质、离线 Three.js 3D 工作室（支持 HDR 天空盒导入与 GIF/MP4 录制）与 Arachne 3D CLI 兜底桥接 |
| Artboard Studio v2.3.2 | 单卡片原生桌面托盘 + 网页一体化工作台：多工作区画廊、项目/单图二次确认删除、视觉批注回传 AI、多工程文件与多画板轻编辑、公众号长图分段拼接导出与缩放预览、Kiln / FFmpeg / Arachne 一键安装 |
| 物料与规格 | 40+ 规格：社媒图文、商业海报、二次元周边/谷子、电商、A4/三折页/易拉宝印刷、PPT 与 H5（[material-catalog.md](references/material-catalog.md)） |
| 字体库 | 47 款开源中英文字体族（[fonts/README.md](fonts/README.md)），支持 `fetch_font.py --all` 一键下齐与真字重防伪粗体 |
| 动效与审片 | 纯代码逐帧确定性成片、程序化拟音与响度母带、`Artboard Studio` 与 `tools/review-station` 逐帧审片台 |
| 矢量工程 | SVG / PDF / EPS / AI（默认 `dom-v2` 保留 CID 中文真文本）/ PPTX，支持逆向导入 HTML 与纯 SVG 笔触绘图 |
| 公众号与地图 | 公众号 1600×478 零缝隙双封面/正文排版、长图断点拼接预览与 320px 机检；城市地图、路网、区位图与 3D 地图动画 |

---

## 字体

<p align="center">
  <img src="assets/readme/fonts-v21-specimen.png" alt="免费商用字体样本" width="100%"><br>
  <sub><b>开源免费商用中英文字体样本节选</b> · <i>AI + artboard 字体样本自动生成</i></sub>
</p>

字体库共收录 **47 款**中英文字体族（含淘宝买菜体、阿里妈妈系列 5 款、钉钉进步体、抖音美好体、思源黑/宋、得意黑、霞鹜文楷、站酷快乐/庆科黄油、Great Vibes / EB Garamond / Roboto Flex / Cherry Bomb One / Bungee / Press Start 2P / Fusion Pixel 12px 等），运行 `python scripts/fetch_font.py --all` 即可一键全部补齐；完整授权与真字重表见 [fonts/README.md](fonts/README.md)（注：阿里妈妈灵动体仅含拉丁字母与数字）。私有或已购商业字体可在 **Artboard Studio →「设置」→「字体管理」** 拖拽导入（存放在 `.gitignore` 排除的 `fonts/user-custom/` 目录，默认不外传）。

---

## 代码动效与纯代码 MV（`world.execute(me);`）

<p align="center">
  <img src="assets/readme/motion-demo.gif" alt="world.execute(me); 纯代码 4K 60fps MV 高光片段" width="76%"><br>
  <sub><b>《world.execute(me);》高光动效片段</b> · <i>AI + artboard 纯代码时间轴确定性渲染</i></sub>
</p>

<p align="center">
  <img src="assets/readme/motion-contact-sheet.png" alt="world.execute(me); 纯代码 MV 六幕关键分镜展示卡" width="100%"><br>
  <sub><b>六幕关键分镜展示卡</b> · <i>AI + artboard 纯代码 4K 60fps MV 实拍工程抽取</i></sub>
</p>

以上动态片段与 6 幕分镜均取自实拍工程 **《world.execute(me);》**（4K `3840×2160` @ 60fps，全片 3 分 32 秒 / 12,715 帧纯代码驱动渲染）—— **[▶ 在 Bilibili 观看完整 4K 60fps 成片（BV1bMHk6WEgR）](https://www.bilibili.com/video/BV1bMHk6WEgR)**。动效通过确定性时钟从 `t=0` 逐帧求值（支持 `__ab.seek`、`render(t)` 及 CSS/WAAPI），配合 Kiln 镜头缓存与 `draft/final` 档位大幅缩短渲染耗时；交付后可启动 `tools/review-station/review_station.py` 逐帧拾取元素并将审片意见落盘为 JSON 回传 Agent 定点修改。

```bash
python scripts/check_motion.py docs/samples/v22/scene/src/index.html
python scripts/contact_sheet.py docs/samples/v22/scene/src/index.html --out sheet.png
python scripts/export.py --source docs/samples/v22/scene/src/index.html --output film.mp4 --duration 6 --fps 25 --sampling hold
```

---

## 质量控制与矢量交付

| 机检脚本 | 核验内容 |
|---|---|
| `quick_render.py` | 2× 高清渲染同步检查 DOM 溢出、断图、字体加载、伪粗体（Faux Bold）、孤字与物理穿帮 |
| `check_slop.py` | 反 AI 味、中文行高、伪粗体、`keep-all` 滥用与渐变灰区（纯静态） |
| `check_overflow.py` | 文字越框、安全区越界与元素重叠 |
| `check_design.py` | 焦点、缩略图、留白、对齐、字号阶、压图对比、色彩与重心 8 项量化指标 |
| `check_gamut.py` | LittleCMS 真实 ICC Profile 解析、CMYK 软打样与色域外热力图遮罩 |
| `check_motion.py` | 动效确定性驱动与时长契约 |

```bash
python scripts/ai_export.py docs/samples/slop-good/clean-poster.html --outdir export             # SVG + PDF（默认 dom-v2）
python scripts/ai_export.py docs/samples/slop-good/clean-poster.html --outdir export --ai --pptx # 可编辑 AI / PPTX
```

原生 SVG / EPS 矢量直出前请查阅[矢量交付的五条禁令](references/vector-export.md)（PDF / AI 默认 `dom-v2` 路线已原生支持或按需透明栅格化）；配置键与文档导航见 [docs/README.md](docs/README.md) 与 [docs/setup.md](docs/setup.md)，全量 139 个脚本索引见 [docs/scripts.md](docs/scripts.md)。

---

## 素材与版权

- Pexels / Pixabay API 素材可免费商用；爬虫来源自动附加 `版权风险-` 前缀，任何环节不得移除，交付时提醒替换。
- 产品实拍图须由用户提供；AI 生图授权遵循所调用服务的协议条款。

---

## 致谢

### 渲染与编辑生态
- [GreenChennai/Kiln](https://github.com/GreenChennai/Kiln) · [GreenChennai/VellumBench](https://github.com/GreenChennai/VellumBench)

### GitHub 开源项目与代码参考
- 方法论、反 AI 味与工作流：[JimLiu/baoyu-skills](https://github.com/JimLiu/baoyu-skills) · [cathrynlavery/diagram-design](https://github.com/cathrynlavery/diagram-design) · [AnxForever/stylekit](https://github.com/AnxForever/stylekit) · [nexu-io/html-anything](https://github.com/nexu-io/html-anything) · [esthersjw/esther-design-system](https://github.com/esthersjw/esther-design-system) · [ReScienceLab/super-prototyping](https://github.com/ReScienceLab/super-prototyping) · [danielgatis/rembg](https://github.com/danielgatis/rembg) · [open-design](https://github.com/open-design) · Hyperframes · [LunarXuan/image-prompt-reverse](https://github.com/LunarXuan/image-prompt-reverse) · [nutlope/hallmark](https://github.com/nutlope/hallmark) · [lemomo-ai/lemo-opuscar](https://github.com/lemomo-ai/lemo-opuscar) · [VoltAgent/awesome-design-md](https://github.com/VoltAgent/awesome-design-md) · [alchaincyf/huashu-design](https://github.com/alchaincyf/huashu-design)
- 组件与视觉规范参考：[you-want/han-design](https://github.com/you-want/han-design) · [shuimo-design/shuimo-ui](https://github.com/shuimo-design/shuimo-ui) · [sebyx07/cybercore-css](https://github.com/sebyx07/cybercore-css) · [xvhuan/frostglass](https://github.com/xvhuan/frostglass) · [lumpenspace/puxel](https://github.com/lumpenspace/puxel) · [nolly-studio/cult-ui](https://github.com/nolly-studio/cult-ui) · [zhui-team/zhui](https://github.com/zhui-team/zhui) · [keinan21/gameboy-css-framework](https://github.com/keinan21/gameboy-css-framework) · [joangeldelarosa/pxlkit](https://github.com/joangeldelarosa/pxlkit) · [cjlaserna/y2k-ui-lib](https://github.com/cjlaserna/y2k-ui-lib) · [facebook/astryx](https://github.com/facebook/astryx) · [knadh/oat](https://github.com/knadh/oat) · [JassinAlSafe/NothingCN](https://github.com/JassinAlSafe/NothingCN) · [nregret/Neumorphism-UI](https://github.com/nregret/Neumorphism-UI) · [mrturck/neumorphic-react](https://github.com/mrturck/neumorphic-react) · [mianbeishiwole/Liquid-Glass-Vue](https://github.com/mianbeishiwole/Liquid-Glass-Vue) · [magicuidesign/magicui](https://github.com/magicuidesign/magicui) · [uiverse-io/galaxy](https://github.com/uiverse-io/galaxy)

### 直接集成运行时与开源资产
- [shader-effects-inc/shaders](https://github.com/shader-effects-inc/shaders)（MIT，直接打包于 `vendor/shaders/`）· [Three.js](https://threejs.org/)（MIT，0.187.0 离线打包于 `vendor/three/`）· [Apache ECharts](https://github.com/apache/echarts) · [GSAP](https://github.com/greensock/GSAP) · [MapLibre GL JS](https://github.com/maplibre/maplibre-gl-js) · [Tabler Icons](https://github.com/tabler/tabler-icons)（MIT）· [Open Doodles](https://www.opendoodles.com/)（CC0）· [Pexels](https://www.pexels.com/) · [Pixabay](https://pixabay.com/) · [OpenStreetMap](https://www.openstreetmap.org/)（ODbL）
- 算法参考与灵感：[rough.js](https://github.com/rough-stuff/rough)、[perfect-freehand](https://github.com/steveruizok/perfect-freehand)、[p5.riso](https://github.com/antiboredom/p5.riso)（相关算法已重新实现于 `procedural_fx.py` / `glyph_art.py` / `roi_shader.py` / `popout_compose.py`）

### 开源与免费商用字体（47 款）
- **中文（29 款）**：站酷庆科黄油体 · 马善政毛笔楷书 · 缝合像素 12px（Fusion Pixel）· 思源黑体 / 思源宋体（Noto CJK）· 得意黑（Smiley Sans）· 霞鹜文楷（LXGW WenKai）· 站酷快乐体（ZCOOL KuaiLe）· MiSans · 阿里巴巴普惠体 3.0 · HarmonyOS Sans SC · 芝士奶盖乌龙宋 · 寒蝉拙楷 · 耀圆体 · 纳挼崩音黑 · 繁梅黑体 / 繁梅明体 · 嗷呜等高体 · 不寐仿宋 · YShi新黑 · 黑糖话梅 · 漓雨手书 · 淘宝买菜体 · 阿里妈妈数黑体 · 阿里妈妈方圆体 · 阿里妈妈东方大楷 · 阿里妈妈灵动体 · 阿里妈妈刀隶体 · 钉钉进步体 · 抖音美好体
- **英文（18 款）**：Great Vibes · Cherry Bomb One · Bungee · Press Start 2P · Pacifico · Lobster · Baloo 2 · Luckiest Guy · Roboto Flex · Shantell Sans · EB Garamond · Rozha One · Sigmar · Chewy · Ranchers · Frijole · Trochut · Miss Fajardose

---

## 更新记录与许可

完整更新记录见 [CHANGELOG.md](CHANGELOG.md)。

软件本体采用 **ACL-1.0（Artboard 社区开源协议）**，以 [LICENSE](LICENSE) 原文为准：
- 可免费使用、学习、修改、分发；衍生项目（含打包与在线服务）须整体按 ACL-1.0 开源；禁止转售软件本体。
- **使用 artboard 创作的产出物（海报、周边、PDF、视频等）归使用者所有，可自由商用，无开源义务。**
- 捆绑或引用的字体、图标与第三方库各随其原始许可。
