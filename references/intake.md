# artboard 极简问卷与动态路由说明（V2.2.4）

## 标准化 6 要素问卷

开工前仅提取以下 6 项参数传入 `scripts/context_engine.py`（若用户已给出全部核心要素，或要求直接出稿，直接提炼参数并开跑，无需啰嗦反问；仅在核心要素完全缺失时一次补问）：

| 参数 | CLI 标志 | 说明与默认 |
| :--- | :--- | :--- |
| 用途 / 载体 | `--format` | `poster`（竖版海报）/ `gzh_long`（公众号长图）/ `xhs` / `kv` / `gzh` / `banner` / `vertical` 等 |
| 尺寸 | `--size` | 如 `1080x1440`、`640x2400`；省略则按 `--format` 自动取标准尺寸 |
| 视觉风格 | `--style` | 自然语言（如“科技简约风”“蒸汽朋克复古风”）或 52 风格 slug；省略则按 `--brief` 自动路由 |
| 氛围情绪 | `--mood` | 如 `先锋震撼`、`复古华丽`、`简约高级`、`温暖治愈` 等，可选 |
| 主题与素材 | `--brief` / `--assets` | 一句话概括主题；`--assets` 标注已有素材类型如 `photo,logo,qr` |
| 明确禁忌 | `--exclude` | 用户明确不要的元素（可选） |

## 动态拼装与中途热切换

```bash
# 首轮拼装（生成专属精炼提示词并保存状态）
python scripts/context_engine.py compile --brief "<主题>" --format poster --style "<风格>" --mood "<氛围>" --assets "photo,logo,qr" --state draft/artboard_state.json

# 用户中途改风格/改载体（仅输出差量补丁，不重载全量上下文）
python scripts/context_engine.py patch --state draft/artboard_state.json --style "蒸汽朋克复古风" --format gzh_long
```
