"""artboard 字体按需下载:读 fonts/download.json,把本地缺失的字体取回。

用法:
  python fetch_font.py              # 列出全部字体的本地状态
  python fetch_font.py --all        # 一键下载清单中全部缺失字体(带镜像兜底与低速熔断)
  python fetch_font.py <目录名>...  # 下载指定字体(如 misans alibaba-puhuiti)

说明:
- 仓库只随附代表字体(in_repo=true);其余字体按需下载,文件落在 fonts/<目录>/。
- 统一复用 _download.py:支持原子 .part 写盘、死代理自动跳过、GitHub 加速镜像兜底与低速熔断。
- --all 时单个字体失败不会阻断其余字体,末尾汇总成功/跳过/失败列表与一键重试命令。
"""

import json
import os
import sys
import zipfile

SKILL_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPTS_DIR = os.path.dirname(os.path.abspath(__file__))
if SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, SCRIPTS_DIR)

FONTS_DIR = os.path.join(SKILL_DIR, "fonts")
MANIFEST = os.path.join(FONTS_DIR, "download.json")
FONT_TIMEOUT = 90  # 单字体文件超时(秒);配合 _download.py 低速熔断避免单文件长时间卡死


def emit(obj: dict) -> None:
    print(json.dumps(obj, ensure_ascii=False))


def load_manifest() -> dict:
    with open(MANIFEST, encoding="utf-8") as f:
        raw = json.load(f)
    return {k: v for k, v in raw.items() if not k.startswith("_")}


def local_state(entry: dict, d: str) -> tuple[bool, list[str]]:
    missing = [
        f for f in entry.get("files", [])
        if not os.path.isfile(os.path.join(FONTS_DIR, d, f))
    ]
    return (not missing), missing


def _zip_names(z: zipfile.ZipFile) -> list[str]:
    out = []
    for info in z.infolist():
        name = info.filename
        if info.flag_bits & 0x800:  # UTF-8 标志位,名字已是正确的
            out.append(name)
            continue
        try:  # 无标志时 zipfile 按 cp437 解码;原始字节可能是 UTF-8 或 GBK
            raw = name.encode("cp437")
            out.append(raw.decode("utf-8"))
        except UnicodeDecodeError:
            try:
                out.append(raw.decode("gbk"))
            except (UnicodeEncodeError, UnicodeDecodeError):
                out.append(name)
    return out


def fetch(d: str, entry: dict, timeout: float = FONT_TIMEOUT) -> str:
    """下载单个字体目录,返回状态描述。已有完整文件则跳过。"""
    ok, _ = local_state(entry, d)
    if ok:
        return "SKIP: 本地已齐全"

    from _download import download

    os.makedirs(os.path.join(FONTS_DIR, d), exist_ok=True)
    headers = entry.get("headers") or {}
    mirrors = entry.get("mirrors") or []

    def get_file(url: str, dest: str, label: str) -> None:
        download(
            url,
            dest,
            timeout=timeout,
            retries=1,
            label=label,
            mirrors=mirrors,
            headers=headers,
            manual_hint=f"可手动下载 {url} 放到 {dest}（缺字时 Artboard 会自动回退系统字体，不阻断出图）",
        )

    if entry.get("manual"):
        return f"MANUAL: 无直链,请从 {entry['manual']} 手动下载 {entry.get('files')}"

    if entry.get("expand"):  # 多直链模板展开(如普惠体/繁美)
        for spec in entry["expand"]:
            url = entry["url"].format(**spec)
            dest = os.path.join(FONTS_DIR, d, spec["f"])
            if os.path.isfile(dest):
                continue
            get_file(url, dest, label=f"{d}/{spec['f']}")
        ok, missing = local_state(entry, d)
        return (
            f"OK: {len(entry['expand'])} 个文件已下载"
            if ok
            else f"PARTIAL: 仍缺 {missing}"
        )

    url = entry.get("url")
    if not url:
        return "MANUAL: 清单未配置 url"

    if entry.get("zip_files"):
        tmp = os.path.join(FONTS_DIR, d, "_pack.zip")
        try:
            get_file(url, tmp, label=f"{d}.zip")
            with zipfile.ZipFile(tmp) as z:
                names = _zip_names(z)
                for spec in entry["zip_files"]:
                    dest_name, _, inner_suffix = spec.partition("=")
                    inner_suffix = inner_suffix or dest_name
                    # 字体统一平铺在 fonts/<目录>/ 下(local_state 按平铺校验)
                    leaf = os.path.basename(dest_name.replace("\\", "/"))
                    for i, name in enumerate(names):
                        if name.replace("\\", "/").endswith(inner_suffix):
                            data = z.read(z.infolist()[i])
                            target_path = os.path.join(FONTS_DIR, d, leaf)
                            part_path = target_path + ".part"
                            with open(part_path, "wb") as f:
                                f.write(data)
                            os.replace(part_path, target_path)
                            break
        finally:
            if os.path.isfile(tmp):
                try:
                    os.remove(tmp)
                except OSError:
                    pass
        ok, missing = local_state(entry, d)
        return "OK" if ok else f"PARTIAL: 仍缺 {missing}"

    files = [f for f in entry.get("files", []) if f]
    if len(files) <= 1:
        fname = files[0] if files else os.path.basename(url)
        get_file(url, os.path.join(FONTS_DIR, d, fname), label=f"{d}/{fname}")
    else:
        # 多文件且未配置 expand/zip_files:若 url 含 {f} 则展开,否则只按单 URL 处理并报错避免重复写同一文件
        if "{f}" in url:
            for name in files:
                dest = os.path.join(FONTS_DIR, d, name)
                if not os.path.isfile(dest):
                    get_file(url.format(f=name), dest, label=f"{d}/{name}")
        else:
            raise ValueError(f"字体 {d} 声明了多个 files({files}) 但缺少 expand 或 zip_files")
    ok, missing = local_state(entry, d)
    return "OK" if ok else f"PARTIAL: 仍缺 {missing}"


def main() -> int:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8")
        except Exception:
            pass
    raw_args = sys.argv[1:]
    if any(a in ("-h", "--help") for a in raw_args):
        print(__doc__.strip())
        print("\n用法: python fetch_font.py                     查看各目录本地状态(缺失清单)")
        print("      python fetch_font.py --all               一键下载清单中全部缺失字体")
        print("      python fetch_font.py --timeout 60 --all  自定义单文件超时(秒)")
        print("      python fetch_font.py <目录名>...          下载指定目录缺失的字体")
        return 0

    timeout = float(FONT_TIMEOUT)
    targets: list[str] = []
    i = 0
    while i < len(raw_args):
        if raw_args[i] == "--timeout" and i + 1 < len(raw_args):
            try:
                timeout = max(10.0, float(raw_args[i + 1]))
            except ValueError:
                pass
            i += 2
            continue
        targets.append(raw_args[i])
        i += 1

    manifest = load_manifest()

    if not targets:
        print(f"{'目录':<24}{'仓库':<6}{'本地':<6}说明")
        for d, e in manifest.items():
            ok, missing = local_state(e, d)
            print(
                f"{d:<24}{'是' if e.get('in_repo') else '否':<6}"
                f"{'有' if ok else '缺':<6}"
                f"{d if not missing else ','.join(missing)}"
            )
        print("\n用法: python fetch_font.py --all  或  python fetch_font.py <目录名>...")
        return 0

    if "--all" in targets:
        targets = [d for d, e in manifest.items() if not local_state(e, d)[0]]
        if not targets:
            emit({
                "ok": True, "downloaded": 0, "total": len(manifest), "results": [],
                "hint": "全部开源字体均已在位",
            })
            return 0

    results = []
    failed_dirs: list[str] = []
    for d in targets:
        e = manifest.get(d)
        if not e:
            results.append({"dir": d, "error": "清单中无此字体目录"})
            failed_dirs.append(d)
            continue
        try:
            status = fetch(d, e, timeout=timeout)
            results.append({"dir": d, "status": status})
            if str(status).startswith("PARTIAL"):
                failed_dirs.append(d)
        except Exception as exc:  # noqa: BLE001
            results.append({"dir": d, "error": f"{type(exc).__name__}: {str(exc)[:200]}"})
            failed_dirs.append(d)

    # PARTIAL 也算失败:状态说「仍缺文件」时不能再回 ok:true / 退出 0(否则又是假成功)
    ok = len(failed_dirs) == 0
    hint = (
        "下载后用 add_font.py 登记新目录;查看状态直接跑 fetch_font.py 不带参数"
        if ok
        else (
            f"部分字体下载失败({len(failed_dirs)} 款)，不影响 Artboard 基础出图(缺字自动回退系统字体)；"
            f"重试失败项: python scripts/fetch_font.py {' '.join(failed_dirs)}"
        )
    )
    emit({"ok": ok, "failed": failed_dirs, "results": results, "hint": hint})
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
