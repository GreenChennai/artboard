"""本地工具路径探测（工作目录、Kiln、浏览器与 FFmpeg）。"""
import os
from pathlib import Path
import shutil
import sys

import _config as c
from _paths import find_edge, find_chrome


def discover(config=None):
    data = c.read_config() if config is None else config
    parent = Path(c.SKILL_DIR).parent
    roots = list(dict.fromkeys([parent, Path(c.WORKSPACE), parent.parent]))
    tools = [p / 'artboard-tools' / 'Kiln-noGUI-CLI.exe' for p in roots]
    ff = [shutil.which('ffmpeg'), os.environ.get('FFMPEG_BIN'), os.environ.get('WPI_FFMPEG')]
    for root in (Path(sys.executable).parent.parent, parent / 'SDKLib'):
        ff.extend(sorted((root / 'ffmpeg').glob('*/bin/ffmpeg.exe'), reverse=True))
    options = {
        'kiln_cli_exe': [*tools, shutil.which('kiln-cli'),
                         *(p / 'Kiln' / 'target/release/kiln-cli.exe' for p in roots),
                         *(p / 'Kiln' / 'dist/Kiln-noGUI-CLI.exe' for p in roots),
                         *(p / 'VellumBench' / 'target/release/kiln-cli.exe' for p in roots),
                         *(p / 'VellumBench' / 'dist/Kiln-noGUI-CLI.exe' for p in roots)],
        'ffmpeg': ff,
        'chromium': [os.environ.get('VB_BROWSER_PATH'), find_edge(), find_chrome(), shutil.which('chromium'), shutil.which('google-chrome')],
        'studio_dir': [Path(c.near_workspace('artboard-studio'))],
        'arachne_cli': [shutil.which('arachne'), shutil.which('arachne.exe'), os.environ.get('ARACHNE_BIN'),
                        *(p / 'artboard-tools' / 'arachne.exe' for p in roots),
                        *(p / 'arachne' / 'target/release/arachne.exe' for p in roots),
                        *(p / 'arachne' / 'target/release/arachne' for p in roots)],
    }
    result = {}
    for key, candidates in options.items():
        check = os.path.isdir if key == 'studio_dir' else os.path.isfile
        env = os.environ.get(c.ENV_MAP[key])
        value = env or data.get(key)
        source = 'env' if env else 'config' if value else 'auto'
        if not value:
            value = next((str(p) for p in candidates if p and check(p)), '')
        result[key] = {'path': value if isinstance(value, str) else '', 'source': source,
                       'available': isinstance(value, str) and check(value)}
    return result


def tool(key):
    entry = discover()[key]
    return entry['path'] if entry['available'] else ''
