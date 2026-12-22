<p align="center">
  <img src="assets/readme/hero-banner.png" alt="artboard v2.3.0 · Graphic Design & Motion Studio" width="100%">
</p>

<p align="center">
  <a href="LICENSE"><img src="https://img.shields.io/badge/License-ACL--1.0-1f2328" alt="License: ACL-1.0"></a>
  <img src="https://img.shields.io/badge/version-2.3.0-d6402c" alt="version 2.3.0">
  <a href="https://github.com/GreenChennai/Kiln/releases"><img src="https://img.shields.io/badge/Kiln-v0.17.0-0088cc" alt="Kiln v0.17.0"></a>
  <img src="https://img.shields.io/badge/python-3.10%2B-1f2328" alt="python 3.10+">
</p>

<p align="center"><a href="README.md">简体中文</a> · <b>English</b></p>

# artboard

A graphic design and code-driven motion video/GIF skill for AI agents. Layouts and animations are authored in standard **HTML/CSS**, then exported deterministically by the standalone **[Kiln](https://github.com/GreenChennai/Kiln) v0.17** engine to **PNG / JPG / GIF / MP4 / SVG / PDF / EPS / AI / PPTX**.

Every deliverable is split into two clean, decoupled tracks:

- **Code layout & motion**: typography, grids, design tokens, vector graphics, and timeline animations live in readable code—deterministic, lintable, diffable, and editable in seconds.
- **Visual assets**: illustrations, photography, and key art come from AI image generation or licensed stock libraries. When an image tool is available, artboard invokes it directly; otherwise it outputs a bilingual prompt card so you can generate and composite seamlessly.

Entry routing and five core physical/factual guardrails live in [SKILL.md](SKILL.md).

> **New in v2.3.0 (Commercial ACG Posters × Cut-Crystal Gemstone Optics × Unified Studio)**:
> - **Cut-Crystal & Liquid-Gemstone Optical Shader** (`scripts/_gem_shader.py` + `scripts/gradient_engine.py` + `scripts/acg_color.py` OKLCH 12-token chromatic ink synthesizer): Eliminates milky `screen` whitewash with 5 physically inspired zero-blur optical modes (`opal_aurora`, `prism_facet`, `liquid_ruby`, `crystal_candy`, `cloisonne`).
> - **V10.1 Mini-Poster Calligraphic Title Engine** (`scripts/_title_v9.py` + `scripts/title_forge.py --engine v9 --layout mini_poster`): 10 commercial archetypes with 1.5× hero initials, 0.6× nested connectors, asymmetric multi-line interlocking, single tapered calligraphic swashes, `i/j` star swaps, dense-CJK stroke attenuation, and per-glyph gemstone optics.
> - **Character Truncation Pop-Out & Multi-Style Ecosystem** (`scripts/character_stage.py` + `scripts/poster_craft.py`): Magazine-cover `popout --crop-mode thigh|waist`, directional Fresnel `rim_light`, zero-AI multi-style companion `variants`, 45° beveled `gem_frame`, plus `--bokeh` backdrops, curved `<textPath>` `stamp_seal`, `rich_ribbon_bar`, and theme-aware `ornate_frame` (**92.4%** independent blind jury, **94.0%** fresh-session unseen-prompt generalization).
> - **Native Go Desktop Tray, Artboard Studio & Kiln v0.17.0**: OLE file drag-to-chat tray, 3D Quicksand & Parallax Holo cards in Material Lab, **49** open-license CJK/Latin font families, **140** scripts, and **[Kiln v0.17.0](https://github.com/GreenChennai/Kiln/releases/tag/v0.17.0)** atomic cancellable output & `--vector strict` PDF/AI export.

> **New in v2.2.9**: **Aesthetic-Inspiration Prompting** — lifted the artificial 65-line cap on `SKILL.md` (preserving `/artboard-ot` ≤ 12,288 bytes), injecting **Director's Spark** (Visual Device + One Dominant Move + anti-template instinct), 5 minimal physical/factual guardrails, de-templatized style DNA, and a **Wow-Factor Gate** in `design-review-rubric.md`; **Unified Standalone Web Frontend `Artboard Studio`** (`tools/studio/`) — pre-built Vite + React + TypeScript + `daybrush/moveable` static bundle served by pure Python stdlib (`studio_server.py`, zero runtime Node dependency) with minimalist Light/Dark editorial themes and subtle Gemini gradient accents across three views (**Miora-style Gallery / AB Compare / Region Annotations**, **Micro-Edit Canvas / Checkpoint Undo / 2× Re-render / Live SSE Agent Follow**, and **Embedded 3D Material Lab**); **Heavy-Where-It-Matters Quality Engine** — upgraded `check_gamut.py` with real LittleCMS (`PIL.ImageCms`) ICC soft-proofing & gamut masks, added `typo_shaper.py` (`fontTools` typography/OpenType shaper & line balancer) and `material_assets.py` (6 deterministic physical material generators), plus `requirements-heavy.txt`.

> **New in v2.2.8**: Task-0 baseline fixes (log cleanup, 65-line `SKILL.md`, version 2.2.9, regex version assertion in tests); **Path A Arachne integration** — `scripts/arachne_bridge.py` is a standalone pure-Python out-of-process bridge to the native 3D CLI under a strict license boundary (Artboard ACL-1.0 / Arachne GPL-3.0-only, zero GPL source copying) with graceful fallback to `scripts/three_studio.py`, `tools/material-viewer` and `references/depth-3d.md` (**VellumBench is explicitly not integrated**); **five toolchain refinements** — self-describing CLI contract (`--schema/--example/--brief`) plus MCP compact profile with 4 aggregate tools, `scripts/patch.py` optimistic-lock revision + nested-safe `data-ab-id` anchor replacement + checkpoint rollback, `procedural_svg.py` declarative `ticks/grid/array/waveform` primitives with `--spec`, review-station live SSE follow / highlight / Keep-Undo, `design_ledger.py` SET traces and `scripts/check_gamut.py` gamut/channel diagnostics; `tests/test_v223_craft_tools.py` now synthesizes deterministic Pillow fixtures so the full test suite is self-contained.

---

## Showcase

### v2.3.0 Commercial ACG Merch Posters · Cut-Crystal Optics × Mini-Poster Calligraphy × Multi-Style Interlock

Rendered end-to-end with the generalizable `acg_color.py`, `character_stage.py`, `poster_craft.py`, `_gem_shader.py`, and `title_forge.py --engine v9 --layout mini_poster` engines:

<p align="center">
  <img src="assets/readme/v25-acg-showcase.jpg" alt="artboard v2.3.0 four-style commercial ACG poster showcase" width="100%"><br>
  <sub><b>Four Commercial Aesthetic Benchmarks</b>: Ruby Salon · Electric Pop Ticket · Nocturnal Opal Prism · Sunlit Sky Embroidery (2160×2880)</sub>
</p>

<table>
  <tr>
    <td width="54%" align="center"><img src="assets/readme/v25-titles-specimen.jpg" alt="V10.1 Cut-Crystal and Liquid-Gemstone Title Specimens" width="100%"></td>
    <td width="46%" align="center"><img src="assets/readme/v25-unseen-bakery.jpg" alt="Zero-memory fresh-session unseen theme generalization: Honey Croissant Bakery" width="100%"></td>
  </tr>
  <tr>
    <td align="center"><sub><b>V10.1 Cut-Crystal &amp; Liquid-Gemstone Titles</b> · 14 specimens / 10 archetypes (Opal Aurora, Cut Sapphire, Liquid Ruby, Obsidian-Jade Cloisonne)</sub></td>
    <td align="center"><sub><b>Fresh-Session Unseen Generalization (94.0%)</b> · Honey Croissant Bakery KV (0 overflow / 0 faux bold / 0 physics alerts)</sub></td>
  </tr>
</table>

### v2.2.1 Img2Img Collaboration · Original ACG Visuals & Collectible Goods (Gemini-chan)

Using character design sheets as image-to-image references for bespoke illustrations, composed with `references/styles/acg-doujin.md` IP-native motif design & tactile borderless craft, `references/formats/acg-merch.md`, and `scripts/acg_craft.py` × [Kiln v0.16.0](https://github.com/GreenChennai/Kiln/releases):

<table>
  <tr>
    <td width="50%" align="center"><img src="assets/readme/v22-acg-kv.png" alt="Twin Star Observatory · Original Exhibition Key Visual" width="100%"></td>
    <td width="50%" align="center"><img src="assets/readme/v22-acg-doujin.png" alt="Starlight Prism Acrylic Slab & Frosted Mini-Cassette" width="100%"></td>
  </tr>
  <tr>
    <td align="center"><sub><b>Twin Star Observatory</b> · Arch Aperture + Astrolabe Orbits + Spectrum Spec (1080×1440)</sub></td>
    <td align="center"><sub><b>Starlight Prism Acrylic</b> · 12mm Optical Bevel Acrylic Slab &amp; Frosted Cassette (1080×1440)</sub></td>
  </tr>
</table>

<p align="center">
  <img src="assets/readme/v22-acg-laser-ticket.png" alt="Astral Express 1:3 Holographic Boarding Pass & 1:1 Alpha Spot Plates" width="100%"><br>
  <sub><b>Astral Express Boarding Pass</b> · 70×210mm 1:3 Holographic Laser Ticket (tear-notches &amp; 1:1 pixel-matched Red-Foil / Black-White-Ink spot plates)</sub>
</p>

<p align="center">
  <img src="assets/readme/v22-acg-badges.png" alt="Celestial Collector Backing Cards & 58mm Holographic Tinplate Badge Trio" width="100%"><br>
  <sub><b>Celestial Collector Badge Trio</b> · 58mm Double-Glitter Tinplate Badges on Die-Cut Backing Cards (monochrome pastel filigree)</sub>
</p>

### Selected Classics · Film, Print, Commercial & Social Infographics

Curated high-craft deliverables preserved from v2.0.0 across theatrical posters, duplex A4 print, campaign KVs, slide covers, and social cards:

<table>
  <tr>
    <td width="33%" align="center"><img src="docs/samples/film-longnight.jpg" alt="Long Night · Noir Film Poster" width="100%"></td>
    <td width="33%" align="center"><img src="docs/samples/movie-poster.png" alt="The Ticket Maker · Drama Key Visual" width="100%"></td>
    <td width="33%" align="center"><img src="docs/samples/ad-icedcoffee.jpg" alt="Iced Latte · F&B Campaign Poster" width="100%"></td>
  </tr>
  <tr>
    <td align="center"><sub><b>Long Night</b> · Theatrical Poster (9:16)</sub></td>
    <td align="center"><sub><b>The Ticket Maker</b> · Drama Key Art (9:16)</sub></td>
    <td align="center"><sub><b>Iced Latte</b> · Commercial Campaign (9:16)</sub></td>
  </tr>
</table>

<table>
  <tr>
    <td width="25%" align="center"><img src="docs/samples/a4-concert-front.jpg" alt="Chamber Concert · A4 Front" width="100%"></td>
    <td width="25%" align="center"><img src="docs/samples/a4-concert-back.jpg" alt="Chamber Concert · A4 Back" width="100%"></td>
    <td width="25%" align="center"><img src="docs/samples/xhs-coffee.jpg" alt="Salary Breakdown · Social Data Card" width="100%"></td>
    <td width="25%" align="center"><img src="docs/samples/xhs-morning.jpg" alt="Autumn Picnic · Social Checklist" width="100%"></td>
  </tr>
  <tr>
    <td align="center"><sub><b>City Chamber</b> · A4 Front</sub></td>
    <td align="center"><sub><b>Programme</b> · A4 Back</sub></td>
    <td align="center"><sub><b>Budget Guide</b> · Data Card</sub></td>
    <td align="center"><sub><b>Autumn Picnic</b> · Checklist</sub></td>
  </tr>
</table>

<table>
  <tr>
    <td width="50%" align="center"><img src="docs/samples/kv-memberday.jpg" alt="88 Member Day · Campaign KV" width="100%"></td>
    <td width="50%" align="center"><img src="docs/samples/slide-cover.jpg" alt="Urban Commute Atlas · Slide Cover" width="100%"></td>
  </tr>
  <tr>
    <td align="center"><sub><b>88 Member Day</b> · Campaign KV (16:9)</sub></td>
    <td align="center"><sub><b>Urban Commute Atlas</b> · Slide Cover (16:9)</sub></td>
  </tr>
</table>

---

## Highlights in v2.2

- **[Standalone Kiln v0.16 Engine](https://github.com/GreenChennai/Kiln)**: Both the browser lane and pure-Rust native raster lane now natively support `oklch`/`color-mix`, `backdrop-filter`, `clip-path` (`path()`/`shape()`), gradient `mask`, `box-shadow`, `conic-gradient`, `mix-blend-mode`, `squircle`, and CSS 3D perspective; PDF/AI defaults to `dom-v2` (min SSIM `0.978` across 11 pages).
- **[Studio Settings, Path Override & Font Manager](docs/setup.md)**: Manage every environment path (workspace, Kiln, FFmpeg, browser, Arachne), tool redirection, API secrets, and custom fonts from one Artboard Studio **Settings** page — with live SemVer/baseline validation, batch paste preview, drag-and-drop or path-based import of privately licensed `.ttf/.otf/.woff2/.ttc` fonts, and open-license font previews.
- **[Brief-to-Layout Reflow](docs/samples/v22/print/overview.png)**: `scripts/compose.py` reflows `type`, `split`, and `cover` layouts across aspect ratios into editable source projects.
- **[Deterministic Motion & Review Loop](references/video-motion.md)**: Frame-accurate `--duration` + `--sampling loop|hold` exports with shot caching, `draft/final` profiles, and the `tools/review-station` frame-by-frame review UI.
- **[Verified Atomic Delivery & Local MCP](references/export.md)**: Every export verifies encoding, dimensions, and rendered text before replacing the target; an optional [local MCP server](references/mcp-assets.md) integrates workspace workflows on demand.

---

## Architecture & Directory Layout

<p align="center">
  <img src="assets/readme/architecture-overview.png" alt="artboard v2.2 Architecture and Directory Overview" width="100%">
</p>

```text
artboard/
├── SKILL.md                     # Agent entry point: pipeline, routing table, and 10 hard rules
├── config.example.json          # Template for local tools, API keys, and proxy settings
├── requirements.txt             # Python dependencies (Playwright, Pillow, NumPy, pypdfium2, etc.)
├── references/                  # 83 on-demand design knowledge guides
│   ├── design-core.md           #   Unified aesthetic core & cross-guide rulings
│   ├── modern-css-craft.md      #   Dual-lane browser + Kiln v0.16 native CSS capability matrix
│   ├── depth-3d.md              #   Pseudo-3D, perspective, masks & export safety matrix
│   ├── vector-export.md         #   SVG / PDF / EPS / AI (dom-v2) / PPTX delivery handbook
│   ├── video-motion.md          #   Deterministic code motion, procedural SFX & loudness mastering
│   ├── map-studio.md            #   City maps, road networks, 2.5D/3D maps & map animation
│   ├── wechat-article.md        #   WeChat dual covers, inline articles & 320px narrow-screen gates
│   ├── styles/ · formats/       #   9 core styles (incl. ACG doujin/merch), 123 directions & 40+ formats
│   └── ...                      #   Typography, color, 43 effects, revision protocol, prompt reverse
├── components/                  # Component registry (TOKENS.md + 3-tier progressive INDEX)
├── scripts/                     # 140 automation scripts (full index in docs/scripts.md)
│   ├── configure.py · preflight.py · setup_kiln.py
│   ├── scaffold.py · compose.py · export.py · ai_export.py · quick_render.py
│   ├── acg_color.py · character_stage.py · poster_craft.py · title_forge.py · gradient_engine.py
│   ├── check_slop.py · check_overflow.py · check_design.py · check_motion.py
│   ├── acg_craft.py · imageops.py · gzh_cover.py · gzh_article.py · shader_fx.py
│   └── map_tiles.py · svg_map.py · render_3d_vec.py · sfx_synth.py · contact_sheet.py
├── fonts/                       # 49 open-source / commercial-free CJK & Latin font families
├── assets/                      # Offline assets (vendor, icons, illustrations, cases, map, readme)
├── vendor/shaders/              # Local WebGPU 11-effect runtime (MIT, SHA256 pinned)
├── tools/                       # review-station · material-viewer · studio (unified workbench) · asset-bridge (MV3)
├── mcp/artboard-mcp/            # Optional local workspace MCP server
├── docs/                        # setup, glossary, upstream-issues, script index & samples
└── tests/                       # 51 end-to-end delivery, motion, config & MCP tests
```

---

## Quick Start

```bash
pip install -r requirements.txt
python scripts/setup_kiln.py              # Downloads Kiln v0.17.0 from GreenChennai/Kiln Releases
python scripts/configure.py detect
python scripts/preflight.py
python scripts/export.py --source docs/samples/slop-good/clean-poster.html --output out.jpg --width 1080 --height 1440 --scale 1
```

Place `artboard/` in your agent skills directory and describe what you need in natural language (e.g., "Design a holographic anime collectible laser ticket" or "Create a duplex A4 chamber concert poster with editable AI output").

## Capabilities

| Area | Coverage |
|---|---|
| Styles & Systems | 9 core style guides (incl. ACG doujin/merch) + 123 style directions ([styles-catalog.md](references/styles-catalog.md)), DESIGN.md specs, and image prompt reverse-engineering |
| Visual Effects | 43 CSS effects ([effects.md](references/effects.md)), dual-lane modern CSS craft ([modern-css-craft.md](references/modern-css-craft.md)), and 11 WebGPU shader backdrops |
| Deliverables | 40+ formats: social, ACG merch/fanart, e-commerce, print (A4/trifold/roll-up), slides, and H5 ([material-catalog.md](references/material-catalog.md)) |
| Typography | 49 open-source / commercial-free CJK & Latin font families ([fonts/README.md](fonts/README.md)) with true-weight faux-bold guards |
| Motion & Review | Frame-deterministic code rendering, procedural SFX/mastering, and `tools/review-station` frame review |
| Vector Delivery | SVG / PDF / EPS / AI (default `dom-v2` preserving editable CID CJK text) / PPTX + reverse HTML import |
| WeChat & Maps | WeChat dual covers/articles with 320px whitelist gates; city maps, road vectors, and 3D map animations |

---

## Fonts

<p align="center">
  <img src="assets/readme/fonts-v21-specimen.png" alt="Specimen of 8 commercial-free fonts added in v2.1" width="100%">
</p>

The catalog includes **49 font families** (including Taobao Maicai, 5 Alimama families, DingTalk JinBu, Douyin MeiHao, Great Vibes, Playfair Display, Syne, Cherry Bomb One, Bungee, Press Start 2P, and Fusion Pixel 12px), downloaded on demand via `python scripts/fetch_font.py`. See [fonts/README.md](fonts/README.md) for licenses and true weights (note: Alimama Agile covers Latin and digits only).

---

## Code-Only Motion & 4K 60fps MV (`world.execute(me);`)

<p align="center">
  <img src="assets/readme/motion-demo.gif" alt="world.execute(me); 4K 60fps code-only MV highlight montage" width="76%">
</p>

<p align="center">
  <img src="assets/readme/motion-contact-sheet.png" alt="world.execute(me); 4K 60fps code-only MV six-scene storyboard" width="100%">
</p>

Both the animated clip and 6-scene storyboard above come from the real **`world.execute(me);`** pure-code MV (`3840×2160` @ 60fps, 3m32s / 12,715 frames) — **[▶ Watch the full 4K 60fps video on Bilibili (BV1bMHk6WEgR)](https://www.bilibili.com/video/BV1bMHk6WEgR)**. Animations evaluate deterministically from `t=0` (`__ab.seek`, `render(t)`, or CSS/WAAPI) with Kiln v0.16 shot caching and `draft/final` profiles. After delivery, run `tools/review-station/review_station.py` to inspect frame-by-frame, pick elements, and save structured review notes as JSON for the next agent revision pass.

```bash
python scripts/check_motion.py docs/samples/v22/scene/src/index.html
python scripts/contact_sheet.py docs/samples/v22/scene/src/index.html --out sheet.png
python scripts/export.py --source docs/samples/v22/scene/src/index.html --output film.mp4 --duration 6 --fps 25 --sampling hold
```

---

## Quality Gates & Vector Delivery

| Gate Script | What It Verifies |
|---|---|
| `check_slop.py` | Anti-AI-slop rules, 10 hard rules, CJK line-height, faux bold, `keep-all` misuse, and gradient gray zones (static) |
| `check_overflow.py` | Text clipping, safe-area violations, and element collisions |
| `check_design.py` | 8 post-render visual metrics: focal point, thumbnail readability, whitespace, alignment, scale, contrast, color, balance |
| `check_motion.py` | Motion determinism and duration contract |

```bash
python scripts/ai_export.py docs/samples/slop-good/clean-poster.html --outdir export             # SVG + PDF (default dom-v2)
python scripts/ai_export.py docs/samples/slop-good/clean-poster.html --outdir export --ai --pptx # Editable AI / PPTX
```

See [docs/setup.md](docs/setup.md) for configuration keys (precedence: env > `config.json` > auto-detect > defaults) and [docs/scripts.md](docs/scripts.md) for the full 140-script index.

---

## Assets & Copyright

- Pexels / Pixabay API assets are free for commercial use. Crawled assets receive a `版权风险-` prefix that must never be removed and triggers replacement reminders at delivery.
- Product photography must be supplied by the user; AI-generated asset licensing follows the provider's terms.

---

## Acknowledgements

### Rendering & Editing Ecosystem
- [GreenChennai/Kiln](https://github.com/GreenChennai/Kiln) · [GreenChennai/VellumBench](https://github.com/GreenChennai/VellumBench)

### Open-Source GitHub Repositories & References
- Methodology, linting & workflows: [JimLiu/baoyu-skills](https://github.com/JimLiu/baoyu-skills) · [cathrynlavery/diagram-design](https://github.com/cathrynlavery/diagram-design) · [AnxForever/stylekit](https://github.com/AnxForever/stylekit) · [nexu-io/html-anything](https://github.com/nexu-io/html-anything) · [esthersjw/esther-design-system](https://github.com/esthersjw/esther-design-system) · [ReScienceLab/super-prototyping](https://github.com/ReScienceLab/super-prototyping) · [danielgatis/rembg](https://github.com/danielgatis/rembg) · [open-design](https://github.com/open-design) · Hyperframes · [LunarXuan/image-prompt-reverse](https://github.com/LunarXuan/image-prompt-reverse) · [nutlope/hallmark](https://github.com/nutlope/hallmark) · [lemomo-ai/lemo-opuscar](https://github.com/lemomo-ai/lemo-opuscar) · [VoltAgent/awesome-design-md](https://github.com/VoltAgent/awesome-design-md) · [alchaincyf/huashu-design](https://github.com/alchaincyf/huashu-design)
- Component & visual references: [you-want/han-design](https://github.com/you-want/han-design) · [shuimo-design/shuimo-ui](https://github.com/shuimo-design/shuimo-ui) · [sebyx07/cybercore-css](https://github.com/sebyx07/cybercore-css) · [xvhuan/frostglass](https://github.com/xvhuan/frostglass) · [lumpenspace/puxel](https://github.com/lumpenspace/puxel) · [nolly-studio/cult-ui](https://github.com/nolly-studio/cult-ui) · [zhui-team/zhui](https://github.com/zhui-team/zhui) · [keinan21/gameboy-css-framework](https://github.com/keinan21/gameboy-css-framework) · [joangeldelarosa/pxlkit](https://github.com/joangeldelarosa/pxlkit) · [cjlaserna/y2k-ui-lib](https://github.com/cjlaserna/y2k-ui-lib) · [facebook/astryx](https://github.com/facebook/astryx) · [knadh/oat](https://github.com/knadh/oat) · [JassinAlSafe/NothingCN](https://github.com/JassinAlSafe/NothingCN) · [nregret/Neumorphism-UI](https://github.com/nregret/Neumorphism-UI) · [mrturck/neumorphic-react](https://github.com/mrturck/neumorphic-react) · [mianbeishiwole/Liquid-Glass-Vue](https://github.com/mianbeishiwole/Liquid-Glass-Vue) · [magicuidesign/magicui](https://github.com/magicuidesign/magicui) · [uiverse-io/galaxy](https://github.com/uiverse-io/galaxy)

### Bundled Runtimes & Open Assets
- [shader-effects-inc/shaders](https://github.com/shader-effects-inc/shaders) (MIT, directly bundled in `vendor/shaders/`) · [Apache ECharts](https://github.com/apache/echarts) · [GSAP](https://github.com/greensock/GSAP) · [MapLibre GL JS](https://github.com/maplibre/maplibre-gl-js) · [Tabler Icons](https://github.com/tabler/tabler-icons) (MIT) · [Open Doodles](https://www.opendoodles.com/) (CC0) · [Pexels](https://www.pexels.com/) · [Pixabay](https://pixabay.com/) · [OpenStreetMap](https://www.openstreetmap.org/) (ODbL)

### Open-Source & Free-for-Commercial Fonts (49 Families)
- **CJK (29)**: ZCOOL QingKe HuangYou · Ma Shan Zheng · Fusion Pixel 12px · Noto Sans CJK / Noto Serif CJK · Smiley Sans · LXGW WenKai · ZCOOL KuaiLe · MiSans · Alibaba PuHuiTi 3.0 · HarmonyOS Sans SC · Cheese Oolong Song · Chill Zhuo Kai · YaoYuanTi · NanoTikBazHei · FanMei Hei/Ming · EqHi Sans · Insomnia FangSong · YShi New Hei · Black Sugar Plum · LiYu ShouShu · Taobao Maicai · Alimama ShuHei / FangYuan VF / DongFangDaKai / Agile VF / DaoLi · DingTalk JinBu · Douyin MeiHao
- **Latin (20)**: Great Vibes · Playfair Display · Syne · Cherry Bomb One · Bungee · Press Start 2P · Pacifico · Lobster · Baloo 2 · Luckiest Guy · Roboto Flex · Shantell Sans · EB Garamond · Rozha One · Sigmar · Chewy · Ranchers · Frijole · Trochut · Miss Fajardose

---

## Changelog & License

See [CHANGELOG.md](CHANGELOG.md) for release history.

Licensed under **ACL-1.0 (Artboard Community License 1.0)** — see [LICENSE](LICENSE):
- Free to use, study, modify, and distribute; copyleft applies to copies and derivatives (including bundled projects and online services); reselling the software itself is prohibited.
- **Work created with artboard (posters, merchandise, PDFs, videos, etc.) belongs to you and may be used commercially with zero open-source obligation.**
- Bundled or referenced fonts, icons, and third-party libraries retain their original licenses.
