"""artboard 项目脚手架:在 artboard-studio/ 下生成海报项目(src/ + export/)。

用法:
  python scaffold.py <slug> [--size xhs|long|banner|kv|square|vertical]
                     [--fonts smiley-sans,source-han-sans] [--scale 1|2|4] [--force]

- 复制所选字体的字体文件到 src/fonts/;复制 vendor JS 到 src/vendor/
- slug 只能是 studio 下的一层目录名(消毒单点 = _paths.safe_segment:
  拒绝空/`.`/`..`/含 `/` 或 `\\` 或 `:`),否则报 BAD_SLUG 不建任何目录
- 生成 src/index.html 骨架:固定画布 + 已选字体的 @font-face + design tokens 占位
- 写入 project.json:{size,width,height,**scale**,fonts,skill_dir}——
  scale 取预设自带值(--scale 覆盖),<项目>/src/导出.py 与 导出-*.bat 读它
- 尺寸预设: xhs/long/banner/kv/square/vertical/card/a4p/trifold/rollup
             gzh=900x383 yt=1280x720 og=1200x630 ig=1080x1350 channel=1080x1260
             taobao=800x800 a3p=1754x2480(全表见 references/material-catalog.md)
"""

import argparse
import json
import os
import shutil
import subprocess
import sys

from _config import cfg, near_workspace
from _paths import safe_segment

SKILL_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPTS_DIR = os.path.join(SKILL_DIR, "scripts")
FONTS_DIR = os.path.join(SKILL_DIR, "fonts")
VENDOR_DIR = os.path.join(SKILL_DIR, "assets", "vendor")
FORMATS_REGISTRY_PATH = os.path.join(SKILL_DIR, "data", "registries", "formats-registry.json")


def _load_formats_registry() -> dict:
    try:
        with open(FORMATS_REGISTRY_PATH, encoding="utf-8-sig") as f:
            data = json.load(f)
        formats = data.get("formats") if isinstance(data, dict) else None
        return formats if isinstance(formats, dict) else {}
    except Exception:
        return {}


FORMAT_META: dict = _load_formats_registry()
# 未配置时回落到工作区同级目录(不再硬编码作者机器路径)
STUDIO = cfg("studio_dir", near_workspace("artboard-studio"))
FONT_EXTS = (".ttf", ".otf", ".woff2", ".woff", ".ttc", ".otc")

# 预设 = 画布参数(宽/高/**导出倍率 scale**)——见 docs/glossary.md「尺寸类」;
# 本表是 18 个预设的唯一真相源(_img_core.size_of / imageops --presets 都读这里)。
# scale 会写进 project.json.scale,由 <项目>/src/导出.py 与 导出-*.bat 读取
# (export.md:成品 px = CSS 画布 px × scale,印刷 DPI 由它决定;--scale 可覆盖)。
SIZES = {
    "xhs":     {"w": 1080, "h": 1440, "scale": 2},
    "long":    {"w": 2400, "h": 0,    "scale": 1},   # 长图 2400×内容高(h=0);scale 1(内容稀疏可 --scale 2)
    "banner":  {"w": 1920, "h": 600,  "scale": 2},   # 横幅(export.md:成品 3840×1200)
    "kv":      {"w": 1920, "h": 1080, "scale": 2},
    "square":  {"w": 1080, "h": 1080, "scale": 2},
    "vertical": {"w": 1080, "h": 1920, "scale": 2},
    # ---- 印刷品类(scale 2 = 300dpi;rollup 为 150dpi 大幅面)----
    "card":    {"w": 1063, "h": 638,  "scale": 1},   # 名片 90×54mm 成品,导出 scale 1 即 300dpi
    "a4p":     {"w": 1240, "h": 1754, "scale": 2},   # A4 竖版海报 210×297mm,scale 2 → 2480×3508
    "trifold": {"w": 1754, "h": 1240, "scale": 2},   # 三折页单面 297×210mm,scale 2 → 3508×2480;正/背两个画布
    "rollup":  {"w": 2362, "h": 5906, "scale": 2},   # 易拉宝 80×200cm,scale 2 → 4724×11812(150dpi)
    # ---- 物料扩充(全表见 references/material-catalog.md)----
    "gzh":     {"w": 900,  "h": 383,  "scale": 2},   # 公众号头条封面 2.35:1,关键信息居中
    "yt":      {"w": 1280, "h": 720,  "scale": 2},   # YouTube 缩略图 16:9,文字 ≤3-5 词
    "og":      {"w": 1200, "h": 630,  "scale": 1},   # OG 分享卡 1.91:1(官方成品即 1200×630 → scale 1)
    "ig":      {"w": 1080, "h": 1350, "scale": 2},   # Instagram Post 4:5
    "channel": {"w": 1080, "h": 1260, "scale": 2},   # 视频号封面 6:7(防 UI 遮挡)
    "taobao":  {"w": 800,  "h": 800,  "scale": 2},   # 电商主图 1:1(禁文字牛皮癣)
    "a3p":     {"w": 1754, "h": 2480, "scale": 2},   # A3 海报,scale 2 → 3508×4961(300dpi)
    "slide":   {"w": 1280, "h": 720,  "scale": 2},   # PPT 页 16:9,scale 2 → 2560×1440;多页 = slide-01.html…
}

# 从 data/registries/formats-registry.json 动态同步扩充:保留既有 18 键的 w/h/scale 原值,
# 补齐 bili/splash/taobao34/detail/poster/book/badge58 共 25 套物料预设。
_FALLBACK_EXTRA_SIZES = {
    "bili":     {"w": 1146, "h": 717,  "scale": 2},
    "splash":   {"w": 1080, "h": 1920, "scale": 2},
    "taobao34": {"w": 750,  "h": 1000, "scale": 2},
    "detail":   {"w": 750,  "h": 1500, "scale": 2},
    "poster":   {"w": 1200, "h": 1800, "scale": 2},
    "book":     {"w": 1240, "h": 1683, "scale": 2},
    "badge58":  {"w": 803,  "h": 803,  "scale": 1},
}
for _fmt_key, _fmt in FORMAT_META.items():
    if _fmt_key not in SIZES and isinstance(_fmt, dict):
        SIZES[_fmt_key] = {
            "w": _fmt.get("w", 0),
            "h": _fmt.get("h", 0),
            "scale": _fmt.get("scale", 2),
        }
for _fmt_key, _fmt in _FALLBACK_EXTRA_SIZES.items():
    SIZES.setdefault(_fmt_key, dict(_fmt))


def format_summary_fields(size_key: str) -> dict:
    """project.json 用的物料摘要字段:format / safe_area / min_font_px / format_doc。"""
    entry = FORMAT_META.get(size_key) if isinstance(FORMAT_META.get(size_key), dict) else {}
    return {
        "format": size_key,
        "format_name": entry.get("name_zh") or "",
        "safe_area": entry.get("safe_area") or {},
        "min_font_px": entry.get("min_font_px") or {},
        "format_doc": entry.get("format_doc") or "",
    }

# 字重轴:可变字体声明 100-900;单字重字体用具体值
VF_HINT = {"NotoSansSC-VF": True, "NotoSerifSC-VF": True}

# 显示名 → fonts/ 目录名。fonts/README.md 的表头写显示名、目录用 slug,
# 用户照 README 的显示名传「思源宋体」会静默落空;此处给别名表兜住常见叫法。
FONT_ALIASES = {
    "思源黑体": "source-han-sans",
    "思源宋体": "source-han-serif",
    "得意黑": "smiley-sans",
    "霞鹜文楷": "lxgw-wenkai",
    "站酷快乐体": "zcool-kuaile",
    "小米": "misans",
    "阿里巴巴普惠体": "alibaba-puhuiti",
    "鸿蒙": "harmonyos-sans",
    "芝士奶盖乌龙宋": "cheese-oolong-song",
    "寒蝉拙楷": "chill-zhuo-kai",
    "耀圆体": "yao-yuan-ti",
    "纳挼崩音黑": "nano-tik-baz-hei",
    "繁梅黑体": "fanmei",
    "繁梅明体": "fanmei",
    "嗷呜等高体": "eqhi-sans",
    "不寐仿宋": "insomnia-fangsong",
    "新黑": "yshi-new-hei",
    "黑糖话梅": "black-sugar-plum",
    "漓雨手书": "liyu-shoushu",
    "淘宝买菜体": "taobao-maicai",
    "阿里妈妈数黑体": "alimama-shuheiti",
    "数黑": "alimama-shuheiti",
    "阿里妈妈方圆体": "alimama-fangyuanti",
    "方圆体": "alimama-fangyuanti",
    "阿里妈妈东方大楷": "alimama-dongfangdakai",
    "东方大楷": "alimama-dongfangdakai",
    "阿里妈妈灵动体": "alimama-agile",
    "灵动体": "alimama-agile",
    "钉钉进步体": "dingtalk-jinbuti",
    "进步体": "dingtalk-jinbuti",
    "阿里妈妈刀隶体": "alimama-daoliti",
    "刀隶体": "alimama-daoliti",
    "抖音美好体": "douyin-sans",
    "douyin sans": "douyin-sans",
    "roboto flex": "english-roboto-flex",
    "shantell sans": "english-shantell",
    "eb garamond": "english-eb-garamond",
    "rozha one": "english-rozha-one",
    "sigmar": "english-sigmar",
    "chewy": "english-chewy",
    "ranchers": "english-ranchers",
    "frijole": "english-frijole",
    "trochut": "english-trochut",
    "miss fajardose": "english-miss-fajardose",
}


WEIGHT_BY_FILE = {
    "Thin": "200", "Light": "300", "Regular": "400", "Medium": "500",
    "Semibold": "600", "Bold": "700", "ExtraBold": "800", "Heavy": "900",
    "Black": "900",
}


def available_font_dirs() -> list[str]:
    """fonts/ 下真实存在的字体目录名(报错时给用户照抄)。"""
    if not os.path.isdir(FONTS_DIR):
        return []
    return sorted(d for d in os.listdir(FONTS_DIR)
                  if os.path.isdir(os.path.join(FONTS_DIR, d)))


def resolve_font_dir(raw: str) -> tuple[str, str]:
    """把用户填的字体名解析成 fonts/ 下的目录名。

    返回 (目录名, 未解析原因);目录名为空即解析失败。
    依次尝试:目录名原样 → 规范化(空格/下划线→连字符、小写)→ 显示名别名 → 唯一子串命中。
    """
    key = raw.strip()
    if not key:
        return "", ""
    if os.path.isdir(os.path.join(FONTS_DIR, key)):
        return key, ""
    norm = key.lower().replace(" ", "-").replace("_", "-")
    if os.path.isdir(os.path.join(FONTS_DIR, norm)):
        return norm, ""
    alias = FONT_ALIASES.get(key) or FONT_ALIASES.get(key.lower())
    if alias:
        if os.path.isdir(os.path.join(FONTS_DIR, alias)):
            return alias, ""
        return "", f"对应目录 {alias} 本地缺失,先跑 scripts/fetch_font.py {alias} 取回"
    cands = [d for d in available_font_dirs()
             if norm and (norm in d.lower() or d.lower() in norm)]
    if len(cands) == 1:
        return cands[0], ""
    if len(cands) > 1:
        return "", f"匹配到多个目录,请写全:{','.join(cands)}"
    return "", ""


def font_face_block(family: str, files: list[str], url_base: str = "fonts/") -> str:
    """多文件逐一声明 @font-face(按文件名匹配字重);可变字体仍用全范围。"""
    blocks = []
    for f in files:
        url = url_base + f
        fmt = ("truetype" if f.lower().endswith((".ttf", ".ttc"))
               else "opentype" if f.lower().endswith(".otf") else "woff2")
        # 可变字体优先判定:文件名含 VF(如 AlimamaAgileVF-Thin / HowlingEqHiSans-VF /
        # RobotoFlex-VF)一律全范围,不得被 -Thin 等关键字误判为单字重 200。
        if any(k in f for k in VF_HINT) or "VF" in f:
            weight = "100 900"
        else:
            weight = next((w for k, w in WEIGHT_BY_FILE.items() if k in f), "normal")
        blocks.append(
            f"@font-face {{\n  font-family: '{family}';\n  src: url('{url}') format('{fmt}');\n"
            f"  font-weight: {weight};\n  font-display: block;\n}}")
    return "\n".join(blocks)


def check_targets(project, embed, copies):
    """写入前检查所有目标；只读联接只允许精确指向技能资产根。"""
    import stat
    from pathlib import Path
    root = Path(project).absolute()
    src = root / 'src'
    dirs = [*reversed(root.parents), root, src, root / 'export']
    files = [root / 'project.json', src / 'index.html', src / '导出.py']
    assets = {src / 'fonts': Path(FONTS_DIR), src / 'vendor': Path(VENDOR_DIR)}
    dirs.extend(assets)
    for _, relative in copies:
        dest = src / relative
        if '..' in dest.parts or src not in dest.parents:
            raise ValueError('非法资源目标')
        dirs.append(dest.parent)
        files.append(dest)
    for path in dict.fromkeys(dirs + files):
        try:
            s = path.lstat()
        except FileNotFoundError:
            continue
        if stat.S_ISLNK(s.st_mode) or getattr(s, 'st_file_attributes', 0) & 0x400:
            if not embed and path in assets and path.resolve(strict=True) == assets[path].resolve(strict=True):
                continue
            raise ValueError('写入路径含联接')
        if path in files:
            if not stat.S_ISREG(s.st_mode) or s.st_nlink != 1:
                raise ValueError('不是独立文件')
        elif not stat.S_ISDIR(s.st_mode):
            raise ValueError('不是普通目录')


def main() -> int:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8")
        except Exception:
            pass
    p = argparse.ArgumentParser()
    p.add_argument('slug')
    p.add_argument('--brief',help='从离线简报生成版式，不覆盖已有工程')
    p.add_argument("--size", default="xhs", choices=list(SIZES))
    p.add_argument("--fonts", default="source-han-sans",
                   help="逗号分隔的 fonts/ 目录名(如 source-han-sans);"
                        "也接受显示名(如 思源黑体);传空串 = 不装字体走系统字体")
    p.add_argument("--scale", type=int, default=None, choices=[1, 2, 4],
                   help="导出倍率(写进 project.json.scale,<项目>/src/导出.py 与 "
                        "导出-*.bat 读它决定印刷 DPI);缺省用预设自带值"
                        "(名片/长图/OG 卡 1,其余 2)")
    p.add_argument("--force", action="store_true", help="允许写入已存在项目")
    p.add_argument("--embed-fonts", action="store_true", dest="embed_fonts",
                   help="字体/vendor 拷贝进项目(自包含);默认目录联接指向 Skill 字体库(零拷贝)")
    args = p.parse_args()

    # slug 直接参与路径拼接 → 必须消毒(单点实现 = _paths.safe_segment):
    # 否则 `..\escaped` 会把项目建到 studio 之外、`a/b` 会多套一层、`C:\abs` 会
    # 建到系统盘。非法一律回 JSON 信封,不 traceback。
    slug = safe_segment(args.slug)
    # 二次约束:必须真落在 studio 下的一层(防今后改动破坏 safe_segment 的不变式);
    # 末尾句点会被 Windows 静默吃掉,目录名与 project.json.slug 就对不上了,一并拒。
    in_studio = (bool(slug) and not slug.endswith(".")
                 and os.path.dirname(os.path.abspath(os.path.join(STUDIO, slug)))
                 == os.path.abspath(STUDIO))
    if not in_studio:
        print(json.dumps({"ok": False, "error": "BAD_SLUG", "detail": args.slug,
                          "hint": "slug 只能是 studio 下的一层目录名:非空,"
                                  "不含 / \\ : 与 ..,不能是 . 或 ..,末尾不能是句点"},
                         ensure_ascii=False))
        return 1

    proj = os.path.join(STUDIO, slug)
    if args.brief:
        try:
            check_targets(proj, True, [])
        except (ValueError, OSError):
            print(json.dumps({'ok': False, 'error': 'UNSAFE_TARGET'}))
            return 1
        from compose import compose, load_brief
        brief=load_brief(args.brief)
        brief.setdefault('width',SIZES[args.size]['w']); brief.setdefault('height',SIZES[args.size]['h'])
        try:
            result=compose(brief,proj)
            pj=os.path.join(proj,'project.json')
            if os.path.isfile(pj):
                try:
                    with open(pj,'r',encoding='utf-8') as f: pdata=json.load(f)
                    if isinstance(pdata,dict):
                        pdata.update(format_summary_fields(args.size))
                        with open(pj,'w',encoding='utf-8') as f:
                            json.dump(pdata,f,ensure_ascii=False,indent=2)
                except Exception:
                    pass
            print(json.dumps(result,ensure_ascii=False))
        except ValueError as e:
            print(json.dumps({'ok':False,'error':str(e)})); return 1
        return 0
    if os.path.exists(proj) and not args.force:
        print(json.dumps({"ok": False, "error": "EXISTS", "path": proj,
                          "hint": "换 slug 或 --force"}, ensure_ascii=False))
        return 1
    embed = args.embed_fonts
    copies = []

    faces, font_vars = [], []
    font_dirs, unresolved = [], []
    for raw in [s.strip() for s in args.fonts.split(",") if s.strip()]:
        fam_dir, why = resolve_font_dir(raw)
        if not fam_dir:
            unresolved.append({"input": raw, "reason": why or "目录名/显示名都对不上"})
            continue
        font_dirs.append(fam_dir)
        src_dir = os.path.join(FONTS_DIR, fam_dir)
        files = sorted(f for f in os.listdir(src_dir) if f.lower().endswith(FONT_EXTS))
        family = fam_dir.replace("-", " ").title().replace(" ", "")
        faces.append(font_face_block(family, files, f"fonts/{fam_dir}/"))
        font_vars.append(f"  --font-{fam_dir}: '{family}';")

    # 字体解析失败必须报错并列出可用目录:静默回退系统字体会让用户以为
    # 选上了,导出才发现中文是系统字。
    if unresolved:
        print(json.dumps({"ok": False, "error": "FONT_NOT_FOUND",
                          "detail": unresolved,
                          "available": available_font_dirs(),
                          "hint": "用 fonts/ 下的目录名(如 source-han-sans)或显示名"
                                  "(如 思源黑体);缺失的字体先跑 "
                                  "scripts/fetch_font.py <目录名> 取回;"
                                  "确实要用系统字体就传 --fonts \"\""},
                         ensure_ascii=False))
        return 1

    if embed:
        for fam_dir in font_dirs:
            src_dir = os.path.join(FONTS_DIR, fam_dir)
            copies.extend((os.path.join(src_dir, f), os.path.join('fonts', fam_dir, f))
                          for f in os.listdir(src_dir) if f.lower().endswith(FONT_EXTS))
        copies.append((os.path.join(SKILL_DIR,'assets','js','motion_lib.js'), 'vendor/motion_lib.js'))
        for js in ('echarts.min.js', 'gsap.min.js', 'artboard-clock.js'):
            src = os.path.join(VENDOR_DIR, js)
            if os.path.isfile(src):
                copies.append((src, os.path.join('vendor', js)))
    try:
        check_targets(proj, embed, copies)
    except (ValueError, OSError):
        print(json.dumps({'ok': False, 'error': 'UNSAFE_TARGET'}))
        return 1
    for folder in ('src', 'export'):
        os.makedirs(os.path.join(proj, folder), exist_ok=True)
    if embed:
        os.makedirs(os.path.join(proj, 'src', 'fonts'), exist_ok=True)
        for source, relative in copies:
            target = os.path.join(proj, 'src', relative)
            os.makedirs(os.path.dirname(target), exist_ok=True)
            shutil.copy2(source, target)
    else:
        # 瘦身影子:src/fonts 与 src/vendor 建为指向 Skill 资产库的 NTFS 目录联接。
        # 相对引用 "fonts/…" 经 OS 穿透到 Skill 库——http 静态服务与 file:// 双通。
        # (file:/// 绝对引用在 http 页面会被 Chromium 拦截,故必须用联接。)
        for link_name, target in (("fonts", FONTS_DIR), ("vendor", VENDOR_DIR)):
            link = os.path.join(proj, "src", link_name)
            detail = ""
            if not os.path.lexists(link):
                from junction import create_junction
                try:
                    create_junction(link, target)
                except Exception as exc:
                    detail = str(exc)[:140]
            # 幂等:mklink 报"已存在"但联接穿透可用 → 视为成功
            probe_ok = os.path.isdir(link) and bool(os.listdir(link))
            if not probe_ok:
                print(json.dumps({"ok": False, "error": "JUNCTION_FAILED",
                                  "detail": f"{link_name}: {detail}",
                                  "hint": "改用 --embed-fonts(字体拷贝进项目),"
                                          "或手动 mklink /J 后重跑"}, ensure_ascii=False))
                sys.exit(1)

    size = SIZES[args.size]
    # doctor.py 把 .poster 的显式 width/height 当画布真值(缺一分量即判无显式尺寸
    # → degraded):有高度的画幅必须两个分量都写。长图(h=0)高度随内容,保持注释写法。
    css_size = (f"width: {size['w']}px; height: {size['h']}px;" if size["h"] else
                f"width: {size['w']}px; /* 长图:高度随内容 */")
    html = INDEX_TEMPLATE.format(
        faces="\n".join(faces),
        font_vars="\n".join(font_vars) or "  /* --font-…: 未选字体,回退系统 */",
        canvas=css_size,
        w=size["w"],
    )
    with open(os.path.join(proj, "src", "index.html"), "w", encoding="utf-8") as f:
        f.write(html)

    # skill_dir 仅保留旧元数据兼容性，导出器不从项目声明选择执行器。
    # scale:导出倍率,预设自带(--scale 覆盖)——导出.py/导出-*.bat 读它决定成品尺寸与
    # 印刷 DPI,漏写会回落 2(名片/长图/OG 卡本该是 1),故必须显式落进 project.json。
    scale = args.scale if args.scale else size.get("scale", 2)
    meta = {"slug": slug, "size": args.size, "width": size["w"],
            "height": size["h"], "scale": scale, "fonts": ",".join(font_dirs),
            "fonts_input": args.fonts,
            "embed_fonts": embed, "skill_dir": SKILL_DIR,
            "created_by": "artboard.scaffold"}
    meta.update(format_summary_fields(args.size))
    with open(os.path.join(proj, "project.json"), "w", encoding="utf-8") as f:
        json.dump(meta, f, ensure_ascii=False, indent=2)

    # 投放一键导出器:用户改稿后双击 src/导出.py 即可出图,不必再叫 Agent。
    # (export_local.py 必须在 <项目>/src/ 下运行——它按自身位置推断项目根。)
    deployed = ""
    exporter = os.path.join(SCRIPTS_DIR, "export_local.py")
    if os.path.isfile(exporter):
        dst = os.path.join(proj, "src", "导出.py")
        try:
            from _delivery import install_exporter
            if not os.path.exists(dst): install_exporter(proj)
            deployed = dst
        except OSError as exc:
            print(f"△ 一键导出器投放失败: {exc}", file=sys.stderr)

    print(json.dumps({"ok": True, "project": proj, "size": args.size,
                      "fonts": ",".join(font_dirs), "exporter": deployed},
                     ensure_ascii=False))
    return 0


INDEX_TEMPLATE = """<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8">
<title>artboard · {{slug 占位}}</title>
<style>
/* ===== 字体(scaffold 自动生成) ===== */
{faces}

/* ===== 画布与全局 ===== */
* {{ margin: 0; padding: 0; box-sizing: border-box; }}
html, body {{ margin: 0; background: #ffffff; }}
.poster {{
  position: relative;
  {canvas}
  overflow: hidden;
  /* 排版基线(v2.1):禁伪粗/伪斜;容器不写 keep-all(cjk-typography-css.md §四) */
  font-synthesis: none;
  line-break: strict;
  overflow-wrap: break-word;
  font-kerning: normal;
  -webkit-font-smoothing: antialiased;
  text-rendering: optimizeLegibility;
  print-color-adjust: exact;
}}
@supports (text-spacing-trim: space-first) {{ .poster {{ text-spacing-trim: space-first; }} }}

/* ===== Design tokens(按风格分册填写) ===== */
:root {{
  --c-ink: #16130f;      /* 近黑文字 */
  --c-bg: #faf7f2;       /* 底色 */
  --c-primary: #2b4acb;  /* 主色 */
  --c-accent: #e84a5f;   /* 强调色(最多 1-2 个元素用) */
  --c-muted: #8a8578;    /* 辅助文字 */
  --pad: 40px;           /* 卡片内边距 */
  --gap: 24px;           /* 卡片间距 */
  --radius: 20px;        /* 统一圆角(不要 8/12/16 混用) */
  /* 派生 tokens:改一个底色,线/面/阴影自动跟随 */
  --c-line:    color-mix(in oklch, var(--c-ink) 14%, transparent);
  --c-surface: color-mix(in oklch, var(--c-bg), #fff 40%);
  --shadow-tint: oklch(from var(--c-bg) calc(l - .5) calc(c + .02) h / .16);  /* 有色阴影 */
  /* 组件册桥接:components/ 用 --ab-*,统一指向 --c-* */
  --ab-ink: var(--c-ink); --ab-bg: var(--c-bg); --ab-accent: var(--c-accent);
  --ab-surface: var(--c-surface); --ab-line: var(--c-line);
  /* 统一光源 tokens(depth-3d.md §一;标题做伪3D/厚度时取消注释并按风格调值):
  --light-deg: 135deg; --light-soft: .35; --light-blur: 24px; --extrude: 8px; */
{font_vars}
}}

/* ===== 标题断行工具(typography-rules.md §一「标题语义断行」) =====
   中文标题断点必须手动给(浏览器对中文逐字可断,会把词劈开):
   两行标题 = 两个 <span class="tl">;换行断点用 <wbr>(配合 .t-keep);
   text-wrap:balance 只做匀称,不认语义,不得单用。 */
.tl     {{ display: block; }}          /* 一行一块:断行=换色=动画 stagger 三合一 */
.t-keep {{ word-break: keep-all; text-wrap: balance; }}
/* 标题自适应字号:<h1 data-fit="width" data-fit-min="48" data-fit-max="160">…</h1>
   (width|box;可选 data-fit-step)定稿后跑 python scripts/typeset.py fit index.html --write
   烘焙为行内 font-size;导出前先 typeset.py punct/space --write。 */

/* ===== 卡片工具(card-layout.md)=====================================
   铁律:文字容器禁写死 height;要下限用 min-height;文案长度不可控必须夹住。
   外层列表用 flex 消化高度差,不要用 top+bottom 双锁。 */
.card {{
  padding: var(--pad);
  border-radius: var(--radius);
  background: var(--c-surface);
  min-height: 0;                       /* 需要时改成具体下限,如 120px */
  display: flex; flex-direction: column; gap: 12px;
}}
.list {{
  display: flex; flex-direction: column; gap: var(--gap);
  flex: 1;                             /* 吃满剩余高度 */
  justify-content: center;             /* 内容少时居中,而非硬撑留白 */
}}
/* 收口:文案是别人给的/会长变时加,交付时须提示"已截断,建议精简" */
.clamp-1, .clamp-2, .clamp-3 {{
  display: -webkit-box; -webkit-box-orient: vertical; overflow: hidden;
}}
.clamp-1 {{ -webkit-line-clamp: 1; }}
.clamp-2 {{ -webkit-line-clamp: 2; }}
.clamp-3 {{ -webkit-line-clamp: 3; }}
/* flex 子项要出省略号时**必须**加,否则不肯收缩、ellipsis 不生效 */
.ellip {{ min-width: 0; white-space: nowrap; text-overflow: ellipsis; overflow: hidden; }}
/* 装饰越界必须显式声明豁免,否则 check_overflow.py 会报 */
.allow-ovf {{ pointer-events: none; }}
/* 有意的图层叠加(标题压图等)可加 data-allow-overlap,豁免 D 类重叠告警
   (只有跑 check_overflow.py --overlap 时才会报重叠) */

/* ===== 视频卡安全区(video-safe-area.md,做动图/场景卡时用)=====
   9:16 内容可用区:左右 184 / 顶 230 / 底 576;装饰可越界但要 data-allow-overflow。
   16:9 换成:左右 8% / 顶 10% / 底 16%;3:4 换成:左右 7% / 顶 10% / 底 18%。 */
.safe {{
  position: absolute; left: 184px; right: 184px; top: 230px; bottom: 576px;
  display: flex; flex-direction: column; justify-content: center;
  /* 用 flex 居中而非逐个 top 定位:内容行数变化时仍留在安全区内 */
}}

/* ===== 内容从这里开始 ===== */
</style>
</head>
<body>
  <div class="poster">
    <!-- 画布 {w}px 宽;所有内容放这里面,溢出即隐藏 -->
    <!-- 卡片示例(照此写,勿写 height):
      <div class="list">
        <div class="card">
          <h3>标题</h3>
          <p class="clamp-2">正文,长度不可控时用 clamp 夹住</p>
        </div>
      </div>
     装饰越界:<div class="glow" data-allow-overflow></div>
    -->
  </div>
</body>
</html>
"""


if __name__ == "__main__":
    sys.exit(main())
