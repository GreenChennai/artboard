"""检测本机依赖，或从标准输入批量导入配置；默认只预览键名。"""
import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _config as c
from _runtime import discover


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('action', choices=('detect', 'import'))
    p.add_argument('--config', default=c.CONFIG_PATH)
    p.add_argument('--apply', action='store_true')
    p.add_argument('--clear', action='append', default=[], choices=list(c.FIELDS))
    a = p.parse_args()
    try:
        old = c.read_config(a.config)
        if a.action == 'detect':
            result = dict(ok=True, tools=discover(old), configured=sorted(k for k in c.FIELDS if old.get(k)), saved=False)
        else:
            changes = c.parse_updates(sys.stdin.buffer.read().decode('utf-8-sig'))
            for key in a.clear:
                changes[key] = c.DEFAULTS.get(key, '')
            changes = {k: v for k, v in changes.items() if old.get(k) != v}
            if a.apply and changes:
                c.write_config(changes, a.config)
            result = dict(ok=True, keys=sorted(changes), saved=bool(a.apply and changes))
    except (OSError, ValueError) as e:
        result = dict(ok=False, error='CONFIG_INVALID', detail=str(e) if type(e) is ValueError else type(e).__name__)
    print(json.dumps(result))
    return 0 if result['ok'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
