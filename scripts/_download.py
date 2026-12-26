"""artboard 共享下载器:带超时、低速熔断、多镜像兜底、带重试、带进度、临时文件必清理。

背景:原先各 setup 脚本各写一份 `urllib.request.urlretrieve(...)`,无 timeout
(跨境网络下进程可无限期挂起,表现为"卡死无输出"),失败后残留 _xx.zip 不清理。
本模块统一实现 `urlopen` + 分块写盘(urlretrieve 不支持 timeout),用法:

    from _download import download, github_mirror_urls
    download(url, dest)                       # 默认 180s 超时,自动 GitHub 镜像兜底
    download(url, dest, mirrors=[...], headers={"Referer": "..."}, label="FFmpeg")

特性:
- 先写 `<dest>.part`,成功才 os.replace → 绝不留下半个文件
- 失败自动删除 .part,按 retries 重试(退避 2s / 4s)
- 尊重 config.json 的 proxy / 环境变量 ARTBOARD_PROXY;死代理自动探活跳过
- GitHub URL 自动附加加速镜像兜底(可用 ARTBOARD_GH_MIRROR 指定自定义镜像前缀)
- 低速熔断:当仍有备选源且连续 15s 速度低于 12 KB/s 时自动切下一镜像,避免龟速卡死
"""

import os
import sys
import time
import urllib.request

DEFAULT_TIMEOUT = 180      # 单次读取超时(秒)
DEFAULT_RETRIES = 1        # 每个源的重试次数(多镜像下总尝试次数更均衡)
CHUNK = 1 << 18            # 256KB
STALL_MIN_BPS = 12 * 1024  # 12 KB/s 低速阈值
STALL_WINDOW_SEC = 15.0    # 连续低速超过 15 秒即切换备选源

# 仅用于 GitHub 公开只读资源(Kiln 发行版有强制 SHA-256 校验,字体/FFmpeg 有 zip/字节校验)
DEFAULT_GH_MIRRORS = (
    "https://gh-proxy.org/",
    "https://ghfast.top/",
    "https://hk.gh-proxy.org/",
)


def _proxy() -> str:
    try:
        from _config import proxy_active
        return proxy_active() or ""
    except Exception:
        return ""


def _proxy_alive(proxy: str, timeout: float = 3.0) -> bool:
    """TCP 探活代理地址(host:port);解析失败即视为不可达。"""
    try:
        from urllib.parse import urlparse
        u = urlparse(proxy)
        host = u.hostname or ""
        port = u.port or (443 if u.scheme == "https" else 80)
        import socket
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except OSError:
        return False


def github_mirror_urls(url: str) -> list[str]:
    """为 github.com / raw.githubusercontent.com 直链生成加速镜像候选列表(不含原 URL)。"""
    low = (url or "").strip().lower()
    if not (low.startswith("https://github.com/") or low.startswith("https://raw.githubusercontent.com/")):
        return []
    prefixes: list[str] = []
    env_m = os.environ.get("ARTBOARD_GH_MIRROR", "").strip()
    if env_m:
        for part in env_m.split(","):
            p = part.strip()
            if p:
                prefixes.append(p if p.endswith("/") else p + "/")
    for p in DEFAULT_GH_MIRRORS:
        if p not in prefixes:
            prefixes.append(p)
    return [p + url for p in prefixes]


def _opener(proxy: str) -> urllib.request.OpenerDirector:
    if proxy:
        return urllib.request.build_opener(
            urllib.request.ProxyHandler({"http": proxy, "https": proxy}))
    return urllib.request.build_opener()


def _printer(label: str):
    last = [0.0]

    def hook(done: int, total: int, bps: float = 0.0) -> None:
        now = time.time()
        if now - last[0] > 0.25 or (total > 0 and done >= total):
            last[0] = now
            spd = f" · {bps / 1024:.0f} KB/s" if bps > 0 else ""
            if total > 0:
                print(
                    f"\r  {label} {done / 1048576:.1f}/{total / 1048576:.1f} MB"
                    f" ({min(100, done * 100 // total)}%){spd}   ",
                    end="", flush=True,
                )
            else:
                print(f"\r  {label} {done / 1048576:.1f} MB{spd}   ", end="", flush=True)
    return hook


def download(
    url: str,
    dest: str,
    timeout: float = DEFAULT_TIMEOUT,
    retries: int = DEFAULT_RETRIES,
    label: str = "",
    proxy: str = "",
    mirrors: list[str] | None = None,
    auto_github_mirrors: bool = True,
    headers: dict[str, str] | None = None,
    stall_check: bool = True,
    manual_hint: str = "",
) -> str:
    """下载 url → dest。支持多镜像与低速熔断;彻底失败抛 RuntimeError(带原因与补救指引)。"""
    label = label or os.path.basename(dest) or "下载"
    proxy = proxy or _proxy()
    parent = os.path.dirname(os.path.abspath(dest))
    if parent:
        os.makedirs(parent, exist_ok=True)
    part = os.path.abspath(dest) + ".part"

    # 构建候选源列表:主源 + 显式 mirrors + GitHub 自动镜像(去重)
    candidate_urls: list[tuple[str, str]] = [("主源", url)]
    seen_urls = {url}
    extra_urls: list[str] = list(mirrors or [])
    if auto_github_mirrors:
        extra_urls.extend(github_mirror_urls(url))
    for idx, murl in enumerate(extra_urls, 1):
        if murl and murl not in seen_urls:
            seen_urls.add(murl)
            candidate_urls.append((f"镜像#{idx}", murl))

    # 传输模式序列:配置了代理 → [代理, 直连];代理探活失败直接跳过
    modes: list[tuple[str, str]] = []
    if proxy:
        if _proxy_alive(proxy):
            modes.append(("代理", proxy))
        else:
            print(f"  △ {label} 配置的代理 {proxy} 不可达(无进程监听),改直连")
    modes.append(("直连", ""))

    # 尝试计划:若配置了活跃代理,先代理拉主源;再直连主源;再依次走加速镜像(直连)
    plan: list[tuple[str, str, str]] = []
    for mode_name, mode_proxy in modes:
        plan.append((f"{mode_name}/主源", mode_proxy, url))
    for src_name, src_url in candidate_urls[1:]:
        plan.append((f"直连/{src_name}", "", src_url))

    req_headers = {"User-Agent": "artboard-skill"}
    if headers:
        req_headers.update(headers)

    last_err: Exception | None = None
    tried: list[str] = []
    total_steps = len(plan)

    for step_idx, (tag, mode_proxy, cur_url) in enumerate(plan):
        has_fallback = step_idx < total_steps - 1
        step_retries = retries if not has_fallback else min(retries, 1)
        for attempt in range(step_retries + 1):
            try:
                opener = _opener(mode_proxy)
                req = urllib.request.Request(cur_url, headers=req_headers)
                with opener.open(req, timeout=timeout) as resp:
                    total = int(resp.headers.get("Content-Length") or 0)
                    hook = _printer(label)
                    done = 0
                    win_start = time.monotonic()
                    win_bytes = 0
                    with open(part, "wb") as f:
                        while True:
                            chunk = resp.read(CHUNK)
                            if not chunk:
                                break
                            f.write(chunk)
                            n = len(chunk)
                            done += n
                            win_bytes += n
                            now = time.monotonic()
                            elapsed = now - win_start
                            bps = win_bytes / elapsed if elapsed > 0.2 else 0.0
                            hook(done, total, bps)
                            if stall_check and has_fallback and elapsed >= STALL_WINDOW_SEC:
                                if bps < STALL_MIN_BPS:
                                    raise TimeoutError(
                                        f"下载过慢({bps / 1024:.1f} KB/s < {STALL_MIN_BPS // 1024} KB/s),切换备选源"
                                    )
                                win_start = now
                                win_bytes = 0
                if not os.path.isfile(part) or os.path.getsize(part) == 0:
                    raise RuntimeError("下载结果为空(0 字节)")
                os.replace(part, dest)
                size_mb = os.path.getsize(dest) / 1048576
                print(f"\r  {label} 完成-{tag}({size_mb:.1f} MB)           ")
                return dest
            except Exception as exc:  # noqa: BLE001
                last_err = exc
                tried.append(f"{tag}:{exc}")
                try:
                    if os.path.isfile(part):
                        os.remove(part)
                except OSError:
                    pass
                if attempt < step_retries:
                    wait = 2 * (attempt + 1)
                    print(f"\n  △ {label} {tag}第 {attempt + 1} 次失败({exc}),{wait}s 后重试…")
                    time.sleep(wait)
                elif has_fallback:
                    print(f"\n  △ {label} {tag}不可用({exc}),自动切换下一源…")

    proxy_cfg = f"config.json proxy = {proxy}" if proxy else "config.json 未配置 proxy"
    hint_line = f"  · {manual_hint}" if manual_hint else f"  · 或手动下载后放到: {dest}"
    raise RuntimeError(
        f"{label} 下载失败: {last_err}\n"
        f"  主源地址: {url}\n"
        f"  尝试轨迹: {'; '.join(tried[-6:]) if tried else '(未发起)'}\n"
        f"  当前: {proxy_cfg}\n"
        f"  · 代理连接拒绝 = 代理进程未运行(常见:代理客户端没启动);\n"
        f"  · 可设环境变量 ARTBOARD_GH_MIRROR=https://<镜像域名>/ 或在 config.json 填 proxy;\n"
        f"{hint_line}"
    )
