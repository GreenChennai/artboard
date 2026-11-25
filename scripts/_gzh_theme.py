"""公众号统一主题真相源(图文 gzh_article + 双封面 gzh_cover 共用;v2.0 扩容至 10 套)。

为什么存在:此前封面与图文各有 THEME 表,**名字不同、色板结构不同**,
`green` 甚至"同名不同色"——"图文带同风格封面"在旧状态下做不到。
本模块是唯一色源:一处改色,两个产物同时变;**任何一方不得自带私有色值**。

角色总表(两边各自取用):
  bg/bg2     封面底 / 渐变第二色      图文:强调底(引用块)
  surface    封面卡片面               图文:代码块底
  ink/text   封面主文字               图文:正文色
  muted      封面次要文字             图文:次要/图注
  primary    封面主强调(线条/编号)   图文:主色(标题/链接/引用竖线)
  accent     封面强调(≤1 处)        图文:强调(≤1 处)
  border     封面分隔线               图文:表格/分割线
  soft       封面浅底块               图文:引用块底
  quote      —                        图文:引文文字

旧名别名(D-11-8):blue→ink / dark→night / default→ink / orange→warm / green→grass;
使用旧名**打印一次性弃用提示**(green 必须明示"色值已统一")。
"""

from __future__ import annotations

import sys

# 10 套统一主题 × 全量角色(原 6 套 100% 保留兼容 + 新增 4 套高审美本土/流光旗舰主题)
THEMES: dict[str, dict[str, str]] = {
    "ink":      {"bg": "#0f1b3d", "bg2": "#1b2f66", "surface": "#141f47",
                 "ink": "#f5f7ff", "text": "#e8ecf8", "muted": "#a9b3cf",
                 "primary": "#3b82f6", "accent": "#3b82f6",
                 "border": "#2a3a6b", "soft": "#16224d", "quote": "#9fb0d8"},
    "night":    {"bg": "#16130f", "bg2": "#2c2620", "surface": "#201b15",
                 "ink": "#faf7f2", "text": "#f2ede4", "muted": "#b3a892",
                 "primary": "#e8b04b", "accent": "#e8b04b",
                 "border": "#3a332a", "soft": "#241f18", "quote": "#cbb98a"},
    "warm":     {"bg": "#fdf3e7", "bg2": "#f6e3cd", "surface": "#fff9f0",
                 "ink": "#3a2c1e", "text": "#4a3b2c", "muted": "#96897f",
                 "primary": "#d47435", "accent": "#c96f2e",
                 "border": "#ecdcd0", "soft": "#faf5ef", "quote": "#75655a"},
    "grass":    {"bg": "#12291c", "bg2": "#1d4029", "surface": "#163322",
                 "ink": "#f0f7f1", "text": "#dfeee2", "muted": "#8a938c",
                 "primary": "#1a7a4f", "accent": "#4ade80",
                 "border": "#dfe8e2", "soft": "#f3f8f5", "quote": "#5a6b60"},
    "red":      {"bg": "#2b1210", "bg2": "#451b16", "surface": "#331713",
                 "ink": "#fbf1ef", "text": "#f0e2df", "muted": "#928a88",
                 "primary": "#c0392b", "accent": "#e05a4a",
                 "border": "#ecd6d3", "soft": "#faf3f2", "quote": "#6e605d"},
    "mono":     {"bg": "#111111", "bg2": "#232323", "surface": "#1a1a1a",
                 "ink": "#f7f7f5", "text": "#eeeeec", "muted": "#999995",
                 "primary": "#444444", "accent": "#777774",
                 "border": "#e5e5e5", "soft": "#f7f7f7", "quote": "#666666"},
    # ── v2.0 新增 4 套高审美本土/流光旗舰主题(源自 18 张双封面参考 + 实战红金规范) ──
    "cinnabar": {"bg": "#4d0d11", "bg2": "#84181e", "surface": "#3a0a0d",
                 "ink": "#fff7ee", "text": "#f4e6d8", "muted": "#e4d3c6",
                 "primary": "#c8102e", "accent": "#f0c08e",
                 "border": "#7a2c2f", "soft": "#faf1ec", "quote": "#a8443d"},
    "celadon":  {"bg": "#f5efe2", "bg2": "#e6dbc5", "surface": "#fbf7ee",
                 "ink": "#1f1a17", "text": "#2c241e", "muted": "#6e6357",
                 "primary": "#244f4b", "accent": "#a92b23",
                 "border": "#ded3be", "soft": "#f8f4eb", "quote": "#4d6b66"},
    "aurora":   {"bg": "#0a2dc4", "bg2": "#07186e", "surface": "#1137d8",
                 "ink": "#ffffff", "text": "#eef4ff", "muted": "#bfd3ff",
                 "primary": "#2563eb", "accent": "#ffd84d",
                 "border": "#2d55e0", "soft": "#eff5ff", "quote": "#3b65d6"},
    "coral":    {"bg": "#fff1e8", "bg2": "#ffd4be", "surface": "#fff8f3",
                 "ink": "#3b1712", "text": "#4a241c", "muted": "#8a5c50",
                 "primary": "#d13223", "accent": "#e04826",
                 "border": "#f0cfc0", "soft": "#fff5ef", "quote": "#a84836"},
}

# 旧名 → 新名(使用即弃用提示;green 高危:同名不同色已统一)
ALIASES: dict[str, str] = {
    "blue": "ink",      # 封面旧名
    "dark": "night",    # 封面旧名
    "default": "ink",   # 图文旧名
    "orange": "warm",   # 图文旧名
    "green": "grass",   # 双方旧名,同名不同色 → 已统一
}

# 浅底主题(封面 muted/line 用深色 rgba;深底主题用浅色 rgba)
_LIGHT_BG = {"warm", "celadon", "coral"}


def resolve(name: str, where: str = "") -> tuple[str, dict[str, str], bool]:
    """主题名解析(含别名)→ (规范名, 全量角色, 是否弃用名)。未知名抛 KeyError。"""
    canonical = name
    aliased = False
    if name in ALIASES:
        canonical = ALIASES[name]
        aliased = True
        note = ("色值已统一到全局主题源,与旧 green 不同" if name == "green"
                else f"请改用 {canonical}")
        print(f"△ 主题名「{name}」已弃用 → 改用「{canonical}」({note})。"
              f"本提示只提醒,不影响出图。", file=sys.stderr)
    t = THEMES[canonical]
    return canonical, t, aliased


def cover_roles(name: str) -> dict[str, str]:
    """封面用角色子集(bg/bg2/ink/accent/muted/line;键名与旧封面 THEMES 完全一致)。"""
    canonical, t, _ = resolve(name)
    if canonical in _LIGHT_BG:
        return {"bg": t["bg"], "bg2": t["bg2"], "ink": t["ink"],
                "accent": t["accent"],
                "muted": "rgba(58,44,30,.68)", "line": "rgba(58,44,30,.18)"}
    return {"bg": t["bg"], "bg2": t["bg2"], "ink": t["ink"], "accent": t["accent"],
            "muted": "rgba(245,247,255,.76)", "line": "rgba(255,255,255,.22)"}


def article_roles(name: str) -> dict[str, str]:
    """图文用角色子集(primary/text/muted/soft/border/quote)。"""
    _, t, _ = resolve(name)
    return {"primary": t["primary"], "text": t["text"], "muted": t["muted"],
            "soft": t["soft"], "border": t["border"], "quote_text": t["quote"]}


def cover_themes() -> tuple[dict[str, dict[str, str]], dict[str, str]]:
    """全部封面主题(供 gzh_cover 的 THEMES 惯用法)+ 别名表。"""
    themes = {name: cover_roles(name) for name in THEMES}
    return themes, dict(ALIASES)


def article_themes() -> tuple[dict[str, dict[str, str]], dict[str, str]]:
    """全部图文主题(供 gzh_article 的 THEMES 惯用法)+ 别名表。"""
    themes = {name: article_roles(name) for name in THEMES}
    return themes, dict(ALIASES)
