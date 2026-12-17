# -*- coding: utf-8 -*-
"""统一 CLI 自解释契约：--schema / --example / --brief。

- add_contract_args(parser, ...) 给 argparse 解析器追加三个契约参数；
- maybe_handle_contract(args) 解析后处理 --schema/--example 并激活 --brief；
- prehandle_argv(argv, ...) 在 argparse 之前预扫描（适合子命令/必需参数/冲突参数脚本）；
- compact_payload(data) 生成紧凑 JSON 结构；emit_json(data) 按当前 brief 状态输出。

契约输出始终为单行 JSON。schema/example 使用统一信封：
  {"ok": true, "script": "...", "kind": "schema", "schema": {...}}
  {"ok": true, "script": "...", "kind": "example", "example": {...}}
"""
from __future__ import annotations

import argparse
import json
import sys

STATE = {"brief": False}

MAX_STR = 320
MAX_LIST = 12
# 长输出/调试细节在 brief 模式下省略；保留 ok/error/关键产物路径与计数。
_DROP_KEYS = {
    "raw", "debug", "trace", "stdout", "stderr", "html", "html_excerpt",
    "metrics", "dom", "dom_metrics", "compared", "fingerprint", "receipt_raw",
}


def _emit(data) -> None:
    print(json.dumps(data, ensure_ascii=False))


def compact_payload(data, *, max_str: int = MAX_STR, max_list: int = MAX_LIST, _depth: int = 0):
    """递归压缩大对象：截断长字符串与长列表，丢弃调试字段与空值。"""
    if data is None:
        return None
    if isinstance(data, bool) or isinstance(data, int):
        return data
    if isinstance(data, float):
        try:
            return round(data, 4)
        except (OverflowError, ValueError):
            return data
    if isinstance(data, str):
        if len(data) <= max_str:
            return data
        return data[: max(0, max_str - 1)] + "…"
    if isinstance(data, dict):
        out = {}
        for k, v in data.items():
            if k in _DROP_KEYS:
                continue
            if _depth >= 5:
                continue
            cv = compact_payload(v, max_str=max_str, max_list=max_list, _depth=_depth + 1)
            if cv is None:
                continue
            if k not in ("ok", "pass", "revision") and isinstance(cv, (str, list, dict)) and len(cv) == 0:
                continue
            out[k] = cv
        return out
    if isinstance(data, (list, tuple)):
        if _depth >= 5:
            return []
        seq = list(data)
        # 纯标量列表（如 command/argv）保留完整，避免截断命令/参数；结构列表按 max_list 截断。
        scalar_only = all(not isinstance(x, (dict, list, tuple)) for x in seq)
        limit = max(max_list * 4, 80) if scalar_only else max_list
        items = [compact_payload(x, max_str=max_str, max_list=max_list, _depth=_depth + 1)
                 for x in seq[:limit]]
        if len(seq) > limit:
            items.append({"_truncated": len(seq) - limit})
        return items
    return data


def emit_json(data, brief: bool | None = None) -> None:
    """按当前 brief 状态（或显式 brief）输出单行 JSON。"""
    b = STATE["brief"] if brief is None else bool(brief)
    _emit(compact_payload(data) if b else data)


def _schema_envelope(script: str, schema) -> dict:
    return {"ok": True, "script": script, "kind": "schema", "schema": schema}


def _example_envelope(script: str, example) -> dict:
    return {"ok": True, "script": script, "kind": "example", "example": example}


def add_contract_args(parser, *, script: str | None = None, schema=None, example=None,
                      add_brief: bool = True):
    """向 argparse parser 追加 --schema / --example / --brief。"""
    parser.add_argument("--schema", action="store_true",
                        help="输出本脚本的机器可读契约(JSON)后退出")
    parser.add_argument("--example", action="store_true",
                        help="输出本脚本的调用示例(JSON)后退出")
    if add_brief:
        parser.add_argument("--brief", dest="brief", action="store_true",
                            help="紧凑 JSON 输出(截断长列表/长字符串与调试字段)")
    parser.set_defaults(_contract_script=script or getattr(parser, "prog", ""),
                        _contract_schema=schema, _contract_example=example)
    return parser


def maybe_handle_contract(args, *, script: str | None = None, schema=None, example=None) -> bool:
    """处理 argparse 解析后的契约参数。返回 True 表示已输出 schema/example 应退出。"""
    if getattr(args, "schema", False):
        data_schema = schema if schema is not None else getattr(args, "_contract_schema", None)
        script_name = script or getattr(args, "_contract_script", "") or "script"
        _emit(_schema_envelope(script_name, data_schema or {}))
        return True
    if getattr(args, "example", False):
        data_example = example if example is not None else getattr(args, "_contract_example", None)
        script_name = script or getattr(args, "_contract_script", "") or "script"
        _emit(_example_envelope(script_name, data_example or {}))
        return True
    brief_val = getattr(args, "brief", False)
    if isinstance(brief_val, bool):
        STATE["brief"] = brief_val
    return False


def prehandle_argv(argv, *, script: str | None = None, schema=None, example=None,
                   brief_takes_value: bool = False):
    """argparse 前预扫描契约参数。

    返回 (handled_exit_code | None, rest_argv, flags)。若命中 --schema/--example，
    handled_exit_code 为 0 且已输出契约信封；否则为 None，并把 rest_argv 交给原解析器。
    brief_takes_value=True 时，带值的 --brief <path> 保留给原脚本（如 compose.py）；
    仅当不带值（末尾或下一项以 '-' 开头）才视为紧凑输出开关。
    """
    tokens = list(argv)
    want_schema = want_example = want_brief = False
    rest: list[str] = []
    i = 0
    while i < len(tokens):
        t = tokens[i]
        if t == "--schema":
            want_schema = True
            i += 1
            continue
        if t == "--example":
            want_example = True
            i += 1
            continue
        if t == "--brief":
            if brief_takes_value and i + 1 < len(tokens) and not tokens[i + 1].startswith("-"):
                rest.append(t)
                rest.append(tokens[i + 1])
                i += 2
                continue
            want_brief = True
            i += 1
            continue
        rest.append(t)
        i += 1
    flags = {"brief": want_brief, "schema": want_schema, "example": want_example}
    script_name = script or "script"
    if want_schema:
        _emit(_schema_envelope(script_name, schema or {}))
        return 0, rest, flags
    if want_example:
        _emit(_example_envelope(script_name, example or {}))
        return 0, rest, flags
    STATE["brief"] = want_brief
    return None, rest, flags


def set_brief(value: bool) -> None:
    STATE["brief"] = bool(value)


def is_brief() -> bool:
    return bool(STATE["brief"])


if __name__ == "__main__":  # pragma: no cover - 自检
    _emit({"ok": True, "module": "_cli_contract",
           "functions": ["add_contract_args", "maybe_handle_contract", "prehandle_argv",
                         "compact_payload", "emit_json"]})
    sys.exit(0)
