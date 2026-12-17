"""artboard 能力探测:1 次输出本机可用的生图/素材/渲染能力 + 推荐素材路线(stdout 单行 JSON)。

只做本地探测(环境变量 / PATH / import),不发网络请求,不打印 Key 值。

素材路线优先级(6 级):
  1 agent-native   当前 Agent 自带生图(由 Agent 自述,脚本无法探测,--agent-native 声明)
  2 codex-cli      本机 codex CLI
  3 skill-mcp      已装生图 Skill/MCP(--skill-mcp 声明)
  4 api-key        OPENAI/GEMINI/ARK/TOGETHER Key → gen_image.py
  5 stock          PEXELS/PIXABAY Key → 免版税图库
  6 manual-card    结构化提示词卡,用户自行生图回传
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import os
import shutil
import sys

KEYS = {"openai": "OPENAI_API_KEY", "gemini": "GEMINI_API_KEY", "seedream": "ARK_API_KEY",
        "together": "TOGETHER_API_KEY", "pexels": "PEXELS_API_KEY", "pixabay": "PIXABAY_API_KEY"}
LIBS = {"pil": "PIL", "numpy": "numpy", "fonttools": "fontTools", "rembg": "rembg", "playwright": "playwright"}


def _has(mod: str) -> bool:
    try:
        return importlib.util.find_spec(mod) is not None
    except Exception:
        return False


def detect(agent_native: bool = False, skill_mcp: bool = False) -> dict:
    keys = {k: bool(os.environ.get(v)) for k, v in KEYS.items()}
    libs = {k: _has(v) for k, v in LIBS.items()}
    from _runtime import discover
    local = discover()
    bins = {"codex": bool(shutil.which("codex")), "ffmpeg": local['ffmpeg']['available'],
            "kiln": local['kiln_cli_exe']['available'], "chromium": local['chromium']['available'],
            "arachne": local['arachne_cli']['available']}
    gen = [p for p in ("openai", "gemini", "seedream", "together") if keys[p]]
    if agent_native:
        route = "agent-native"
    elif bins["codex"]:
        route = "codex-cli"
    elif skill_mcp:
        route = "skill-mcp"
    elif gen:
        route = "api-key"
    elif keys["pexels"] or keys["pixabay"]:
        route = "stock"
    else:
        route = "manual-card"
    nxt = {"agent-native": "直接用 Agent 生图,再 cutout.py / match-tone 融版",
           "codex-cli": "python scripts/gen_image.py --provider codex --prompt …",
           "skill-mcp": "调用已装生图 Skill/MCP",
           "api-key": f"python scripts/gen_image.py --provider {gen[0] if gen else 'auto'} --prompt …",
           "stock": "从 Pexels/Pixabay 取免版税图(注意署名要求)",
           "manual-card": "python scripts/gen_image.py --prompt … 会输出 MANUAL_PROMPT_CARD,交用户生图回传"}[route]
    return {"ok": True, "cmd": "capabilities", "api_keys": keys, "libs": libs, "bins": bins,
            "image_providers": gen, "recommended_asset_route": route, "next": nxt,
            "render": "playwright" if libs["playwright"] else ("kiln" if bins["kiln"] else "none")}


def main() -> int:
    for s in (sys.stdout, sys.stderr):
        try: s.reconfigure(encoding="utf-8")
        except Exception: pass
    p = argparse.ArgumentParser(description="artboard 本机能力探测")
    p.add_argument("--agent-native", action="store_true", help="声明当前 Agent 自带生图")
    p.add_argument("--skill-mcp", action="store_true", help="声明已装生图 Skill/MCP")
    a = p.parse_args()
    print(json.dumps(detect(a.agent_native, a.skill_mcp), ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
