"""artboard 设计速查与参数计算引擎(纯 stdlib, <25ms, 为 Agent 省 Token 且零手抄误差)。

把重复性查询表、固定表单模板与精确算术从长 Markdown 抽离为确定性脚本:
  gradient   24 套大师级渐变/Mesh 背景配方查询与 CSS 直出(替代通读整本渐变手册)
  palette    12 套中国高审美本土色板查询与 :root tokens 直出
  ai-prompt  无生图能力时的「即拷即用结构化 AI 生图提示词卡」标准生成器
  optical    光学圆角同心公式 + 比例字号阶梯 + 有色阴影计算器
  size       常用物料画布尺寸、scale 2 导出像素与安全边距速查
  tokens     风格(8 套风格 slug / 色板名 / G01–G24)+ 5 轴向量 → 统一 :root(--c-* + --ab-*)

用法示例:
  python scripts/design_kit.py gradient --list
  python scripts/design_kit.py gradient G09 --css
  python scripts/design_kit.py gradient --mood 国风
  python scripts/design_kit.py palette 朱砂宫墙 --css
  python scripts/design_kit.py ai-prompt --scene new-chinese --subject "青梅枝与白瓷茶杯" --ar 3:4
  python scripts/design_kit.py optical --inner-radius 12 --padding 16 --base 16 --ratio 1.414
  python scripts/design_kit.py size xhs
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path

GRAIN_CSS = (
    '.bg-grain::after {\n'
    '  content: ""; position: absolute; inset: 0; pointer-events: none; z-index: 99;\n'
    '  opacity: 0.04;\n'
    '  background-image: url("data:image/svg+xml,%3Csvg viewBox=\'0 0 200 200\' '
    'xmlns=\'http://www.w3.org/2000/svg\'%3E%3Cfilter id=\'n\'%3E%3CfeTurbulence '
    'type=\'fractalNoise\' baseFrequency=\'0.85\' numOctaves=\'3\' stitchTiles=\'stitch\'/%3E'
    '%3C/filter%3E%3Crect width=\'100%25\' height=\'100%25\' filter=\'url(%23n)\'/%3E%3C/svg%3E");\n'
    '}'
)

# 24 套大师级渐变背景配方(与 references/gradient-background-system.md 一一对应)
GRADIENTS: dict[str, dict] = {
    "G01": {"name": "晨雾杏仁", "series": "暖调纸感", "tags": "小红书 干货 手账 轻食 品牌 暖白",
            "ink": "#1F1A17", "muted": "#6E6359", "accent": "#C65B2B",
            "bg": "radial-gradient(circle at 18% 15%, rgba(255, 224, 189, 0.72), transparent 52%), radial-gradient(circle at 86% 82%, rgba(235, 198, 165, 0.55), transparent 55%), linear-gradient(160deg, #FDF9F3 0%, #F6EDE1 55%, #EFE3D3 100%)"},
    "G02": {"name": "宣纸日光", "series": "暖调纸感", "tags": "新中式 节气 文化 书单 宣纸 暖底",
            "ink": "#221C16", "muted": "#706458", "accent": "#A92B23",
            "bg": "radial-gradient(ellipse at 80% 18%, rgba(232, 206, 164, 0.45), transparent 55%), radial-gradient(ellipse at 12% 88%, rgba(196, 179, 154, 0.35), transparent 50%), linear-gradient(180deg, #F8F4EB 0%, #F1E9DA 100%)"},
    "G03": {"name": "奶油青提", "series": "暖调纸感", "tags": "健康 轻食 春日 清新 小红书 抹茶 绿",
            "ink": "#192920", "muted": "#556B5E", "accent": "#D66335",
            "bg": "radial-gradient(circle at 82% 16%, rgba(194, 227, 199, 0.75), transparent 52%), radial-gradient(circle at 14% 85%, rgba(244, 232, 195, 0.65), transparent 54%), linear-gradient(155deg, #F8FAF4 0%, #EDF3E9 100%)"},
    "G04": {"name": "玫瑰盐雾", "series": "暖调纸感", "tags": "美妆 护肤 女性 香氛 温柔 粉",
            "ink": "#291B1E", "muted": "#735D62", "accent": "#B53E52",
            "bg": "radial-gradient(circle at 22% 18%, rgba(246, 204, 210, 0.65), transparent 52%), radial-gradient(circle at 85% 78%, rgba(244, 224, 202, 0.60), transparent 55%), linear-gradient(165deg, #FDF7F8 0%, #F6EAEB 100%)"},
    "G05": {"name": "天青汝窑", "series": "东方雅色", "tags": "国风 茶空间 宋代 节气 东方 青",
            "ink": "#162624", "muted": "#516B67", "accent": "#B64830",
            "bg": "radial-gradient(circle at 75% 22%, rgba(173, 210, 204, 0.58), transparent 55%), radial-gradient(circle at 20% 80%, rgba(226, 234, 228, 0.8), transparent 55%), linear-gradient(165deg, #F1F6F4 0%, #DFEBE7 58%, #D3E3DE 100%)"},
    "G06": {"name": "远山黛雾", "series": "东方雅色", "tags": "国风 深度 演讲 人文 思辨 灰蓝",
            "ink": "#182128", "muted": "#556470", "accent": "#C48B3B",
            "bg": "radial-gradient(ellipse at 50% 100%, rgba(133, 159, 173, 0.42), transparent 60%), linear-gradient(180deg, #F2F5F7 0%, #E1E8EC 55%, #CFDCE2 100%)"},
    "G07": {"name": "松烟墨金", "series": "东方雅色", "tags": "国风 年礼 白酒 周年庆 黑金 暗底 书法",
            "ink": "#F4ECDC", "muted": "#A89C88", "accent": "#D6A954",
            "bg": "radial-gradient(circle at 78% 20%, rgba(201, 155, 75, 0.24), transparent 48%), radial-gradient(circle at 18% 84%, rgba(112, 86, 52, 0.22), transparent 52%), linear-gradient(150deg, #171412 0%, #1F1A16 52%, #12100E 100%)"},
    "G08": {"name": "故宫宫墙", "series": "东方雅色", "tags": "国风 春节 国庆 喜报 节庆 大促 红金",
            "ink": "#FFF6EA", "muted": "#E5C5B5", "accent": "#F2C96B",
            "bg": "radial-gradient(circle at 80% 15%, rgba(235, 168, 86, 0.28), transparent 48%), radial-gradient(circle at 15% 85%, rgba(84, 12, 12, 0.65), transparent 55%), linear-gradient(155deg, #8F1F1B 0%, #6E1412 52%, #470B0B 100%)"},
    "G09": {"name": "曜石冷银", "series": "深色发布", "tags": "科技 发布会 硬件 AI 极客 深色 KV",
            "ink": "#F3F5F8", "muted": "#8F98A6", "accent": "#5CE1E6",
            "bg": "radial-gradient(ellipse 65% 45% at 72% 18%, rgba(168, 198, 232, 0.22), transparent 62%), radial-gradient(circle at 18% 85%, rgba(72, 118, 148, 0.18), transparent 55%), linear-gradient(160deg, #0D1016 0%, #131822 50%, #090B0F 100%)"},
    "G10": {"name": "暗夜琥珀", "series": "深色发布", "tags": "电影 展演 音乐节 深夜 餐饮 暗调 暖光",
            "ink": "#F5EFE6", "muted": "#A39686", "accent": "#E89B42",
            "bg": "radial-gradient(circle at 74% 24%, rgba(232, 138, 56, 0.30), transparent 50%), radial-gradient(circle at 22% 82%, rgba(124, 58, 34, 0.24), transparent 55%), linear-gradient(165deg, #120F0E 0%, #1C1512 52%, #0C0A09 100%)"},
    "G11": {"name": "深海松石", "series": "深色发布", "tags": "金融 峰会 出海 国际 论坛 播客 深青",
            "ink": "#EEF6F6", "muted": "#8CA8AB", "accent": "#F2B84B",
            "bg": "radial-gradient(circle at 82% 20%, rgba(44, 158, 150, 0.30), transparent 50%), radial-gradient(circle at 15% 88%, rgba(18, 76, 92, 0.35), transparent 55%), linear-gradient(155deg, #09171B 0%, #0F272E 52%, #071215 100%)"},
    "G12": {"name": "碳素焦糖", "series": "深色发布", "tags": "咖啡 男装 杂志 播客 深棕 复古",
            "ink": "#F5EDE3", "muted": "#A69482", "accent": "#D97843",
            "bg": "radial-gradient(circle at 70% 28%, rgba(194, 114, 62, 0.26), transparent 52%), linear-gradient(170deg, #191310 0%, #241A15 48%, #120D0B 100%)"},
    "G13": {"name": "落日柑橘", "series": "年轻撞色", "tags": "夏日 饮品 派对 潮玩 活力 招募 橙红",
            "ink": "#FFFDF9", "muted": "#FFE4D1", "accent": "#1A1412",
            "bg": "radial-gradient(circle at 18% 18%, rgba(255, 214, 102, 0.55), transparent 48%), radial-gradient(circle at 86% 84%, rgba(214, 38, 72, 0.52), transparent 54%), linear-gradient(145deg, #FF7B39 0%, #F2523D 52%, #D13347 100%)"},
    "G14": {"name": "克莱因日光", "series": "年轻撞色", "tags": "设计展 演讲 会议 联名 通知 蓝",
            "ink": "#FFFFFF", "muted": "#D6E2FF", "accent": "#FFE14D",
            "bg": "radial-gradient(circle at 82% 16%, rgba(102, 163, 255, 0.48), transparent 50%), radial-gradient(circle at 15% 88%, rgba(12, 34, 138, 0.65), transparent 55%), linear-gradient(155deg, #1E4CF5 0%, #1539C9 52%, #0D258F 100%)"},
    "G15": {"name": "赤陶热浪", "series": "年轻撞色", "tags": "烘焙 秋季 市集 大促 暖红 陶土",
            "ink": "#FFF8F2", "muted": "#F7D7C4", "accent": "#1F1410",
            "bg": "radial-gradient(circle at 20% 22%, rgba(242, 166, 114, 0.55), transparent 50%), linear-gradient(150deg, #D15E3A 0%, #B8452A 54%, #8E2D1E 100%)"},
    "G16": {"name": "电光青柠", "series": "年轻撞色", "tags": "运动 健身 潮牌 快闪 Z世代 酸绿",
            "ink": "#111612", "muted": "#3E4F41", "accent": "#111612",
            "bg": "radial-gradient(circle at 80% 15%, rgba(242, 255, 148, 0.85), transparent 50%), radial-gradient(circle at 15% 85%, rgba(140, 232, 168, 0.65), transparent 55%), linear-gradient(155deg, #E2F76C 0%, #CBEF5B 55%, #B0E268 100%)"},
    "G17": {"name": "瑞士冷纸", "series": "国际商务", "tags": "瑞士 国际 英文 学术 报告 B2B 白皮书 冷灰",
            "ink": "#12151B", "muted": "#5C6573", "accent": "#E03A26",
            "bg": "radial-gradient(circle at 85% 15%, rgba(214, 222, 232, 0.60), transparent 52%), linear-gradient(180deg, #F6F7F9 0%, #ECEFF3 100%)"},
    "G18": {"name": "冰川微光", "series": "国际商务", "tags": "科技 白皮书 医疗 效率 英文 浅蓝",
            "ink": "#101D2C", "muted": "#52677D", "accent": "#1D63DC",
            "bg": "radial-gradient(circle at 16% 18%, rgba(186, 226, 255, 0.65), transparent 50%), radial-gradient(circle at 88% 80%, rgba(210, 235, 248, 0.55), transparent 52%), linear-gradient(160deg, #F5FAFF 0%, #E7F2FA 100%)"},
    "G19": {"name": "雾霾牛仔蓝", "series": "国际商务", "tags": "长文 职场 干货 播客 男装 深蓝",
            "ink": "#F5F7FA", "muted": "#C4D1E0", "accent": "#F2B94B",
            "bg": "radial-gradient(circle at 78% 18%, rgba(124, 162, 204, 0.38), transparent 52%), linear-gradient(155deg, #273D59 0%, #1D2E45 55%, #152234 100%)"},
    "G20": {"name": "铂金灰雾", "series": "国际商务", "tags": "工业 建筑 极简 参数 灰",
            "ink": "#17191C", "muted": "#626770", "accent": "#17191C",
            "bg": "radial-gradient(ellipse at 50% 0%, rgba(255, 255, 255, 0.85), transparent 60%), linear-gradient(180deg, #EAECEF 0%, #DADEE3 100%)"},
    "G21": {"name": "粉橘晨曦极光", "series": "极光流体", "tags": "小红书 喜报 播客 心理 成长 粉橘 极光",
            "ink": "#261816", "muted": "#6E5550", "accent": "#C93B2B",
            "bg": "radial-gradient(at 15% 20%, #FFD6BE 0px, transparent 52%), radial-gradient(at 88% 18%, #F8BBD0 0px, transparent 50%), radial-gradient(at 52% 88%, #FFE8B6 0px, transparent 55%), #FFF7F2"},
    "G22": {"name": "翡翠暖金流光", "series": "极光流体", "tags": "沙龙 年度 复盘 东方 科技 绿金 暗底",
            "ink": "#F4F7F5", "muted": "#9EB8AE", "accent": "#E5BA64",
            "bg": "radial-gradient(at 80% 15%, rgba(229, 186, 100, 0.28) 0px, transparent 48%), radial-gradient(at 18% 72%, rgba(36, 138, 114, 0.42) 0px, transparent 56%), linear-gradient(160deg, #0D201C 0%, #091614 100%)"},
    "G23": {"name": "丝绸酒红暗光", "series": "极光流体", "tags": "奢品 红酒 音乐会 晚宴 圣诞 酒红",
            "ink": "#FBF3EC", "muted": "#D1B0A8", "accent": "#E6BC6A",
            "bg": "radial-gradient(at 76% 20%, rgba(214, 96, 86, 0.34) 0px, transparent 50%), radial-gradient(at 18% 85%, rgba(120, 26, 40, 0.48) 0px, transparent 55%), linear-gradient(155deg, #2B0D14 0%, #1B070C 100%)"},
    "G24": {"name": "微光棱镜白", "series": "极光流体", "tags": "AI 工具 发布 设计大会 创意 浅底 棱镜",
            "ink": "#16181F", "muted": "#5D6373", "accent": "#D94E28",
            "bg": "radial-gradient(at 14% 16%, rgba(255, 212, 184, 0.55) 0px, transparent 46%), radial-gradient(at 86% 24%, rgba(184, 232, 224, 0.52) 0px, transparent 48%), radial-gradient(at 60% 88%, rgba(250, 228, 178, 0.45) 0px, transparent 50%), #FAFBFD"},
}

# 12 组中国高审美本土色板(与 references/china-aesthetic-system.md 一一对应)
PALETTES: dict[str, dict] = {
    "朱砂宫墙": {"bg": "#F6F1E7", "surface": "#EFE7D8", "ink": "#1F1A17", "primary": "#A92B23", "accent": "#C89B4B", "tags": "新中式 春节 年礼 非遗 茶酒"},
    "松烟黛青": {"bg": "#EEF2F0", "surface": "#E2EAE6", "ink": "#182422", "primary": "#244F4B", "accent": "#B85A3A", "tags": "禅意 茶饮 文化展 节气"},
    "宣纸茶韵": {"bg": "#F7F3EA", "surface": "#ECE5D6", "ink": "#2C221A", "primary": "#6E4B2E", "accent": "#B83B2A", "tags": "茶咖 书店 手作 文艺"},
    "敦煌岩彩": {"bg": "#1B1715", "surface": "#28211D", "ink": "#F4E9D7", "primary": "#C65D3B", "accent": "#3E7E7C", "tags": "国潮 音乐节 博物馆 特展"},
    "高级大促红": {"bg": "#1A0B0B", "surface": "#2B1111", "ink": "#FFF6EB", "primary": "#D9231E", "accent": "#F2C14E", "tags": "双11 618 周年庆 电商 促销"},
    "新消费奶油绿": {"bg": "#F9F6EE", "surface": "#F0ECE0", "ink": "#223026", "primary": "#2F6B48", "accent": "#D9683A", "tags": "茶饮 轻食 烘焙 健康 小红书"},
    "东方极简灰金": {"bg": "#121316", "surface": "#1C1E24", "ink": "#EFECE6", "primary": "#C9A461", "accent": "#8E95A2", "tags": "高端 发布会 地产 白酒 年报"},
    "青绿山水": {"bg": "#F2F6F3", "surface": "#E4EEE8", "ink": "#172A25", "primary": "#1D6F63", "accent": "#C99A49", "tags": "节气 文旅 康养 国风"},
    "港风胶片夜": {"bg": "#101318", "surface": "#1A2029", "ink": "#F0ECE1", "primary": "#D94E3B", "accent": "#2FA69A", "tags": "影视 餐饮 夜市 LIVEHOUSE 城市"},
    "素雅知性米蓝": {"bg": "#F5F6F8", "surface": "#EAECEF", "ink": "#141D2E", "primary": "#214A8A", "accent": "#C94A38", "tags": "知识 公众号 长文 职场 B2B"},
    "多巴胺潮玩": {"bg": "#FAF7F0", "surface": "#FFFDF8", "ink": "#161616", "primary": "#FF4D2D", "accent": "#2455FF", "tags": "潮牌 快闪 市集 年轻 周末"},
    "暖糯手账杏": {"bg": "#FDF6EC", "surface": "#F7EBD9", "ink": "#3A2B20", "primary": "#C66A36", "accent": "#4F7D5B", "tags": "小红书 攻略 母婴 探店 生活"},
}

SIZES_QUICK: dict[str, dict] = {
    "xhs":      {"w": 1080, "h": 1440, "scale": 2, "safe_pct": 8, "desc": "小红书封面/内页 3:4"},
    "square":   {"w": 1080, "h": 1080, "scale": 2, "safe_pct": 6, "desc": "电商主图/朋友圈方图 1:1"},
    "kv":       {"w": 1920, "h": 1080, "scale": 2, "safe_pct": 6, "desc": "发布会主 KV / 横版 Banner 16:9"},
    "9x16":     {"w": 1080, "h": 1920, "scale": 2, "safe_pct": 8, "desc": "抖音/视频号/手机海报 9:16(底部留 30% 安全区)"},
    "gzh-main": {"w": 900,  "h": 383,  "scale": 2, "safe_pct": 6, "desc": "公众号头条主封面 2.35:1"},
    "gzh-sub":  {"w": 383,  "h": 383,  "scale": 2, "safe_pct": 8, "desc": "公众号次条方图 1:1"},
    "gzh-dual": {"w": 1283, "h": 383,  "scale": 2, "safe_pct": 6, "desc": "公众号无缝双封面合一图 3.35:1"},
    "a4p":      {"w": 1240, "h": 1754, "scale": 2, "safe_pct": 6, "desc": "A4 竖版印刷海报 300dpi(scale 2)"},
    "slide":    {"w": 1280, "h": 720,  "scale": 2, "safe_pct": 6, "desc": "PPT 16:9 页面(导出 2560×1440)"},
    "long":     {"w": 2400, "h": 0,    "scale": 1, "safe_pct": 6, "desc": "数据长图(2400 宽自适应高)"},
}

AI_SCENES = {
    "subject": {
        "role": "独立可抠主体物",
        "zh": "{subject}，极简影棚商业静物摄影，柔和轮廓光，清晰锐利边缘，纯白平底 #FFFFFF，地面无阴影，{palette}，画面干净高级，严禁出现任何文字、水印、字母或 Logo。",
        "en": "isolated single {subject}, minimalist studio product photography, softbox rim lighting, crisp clean silhouette edges, pure solid #FFFFFF white background, no cast shadow on floor, {palette}, ultra-clean editorial quality, no text, no typography, no watermark, no logo, no letters --ar {ar}",
        "post": "python scripts/cutout.py src/img/hero.png --defringe --rim-light '<海报底色>' --contact-shadow --trim",
    },
    "new-chinese": {
        "role": "新中式 / 节气意境背景",
        "zh": "现代新中式东方美学编辑插画，{subject}，低饱和传统雅色（{palette}），{space_zh}预留大面积干净宣纸留白给文字排版，细腻宣纸纤维与柔和自然光，严禁出现任何文字、印章、水印或字母。",
        "en": "modern Chinese minimalism editorial art, {subject}, muted traditional palette ({palette}), vast clean uncluttered negative space on {space_en} for typography layout, subtle rice paper texture, soft natural daylight, no text, no Chinese characters, no seal, no watermark --ar {ar}",
        "post": "python scripts/imageops.py fade-edge src/img/bg.png --sides top,left --feather 0.30",
    },
    "tech-kv": {
        "role": "科技发布 / 3D 质感背景",
        "zh": "极简高端 3D 雕塑质感视觉，{subject}，磨砂玻璃与拉丝金属材质，深曜石背景，{palette}方向性冷光边缘折射，{space_zh}预留 55% 干净深色负空间给标题排版，Octane 渲染级锐利质感，严禁任何文字或 Logo。",
        "en": "sleek minimalist 3D sculpted abstract visual, {subject}, frosted glass and brushed metal texture, dark obsidian background #121316, directional rim light ({palette}), clean dark negative space on {space_en} (55%) for typography, Octane render, ultra crisp, no text, no watermark, no logo --ar {ar}",
        "post": "python scripts/imageops.py contrast-check src/img/bg.png --box 0%,0%,55%,100% --fg '#F3F5F8'",
    },
    "lifestyle": {
        "role": "新消费 / 静物摄影背景",
        "zh": "独立杂志生活方式静物摄影，{subject}，晨间自然光投射柔和建筑光影于洞石桌面，浅景深，{palette}，{space_zh}预留 40% 干净墙面/桌面留白给杂志标题排版，胶片质感，严禁任何文字、商标或水印。",
        "en": "editorial lifestyle still life photography of {subject}, warm morning sunlight casting soft architectural shadows on travertine stone, shallow depth of field, {palette}, generous uncluttered empty space at {space_en} (40%) for headline typography, subtle film grain, no text, no watermark, no logo --ar {ar}",
        "post": "python scripts/imageops.py match-tone src/img/bg.png --target '#F8F5EE' --strength 0.18",
    },
    "cinema": {
        "role": "影视 / 文化展演暗场背景",
        "zh": "院线电影剧照级视觉，{subject}，戏剧性光束切开暗场，青橙/琥珀低饱和胶片调色（{palette}），35mm 胶片颗粒，{space_zh}预留大面积深暗负空间承载主标题与底部演职员表，严禁任何文字或字幕。",
        "en": "cinematic film still aesthetic, {subject}, dramatic shaft of light cutting through moody dark scene, muted amber and slate color grading ({palette}), subtle 35mm film grain, large dark negative space at {space_en} for title and billing block, no text, no subtitles, no watermark --ar {ar}",
        "post": "python scripts/imageops.py fade-edge src/img/bg.png --sides bottom --feather 0.30 --curve 1.6",
    },
}

SPACE_MAP = {
    "top": ("画布上方 40%", "upper 40%"),
    "bottom": ("画布下方 35%", "lower 35%"),
    "left": ("画布左侧 55%", "left 55%"),
    "right": ("画布右侧 55%", "right 55%"),
    "center": ("画布四周大留白", "generous surrounding margins"),
}


def emit(obj: dict) -> None:
    print(json.dumps(obj, ensure_ascii=False))


_GRADIENT_ENGINE = None


def _load_gradient_engine():
    """惰性加载同目录 gradient_engine.py, 保持其他子命令零额外依赖。"""
    global _GRADIENT_ENGINE
    if _GRADIENT_ENGINE is None:
        here = str(Path(__file__).resolve().parent)
        if here not in sys.path:
            sys.path.insert(0, here)
        import gradient_engine as engine
        _GRADIENT_ENGINE = engine
    return _GRADIENT_ENGINE


def _mudong_presets() -> list[dict]:
    engine = _load_gradient_engine()
    return [p for p in engine.list_presets() if p["id"].startswith("M")]


def _mudong_render(gid: str, args) -> int:
    engine = _load_gradient_engine()
    preset = engine.get_preset(gid)
    res = engine.generate_artifact(
        preset=gid,
        space=getattr(args, "space", None),
        route=getattr(args, "route", None),
        easing=getattr(args, "easing", None) or "none",
        uniform_lightness=getattr(args, "uniform_lightness", None),
        shape=getattr(args, "shape", None),
        angle=getattr(args, "angle", None),
        cx=getattr(args, "cx", 0.5),
        cy=getattr(args, "cy", 0.5),
        width=getattr(args, "width", 1920),
        height=getattr(args, "height", 1080),
        samples=getattr(args, "samples", None) or 64,
        fmt="json",
    )
    tokens = res["tokens"]
    bg = res["background"]
    css = (
        f":root {{\n  --c-ink: {tokens['--c-ink']};\n  --c-muted: {tokens['--c-muted']};\n"
        f"  --c-accent: {tokens['--c-accent']};\n}}\n"
        f".bg-{gid.lower()} {{\n  background: {bg};\n}}\n{GRAIN_CSS}"
    )
    if getattr(args, "css", False):
        print(css)
        return 0
    emit({
        "ok": True,
        "cmd": "gradient",
        "id": gid,
        "name": preset["name"],
        "series": preset["series"],
        "tags": " ".join(preset["tags"]),
        "note": preset["note"],
        "stops": preset["stops"],
        "space": res["params"]["space"],
        "route": res["params"]["route"],
        "uniform_lightness": res["params"]["uniform_lightness"],
        "shape": res["params"]["shape"],
        "angle": res["params"]["angle"],
        "ink": tokens["--c-ink"],
        "muted": tokens["--c-muted"],
        "accent": tokens["--c-accent"],
        "bg": bg,
        "css": css,
        "tokens": tokens,
        "contrast": res["contrast"],
        "min_contrast": res["min_contrast"],
    })
    return 0


def _gradient_engine_path(args, gid: str) -> int:
    engine = _load_gradient_engine()
    preset = gid if gid and gid in engine.PRESET_BY_ID else None
    if preset is None and not getattr(args, "stops", None):
        if gid:
            emit({"ok": False, "cmd": "gradient", "error": "UNKNOWN_GRADIENT",
                  "hint": "可选 G01–G24 / M01–M04，或用 --stops 自定义感知渐变"})
            return 2
        emit({"ok": False, "cmd": "gradient", "error": "MISSING_STOPS",
              "hint": "使用 --stops \"#9383CA,#F6E9BF\" 或提供预设编号 G01–G24 / M01–M04"})
        return 2
    try:
        result = engine.generate_artifact(
            stops=getattr(args, "stops", None),
            preset=preset,
            space=getattr(args, "space", None),
            route=getattr(args, "route", None),
            easing=getattr(args, "easing", None) or "none",
            uniform_lightness=getattr(args, "uniform_lightness", None),
            shape=getattr(args, "shape", None),
            angle=getattr(args, "angle", None),
            cx=getattr(args, "cx", 0.5),
            cy=getattr(args, "cy", 0.5),
            width=getattr(args, "width", 1920),
            height=getattr(args, "height", 1080),
            samples=getattr(args, "samples", None),
            fmt=getattr(args, "fmt", None) or "json",
            dither=getattr(args, "dither", True),
            out=getattr(args, "out", None),
        )
    except Exception as exc:  # noqa: BLE001 - 保持 JSON 错误契约
        emit({
            "ok": False,
            "cmd": "gradient",
            "error": "INVALID_ARGUMENT" if isinstance(exc, ValueError) else "ENGINE_ERROR",
            "message": str(exc),
        })
        return 2
    result["cmd"] = "gradient"
    result["engine"] = "gradient_engine"
    if gid:
        result["id"] = gid
    if gid and isinstance(result.get("css"), str):
        result["css"] = result["css"].replace(".bg-gradient", f".bg-{gid.lower()}")
    tokens = result.get("tokens", {})
    if "--c-ink" in tokens:
        result.setdefault("ink", tokens["--c-ink"])
        result.setdefault("muted", tokens["--c-muted"])
        result.setdefault("accent", tokens["--c-accent"])
    if getattr(args, "css", False):
        print(result.get("css", "") + "\n" + GRAIN_CSS)
        return 0
    emit(result)
    return 0


def cmd_gradient(args) -> int:
    bake = bool(getattr(args, "bake", False))
    custom_stops = getattr(args, "stops", None)
    if args.list:
        rows = [{"id": k, "name": v["name"], "series": v["series"], "tags": v["tags"]}
                for k, v in GRADIENTS.items()]
        for p in _mudong_presets():
            rows.append({"id": p["id"], "name": p["name"], "series": p["series"],
                         "tags": " ".join(p["tags"])})
        emit({"ok": True, "cmd": "gradient", "count": len(rows), "items": rows})
        return 0
    if args.mood:
        kw = args.mood.strip()
        hits = [{"id": k, "name": v["name"], "series": v["series"],
                 "ink": v["ink"], "muted": v["muted"], "accent": v["accent"]}
                for k, v in GRADIENTS.items() if kw in v["tags"] or kw in v["name"] or kw in v["series"]]
        engine = _load_gradient_engine()
        for p in _mudong_presets():
            tags_text = " ".join(p["tags"])
            if kw in tags_text or kw in p["name"] or kw in p["series"]:
                res = engine.generate_artifact(preset=p["id"], samples=32, fmt="json")
                tokens = res["tokens"]
                hits.append({"id": p["id"], "name": p["name"], "series": p["series"],
                             "ink": tokens["--c-ink"], "muted": tokens["--c-muted"],
                             "accent": tokens["--c-accent"]})
        emit({"ok": True, "cmd": "gradient", "mood": kw, "matches": hits})
        return 0
    gid = (args.id or "").upper()
    if custom_stops is not None or bake:
        return _gradient_engine_path(args, gid)
    if gid.startswith("M") and gid not in GRADIENTS:
        engine = _load_gradient_engine()
        if gid in engine.PRESET_BY_ID:
            return _mudong_render(gid, args)
        emit({"ok": False, "error": "UNKNOWN_GRADIENT",
              "hint": "可选 G01–G24 / M01–M04 或用 --list / --mood <词>"})
        return 2
    if gid not in GRADIENTS:
        emit({"ok": False, "error": "UNKNOWN_GRADIENT",
              "hint": f"可选 G01–G24 / M01–M04 或用 --list / --mood <词>"})
        return 2
    g = GRADIENTS[gid]
    css = (
        f":root {{\n  --c-ink: {g['ink']};\n  --c-muted: {g['muted']};\n  --c-accent: {g['accent']};\n}}\n"
        f".bg-{gid.lower()} {{\n  background: {g['bg']};\n}}\n{GRAIN_CSS}"
    )
    if args.css:
        print(css)
        return 0
    emit({"ok": True, "cmd": "gradient", "id": gid, **g, "css": css})
    return 0


def cmd_palette(args) -> int:
    if args.list:
        rows = [{"name": k, "tags": v["tags"], "bg": v["bg"], "primary": v["primary"], "accent": v["accent"]}
                for k, v in PALETTES.items()]
        emit({"ok": True, "cmd": "palette", "count": len(rows), "items": rows})
        return 0
    if args.mood:
        kw = args.mood.strip()
        hits = [{"name": k, **v} for k, v in PALETTES.items() if kw in v["tags"] or kw in k]
        emit({"ok": True, "cmd": "palette", "mood": kw, "matches": hits})
        return 0
    name = (args.name or "").strip()
    if name not in PALETTES:
        emit({"ok": False, "error": "UNKNOWN_PALETTE", "hint": f"可选: {', '.join(PALETTES)}"})
        return 2
    p = PALETTES[name]
    css = (
        f":root {{\n"
        f"  --c-bg: {p['bg']};\n  --c-surface: {p['surface']};\n"
        f"  --c-ink: {p['ink']};\n  --c-primary: {p['primary']};\n  --c-accent: {p['accent']};\n}}"
    )
    if args.css:
        print(css)
        return 0
    emit({"ok": True, "cmd": "palette", "name": name, **p, "css": css})
    return 0


def cmd_ai_prompt(args) -> int:
    sc = AI_SCENES[args.scene]
    sp_zh, sp_en = SPACE_MAP[args.space]
    pal = args.palette or "与海报主色协调的低饱和自然色板"
    zh = sc["zh"].format(subject=args.subject, palette=pal, space_zh=sp_zh)
    en = sc["en"].format(subject=args.subject, palette=pal, space_en=sp_en, ar=args.ar)
    neg = "text, typography, Chinese characters, watermark, logo, busy background, cluttered, low quality, oversaturated neon"
    card = (
        f"### 🎨 配套视觉素材生图提示词（生成后发给我即可自动抠图并合成排版）\n\n"
        f"- **素材角色**：{sc['role']}\n"
        f"- **推荐比例**：`{args.ar}`\n"
        f"- **适配工具**：即梦 AI / 可灵 / Midjourney v6 / Flux / GPT Image\n"
        f"- **构图说明**：{sp_zh}预留干净留白给 HTML 主标题排版\n\n"
        f"**中文提示词（即梦 / 可灵 / 豆包直用）：**\n> {zh}\n\n"
        f"**英文提示词（Midjourney / Flux / GPT Image 推荐）：**\n> {en}\n\n"
        f"**反向提示词（可选填）：**\n> {neg}\n\n"
        f"**回传后自动处理命令**：`{sc['post']}`"
    )
    if args.markdown:
        print(card)
        return 0
    emit({"ok": True, "cmd": "ai-prompt", "scene": args.scene, "role": sc["role"],
          "ar": args.ar, "zh": zh, "en": en, "negative": neg, "post_cmd": sc["post"], "card_md": card})
    return 0


def cmd_optical(args) -> int:
    out: dict = {"ok": True, "cmd": "optical"}
    if args.inner_radius is not None and args.padding is not None:
        out["concentric_outer_radius_px"] = args.inner_radius + args.padding
    if args.base:
        scale = [round(args.base * (args.ratio ** i)) for i in range(args.steps)]
        out["type_scale_px"] = scale
        out["cjk_line_height"] = {"display_multiline": "1.32-1.42", "body": "1.65-1.80"}
        out["en_line_height"] = {"display": "0.94-1.08", "body": "1.45-1.60"}
    if args.bg_hex:
        hx = args.bg_hex.lstrip("#")
        if len(hx) == 6:
            r, g, b = int(hx[0:2], 16), int(hx[2:4], 16), int(hx[4:6], 16)
            dr, dg, db = max(0, int(r * 0.22)), max(0, int(g * 0.22)), max(0, int(b * 0.22))
            lum = 0.2126 * r + 0.7152 * g + 0.0722 * b
            alpha = 0.12 if lum > 140 else 0.42
            out["tinted_shadow_css"] = f"0 14px 36px rgba({dr}, {dg}, {db}, {alpha})"
    emit(out)
    return 0


def cmd_size(args) -> int:
    if args.list:
        emit({"ok": True, "cmd": "size", "presets": SIZES_QUICK})
        return 0
    key = (args.preset or "").lower()
    if key not in SIZES_QUICK:
        emit({"ok": False, "error": "UNKNOWN_SIZE", "hint": f"可选: {', '.join(SIZES_QUICK)}"})
        return 2
    s = SIZES_QUICK[key]
    safe_px = round(s["w"] * s["safe_pct"] / 100)
    emit({"ok": True, "cmd": "size", "preset": key, **s,
          "export_w": s["w"] * s["scale"], "export_h": s["h"] * s["scale"],
          "safe_margin_px": safe_px})
    return 0


AB_BRIDGE = {"--ab-ink": "--c-ink", "--ab-bg": "--c-bg", "--ab-paper": "--c-bg",
             "--ab-accent": "--c-accent", "--ab-primary": "--c-primary",
             "--ab-muted": "--c-muted", "--ab-surface": "--c-surface", "--ab-line": "--c-line",
             "--ab-stroke": "--c-line", "--ab-radius": "--radius",
             "--ab-font-display": "--font-display", "--ab-font-body": "--font-body"}


def _clamp01(v: float) -> float:
    return max(0.0, min(1.0, v))


# ---- 动态风格/氛围注册表（data/registries/*.json；JSON 缺失时才回退内置字典）----
_ROOT = Path(__file__).resolve().parents[1]
_REGISTRY_DIR = _ROOT / "data" / "registries"
_STYLES_REG_PATH = _REGISTRY_DIR / "styles-registry.json"
_MOODS_REG_PATH = _REGISTRY_DIR / "moods-registry.json"

# 原有 8 套 + acg-doujin 的兼容色板（保留老输出；registry 缺失时作为内置兜底）
_BUILTIN_LEGACY_PALETTES: dict[str, dict] = {
    "new-chinese": {"bg": "#F6F1E7", "surface": "#ECE4D4", "ink": "#1F1A17", "muted": "#6A6055", "primary": "#244F4B", "accent": "#A92B23"},
    "brand-editorial": {"bg": "#F8F5EE", "surface": "#EFEAE0", "ink": "#1C1B19", "muted": "#767168", "primary": "#2F5D46", "accent": "#C85A32"},
    "cinema-event": {"bg": "#0D1015", "surface": "#171C24", "ink": "#F2EDE2", "muted": "#98A0AB", "primary": "#D94B38", "accent": "#E2AE52"},
    "swiss-editorial": {"bg": "#F4F5F7", "surface": "#E9ECF0", "ink": "#111317", "muted": "#5E6673", "primary": "#E03A26", "accent": "#1B45D6"},
    "tech-kv": {"bg": "#0E0B1E", "surface": None, "ink": "#F2EEFF", "muted": "#8F89A8", "primary": "#7C5CFF", "accent": "#2EE6A8"},
    "ecommerce-promo": {"bg": "#FFF5F0", "surface": None, "ink": "#2A0A0A", "muted": "#A07068", "primary": "#E0231C", "accent": "#FFC300"},
    "data-longform": {"bg": "#F4F6FA", "surface": None, "ink": "#101A2E", "muted": "#6B7688", "primary": "#1F4E9C", "accent": "#E8B93C"},
    "xhs-cover": {"bg": "#FDF3E7", "surface": None, "ink": "#3A2C1E", "muted": "#8A7A66", "primary": "#C96F2E", "accent": "#E05A33"},
    "acg-doujin": {"bg": "#12101F", "surface": "#1E1A33", "ink": "#F7F4FF", "muted": "#A79FC4", "primary": "#FF4D8D", "accent": "#3DE0FF"},
}

_FALLBACK_FONTS_SANS = '"Noto Sans SC", "Source Han Sans SC", sans-serif'
_FALLBACK_FONTS_SERIF = '"Noto Serif SC", "Source Han Serif SC", serif'

# 内置 12 氛围兜底（仅 moods-registry.json 缺失时启用）
_BUILTIN_MOODS: dict[str, dict] = {
    "restrained-minimal": {"slug": "restrained-minimal", "name_zh": "简约 / 克制", "design_kit_axes": {"density": 0.25, "contrast": 0.45, "warmth": 0.45, "energy": 0.2, "formality": 0.75}, "radius_px": [0, 2, 4], "border_px": [0.5, 1], "shadow_mode": "none-or-ao", "title_tracking_em": [0.04, 0.1], "body_line_height": [1.65, 1.8], "motion": {"duration_ms": [450, 700], "easing": "cubic-bezier(0.22, 1, 0.36, 1)"}},
    "luxury-elegant": {"slug": "luxury-elegant", "name_zh": "高雅 / 奢华", "design_kit_axes": {"density": 0.3, "contrast": 0.65, "warmth": 0.55, "energy": 0.25, "formality": 0.9}, "radius_px": [0, 2, 6], "border_px": [0.5, 1], "shadow_mode": "rim-light-lowkey", "title_tracking_em": [0.15, 0.3], "body_line_height": [1.6, 1.75], "motion": {"duration_ms": [700, 1200], "easing": "cubic-bezier(0.16, 1, 0.3, 1)"}},
    "grand-opulent": {"slug": "grand-opulent", "name_zh": "华丽 / 盛大", "design_kit_axes": {"density": 0.75, "contrast": 0.85, "warmth": 0.65, "energy": 0.8, "formality": 0.75}, "radius_px": [0, 2, 4], "border_px": [1, 2], "shadow_mode": "volumetric-rays-rim", "title_tracking_em": [0.04, 0.1], "body_line_height": [1.5, 1.6], "motion": {"duration_ms": [600, 1000], "easing": "cubic-bezier(0.16, 1, 0.3, 1)"}},
    "refined-delicate": {"slug": "refined-delicate", "name_zh": "精致 / 细腻", "design_kit_axes": {"density": 0.4, "contrast": 0.35, "warmth": 0.6, "energy": 0.3, "formality": 0.65}, "radius_px": [2, 8, 16], "border_px": [0.5, 0.75], "shadow_mode": "soft-diffuse", "title_tracking_em": [0.08, 0.18], "body_line_height": [1.6, 1.8], "motion": {"duration_ms": [380, 600], "easing": "cubic-bezier(0.25, 0.46, 0.45, 0.94)"}},
    "abstract-avant": {"slug": "abstract-avant", "name_zh": "抽象 / 先锋", "design_kit_axes": {"density": 0.6, "contrast": 0.85, "warmth": 0.25, "energy": 0.85, "formality": 0.2}, "radius_px": [0, 0, 999], "border_px": [1, 3], "shadow_mode": "hard-or-chromatic", "title_tracking_em": [-0.04, 0.25], "body_line_height": [1.5, 1.65], "motion": {"duration_ms": [250, 500], "easing": "cubic-bezier(0.77, 0, 0.175, 1)"}},
    "healing-warm": {"slug": "healing-warm", "name_zh": "治愈 / 温暖", "design_kit_axes": {"density": 0.35, "contrast": 0.3, "warmth": 0.85, "energy": 0.35, "formality": 0.3}, "radius_px": [8, 16, 24], "border_px": [1, 2], "shadow_mode": "soft-warm-diffuse", "title_tracking_em": [0.03, 0.08], "body_line_height": [1.7, 2.0], "motion": {"duration_ms": [600, 900], "easing": "cubic-bezier(0.33, 1, 0.68, 1)"}},
    "hardcore-industrial": {"slug": "hardcore-industrial", "name_zh": "硬核 / 工业", "design_kit_axes": {"density": 0.8, "contrast": 0.95, "warmth": 0.1, "energy": 0.9, "formality": 0.85}, "radius_px": [0, 0, 0], "border_px": [1, 1.5], "shadow_mode": "hard-or-metal-rim", "title_tracking_em": [0.15, 0.25], "body_line_height": [1.25, 1.4], "motion": {"duration_ms": [120, 220], "easing": "cubic-bezier(0.2, 0.9, 0.1, 1)"}},
    "mysterious-dark": {"slug": "mysterious-dark", "name_zh": "神秘 / 暗黑", "design_kit_axes": {"density": 0.4, "contrast": 0.9, "warmth": 0.2, "energy": 0.4, "formality": 0.6}, "radius_px": [0, 2, 4], "border_px": [0.5, 1], "shadow_mode": "low-key-spot-rim", "title_tracking_em": [0.18, 0.35], "body_line_height": [1.5, 1.7], "motion": {"duration_ms": [800, 1400], "easing": "cubic-bezier(0.22, 0.61, 0.36, 1)"}},
    "playful-energy": {"slug": "playful-energy", "name_zh": "活泼 / 元气", "design_kit_axes": {"density": 0.65, "contrast": 0.8, "warmth": 0.6, "energy": 0.95, "formality": 0.15}, "radius_px": [12, 24, 999], "border_px": [2, 4], "shadow_mode": "hard-offset-or-glossy", "title_tracking_em": [-0.01, 0.02], "body_line_height": [1.4, 1.55], "motion": {"duration_ms": [250, 450], "easing": "cubic-bezier(0.34, 1.56, 0.64, 1)"}},
    "professional-authority": {"slug": "professional-authority", "name_zh": "专业 / 权威", "design_kit_axes": {"density": 0.55, "contrast": 0.6, "warmth": 0.25, "energy": 0.25, "formality": 0.9}, "radius_px": [4, 8, 12], "border_px": [1, 1.5], "shadow_mode": "elevation-soft", "title_tracking_em": [0.0, 0.02], "body_line_height": [1.5, 1.6], "motion": {"duration_ms": [200, 300], "easing": "cubic-bezier(0.2, 0, 0, 1)"}},
    "fresh-natural": {"slug": "fresh-natural", "name_zh": "清新 / 自然", "design_kit_axes": {"density": 0.35, "contrast": 0.35, "warmth": 0.65, "energy": 0.35, "formality": 0.45}, "radius_px": [6, 12, 20], "border_px": [1, 1.5], "shadow_mode": "soft-natural-diffuse", "title_tracking_em": [0.04, 0.1], "body_line_height": [1.6, 1.8], "motion": {"duration_ms": [400, 650], "easing": "cubic-bezier(0.4, 0, 0.2, 1)"}},
    "promo-conversion": {"slug": "promo-conversion", "name_zh": "促销 / 强转化", "design_kit_axes": {"density": 0.9, "contrast": 0.95, "warmth": 0.7, "energy": 0.95, "formality": 0.1}, "radius_px": [4, 12, 999], "border_px": [2, 4], "shadow_mode": "hard-offset-or-spotlight", "title_tracking_em": [-0.02, 0.0], "body_line_height": [1.15, 1.3], "motion": {"duration_ms": [150, 250], "easing": "cubic-bezier(0.34, 1.56, 0.64, 1)"}},
}

MOOD_ALIASES = {
    "warm-healing": "healing-warm",
    "minimal-restrained": "restrained-minimal",
    "minimal": "restrained-minimal",
    "luxury": "luxury-elegant",
    "playful": "playful-energy",
    "warm": "healing-warm",
    "healing": "healing-warm",
    "professional": "professional-authority",
    "fresh": "fresh-natural",
    "industrial": "hardcore-industrial",
    "dark": "mysterious-dark",
    "opulent": "grand-opulent",
    "delicate": "refined-delicate",
}


def _read_registry(path: Path) -> dict | None:
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
    except Exception:
        return None
    return data if isinstance(data, dict) else None


_STYLES_REGISTRY: dict = _read_registry(_STYLES_REG_PATH) or {}
_MOODS_REGISTRY: dict = _read_registry(_MOODS_REG_PATH) or {}

STYLE_META: dict[str, dict] = {
    s["slug"]: s for s in _STYLES_REGISTRY.get("styles", [])
    if isinstance(s, dict) and s.get("slug")
}
STYLE_ALIASES: dict[str, str] = {
    str(k).lower(): str(v) for k, v in (_STYLES_REGISTRY.get("legacy_aliases") or {}).items()
}


def _build_style_slugs() -> dict[str, dict]:
    out: dict[str, dict] = {}
    for slug, meta in STYLE_META.items():
        pal = meta.get("palette") or {}
        out[slug] = {k: pal.get(k) for k in ("bg", "surface", "ink", "muted", "primary", "accent")}
    legacy_palettes = _STYLES_REGISTRY.get("legacy_palettes") or {}
    alias_keys = set(STYLE_ALIASES) | set(_BUILTIN_LEGACY_PALETTES)
    for alias in sorted(alias_keys):
        if alias in _BUILTIN_LEGACY_PALETTES:
            out[alias] = dict(_BUILTIN_LEGACY_PALETTES[alias])
        elif alias in legacy_palettes:
            pal = legacy_palettes[alias]
            out[alias] = {k: pal.get(k) for k in ("bg", "surface", "ink", "muted", "primary", "accent")}
    if not out:
        out = {k: dict(v) for k, v in _BUILTIN_LEGACY_PALETTES.items()}
    return out


# 52 套规范风格 slug + 9 套 legacy alias（含原 8 套与 acg-doujin）
STYLE_SLUGS: dict[str, dict] = _build_style_slugs()

MOOD_META: dict[str, dict] = (
    {m["slug"]: m for m in _MOODS_REGISTRY.get("moods", []) if isinstance(m, dict) and m.get("slug")}
    or _BUILTIN_MOODS
)
HARD_EDGE_PROTECT_STYLES: set[str] = set(
    (_MOODS_REGISTRY.get("composition_rules") or {}).get("hard_edge_protect_styles")
    or ["swiss-international", "constructivism", "neo-brutalism", "techwear-hud",
        "transit-wayfinding", "blueprint", "pixel-8bit"]
)


def resolve_style(slug: str) -> dict | None:
    """解析任意 52 套风格 slug 或 9 套 legacy alias；返回 {slug, palette, fonts, meta,...}。"""
    key = str(slug or "").strip().lower()
    if not key:
        return None
    canonical = STYLE_ALIASES.get(key, key)
    meta = STYLE_META.get(canonical)
    if not meta:
        if key in STYLE_SLUGS:
            canonical = key
            meta = {"slug": key, "name_zh": key, "palette": STYLE_SLUGS[key], "fonts": {}}
        else:
            return None
    palette = STYLE_SLUGS.get(key) or STYLE_SLUGS.get(canonical) or meta.get("palette") or {}
    return {
        "slug": canonical,
        "requested_slug": key,
        "alias": key != canonical,
        "palette": dict(palette),
        "fonts": dict(meta.get("fonts") or {}),
        "meta": meta,
    }


def resolve_mood(value: str) -> dict | None:
    """解析 mood slug / legacy 别名 / 中文口语氛围词（如 高雅奢华 / 治愈温暖）。"""
    import re as _re
    raw = str(value or "").strip()
    if not raw:
        return None
    low = raw.lower()
    if low in MOOD_META:
        return MOOD_META[low]
    alias = MOOD_ALIASES.get(low)
    if alias and alias in MOOD_META:
        return MOOD_META[alias]
    norm = _re.sub(r"[\s/／·、,，\-_]+", "", raw).lower()
    for m in MOOD_META.values():
        name_norm = _re.sub(r"[\s/／·、,，\-_]+", "", str(m.get("name_zh", ""))).lower()
        if norm and name_norm and (norm == name_norm or norm in name_norm or name_norm in norm):
            return m
    best, best_score = None, 0.0
    for m in MOOD_META.values():
        score = 0.0
        for kw in m.get("keywords", []):
            k = str(kw).strip().lower()
            if not k:
                continue
            if k == low:
                score += 10.0
            elif len(k) >= 2 and (k in low or (len(low) >= 2 and low in k)):
                score += max(1.0, len(k) * 0.8)
        for part in _re.split(r"[/／·、\s]+", str(m.get("name_zh", ""))):
            p = _re.sub(r"[\s/／·、,，\-_]+", "", part).lower()
            if len(p) >= 2 and norm and (p in norm or norm in p):
                score += 1.2
        if score > best_score:
            best, best_score = m, score
    return best if best and best_score >= 1.0 else None


def style_font_stack(style_info: dict | None, which: str = "body") -> str:
    """返回风格注册表白名单字体栈（css_display/css_body）；缺失回退系统开源字体。"""
    fonts = (style_info or {}).get("fonts") or {}
    css = str(fonts.get(f"css_{which}") or "").strip()
    if css:
        return css
    key = str(fonts.get(which) or "").lower()
    if "serif" in key and "sans" not in key:
        return _FALLBACK_FONTS_SERIF
    return _FALLBACK_FONTS_SANS


def _range_mid(values, nd: int = 3):
    if not values:
        return None
    try:
        vals = sorted(float(v) for v in values)
    except (TypeError, ValueError):
        return None
    if not vals:
        return None
    if len(vals) == 2:
        mid = (vals[0] + vals[1]) / 2.0
    else:
        mid = vals[len(vals) // 2]
    return round(mid, nd)


def _css_num(v: float) -> str:
    return f"{float(v):.3f}".rstrip("0").rstrip(".") or "0"


def cmd_tokens(args) -> int:
    """风格(52 套 slug + 9 legacy alias / 色板名 / 渐变 G 编号)+ 5 轴向量 (+ 可选 mood 调制)
    → 统一 :root(--c-* 真相源 + --ab-* 桥接 + --font-display/--font-body 白名单字体栈)。"""
    key = (args.style or "").strip()
    style_info = resolve_style(key)
    canonical_slug = None
    if style_info:
        base = dict(style_info["palette"])
        canonical_slug = style_info["slug"]
    elif key in PALETTES:
        p = PALETTES[key]
        base = {"bg": p["bg"], "surface": p["surface"], "ink": p["ink"],
                "primary": p["primary"], "accent": p["accent"], "muted": None}
    elif key.upper() in GRADIENTS:
        g = GRADIENTS[key.upper()]
        import re as _re
        _hx = _re.findall(r"#[0-9A-Fa-f]{6}\b", g["bg"])
        base = {"bg": _hx[-1] if _hx else None, "surface": None, "ink": g["ink"], "primary": g["accent"],
                "accent": g["accent"], "muted": g["muted"]}
    else:
        emit({"ok": False, "error": "UNKNOWN_STYLE",
              "hint": f"--style 取风格 slug(52 套 + 9 legacy alias，如 new-chinese/swiss-editorial/risograph/song-minimal)、"
                      f"色板名({', '.join(PALETTES)})或渐变编号 G01–G24"})
        return 2

    mood_arg = getattr(args, "mood", None)
    mood_meta = None
    if mood_arg:
        mood_meta = resolve_mood(mood_arg)
        if mood_meta is None:
            emit({"ok": False, "error": "UNKNOWN_MOOD",
                  "hint": f"可选 mood slug: {', '.join(MOOD_META)}"})
            return 2

    axes_src = mood_meta.get("design_kit_axes") if isinstance(mood_meta, dict) else None
    resolved_axes = {}
    for ax in ("density", "contrast", "warmth", "energy", "formality"):
        explicit = getattr(args, ax, None)
        if explicit is not None:
            val = explicit
        elif isinstance(axes_src, dict) and ax in axes_src:
            val = axes_src.get(ax)
        else:
            val = 0.5
        resolved_axes[ax] = _clamp01(float(val))
    d, c, w, e, f = (resolved_axes[k] for k in ("density", "contrast", "warmth", "energy", "formality"))
    ratio = round(1.2 + c * 0.45, 3)                 # 字号阶倍率 1.20 → 1.65
    hero_ratio = round(2 + c * 6, 1)                 # 主次比 2× → 8×
    pad = round(64 - d * 40)                         # 密度高 → 内边距小
    gap = round(40 - d * 24)
    radius = round(4 + (1 - f) * 20)                 # 正式 → 小圆角
    dur = round(900 - e * 600)                       # 动效时长 900 → 300ms
    warm_h = round(70 - w * 40)                      # 阴影色相 暖 30° ↔ 冷 70°+
    ease = "cubic-bezier(.2,.8,.2,1)" if e < .5 else "cubic-bezier(.34,1.56,.64,1)"
    t = {
        "--c-ink": base["ink"],
        "--c-bg": base["bg"] or "#faf7f2",
        "--c-primary": base["primary"],
        "--c-accent": base["accent"],
        "--c-muted": base["muted"] or "color-mix(in oklch, var(--c-ink) 55%, var(--c-bg))",
        "--c-surface": base["surface"] or "color-mix(in oklch, var(--c-bg), #fff 40%)",
        "--c-line": f"color-mix(in oklch, var(--c-ink) {round(10 + c * 10)}%, transparent)",
        "--shadow-tint": f"oklch(from var(--c-bg) calc(l - .5) calc(c + .02) {warm_h if w != 0.5 else 'h'} / .16)",
        "--fs-base": "24px", "--fs-ratio": str(ratio),
        **{f"--fs-{i}": f"calc(var(--fs-base) * {round(ratio ** i, 3)})" for i in range(1, 6)},
        "--fs-hero-ratio": str(hero_ratio),
        "--pad": f"{pad}px", "--gap": f"{gap}px", "--radius": f"{radius}px",
        "--dur": f"{dur}ms", "--ease": ease,
    }

    # 合规开源字体变量（styles-registry.json 白名单字体栈；非风格输入回退开源默认字体栈）
    font_display = style_font_stack(style_info, "display") if style_info else _FALLBACK_FONTS_SANS
    font_body = style_font_stack(style_info, "body") if style_info else _FALLBACK_FONTS_SANS
    t["--font-display"] = font_display
    t["--font-body"] = font_body

    conflict_info = None
    if mood_meta:
        mood_slug = mood_meta.get("slug")
        protect_slugs = HARD_EDGE_PROTECT_STYLES
        hard_edge_protected = bool(
            (style_info and style_info["meta"].get("hard_edge")) or (canonical_slug in protect_slugs)
        )
        radius_vals = mood_meta.get("radius_px") or []
        if hard_edge_protected:
            radius = 0
        elif radius_vals:
            rv = list(radius_vals)
            try:
                rv_f = sorted(float(x) for x in rv)
                radius = int(round(rv_f[len(rv_f) // 2]))
            except (TypeError, ValueError):
                radius = radius
        border_mid = _range_mid(mood_meta.get("border_px"), 3)
        track_mid = _range_mid(mood_meta.get("title_tracking_em"), 4)
        lh_mid = _range_mid(mood_meta.get("body_line_height"), 3)
        motion = mood_meta.get("motion") or {}
        if motion.get("easing"):
            ease = str(motion["easing"])
        dur_mid = _range_mid(motion.get("duration_ms"), 2)
        if dur_mid is not None:
            dur = int(round(dur_mid))
        t["--mood-name"] = mood_meta.get("name_zh") or mood_slug
        t["--mood-slug"] = mood_slug
        t["--radius"] = f"{radius}px"
        if border_mid is not None:
            t["--border-w"] = f"{_css_num(border_mid)}px"
        if track_mid is not None:
            t["--title-tracking"] = f"{_css_num(track_mid)}em"
        if lh_mid is not None:
            t["--body-lh"] = _css_num(lh_mid)
        t["--dur"] = f"{dur}ms"
        t["--ease"] = ease
        if mood_meta.get("shadow_mode"):
            t["--shadow-mode"] = str(mood_meta["shadow_mode"])
        ws_mid = _range_mid(mood_meta.get("whitespace_range"), 3)
        if ws_mid is not None:
            t["--whitespace"] = _css_num(ws_mid)
        if hard_edge_protected:
            t["--hard-edge-protected"] = "1"
        conflict = bool(canonical_slug and canonical_slug in (mood_meta.get("conflict_styles") or []))
        golden = bool(canonical_slug and canonical_slug in (mood_meta.get("golden_styles") or []))
        t["--mood-conflict"] = "true" if conflict else "false"
        if conflict:
            msg = (f"mood_conflict=true：{canonical_slug} × {mood_slug} 命中 conflict_styles，"
                   f"保留 Style.signature_dna 骨架并将 w_mood 降为 0.3")
        elif golden:
            msg = f"mood_conflict=false：{canonical_slug} × {mood_slug} 为 golden_styles 黄金组合，w_mood 默认 0.6"
        else:
            msg = f"mood_conflict=false：{canonical_slug or key} × {mood_slug} 未命中 conflict_styles，按 w_mood=0.6 调制"
        conflict_info = {
            "checked": True,
            "conflict": conflict,
            "golden": golden,
            "style": canonical_slug or key,
            "mood": mood_slug,
            "w_mood_suggested": 0.3 if conflict else 0.6,
            "hard_edge_protected": hard_edge_protected,
            "message": msg,
        }

    t.update({k: f"var({v})" for k, v in AB_BRIDGE.items()})
    vec = dict(resolved_axes)
    if args.format == "css":
        css = ":root {\n" + "\n".join(f"  {k}: {v};" for k, v in t.items()) + "\n}"
        if conflict_info:
            css += f"\n/* {conflict_info['message']} */"
        print(css)
        return 0
    out = {"ok": True, "cmd": "tokens", "style": key, "vector": vec, "tokens": t}
    if style_info:
        out["style_canonical"] = canonical_slug
        out["style_alias"] = style_info["alias"]
        out["fonts"] = {"display": font_display, "body": font_body}
    if conflict_info:
        out["mood"] = mood_meta.get("slug")
        out["mood_name"] = mood_meta.get("name_zh")
        out["mood_conflict"] = conflict_info
    emit(out)
    return 0


def _spring_curve(mass: float, stiffness: float, damping: float,
                  eps: float = 1e-3, dt: float = 1 / 2000, t_max: float = 10.0):
    """阻尼谐振子 m·x'' + c·x' + k·(x-1) = 0,x0=0,v0=0;半隐式欧拉积分。
    返回 (ts, xs, settle_s):settle 为此后 |x-1|<eps 且 |v|<eps 恒成立的最早时刻。"""
    x, v, t = 0.0, 0.0, 0.0
    ts, xs = [0.0], [0.0]
    settle = None
    while t < t_max:
        a = (-stiffness * (x - 1.0) - damping * v) / mass
        v += a * dt
        x += v * dt
        t += dt
        ts.append(t)
        xs.append(x)
        if abs(x - 1.0) < eps and abs(v) < eps:
            if settle is None:
                settle = t
        else:
            settle = None
    return ts, xs, (settle if settle is not None else t_max)


def cmd_ease(args) -> int:
    if args.kind != "spring":
        emit({"ok": False, "error": "UNKNOWN_EASE", "hint": "目前支持: spring <mass> <stiffness> <damping>"})
        return 2
    m, k, c = args.mass, args.stiffness, args.damping
    if m <= 0 or k <= 0 or c < 0:
        emit({"ok": False, "error": "BAD_PARAMS", "hint": "mass>0, stiffness>0, damping>=0"})
        return 2
    n = max(4, min(256, args.samples))
    ts, xs, settle = _spring_curve(m, k, c)
    dt = ts[1] - ts[0]
    pts = []
    for i in range(n + 1):
        tt = settle * i / n
        j = min(len(xs) - 1, int(round(tt / dt)))
        pts.append(round(xs[j], 4))
    pts[0], pts[-1] = 0.0, 1.0
    css = "linear(" + ", ".join(f"{p:g}" for p in pts) + ")"
    zeta = c / (2 * (k * m) ** 0.5)
    overshoot = round(max(xs) - 1.0, 4)
    dur_ms = round(settle * 1000)
    if args.format == "css":
        print(f"animation-timing-function: {css};\nanimation-duration: {dur_ms}ms;")
        return 0
    emit({"ok": True, "cmd": "ease", "kind": "spring", "mass": m, "stiffness": k, "damping": c,
          "damping_ratio": round(zeta, 4), "overshoot": overshoot, "duration_ms": dur_ms,
          "samples": n, "linear": css, "points": pts})
    return 0


def main() -> int:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8")
        except Exception:
            pass
    p = argparse.ArgumentParser(description="artboard 设计速查与参数计算引擎(省 Token, 零手抄误差)")
    sub = p.add_subparsers(dest="cmd", required=True)

    g1 = sub.add_parser("gradient", help="查询 24 套大师级渐变 + 4 套木东经典预设与感知渐变烘焙")
    g1.add_argument("id", nargs="?", help="配方编号 G01–G24 / M01–M04")
    g1.add_argument("--list", action="store_true", help="列出全部预设极简索引")
    g1.add_argument("--mood", help="按场景/色系关键词筛选(如 国风/科技/小红书)")
    g1.add_argument("--css", action="store_true", help="直接打印可粘贴 CSS")
    g1.add_argument("--bake", action="store_true", help="调用 gradient_engine 进行感知烘焙")
    g1.add_argument("--stops", default=None, help="自定义色标, 如 '#9383CA,#F6E9BF' 或 color@pos%%")
    g1.add_argument("--space", choices=["oklch", "lch", "lchuv", "okhsl", "okhsv", "hsl", "hsv", "srgb"], default=None)
    g1.add_argument("--route", choices=["short", "long", "increasing", "decreasing"], default=None)
    g1.add_argument("--easing", choices=["none", "smoothstep", "smootherstep", "ease-in", "ease-out"], default=None)
    g1.add_argument("--uniform-lightness", dest="uniform_lightness", action="store_true")
    g1.add_argument("--no-uniform-lightness", dest="uniform_lightness", action="store_false")
    g1.add_argument("--shape", choices=["linear", "radial", "conic", "mesh"], default=None)
    g1.add_argument("--angle", type=float, default=None)
    g1.add_argument("--cx", type=float, default=0.5)
    g1.add_argument("--cy", type=float, default=0.5)
    g1.add_argument("--samples", type=int, default=None)
    g1.add_argument("--format", dest="fmt", choices=["css", "svg", "png", "json", "all"], default=None)
    g1.add_argument("--width", type=int, default=1920)
    g1.add_argument("--height", type=int, default=1080)
    g1.add_argument("--dither", dest="dither", action="store_true")
    g1.add_argument("--no-dither", dest="dither", action="store_false")
    g1.add_argument("--out", default=None)
    g1.set_defaults(func=cmd_gradient, uniform_lightness=None, dither=True)

    g2 = sub.add_parser("palette", help="查询 12 套中国高审美本土色板")
    g2.add_argument("name", nargs="?", help="色板名(如 朱砂宫墙)")
    g2.add_argument("--list", action="store_true", help="列出全部 12 套索引")
    g2.add_argument("--mood", help="按场景关键词筛选(如 电商/茶饮/国潮)")
    g2.add_argument("--css", action="store_true", help="直接打印 :root CSS")
    g2.set_defaults(func=cmd_palette)

    g3 = sub.add_parser("ai-prompt", help="生成即拷即用结构化 AI 生图提示词卡")
    g3.add_argument("--scene", required=True, choices=list(AI_SCENES), help="海报素材场景")
    g3.add_argument("--subject", required=True, help="主体/意象具体描述")
    g3.add_argument("--ar", default="3:4", help="画幅比例(如 3:4, 16:9, 1:1, 9:16)")
    g3.add_argument("--palette", default="", help="配色说明(与海报主色绑定)")
    g3.add_argument("--space", default="top", choices=list(SPACE_MAP), help="排字留白方位")
    g3.add_argument("--markdown", action="store_true", help="直接输出 Markdown 卡片")
    g3.set_defaults(func=cmd_ai_prompt)

    g4 = sub.add_parser("optical", help="光学修正(同心圆角/有色阴影)与比例字号阶梯计算")
    g4.add_argument("--inner-radius", type=int, default=None, dest="inner_radius")
    g4.add_argument("--padding", type=int, default=None)
    g4.add_argument("--base", type=float, default=0, help="正文字号基准(px, 如 16 或 24)")
    g4.add_argument("--ratio", type=float, default=1.414, help="字号倍率(通用 1.25 / 海报 1.414)")
    g4.add_argument("--steps", type=int, default=6, help="生成级数")
    g4.add_argument("--bg-hex", default="", dest="bg_hex", help="背景色 #RRGGBB(自动算有色阴影)")
    g4.set_defaults(func=cmd_optical)

    g5 = sub.add_parser("size", help="常用画布尺寸、导出像素与安全边距速查")
    g5.add_argument("preset", nargs="?", help="预设名(xhs/square/kv/9x16/gzh-main/a4p/slide/long)")
    g5.add_argument("--list", action="store_true", help="列出全部常用尺寸")
    g5.set_defaults(func=cmd_size)

    g6 = sub.add_parser("tokens", help="风格 + 5 轴向量 (+ mood 调制) → 统一 :root tokens(--c-* + --ab-* 桥接)")
    g6.add_argument("--style", required=True,
                    help="风格 slug(全部 52 套或 9 个 legacy alias，如 new-chinese/swiss-editorial/risograph/song-minimal)、"
                         "色板名(如 朱砂宫墙)或渐变编号 G01–G24")
    for ax in ("density", "contrast", "warmth", "energy", "formality"):
        g6.add_argument(f"--{ax}", type=float, default=None,
                        help=f"{ax} 轴 0–1(缺省: 有 --mood 取 mood.design_kit_axes，否则 0.5)")
    g6.add_argument("--mood", default=None,
                    help="可选氛围 slug/别名/口语词（如 warm-healing / healing-warm / 治愈温暖），按 moods-registry 调制 tokens")
    g6.add_argument("--format", choices=["css", "json"], default="json")
    g6.set_defaults(func=cmd_tokens)

    g7 = sub.add_parser("ease", help="物理弹簧 → CSS linear() 缓动 + 自然稳定时长(阻尼谐振子数值积分)")
    g7.add_argument("kind", choices=["spring"], help="曲线类型")
    g7.add_argument("mass", type=float, help="质量(如 1)")
    g7.add_argument("stiffness", type=float, help="刚度(如 180)")
    g7.add_argument("damping", type=float, help="阻尼(如 18)")
    g7.add_argument("--samples", type=int, default=32, help="linear() 采样点数(默认 32)")
    g7.add_argument("--format", choices=["css", "json"], default="json")
    g7.set_defaults(func=cmd_ease)

    args = p.parse_args()
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
