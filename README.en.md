<p align="center">
  <img src="assets/readme/hero-banner.png" alt="artboard v2.3.2 · Graphic Design & Motion Studio" width="100%">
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

<p align="center"><a href="README.md">简体中文</a> · <b>English</b></p>

# artboard

A graphic design and code-driven motion studio skill for AI agents. Layouts and timeline animations are authored in standard **HTML / CSS / SVG**, then exported deterministically by the standalone **[Kiln](https://github.com/GreenChennai/Kiln) v0.17.0** engine to **PNG / JPG / GIF / MP4 / SVG / PDF / EPS / AI / PPTX**.

Every commercial deliverable is split into two clean, decoupled tracks:

- **Code layout & motion**: typography, grids, OKLCH color tokens, cut-crystal display lettering, vector ornamentation, and frame-accurate animations live in readable code—deterministic, lintable, diffable, and editable in seconds.
- **Visual assets**: illustrations, photography, and key art come from AI image generation or licensed stock libraries. When an image tool is available, artboard invokes it directly; otherwise it outputs a bilingual prompt card so you can generate and composite seamlessly.

## Dual Commands: `/artboard` vs `/artboard-ot`

This repository ships two cleanly separated skill entry points so you can choose full art direction or pure deterministic tooling:

| Command | Role | Best For | What You Get |
|---|---|---|---|
| **`/artboard`** | **Full Design Studio Mode** (Art direction + deterministic engines + visual QA loop) | Posters, commercial KVs, duplex print, social infographics, ACG merch, campaign visuals, code motion / MVs | Style routing, OKLCH palette derivation, layout rhythm, aesthetic self-critique, and physical collision gates—delivering finished commercial visuals from a single user prompt |
| **`/artboard-ot`** | **Only-Tool Mode** (Zero design methodology, pure CLI contracts) | Teams with their own visual system, custom prompts, or pipelines that only need deterministic rendering, titles, cutouts, 3D, or export | Zero aesthetic or style-guide injection; exposes only deterministic CLI contracts for gemstone titles, optical gradients, character pop-out, procedural textures, QR codes, 3D rendering, and export |

---

## Showcase

### Flagship Key Visual · Official Anime Expo Poster (A4 2× Refined)

<p align="center">
  <img src="assets/readme/portfolio/expo-starlight-flagship.jpg" alt="STARLIGHT COMIC EXPO 2026 Flagship Key Visual" width="72%"><br>
  <sub><b>STARLIGHT COMIC EXPO 2026</b> · Portrait A4 Official Key Visual (2480×3508 · Cut-Crystal Dual-Tone Display × Fresnel Rim-Lit Mascot × Chamfered Prism Gate × Scannable QR Ticket Stub)<br><i>Refined &amp; exported with AI + artboard</i></sub>
</p>

### Cut-Crystal & Liquid-Gemstone Title Engine (10 Curated Large Specimens)

<p align="center">
  <img src="assets/readme/v25-titles-specimen.jpg" alt="10 curated cut-crystal and liquid-gemstone title specimens" width="100%"><br>
  <sub><b>10 Curated Gemstone &amp; Stylized Title Specimens (2-Up Large Format)</b> · Opal Aurora, Cut Sapphire Chrome, Liquid Ruby Script, Candy Crystal, Pop Cutout, 3D Retro Stripe, Neon Calligraphy, True Pixel Bitmap &amp; Vector Cross-Stitch · <i>Single-prompt output with AI + artboard</i></sub>
</p>

### Commercial ACG Key Visuals & Collectible Merch · Cut-Crystal Optics × Mini-Poster Lettering × Pop-Out Interlock

<p align="center">
  <img src="assets/readme/v25-acg-showcase.jpg" alt="artboard four-style commercial ACG poster showcase" width="100%"><br>
  <sub><b>Four Heterogeneous Commercial Aesthetics</b>: Ruby Salon · Electric Pop Ticket · Nocturnal Opal Prism · Sunlit Sky Embroidery (2160×2880) · <i>Single-prompt output with AI + artboard</i></sub>
</p>

<table>
  <tr>
    <td width="50%" align="center"><img src="assets/readme/v22-acg-kv.png" alt="Twin Star Observatory · Original Exhibition Key Visual" width="100%"></td>
    <td width="50%" align="center"><img src="assets/readme/v22-acg-doujin.png" alt="Starlight Prism Acrylic Slab & Frosted Mini-Cassette" width="100%"></td>
  </tr>
  <tr>
    <td align="center"><sub><b>Twin Star Observatory</b> · Arch Aperture + Astrolabe Orbits + Spectrum Spec (1080×1440)<br><i>Single-prompt output with AI + artboard (img2img character collab)</i></sub></td>
    <td align="center"><sub><b>Starlight Prism Acrylic</b> · 12mm Optical Bevel Acrylic Slab &amp; Frosted Cassette (1080×1440)<br><i>Single-prompt output with AI + artboard (img2img character collab)</i></sub></td>
  </tr>
</table>

<p align="center">
  <img src="assets/readme/v22-acg-laser-ticket.png" alt="Astral Express 1:3 Holographic Boarding Pass & 1:1 Alpha Spot Plates" width="100%"><br>
  <sub><b>Astral Express Boarding Pass</b> · 70×210mm 1:3 Holographic Laser Ticket (tear-notches &amp; 1:1 pixel-matched Red-Foil / Black-White-Ink spot plates) · <i>Single-prompt output with AI + artboard</i></sub>
</p>

<p align="center">
  <img src="assets/readme/v22-acg-badges.png" alt="Celestial Collector Backing Cards & 58mm Holographic Tinplate Badge Trio" width="100%"><br>
  <sub><b>Celestial Collector Badge Trio</b> · 58mm Double-Glitter Tinplate Badges on Die-Cut Backing Cards · <i>Single-prompt output with AI + artboard</i></sub>
</p>

### Commercial Multi-Format Portfolio · Film, F&B Ads, A4 Print, Hardware KV, Slides & Social Cards

All-new original briefs and assets across theatrical posters, A4 concert print, Xiaohongshu tutorials/setup cards, 16:9 hardware KVs, and Swiss keynote slides:

<table>
  <tr>
    <td width="50%" align="center"><img src="assets/readme/portfolio/film-daylight-tide.jpg" alt="DAYLIGHT TIDE · Sci-Fi Cinema Poster" width="100%"></td>
    <td width="50%" align="center"><img src="assets/readme/portfolio/ad-yuzu-spark.jpg" alt="YUZU SPARK · Specialty Cold-Brew Beverage Ad" width="100%"></td>
  </tr>
  <tr>
    <td align="center"><sub><b>DAYLIGHT TIDE</b> · Theatrical Film Poster (9:16)<br><i>Single-prompt output with AI + artboard</i></sub></td>
    <td align="center"><sub><b>YUZU SPARK</b> · Commercial Beverage Campaign (9:16)<br><i>Single-prompt output with AI + artboard</i></sub></td>
  </tr>
</table>

<table>
  <tr>
    <td width="33.3%" align="center"><img src="assets/readme/portfolio/a4-quartet-front.jpg" alt="Nocturne String Quartet · A4 Print Poster" width="100%"></td>
    <td width="33.3%" align="center"><img src="assets/readme/portfolio/social-pourover-atlas.jpg" alt="Pour-Over Coffee Tutorial · Xiaohongshu Guide" width="100%"></td>
    <td width="33.3%" align="center"><img src="assets/readme/portfolio/social-camera-setup.jpg" alt="Night Portrait 4-Step Camera Setup · Xiaohongshu Tutorial" width="100%"></td>
  </tr>
  <tr>
    <td align="center"><sub><b>Nocturne Quartet</b> · A4 Print Poster<br><i>Single-prompt output with AI + artboard</i></sub></td>
    <td align="center"><sub><b>Pour-Over Guide</b> · Social Tutorial (3:4)<br><i>Single-prompt output with AI + artboard</i></sub></td>
    <td align="center"><sub><b>Night Portrait Setup</b> · Pure-Code Tutorial (3:4)<br><i>Single-prompt output with AI + artboard (zero raster assets)</i></sub></td>
  </tr>
</table>

<table>
  <tr>
    <td width="50%" align="center"><img src="assets/readme/portfolio/kv-sonic-autumn.jpg" alt="SONIC AUTUMN 2026 · Flagship Headphone KV" width="100%"></td>
    <td width="50%" align="center"><img src="assets/readme/portfolio/slide-urban-acoustic.jpg" alt="Urban Acoustic Atlas 2026 · Pure-Code Slide Cover" width="100%"></td>
  </tr>
  <tr>
    <td align="center"><sub><b>SONIC AUTUMN 2026</b> · Flagship Audio Hardware KV (16:9)<br><i>Single-prompt output with AI + artboard</i></sub></td>
    <td align="center"><sub><b>Urban Acoustic Atlas 2026</b> · Swiss Keynote Cover (16:9)<br><i>Single-prompt output with AI + artboard (pure-code SVG chart)</i></sub></td>
  </tr>
</table>

---

## Controlled 3×3 Replicate A4 Anime Expo Benchmark (`/artboard` vs `/artboard-ot` vs No Skill)

To rule out single-run variance and measure real-world consistency and efficiency under normal user prompts, we ran a **strict 3×3 replicate benchmark** (3 independent runs per mode, all 9 posters and metrics preserved) on an original **A4 portrait Anime Expo key visual** brief (`STARLIGHT COMIC EXPO 2026`):

- **Identical normal-user prompt**: Only line 1 switches between `/artboard`, `/artboard-ot`, and "no skills". The body specifies HTML layout, A4 `2480×3508`, mood/style, copy, and 6 shared asset paths—with **zero design or layout instructions**.
- **Strict physical skill isolation**: `A1–A3` and `B1–B3` ran first, then **`artboard` and `artboard-ot` were physically removed from every local skill discovery root** and all sibling outputs cleared before running `C1–C3` (post-run JSONL audit verified `0` artboard path/tool references across all three C runs).

<details>
<summary><b>Expand Full Benchmark Brief &amp; Shared Assets: STARLIGHT COMIC EXPO 2026</b></summary>

- **Canvas**: Portrait A4 `210×297mm` (`1240×1754` logical, exported 2× at `2480×3508` PNG)
- **Style**: Luminous starlight fantasy anime expo key visual—translucent, richly layered, commercial polish and festive energy for offline venue display and online ticket launch
- **Required Copy**: `星穹幻想祭` / `STARLIGHT COMIC EXPO 2026`, `盛夏二次元全维狂欢 · 同人×声优×实景舞台×周边市集`, `2026.08.15 – 08.17（09:30–17:30）· 上海国家会展中心 4.1H / 5.2H 馆`, 3 zones (`01 创作者同人馆 420+ 摊位`, `02 幻境主舞台 Live × 声优见面会`, `03 限定周边谷子街 首发展会特供`), 3 guests (`霜月凛`, `苍井晴`, `STARLIGHT SYMPHONY`), 3 ticket tiers (`¥98 / ¥138 / ¥268 VIP`), QR URL (`https://starlight-expo.example/2026/tickets`), organizer/co-organizer credits
- **6 Shared Assets**: Hero mascot RGBA cutout, 2 chibi RGBA cutouts (lightstick & doujinshi), 2 holographic prop RGBA cutouts (star wand & cat-ear headset), venue stage photograph (JPG)

</details>

### 3-Run Mean Comparison (9 Independent Runs Total)

| Metric (3-Run Mean) | `/artboard` (A1–A3 Mean) | `/artboard-ot` (B1–B3 Mean) | No `artboard` (C1–C3 Isolated Mean) |
|---|---:|---:|---:|
| **Mean Wall-Clock Time** | `15m 46s` (best `12m 50s`) | `16m 24s` (best `12m 55s`) | `15m 11s` (best `12m 54s`) |
| **User Prompt Turns** | 1 turn (3/3) | 1 turn (3/3) | 1 turn (3/3) |
| **Mean Internal Turns / Tool Calls** | **39.0 turns** / 55.0 calls | 45.3 turns / 62.3 calls | 47.7 turns / 55.0 calls |
| **Mean Uncached Input / Output** | `290.5K` / `80.1K` | `408.4K` / `80.5K` | `193.7K` / `68.5K` |
| **Mean Total Tokens (incl. Cache)** | **`6.42M`** (lowest, `-10.1%` vs bare) | `7.59M` | `7.14M` |
| **Skill Refs / Real QR Decode** | On-demand · 3/3 QR OK | Scripts only · 3/3 QR OK | **0 leakage** · 3/3 QR OK |
| **3-Run Consistency & Verdict** | **3/3 flagship commercial finish**: luminous prismatic/gemstone display titles, dimensional star-portal framing, high-contrast warm-cream editorial decks & obsidian-gold VIP stubs across every run | **3/3 solid tool-assisted delivery**: accesses all 47 fonts & QA gates cleanly, though light/dark composition polarity varies without art direction | **System-font & contrast ceiling**: limited to Windows Noto Serif/Sans; C1 is clean at 9.53M tokens while C2/C3 fall back to flatter dark-on-dark panels and plain titles |

<details>
<summary><b>Expand Full Per-Run Breakdown (All 9 Runs: A1–A3 / B1–B3 / C1–C3)</b></summary>

| Run | Mode | Wall Time | Turns | Tool Calls | Uncached In | Output | Cache Read | Total Tokens | Skill Refs | QR OK |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|:---:|
| **A1** | `/artboard` | `17m 33s` | 53 | 73 | `545.3K` | `75.0K` | `8.24M` | `8.86M` | 40 | Pass |
| **A2** | `/artboard` | `16m 56s` | 40 | 56 | `140.1K` | `98.0K` | `6.68M` | `6.92M` | 24 | Pass |
| **A3** | `/artboard` | `12m 50s` | 24 | 36 | `186.0K` | `67.3K` | `3.23M` | `3.48M` | 15 | Pass |
| **B1** | `/artboard-ot` | `12m 55s` | 33 | 45 | `201.5K` | `68.1K` | `4.92M` | `5.19M` | 15 | Pass |
| **B2** | `/artboard-ot` | `16m 02s` | 51 | 64 | `419.2K` | `73.8K` | `7.91M` | `8.40M` | 28 | Pass |
| **B3** | `/artboard-ot` | `20m 15s` | 52 | 78 | `604.5K` | `99.5K` | `8.49M` | `9.19M` | 23 | Pass |
| **C1** | No `artboard` | `18m 28s` | 63 | 67 | `404.7K` | `79.2K` | `9.04M` | `9.53M` | 0 | Pass |
| **C2** | No `artboard` | `14m 12s` | 39 | 50 | `94.1K` | `67.2K` | `5.80M` | `5.97M` | 0 | Pass |
| **C3** | No `artboard` | `12m 54s` | 41 | 48 | `82.3K` | `59.1K` | `5.78M` | `5.92M` | 0 | Pass |

</details>

### All 9 Rendered Posters (3 Replicates per Mode)

<table>
  <tr>
    <td width="33.3%" align="center"><img src="assets/readme/benchmark/a1.jpg" alt="A1 /artboard replicate 1" width="100%"></td>
    <td width="33.3%" align="center"><img src="assets/readme/benchmark/a2.jpg" alt="A2 /artboard replicate 2" width="100%"></td>
    <td width="33.3%" align="center"><img src="assets/readme/benchmark/a3.jpg" alt="A3 /artboard replicate 3" width="100%"></td>
  </tr>
  <tr>
    <td align="center"><sub><b>A1 · `/artboard`</b> (17m 33s · 8.86M tok)<br><i>Single-prompt output with AI + artboard</i></sub></td>
    <td align="center"><sub><b>A2 · `/artboard`</b> (16m 56s · 6.92M tok)<br><i>Single-prompt output with AI + artboard</i></sub></td>
    <td align="center"><sub><b>A3 · `/artboard`</b> (12m 50s · 3.48M tok)<br><i>Single-prompt output with AI + artboard</i></sub></td>
  </tr>
  <tr>
    <td width="33.3%" align="center"><img src="assets/readme/benchmark/b1.jpg" alt="B1 /artboard-ot replicate 1" width="100%"></td>
    <td width="33.3%" align="center"><img src="assets/readme/benchmark/b2.jpg" alt="B2 /artboard-ot replicate 2" width="100%"></td>
    <td width="33.3%" align="center"><img src="assets/readme/benchmark/b3.jpg" alt="B3 /artboard-ot replicate 3" width="100%"></td>
  </tr>
  <tr>
    <td align="center"><sub><b>B1 · `/artboard-ot`</b> (12m 55s · 5.19M tok)<br><i>Single-prompt output with AI + artboard-ot</i></sub></td>
    <td align="center"><sub><b>B2 · `/artboard-ot`</b> (16m 02s · 8.40M tok)<br><i>Single-prompt output with AI + artboard-ot</i></sub></td>
    <td align="center"><sub><b>B3 · `/artboard-ot`</b> (20m 15s · 9.19M tok)<br><i>Single-prompt output with AI + artboard-ot</i></sub></td>
  </tr>
  <tr>
    <td width="33.3%" align="center"><img src="assets/readme/benchmark/c1.jpg" alt="C1 isolated baseline replicate 1" width="100%"></td>
    <td width="33.3%" align="center"><img src="assets/readme/benchmark/c2.jpg" alt="C2 isolated baseline replicate 2" width="100%"></td>
    <td width="33.3%" align="center"><img src="assets/readme/benchmark/c3.jpg" alt="C3 isolated baseline replicate 3" width="100%"></td>
  </tr>
  <tr>
    <td align="center"><sub><b>C1 · No `artboard`</b> (18m 28s · 9.53M tok)<br><i>Physically isolated vanilla baseline</i></sub></td>
    <td align="center"><sub><b>C2 · No `artboard`</b> (14m 12s · 5.97M tok)<br><i>Physically isolated vanilla baseline</i></sub></td>
    <td align="center"><sub><b>C3 · No `artboard`</b> (12m 54s · 5.92M tok)<br><i>Physically isolated vanilla baseline</i></sub></td>
  </tr>
</table>

<p align="center"><sub>Note: All 9 controlled runs used <b>DeepSeek V4.1 Flash 1214</b> with identical normal-user prompts and 6 shared assets, completing autonomously from a single prompt; all local artboard skill folders were physically removed prior to C1–C3.</sub></p>

---

## Quick Start & Complete First-Time Setup

### Option 1: One-Shot AI Agent Installation (Recommended)

After placing `artboard/` in your agent skills directory, paste the prompt below to your AI Agent so it installs **all Python libraries + Kiln v0.17.0 + all 47 open-license fonts + the Desktop Artboard Studio shortcut** in one pass:

> Please complete a full first-time installation of the `artboard` skill at `<your-artboard-path>`:
> 1. Run `python -m pip install -r requirements.txt` to install all Python dependencies;
> 2. Run `python scripts/setup_kiln.py` to download and verify Kiln v0.17.0;
> 3. Run `python scripts/fetch_font.py --all` to download all 47 open-license CJK & Latin font families;
> 4. Run `python scripts/configure.py detect` to auto-detect local tool paths;
> 5. Run `python scripts/preflight.py` for full environment verification and confirm the **Artboard Studio** shortcut was created on my Desktop (let me know if `ffmpeg` or a Chromium browser needs to be installed).

### Option 2: Manual CLI Setup

```bash
python -m pip install -r requirements.txt
python scripts/setup_kiln.py              # Downloads & verifies Kiln v0.17.0 from GreenChennai/Kiln Releases
python scripts/fetch_font.py --all        # Downloads all 47 open-license CJK & Latin font families
python scripts/configure.py detect        # Detects workspace, Kiln, Chromium browser, and FFmpeg
python scripts/preflight.py               # Verifies environment + creates Desktop "Artboard Studio" shortcut
```

Verify single-image export:

```bash
python scripts/export.py --source docs/samples/slop-good/clean-poster.html --output out.jpg --width 1080 --height 1440 --scale 1
```

Once installed, describe what you need in natural language (e.g., "Design a holographic anime collectible laser ticket" or "Create a duplex A4 chamber concert poster with editable AI output"), or double-click the **Artboard Studio** Desktop shortcut to open the Gallery, Micro-Edit Canvas, 3D Material Lab, and **Settings / Font Manager**. See [docs/setup.md](docs/setup.md) for full configuration details.

---

## Architecture & Directory Layout

<p align="center">
  <img src="assets/readme/architecture-overview.png" alt="artboard v2.3.2 Architecture and Directory Overview" width="100%">
</p>

```text
artboard/
├── SKILL.md                     # /artboard full studio entry: routing, creative spark & physical guardrails
├── skills/artboard-ot/SKILL.md  # /artboard-ot pure tool entry (zero design methodology, CLI contracts only)
├── config.example.json          # Template for local tools, API keys, and proxy settings
├── requirements.txt             # Python dependencies (Playwright, Pillow, NumPy, OpenCV, fontTools, etc.)
├── references/                  # On-demand design knowledge guides (styles, formats, effects, vector, motion)
│   ├── design-core.md           #   Unified aesthetic core & cross-guide rulings
│   ├── modern-css-craft.md      #   Dual-lane browser + Kiln native CSS capability matrix
│   ├── depth-3d.md              #   Three.js 3D, pseudo-3D, perspective, masks & export safety matrix
│   ├── vector-export.md         #   SVG / PDF / EPS / AI (dom-v2) / PPTX delivery handbook
│   ├── video-motion.md          #   Deterministic code motion, procedural SFX & loudness mastering
│   ├── map-studio.md            #   City maps, road networks, 2.5D/3D maps & map animation
│   ├── wechat-article.md        #   WeChat seamless dual covers, inline articles & 320px narrow-screen gates
│   └── styles/ · formats/       #   9 core styles (incl. ACG doujin/merch), 52 directions & 40+ formats
├── scripts/                     # 139 automation scripts (full index in docs/scripts.md)
│   ├── configure.py · preflight.py · setup_kiln.py · fetch_font.py
│   ├── context_engine.py · scaffold.py · compose.py · quick_render.py · export.py · ai_export.py
│   ├── acg_color.py · gradient_engine.py · title_forge.py · character_stage.py · poster_craft.py
│   ├── acg_craft.py · procedural_fx.py · glyph_art.py · material_assets.py · three_studio.py
│   ├── check_slop.py · check_overflow.py · check_design.py · check_gamut.py · check_motion.py
│   └── gzh_cover.py · gzh_article.py · svg_painter.py · map_tiles.py · sfx_synth.py
├── fonts/                       # 47 open-source / commercial-free CJK & Latin font families
├── assets/                      # Offline assets (vendor, icons, illustrations, cases, map, readme)
├── vendor/                      # Offline runtimes (Three.js 0.187.0 + WebGPU 11-effect shaders, MIT)
├── tools/                       # studio (unified workbench & tray) · review-station · material-viewer · asset-bridge
├── mcp/artboard-mcp/            # Optional local workspace MCP server (full & compact 4-tool profiles)
└── docs/                        # Clean curated documentation hub (see docs/README.md)
```

---

## Capabilities

| Area | Coverage |
|---|---|
| Styles & Systems | 9 core style guides (incl. ACG doujin/merch) + 52 style directions ([styles-catalog.md](references/styles-catalog.md)), dynamic 52-style × 12-mood routing, DESIGN.md specs & prompt reverse-engineering |
| Optical Shading & Lettering | OKLCH 12-token chromatic ink palettes, 6 cut-crystal/liquid-gemstone shaders, 8-space perceptual gradients & 10 mini-poster stylized title archetypes |
| Visual Effects & 3D | 43 CSS effects ([effects.md](references/effects.md)), dual-lane modern CSS craft ([modern-css-craft.md](references/modern-css-craft.md)), 11 WebGPU shaders, 6 procedural material generators & offline Three.js 3D studio |
| Deliverables | 40+ formats: social, commercial posters, ACG merch/fanart, e-commerce, print (A4/trifold/roll-up), slides & H5 ([material-catalog.md](references/material-catalog.md)) |
| Typography | 47 open-source / commercial-free CJK & Latin font families ([fonts/README.md](fonts/README.md)) with `fetch_font.py --all` & true-weight faux-bold guards |
| Motion & Review | Frame-deterministic code rendering, procedural SFX/mastering, `Artboard Studio` & `tools/review-station` frame review |
| Vector Delivery | SVG / PDF / EPS / AI (default `dom-v2` preserving editable CID CJK text) / PPTX + reverse HTML import & pure-SVG brushstroke painting |
| WeChat & Maps | Seamless 1600×478 WeChat dual covers/articles with 320px whitelist gates; city maps, road vectors & 3D map animations |

---

## Fonts

<p align="center">
  <img src="assets/readme/fonts-v21-specimen.png" alt="Commercial-free font specimens" width="100%"><br>
  <sub><b>Open-Source &amp; Free-for-Commercial Font Specimens</b> · <i>Generated automatically with AI + artboard</i></sub>
</p>

The catalog includes **47 font families** (including Taobao Maicai, 5 Alimama families, DingTalk JinBu, Douyin MeiHao, Noto CJK, Smiley Sans, LXGW WenKai, Great Vibes, EB Garamond, Roboto Flex, Cherry Bomb One, Bungee, Press Start 2P, and Fusion Pixel 12px), downloaded all at once via `python scripts/fetch_font.py --all`. See [fonts/README.md](fonts/README.md) for licenses and true weights (note: Alimama Agile covers Latin and digits only). Private or commercially licensed fonts can be imported via drag-and-drop in **Artboard Studio → Settings → Font Manager** (stored under gitignored `fonts/user-custom/`).

---

## Code-Only Motion & 4K 60fps MV (`world.execute(me);`)

<p align="center">
  <img src="assets/readme/motion-demo.gif" alt="world.execute(me); 4K 60fps code-only MV highlight montage" width="76%"><br>
  <sub><b>world.execute(me); Highlight Clip</b> · <i>Deterministic pure-code timeline render with AI + artboard</i></sub>
</p>

<p align="center">
  <img src="assets/readme/motion-contact-sheet.png" alt="world.execute(me); 4K 60fps code-only MV six-scene storyboard" width="100%"><br>
  <sub><b>Six-Scene Storyboard Contact Sheet</b> · <i>Extracted from the 4K 60fps pure-code MV rendered with AI + artboard</i></sub>
</p>

Both the animated clip and 6-scene storyboard above come from the real **`world.execute(me);`** pure-code MV (`3840×2160` @ 60fps, 3m32s / 12,715 frames) — **[▶ Watch the full 4K 60fps video on Bilibili (BV1bMHk6WEgR)](https://www.bilibili.com/video/BV1bMHk6WEgR)**. Animations evaluate deterministically from `t=0` (`__ab.seek`, `render(t)`, or CSS/WAAPI) with Kiln shot caching and `draft/final` profiles. After delivery, run `tools/review-station/review_station.py` to inspect frame-by-frame, pick elements, and save structured review notes as JSON for the next agent revision pass.

```bash
python scripts/check_motion.py docs/samples/v22/scene/src/index.html
python scripts/contact_sheet.py docs/samples/v22/scene/src/index.html --out sheet.png
python scripts/export.py --source docs/samples/v22/scene/src/index.html --output film.mp4 --duration 6 --fps 25 --sampling hold
```

---

## Quality Gates & Vector Delivery

| Gate Script | What It Verifies |
|---|---|
| `quick_render.py` | 2× HiDPI export + same-pass DOM overflow, broken images, fonts, faux bold, orphan risks & physical collision alerts |
| `check_slop.py` | Anti-AI-slop rules, CJK line-height, faux bold, `keep-all` misuse & gradient gray zones (static) |
| `check_overflow.py` | Text clipping, safe-area violations & element collisions |
| `check_design.py` | 8 post-render visual metrics: focal point, thumbnail readability, whitespace, alignment, scale, contrast, color, balance |
| `check_gamut.py` | Real LittleCMS ICC profile parsing, CMYK soft-proofing & out-of-gamut mask |
| `check_motion.py` | Motion determinism & duration contract |

```bash
python scripts/ai_export.py docs/samples/slop-good/clean-poster.html --outdir export             # SVG + PDF (default dom-v2)
python scripts/ai_export.py docs/samples/slop-good/clean-poster.html --outdir export --ai --pptx # Editable AI / PPTX
```

See [docs/README.md](docs/README.md) and [docs/setup.md](docs/setup.md) for documentation and configuration keys (precedence: env > `config.json` > auto-detect > defaults), and [docs/scripts.md](docs/scripts.md) for the full 139-script index.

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
- [shader-effects-inc/shaders](https://github.com/shader-effects-inc/shaders) (MIT, bundled in `vendor/shaders/`) · [Three.js](https://threejs.org/) (MIT, 0.187.0 bundled in `vendor/three/`) · [Apache ECharts](https://github.com/apache/echarts) · [GSAP](https://github.com/greensock/GSAP) · [MapLibre GL JS](https://github.com/maplibre/maplibre-gl-js) · [Tabler Icons](https://github.com/tabler/tabler-icons) (MIT) · [Open Doodles](https://www.opendoodles.com/) (CC0) · [Pexels](https://www.pexels.com/) · [Pixabay](https://pixabay.com/) · [OpenStreetMap](https://www.openstreetmap.org/) (ODbL)

### Open-Source & Free-for-Commercial Fonts (47 Families)
- **CJK (29)**: ZCOOL QingKe HuangYou · Ma Shan Zheng · Fusion Pixel 12px · Noto Sans CJK / Noto Serif CJK · Smiley Sans · LXGW WenKai · ZCOOL KuaiLe · MiSans · Alibaba PuHuiTi 3.0 · HarmonyOS Sans SC · Cheese Oolong Song · Chill Zhuo Kai · YaoYuanTi · NanoTikBazHei · FanMei Hei/Ming · EqHi Sans · Insomnia FangSong · YShi New Hei · Black Sugar Plum · LiYu ShouShu · Taobao Maicai · Alimama ShuHei / FangYuan VF / DongFangDaKai / Agile VF / DaoLi · DingTalk JinBu · Douyin MeiHao
- **Latin (18)**: Great Vibes · Cherry Bomb One · Bungee · Press Start 2P · Pacifico · Lobster · Baloo 2 · Luckiest Guy · Roboto Flex · Shantell Sans · EB Garamond · Rozha One · Sigmar · Chewy · Ranchers · Frijole · Trochut · Miss Fajardose

---

## Changelog & License

See [CHANGELOG.md](CHANGELOG.md) for release history.

Licensed under **ACL-1.0 (Artboard Community License 1.0)** — see [LICENSE](LICENSE):
- Free to use, study, modify, and distribute; copyleft applies to copies and derivatives (including bundled projects and online services); reselling the software itself is prohibited.
- **Work created with artboard (posters, merchandise, PDFs, videos, etc.) belongs to you and may be used commercially with zero open-source obligation.**
- Bundled or referenced fonts, icons, and third-party libraries retain their original licenses.
