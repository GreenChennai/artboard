"""共享配置：环境覆盖只读，损坏的原文件不允许被写回。"""
import json
import os
from pathlib import Path
import sys
import tempfile
import time

SKILL_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if getattr(sys, 'frozen', False):
    SKILL_DIR = next((str(p) for p in Path(sys.executable).parents
                      if (p / 'config.example.json').is_file() and (p / 'SKILL.md').is_file()), '')
CONFIG_PATH = os.path.join(SKILL_DIR, 'config.json')
WORKSPACE = os.path.dirname(os.path.dirname(os.path.dirname(SKILL_DIR)))


def near_workspace(name: str) -> str:
    return os.path.join(WORKSPACE, name)


ENV_MAP = {
    "kiln_cli_exe": "ARTBOARD_KILN_CLI",
    "studio_dir": "ARTBOARD_STUDIO",
    "ffmpeg": "ARTBOARD_FFMPEG",
    "chromium": "ARTBOARD_CHROMIUM",
    "pexels_key": "ARTBOARD_PEXELS_KEY",
    "pixabay_key": "ARTBOARD_PIXABAY_KEY",
    "huaban_cookie": "HUABAN_COOKIE",
    "iconfont_cookie": "ARTBOARD_ICONFONT_COOKIE",
    "pinterest_cookie": "PINTEREST_COOKIE",
    "proxy": "ARTBOARD_PROXY",
    "proxy_enabled": "ARTBOARD_PROXY_ENABLED",
    "vision_mode": "ARTBOARD_VISION_MODE",
    "vqa_path": "ARTBOARD_VQA",
    "ocr_path": "ARTBOARD_OCR",
    "arachne_cli": "ARTBOARD_ARACHNE_CLI",
}
FIELDS = {
    'studio_dir': ('工作目录', 'dir'), 'kiln_cli_exe': ('Kiln', 'file'),
    'ffmpeg': ('FFmpeg', 'file'), 'chromium': ('浏览器', 'file'),
    'arachne_cli': ('Arachne 3D CLI', 'file'),
    'vision_mode': ('视觉模式', 'mode'), 'vqa_path': ('本地 VQA', 'dir'), 'ocr_path': ('本地 OCR', 'dir'),
    'proxy_enabled': ('启用代理', 'bool'), 'proxy': ('代理地址', 'secret'),
    'mcp_enabled': ('启用 MCP', 'bool'), 'bridge_port': ('Bridge 端口', 'int'),
    'bridge_token_ttl': ('会话秒数', 'int'), 'pexels_key': ('Pexels Key', 'secret'),
    'pixabay_key': ('Pixabay Key', 'secret'), 'huaban_cookie': ('花瓣 Cookie', 'secret'),
    'iconfont_cookie': ('Iconfont Cookie', 'secret'), 'pinterest_cookie': ('Pinterest Cookie', 'secret'),
}
DEFAULTS = {'vision_mode': 'auto', 'bridge_port': 0, 'bridge_token_ttl': 900,
            'proxy_enabled': False, 'mcp_enabled': False}
_cache = _bad_config = None


def _unique(pairs):
    out = {}
    for key, val in pairs:
        if key in out:
            raise ValueError('字段重复')
        out[key] = val
    return out


def read_config(path=None):
    try:
        data = json.loads(Path(path or CONFIG_PATH).read_text(encoding='utf-8-sig'), object_pairs_hook=_unique)
    except FileNotFoundError:
        return {}
    if not isinstance(data, dict):
        raise ValueError('配置根节点必须为对象')
    return data


def _load():
    global _cache, _bad_config
    if _cache is None:
        try:
            _cache = read_config()
        except (OSError, ValueError) as e:
            _cache = {}
            _bad_config = f'第 {e.lineno} 行第 {e.colno} 列' if isinstance(e, json.JSONDecodeError) else type(e).__name__
            print(f'[FATAL] config.json 读取失败：{_bad_config}', file=sys.stderr)
    return _cache


def config_error():
    _load()
    return _bad_config or ''


def cfg_raw(key, default=None):
    v = os.environ.get(ENV_MAP.get(key, '')) or _load().get(key)
    return default if v is None else v


def cfg(key, default=''):
    v = cfg_raw(key)
    if isinstance(v, bool):
        return 'true' if v else default
    return default if v is None or v == '' else str(v)


def proxy_active():
    enabled = str(cfg_raw('proxy_enabled', False)).strip().lower()
    return (cfg('proxy') or None) if enabled in ('1', 'true', 'yes', 'on') else None


def parse_updates(text: str) -> dict:
    text = text.lstrip('﻿').strip()
    if text.startswith('{'):
        obj = json.loads(text, object_pairs_hook=_unique)
    else:
        pairs = []
        for i, line in enumerate(text.splitlines(), 1):
            if not line.strip() or line.lstrip().startswith('#'):
                continue
            k, sep, v = line.partition('=')
            if not sep:
                raise ValueError(f'第 {i} 行缺少等号')
            pairs.append((k.strip(), v.strip()))
        obj = _unique(pairs)
    result = {}
    for k, v in obj.items():
        if k == '_comment':
            continue
        if k not in FIELDS:
            raise ValueError('含未知配置项，请核对键名')
        kind = FIELDS[k][1]
        if v == '' and kind == 'secret':
            continue
        if kind == 'bool':
            flag = str(v).lower()
            if flag not in ('true', 'false', '0', '1', 'on', 'off', 'yes', 'no'):
                raise ValueError(f'{k} 需要布尔值')
            v = flag in ('true', '1', 'yes', 'on')
        elif kind == 'int':
            lo, hi = (0, 65535) if k == 'bridge_port' else (1, 86400)
            if not str(v).isdecimal() or len(str(v)) > 6 or not lo <= int(v) <= hi:
                raise ValueError(f'{k} 应为 {lo} 至 {hi} 的整数')
            v = int(v)
        elif not isinstance(v, str) or '\x00' in v or '\n' in v or '\r' in v:
            raise ValueError(f'{k} 需要单行文本')
        elif kind == 'mode' and v not in ('auto', 'local'):
            raise ValueError('vision_mode 应为 auto 或 local')
        elif kind in ('file', 'dir') and v:
            path = Path(v).expanduser()
            if not path.is_absolute() or not (path.is_file() if kind == 'file' else path.is_dir()):
                raise ValueError(f'{k} 请指定存在的绝对路径')
            v = str(path)
        result[k] = v
    return result


def write_config(data: dict, path: str = '') -> str:
    global _cache, _bad_config
    target = Path(path or CONFIG_PATH).absolute()
    target.parent.mkdir(parents=True, exist_ok=True)
    lock = target.with_suffix(target.suffix + '.lock')
    deadline = time.monotonic() + 3
    while True:
        try:
            lock.touch(exist_ok=False)
            break
        except FileExistsError:
            if time.monotonic() >= deadline:
                raise TimeoutError('配置写入锁被占用')
            time.sleep(0.025)
    tmp = None
    try:
        merged = read_config(target)
        merged.update(data)
        encoding = 'utf-8'
        if target.exists():
            with target.open('rb') as original:
                if original.read(3) == b'\xef\xbb\xbf':
                    encoding = 'utf-8-sig'
        with tempfile.NamedTemporaryFile('w', dir=target.parent, encoding=encoding, delete=False) as f:
            tmp = Path(f.name)
            json.dump(merged, f, ensure_ascii=False, indent=2, allow_nan=False)
            f.write('\n')
        os.replace(tmp, target)
        _cache = _bad_config = None
        return str(target)
    finally:
        lock.unlink(missing_ok=True)
        if tmp:
            tmp.unlink(missing_ok=True)
