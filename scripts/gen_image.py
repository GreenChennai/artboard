"""artboard AI 生图统一入口(stdlib urllib;stdout 单行 JSON)。

  gen_image.py --check
  gen_image.py --prompt "…" [--provider auto|openai|gemini|seedream|together|codex]
               [--aspect 3:4] [--size 1024x1365] [--out out.png] [--ref ref.png] [--cache-dir .artboard/img-cache]

- 缓存:SHA-256(provider+prompt+size+ref MD5)命中即复用;旁写 <out>.provenance.json
- 质检:< 8KB / PIL 解不开 / 与 --ref MD5 相同 视为失败;比例误差 >5% 给 aspect_warning(--auto-crop 居中裁切)
  失败先重试 1 次再换下一个 provider
- --provider openai 支持 OPENAI_BASE_URL(兼容网关)
- 无可用 provider:exit 0,输出 status=MANUAL_PROMPT_CARD 的结构化提示词卡
"""
from __future__ import annotations

import argparse
import base64
import datetime as _dt
import hashlib
import json
import os
import shutil
import subprocess
import sys
import time
import urllib.request

KEYS = {"openai": "OPENAI_API_KEY", "gemini": "GEMINI_API_KEY", "seedream": "ARK_API_KEY", "together": "TOGETHER_API_KEY"}
ORDER = ["codex", "openai", "gemini", "seedream", "together"]
MIN_BYTES = 8 * 1024
ASPECT = {"1:1": (1024, 1024), "3:4": (1024, 1365), "4:3": (1365, 1024), "9:16": (1024, 1820),
          "16:9": (1820, 1024), "2:3": (1024, 1536), "3:2": (1536, 1024)}


def emit(o: dict) -> None:
    print(json.dumps(o, ensure_ascii=False))


def available() -> list[str]:
    out = ["codex"] if shutil.which("codex") else []
    return out + [p for p in ORDER[1:] if os.environ.get(KEYS[p])]


def _post(url: str, body: dict, headers: dict, timeout=180) -> dict:
    req = urllib.request.Request(url, data=json.dumps(body).encode(), method="POST",
                                 headers={"Content-Type": "application/json", **headers})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode())


def _fetch(url: str) -> bytes:
    with urllib.request.urlopen(url, timeout=120) as r:
        return r.read()


def _from_data(item: dict) -> bytes:
    if item.get("b64_json"):
        return base64.b64decode(item["b64_json"])
    return _fetch(item["url"])


def call(provider: str, prompt: str, w: int, h: int, out: str) -> bytes:
    if provider == "openai":
        base = os.environ.get("OPENAI_BASE_URL", "https://api.openai.com/v1").rstrip("/")
        size = "1024x1536" if h > w else ("1536x1024" if w > h else "1024x1024")
        d = _post(f"{base}/images/generations", {"model": os.environ.get("OPENAI_IMAGE_MODEL", "gpt-image-1"),
                  "prompt": prompt, "size": size, "n": 1}, {"Authorization": f"Bearer {os.environ[KEYS['openai']]}"})
        return _from_data(d["data"][0])
    if provider == "together":
        d = _post("https://api.together.xyz/v1/images/generations",
                  {"model": os.environ.get("TOGETHER_IMAGE_MODEL", "black-forest-labs/FLUX.1-schnell"),
                   "prompt": prompt, "width": w // 16 * 16, "height": h // 16 * 16, "n": 1, "response_format": "b64_json"},
                  {"Authorization": f"Bearer {os.environ[KEYS['together']]}"})
        return _from_data(d["data"][0])
    if provider == "seedream":
        d = _post("https://ark.cn-beijing.volces.com/api/v3/images/generations",
                  {"model": os.environ.get("ARK_IMAGE_MODEL", "doubao-seedream-4-0-250828"), "prompt": prompt,
                   "size": f"{w}x{h}", "response_format": "b64_json"},
                  {"Authorization": f"Bearer {os.environ[KEYS['seedream']]}"})
        return _from_data(d["data"][0])
    if provider == "gemini":
        model = os.environ.get("GEMINI_IMAGE_MODEL", "gemini-2.5-flash-image")
        d = _post(f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
                  {"contents": [{"parts": [{"text": prompt}]}]}, {"x-goog-api-key": os.environ[KEYS["gemini"]]})
        for part in d["candidates"][0]["content"]["parts"]:
            if "inlineData" in part:
                return base64.b64decode(part["inlineData"]["data"])
        raise RuntimeError("gemini 未返回图像")
    if provider == "codex":
        tmp = out + ".codex.png"
        subprocess.run(["codex", "exec", f"Generate an image ({w}x{h}) and save it to {tmp}: {prompt}"],
                       check=True, timeout=600, capture_output=True)
        data = open(tmp, "rb").read(); os.remove(tmp)
        return data
    raise ValueError(provider)


def manual_card(prompt: str, aspect: str, w: int, h: int, ref: str, out: str, errors: list) -> dict:
    """无可用 provider 时的结构化中英双语提示词卡:任选一种语言复制到外部生图工具。"""
    p = prompt.strip().rstrip("。.")
    safe_zh = "主体居中偏上,四周至少留 12% 空白作排版安全区,画面内不得出现任何文字、Logo、水印"
    safe_en = ("keep the subject centered slightly high, leave at least 12% clear margin on every side "
               "as a layout safe zone; no text, logos or watermarks anywhere in the image")
    prompt_zh = f"{p}。画幅比例 {aspect}({w}×{h})。{safe_zh}。高清 PNG,长边 ≥ 1536px。"
    prompt_en = f"{p}. Aspect ratio {aspect} ({w}x{h}). {safe_en.capitalize()}. High-resolution PNG, long side >= 1536px."
    if ref:
        prompt_zh += f" 参考图:{os.path.basename(ref)}(只借构图/色调,不得原样复制)。"
        prompt_en += f" Reference image: {os.path.basename(ref)} (borrow composition/tone only, do not copy it)."
    nxt = f'python scripts/gen_image.py --prompt "{p}" --aspect {aspect} --out "{out}"'
    return {"ok": True, "status": "MANUAL_PROMPT_CARD", "cmd": "gen_image",
            "card": {"prompt_zh": prompt_zh, "prompt_en": prompt_en, "prompt": prompt,
                     "aspect": aspect, "size": f"{w}x{h}", "reference": ref or None,
                     "target_path": out, "return_to": out,
                     "safe_zone_hint": f"{safe_zh} / {safe_en}",
                     "tools": ["即梦 / 豆包", "Midjourney", "ChatGPT 生图", "Gemini", "可灵 / 通义万相"],
                     "next_step_command": f"保存到 {out} 后继续:python scripts/cutout.py \"{out}\";"
                                          f"配好 Key 后也可重跑:{nxt}"},
            "errors": errors,
            "hint": "复制 card.prompt_zh 或 card.prompt_en 到任一生图工具,出图保存到 card.target_path,再按 card.next_step_command 继续"}


def validate_image(data: bytes, w: int, h: int, ref_md5: str, auto_crop: bool) -> tuple[bytes, dict]:
    """生成后质检:≥8KB、PIL 可解码、画幅比例误差 ≤5%(超差可居中裁切)、不得原样回传 --ref。"""
    import io
    if len(data) < MIN_BYTES:
        raise RuntimeError(f"图像仅 {len(data)}B < 8KB,疑似空图/错误页")
    if ref_md5 and hashlib.md5(data).hexdigest() == ref_md5:
        raise RuntimeError("返回图与 --ref 原图 MD5 相同,疑似原样回传")
    try:
        from PIL import Image
    except ImportError:
        return data, {"validated": "size_only", "hint": "pip install pillow 以启用图像头/比例校验"}
    try:
        Image.open(io.BytesIO(data)).verify()
        im = Image.open(io.BytesIO(data)); im.load()
    except Exception as exc:  # noqa: BLE001
        raise RuntimeError(f"无效图像头:{type(exc).__name__}") from exc
    iw, ih = im.size
    target, actual = w / h, iw / ih
    err = abs(actual / target - 1)
    info = {"validated": "pil", "actual_size": f"{iw}x{ih}", "aspect_error": round(err, 4)}
    if err > 0.05:
        if auto_crop:
            if actual > target:
                nw = round(ih * target); x0 = (iw - nw) // 2; box = (x0, 0, x0 + nw, ih)
            else:
                nh = round(iw / target); y0 = (ih - nh) // 2; box = (0, y0, iw, y0 + nh)
            im = im.crop(box); buf = io.BytesIO(); im.save(buf, "PNG"); data = buf.getvalue()
            info.update({"auto_cropped": True, "crop_box": list(box), "actual_size": f"{im.width}x{im.height}"})
        else:
            info["aspect_warning"] = (f"输出 {iw}x{ih} 与目标比例 {w}:{h} 误差 {err:.1%} > 5%;"
                                      "加 --auto-crop 居中裁切,或在排版层用 object-fit: cover")
    return data, info


def main() -> int:
    for s in (sys.stdout, sys.stderr):
        try: s.reconfigure(encoding="utf-8")
        except Exception: pass
    p = argparse.ArgumentParser(description="artboard AI 生图统一入口")
    p.add_argument("--check", action="store_true"); p.add_argument("--prompt", default="")
    p.add_argument("--provider", default="auto", choices=["auto"] + ORDER)
    p.add_argument("--aspect", default="3:4"); p.add_argument("--size", default="")
    p.add_argument("--out", default="gen.png"); p.add_argument("--ref", default="")
    p.add_argument("--cache-dir", default=os.path.join(".artboard", "img-cache"))
    p.add_argument("--auto-crop", action="store_true", help="画幅比例误差 >5%% 时居中裁切到 --aspect")
    a = p.parse_args()
    avail = available()
    if a.check:
        emit({"ok": True, "cmd": "check", "providers": avail,
              "keys": {k: bool(os.environ.get(v)) for k, v in KEYS.items()},
              "openai_base_url": os.environ.get("OPENAI_BASE_URL") or None,
              "fallback": None if avail else "MANUAL_PROMPT_CARD"}); return 0
    if not a.prompt.strip():
        emit({"ok": False, "error": "NO_PROMPT", "hint": "--prompt 必填(或 --check)"}); return 1
    if a.ref and not os.path.isfile(a.ref):
        emit({"ok": False, "error": "NOT_FOUND", "path": a.ref}); return 1
    if a.size:
        try: w, h = (int(x) for x in a.size.lower().split("x"))
        except ValueError: emit({"ok": False, "error": "BAD_SIZE", "hint": "如 1024x1365"}); return 1
    elif a.aspect in ASPECT:
        w, h = ASPECT[a.aspect]
    else:
        emit({"ok": False, "error": "BAD_ASPECT", "hint": f"可选 {', '.join(ASPECT)} 或用 --size"}); return 1
    ref_md5 = hashlib.md5(open(a.ref, "rb").read()).hexdigest() if a.ref else ""
    chain = avail if a.provider == "auto" else [x for x in [a.provider] if x in avail]
    errors: list = []
    if a.provider != "auto" and not chain:
        errors.append(f"{a.provider}: 未配置(缺 Key 或 CLI)")
    os.makedirs(a.cache_dir, exist_ok=True)
    for prov in chain:
        key = hashlib.sha256(json.dumps([prov, a.prompt, w, h, ref_md5]).encode()).hexdigest()
        cached = os.path.join(a.cache_dir, key + ".png")
        if os.path.isfile(cached) and os.path.getsize(cached) >= MIN_BYTES:
            os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
            shutil.copyfile(cached, a.out)
            emit({"ok": True, "status": "CACHED", "provider": prov, "out": a.out, "sha256": key}); return 0
        for attempt in (1, 2):
            try:
                data = call(prov, a.prompt, w, h, a.out)
                data, vinfo = validate_image(data, w, h, ref_md5, a.auto_crop)
                open(cached, "wb").write(data)
                os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
                open(a.out, "wb").write(data)
                prov_rec = {"provider": prov, "prompt": a.prompt, "size": f"{w}x{h}", "aspect": a.aspect,
                            "ref": a.ref or None, "ref_md5": ref_md5 or None, "sha256": key, "bytes": len(data),
                            "attempt": attempt, "ts": _dt.datetime.now().isoformat(timespec="seconds"), **vinfo}
                json.dump(prov_rec, open(a.out + ".provenance.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
                emit({"ok": True, "status": "GENERATED", **prov_rec, "out": a.out}); return 0
            except Exception as exc:  # noqa: BLE001
                errors.append(f"{prov}#{attempt}: {type(exc).__name__}: {str(exc)[:160]}")
                if attempt == 1:
                    time.sleep(2)
    emit(manual_card(a.prompt, a.aspect, w, h, a.ref, a.out, errors))
    return 0


if __name__ == "__main__":
    sys.exit(main())
