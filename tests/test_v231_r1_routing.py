"""V2.3.1 R1 路由与参数契约回归测试。

覆盖：
  - context_engine → style_router.route_style 真实接口与 stage2.recommendations[].slug
  - 显式 fast/deep 模式优先、内容专项触发、载体形状不单独触发饭圈应援
  - patch --brief 热切换清除旧专项并刷新排版约束/交付类型/必读分册
  - 地图/H5/动效/公众号正文专项卡片
  - compose.py mood 枚举、MCP 参数枚举与非法参数拒绝
  - 路由失败/空推荐必须显式记录 routing_reason / fallback_reason / degraded
"""
from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"
ENGINE = SCRIPTS / "context_engine.py"
COMPOSE = SCRIPTS / "compose.py"
MCP_DIR = ROOT / "mcp" / "artboard-mcp" / "src" / "artboard_mcp"

if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))
if str(MCP_DIR) not in sys.path:
    sys.path.insert(0, str(MCP_DIR))


def run_engine(*args: str) -> tuple[int, str, str]:
    r = subprocess.run(
        [sys.executable, "-X", "utf8", str(ENGINE), *args],
        capture_output=True,
        text=True,
        encoding="utf-8",
        cwd=str(ROOT),
    )
    return r.returncode, r.stdout, r.stderr


def run_compose(brief: dict, out_dir: Path, tmp: Path) -> tuple[int, str, str]:
    brief_file = tmp / ("brief_%s.json" % out_dir.name)
    brief_file.write_text(json.dumps(brief, ensure_ascii=False), encoding="utf-8")
    r = subprocess.run(
        [sys.executable, "-X", "utf8", str(COMPOSE), "--brief", str(brief_file), "--output", str(out_dir)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        cwd=str(ROOT),
    )
    return r.returncode, r.stdout, r.stderr


class TestV231R1Routing(unittest.TestCase):
    maxDiff = None

    def route(self, *args: str) -> dict:
        rc, out, err = run_engine("route", *args, "--json")
        self.assertEqual(rc, 0, err)
        return json.loads(out.strip().splitlines()[-1])

    # ------------------------- 4 组基准回归 -------------------------

    def test_regression1_coffee_poster_omit_mode(self) -> None:
        d = self.route("--brief", "春季咖啡海报", "--format", "poster", "--style", "暖棕")
        self.assertTrue(d["ok"])
        self.assertEqual(d["mode"], "fast")
        self.assertEqual(d["recommended_track"], "fast")
        self.assertEqual(d["mode_source"], "auto")
        self.assertFalse(d["mode_explicit"])
        self.assertEqual(d["matched_routes"], [])
        self.assertEqual(d["handbooks"], [])
        self.assertEqual(d["domain_triggers"], [])
        self.assertFalse(d["degraded"])
        self.assertIsNone(d["fallback_reason"])
        self.assertTrue(d["routing_reason"])
        self.assertIn("风格", d["routing_reason"])
        sr = d["style_routing"]
        self.assertEqual(sr["engine"], "style_router.route_style")
        self.assertEqual(sr["source"], "style_router.route_style")
        self.assertTrue(sr["slug"])
        self.assertTrue(sr["recommendations"])
        self.assertEqual(sr["recommendations"][0]["slug"], sr["slug"])
        self.assertFalse(sr["degraded"])

    def test_regression2_ecommerce_banner_fast_not_fandom_or_deep(self) -> None:
        d = self.route("--brief", "电商促销", "--format", "banner", "--mode", "fast")
        self.assertTrue(d["ok"])
        self.assertEqual(d["mode"], "fast")
        self.assertEqual(d["track"], "fast")
        self.assertEqual(d["recommended_track"], "fast")
        self.assertEqual(d["mode_source"], "explicit")
        self.assertTrue(d["mode_explicit"])
        self.assertEqual(d["matched_routes"], [])
        self.assertEqual(d["matched_labels"], [])
        self.assertEqual(d["handbooks"], [])
        self.assertEqual(d["domain_triggers"], [])
        self.assertIsNone(d["upgrade_suggestion"])
        self.assertNotIn("fandom-support", json.dumps(d, ensure_ascii=False))

    def test_regression3_fandom_banner_content_specialty(self) -> None:
        d = self.route("--brief", "应援手幅，角色生日企划", "--format", "banner")
        self.assertTrue(d["ok"])
        self.assertEqual(d["mode"], "deep")
        self.assertEqual(d["mode_source"], "auto")
        self.assertEqual(d["matched_routes"], ["fandom-support"])
        self.assertIn("饭圈应援手幅与偶像物料", d["matched_labels"])
        paths = [h["path"] for h in d["handbooks"]]
        self.assertIn("references/formats/fandom-support.md", paths)
        triggers = {t["trigger"] for t in d["domain_triggers"]}
        self.assertTrue({"应援", "手幅", "生日企划"} & triggers)
        self.assertTrue(all(t["kind"] == "keyword" for t in d["domain_triggers"]))
        self.assertIn("内容专项命中", d["routing_reason"])
        self.assertIn("应援", d["routing_reason"])
        self.assertTrue(d["typography_constraints"])
        self.assertIn("fandom_banner_print", d["delivery_types"])
        self.assertFalse(d["degraded"])

    def test_explicit_fast_with_specialist_kept_and_gets_upgrade_suggestion(self) -> None:
        d = self.route("--brief", "应援手幅，角色生日企划", "--format", "banner", "--mode", "fast")
        self.assertEqual(d["track"], "fast")
        self.assertEqual(d["recommended_track"], "fast")
        self.assertTrue(d["mode_explicit"])
        self.assertEqual(d["mode_source"], "explicit")
        self.assertIn("fandom-support", d["matched_routes"])
        sug = d["upgrade_suggestion"]
        self.assertIsNotNone(sug)
        self.assertEqual(sug["suggested_mode"], "deep")
        self.assertIn("尊重", sug["reason"])
        self.assertTrue(sug["reason"])

    def test_regression4_coffee_poster_to_wechat_article_hot_switch(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            state_path = Path(td) / "state.json"
            rc1, out1, err1 = run_engine(
                "compile", "--brief", "春季咖啡海报", "--format", "poster",
                "--style", "暖棕", "--state", str(state_path), "--json",
            )
            self.assertEqual(rc1, 0, err1)
            c = json.loads(out1.strip().splitlines()[-1])
            self.assertTrue(c["ok"])
            self.assertEqual(c["format"], "poster")
            self.assertEqual(c["matched_routes"], [])

            rc2, out2, err2 = run_engine(
                "patch", "--state", str(state_path),
                "--brief", "公众号技术长文正文排版", "--format", "gzh_long", "--json",
            )
            self.assertEqual(rc2, 0, err2)
            p = json.loads(out2.strip().splitlines()[-1])
            self.assertTrue(p["ok"])
            self.assertEqual(p["brief"], "公众号技术长文正文排版")
            self.assertEqual(p["format"], "gzh_long")
            self.assertEqual(p["size"], "640x2400")
            self.assertEqual(p["matched_routes"], ["wechat_article"])
            self.assertEqual(
                p["deep_handbooks"],
                ["references/wechat-article.md", "references/gzh-typography.md"],
            )
            for field in ("brief", "format", "size", "domain", "typography", "delivery"):
                self.assertIn(field, p["changed_fields"])
            self.assertEqual(p["delivery_types"], ["wechat_article_html"])
            self.assertTrue(any("正文 15–16px" in c for c in p["typography_constraints"]))
            self.assertTrue(any("375/430/677px" in c for c in p["typography_constraints"]))
            self.assertTrue(all(
                not c.startswith("载体排版[poster]") for c in p["typography_constraints"]
            ))
            self.assertFalse(p["degraded"])
            self.assertIsNone(p["fallback_reason"])
            self.assertIn("废弃旧主题 brief", p["prompt"])
            self.assertIn("废弃旧交付类型：poster_static", p["prompt"])
            self.assertIn("新专项领域：公众号正文富文本排版", p["prompt"])
            self.assertIn("references/wechat-article.md", p["prompt"])
            self.assertNotIn("references/formats/fandom-support.md", p["prompt"])

            st = json.loads(state_path.read_text(encoding="utf-8"))
            self.assertEqual(st["brief"], "公众号技术长文正文排版")
            self.assertEqual(st["deep_route"]["matched_routes"], ["wechat_article"])
            self.assertEqual(st["delivery_types"], ["wechat_article_html"])
            self.assertEqual(
                [h["path"] for h in st["deep_route"]["handbooks"]],
                ["references/wechat-article.md", "references/gzh-typography.md"],
            )

    # ------------------------- 未在规则硬编码中照抄的新场景反例 -------------------------

    def test_new_scenario_tech_launch_banner_fast(self) -> None:
        d = self.route("--brief", "科技发布会主视觉", "--format", "banner", "--mode", "fast")
        self.assertEqual(d["track"], "fast")
        self.assertEqual(d["mode_source"], "explicit")
        self.assertEqual(d["recommended_track"], "fast")
        self.assertEqual(d["matched_routes"], [])
        self.assertEqual(d["handbooks"], [])
        self.assertEqual(d["domain_triggers"], [])
        self.assertNotIn("fandom-support", json.dumps(d, ensure_ascii=False))

    def test_new_scenario_acg_tea_laser_ticket(self) -> None:
        d = self.route("--brief", "二次元茶会镭射票", "--format", "acg_merch")
        self.assertEqual(d["mode"], "deep")
        self.assertEqual(d["mode_source"], "auto")
        self.assertEqual(d["matched_routes"], ["acg-doujin"])
        self.assertIn("references/styles/acg-doujin.md", d["deep_handbooks"])
        self.assertIn("references/formats/acg-merch.md", d["deep_handbooks"])
        self.assertNotIn("fandom-support", d["matched_routes"])
        keyword_triggers = {t["trigger"] for t in d["domain_triggers"] if t["kind"] == "keyword"}
        self.assertIn("二次元", keyword_triggers)
        self.assertIn("镭射票", keyword_triggers)
        self.assertFalse(d["degraded"])

    def test_new_scenario_brand_coffee_packaging_box(self) -> None:
        d = self.route(
            "--brief", "品牌咖啡包装盒", "--format", "poster",
            "--style", "商业品牌", "--mode", "fast",
        )
        self.assertEqual(d["track"], "fast")
        self.assertEqual(d["recommended_track"], "fast")
        self.assertTrue(d["mode_explicit"])
        self.assertEqual(d["matched_routes"], [])
        self.assertEqual(d["handbooks"], [])
        self.assertEqual(d["domain_triggers"], [])
        self.assertFalse(d["degraded"])
        self.assertEqual(d["style_routing"]["engine"], "style_router.route_style")
        self.assertTrue(d["style_routing"]["slug"])

    def test_new_scenario_commercial_map_location_chart(self) -> None:
        d = self.route("--brief", "商业地图区位图", "--format", "poster")
        self.assertEqual(d["mode"], "deep")
        self.assertEqual(d["matched_routes"], ["map"])
        self.assertEqual(d["deep_handbooks"], ["references/map-studio.md"])
        self.assertIn("map_svg", d["delivery_types"])
        self.assertTrue(any(("图例" in c or "比例尺" in c) for c in d["typography_constraints"]))
        triggers = {t["trigger"] for t in d["domain_triggers"]}
        self.assertIn("地图", triggers)
        self.assertIn("区位", triggers)

    def test_new_scenario_h5_and_animation_and_wechat_cards(self) -> None:
        h5 = self.route("--brief", "品牌新品交互H5落地页", "--format", "vertical")
        self.assertEqual(h5["mode"], "deep")
        self.assertEqual(h5["matched_routes"], ["h5"])
        self.assertEqual(h5["deep_handbooks"], ["references/h5-interactive.md"])
        self.assertIn("h5_interactive_html", h5["delivery_types"])
        self.assertTrue(any(("44px" in c or "375" in c) for c in h5["typography_constraints"]))

        motion = self.route("--brief", "新番片头动效转场", "--format", "kv")
        self.assertEqual(motion["mode"], "deep")
        self.assertEqual(motion["matched_routes"], ["animation"])
        self.assertEqual(
            motion["deep_handbooks"],
            ["references/animation.md", "references/review-loop.md"],
        )
        self.assertIn("mp4", motion["delivery_types"])
        self.assertIn("gif", motion["delivery_types"])
        self.assertTrue(any(("末帧" in c or "30/60fps" in c) for c in motion["typography_constraints"]))

        article = self.route("--brief", "公众号技术长文正文排版", "--format", "gzh_long")
        self.assertEqual(article["mode"], "deep")
        self.assertEqual(article["matched_routes"], ["wechat_article"])
        self.assertEqual(
            article["deep_handbooks"],
            ["references/wechat-article.md", "references/gzh-typography.md"],
        )
        self.assertIn("wechat_article_html", article["delivery_types"])

    def test_patch_brief_hot_switch_clears_old_acg_fandom_specialty(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            state_path = Path(td) / "state.json"
            rc1, out1, err1 = run_engine(
                "compile", "--brief", "二次元应援手幅，角色生日企划", "--format", "banner",
                "--state", str(state_path), "--json",
            )
            self.assertEqual(rc1, 0, err1)
            c = json.loads(out1.strip().splitlines()[-1])
            self.assertIn("fandom-support", c["matched_routes"])
            self.assertTrue(any("fandom-support.md" in h for h in c["deep_handbooks"]))

            rc2, out2, err2 = run_engine(
                "patch", "--state", str(state_path),
                "--brief", "公众号技术长文正文排版", "--format", "gzh_long", "--json",
            )
            self.assertEqual(rc2, 0, err2)
            p = json.loads(out2.strip().splitlines()[-1])
            self.assertIn("brief", p["changed_fields"])
            self.assertIn("domain", p["changed_fields"])
            self.assertIn("typography", p["changed_fields"])
            self.assertIn("delivery", p["changed_fields"])
            self.assertEqual(p["matched_routes"], ["wechat_article"])
            self.assertNotIn("fandom-support", p["matched_routes"])
            self.assertNotIn("acg-doujin", p["matched_routes"])
            for old in ("fandom-support.md", "acg-doujin.md", "acg-merch.md"):
                self.assertFalse(any(old in h for h in p["deep_handbooks"]), old)
            self.assertIn("清除旧专项领域", p["prompt"])
            self.assertIn("新专项领域：公众号正文富文本排版", p["prompt"])
            self.assertNotIn("fandom-support.md", "\n".join(
                line for line in p["prompt"].splitlines() if line.startswith("- `")
            ))
            st = json.loads(state_path.read_text(encoding="utf-8"))
            self.assertEqual(st["deep_route"]["matched_routes"], ["wechat_article"])
            self.assertEqual(
                [h["path"] for h in st["deep_route"]["handbooks"]],
                ["references/wechat-article.md", "references/gzh-typography.md"],
            )

    # ------------------------- 参数枚举与非法参数拒绝 -------------------------

    def test_mood_enum_matches_registry_and_mcp_schema(self) -> None:
        import compose as compose_mod
        import server as mcp_server
        import style_router

        reg = style_router.load_moods_registry()
        slugs = [m["slug"] for m in reg.get("moods", [])]
        self.assertEqual(len(slugs), 12)
        for slug in slugs:
            self.assertIn(slug, compose_mod.MOOD_ENUM)
            resolved, _match = style_router.resolve_mood(slug)
            self.assertIsNotNone(resolved)
            self.assertEqual(resolved["slug"], slug)
        for alias in style_router.MOOD_ALIASES:
            self.assertIn(alias, compose_mod.MOOD_ENUM)
        self.assertEqual(compose_mod.MOOD_ENUM, mcp_server.MOOD_ENUM)
        self.assertTrue(mcp_server.valid(
            {"title": "测试", "mood": "healing-warm", "layout": "split"}, mcp_server.brief
        ))
        self.assertTrue(mcp_server.valid(
            {"title": "测试", "mood": "治愈温暖"}, mcp_server.brief
        ))

    def test_new_scenario_invalid_mood_rejected_by_compose(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            rc, out, err = run_compose(
                {"title": "测试", "width": 540, "height": 720, "mood": "不存在的氛围"},
                tmp / "bad_mood",
                tmp,
            )
            self.assertEqual(rc, 1, err)
            data = json.loads(out.strip().splitlines()[-1])
            self.assertFalse(data["ok"])
            self.assertEqual(data["error"], "BAD_MOOD")

    def test_new_scenario_valid_mood_compose_matches_style_router(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            rc, out, err = run_compose(
                {"title": "氛围测试", "width": 540, "height": 720, "mood": "治愈温暖"},
                tmp / "ok_mood",
                tmp,
            )
            self.assertEqual(rc, 0, err + out)
            data = json.loads(out.strip().splitlines()[-1])
            self.assertTrue(data["ok"], data)
            self.assertEqual(data["mood_resolved"], "healing-warm")
            project_meta = json.loads((tmp / "ok_mood" / "project.json").read_text(encoding="utf-8"))
            self.assertEqual(project_meta["mood_resolved"], "healing-warm")

    def test_new_scenario_invalid_mcp_params_rejected(self) -> None:
        import server as mcp_server

        bad_mood = mcp_server.call_tool(
            "artboard_compose",
            {"brief": {"title": "测试", "mood": "不存在的氛围"}, "output": "p"},
        )
        self.assertEqual(bad_mood, {"ok": False, "error": "INVALID_PARAMS"})

        bad_brief_key = mcp_server.call_tool(
            "artboard_compose",
            {"brief": {"title": "测试", "budget": 1}, "output": "p"},
        )
        self.assertEqual(bad_brief_key, {"ok": False, "error": "INVALID_PARAMS"})

        bad_top_param = mcp_server.call_tool(
            "artboard_compose",
            {"brief": {"title": "测试"}, "output": "p", "kiln": "x"},
        )
        self.assertEqual(bad_top_param, {"ok": False, "error": "INVALID_PARAMS"})

        bad_layout = mcp_server.call_tool(
            "artboard_compose",
            {"brief": {"title": "测试", "layout": "invalid"}, "output": "p"},
        )
        self.assertEqual(bad_layout, {"ok": False, "error": "INVALID_PARAMS"})

    # ------------------------- 降级原因显式记录 & 知识卡校验 -------------------------

    def test_style_router_failure_and_empty_recommendation_are_reported(self) -> None:
        import context_engine
        import style_router

        with mock.patch.object(
            style_router, "route_style",
            side_effect=style_router.RouteError("BOOM", "测试故障"),
        ):
            state, _cards = context_engine._build_state(
                brief="抽象测试", fmt_raw="poster", size_raw="",
                style_raw="未知风格词", mood_raw="", assets_raw="", exclude_raw="",
                turn=1, mode=None,
            )
        self.assertTrue(state["degraded"])
        self.assertIn("BOOM", state["fallback_reason"])
        self.assertEqual(state["style_routing"]["error"], "BOOM")
        self.assertEqual(state["style_routing"]["engine"], "style_router.route_style")
        self.assertTrue(state["routing_reason"])

        with mock.patch.object(
            style_router, "route_style",
            return_value={"ok": True, "stage1": {"domain": "fallback"}, "stage2": {"recommendations": []}},
        ):
            state2, _cards2 = context_engine._build_state(
                brief="抽象测试", fmt_raw="poster", size_raw="",
                style_raw="未知风格词", mood_raw="", assets_raw="", exclude_raw="",
                turn=1, mode=None,
            )
        self.assertTrue(state2["degraded"])
        self.assertEqual(state2["style_routing"]["error"], "NO_RECOMMENDATION")
        self.assertIn("recommendations", state2["fallback_reason"])
        self.assertTrue(state2["routing_reason"])

    def test_unknown_mood_in_context_engine_marks_degraded_not_silent(self) -> None:
        d = self.route("--brief", "春季咖啡海报", "--format", "poster", "--mood", "不存在的氛围")
        self.assertTrue(d["degraded"])
        self.assertIn("UNKNOWN_MOOD", d["fallback_reason"])
        self.assertTrue(d["routing_reason"])

    def test_knowledge_cards_specialties_match_skill_routing_table(self) -> None:
        cards = json.loads((ROOT / "data" / "knowledge_cards.json").read_text(encoding="utf-8"))
        routes = {r.get("id"): r for r in cards.get("deep_routes", [])}
        skill_text = (ROOT / "SKILL.md").read_text(encoding="utf-8")
        for rid in ("map", "h5", "animation", "wechat_article"):
            card = routes.get(rid)
            self.assertIsNotNone(card, f"missing deep_route card {rid}")
            self.assertTrue(card.get("keywords"))
            self.assertTrue(card.get("handbooks"))
            for hb in card["handbooks"]:
                self.assertTrue((ROOT / hb).exists(), f"{rid} handbook missing: {hb}")
                self.assertIn(hb, skill_text, f"{rid} handbook not in SKILL.md routing table: {hb}")
        # fandom-support 不应再把泛化 banner 形状当作触发词
        fandom = routes["fandom-support"]
        self.assertNotIn("banner", [str(k).lower() for k in fandom.get("keywords", [])])
        self.assertEqual(fandom.get("formats", []), [])


if __name__ == "__main__":
    unittest.main()
