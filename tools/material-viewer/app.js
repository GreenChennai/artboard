// Artboard V2.2.7 — Studio Workbench
// Offline Three.js layered material viewer. No external network requests.
import * as THREE from 'three';
import { RoundedBoxGeometry } from 'three/addons/RoundedBoxGeometry.js';
import { RoomEnvironment } from 'three/addons/RoomEnvironment.js';
import {
  PROCESSES, SUBSTRATES, HOLO_PATTERNS, METALS,
  PROCESS_INDEX, SUBSTRATE_INDEX,
  SHARED_UNIFORMS, createLayerMaterial, applyMaterialParams, updateSharedTime,
} from './shaders.js';

const $ = (sel, root = document) => root.querySelector(sel);
const $$ = (sel, root = document) => [...root.querySelectorAll(sel)];
const clamp = THREE.MathUtils.clamp;
const PLATFORM_TOP = 0.22;

const CARRIERS = {
  ticket: {
    zh: '镭射票', en: 'Ticket', group: 'acg', hint: '1:3 镭射票 · 厚边倒角',
    ratio: 1 / 3, height: 4.62, depth: 0.048, radius: 0.12, kind: 'flat',
    icon: `<svg viewBox="0 0 32 32"><rect x="9" y="3" width="14" height="26" rx="2.4"/><path d="M12 8h8M12 24h8" stroke-dasharray="2 2"/><path d="M9 15h14"/></svg>`,
  },
  badge: {
    zh: '马口铁吧唧', en: 'Badge', group: 'acg', hint: '58mm 拱面 · 金属包边',
    ratio: 1, height: 3.12, depth: 0.13, radius: 1.56, kind: 'badge',
    icon: `<svg viewBox="0 0 32 32"><circle cx="16" cy="16" r="11"/><circle cx="16" cy="16" r="8.2" stroke-dasharray="1.5 2"/><path d="M8 23c2.5-1.5 5.2-2.2 8-2.2s5.5.7 8 2.2"/></svg>`,
  },
  poster: {
    zh: '色纸卡片', en: 'Shikishi', group: 'acg', hint: '3:4 竖版 · 烫金色纸',
    ratio: 3 / 4, height: 4.38, depth: 0.055, radius: 0.05, kind: 'flat',
    icon: `<svg viewBox="0 0 32 32"><rect x="6.5" y="3.5" width="19" height="25" rx="1.6"/><path d="M9.5 8h13M9.5 11.5h8"/><circle cx="16" cy="19" r="4.4"/></svg>`,
  },
  acrylic: {
    zh: '亚克力立牌', en: 'Acrylic', group: 'acg', hint: '3mm 透光切边 · 底座',
    ratio: 2 / 3, height: 4.24, depth: 0.18, radius: 0.09, kind: 'acrylic',
    icon: `<svg viewBox="0 0 32 32"><path d="M10 3.5h12v20H10z"/><path d="M7.5 23.5h17l1.5 5h-20z"/><path d="M13 7h6M13 10h4"/></svg>`,
  },
  poster_print: {
    zh: '商业海报', en: 'Print Poster', group: 'print', hint: '2:3 印刷海报 · 铜版/哑粉/棉纸 · 局部UV',
    ratio: 2 / 3, height: 4.72, depth: 0.022, radius: 0.015, kind: 'flat',
    icon: `<svg viewBox="0 0 32 32"><rect x="6" y="3" width="20" height="26" rx="1"/><path d="M9 8h14M9 12h9M9 24h14"/></svg>`,
  },
  folding_box: {
    zh: '包装折盒', en: 'Folding Box', group: 'packaging', hint: '3D 立体折盒 · 商业包装打样',
    ratio: 0.68, height: 3.85, depth: 1.25, radius: 0.035, kind: 'box',
    icon: `<svg viewBox="0 0 32 32"><path d="M6 10l10-5 10 5v12l-10 5-10-5z"/><path d="M6 10l10 5 10-5M16 15v12"/></svg>`,
  },
  gift_box: {
    zh: '精装礼盒', en: 'Gift Box', group: 'packaging', hint: '天地盖硬壳礼盒 · 烫金压纹',
    ratio: 1.18, height: 3.15, depth: 0.88, radius: 0.03, kind: 'giftbox',
    icon: `<svg viewBox="0 0 32 32"><rect x="4" y="9" width="24" height="16" rx="1.5"/><path d="M4 14h24M16 9v16"/></svg>`,
  },
  pouch: {
    zh: '自立包装袋', en: 'Stand Pouch', group: 'packaging', hint: '磨砂/铝箔自立袋 · 食品/日化包装',
    ratio: 0.66, height: 4.10, depth: 0.56, radius: 0.06, kind: 'pouch',
    icon: `<svg viewBox="0 0 32 32"><path d="M9 4h14l2 22c0 1.2-1.5 2-9 2s-9-.8-9-2L9 4z"/><path d="M8.5 9h15"/></svg>`,
  },
  bottle_label: {
    zh: '瓶身贴标', en: 'Bottle Label', group: 'packaging', hint: '磨砂圆柱瓶身 · 环绕标签印刷',
    ratio: 0.72, height: 4.25, depth: 1.48, radius: 0.74, kind: 'bottle',
    icon: `<svg viewBox="0 0 32 32"><path d="M13 4h6v4l3 4v15a2 2 0 0 1-2 2h-8a2 2 0 0 1-2-2V12l3-4z"/><rect x="10" y="14" width="12" height="9"/></svg>`,
  },
};

const LIGHTINGS = {
  studio: {
    zh: '商业柔光', en: 'STUDIO SOFTBOX', badge: 'STUDIO', accent: '#e2c275',
    note: '柔光箱主光 + 冷调辅光 + 背部轮廓光',
    exposure: 1.0, sceneEnv: 1.05,
    key: { pos: [3.8, 6.2, 6.0], color: '#fff3e1', intensity: 2.55 },
    fill: { pos: [-4.6, 2.2, 4.2], color: '#bcd4ff', intensity: 1.08 },
    rim: { pos: [0.4, 4.4, -5.8], color: '#ffffff', intensity: 2.7 },
    ambient: { color: '#8fa1bd', intensity: 0.24 },
    env: { sky: '#ccd8e9', horizon: '#677081', ground: '#0b0c11', intensity: 1.02 },
    bg: { top: '#1a1e27', horizon: '#0b0d13', bottom: '#040507', glow: '#3b4a6a' },
    floor: '#0a0c11', glow: '#44587e', pointBase: 0, sweep: 1.4,
    pointColor: '#fff4df', aura: '#6178a8', shadow: 0.62,
    swatch: 'radial-gradient(circle at 32% 26%, #fff9ec, #b8c6d8 38%, #596475 68%, #0b0d12 100%)',
  },
  daylight: {
    zh: '漫展日光', en: 'DAYLIGHT HALL', badge: 'DAYLIGHT', accent: '#cfbd92',
    note: '天光顶灯 + 大面积环境漫反射 + 轻微暖侧光',
    exposure: 0.96, sceneEnv: 1.35,
    key: { pos: [-1.2, 8.5, 5.5], color: '#fff7e8', intensity: 3.15 },
    fill: { pos: [5.0, 3.0, 3.6], color: '#d4e8ff', intensity: 1.55 },
    rim: { pos: [-4.0, 4.0, -3.5], color: '#ffffff', intensity: 1.8 },
    ambient: { color: '#c4d2df', intensity: 0.55 },
    env: { sky: '#e3f1ff', horizon: '#c7cfd4', ground: '#5a5852', intensity: 1.18 },
    bg: { top: '#9bb4c6', horizon: '#77858e', bottom: '#44433f', glow: '#e8dcc1' },
    floor: '#77746b', glow: '#e6dac1', pointBase: 0, sweep: 0.8,
    pointColor: '#fff4de', aura: '#c9d7e2', shadow: 0.38,
    swatch: 'radial-gradient(circle at 36% 28%, #ffffff, #d6e9f7 40%, #9fb2bd 72%, #5c5b55 100%)',
  },
  gallery: {
    zh: '暖金展柜', en: 'GALLERY SPOT', badge: 'GALLERY', accent: '#e6c079',
    note: '窄角暖金射灯 + 琥珀反射 + 深色展柜',
    exposure: 1.04, sceneEnv: 0.72,
    key: { pos: [2.8, 5.4, 4.6], color: '#ffd79b', intensity: 3.1 },
    fill: { pos: [-4.2, 1.6, 2.8], color: '#bd7434', intensity: 1.0 },
    rim: { pos: [0.6, 3.2, -4.8], color: '#ffe4b2', intensity: 2.9 },
    ambient: { color: '#6b4929', intensity: 0.22 },
    env: { sky: '#7a5a33', horizon: '#352211', ground: '#080503', intensity: 0.92 },
    bg: { top: '#171006', horizon: '#0b0805', bottom: '#030201', glow: '#7b5321' },
    floor: '#0a0704', glow: '#6e4a1e', pointBase: 0, sweep: 2.2,
    pointColor: '#ffd9a0', aura: '#8b5f27', shadow: 0.7,
    swatch: 'radial-gradient(circle at 34% 26%, #fff3cf, #e0a75e 36%, #6e4218 70%, #120b04 100%)',
  },
  cyber: {
    zh: '赛博霓虹', en: 'CYBER DUAL', badge: 'CYBER', accent: '#5de4ff',
    note: '青色主光 + 洋红辅光 + 紫罗兰背部轮廓光',
    exposure: 1.02, sceneEnv: 0.82,
    key: { pos: [-4.2, 3.4, 4.2], color: '#4fe6ff', intensity: 3.35 },
    fill: { pos: [4.6, 1.7, 3.4], color: '#ff3fbe', intensity: 2.55 },
    rim: { pos: [0.4, 4.2, -5.0], color: '#8e7bff', intensity: 3.1 },
    ambient: { color: '#243357', intensity: 0.34 },
    env: { sky: '#3b2c68', horizon: '#101b31', ground: '#02030a', intensity: 1.05 },
    bg: { top: '#050514', horizon: '#090a1e', bottom: '#010105', glow: '#26a4c9' },
    floor: '#04050b', glow: '#276a8d', pointBase: 0, sweep: 2.8,
    pointColor: '#bff8ff', aura: '#2a6f92', shadow: 0.72,
    swatch: 'linear-gradient(135deg, #49e7ff 0%, #1a2e68 45%, #ff3fbe 100%)',
  },
  macro: {
    zh: '暗室扫光', en: 'MACRO SWEEP', badge: 'MACRO', accent: '#efe4cf',
    note: '暗室检验：旋转点光源扫过卡面，观察微凸与星点闪灭',
    exposure: 0.98, sceneEnv: 0.35,
    key: { pos: [2.0, 3.4, 3.2], color: '#fff4e1', intensity: 0.32 },
    fill: { pos: [-3.4, 1.2, 2.2], color: '#9eb6d6', intensity: 0.12 },
    rim: { pos: [0.0, 2.6, -4.0], color: '#ffffff', intensity: 0.28 },
    ambient: { color: '#30323a', intensity: 0.06 },
    env: { sky: '#1d1e24', horizon: '#090a0d', ground: '#010102', intensity: 0.34 },
    bg: { top: '#030304', horizon: '#060608', bottom: '#010101', glow: '#1f2028' },
    floor: '#020203', glow: '#191b22', pointBase: 2.4, sweep: 8.2,
    pointColor: '#fff2d8', aura: '#31333e', shadow: 0.8,
    swatch: 'radial-gradient(circle at 38% 32%, #fff7e7, #a9a28f 28%, #26272d 64%, #030304 100%)',
  },
};

const PROCESS_COLORS = {
  'flash-card': '#e2e8f3',
  'laser-holo': 'conic-gradient(from 20deg, #ff7fbf, #ffe76b, #6ef0c8, #6cc6ff, #c28cff, #ff7fbf)',
  iridescent: 'conic-gradient(from 220deg, #ffb4df, #b8e9ff, #fff0a8, #c3b3ff, #ffb4df)',
  'star-glitter': 'radial-gradient(circle at 35% 30%, #ffffff, #c7d4e8 45%, #78869c)',
  shimmer: 'linear-gradient(135deg, #fff2e4, #d9bde4 45%, #b7f0ff)',
  'gold-foil': '#e2c275',
  natural: '#9a9daa',
};

const state = {
  manifest: null,
  layers: [],
  carrier: 'ticket',
  lighting: 'studio',
  autoOrbit: true,
  sweep: false,
  parallax: true,
  exposure: 1.05,
  envScale: 1,
  selectedLayerId: null,
  ready: false,
  importing: false,
};

let renderer, scene, camera, pmrem;
let lastFrameTime = 0;
let elapsedTime = 0;
let productGroup, bodyGroup, layerGroup, platformGroup;
let backdrop, floorMesh, auraSprite, contactShadow;
let actual = {};
let currentMetrics = null;
let currentLayerGeometry = null;
let accentMaterials = [];
let textureLoader;
let orbit;
let maskStudio;

const dom = {};

// ─────────────────────────────────────────────────────────────────────────────
// boot
// ─────────────────────────────────────────────────────────────────────────────
function boot() {
  cacheDom();
  if (!initScene()) return;
  bindUi();
  renderCarrierButtons();
  renderLightingButtons();
  applyEnvironment();
  requestAnimationFrame(animate);
  loadProject();
}

function cacheDom() {
  dom.stage = $('#stage');
  dom.canvas = $('#scene');
  dom.stageTitle = $('#stageTitle');
  dom.stageSub = $('#stageSub');
  dom.lightBadge = $('#lightBadge');
  dom.lbSwatch = $('#lbSwatch');
  dom.envNote = $('#envNote');
  dom.carrierGrid = $('#carrierGrid');
  dom.lightGrid = $('#lightGrid');
  dom.layerList = $('#layerList');
  dom.layerEmpty = $('#layerEmpty');
  dom.statusPill = $('#statusPill');
  dom.stageProgress = $('#stageProgress');
  dom.dropOverlay = $('#dropOverlay');
  dom.toastStack = $('#toastStack');
  dom.fileInput = $('#fileInput');
  dom.maskFileInput = $('#maskFileInput');
  dom.customMenu = $('#customMenu');
  dom.btnOrbit = $('#btnOrbit');
  dom.btnSweep = $('#btnSweep');
  dom.btnReset = $('#btnReset');
  dom.btnSnapshot = $('#btnSnapshot');
  dom.btnSave = $('#btnSave');
  dom.btnZoomIn = $('#btnZoomIn');
  dom.btnZoomOut = $('#btnZoomOut');
  dom.btnImport = $('#btnImport');
  dom.btnReloadDemo = $('#btnReloadDemo');
  dom.btnCollapse = $('#btnCollapse');
  dom.btnParallax = $('#btnParallax');
  dom.exposureRange = $('#exposureRange');
  dom.exposureOut = $('#exposureOut');
  dom.envRange = $('#envRange');
  dom.envOut = $('#envOut');
  dom.app = $('#app');
  dom.maskModal = $('#maskModal');
  dom.maskBackdrop = $('#maskBackdrop');
  dom.maskCanvas = $('#maskCanvas');
  dom.maskCanvasWrap = $('#maskCanvasWrap');
  dom.maskBrushPreview = $('#maskBrushPreview');
  dom.maskLayerName = $('#maskLayerName');
  dom.maskEmpty = $('#maskEmpty');
  dom.maskClose = $('#maskClose');
  dom.maskCancel = $('#maskCancel');
  dom.maskApply = $('#maskApply');
  dom.brushSize = $('#brushSize');
  dom.brushSizeOut = $('#brushSizeOut');
  dom.tolerance = $('#tolerance');
  dom.toleranceOut = $('#toleranceOut');
  dom.btnInvert = $('#btnInvert');
  dom.btnClearMask = $('#btnClearMask');
  dom.btnFillMask = $('#btnFillMask');
  dom.btnUndoMask = $('#btnUndoMask');
}

function initScene() {
  try {
    renderer = new THREE.WebGLRenderer({
      canvas: dom.canvas,
      antialias: true,
      alpha: false,
      preserveDrawingBuffer: true,
      powerPreference: 'high-performance',
    });
  } catch (err) {
    dom.stageProgress.innerHTML = '<span>当前浏览器不支持 WebGL2，无法启动 3D 工作台。</span>';
    console.warn('WebGL unavailable', err);
    return false;
  }
  renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
  renderer.outputColorSpace = THREE.SRGBColorSpace;
  renderer.toneMapping = THREE.ACESFilmicToneMapping;
  renderer.toneMappingExposure = 1.05;
  renderer.shadowMap.enabled = false;
  renderer.setClearColor(0x05060a, 1);

  scene = new THREE.Scene();
  camera = new THREE.PerspectiveCamera(32, 1, 0.05, 120);
  textureLoader = new THREE.TextureLoader();

  const room = new RoomEnvironment();
  pmrem = new THREE.PMREMGenerator(renderer);
  scene.environment = pmrem.fromScene(room, 0.035).texture;
  scene.environmentIntensity = 1.0;
  room.dispose();
  pmrem.dispose();

  setupLights();
  setupBackdrop();
  setupFloor();
  setupProductGroups();
  setupOrbit();
  setupMaskStudio();

  const ro = new ResizeObserver(resize);
  ro.observe(dom.stage);
  resize();
  return true;
}

function setupLights() {
  actual.hemi = new THREE.HemisphereLight(0x8fa1bd, 0x08090c, 1);
  scene.add(actual.hemi);

  actual.key = new THREE.DirectionalLight(0xfff3e1, 2.5);
  actual.fill = new THREE.DirectionalLight(0xbcd4ff, 1);
  actual.rim = new THREE.DirectionalLight(0xffffff, 2.5);
  actual.point = new THREE.PointLight(0xffffff, 0, 34, 2);
  for (const light of [actual.key, actual.fill, actual.rim]) {
    scene.add(light);
    scene.add(light.target);
  }
  scene.add(actual.point);
}

function setupBackdrop() {
  const uniforms = {
    uTop: { value: new THREE.Color('#1a1e27') },
    uHorizon: { value: new THREE.Color('#0b0d13') },
    uBottom: { value: new THREE.Color('#040507') },
    uGlow: { value: new THREE.Color('#3b4a6a') },
  };
  const material = new THREE.ShaderMaterial({
    uniforms,
    side: THREE.BackSide,
    depthWrite: false,
    vertexShader: /* glsl */`
      varying vec3 vDir;
      void main() {
        vDir = normalize(position);
        gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
      }
    `,
    fragmentShader: /* glsl */`
      varying vec3 vDir;
      uniform vec3 uTop;
      uniform vec3 uHorizon;
      uniform vec3 uBottom;
      uniform vec3 uGlow;
      void main() {
        float y = clamp(vDir.y * 0.5 + 0.5, 0.0, 1.0);
        vec3 col = mix(uBottom, uHorizon, smoothstep(0.02, 0.55, y));
        col = mix(col, uTop, smoothstep(0.52, 1.0, y));
        float horizon = exp(-pow((y - 0.53) / 0.075, 2.0));
        float side = smoothstep(-0.55, 0.95, vDir.x) * smoothstep(0.15, 0.8, y);
        col += uGlow * horizon * 0.20;
        col += uGlow * side * 0.055;
        float halo = exp(-pow((y - 0.60) / 0.20, 2.0)) * exp(-pow(vDir.x / 0.42, 2.0));
        col += uGlow * halo * 0.08;
        gl_FragColor = vec4(col, 1.0);
        #include <tonemapping_fragment>
        #include <colorspace_fragment>
      }
    `,
    toneMapped: true,
  });
  backdrop = new THREE.Mesh(new THREE.SphereGeometry(40, 48, 32), material);
  backdrop.frustumCulled = false;
  scene.add(backdrop);
}

function setupFloor() {
  const uniforms = {
    uFloor: { value: new THREE.Color('#0a0c11') },
    uGlow: { value: new THREE.Color('#44587e') },
    uHorizon: { value: new THREE.Color('#0b0d13') },
  };
  const material = new THREE.ShaderMaterial({
    uniforms,
    depthWrite: true,
    vertexShader: /* glsl */`
      varying vec3 vWorld;
      void main() {
        vec4 w = modelMatrix * vec4(position, 1.0);
        vWorld = w.xyz;
        gl_Position = projectionMatrix * viewMatrix * w;
      }
    `,
    fragmentShader: /* glsl */`
      varying vec3 vWorld;
      uniform vec3 uFloor;
      uniform vec3 uGlow;
      uniform vec3 uHorizon;
      void main() {
        float d = length(vWorld.xz);
        float radial = smoothstep(1.0, 14.0, d);
        vec3 col = mix(uFloor * 1.10, uFloor * 0.42, radial);
        col = mix(col, uHorizon, smoothstep(15.0, 32.0, d));
        float pool = exp(-d * d * 0.035);
        col += uGlow * pool * 0.10;
        float sweep = exp(-pow((d - 4.4) / 1.8, 2.0)) * 0.018;
        col += uGlow * sweep;
        gl_FragColor = vec4(col, 1.0);
        #include <tonemapping_fragment>
        #include <colorspace_fragment>
      }
    `,
    toneMapped: true,
  });
  floorMesh = new THREE.Mesh(new THREE.CircleGeometry(36, 96), material);
  floorMesh.rotation.x = -Math.PI / 2;
  scene.add(floorMesh);
}

function setupProductGroups() {
  productGroup = new THREE.Group();
  bodyGroup = new THREE.Group();
  layerGroup = new THREE.Group();
  platformGroup = new THREE.Group();
  productGroup.add(bodyGroup, layerGroup);
  scene.add(productGroup, platformGroup);

  const auraMat = new THREE.SpriteMaterial({
    map: radialTexture(),
    color: 0x6178a8,
    transparent: true,
    opacity: 0.22,
    blending: THREE.AdditiveBlending,
    depthWrite: false,
    depthTest: true,
  });
  auraSprite = new THREE.Sprite(auraMat);
  auraSprite.renderOrder = 0;
  productGroup.add(auraSprite);

  const shadowMat = new THREE.MeshBasicMaterial({
    map: contactShadowTexture(),
    color: 0x000000,
    transparent: true,
    opacity: 0.62,
    depthWrite: false,
    toneMapped: false,
  });
  contactShadow = new THREE.Mesh(new THREE.PlaneGeometry(1, 1), shadowMat);
  contactShadow.rotation.x = -Math.PI / 2;
  contactShadow.renderOrder = 2;
  scene.add(contactShadow);
}

function radialTexture() {
  const c = document.createElement('canvas');
  c.width = c.height = 256;
  const ctx = c.getContext('2d');
  const g = ctx.createRadialGradient(128, 128, 0, 128, 128, 128);
  g.addColorStop(0, 'rgba(255,255,255,0.82)');
  g.addColorStop(0.24, 'rgba(255,255,255,0.38)');
  g.addColorStop(0.55, 'rgba(255,255,255,0.10)');
  g.addColorStop(1, 'rgba(255,255,255,0)');
  ctx.fillStyle = g;
  ctx.fillRect(0, 0, 256, 256);
  const tex = new THREE.CanvasTexture(c);
  tex.colorSpace = THREE.SRGBColorSpace;
  return tex;
}

function contactShadowTexture() {
  const c = document.createElement('canvas');
  c.width = 512;
  c.height = 256;
  const ctx = c.getContext('2d');
  ctx.save();
  ctx.scale(1, 0.5);
  const g = ctx.createRadialGradient(256, 256, 0, 256, 256, 256);
  g.addColorStop(0, 'rgba(0,0,0,0.88)');
  g.addColorStop(0.35, 'rgba(0,0,0,0.45)');
  g.addColorStop(0.72, 'rgba(0,0,0,0.10)');
  g.addColorStop(1, 'rgba(0,0,0,0)');
  ctx.fillStyle = g;
  ctx.fillRect(0, 0, 512, 512);
  ctx.restore();
  const tex = new THREE.CanvasTexture(c);
  tex.colorSpace = THREE.NoColorSpace;
  return tex;
}

function resize() {
  if (!renderer) return;
  const rect = dom.stage.getBoundingClientRect();
  const w = Math.max(2, Math.floor(rect.width));
  const h = Math.max(2, Math.floor(rect.height));
  renderer.setSize(w, h, false);
  camera.aspect = w / h;
  camera.updateProjectionMatrix();
}

// ─────────────────────────────────────────────────────────────────────────────
// environment / lights
// ─────────────────────────────────────────────────────────────────────────────
function hexRgb(hex) {
  const h = hex.replace('#', '');
  return [parseInt(h.slice(0, 2), 16), parseInt(h.slice(2, 4), 16), parseInt(h.slice(4, 6), 16)];
}

function applyEnvironment() {
  if (!scene) return;
  const e = LIGHTINGS[state.lighting] || LIGHTINGS.studio;
  const centerY = productGroup ? productGroup.position.y : 2.5;

  SHARED_UNIFORMS.uKeyDir.value.set(...e.key.pos).normalize();
  SHARED_UNIFORMS.uKeyColor.value.set(e.key.color);
  SHARED_UNIFORMS.uKeyIntensity.value = e.key.intensity;
  SHARED_UNIFORMS.uFillDir.value.set(...e.fill.pos).normalize();
  SHARED_UNIFORMS.uFillColor.value.set(e.fill.color);
  SHARED_UNIFORMS.uFillIntensity.value = e.fill.intensity;
  SHARED_UNIFORMS.uRimDir.value.set(...e.rim.pos).normalize();
  SHARED_UNIFORMS.uRimColor.value.set(e.rim.color);
  SHARED_UNIFORMS.uRimIntensity.value = e.rim.intensity;
  SHARED_UNIFORMS.uEnvSky.value.set(e.env.sky);
  SHARED_UNIFORMS.uEnvHorizon.value.set(e.env.horizon);
  SHARED_UNIFORMS.uEnvGround.value.set(e.env.ground);
  SHARED_UNIFORMS.uEnvIntensity.value = e.env.intensity * state.envScale;
  SHARED_UNIFORMS.uAmbient.value.set(e.ambient.color).multiplyScalar(e.ambient.intensity);
  SHARED_UNIFORMS.uPointColor.value.set(e.pointColor);

  if (actual.key) {
    actual.key.color.set(e.key.color);
    actual.key.intensity = e.key.intensity * 0.52;
    actual.key.position.set(...e.key.pos);
    actual.fill.color.set(e.fill.color);
    actual.fill.intensity = e.fill.intensity * 0.42;
    actual.fill.position.set(...e.fill.pos);
    actual.rim.color.set(e.rim.color);
    actual.rim.intensity = e.rim.intensity * 0.58;
    actual.rim.position.set(...e.rim.pos);
    for (const light of [actual.key, actual.fill, actual.rim]) {
      light.target.position.set(0, centerY, 0);
      light.target.updateMatrixWorld();
    }
    actual.hemi.color.set(e.env.sky);
    actual.hemi.groundColor.set(e.env.ground);
    actual.hemi.intensity = 0.10 + e.ambient.intensity * 0.6;
    actual.point.color.set(e.pointColor);
  }
  scene.environmentIntensity = e.sceneEnv * state.envScale;
  renderer.toneMappingExposure = state.exposure * e.exposure;

  if (backdrop) {
    backdrop.material.uniforms.uTop.value.set(e.bg.top);
    backdrop.material.uniforms.uHorizon.value.set(e.bg.horizon);
    backdrop.material.uniforms.uBottom.value.set(e.bg.bottom);
    backdrop.material.uniforms.uGlow.value.set(e.bg.glow);
  }
  if (floorMesh) {
    floorMesh.material.uniforms.uFloor.value.set(e.floor);
    floorMesh.material.uniforms.uGlow.value.set(e.glow);
    floorMesh.material.uniforms.uHorizon.value.set(e.bg.horizon);
  }
  if (auraSprite) {
    auraSprite.material.color.set(e.aura);
    auraSprite.material.opacity = state.lighting === 'macro' ? 0.10 : 0.22;
  }
  if (contactShadow) contactShadow.material.opacity = e.shadow;

  for (const mat of accentMaterials) {
    if (!mat || !mat.color) continue;
    mat.color.set(e.accent);
    if (mat.emissive) mat.emissive.set(e.accent);
  }

  const [r, g, b] = hexRgb(e.accent);
  document.documentElement.style.setProperty('--accent', e.accent);
  document.documentElement.style.setProperty('--accent-rgb', `${r}, ${g}, ${b}`);
  dom.lbSwatch.style.background = e.swatch;
  const bEl = dom.lightBadge.querySelector('b');
  const emEl = dom.lightBadge.querySelector('em');
  if (bEl) bEl.textContent = e.badge;
  if (emEl) emEl.textContent = e.zh;
  dom.envNote.textContent = e.note;
  syncSweepButton();
}

function setLighting(id) {
  if (!LIGHTINGS[id]) return;
  state.lighting = id;
  state.sweep = id === 'macro';
  applyEnvironment();
  renderLightingButtons();
  updateStageText();
}

function syncSweepButton() {
  if (!dom.btnSweep) return;
  dom.btnSweep.classList.toggle('active', state.sweep);
  dom.btnSweep.title = state.sweep ? '关闭自动扫光' : '开启自动扫光';
}

function updateStageText() {
  if (!dom.stageTitle) return;
  const title = state.manifest?.title || state.title || 'Astral Voyage';
  dom.stageTitle.textContent = String(title).split('·')[0].trim();
  const env = LIGHTINGS[state.lighting];
  const carrier = CARRIERS[state.carrier];
  dom.stageSub.textContent =
    `${carrier.en.toUpperCase()} · ${state.layers.length} LAYERS · ${env.en}`;
}

// ─────────────────────────────────────────────────────────────────────────────
// orbit camera (self-contained, damped)
// ─────────────────────────────────────────────────────────────────────────────
function setupOrbit() {
  orbit = {
    target: new THREE.Vector3(0, 2.4, 0),
    goalTarget: new THREE.Vector3(0, 2.4, 0),
    theta: 0.14,
    goalTheta: 0.14,
    phi: 1.31,
    goalPhi: 1.31,
    radius: 12,
    goalRadius: 12,
    dragMode: null,
    lastX: 0,
    lastY: 0,
    pointers: new Map(),
    pinchStart: 0,
  };

  dom.canvas.addEventListener('contextmenu', (e) => e.preventDefault());
  dom.canvas.addEventListener('pointerdown', (e) => {
    if (e.button !== 0 && e.button !== 2 && e.button !== 1) return;
    dom.canvas.setPointerCapture?.(e.pointerId);
    orbit.pointers.set(e.pointerId, { x: e.clientX, y: e.clientY });
    if (orbit.pointers.size === 2) {
      const [a, b] = [...orbit.pointers.values()];
      orbit.pinchStart = Math.hypot(a.x - b.x, a.y - b.y);
      orbit.dragMode = null;
    } else {
      orbit.dragMode = e.button === 2 || e.button === 1 || e.shiftKey ? 'pan' : 'rotate';
      orbit.lastX = e.clientX;
      orbit.lastY = e.clientY;
      dom.canvas.classList.add('dragging');
    }
    e.preventDefault();
  });

  window.addEventListener('pointermove', (e) => {
    if (!orbit.pointers.has(e.pointerId)) return;
    orbit.pointers.set(e.pointerId, { x: e.clientX, y: e.clientY });

    if (orbit.pointers.size === 2) {
      const [a, b] = [...orbit.pointers.values()];
      const d = Math.hypot(a.x - b.x, a.y - b.y);
      if (orbit.pinchStart > 0) {
        orbit.goalRadius = clamp(orbit.goalRadius * (orbit.pinchStart / Math.max(1, d)), 3.4, 26);
      }
      orbit.pinchStart = d;
      return;
    }

    const dx = e.clientX - orbit.lastX;
    const dy = e.clientY - orbit.lastY;
    orbit.lastX = e.clientX;
    orbit.lastY = e.clientY;
    if (orbit.dragMode === 'rotate') {
      orbit.goalTheta -= dx * 0.0052;
      orbit.goalPhi = clamp(orbit.goalPhi - dy * 0.0042, 0.55, 1.62);
    } else if (orbit.dragMode === 'pan') {
      const right = new THREE.Vector3().setFromMatrixColumn(camera.matrix, 0);
      const up = new THREE.Vector3().setFromMatrixColumn(camera.matrix, 1);
      const scale = orbit.goalRadius * 0.00135;
      orbit.goalTarget.addScaledVector(right, -dx * scale);
      orbit.goalTarget.addScaledVector(up, dy * scale);
      orbit.goalTarget.x = clamp(orbit.goalTarget.x, -3.5, 3.5);
      orbit.goalTarget.y = clamp(orbit.goalTarget.y, 0.35, 6.5);
      orbit.goalTarget.z = clamp(orbit.goalTarget.z, -2.5, 2.5);
    }
  });

  const endPointer = (e) => {
    orbit.pointers.delete(e.pointerId);
    if (orbit.pointers.size === 0) {
      orbit.dragMode = null;
      dom.canvas.classList.remove('dragging');
    }
  };
  window.addEventListener('pointerup', endPointer);
  window.addEventListener('pointercancel', endPointer);

  dom.canvas.addEventListener('wheel', (e) => {
    e.preventDefault();
    const factor = Math.exp(e.deltaY * 0.0011);
    orbit.goalRadius = clamp(orbit.goalRadius * factor, 3.4, 26);
  }, { passive: false });

  dom.canvas.addEventListener('dblclick', () => resetView());
}

function updateOrbit(dt) {
  if (!orbit) return;
  if (state.autoOrbit && !orbit.dragMode && !maskStudio?.open) {
    orbit.goalTheta += dt * 0.17;
  }
  const k = 1 - Math.exp(-dt * 8.5);
  orbit.theta += (orbit.goalTheta - orbit.theta) * k;
  orbit.phi += (orbit.goalPhi - orbit.phi) * k;
  orbit.radius += (orbit.goalRadius - orbit.radius) * k;
  orbit.target.lerp(orbit.goalTarget, 1 - Math.exp(-dt * 9.5));

  const sinPhi = Math.sin(orbit.phi);
  camera.position.set(
    orbit.target.x + orbit.radius * sinPhi * Math.sin(orbit.theta),
    orbit.target.y + orbit.radius * Math.cos(orbit.phi),
    orbit.target.z + orbit.radius * sinPhi * Math.cos(orbit.theta),
  );
  camera.lookAt(orbit.target);
}

function fitView(instant = false) {
  if (!currentMetrics || !orbit) return;
  const m = currentMetrics;
  const fov = THREE.MathUtils.degToRad(camera.fov);
  const aspect = Math.max(0.5, camera.aspect || 1);
  const heightFit = (m.h * 0.5) / (Math.tan(fov / 2) * 0.715);
  const widthFit = (m.w * 0.5) / (Math.tan(fov / 2) * aspect * 0.70);
  const distance = Math.max(heightFit, widthFit, 5.2) * 1.02;
  orbit.goalRadius = distance;
  orbit.goalTheta = 0.14;
  orbit.goalPhi = 1.31;
  orbit.goalTarget.set(0, productGroup.position.y - m.h * 0.012, 0);
  if (instant) {
    orbit.radius = orbit.goalRadius;
    orbit.theta = orbit.goalTheta;
    orbit.phi = orbit.goalPhi;
    orbit.target.copy(orbit.goalTarget);
    updateOrbit(0.016);
  }
}

function resetView() {
  state.autoOrbit = false;
  dom.btnOrbit.classList.remove('active');
  fitView(false);
  toast('视角已复位');
}

function setView({ theta, phi, radius, targetY } = {}) {
  if (!orbit) return;
  if (theta !== undefined) { orbit.goalTheta = theta; orbit.theta = theta; }
  if (phi !== undefined) { orbit.goalPhi = phi; orbit.phi = phi; }
  if (radius !== undefined) { orbit.goalRadius = radius; orbit.radius = radius; }
  if (targetY !== undefined) {
    orbit.goalTarget.y = targetY;
    orbit.target.y = targetY;
  }
  updateOrbit(0.016);
}

// ─────────────────────────────────────────────────────────────────────────────
// carrier geometry
// ─────────────────────────────────────────────────────────────────────────────
function getMetrics(id) {
  const c = CARRIERS[id] || CARRIERS.ticket;
  const h = c.height;
  const w = c.kind === 'badge' ? h : h * c.ratio;
  return { ...c, w, h, artAspect: w / h };
}

function makeRoundedPlane(w, h, r, segments = 10) {
  const x = -w / 2;
  const y = -h / 2;
  const shape = new THREE.Shape();
  shape.moveTo(x + r, y);
  shape.lineTo(x + w - r, y);
  shape.quadraticCurveTo(x + w, y, x + w, y + r);
  shape.lineTo(x + w, y + h - r);
  shape.quadraticCurveTo(x + w, y + h, x + w - r, y + h);
  shape.lineTo(x + r, y + h);
  shape.quadraticCurveTo(x, y + h, x, y + h - r);
  shape.lineTo(x, y + r);
  shape.quadraticCurveTo(x, y, x + r, y);
  const geo = new THREE.ShapeGeometry(shape, segments);
  const pos = geo.attributes.position;
  const uv = geo.attributes.uv;
  for (let i = 0; i < pos.count; i++) {
    uv.setXY(i, (pos.getX(i) - x) / w, (pos.getY(i) - y) / h);
  }
  uv.needsUpdate = true;
  geo.computeVertexNormals();
  return geo;
}

function makeDomeDisc(radius, bulge, segments = 112) {
  const geo = new THREE.CircleGeometry(radius, segments);
  const pos = geo.attributes.position;
  for (let i = 0; i < pos.count; i++) {
    const px = pos.getX(i);
    const py = pos.getY(i);
    const rr = Math.min(1, (px * px + py * py) / (radius * radius));
    pos.setZ(i, bulge * (1 - rr));
  }
  pos.needsUpdate = true;
  geo.computeVertexNormals();
  return geo;
}

function roundedRectPath(w, h, r, clockwise = false) {
  const path = new THREE.Path();
  const x = -w / 2;
  const y = -h / 2;
  if (!clockwise) {
    path.moveTo(x + r, y);
    path.lineTo(x + w - r, y);
    path.quadraticCurveTo(x + w, y, x + w, y + r);
    path.lineTo(x + w, y + h - r);
    path.quadraticCurveTo(x + w, y + h, x + w - r, y + h);
    path.lineTo(x + r, y + h);
    path.quadraticCurveTo(x, y + h, x, y + h - r);
    path.lineTo(x, y + r);
    path.quadraticCurveTo(x, y, x + r, y);
  } else {
    path.moveTo(x + r, y);
    path.quadraticCurveTo(x, y, x, y + r);
    path.lineTo(x, y + h - r);
    path.quadraticCurveTo(x, y + h, x + r, y + h);
    path.lineTo(x + w - r, y + h);
    path.quadraticCurveTo(x + w, y + h, x + w, y + h - r);
    path.lineTo(x + w, y + r);
    path.quadraticCurveTo(x + w, y, x + w - r, y);
  }
  return path;
}

function makeRoundedFrameGeometry(w, h, r, border, segments = 10) {
  const shape = new THREE.Shape();
  shape.moveTo(-w / 2 + r, -h / 2);
  shape.lineTo(w / 2 - r, -h / 2);
  shape.quadraticCurveTo(w / 2, -h / 2, w / 2, -h / 2 + r);
  shape.lineTo(w / 2, h / 2 - r);
  shape.quadraticCurveTo(w / 2, h / 2, w / 2 - r, h / 2);
  shape.lineTo(-w / 2 + r, h / 2);
  shape.quadraticCurveTo(-w / 2, h / 2, -w / 2, h / 2 - r);
  shape.lineTo(-w / 2, -h / 2 + r);
  shape.quadraticCurveTo(-w / 2, -h / 2, -w / 2 + r, -h / 2);
  const iw = w - border * 2;
  const ih = h - border * 2;
  const ir = Math.max(0.008, r - border * 0.4);
  shape.holes.push(roundedRectPath(iw, ih, ir, true));
  const geo = new THREE.ShapeGeometry(shape, segments);
  geo.computeVertexNormals();
  return geo;
}

function clearGroup(group, disposeMaterials = true) {
  if (!group) return;
  for (const child of [...group.children]) {
    group.remove(child);
    child.traverse?.((node) => {
      if (node.geometry) node.geometry.dispose();
      if (disposeMaterials && node.material) {
        const mats = Array.isArray(node.material) ? node.material : [node.material];
        for (const mat of mats) mat.dispose?.();
      }
    });
  }
}

function rebuildCarrier(fit = true) {
  if (!productGroup) return;
  const m = getMetrics(state.carrier);
  currentMetrics = m;
  clearGroup(bodyGroup, true);
  clearGroup(platformGroup, true);
  clearGroup(layerGroup, false);
  accentMaterials = [];

  productGroup.position.y = PLATFORM_TOP + m.h / 2;
  buildBody(m);
  buildLayerMeshes(m);
  buildPlatform(m);
  updateAuraAndShadow(m);
  updateLayerTransforms();
  if (actual.key) {
    for (const light of [actual.key, actual.fill, actual.rim]) {
      light.target.position.set(0, productGroup.position.y, 0);
      light.target.updateMatrixWorld();
    }
  }
  applyEnvironment();
  updateStageText();
  if (fit) fitView(state.ready === false);
  renderCarrierButtons();
}

function buildBody(m) {
  if (m.kind === 'badge') {
    buildBadgeBody(m);
    return;
  }
  if (m.kind === 'acrylic') {
    buildAcrylicBody(m);
    return;
  }
  if (m.kind === 'box' || m.kind === 'giftbox') {
    buildBoxBody(m);
    return;
  }
  if (m.kind === 'pouch') {
    buildPouchBody(m);
    return;
  }
  if (m.kind === 'bottle') {
    buildBottleBody(m);
    return;
  }

  const isPoster = state.carrier === 'poster';
  const isTicket = state.carrier === 'ticket';
  const depth = m.depth;
  const rimMat = new THREE.MeshPhysicalMaterial({
    color: new THREE.Color('#c9a55e'),
    metalness: 0.96,
    roughness: 0.24,
    clearcoat: 0.55,
    clearcoatRoughness: 0.2,
    envMapIntensity: 1.35,
  });
  const rim = new THREE.Mesh(
    new RoundedBoxGeometry(m.w + 0.035, m.h + 0.035, depth * 0.74, 3, m.radius + 0.01),
    rimMat,
  );
  rim.position.z = -0.011;
  bodyGroup.add(rim);
  accentMaterials.push(rimMat);

  const paperMat = new THREE.MeshPhysicalMaterial({
    color: new THREE.Color(isTicket ? '#b78b43' : (isPoster ? '#d8d0c0' : '#d4cec2')),
    metalness: isTicket ? 0.78 : 0.08,
    roughness: isTicket ? 0.30 : (isPoster ? 0.46 : 0.42),
    clearcoat: isTicket ? 0.55 : 0.40,
    clearcoatRoughness: 0.22,
    envMapIntensity: isTicket ? 0.80 : 0.55,
  });
  const body = new THREE.Mesh(
    new RoundedBoxGeometry(m.w, m.h, depth, 4, m.radius),
    paperMat,
  );
  bodyGroup.add(body);

  const frameMat = new THREE.MeshPhysicalMaterial({
    color: new THREE.Color('#b58d48'),
    metalness: 0.96,
    roughness: 0.28,
    clearcoat: 0.35,
    envMapIntensity: 0.75,
  });
  accentMaterials.push(frameMat);
  const frame = new THREE.Mesh(
    makeRoundedFrameGeometry(m.w - 0.002, m.h - 0.002, m.radius, 0.022, 12),
    frameMat,
  );
  frame.position.z = depth / 2 + 0.004;
  bodyGroup.add(frame);

  const edge = new THREE.LineSegments(
    new THREE.EdgesGeometry(body.geometry, 28),
    new THREE.LineBasicMaterial({
      color: 0xf4ead2, transparent: true, opacity: isPoster ? 0.14 : 0.18, depthWrite: false,
    }),
  );
  bodyGroup.add(edge);
}

function buildBadgeBody(m) {
  const R = m.w / 2;
  const backMat = new THREE.MeshPhysicalMaterial({
    color: new THREE.Color('#c4ccd8'),
    metalness: 0.98,
    roughness: 0.26,
    clearcoat: 0.5,
    clearcoatRoughness: 0.2,
    envMapIntensity: 1.5,
  });
  const baseGeo = new THREE.CylinderGeometry(R * 0.985, R * 0.985, 0.12, 112, 1);
  baseGeo.rotateX(Math.PI / 2);
  const base = new THREE.Mesh(baseGeo, backMat);
  base.position.z = -0.075;
  bodyGroup.add(base);

  const rimMat = new THREE.MeshPhysicalMaterial({
    color: new THREE.Color('#e6d2a1'),
    metalness: 1.0,
    roughness: 0.18,
    clearcoat: 1.0,
    clearcoatRoughness: 0.12,
    envMapIntensity: 1.7,
  });
  const rim = new THREE.Mesh(new THREE.TorusGeometry(R + 0.002, 0.052, 20, 144), rimMat);
  rim.position.z = 0.018;
  bodyGroup.add(rim);
  accentMaterials.push(rimMat);

  const grooveMat = new THREE.MeshPhysicalMaterial({
    color: new THREE.Color('#8d96a5'),
    metalness: 1.0,
    roughness: 0.32,
  });
  const groove = new THREE.Mesh(new THREE.TorusGeometry(R * 0.952, 0.007, 10, 144), grooveMat);
  groove.position.z = 0.055;
  bodyGroup.add(groove);

  const inner = new THREE.Mesh(
    new THREE.CircleGeometry(R * 0.985, 112),
    new THREE.MeshStandardMaterial({
      color: new THREE.Color('#12151b'), metalness: 0.3, roughness: 0.48,
    }),
  );
  inner.position.z = -0.004;
  bodyGroup.add(inner);
}

function buildAcrylicBody(m) {
  const slabMat = new THREE.MeshPhysicalMaterial({
    color: new THREE.Color('#c3e8fa'),
    metalness: 0.0,
    roughness: 0.075,
    transparent: true,
    opacity: 0.20,
    clearcoat: 1.0,
    clearcoatRoughness: 0.04,
    envMapIntensity: 2.1,
    ior: 1.49,
    side: THREE.DoubleSide,
    depthWrite: false,
  });
  const slab = new THREE.Mesh(
    new RoundedBoxGeometry(m.w + 0.18, m.h + 0.10, 0.13, 4, 0.055),
    slabMat,
  );
  slab.position.z = -0.075;
  slab.renderOrder = 2;
  bodyGroup.add(slab);

  const baseMat = new THREE.MeshPhysicalMaterial({
    color: new THREE.Color('#171a21'),
    metalness: 0.72,
    roughness: 0.20,
    clearcoat: 1.0,
    clearcoatRoughness: 0.12,
    envMapIntensity: 1.2,
  });
  const base = new THREE.Mesh(
    new RoundedBoxGeometry(m.w * 0.58, 0.18, 0.66, 4, 0.045),
    baseMat,
  );
  base.position.set(0, -m.h / 2 + 0.09, 0.10);
  bodyGroup.add(base);

  const stripMat = new THREE.MeshBasicMaterial({
    color: new THREE.Color('#e2c275'),
    transparent: true,
    opacity: 0.72,
    blending: THREE.AdditiveBlending,
    depthWrite: false,
    toneMapped: false,
  });
  accentMaterials.push(stripMat);
  for (const sx of [-1, 1]) {
    const strip = new THREE.Mesh(
      new THREE.BoxGeometry(0.011, m.h * 0.965, 0.028),
      stripMat,
    );
    strip.position.set(sx * (m.w / 2 + 0.078), 0.005, -0.005);
    strip.renderOrder = 4;
    bodyGroup.add(strip);
  }
  const bottomStrip = new THREE.Mesh(
    new THREE.BoxGeometry(m.w + 0.15, 0.011, 0.028),
    stripMat,
  );
  bottomStrip.position.set(0, -m.h / 2 + 0.045, -0.005);
  bottomStrip.renderOrder = 4;
  bodyGroup.add(bottomStrip);

  const plaque = new THREE.Mesh(
    new THREE.BoxGeometry(m.w * 0.48, 0.012, 0.012),
    new THREE.MeshBasicMaterial({ color: 0xe2c275, transparent: true, opacity: 0.8, toneMapped: false }),
  );
  plaque.position.set(0, -m.h / 2 + 0.19, 0.435);
  bodyGroup.add(plaque);
  accentMaterials.push(plaque.material);
}

function buildBoxBody(m) {
  const isGift = m.kind === 'giftbox';
  const cardboardMat = new THREE.MeshPhysicalMaterial({
    color: new THREE.Color(isGift ? '#1e222d' : '#edeae2'),
    metalness: isGift ? 0.14 : 0.04,
    roughness: isGift ? 0.36 : 0.52,
    clearcoat: isGift ? 0.38 : 0.16,
    clearcoatRoughness: 0.28,
    envMapIntensity: 0.72,
  });
  const box = new THREE.Mesh(
    new RoundedBoxGeometry(m.w, m.h, m.depth, 4, m.radius),
    cardboardMat,
  );
  bodyGroup.add(box);

  if (isGift) {
    const lidMat = new THREE.MeshPhysicalMaterial({
      color: new THREE.Color('#272c3a'),
      metalness: 0.18,
      roughness: 0.30,
      clearcoat: 0.45,
      envMapIntensity: 0.85,
    });
    const lid = new THREE.Mesh(
      new RoundedBoxGeometry(m.w + 0.055, m.h + 0.055, m.depth * 0.34, 4, m.radius + 0.008),
      lidMat,
    );
    lid.position.z = m.depth * 0.34;
    bodyGroup.add(lid);
  }

  const edge = new THREE.LineSegments(
    new THREE.EdgesGeometry(box.geometry, 26),
    new THREE.LineBasicMaterial({
      color: isGift ? 0xe2c275 : 0xb5aea0, transparent: true, opacity: 0.22, depthWrite: false,
    }),
  );
  bodyGroup.add(edge);
}

function buildPouchBody(m) {
  const pouchMat = new THREE.MeshPhysicalMaterial({
    color: new THREE.Color('#e4e7ec'),
    metalness: 0.36,
    roughness: 0.34,
    clearcoat: 0.42,
    clearcoatRoughness: 0.24,
    envMapIntensity: 1.05,
  });
  const bodyGeo = new THREE.BoxGeometry(m.w, m.h, m.depth, 16, 20, 6);
  const pos = bodyGeo.attributes.position;
  for (let i = 0; i < pos.count; i++) {
    const x = pos.getX(i);
    const y = pos.getY(i);
    const z = pos.getZ(i);
    const yn = (y + m.h / 2) / m.h;
    const xn = Math.abs(x) / (m.w / 2);
    const pinchTop = yn > 0.84 ? 0.12 : (1 - Math.pow(yn, 1.5) * 0.65);
    const pinchEdge = Math.max(0.14, 1 - Math.pow(xn, 2.6) * 0.86);
    const bulge = Math.sin(Math.min(1, yn) * Math.PI) * 0.16;
    pos.setZ(i, z * pinchTop * pinchEdge + Math.sign(z) * bulge * pinchEdge);
  }
  bodyGeo.computeVertexNormals();
  const pouch = new THREE.Mesh(bodyGeo, pouchMat);
  bodyGroup.add(pouch);

  const sealMat = new THREE.MeshPhysicalMaterial({
    color: new THREE.Color('#cfd6e0'),
    metalness: 0.55,
    roughness: 0.28,
  });
  const seal = new THREE.Mesh(new THREE.BoxGeometry(m.w + 0.02, 0.26, 0.03), sealMat);
  seal.position.set(0, m.h / 2 - 0.13, 0);
  bodyGroup.add(seal);
}

function buildBottleBody(m) {
  const R = m.depth / 2;
  const glassMat = new THREE.MeshPhysicalMaterial({
    color: new THREE.Color('#e9eef5'),
    metalness: 0.06,
    roughness: 0.16,
    transmission: 0.35,
    transparent: true,
    opacity: 0.92,
    clearcoat: 1.0,
    clearcoatRoughness: 0.06,
    envMapIntensity: 1.4,
  });
  const cylH = m.h * 0.72;
  const cyl = new THREE.Mesh(new THREE.CylinderGeometry(R, R * 0.98, cylH, 72, 1), glassMat);
  cyl.position.y = -m.h * 0.14;
  bodyGroup.add(cyl);

  const shoulder = new THREE.Mesh(new THREE.CylinderGeometry(R * 0.38, R, m.h * 0.14, 72, 1), glassMat);
  shoulder.position.y = m.h * 0.29;
  bodyGroup.add(shoulder);

  const capMat = new THREE.MeshPhysicalMaterial({
    color: new THREE.Color('#1a1d24'),
    metalness: 0.72,
    roughness: 0.24,
    clearcoat: 0.65,
    envMapIntensity: 1.25,
  });
  const cap = new THREE.Mesh(new THREE.CylinderGeometry(R * 0.40, R * 0.40, m.h * 0.15, 64, 1), capMat);
  cap.position.y = m.h * 0.43;
  bodyGroup.add(cap);
}

function makeCurvedLabelGeometry(radius, height, arcAngle = Math.PI * 0.82) {
  const geo = new THREE.CylinderGeometry(radius, radius, height, 64, 1, true, -arcAngle / 2, arcAngle);
  return geo;
}

function buildLayerMeshes(m) {
  const flatInset = m.kind === 'box' || m.kind === 'giftbox' ? 0.035 : 0.022;
  const artW = m.kind === 'badge' ? m.w : m.kind === 'bottle' ? (m.depth * 0.5 * Math.PI * 0.82) : m.w - flatInset * 2;
  const artH = m.kind === 'badge' ? m.h : m.kind === 'bottle' ? (m.h * 0.52) : m.kind === 'pouch' ? (m.h * 0.76) : m.h - flatInset * 2;
  const targetAspect = m.kind === 'badge' ? 1 : artW / artH;
  let geo;
  if (m.kind === 'badge') {
    geo = makeDomeDisc(m.w * 0.492, 0.155, 128);
  } else if (m.kind === 'bottle') {
    geo = makeCurvedLabelGeometry(m.depth / 2 + 0.014, artH, Math.PI * 0.82);
  } else {
    geo = makeRoundedPlane(artW, artH, Math.max(0.015, Math.min(m.radius, 0.12) - flatInset * 0.3), 10);
  }
  currentLayerGeometry = geo;

  state.layers.forEach((layer) => {
    if (!layer.material) return;
    updateLayerUv(layer, targetAspect);
    const mesh = new THREE.Mesh(geo, layer.material);
    mesh.visible = layer.visible !== false;
    mesh.frustumCulled = false;
    mesh.userData.layerId = layer.id;
    if (m.kind === 'bottle') mesh.position.y = -m.h * 0.14;
    if (m.kind === 'pouch') mesh.position.y = -m.h * 0.04;
    layer.mesh = mesh;
    layerGroup.add(mesh);
  });
}

function updateLayerUv(layer, targetAspect) {
  const img = layer.texture?.image;
  if (!img || !layer.material) return;
  const sourceAspect = (img.width || 1) / (img.height || 1);
  let sx = 1, sy = 1, ox = 0, oy = 0;
  if (sourceAspect < targetAspect) {
    sy = sourceAspect / targetAspect;
    oy = (1 - sy) / 2;
  } else if (sourceAspect > targetAspect) {
    sx = targetAspect / sourceAspect;
    ox = (1 - sx) / 2;
  }
  applyMaterialParams(layer.material, {
    uvScale: new THREE.Vector2(sx, sy),
    uvOffset: new THREE.Vector2(ox, oy),
  });
}

function updateLayerTransforms() {
  if (!currentMetrics) return;
  const m = currentMetrics;
  if (m.kind === 'bottle') {
    const sorted = [...state.layers].sort((a, b) => (a.z - b.z) || (a.index - b.index));
    sorted.forEach((layer, i) => {
      if (!layer.mesh) return;
      const s = 1 + i * 0.003;
      layer.mesh.scale.set(s, 1, s);
      layer.mesh.position.z = 0;
      layer.mesh.renderOrder = 30 + i;
      layer.mesh.visible = layer.visible !== false;
    });
    return;
  }
  const base = m.kind === 'flat' || m.kind === 'box'
    ? m.depth / 2 + 0.009
    : m.kind === 'giftbox'
      ? m.depth * 0.51 + 0.012
      : m.kind === 'pouch'
        ? m.depth * 0.42 + 0.12
        : m.kind === 'badge' ? 0.032 : 0.006;
  const range = m.kind === 'badge' ? 0.052 : m.kind === 'acrylic' ? 0.06 : 0.095;
  const sorted = [...state.layers].sort((a, b) => (a.z - b.z) || (a.index - b.index));
  sorted.forEach((layer, i) => {
    if (!layer.mesh) return;
    const offset = state.parallax ? layer.z * range : i * 0.0015;
    layer.mesh.position.z = base + offset;
    layer.mesh.renderOrder = 30 + i;
    layer.mesh.visible = layer.visible !== false;
  });
}

function updateAuraAndShadow(m) {
  if (auraSprite) {
    auraSprite.position.set(0, 0, -0.55);
    auraSprite.scale.set(Math.max(4.4, m.w * 2.4), Math.max(4.8, m.h * 1.10), 1);
  }
  if (contactShadow) {
    contactShadow.position.set(0, PLATFORM_TOP + 0.006, 0.16);
    contactShadow.scale.set(Math.max(2.8, m.w * 1.18), Math.min(1.7, Math.max(0.55, m.w * 0.42)), 1);
  }
}

function buildPlatform(m) {
  const radius = Math.max(1.10, Math.min(2.08, m.w * 0.52 + 0.40));
  const baseMat = new THREE.MeshPhysicalMaterial({
    color: new THREE.Color('#030407'),
    metalness: 0.08,
    roughness: 0.58,
    clearcoat: 0.25,
    clearcoatRoughness: 0.30,
    envMapIntensity: 0.06,
  });
  const base = new THREE.Mesh(new THREE.CylinderGeometry(radius, radius * 0.975, PLATFORM_TOP, 96, 1), baseMat);
  base.position.y = PLATFORM_TOP / 2;
  platformGroup.add(base);

  const topMat = new THREE.MeshPhysicalMaterial({
    color: new THREE.Color('#080a0f'),
    metalness: 0.12,
    roughness: 0.40,
    clearcoat: 0.40,
    envMapIntensity: 0.07,
  });
  const top = new THREE.Mesh(new THREE.CircleGeometry(radius * 0.985, 96), topMat);
  top.rotation.x = -Math.PI / 2;
  top.position.y = PLATFORM_TOP + 0.001;
  platformGroup.add(top);

  const ringMat = new THREE.MeshPhysicalMaterial({
    color: new THREE.Color('#e2c275'),
    metalness: 1.0,
    roughness: 0.18,
    envMapIntensity: 1.8,
  });
  accentMaterials.push(ringMat);
  const ring = new THREE.Mesh(new THREE.TorusGeometry(radius * 0.972, 0.012, 10, 128), ringMat);
  ring.rotation.x = -Math.PI / 2;
  ring.position.y = PLATFORM_TOP + 0.016;
  platformGroup.add(ring);

  const haloMat = new THREE.MeshBasicMaterial({
    color: new THREE.Color('#e2c275'),
    transparent: true,
    opacity: 0.075,
    blending: THREE.AdditiveBlending,
    depthWrite: false,
    toneMapped: false,
  });
  accentMaterials.push(haloMat);
  const halo = new THREE.Mesh(new THREE.RingGeometry(radius * 0.99, radius * 1.10, 96), haloMat);
  halo.rotation.x = -Math.PI / 2;
  halo.position.y = PLATFORM_TOP + 0.003;
  platformGroup.add(halo);
}

// ─────────────────────────────────────────────────────────────────────────────
// project loading / textures
// ─────────────────────────────────────────────────────────────────────────────
function setStatus(text, busy = false) {
  if (!dom.statusPill) return;
  const span = dom.statusPill.querySelector('span');
  if (span) span.textContent = text;
  dom.statusPill.classList.toggle('busy', busy);
}

function toast(message, type = '') {
  const el = document.createElement('div');
  el.className = `toast ${type}`.trim();
  el.textContent = message;
  dom.toastStack.appendChild(el);
  setTimeout(() => {
    el.classList.add('out');
    setTimeout(() => el.remove(), 280);
  }, type === 'error' ? 5200 : 3400);
}

function escapeHtml(value) {
  return String(value ?? '').replace(/[&<>"']/g, (ch) => ({
    '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;',
  }[ch]));
}

function loadTexture(url, srgb = true) {
  return new Promise((resolve, reject) => {
    textureLoader.load(url, (tex) => {
      tex.colorSpace = srgb ? THREE.SRGBColorSpace : THREE.NoColorSpace;
      tex.wrapS = THREE.ClampToEdgeWrapping;
      tex.wrapT = THREE.ClampToEdgeWrapping;
      tex.minFilter = THREE.LinearMipmapLinearFilter;
      tex.magFilter = THREE.LinearFilter;
      tex.generateMipmaps = true;
      tex.anisotropy = Math.min(8, renderer.capabilities.getMaxAnisotropy());
      tex.needsUpdate = true;
      resolve(tex);
    }, undefined, () => reject(new Error(`纹理加载失败：${url}`)));
  });
}

function normalizeLayer(raw, index, texture, maskTexture) {
  const rawMat = String(raw.material || 'natural');
  const process = PROCESS_INDEX[rawMat] !== undefined ? rawMat : 'natural';
  const substrate = SUBSTRATE_INDEX[rawMat] !== undefined
    ? rawMat
    : (SUBSTRATE_INDEX[raw.substrate] !== undefined ? raw.substrate : 'matte-paper');
  const metal = METALS[raw.metal] ? raw.metal : 'champagne';
  const pattern = HOLO_PATTERNS.some((h) => h.id === raw.processOptions?.holoPattern)
    ? raw.processOptions.holoPattern
    : (HOLO_PATTERNS.some((h) => h.id === raw.holoPattern) ? raw.holoPattern : 'rainbow');
  return {
    id: raw.id || `layer-${index}-${Date.now()}`,
    index,
    name: raw.name || `Layer ${index + 1}`,
    nameZh: raw.nameZh || raw.name_zh || '',
    url: raw.url,
    thumb: raw.thumb || raw.url,
    texture,
    maskTexture,
    hasMask: !!maskTexture,
    maskPainted: false,
    maskDataURL: null,
    maskName: maskTexture ? '绑定的遮罩' : '',
    z: clamp(Number(raw.z ?? 0), 0, 1),
    process,
    substrate,
    holoPattern: pattern,
    metal,
    strength: clamp(Number(raw.strength ?? 0.7), 0, 1),
    metalness: clamp(Number(raw.metalness ?? 0.5), 0, 1),
    scale: clamp(Number(raw.scale ?? 1), 0.05, 4),
    relief: clamp(Number(raw.relief ?? 0.3), 0, 1),
    opacity: clamp(Number(raw.opacity ?? 1), 0, 1),
    visible: raw.visible !== false,
    open: false,
    material: null,
    mesh: null,
    objectUrl: null,
  };
}

function createMaterialForLayer(layer, i = 0) {
  layer.material = createLayerMaterial({
    map: layer.texture,
    mask: layer.maskTexture || undefined,
    hasMask: layer.hasMask,
    process: layer.process,
    substrate: layer.substrate,
    holoPattern: layer.holoPattern,
    metal: layer.metal,
    strength: layer.strength,
    metalness: layer.metalness,
    scale: layer.scale,
    relief: layer.relief,
    opacity: layer.opacity,
    seed: (i + 1) * 13.73 + layer.z * 7.1,
  });
  layer.material.name = `Layer:${layer.id}:${layer.process}`;
}

function disposeCurrentLayers() {
  for (const layer of state.layers) {
    layer.material?.dispose?.();
    layer.texture?.dispose?.();
    if (layer.maskTexture && layer.maskTexture !== layer.texture) layer.maskTexture.dispose?.();
    if (layer.objectUrl) URL.revokeObjectURL(layer.objectUrl);
  }
  state.layers = [];
  state.selectedLayerId = null;
}

function applyStudioEmbedMode() {
  const params = new URLSearchParams(window.location.search);
  if (params.get('embed') === '1') {
    document.documentElement.classList.add('studio-embed');
  }
  const theme = params.get('theme');
  if (theme === 'light' || theme === 'dark') {
    document.documentElement.setAttribute('data-theme', theme);
  }
}
applyStudioEmbedMode();

window.addEventListener('message', async (ev) => {
  const msg = ev.data;
  if (!msg || typeof msg !== 'object') return;
  if (msg.type === 'studio:setTheme' && (msg.theme === 'light' || msg.theme === 'dark')) {
    document.documentElement.setAttribute('data-theme', msg.theme);
  }
  if (msg.type === 'studio:setCarrier' && msg.carrier && CARRIERS[msg.carrier]) {
    setCarrier(msg.carrier);
  }
  if (msg.type === 'studio:loadImage' && msg.image) {
    await loadProject(msg.image, msg.carrier || state.carrier, msg.title || '');
  }
});

async function loadProject(overrideImage = '', overrideCarrier = '', overrideTitle = '') {
  setStatus('载入图层…', true);
  try {
    const params = new URLSearchParams(window.location.search);
    if (overrideImage) params.set('image', overrideImage);
    if (overrideCarrier) params.set('carrier', overrideCarrier);
    if (overrideTitle) params.set('title', overrideTitle);
    const q = params.toString();
    const url = q ? `/api/manifest?${q}` : '/api/manifest';
    const res = await fetch(url, { cache: 'no-store' });
    if (!res.ok) throw new Error(`manifest HTTP ${res.status}`);
    const data = await res.json();
    if (!data.ok || !Array.isArray(data.layers)) throw new Error('manifest 无有效图层');
    await adoptManifest(data);
  } catch (err) {
    console.warn('[material-viewer] load failed', err);
    dom.stageProgress.innerHTML = `<span>工程载入失败：${escapeHtml(err.message || '未知错误')}</span>`;
    setStatus('载入失败', false);
  }
}

async function adoptManifest(data) {
  disposeCurrentLayers();
  state.manifest = data;
  state.carrier = CARRIERS[data.carrier] ? data.carrier : 'ticket';
  const raws = data.layers;
  const loaded = [];
  for (let i = 0; i < raws.length; i++) {
    const raw = raws[i];
    const span = dom.stageProgress.querySelector('span');
    if (span) span.textContent = `正在载入图层 ${i + 1} / ${raws.length}…`;
    try {
      const texture = await loadTexture(raw.url, true);
      let maskTexture = null;
      if (raw.mask) {
        try { maskTexture = await loadTexture(raw.mask, false); } catch (e) { console.warn(e); }
      }
      loaded.push(normalizeLayer(raw, i, texture, maskTexture));
    } catch (err) {
      console.warn('[material-viewer] layer skipped', raw, err);
    }
  }
  if (!loaded.length) throw new Error('没有成功载入任何图层');

  loaded.forEach((layer, i) => createMaterialForLayer(layer, i));
  state.layers = loaded;
  rebuildCarrier(true);
  renderLayers();
  renderCarrierButtons();
  renderLightingButtons();
  updateStageText();
  await new Promise((resolve) => requestAnimationFrame(() => requestAnimationFrame(resolve)));
  try { renderer.compile(scene, camera); } catch (err) { console.warn(err); }
  renderer.render(scene, camera);
  markReady();
  if (loaded.length < raws.length) {
    toast(`有 ${raws.length - loaded.length} 个图层读取失败，已跳过`, 'error');
  }
}

function markReady() {
  state.ready = true;
  dom.stageProgress.classList.add('done');
  setStatus('WEBGL READY', false);
  document.title = `${state.manifest?.title || 'Material Lab'} · Artboard Material Lab`;
  window.__MATERIAL_VIEWER_READY__ = true;
  window.MATERIAL_VIEWER_READY = true;
}

// ─────────────────────────────────────────────────────────────────────────────
// UI rendering
// ─────────────────────────────────────────────────────────────────────────────
function renderCarrierButtons() {
  dom.carrierGrid.innerHTML = Object.entries(CARRIERS).map(([id, c]) => `
    <button class="carrier-btn ${state.carrier === id ? 'active' : ''}"
            data-carrier="${id}" type="button" title="${escapeHtml(c.hint)}"
            aria-pressed="${state.carrier === id}">
      <span class="carrier-icon">${c.icon}</span>
      <b>${escapeHtml(c.zh)}</b>
      <em>${escapeHtml(c.en)}</em>
    </button>
  `).join('');
}

function renderLightingButtons() {
  dom.lightGrid.innerHTML = Object.entries(LIGHTINGS).map(([id, e]) => `
    <button class="light-btn ${state.lighting === id ? 'active' : ''}"
            data-lighting="${id}" type="button" title="${escapeHtml(e.note)}"
            aria-pressed="${state.lighting === id}">
      <span class="light-orb" style="background:${e.swatch}"></span>
      <span><b>${escapeHtml(e.zh)}</b><em>${escapeHtml(e.en)}</em></span>
    </button>
  `).join('');
}

function processDef(id) {
  return PROCESSES.find((p) => p.id === id) || PROCESSES[PROCESSES.length - 1];
}

function substrateDef(id) {
  return SUBSTRATES.find((s) => s.id === id) || SUBSTRATES[0];
}

function fmt(value, type = 'pct') {
  if (type === 'scale') return `${Number(value).toFixed(2)}×`;
  if (type === 'z') return Number(value).toFixed(2);
  return `${Math.round(Number(value) * 100)}%`;
}

function rangeHtml(label, en, key, value, min, max, step, format = 'pct') {
  return `
    <label class="range-field">
      <span class="rf-top"><b>${label}</b><em>${en}</em><output>${fmt(value, format)}</output></span>
      <input type="range" data-param="${key}" min="${min}" max="${max}" step="${step}" value="${value}">
    </label>
  `;
}

function selectField(label, en, role, display) {
  return `
    <div class="mini-select-field">
      <label><b>${label}</b><em>${en}</em></label>
      <button class="mini-select" type="button" data-select="${role}">
        <span>${escapeHtml(display)}</span>
        <svg viewBox="0 0 12 12"><path d="M3 4.5l3 3 3-3"/></svg>
      </button>
    </div>
  `;
}

function layerHtml(layer, stackIndex) {
  const p = processDef(layer.process);
  const sp = substrateDef(layer.substrate);
  const dotStyle = PROCESS_COLORS[layer.process] || '#9a9daa';
  const isGradient = dotStyle.includes('gradient');
  const subParts = [p.zh];
  if (layer.process === 'gold-foil') subParts.push(METALS[layer.metal]?.zh || '香槟金');
  subParts.push(`Z ${layer.z.toFixed(2)}`);
  if (layer.hasMask) subParts.push('局部遮罩');

  return `
    <article class="layer-card ${layer.open ? 'open' : ''} ${layer.visible ? '' : 'hidden-layer'} ${state.selectedLayerId === layer.id ? 'selected' : ''}"
             data-layer-id="${escapeHtml(layer.id)}">
      <div class="layer-main">
        <button class="layer-eye ${layer.visible ? '' : 'off'}" type="button" data-action="visible"
                title="${layer.visible ? '隐藏图层' : '显示图层'}">
          ${layer.visible
            ? '<svg viewBox="0 0 24 24"><path d="M2.5 12s3.5-6.5 9.5-6.5S21.5 12 21.5 12 18 18.5 12 18.5 2.5 12 2.5 12z"/><circle cx="12" cy="12" r="2.8"/></svg>'
            : '<svg viewBox="0 0 24 24"><path d="M3 3l18 18M10.6 6.2A9.5 9.5 0 0 1 12 6c6 0 9.5 6 9.5 6a17 17 0 0 1-3.2 3.8M6.2 7.8C4 9.7 2.5 12 2.5 12S6 18 12 18c1.2 0 2.3-.2 3.3-.6"/></svg>'}
        </button>
        <button class="layer-thumb" type="button" data-action="mask" title="打开分区遮罩绘制器">
          <img src="${escapeHtml(layer.thumb || layer.url)}" alt="" loading="lazy">
        </button>
        <div class="layer-info">
          <div class="layer-name-row">
            <span class="layer-index">${String(stackIndex + 1).padStart(2, '0')}</span>
            <span class="layer-name" title="${escapeHtml(layer.name)}">${escapeHtml(layer.name)}</span>
            ${layer.hasMask ? '<span class="mask-chip">MASK</span>' : ''}
            <button class="layer-expand" type="button" data-action="expand" title="展开材质参数">
              <svg viewBox="0 0 16 16"><path d="M4 6l4 4 4-4"/></svg>
            </button>
          </div>
          <div class="layer-sub">${escapeHtml(subParts.join(' · '))}</div>
          <div class="layer-controls">
            <button class="select-btn" type="button" data-role="process" title="选择特种工艺">
              <i class="proc-dot" style="background:${dotStyle}"></i>
              <span>${escapeHtml(p.zh)}</span>
              <svg viewBox="0 0 12 12"><path d="M3 4.5l3 3 3-3"/></svg>
            </button>
            <div class="z-control" title="Z 轴景深">
              <span>Z</span>
              <input type="range" data-param="z" min="0" max="1" step="0.01" value="${layer.z}">
              <output>${layer.z.toFixed(2)}</output>
            </div>
          </div>
        </div>
      </div>
      <div class="layer-advanced">
        <div class="adv-grid">
          ${selectField('基底材质', 'Substrate', 'substrate', sp.zh)}
          ${layer.process === 'laser-holo'
            ? selectField('镭射纹样', 'Holo Pattern', 'holo', (HOLO_PATTERNS.find((h) => h.id === layer.holoPattern) || HOLO_PATTERNS[0]).zh)
            : layer.process === 'gold-foil'
              ? selectField('金属色', 'Metal', 'metal', (METALS[layer.metal] || METALS.champagne).zh)
              : ''}
        </div>
        ${rangeHtml('工艺强度', 'Strength', 'strength', layer.strength, 0, 1, 0.01)}
        ${rangeHtml('金属度', 'Metalness', 'metalness', layer.metalness, 0, 1, 0.01)}
        ${rangeHtml('纹理缩放', 'Texture Scale', 'scale', layer.scale, 0.3, 2.4, 0.01, 'scale')}
        ${rangeHtml('浮雕高度', 'Relief', 'relief', layer.relief, 0, 1, 0.01)}
        ${rangeHtml('不透明度', 'Opacity', 'opacity', layer.opacity, 0, 1, 0.01)}
        <div class="adv-row">
          <button class="mini-btn accent" type="button" data-action="mask">
            <svg viewBox="0 0 24 24"><path d="M4 20c1.8-5.8 6.3-10.2 12.2-11.8L20 12c-1.7 5.8-6.1 10.1-12 11.8z"/><path d="M14 6.5l3.5-3.5 3 3L17 9.5"/></svg>
            绘制遮罩
          </button>
          <button class="mini-btn" type="button" data-action="upload-mask">上传遮罩</button>
          ${layer.hasMask ? '<button class="mini-btn" type="button" data-action="clear-mask">解绑</button>' : ''}
          <span class="mask-state ${layer.hasMask ? 'on' : ''}">${layer.hasMask ? 'MASK ACTIVE' : 'NO MASK'}</span>
        </div>
        <div class="adv-row">
          <button class="mini-btn" type="button" data-action="duplicate">
            <svg viewBox="0 0 24 24"><rect x="8" y="8" width="12" height="12" rx="2"/><path d="M16 8V4H4v12h4"/></svg>
            复制图层
          </button>
          <button class="mini-btn danger" type="button" data-action="delete">删除</button>
        </div>
      </div>
    </article>
  `;
}

function renderLayers() {
  if (!state.layers.length) {
    dom.layerList.innerHTML = '';
    dom.layerEmpty.hidden = false;
    return;
  }
  dom.layerEmpty.hidden = true;
  const sorted = [...state.layers].sort((a, b) => (b.z - a.z) || (b.index - a.index));
  dom.layerList.innerHTML = sorted.map((layer, i) => layerHtml(layer, i)).join('');
}

// ─────────────────────────────────────────────────────────────────────────────
// UI events
// ─────────────────────────────────────────────────────────────────────────────
function bindUi() {
  dom.carrierGrid.addEventListener('click', (e) => {
    const btn = e.target.closest('[data-carrier]');
    if (!btn) return;
    setCarrier(btn.dataset.carrier);
  });
  dom.lightGrid.addEventListener('click', (e) => {
    const btn = e.target.closest('[data-lighting]');
    if (!btn) return;
    setLighting(btn.dataset.lighting);
  });

  dom.btnReset.addEventListener('click', resetView);
  dom.btnSweep.addEventListener('click', () => {
    state.sweep = !state.sweep;
    syncSweepButton();
    toast(state.sweep ? '自动扫光已开启' : '自动扫光已关闭');
  });
  dom.btnOrbit.addEventListener('click', () => {
    state.autoOrbit = !state.autoOrbit;
    dom.btnOrbit.classList.toggle('active', state.autoOrbit);
    toast(state.autoOrbit ? '自动巡航已开启' : '自动巡航已暂停');
  });
  dom.btnSnapshot.addEventListener('click', snapshotPng);
  dom.btnSave.addEventListener('click', savePreset);
  dom.btnZoomIn.addEventListener('click', () => {
    orbit.goalRadius = clamp(orbit.goalRadius * 0.88, 3.4, 26);
  });
  dom.btnZoomOut.addEventListener('click', () => {
    orbit.goalRadius = clamp(orbit.goalRadius * 1.14, 3.4, 26);
  });
  dom.btnCollapse.addEventListener('click', () => {
    dom.app.classList.toggle('panel-collapsed');
    requestAnimationFrame(resize);
  });
  dom.btnParallax.addEventListener('click', () => {
    state.parallax = !state.parallax;
    dom.btnParallax.classList.toggle('active', state.parallax);
    dom.btnParallax.setAttribute('aria-checked', String(state.parallax));
    updateLayerTransforms();
    toast(state.parallax ? '分层视差已开启' : '分层视差已关闭');
  });

  dom.btnImport.addEventListener('click', () => dom.fileInput.click());
  dom.btnReloadDemo.addEventListener('click', reloadDemo);

  dom.exposureRange.addEventListener('input', () => {
    state.exposure = Number(dom.exposureRange.value);
    dom.exposureOut.textContent = state.exposure.toFixed(2);
    renderer.toneMappingExposure = state.exposure * LIGHTINGS[state.lighting].exposure;
  });
  dom.envRange.addEventListener('input', () => {
    state.envScale = Number(dom.envRange.value);
    dom.envOut.textContent = `${Math.round(state.envScale * 100)}%`;
    SHARED_UNIFORMS.uEnvIntensity.value = LIGHTINGS[state.lighting].env.intensity * state.envScale;
    scene.environmentIntensity = LIGHTINGS[state.lighting].sceneEnv * state.envScale;
  });

  dom.fileInput.addEventListener('change', () => {
    if (dom.fileInput.files?.length) importFiles([...dom.fileInput.files]);
    dom.fileInput.value = '';
  });
  dom.maskFileInput.addEventListener('change', handleMaskFile);

  dom.layerList.addEventListener('click', onLayerClick);
  dom.layerList.addEventListener('input', onLayerInput);
  dom.layerList.addEventListener('change', onLayerInput);

  dom.customMenu.addEventListener('click', (e) => {
    const item = e.target.closest('[data-menu-id]');
    if (!item) return;
    const pick = dom.customMenu._pick;
    closeMenu();
    if (pick) pick(item.dataset.menuId);
  });
  document.addEventListener('pointerdown', (e) => {
    if (dom.customMenu.hidden) return;
    if (dom.customMenu.contains(e.target)) return;
    if (dom.customMenu._anchor?.contains(e.target)) return;
    closeMenu();
  }, true);
  window.addEventListener('scroll', () => closeMenu(), true);
  window.addEventListener('resize', () => closeMenu());
  document.addEventListener('keydown', (e) => {
    if (e.key === 'Escape') {
      closeMenu();
      if (maskStudio?.open) closeMaskStudio();
    }
  });

  bindDragDrop();

  dom.btnSave.disabled = false;
}

function onLayerClick(e) {
  const card = e.target.closest('.layer-card');
  if (!card) return;
  const layer = state.layers.find((l) => l.id === card.dataset.layerId);
  if (!layer) return;
  state.selectedLayerId = layer.id;

  if (e.target.closest('.layer-eye')) {
    layer.visible = !layer.visible;
    if (layer.mesh) layer.mesh.visible = layer.visible;
    renderLayers();
    return;
  }
  if (e.target.closest('[data-action="mask"]') || e.target.closest('.layer-thumb')) {
    openMaskStudio(layer);
    return;
  }
  if (e.target.closest('[data-action="expand"]')) {
    layer.open = !layer.open;
    renderLayers();
    return;
  }
  if (e.target.closest('[data-action="visible"]')) {
    layer.visible = !layer.visible;
    if (layer.mesh) layer.mesh.visible = layer.visible;
    renderLayers();
    return;
  }
  if (e.target.closest('[data-action="upload-mask"]')) {
    pendingMaskLayer = layer;
    dom.maskFileInput.value = '';
    dom.maskFileInput.click();
    return;
  }
  if (e.target.closest('[data-action="clear-mask"]')) {
    layer.hasMask = false;
    layer.maskTexture = null;
    layer.maskPainted = false;
    layer.maskDataURL = null;
    if (layer.material) {
      layer.material.uniforms.uHasMask.value = 0;
    }
    renderLayers();
    toast('已解绑该图层的遮罩');
    return;
  }
  if (e.target.closest('[data-action="duplicate"]')) {
    duplicateLayer(layer);
    return;
  }
  if (e.target.closest('[data-action="delete"]')) {
    deleteLayer(layer);
    return;
  }
  if (e.target.closest('[data-role="process"]')) {
    openProcessMenu(e.target.closest('[data-role="process"]'), layer);
    return;
  }
  if (e.target.closest('[data-select="substrate"]')) {
    openOptionMenu(e.target.closest('[data-select="substrate"]'), SUBSTRATES.map((s) => ({
      id: s.id, zh: s.zh, en: s.en,
    })), layer.substrate, (id) => {
      layer.substrate = id;
      applyMaterialParams(layer.material, { substrate: id });
      renderLayers();
    });
    return;
  }
  if (e.target.closest('[data-select="holo"]')) {
    openOptionMenu(e.target.closest('[data-select="holo"]'), HOLO_PATTERNS.map((h) => ({
      id: h.id, zh: h.zh, en: h.en,
    })), layer.holoPattern, (id) => {
      layer.holoPattern = id;
      applyMaterialParams(layer.material, { holoPattern: id });
      renderLayers();
    });
    return;
  }
  if (e.target.closest('[data-select="metal"]')) {
    openOptionMenu(e.target.closest('[data-select="metal"]'), Object.entries(METALS).map(([id, m]) => ({
      id, zh: m.zh, en: m.en, swatch: m.hex,
    })), layer.metal, (id) => {
      layer.metal = id;
      applyMaterialParams(layer.material, { metal: id });
      renderLayers();
    });
    return;
  }
  if (e.target.closest('input, button')) return;

  // Clicking the row body selects and toggles its advanced controls.
  layer.open = !layer.open;
  renderLayers();
}

function onLayerInput(e) {
  const input = e.target.closest('input[type="range"][data-param]');
  if (!input) return;
  const card = input.closest('.layer-card');
  const layer = state.layers.find((l) => l.id === card?.dataset.layerId);
  if (!layer) return;
  const key = input.dataset.param;
  const value = Number(input.value);
  const out = input.closest('.range-field, .z-control')?.querySelector('output');
  if (key === 'z') {
    layer.z = clamp(value, 0, 1);
    if (out) out.textContent = layer.z.toFixed(2);
    updateLayerTransforms();
  } else if (key === 'scale') {
    layer.scale = clamp(value, 0.3, 2.4);
    if (out) out.textContent = fmt(layer.scale, 'scale');
    applyMaterialParams(layer.material, { scale: layer.scale });
  } else {
    layer[key] = clamp(value, 0, 1);
    if (out) out.textContent = fmt(layer[key], 'pct');
    applyMaterialParams(layer.material, { [key]: layer[key] });
  }
}

function openProcessMenu(anchor, layer) {
  openMenu(anchor, PROCESSES.map((p) => ({
    id: p.id, zh: p.zh, en: p.en, hint: p.hint,
  })), layer.process, (id) => {
    layer.process = id;
    layer.material.name = `Layer:${layer.id}:${id}`;
    applyMaterialParams(layer.material, { process: id });
    renderLayers();
  });
}

function openOptionMenu(anchor, items, activeId, onPick) {
  openMenu(anchor, items, activeId, (id) => {
    onPick(id);
  });
}

function openMenu(anchor, items, activeId, onPick) {
  closeMenu();
  dom.customMenu.innerHTML = items.map((item) => `
    <button class="menu-item ${item.id === activeId ? 'active' : ''}" type="button" data-menu-id="${escapeHtml(item.id)}">
      <span class="menu-check">✓</span>
      ${item.swatch ? `<i class="proc-dot" style="width:8px;height:8px;border-radius:50%;margin-top:3px;background:${item.swatch};box-shadow:0 0 6px ${item.swatch}55"></i>` : ''}
      <span class="menu-copy"><b>${escapeHtml(item.zh)}</b><em>${escapeHtml(item.en)}${item.hint ? ' · ' + escapeHtml(item.hint) : ''}</em></span>
    </button>
  `).join('');
  dom.customMenu._pick = onPick;
  dom.customMenu._anchor = anchor;
  dom.customMenu.hidden = false;
  const rect = anchor.getBoundingClientRect();
  const menuRect = dom.customMenu.getBoundingClientRect();
  let left = rect.left;
  let top = rect.bottom + 6;
  if (left + menuRect.width > window.innerWidth - 12) left = window.innerWidth - menuRect.width - 12;
  if (top + menuRect.height > window.innerHeight - 12) top = rect.top - menuRect.height - 6;
  dom.customMenu.style.left = `${Math.max(10, left)}px`;
  dom.customMenu.style.top = `${Math.max(10, top)}px`;
}

function closeMenu() {
  if (!dom.customMenu) return;
  dom.customMenu.hidden = true;
  dom.customMenu._pick = null;
  dom.customMenu._anchor = null;
}

function duplicateLayer(layer) {
  const copy = {
    ...layer,
    id: `${layer.id}-copy-${Date.now().toString(36)}`,
    name: `${layer.name} Copy`,
    index: Math.max(0, ...state.layers.map((l) => l.index)) + 1,
    z: clamp(layer.z + 0.045, 0, 1),
    open: false,
    mesh: null,
    material: null,
    maskPainted: false,
  };
  createMaterialForLayer(copy, copy.index);
  state.layers.push(copy);
  clearGroup(layerGroup, false);
  buildLayerMeshes(currentMetrics);
  updateLayerTransforms();
  renderLayers();
  toast('图层已复制，可为其绑定另一套分区遮罩');
}

function deleteLayer(layer) {
  const idx = state.layers.findIndex((l) => l.id === layer.id);
  if (idx < 0) return;
  state.layers.splice(idx, 1);
  layer.material?.dispose?.();
  clearGroup(layerGroup, false);
  buildLayerMeshes(currentMetrics);
  updateLayerTransforms();
  if (state.selectedLayerId === layer.id) state.selectedLayerId = null;
  renderLayers();
  updateStageText();
  toast(`已删除图层「${layer.name}」`);
}

// ─────────────────────────────────────────────────────────────────────────────
// import / drag-drop
// ─────────────────────────────────────────────────────────────────────────────
let pendingMaskLayer = null;
let dragDepth = 0;

function bindDragDrop() {
  const stage = dom.stage;
  ['dragenter', 'dragover'].forEach((evt) => {
    stage.addEventListener(evt, (e) => {
      if (!e.dataTransfer?.types?.includes('Files')) return;
      e.preventDefault();
      if (evt === 'dragenter') dragDepth++;
      dom.dropOverlay.classList.add('show');
    });
  });
  stage.addEventListener('dragleave', (e) => {
    dragDepth = Math.max(0, dragDepth - 1);
    if (dragDepth === 0) dom.dropOverlay.classList.remove('show');
  });
  stage.addEventListener('drop', (e) => {
    e.preventDefault();
    dragDepth = 0;
    dom.dropOverlay.classList.remove('show');
    const files = [...(e.dataTransfer?.files || [])];
    if (files.length) importFiles(files);
  });
  window.addEventListener('dragover', (e) => {
    if (e.dataTransfer?.types?.includes('Files')) e.preventDefault();
  });
  window.addEventListener('drop', (e) => {
    if (e.dataTransfer?.types?.includes('Files')) e.preventDefault();
  });
}

function loadImage(url) {
  return new Promise((resolve, reject) => {
    const img = new Image();
    img.onload = () => resolve(img);
    img.onerror = () => reject(new Error('图片解码失败'));
    img.src = url;
  });
}

function inferProcess(name, count) {
  const s = name.toLowerCase();
  if (/spark|glitter|star|dust/.test(s)) return 'star-glitter';
  if (/holo|laser|rainbow/.test(s)) return 'laser-holo';
  if (/foil|gold|frame|border|title/.test(s)) return 'gold-foil';
  if (/hero|char|主体|人物/.test(s)) return 'shimmer';
  if (/irid|pearl/.test(s)) return 'iridescent';
  return count === 1 ? 'natural' : 'natural';
}

async function importFiles(files) {
  const imgs = files.filter((f) => f.type.startsWith('image/'));
  if (!imgs.length) {
    toast('请拖入 PNG / JPG / WebP 图层文件', 'error');
    return;
  }
  if (state.importing) return;
  state.importing = true;
  setStatus('IMPORTING…', true);
  try {
    const items = [];
    for (const file of imgs) {
      const url = URL.createObjectURL(file);
      const img = await loadImage(url);
      const tex = new THREE.Texture(img);
      tex.colorSpace = THREE.SRGBColorSpace;
      tex.wrapS = THREE.ClampToEdgeWrapping;
      tex.wrapT = THREE.ClampToEdgeWrapping;
      tex.minFilter = THREE.LinearMipmapLinearFilter;
      tex.magFilter = THREE.LinearFilter;
      tex.generateMipmaps = true;
      tex.anisotropy = Math.min(8, renderer.capabilities.getMaxAnisotropy());
      tex.needsUpdate = true;
      items.push({ file, url, img, tex });
    }
    items.sort((a, b) => a.file.name.localeCompare(b.file.name, 'zh-Hans-CN'));

    if (items.length === 1) {
      const aspect = items[0].img.width / items[0].img.height;
      if (aspect < 0.48) state.carrier = 'ticket';
      else state.carrier = 'poster';
    }

    disposeCurrentLayers();
    const newLayers = items.map((item, i) => {
      const base = {
        id: `import-${Date.now().toString(36)}-${i}`,
        index: i,
        name: item.file.name.replace(/\.[^.]+$/, ''),
        nameZh: '',
        url: item.url,
        thumb: item.url,
        texture: item.tex,
        maskTexture: null,
        hasMask: false,
        maskPainted: false,
        maskDataURL: null,
        maskName: '',
        z: items.length === 1 ? 0.55 : i / Math.max(1, items.length - 1),
        process: inferProcess(item.file.name, items.length),
        substrate: 'matte-paper',
        holoPattern: 'rainbow',
        metal: 'champagne',
        strength: 0.72,
        metalness: 0.35,
        scale: 1,
        relief: 0.3,
        opacity: 1,
        visible: true,
        open: false,
        material: null,
        mesh: null,
        objectUrl: item.url,
      };
      return base;
    });
    newLayers.forEach((layer, i) => createMaterialForLayer(layer, i));
    state.layers = newLayers;
    state.manifest = {
      ...(state.manifest || {}),
      title: items.length === 1
        ? items[0].file.name.replace(/\.[^.]+$/, '')
        : `${items.length} Layer Import`,
      carrier: state.carrier,
      layers: [],
    };
    rebuildCarrier(true);
    renderLayers();
    updateStageText();
    setStatus('WEBGL READY', false);
    toast(items.length === 1
      ? `已载入完整印面：${items[0].file.name}`
      : `已载入 ${items.length} 个透明图层`);
  } catch (err) {
    console.warn('[material-viewer] import failed', err);
    toast(`导入失败：${err.message || err}`, 'error');
    setStatus('IMPORT FAILED', false);
  } finally {
    state.importing = false;
  }
}

async function reloadDemo() {
  if (state.importing) return;
  state.importing = true;
  setStatus('RELOADING DEMO…', true);
  try {
    dom.stageProgress.classList.remove('done');
    const res = await fetch('/api/manifest', { cache: 'no-store' });
    const data = await res.json();
    await adoptManifest(data);
    state.lighting = 'studio';
    state.sweep = false;
    state.autoOrbit = true;
    dom.btnOrbit.classList.add('active');
    applyEnvironment();
    renderLightingButtons();
    toast('已恢复内置 Demo 工程');
  } catch (err) {
    console.warn(err);
    toast('Demo 重载失败', 'error');
  } finally {
    state.importing = false;
  }
}

async function handleMaskFile() {
  const file = dom.maskFileInput.files?.[0];
  dom.maskFileInput.value = '';
  if (!file || !pendingMaskLayer) return;
  const layer = pendingMaskLayer;
  pendingMaskLayer = null;
  try {
    const url = URL.createObjectURL(file);
    const img = await loadImage(url);
    const tex = new THREE.Texture(img);
    tex.colorSpace = THREE.NoColorSpace;
    tex.wrapS = tex.wrapT = THREE.ClampToEdgeWrapping;
    tex.minFilter = THREE.LinearMipmapLinearFilter;
    tex.magFilter = THREE.LinearFilter;
    tex.generateMipmaps = true;
    tex.anisotropy = Math.min(8, renderer.capabilities.getMaxAnisotropy());
    tex.needsUpdate = true;
    URL.revokeObjectURL(url);
    layer.maskTexture = tex;
    layer.hasMask = true;
    layer.maskPainted = false;
    layer.maskDataURL = null;
    layer.maskName = file.name;
    if (layer.material) {
      layer.material.uniforms.uMask.value = tex;
      layer.material.uniforms.uHasMask.value = 1;
    }
    renderLayers();
    toast(`已绑定遮罩：${file.name}`);
  } catch (err) {
    console.warn(err);
    toast('遮罩图片读取失败', 'error');
  }
}

// ─────────────────────────────────────────────────────────────────────────────
// carrier / capture / preset
// ─────────────────────────────────────────────────────────────────────────────
function setCarrier(id) {
  if (!CARRIERS[id] || state.carrier === id) return;
  state.carrier = id;
  rebuildCarrier(true);
}

async function snapshotPng() {
  try {
    renderer.render(scene, camera);
    const data = renderer.domElement.toDataURL('image/png');
    const stamp = new Date().toISOString().replace(/[:.]/g, '-').slice(0, 19);
    triggerDownload(data, `artboard-material-${state.carrier}-${state.lighting}-${stamp}.png`);
    toast('已导出当前 3D 预览 PNG');
  } catch (err) {
    console.warn(err);
    toast('快照导出失败', 'error');
  }
}

function presetPayload() {
  const title = state.manifest?.title || 'Untitled project';
  return {
    format: 'artboard-material-preset',
    version: '2.2.7',
    name: `${title} · ${CARRIERS[state.carrier].en} · ${LIGHTINGS[state.lighting].badge}`,
    title,
    carrier: state.carrier,
    lighting: state.lighting,
    exposure: state.exposure,
    envScale: state.envScale,
    parallax: state.parallax,
    autoOrbit: state.autoOrbit,
    sweep: state.sweep,
    camera: {
      theta: orbit?.theta,
      phi: orbit?.phi,
      radius: orbit?.radius,
      target: orbit ? orbit.target.toArray() : null,
    },
    layers: state.layers.map((l) => ({
      id: l.id,
      name: l.name,
      nameZh: l.nameZh,
      url: l.url,
      z: l.z,
      process: l.process,
      substrate: l.substrate,
      holoPattern: l.holoPattern,
      metal: l.metal,
      strength: l.strength,
      metalness: l.metalness,
      scale: l.scale,
      relief: l.relief,
      opacity: l.opacity,
      visible: l.visible,
      hasMask: l.hasMask,
      maskName: l.maskName || '',
      maskData: l.maskPainted ? l.maskDataURL : undefined,
    })),
  };
}

async function savePreset() {
  const payload = presetPayload();
  dom.btnSave.disabled = true;
  setStatus('SAVING PRESET…', true);
  try {
    const res = await fetch('/api/save-preset', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    });
    const data = await res.json().catch(() => ({}));
    if (!res.ok || !data.ok) throw new Error(data.error || `HTTP ${res.status}`);
    toast(`预设已保存：${data.rel || data.path}`);
    setStatus('PRESET SAVED', false);
    setTimeout(() => { if (!state.importing) setStatus('WEBGL READY', false); }, 1900);
  } catch (err) {
    console.warn(err);
    const blob = new Blob([JSON.stringify(payload, null, 2)], { type: 'application/json' });
    const url = URL.createObjectURL(blob);
    triggerDownload(url, `artboard-material-preset-${Date.now()}.json`);
    setTimeout(() => URL.revokeObjectURL(url), 2000);
    toast('服务端保存失败，已改为本地下载 JSON', 'error');
    setStatus('WEBGL READY', false);
  } finally {
    dom.btnSave.disabled = false;
  }
}

function triggerDownload(url, filename) {
  const a = document.createElement('a');
  a.href = url;
  a.download = filename;
  a.rel = 'noopener';
  document.body.appendChild(a);
  a.click();
  a.remove();
}

// ─────────────────────────────────────────────────────────────────────────────
// Region Mask Studio
// ─────────────────────────────────────────────────────────────────────────────
function setupMaskStudio() {
  const display = dom.maskCanvas;
  if (!display) return;
  const maskDataCanvas = document.createElement('canvas');
  const sourceCanvas = document.createElement('canvas');

  maskStudio = {
    open: false,
    layer: null,
    tool: 'brush',
    mode: 'paint',
    size: Number(dom.brushSize?.value || 46),
    tolerance: Number(dom.tolerance?.value || 34),
    display,
    displayCtx: display.getContext('2d'),
    maskCanvas: maskDataCanvas,
    maskCtx: maskDataCanvas.getContext('2d', { willReadFrequently: true }),
    sourceCanvas,
    sourceCtx: sourceCanvas.getContext('2d', { willReadFrequently: true }),
    sourceData: null,
    w: 0,
    h: 0,
    drawing: false,
    start: null,
    last: null,
    rect: null,
    undo: [],
  };

  dom.maskClose.addEventListener('click', closeMaskStudio);
  dom.maskCancel.addEventListener('click', closeMaskStudio);
  dom.maskBackdrop.addEventListener('click', closeMaskStudio);
  dom.maskApply.addEventListener('click', applyMaskStudio);

  $$('.mask-tool', dom.maskModal).forEach((btn) => {
    btn.addEventListener('click', () => {
      maskStudio.tool = btn.dataset.tool;
      $$('.mask-tool', dom.maskModal).forEach((b) => b.classList.toggle('active', b === btn));
      display.style.cursor = maskStudio.tool === 'brush' ? 'none' : 'crosshair';
      updateMaskPreviewVisibility();
    });
  });
  $$('.seg', dom.maskModal).forEach((btn) => {
    btn.addEventListener('click', () => {
      maskStudio.mode = btn.dataset.mode;
      $$('.seg', dom.maskModal).forEach((b) => b.classList.toggle('active', b === btn));
      const erase = maskStudio.mode === 'erase';
      dom.maskBrushPreview.style.borderColor = erase ? 'rgba(255,150,150,.95)' : 'rgba(255,255,255,.9)';
      dom.maskBrushPreview.style.background = erase ? 'rgba(255,100,100,.10)' : 'rgba(255,255,255,.08)';
    });
  });

  dom.brushSize.addEventListener('input', () => {
    maskStudio.size = Number(dom.brushSize.value);
    dom.brushSizeOut.textContent = `${maskStudio.size} px`;
    dom.maskBrushPreview.style.width = `${maskStudio.size}px`;
    dom.maskBrushPreview.style.height = `${maskStudio.size}px`;
  });
  dom.tolerance.addEventListener('input', () => {
    maskStudio.tolerance = Number(dom.tolerance.value);
    dom.toleranceOut.textContent = String(maskStudio.tolerance);
  });
  dom.btnInvert.addEventListener('click', invertMask);
  dom.btnClearMask.addEventListener('click', () => fillMask(false));
  dom.btnFillMask.addEventListener('click', () => fillMask(true));
  dom.btnUndoMask.addEventListener('click', undoMask);

  display.addEventListener('pointerenter', () => updateMaskPreviewVisibility());
  display.addEventListener('pointerleave', () => {
    if (!maskStudio.drawing) dom.maskBrushPreview.style.opacity = '0';
  });
  display.addEventListener('pointermove', onMaskPointerMove);
  display.addEventListener('pointerdown', onMaskPointerDown);
  display.addEventListener('pointerup', onMaskPointerUp);
  display.addEventListener('pointercancel', onMaskPointerUp);
  dom.brushSizeOut.textContent = `${maskStudio.size} px`;
  dom.toleranceOut.textContent = String(maskStudio.tolerance);
}

function openMaskStudio(layer) {
  if (!maskStudio || !layer) return;
  closeMenu();
  const img = layer.texture?.image;
  if (!img) {
    toast('图层纹理尚未准备好', 'error');
    return;
  }
  const maxDim = 1600;
  const scale = Math.min(1, maxDim / Math.max(img.width || 1, img.height || 1));
  const w = Math.max(2, Math.round((img.width || 512) * scale));
  const h = Math.max(2, Math.round((img.height || 512) * scale));

  maskStudio.layer = layer;
  maskStudio.open = true;
  maskStudio.w = w;
  maskStudio.h = h;
  maskStudio.undo = [];
  maskStudio.drawing = false;
  maskStudio.rect = null;
  maskStudio.start = null;
  maskStudio.last = null;

  maskStudio.display.width = w;
  maskStudio.display.height = h;
  maskStudio.maskCanvas.width = w;
  maskStudio.maskCanvas.height = h;
  maskStudio.sourceCanvas.width = w;
  maskStudio.sourceCanvas.height = h;

  maskStudio.sourceCtx.clearRect(0, 0, w, h);
  maskStudio.sourceCtx.drawImage(img, 0, 0, w, h);
  maskStudio.sourceData = maskStudio.sourceCtx.getImageData(0, 0, w, h).data;

  maskStudio.maskCtx.fillStyle = '#000';
  maskStudio.maskCtx.fillRect(0, 0, w, h);
  if (layer.hasMask && layer.maskTexture?.image) {
    try {
      maskStudio.maskCtx.drawImage(layer.maskTexture.image, 0, 0, w, h);
    } catch (err) {
      console.warn('mask restore skipped', err);
    }
  }

  dom.maskLayerName.textContent = `${layer.name}${layer.nameZh ? ' · ' + layer.nameZh : ''} — ${w}×${h}px`;
  dom.maskEmpty.style.display = 'none';
  dom.maskModal.classList.add('open');
  dom.maskModal.setAttribute('aria-hidden', 'false');
  dom.maskBrushPreview.style.width = `${maskStudio.size}px`;
  dom.maskBrushPreview.style.height = `${maskStudio.size}px`;
  dom.maskBrushPreview.style.opacity = '0';
  maskStudio.display.style.cursor = maskStudio.tool === 'brush' ? 'none' : 'crosshair';
  updateMaskUndoButton();
  renderMaskDisplay();
}

function closeMaskStudio() {
  if (!maskStudio) return;
  maskStudio.open = false;
  maskStudio.drawing = false;
  maskStudio.rect = null;
  dom.maskModal.classList.remove('open');
  dom.maskModal.setAttribute('aria-hidden', 'true');
  dom.maskBrushPreview.style.opacity = '0';
}

function maskPoint(e) {
  const rect = maskStudio.display.getBoundingClientRect();
  return {
    x: clamp((e.clientX - rect.left) * (maskStudio.w / rect.width), 0, maskStudio.w),
    y: clamp((e.clientY - rect.top) * (maskStudio.h / rect.height), 0, maskStudio.h),
  };
}

function updateMaskPreviewVisibility() {
  if (!maskStudio?.open) return;
  if (maskStudio.tool === 'brush') {
    dom.maskBrushPreview.style.opacity = '1';
  } else {
    dom.maskBrushPreview.style.opacity = '0';
  }
}

function onMaskPointerDown(e) {
  if (!maskStudio?.open) return;
  const layer = maskStudio.layer;
  if (!layer) return;
  e.preventDefault();
  maskStudio.display.setPointerCapture?.(e.pointerId);
  const pt = maskPoint(e);
  if (maskStudio.tool === 'wand') {
    magicWand(pt);
    return;
  }
  pushMaskUndo();
  maskStudio.drawing = true;
  maskStudio.start = pt;
  maskStudio.last = pt;
  maskStudio.rect = null;
  if (maskStudio.tool === 'brush') {
    drawBrush(pt, pt);
    renderMaskDisplay();
  } else {
    maskStudio.rect = { x0: pt.x, y0: pt.y, x1: pt.x, y1: pt.y };
    renderMaskDisplay();
  }
}

function onMaskPointerMove(e) {
  if (!maskStudio?.open) return;
  const wrapRect = dom.maskCanvasWrap.getBoundingClientRect();
  dom.maskBrushPreview.style.left = `${e.clientX - wrapRect.left}px`;
  dom.maskBrushPreview.style.top = `${e.clientY - wrapRect.top}px`;
  updateMaskPreviewVisibility();
  if (!maskStudio.drawing) return;
  const pt = maskPoint(e);
  if (maskStudio.tool === 'brush') {
    drawBrush(maskStudio.last || pt, pt);
    maskStudio.last = pt;
    renderMaskDisplay();
  } else if (maskStudio.tool === 'rect' && maskStudio.start) {
    maskStudio.rect = {
      x0: maskStudio.start.x, y0: maskStudio.start.y, x1: pt.x, y1: pt.y,
    };
    renderMaskDisplay();
  }
}

function onMaskPointerUp(e) {
  if (!maskStudio?.open || !maskStudio.drawing) return;
  maskStudio.drawing = false;
  if (maskStudio.tool === 'rect' && maskStudio.rect) {
    const r = maskStudio.rect;
    const x = Math.min(r.x0, r.x1);
    const y = Math.min(r.y0, r.y1);
    const w = Math.abs(r.x1 - r.x0);
    const h = Math.abs(r.y1 - r.y0);
    if (w > 1 && h > 1) {
      maskStudio.maskCtx.fillStyle = maskStudio.mode === 'erase' ? '#000' : '#fff';
      maskStudio.maskCtx.fillRect(x, y, w, h);
    }
    maskStudio.rect = null;
    maskStudio.start = null;
    renderMaskDisplay();
  }
}

function drawBrush(from, to) {
  const ctx = maskStudio.maskCtx;
  const rect = maskStudio.display.getBoundingClientRect();
  const scale = maskStudio.w / Math.max(1, rect.width);
  const width = Math.max(1, maskStudio.size * scale);
  ctx.strokeStyle = maskStudio.mode === 'erase' ? '#000' : '#fff';
  ctx.fillStyle = ctx.strokeStyle;
  ctx.lineCap = 'round';
  ctx.lineJoin = 'round';
  ctx.lineWidth = width;
  ctx.beginPath();
  ctx.moveTo(from.x, from.y);
  ctx.lineTo(to.x, to.y);
  ctx.stroke();
  ctx.beginPath();
  ctx.arc(to.x, to.y, width / 2, 0, Math.PI * 2);
  ctx.fill();
}

function renderMaskDisplay() {
  const { displayCtx: ctx, w, h } = maskStudio;
  ctx.clearRect(0, 0, w, h);
  ctx.globalAlpha = 1;
  ctx.globalCompositeOperation = 'source-over';
  ctx.drawImage(maskStudio.sourceCanvas, 0, 0);
  ctx.globalAlpha = 0.38;
  ctx.globalCompositeOperation = 'screen';
  ctx.drawImage(maskStudio.maskCanvas, 0, 0);
  ctx.globalAlpha = 1;
  ctx.globalCompositeOperation = 'source-over';

  if (maskStudio.rect) {
    const r = maskStudio.rect;
    const x = Math.min(r.x0, r.x1);
    const y = Math.min(r.y0, r.y1);
    const ww = Math.abs(r.x1 - r.x0);
    const hh = Math.abs(r.y1 - r.y0);
    ctx.save();
    ctx.strokeStyle = 'rgba(255,255,255,.9)';
    ctx.fillStyle = 'rgba(255,255,255,.12)';
    ctx.lineWidth = Math.max(1.5, maskStudio.w / 500);
    ctx.setLineDash([8, 6]);
    ctx.fillRect(x, y, ww, hh);
    ctx.strokeRect(x, y, ww, hh);
    ctx.restore();
  }
}

function pushMaskUndo() {
  const { w, h } = maskStudio;
  const data = maskStudio.maskCtx.getImageData(0, 0, w, h).data;
  const single = new Uint8Array(w * h);
  for (let i = 0; i < single.length; i++) single[i] = data[i * 4];
  maskStudio.undo.push(single);
  if (maskStudio.undo.length > 12) maskStudio.undo.shift();
  updateMaskUndoButton();
}

function updateMaskUndoButton() {
  if (!dom.btnUndoMask) return;
  dom.btnUndoMask.disabled = !(maskStudio?.undo?.length);
}

function undoMask() {
  if (!maskStudio?.undo.length) return;
  const single = maskStudio.undo.pop();
  const { w, h } = maskStudio;
  const img = maskStudio.maskCtx.createImageData(w, h);
  const d = img.data;
  for (let i = 0; i < single.length; i++) {
    const v = single[i];
    d[i * 4] = v;
    d[i * 4 + 1] = v;
    d[i * 4 + 2] = v;
    d[i * 4 + 3] = 255;
  }
  maskStudio.maskCtx.putImageData(img, 0, 0);
  updateMaskUndoButton();
  renderMaskDisplay();
}

function fillMask(white) {
  if (!maskStudio?.open) return;
  pushMaskUndo();
  maskStudio.maskCtx.fillStyle = white ? '#fff' : '#000';
  maskStudio.maskCtx.fillRect(0, 0, maskStudio.w, maskStudio.h);
  renderMaskDisplay();
}

function invertMask() {
  if (!maskStudio?.open) return;
  pushMaskUndo();
  const { w, h } = maskStudio;
  const img = maskStudio.maskCtx.getImageData(0, 0, w, h);
  const d = img.data;
  for (let i = 0; i < d.length; i += 4) {
    const v = 255 - d[i];
    d[i] = v;
    d[i + 1] = v;
    d[i + 2] = v;
    d[i + 3] = 255;
  }
  maskStudio.maskCtx.putImageData(img, 0, 0);
  renderMaskDisplay();
}

function magicWand(pt) {
  const { w, h, sourceData } = maskStudio;
  const sx = clamp(Math.floor(pt.x), 0, w - 1);
  const sy = clamp(Math.floor(pt.y), 0, h - 1);
  const start = (sy * w + sx) * 4;
  const br = sourceData[start];
  const bg = sourceData[start + 1];
  const bb = sourceData[start + 2];
  const ba = sourceData[start + 3];
  const tol = maskStudio.tolerance;
  const visited = new Uint8Array(w * h);
  const queue = new Int32Array(w * h);
  let qh = 0;
  let qt = 0;
  const startIdx = sy * w + sx;
  queue[qt++] = startIdx;
  visited[startIdx] = 1;

  const matches = (idx) => {
    const p = idx * 4;
    const dr = Math.abs(sourceData[p] - br);
    const dg = Math.abs(sourceData[p + 1] - bg);
    const db = Math.abs(sourceData[p + 2] - bb);
    const da = Math.abs(sourceData[p + 3] - ba);
    return dr <= tol && dg <= tol && db <= tol && da <= tol;
  };

  while (qh < qt) {
    const idx = queue[qh++];
    const x = idx % w;
    const y = (idx / w) | 0;
    if (x > 0 && !visited[idx - 1] && matches(idx - 1)) { visited[idx - 1] = 1; queue[qt++] = idx - 1; }
    if (x < w - 1 && !visited[idx + 1] && matches(idx + 1)) { visited[idx + 1] = 1; queue[qt++] = idx + 1; }
    if (y > 0 && !visited[idx - w] && matches(idx - w)) { visited[idx - w] = 1; queue[qt++] = idx - w; }
    if (y < h - 1 && !visited[idx + w] && matches(idx + w)) { visited[idx + w] = 1; queue[qt++] = idx + w; }
  }

  pushMaskUndo();
  const img = maskStudio.maskCtx.getImageData(0, 0, w, h);
  const d = img.data;
  const val = maskStudio.mode === 'erase' ? 0 : 255;
  for (let i = 0; i < visited.length; i++) {
    if (!visited[i]) continue;
    d[i * 4] = val;
    d[i * 4 + 1] = val;
    d[i * 4 + 2] = val;
    d[i * 4 + 3] = 255;
  }
  maskStudio.maskCtx.putImageData(img, 0, 0);
  renderMaskDisplay();
}

async function applyMaskStudio() {
  const layer = maskStudio?.layer;
  if (!layer) return;
  try {
    const tex = new THREE.CanvasTexture(maskStudio.maskCanvas);
    tex.colorSpace = THREE.NoColorSpace;
    tex.wrapS = tex.wrapT = THREE.ClampToEdgeWrapping;
    tex.minFilter = THREE.LinearMipmapLinearFilter;
    tex.magFilter = THREE.LinearFilter;
    tex.generateMipmaps = true;
    tex.anisotropy = Math.min(8, renderer.capabilities.getMaxAnisotropy());
    tex.flipY = true;
    tex.needsUpdate = true;
    layer.maskTexture = tex;
    layer.hasMask = true;
    layer.maskPainted = true;
    layer.maskName = '手工绘制遮罩';
    layer.maskDataURL = maskStudio.maskCanvas.toDataURL('image/png');
    if (layer.material) {
      layer.material.uniforms.uMask.value = tex;
      layer.material.uniforms.uHasMask.value = 1;
    }
    renderLayers();
    closeMaskStudio();
    toast('分区遮罩已应用到当前图层');
  } catch (err) {
    console.warn(err);
    toast('遮罩应用失败', 'error');
  }
}

// ─────────────────────────────────────────────────────────────────────────────
// animation
// ─────────────────────────────────────────────────────────────────────────────
function updatePointLight(time) {
  if (!currentMetrics || !actual.point) return;
  const env = LIGHTINGS[state.lighting];
  const intensity = state.sweep ? env.sweep : env.pointBase;
  if (intensity <= 0.001) {
    actual.point.intensity = 0;
    SHARED_UNIFORMS.uPointIntensity.value = 0;
    return;
  }
  const m = currentMetrics;
  let x;
  let z;
  const y = productGroup.position.y + m.h * 0.25;
  if (state.sweep) {
    const angle = time * 0.82 - 0.6;
    x = Math.sin(angle) * (m.w * 1.25 + 1.35);
    z = 2.1 + Math.cos(angle) * 1.15;
  } else {
    x = -m.w * 1.1 - 0.8;
    z = 2.6;
  }
  actual.point.position.set(x, y, z);
  actual.point.intensity = intensity * 10.5;
  actual.point.color.set(env.pointColor);
  SHARED_UNIFORMS.uPointPos.value.set(x, y, z);
  SHARED_UNIFORMS.uPointIntensity.value = intensity;
  SHARED_UNIFORMS.uPointColor.value.set(env.pointColor);
}

function animate() {
  requestAnimationFrame(animate);
  const now = performance.now();
  const dt = lastFrameTime ? Math.min((now - lastFrameTime) / 1000, 0.05) : 0.016;
  lastFrameTime = now;
  elapsedTime += dt;
  const t = elapsedTime;
  updateSharedTime(t);
  updateOrbit(dt);
  updatePointLight(t);
  if (renderer && scene && camera) renderer.render(scene, camera);
}

// ─────────────────────────────────────────────────────────────────────────────
// public automation API (also used by the Playwright acceptance run)
// ─────────────────────────────────────────────────────────────────────────────
function installApi() {
  window.MaterialViewer = {
    get ready() { return state.ready; },
    get state() { return state; },
    setCarrier,
    setLighting,
    setAutoOrbit(value) {
      state.autoOrbit = !!value;
      dom.btnOrbit.classList.toggle('active', state.autoOrbit);
    },
    setSweep(value) {
      state.sweep = !!value;
      syncSweepButton();
    },
    setView,
    setLayerProcess(layerId, process) {
      const layer = state.layers.find((l) => l.id === layerId);
      if (!layer || PROCESS_INDEX[process] === undefined) return false;
      layer.process = process;
      applyMaterialParams(layer.material, { process });
      renderLayers();
      return true;
    },
    setLayerParam(layerId, key, value) {
      const layer = state.layers.find((l) => l.id === layerId);
      if (!layer) return false;
      if (key === 'z') {
        layer.z = clamp(Number(value), 0, 1);
        updateLayerTransforms();
        return true;
      }
      if (['strength', 'metalness', 'relief', 'opacity'].includes(key)) {
        layer[key] = clamp(Number(value), 0, 1);
        applyMaterialParams(layer.material, { [key]: layer[key] });
        return true;
      }
      if (key === 'metal') {
        layer.metal = value;
        applyMaterialParams(layer.material, { metal: value });
        return true;
      }
      if (key === 'holoPattern') {
        layer.holoPattern = value;
        applyMaterialParams(layer.material, { holoPattern: value });
        return true;
      }
      if (key === 'substrate') {
        layer.substrate = value;
        applyMaterialParams(layer.material, { substrate: value });
        return true;
      }
      return false;
    },
    openMask(layerId) {
      const layer = state.layers.find((l) => l.id === layerId);
      if (layer) openMaskStudio(layer);
    },
    closeMask: closeMaskStudio,
    resetView,
    snapshotDataUrl() {
      renderer.render(scene, camera);
      return renderer.domElement.toDataURL('image/png');
    },
    getSummary() {
      return {
        ready: state.ready,
        title: state.manifest?.title || '',
        carrier: state.carrier,
        lighting: state.lighting,
        layers: state.layers.map((l) => ({
          id: l.id,
          name: l.name,
          process: l.process,
          substrate: l.substrate,
          z: l.z,
          hasMask: l.hasMask,
          visible: l.visible,
        })),
      };
    },
  };
}

installApi();
boot();



