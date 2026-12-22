// Artboard V2.3.1 — 3D parallax holographic card (absorbs RuiC-card-skill core).
// Shared-UV tangent-space parallax: view dir is transformed into card-local space
// and divided by a bounded normal component; each depth plane samples the same
// UV formula with a signed depth offset (bg -0.20 / hero +0.28 / effects +0.15 / frame 0).
import * as THREE from 'three';
import { SHARED_UNIFORMS } from './shaders.js';

export const CARD_FINISHES = [
  { id: 'gold',     zh: '烫金', en: 'Gold Foil' },
  { id: 'silver',   zh: '银箔', en: 'Silver Foil' },
  { id: 'pearl',    zh: '珠光', en: 'Pearl' },
  { id: 'original', zh: '原画', en: 'Original' },
];
export const FINISH_INDEX = Object.fromEntries(CARD_FINISHES.map((f, i) => [f.id, i]));

export const PARALLAX_ROLES = [
  { role: 'bg',      kind: 0, depth: -0.20, opacity: 0.95 },
  { role: 'hero',    kind: 1, depth: 0.28,  opacity: 1.0 },
  { role: 'effects', kind: 2, depth: 0.15,  opacity: 0.9 },
  { role: 'frame',   kind: 3, depth: 0.0,   opacity: 1.0 },
];

export const PARALLAX_DEFAULTS = {
  parallax: 1.0,
  holo: 1.0,
  sparkle: 0.62,
  finish: 'gold',
};

const WHITE = new THREE.DataTexture(new Uint8Array([255, 255, 255, 255]), 1, 1);
WHITE.needsUpdate = true;

const VERTEX_SHADER = /* glsl */`
  uniform mat3 uCardInvRot;
  varying vec2 vUv;
  varying vec3 vWorldPos;
  varying vec3 vLocalView;
  varying vec3 vNormalW;

  void main() {
    vUv = uv;
    vNormalW = normalize(mat3(modelMatrix) * normal);
    vec4 world = modelMatrix * vec4(position, 1.0);
    vWorldPos = world.xyz;
    vec3 viewW = normalize(cameraPosition - world.xyz);
    // RuiC-card-skill core: transform world view direction into card tangent space.
    vLocalView = normalize(uCardInvRot * viewW);
    gl_Position = projectionMatrix * viewMatrix * world;
  }
`;

const FRAGMENT_SHADER = /* glsl */`
  precision highp float;

  varying vec2 vUv;
  varying vec3 vWorldPos;
  varying vec3 vLocalView;
  varying vec3 vNormalW;

  uniform sampler2D uMap;
  uniform float uHasMap;
  uniform float uKind;       // 0 bg · 1 hero · 2 effects · 3 frame · 4 back
  uniform float uDepth;      // signed depth offset
  uniform float uParallax;
  uniform float uHolo;
  uniform float uSparkle;
  uniform float uFinish;     // 0 gold · 1 silver · 2 pearl · 3 original
  uniform float uOpacity;
  uniform float uStrength;
  uniform float uAspect;
  uniform vec2  uUvScale;
  uniform vec2  uUvOffset;
  uniform float uTime;
  uniform vec3  uKeyColor;

  #define PI 3.14159265359
  #define TAU 6.28318530718

  float hash21(vec2 p) {
    vec3 p3 = fract(vec3(p.xyx) * 0.1031);
    p3 += dot(p3, p3.yzx + 33.33);
    return fract((p3.x + p3.y) * p3.z);
  }
  vec2 hash22(vec2 p) {
    vec3 p3 = fract(vec3(p.xyx) * vec3(0.1031, 0.1030, 0.0973));
    p3 += dot(p3, p3.yzx + 33.33);
    return fract((p3.xx + p3.yz) * p3.zy);
  }
  vec3 palette(float t) {
    return 0.55 + 0.45 * cos(TAU * (vec3(0.0, 0.33, 0.67) + t));
  }
  float sdRoundBox(vec2 p, vec2 b, float r) {
    vec2 q = abs(p) - b + r;
    return length(max(q, 0.0)) + min(max(q.x, q.y), 0.0) - r;
  }

  void main() {
    // ── tangent-space parallax UV (shared formula for every layer) ─────────
    vec3 lv = normalize(vLocalView);
    float nz = max(abs(lv.z), 0.35);
    float tanX = lv.x / nz;
    float tanY = lv.y / nz;
    vec2 baseUv = vUv * uUvScale + uUvOffset;
    vec2 par = -vec2(tanX, tanY) * (uDepth * uParallax * 0.42);
    vec2 duv = clamp(baseUv + par, 0.001, 0.999);

    float ang = atan(tanX, 1.0);
    float elev = atan(tanY, 1.0);
    // View-driven holo phase: rotates with tilt, NOT a time loop.
    float holoPhase = ang * 2.4 + elev * 1.3 + baseUv.x * 1.15 + baseUv.y * 0.72;
    float wave = 0.5 + 0.5 * sin((ang * 3.4 + elev * 1.8 + baseUv.x * 2.3 + baseUv.y * 3.1) * TAU);
    float holoBand = pow(wave, 2.3);
    vec3 holoCol = palette(holoPhase);

    vec4 tex = vec4(0.0);
    if (uHasMap > 0.5) tex = texture2D(uMap, duv);

    vec3 col = tex.rgb;
    float alpha = tex.a;
    float luma = dot(col, vec3(0.299, 0.587, 0.114));

    // ── 4 finishes ────────────────────────────────────────────────────────
    if (uFinish < 0.5) {                      // gold foil
      vec3 g = vec3(1.18, 0.90, 0.48);
      col = mix(col, col * g * (0.72 + 0.42 * luma) + g * 0.035, 0.40);
    } else if (uFinish < 1.5) {               // silver foil
      vec3 s = vec3(0.80, 0.89, 1.04);
      col = mix(col, col * s * (0.74 + 0.42 * luma) + s * 0.03, 0.40);
    } else if (uFinish < 2.5) {               // pearl / thin-film
      vec3 pt = 0.90 + 0.10 * cos(TAU * (vec3(0.0, 0.33, 0.67) + holoPhase * 0.72 + 0.18));
      col = mix(col, col * pt * 1.06 + 0.025, 0.50);
    }
    // original (>= 2.5): artwork colors untouched

    // ── procedural pseudo layers for single-image sources ─────────────────
    float procA = 0.0;
    vec3 procC = vec3(0.0);
    if (uKind > 1.5 && uKind < 2.5 && uHasMap < 0.5) {
      vec2 g = (baseUv + par * 1.15) * vec2(11.0, 15.0);
      vec2 id = floor(g);
      vec2 f = fract(g) - 0.5;
      float h = hash21(id + 3.7);
      vec2 off = (hash22(id + 1.3) - 0.5) * 0.55;
      vec2 d = f - off;
      float sel = step(0.94 - 0.30 * uSparkle, h);
      float tw = 0.5 + 0.5 * sin(uTime * 2.0 + h * 42.0 + ang * 9.0);
      float starX = smoothstep(0.028, 0.0, abs(d.x)) * smoothstep(0.30, 0.0, abs(d.y));
      float starY = smoothstep(0.028, 0.0, abs(d.y)) * smoothstep(0.30, 0.0, abs(d.x));
      float glow = smoothstep(0.14, 0.0, length(d));
      float star = (starX + starY) * 1.25 + glow * 0.28;
      procC = mix(vec3(0.95), holoCol, 0.6) * star * sel * (0.40 + 0.60 * tw) * 1.1;
      procA = clamp(star * sel * (0.40 + 0.60 * tw), 0.0, 1.0);
      float streak = pow(max(0.0, sin((baseUv.x * 2.2 + baseUv.y * 1.3 + ang * 4.0) * TAU)), 12.0);
      procC += holoCol * streak * 0.10 * uHolo;
      procA = max(procA, streak * 0.20 * uHolo);
      col = procC;
      alpha = procA;
    } else if (uKind > 2.5 && uKind < 3.5 && uHasMap < 0.5) {
      vec2 q = (vUv - 0.5) * vec2(uAspect, 1.0);
      float d = sdRoundBox(q, vec2(uAspect * 0.5 - 0.025, 0.475), 0.07);
      float outer = smoothstep(0.008, 0.0, abs(d + 0.012) - 0.011);
      float inner = smoothstep(0.005, 0.0, abs(d + 0.054) - 0.0035);
      float border = clamp(outer + inner * 0.72, 0.0, 1.0);
      vec2 cq = abs(q) - vec2(uAspect * 0.5 - 0.095, 0.5 - 0.095);
      float stud = smoothstep(0.038, 0.0, length(cq));
      vec3 metal = uFinish < 0.5 ? vec3(1.05, 0.80, 0.42)
                 : (uFinish < 1.5 ? vec3(0.82, 0.88, 1.0)
                 : (uFinish < 2.5 ? vec3(0.96, 0.88, 1.0) : vec3(0.86, 0.74, 0.46)));
      col = metal * (0.60 + 0.35 * holoBand) + holoCol * 0.30 * holoBand;
      col += vec3(1.0) * stud * 0.45 + holoCol * border * 0.25 * uHolo;
      alpha = clamp(border + stud * 0.9, 0.0, 1.0);
    }

    // ── view-driven holo sweep ────────────────────────────────────────────
    float kindW = uKind < 0.5 ? 0.62 : (uKind < 1.5 ? 0.85 : (uKind < 2.5 ? 1.0 : 1.15));
    float fres = pow(1.0 - clamp(abs(lv.z), 0.0, 1.0), 1.6);
    float holoAmt = uHolo * kindW * (0.08 + 0.20 * fres);
    if (uKind > 3.5) holoAmt = uHolo * (0.16 + 0.22 * fres);
    if (uKind > 1.5 && uKind < 2.5 && uHasMap < 0.5) {
      // procedural sparkle layer output is stored in procC/alpha; add holo below
      col += holoCol * (0.25 + 0.55 * holoBand) * holoAmt;
    } else {
      col += holoCol * (0.25 + 0.55 * holoBand) * holoAmt;
    }
    if (uFinish < 0.5) col += vec3(1.18, 0.90, 0.48) * holoBand * 0.025 * uHolo;
    else if (uFinish < 1.5) col += vec3(0.80, 0.89, 1.04) * holoBand * 0.025 * uHolo;

    // ── Voronoi sparkle dust ──────────────────────────────────────────────
    vec2 vg = (baseUv + par * 1.2) * vec2(12.0, 17.0);
    vec2 vn = floor(vg);
    vec2 vf = fract(vg);
    float f1 = 8.0;
    float fid = 0.0;
    vec2 fvec = vec2(0.0);
    for (int j = -1; j <= 1; j++) {
      for (int i = -1; i <= 1; i++) {
        vec2 gg = vec2(float(i), float(j));
        vec2 o = hash22(vn + gg + 13.0);
        vec2 r = gg + o - vf;
        float dd = dot(r, r);
        if (dd < f1) { f1 = dd; fid = hash21(vn + gg + 5.1); fvec = r; }
      }
    }
    float cutoff = mix(0.985, 0.42, clamp(uSparkle, 0.0, 1.0));
    float sel = step(cutoff, fid);
    float twk = 0.5 + 0.5 * sin(uTime * 2.6 + fid * 55.0 + ang * 11.0 + elev * 7.0);
    float glint = smoothstep(0.14, 0.0, sqrt(f1)) * sel;
    float s4 = max(smoothstep(0.022, 0.0, abs(fvec.x)) * smoothstep(0.18, 0.0, abs(fvec.y)),
                   smoothstep(0.022, 0.0, abs(fvec.y)) * smoothstep(0.18, 0.0, abs(fvec.x)));
    float star = (glint * 1.2 + s4 * 1.0) * sel * (0.25 + 0.75 * twk);
    vec3 starCol = mix(vec3(1.0), holoCol, 0.5);
    float densBoost = mix(0.7, 1.25, clamp(uSparkle, 0.0, 1.0));
    col += starCol * star * densBoost * (0.20 + 0.55 * uStrength);

    // ── edge line-art glow (texture luminance / alpha edges) ──────────────
    if (uHasMap > 0.5) {
      float el = length(vec2(dFdx(luma), dFdy(luma)));
      float ea = length(vec2(dFdx(tex.a), dFdy(tex.a)));
      float edge = smoothstep(0.085, 0.30, el) * 0.28 + smoothstep(0.02, 0.12, ea) * 0.65;
      col += mix(vec3(1.0), holoCol, 0.6) * edge * (0.20 + 0.60 * uStrength) * (0.50 + 0.40 * uHolo);
    }

    // ── soft gloss highlight ──────────────────────────────────────────────
    vec3 H = normalize(lv + normalize(vec3(-0.32, 0.5, 0.8)));
    float gloss = pow(max(H.z, 0.0), 28.0);
    col += uKeyColor * gloss * 0.12 * (0.6 + 0.4 * uStrength);

    float outA = alpha * uOpacity;
    if (uKind > 1.5 && uKind < 2.5 && uHasMap < 0.5) {
      gl_FragColor = vec4(col, outA);
    } else {
      gl_FragColor = vec4(col, outA);
    }
    #include <tonemapping_fragment>
    #include <colorspace_fragment>
  }
`;

export function createParallaxMaterial({
  map = null,
  hasMap = !!map,
  kind = 1,
  depth = 0,
  opacity = 1,
  strength = 1,
  aspect = 0.68,
} = {}) {
  const uniforms = {
    ...SHARED_UNIFORMS,
    uMap: { value: map || WHITE },
    uHasMap: { value: hasMap ? 1 : 0 },
    uKind: { value: kind },
    uDepth: { value: depth },
    uParallax: { value: 1 },
    uHolo: { value: 1 },
    uSparkle: { value: 0.62 },
    uFinish: { value: 0 },
    uOpacity: { value: opacity },
    uStrength: { value: strength },
    uAspect: { value: aspect },
    uUvScale: { value: new THREE.Vector2(1, 1) },
    uUvOffset: { value: new THREE.Vector2(0, 0) },
    uCardInvRot: { value: new THREE.Matrix3() },
  };
  const material = new THREE.ShaderMaterial({
    uniforms,
    vertexShader: VERTEX_SHADER,
    fragmentShader: FRAGMENT_SHADER,
    transparent: true,
    depthWrite: false,
    depthTest: true,
    side: THREE.DoubleSide,
    blending: THREE.NormalBlending,
    toneMapped: true,
  });
  material.name = `ParallaxCard:${kind}`;
  material.userData.isParallaxMaterial = true;
  return material;
}

export function fitUvForAspect(imgWidth, imgHeight, targetAspect) {
  const sourceAspect = (imgWidth || 1) / (imgHeight || 1);
  let sx = 1;
  let sy = 1;
  let ox = 0;
  let oy = 0;
  if (sourceAspect < targetAspect) {
    sy = sourceAspect / targetAspect;
    oy = (1 - sy) / 2;
  } else if (sourceAspect > targetAspect) {
    sx = targetAspect / sourceAspect;
    ox = (1 - sx) / 2;
  }
  return { sx, sy, ox, oy };
}

// ── V2.3.1 R7: high-definition texture pipeline ────────────────────────────
export const PSEUDO_TEXTURE_MIN_SIDE = 1440;
export const PSEUDO_TEXTURE_MAX_SIDE = 2048;
let MAX_ANISOTROPY = 1;

export function setParallaxMaxAnisotropy(value) {
  MAX_ANISOTROPY = Math.max(1, Math.min(16, Number(value) || 1));
  return MAX_ANISOTROPY;
}

export function getParallaxMaxAnisotropy() {
  return MAX_ANISOTROPY;
}

function canvasTexture(canvas) {
  const tex = new THREE.CanvasTexture(canvas);
  tex.colorSpace = THREE.SRGBColorSpace;
  tex.minFilter = THREE.LinearMipmapLinearFilter;
  tex.magFilter = THREE.LinearFilter;
  tex.generateMipmaps = true;
  tex.anisotropy = MAX_ANISOTROPY;
  tex.needsUpdate = true;
  return tex;
}

function sourceDimensions(img) {
  return {
    w: Math.max(1, img?.naturalWidth || img?.videoWidth || img?.width || 1),
    h: Math.max(1, img?.naturalHeight || img?.videoHeight || img?.height || 1),
  };
}

function drawCover(ctx, img, w, h) {
  const { w: iw, h: ih } = sourceDimensions(img);
  const scale = Math.max(w / iw, h / ih);
  const dw = iw * scale;
  const dh = ih * scale;
  ctx.drawImage(img, (w - dw) / 2, (h - dh) / 2, dw, dh);
}

function roundedRectPath(ctx, x, y, w, h, r) {
  ctx.beginPath();
  ctx.moveTo(x + r, y);
  ctx.lineTo(x + w - r, y);
  ctx.quadraticCurveTo(x + w, y, x + w, y + r);
  ctx.lineTo(x + w, y + h - r);
  ctx.quadraticCurveTo(x + w, y + h, x + w - r, y + h);
  ctx.lineTo(x + r, y + h);
  ctx.quadraticCurveTo(x, y + h, x, y + h - r);
  ctx.lineTo(x, y + r);
  ctx.quadraticCurveTo(x, y, x + r, y);
  ctx.closePath();
}

// Single studio image -> 4 pseudo depth plates.
// R7: native-resolution canvas (1440–2048px, never down-scaled to 768px); the
// hero plate is the 100% sharp original inside a crisp rounded clear window —
// zero blur and zero feathered edges on the subject. Only the backdrop plate
// is defocused, and the dynamic depth comes from the shared-UV shader parallax.
export function buildPseudoTextures(primary, aspect = 0.68) {
  const img = primary?.texture?.image;
  if (!img || typeof document === 'undefined') {
    return { bgTexture: null, heroTexture: null, textures: [], width: 0, height: 0 };
  }
  const safeAspect = Math.max(0.3, Math.min(3, aspect || 0.68));
  const longSide = PSEUDO_TEXTURE_MAX_SIDE;
  let W = Math.round(longSide * Math.min(1, safeAspect));
  let H = Math.round(longSide * Math.min(1, 1 / safeAspect));
  W = Math.min(PSEUDO_TEXTURE_MAX_SIDE, Math.max(PSEUDO_TEXTURE_MIN_SIDE, W));
  H = Math.min(PSEUDO_TEXTURE_MAX_SIDE, Math.max(PSEUDO_TEXTURE_MIN_SIDE, H));
  const mk = () => {
    const c = document.createElement('canvas');
    c.width = W;
    c.height = H;
    return c;
  };

  const bgCanvas = mk();
  {
    const ctx = bgCanvas.getContext('2d');
    ctx.fillStyle = '#0c0c10';
    ctx.fillRect(0, 0, W, H);
    ctx.imageSmoothingEnabled = true;
    ctx.imageSmoothingQuality = 'high';
    try { ctx.filter = 'blur(12px) saturate(1.12)'; } catch (e) { /* noop */ }
    drawCover(ctx, img, W, H);
    ctx.filter = 'none';
    ctx.fillStyle = 'rgba(8, 8, 12, 0.32)';
    ctx.fillRect(0, 0, W, H);
  }

  const heroCanvas = mk();
  {
    const ctx = heroCanvas.getContext('2d');
    ctx.imageSmoothingEnabled = true;
    ctx.imageSmoothingQuality = 'high';
    const insetX = W * 0.034;
    const insetY = H * 0.022;
    const radius = Math.min(W, H) * 0.082;
    ctx.save();
    roundedRectPath(ctx, insetX, insetY, W - insetX * 2, H - insetY * 2, radius);
    ctx.clip();
    drawCover(ctx, img, W, H);
    ctx.restore();
  }

  const bgTexture = canvasTexture(bgCanvas);
  const heroTexture = canvasTexture(heroCanvas);
  return { bgTexture, heroTexture, textures: [bgTexture, heroTexture], width: W, height: H };
}

// R7: single-sided cards ship with a pure matte-white paper back — no rainbow,
// no holo ribbons, no emblem, no printed pattern. Kept as an exported helper for
// compatibility; the live 3D back uses MeshStandardMaterial (roughness 0.94).
export function makeCardBackTexture(title = 'ARTBOARD') {
  void title;
  const aspect = 0.68;
  const W = 768;
  const H = Math.round(W / aspect);
  const c = document.createElement('canvas');
  c.width = W;
  c.height = H;
  const ctx = c.getContext('2d');
  ctx.fillStyle = '#fbfbfb';
  ctx.fillRect(0, 0, W, H);
  return canvasTexture(c);
}

export class ParallaxCardSystem {
  constructor({ entries = [], options = {}, aspect = 0.68, sourceMode = 'layered' } = {}) {
    this.entries = entries;
    this.options = { ...PARALLAX_DEFAULTS, ...options };
    this.finish = CARD_FINISHES.some((f) => f.id === this.options.finish) ? this.options.finish : 'gold';
    this.aspect = aspect;
    this.sourceMode = sourceMode;
    this._effects = true;
    this._rotM4 = new THREE.Matrix4();
    this._invM4 = new THREE.Matrix4();
    this._applyAll();
  }

  _applyCommon(material) {
    if (!material?.uniforms) return;
    const u = material.uniforms;
    u.uParallax.value = this.options.parallax;
    u.uHolo.value = this.options.holo;
    u.uSparkle.value = this.options.sparkle;
    u.uFinish.value = FINISH_INDEX[this.finish] ?? 0;
    u.uAspect.value = this.aspect;
    u.uStrength.value = this._effects ? 1 : 0.25;
  }

  _applyAll() {
    for (const entry of this.entries) this._applyCommon(entry.material);
  }

  setOptions(partial = {}) {
    if (partial.parallax !== undefined) this.options.parallax = THREE.MathUtils.clamp(Number(partial.parallax), 0, 2);
    if (partial.holo !== undefined) this.options.holo = THREE.MathUtils.clamp(Number(partial.holo), 0, 2);
    if (partial.sparkle !== undefined) this.options.sparkle = THREE.MathUtils.clamp(Number(partial.sparkle), 0, 1);
    if (partial.finish !== undefined && FINISH_INDEX[partial.finish] !== undefined) {
      this.options.finish = partial.finish;
      this.finish = partial.finish;
    }
    this._applyAll();
    return this.getState();
  }

  setFinish(id) {
    if (FINISH_INDEX[id] === undefined) return false;
    this.finish = id;
    this.options.finish = id;
    this._applyAll();
    return true;
  }

  setEffects(on) {
    this._effects = !!on;
    this._applyAll();
  }

  update() {
    for (const entry of this.entries) {
      const mesh = entry.mesh;
      if (!mesh || !entry.material?.uniforms) continue;
      mesh.updateWorldMatrix(true, false);
      this._rotM4.extractRotation(mesh.matrixWorld);
      this._invM4.copy(this._rotM4).invert();
      entry.material.uniforms.uCardInvRot.value.setFromMatrix4(this._invM4);
    }
  }

  getState() {
    const def = CARD_FINISHES.find((f) => f.id === this.finish) || CARD_FINISHES[0];
    return {
      finish: this.finish,
      finish_zh: def.zh,
      parallax: this.options.parallax,
      holo: this.options.holo,
      sparkle: this.options.sparkle,
      source_mode: this.sourceMode,
      aspect: this.aspect,
      back_mode: (this.entries.find((e) => e.role === 'back')?.backMode) || 'plain-paper',
      layers: this.entries.filter((e) => e.role !== 'back').map((e) => ({
        role: e.role,
        kind: e.kind,
        depth: e.depth,
        has_map: !!e.hasMap,
        layer_id: e.layerId || '',
      })),
      material_count: this.entries.length,
    };
  }

  dispose() {
    const seen = new Set();
    for (const entry of this.entries) {
      if (entry.material && !seen.has(entry.material)) {
        seen.add(entry.material);
        entry.material.dispose?.();
      }
    }
    this.entries = [];
  }
}
