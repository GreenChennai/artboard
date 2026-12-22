#!/usr/bin/env python3
"""Artboard V2.3.1 V2-TOOLS verification suite.

Covers:
  - 6 open-license fonts (OFL 1.1 / Apache 2.0) in fonts/ with LICENSE + download.json
  - taobao-maicai / douyin-sans metadata corrections (name table / OS/2 weight)
  - title_forge.py v2: 6 styles, outline vs material decoupling, word/theme swaps,
    legacy CLI/API compatibility, missing-glyph reporting
  - vector_ornaments.py v2: flowing_ribbon layers/controls, lace variants, gingham
    stage patterns, motif_cluster seed/protect_rects/data-ab-id, process layers,
    legacy CLI/API compatibility
"""
from __future__ import annotations

import json
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

NEW_FONTS = {
    "zcool-qingke-huangyou": {
        "file": "ZCOOLQingKeHuangYou-Regular.ttf", "license_file": "OFL.txt", "license": "SIL OFL 1.1",
        "family": "ZCOOL QingKe HuangYou", "cjk": True,
    },
    "ma-shan-zheng": {
        "file": "MaShanZheng-Regular.ttf", "license_file": "OFL.txt", "license": "SIL OFL 1.1",
        "family": "Ma Shan Zheng", "cjk": True,
    },
    "english-pacifico": {
        "file": "Pacifico-Regular.ttf", "license_file": "OFL.txt", "license": "SIL OFL 1.1",
        "family": "Pacifico", "cjk": False,
    },
    "english-lobster": {
        "file": "Lobster-Regular.ttf", "license_file": "OFL.txt", "license": "SIL OFL 1.1",
        "family": "Lobster", "cjk": False,
    },
    "english-baloo-2": {
        "file": "Baloo2[wght].ttf", "license_file": "OFL.txt", "license": "SIL OFL 1.1",
        "family": "Baloo 2", "cjk": False, "axes": ("wght", 400.0, 800.0),
    },
    "english-luckiest-guy": {
        "file": "LuckiestGuy-Regular.ttf", "license_file": "LICENSE.txt", "license": "Apache 2.0",
        "family": "Luckiest Guy", "cjk": False,
    },
}


def _gb2312_level1() -> list:
    chars = []
    for hi in range(0xB0, 0xD8):
        for lo in range(0xA1, 0xFF):
            try:
                chars.append(bytes([hi, lo]).decode("gb2312"))
            except UnicodeDecodeError:
                pass
    return chars


class TestFontsV231(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.download = json.loads((ROOT / "fonts" / "download.json").read_text(encoding="utf-8"))

    def test_new_fonts_present_with_license_and_manifest(self):
        from fontTools.ttLib import TTFont
        for slug, spec in NEW_FONTS.items():
            with self.subTest(slug=slug):
                d = ROOT / "fonts" / slug
                fp = d / spec["file"]
                self.assertTrue(fp.is_file(), f"missing font file {fp}")
                self.assertGreater(fp.stat().st_size, 50_000)
                lic = d / spec["license_file"]
                self.assertTrue(lic.is_file(), f"missing license {lic}")
                ltxt = lic.read_text(encoding="utf-8", errors="ignore")
                if spec["license"].startswith("SIL OFL"):
                    self.assertIn("SIL OPEN FONT LICENSE", ltxt.upper())
                    self.assertIn("Version 1.1", ltxt)
                else:
                    self.assertIn("Apache License", ltxt)
                    self.assertIn("Version 2.0", ltxt)
                entry = self.download.get(slug)
                self.assertIsInstance(entry, dict, f"{slug} missing from download.json")
                self.assertTrue(entry.get("in_repo"))
                self.assertEqual(entry.get("license"), spec["license"])
                self.assertEqual(entry.get("files"), [spec["file"]])
                self.assertEqual(entry.get("license_file"), spec["license_file"])
                self.assertIn("license_url", entry)
                tt = TTFont(str(fp), lazy=True)
                fam = tt["name"].getDebugName(16) or tt["name"].getDebugName(1)
                self.assertEqual(fam, spec["family"])
                self.assertEqual(tt["OS/2"].usWeightClass, 400)
                cmap = tt.getBestCmap() or {}
                if spec["cjk"]:
                    missing = [c for c in _gb2312_level1() if ord(c) not in cmap]
                    self.assertEqual(missing, [], f"{slug} missing GB2312 L1 chars: {missing[:10]}")
                else:
                    missing = [c for c in range(0x20, 0x7F) if c not in cmap]
                    self.assertEqual(missing, [])
                if "axes" in spec:
                    tag, lo, hi = spec["axes"]
                    axis = next(a for a in tt["fvar"].axes if a.axisTag == tag)
                    self.assertEqual((axis.minValue, axis.maxValue), (lo, hi))

    def test_taobao_and_douyin_metadata_corrections(self):
        from fontTools.ttLib import TTFont
        tb = self.download["taobao-maicai"]
        self.assertEqual(tb.get("os2_weight"), 400)
        self.assertEqual(tb.get("postscript_name"), "TBMCYXT")
        self.assertIn("TBMCYXT", tb.get("meta_note", ""))
        dy = self.download["douyin-sans"]
        self.assertEqual(dy.get("os2_weight"), 400)
        self.assertIn("400", dy.get("meta_note", ""))
        self.assertIn("伪粗体", dy.get("meta_note", ""))
        tb_intro = (ROOT / "fonts" / "taobao-maicai" / "INTRO.md").read_text(encoding="utf-8")
        self.assertIn("TBMCYXT", tb_intro)
        self.assertIn("@font-face", tb_intro)
        dy_intro = (ROOT / "fonts" / "douyin-sans" / "INTRO.md").read_text(encoding="utf-8")
        self.assertIn("OS/2", dy_intro)
        self.assertIn("400", dy_intro)
        f_tb = TTFont(str(ROOT / "fonts" / "taobao-maicai" / "TaoBaoMaiCaiTi-Regular.ttf"), lazy=True)
        self.assertIsNone(f_tb["name"].getDebugName(1))
        self.assertEqual(f_tb["name"].getDebugName(6), "TBMCYXT")
        f_dy = TTFont(str(ROOT / "fonts" / "douyin-sans" / "DouyinSansBold.ttf"), lazy=True)
        self.assertEqual(f_dy["OS/2"].usWeightClass, 400)


class TestTitleForgeV2(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import title_forge
        cls.tf = title_forge
        cls.styles = ["sticker_script", "bubble_candy", "block_checker",
                      "chrome_sport", "retro_extrude", "pixel_bitmap"]

    def test_all_styles_registered_with_legacy(self):
        for s in self.styles:
            self.assertIn(s, self.tf.BUILDERS)
        for s in ("staggered_kinetic", "arc_ribbon", "split_slice", "chrome_bevel", "vertical_jp_stack"):
            self.assertIn(s, self.tf.BUILDERS)

    def test_outline_is_monochrome_and_structurally_distinct(self):
        outlines = {}
        for st in self.styles:
            svg, meta = self.tf.generate_title_art(
                text="樱桃茶会", subtitle="CHERRY TEA PARTY", style=st, mode="outline",
                width=900, height=260, uid=f"o_{st}")
            self.assertEqual(meta["mode"], "outline")
            self.assertIn('data-mode="outline"', svg)
            self.assertIn(f'data-style="{st}"', svg)
            self.assertNotIn("Gradient", svg)
            self.assertNotIn("<pattern", svg)
            self.assertNotIn("<filter", svg)
            self.assertNotIn("<text", svg, f"{st} outline must not contain subtitle text")
            colors = set(re.findall(r'(?:fill|stroke)="(#[0-9A-Fa-f]{3,6})"', svg))
            self.assertTrue(colors <= {"#FFFFFF", "#111111"}, f"{st} outline colors: {colors}")
            self.assertLess(len(svg), 120000)
            outlines[st] = svg
        self.assertEqual(len(set(outlines.values())), len(self.styles))
        self.assertIn("skewX(-12.00)", outlines["chrome_sport"])
        self.assertIn("translate(", outlines["retro_extrude"])
        self.assertIn("cut_top", outlines["block_checker"])
        self.assertIn("<rect", outlines["pixel_bitmap"])
        self.assertIn("stroke-width=", outlines["bubble_candy"])

    def test_material_has_layers_and_editable_char_groups(self):
        for st in self.styles:
            svg, meta = self.tf.generate_title_art(
                text="樱桃茶会", subtitle="CHERRY TEA PARTY · NO.07", style=st, mode="material",
                width=900, height=260, uid=f"m_{st}")
            self.assertEqual(meta["mode"], "material")
            self.assertEqual(meta["missing"], [])
            self.assertIn("<svg", svg)
            self.assertIn('data-editable="paths"', svg)
            self.assertIn("data-layer=\"fill\"", svg)
            self.assertIn('data-char="樱"', svg)
            self.assertIn("CHERRY TEA PARTY", svg)
            has_paint = any(tok in svg for tok in ("Gradient", "<pattern", "url(#"))
            if st != "pixel_bitmap":
                self.assertTrue(has_paint, f"{st} material lacks paint/pattern defs")
            else:
                self.assertIn('fill="#', svg)
            if st == "pixel_bitmap":
                self.assertIn('data-editable="paths"', svg)
            else:
                self.assertTrue(meta.get("fonts"), st)
                self.assertGreater(meta.get("items", 0), 0)

    def test_word_and_theme_swaps_not_hardcoded(self):
        swaps = [
            ("樱桃茶会", "CHERRY TEA PARTY", "cherry_tea"),
            ("星夜观测站", "ASTRAL NIGHT", "astral_night"),
            ("青柠汽水节", "CITRUS POP", "citrus_pop"),
        ]
        for st in self.styles:
            outs = []
            for txt, sub, theme in swaps:
                svg, meta = self.tf.generate_title_art(
                    text=txt, subtitle=sub, style=st, theme=theme, mode="material",
                    width=900, height=260, uid=f"swap_{st}_{theme}")
                self.assertEqual(meta["missing"], [])
                self.assertIn(f'data-text="{txt}"', svg)
                self.assertIn(f'data-char="{txt[0]}"', svg)
                self.assertNotIn('data-char="樱"', svg if txt != "樱桃茶会" else "")
                self.assertIn(sub, svg)
                outs.append(svg)
            self.assertEqual(len(set(outs)), 3, f"{st} swap themes should produce distinct art")
        # Latin main lines
        for st in self.styles:
            svg, meta = self.tf.generate_title_art(
                text="Golden Hour", subtitle="樱桃茶会 · CHERRY TEA", style=st,
                mode="material", width=900, height=260, uid=f"en_{st}")
            self.assertEqual(meta["missing"], [])
            self.assertIn('data-text="Golden Hour"', svg)
            self.assertIn("樱桃茶会", svg)
            if st != "pixel_bitmap":
                self.assertTrue(all("pacifico" in f or "baloo" in f or "luckiest" in f or
                                    "roboto" in f or "ranchers" in f for f in meta["fonts"]), meta["fonts"])

    def test_seed_determinism(self):
        a = self.tf.generate_title_svg(text="樱桃茶会", style="sticker_script", seed=3, uid="sd")
        b = self.tf.generate_title_svg(text="樱桃茶会", style="sticker_script", seed=3, uid="sd")
        c = self.tf.generate_title_svg(text="樱桃茶会", style="sticker_script", seed=4, uid="sd")
        self.assertEqual(a, b)
        self.assertNotEqual(a, c)

    def test_missing_glyph_reported_and_cjk_fallback(self):
        svg, meta = self.tf.generate_title_art(text="樱桃🌙", style="sticker_script", mode="outline",
                                               width=900, height=260, uid="mg")
        self.assertIn("🌙", meta["missing"])
        self.assertIn('data-missing="🌙"', svg)
        svg2, meta2 = self.tf.generate_title_art(text="樱桃茶会", style="sticker_script",
                                                 font_slug="english-pacifico", width=900, height=260)
        self.assertEqual(meta2["missing"], [])
        self.assertIn("ma-shan-zheng", meta2["fonts"])

    def test_legacy_api_and_cli_backcompat(self):
        for st in ("staggered_kinetic", "arc_ribbon", "split_slice", "chrome_bevel", "vertical_jp_stack"):
            svg = self.tf.generate_title_svg(text="星轨漫游", style=st, subtitle="GEMINI AURORA", theme="gemini_aurora")
            self.assertIn("<svg", svg)
            self.assertIn("</svg>", svg)
        with tempfile.TemporaryDirectory() as tmp:
            out1 = Path(tmp) / "old.svg"
            p1 = subprocess.run([sys.executable, str(ROOT / "scripts" / "title_forge.py"), "--text", "星轨漫游",
                                 "--style", "chrome_bevel", "--out", str(out1)], capture_output=True, text=True,
                                encoding="utf-8", check=False)
            self.assertEqual(p1.returncode, 0, p1.stderr)
            self.assertTrue(out1.is_file())
            out2 = Path(tmp) / "new.svg"
            p2 = subprocess.run([sys.executable, str(ROOT / "scripts" / "title_forge.py"), "--text", "青柠汽水节",
                                 "--style", "bubble_candy", "--theme", "citrus_pop", "--mode", "outline",
                                 "--subtitle", "CITRUS POP", "--width", "900", "--height", "260",
                                 "--out", str(out2)], capture_output=True, text=True, encoding="utf-8", check=False)
            self.assertEqual(p2.returncode, 0, p2.stderr)
            payload = json.loads(p2.stdout.strip().splitlines()[-1])
            self.assertTrue(payload["ok"])
            self.assertEqual(payload["mode"], "outline")
            self.assertIn('data-mode="outline"', out2.read_text(encoding="utf-8"))
            p3 = subprocess.run([sys.executable, str(ROOT / "scripts" / "title_forge.py"), "--list-presets"],
                                capture_output=True, text=True, encoding="utf-8", check=False)
            self.assertEqual(p3.returncode, 0)
            presets = json.loads(p3.stdout)
            self.assertTrue(set(self.styles) <= set(presets["v2_styles"]))


def _parse_bboxes(svg: str) -> list:
    out = []
    for m in re.finditer(r'<g data-ab-id="[^"]+" data-motif="([^"]+)" data-bbox="([^"]+)"', svg):
        nums = [float(x) for x in m.group(2).split(",")]
        out.append((m.group(1), nums))
    return out


def _overlap(a, b, margin=0.0) -> bool:
    return not (a[0] + a[2] + margin <= b[0] or b[0] + b[2] + margin <= a[0] or
                a[1] + a[3] + margin <= b[1] or b[1] + b[3] + margin <= a[1])


class TestVectorOrnamentsV2(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import vector_ornaments
        cls.vo = vector_ornaments
        cls.v2 = ["flowing_ribbon", "lace_scallop_frame", "gingham_checker_stage",
                  "motif_cluster", "print_process_layers"]

    def test_legacy_kinds_and_registry(self):
        for k in ("holo_mesh", "hud_frame", "sparkle_cluster", "checker_ribbon",
                  "ticket_diecut", "diamond_crest"):
            svg = self.vo.generate_ornament_svg(kind=k, theme="cyber_aqua", label="SPEC // 0230")
            self.assertIn("<svg", svg)
            self.assertIn("</svg>", svg)
        for k in self.v2:
            self.assertIn(k, self.vo.BUILDERS)
            svg = self.vo.generate_ornament_svg(kind=k, theme="cherry_tea", width=800, height=420)
            self.assertIn("<svg", svg)
            self.assertIn(f'data-ornament="{k}"', svg)

    def test_flowing_ribbon_layers_bow_and_controls(self):
        back = self.vo.generate_ornament_svg("flowing_ribbon", "cherry_tea", layer="back", uid="rb")
        front = self.vo.generate_ornament_svg("flowing_ribbon", "cherry_tea", layer="front", uid="rf")
        both = self.vo.generate_ornament_svg("flowing_ribbon", "cherry_tea", layer="both", uid="rboth")
        self.assertIn('id="rb_back_layer"', back)
        self.assertNotIn("front_layer", back)
        self.assertIn('id="rf_front_layer"', front)
        self.assertNotIn("back_layer", front)
        self.assertIn('id="rboth_back_layer"', both)
        self.assertIn('id="rboth_front_layer"', both)
        self.assertLess(both.index("rboth_back_layer"), both.index("rboth_front_layer"))
        self.assertIn('data-part="bow"', both)
        self.assertIn("-->", both)
        custom = self.vo.generate_ornament_svg(
            "flowing_ribbon", "cherry_tea", layer="both", uid="rc",
            controls=[(40, 320), (300, 60), (520, 340), (760, 90)], split_t=0.5, bow_t=0.2)
        self.assertNotEqual(custom, both)
        self.assertIn('data-controls="40.0,320.0;300.0,60.0', custom)
        self.assertIn('data-split-t="0.500"', custom)

    def test_lace_scallop_variants(self):
        outs = {}
        for v in ("lace", "stamp", "sticker"):
            svg = self.vo.generate_ornament_svg("lace_scallop_frame", "cherry_tea",
                                                variant=v, width=800, height=420, uid=f"lc_{v}")
            self.assertIn(f'data-variant="{v}"', svg)
            self.assertIn("data-ab-id=", svg)
            outs[v] = svg
        self.assertEqual(len(set(outs.values())), 3)
        self.assertIn("<mask", outs["lace"])
        self.assertIn('stroke-dasharray', outs["lace"])
        self.assertIn("<mask", outs["stamp"])
        self.assertIn("#FFFFFF", outs["sticker"])

    def test_gingham_stage_patterns_and_fade(self):
        outs = {}
        for v in ("gingham", "checker", "dots", "perspective_grid"):
            svg = self.vo.generate_ornament_svg("gingham_checker_stage", "cherry_tea",
                                                variant=v, width=800, height=420, uid=f"gs_{v}")
            self.assertIn(f'data-variant="{v}"', svg)
            self.assertIn("<pattern", svg)
            self.assertIn("<mask", svg)
            self.assertIn("data-fade=", svg)
            outs[v] = svg
        self.assertEqual(len(set(outs.values())), 4)
        self.assertIn("skewX(-26)", outs["perspective_grid"])
        self.assertIn("stop-opacity", outs["gingham"])

    def test_motif_cluster_seed_determinism_and_editable_groups(self):
        a = self.vo.generate_ornament_svg("motif_cluster", "cherry_tea", variant="cherry_tea",
                                          seed=11, count=10, uid="mc")
        b = self.vo.generate_ornament_svg("motif_cluster", "cherry_tea", variant="cherry_tea",
                                          seed=11, count=10, uid="mc")
        c = self.vo.generate_ornament_svg("motif_cluster", "cherry_tea", variant="cherry_tea",
                                          seed=12, count=10, uid="mc")
        self.assertEqual(a, b)
        self.assertNotEqual(a, c)
        ids = re.findall(r'data-ab-id="([^"]+)"', a)
        motif_ids = [i for i in ids if i.startswith("mc_motif_")]
        self.assertTrue(len(motif_ids) >= 5)
        self.assertTrue(all(re.match(r"mc_motif_\d+_[a-z_]+$", i) for i in motif_ids))
        for variant, theme in (("astral", "astral_night"), ("citrus", "citrus_pop")):
            svg = self.vo.generate_ornament_svg("motif_cluster", theme, variant=variant, seed=5, count=8, uid="mv")
            self.assertIn(f'data-variant="{variant}"', svg)
            self.assertGreater(len(_parse_bboxes(svg)), 0)

    def test_protect_rects_avoidance_against_naive_counterexample(self):
        protect_box = (260.0, 110.0, 280.0, 180.0)
        protect = [{"x": 260, "y": 110, "w": 280, "h": 180}]
        naive_seed = None
        for seed in range(1, 40):
            naive = self.vo.generate_ornament_svg("motif_cluster", "cherry_tea", variant="cherry_tea",
                                                  seed=seed, count=12, width=800, height=420, uid="naive")
            boxes = _parse_bboxes(naive)
            if any(_overlap(b, protect_box) for _, b in boxes):
                naive_seed = seed
                break
        self.assertIsNotNone(naive_seed, "expected some un-protected seed to intersect protect zone")
        safe = self.vo.generate_ornament_svg("motif_cluster", "cherry_tea", variant="cherry_tea",
                                             seed=naive_seed, count=12, width=800, height=420,
                                             uid="safe", protect_rects=protect)
        self.assertIn("data-protected=\"260.0,110.0,280.0,180.0\"", safe)
        placed = re.search(r'data-placed="(\d+)"', safe)
        self.assertIsNotNone(placed)
        self.assertGreater(int(placed.group(1)), 0)
        safe_boxes = _parse_bboxes(safe)
        self.assertEqual(len(safe_boxes), int(placed.group(1)))
        for kind, box in safe_boxes:
            for pr in protect:
                self.assertFalse(_overlap(box, (pr["x"], pr["y"], pr["w"], pr["h"]), 0.0),
                                 f"motif {kind} bbox {box} overlaps protect {pr}")
        # tuple form also accepted
        safe2 = self.vo.generate_ornament_svg("motif_cluster", "cherry_tea", variant="cherry_tea",
                                              seed=naive_seed, count=12, width=800, height=420,
                                              uid="safe2", protect_rects=[protect_box])
        for kind, box in _parse_bboxes(safe2):
            self.assertFalse(_overlap(box, protect_box))

    def test_process_layers_schematic(self):
        sheet = self.vo.generate_ornament_svg("print_process_layers", "cherry_tea", width=900, height=460)
        for p in ("cutline", "white_ink", "spot_uv"):
            self.assertIn(f'data-process="{p}"', sheet)
        self.assertIn("SCHEMATIC ONLY", sheet)
        self.assertIn("供应商规范", sheet)
        only_cut = self.vo.generate_ornament_svg("hud_frame", "cherry_tea", process_layers=["cutline"])
        self.assertIn('data-process="cutline"', only_cut)
        self.assertNotIn('data-process="spot_uv"', only_cut)
        allp = self.vo.generate_ornament_svg("lace_scallop_frame", "cherry_tea", variant="sticker",
                                             process_layers=["cutline", "white_ink", "spot_uv"])
        for p in ("cutline", "white_ink", "spot_uv"):
            self.assertIn(f'data-process="{p}"', allp)
        self.assertTrue(allp.rstrip().endswith("</svg>"))

    def test_cli_backcompat_and_new_options(self):
        with tempfile.TemporaryDirectory() as tmp:
            old = Path(tmp) / "old.svg"
            p = subprocess.run([sys.executable, str(ROOT / "scripts" / "vector_ornaments.py"), "--kind", "hud_frame",
                                "--theme", "cyber_aqua", "--label", "SPEC // 0230", "--out", str(old)],
                               capture_output=True, text=True, encoding="utf-8", check=False)
            self.assertEqual(p.returncode, 0, p.stderr)
            self.assertTrue(json.loads(p.stdout.strip().splitlines()[-1])["ok"])
            new = Path(tmp) / "motif.svg"
            p2 = subprocess.run([sys.executable, str(ROOT / "scripts" / "vector_ornaments.py"),
                                 "--kind", "motif_cluster", "--theme", "citrus_pop", "--variant", "citrus",
                                 "--seed", "9", "--count", "8", "--protect", "300,150,260,180",
                                 "--process", "cutline,spot_uv", "--out", str(new)],
                                capture_output=True, text=True, encoding="utf-8", check=False)
            self.assertEqual(p2.returncode, 0, p2.stderr)
            txt = new.read_text(encoding="utf-8")
            self.assertIn('data-ornament="motif_cluster"', txt)
            self.assertIn('data-protected="300.0,150.0,260.0,180.0"', txt)
            self.assertIn('data-process="cutline"', txt)
            p3 = subprocess.run([sys.executable, str(ROOT / "scripts" / "vector_ornaments.py"), "--list-presets"],
                                capture_output=True, text=True, encoding="utf-8", check=False)
            self.assertEqual(p3.returncode, 0)
            presets = json.loads(p3.stdout)
            self.assertTrue(set(self.v2) <= set(presets["v2_kinds"]))


class TestReferenceDocV231(unittest.TestCase):
    def test_design_system_reference_expanded(self):
        doc = (ROOT / "references" / "acg-decorative-design-system.md").read_text(encoding="utf-8")
        for needle in ("适用载体", "观察证据", "操作步骤", "反例", "换主题", "许可原文",
                       "供应商", "title_forge.py", "vector_ornaments.py",
                       "sticker_script", "bubble_candy", "block_checker", "chrome_sport",
                       "retro_extrude", "pixel_bitmap", "flowing_ribbon", "lace_scallop_frame",
                       "gingham_checker_stage", "motif_cluster", "protect_rects",
                       "cutline", "white_ink", "spot_uv", "ZCOOL QingKe HuangYou",
                       "Ma Shan Zheng", "Pacifico", "Lobster", "Baloo 2", "Luckiest Guy"):
            self.assertIn(needle, doc, f"reference doc missing: {needle}")

    def test_design_system_reference_r2_sections(self):
        doc = (ROOT / "references" / "acg-decorative-design-system.md").read_text(encoding="utf-8")
        for needle in ("skia-pathops", "pathops.union", "Multi-Zone Spatial Mesh", "feSpecularLighting",
                       "feDiffuseLighting", "feColorMatrix", "feMorphology", "feDisplacementMap",
                       "emblem", "text_only", "vtracer", "svg_vectorize.py", "auto-ingest",
                       "alpha_threshold", "assets/ornaments", "catalog.json", "Alembic",
                       "Phosphor", "Frenet", "eyelet", "recolor_svg", "wrap-sticker",
                       "fallback"):
            self.assertIn(needle, doc, f"R2 reference doc missing: {needle}")


class TestTitleForgeV3(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import title_forge
        cls.tf = title_forge

    def test_pathops_union_clean_and_fallback(self):
        self.assertTrue(self.tf._pathops_available(), "skia-pathops must be installed")
        svg, meta = self.tf.generate_title_art(text="樱桃茶会", style="chrome_sport", theme="y2k_chrome",
                                               mode="material", width=900, height=400, uid="v3_bool", seed=7)
        self.assertEqual(meta["boolean"], "pathops")
        self.assertEqual(meta["composition"], "emblem")
        raw = meta["raw_contours"]
        clean = meta["clean_contours"]
        self.assertGreater(raw["樱"], clean["樱"], f"expected overlap reduction: {raw} -> {clean}")
        self.assertLess(sum(clean.values()), sum(raw.values()))
        self.assertIn('data-boolean="pathops"', svg)
        self.assertIn('data-composition="emblem"', svg)
        self.assertIn('data-layers="bg,mid,fg"', svg)
        fb, fm = self.tf.generate_title_art(text="樱桃茶会", style="chrome_sport", theme="y2k_chrome",
                                            mode="outline", width=900, height=400, uid="v3_fb",
                                            seed=7, composition="text_only", boolean="fallback")
        self.assertEqual(fm["boolean"], "fallback-split")
        self.assertIn('data-boolean="fallback-split"', fb)
        raw_out, rm = self.tf.generate_title_art(text="樱桃茶会", style="chrome_sport", theme="y2k_chrome",
                                                 mode="outline", width=900, height=400, uid="v3_raw",
                                                 seed=7, composition="text_only", boolean="raw")
        self.assertEqual(rm["boolean"], "raw")
        self.assertIn('data-boolean="raw"', raw_out)

    def test_mesh_gradients_and_distance_field_filter(self):
        svg, _ = self.tf.generate_title_art(text="樱桃茶会", style="chrome_sport", theme="y2k_chrome",
                                            mode="material", width=900, height=400, uid="v3_mesh", seed=7)
        for i in (1, 2, 3, 4, 5):
            self.assertIn(f'id="v3_mesh_m{i}"', svg)
        self.assertIn('id="v3_mesh_base"', svg)
        self.assertIn('id="v3_mesh_vchrome"', svg, "chrome style needs per-glyph vertical chrome banding")
        self.assertGreaterEqual(svg.count("<radialGradient"), 5)
        for prim in ("feGaussianBlur", "feDiffuseLighting", "feSpecularLighting", "feColorMatrix",
                     "feMorphology", "feDisplacementMap", "feTurbulence", 'data-df-kind="chrome"'):
            self.assertIn(prim, svg, f"missing distance-field primitive: {prim}")
        self.assertIn('data-layer="mesh_gradient"', svg)

    def test_three_layer_emblem_composition(self):
        for st, th in (("sticker_script", "cherry_tea"), ("bubble_candy", "candy_pop"),
                       ("retro_extrude", "retro_america"), ("pixel_bitmap", "pixel_arcade")):
            svg, meta = self.tf.generate_title_art(text="樱桃茶会", subtitle="CHERRY TEA PARTY", style=st,
                                                   theme=th, mode="material", width=900, height=400,
                                                   uid=f"v3_em_{st}", seed=7)
            self.assertEqual(meta["composition"], "emblem")
            self.assertIn('data-layer="bg"', svg, st)
            self.assertIn('data-layer="mid"', svg, st)
            self.assertIn('data-layer="fg"', svg, st)
            if st != "pixel_bitmap":
                self.assertIn('data-layer-part="occluder"', svg)
                self.assertIn('data-layer-part="badge"', svg)
                self.assertIn("LIMITED", svg)
            only, m2 = self.tf.generate_title_art(text="樱桃茶会", subtitle="CHERRY TEA PARTY", style=st,
                                                  theme=th, mode="material", width=900, height=400,
                                                  uid=f"v3_to_{st}", seed=7, composition="text_only")
            self.assertEqual(m2["composition"], "text_only")
            self.assertNotIn('data-layer="bg"', only)
            self.assertNotIn('data-layer="fg"', only)

    def test_cli_composition_and_boolean_flags(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "v3.svg"
            p = subprocess.run([sys.executable, str(ROOT / "scripts" / "title_forge.py"),
                                "--text", "樱桃茶会", "--style", "bubble_candy", "--theme", "candy_pop",
                                "--composition", "text_only", "--boolean", "fallback",
                                "--width", "760", "--height", "300", "--out", str(out)],
                               capture_output=True, text=True, encoding="utf-8", check=False)
            self.assertEqual(p.returncode, 0, p.stderr)
            payload = json.loads(p.stdout.strip().splitlines()[-1])
            self.assertEqual(payload["composition"], "text_only")
            self.assertEqual(payload["boolean"], "fallback-split")
            txt = out.read_text(encoding="utf-8")
            self.assertIn('data-composition="text_only"', txt)


class TestSvgVectorize(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import svg_vectorize
        cls.sv = svg_vectorize

    def _tiny_png(self, path: Path, two_props: bool = False):
        from PIL import Image, ImageDraw
        im = Image.new("RGBA", (260 if two_props else 120, 120), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        # semi-transparent halo around first prop (must be removed by alpha_threshold)
        d.ellipse((18, 18, 104, 104), fill=(255, 80, 120, 40))
        d.ellipse((26, 26, 96, 96), fill=(255, 90, 130, 255), outline=(120, 20, 40, 255), width=4)
        d.ellipse((46, 46, 64, 62), fill=(255, 255, 255, 255))
        if two_props:
            d.rectangle((170, 30, 232, 90), fill=(40, 180, 220, 255), outline=(10, 60, 90, 255), width=3)
        im.save(path)

    def test_vectorize_recolor_and_wrap_sticker(self):
        with tempfile.TemporaryDirectory() as tmp:
            t = Path(tmp)
            png = t / "prop.png"
            self._tiny_png(png)
            svg_path = t / "prop.svg"
            r = self.sv.vectorize_image(png, svg_path, upscale=2)
            self.assertTrue(svg_path.is_file())
            self.assertGreater(r["paths"], 0)
            self.assertIn('data-vectorizer="vtracer"', r["svg"])
            self.assertIn("viewBox=", r["svg"])
            self.assertGreater(len(r["colors"]), 0)
            # recolor explicit map + theme palette
            base = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 10 10"><path d="M0 0H10V10H0Z" fill="#FF0000"/><path d="M0 0H5V5H0Z" fill="#00FF00"/></svg>'
            self.assertIn('fill="#0000FF"', self.sv.recolor_svg(base, mapping={"#FF0000": "#0000FF"}))
            themed = self.sv.recolor_svg(base, theme="astral_night")
            self.assertNotIn("#FF0000", themed)
            self.assertNotIn("#00FF00", themed)
            self.assertIn("#", themed)
            # wrap sticker + process layers
            w = self.sv.wrap_sticker(svg_path, t / "sticker.svg", border=12, processes=["cutline", "white_ink", "spot_uv"])
            ws = w["svg"]
            self.assertIn("feMorphology", ws)
            self.assertIn('operator="dilate"', ws)
            self.assertIn("data-sticker-wrap", ws)
            for proc in ("cutline", "white_ink", "spot_uv"):
                self.assertIn(f'data-process="{proc}"', ws)
            self.assertIn('data-process-kind="schematic"', ws)

    def test_split_sheet_and_auto_ingest_with_halo_clean(self):
        from PIL import Image
        import numpy as np
        with tempfile.TemporaryDirectory() as tmp:
            t = Path(tmp)
            sheet = t / "sheet.png"
            self._tiny_png(sheet, two_props=True)
            out_dir = t / "assets"
            res = self.sv.split_sheet(sheet, out_dir, names=["alpha_shape", "beta_shape"],
                                      min_area=200, vectorize=True, alpha_threshold=176)
            self.assertEqual(res["count"], 2, res)
            ids = [e["id"] for e in res["entries"]]
            self.assertEqual(ids, ["alpha_shape", "beta_shape"])
            for e in res["entries"]:
                self.assertTrue((out_dir / e["png"]).is_file())
                self.assertTrue((out_dir / e["svg"]).is_file())
                arr = np.array(Image.open(out_dir / e["png"]).convert("RGBA"))
                alphas = set(np.unique(arr[:, :, 3]).tolist())
                self.assertTrue(alphas <= {0, 255}, f"semi-transparent halo leaked: {sorted(alphas)[:8]}")
            manifest = json.loads((out_dir / "vector_manifest.json").read_text(encoding="utf-8"))
            self.assertEqual(manifest["count"], 2)
            # auto-ingest CLI-equivalent path
            watch = t / "watch"
            watch.mkdir()
            sheet.rename(watch / "probe_sheet.png")
            out2 = t / "auto_out"
            r2 = self.sv.auto_ingest([watch], out2, min_area=200, merge_radius=2,
                                     sheet_names={"probe_sheet": ["auto_alpha", "auto_beta"]})
            self.assertEqual(r2["found"], 1)
            self.assertEqual(r2["ingested"], 1)
            self.assertEqual(r2["results"][0]["count"], 2)
            self.assertTrue((out2 / "auto_alpha.svg").is_file())


class TestVectorOrnamentsV3(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import vector_ornaments
        cls.vo = vector_ornaments
        cls.catalog = json.loads((ROOT / "assets" / "ornaments" / "catalog.json").read_text(encoding="utf-8"))

    def test_ribbon_frenet_and_lace_layers(self):
        rb = self.vo.generate_ornament_svg("flowing_ribbon", "cherry_tea", width=900, height=460, uid="fr",
                                           layer="both", seed=7)
        self.assertIn('data-ribbon-style="frenet-normal-offset"', rb)
        self.assertIn('data-fold-stations="0.24;0.58;0.82"', rb)
        self.assertIn('data-ribbon-face="back"', rb)
        self.assertIn('data-ribbon-face="front"', rb)
        self.assertIn('filter="url(#fr_rs_shadow)"', rb)
        self.assertIn('data-part="bow"', rb)
        lc = self.vo.generate_ornament_svg("lace_scallop_frame", "cherry_tea", variant="lace",
                                           width=900, height=460, uid="lz")
        self.assertIn('data-lace-style="scallop-eyelet-stitch-rosette"', lc)
        self.assertIn("<mask", lc)
        self.assertIn("stroke-dasharray", lc)
        for i in range(4):
            self.assertIn(f'data-ab-id="lz_rosette_{i}"', lc)
        self.assertIn("lz_lace_eyelet", lc)

    def test_assets_catalog_license_and_no_cartoon_motifs(self):
        assets = self.catalog["assets"]
        self.assertGreaterEqual(len(assets), 45)
        ids = {a["id"] for a in assets}
        self.assertTrue(any(i.startswith("math_") for i in ids))
        self.assertTrue(any(i.startswith("alembic_") for i in ids))
        self.assertTrue(any(i.startswith("ph_") for i in ids))
        self.assertGreaterEqual(len([i for i in ids if i.startswith("prop_")]), 18)
        self.assertGreaterEqual(len([i for i in ids if i.startswith("vtracer_")]), 3)
        for a in assets:
            self.assertTrue((ROOT / "assets" / "ornaments" / a["file"]).is_file(), a["id"])
            self.assertTrue(a.get("license"), a["id"])
            self.assertTrue(a.get("source"), a["id"])
            self.assertRegex(a["id"], r"^[a-z_]+$")
            self.assertTrue((ROOT / "assets" / "ornaments" / a.get("license_file", "LICENSE.md")).is_file())
        lic = (ROOT / "assets" / "ornaments" / "LICENSE.md").read_text(encoding="utf-8")
        for needle in ("Alembic", "MIT License", "Phosphor", "svg.shapes", "vtracer", "Lauri Paronen"):
            self.assertIn(needle, lic)
        src = (ROOT / "scripts" / "vector_ornaments.py").read_text(encoding="utf-8")
        for dead in ("_motif_draw", "bow_teacup", "cherry_branch", "macaron"):
            self.assertNotIn(dead, src, f"legacy hand-drawn cartoon motif still present: {dead}")

    def test_motif_cluster_uses_library_assets(self):
        svg = self.vo.generate_ornament_svg("motif_cluster", "cherry_tea", variant="cherry_tea",
                                            seed=11, count=10, width=800, height=420, uid="mc3")
        self.assertIn('data-asset-library="assets/ornaments/catalog.json"', svg)
        ids = {a["id"] for a in self.catalog["assets"]}
        motifs = re.findall(r'data-motif="([^"]+)"', svg)
        self.assertGreaterEqual(len(motifs), 5)
        for m in motifs:
            self.assertIn(m, ids, f"motif {m} must come from assets/ornaments/catalog.json")
        self.assertTrue(any(m.startswith("prop_") or m.startswith("math_") for m in motifs))

    def test_cli_lists_assets_and_ribbon_style(self):
        p = subprocess.run([sys.executable, str(ROOT / "scripts" / "vector_ornaments.py"), "--list-presets"],
                           capture_output=True, text=True, encoding="utf-8", check=False)
        self.assertEqual(p.returncode, 0, p.stderr)
        presets = json.loads(p.stdout)
        self.assertEqual(presets["ribbon_style"], "frenet-normal-offset")
        self.assertEqual(presets["lace_style"], "scallop-eyelet-stitch-rosette")
        self.assertGreaterEqual(presets["ornament_assets"], 45)


if __name__ == "__main__":
    unittest.main()
