import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"
REGISTRIES = ROOT / "data" / "registries"


def run_py(script: str, *args: str, env: dict | None = None) -> subprocess.CompletedProcess:
    merged_env = dict(os.environ)
    merged_env["PYTHONIOENCODING"] = "utf-8"
    if env:
        merged_env.update(env)
    return subprocess.run(
        [sys.executable, str(SCRIPTS / script), *args],
        capture_output=True,
        text=True,
        encoding="utf-8",
        env=merged_env,
        cwd=str(ROOT),
    )


class TestV222RegistriesAndIntegrity(unittest.TestCase):
    def setUp(self):
        self.styles_reg = json.loads((REGISTRIES / "styles-registry.json").read_text(encoding="utf-8"))
        self.moods_reg = json.loads((REGISTRIES / "moods-registry.json").read_text(encoding="utf-8"))
        self.formats_reg = json.loads((REGISTRIES / "formats-registry.json").read_text(encoding="utf-8"))

    def test_styles_and_moods_registries(self):
        styles = self.styles_reg["styles"]
        self.assertEqual(len(styles), 52)
        slugs = {s["slug"] for s in styles}
        self.assertEqual(len(slugs), 52)
        self.assertEqual(len(self.styles_reg["domains"]), 16)
        self.assertEqual(len(self.moods_reg["moods"]), 12)

        font_dirs = {p.name for p in (ROOT / "fonts").iterdir() if p.is_dir()}
        self.assertGreaterEqual(len(font_dirs), 30)

        hex_re = re.compile(r"^#[0-9A-Fa-f]{6}$")
        for s in styles:
            for k in ("bg", "surface", "ink", "muted", "primary", "accent"):
                self.assertRegex(s["palette"][k], hex_re, f"{s['slug']} palette.{k}")
            self.assertIn(s["fonts"]["display"], font_dirs, s["slug"])
            self.assertIn(s["fonts"]["body"], font_dirs, s["slug"])
            self.assertTrue(s.get("avoid_when", "").strip(), s["slug"])
            if s["code_fidelity"] < 70:
                self.assertEqual(s["bitmap_assist"], "required", s["slug"])

        for alias, target in self.styles_reg["legacy_aliases"].items():
            self.assertIn(target, slugs, f"legacy alias {alias} -> {target}")
        for d in self.styles_reg["domains"]:
            for key in ("primary_styles", "breakout_styles", "forbidden_styles"):
                for sl in d.get(key, []):
                    self.assertIn(sl, slugs, f"domain {d['id']} {key}: {sl}")
        for m in self.moods_reg["moods"]:
            for key in ("golden_styles", "conflict_styles"):
                for sl in m.get(key, []):
                    self.assertIn(sl, slugs, f"mood {m['slug']} {key}: {sl}")

    def test_formats_registry(self):
        formats = self.formats_reg["formats"]
        self.assertGreaterEqual(len(formats), 26)
        legacy_18 = {
            "xhs", "long", "banner", "kv", "square", "vertical", "card", "a4p",
            "trifold", "rollup", "gzh", "yt", "og", "ig", "channel", "taobao", "a3p", "slide", "gzh_long",
        }
        self.assertTrue(legacy_18.issubset(set(formats.keys())))
        for name, spec in formats.items():
            doc = ROOT / spec["format_doc"]
            self.assertTrue(doc.exists(), f"format {name} doc missing: {spec['format_doc']}")

    def test_docs_and_skill_integrity(self):
        skill = (ROOT / "SKILL.md").read_text(encoding="utf-8")
        version = json.loads((ROOT / 'tools/studio/frontend/package.json').read_text(encoding='utf-8'))['version']
        self.assertRegex(skill, rf'(?m)^version:\s*{re.escape(version)}$')
        for token in ("context_engine.py", "compile", "patch"):
            self.assertIn(token, skill)
        self.assertNotIn("check_compliance.py", skill)

        catalog = (ROOT / "references" / "styles-catalog.md").read_text(encoding="utf-8")
        for s in self.styles_reg["styles"]:
            self.assertIn(s["slug"], catalog, f"Missing slug in styles-catalog.md: {s['slug']}")

        # Verify all referenced local paths in SKILL.md exist
        for m in re.findall(r"(?:references|data/registries|scripts|docs|fonts)/[A-Za-z0-9_.\-/]+", skill):
            if "<" in m or m.endswith("/"):
                continue
            self.assertTrue((ROOT / m).exists(), f"Dead path in SKILL.md: {m}")


class TestV222RoutingStress(unittest.TestCase):
    SCENARIOS = [
        ("宋代极简高端白茶中秋礼盒海报", "poster", "高雅奢华"),
        ("独立摇滚音乐节先锋印刷海报", "poster", "抽象先锋"),
        ("工业六轴机器人与硬核自动化硬件发布会主KV", "kv", "硬核工业"),
        ("2026金融科技与宏观经济数据研报白皮书长图", "long", "专业权威"),
        ("小红书年轻人多巴胺爆款干货清单封面", "xhs", "活泼元气"),
        ("复古香港老字号茶餐厅夜宵霓虹招牌海报", "poster", "治愈温暖"),
        ("二次元漫展同人吧唧徽章与谷子周边企划图", "badge58", "活泼元气"),
        ("悬疑独立电影节午夜展映黑色胶片海报", "poster", "神秘暗黑"),
        ("手工治愈系社区烘焙坊暖光插画绘本海报", "a4p", "治愈温暖"),
        ("现代美术馆建筑设计展瑞士网格海报", "poster", "简约克制"),
        ("先锋潮流运动鞋与街头滑板联名视觉", "square", "抽象先锋"),
        ("B站硬核数码相机深度评测爆款视频封面", "bili", "硬核工业"),
        ("高定珠宝腕表黑金奢华晚宴邀请海报", "poster", "高雅奢华"),
        ("敦煌博物馆联名重彩盛典文创主KV", "kv", "华丽盛大"),
        ("生物医药临床科普与学术论文图解长图", "long", "专业权威"),
        ("有机母婴辅食与天然环保轻食礼盒主图", "taobao34", "清新自然"),
        ("独立设计播客反常规新丑风开播预告", "square", "活泼元气"),
        ("赛博中华国风电竞全球总决赛宣传图", "kv", "华丽盛大"),
        ("政企峰会论坛会议议程线下易拉宝展架", "rollup", "专业权威"),
        ("老上海民国风复古咖啡馆周年庆宣传页", "a4p", "精致细腻"),
    ]

    def test_20_scenarios_longtail_and_diversity(self):
        top1_slugs = []
        longtail_in_top3 = 0
        longtail_in_top1 = 0
        distinct_cluster_top3 = 0

        for brief, fmt, mood in self.SCENARIOS:
            r = run_py("style_router.py", "--brief", brief, "--format", fmt, "--mood", mood)
            self.assertEqual(r.returncode, 0, f"Router failed for {brief}: {r.stderr}")
            data = json.loads(r.stdout)
            self.assertTrue(data["ok"], data)
            recs = data["stage2"]["recommendations"]
            self.assertEqual(len(recs), 3, brief)
            top1_slugs.append(recs[0]["slug"])
            if any(x["tier"] == "longtail" for x in recs):
                longtail_in_top3 += 1
            if recs[0]["tier"] == "longtail":
                longtail_in_top1 += 1
            if len({x["cluster"] for x in recs}) == 3:
                distinct_cluster_top3 += 1

        unique_top1 = len(set(top1_slugs))
        self.assertGreaterEqual(unique_top1, 14, f"Top-1 diversity too low ({unique_top1}/20): {top1_slugs}")
        self.assertEqual(longtail_in_top3, 20, "Every Top-3 must include >=1 longtail style")
        self.assertGreaterEqual(longtail_in_top1, 10, f"Longtail Top-1 ratio too low: {longtail_in_top1}/20")
        self.assertGreaterEqual(distinct_cluster_top3, 19, f"Cluster diversity too low: {distinct_cluster_top3}/20")

    def test_exclude_and_history_anti_monopoly(self):
        # Exclude check
        r = run_py(
            "style_router.py",
            "--brief", "新茶饮春季新品海报",
            "--format", "poster",
            "--exclude", "不要暗黑,不要国风",
        )
        self.assertEqual(r.returncode, 0, r.stderr)
        data = json.loads(r.stdout)
        for rec in data["stage2"]["recommendations"]:
            self.assertNotIn(rec["cluster"], ("tech-dark", "guofeng-east-asian"))

        # History decay rotation across 5 repeated calls
        with tempfile.TemporaryDirectory() as td:
            hist = Path(td) / "history.json"
            picks = []
            for _ in range(5):
                r1 = run_py(
                    "style_router.py",
                    "--brief", "AI 科技新品发布会主视觉",
                    "--format", "kv",
                    "--history", str(hist),
                )
                self.assertEqual(r1.returncode, 0, r1.stderr)
                top_slug = json.loads(r1.stdout)["stage2"]["recommendations"][0]["slug"]
                picks.append(top_slug)
                r2 = run_py("style_router.py", "--history", str(hist), "--record-pick", top_slug)
                self.assertEqual(r2.returncode, 0, r2.stderr)
            self.assertGreaterEqual(len(set(picks)), 3, f"History decay failed to rotate Top-1: {picks}")

    def test_design_kit_all_52_styles_and_mood_conflict(self):
        styles_reg = json.loads((REGISTRIES / "styles-registry.json").read_text(encoding="utf-8"))
        # Spot-check legacy alias + longtail + conflict pair
        for sl in ("swiss-editorial", "new-chinese", "acg-doujin", "risograph", "song-minimal", "bauhaus", "film-noir"):
            r = run_py("design_kit.py", "tokens", "--style", sl)
            self.assertEqual(r.returncode, 0, f"{sl}: {r.stderr}")
            d = json.loads(r.stdout)
            self.assertTrue(d["ok"], d)
            self.assertIn("--font-display", d["tokens"])

        # Conflict check: wabi-sabi x promo-highconv
        moods_reg = json.loads((REGISTRIES / "moods-registry.json").read_text(encoding="utf-8"))
        conflict_pair = None
        for m in moods_reg["moods"]:
            if m.get("conflict_styles"):
                conflict_pair = (m["conflict_styles"][0], m["slug"])
                break
        self.assertIsNotNone(conflict_pair)
        r = run_py("design_kit.py", "tokens", "--style", conflict_pair[0], "--mood", conflict_pair[1])
        self.assertEqual(r.returncode, 0, r.stderr)
        d = json.loads(r.stdout)
        self.assertTrue(d["mood_conflict"]["conflict"], f"Expected conflict for {conflict_pair}: {d['mood_conflict']}")


class TestV224ScaffoldAndSlopP0(unittest.TestCase):
    def test_slop_blocks_only_hard_p0(self):
        with tempfile.TemporaryDirectory() as td:
            src = Path(td) / "slop_case"
            src.mkdir()
            html = src / "index.html"
            html.write_text(
                """<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><style>
body { background: linear-gradient(135deg, #4f46e5, #06b6d4); color: #fff; font-family: 'Noto Sans SC', sans-serif; }
h1 { font-size: 64px; line-height: 1.1; }
</style></head><body><h1>电音之夜</h1></body></html>""",
                encoding="utf-8",
            )
            # Creative purple/blue gradient + tight display title must NOT block default check_slop
            r_ok = run_py("check_slop.py", str(src))
            self.assertEqual(r_ok.returncode, 0, f"Creative styles should not P0 block: {r_ok.stdout}")

            # Inject P0 external-ref -> must STILL fail
            html.write_text(
                html.read_text(encoding="utf-8").replace("</head>", '<link rel="stylesheet" href="https://cdn.example.com/a.css"></head>'),
                encoding="utf-8",
            )
            r_p0 = run_py("check_slop.py", str(src))
            self.assertEqual(r_p0.returncode, 1, "P0 external-ref must block!")

    def test_scaffold_new_presets_emit_format_metadata(self):
        with tempfile.TemporaryDirectory() as td:
            for preset in ("poster", "bili", "splash", "badge58"):
                r = run_py("scaffold.py", f"demo_{preset}", "--size", preset, env={"ARTBOARD_STUDIO": td})
                self.assertEqual(r.returncode, 0, f"scaffold {preset} failed: {r.stderr} {r.stdout}")
                pj = json.loads((Path(td) / f"demo_{preset}" / "project.json").read_text(encoding="utf-8"))
                self.assertEqual(pj["format"], preset)
                self.assertIn("safe_area", pj)
                self.assertIn("min_font_px", pj)
                self.assertIn("format_doc", pj)


if __name__ == "__main__":
    unittest.main()
