# artboard 现代 CSS 工艺 · 引擎能力矩阵

> **何时读**:想用现代 CSS(text-box / oklch 渐变 / 相对颜色 / squircle / shape() / mask / backdrop-filter …)前,先查本表确认引擎支持。
> **实测环境**:Edge 158 / Chrome 158 + 独立仓库 **Kiln v0.16.0**;浏览器车道(`engine:"browser"`)、`export_fallback.py` 与 Kiln v0.16 纯 Rust 自研光栅车道(`--engine native`)均经过像素级验证。
> 本表是全仓唯一的能力矩阵;`depth-3d.md §六`、`title-fx.md §六`、`effects.md` 附录均指向这里。

---

## 一、能力矩阵(双车道像素实测)

| 能力 | 浏览器道 | Kiln v0.16 自研道 | 设计用途 | 详见 |
|---|---|---|---|---|
| `text-box` trim | ✅ | ✅ | 光学居中(拉丁/数字标签、按钮、首行贴线) | `optical-craft-and-bento.md §一.8` |
| `linear-gradient(in oklch …)` / `conic-gradient()` | ✅ | ✅ | 无灰色死区渐变、锥形色环/高光 | `gradient-background-system.md §一.1` |
| `oklch()` / `oklab()` / `oklch(from …)` / `color-mix()` | ✅ | ✅ | 派生 tokens、有色阴影、色域感知混色 | scaffold 模板 `:root` |
| `font-synthesis` | ✅ | ✅ | 禁伪粗/伪斜 | `design-core.md §四` |
| `corner-shape: squircle` | ✅ | ✅ | 超椭圆圆角,工业设计感过渡 | — |
| `clip-path`: `inset/circle/ellipse/polygon/path()/shape()` | ✅ | ✅ | 几何与异形裁切(支持非原点元素) | `depth-3d.md §六` |
| `mask-image` / `mask-composite`(渐变/重复渐变) | ✅ | ✅ | CSS 内边缘渐隐、条带切片,免走 `imageops fade-edge` | `depth-3d.md §六` |
| `backdrop-filter` / `filter`(`blur`/`brightness`/`saturate`/`contrast`/`grayscale`/`drop-shadow`) | ✅ | ✅ | 毛玻璃、光晕、投影;条件式口径 | `design-core.md §四` |
| `box-shadow`(外投影 + `inset` 内凹) / `mix-blend-mode` / `background-clip: text` | ✅ | ✅ | 卡片浮层、叠色混合、渐变填充字 | `effects.md`、`title-fx.md` |
| CSS 3D `perspective` + `rotateX/Y/Z` + `translateZ/3d` | ✅ | ✅ | 轻量透视卡片与单元素 3D 倾斜 | `depth-3d.md §六` |
| `text-spacing-trim` / `initial-letter` / `round()` / `calc-size()` / `text-wrap: pretty` | ✅ | ⚠️ 浏览器道专属 | 标点挤压、杂志首字下沉、网格吸附、孤字优化 | `cjk-typography-css.md §二` |
| `mask: url(#id)` / `filter: url(#id)` / JS 动画 / WebGPU | ✅ | ⚠️ 浏览器道专属 | SVG 滤镜引用、`__ab.seek`/`render(t)`、WebGPU 着色器 | `shader-fx.md`、`export.md` |
| **`text-autospace`** | **❌** | **❌** | 改用 U+2005(`typeset.py space`) | `cjk-typography-css.md §三` |

## 二、硬约束

1. **双道覆盖与诚实边界**:Kiln v0.16 起纯 Rust 自研光栅车道(`--engine native`)已原生实现 `oklch`/`oklab`/`color-mix`/`in oklch` 渐变、`conic-gradient`、`clip-path`(`inset`/`circle`/`ellipse`/`polygon`/`path()`/`shape()`)、渐变 `mask-image`/`mask-composite`、`backdrop-filter`/`filter`、`box-shadow`(含 `inset`)、`text-shadow`/`-webkit-text-stroke`/`paint-order`、`background-clip: text`、`mix-blend-mode`、`corner-shape: squircle`、`text-box` 以及 CSS 3D 透视变换,不再静默丢弃。仅上表标 ⚠️ 的浏览器专属特性(布局级排版糖、外部 SVG `url(#id)` 蒙版/滤镜、JS 驱动动画、WebGPU)仍须走浏览器车道,且自研道无法承接的特性会通过强类型 `warnings` + `degraded:true` 显式告警。
2. 仍建议为前沿特性配 `@supports` 兜底(兼容旧版浏览器、低版本 Kiln 与原生矢量路线):

```css
.tag { padding: .5em 1em; line-height: 1; }
@supports (text-box: trim-both cap alphabetic) {
  .tag { line-height: 1.6; text-box: trim-both cap alphabetic; }
}
.band { background: linear-gradient(90deg, #f5c400, #2bb38a, #1a4fd6); }   /* 兜底:手插中间色 */
@supports (background: linear-gradient(in oklch, red, blue)) {
  .band { background: linear-gradient(90deg in oklch, #f5c400, #1a4fd6); }
}
```

3. 交付前检查导出结果 JSON 的 `engine` 与 `degraded` 字段;出现 `degraded:true` 或降级告警时按告警项复核。
4. 原生矢量直出(SVG/EPS/旧 `--vector dom`)与模式 W(公众号)不依赖本表新能力;PDF/AI 在 Kiln v0.16 默认走 `dom-v2`(见 `vector-export.md`)。
