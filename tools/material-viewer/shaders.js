// Artboard V2.2.7 — physical-ish material shaders for the layered viewer.
// WebGL2 compatible. No external dependencies beyond three.js.
import * as THREE from 'three';

export const PROCESSES = [
  { id: 'flash-card',   zh: '闪卡',     en: 'Flash Card',   hint: '银卡高光 + 清漆广角反光' },
  { id: 'laser-holo',   zh: '镭射全息', en: 'Laser Holo',   hint: '视角驱动彩虹光栅衍射' },
  { id: 'iridescent',   zh: '炫彩',     en: 'Iridescent',   hint: '薄膜干涉物理相位变色' },
  { id: 'star-glitter', zh: '星点双闪', en: 'Star Glitter', hint: '微晶片银葱 + 十字星芒' },
  { id: 'shimmer',      zh: '闪光珠光', en: 'Shimmer',      hint: '各向异性拉丝 + 柔滑珠光' },
  { id: 'gold-foil',    zh: '烫金烫银', en: 'Gold Foil',    hint: '浮雕微凸 + 金属菲涅尔' },
  { id: 'natural',      zh: '原始印面', en: 'Natural Print', hint: '保留原画，仅响应基底与灯光' },
];

export const SUBSTRATES = [
  { id: 'matte-paper',  zh: '哑膜纸',   en: 'Matte Paper' },
  { id: 'reverse-uv',   zh: '逆向光油', en: 'Reverse UV' },
  { id: 'acrylic-clear', zh: '透明亚克力', en: 'Clear Acrylic' },
];

export const HOLO_PATTERNS = [
  { id: 'rainbow',    zh: '素面彩虹', en: 'Rainbow' },
  { id: 'broken-glass', zh: '碎玻璃', en: 'Broken Glass' },
  { id: 'pillar',     zh: '光柱',     en: 'Light Pillar' },
  { id: 'star-wave',  zh: '星幻波纹', en: 'Star Wave' },
];

export const METALS = {
  champagne: { zh: '香槟金', en: 'Champagne', hex: '#E2C275', value: [0.886, 0.760, 0.459] },
  rose:      { zh: '玫瑰金', en: 'Rose Gold', hex: '#E8A8A0', value: [0.910, 0.659, 0.627] },
  silver:    { zh: '炫银',   en: 'Silver',    hex: '#DCE6F2', value: [0.863, 0.902, 0.949] },
};

export const PROCESS_INDEX = Object.fromEntries(PROCESSES.map((p, i) => [p.id, i]));
export const SUBSTRATE_INDEX = Object.fromEntries(SUBSTRATES.map((s, i) => [s.id, i]));
export const HOLO_INDEX = Object.fromEntries(HOLO_PATTERNS.map((h, i) => [h.id, i]));

// All layer materials share these uniform objects, so one lighting update
// reaches every shader without recompiling anything.
export const SHARED_UNIFORMS = {
  uTime:        { value: 0 },
  uKeyDir:      { value: new THREE.Vector3(0.45, 0.72, 0.52).normalize() },
  uKeyColor:    { value: new THREE.Color('#fff4e2') },
  uKeyIntensity:{ value: 1.75 },
  uFillDir:     { value: new THREE.Vector3(-0.55, 0.15, 0.65).normalize() },
  uFillColor:   { value: new THREE.Color('#cfe0ff') },
  uFillIntensity:{ value: 0.62 },
  uRimDir:      { value: new THREE.Vector3(-0.1, 0.35, -0.9).normalize() },
  uRimColor:    { value: new THREE.Color('#ffffff') },
  uRimIntensity:{ value: 2.0 },
  uPointPos:    { value: new THREE.Vector3(0, 2, 4) },
  uPointColor:  { value: new THREE.Color('#ffffff') },
  uPointIntensity:{ value: 0.0 },
  uEnvSky:      { value: new THREE.Color('#dde4ef') },
  uEnvHorizon:  { value: new THREE.Color('#7d8494') },
  uEnvGround:   { value: new THREE.Color('#171920') },
  uEnvIntensity:{ value: 0.95 },
  uAmbient:     { value: new THREE.Color('#1a1c25') },
};

const WHITE = new THREE.DataTexture(new Uint8Array([255, 255, 255, 255]), 1, 1);
WHITE.needsUpdate = true;

const vertexShader = /* glsl */`
  varying vec2 vUv;
  varying vec3 vWorldPos;
  varying vec3 vNormal;
  varying vec3 vViewDir;
  varying vec3 vObjPos;

  void main() {
    vUv = uv;
    vObjPos = position;
    vec4 world = modelMatrix * vec4(position, 1.0);
    vWorldPos = world.xyz;
    vNormal = normalize(mat3(modelMatrix) * normal);
    vViewDir = normalize(cameraPosition - world.xyz);
    gl_Position = projectionMatrix * viewMatrix * world;
  }
`;

const fragmentShader = /* glsl */`
  precision highp float;

  varying vec2 vUv;
  varying vec3 vWorldPos;
  varying vec3 vNormal;
  varying vec3 vViewDir;
  varying vec3 vObjPos;

  uniform sampler2D uMap;
  uniform sampler2D uMask;
  uniform float uHasMask;
  uniform float uOpacity;
  uniform float uStrength;
  uniform float uMetalness;
  uniform float uScale;
  uniform float uRelief;
  uniform float uSeed;
  uniform vec2  uUvScale;
  uniform vec2  uUvOffset;
  uniform int   uProcess;
  uniform int   uSubstrate;
  uniform int   uHoloPattern;
  uniform vec3  uMetalColor;

  uniform float uTime;
  uniform vec3  uKeyDir;
  uniform vec3  uKeyColor;
  uniform float uKeyIntensity;
  uniform vec3  uFillDir;
  uniform vec3  uFillColor;
  uniform float uFillIntensity;
  uniform vec3  uRimDir;
  uniform vec3  uRimColor;
  uniform float uRimIntensity;
  uniform vec3  uPointPos;
  uniform vec3  uPointColor;
  uniform float uPointIntensity;
  uniform vec3  uEnvSky;
  uniform vec3  uEnvHorizon;
  uniform vec3  uEnvGround;
  uniform float uEnvIntensity;
  uniform vec3  uAmbient;

  #define PI 3.14159265359
  #define TAU 6.28318530718

  float hash11(float p) {
    p = fract(p * 0.1031);
    p *= p + 33.33;
    p *= p + p;
    return fract(p);
  }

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

  float vnoise(vec2 p) {
    vec2 i = floor(p);
    vec2 f = fract(p);
    f = f * f * (3.0 - 2.0 * f);
    float a = hash21(i);
    float b = hash21(i + vec2(1.0, 0.0));
    float c = hash21(i + vec2(0.0, 1.0));
    float d = hash21(i + vec2(1.0, 1.0));
    return mix(mix(a, b, f.x), mix(c, d, f.x), f.y);
  }

  float fbm(vec2 p) {
    float v = 0.0;
    float a = 0.5;
    for (int i = 0; i < 4; i++) {
      v += vnoise(p) * a;
      p *= 2.03;
      a *= 0.5;
    }
    return v;
  }

  vec3 palette(float t) {
    return 0.52 + 0.48 * cos(TAU * (vec3(0.0, 0.33, 0.67) + t));
  }

  vec4 voronoi(vec2 p, float seed) {
    vec2 n = floor(p);
    vec2 f = fract(p);
    float f1 = 8.0;
    float f2 = 8.0;
    float id = 0.0;
    vec2 best = vec2(0.0);
    for (int j = -1; j <= 1; j++) {
      for (int i = -1; i <= 1; i++) {
        vec2 g = vec2(float(i), float(j));
        vec2 o = hash22(n + g + seed);
        vec2 r = g + o - f;
        float d = dot(r, r);
        if (d < f1) {
          f2 = f1;
          f1 = d;
          id = hash21(n + g + seed * 3.7);
          best = r;
        } else if (d < f2) {
          f2 = d;
        }
      }
    }
    return vec4(sqrt(f1), sqrt(f2), id, 0.0);
  }

  float D_GGX(float NoH, float rough) {
    float a = max(0.02, rough * rough);
    float a2 = a * a;
    float d = NoH * NoH * (a2 - 1.0) + 1.0;
    return a2 / max(0.0001, PI * d * d);
  }

  float V_Smith(float NoV, float NoL, float rough) {
    float a = max(0.02, rough * rough);
    float gv = NoL * sqrt(NoV * NoV * (1.0 - a) + a);
    float gl = NoV * sqrt(NoL * NoL * (1.0 - a) + a);
    return 0.5 / max(0.0001, gv + gl);
  }

  vec3 F_Schlick(vec3 f0, float cosTheta) {
    return f0 + (1.0 - f0) * pow(clamp(1.0 - cosTheta, 0.0, 1.0), 5.0);
  }

  vec3 envColor(vec3 R) {
    float y = clamp(R.y * 0.5 + 0.5, 0.0, 1.0);
    vec3 c = mix(uEnvGround, uEnvHorizon, smoothstep(0.06, 0.55, y));
    c = mix(c, uEnvSky, smoothstep(0.54, 1.0, y));
    // broad key softbox
    vec3 softDir = normalize(vec3(-0.38, 0.84, 0.46));
    float soft = pow(max(dot(R, softDir), 0.0), 7.0);
    c += uKeyColor * soft * 0.72;
    // angled rim strip
    vec3 rimDir = normalize(vec3(0.68, 0.22, -0.55));
    float rim = pow(max(dot(R, rimDir), 0.0), 18.0);
    c += uRimColor * rim * 0.64;
    // horizon light band — the line that makes chrome read as chrome
    float streak = exp(-pow((y - 0.52) / 0.018, 2.0)) * smoothstep(-0.95, 0.95, R.x);
    c += uKeyColor * streak * 0.34;
    // soft vertical studio panels
    float panels = smoothstep(0.62, 0.9, R.x) * step(0.15, R.y) * step(R.y, 0.82);
    c += uKeyColor * panels * 0.14;
    return c;
  }

  vec3 lightContribution(vec3 L, vec3 radiance, vec3 N, vec3 V,
                         vec3 albedo, float rough, float metal, float specMul) {
    float NoL = max(dot(N, L), 0.0);
    if (NoL <= 0.0) return vec3(0.0);
    vec3 H = normalize(L + V);
    float NoH = max(dot(N, H), 0.0);
    float VoH = max(dot(V, H), 0.0);
    float NoV = max(dot(N, V), 0.001);
    float D = D_GGX(NoH, rough);
    float Vis = V_Smith(NoV, NoL, rough);
    vec3 F0 = mix(vec3(0.04), albedo, metal);
    vec3 F = F_Schlick(F0, VoH);
    vec3 spec = radiance * D * Vis * F * specMul;
    vec3 diff = radiance * albedo * (1.0 - metal) * (1.0 / PI) * NoL;
    return diff + spec;
  }

  vec3 shadeSurface(vec3 albedo, vec3 N, vec3 V, float rough, float metal, float specMul) {
    vec3 color = vec3(0.0);
    color += lightContribution(normalize(uKeyDir), uKeyColor * uKeyIntensity,
                               N, V, albedo, rough, metal, specMul);
    color += lightContribution(normalize(uFillDir), uFillColor * uFillIntensity,
                               N, V, albedo, rough, metal, specMul);
    color += lightContribution(normalize(uRimDir), uRimColor * uRimIntensity,
                               N, V, albedo, rough, metal, specMul * 1.3);

    float NoV = max(dot(N, V), 0.001);
    vec3 R = reflect(-V, N);
    vec3 env = envColor(R);
    vec3 F0 = mix(vec3(0.04), albedo, metal);
    vec3 Fe = F0 + (max(vec3(1.0 - rough), F0) - F0) * pow(1.0 - NoV, 5.0);
    color += env * Fe * uEnvIntensity * (0.35 + 0.65 * metal) * (1.0 - 0.38 * rough);
    color += albedo * uAmbient * (0.6 + 0.4 * (1.0 - metal));

    if (uPointIntensity > 0.001) {
      vec3 toP = uPointPos - vWorldPos;
      float dist = length(toP);
      vec3 L = toP / max(dist, 0.001);
      vec3 rad = uPointColor * uPointIntensity / (1.0 + dist * dist * 0.11);
      color += lightContribution(L, rad, N, V, albedo, rough, metal, specMul);
    }
    return color;
  }

  vec2 fitUv(vec2 uv) {
    vec2 p = uv * uUvScale + uUvOffset;
    return (p - 0.5) / max(uScale, 0.05) + 0.5;
  }

  void main() {
    vec2 uv = fitUv(vUv);
    if (uv.x < 0.0 || uv.y < 0.0 || uv.x > 1.0 || uv.y > 1.0) discard;

    vec4 tex = texture2D(uMap, uv);
    if (tex.a < 0.006) discard;

    float mask = 1.0;
    if (uHasMask > 0.5) {
      mask = smoothstep(0.03, 0.94, texture2D(uMask, uv).r);
    }
    float effect = clamp(uStrength * mask, 0.0, 1.0);

    vec3 base = tex.rgb;
    float baseLum = dot(base, vec3(0.299, 0.587, 0.114));
    vec3 albedo = base;
    float rough = 0.46;
    float metal = clamp(uMetalness, 0.0, 1.0);
    float specMul = 1.0;
    vec3 fx = vec3(0.0);
    vec3 V = normalize(vViewDir);
    vec3 N = normalize(vNormal);

    // Screen-space relief from the local mask / luminance. This is what makes
    // foil, UV varnish and embossed type catch a moving light.
    float height = (uHasMask > 0.5 ? mask : baseLum) * uRelief;
    vec3 dPdx = dFdx(vWorldPos);
    vec3 dPdy = dFdy(vWorldPos);
    vec3 T = normalize(dPdx);
    vec3 B = normalize(cross(N, T));
    float dhx = dFdx(height) * 7.0;
    float dhy = dFdy(height) * 7.0;
    N = normalize(N - T * dhx - B * dhy);

    vec3 R = reflect(-V, N);
    float viewPhase = atan(R.y, R.x) / TAU + R.z * 0.22;
    float NoV = clamp(dot(N, V), 0.02, 1.0);

    // ── 0 · flash card ────────────────────────────────────────────────────
    if (uProcess == 0) {
      vec3 silver = mix(vec3(0.57, 0.61, 0.70), base * 0.82, 0.42);
      albedo = mix(albedo, silver, effect * 0.56);
      float paper = vnoise(uv * vec2(520.0, 1500.0) + uSeed);
      albedo *= 0.975 + 0.05 * paper * (0.25 + effect);
      rough = mix(0.40, 0.145, effect);
      metal = mix(metal, 0.90, effect);
      specMul = mix(0.8, 1.8, effect);
      float coat = pow(1.0 - NoV, 3.2);
      fx += uKeyColor * coat * effect * 0.16;
      fx += uEnvSky * pow(max(dot(R, normalize(vec3(-0.4, 0.8, 0.45))), 0.0), 10.0)
            * effect * 0.22;
    }

    // ── 1 · laser hologram ────────────────────────────────────────────────
    else if (uProcess == 1) {
      float beam = 0.0;
      vec3 holo = vec3(0.0);
      if (uHoloPattern == 0) {
        float phase = viewPhase * 1.7 + uv.y * 2.7 + uv.x * 0.55 + uTime * 0.035;
        float bands = pow(0.5 + 0.5 * sin((viewPhase * 4.6 + uv.y * 8.4 - uTime * 0.10) * TAU), 2.4);
        holo = palette(phase);
        holo = mix(holo, vec3(1.0), bands * 0.18);
        beam = 0.24 + 0.76 * bands;
      } else if (uHoloPattern == 1) {
        vec4 vor = voronoi(uv * vec2(17.0, 44.0) + uSeed * 2.3, uSeed);
        float facet = vor.z;
        holo = palette(facet * 0.72 + viewPhase * 1.5 + uTime * 0.02);
        float edge = smoothstep(0.025, 0.15, abs(vor.x - vor.y));
        float glint = pow(0.5 + 0.5 * sin(facet * 31.0 + viewPhase * 11.0), 5.0);
        beam = (0.20 + 0.55 * glint) * mix(0.55, 1.0, edge);
        holo *= 0.82 + 0.18 * sin(vor.x * 34.0);
      } else if (uHoloPattern == 2) {
        float pillar = uv.x * 15.0 + sin(uv.y * 4.4 + viewPhase * 3.0) * 0.28;
        float rays = pow(0.5 + 0.5 * sin(pillar * TAU + uTime * 0.08), 3.0);
        float core = smoothstep(0.30, 0.50, abs(fract(pillar) - 0.5));
        holo = palette(viewPhase * 1.35 + uv.y * 1.1 + uv.x * 0.25);
        beam = 0.16 + 0.84 * rays * (0.65 + 0.35 * core);
      } else {
        vec2 q = uv * vec2(1.0, 3.0) - vec2(0.5, 1.5);
        float rad = length(q * vec2(1.0, 1.32));
        float waves = pow(0.5 + 0.5 * sin(rad * 33.0 - viewPhase * 7.0 + uTime * 0.10), 2.8);
        float ang = atan(q.y, q.x);
        float spokes = pow(0.5 + 0.5 * cos(ang * 12.0 + rad * 4.0), 5.0);
        holo = palette(viewPhase * 1.15 + rad * 1.8 + ang * 0.16);
        beam = 0.15 + 0.85 * (waves * 0.72 + spokes * 0.40);
      }
      float holoAmt = effect * (0.55 + 0.45 * uStrength);
      albedo = mix(albedo, albedo * 0.48 + holo * 0.62, holoAmt * 0.60);
      rough = mix(rough, 0.13, holoAmt * 0.85);
      metal = mix(metal, 0.82, holoAmt);
      specMul += holoAmt * 1.05 * beam;
      fx += holo * holoAmt * beam * 0.42;
      fx += holo * pow(1.0 - NoV, 2.2) * holoAmt * 0.28;
    }

    // ── 2 · thin-film iridescence ─────────────────────────────────────────
    else if (uProcess == 2) {
      float phaseShift = 0.5 + 0.5 * sin(uv.y * 6.6 + uv.x * 3.8 + viewPhase * 3.3 + uTime * 0.05);
      float thickness = mix(255.0, 700.0, phaseShift) * (0.72 + 0.55 * uStrength);
      vec3 lambda = vec3(655.0, 545.0, 445.0);
      vec3 filmPhase = TAU * (2.0 * 1.45 * thickness * (0.55 + 0.45 * NoV)) / lambda
                     + vec3(0.0, 0.25, 0.55);
      vec3 film = 0.5 + 0.5 * cos(filmPhase);
      film = pow(film, vec3(1.18));
      vec3 pearl = mix(vec3(0.96, 0.80, 0.98), film, 0.78);
      albedo = mix(albedo, albedo * 0.55 + pearl * 0.62, effect * 0.62);
      rough = mix(rough, 0.095, effect * 0.82);
      metal = mix(metal, 0.54, effect * 0.65);
      specMul += effect * 0.75;
      fx += film * pow(1.0 - NoV, 2.0) * effect * 0.30;
      fx += pearl * pow(max(dot(R, normalize(vec3(-0.35, 0.8, 0.5))), 0.0), 7.0)
             * effect * 0.18;
    }

    // ── 3 · star glitter / double flash ───────────────────────────────────
    else if (uProcess == 3) {
      vec3 glitter = vec3(0.0);
      float twinkleAccum = 0.0;
      for (int L = 0; L < 3; L++) {
        float sc = L == 0 ? 34.0 : (L == 1 ? 88.0 : 220.0);
        float aniso = L == 0 ? 1.75 : 1.0;
        vec2 gp = uv * vec2(sc, sc * aniso) + uSeed * 5.0 + float(L) * 19.0;
        vec2 id = floor(gp);
        vec2 f = fract(gp) - 0.5;
        float n = hash21(id + float(L) * 7.0);
        vec2 center = (hash22(id + 3.1 + float(L)) - 0.5) * 0.50;
        vec2 d = f - center;
        float twinkle = 0.5 + 0.5 * sin(uTime * 2.1 + n * 43.0 + viewPhase * 10.0);
        float sel = smoothstep(0.70, 0.93, hash21(id + 7.7 + float(L) * 2.0));
        float starX = smoothstep(0.035, 0.0, abs(d.x)) * smoothstep(0.40, 0.0, abs(d.y));
        float starY = smoothstep(0.035, 0.0, abs(d.y)) * smoothstep(0.40, 0.0, abs(d.x));
        float glow = smoothstep(0.16, 0.0, length(d));
        float star = (starX + starY) * 1.55 + glow * 0.42;
        vec3 tint = mix(vec3(1.0), palette(n * 0.63 + 0.12), 0.62);
        glitter += tint * star * sel * (0.35 + 0.65 * twinkle) * (1.0 - float(L) * 0.17);
        twinkleAccum += sel * twinkle;
      }
      float micro = step(0.976, hash21(floor(uv * vec2(880.0, 2640.0)) + uSeed));
      vec3 flake = mix(vec3(1.0), palette(hash21(floor(uv * vec2(880.0, 2640.0))) * 0.8), 0.35)
                   * micro;
      albedo = mix(albedo, mix(albedo, vec3(0.66, 0.70, 0.80), 0.36), effect * 0.62);
      rough = mix(rough, 0.22, effect);
      metal = mix(metal, 0.64, effect);
      specMul += effect * (0.95 + 0.45 * twinkleAccum);
      fx += glitter * effect * (0.35 + 1.45 * uStrength);
      fx += flake * effect * 0.55;
    }

    // ── 4 · pearl shimmer ─────────────────────────────────────────────────
    else if (uProcess == 4) {
      float brushed = vnoise(vec2(uv.x * 3.2, uv.y * 240.0) + uSeed);
      float brushed2 = vnoise(vec2(uv.x * 1.4 + 8.0, uv.y * 620.0) + uSeed);
      vec3 pearlTint = palette(0.12 + 0.20 * sin(viewPhase * 1.4 + uv.y * 2.0 + uv.x * 0.8));
      albedo = mix(albedo, mix(albedo, albedo * 0.62 + pearlTint * 0.40, 0.55), effect * 0.58);
      rough = mix(rough, 0.23 + 0.11 * brushed, effect * 0.72);
      metal = mix(metal, 0.52, effect);
      specMul += effect * (1.15 + 1.35 * brushed2);
      fx += pearlTint * pow(1.0 - NoV, 3.0) * effect * 0.20;
      fx += pearlTint * pow(max(dot(R, normalize(vec3(0.3, 0.9, 0.3))), 0.0), 9.0)
             * effect * 0.22;
    }

    // ── 5 · gold / silver foil ────────────────────────────────────────────
    else if (uProcess == 5) {
      float luma = clamp(baseLum * 1.35 + (uHasMask > 0.5 ? mask * 0.22 : 0.0), 0.0, 1.0);
      vec3 metalTint = uMetalColor;
      albedo = mix(albedo, metalTint * (0.48 + 0.68 * luma) + metalTint * 0.10, effect);
      rough = mix(rough, 0.15 + 0.14 * (1.0 - luma), effect);
      metal = mix(metal, 0.99, effect);
      specMul += effect * 1.55;
      float edgeFine = smoothstep(0.010, 0.075,
                       length(vec2(dFdx(baseLum), dFdy(baseLum))));
      fx += metalTint * edgeFine * effect * 0.38;
      fx += metalTint * pow(1.0 - NoV, 2.4) * effect * 0.12;
      fx += uEnvSky * pow(max(dot(R, normalize(vec3(-0.4, 0.85, 0.4))), 0.0), 24.0)
            * effect * 0.28;
    }

    // ── substrate response ───────────────────────────────────────────────
    if (uSubstrate == 0) {            // matte laminated paper
      float paper = vnoise(uv * vec2(1450.0, 4350.0) + uSeed);
      albedo *= 0.982 + 0.036 * paper;
      rough = mix(rough, max(rough, 0.52), 0.46);
      specMul *= 0.78;
    } else if (uSubstrate == 1) {     // reverse UV: gloss vs frost contrast
      float glossMask = uHasMask > 0.5 ? mask : smoothstep(0.18, 0.82, baseLum);
      float gloss = glossMask * effect;
      rough = mix(0.62, 0.055, gloss);
      specMul *= mix(0.42, 1.95, gloss);
      albedo *= mix(0.93, 1.045, gloss);
      fx += uKeyColor * gloss * 0.055;
    } else {                          // thick clear acrylic
      float fres = pow(1.0 - NoV, 2.1);
      float edge = smoothstep(0.015, 0.16,
                  length(vec2(dFdx(tex.a), dFdy(tex.a))));
      albedo = mix(albedo, albedo * 0.88 + uEnvSky * 0.10, 0.22);
      rough = min(rough, 0.10);
      specMul *= 1.38;
      fx += (uEnvSky * 0.72 + uRimColor * 0.34) * fres * 0.26;
      fx += (uEnvSky * 0.85 + uRimColor * 0.30) * edge * effect * 0.24;
    }

    vec3 color = shadeSurface(albedo, N, V, clamp(rough, 0.035, 0.95),
                              clamp(metal, 0.0, 1.0), specMul);
    color += fx;

    // Very fine output grain prevents banding in dark studio fields.
    float grain = vnoise(gl_FragCoord.xy * 0.63 + uSeed) * 0.012;
    color *= 1.0 - grain;

    float alpha = tex.a * uOpacity;
    gl_FragColor = vec4(color, alpha);
    #include <tonemapping_fragment>
    #include <colorspace_fragment>
  }
`;

export function createLayerMaterial(opts = {}) {
  const {
    map = WHITE,
    mask = WHITE,
    hasMask = false,
    process = 'matte-paper',
    substrate = 'matte-paper',
    holoPattern = 'rainbow',
    metal = 'champagne',
    strength = 0.7,
    metalness = 0.5,
    scale = 1,
    relief = 0.3,
    opacity = 1,
    seed = Math.random() * 100,
    uvScale = new THREE.Vector2(1, 1),
    uvOffset = new THREE.Vector2(0, 0),
  } = opts;

  const metalDef = METALS[metal] || METALS.champagne;
  const uniforms = {
    ...SHARED_UNIFORMS,
    uMap: { value: map },
    uMask: { value: mask },
    uHasMask: { value: hasMask ? 1 : 0 },
    uOpacity: { value: opacity },
    uStrength: { value: strength },
    uMetalness: { value: metalness },
    uScale: { value: scale },
    uRelief: { value: relief },
    uSeed: { value: seed },
    uUvScale: { value: uvScale.clone() },
    uUvOffset: { value: uvOffset.clone() },
    uProcess: { value: PROCESS_INDEX[process] ?? 0 },
    uSubstrate: { value: SUBSTRATE_INDEX[substrate] ?? 0 },
    uHoloPattern: { value: HOLO_INDEX[holoPattern] ?? 0 },
    uMetalColor: { value: new THREE.Color(metalDef.hex) },
  };

  const material = new THREE.ShaderMaterial({
    uniforms,
    vertexShader,
    fragmentShader,
    transparent: true,
    depthWrite: false,
    depthTest: true,
    side: THREE.FrontSide,
    blending: THREE.NormalBlending,
    toneMapped: true,
  });
  material.name = `LayerMaterial:${process}`;
  material.userData.isLayerMaterial = true;
  return material;
}

export function applyMaterialParams(material, params = {}) {
  if (!material || !material.userData.isLayerMaterial) return;
  const u = material.uniforms;
  if (params.process !== undefined) u.uProcess.value = PROCESS_INDEX[params.process] ?? 0;
  if (params.substrate !== undefined) u.uSubstrate.value = SUBSTRATE_INDEX[params.substrate] ?? 0;
  if (params.holoPattern !== undefined) u.uHoloPattern.value = HOLO_INDEX[params.holoPattern] ?? 0;
  if (params.metal !== undefined) {
    const hex = METALS[params.metal]?.hex || METALS.champagne.hex;
    u.uMetalColor.value.set(hex);
  }
  if (params.strength !== undefined) u.uStrength.value = THREE.MathUtils.clamp(+params.strength, 0, 1);
  if (params.metalness !== undefined) u.uMetalness.value = THREE.MathUtils.clamp(+params.metalness, 0, 1);
  if (params.scale !== undefined) u.uScale.value = Math.max(0.05, +params.scale);
  if (params.relief !== undefined) u.uRelief.value = THREE.MathUtils.clamp(+params.relief, 0, 1);
  if (params.opacity !== undefined) u.uOpacity.value = THREE.MathUtils.clamp(+params.opacity, 0, 1);
  if (params.hasMask !== undefined) u.uHasMask.value = params.hasMask ? 1 : 0;
  if (params.maskTexture) {
    u.uMask.value = params.maskTexture;
    u.uHasMask.value = 1;
  }
  if (params.uvScale) u.uUvScale.value.copy(params.uvScale);
  if (params.uvOffset) u.uUvOffset.value.copy(params.uvOffset);
}

export function updateSharedTime(t) {
  SHARED_UNIFORMS.uTime.value = t;
}
