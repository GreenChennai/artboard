"""本地工具路径探测（工作目录、Kiln、浏览器与 FFmpeg）与 Kiln 能力握手。"""
import hashlib
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys

import _config as c
from _paths import find_edge, find_chrome

# 已知基线:低于它 export.py 的参数面/语义对不上(KILN_TOO_OLD / below_baseline)
BASELINE = (0, 16, 0)
ENV_ALLOW_PRERELEASE = "ARTBOARD_ALLOW_PRERELEASE_KILN"

_SEMVER_RE = re.compile(
    r"^(?P<major>0|[1-9]\d*)\.(?P<minor>0|[1-9]\d*)\.(?P<patch>0|[1-9]\d*)"
    r"(?:-(?P<prerelease>[0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+)*))?"
    r"(?:\+(?P<build>[0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+)*))?$"
)
_SEMVER_SEARCH = re.compile(
    r"(?<![0-9A-Za-z.])v?(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)"
    r"(?:-([0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+)*))?"
    r"(?:\+([0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+)*))?"
)

# 实测 `export --help` 输出的能力开关。
_HELP_FLAGS = {
    "sampling": "--sampling",
    "webgpu": "--webgpu",
    "vector": "--vector",
    "encoder": "--encoder",
    "engine": "--engine",
    "height": "--height",
    "duration": "--duration",
    "render": "--render",
    "profile": "--profile",
    "workers": "--workers",
    "wall": "--wall",
    "img": "--img",
    "jpeg_q": "--jpeg-q",
    "jpeg_quality": "--jpeg-quality",
    "cpu_budget": "--cpu-budget",
    "priority": "--priority",
    "no_cache": "--no-cache",
    "no_dedup": "--no-dedup",
    "transparent": "--transparent",
    "pix_fmt": "--pix-fmt",
    "gop": "--gop",
    "bf": "--bf",
    "max_wait": "--max-wait",
    "scale": "--scale",
    "dom_v2": "dom-v2",
}


class CapabilityFlags(dict):
    """dict[能力名, bool]；`name in flags` 仅在支持该能力时为 True（兼作能力集）。"""

    def __contains__(self, key):
        return bool(dict.get(self, key, False))
    def __getitem__(self, key):
        return dict.__getitem__(self, key)


class SemVer:
    """标准 SemVer 2.0.0（major/minor/patch/prerelease/build + 优先级比较）。"""

    __slots__ = ("major", "minor", "patch", "prerelease", "build")

    def __init__(self, major, minor, patch, prerelease="", build=""):
        self.major = int(major)
        self.minor = int(minor)
        self.patch = int(patch)
        self.prerelease = prerelease or ""
        self.build = build or ""

    @property
    def core(self):
        return (self.major, self.minor, self.patch)

    @property
    def is_prerelease(self):
        return bool(self.prerelease)

    @property
    def version(self):
        return str(self)

    def to_dict(self):
        return {
            "version": str(self),
            "major": self.major,
            "minor": self.minor,
            "patch": self.patch,
            "prerelease": self.prerelease,
            "build": self.build,
            "is_prerelease": self.is_prerelease,
        }

    def __getitem__(self, key):
        if key in ("major", "minor", "patch", "prerelease", "build", "is_prerelease"):
            return getattr(self, key)
        if key == "version":
            return str(self)
        raise KeyError(key)

    def _cmp(self, other):
        other = parse_semver(other)
        if self.core != other.core:
            return -1 if self.core < other.core else 1
        if self.prerelease == other.prerelease:
            return 0
        if not self.prerelease:
            return 1
        if not other.prerelease:
            return -1
        left = self.prerelease.split(".")
        right = other.prerelease.split(".")
        for a, b in zip(left, right):
            if a == b:
                continue
            a_num, b_num = a.isdigit(), b.isdigit()
            if a_num and b_num:
                return -1 if int(a) < int(b) else 1
            if a_num != b_num:
                return -1 if a_num else 1
            return -1 if a < b else 1
        return (len(left) > len(right)) - (len(left) < len(right))

    def __eq__(self, other):
        try:
            return self._cmp(other) == 0
        except (TypeError, ValueError):
            return NotImplemented

    def __ne__(self, other):
        result = self.__eq__(other)
        return result if result is NotImplemented else not result

    def __lt__(self, other):
        return self._cmp(other) < 0

    def __le__(self, other):
        return self._cmp(other) <= 0

    def __gt__(self, other):
        return self._cmp(other) > 0

    def __ge__(self, other):
        return self._cmp(other) >= 0

    def __hash__(self):
        # build metadata 不参与优先级与相等比较
        return hash((self.core, self.prerelease))

    def __str__(self):
        text = f"{self.major}.{self.minor}.{self.patch}"
        if self.prerelease:
            text += "-" + self.prerelease
        if self.build:
            text += "+" + self.build
        return text

    def __repr__(self):
        return f"SemVer({str(self)!r})"


def parse_semver(text):
    """解析完整 SemVer（保留 prerelease/build），不合法抛 ValueError。"""
    if isinstance(text, SemVer):
        return text
    if not isinstance(text, str):
        raise ValueError("invalid semver")
    match = _SEMVER_RE.match(text.strip().lstrip("v") if text.strip()[:1] == "v" else text.strip())
    if not match:
        raise ValueError(f"invalid semver: {text!r}")
    return SemVer(
        match.group("major"),
        match.group("minor"),
        match.group("patch"),
        match.group("prerelease") or "",
        match.group("build") or "",
    )


def extract_semver(text):
    """从 `Kiln-noGUI-cli 0.16.0-rc.1` 等输出中抽取完整 SemVer；找不到返回 None。"""
    if isinstance(text, SemVer):
        return text
    if not isinstance(text, str):
        return None
    match = _SEMVER_SEARCH.search(text)
    if not match:
        return None
    try:
        return parse_semver(match.group(0))
    except ValueError:
        return None


def env_allows_prerelease():
    raw = os.environ.get(ENV_ALLOW_PRERELEASE, "")
    return str(raw).strip().lower() in ("1", "true", "yes", "on")


def discover(config=None):
    data = c.read_config() if config is None else config
    parent = Path(c.SKILL_DIR).parent
    roots = list(dict.fromkeys([parent, Path(c.WORKSPACE), parent.parent]))
    tools = [p / 'artboard-tools' / 'Kiln-noGUI-CLI.exe' for p in roots]
    ff = [shutil.which('ffmpeg'), os.environ.get('FFMPEG_BIN'), os.environ.get('WPI_FFMPEG')]
    for root in (Path(sys.executable).parent.parent, parent / 'SDKLib'):
        ff.extend(sorted((root / 'ffmpeg').glob('*/bin/ffmpeg.exe'), reverse=True))
    studio_candidates = []
    for candidate in (Path.home() / 'artboard-studio',
                      Path(c.near_workspace('artboard-studio'))):
        key = os.path.normcase(str(candidate))
        if all(os.path.normcase(str(existing)) != key for existing in studio_candidates):
            studio_candidates.append(candidate)
    options = {
        'kiln_cli_exe': [*tools, shutil.which('kiln-cli'),
                         *(p / 'Kiln' / 'target/release/kiln-cli.exe' for p in roots),
                         *(p / 'Kiln' / 'dist/Kiln-noGUI-CLI.exe' for p in roots),
                         *(p / 'VellumBench' / 'target/release/kiln-cli.exe' for p in roots),
                         *(p / 'VellumBench' / 'dist/Kiln-noGUI-CLI.exe' for p in roots)],
        'ffmpeg': ff,
        'chromium': [os.environ.get('VB_BROWSER_PATH'), find_edge(), find_chrome(), shutil.which('chromium'), shutil.which('google-chrome')],
        'studio_dir': studio_candidates,
        'arachne_cli': [shutil.which('arachne'), shutil.which('arachne.exe'), os.environ.get('ARACHNE_BIN'),
                        Path.home() / 'artboard-tools' / 'arachne' / 'arachne-cli.exe',
                        Path.home() / 'artboard-tools' / 'arachne' / 'arachne.exe',
                        *(p / 'artboard-tools' / 'arachne' / 'arachne.exe' for p in roots),
                        *(p / 'artboard-tools' / 'arachne.exe' for p in roots),
                        *(p / 'arachne' / 'target/release/arachne.exe' for p in roots),
                        *(p / 'arachne' / 'target/release/arachne' for p in roots)],
        'omnisvg_repo_dir': [],
        'omnisvg_weight_path': [],
        'omnisvg_python': [],
    }
    result = {}
    for key, candidates in options.items():
        check = os.path.isdir if key in ('studio_dir', 'omnisvg_repo_dir', 'omnisvg_weight_path') else os.path.isfile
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


_raw_probe_cache = {}


def clear_probe_cache():
    """测试/替换二进制后清理原始探测缓存（正常按路径+mtime+size 自动失效）。"""
    _raw_probe_cache.clear()


def _sha256_file(path):
    digest = hashlib.sha256()
    with open(path, "rb") as stream:
        for block in iter(lambda: stream.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def _run_probe(cmd, timeout, *, env=None):
    try:
        proc = subprocess.run(cmd, capture_output=True, timeout=timeout, env=env)
        return (
            proc.returncode,
            proc.stdout.decode("utf-8", errors="replace"),
            proc.stderr.decode("utf-8", errors="replace"),
        )
    except subprocess.TimeoutExpired:
        return 124, "", "timeout"
    except OSError as exc:
        return 127, "", str(exc)


def _probe_raw(path):
    """真实执行四类探测(版本/帮助/自检/指纹)，按文件身份缓存避免重复跑 selfcheck。"""
    try:
        stat = os.stat(path)
    except OSError as exc:
        return {"sha256": "", "error": f"stat_failed:{exc}"}
    # K1 的 MP4 自检从子进程 PATH 查找 FFmpeg，必须与正式导出使用同一工具。
    env = os.environ.copy()
    ffmpeg = tool('ffmpeg')
    if ffmpeg:
        env['PATH'] = str(Path(ffmpeg).resolve().parent) + os.pathsep + env.get('PATH', '')
    key = (os.path.normcase(os.path.abspath(path)), stat.st_mtime_ns, stat.st_size,
           env.get('PATH', ''), env.get('VB_BROWSER_PATH', ''))
    cached = _raw_probe_cache.get(key)
    if cached is not None:
        return cached
    raw = {"sha256": "", "version": "", "version_raw": "", "version_ok": False,
           "flags": {name: False for name in _HELP_FLAGS}, "help_ok": False,
           "help_raw": "", "selfcheck_ok": False, "selfcheck_raw": "", "error": ""}
    try:
        raw["sha256"] = _sha256_file(path)
    except OSError as exc:
        raw["error"] = f"hash_failed:{exc}"
    version_rc, version_out, version_err = _run_probe([path, "--version"], 30)
    version_text = (version_out or "").strip() or (version_err or "").strip()
    raw["version_raw"] = version_text[:300]
    semver = extract_semver(version_text) if version_rc == 0 else None
    if semver is not None:
        raw["version"] = str(semver)
        raw["version_ok"] = True
    else:
        raw["error"] = raw["error"] or ("version_probe_failed" if version_rc != 0 else "version_unparseable")
    help_rc, help_out, help_err = _run_probe([path, "export", "--help"], 30)
    help_text = help_out if help_out.strip() else help_err
    raw["help_raw"] = help_text[:2000]
    has_usage = help_rc == 0 and "--source" in help_text and "--output" in help_text and "--format" in help_text
    raw["help_ok"] = bool(has_usage)
    if help_rc == 0:
        for name, flag in _HELP_FLAGS.items():
            raw["flags"][name] = flag in help_text
    self_rc, self_out, self_err = _run_probe([path, "selfcheck"], 120, env=env)
    self_ok = self_rc == 0
    if self_ok and self_out.strip():
        # 若 selfcheck 给出结构化 JSON 且明确 ok=false，则不视为通过。
        import json
        try:
            note = json.loads(self_out.strip().splitlines()[-1])
        except ValueError:
            note = None
        if isinstance(note, dict) and note.get("ok") is False:
            self_ok = False
    raw["selfcheck_ok"] = bool(self_ok)
    raw["selfcheck_raw"] = (self_out if self_out.strip() else self_err)[:300]
    if self_ok:
        _raw_probe_cache[key] = raw
    return raw


def probe_kiln_capabilities(exe_path=None, allow_prerelease=False):
    """统一 Kiln 能力握手，供 setup_kiln/export/gzh_cover/Studio 设置页复用。

    返回字段:
      path, source, available, version(完整 SemVer), is_prerelease, meets_baseline,
      sha256, flags(实测 export --help 能力集), selfcheck_ok, error
    另含 status(状态机读码)、accepted/below_baseline/prerelease_blocked、
    help_ok、major/minor/patch/prerelease、allow_prerelease 等辅助字段。
    """
    if exe_path:
        path = os.path.abspath(os.path.expanduser(str(exe_path)))
        source = "explicit"
    else:
        entry = discover().get("kiln_cli_exe") or {}
        path = entry.get("path", "") if isinstance(entry.get("path"), str) else ""
        source = entry.get("source", "auto")
    available = bool(path) and os.path.isfile(path)
    effective_allow = bool(allow_prerelease) or env_allows_prerelease()
    result = {
        "path": path,
        "source": source,
        "available": available,
        "version": "",
        "major": 0,
        "minor": 0,
        "patch": 0,
        "prerelease": "",
        "is_prerelease": False,
        "meets_baseline": False,
        "below_baseline": False,
        "sha256": "",
        "flags": CapabilityFlags({name: False for name in _HELP_FLAGS}),
        "help_ok": False,
        "selfcheck_ok": False,
        "selfcheck_output": "",
        "allow_prerelease": effective_allow,
        "prerelease_allowed": effective_allow,
        "prerelease_blocked": False,
        "status": "unavailable",
        "accepted": False,
        "usable": False,
        "error": "kiln_not_found",
    }
    if not available:
        return result
    raw = _probe_raw(path)
    result["sha256"] = raw.get("sha256", "")
    result["flags"] = CapabilityFlags(raw.get("flags") or {})
    result["help_ok"] = bool(raw.get("help_ok"))
    result["selfcheck_ok"] = bool(raw.get("selfcheck_ok"))
    result["selfcheck_output"] = raw.get("selfcheck_raw", "")
    semver = extract_semver(raw.get("version", "")) if raw.get("version_ok") else None
    if semver is None:
        result["status"] = "version_failed"
        result["error"] = raw.get("error") or "version_unparseable"
        return result
    result["version"] = str(semver)
    result["major"] = semver.major
    result["minor"] = semver.minor
    result["patch"] = semver.patch
    result["prerelease"] = semver.prerelease
    result["is_prerelease"] = semver.is_prerelease
    result["meets_baseline"] = semver.core >= BASELINE
    result["below_baseline"] = not result["meets_baseline"]
    result["prerelease_blocked"] = bool(semver.is_prerelease and not effective_allow)
    if result["below_baseline"]:
        result["status"] = "below_baseline"
        result["error"] = "below_baseline"
    elif result["prerelease_blocked"]:
        result["status"] = "prerelease_blocked"
        result["error"] = "prerelease_requires_opt_in"
    elif not result["help_ok"]:
        result["status"] = "help_failed"
        result["error"] = "export_help_failed"
    elif not result["selfcheck_ok"]:
        result["status"] = "selfcheck_failed"
        result["error"] = "selfcheck_failed"
    else:
        result["status"] = "ok"
        result["error"] = ""
    result["accepted"] = result["status"] == "ok"
    result["usable"] = result["accepted"] or (
        result["below_baseline"] and result["help_ok"]
    )
    return result


# ---------------------------------------------------------------- OmniSVG 可选引擎探测
# 约定:只读、零下载、绝不加载模型权重;仅检查开关、路径/脚本存在性、端点 URL 格式与 GPU 提示。
OMNISVG_MODEL_SPECS = {
    "4B": {"label": "OmniSVG1.1-4B", "vram_min_gb": 17, "vram_recommended_gb": 24},
    "8B": {"label": "OmniSVG1.1-8B", "vram_min_gb": 26, "vram_recommended_gb": 32},
}
_OMNISVG_WEIGHT_CONFIG_NAMES = {"config.json", "model_index.json", "generation_config.json"}
_OMNISVG_WEIGHT_EXTS = (".safetensors", ".bin", ".pt", ".pth", ".gguf", ".onnx")
_OMNISVG_GPU_CACHE: dict = {}


def _omnisvg_flag(value) -> bool:
    if isinstance(value, bool):
        return value
    return str(value if value is not None else "").strip().lower() in ("1", "true", "yes", "on")


def _omnisvg_gpu_info() -> dict:
    cached = _OMNISVG_GPU_CACHE.get("info")
    if isinstance(cached, dict):
        return dict(cached)
    info = {"detected": False, "name": "", "vram_gb": None, "probe": "nvidia-smi-not-found"}
    exe = shutil.which("nvidia-smi") or shutil.which("nvidia-smi.exe")
    if exe and os.path.isfile(exe):
        info["probe"] = "nvidia-smi"
        try:
            proc = subprocess.run(
                [exe, "--query-gpu=name,memory.total", "--format=csv,noheader,nounits"],
                capture_output=True, timeout=1.5,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0,
            )
            text = (proc.stdout or b"").decode("utf-8", errors="replace").strip()
            if proc.returncode == 0 and text:
                first = text.splitlines()[0]
                name, _, mem = first.rpartition(",")
                if not name:
                    name, mem = first, ""
                vram_mb = 0.0
                try:
                    vram_mb = float(mem.strip())
                except ValueError:
                    vram_mb = 0.0
                info.update(detected=True, name=name.strip()[:120],
                            vram_gb=round(vram_mb / 1024.0, 1) if vram_mb > 0 else None)
        except Exception:  # noqa: BLE001 — 探测失败绝不阻断
            pass
    _OMNISVG_GPU_CACHE["info"] = dict(info)
    return info


def clear_omnisvg_cache() -> None:
    _OMNISVG_GPU_CACHE.clear()


def _omnisvg_hardware_hint(model_size: str, gpu: dict) -> str:
    spec = OMNISVG_MODEL_SPECS.get(model_size) or OMNISVG_MODEL_SPECS["4B"]
    base = (f"{spec['label']} 建议 ≥{spec['vram_min_gb']}GB VRAM（舒适 {spec['vram_recommended_gb']}GB）；"
            f"显存不足或无独立显卡时保持关闭，自动走 Artboard 原生矢量管线")
    if gpu.get("detected"):
        vram = gpu.get("vram_gb")
        vram_text = f"{vram:g}GB VRAM" if isinstance(vram, (int, float)) else "显存未知"
        state = "满足最低要求" if isinstance(vram, (int, float)) and vram >= spec["vram_min_gb"] else "低于建议显存"
        return f"检测到 {gpu.get('name') or 'NVIDIA GPU'}（{vram_text}，{state}）；{base}"
    return f"未检测到 NVIDIA GPU（nvidia-smi 不可用）；{base}"


def _omnisvg_weight_check(weight_path: str) -> dict:
    out = {"weight_exists": False, "weight_non_empty": False, "weight_has_model_config": False,
           "weight_entries": 0, "model_files": []}
    if not weight_path:
        return out
    try:
        if not os.path.isdir(weight_path):
            return out
        out["weight_exists"] = True
        names = os.listdir(weight_path)
        out["weight_entries"] = len(names)
        out["weight_non_empty"] = bool(names)
        hits = [n for n in names if os.path.isfile(os.path.join(weight_path, n)) and (
            n.lower() in _OMNISVG_WEIGHT_CONFIG_NAMES or n.lower().endswith(_OMNISVG_WEIGHT_EXTS))]
        out["model_files"] = hits[:8]
        out["weight_has_model_config"] = bool(hits)
    except OSError:
        pass
    return out


def _omnisvg_python_check(python_path: str) -> dict:
    out = {"python_exists": False, "python_executable": False}
    if not python_path or not os.path.isfile(python_path):
        return out
    out["python_exists"] = True
    if os.name == "nt":
        out["python_executable"] = os.path.splitext(python_path)[1].lower() in (".exe", ".bat", ".cmd", ".com")
    else:
        out["python_executable"] = os.access(python_path, os.X_OK)
    return out


def _probe_endpoint_reachable(endpoint: str, timeout: float = 3.0) -> tuple:
    """轻量可达性探测:任何 HTTP 响应都算可达;连接失败/超时返回 False。"""
    import urllib.error
    import urllib.request
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    req = urllib.request.Request(endpoint, method="GET", headers={"Accept": "application/json, text/plain, */*"})
    try:
        with opener.open(req, timeout=timeout) as resp:
            return True, f"HTTP {getattr(resp, 'status', 200)}"
    except urllib.error.HTTPError as exc:
        try:
            code = exc.code
        finally:
            exc.close()
        return True, f"HTTP {code}"
    except Exception as exc:  # noqa: BLE001
        return False, f"{type(exc).__name__}: {exc}"


def probe_omnisvg(check_endpoint: bool = False) -> dict:
    """只读探测 OmniSVG 可选高配矢量引擎。

    默认零网络、零下载、不加载权重;check_endpoint=True 时仅在 endpoint 模式下做一次
    短超时可达性检查(设置页「检测状态 / 测试连接」按钮)。
    """
    enabled = _omnisvg_flag(c.cfg_raw('omnisvg_enabled', False))
    mode_raw = str(c.cfg_raw('omnisvg_mode', 'local') or 'local').strip().lower()
    mode = 'endpoint' if mode_raw == 'endpoint' else 'local'
    repo_dir = str(c.cfg_raw('omnisvg_repo_dir', '') or '').strip()
    weight_path = str(c.cfg_raw('omnisvg_weight_path', '') or '').strip()
    python_path = str(c.cfg_raw('omnisvg_python', '') or '').strip()
    size_raw = str(c.cfg_raw('omnisvg_model_size', '4B') or '4B').strip().upper()
    model_size = '8B' if size_raw == '8B' else '4B'
    endpoint = str(c.cfg_raw('omnisvg_endpoint', '') or '').strip()
    spec = OMNISVG_MODEL_SPECS[model_size]
    gpu = _omnisvg_gpu_info()
    checks = {
        "repo_dir_configured": bool(repo_dir),
        "repo_dir_exists": bool(repo_dir) and os.path.isdir(repo_dir),
        "inference_exists": bool(repo_dir) and os.path.isfile(os.path.join(repo_dir, "inference.py")),
        "endpoint_configured": bool(endpoint),
        "endpoint_valid": bool(endpoint) and c.valid_http_url(endpoint),
    }
    checks.update(_omnisvg_weight_check(weight_path))
    checks.update(_omnisvg_python_check(python_path))
    result = {
        "ok": True,
        "cmd": "probe",
        "enabled": enabled,
        "mode": mode,
        "available": False,
        "ready": False,
        "status": "disabled",
        "ready_reason": "",
        "fallback": "artboard_native",
        "fallback_engine": "artboard_native",
        "model_size": model_size,
        "model_label": spec["label"],
        "repo_dir": repo_dir,
        "weight_path": weight_path,
        "python": python_path,
        "endpoint": endpoint,
        "hardware_hint": _omnisvg_hardware_hint(model_size, gpu),
        "vram_min_gb": spec["vram_min_gb"],
        "vram_recommended_gb": spec["vram_recommended_gb"],
        "gpu": gpu,
        "checks": checks,
    }
    if not enabled:
        result["status"] = "disabled"
        result["ready_reason"] = "未启用（默认关闭）：矢量绘制走 Artboard 原生 Agent + 知识库 + SVG 工具"
        return result
    if mode == "endpoint":
        if not endpoint:
            result["status"] = "needs_config"
            result["ready_reason"] = "需配置：远端模式缺少推理端点 URL"
            return result
        if not c.valid_http_url(endpoint):
            result["status"] = "needs_config"
            result["ready_reason"] = "需配置：远端端点需为 http:// 或 https:// 开头的合法 URL"
            return result
        if check_endpoint:
            reachable, detail = _probe_endpoint_reachable(endpoint)
            checks["endpoint_reachable"] = bool(reachable)
            checks["endpoint_detail"] = detail
            if not reachable:
                result["status"] = "fallback"
                result["ready_reason"] = f"远端端点不可达（{detail}），已自动回退 Artboard 原生引擎"
                return result
        result["available"] = True
        result["ready"] = True
        result["status"] = "ready"
        result["ready_reason"] = f"已就绪：远端推理端点（{endpoint}）"
        return result
    problems = []
    if not repo_dir:
        problems.append("未配置 OmniSVG 仓库目录")
    elif not checks["repo_dir_exists"]:
        problems.append("OmniSVG 仓库目录不存在")
    elif not checks["inference_exists"]:
        problems.append("OmniSVG 仓库缺少 inference.py")
    if not weight_path:
        problems.append("未配置模型权重目录")
    elif not checks["weight_exists"]:
        problems.append("模型权重目录不存在")
    elif not checks["weight_non_empty"]:
        problems.append("模型权重目录为空")
    elif not checks["weight_has_model_config"]:
        problems.append("模型权重目录未发现模型配置文件（如 config.json / *.safetensors）")
    if not python_path:
        problems.append("未配置 Python 解释器")
    elif not checks["python_exists"]:
        problems.append("Python 解释器不存在")
    elif not checks["python_executable"]:
        problems.append("Python 解释器不可执行")
    if problems:
        result["status"] = "needs_config"
        result["ready_reason"] = "需配置：" + "；".join(problems)
        return result
    result["available"] = True
    result["ready"] = True
    result["status"] = "ready"
    result["ready_reason"] = f"已就绪：本地推理（{spec['label']}）"
    return result
