#!/usr/bin/env python3
"""Artboard V2.3.1 UI-SLIM-R3 static contract checks.

Covers the R3 workspace-slimming rework:
  * 46px single topbar + no redundant page-title blocks under it
  * review station full-bleed iframe shell + floating micro actions + diagnostics
  * material lab 210px left sidebar (work select / 9 carriers in 2 groups / view+export)
  * material-viewer embed trimming (bottom hints moved into collapsible panel footer)
  * light editor 38px options bar + removed permanent hints
  * gallery compact 42px toolbar with carrier filter
  * 12px font floor in Studio styles, 14px body
  * built single-file dist freshness and markers
"""

from __future__ import annotations

import json
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FRONT = ROOT / "tools" / "studio" / "frontend" / "src"
DIST = ROOT / "tools" / "studio" / "dist" / "index.html"
MAT = ROOT / "tools" / "material-viewer"
R3_DIR = Path(r"D:\Github\_v231_runs\run-20261219-v231\UI_SLIM_R3")


def read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


class TestV231UISlimR3(unittest.TestCase):
    def test_product_version_remains_230(self) -> None:
        pkg = json.loads(read(ROOT / "tools" / "studio" / "frontend" / "package.json"))
        self.assertEqual(pkg["version"], "2.3.0")
        self.assertTrue((ROOT / "tools" / "studio" / "dist").is_dir())

    def test_topbar_46px_and_compact_toolbar_primitives(self) -> None:
        tokens = read(FRONT / "styles" / "tokens.css")
        self.assertRegex(tokens, r"--topbar-h:\s*46px")
        shell = read(FRONT / "styles" / "shell.css")
        self.assertIn(".compact-toolbar", shell)
        self.assertRegex(shell, r"\.compact-toolbar\s*\{[^}]*height:\s*42px")
        self.assertIn(".studio-content.is-embed", shell)
        self.assertIn(".studio-content.is-gallery", shell)
        app = read(FRONT / "App.tsx")
        self.assertIn("is-embed", app)
        self.assertIn("is-gallery", app)

    def test_review_station_full_bleed_iframe_shell(self) -> None:
        src = read(FRONT / "components" / "ReviewStationView.tsx")
        self.assertNotIn("page-title", src)
        self.assertNotIn("page-head", src)
        self.assertNotIn("embed-toolbar", src)
        self.assertNotIn("review-toolbar", src)
        self.assertNotIn("/__rv/review.html", src)  # no debug address strip in Studio chrome
        self.assertIn("review-float-actions", src)
        self.assertIn("review-refresh", src)
        self.assertIn("review-standalone", src)
        self.assertIn("embed=1", src)
        self.assertIn("review-static-notice", src)
        self.assertIn("review-service-unready", src)
        self.assertIn("request_seq", src)
        self.assertIn("studio:setTheme", src)
        css = read(FRONT / "styles" / "embed.css")
        self.assertIn(".embed-frame-full", css)
        self.assertIn("position: absolute; inset: 0;", css)
        self.assertIn(".review-float-actions", css)

    def test_material_lab_sidebar_9_carriers_and_actions(self) -> None:
        src = read(FRONT / "components" / "MaterialLabView.tsx")
        self.assertIn("material-sidebar", src)
        self.assertIn("ACG_CARRIERS", src)
        self.assertIn("PRINT_CARRIERS", src)
        for carrier in (
            "laser_ticket", "badge", "clear_card", "acrylic_standee",
            "poster_print", "folding_box", "gift_box", "pouch", "bottle_label",
        ):
            self.assertIn(carrier, src, f"missing carrier {carrier}")
        for hook in (
            "material-work-select", "material-fit-toggle", "material-effects-toggle",
            "material-export-png", "material-reset-view", "material-details",
            "studio:setCarrier", "studio:loadImage", "studio:setTheme", "request_seq",
        ):
            self.assertIn(hook, src, f"missing hook {hook}")
        self.assertNotIn("page-title", src)
        self.assertNotIn("embed-toolbar", src)
        self.assertNotIn("carrier-picker", src)
        css = read(FRONT / "styles" / "embed.css")
        self.assertRegex(css, r"grid-template-columns:\s*210px minmax\(0,\s*1fr\)")
        self.assertIn(".ms-carrier-list", css)
        self.assertIn(".material-stage", css)

    def test_material_viewer_embed_trimming(self) -> None:
        html = read(MAT / "index.html")
        self.assertIn("<details", html)
        self.assertIn("panel-footer-details", html)
        self.assertNotIn('<footer class="panel-footer">', html)
        css = read(MAT / "style.css")
        self.assertRegex(css, r"html\.studio-embed\s+\.stage-toolbar[^{]*\{[^}]*display:\s*none\s*!important")
        self.assertRegex(css, r"html\.studio-embed\s+\.top-actions[^{]*\{[^}]*display:\s*none\s*!important")
        self.assertRegex(css, r"html\.studio-embed\s+\.gesture-hint[^{]*\{[^}]*display:\s*none\s*!important")
        self.assertIn("html.studio-embed .panel-footer-details > summary", css)
        app = read(MAT / "app.js")
        for token in (
            "studio:exportPng", "studio:resetView", "studio:setOrbit", "studio:setSweep",
            "studio:savePreset", "studio:set_fit", "studio:set_effects",
            "auto_orbit: state.autoOrbit", "sweep: state.sweep",
            "'studio:setCarrier', 'set_fit_mode', 'set_fit', 'studio:set_fit'",
        ):
            self.assertIn(token, app, f"material-viewer protocol missing {token}")

    def test_light_editor_options_bar_38px_and_no_permanent_hints(self) -> None:
        css = read(FRONT / "styles" / "edit.css")
        self.assertRegex(css, r"\.edit-optionsbar\s*\{[^}]*height:\s*38px")
        self.assertRegex(css, r"\.edit-optionsbar\s*\{[^}]*min-height:\s*38px")
        self.assertNotIn("opt-clean-hint", css)
        bar = read(FRONT / "components" / "edit" / "OptionsBar.tsx")
        self.assertNotIn("opt-clean-hint", bar)
        self.assertNotIn("净屏预览 · 按 Tab 恢复", bar)
        for hook in ("edit-optionsbar", "edit-zoom-select", "edit-zoom-readout", "opt-x", "opt-w", "opt-clean-toggle"):
            self.assertIn(hook, bar)
        insp = read(FRONT / "components" / "edit" / "InspectorPanel.tsx")
        self.assertNotIn("选中图层后调整变换与对象属性", insp)
        self.assertNotIn("拖动任一选中元素将整体位移", insp)
        # PS/AI shortcuts remain intact
        hotkeys = read(FRONT / "components" / "edit" / "useEditHotkeys.ts")
        for key in ("'s'", "'z'", "'y'", "'0'", "'1'", "'='", "'-'", "BracketRight", "BracketLeft", "'v'", "'t'", "'h'", "'z'", "Tab"):
            self.assertIn(key, hotkeys)

    def test_gallery_wechat_settings_no_big_title_blocks(self) -> None:
        plist = read(FRONT / "components" / "gallery" / "ProjectList.tsx")
        self.assertNotIn("page-title", plist)
        self.assertNotIn("page-head", plist)
        for token in ("gallery-toolbar", "gallery-carrier-filter", "compact-toolbar", "projectMediaTags", "全部载体"):
            self.assertIn(token, plist)
        detail = read(FRONT / "components" / "gallery" / "ProjectDetail.tsx")
        self.assertIn("detail-toolbar-compact", detail)
        self.assertIn("detail-title", detail)
        self.assertNotIn('className="page-title"', detail)
        wechat = read(FRONT / "components" / "WeChatOABridgeView.tsx")
        self.assertNotIn("page-title", wechat)
        self.assertNotIn("page-head", wechat)
        self.assertIn("wechat-toolbar", wechat)
        for width in ("375", "430", "677"):
            self.assertIn(width, wechat)
        settings = read(FRONT / "components" / "SettingsView.tsx")
        self.assertNotIn("page-title", settings)
        self.assertNotIn("page-head", settings)
        self.assertIn("compact-toolbar", settings)
        self.assertIn("diag-card", settings)

    def test_font_floor_12px_in_studio_styles(self) -> None:
        css_files = [FRONT / "styles.css", *sorted((FRONT / "styles").glob("*.css"))]
        below: list[tuple[str, str, float]] = []
        for path in css_files:
            text = read(path)
            for m in re.finditer(r"font-size:\s*([0-9.]+)px", text):
                if float(m.group(1)) < 12:
                    below.append((path.name, m.group(0), float(m.group(1))))
            for m in re.finditer(r"font:\s*[^;{}]*?\b([0-9.]+)px\s*/", text):
                if float(m.group(1)) < 12:
                    below.append((path.name, m.group(0), float(m.group(1))))
        self.assertEqual(below, [], f"Sub-12px font declarations in Studio styles: {below}")
        tokens = read(FRONT / "styles" / "tokens.css")
        self.assertRegex(tokens, r"font-size:\s*14px")

    def test_dist_is_fresh_single_file_with_r3_markers(self) -> None:
        self.assertTrue(DIST.exists(), "dist/index.html must exist")
        html = read(DIST)
        self.assertGreater(len(html.encode("utf-8")), 300_000)
        for marker in ("material-sidebar", "review-float-actions", "gallery-toolbar", "gallery-carrier-filter", "detail-toolbar-compact", "ms-details"):
            self.assertIn(marker, html, f"dist missing R3 marker {marker}")
        self.assertIsNone(re.search(r'(?:src|href)="\./?assets/', html), "dist must be a self-contained single file")
        dist_mtime = DIST.stat().st_mtime
        for rel in (
            "App.tsx", "components/ReviewStationView.tsx", "components/MaterialLabView.tsx",
            "components/gallery/ProjectList.tsx", "components/gallery/ProjectDetail.tsx",
            "components/edit/OptionsBar.tsx", "components/WeChatOABridgeView.tsx",
            "styles/tokens.css", "styles/shell.css", "styles/embed.css", "styles/edit.css", "styles/gallery.css",
        ):
            src_mtime = (FRONT / rel).stat().st_mtime
            self.assertGreaterEqual(dist_mtime + 1.0, src_mtime, f"dist is older than source {rel}; rebuild required")

    def test_r3_verification_evidence_all_green_if_present(self) -> None:
        results = R3_DIR / "verify_results.json"
        if not results.exists():
            self.skipTest("R3 verification evidence not generated in this environment")
        data = json.loads(read(results))
        self.assertIsNone(data.get("fatal"), f"verification fatal: {data.get('fatal')}")
        summary = data.get("summary") or {}
        self.assertEqual(summary.get("failed"), 0, f"verification failures: {[i['name'] for i in summary.get('items', []) if not i['pass']]}")
        self.assertGreaterEqual(summary.get("passed", 0), 200)
        self.assertTrue((R3_DIR / "review_sheets" / "studio_slim_workspace_r3.jpg").exists())


if __name__ == "__main__":
    unittest.main()
