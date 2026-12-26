# artboard 3D 与伪 3D 分册(双轨:真 3D 渲染管线 · 统一光源 · 六类伪 3D · 剪切蒙版 · 景深)

> **本册与既有资源的关系(防多真相源)**:
> - 本册只讲「纵深 / 厚度 / 前后关系」这一维度的**跨元素系统规则**,按交付方式分**双轨**:
>   - **Track A · 真 3D 渲染管线**:`scripts/three_studio.py` + 离线 `vendor/three/`(Three.js 0.187.0 / r187,MIT),把真实 3D 场景渲染为透明 PNG,或 `embed` 成带确定性 `window.__seek(t)` 的离线 HTML 模块;
>   - **Track B · 轻量 CSS 伪 3D 与 Z 轴破框遮罩**:不引引擎,用纯 CSS/SVG 造出的厚度、透视与遮挡空间感(统一光源、六类手法、标题配方、剪切蒙版、景深、Kiln 支持边界与体积预算)。
> - 单个可抄特效配方(长投影 `fx-longshadow`、浮雕 `fx-emboss`、贴纸 `fx-sticker`、错版 `fx-misprint` 等 43 式)→ `effects.md`,本册不重复,只在组合时引用;
> - 标题描边 / `paint-order` / 透明填充字硬条 → `title-fx.md`,本册只引用不重写;
> - 矢量交付五条禁令 → `vector-export.md §4`;特效计数与层级铁律 → `guardrails.md` 铁律 3;
> - 景深位图虚化工序 → `imageops.py blur-bg`(用法见 `imaging.md`),本册只定"哪层虚多少"。

---

## 0. 先选轨道:真 3D 还是轻量 CSS 伪 3D?

| 需求 / 约束 | 选轨道 | 入口 | 交付物 |
|---|---|---|---|
| 真实玻璃折射、铬/金属环境反射、3D 挤出字、外部 `.glb/.gltf` 模型、自定义 Three.js 场景（**真 3D 默认首选**） | **Track A · 真 3D（Three.js）** | `scripts/three_studio.py render` | 透明底 / 指定底色 **RGBA PNG**,作为位图层叠进海报或 `<img>` |
| 3D 场景要跟版式同轨逐帧确定性导出视频 | **Track A · 真 3D（Three.js）** | `scripts/three_studio.py embed` + `scripts/render_video_seek.py` | 项目内离线 HTML(`src/vendor/three/` + `artboard-clock.js`)→ MP4/WebM/GIF/序列帧 |
| Three.js 无法满足的高阶需求：路径追踪写实渲染 + OIDN 降噪、原生网格建模/UV 展开、多材质槽/UDIM 分层 PBR 涂装、`.arcd` 人机协同工程、STEP/IGES 导出 | **Track A+ · 高阶 3D（Arachne CLI）** | `scripts/arachne_bridge.py`（见 `references/3d-arachne-bridge.md`） | 路径追踪 PNG/EXR + 可编辑 `.arcd` 工程（未安装可一键部署或降级 Track A） |
| 只要标题厚度/投影/分层、透视卡片、前后遮挡,且要 HTML/CSS 可编辑、零依赖、矢量降级友好 | **Track B · CSS 伪 3D** | `text-shadow` / 伪元素分层 / `perspective+transform` / `clip-path` | 纯 CSS/SVG,位图双道导出 |
| 轻量等距块/立方/图标立体 | **Track B · CSS/SVG 伪 3D** | 手法 4 / 内联 SVG | 纯 CSS 或内联 SVG,≈0 依赖 |

**选择纪律**:

1. **能 CSS 表达的轻量纵深优先 Track B**:可编辑、零引擎依赖、导出兼容双道、体积几乎为零;
2. **真正需要材质/模型/复杂 3D 场景才用 Track A**:渲染件是位图或嵌入 HTML,**原生矢量(SVG/EPS/旧 `dom`)不承载真 3D**;矢量交付时必须回到 Track B 或把 Track A 透明 PNG 栅格置入;
3. **一图一处纵深焦点**:Track A 的 3D 主视觉与 Track B 的伪 3D 标题不要同图并存抢焦点;真 3D 场景里若含 3D 字,画面文字层就保持平贴(`guardrails.md` 铁律 3)。

---

# Track A · 真 3D 渲染管线(Three.js `scripts/three_studio.py`)

## A1. 离线资产、引擎与硬契约

| 项 | 值 |
|---|---|
| 引擎 | Three.js **0.187.0(r187)**,MIT,许可原文 `vendor/three/LICENSES/three-LICENSE` |
| 入口 | `scripts/three_studio.py`,三个子命令:`list` / `render` / `embed`(权威参数 = 脚本自身 `--help`) |
| 离线资产 | `vendor/three/` 实测 **1.62 MiB(1,698,584 bytes)**:`three.min.js` 793 KB(全局 `THREE`:core + RoomEnvironment / RoundedBoxGeometry / GLTFLoader / BufferGeometryUtils)、`runtime.js` 65 KB(预设 / 灯光 / 材质 / 挂载宿主)、`three.module.min.js` 731 KB 与工具模块/许可 ≈69 KB |
| 网络 | **零 CDN、零裸模块名、零 `http(s)://` 外链**;渲染只经本地 `127.0.0.1` 临时静态服务读取技能根目录;`embed` 复制 `vendor/three/` 到项目后可从 `file://` 直接打开 |
| 浏览器 | headless Chromium:`VB_BROWSER_PATH` > 系统 Chrome/Edge > Playwright 自带 Chromium;固定软件 WebGL 参数 `--enable-unsafe-swiftshader --use-angle=swiftshader --ignore-gpu-blocklist`,无 GPU 也能出图 |
| 渲染内核 | `WebGLRenderer(alpha:true)` + ACESFilmic 色调映射 + PCFSoft 阴影 + RoomEnvironment PMREM 环境光;场景自带按要求添加的软影地面 |
| 输出契约 | stdout **仅单行 UTF-8 JSON**;失败为 `{"ok":false,"error":"...","message":"..."}` 且退出码 **1**(fail-closed,如 `UNKNOWN_PRESET` / `UNKNOWN_LIGHTING` / `BAD_ARGS` / `MODEL_NOT_FOUND`) |
| 防外联 | `render` 注入 `page.route("**/*", ...)`:只放行 `http://127.0.0.1:`、`data:`、`blob:`,其余外部请求一律 `abort()`(防外部 SSRF / 外链依赖) |

```bash
python scripts/three_studio.py list
python scripts/three_studio.py render --preset glass-ring --lighting cyber-neon \
  --transparent --width 800 --height 800 --out glass_ring.png
python scripts/three_studio.py render --preset text-3d --text "声波" --material gold \
  --lighting dark-rim --transparent --width 960 --height 480 --out text3d.png
```

- `--width` / `--height` 是 **CSS 画布尺寸**(64..4096,默认 1080);`--scale` 是像素倍率(0.25..4,默认 2 = Retina),成图像素 = 尺寸 × scale;
- `--out` 必填且必须是 `.png`;`--transparent` 未传且未传 `--bg` 时**默认就是透明底**(RGBA);传 `--bg <hex>` 输出不透明棚拍渐变底,显式 `--transparent` 可覆盖 `--bg`;
- `--time` 是确定性时间戳(秒,默认 0),同输入同 `--time` 逐像素一致;`--colors` 逗号分隔最多 8 个 `#RGB/#RRGGBB`,覆盖场景色板(`#primary,#accent,#rim` 顺序)。

## A2. 8 个内置预设(`--preset`)

| 预设 | 画面 | 默认灯光 | 默认材质 | 关键参数 / 说明 |
|---|---|---|---|---|
| `text-3d` | **3D 挤出字**(中英皆可):fontTools 提取字形轮廓 → `ExtrudeGeometry` + 倒角 + PBR 材质 | `studio-soft` | `gold` | `--text`(默认 `声波`)、`--font`、`--weight`(1..1000,默认 800)、`--bevel`(em,0..0.3,默认 0.022)、`--depth`(em,0.01..2.5,默认 0.24) |
| `glass-ring` | 虹彩磨砂/折射玻璃圆环 + 金属扭结丝带 + 悬浮玻璃水珠与发光内核 | `cyber-neon` | `glass` | 无额外参数;透明底叠海报首选主视觉之一 |
| `chrome-blob` | 液态铬雕塑:水银/拉丝金属有机扭结 + 铬球水滴,棚拍反射清晰锐利 | `studio-soft` | `chrome` | 金属反射题材;底必须深或重色 |
| `clay-shapes` | 粉彩黏土几何:哑光软萌黏土胶囊/球/星/拱门/圆角块簇,柔和落影 | `clay-pastel` | `clay` | 品牌波普 / 母婴 / 轻松活动 |
| `wireframe-vortex` | 线框涡旋隧道:高精度透视 3D 线框隧道/涡旋网格 | `cyber-neon` | — | 瑞士先锋 / 科技海报;线框不参与光照 |
| `podium-stage` | 建筑展台:三阶圆角展台 + 拱门背景 + 金属嵌带 + 轨道光珠与地面接影,预留产品抠图位 | `studio-soft` | — | 叠产品透明抠图做主 KV;可配 `--camera` 调展示角度 |
| `crystal-prism` | 棱镜水晶簇:切面折射水晶/八面体晶簇 + 色散虹彩 + 彩色轮廓光与环绕金属环 | `dark-rim` | `glass` | 奢品 / 美妆 / 发布会;暗底更出彩 |
| `piano-stage` | 钢琴舞台:透视压缩的真 3D 钢琴琴键 + 霓虹轮廓灯带与按键律动,暗场音乐视觉 | `cyber-neon` | — | 音乐 / 演出 / 节拍主题;含时间驱动动画,配 `--time` 固定帧 |

- **text-3d 字体**：`--font` 可给 `fonts/` 目录名、文件名或本地字体路径；不传时按文本自动挑字体（中文走 `CJK_HINTS`：`alimama-shuheiti` / `douyin-sans` / `source-han-sans` / `smiley-sans` / `misans` / `zcool-kuaile` / `lxgw-wenkai`；英文走 `LATIN_HINTS`）；缺 fontTools 报 `NO_FONTTOOLS`，字形为空报 `TEXT_NO_OUTLINES`；
- `--text` / `--font` **只用于 `text-3d`**；其他预设、`--model`、`--script` 传了会报 `TEXT_REQUIRES_TEXT3D` / `FONT_REQUIRES_TEXT3D`；
- `--material` 可覆盖任意预设的默认材质；`--colors` 覆盖色板；`--camera` 覆盖默认机位。`list` 输出每个预设的 `defaultLighting/defaultMaterial/defaultColors/params` 供程序化选择。

## A3. 6 套棚拍灯光 × 8 种 PBR 材质 × 5 组机位

### 6 套灯光预设(`--lighting`)

| id | 名称 | 光质 |
|---|---|---|
| `studio-soft` | 柔光棚拍 | 中性影棚柔光主光 + 冷调轮廓光 + 环境补光(默认) |
| `cyber-neon` | 赛博霓虹 | 暗底双侧青/品红霓虹点光 + 冷白主光 |
| `warm-sunset` | 暖阳落日 | 低角度金橙主光 + 玫红轮廓逆光 |
| `dark-rim` | 暗黑轮廓光 | 弱正面补光 + 强双侧轮廓逆光(暗底高级感) |
| `clay-pastel` | 粉彩黏土 | 高环境柔光 + 低反差暖调,适合黏土/波普 |
| `volumetric-stage` | 舞台聚光 | 顶部聚光束 + 彩色侧逆光,暗场舞台感 |

> 灯光 rig 名字同时决定环境强度与曝光(每个 rig 自带 `envIntensity` / `exposure`);未知灯光报 `UNKNOWN_LIGHTING` 并列出全部可用值。

### 8 种 PBR 材质预设(`--material`)

| id | 名称 | 质感 |
|---|---|---|
| `chrome` | 镜面铬 | 金属度 1 / 粗糙度 0.07 / 清漆反射 |
| `gold` | 金属金 | 暖金金属 + 清漆高光,适合标题 3D 字 |
| `glass` | 透明玻璃 | transmission 0.96 + 虹彩 iridescence + 色散 |
| `frosted-glass` | 磨砂玻璃 | 高粗糙透射 + 柔和虹彩 |
| `clay` | 哑光黏土 | 高粗糙 + sheen 绒感,粉彩软萌 |
| `neon` | 发光霓虹 | 自发光 + 金属清漆,暗底荧光 |
| `wireframe` | 线框 | MeshBasicMaterial 线框(不参与光照) |
| `matte` | 哑光纯色 | 高粗糙标准材质,无金属 |

未知材质报 `UNKNOWN_MATERIAL` 并列出全部可用值。

### 5 组相机预设(`--camera`)

| 名称 | azim | elev | dist | 适用 |
|---|---|---|---|---|
| `hero` | 24° | 14° | 7.2 | 通用主视角(默认类) |
| `front` | 0° | 8° | 7.4 | 正面展台 / 对称构图 |
| `iso` | 42° | 30° | 7.8 | 等轴测感几何 / 建筑展台 |
| `low-angle` | 22° | 2° | 6.2 | 英雄仰视 / 力量感 |
| `top-down` | 0° | 76° | 8.2 | 俯视陈列 / 平铺 |

- 也支持自定义 `--camera azim,elev,dist`(有限数值且 `dist > 0`);非法值报 `BAD_CAMERA`;
- 预设内部会按主体包围盒自动给默认机位;显式 `--camera` 优先覆盖。

## A4. 外部模型 `--model` 与自定义场景脚本 `--script`

`--preset` / `--model` / `--script` **三选一**(全不传给默认 `--preset glass-ring`;给多个报 `CONFLICTING_SOURCE`)。

### `--model <file.glb|file.gltf>`

- 自动居中到包围盒中心、按包围球 + 1.12 安全边距自动取景、网格开 `castShadow/receiveShadow`、`envMapIntensity ≥ 0.95`、自动铺软影地面,并加缓慢转台动画(`y` 轴随 t 转动);
- 默认灯光 `studio-soft`;`--material` 会把模型全部网格换成指定 PBR 材质;`--camera` 覆盖自动取景;`--lighting` 选灯光;
- `render` 支持 `.gltf` 外部相对资源(`.bin`/贴图):通过本地服务挂载模型所在目录(`/__three_ext/<hash>/`)读取;
- **`embed --model` 仅支持自包含 `.glb`**:模型 bytes 以 base64 写入 `<stem>.model.js`,页面离线自包含;`.gltf` 会报 `MODEL_EMBED_NEEDS_GLB`(请先转 `.glb`);
- 错误:`MODEL_NOT_FOUND`(文件不存在)、`UNSUPPORTED_MODEL`(非 `.glb/.gltf`)。

### `--script <scene.js|scene.mjs>`

- 本地 `.js/.mjs`,**必须自包含**(不支持 `import`/`export` 语句;残留 `import/export` 报 `SCRIPT_IMPORT_UNSUPPORTED`);`THREE` 由入口参数注入,不写裸模块名;
- 入口写法:常规 `function buildScene(THREE, ctx)` 或 `export function buildScene(THREE, ctx)`(也兼容 `export default function buildScene` / `export default <name>`);找不到入口报 `SCRIPT_NO_BUILDSCENE`;
- `ctx` 提供:`scene` / `camera` / `renderer` / `width` / `height` / `aspect` / `params`(完整配置)/ `colors`(十六进制数组)/ `palette`(`THREE.Color[]`)/ `material` / `lighting` / `time`;方法 `add(obj)`、`onUpdate(fn(t))`、`setCamera(info)`、`makeMaterial(name, extra)`、`glow(color,x,y,z,scale,opacity)`、`random()`(带种子随机,保证逐帧确定);
- 返回 `{ update(t), camera }`(可 async;`camera` 可为 `THREE.Camera` 或机位对象);`update(t)` 每帧/每次 `__seek(t)` 调用,必须**只依赖 t**(确定性),动画使用 t 的纯函数而非 wall-clock;`ctx.params.seed` 可固定随机种子。

```js
// my_scene.js — 自包含脚本;THREE 与 ctx 由 runtime 注入,不写 import
function buildScene(THREE, ctx) {
  const mesh = new THREE.Mesh(
    new THREE.IcosahedronGeometry(1.4, 1),
    ctx.makeMaterial(ctx.material || "chrome")
  );
  ctx.add(mesh);
  ctx.setCamera({ azim: 24, elev: 14, dist: 7.2 });
  return { update(t) { mesh.rotation.y = t * 0.8; } };
}
```

```bash
python scripts/three_studio.py render --script my_scene.js --material gold \
  --lighting dark-rim --transparent --width 800 --height 800 --out custom.png
python scripts/three_studio.py embed --script my_scene.js --material gold \
  --project <项目目录> --dur 4 --name three_custom.html
```

- 错误:`SCRIPT_NOT_FOUND` / `UNSUPPORTED_SCRIPT`(非 `.js/.mjs`)/ `SCRIPT_IMPORT_UNSUPPORTED` / `SCRIPT_NO_BUILDSCENE` / 运行期 `SCENE_ERROR`(取 `window.__abThreeError`)。

## A5. 透明 PNG 合成进海报

`render` 的默认产物是**透明底 RGBA PNG**(不传 `--bg`),可直接作为一层 3D 位图叠进 HTML/CSS 海报,与真实可编辑文字分工:

```bash
# 渲染主视觉 → 放进项目 src/img/(随工程打包,不依赖运行时 WebGL)
python scripts/three_studio.py render --preset glass-ring --lighting cyber-neon \
  --transparent --width 1040 --height 1040 --scale 2 --out <项目>/src/img/hero_3d.png
```

```html
<figure class="hero-3d">
  <img src="img/hero_3d.png" alt="" width="1040" height="1040">
</figure>
```

```css
.hero-3d{ position:absolute; right:-48px; top:96px; width:min(54vw,880px); margin:0; z-index:1; pointer-events:none; }
.hero-3d img{ display:block; width:100%; height:auto;
  filter: drop-shadow(0 28px 48px rgba(0,0,0,.38)); }   /* 方向服从 Track B §一 统一光源 */
```

- **真实文字仍是 HTML 文本**:3D PNG 只当主视觉/图像卡,不要把海报全部文案烘焙进 PNG(不可编辑、不可检索、不利于排版适配);
- **给 3D 主体留阅读空位**:文字与 3D 主视觉共享留白,不压字、不截断主体;透明边缘要留安全空白,避免 `object-fit` 拉伸变形(保持原始宽高比);
- **底色决定材质可读性**:`glass` / `chrome` / `gold` 依赖暗底与对比;若海报底色是复杂渐变而需要稳定折射/反射,可改用 `--bg #101018` 渲染同底色不透明图或局部圆角框叠放;透明 PNG 合成后按 `pipeline.md` Step 6.1 **必须 Read 成品图**核对透明边、主体完整性与对比度;
- **投影一致性**:`drop-shadow` 方向、软硬与全图统一光源一致(Track B §一);一图只保留这一处纵深焦点;仍计入特效计数(铁律 3);
- **导出路线**:`<img>` 是普通位图资产,静态海报走正常 HTML 导出即可(Kiln/浏览器位图道均能处理);**原生 SVG/EPS 矢量道不承载该 PNG 以外的 3D**,需要矢量时按位图置入或改用 Track B。

## A6. 嵌入工程 `embed`、确定性时钟 `window.__seek(t)` 与视频导出

需要 3D 在成品页里**实时/逐帧动起来**时,用 `embed` 子命令(不是 `render` 的 `--embed` 选项):

```bash
python scripts/three_studio.py embed --preset text-3d --text "声波" --material gold \
  --lighting dark-rim --transparent --width 960 --height 480 \
  --project <项目目录> --name three_hero.html --dur 4
```

**它会写入并返回**:

- `<项目目录>/src/<name>.html`(默认 `three_<preset>.html`,model 默认 `three_model.html`,custom 默认 `three_custom.html`;`--name` 仅单层文件名,只允许 `[A-Za-z0-9._-]`);
- `<项目目录>/src/vendor/three/`(复制整个 `vendor/three/`)与 `<项目目录>/src/vendor/artboard-clock.js`(复制 `assets/vendor/artboard-clock.js`);若 `src/vendor` 是指向技能库的目录联接/符号链接,拒绝写入并报 `PROJECT_VENDOR_LINKED`(请用真实项目目录);
- `--model <a.glb>`:额外写 `<stem>.model.js`(base64 内嵌模型);`--script`:额外写 `<stem>.custom.js`(自包含场景脚本);
- CLI 输出单行 JSON:`html` / `rel` / `vendor` / `clock` / `files` / `snippet`(离线 `<canvas>` + `<script>` 片段)/ `config` / `dur` / `seek` / `video`(推荐的 `render_video_seek.py` 命令),失败同 Track A fail-closed 契约(`CLOCK_MISSING` / `VENDOR_MISSING` / `PROJECT_NOT_DIR` 等)。

**生成页的离线加载顺序**(相对 `./vendor/`,无任何 CDN/外链,可直接 `file://` 打开):

1. `window.DUR = <dur>`(默认 3 秒);
2. `./vendor/artboard-clock.js`(虚拟时钟 + 声明式时间轴,暴露 `window.__ab`);
3. `./vendor/three/three.min.js`(全局 `THREE`);
4. `window.ABTHREE_CONFIG = {...}`(画布尺寸、预设/模型/脚本、材质、灯光、色板、`time` 等);
5. `./vendor/three/runtime.js`(挂载场景并暴露 seek 契约)。

**确定性契约**:

- `runtime.js` 暴露 `window.__seek(t)`、`window.__SEEK__(t)`(同一函数)、`window.render(t)`、`ABThree.renderAt(t)`:每一帧都是时间 `t` 的纯函数,无 wall-clock `requestAnimationFrame` 漂移;
- 就绪标志:`window.__abThreeReady === true`(首帧完成);失败置 `window.__abThreeError` 字符串;canvas 上有 `data-three-ready` / `data-three-time`;
- 与 `artboard-clock.js` 集成:runtime 检测到 `window.__ab.onRender` 后注册自己的 `render` 回调,`window.__ab.seek(t)` 一次驱动 CSS/WAAPI/GSAP 动画与 3D 场景同帧;`window.__seekRender = true` 或 `data-t` 固定时间戳 / `config.static` 冻结实时预览;
- 普通浏览器预览默认走 `__ab.play()` 实时循环;嵌入页作为独立模块 `<iframe>` / 项目页引用时行为一致。

**逐帧视频导出(`scripts/render_video_seek.py`)**:

```bash
# 确定性 MP4(需 ffmpeg;无 ffmpeg 用 gif/frames 纯 PIL 回退)
python scripts/render_video_seek.py <项目目录>/src/three_hero.html --format mp4 \
  --out out.mp4 --fps 30 --dur 4
# 逐帧复核 / 审片
python scripts/render_video_seek.py <项目目录>/src/three_hero.html --format frames \
  --out out_frames --fps 30 --dur 4
```

- `render_video_seek.py` 用 `file://` 打开生成页,注入 `window.__seekRender = true; window.__recording = true`,按帧调用 `window.__SEEK__(t)` / `window.__seek(t)`(命中本页确定性通道);`--dur` 优先于页面 `window.DUR`,时间网格支持 `--sampling loop|hold`,输出 JSON 报告帧数与 ffmpeg 状态;
- 时长/帧率取 `--dur` > 页面 `window.DUR`;`--format mp4|webm` 需要 ffmpeg,缺失返回 `NO_FFMPEG` 而非静默降级;导出后按 `video-motion.md` / `review-loop.md` 核对首中尾帧;
- 嵌入页仅作为动效件交付时优先走 `embed` → `render_video_seek.py`;纯静态海报仍推荐 `render` 出 PNG 后 `<img>` 置入。

## A7. 验收、错误与边界

- **先查目录**:`python scripts/three_studio.py list` 输出 8 预设 / 6 灯光 / 8 材质 / 5 机位及 Three.js 版本许可;未知 id 的失败 JSON 会附带可用列表;
- **自动化验收**:`pytest tests/test_three_studio.py -q` 覆盖:① `vendor/three/` 存在、`LICENSES/three-LICENSE`、全部 `.js` 零 CDN 外链;② `list` JSON 全目录;③ Three.js 真实 WebGL 渲染像素验收(`glass-ring` 透明底 α 分布 + 不透明像素 RGB 方差;`text-3d` 金色字真实明暗;`wireframe-vortex` 非空白);④ `--time 0.0` vs `1.5` 不同、`0.5` 两次逐像素一致;⑤ `embed` 离线 HTML 片段 / `window.__seek` / `artboard-clock.js` 集成;⑥ 非法 preset 单行 JSON + 退出码 1;
- **常用错误码**:`UNKNOWN_PRESET` / `UNKNOWN_LIGHTING` / `UNKNOWN_MATERIAL` / `BAD_ARGS` / `BAD_SIZE` / `BAD_SCALE` / `BAD_COLOR` / `BAD_CAMERA` / `BAD_TIME` / `BAD_OUTPUT` / `CONFLICTING_SOURCE` / `MODEL_NOT_FOUND` / `UNSUPPORTED_MODEL` / `MODEL_EMBED_NEEDS_GLB` / `SCRIPT_NOT_FOUND` / `UNSUPPORTED_SCRIPT` / `SCRIPT_IMPORT_UNSUPPORTED` / `SCRIPT_NO_BUILDSCENE` / `VENDOR_MISSING` / `CLOCK_MISSING` / `NO_PLAYWRIGHT` / `RENDER_TIMEOUT` / `SCENE_ERROR` / `CONSOLE_ERRORS` / `PROJECT_VENDOR_LINKED`;
- **按需使用**:Track A 是重量级真 3D(有引擎体积、渲染耗时、产出为栅格/HTML),轻量纵深一律优先 Track B;不要把 `vendor/three/` 引入普通海报页面;不新增其他 3D 依赖或任何 CDN URL;
- **用了 3D 的图必须 Read 成品图**(Step 6.1):检查主体是否截断、透明边缘是否干净、暗/亮底材质是否读得出、文字是否仍清晰可读。

---

# Track B · 轻量 CSS 伪 3D 与 Z 轴破框遮罩

> 本轨覆盖:统一光源模型、六类 CSS 伪 3D 手法、标题三套配方、剪切蒙版造空间、景深、Kiln 导出支持矩阵、一致性纪律与体积预算。**Track A 渲染的 3D PNG 叠进海报时,页内投影/高光方向也应服从本轨 §一 的统一光源模型。**

## 0. 第一原则:伪3D 是"造的",不是"真的"

**伪3D(Pseudo-3D)**:用 2D 手段(`text-shadow` 挤出、伪元素分层、`clip-path` 遮挡、透视变换)制造"厚度、纵深、前后关系"的**错觉**,不是真 3D 建模。需要真实折射、真实环境反射、外部模型或复杂 3D 场景时走上方 **Track A `scripts/three_studio.py`**,不要用 CSS 硬堆劣质 3D。伪3D 只服务两件事:

1. **实体感**——元素有厚度,不再"飘"在纸面;
2. **空间感**——画面有前后层,读者知道谁在前、谁在后。

**判断标准**:拿掉这层伪3D,画面信息有没有损失?没有 → 它是装饰,**该删**(同 guardrails 反堆砌原则)。伪3D 是画面里最容易被滥用的维度——"廉价 3D 字"比"平面字"更掉价,所以本册所有手法都受 §七 一致性纪律约束。

---

## 一、统一光源模型(所有伪3D的前提)

没有统一光源,多个伪3D元素 = 光源打架 = 一眼业余。**统一光源(Light Model)**:全图所有阴影 / 高光共享同一方向与软硬程度,定一次,全图遵守:

```css
:root{
  --light-deg: 135deg;        /* 光源方向:左上 → 阴影朝右下(默认,符合阅读方向) */
  --light-soft: .35;          /* 阴影不透明度上限 */
  --light-blur: 24px;         /* 主投影模糊半径(全图统一) */
  --extrude: 8px;             /* 厚度带宽度(标题按字号定,正文不用) */
}
```

**四级高程(Elevation)**:在光源 tokens 之上,把"元素离纸面多高"分四级,阴影参数全部从 `--light-*` 派生,不另设体系:

| 级 | 用途 | 写法(方向随 `--light-deg`,默认右下) |
|---|---|---|
| **E0 平贴** | 底色、纹理层、贴纸 | 无阴影 |
| **E1 微浮** | 信息卡、条目条 | `0 2px 6px rgba(0,0,0,.10)` |
| **E2 悬浮** | 焦点卡、按钮、弹出面板 | `0 8px var(--light-blur) rgba(0,0,0,var(--light-soft))` |
| **E3 高悬** | 伪3D 主视觉 | `0 18px calc(var(--light-blur)*1.5) rgba(0,0,0,.30)` + 厚度带(手法 1–5) |

- **一图高程 ≤3 级**(E0 不计)。理由:四级全上 = 每个元素都在"漂",相对高度读不出,还挤爆铁律 3"层级 ≤3 层";
- **相邻两级差必须肉眼可辨**(模糊半径或透明度差 ≥1 档)。理由:分不出的两级是假分级,只增加阴影噪音。

**三条光源纪律**(违反任何一条 = 重做):

1. **方向唯一**:所有投影朝向同一侧(默认阴影在右下 = 光在左上)。理由:两个元素投影方向相反时,观众潜意识读到"两个光源",画面立刻假;
2. **软硬分级**:近处元素阴影**硬**(blur 小)、远处**软**(blur 大)——这是"空间深"的物理暗示,全部同软硬 = 没有距离感;
3. **高光与阴影同侧**:挤出体的受光面永远朝光源方向。理由:受光面背光 = 凹凸读反,浮雕变"脏"。

---

## 二、六类手法(每类可抄)

### 手法 1 · 长阴影堆叠(硬挤出带)

最安全的伪3D——纯 `text-shadow`。多层 1px 锐利位移拼出**厚度带(Extrusion Band)**:长阴影 / 克隆层在字形侧下方拼出的"实体侧壁"。

```css
/* 厚度带:blur 固定 0;颜色逐层同色或明暗交替做"反光条纹" */
.fx-extrude{
  color:#fff;
  text-shadow:
    1px 1px 0 var(--c-ink),  2px 2px 0 var(--c-ink),  3px 3px 0 var(--c-ink),
    4px 4px 0 var(--c-ink),  5px 5px 0 var(--c-ink),  6px 6px 0 var(--c-ink),
    0 14px 24px rgba(0,0,0,.35);          /* 最后一条:落地投影,把字"压"进空间 */
}
```

- **厚度带宽度 = 层数 × 步长**;标题取字号 5%–10%(88px 字 → 6–8px 厚);
- **落地投影必须有**:只有挤出、没有落地投影 = 字"飘着",厚度带反而暴露悬浮;
- 步长可用 0.5px 步进做细腻条纹;逐层生成量大时让脚本生成,导出前写成静态 CSS;
- 相关既有配方:`fx-longshadow`(纯长投影,无落地)。

### 手法 2 · 分层克隆偏移(轻量,深度可控)

复制一/两层同内容元素沿固定方向偏移,中间色分隔——比长阴影更可控:

```css
.fx-clone{ position:relative; color:var(--c-bg); z-index:2; }
.fx-clone::before{ content:attr(data-text); position:absolute; left:0; top:0;
  z-index:-1; color:var(--c-accent); transform:translate(4px,4px); }   /* 后层(厚度) */
```

- **层数 ≤2**(一前一亮);层数多了糊。理由:每层都在复制字形,3 层以上边缘互相干扰,小字号直接糊死;
- 与渐变字配合:前层用渐变(`title-fx.md §二`)→ 金属挤出;
- **CSS 3D 版**(嵌套多子层 `preserve-3d` + `translateZ`)见 §六 矩阵:单元素 `translateZ` 位图双道可用,多子层 3D 穿插优先浏览器道;需要真实折射/反射/复杂挤出字请直接用 Track A `three_studio.py`。

### 手法 3 · 透视变换(真实景深)

父容器给 `perspective`,子元素 `rotateX/Y` 朝向观察者——文字"斜进去":

```css
.stage{ perspective:600px; perspective-origin:50% 40%; }
.tilt{ transform: rotateX(12deg) rotateY(-8deg); }
```

- **角度克制**:单轴 ≤15°。理由:超过 20° 中文笔画透视变形严重,可读性崩;
- 静态海报适合"招牌斜俯视";位图双车道(浏览器道与 Kiln v0.16 自研道)均已支持,**矢量导出前仍必读 §六 矩阵**。

### 手法 4 · 等距 / 等轴测(几何/科技风首选)

用严格等比的偏移束伪造等轴测挤出,明暗交替像"瓦楞墙":

```css
.fx-iso{
  text-shadow:
    1px 1px 0 #c9a054, 2px 2px 0 #8a6a24,
    3px 3px 0 #c9a054, 4px 4px 0 #8a6a24,
    5px 5px 0 #c9a054, 6px 6px 0 #8a6a24;
}
```

- 与科技 KV / 赛博 / 机甲最搭;
- 等距立方体用纯 CSS 三面拼(`rotateX(60deg) rotateZ(45deg)` + 三个面)或 SVG。

### 手法 5 · 块状挤出(厚实体感)

连续 1px 锐利步进(厚)+ 远端大模糊投影(落地)+ 描边分割(把字与挤出体分开):

```css
.fx-block{
  color:#fff;
  -webkit-text-stroke:3px var(--c-ink);      /* 先描边:文字与挤出体的分割线 */
  paint-order:stroke fill;                   /* 描边垫底(中文细体必加,title-fx.md 既有硬条) */
  text-shadow:
    1px 1px 0 var(--c-ink), 2px 2px 0 var(--c-ink), 3px 3px 0 var(--c-ink),
    4px 4px 0 var(--c-ink), 5px 5px 0 var(--c-ink), 6px 6px 0 var(--c-ink),
    7px 7px 0 var(--c-ink), 8px 8px 0 var(--c-ink),
    0 18px 30px rgba(0,0,0,.40);             /* 落地投影 */
}
```

- 与新野兽派(粗黑边硬阴影)天生一对;描边不垫底会吃笔画(理由同 `title-fx.md §一`)。

### 手法 6 · 内凹 / 浮雕(压印/高级感)

双光源反向位移,一点亮一点暗:亮点朝光源 → **凸**;反序 → **凹**:

```css
.fx-emboss{ color:var(--c-bg);                  /* 凸:字与底同色系,靠光影成形 */
  text-shadow: -1px -1px 0 rgba(255,255,255,.65), 1px 1px 0 rgba(0,0,0,.45); }
.fx-deboss{                                     /* 凹(压印,letterpress) */
  color:var(--c-bg);
  text-shadow: 1px 1px 0 rgba(255,255,255,.55), -1px -1px 0 rgba(0,0,0,.40); }
.fx-emboss-box{                                 /* 元素级浮雕 */
  background:#eae4da; color:#b8823a;
  box-shadow: inset 1px 1px 2px rgba(0,0,0,.45), inset -1px -1px 2px rgba(255,255,255,.55); }
```

- 浮雕/压印是"低对比的高级",适合黑金/大理石/奢品;依赖"字与底同色系",底色必须非纯白纯黑(纯底上光影 Read 不出);
- 本册补齐 effects.md `fx-emboss` 简版的凹凸方向与元素级写法,方向定义以本册为准。

### 手法速查表

| 手法 | 一行关键属性 | 位图导出(默认) | 适用风格 |
|---|---|---|---|
| 长阴影堆叠 | `text-shadow:1px 1px 0 c,…` | ✅ | 通用/复古/波普 |
| 分层克隆 | `::before{transform:translate(4px,4px)}` | ✅ | 通用/金属 |
| 透视变换 | `perspective + rotateX/Y` | ✅ 双道(§六) | 科技/招牌 |
| 等距 | 严格等比 `text-shadow` 束 | ✅ | 科技/机甲/几何 |
| 块状挤出 | 1px 步进 + `-webkit-text-stroke` | ✅ | 新野兽派/漫画 |
| 内凹浮雕 | 双反向 `text-shadow` / `inset box-shadow` | ✅(元素级 inset 矢量需核) | 奢品/黑金/大理石 |

> 表中 ✅ 指位图导出(浏览器道与 Kiln v0.16 自研光栅道均已覆盖)。原生矢量直出(SVG/EPS/旧 `dom`)仍会丢弃 `text-shadow`/描边/蒙版/3D 并显式告警——交付前必读 §六 矩阵。若需要真实立体材质/模型,转 Track A `three_studio.py` 出透明 PNG 后栅格置入。

---

## 三、标题伪3D 三套配方(按力气从轻到重)

**A · 轻(编辑/文艺)——只有落地投影 + 极薄厚度**

```css
.title-a{ text-shadow: 2px 2px 0 rgba(0,0,0,.12), 0 10px 26px rgba(0,0,0,.28); }
```

**B · 中(海报主标)——硬挤出 + 落地投影**(手法 1 参数化)

```css
.title-b{ color:#fff;
  text-shadow: 1px 1px 0 var(--c-primary), 2px 2px 0 var(--c-primary),
               3px 3px 0 var(--c-primary), 4px 4px 0 var(--c-primary),
               5px 5px 0 var(--c-primary), 6px 6px 0 var(--c-primary),
               0 16px 28px rgba(0,0,0,.35); }
```

**C · 重(促销/综艺)——块状挤出 + 描边 + 落地**(手法 5)

> **标题伪3D 四条纪律**:
> 1. **厚度随字号**:88px 主标厚度 6–10px;160px 大标 12–18px;正文**不做伪3D**。理由:正文笔画细,厚度带会糊掉字腔,可读性崩;
> 2. **只做标题一处**:其它文字保持平贴——全图都立体 = 没有重点(承接铁律 3 一图一焦点);
> 3. **厚度方向 = 光源方向**(默认右下),与全图阴影一致(§一);
> 4. **中文细体先 `paint-order: stroke fill`**,否则描边吃笔画(`title-fx.md §一` 既有硬条);**透明填充字禁 text-shadow**(阴影从字底透出毁掉渐变,`title-fx.md §二` 既有硬条)——要"渐变字 + 挤出"用手法 2 分层克隆把厚度垫在 `z-index:-1` 层。要真 3D 挤出字走 Track A `--preset text-3d`。

---

## 四、剪切蒙版造空间

**核心思路**:用 `clip-path` / `mask` 制造"元素被另一个元素遮挡"或"从某形状穿出"的关系 → 观众读到"谁在前、谁在后"。四种写法(≥3 即达标,全给):

### 写法 A · 前后遮挡(主体从色块穿出)——最省力的空间叙事

```html
<div class="poster">
  <h1 class="hero">城市之声</h1>              <!-- 后层:标题 -->
  <div class="plate"></div>                    <!-- 前层:色块,盖住标题下半 -->
</div>
```

```css
.hero{ position:absolute; left:8%; bottom:26%; z-index:1;
  font:400 150px/1 'SmileySans'; color:var(--c-ink); }
.plate{ position:absolute; left:0; right:0; bottom:0; height:34%;
        background:var(--c-primary); z-index:2; }   /* 前层盖住标题下半 */
```

→ 标题"半没入"色块,立刻有前后空间感,一个 `z-index` 就够,不需要任何裁切。

### 写法 B · 画中画(框中框 + 裁切)

```css
.viewport{ width:46%; aspect-ratio:3/4; overflow:hidden;      /* 内框裁切 */
           clip-path: polygon(0 0, 100% 0, 100% 88%, 0 100%); }  /* 斜切下缘 */
```

配合 `composition.md` 框中框骨架:内框里放次级画面/照片,与外框形成"层中层"。

### 写法 C · 穿透/切片(mask 渐变)

```css
.slices{ -webkit-mask-image: repeating-linear-gradient(
   0deg, #000 0 12px, transparent 12px 20px); }     /* 横向切片,像"错位" */
```

切片是"层级拆解"暗示:主体被切成条带仍有先后,适合科技/故障风。

### 写法 D · 撕纸/斜切边

```css
.torn{ clip-path: polygon(0 2%, 12% 0, 100% 4%, 100% 100%, 0 100%); }
```

撕纸/斜切给"手工拼贴"的前后关系:被撕的那层永远读作"上层"。

> **蒙版五条纪律**:
> 1. **前景遮挡块必须是不透明实体**,被遮主体留 30%–40% 露出量最有戏。理由:全遮 = 主体消失,露太多 = 没有遮挡感;
> 2. **不要遮脸 / 遮关键信息**(产品主体的品牌标识不能被盖)。理由:遮挡服务空间叙事,不能牺牲信息;
> 3. `clip-path` 与铁律 1 的 `overflow:hidden` 共用无冲突(一个管内层裁切、一个管外层画布);
> 4. **导出安全见 §六**:`clip-path`(`inset`/`circle`/`ellipse`/`polygon`/`path()`/`shape()`)与渐变 `mask-image` 在位图导出下双道安全(浏览器道与 Kiln v0.16 自研道均原生支持);原生矢量输出(SVG/EPS/旧 `dom`)不支持上述蒙版与异形裁切,导出时会显式上抛强类型告警;
> 5. **只做一层遮挡关系**,不要三层套娃。理由:每层遮挡都要求观众做一次前后判断,超过一层读起来累,违反"层级 ≤3"。

---

## 五、景深(Depth of Field)

制造"近实远虚"的空间感,四层分工:

| 层次 | 处理 | 说明 |
|---|---|---|
| **前景**(可选) | 轻微 blur(1–2px)+ 降饱和 | 制造"镜头很近"感 |
| **主体** | **最锐、最高对比** | 焦点层,永不 blur |
| **背景** | blur 6–14px 或预虚化图 | 用 `imageops.py blur-bg` 或预模糊图 |
| **空气中层** | 半透明白/暖雾(α .05–.15) | 拉开层间距,像"空气透视" |

- 工具:位图虚化走 `imageops.py`(入口与档位见 `imaging.md`);压字垫层数值见 `color-contrast.md`;
- **禁主体上做 blur**。理由:焦点层糊了画面就没了"看哪里";**禁全图统一 blur**。理由:全糊 = 没有景深,只有没对上焦。

---

## 六、导出安全与 Kiln 支持矩阵(Kiln v0.16.0 实测)

> 现代 CSS 全量能力矩阵(`text-box` / `oklch` / `squircle` / `shape()` / `mask` / `backdrop-filter` / `box-shadow` / `conic-gradient`)见 `references/modern-css-craft.md`;本节聚焦 Track B 伪3D 与空间原语。**Track A 真 3D 的产物是透明 PNG 或嵌入 HTML(WebGL 渲染),不走本矩阵;原生矢量(SVG/EPS)不承载真 3D。**

> artboard 渲染走独立 **Kiln** 引擎**双车道**:`--engine auto`(默认)浏览器在位走**系统 Edge/Chrome 高保真道**;缺席或显式 `--engine native` 走 **Kiln 纯 Rust 自研光栅道**。自 Kiln v0.16.0 起,自研道已补齐下列伪3D 与空间原语(像素级单测覆盖 `crates/vb_kiln/tests/native_modern_css.rs`),且对于真正无法原生表达的特性(如 `mask: url(#id)` 或原生矢量路线丢弃)会通过 `warnings` + `degraded:true` 显式告警,不再静默丢失。

**实测方法**:`scaffold.py` 冒烟项目 + 像素级自动化用例(`native_modern_css.rs`),分别在浏览器道与 `--engine native` 自研道导出核验像素与 bbox,矢量对照 `ai_export.py` 与 `dom-v2`。

| # | 能力 | 浏览器道(auto 默认) | Kiln v0.16 自研道(native) | 原生 SVG/EPS 矢量 | 判定 |
|---|---|---|---|---|---|
| 1 | `text-shadow` 多层挤出 | ✅ 厚度带完整 + 落地投影 | ✅ 多层阴影与高斯模糊 | ❌ 只剩纯色 `<text>` | 位图双道可用;原生矢量禁用 |
| 2 | `-webkit-text-stroke` + `paint-order` | ✅ 描边垫底不吃笔画 | ✅ 支持 `stroke fill` 顺序 | ❌ 无 stroke 属性 | 同上 |
| 3 | `clip-path: inset` | ✅ | ✅ | ❌ 退回完整矩形 | 位图双道安全 |
| 3b | `clip-path: circle/ellipse/polygon/path()/shape()` | ✅ 全形准确 | ✅ 已修非原点坐标并补齐 `path()`/`shape()` | ❌ 退回完整矩形并告警 | 位图双道可用;原生矢量禁用 |
| 4 | `mask-image` / `mask-composite` 渐变切片 | ✅ 切片/渐隐正确 | ✅ 线性/径向/重复渐变蒙版 | ❌ 变实心块并告警 | 位图双道可用(`mask: url(#id)` 仍限浏览器道) |
| 5 | `perspective` + `rotateX/Y/Z` + `translateZ` | ✅ 真透视梯形 | ✅ 4×4→3×3 投影单应双线性采样 | ❌ 丢弃并告警 | 单元素真 3D 位图双道可用 |
| 6 | 嵌套多子层 `preserve-3d` 深度交错排序 | ✅ 浏览器 3D 场景合成 | ⚠️ 单元素 `perspective`/`translateZ` 可用;复杂多子层交叉穿插优先浏览器道 | ❌ 丢弃并告警 | 嵌套 3D 场景优先浏览器道 |

**CSS 3D 结论**(判据 5/6):单元素 CSS 3D(`perspective` + `rotateX/Y` + `translateZ`)现已在浏览器道与 Kiln v0.16 自研光栅道均成立;若需要多层子节点在 3D 空间内互相穿插(`preserve-3d` 深度排序),仍优先走浏览器道并配降级方案。**需要真实材质/模型/复杂 3D 场景时不在 CSS 里硬扛,转 Track A `three_studio.py --preset` / `--model` / `--script` 输出 PNG 或嵌入页。**

**降级方案**:

```css
/* 复杂嵌套 3D 场景在旧引擎或矢量路线的渐进降级:用伪元素分层克隆保底 */
.layer{ position:relative; }
.layer::before{ content:attr(data-text); position:absolute; left:6px; top:6px; z-index:-1; }
@supports (transform-style: preserve-3d){
  .layer{ transform-style: preserve-3d; transform:translateZ(12px); }
}
```

**默认姿势与纪律**:

1. 能用 `text-shadow` / 伪元素分层实现的,优先用轻量方案——既清晰可控,也便于矢量/降级维护;
2. **用了伪3D 的图,导出后必须 Read 成品图确认**(Step 6.1 既有动作,此处为强制点),并核对结果 JSON 的 `degraded` 与 `warnings`;
3. 矢量交付(SVG/EPS/旧 `--vector dom`)时:伪3D 层一律先栅格化或放弃;`vector-export.md §4` 矢量安全清单继续适用;PDF/AI 默认 `dom-v2` 路线会自动将局部复杂滤镜/蒙版按需透明栅格化并保留真文本;Track A 的 3D 图同样只能以位图置入;
4. 需要嵌套 `preserve-3d` / JS 动效 / WebGPU 时,开工前用 `preflight.py` 确认浏览器车道就位;真正 3D 场景用 Track A 的离线 `vendor/three/` + `three_studio.py`,不引额外 CDN 库。

---

## 七、一致性纪律(与铁律对齐)

1. **纵深计入特效计数**:伪3D + 其他特效 ≤3 种(铁律 3)。Track A 的 3D 渲染件视作一种纵深受众(仍 ≤3 种总特效)。理由:伪3D 自带"阴影 + 高光 + 分层"三重视觉噪音,再叠光效/噪点必成垃圾;
2. **一图一处纵深焦点**:标题或主视觉,二选一。理由:两处都在"向前凸" = 互相抢焦点;真 3D 主视觉与伪 3D 标题不要同图并置;
3. **光源统一**:全图阴影同向同软硬(§一);Track A 透明 PNG 的页内投影方向同此;
4. **透视消失点统一**:一张图只用一种透视。理由:两种透视并存时透视消失线相交,空间关系自相矛盾;
5. **装饰配合**:伪3D 元素的落地投影要**更长更软**,暗示"它比其他元素更高"——这是纵深元素之间唯一允许的差异化;
6. **不越硬规则**:中文细体描边必配 `paint-order`;透明填充字禁 `text-shadow`(`title-fx.md` 既有硬条,本册手法 5 已内建)。

---

## 八、部署形态与体积预算(2026-12-16 实测)

**四条实现路线与体积**:

| 路线 | 实现 | 新增依赖 | 体积增量(实测) | 默认 |
|---|---|---|---|---|
| **① CSS 配方** | `text-shadow` 挤出 / 伪元素分层 / `clip-path` / `box-shadow` | 无 | **≈0**(本册分册 + 案例 + scaffold 注释合计约 20KB 文本) | ✅ 默认 |
| **② 内联 SVG** | 等距块 / 立方 / 路径挤出 | 无 | **≈0**(markup 内联,几 KB) | ✅ 默认 |
| **③ CSS 3D transform** | `perspective`+`transform`(纯 CSS) | 无 | **0**(就是几行 CSS) | ✅ 位图双道(嵌套 `preserve-3d` 优先浏览器道) |
| **④ Track A 真 3D** | `scripts/three_studio.py` + 离线 `vendor/three/`(Three.js 0.187.0 MIT) | vendored `vendor/three/` 1.62 MiB(随技能分发) | 引擎 1.62 MiB;`render` 产出的 PNG 属项目素材,`embed` 向项目 `src/vendor/` 复制 ≈1.62 MiB | ✅ 按需(`render` / `embed`) |

**体积红线**:

| 项 | 值 |
|---|---|
| 目标增量 | **≤10MB**;硬上限 **≤200MB**(用户口径 2026-09-21) |
| 本轮实测增量 | 新增离线 `vendor/three/` **1.62 MiB(1,698,584 bytes)** + `three_studio.py` ≈45 KB + 验收测试,合计约 **1.7MB**,**达标**;分册增量仍约 20KB 文本 |
| 现状基线 | `assets/vendor/` 仍为既有 `echarts.min.js`(1.03MB)+ `gsap.min.js`(72KB)+ `artboard-clock.js` / `motion_lib.js` 等;**three.js 不放进 `assets/vendor/`,独立在 `vendor/three/`**,仅 Track A 使用 |
| 位图深度图/法线贴图 | 每张 1080×1440 8-bit PNG ≈ 1–3MB;仅"位图级浮雕"任务才需要,交付时**不进 skill 仓库** |
| 引入三方 3D 库 | 只使用已 vendored 的 `vendor/three/`(r187,MIT);**不再新增其他 3D 库或 CDN 引用**;确需升级先报体积、经同意(`guardrails.md` 离线优先纪律) |

> **边界提示(2026-12-16 起)**:真 3D 渲染已纳入本册 Track A——通过离线 `vendor/three/` + `scripts/three_studio.py` 交付**透明 PNG 或可嵌入 HTML**(可经 `artboard-clock.js` / `window.__seek(t)` 逐帧导出视频);**原生矢量(SVG/EPS/旧 `dom`)仍不承载真 3D**。Track A 体积重、不可文本编辑,所以只在真正需要折射/反射、3D 挤出字、外部模型或自定义场景时按需使用;轻量纵深优先 Track B 的 CSS/SVG 配方。

---

## 附:参考案例与提示

案例:`assets/cases/depth3d-case.html`(标题块状挤出 + 主视觉穿出色块的前后遮挡,渲染机检通过)。

- **硬提示**:标题用手法 5(描边 + 8px 挤出 + 落地投影,`paint-order:stroke fill`);主视觉下半没入前景色块(z-index 遮挡,露出 30%–40%);全图光源左上,投影全朝右下;特效计数 = 伪3D 1 种 + 噪点 1 种,≤3 达标。
- **软提示**:品牌"山雾电台",三词人格:复古、响亮、夜间节目感;参照旧式剧场招牌 + 报纸头版的空间层叠。
- **真 3D 补充**:需要真玻璃折射/金属反射/3D 挤出字时,先读上篇 Track A,用 `three_studio.py render` 出透明 PNG 后按 A5 叠进海报,或用 `embed` 做逐帧视频。

## 本册用到的脚本

| 脚本 | 何时用 | 一行示例 |
|---|---|---|
| `three_studio.py` | Track A 真 3D:离线 Three.js 渲染预览/外部模型/自定义场景为透明 PNG,或 `embed` 生成确定性 `window.__seek(t)` 嵌入 HTML | `python scripts/three_studio.py render --preset text-3d --text "声波" --material gold --lighting dark-rim --transparent --width 960 --height 480 --out text3d.png` |
| `render_video_seek.py` | Track A `embed` 页面逐帧确定性导出 MP4/WebM/GIF/序列帧 | `python scripts/render_video_seek.py <项目>/src/three_hero.html --format mp4 --out out.mp4` |
| `imageops.py` | Track B 景深背景位图虚化 `blur-bg` | `python scripts/imageops.py blur-bg <bg.png> --out <bg_blur.png>` |
| `ai_export.py` | 双道矩阵复现 | `python scripts/ai_export.py <项目>/src --svg` |

> 参数的权威说明在脚本自身 `--help`(不在此复制);全量索引见 `docs/scripts.md`。
