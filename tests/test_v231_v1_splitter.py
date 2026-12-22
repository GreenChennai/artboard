#!/usr/bin/env python3
"""Artboard V2.3.1 / V1 Verification Suite: board_splitter v2.

Covers:
  - multi-piece board splitting on synthetic light gradient / dark board
  - single artwork (and transparent RGBA artwork) not wrongly split
  - human overrides.json reuse by source SHA-256 (remove / add / merge / manual)
  - transparent cutout output (RGBA) with black/white composites + honesty flags
  - ground-truth evaluation arithmetic (precision / recall / IoU>=0.75)
  - CLI manifest contract
"""

from __future__ import annotations

import hashlib
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import board_splitter as bs  # noqa: E402


def _gradient_bg(w: int, h: int, top: tuple[int, int, int], bottom: tuple[int, int, int]) -> Image.Image:
    t = np.linspace(0.0, 1.0, h, dtype=np.float32)[:, None, None]
    top_a = np.array(top, dtype=np.float32)[None, None, :]
    bot_a = np.array(bottom, dtype=np.float32)[None, None, :]
    arr = (top_a * (1 - t) + bot_a * t)
    arr = np.repeat(arr, w, axis=1)
    rng = np.random.default_rng(7)
    arr = np.clip(arr + rng.normal(0, 2.2, arr.shape), 0, 255).astype(np.uint8)
    return Image.fromarray(arr, "RGB")


def _texture(im: Image.Image, box: tuple[int, int, int, int], c1: tuple[int, int, int],
             c2: tuple[int, int, int], seed: int = 3) -> None:
    """Dense pattern inside a box (simulates illustrated / busy item artwork)."""
    x1, y1, x2, y2 = box
    w, h = x2 - x1, y2 - y1
    rng = np.random.default_rng(seed)
    tile = Image.new("RGB", (w, h), c1)
    td = ImageDraw.Draw(tile)
    for i in range(0, h, max(6, h // 28)):
        mix = i / float(max(1, h))
        col = tuple(int(c1[k] * (1 - mix) + c2[k] * mix) for k in range(3))
        td.rectangle([0, i, w, i + max(3, h // 60)], fill=col)
    for _ in range(max(18, (w * h) // 1400)):
        cw = int(rng.integers(max(4, w // 16), max(8, w // 5)))
        ch = int(rng.integers(max(4, h // 16), max(8, h // 5)))
        rx = int(rng.integers(0, max(1, w - cw)))
        ry = int(rng.integers(0, max(1, h - ch)))
        cc = tuple(int(v) for v in rng.integers(20, 255, 3))
        if rng.random() < 0.5:
            td.ellipse([rx, ry, rx + cw, ry + ch], fill=cc)
        else:
            td.rectangle([rx, ry, rx + cw, ry + ch], fill=cc)
    # diagonal white bands
    for k in range(0, w + h, max(24, w // 5)):
        td.line([(k, 0), (k - h, h)], fill=(255, 255, 255), width=max(3, w // 40))
    im.paste(tile, (x1, y1))


def _add_card(img: Image.Image, box: tuple[int, int, int, int], c1: tuple[int, int, int],
              c2: tuple[int, int, int], ring: tuple[int, int, int], seed: int = 3) -> None:
    """Draw a vivid textured card with border ring, inner shapes and drop shadow."""
    x1, y1, x2, y2 = box
    dr = ImageDraw.Draw(img)
    shadow = Image.new("RGBA", img.size, (0, 0, 0, 0))
    sd = ImageDraw.Draw(shadow)
    sd.rounded_rectangle([x1 + 10, y1 + 14, x2 + 10, y2 + 14], radius=18, fill=(40, 20, 30, 80))
    shadow = shadow.filter(ImageFilter.GaussianBlur(9))
    img.paste(shadow, (0, 0), shadow)
    dr.rounded_rectangle([x1, y1, x2, y2], radius=18, fill=ring)
    _texture(img, (x1 + 10, y1 + 10, x2 - 10, y2 - 10), c1, c2, seed=seed)
    cd = ImageDraw.Draw(img)
    w, h = x2 - x1, y2 - y1
    cx, cy = x1 + w // 2, y1 + h // 2
    r = min(w, h) // 5
    cd.ellipse([cx - r, cy - r, cx + r, cy + r], fill=(255, 255, 255), outline=ring, width=5)
    cd.ellipse([cx - r // 2, cy - r // 2, cx + r // 2, cy + r // 2], fill=ring)
    cd.rectangle([x1 + 20, y1 + 18, x1 + w // 2 - 10, y1 + 36], fill=(255, 255, 255))
    cd.rectangle([x1 + 20, y2 - 44, x1 + w - 20, y2 - 26], fill=(255, 255, 255))
    # white inner frame contour (keeps the silhouette as one solid component)
    cd.rounded_rectangle([x1 + 5, y1 + 5, x2 - 5, y2 - 5], radius=14, outline=(255, 255, 255), width=4)


def make_light_board(path: Path, w: int = 1200, h: int = 900) -> Path:
    """Light gradient template board: header + footer chrome + 3 isolated cards."""
    img = _gradient_bg(w, h, (246, 226, 230), (236, 200, 212))
    # faint watermark blobs (low contrast, should be ignored)
    wm = Image.new("RGBA", img.size, (0, 0, 0, 0))
    wd = ImageDraw.Draw(wm)
    wd.ellipse([420, 250, 780, 650], outline=(230, 170, 185, 90), width=14)
    img.paste(wm, (0, 0), wm)
    _add_card(img, (70, 150, 500, 400), (255, 105, 140), (215, 40, 80), (190, 24, 60), seed=11)
    _add_card(img, (70, 500, 500, 810), (70, 200, 235), (30, 120, 200), (16, 78, 150), seed=12)
    _add_card(img, (620, 170, 1110, 500), (255, 205, 90), (250, 130, 60), (210, 90, 30), seed=13)
    dr = ImageDraw.Draw(img)
    # page header chrome (thin, top band) and footer line
    dr.rectangle([380, 26, 830, 58], fill=(170, 90, 110))
    dr.rectangle([440, 68, 760, 78], fill=(170, 100, 118))
    dr.rectangle([40, 28, 150, 62], fill=(170, 90, 110))
    dr.rectangle([180, 864, 1020, 882], fill=(150, 110, 122))
    img.save(path, quality=95)
    return path


def make_dark_board(path: Path, w: int = 1000, h: int = 800) -> Path:
    """Dark gradient board (purple night style) with 2 bright glowing cards."""
    img = _gradient_bg(w, h, (48, 34, 66), (28, 24, 48))
    _add_card(img, (70, 150, 450, 520), (120, 240, 220), (90, 110, 230), (220, 235, 255), seed=21)
    _add_card(img, (540, 190, 930, 560), (250, 170, 220), (110, 130, 240), (230, 240, 255), seed=22)
    dr = ImageDraw.Draw(img)
    dr.rectangle([330, 30, 690, 62], fill=(225, 225, 235))
    dr.rectangle([140, 752, 860, 772], fill=(220, 220, 230))
    img.save(path, quality=95)
    return path


def make_single_artwork(path: Path, w: int = 900, h: int = 1200) -> Path:
    """One large busy artwork (noise-filled illustration) on a soft template
    board: must stay single_verified and never be cut."""
    img = _gradient_bg(w, h, (248, 242, 228), (232, 220, 206))
    x1, y1, x2, y2 = 110, 170, 790, 1080
    rng = np.random.default_rng(31)
    noise = rng.integers(30, 256, (y2 - y1 - 20, x2 - x1 - 20, 3), dtype=np.uint8)
    art = Image.fromarray(noise, "RGB")
    mask = Image.new("L", art.size, 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, art.width - 1, art.height - 1], radius=20, fill=255)
    dr = ImageDraw.Draw(img)
    dr.rounded_rectangle([x1, y1, x2, y2], radius=28, fill=(255, 255, 255))
    img.paste(art, (x1 + 10, y1 + 10), mask)
    dr = ImageDraw.Draw(img)
    cx, cy = (x1 + x2) // 2, (y1 + y2) // 2
    dr.ellipse([cx - 150, cy - 150, cx + 150, cy + 150], fill=(255, 255, 255))
    dr.ellipse([cx - 90, cy - 90, cx + 90, cy + 90], fill=(236, 70, 120))
    dr.rectangle([x1 + 30, y1 + 26, x2 - 30, y1 + 70], fill=(255, 255, 255))
    dr.rectangle([x1 + 30, y2 - 76, x2 - 30, y2 - 34], fill=(255, 255, 255))
    img.save(path, quality=95)
    return path


def make_rgba_single(path: Path) -> Path:
    im = Image.new("RGBA", (400, 400), (0, 0, 0, 0))
    dr = ImageDraw.Draw(im)
    dr.ellipse([60, 60, 340, 340], fill=(255, 90, 130, 255))
    dr.ellipse([140, 140, 260, 260], fill=(255, 255, 255, 255))
    im.save(path)
    return path


def make_two_shape_board(path: Path, w: int = 900, h: int = 700) -> Path:
    """Near-white board with a red textured disc and a blue textured sticker."""
    img = _gradient_bg(w, h, (250, 250, 252), (240, 242, 246))
    dr = ImageDraw.Draw(img)
    # disc silhouette + dense texture clipped by a circular mask
    disc = Image.new("RGB", (240, 240), (235, 24, 60))
    _texture(disc, (0, 0, 240, 240), (235, 24, 60), (190, 20, 50), seed=41)
    m = Image.new("L", (240, 240), 0)
    ImageDraw.Draw(m).ellipse([0, 0, 239, 239], fill=255)
    img.paste(disc, (130, 180), m)
    ImageDraw.Draw(img).ellipse([130, 180, 370, 420], outline=(255, 255, 255), width=5)
    _texture(img, (540, 170, 820, 500), (30, 90, 220), (20, 60, 180), seed=42)
    ImageDraw.Draw(img).rounded_rectangle([540, 170, 820, 500], radius=24, outline=(255, 255, 255), width=5)
    img.save(path, quality=95)
    return path


class TestV231Splitter(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    # ---------------- multi-piece splitting --------------------------------
    def test_light_gradient_board_splits_three_pieces(self) -> None:
        src = make_light_board(self.tmp / "light_board.jpg")
        out = self.tmp / "out_light"
        res = bs.split_board_image(src, out)
        self.assertEqual(res["status"], "split")
        self.assertFalse(res["review_required"])
        self.assertEqual(res["piece_count"], 3)
        expected = [(70 / 1200, 150 / 900, 430 / 1200, 250 / 900),
                    (70 / 1200, 500 / 900, 430 / 1200, 310 / 900),
                    (620 / 1200, 170 / 900, 490 / 1200, 330 / 900)]
        got = [p["bbox_norm"] for p in res["pieces"]]
        for exp in expected:
            best = max(bs.box_iou(exp, g) for g in got)
            self.assertGreaterEqual(best, 0.80, f"expected box {exp} not matched, got {got}")
        for p in res["pieces"]:
            self.assertTrue(Path(p["path"]).exists())
            self.assertGreaterEqual(p["confidence"], 0.5)
            self.assertGreater(len(p["palette"]), 0)
        self.assertTrue(Path(res["overlay"]).exists())
        # chrome (header/footer) must be recorded and not returned as pieces
        self.assertGreaterEqual(len(res["chrome"]["excluded_components"]), 2)

    def test_dark_gradient_board_splits_two_pieces(self) -> None:
        src = make_dark_board(self.tmp / "dark_board.jpg")
        out = self.tmp / "out_dark"
        res = bs.split_board_image(src, out)
        self.assertEqual(res["status"], "split")
        self.assertEqual(res["piece_count"], 2)
        got = [p["bbox_norm"] for p in res["pieces"]]
        for exp in [(70 / 1000, 150 / 800, 380 / 1000, 370 / 800),
                    (540 / 1000, 190 / 800, 390 / 1000, 370 / 800)]:
            self.assertGreaterEqual(max(bs.box_iou(exp, g) for g in got), 0.78)

    # ---------------- single artworks must not be wrongly cut ----------------
    def test_single_artwork_is_single_verified(self) -> None:
        src = make_single_artwork(self.tmp / "single.jpg")
        res = bs.split_board_image(src, self.tmp / "out_single")
        self.assertEqual(res["status"], "single_verified")
        self.assertEqual(res["piece_count"], 1)
        self.assertEqual(res["pieces"][0]["state"], "single_verified")
        self.assertEqual(res["reasons"], [])

    def test_rgba_single_artwork_is_single_verified_via_alpha(self) -> None:
        src = make_rgba_single(self.tmp / "alpha.png")
        res = bs.split_board_image(src, self.tmp / "out_alpha")
        self.assertEqual(res["status"], "single_verified")
        self.assertEqual(res["piece_count"], 1)
        self.assertEqual(res["pieces"][0]["state"], "single_verified")

    # ---------------- cutout ------------------------------------------------
    def test_cutout_rgba_and_black_white_composites(self) -> None:
        src = make_two_shape_board(self.tmp / "two_shapes.jpg")
        out = self.tmp / "out_cut"
        res = bs.split_board_image(src, out, cutout=True)
        self.assertEqual(res["status"], "split")
        self.assertEqual(res["piece_count"], 2)
        for p in res["pieces"]:
            cut = p["cutout"]
            self.assertTrue(cut["visible_only"])
            self.assertFalse(cut["occluded_region_reconstructed"])
            self.assertEqual(cut["matte_quality"], "coarse_auto")
            self.assertIn("semi_transparent_pixel_ratio", cut)
            rgba_path = Path(cut["rgba"])
            on_black = Path(cut["on_black"])
            on_white = Path(cut["on_white"])
            self.assertTrue(rgba_path.exists() and on_black.exists() and on_white.exists())
            rgba = Image.open(rgba_path)
            self.assertEqual(rgba.mode, "RGBA")
            arr = np.array(rgba)
            self.assertEqual(arr.shape[2], 4)
            alpha = arr[:, :, 3]
            h, w = alpha.shape
            # transparent near corners, opaque near the centre of the piece
            corner = int(alpha[:3, :3].max())
            self.assertLessEqual(int(corner), 12, "cutout crop corner (padding) should be transparent")
            self.assertGreaterEqual(int(alpha[h // 2 - h // 8:h // 2 + h // 8, w // 2 - w // 8:w // 2 + w // 8].mean()), 200)
            # black / white backgrounds differ exactly by background colour
            blk = np.array(Image.open(on_black).convert("RGB"))
            wht = np.array(Image.open(on_white).convert("RGB"))
            self.assertLess(int(blk[2, 2].mean()), 40)
            self.assertGreater(int(wht[2, 2].mean()), 215)
            # centre pixel keeps the piece colour on both backgrounds
            cy, cx = h // 2, w // 2
            self.assertLess(int(np.abs(blk[cy, cx].astype(int) - wht[cy, cx].astype(int)).max()), 30)
        self.assertTrue(Path(res["cutout_sheet"]).exists())

    # ---------------- overrides by SHA-256 ----------------------------------
    def _override_manifest(self, src: Path, overrides: dict, out: Path) -> tuple[dict, int]:
        ov_file = self.tmp / f"overrides_{out.name}.json"
        ov_file.write_text(json.dumps(overrides, ensure_ascii=False), encoding="utf-8")
        proc = subprocess.run(
            [sys.executable, str(ROOT / "scripts" / "board_splitter.py"),
             "--input", str(src), "--out", str(out), "--overrides", str(ov_file)],
            capture_output=True, text=True, encoding="utf-8", check=False,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        return json.loads((out / "split_manifest.json").read_text(encoding="utf-8")), proc.returncode

    def test_overrides_remove_add_merge_and_sha_reuse(self) -> None:
        src = make_light_board(self.tmp / "ov_board.jpg")
        sha = hashlib.sha256(src.read_bytes()).hexdigest()
        # remove piece 3 + add a manual patch (补框)
        ov1 = {"by_sha256": {sha: {"remove": [3], "add": [[0.82, 0.72, 0.12, 0.10]], "note": "test add/remove"}}}
        out1 = self.tmp / "out_ov1"
        man, _ = self._override_manifest(src, ov1, out1)
        b = man["boards"][0]
        self.assertTrue(b["overrides_used"])
        self.assertEqual(b["piece_count"], 3)
        self.assertEqual([k["op"] for k in b["overrides_applied"]], ["remove", "add"])
        sources = [p["source"] for p in b["pieces"]]
        self.assertIn("override", sources)

        # same bytes under another filename -> same SHA-256 -> override reused
        renamed = self.tmp / "renamed_copy.jpg"
        renamed.write_bytes(src.read_bytes())
        out_ren = self.tmp / "out_renamed"
        ov_file = self.tmp / "overrides_ren.json"
        ov_file.write_text(json.dumps(ov1, ensure_ascii=False), encoding="utf-8")
        # put the override into the default location (out/overrides.json) to test auto-load
        out_ren.mkdir(parents=True, exist_ok=True)
        (out_ren / "overrides.json").write_text(json.dumps(ov1, ensure_ascii=False), encoding="utf-8")
        proc = subprocess.run(
            [sys.executable, str(ROOT / "scripts" / "board_splitter.py"),
             "--input", str(renamed), "--out", str(out_ren)],
            capture_output=True, text=True, encoding="utf-8", check=False,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        man_ren = json.loads((out_ren / "split_manifest.json").read_text(encoding="utf-8"))
        self.assertTrue(man_ren["boards"][0]["overrides_used"], "override must be reused by SHA-256, not filename")
        self.assertEqual(man_ren["boards"][0]["piece_count"], 3)

        # merge pieces 1+2 (人工合框)
        out2 = self.tmp / "out_ov2"
        man2, _ = self._override_manifest(src, {"by_sha256": {sha: {"merge": [[1, 2]]}}}, out2)
        b2 = man2["boards"][0]
        self.assertEqual(b2["piece_count"], 2)
        self.assertEqual(b2["overrides_applied"][0]["op"], "merge")
        merged = next(p for p in b2["pieces"] if p["source"] == "override")
        self.assertGreater(merged["bbox_norm"][2], 0.3)
        self.assertGreater(merged["bbox_norm"][3], 0.3)

        # full manual mode (人工判为单件)
        out3 = self.tmp / "out_ov3"
        man3, _ = self._override_manifest(
            src, {"by_sha256": {sha: {"manual_boxes": [[0.05, 0.14, 0.9, 0.76]], "force_status": "single_verified"}}}, out3)
        b3 = man3["boards"][0]
        self.assertEqual(b3["status"], "single_verified")
        self.assertEqual(b3["piece_count"], 1)

    # ---------------- evaluation arithmetic --------------------------------
    def test_evaluate_ground_truth_metrics(self) -> None:
        gt = {"images": {
            "board.jpg": {
                "group": "G", "page_type": "multi_piece_board",
                "targets": [
                    {"id": "t1", "label": "a", "bbox": [0.1, 0.1, 0.2, 0.2]},
                    {"id": "t2", "label": "b", "bbox": [0.6, 0.1, 0.2, 0.2]},
                    {"id": "t3", "label": "c", "bbox": [0.1, 0.6, 0.2, 0.2]},
                ],
            }}
        }
        boards = [{
            "file": "board.jpg", "rel_path": "board.jpg", "group": "G", "status": "split",
            "overrides_used": False,
            "pieces": [
                {"bbox_norm": [0.1, 0.1, 0.2, 0.2], "state": "ok", "confidence": 0.9},
                {"bbox_norm": [0.6, 0.1, 0.2, 0.2], "state": "ok", "confidence": 0.9},
                {"bbox_norm": [0.75, 0.7, 0.1, 0.1], "state": "ok", "confidence": 0.9},
            ],
        }]
        ev = bs.evaluate_against_ground_truth(boards, gt)
        tot = ev["total"]
        self.assertEqual((tot["tp"], tot["fp"], tot["fn"]), (2, 1, 1))
        self.assertEqual(tot["precision_frac"], "2/3")
        self.assertEqual(tot["recall_frac"], "2/3")
        self.assertEqual(tot["iou75_match_rate_frac"], "2/3")
        self.assertEqual(ev["per_board"][0]["missed"], ["t3"])

    # ---------------- CLI manifest -----------------------------------------
    def test_cli_directory_manifest_and_status_counts(self) -> None:
        d = self.tmp / "in"
        (d / "g1").mkdir(parents=True)
        make_two_shape_board(d / "g1" / "two.jpg")
        make_rgba_single(d / "g1" / "alpha.png")
        out = self.tmp / "cli_out"
        proc = subprocess.run(
            [sys.executable, str(ROOT / "scripts" / "board_splitter.py"), "--input", str(d), "--out", str(out)],
            capture_output=True, text=True, encoding="utf-8", check=False,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        brief = json.loads(proc.stdout.strip().splitlines()[-1])
        self.assertTrue(brief["ok"])
        self.assertEqual(brief["boards_processed"], 2)
        self.assertEqual(brief["status_counts"]["split"], 1)
        self.assertEqual(brief["status_counts"]["single_verified"], 1)
        man = json.loads((out / "split_manifest.json").read_text(encoding="utf-8"))
        self.assertEqual(len(man["boards"]), 2)
        self.assertEqual(man["version"], bs.VERSION)
        for b in man["boards"]:
            self.assertIn(b["status"], bs.STATUSES)
            self.assertTrue(Path(b["overlay"]).exists())
            self.assertEqual(b["piece_count"], len(b["pieces"]))


if __name__ == "__main__":
    unittest.main()
