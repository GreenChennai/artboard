// Artboard V2.3.0 — Studio Workbench (V2.3.1 D1/D2/D3 upgrade)
// Offline Three.js layered material viewer. No external network requests.
import * as THREE from 'three';
import { RoundedBoxGeometry } from 'three/addons/RoundedBoxGeometry.js';
import { RoomEnvironment } from 'three/addons/RoomEnvironment.js';
import {
  PROCESSES, SUBSTRATES, HOLO_PATTERNS, METALS,
  PROCESS_INDEX, SUBSTRATE_INDEX,
  SHARED_UNIFORMS, createLayerMaterial, applyMaterialParams, updateSharedTime,
} from './shaders.js';
import {
  QuicksandSystem, QUICKSAND_PALETTES, QUICKSAND_DEFAULTS, quicksandPalette,
} from './quicksand.js';
import {
  ParallaxCardSystem, CARD_FINISHES, FINISH_INDEX, PARALLAX_ROLES, PARALLAX_DEFAULTS,
  createParallaxMaterial, fitUvForAspect, buildPseudoTextures, setParallaxMaxAnisotropy,
} from './parallax_card.js';

const $ = (sel, root = document) => root.querySelector(sel);
const $$ = (sel, root = document) => [...root.querySelectorAll(sel)];
const clamp = THREE.MathUtils.clamp;
const PLATFORM_TOP = 0.22;

const CARRIERS = {
  laser_ticket: {
    zh: '镭射票', en: 'Laser Ticket', group: 'acg', hint: '随原图比例 · 角度反光与全息扫光',
    ratio: 1 / 3, height: 4.62, depth: 0.015, radius: 0.12, kind: 'flat',
    icon: `<svg viewBox="0 0 32 32"><rect x="9" y="3" width="14" height="26" rx="2.4"/><path d="M12 8h8M12 24h8" stroke-dasharray="2 2"/><path d="M9 15h14"/></svg>`,
  },
  badge: {
    zh: '马口铁吧唧', en: 'Badge', group: 'acg', hint: '58mm 拱面 · 金属圆边包覆与高光弧',
    ratio: 1, height: 3.12, depth: 0.13, radius: 1.56, kind: 'badge',
    icon: `<svg viewBox="0 0 32 32"><circle cx="16" cy="16" r="11"/><circle cx="16" cy="16" r="8.2" stroke-dasharray="1.5 2"/><path d="M8 23c2.5-1.5 5.2-2.2 8-2.2s5.5.7 8 2.2"/></svg>`,
  },
  clear_card: {
    zh: '透卡', en: 'Clear Card', group: 'acg', hint: '透明底卡 · 透明区保留 + 白墨背衬',
    ratio: 2 / 3, height: 4.38, depth: 0.016, radius: 0.10, kind: 'clear',
    icon: `<svg viewBox="0 0 32 32"><rect x="7" y="3" width="18" height="26" rx="2"/><rect x="10" y="7" width="8" height="6" rx="1" stroke-dasharray="2 1.6"/><circle cx="19" cy="20" r="3.4"/></svg>`,
  },
  acrylic_standee: {
    zh: '亚克力立牌', en: 'Acrylic Standee', group: 'acg', hint: '3–4mm 亚克力切边 · 底座稳落',
    ratio: 2 / 3, height: 4.24, depth: 0.105, radius: 0.09, kind: 'acrylic',
    icon: `<svg viewBox="0 0 32 32"><path d="M10 3.5h12v20H10z"/><path d="M7.5 23.5h17l1.5 5h-20z"/><path d="M13 7h6M13 10h4"/></svg>`,
  },
  poster_print: {
    zh: '商业海报', en: 'Print Poster', group: 'print', hint: '2:3 印刷海报 · 铜版/哑粉/棉纸 · 局部UV',
    ratio: 2 / 3, height: 4.72, depth: 0.010, radius: 0.015, kind: 'flat',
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
  quicksand_block: {
    zh: '流麻砖', en: 'Quicksand Block', group: 'acg', hint: '9–10mm 修长亚克力 · 重力流沙与亮片 · 摇一摇 / 倾斜流动',
    ratio: 0.74, height: 3.85, depth: 0.46, radius: 0.34, kind: 'quicksand',
    icon: `<svg viewBox="0 0 32 32"><rect x="7" y="3.5" width="18" height="25" rx="3"/><rect x="10" y="6.5" width="12" height="19" rx="2" stroke-dasharray="1.8 1.8"/><path d="M11 20c2.2-1.6 4.4-1.4 6.4.3 1.3 1 2.4 1 3.6.2"/><path d="M14 12l1.2 2.4 2.4 1.2-2.4 1.2L14 19.2l-1.2-2.4-2.4-1.2 2.4-1.2z"/></svg>`,
  },
  parallax_holo_card: {
    zh: '3D 视差闪卡', en: 'Parallax Holo Card', group: 'acg', hint: '四层 UV 视差 · 视角全息流光 · 烫金 / 银箔 / 珠光 / 原画',
    ratio: 0.68, height: 4.28, depth: 0.016, radius: 0.26, kind: 'parallax',
    icon: `<svg viewBox="0 0 32 32"><rect x="8" y="3" width="16" height="26" rx="2.6"/><rect x="11" y="6" width="10" height="17" rx="1.4"/><path d="M12 24l2.5-2.5 1.8 1.6 2-2.6 2.2 3.5"/><path d="M19.5 8.5l.8 1.6 1.6.8-1.6.8-.8 1.6-.8-1.6-1.6-.8 1.6-.8z"/></svg>`,
  },
};

// 旧 Studio / 旧 manifest 的 ACG 载体 ID 兼容映射（W5 仍可能发送 ticket/poster/acrylic）
const CARRIER_ALIASES = {
  ticket: 'laser_ticket',
  poster: 'clear_card',
  acrylic: 'acrylic_standee',
  quicksand: 'quicksand_block',
  liuma: 'quicksand_block',
  parallax_card: 'parallax_holo_card',
  holo_card: 'parallax_holo_card',
};
function isSingleSidedFlatCarrier(id) {
  return id === 'parallax_holo_card' || id === 'laser_ticket' || id === 'poster_print';
}
function resolveCarrier(id) {
  const key = String(id || '');
  if (CARRIERS[key]) return key;
  const mapped = CARRIER_ALIASES[key];
  return mapped && CARRIERS[mapped] ? mapped : '';
}
const PRESET_SCHEMA_VERSION = '1.0';
const CAMERA_PRESETS = {
  front: { theta: 0, phi: 1.47, label: '正面' },
  oblique: { theta: 0.58, phi: 1.19, label: '斜视' },
  three_quarter: { theta: -0.72, phi: 1.06, label: '侧前 3/4' },
  top: { theta: 0.1, phi: 0.68, label: '俯视' },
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

// V2.3.1 R7: theme-driven 3D stage palettes — 1:1 with Studio light/dark tokens.
// light: bright neutral photo studio (#ECEEF2 → #DFE3EA) with soft white podium.
// dark:  pure neutral graphite (#17171B → #111114), zero navy/blue cast.
const STAGE_PALETTES = {
  light: {
    bg: { top: '#ECEEF2', horizon: '#E6E8EC', bottom: '#E0E2E6', glow: '#FFFFFF' },
    floor: '#E4E6EA', floorFar: '#E0E2E6', floorHorizon: '#E0E2E6', floorGlow: '#FFFFFF',
    aura: '#FFFFFF', auraOpacity: 0.42, shadow: 0.30,
    hemiSky: '#FFFFFF', hemiGround: '#D9DCE2',
    ambient: '#D8DCE3',
    env: { sky: '#FFFFFF', horizon: '#B9BEC8', ground: '#737882' },
    clear: 0xeceef2,
    accent: '#3B6CF6',
    platform: {
      base: '#D5D8DE', top: '#F7F8FA', ring: '#3B6CF6', halo: '#3B6CF6', haloOpacity: 0.045,
      baseRoughness: 0.66, topRoughness: 0.52, ringMetalness: 0.55, ringRoughness: 0.32, env: 0.26,
    },
  },
  dark: {
    bg: { top: '#17171B', horizon: '#141418', bottom: '#111114', glow: '#2A2A30' },
    floor: '#151518', floorFar: '#111114', floorHorizon: '#111114', floorGlow: '#26262B',
    aura: '#55555E', auraOpacity: 0.16, shadow: 0.56,
    hemiSky: '#D8DAE0', hemiGround: '#111114',
    ambient: '#9CA0AA',
    env: { sky: '#D5D8DE', horizon: '#777B84', ground: '#1A1A1E' },
    clear: 0x17171b,
    accent: '#8FAEFF',
    platform: {
      base: '#1A1A1E', top: '#232328', ring: '#8FAEFF', halo: '#8FAEFF', haloOpacity: 0.07,
      baseRoughness: 0.58, topRoughness: 0.42, ringMetalness: 0.95, ringRoughness: 0.22, env: 0.10,
    },
  },
};

const state = {
  manifest: null,
  layers: [],
  carrier: 'laser_ticket',
  lighting: 'studio',
  autoOrbit: true,
  sweep: false,
  parallax: true,
  exposure: 1.05,
  envScale: 1,
  selectedLayerId: null,
  ready: false,
  importing: false,
  // V2.3.1 D1/D2/D3 additions
  fitMode: 'contain',          // contain = 完整适配（默认）; cover = 填满预览并裁切
  effects: true,               // 关闭后显示原始底图（不叠加镭射/高光/扫光）
  theme: 'dark',
  embed: false,
  source: { project_id: '', artifact_id: '', revision: 0, image_url: '' },
  presetSchemaVersion: PRESET_SCHEMA_VERSION,
  userTouched: { carrier: false },
  texturesReady: false,
  webgl: true,
  fallback2d: false,
  requestSeq: null,
  lastAcceptedSeq: null,
  lastHostOrigin: '',
  fallbackImage: null,
  // V2.3.1 R6: quicksand block + parallax holo card interaction state
  tilt: { x: 0, y: 0, z: 0, goalX: 0, goalY: 0, goalZ: 0 },
  quicksand: { ...QUICKSAND_DEFAULTS },
  parallax: { ...PARALLAX_DEFAULTS, flip: false, flipAngle: 0, goalFlip: 0 },
};
let fxObjects = [];
let carrierFx = [];
let quicksandSystem = null;
let parallaxSystem = null;
let parallaxTextures = [];
let css3dCard = null;

function applyTheme(theme) {
  if (theme !== 'light' && theme !== 'dark') return;
  state.theme = theme;
  document.documentElement.setAttribute('data-theme', theme);
  // R7: UI tokens + 3D stage backdrop / podium / ambient light update live.
  // No WebGL context rebuild, no texture reload, no navigation.
  if (renderer && scene && camera) {
    applyEnvironment();
    if (state.ready && !state.fallback2d) renderer.render(scene, camera);
  }
  if (state.fallback2d) renderFallback2D();
}

let renderer, scene, camera, pmrem;
let lastFrameTime = 0;
let elapsedTime = 0;
let productGroup, bodyGroup, layerGroup, platformGroup;
let backdrop, floorMesh, auraSprite, contactShadow;
let platformMaterials = null;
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
  if (state.embed) {
    const actions = document.querySelector('.top-actions');
    document.querySelector('.panel-scroll')?.prepend(actions);
  }
  if (!initScene()) {
    initFallback2D();
  } else {
    bindUi();
    renderCarrierButtons();
    renderLightingButtons();
    applyEnvironment();
    requestAnimationFrame(animate);
  }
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
  dom.btnEffects = $('#btnEffects');
  dom.btnFit = $('#btnFit');
  dom.cropGuide = $('#cropGuide');
  dom.stageShell = $('#stageShell');
  dom.fallbackNote = $('#fallbackNote');
  dom.carrierSection = $('#carrierSection');
  dom.fxSection = $('#fxSection');
  dom.brushSize = $('#brushSize');
  dom.brushSizeOut = $('#brushSizeOut');
  dom.tolerance = $('#tolerance');
  dom.toleranceOut = $('#toleranceOut');
  dom.btnInvert = $('#btnInvert');
  dom.btnClearMask = $('#btnClearMask');
  dom.btnFillMask = $('#btnFillMask');
  dom.btnUndoMask = $('#btnUndoMask');
  dom.fxSection = $('#fxSection');
  dom.fxSectionTitle = $('#fxSectionTitle');
  dom.fxSectionEn = $('#fxSectionEn');
  dom.quicksandControls = $('#quicksandControls');
  dom.parallaxControls = $('#parallaxControls');
  dom.flatFlipControls = $('#flatFlipControls');
  dom.btnFlipFlat = $('#btnFlipFlat');
  dom.btnShakeQuicksand = $('#btnShakeQuicksand');
  dom.qDensity = $('#qDensity');
  dom.qDensityOut = $('#qDensityOut');
  dom.qFlow = $('#qFlow');
  dom.qFlowOut = $('#qFlowOut');
  dom.qShimmer = $('#qShimmer');
  dom.qShimmerOut = $('#qShimmerOut');
  dom.qCavity = $('#qCavity');
  dom.qCavityOut = $('#qCavityOut');
  dom.btnFlipCard = $('#btnFlipCard');
  dom.pParallax = $('#pParallax');
  dom.pParallaxOut = $('#pParallaxOut');
  dom.pHolo = $('#pHolo');
  dom.pHoloOut = $('#pHoloOut');
  dom.pSparkle = $('#pSparkle');
  dom.pSparkleOut = $('#pSparkleOut');
}

function initScene() {
  try {
    const testCanvas = document.createElement('canvas');
    if (!(testCanvas.getContext('webgl2') || testCanvas.getContext('webgl'))) {
      throw new Error('WebGL context unavailable');
    }
    renderer = new THREE.WebGLRenderer({
      canvas: dom.canvas,
      antialias: true,
      alpha: false,
      preserveDrawingBuffer: false,
      powerPreference: 'high-performance',
    });
  } catch (err) {
    console.warn('WebGL unavailable', err);
    state.webgl = false;
    state.fallback2d = true;
    return false;
  }
  renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 1.5));
  // 统一色彩管理：输入贴图 sRGB → 线性工作空间 → ACESFilmic → sRGB 输出。
  renderer.outputColorSpace = THREE.SRGBColorSpace;
  renderer.toneMapping = THREE.ACESFilmicToneMapping;
  renderer.toneMappingExposure = 1.05;
  renderer.shadowMap.enabled = false;
  const initTheme = document.documentElement.dataset.theme === 'dark' ? 'dark' : 'light';
  state.theme = initTheme;
  renderer.setClearColor(initTheme === 'dark' ? 0x1a1a1e : 0xeef0f4, 1);
  // R7: every material / pseudo texture gets the GPU's max anisotropy.
  const maxAniso = renderer.capabilities ? renderer.capabilities.getMaxAnisotropy() : 1;
  setParallaxMaxAnisotropy(maxAniso);

  scene = new THREE.Scene();
  camera = new THREE.PerspectiveCamera(32, 1, 0.05, 120);
  textureLoader = new THREE.TextureLoader();

  const room = new RoomEnvironment();
  pmrem = new THREE.PMREMGenerator(renderer);
  const defaultEnvRT = pmrem.fromScene(room, 0.035);
  window.__abDefaultEnvTex = defaultEnvRT.texture;
  scene.environment = defaultEnvRT.texture;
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
    toneMapped: false,
  });
  backdrop = new THREE.Mesh(new THREE.SphereGeometry(40, 48, 32), material);
  backdrop.frustumCulled = false;
  scene.add(backdrop);
}

function setupFloor() {
  const uniforms = {
    uFloor: { value: new THREE.Color('#151518') },
    uFloorFar: { value: new THREE.Color('#111114') },
    uGlow: { value: new THREE.Color('#26262b') },
    uHorizon: { value: new THREE.Color('#111114') },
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
      uniform vec3 uFloorFar;
      uniform vec3 uGlow;
      uniform vec3 uHorizon;
      void main() {
        float d = length(vWorld.xz);
        float radial = smoothstep(1.0, 14.0, d);
        vec3 col = mix(uFloor * 1.04, uFloorFar, radial);
        col = mix(col, uHorizon, smoothstep(15.0, 32.0, d));
        float pool = exp(-d * d * 0.035);
        col += uGlow * pool * 0.06;
        float sweep = exp(-pow((d - 4.4) / 1.8, 2.0)) * 0.012;
        col += uGlow * sweep;
        gl_FragColor = vec4(col, 1.0);
        #include <tonemapping_fragment>
        #include <colorspace_fragment>
      }
    `,
    toneMapped: false,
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
  const oldAspect = camera.aspect;
  camera.aspect = w / h;
  camera.updateProjectionMatrix();
  if (currentMetrics?.id === 'laser_ticket' && orbit && oldAspect !== camera.aspect) {
    const factor = fitDistance(currentMetrics, camera.aspect) / fitDistance(currentMetrics, oldAspect);
    orbit.radius *= factor;
    orbit.goalRadius *= factor;
    updateOrbit(0);
  }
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
  const palette = STAGE_PALETTES[state.theme] || STAGE_PALETTES.dark;
  const isLight = state.theme === 'light';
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
  // R7: env / ambient follow the neutral Studio stage palette (no navy cast).
  SHARED_UNIFORMS.uEnvSky.value.set(palette.env.sky);
  SHARED_UNIFORMS.uEnvHorizon.value.set(palette.env.horizon);
  SHARED_UNIFORMS.uEnvGround.value.set(palette.env.ground);
  SHARED_UNIFORMS.uEnvIntensity.value = (isLight ? Math.max(e.env.intensity, 1.05) : e.env.intensity) * state.envScale;
  const ambMul = isLight ? (0.52 + e.ambient.intensity * 0.75) : e.ambient.intensity;
  SHARED_UNIFORMS.uAmbient.value.set(palette.ambient).multiplyScalar(ambMul);
  SHARED_UNIFORMS.uPointColor.value.set(e.pointColor);

  if (actual.key) {
    actual.key.color.set(e.key.color);
    actual.key.intensity = e.key.intensity * (isLight ? 0.58 : 0.52);
    actual.key.position.set(...e.key.pos);
    actual.fill.color.set(e.fill.color);
    actual.fill.intensity = e.fill.intensity * (isLight ? 0.50 : 0.42);
    actual.fill.position.set(...e.fill.pos);
    actual.rim.color.set(e.rim.color);
    actual.rim.intensity = e.rim.intensity * (isLight ? 0.50 : 0.58);
    actual.rim.position.set(...e.rim.pos);
    for (const light of [actual.key, actual.fill, actual.rim]) {
      light.target.position.set(0, centerY, 0);
      light.target.updateMatrixWorld();
    }
    actual.hemi.color.set(palette.hemiSky);
    actual.hemi.groundColor.set(palette.hemiGround);
    actual.hemi.intensity = isLight ? (0.55 + e.ambient.intensity * 0.35) : (0.10 + e.ambient.intensity * 0.6);
    actual.point.color.set(e.pointColor);
  }
  scene.environmentIntensity = (isLight ? Math.max(e.sceneEnv, 1.10) : e.sceneEnv) * state.envScale;
  renderer.toneMappingExposure = state.exposure * e.exposure;
  renderer.setClearColor(palette.clear, 1);

  if (backdrop) {
    backdrop.material.uniforms.uTop.value.set(palette.bg.top);
    backdrop.material.uniforms.uHorizon.value.set(palette.bg.horizon);
    backdrop.material.uniforms.uBottom.value.set(palette.bg.bottom);
    backdrop.material.uniforms.uGlow.value.set(palette.bg.glow);
  }
  if (floorMesh) {
    floorMesh.material.uniforms.uFloor.value.set(palette.floor);
    floorMesh.material.uniforms.uFloorFar.value.set(palette.floorFar);
    floorMesh.material.uniforms.uGlow.value.set(palette.floorGlow);
    floorMesh.material.uniforms.uHorizon.value.set(palette.floorHorizon);
  }
  if (auraSprite) {
    auraSprite.material.color.set(palette.aura);
    auraSprite.material.opacity = palette.auraOpacity;
  }
  if (contactShadow) contactShadow.material.opacity = palette.shadow;

  for (const mat of accentMaterials) {
    if (!mat || !mat.color) continue;
    mat.color.set(palette.accent);
    if (mat.emissive) mat.emissive.set(palette.accent);
  }
  if (platformMaterials) {
    const pp = palette.platform;
    platformMaterials.base.color.set(pp.base);
    platformMaterials.base.roughness = pp.baseRoughness;
    platformMaterials.base.envMapIntensity = pp.env;
    platformMaterials.top.color.set(pp.top);
    platformMaterials.top.roughness = pp.topRoughness;
    platformMaterials.top.envMapIntensity = pp.env;
    platformMaterials.ring.color.set(pp.ring);
    platformMaterials.ring.metalness = pp.ringMetalness;
    platformMaterials.ring.roughness = pp.ringRoughness;
    platformMaterials.ring.envMapIntensity = 1.2;
    platformMaterials.halo.color.set(pp.halo);
    platformMaterials.halo.opacity = pp.haloOpacity;
  }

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
  if (!carrier) return;
  const extras = [];
  extras.push(state.fitMode === 'cover' ? 'COVER' : 'CONTAIN');
  if (!state.effects) extras.push('RAW');
  if (state.fallback2d) extras.push('2D FALLBACK');
  if (state.carrier === 'bottle_label' && state.carrierInfo?.arc_deg) {
    extras.push(`ARC ${state.carrierInfo.arc_deg}°`);
  }
  dom.stageSub.textContent =
    `${carrier.en.toUpperCase()} · ${state.layers.length} LAYERS · ${env.en} · ${extras.join(' · ')}`;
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
      if (state.carrier === 'quicksand_block') {
        const t = state.tilt;
        t.goalZ = clamp(t.goalZ - dx * 0.008, -1.15, 1.15);
        t.goalX = clamp(t.goalX - dy * 0.006, -0.85, 0.85);
      } else if (state.carrier === 'parallax_holo_card') {
        const t = state.tilt;
        t.goalY = clamp(t.goalY + dx * 0.007, -0.95, 0.95);
        t.goalX = clamp(t.goalX + dy * 0.005, -0.75, 0.75);
      } else {
        orbit.goalTheta -= dx * 0.0052;
        orbit.goalPhi = clamp(orbit.goalPhi - dy * 0.0042, 0.55, 1.62);
      }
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

function fitDistance(m, aspect) {
  const tangent = Math.tan(THREE.MathUtils.degToRad(camera.fov) / 2);
  const wideTicket = m.id === 'laser_ticket' && m.w > m.h;
  const heightFit = m.h / (2 * tangent * 0.715);
  const widthFit = m.w / (2 * tangent * aspect * (wideTicket ? 0.84 : 0.70));
  return Math.max(heightFit, widthFit, wideTicket ? 3.4 : 5.2) * 1.02;
}

function fitView(instant = false) {
  if (!currentMetrics || !orbit) return;
  const m = currentMetrics;
  const baseDistance = fitDistance(m, camera.aspect);
  // contain（默认）= 完整适配；cover = 拉近镜头填满预览，画面边缘被裁切（crop guide 提示范围）。
  const distance = state.fitMode === 'cover' ? baseDistance * 0.66 : baseDistance;
  orbit.goalRadius = distance;
  orbit.goalTheta = 0.14;
  orbit.goalPhi = 1.31;
  orbit.goalTarget.set(0, productGroup.position.y - m.h * 0.012, 0);
  if (dom.cropGuide) dom.cropGuide.hidden = state.fitMode !== 'cover';
  if (instant) {
    orbit.radius = orbit.goalRadius;
    orbit.theta = orbit.goalTheta;
    orbit.phi = orbit.goalPhi;
    orbit.target.copy(orbit.goalTarget);
    updateOrbit(0.016);
  }
}

function applyFitMode(mode, { notify = true } = {}) {
  const next = mode === 'cover' ? 'cover' : 'contain';
  state.fitMode = next;
  if (dom.btnFit) {
    dom.btnFit.classList.toggle('active', next === 'cover');
    const label = dom.btnFit.querySelector('span');
    if (label) label.textContent = next === 'cover' ? '填满' : '适配';
  }
  if (dom.btnFitPanel) {
    dom.btnFitPanel.classList.toggle('active', next === 'cover');
    dom.btnFitPanel.setAttribute('aria-checked', String(next === 'cover'));
  }
  if (dom.cropGuide) dom.cropGuide.hidden = next !== 'cover';
  if (!state.fallback2d) fitView(true);
  else renderFallback2D();
  if (notify) toast(next === 'cover' ? '填满预览（画面裁切）' : '完整适配（默认）');
  updateStageText();
  return state.fitMode;
}

function setEffects(on, { notify = true } = {}) {
  state.effects = !!on;
  for (const layer of state.layers) {
    if (!layer.material) continue;
    if (state.effects) {
      applyMaterialParams(layer.material, {
        process: layer.process,
        substrate: layer.substrate,
        holoPattern: layer.holoPattern,
        metal: layer.metal,
        strength: layer.strength,
        metalness: layer.metalness,
        relief: layer.relief,
      });
    } else {
      // 关闭特效：回到原始底图（无镭射/烫金/浮雕响应），便于核对印刷面。
      applyMaterialParams(layer.material, {
        process: 'natural',
        substrate: 'matte-paper',
        strength: 0,
        metalness: 0,
        relief: 0,
      });
    }
  }
  for (const obj of fxObjects) obj.visible = state.effects;
  for (const obj of carrierFx) obj.visible = state.effects;
  if (quicksandSystem) quicksandSystem.setVisible(state.effects);
  if (parallaxSystem) parallaxSystem.setEffects(state.effects);
  if (dom.btnEffects) {
    dom.btnEffects.classList.toggle('active', state.effects);
  }
  if (dom.btnEffectsPanel) {
    dom.btnEffectsPanel.classList.toggle('active', state.effects);
    dom.btnEffectsPanel.setAttribute('aria-checked', String(state.effects));
  }
  if (!state.fallback2d && renderer && scene && camera) renderer.render(scene, camera);
  if (notify) toast(state.effects ? '特效已开启' : '已关闭特效：显示原始底图');
  updateStageText();
  return state.effects;
}

function resetView() {
  state.autoOrbit = false;
  dom.btnOrbit.classList.remove('active');
  if (state.carrier === 'quicksand_block' || isSingleSidedFlatCarrier(state.carrier)) {
    const t = state.tilt;
    t.goalX = 0; t.goalY = 0; t.goalZ = 0;
    if (isSingleSidedFlatCarrier(state.carrier)) {
      state.parallax.flip = false;
      state.parallax.goalFlip = 0;
      state.parallax.flipAngle = 0;
      if (dom.btnFlipCard) dom.btnFlipCard.textContent = '翻面查看背面（180°）';
      if (dom.btnFlipFlat) dom.btnFlipFlat.textContent = '翻面查看背面（180°）';
    }
  }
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
  const resolved = resolveCarrier(id) || 'laser_ticket';
  const c = CARRIERS[resolved] || CARRIERS.laser_ticket;
  const img = state.layers[0]?.texture?.image;
  if (resolved === 'laser_ticket' && img?.width > 0 && img.height > 0) {
    // Keep the long edge bounded; the ticket, artwork and UV canvas share one aspect.
    const ratio = img.width / img.height;
    const h = c.height / Math.max(1, ratio);
    const w = h * ratio;
    return { ...c, id: resolved, w, h, ratio, artAspect: ratio,
      radius: Math.min(c.radius, Math.min(w, h) * 0.04) };
  }
  const h = c.height;
  const w = c.kind === 'badge' ? h : h * c.ratio;
  return { ...c, id: resolved, w, h, artAspect: w / h };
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

// R7: thin rounded-corner slab. RoundedBoxGeometry clamps its corner radius to
// depth/2, so a 0.016 thick card would lose its rounded silhouette; extruding a
// rounded-rect shape keeps real XY corner rounding while staying razor thin.
function makeRoundedSlabGeometry(w, h, depth, radius = 0.1, bevel = 0.0015) {
  const d = Math.max(0.001, depth);
  const bv = Math.max(0.0003, Math.min(bevel, d * 0.3, Math.min(w, h) * 0.02));
  const r = Math.max(0.0005, Math.min(radius, Math.min(w, h) * 0.45) - bv);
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
  const core = Math.max(0.0005, d - bv * 2);
  const geo = new THREE.ExtrudeGeometry(shape, {
    depth: core, bevelEnabled: true, bevelThickness: bv, bevelSize: bv,
    bevelSegments: 2, curveSegments: 16,
  });
  geo.translate(0, 0, -core / 2);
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
  disposeCarrierSystems();
  resetCarrierRig();
  clearGroup(bodyGroup, true);
  clearGroup(platformGroup, true);
  clearGroup(layerGroup, false);
  accentMaterials = [];
  fxObjects = [];
  carrierFx = [];
  for (const layer of state.layers) {
    layer.mesh = null;
    layer.pxMesh = null;
    layer.pxMaterial = null;
    layer.backingMesh = null;
  }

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
  if (!state.effects) setEffects(false, { notify: false });
  updateStageText();
  if (fit) fitView(state.ready === false);
  renderFxControls();
  renderCarrierButtons();
  refreshCarrierInfo();
}

// ── V2.3.1 D1/D2: upgraded carrier geometry & material helpers ──
let _holoSheenTexture = null;
function holoSheenTexture() {
  if (_holoSheenTexture) return _holoSheenTexture;
  const c = document.createElement('canvas');
  c.width = 256; c.height = 512;
  const ctx = c.getContext('2d');
  const g = ctx.createLinearGradient(0, 0, 256, 512);
  g.addColorStop(0.0, 'rgba(255,255,255,0)');
  g.addColorStop(0.22, 'rgba(255,120,200,0.55)');
  g.addColorStop(0.36, 'rgba(255,236,120,0.75)');
  g.addColorStop(0.50, 'rgba(110,240,205,0.65)');
  g.addColorStop(0.63, 'rgba(110,196,255,0.70)');
  g.addColorStop(0.78, 'rgba(190,140,255,0.55)');
  g.addColorStop(1.0, 'rgba(255,255,255,0)');
  ctx.fillStyle = g;
  ctx.fillRect(0, 0, 256, 512);
  ctx.globalCompositeOperation = 'lighter';
  const band = ctx.createLinearGradient(0, 0, 256, 0);
  band.addColorStop(0, 'rgba(255,255,255,0)');
  band.addColorStop(0.5, 'rgba(255,255,255,0.42)');
  band.addColorStop(1, 'rgba(255,255,255,0)');
  ctx.fillStyle = band;
  ctx.save(); ctx.translate(128, 256); ctx.rotate(-0.5); ctx.fillRect(-190, -40, 380, 80); ctx.restore();
  _holoSheenTexture = new THREE.CanvasTexture(c);
  _holoSheenTexture.colorSpace = THREE.SRGBColorSpace;
  _holoSheenTexture.wrapS = THREE.RepeatWrapping;
  _holoSheenTexture.wrapT = THREE.RepeatWrapping;
  return _holoSheenTexture;
}

function makeHoloSheenPlane(w, h, r) {
  const geo = makeRoundedPlane(w, h, Math.max(0.02, r), 8);
  const mat = new THREE.MeshBasicMaterial({
    map: holoSheenTexture().clone(),
    transparent: true, opacity: 0.22, blending: THREE.AdditiveBlending,
    depthWrite: false, toneMapped: false, side: THREE.DoubleSide,
  });
  mat.map.needsUpdate = true;
  mat.map.wrapS = THREE.RepeatWrapping;
  mat.map.wrapT = THREE.RepeatWrapping;
  const mesh = new THREE.Mesh(geo, mat);
  mesh.renderOrder = 40;
  mesh.userData.fx = true;
  return mesh;
}

function makeStandeeGeometry(w, h, depth) {
  const x = -w / 2, y = -h / 2;
  const topR = Math.min(0.34, w * 0.16);
  const botR = 0.07;
  const shape = new THREE.Shape();
  shape.moveTo(x + botR, y);
  shape.lineTo(x + w - botR, y);
  shape.quadraticCurveTo(x + w, y, x + w, y + botR);
  shape.lineTo(x + w, y + h - topR);
  shape.quadraticCurveTo(x + w, y + h, x + w - topR, y + h);
  shape.lineTo(x + w * 0.62, y + h);
  shape.quadraticCurveTo(x + w * 0.5, y + h - 0.09, x + w * 0.38, y + h);
  shape.lineTo(x + topR, y + h);
  shape.quadraticCurveTo(x, y + h, x, y + h - topR);
  shape.lineTo(x, y + botR);
  shape.quadraticCurveTo(x, y, x + botR, y);
  const geo = new THREE.ExtrudeGeometry(shape, {
    depth, bevelEnabled: true, bevelThickness: 0.012, bevelSize: 0.012,
    bevelSegments: 2, curveSegments: 14,
  });
  geo.translate(0, 0, -depth / 2);
  geo.computeVertexNormals();
  return geo;
}

function makeWhiteInkMask(tex) {
  const img = tex?.image;
  if (!img) return null;
  const max = 512;
  const scale = Math.min(1, max / Math.max(img.width || 1, img.height || 1));
  const w = Math.max(2, Math.round((img.width || 256) * scale));
  const h = Math.max(2, Math.round((img.height || 256) * scale));
  const c = document.createElement('canvas');
  c.width = w; c.height = h;
  const ctx = c.getContext('2d', { willReadFrequently: true });
  ctx.drawImage(img, 0, 0, w, h);
  try {
    const d = ctx.getImageData(0, 0, w, h);
    for (let i = 0; i < d.data.length; i += 4) {
      const v = d.data[i + 3] > 16 ? 255 : 0;
      d.data[i] = d.data[i + 1] = d.data[i + 2] = v; d.data[i + 3] = 255;
    }
    ctx.putImageData(d, 0, 0);
  } catch (e) { /* keep drawn mask */ }
  const t = new THREE.CanvasTexture(c);
  t.colorSpace = THREE.NoColorSpace;
  t.wrapS = THREE.ClampToEdgeWrapping; t.wrapT = THREE.ClampToEdgeWrapping;
  return t;
}

function fitTextureToAspect(tex, targetAspect) {
  if (!tex || !tex.image || !tex.image.width) return tex;
  const sourceAspect = tex.image.width / tex.image.height;
  let sx = 1, sy = 1, ox = 0, oy = 0;
  if (sourceAspect < targetAspect) { sy = sourceAspect / targetAspect; oy = (1 - sy) / 2; }
  else if (sourceAspect > targetAspect) { sx = targetAspect / sourceAspect; ox = (1 - sx) / 2; }
  tex.repeat.set(sx, sy); tex.offset.set(ox, oy); tex.needsUpdate = true;
  return tex;
}

function boxFacePlane(w, h, tex, plainColor, roughness = 0.62) {
  const geo = new THREE.PlaneGeometry(w, h);
  let mat;
  if (tex) {
    const t = tex.clone(); t.needsUpdate = true;
    fitTextureToAspect(t, w / h);
    mat = new THREE.MeshPhysicalMaterial({ map: t, color: 0xffffff, roughness: 0.55, metalness: 0.02, clearcoat: 0.18, envMapIntensity: 0.6 });
  } else {
    mat = new THREE.MeshPhysicalMaterial({ color: new THREE.Color(plainColor), roughness, metalness: 0.02, clearcoat: 0.14, envMapIntensity: 0.55 });
  }
  return new THREE.Mesh(geo, mat);
}

function pouchSurfaceZ(x, y, m, side = 1) {
  const yn = clamp((y + m.h / 2) / m.h, 0, 1);
  const xn = clamp(Math.abs(x) / (m.w / 2), 0, 1);
  const topPinch = yn > 0.86 ? 0.08 : (1 - Math.pow(yn, 1.35) * 0.42);
  const edgePinch = Math.max(0.16, 1 - Math.pow(xn, 2.4) * 0.86);
  const bulge = Math.sin(clamp((yn - 0.03) / 0.87, 0, 1) * Math.PI) * m.depth * 0.30;
  const base = m.depth * 0.15 * topPinch * edgePinch;
  return side * (base + bulge * edgePinch);
}

function makePouchGeometry(w, h, m, segX = 28, segY = 36, side = 1, yMin = null, yMax = null, zOffset = 0.004) {
  if (yMin === null) yMin = -h / 2;
  if (yMax === null) yMax = h / 2;
  const geo = new THREE.PlaneGeometry(w, yMax - yMin, segX, segY);
  const pos = geo.attributes.position;
  for (let i = 0; i < pos.count; i++) {
    const x = pos.getX(i);
    const y = (yMin + yMax) / 2 + pos.getY(i);
    pos.setY(i, y);
    pos.setZ(i, pouchSurfaceZ(x, y, m, side) + zOffset * side);
  }
  pos.needsUpdate = true;
  geo.computeVertexNormals();
  return geo;
}

function buildBody(m) {
  if (m.kind === 'quicksand') { buildQuicksandBody(m); return; }
  if (m.kind === 'parallax') { buildParallaxBody(m); return; }
  if (m.kind === 'badge') { buildBadgeBody(m); return; }
  if (m.kind === 'acrylic') { buildAcrylicBody(m); return; }
  if (m.kind === 'box' || m.kind === 'giftbox') { buildBoxBody(m); return; }
  if (m.kind === 'pouch') { buildPouchBody(m); return; }
  if (m.kind === 'bottle') { buildBottleBody(m); return; }
  if (m.kind === 'clear') { buildClearCardBody(m); return; }

  const isPrint = m.id === 'poster_print';
  const depth = m.depth;
  const rimMat = new THREE.MeshPhysicalMaterial(isPrint ? {
    color: new THREE.Color('#efeae0'), metalness: 0.0, roughness: 0.84,
    clearcoat: 0.05, envMapIntensity: 0.32,
  } : {
    color: new THREE.Color('#c9a55e'), metalness: 0.96, roughness: 0.24,
    clearcoat: 0.55, clearcoatRoughness: 0.2, envMapIntensity: 1.35,
  });
  const rim = new THREE.Mesh(
    makeRoundedSlabGeometry(m.w + (isPrint ? 0.022 : 0.035), m.h + (isPrint ? 0.022 : 0.035), Math.max(0.004, depth * 0.74), m.radius + (isPrint ? 0.018 : 0.01), 0.0015),
    rimMat,
  );
  rim.position.z = -0.001;
  bodyGroup.add(rim);
  if (!isPrint) accentMaterials.push(rimMat);

  const paperMat = new THREE.MeshPhysicalMaterial(isPrint ? {
    color: new THREE.Color('#d8d0c0'), metalness: 0.0, roughness: 0.86,
    clearcoat: 0.05, clearcoatRoughness: 0.55, sheen: 0.22,
    sheenColor: new THREE.Color('#fff6e8'), envMapIntensity: 0.30,
  } : {
    color: new THREE.Color('#b78b43'), metalness: 0.78, roughness: 0.30,
    clearcoat: 0.55, clearcoatRoughness: 0.22, envMapIntensity: 0.80,
  });
  const body = new THREE.Mesh(makeRoundedSlabGeometry(m.w, m.h, depth, m.radius, 0.0015), paperMat);
  bodyGroup.add(body);

  // R7: single-sided flat cards (laser ticket / print poster / …) get a pure
  // matte-white paper back — no foil/rainbow/pattern on the reverse.
  const backPaperMat = new THREE.MeshStandardMaterial({
    color: 0xfbfbfb, roughness: 0.94, metalness: 0.0, envMapIntensity: 0.15,
  });
  backPaperMat.name = 'SingleSidedPaperBack';
  const backPaper = new THREE.Mesh(
    makeRoundedSlabGeometry(m.w - 0.010, m.h - 0.010, 0.002, Math.max(0.01, m.radius - 0.015), 0.0004),
    backPaperMat,
  );
  backPaper.position.z = -(depth / 2 + 0.0008);
  backPaper.renderOrder = 2;
  bodyGroup.add(backPaper);

  if (isPrint) {
    bodyGroup.add(new THREE.LineSegments(
      new THREE.EdgesGeometry(body.geometry, 34),
      new THREE.LineBasicMaterial({ color: 0xcfc6b4, transparent: true, opacity: 0.5, depthWrite: false }),
    ));
    const paperEdge = new THREE.Mesh(
      makeRoundedSlabGeometry(m.w + 0.016, m.h + 0.016, 0.002, m.radius + 0.01, 0.0004),
      new THREE.MeshBasicMaterial({ color: 0xf6f1e6, transparent: true, opacity: 0.42, depthWrite: false }),
    );
    paperEdge.position.z = -0.001;
    bodyGroup.add(paperEdge);
    return;
  }

  const frameMat = new THREE.MeshPhysicalMaterial({
    color: new THREE.Color('#b58d48'), metalness: 0.96, roughness: 0.28,
    clearcoat: 0.35, envMapIntensity: 0.75,
  });
  accentMaterials.push(frameMat);
  const frame = new THREE.Mesh(
    makeRoundedFrameGeometry(m.w - 0.002, m.h - 0.002, m.radius, 0.018, 12),
    frameMat,
  );
  frame.position.z = depth / 2 + 0.002;
  bodyGroup.add(frame);

  const edge = new THREE.LineSegments(
    new THREE.EdgesGeometry(body.geometry, 28),
    new THREE.LineBasicMaterial({ color: 0xf4ead2, transparent: true, opacity: 0.18, depthWrite: false }),
  );
  bodyGroup.add(edge);

  const sheen = makeHoloSheenPlane(m.w * 0.985, m.h * 0.988, m.radius);
  sheen.position.z = depth / 2 + 0.0035;
  bodyGroup.add(sheen);
  fxObjects.push(sheen);
  carrierFx.push({ type: 'holo', mesh: sheen });
}

function buildClearCardBody(m) {
  const slabMat = new THREE.MeshPhysicalMaterial({
    color: new THREE.Color('#e6f4ff'), metalness: 0.0, roughness: 0.045,
    transparent: true, opacity: 0.14, clearcoat: 1.0, clearcoatRoughness: 0.025,
    envMapIntensity: 1.9, ior: 1.49, side: THREE.DoubleSide, depthWrite: false,
  });
  const slabGeo = makeRoundedSlabGeometry(m.w + 0.03, m.h + 0.03, m.depth, m.radius, 0.001);
  const slab = new THREE.Mesh(slabGeo, slabMat);
  slab.position.z = 0;
  slab.renderOrder = 2;
  bodyGroup.add(slab);
  const edges = new THREE.LineSegments(
    new THREE.EdgesGeometry(makeRoundedSlabGeometry(m.w + 0.03, m.h + 0.03, m.depth, m.radius, 0.001)),
    new THREE.LineBasicMaterial({ color: 0xeaf8ff, transparent: true, opacity: 0.36, depthWrite: false }),
  );
  edges.position.z = 0;
  bodyGroup.add(edges);
  const markMat = new THREE.MeshBasicMaterial({ color: 0xffffff, transparent: true, opacity: 0.28, depthWrite: false });
  for (const sx of [-1, 1]) for (const sy of [-1, 1]) {
    const mk = new THREE.Mesh(new THREE.PlaneGeometry(0.12, 0.014), markMat);
    mk.position.set(sx * (m.w / 2 - 0.12), sy * (m.h / 2 - 0.12), m.depth / 2 + 0.002);
    bodyGroup.add(mk);
  }
}

function buildBadgeBody(m) {
  const R = m.w / 2;
  const backMat = new THREE.MeshPhysicalMaterial({
    color: new THREE.Color('#c4ccd8'), metalness: 0.98, roughness: 0.26,
    clearcoat: 0.5, clearcoatRoughness: 0.2, envMapIntensity: 1.5,
  });
  const baseGeo = new THREE.CylinderGeometry(R * 0.985, R * 0.985, 0.12, 112, 1);
  baseGeo.rotateX(Math.PI / 2);
  const base = new THREE.Mesh(baseGeo, backMat);
  base.position.z = -0.075;
  bodyGroup.add(base);

  const wrapMat = new THREE.MeshPhysicalMaterial({
    color: new THREE.Color('#d8c08a'), metalness: 1.0, roughness: 0.22,
    clearcoat: 0.9, clearcoatRoughness: 0.15, envMapIntensity: 1.5, side: THREE.DoubleSide,
  });
  const wrapGeo = new THREE.CylinderGeometry(R * 1.012, R * 1.012, 0.18, 112, 1, true);
  wrapGeo.rotateX(Math.PI / 2);
  const wrap = new THREE.Mesh(wrapGeo, wrapMat);
  wrap.position.z = -0.025;
  bodyGroup.add(wrap);
  accentMaterials.push(wrapMat);

  const rimMat = new THREE.MeshPhysicalMaterial({
    color: new THREE.Color('#e6d2a1'), metalness: 1.0, roughness: 0.18,
    clearcoat: 1.0, clearcoatRoughness: 0.12, envMapIntensity: 1.7,
  });
  const rim = new THREE.Mesh(new THREE.TorusGeometry(R + 0.004, 0.055, 20, 144), rimMat);
  rim.position.z = 0.018;
  bodyGroup.add(rim);
  accentMaterials.push(rimMat);

  const grooveMat = new THREE.MeshPhysicalMaterial({
    color: new THREE.Color('#8d96a5'), metalness: 1.0, roughness: 0.32,
  });
  const groove = new THREE.Mesh(new THREE.TorusGeometry(R * 0.952, 0.007, 10, 144), grooveMat);
  groove.position.z = 0.055;
  bodyGroup.add(groove);

  const inner = new THREE.Mesh(
    new THREE.CircleGeometry(R * 0.985, 112),
    new THREE.MeshStandardMaterial({ color: new THREE.Color('#12151b'), metalness: 0.3, roughness: 0.48 }),
  );
  inner.position.z = -0.004;
  bodyGroup.add(inner);

  const arcMat = new THREE.MeshBasicMaterial({
    color: 0xfff6df, transparent: true, opacity: 0.5, blending: THREE.AdditiveBlending,
    depthWrite: false, toneMapped: false,
  });
  const arc = new THREE.Mesh(new THREE.TorusGeometry(R * 0.955, 0.036, 12, 56, Math.PI * 0.42), arcMat);
  arc.position.z = 0.085;
  arc.rotation.z = -0.55;
  arc.userData.fx = true;
  bodyGroup.add(arc);
  fxObjects.push(arc);
  carrierFx.push({ type: 'arc', mesh: arc });
}

function buildAcrylicBody(m) {
  const slabMat = new THREE.MeshPhysicalMaterial({
    color: new THREE.Color('#c3e8fa'), metalness: 0.0, roughness: 0.075,
    transparent: true, opacity: 0.20, clearcoat: 1.0, clearcoatRoughness: 0.04,
    envMapIntensity: 2.1, ior: 1.49, depthWrite: false,
  });
  const edgeMat = new THREE.MeshPhysicalMaterial({
    color: new THREE.Color('#e8fbff'), metalness: 0.0, roughness: 0.04,
    transparent: true, opacity: 0.52, clearcoat: 1.0, clearcoatRoughness: 0.03,
    envMapIntensity: 2.4, depthWrite: false,
  });
  const slabDepth = Math.max(0.03, m.depth - 0.024);
  const slabGeo = makeStandeeGeometry(m.w + 0.16, m.h + 0.08, slabDepth);
  const slab = new THREE.Mesh(slabGeo, [slabMat, edgeMat]);
  slab.position.z = 0;
  slab.renderOrder = 2;
  bodyGroup.add(slab);

  const baseMat = new THREE.MeshPhysicalMaterial({
    color: new THREE.Color('#171a21'), metalness: 0.72, roughness: 0.20,
    clearcoat: 1.0, clearcoatRoughness: 0.12, envMapIntensity: 1.2,
  });
  const base = new THREE.Mesh(new RoundedBoxGeometry(m.w * 0.62, 0.19, 0.66, 4, 0.05), baseMat);
  base.position.set(0, -m.h / 2 + 0.095, 0.06);
  bodyGroup.add(base);

  const lipMat = new THREE.MeshPhysicalMaterial({
    color: new THREE.Color('#2c313c'), metalness: 0.7, roughness: 0.26, clearcoat: 0.8, envMapIntensity: 1.1,
  });
  for (const dz of [0.080, -0.080]) {
    const lip = new THREE.Mesh(new RoundedBoxGeometry(m.w * 0.50, 0.075, 0.030, 3, 0.012), lipMat);
    lip.position.set(0, -m.h / 2 + 0.145, dz);
    bodyGroup.add(lip);
  }

  const stripMat = new THREE.MeshBasicMaterial({
    color: new THREE.Color('#3b6cf6'), transparent: true, opacity: 0.72,
    blending: THREE.AdditiveBlending, depthWrite: false, toneMapped: false,
  });
  accentMaterials.push(stripMat);
  for (const sx of [-1, 1]) {
    const strip = new THREE.Mesh(new THREE.BoxGeometry(0.011, m.h * 0.94, 0.022), stripMat);
    strip.position.set(sx * (m.w / 2 + 0.076), 0.005, 0);
    strip.renderOrder = 4;
    strip.userData.fx = true;
    bodyGroup.add(strip);
    fxObjects.push(strip);
  }
  const bottomStrip = new THREE.Mesh(new THREE.BoxGeometry(m.w + 0.15, 0.011, 0.022), stripMat);
  bottomStrip.position.set(0, -m.h / 2 + 0.045, 0);
  bottomStrip.renderOrder = 4;
  bottomStrip.userData.fx = true;
  bodyGroup.add(bottomStrip);
  fxObjects.push(bottomStrip);

  const plaque = new THREE.Mesh(
    new THREE.BoxGeometry(m.w * 0.48, 0.012, 0.012),
    new THREE.MeshBasicMaterial({ color: 0x3b6cf6, transparent: true, opacity: 0.8, toneMapped: false }),
  );
  plaque.position.set(0, -m.h / 2 + 0.19, 0.405);
  bodyGroup.add(plaque);
  accentMaterials.push(plaque.material);
}

function buildBoxBody(m) {
  if (m.id === 'gift_box' || m.kind === 'giftbox') {
    const faceLayer = (name) => state.layers.find((l) => l.face === name);
    const lidTex = faceLayer('lid')?.texture || state.faceTextures?.lid || null;
    const bodyTex = faceLayer('body')?.texture || state.faceTextures?.body || null;
    const wrapTex = faceLayer('wrap')?.texture || state.faceTextures?.wrap || null;
    const bodyMat = bodyTex ? (() => { const t = bodyTex.clone(); t.needsUpdate = true; return new THREE.MeshPhysicalMaterial({ map: t, roughness: 0.36, metalness: 0.14, clearcoat: 0.38, envMapIntensity: 0.85 }); })()
      : new THREE.MeshPhysicalMaterial({ color: new THREE.Color('#1e222d'), metalness: 0.14, roughness: 0.36, clearcoat: 0.34, clearcoatRoughness: 0.28, envMapIntensity: 0.72 });
    const lidMat = lidTex ? (() => { const t = lidTex.clone(); t.needsUpdate = true; return new THREE.MeshPhysicalMaterial({ map: t, roughness: 0.30, metalness: 0.18, clearcoat: 0.45, envMapIntensity: 0.9 }); })()
      : new THREE.MeshPhysicalMaterial({ color: new THREE.Color('#272c3a'), metalness: 0.18, roughness: 0.30, clearcoat: 0.45, envMapIntensity: 0.85 });
    const bodyH = m.h * 0.72;
    const body = new THREE.Mesh(new RoundedBoxGeometry(m.w, bodyH, m.depth, 4, m.radius), bodyMat);
    body.position.y = -m.h * 0.14;
    bodyGroup.add(body);
    const lidH = m.h * 0.34;
    const lid = new THREE.Mesh(new RoundedBoxGeometry(m.w + 0.07, lidH, m.depth + 0.07, 4, m.radius + 0.01), lidMat);
    lid.position.y = m.h * 0.33;
    bodyGroup.add(lid);
    const wrapMat = wrapTex ? (() => { const t = wrapTex.clone(); t.needsUpdate = true; fitTextureToAspect(t, (m.w + 0.10) / 0.06); return new THREE.MeshPhysicalMaterial({ map: t, roughness: 0.28, metalness: 0.55, clearcoat: 0.5, envMapIntensity: 1.1 }); })()
      : new THREE.MeshPhysicalMaterial({ color: new THREE.Color('#c9a55e'), metalness: 0.82, roughness: 0.24, clearcoat: 0.5, envMapIntensity: 1.15 });
    const wrap = new THREE.Mesh(new RoundedBoxGeometry(m.w + 0.092, 0.06, m.depth + 0.092, 3, 0.02), wrapMat);
    wrap.position.y = m.h * 0.16;
    bodyGroup.add(wrap);
    accentMaterials.push(wrapMat);
    const seamMat = new THREE.LineBasicMaterial({ color: 0xe2c275, transparent: true, opacity: 0.38, depthWrite: false });
    const seamGeo = new THREE.EdgesGeometry(new RoundedBoxGeometry(m.w + 0.071, lidH, m.depth + 0.071, 2, m.radius + 0.01), 24);
    const seam = new THREE.LineSegments(seamGeo, seamMat);
    seam.position.y = m.h * 0.33;
    bodyGroup.add(seam);
    for (const sx of [-1, 1]) for (const sz of [-1, 1]) {
      const corner = new THREE.Mesh(new THREE.BoxGeometry(0.014, lidH * 0.96, 0.014),
        new THREE.MeshBasicMaterial({ color: 0xffe6ad, transparent: true, opacity: 0.55, toneMapped: false }));
      corner.position.set(sx * (m.w / 2 + 0.035), m.h * 0.33, sz * (m.depth / 2 + 0.035));
      bodyGroup.add(corner);
    }
    return;
  }

  const faceLayer = (name) => state.layers.find((l) => l.face === name);
  const sideTex = faceLayer('side')?.texture || state.faceTextures?.side || null;
  const topTex = faceLayer('top')?.texture || state.faceTextures?.top || null;
  const backTex = faceLayer('back')?.texture || state.faceTextures?.back || null;
  const frontTex = faceLayer('front')?.texture || null;
  const baseMat = new THREE.MeshPhysicalMaterial({
    color: new THREE.Color('#e9e4d8'), metalness: 0.03, roughness: 0.60,
    clearcoat: 0.12, clearcoatRoughness: 0.35, envMapIntensity: 0.5,
  });
  const box = new THREE.Mesh(new RoundedBoxGeometry(m.w, m.h, m.depth, 3, m.radius), baseMat);
  bodyGroup.add(box);
  const eps = 0.004;
  const front = boxFacePlane(m.w, m.h, frontTex, '#f1ede3', 0.62);
  front.position.z = m.depth / 2 + eps;
  bodyGroup.add(front);
  const back = boxFacePlane(m.w, m.h, backTex, '#dcd6c8', 0.66);
  back.position.z = -m.depth / 2 - eps; back.rotation.y = Math.PI;
  bodyGroup.add(back);
  const right = boxFacePlane(m.depth, m.h, sideTex, '#e4dfd2', 0.64);
  right.position.x = m.w / 2 + eps; right.rotation.y = Math.PI / 2;
  bodyGroup.add(right);
  const left = boxFacePlane(m.depth, m.h, sideTex, '#e4dfd2', 0.64);
  left.position.x = -m.w / 2 - eps; left.rotation.y = -Math.PI / 2;
  bodyGroup.add(left);
  const top = boxFacePlane(m.w, m.depth, topTex, '#f6f2e8', 0.60);
  top.position.y = m.h / 2 + eps; top.rotation.x = -Math.PI / 2;
  bodyGroup.add(top);
  const bottom = boxFacePlane(m.w, m.depth, null, '#d6d0c2', 0.7);
  bottom.position.y = -m.h / 2 - eps; bottom.rotation.x = Math.PI / 2;
  bodyGroup.add(bottom);
  const seamMat = new THREE.LineBasicMaterial({ color: 0xb5aea0, transparent: true, opacity: 0.52, depthWrite: false });
  bodyGroup.add(new THREE.LineSegments(new THREE.EdgesGeometry(box.geometry, 26), seamMat));
  for (const sx of [-1, 1]) {
    const fold = new THREE.Mesh(new THREE.BoxGeometry(0.012, m.h * 0.985, 0.012),
      new THREE.MeshBasicMaterial({ color: 0x8f887a, transparent: true, opacity: 0.42, toneMapped: false }));
    fold.position.set(sx * (m.w / 2 + 0.003), 0, m.depth / 2 + 0.004);
    bodyGroup.add(fold);
  }
  const foldTop = new THREE.Mesh(new THREE.BoxGeometry(m.w * 0.985, 0.012, 0.012),
    new THREE.MeshBasicMaterial({ color: 0x8f887a, transparent: true, opacity: 0.42, toneMapped: false }));
  foldTop.position.set(0, m.h / 2 - 0.02, m.depth / 2 + 0.004);
  bodyGroup.add(foldTop);
}

function buildPouchBody(m) {
  const pouchMat = new THREE.MeshPhysicalMaterial({
    color: new THREE.Color('#e4e7ec'), metalness: 0.30, roughness: 0.34,
    clearcoat: 0.42, clearcoatRoughness: 0.24, envMapIntensity: 1.05,
    side: THREE.DoubleSide,
  });
  const frontGeo = makePouchGeometry(m.w, m.h, m, 30, 40, 1, -m.h / 2, m.h / 2, 0);
  const front = new THREE.Mesh(frontGeo, pouchMat);
  bodyGroup.add(front);
  const backGeo = makePouchGeometry(m.w, m.h, m, 30, 40, -1, -m.h / 2, m.h / 2, 0);
  const back = new THREE.Mesh(backGeo, pouchMat);
  bodyGroup.add(back);

  const seamMat = new THREE.MeshPhysicalMaterial({ color: new THREE.Color('#cfd6e0'), metalness: 0.35, roughness: 0.34, clearcoat: 0.25 });
  for (const sx of [-1, 1]) {
    const sideSeam = new THREE.Mesh(new THREE.BoxGeometry(0.028, m.h * 0.98, 0.022), seamMat);
    sideSeam.position.set(sx * (m.w / 2 - 0.014), 0, 0);
    bodyGroup.add(sideSeam);
  }

  const sealMat = new THREE.MeshPhysicalMaterial({ color: new THREE.Color('#cfd6e0'), metalness: 0.55, roughness: 0.28, clearcoat: 0.3 });
  const sealH = m.h * 0.085;
  const seal = new THREE.Mesh(new THREE.BoxGeometry(m.w * 0.985, sealH, 0.035), sealMat);
  seal.position.set(0, m.h / 2 - sealH / 2, 0);
  bodyGroup.add(seal);
  for (let i = 0; i < 3; i++) {
    const rib = new THREE.Mesh(new THREE.BoxGeometry(m.w * 0.96, 0.008, 0.042),
      new THREE.MeshBasicMaterial({ color: 0x9aa3b1, transparent: true, opacity: 0.5, toneMapped: false }));
    rib.position.set(0, m.h / 2 - sealH * (0.25 + i * 0.25), 0);
    bodyGroup.add(rib);
  }
  const gussetMat = new THREE.MeshPhysicalMaterial({ color: new THREE.Color('#d6dbe4'), metalness: 0.3, roughness: 0.4, clearcoat: 0.2 });
  const gusset = new THREE.Mesh(new THREE.CylinderGeometry(m.w * 0.5, m.w * 0.47, 0.055, 48, 1), gussetMat);
  gusset.scale.z = Math.max(0.28, (m.depth * 0.55) / (m.w * 0.5));
  gusset.position.y = -m.h / 2 + 0.028;
  bodyGroup.add(gusset);
  const crease = new THREE.Mesh(new THREE.BoxGeometry(m.w * 0.9, 0.01, m.depth * 0.42),
    new THREE.MeshBasicMaterial({ color: 0xaeb6c4, transparent: true, opacity: 0.45, toneMapped: false }));
  crease.position.y = -m.h / 2 + 0.07;
  bodyGroup.add(crease);
}

function buildBottleBody(m) {
  const R = m.depth / 2;
  const glassMat = new THREE.MeshPhysicalMaterial({
    color: new THREE.Color('#e9eef5'), metalness: 0.06, roughness: 0.16,
    transmission: 0.35, transparent: true, opacity: 0.92, clearcoat: 1.0,
    clearcoatRoughness: 0.06, envMapIntensity: 1.4,
  });
  const cylH = m.h * 0.72;
  const cyl = new THREE.Mesh(new THREE.CylinderGeometry(R, R * 0.98, cylH, 72, 1), glassMat);
  cyl.position.y = -m.h * 0.14;
  bodyGroup.add(cyl);

  const shoulder = new THREE.Mesh(new THREE.CylinderGeometry(R * 0.38, R, m.h * 0.14, 72, 1), glassMat);
  shoulder.position.y = m.h * 0.29;
  bodyGroup.add(shoulder);

  const capMat = new THREE.MeshPhysicalMaterial({
    color: new THREE.Color('#1a1d24'), metalness: 0.72, roughness: 0.24,
    clearcoat: 0.65, envMapIntensity: 1.25,
  });
  const cap = new THREE.Mesh(new THREE.CylinderGeometry(R * 0.40, R * 0.40, m.h * 0.15, 64, 1), capMat);
  cap.position.y = m.h * 0.43;
  bodyGroup.add(cap);

  const ringMat = new THREE.MeshBasicMaterial({ color: 0xdfe8f5, transparent: true, opacity: 0.22, depthWrite: false });
  for (const y of [-m.h * 0.50, m.h * 0.125]) {
    const ring = new THREE.Mesh(new THREE.TorusGeometry(R * 1.001, 0.008, 8, 72), ringMat);
    ring.rotation.x = Math.PI / 2;
    ring.position.y = y;
    bodyGroup.add(ring);
  }
}

function makeCurvedLabelGeometry(radius, height, arcAngle = Math.PI * 0.82) {
  const geo = new THREE.CylinderGeometry(radius, radius, height, 64, 1, true, -arcAngle / 2, arcAngle);
  return geo;
}

// ── V2.3.1 R6: Quicksand block (流麻砖) builders ──────────────────────────────
function disposeCarrierSystems() {
  if (quicksandSystem) { quicksandSystem.dispose(); quicksandSystem = null; }
  if (parallaxSystem) { parallaxSystem.dispose(); parallaxSystem = null; }
  for (const tex of parallaxTextures) tex.dispose?.();
  parallaxTextures = [];
}

function resetCarrierRig() {
  const t = state.tilt;
  t.x = 0; t.y = 0; t.z = 0;
  t.goalX = 0; t.goalY = 0; t.goalZ = 0;
  const p = state.parallax;
  p.flip = false; p.flipAngle = 0; p.goalFlip = 0;
  if (productGroup) productGroup.rotation.set(0, 0, 0);
  if (dom.btnFlipCard) dom.btnFlipCard.textContent = '翻面查看背面（180°）';
  if (dom.btnFlipFlat) dom.btnFlipFlat.textContent = '翻面查看背面（180°）';
}

function buildQuicksandBody(m) {
  const depth = m.depth;
  const maxCavity = Math.max(0.14, Math.min(0.28, depth - 0.18));
  const cd = Math.min(state.quicksand.cavity, maxCavity);
  const cz = Math.max(0.04, cd / 2);
  const printZ = -cz - 0.012;
  const outerMat = new THREE.MeshPhysicalMaterial({
    color: new THREE.Color('#f4f8fd'), metalness: 0.0, roughness: 0.018,
    transparent: true, opacity: 0.075, clearcoat: 1.0, clearcoatRoughness: 0.012,
    envMapIntensity: 2.0, ior: 1.50, depthWrite: false,
  });
  const block = new THREE.Mesh(new RoundedBoxGeometry(m.w + 0.04, m.h + 0.04, depth, 5, m.radius), outerMat);
  block.renderOrder = 1;
  bodyGroup.add(block);

  const edgeMat = new THREE.MeshPhysicalMaterial({
    color: new THREE.Color('#f7fbff'), metalness: 0.0, roughness: 0.025,
    transparent: true, opacity: 0.34, clearcoat: 1.0, clearcoatRoughness: 0.02,
    envMapIntensity: 2.4, depthWrite: false,
  });
  const edges = new THREE.LineSegments(
    new THREE.EdgesGeometry(new RoundedBoxGeometry(m.w + 0.04, m.h + 0.04, depth, 3, m.radius), 26),
    new THREE.LineBasicMaterial({ color: 0xf4f9ff, transparent: true, opacity: 0.34, depthWrite: false }),
  );
  edges.renderOrder = 48;
  bodyGroup.add(edges);

  // slim crystal side walls (9–10mm block reads thin and clear, not a frosted brick)
  for (const sx of [-1, 1]) {
    const wall = new THREE.Mesh(
      new RoundedBoxGeometry(0.05, m.h * 0.93, depth * 0.90, 3, 0.03),
      edgeMat,
    );
    wall.position.x = sx * (m.w / 2 - 0.008);
    wall.renderOrder = 42;
    bodyGroup.add(wall);
  }

  // neutral light backing plate + back print of the primary poster
  const backMat = new THREE.MeshPhysicalMaterial({
    color: new THREE.Color('#f1f4f8'), metalness: 0.0, roughness: 0.34,
    transparent: true, opacity: 0.16, clearcoat: 0.4, envMapIntensity: 0.8, depthWrite: false,
  });
  const backPlate = new THREE.Mesh(new RoundedBoxGeometry(m.w - 0.28, m.h - 0.28, 0.012, 2, 0.20), backMat);
  backPlate.position.z = printZ - 0.014;
  backPlate.renderOrder = 3;
  bodyGroup.add(backPlate);

  const primary = [...state.layers]
    .filter((l) => l.texture?.image)
    .sort((a, b) => (a.z - b.z) || (a.index - b.index))
    .pop();
  if (primary?.texture) {
    const backGeo = makeRoundedPlane(m.w - 0.42, m.h - 0.42, Math.max(0.08, m.radius - 0.1), 10);
    const backPrintMat = new THREE.MeshBasicMaterial({
      map: primary.texture, transparent: true, opacity: 1.0, depthWrite: false, toneMapped: true,
    });
    const backPrint = new THREE.Mesh(backGeo, backPrintMat);
    backPrint.rotation.y = Math.PI;
    backPrint.position.z = printZ - 0.004;
    backPrint.renderOrder = 4;
    bodyGroup.add(backPrint);
  }

  // inner sealed gasket groove (内封边微槽)
  const grooveMat = new THREE.MeshBasicMaterial({
    color: new THREE.Color('#ffffff'), transparent: true, opacity: 0.20,
    blending: THREE.AdditiveBlending, depthWrite: false, toneMapped: false,
  });
  const groove = new THREE.Mesh(
    makeRoundedFrameGeometry(m.w - 0.26, m.h - 0.26, Math.max(0.10, m.radius - 0.08), 0.008, 12),
    grooveMat,
  );
  groove.position.z = depth / 2 - 0.006;
  groove.renderOrder = 44;
  bodyGroup.add(groove);

  // ultra-thin clear-coat window: only a faint sheen, no milky veil
  const glazeMat = new THREE.MeshPhysicalMaterial({
    color: new THREE.Color('#ffffff'), metalness: 0.0, roughness: 0.015,
    transparent: true, opacity: 0.020, clearcoat: 1.0, clearcoatRoughness: 0.012,
    envMapIntensity: 2.2, depthWrite: false,
  });
  const glaze = new THREE.Mesh(
    makeRoundedPlane(m.w - 0.06, m.h - 0.06, Math.max(0.06, m.radius - 0.02), 12),
    glazeMat,
  );
  glaze.position.z = depth / 2 + 0.002;
  glaze.renderOrder = 46;
  bodyGroup.add(glaze);

  const rimMat = new THREE.MeshBasicMaterial({
    color: new THREE.Color('#ffffff'), transparent: true, opacity: 0.16,
    blending: THREE.AdditiveBlending, depthWrite: false, toneMapped: false,
  });
  const rim = new THREE.Mesh(
    makeRoundedFrameGeometry(m.w + 0.02, m.h + 0.02, m.radius + 0.01, 0.018, 14),
    rimMat,
  );
  rim.position.z = depth / 2 + 0.006;
  rim.renderOrder = 47;
  bodyGroup.add(rim);
  fxObjects.push(rim);
  carrierFx.push({ type: 'glaze', mesh: rim });

  // optional crystal display cradle (lives on the non-rotating platform)
  if (platformGroup) {
    const cradleMat = new THREE.MeshPhysicalMaterial({
      color: new THREE.Color('#eef2f7'), metalness: 0.0, roughness: 0.04,
      transparent: true, opacity: 0.14, clearcoat: 1.0, envMapIntensity: 2.0, depthWrite: false,
    });
    const cradle = new THREE.Mesh(
      new RoundedBoxGeometry(m.w * 0.86, 0.07, m.depth * 0.88, 3, 0.04),
      cradleMat,
    );
    cradle.position.set(0, PLATFORM_TOP + 0.04, 0);
    cradle.renderOrder = 5;
    platformGroup.add(cradle);
  }

  quicksandSystem = new QuicksandSystem(state.quicksand);
  quicksandSystem.build(m, bodyGroup);
  quicksandSystem.setVisible(state.effects);
}

function buildQuicksandLayers(m) {
  state.carrierInfo = {};
  const artW = m.w - 0.42;
  const artH = m.h - 0.42;
  const geo = makeRoundedPlane(artW, artH, Math.max(0.08, m.radius - 0.12), 12);
  currentLayerGeometry = geo;
  const targetAspect = artW / artH;
  const sorted = [...state.layers].sort((a, b) => (a.z - b.z) || (a.index - b.index));
  sorted.forEach((layer, idx) => {
    if (!layer.material) return;
    updateLayerUv(layer, targetAspect);
    const mesh = new THREE.Mesh(geo, layer.material);
    mesh.frustumCulled = false;
    mesh.userData.layerId = layer.id;
    mesh.renderOrder = 30 + idx;
    layer.mesh = mesh;
    layerGroup.add(mesh);
  });
  const qs = quicksandSystem?.getState();
  state.carrierInfo = {
    kind: 'quicksand',
    width: m.w, height: m.h, depth: m.depth,
    art_width: artW, art_height: artH,
    cavity_half: qs?.cavity_half || [],
    cavity_depth: state.quicksand.cavity,
    print_z: qs?.print_z ?? -0.06,
    particle_count: qs?.particle_count || 0,
    palette: state.quicksand.palette,
  };
}

// ── V2.3.1 R6: 3D parallax holo card builders ────────────────────────────────
function roleForParallaxLayer(layer, idx, total) {
  const key = `${layer.id} ${layer.name} ${layer.nameZh || ''}`.toLowerCase();
  if (/(^|[_\-\s])(bg|back|backdrop|background)([_\-\s]|$)|底纹|背景/.test(key)) return 'bg';
  if (/hero|subject|char|立绘|角色|主体/.test(key)) return 'hero';
  if (/spark|star|effect|fx|dust|装饰|星尘|特效/.test(key)) return 'effects';
  if (/frame|border|foil|title|text|花框|边框|文字/.test(key)) return 'frame';
  if (total <= 1) return 'hero';
  const rank = idx / Math.max(1, total - 1);
  if (rank <= 0.25) return 'bg';
  if (rank >= 0.75) return 'effects';
  return 'hero';
}

function buildParallaxBody(m) {
  const slabMat = new THREE.MeshPhysicalMaterial({
    color: new THREE.Color('#f4f5f7'), metalness: 0.04, roughness: 0.20,
    clearcoat: 0.80, clearcoatRoughness: 0.10, envMapIntensity: 1.25,
  });
  // R7: slab sits slightly behind z=0 so the 4 shader planes (z≈0.004–0.006)
  // print cleanly on its front face while the total stack stays < 0.016 thick.
  const slabDepth = Math.max(0.004, m.depth * 0.72);
  const slabZ = -m.depth * 0.14;
  const slabGeo = makeRoundedSlabGeometry(m.w + 0.02, m.h + 0.02, slabDepth, m.radius, 0.001);
  const slab = new THREE.Mesh(slabGeo, slabMat);
  slab.position.z = slabZ;
  slab.renderOrder = 1;
  bodyGroup.add(slab);

  const rimMat = new THREE.MeshPhysicalMaterial({
    color: new THREE.Color('#8faeff'), metalness: 0.72, roughness: 0.26,
    clearcoat: 0.65, envMapIntensity: 1.3, transparent: true, opacity: 0.72,
  });
  accentMaterials.push(rimMat);
  const rim = new THREE.Mesh(
    makeRoundedFrameGeometry(m.w + 0.012, m.h + 0.012, m.radius + 0.004, 0.010, 14),
    rimMat,
  );
  rim.position.z = 0.0048 + 0.28 * 0.004 + 0.0006;
  rim.renderOrder = 41;
  bodyGroup.add(rim);

  const edge = new THREE.LineSegments(
    new THREE.EdgesGeometry(slabGeo, 30),
    new THREE.LineBasicMaterial({ color: 0xf4ead2, transparent: true, opacity: 0.26, depthWrite: false }),
  );
  edge.position.z = slabZ;
  bodyGroup.add(edge);
}

function isExplicitBackLayer(layer) {
  if (!layer) return false;
  if (layer.face === 'back') return true;
  const id = String(layer.id || '').trim().toLowerCase();
  const name = String(layer.name || '').trim().toLowerCase();
  const zh = String(layer.nameZh || '').trim().toLowerCase();
  if (/^(back|reverse|card_back|card-back|背面|卡背)$/.test(id)) return true;
  if (/^(back|reverse|背面|卡背)$/.test(name) || /^(背面|卡背)$/.test(zh)) return true;
  return false;
}

function buildParallaxLayers(m) {
  state.carrierInfo = {};
  const artW = m.w - 0.05;
  const artH = m.h - 0.05;
  const aspect = artW / artH;
  const geo = makeRoundedPlane(artW, artH, Math.max(0.10, m.radius - 0.02), 14);
  currentLayerGeometry = geo;
  const sorted = [...state.layers]
    .filter((l) => l.texture?.image && !isExplicitBackLayer(l))
    .sort((a, b) => (a.z - b.z) || (a.index - b.index));
  const entries = [];
  let sourceMode = 'layered';
  let textureSize = null;
  let diagTexture = null;
  const renderOrderFor = { bg: 18, frame: 19, hero: 20, effects: 21 };

  // R7: every depth plane sits 0.3–0.6mm in front of the thin slab front face;
  // the 3D depth comes from the shared-UV shader parallax, not wide mesh gaps.
  const baseZ = (depth) => 0.0048 + depth * 0.004;
  const addMesh = (role, kind, depth, material, opts = {}) => {
    const mesh = new THREE.Mesh(geo, material);
    mesh.frustumCulled = false;
    mesh.renderOrder = renderOrderFor[role] ?? 20;
    mesh.position.z = baseZ(depth);
    layerGroup.add(mesh);
    entries.push({
      role, kind, depth, mesh, material,
      hasMap: !!opts.hasMap, layer: opts.layer || null,
    });
    return mesh;
  };
  const applyOpts = (mat) => {
    if (!mat?.uniforms) return;
    const u = mat.uniforms;
    u.uParallax.value = state.parallax.parallax;
    u.uHolo.value = state.parallax.holo;
    u.uSparkle.value = state.parallax.sparkle;
    u.uFinish.value = FINISH_INDEX[state.parallax.finish] ?? 0;
    u.uAspect.value = aspect;
  };
  const applyTexFit = (mat, tex) => {
    const img = tex?.image;
    if (!img?.width || !mat?.uniforms) return;
    const fit = fitUvForAspect(img.width, img.height, aspect);
    mat.uniforms.uUvScale.value.set(fit.sx, fit.sy);
    mat.uniforms.uUvOffset.value.set(fit.ox, fit.oy);
  };

  if (sorted.length <= 1) {
    // Studio single image -> auto pseudo depth stack (HD 1440–2048px plates)
    sourceMode = 'pseudo';
    const primary = sorted[0] || state.layers[0];
    const { bgTexture, heroTexture, textures, width, height } = buildPseudoTextures(primary, aspect);
    parallaxTextures.push(...textures);
    if (width && height) textureSize = [width, height];
    diagTexture = heroTexture || bgTexture || null;
    for (const def of PARALLAX_ROLES) {
      let mat;
      const hasMap = def.role === 'bg' || def.role === 'hero';
      if (def.role === 'bg') {
        mat = createParallaxMaterial({ map: bgTexture, hasMap: !!bgTexture, kind: def.kind, depth: def.depth, opacity: 1, aspect });
        applyTexFit(mat, bgTexture);
      } else if (def.role === 'hero') {
        mat = createParallaxMaterial({ map: heroTexture, hasMap: !!heroTexture, kind: def.kind, depth: def.depth, opacity: 1, aspect });
        applyTexFit(mat, heroTexture);
      } else {
        mat = createParallaxMaterial({ map: null, hasMap: false, kind: def.kind, depth: def.depth, opacity: 1, aspect });
      }
      applyOpts(mat);
      const mesh = addMesh(def.role, def.kind, def.depth, mat, { hasMap });
      if (def.role === 'hero' && primary) {
        primary.pxMesh = mesh;
        primary.pxMaterial = mat;
      }
    }
  } else {
    const used = new Set();
    const perLayer = sorted.map((layer, idx) => {
      let role = roleForParallaxLayer(layer, idx, sorted.length);
      if (used.has(role)) {
        const order = ['bg', 'hero', 'effects', 'frame'];
        role = order.find((r) => !used.has(r)) || role;
      }
      used.add(role);
      return { layer, role };
    });
    for (const { layer, role } of perLayer) {
      const def = PARALLAX_ROLES.find((r) => r.role === role) || PARALLAX_ROLES[1];
      const img = layer.texture.image;
      const fit = fitUvForAspect(img.width, img.height, aspect);
      const mat = createParallaxMaterial({
        map: layer.texture, hasMap: true, kind: def.kind, depth: def.depth,
        opacity: def.opacity, aspect,
      });
      mat.uniforms.uUvScale.value.set(fit.sx, fit.sy);
      mat.uniforms.uUvOffset.value.set(fit.ox, fit.oy);
      applyOpts(mat);
      const mesh = addMesh(role, def.kind, def.depth, mat, { hasMap: true, layer });
      layer.pxMesh = mesh;
      layer.pxMaterial = mat;
      layer.mesh = mesh;
      if (!textureSize && img?.width) textureSize = [img.width, img.height];
      if (!diagTexture) diagTexture = layer.texture;
    }
    for (const def of PARALLAX_ROLES) {
      if (used.has(def.role)) continue;
      const mat = createParallaxMaterial({ map: null, hasMap: false, kind: def.kind, depth: def.depth, opacity: 1, aspect });
      applyOpts(mat);
      addMesh(def.role, def.kind, def.depth, mat, { hasMap: false });
    }
  }

  // back plate (visible when flipped 180°): pure matte-white paper by default;
  // only an explicitly supplied back image/face is attached here.
  const backLayer = state.layers.find((l) => l.texture?.image && isExplicitBackLayer(l)) || null;
  const customBackTex = state.faceTextures?.back || backLayer?.texture || null;
  let backMode = 'plain-paper';
  let backMat;
  if (customBackTex) {
    backMode = 'custom';
    backMat = new THREE.MeshStandardMaterial({
      map: customBackTex, color: 0xffffff, roughness: 0.88, metalness: 0.0, envMapIntensity: 0.20,
      side: THREE.FrontSide,
    });
  } else {
    backMat = new THREE.MeshStandardMaterial({
      color: 0xfbfbfb, roughness: 0.94, metalness: 0.0, envMapIntensity: 0.15,
      side: THREE.FrontSide,
    });
  }
  backMat.name = `ParallaxCardBack:${backMode}`;
  const backGeo = makeRoundedPlane(artW, artH, Math.max(0.10, m.radius - 0.02), 14);
  const backMesh = new THREE.Mesh(backGeo, backMat);
  backMesh.rotation.y = Math.PI;
  backMesh.position.z = -(m.depth / 2 + 0.0015);
  backMesh.renderOrder = 16;
  backMesh.frustumCulled = false;
  layerGroup.add(backMesh);
  entries.push({
    role: 'back', kind: 4, depth: 0, mesh: backMesh, material: backMat,
    hasMap: !!customBackTex, layer: backLayer, backMode,
  });

  parallaxSystem = new ParallaxCardSystem({
    entries: entries.map((e) => ({
      role: e.role, kind: e.kind, depth: e.depth, mesh: e.mesh, material: e.material,
      hasMap: e.hasMap, layerId: e.layer?.id || '', backMode: e.backMode || 'plain-paper',
    })),
    options: state.parallax, aspect, sourceMode,
  });
  parallaxSystem.setEffects(state.effects);
  const maxAniso = (renderer && renderer.capabilities) ? renderer.capabilities.getMaxAnisotropy() : 1;
  state.carrierInfo = {
    kind: 'parallax',
    width: m.w, height: m.h, depth: m.depth,
    art_width: artW, art_height: artH, aspect,
    source_mode: sourceMode,
    layer_roles: entries.filter((e) => e.role !== 'back').map((e) => ({ role: e.role, depth: e.depth })),
    finish: state.parallax.finish,
    back_mode: backMode,
    back_info: {
      mode: backMode,
      type: backMat.type,
      color: '#fbfbfb',
      roughness: backMat.roughness,
      metalness: backMat.metalness,
      envMapIntensity: backMat.envMapIntensity,
      has_map: !!customBackTex,
      has_holo: false,
    },
    texture_size: textureSize,
    texture_info: {
      anisotropy: diagTexture ? diagTexture.anisotropy : 0,
      max_anisotropy: maxAniso,
      color_space: diagTexture && diagTexture.colorSpace === THREE.SRGBColorSpace ? 'srgb' : String(diagTexture?.colorSpace || ''),
      min_filter: diagTexture && diagTexture.minFilter === THREE.LinearMipmapLinearFilter ? 'LinearMipmapLinearFilter' : String(diagTexture?.minFilter ?? ''),
      mag_filter: diagTexture && diagTexture.magFilter === THREE.LinearFilter ? 'LinearFilter' : String(diagTexture?.magFilter ?? ''),
    },
  };
}

function buildLayerMeshes(m) {
  if (m.kind === 'quicksand') { buildQuicksandLayers(m); return; }
  if (m.kind === 'parallax') { buildParallaxLayers(m); return; }
  state.carrierInfo = {};
  const frontLayers = state.layers.filter((l) => !(m.id === 'folding_box' && l.face && l.face !== 'front'));
  const primary = frontLayers.find((l) => l.material) || frontLayers[0] || state.layers[0];
  let artW, artH, targetAspect, geo;
  if (m.kind === 'badge') {
    geo = makeDomeDisc(m.w * 0.492, 0.155, 128);
    artW = m.w; artH = m.h; targetAspect = 1;
  } else if (m.id === 'laser_ticket') {
    artW = m.w * 0.986;
    artH = m.h * 0.986;
    geo = makeRoundedPlane(artW, artH, m.radius, 10);
    targetAspect = m.artAspect;
    state.carrierInfo = {
      width: m.w, height: m.h, art_width: artW, art_height: artH,
      source_width: primary?.texture?.image?.width, source_height: primary?.texture?.image?.height,
      aspect: targetAspect,
    };
  } else if (m.kind === 'bottle') {
    const R = m.depth / 2 + 0.014;
    artH = m.h * 0.52;
    const img = primary?.texture?.image;
    const imgAspect = img && img.height ? img.width / img.height : 1.4;
    const arcMax = Math.PI * 2 * 0.90;
    const rawArc = (artH * imgAspect) / R;
    const arc = clamp(rawArc, Math.PI * 0.28, arcMax);
    geo = makeCurvedLabelGeometry(R, artH, arc);
    targetAspect = (arc * R) / artH;
    state.carrierInfo = {
      radius: +R.toFixed(4), arc_rad: +arc.toFixed(4),
      arc_deg: +(arc * 180 / Math.PI).toFixed(1), coverage: +(arc / (2 * Math.PI)).toFixed(3),
      label_width: +(arc * R).toFixed(3), label_height: +artH.toFixed(3), clamped: rawArc > arcMax,
    };
  } else if (m.kind === 'pouch') {
    artW = m.w - 0.12; artH = m.h * 0.775;
    const yMin = -m.h / 2 + m.h * 0.075;
    const yMax = m.h / 2 - m.h * 0.12;
    geo = makePouchGeometry(artW, artH, m, 28, 36, 1, yMin, yMax, 0.007);
    targetAspect = artW / artH;
  } else {
    const flatInset = m.id === 'poster_print' ? 0.010 : (m.kind === 'box' || m.kind === 'giftbox') ? 0.035 : 0.022;
    artW = m.w - flatInset * 2;
    artH = m.h - flatInset * 2;
    geo = makeRoundedPlane(artW, artH, Math.max(0.012, Math.min(m.radius, 0.12) - flatInset * 0.2), 10);
    targetAspect = artW / artH;
  }
  currentLayerGeometry = geo;

  frontLayers.forEach((layer, idx) => {
    if (!layer.material) return;
    updateLayerUv(layer, targetAspect);
    if (m.kind === 'clear') {
      const maskTex = makeWhiteInkMask(layer.texture);
      const backMat = new THREE.MeshStandardMaterial({
        color: 0xffffff, alphaMap: maskTex || undefined, transparent: true, alphaTest: 0.02,
        roughness: 0.94, metalness: 0.0, depthWrite: false,
      });
      const backing = new THREE.Mesh(geo, backMat);
      backing.renderOrder = 20 + idx;
      backing.visible = layer.visible !== false;
      bodyGroup.add(backing);
      layer.backingMesh = backing;
      layer._whiteMaskTex = maskTex;
    }
    const mesh = new THREE.Mesh(geo, layer.material);
    mesh.visible = layer.visible !== false;
    mesh.frustumCulled = false;
    mesh.userData.layerId = layer.id;
    if (m.kind === 'bottle') mesh.position.y = -m.h * 0.14;
    if (m.kind === 'pouch') mesh.position.set(0, 0, 0);
    layer.mesh = mesh;
    layerGroup.add(mesh);
  });
  state.carrierInfo = {
    width: m.w, height: m.h, depth: m.depth, kind: m.kind,
    ...(state.carrierInfo || {}),
  };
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
  const sorted = [...state.layers].sort((a, b) => (a.z - b.z) || (a.index - b.index));
  if (m.kind === 'quicksand') {
    const printZ = quicksandSystem ? quicksandSystem.printZ : -0.06;
    sorted.forEach((layer, i) => {
      if (!layer.mesh) return;
      layer.mesh.position.set(0, 0, printZ + i * 0.0012);
      layer.mesh.renderOrder = 30 + i;
      layer.mesh.visible = layer.visible !== false;
    });
    return;
  }
  if (m.kind === 'parallax') {
    sorted.forEach((layer) => {
      if (!layer.pxMesh || !layer.pxMaterial) return;
      const depth = layer.pxMaterial.uniforms.uDepth.value;
      layer.pxMesh.position.z = 0.0048 + depth * 0.004;
      layer.pxMesh.visible = layer.visible !== false;
    });
    return;
  }
  if (m.kind === 'bottle') {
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
  if (m.kind === 'pouch') {
    sorted.forEach((layer, i) => {
      if (!layer.mesh) return;
      layer.mesh.position.set(0, 0, i * 0.0016);
      layer.mesh.renderOrder = 30 + i;
      layer.mesh.visible = layer.visible !== false;
    });
    return;
  }
  let base, range;
  if (m.kind === 'clear') { base = m.depth / 2 + 0.001; range = 0.003; }
  else if (m.kind === 'badge') { base = 0.032; range = 0.052; }
  else if (m.kind === 'acrylic') { base = m.depth / 2 + 0.002; range = 0.004; }
  else if (m.kind === 'box') { base = m.depth / 2 + 0.010; range = 0.055; }
  else if (m.kind === 'giftbox') { base = (m.depth + 0.07) / 2 + 0.014; range = 0.06; }
  else { base = m.depth / 2 + 0.0015; range = Math.min(0.006, Math.max(0.002, m.depth * 0.35)); }
  sorted.forEach((layer, i) => {
    if (!layer.mesh) return;
    const offset = state.parallax ? layer.z * range : i * 0.0012;
    const z = base + offset;
    layer.mesh.position.z = z;
    layer.mesh.renderOrder = 30 + i;
    layer.mesh.visible = layer.visible !== false;
    if (layer.backingMesh) {
      layer.backingMesh.position.set(layer.mesh.position.x, layer.mesh.position.y, z - 0.003);
      layer.backingMesh.visible = layer.visible !== false;
    }
  });
}

function updateCarrierFx(time) {
  if (!state.effects) return;
  const theta = orbit ? orbit.theta : 0;
  for (const fx of carrierFx) {
    if (fx.type === 'holo') {
      const mat = fx.mesh.material;
      mat.opacity = 0.14 + 0.24 * (0.5 + 0.5 * Math.sin(time * 1.35 + theta * 2.6));
      const tex = mat.map;
      if (tex) {
        tex.offset.x = -((time * 0.16) % 1) * 0.85;
        tex.offset.y = theta * 0.18;
        tex.rotation = 0.35 + theta * 0.22;
      }
    } else if (fx.type === 'arc') {
      fx.mesh.material.opacity = 0.28 + 0.55 * Math.max(0, Math.cos(theta * 1.2 + 0.55 + time * 0.25));
      fx.mesh.rotation.z = -0.55 + theta * 0.35 + Math.sin(time * 0.6) * 0.06;
    } else if (fx.type === 'glaze') {
      fx.mesh.material.opacity = 0.08 + 0.08 * (0.5 + 0.5 * Math.sin(time * 0.9 + theta * 2.2));
    }
  }
}

// ── V2.3.1 R6: carrier tilt / physics / parallax runtime ─────────────────────
function applyCarrierRig(dt = 0, instant = false) {
  if (!productGroup) return;
  const t = state.tilt;
  const k = instant ? 1 : (1 - Math.exp(-dt * 10));
  t.x += (t.goalX - t.x) * k;
  t.y += (t.goalY - t.y) * k;
  t.z += (t.goalZ - t.z) * k;
  if (state.carrier === 'quicksand_block') {
    productGroup.rotation.set(t.x, t.y, t.z, 'YXZ');
  } else if (isSingleSidedFlatCarrier(state.carrier)) {
    const p = state.parallax;
    const kf = instant ? 1 : (1 - Math.exp(-dt * 12));
    p.flipAngle += (p.goalFlip - p.flipAngle) * kf;
    if (Math.abs(p.goalFlip - p.flipAngle) < 0.008) p.flipAngle = p.goalFlip;
    productGroup.rotation.set(t.x, t.y + p.flipAngle, t.z, 'YXZ');
  } else if (productGroup.rotation.x || productGroup.rotation.y || productGroup.rotation.z) {
    productGroup.rotation.set(0, 0, 0);
  }
}

function getGravityLocal() {
  const q = new THREE.Quaternion();
  const g = new THREE.Vector3(0, -1, 0);
  if (!productGroup) return g;
  productGroup.getWorldQuaternion(q);
  return g.applyQuaternion(q.invert());
}

function updateCarrierSystems(dt) {
  if (state.fallback2d) return;
  if (state.carrier === 'quicksand_block') {
    applyCarrierRig(dt);
    if (productGroup) productGroup.updateMatrixWorld(true);
    if (quicksandSystem) {
      quicksandSystem.update(dt, getGravityLocal());
      quicksandSystem.syncViewport(renderer, camera);
    }
  } else if (state.carrier === 'parallax_holo_card') {
    applyCarrierRig(dt);
    if (productGroup) productGroup.updateMatrixWorld(true);
    if (parallaxSystem) parallaxSystem.update();
  } else {
    applyCarrierRig(dt);
  }
}

function refreshCarrierInfo() {
  if (state.carrier === 'quicksand_block' && quicksandSystem) {
    const qs = quicksandSystem.getState(getGravityLocal());
    state.carrierInfo = { ...(state.carrierInfo || {}), ...qs, kind: 'quicksand' };
  } else if (state.carrier === 'parallax_holo_card' && parallaxSystem) {
    const ps = parallaxSystem.getState();
    const prev = state.carrierInfo || {};
    state.carrierInfo = {
      ...prev,
      kind: 'parallax',
      source_mode: ps.source_mode,
      layer_roles: ps.layers.map((l) => ({ role: l.role, depth: l.depth })),
      finish: ps.finish,
      finish_zh: ps.finish_zh,
      parallax: ps.parallax,
      holo: ps.holo,
      sparkle: ps.sparkle,
      back_mode: ps.back_mode,
      layers: ps.layers,
    };
  }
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
    color: new THREE.Color('#1a1a1e'),
    metalness: 0.08,
    roughness: 0.58,
    clearcoat: 0.25,
    clearcoatRoughness: 0.30,
    envMapIntensity: 0.10,
  });
  const base = new THREE.Mesh(new THREE.CylinderGeometry(radius, radius * 0.975, PLATFORM_TOP, 96, 1), baseMat);
  base.position.y = PLATFORM_TOP / 2;
  platformGroup.add(base);

  const topMat = new THREE.MeshPhysicalMaterial({
    color: new THREE.Color('#232328'),
    metalness: 0.12,
    roughness: 0.42,
    clearcoat: 0.40,
    envMapIntensity: 0.10,
  });
  const top = new THREE.Mesh(new THREE.CircleGeometry(radius * 0.985, 96), topMat);
  top.rotation.x = -Math.PI / 2;
  top.position.y = PLATFORM_TOP + 0.001;
  platformGroup.add(top);

  const ringMat = new THREE.MeshPhysicalMaterial({
    color: new THREE.Color('#8faeff'),
    metalness: 0.95,
    roughness: 0.22,
    envMapIntensity: 1.8,
  });
  accentMaterials.push(ringMat);
  const ring = new THREE.Mesh(new THREE.TorusGeometry(radius * 0.972, 0.012, 10, 128), ringMat);
  ring.rotation.x = -Math.PI / 2;
  ring.position.y = PLATFORM_TOP + 0.016;
  platformGroup.add(ring);

  const haloMat = new THREE.MeshBasicMaterial({
    color: new THREE.Color('#8faeff'),
    transparent: true,
    opacity: 0.07,
    blending: THREE.AdditiveBlending,
    depthWrite: false,
    toneMapped: false,
  });
  accentMaterials.push(haloMat);
  const halo = new THREE.Mesh(new THREE.RingGeometry(radius * 0.99, radius * 1.10, 96), haloMat);
  halo.rotation.x = -Math.PI / 2;
  halo.position.y = PLATFORM_TOP + 0.003;
  platformGroup.add(halo);
  platformMaterials = { base: baseMat, top: topMat, ring: ringMat, halo: haloMat };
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
    if (!textureLoader) textureLoader = new THREE.TextureLoader();
    if (/^https?:/i.test(url)) textureLoader.setCrossOrigin('anonymous');
    textureLoader.load(url, (tex) => {
      tex.colorSpace = srgb ? THREE.SRGBColorSpace : THREE.NoColorSpace;
      tex.wrapS = THREE.ClampToEdgeWrapping;
      tex.wrapT = THREE.ClampToEdgeWrapping;
      tex.minFilter = THREE.LinearMipmapLinearFilter;
      tex.magFilter = THREE.LinearFilter;
      tex.generateMipmaps = true;
      const maxAniso = (renderer && renderer.capabilities) ? renderer.capabilities.getMaxAnisotropy() : 1;
      tex.anisotropy = maxAniso;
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
    face: raw.face || 'front',
    material: null,
    mesh: null,
    backingMesh: null,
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
    state.embed = true;
    document.documentElement.classList.add('studio-embed');
  }
  const theme = params.get('theme');
  if (theme === 'light' || theme === 'dark') applyTheme(theme);
  const fit = params.get('fit') || params.get('fit_mode');
  if (fit === 'cover' || fit === 'contain') state.fitMode = fit;
  const carrier = resolveCarrier(params.get('carrier'));
  if (carrier) state.carrier = carrier;
  const src = params.get('image_url') || params.get('image');
  if (src) state.source.image_url = src;
  if (params.get('project_id')) state.source.project_id = params.get('project_id');
  if (params.get('artifact_id')) state.source.artifact_id = params.get('artifact_id');
  if (params.get('revision')) state.source.revision = params.get('revision');
}
applyStudioEmbedMode();

// ── Studio 嵌入协议 (D3): 校验 event.origin + request_seq (忽略迟到/乱序命令) ──
function isTrustedHostOrigin(origin) {
  return state.embed && window.parent !== window && origin === location.origin && origin !== 'null';
}

window.addEventListener('keydown', (event) => {
  if (event.ctrlKey && event.key.toLowerCase() === 'k' && isTrustedHostOrigin(state.lastHostOrigin)) {
    event.preventDefault();
    window.parent.postMessage({ type: 'studio:command' }, state.lastHostOrigin);
  }
});

function messageState(extra = {}) {
  return {
    ready: state.ready,
    carrier: state.carrier,
    theme: state.theme,
    fit_mode: state.fitMode,
    effects: state.effects,
    auto_orbit: state.autoOrbit,
    sweep: state.sweep,
    fallback2d: state.fallback2d,
    webgl: state.webgl,
    layers: state.layers.length,
    source: {
      project_id: state.source.project_id || '',
      artifact_id: state.source.artifact_id || '',
      revision: state.source.revision ?? 0,
      image_url: state.source.image_url || '',
    },
    preset_schema_version: state.presetSchemaVersion,
    version: '2.3.0',
    ...extra,
  };
}

function postToHost(kind, requestSeq = null, extra = {}) {
  const payload = {
    type: `material:${kind}`,
    kind,
    request_seq: requestSeq,
    ...messageState(extra),
  };
  try { window.dispatchEvent(new CustomEvent(`material:${kind}`, { detail: payload })); } catch (e) { /* noop */ }
  if (isTrustedHostOrigin(location.origin)) window.parent.postMessage(payload, location.origin);
  return payload;
}

function acceptedSeq(msg) {
  const seq = typeof msg.request_seq === 'number' ? msg.request_seq
    : (typeof msg.requestSeq === 'number' ? msg.requestSeq : null);
  if (!Number.isSafeInteger(seq) || seq < 1 || seq <= state.lastAcceptedSeq) return { stale: true, seq };
  state.lastAcceptedSeq = seq;
  state.requestSeq = seq;
  return { stale: false, seq };
}

window.addEventListener('message', async (ev) => {
  const msg = ev.data;
  if (!msg || typeof msg !== 'object') return;
  if (!isTrustedHostOrigin(ev.origin)) {
    console.warn('[material-viewer] ignored message from untrusted origin', ev.origin, msg.type);
    return;
  }
  if (ev.source !== window.parent) {
    console.warn('[material-viewer] ignored message from non-parent source');
    return;
  }
  const type = String(msg.type || '');
  if (!['init', 'set_theme', 'studio:setTheme', 'set_source', 'studio:loadImage', 'set_carrier',
    'studio:setCarrier', 'set_fit_mode', 'set_fit', 'studio:set_fit', 'set_effects', 'studio:set_effects',
    'studio:exportPng', 'studio:resetView', 'studio:setOrbit', 'studio:setSweep', 'studio:savePreset',
    'studio:startRecord', 'studio:stopRecord', 'studio:setHdr', 'studio:setHdrBackground'].includes(type)) return;
  state.lastHostOrigin = ev.origin;
  const p = (msg.payload && typeof msg.payload === 'object') ? msg.payload : msg;
  const seqInfo = acceptedSeq(msg);
  if (seqInfo.stale) {
    console.info('[material-viewer] ignored late request_seq', seqInfo.seq, '<', state.lastAcceptedSeq);
    return;
  }
  const reqSeq = seqInfo.seq;
  try {
    if (type === 'init') {
      if (p.theme) applyTheme(p.theme);
      if (p.fit_mode || p.fitMode) applyFitMode(p.fit_mode || p.fitMode, { notify: false });
      const s = (p.source && typeof p.source === 'object') ? p.source : p;
      const next = {
        project_id: s.project_id ?? state.source.project_id ?? '',
        artifact_id: s.artifact_id ?? state.source.artifact_id ?? '',
        revision: s.revision ?? state.source.revision ?? 0,
        image_url: s.image_url || s.image || state.source.image_url || '',
      };
      const explicitCarrier = resolveCarrier(p.carrier);
      if (explicitCarrier && !state.userTouched.carrier) state.carrier = explicitCarrier;
      if (next.image_url) {
        if (!await loadProject('', state.carrier, p.title || '', { source: next })) return;
        if (reqSeq !== state.requestSeq) return;
      } else if (explicitCarrier) {
        rebuildCarrier(true);
      }
      postToHost('ready', reqSeq, { summary: 'initialized' });
      postToHost('state', reqSeq, {});
      return;
    }
    if (type === 'set_theme' || type === 'studio:setTheme') {
      applyTheme(p.theme || msg.theme);
      postToHost('state', reqSeq, { summary: `theme:${state.theme}` });
      return;
    }
    if (type === 'set_source' || type === 'studio:loadImage') {
      const s = (p.source && typeof p.source === 'object') ? p.source : p;
      const img = s.image_url || s.image || p.image || msg.image || '';
      if (!img) throw new Error('set_source missing image_url');
      const source = {
        project_id: s.project_id ?? state.source.project_id ?? '',
        artifact_id: s.artifact_id ?? '',
        revision: s.revision ?? 0,
        image_url: img,
      };
      const explicitCarrier = resolveCarrier(s.carrier || p.carrier || msg.carrier);
      if (explicitCarrier && !state.userTouched.carrier) state.carrier = explicitCarrier;
      if (!await loadProject('', state.carrier, s.title || p.title || msg.title || '', { source })) return;
      if (reqSeq === state.requestSeq) postToHost('state', reqSeq, { summary: 'source' });
      return;
    }
    if (type === 'set_carrier' || type === 'studio:setCarrier') {
      const id = resolveCarrier(p.carrier || msg.carrier);
      if (!id) throw new Error(`unknown carrier: ${p.carrier || msg.carrier}`);
      setCarrier(id, { manual: true });
      postToHost('state', reqSeq, { summary: `carrier:${state.carrier}` });
      return;
    }
    if (type === 'set_fit_mode' || type === 'set_fit' || type === 'studio:set_fit') {
      applyFitMode(p.mode || p.fit_mode || msg.mode || msg.fit_mode, { notify: false });
      postToHost('state', reqSeq, { summary: `fit:${state.fitMode}` });
      return;
    }
    if (type === 'set_effects' || type === 'studio:set_effects') {
      setEffects(p.effects !== false && p.enabled !== false, { notify: false });
      postToHost('state', reqSeq, { summary: `effects:${state.effects}` });
      return;
    }
    if (type === 'studio:resetView') {
      dom.btnReset?.click();
      postToHost('state', reqSeq, { summary: 'reset-view' });
      return;
    }
    if (type === 'studio:exportPng') {
      dom.btnSnapshot?.click();
      postToHost('state', reqSeq, { summary: 'export-png' });
      return;
    }
    if (type === 'studio:startRecord') {
      startMaterialRecording({ format: p.format || 'mp4', duration: Number(p.duration || 5), fps: Number(p.fps || 30) });
      return;
    }
    if (type === 'studio:stopRecord') {
      stopMaterialRecording();
      return;
    }
    if (type === 'studio:setHdr') {
      applyCustomHdr({ url: String(p.url || ''), name: String(p.name || ''), showBackground: Boolean(p.showBackground), intensity: p.intensity }).catch(() => {});
      return;
    }
    if (type === 'studio:setHdrBackground') {
      setHdrBackgroundVisible(Boolean(p.showBackground));
      return;
    }
    if (type === 'studio:savePreset') {
      dom.btnSave?.click();
      postToHost('state', reqSeq, { summary: 'save-preset' });
      return;
    }
    if (type === 'studio:setOrbit') {
      const want = p.enabled !== undefined ? !!p.enabled : !state.autoOrbit;
      if (want !== state.autoOrbit) dom.btnOrbit?.click();
      postToHost('state', reqSeq, { summary: `orbit:${state.autoOrbit}` });
      return;
    }
    if (type === 'studio:setSweep') {
      const want = p.enabled !== undefined ? !!p.enabled : !state.sweep;
      if (want !== state.sweep) dom.btnSweep?.click();
      postToHost('state', reqSeq, { summary: `sweep:${state.sweep}` });
      return;
    }
  } catch (err) {
    console.warn('[material-viewer] message failed', type, err);
    postToHost('error', reqSeq, { error: String(err && err.message || err), summary: 'error' });
  }
});

// Source loads race independently of theme and camera commands.
let sourceGeneration = 0;
async function loadProject(overrideImage = '', overrideCarrier = '', overrideTitle = '', opts = {}) {
  const generation = ++sourceGeneration;
  const source = opts.source || state.source;
  state.ready = state.texturesReady = false;
  window.__MATERIAL_VIEWER_READY__ = window.MATERIAL_VIEWER_READY = false;
  dom.stageProgress.classList.remove('done');
  setStatus('载入图层…', true);
  try {
    const params = new URLSearchParams();
    const qs = new URLSearchParams(window.location.search);
    for (const key of ['demo', 'carrier', 'title', 'image', 'image_url', 'project_id', 'artifact_id', 'revision']) {
      if (!opts.source && qs.get(key)) params.set(key, qs.get(key));
    }
    const image = overrideImage || source.image_url;
    if (image) {
      if (state.embed && new URL(image, location.href).origin !== location.origin) throw new Error('贴图必须来自当前服务');
      params.set('image', image);
      params.set('image_url', image);
    }
    for (const key of ['project_id', 'artifact_id', 'revision']) {
      if (source[key] != null && source[key] !== '') params.set(key, String(source[key]));
      else params.delete(key);
    }
    if (overrideCarrier && resolveCarrier(overrideCarrier)) params.set('carrier', resolveCarrier(overrideCarrier));
    if (overrideTitle) params.set('title', overrideTitle);
    const q = params.toString();
    const url = q ? `/api/manifest?${q}` : '/api/manifest';
    const res = await fetch(url, { cache: 'no-store' });
    if (!res.ok) throw new Error(`manifest HTTP ${res.status}`);
    const data = await res.json();
    if (!data.ok || !Array.isArray(data.layers)) throw new Error('manifest 无有效图层');
    if (generation !== sourceGeneration) return false;
    return await adoptManifest(data, { source, generation });
  } catch (err) {
    if (generation !== sourceGeneration) return false;
    postToHost('error', state.requestSeq, { error: err.message || '工程载入失败' });
    console.warn('[material-viewer] load failed', err);
    dom.stageProgress.classList.remove('done');
    dom.stageProgress.innerHTML = `<span>工程载入失败：${escapeHtml(err.message || '未知错误')}</span>`;
    setStatus('载入失败', false);
    return false;
  }
}

async function adoptManifest(data, opts = {}) {
  const { source = {}, generation = ++sourceGeneration } = opts;
  const raws = data.layers;
  const loaded = [];
  const faces = {};
  function stale() {
    if (generation === sourceGeneration) return false;
    for (const layer of loaded) {
      layer.texture.dispose();
      layer.maskTexture?.dispose();
    }
    for (const texture of Object.values(faces)) texture.dispose();
    return true;
  }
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
      const layer = normalizeLayer(raw, i, texture, maskTexture);
      if (raw.face) layer.face = raw.face;
      loaded.push(layer);
    } catch (err) {
      console.warn('[material-viewer] layer skipped', raw, err);
    }
    if (stale()) return false;
  }
  if (!loaded.length) throw new Error('没有成功载入任何图层');
  if (data.faces && typeof data.faces === 'object') {
    for (const [face, url] of Object.entries(data.faces)) {
      if (!url) continue;
      try { faces[face] = await loadTexture(url, true); } catch (e) { console.warn('face texture failed', face, e); }
      if (stale()) return false;
    }
  }
  disposeCurrentLayers();
  for (const texture of Object.values(state.faceTextures || {})) texture.dispose();
  state.faceTextures = faces;
  state.manifest = data;
  if (!state.userTouched.carrier) state.carrier = resolveCarrier(data.carrier) || state.carrier;
  const ident = data.identity || {};
  state.source = {
    project_id: ident.project_id || data.project_id || source.project_id || '',
    artifact_id: ident.artifact_id || data.artifact_id || source.artifact_id || '',
    revision: ident.revision ?? data.revision ?? source.revision ?? 0,
    image_url: source.image_url || data.source_image || '',
  };
  state.texturesReady = true;   // 纹理全部加载完才允许导出 PNG
  loaded.forEach((layer, i) => createMaterialForLayer(layer, i));
  state.layers = loaded;
  if (state.fallback2d) {
    renderCarrierButtons();
    renderFxControls();
    updateStageText();
    renderFallback2D();
  } else {
    rebuildCarrier(true);
    renderLayers();
    renderCarrierButtons();
    renderLightingButtons();
    updateStageText();
    await new Promise((resolve) => requestAnimationFrame(() => requestAnimationFrame(resolve)));
    if (generation !== sourceGeneration) return false;
    try { renderer.compile(scene, camera); } catch (err) { console.warn(err); }
    renderer.render(scene, camera);
  }
  markReady();
  if (loaded.length < raws.length) {
    toast(`有 ${raws.length - loaded.length} 个图层读取失败，已跳过`, 'error');
  }
  return true;
}

function markReady() {
  state.ready = true;
  dom.stageProgress.classList.add('done');
  setStatus(state.fallback2d ? '2D PREVIEW' : 'WEBGL READY', false);
  document.title = `${state.manifest?.title || 'Material Lab'} · Artboard Material Lab`;
  window.__MATERIAL_VIEWER_READY__ = true;
  window.MATERIAL_VIEWER_READY = true;
  if (window.parent && window.parent !== window) {
    postToHost('ready', state.requestSeq, { summary: state.fallback2d ? '2d-fallback' : 'webgl-ready' });
  }
}

// ─────────────────────────────────────────────────────────────────────────────
// UI rendering
// ─────────────────────────────────────────────────────────────────────────────
// ── V2.3.1 R6: quicksand / parallax controls & runtime API ───────────────────
function renderFxControls() {
  if (!dom.fxSection) return;
  const isQ = state.carrier === 'quicksand_block';
  const isP = state.carrier === 'parallax_holo_card';
  const isFlat = !isQ && !isP && isSingleSidedFlatCarrier(state.carrier);
  dom.fxSection.hidden = !(isQ || isP || isFlat);
  if (dom.fxSectionTitle) dom.fxSectionTitle.textContent = isQ ? '流麻专属控制' : (isP ? '视差闪卡控制' : '单面卡翻面预览');
  if (dom.fxSectionEn) dom.fxSectionEn.textContent = isQ ? 'QUICKSAND FX' : (isP ? 'PARALLAX HOLO' : 'SINGLE-SIDED CARD');
  if (dom.quicksandControls) dom.quicksandControls.hidden = !isQ;
  if (dom.parallaxControls) dom.parallaxControls.hidden = !isP;
  if (dom.flatFlipControls) dom.flatFlipControls.hidden = !isFlat;
  if (dom.btnFlipFlat) dom.btnFlipFlat.textContent = state.parallax.flip ? '翻回正面（180°）' : '翻面查看背面（180°）';

  const q = state.quicksand;
  if (dom.qDensity) dom.qDensity.value = String(q.density);
  if (dom.qDensityOut) dom.qDensityOut.textContent = String(q.density);
  if (dom.qFlow) dom.qFlow.value = String(q.flow);
  if (dom.qFlowOut) dom.qFlowOut.textContent = `${Number(q.flow).toFixed(2)}×`;
  if (dom.qShimmer) dom.qShimmer.value = String(q.shimmer);
  if (dom.qShimmerOut) dom.qShimmerOut.textContent = `${Math.round(q.shimmer * 100)}%`;
  if (dom.qCavity) dom.qCavity.value = String(q.cavity);
  if (dom.qCavityOut) dom.qCavityOut.textContent = Number(q.cavity).toFixed(2);
  $$('#qPaletteGrid [data-qpalette]').forEach((btn) => {
    btn.classList.toggle('active', btn.dataset.qpalette === q.palette);
  });

  const p = state.parallax;
  if (dom.pParallax) dom.pParallax.value = String(p.parallax);
  if (dom.pParallaxOut) dom.pParallaxOut.textContent = `${Number(p.parallax).toFixed(2)}×`;
  if (dom.pHolo) dom.pHolo.value = String(p.holo);
  if (dom.pHoloOut) dom.pHoloOut.textContent = `${Number(p.holo).toFixed(2)}×`;
  if (dom.pSparkle) dom.pSparkle.value = String(p.sparkle);
  if (dom.pSparkleOut) dom.pSparkleOut.textContent = `${Math.round(p.sparkle * 100)}%`;
  $$('#pFinishGrid [data-cardfinish]').forEach((btn) => {
    btn.classList.toggle('active', btn.dataset.cardfinish === p.finish);
  });
  if (dom.btnFlipCard) dom.btnFlipCard.textContent = p.flip ? '翻回正面（180°）' : '翻面查看背面（180°）';
}

function getParallaxState() {
  if (state.carrier !== 'parallax_holo_card' || !parallaxSystem) return null;
  const pstate = parallaxSystem.getState();
  const deg = 180 / Math.PI;
  return {
    ...pstate,
    flip: !!state.parallax.flip,
    flip_deg: +(state.parallax.flipAngle * deg).toFixed(2),
  };
}

function getState() {
  const deg = 180 / Math.PI;
  const out = {
    carrier: state.carrier,
    lighting: state.lighting,
    theme: state.theme,
    fit_mode: state.fitMode,
    effects: state.effects,
    ready: state.ready,
    fallback2d: state.fallback2d,
    webgl: state.webgl,
    layers: state.layers.length,
    source: { ...state.source },
    tilt_deg: {
      x: +(state.tilt.x * deg).toFixed(2),
      y: +(state.tilt.y * deg).toFixed(2),
      z: +(state.tilt.z * deg).toFixed(2),
    },
    quicksand: null,
    parallax: null,
  };
  if (state.carrier === 'quicksand_block' && quicksandSystem) {
    out.quicksand = quicksandSystem.getState(getGravityLocal());
  }
  if (state.carrier === 'parallax_holo_card') {
    out.parallax = getParallaxState();
  }
  out.flip = {
    flip: !!state.parallax.flip,
    flip_deg: +(state.parallax.flipAngle * deg).toFixed(2),
  };
  return out;
}

function setQuicksandOptions(partial = {}) {
  const next = { ...state.quicksand };
  if (partial.palette !== undefined) {
    const pal = quicksandPalette(partial.palette);
    next.palette = pal.id;
  }
  if (partial.density !== undefined) next.density = clamp(Math.round(Number(partial.density) || 900), 600, 1200);
  if (partial.flow !== undefined) next.flow = clamp(Number(partial.flow), 0.4, 1.8);
  if (partial.shimmer !== undefined) next.shimmer = clamp(Number(partial.shimmer), 0, 1.6);
  if (partial.cavity !== undefined) next.cavity = clamp(Number(partial.cavity) || 0.22, 0.14, 0.28);
  if (partial.subjectAvoid !== undefined) next.subjectAvoid = clamp(Number(partial.subjectAvoid), 0.05, 1);
  const cavityChanged = next.cavity !== state.quicksand.cavity;
  state.quicksand = next;
  if (quicksandSystem && state.carrier === 'quicksand_block') {
    quicksandSystem.setOptions(next);
    if (cavityChanged) updateLayerTransforms();
    refreshCarrierInfo();
  }
  renderFxControls();
  if (state.fallback2d) {
    renderFallback2D();
  } else if (renderer && scene && camera) {
    renderer.render(scene, camera);
  }
  return getState();
}

function setParallaxOptions(partial = {}) {
  const next = { ...state.parallax };
  if (partial.parallax !== undefined) next.parallax = clamp(Number(partial.parallax), 0, 2);
  if (partial.holo !== undefined) next.holo = clamp(Number(partial.holo), 0, 2);
  if (partial.sparkle !== undefined) next.sparkle = clamp(Number(partial.sparkle), 0, 1);
  if (partial.finish !== undefined && FINISH_INDEX[partial.finish] !== undefined) next.finish = partial.finish;
  state.parallax = next;
  if (parallaxSystem && state.carrier === 'parallax_holo_card') {
    parallaxSystem.setOptions(next);
    parallaxSystem.update();
  }
  renderFxControls();
  refreshCarrierInfo();
  if (state.fallback2d) {
    renderFallback2D();
  } else if (renderer && scene && camera) {
    renderer.render(scene, camera);
  }
  return getState();
}

function setCarrierTilt(tilt = {}, opts = {}) {
  const deg = Math.PI / 180;
  const goal = state.tilt;
  if (tilt.x !== undefined) goal.goalX = clamp(Number(tilt.x) * deg, -1.3, 1.3);
  if (tilt.y !== undefined) goal.goalY = clamp(Number(tilt.y) * deg, -Math.PI, Math.PI);
  if (tilt.z !== undefined) goal.goalZ = clamp(Number(tilt.z) * deg, -1.3, 1.3);
  const instant = opts.instant !== false;
  if (instant) {
    goal.x = goal.goalX;
    goal.y = goal.goalY;
    goal.z = goal.goalZ;
  }
  if (productGroup) {
    applyCarrierRig(0, instant);
    productGroup.updateMatrixWorld(true);
  }
  if (state.carrier === 'parallax_holo_card' && parallaxSystem) parallaxSystem.update();
  if (state.carrier === 'quicksand_block' && quicksandSystem && !state.fallback2d) {
    quicksandSystem.syncModel();
    quicksandSystem.syncViewport(renderer, camera);
    quicksandSystem._syncAttributes();
    quicksandSystem._writeUniforms();
  }
  if (!state.fallback2d && renderer && scene && camera) renderer.render(scene, camera);
  refreshCarrierInfo();
  return getState();
}

function shakeQuicksand() {
  if (state.carrier !== 'quicksand_block' || !quicksandSystem) {
    return { ok: false, carrier: state.carrier, error: 'quicksand_block not active' };
  }
  const st = quicksandSystem.shake(getGravityLocal());
  if (!state.fallback2d) {
    quicksandSystem.syncModel();
    quicksandSystem._syncAttributes();
    quicksandSystem._writeUniforms();
    if (renderer && scene && camera) renderer.render(scene, camera);
  }
  refreshCarrierInfo();
  return { ok: true, ...st };
}

function stepQuicksand(seconds = 1.5) {
  if (state.carrier !== 'quicksand_block' || !quicksandSystem) {
    return { ok: false, carrier: state.carrier, error: 'quicksand_block not active' };
  }
  if (productGroup) {
    applyCarrierRig(0, true);
    productGroup.updateMatrixWorld(true);
  }
  const st = quicksandSystem.stepSeconds(Number(seconds) || 0, getGravityLocal());
  if (!state.fallback2d && renderer && scene && camera) {
    quicksandSystem.syncViewport(renderer, camera);
    renderer.render(scene, camera);
  }
  refreshCarrierInfo();
  return { ok: true, ...st };
}

function flipCard(opts = {}) {
  if (!isSingleSidedFlatCarrier(state.carrier)) {
    return { ok: false, carrier: state.carrier, error: `${state.carrier} has no single-sided flip back` };
  }
  const p = state.parallax;
  p.flip = !p.flip;
  p.goalFlip = p.flip ? Math.PI : 0;
  if (opts.instant) {
    p.flipAngle = p.goalFlip;
    if (productGroup) { applyCarrierRig(0, true); productGroup.updateMatrixWorld(true); }
    if (parallaxSystem) parallaxSystem.update();
    if (!state.fallback2d && renderer && scene && camera) renderer.render(scene, camera);
  }
  renderFxControls();
  refreshCarrierInfo();
  if (state.carrier === 'parallax_holo_card') return { ok: true, ...getParallaxState() };
  return {
    ok: true, carrier: state.carrier,
    flip: !!p.flip, flip_deg: +(p.flipAngle * 180 / Math.PI).toFixed(2),
    back_mode: 'plain-paper',
  };
}

function setCardFlip(degrees = 0, opts = {}) {
  const rad = clamp((Number(degrees) * Math.PI) / 180, 0, Math.PI);
  const p = state.parallax;
  p.flip = rad > Math.PI / 2;
  p.goalFlip = rad;
  const instant = opts.instant !== false;
  if (instant) p.flipAngle = rad;
  if (productGroup) {
    applyCarrierRig(0, instant);
    productGroup.updateMatrixWorld(true);
  }
  if (parallaxSystem) parallaxSystem.update();
  renderFxControls();
  refreshCarrierInfo();
  if (!state.fallback2d && renderer && scene && camera) renderer.render(scene, camera);
  return { ok: true, ...getParallaxState() };
}

function bindFxUi() {
  dom.btnShakeQuicksand?.addEventListener('click', () => {
    const res = shakeQuicksand();
    if (res.ok) toast('已摇一摇打散流沙');
  });
  $('#qPaletteGrid')?.addEventListener('click', (e) => {
    const btn = e.target.closest('[data-qpalette]');
    if (!btn) return;
    const pal = quicksandPalette(btn.dataset.qpalette);
    setQuicksandOptions({ palette: pal.id });
    toast(`流沙色系：${pal.zh}`);
  });
  dom.qDensity?.addEventListener('input', (e) => setQuicksandOptions({ density: +e.target.value }));
  dom.qFlow?.addEventListener('input', (e) => setQuicksandOptions({ flow: +e.target.value }));
  dom.qShimmer?.addEventListener('input', (e) => setQuicksandOptions({ shimmer: +e.target.value }));
  dom.qCavity?.addEventListener('input', (e) => setQuicksandOptions({ cavity: +e.target.value }));
  $('#pFinishGrid')?.addEventListener('click', (e) => {
    const btn = e.target.closest('[data-cardfinish]');
    if (!btn) return;
    setParallaxOptions({ finish: btn.dataset.cardfinish });
    const def = CARD_FINISHES.find((f) => f.id === btn.dataset.cardfinish);
    toast(`卡面质感：${def?.zh || btn.dataset.cardfinish}`);
  });
  dom.btnFlipCard?.addEventListener('click', () => flipCard());
  dom.btnFlipFlat?.addEventListener('click', () => flipCard());
  dom.pParallax?.addEventListener('input', (e) => setParallaxOptions({ parallax: +e.target.value }));
  dom.pHolo?.addEventListener('input', (e) => setParallaxOptions({ holo: +e.target.value }));
  dom.pSparkle?.addEventListener('input', (e) => setParallaxOptions({ sparkle: +e.target.value }));
}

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
  bindFxUi();
  dom.carrierGrid.addEventListener('click', (e) => {
    const btn = e.target.closest('[data-carrier]');
    if (!btn) return;
    state.userTouched.carrier = true;   // 用户手动选择优先于初始化默认值
    setCarrier(btn.dataset.carrier, { manual: true });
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
  if (dom.btnEffects) {
    dom.btnEffects.addEventListener('click', () => setEffects(!state.effects));
    dom.btnEffectsPanel?.addEventListener('click', () => setEffects(!state.effects));
  }
  if (dom.btnFit) {
    dom.btnFit.addEventListener('click', () => applyFitMode(state.fitMode === 'cover' ? 'contain' : 'cover'));
    dom.btnFitPanel?.addEventListener('click', () => applyFitMode(state.fitMode === 'cover' ? 'contain' : 'cover'));
  }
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
  const generation = ++sourceGeneration;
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
      tex.anisotropy = renderer.capabilities.getMaxAnisotropy();
      tex.needsUpdate = true;
      items.push({ file, url, img, tex });
      if (generation !== sourceGeneration) {
        for (const item of items) { item.tex.dispose(); URL.revokeObjectURL(item.url); }
        return;
      }
    }
    items.sort((a, b) => a.file.name.localeCompare(b.file.name, 'zh-Hans-CN'));

    // A local import replaces the image, not the user's choice of carrier.
    state.source = { project_id: '', artifact_id: '', revision: 0, image_url: '' };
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
    state.texturesReady = true;
    markReady();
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
    tex.anisotropy = renderer.capabilities.getMaxAnisotropy();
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
function setCarrier(id, opts = {}) {
  const resolved = resolveCarrier(id);
  if (!resolved) return false;
  if (opts.manual) state.userTouched.carrier = true;
  if (state.carrier === resolved && currentMetrics) return true;
  state.carrier = resolved;
  if (state.fallback2d) {
    resetCarrierRig();
    renderCarrierButtons();
    renderFxControls();
    updateStageText();
    renderFallback2D();
    return true;
  }
  if (productGroup) rebuildCarrier(true);
  return true;
}

// ── V2.3.1: 纹理就绪等待 + 指定尺寸离屏导出 PNG ──
function whenTexturesReady() {
  if (state.texturesReady && state.ready) return Promise.resolve(true);
  return new Promise((resolve, reject) => {
    let tries = 0;
    const iv = setInterval(() => {
      tries += 1;
      if (state.texturesReady && state.ready) { clearInterval(iv); resolve(true); }
      else if (tries > 600) { clearInterval(iv); reject(new Error('TEXTURES_NOT_READY')); }
    }, 25);
  });
}

async function exportPng(opts = {}) {
  await whenTexturesReady();
  const reqW = Number(opts.width);
  const reqH = Number(opts.height);
  const width = Math.max(16, Math.round(reqW || reqH || 1600));
  const height = Math.max(16, Math.round(reqH || reqW || 1600));
  // R7: default export is 1600×1600 (>= 1200²) and internally supersampled 2×
  // then downscaled to the exact requested size; no pixelRatio=1 blur.
  const ss = clamp(Number(opts.pixelRatio ?? opts.supersample ?? 2) || 2, 1, 2);
  if (opts.effects !== undefined) setEffects(!!opts.effects, { notify: false });
  if (opts.carrier) setCarrier(opts.carrier);
  if (state.fallback2d) {
    const url = fallback2dDataUrl(width, height);
    return { ok: true, width, height, pixel_ratio: 1, data_url: url, fallback2d: true, carrier: state.carrier,
             source: { ...state.source }, preset_schema_version: state.presetSchemaVersion };
  }
  const canvas = renderer.domElement;
  const prevPixelRatio = renderer.getPixelRatio();
  const prevAspect = camera.aspect;
  const prevOrbit = { ...orbit, target: orbit.target.clone(), goalTarget: orbit.goalTarget.clone() };
  try {
    renderer.setPixelRatio(ss);
    renderer.setSize(width, height, false);
    camera.aspect = width / height;
    camera.updateProjectionMatrix();
    fitView(true);
    const view = CAMERA_PRESETS[opts.view];
    if (view) setView(view);
    if (state.carrier === 'quicksand_block' && quicksandSystem) {
      applyCarrierRig(0, true);
      productGroup.updateMatrixWorld(true);
      quicksandSystem.syncModel();
      quicksandSystem.syncViewport(renderer, camera);
      quicksandSystem._syncAttributes();
      quicksandSystem._writeUniforms();
    } else if (state.carrier === 'parallax_holo_card' && parallaxSystem) {
      applyCarrierRig(0, true);
      productGroup.updateMatrixWorld(true);
      parallaxSystem.update();
    }
    renderer.render(scene, camera);
    let url;
    if (ss > 1) {
      const out = document.createElement('canvas');
      out.width = width;
      out.height = height;
      const octx = out.getContext('2d');
      octx.imageSmoothingEnabled = true;
      octx.imageSmoothingQuality = 'high';
      octx.drawImage(canvas, 0, 0, canvas.width, canvas.height, 0, 0, width, height);
      url = out.toDataURL('image/png');
    } else {
      url = canvas.toDataURL('image/png');
    }
    return { ok: true, width, height, pixel_ratio: ss, data_url: url, fallback2d: false, carrier: state.carrier,
             source: { ...state.source }, preset_schema_version: state.presetSchemaVersion,
             color: { input: 'sRGB', output: 'sRGB', toneMapping: 'ACESFilmic', exposure: renderer.toneMappingExposure } };
  } finally {
    renderer.setPixelRatio(prevPixelRatio);
    Object.assign(orbit, prevOrbit);
    camera.aspect = prevAspect;
    resize();
    updateOrbit(0);
    renderer.render(scene, camera);
  }
}

function setCameraPreset(name) {
  const preset = CAMERA_PRESETS[name];
  if (!preset) return false;
  state.autoOrbit = false;
  if (dom.btnOrbit) dom.btnOrbit.classList.remove('active');
  fitView(true);
  setView({ theta: preset.theta, phi: preset.phi });
  return true;
}

// ── V2.3.1: 无 WebGL 时优雅降级 2D 预览 ──
function initFallback2D() {
  state.webgl = false;
  state.fallback2d = true;
  state.fitMode = state.fitMode || 'contain';
  if (dom.stageProgress) dom.stageProgress.classList.add('done');
  if (dom.fallbackNote) {
    dom.fallbackNote.hidden = false;
    dom.fallbackNote.textContent = state.carrier === 'parallax_holo_card'
      ? '当前浏览器不支持 WebGL：已启用 CSS-3D 分层视差兜底预览（星光/全息为简化效果）。'
      : '当前浏览器不支持 WebGL：已降级为 2D 平面预览。3D 材质、光照、曲面贴合与离屏渲染不可用。';
  }
  bindUi();
  renderCarrierButtons();
  renderFxControls();
  renderLightingButtons();
}

function removeCss3dCard() {
  if (!css3dCard) return;
  if (css3dCard._onMove && dom.stage) dom.stage.removeEventListener('pointermove', css3dCard._onMove);
  css3dCard.remove();
  css3dCard = null;
}

function renderCss3dCard() {
  if (!dom.stage) return;
  removeCss3dCard();
  const layers = [...state.layers]
    .filter((l) => l.visible !== false && l.texture?.image)
    .sort((a, b) => (a.z - b.z) || (a.index - b.index));
  const urls = layers.map((l) => l.url || '').filter(Boolean);
  const findLayer = (re) => layers.find((l) => re.test(`${l.id} ${l.name} ${l.nameZh || ''}`.toLowerCase()));
  const heroLayer = findLayer(/hero|subject|char|立绘|角色|主体/)
    || (layers.length === 1 ? layers[0] : layers[Math.min(1, layers.length - 1)]);
  const bgLayer = findLayer(/(^|[_\-\s])(bg|back|backdrop|background)([_\-\s]|$)|底纹|背景/) || layers[0];
  const primaryUrl = heroLayer?.url || urls[urls.length - 1] || '';
  const bgUrl = bgLayer?.url || urls[0] || primaryUrl;
  const fin = state.parallax.finish || 'gold';
  const el = document.createElement('div');
  el.id = 'css3dCard';
  el.className = `css3d-card css3d-finish-${fin}`;
  el.innerHTML = `
    <div class="css3d-layer css3d-bg" style="background-image:url('${escapeHtml(bgUrl)}')"></div>
    <div class="css3d-layer css3d-hero" style="background-image:url('${escapeHtml(primaryUrl)}')"></div>
    <div class="css3d-layer css3d-effects"></div>
    <div class="css3d-layer css3d-frame"></div>
  `;
  el.style.setProperty('--ry', '-16deg');
  el.style.setProperty('--rx', '6deg');
  dom.stage.appendChild(el);
  css3dCard = el;
  const onMove = (ev) => {
    const r = dom.stage.getBoundingClientRect();
    if (!r.width || !r.height) return;
    const nx = (ev.clientX - r.left) / r.width - 0.5;
    const ny = (ev.clientY - r.top) / r.height - 0.5;
    el.style.setProperty('--ry', `${(-nx * 44).toFixed(1)}deg`);
    el.style.setProperty('--rx', `${(ny * 28).toFixed(1)}deg`);
  };
  dom.stage.addEventListener('pointermove', onMove);
  el._onMove = onMove;
}

function drawFallbackArt(ctx, w, h, opts = {}) {
  const layers = [...state.layers].filter((l) => l.visible !== false && l.texture?.image)
    .sort((a, b) => (a.z - b.z) || (a.index - b.index));
  if (!layers.length) return;
  const top = layers[layers.length - 1];
  const img = top.texture.image;
  const srcAspect = (img.width || 1) / (img.height || 1);
  ctx.fillStyle = '#0a0c11';
  ctx.fillRect(0, 0, w, h);
  const kind = state.carrier;
  if (kind === 'quicksand_block') {
    // rounded translucent brick + artwork + seeded glitter dots
    const blockH = h * 0.76;
    const blockW = blockH * 0.74;
    const bx = (w - blockW) / 2;
    const by = (h - blockH) / 2;
    const r = Math.min(blockW, blockH) * 0.10;
    const rr = (x, y, bw, bh, rad) => {
      ctx.beginPath();
      ctx.moveTo(x + rad, y);
      ctx.lineTo(x + bw - rad, y);
      ctx.quadraticCurveTo(x + bw, y, x + bw, y + rad);
      ctx.lineTo(x + bw, y + bh - rad);
      ctx.quadraticCurveTo(x + bw, y + bh, x + bw - rad, y + bh);
      ctx.lineTo(x + rad, y + bh);
      ctx.quadraticCurveTo(x, y + bh, x, y + bh - rad);
      ctx.lineTo(x, y + rad);
      ctx.quadraticCurveTo(x, y, x + rad, y);
      ctx.closePath();
    };
    ctx.save();
    rr(bx, by, blockW, blockH, r);
    ctx.fillStyle = 'rgba(180,225,255,0.16)';
    ctx.fill();
    ctx.clip();
    ctx.fillStyle = '#0d1320';
    ctx.fillRect(bx, by, blockW, blockH);
    const pad = blockW * 0.07;
    const iw = blockW - pad * 2;
    const ih = iw / srcAspect;
    ctx.drawImage(img, bx + pad, by + (blockH - ih) / 2, iw, ih);
    const pal = quicksandPalette(state.quicksand.palette);
    const colors = [...pal.dust, ...pal.flakes];
    let seed = 20261219;
    const rand = () => { seed = (seed * 1664525 + 1013904223) >>> 0; return seed / 4294967296; };
    const n = Math.round((top.texture.image.width + 400) / 60);
    for (let i = 0; i < Math.min(160, Math.max(40, n)); i++) {
      const gx = bx + pad + rand() * iw;
      const gy = by + pad + rand() * (blockH - pad * 2);
      ctx.fillStyle = colors[Math.floor(rand() * colors.length)];
      ctx.globalAlpha = 0.35 + rand() * 0.55;
      ctx.beginPath();
      ctx.arc(gx, gy, 1 + rand() * 2.6, 0, Math.PI * 2);
      ctx.fill();
    }
    ctx.globalAlpha = 1;
    ctx.restore();
    ctx.strokeStyle = 'rgba(230,250,255,0.6)';
    ctx.lineWidth = 2;
    rr(bx, by, blockW, blockH, r);
    ctx.stroke();
    ctx.strokeStyle = 'rgba(255,255,255,0.22)';
    rr(bx + 4, by + 4, blockW - 8, blockH - 8, r);
    ctx.stroke();
    return;
  }
  if (kind === 'parallax_holo_card') {
    const cardH = h * 0.78;
    const cardW = cardH * 0.68;
    const cx0 = (w - cardW) / 2;
    const cy0 = (h - cardH) / 2;
    const shift = state.tilt.y * 0.16 * 40 + Math.sin(performance.now() * 0.001) * 2;
    ctx.save();
    ctx.fillStyle = '#0b1020';
    ctx.fillRect(cx0, cy0, cardW, cardH);
    ctx.save();
    ctx.globalAlpha = 0.8;
    ctx.filter = 'blur(4px)';
    ctx.drawImage(img, cx0 - cardW * 0.04 - shift, cy0 - cardH * 0.02, cardW * 1.08, cardH * 1.04);
    ctx.filter = 'none';
    ctx.restore();
    ctx.globalAlpha = 1;
    ctx.drawImage(img, cx0 + cardW * 0.04 + shift * 0.5, cy0 + cardH * 0.03, cardW * 0.92, cardH * 0.94);
    const g = ctx.createLinearGradient(cx0, cy0, cx0 + cardW, cy0 + cardH);
    g.addColorStop(0, 'rgba(255,140,210,0.16)');
    g.addColorStop(0.5, 'rgba(255,235,140,0.14)');
    g.addColorStop(1, 'rgba(120,220,255,0.18)');
    ctx.fillStyle = g;
    ctx.fillRect(cx0, cy0, cardW, cardH);
    ctx.strokeStyle = state.parallax.finish === 'silver' ? '#dfe9f8' : '#f2d591';
    ctx.lineWidth = 4;
    ctx.strokeRect(cx0 + 3, cy0 + 3, cardW - 6, cardH - 6);
    ctx.restore();
    return;
  }
  const dw = state.fitMode === 'cover' ? Math.max(w, h * srcAspect) : Math.min(w * 0.84, h * 0.82 * srcAspect);
  const dh = dw / srcAspect;
  const dx = (w - dw) / 2;
  const dy = (h - dh) / 2;
  try {
    ctx.save();
    if (state.fitMode === 'cover') { ctx.beginPath(); ctx.rect(w * 0.12, h * 0.075, w * 0.76, h * 0.85); ctx.clip(); }
    ctx.drawImage(img, dx, dy, dw, dh);
    ctx.restore();
  } catch (e) { console.warn('2d fallback draw failed', e); }
}

function renderFallback2D() {
  if (!state.fallback2d) return;
  const canvas = dom.canvas;
  if (!canvas) return;
  if (state.carrier === 'parallax_holo_card') renderCss3dCard();
  else removeCss3dCard();
  const rect = dom.stage.getBoundingClientRect();
  const w = Math.max(2, Math.floor(rect.width || 960));
  const h = Math.max(2, Math.floor(rect.height || 600));
  canvas.width = w;
  canvas.height = h;
  const ctx = canvas.getContext('2d');
  if (!ctx) return;
  drawFallbackArt(ctx, w, h);
}

function fallback2dDataUrl(width, height) {
  const off = document.createElement('canvas');
  off.width = width;
  off.height = height;
  const ctx = off.getContext('2d');
  drawFallbackArt(ctx, width, height);
  return off.toDataURL('image/png');
}

async function snapshotPng() {
  try {
    if (!state.ready || !state.texturesReady) return toast('请等待贴图载入完成', 'error');
    if (!state.fallback2d) renderer.render(scene, camera);
    const data = dom.canvas.toDataURL('image/png');
    const stamp = new Date().toISOString().replace(/[:.]/g, '-').slice(0, 19);
    triggerDownload(data, `artboard-material-${state.carrier}-${state.lighting}-${stamp}.png`);
    toast(state.fallback2d ? '已导出二维预览 PNG' : '已导出当前 3D 预览 PNG');
  } catch (err) {
    console.warn(err);
    toast('快照导出失败', 'error');
  }
}

function presetPayload() {
  const title = state.manifest?.title || 'Untitled project';
  return {
    format: 'artboard-material-preset',
    version: '2.3.0',
    preset_schema_version: state.presetSchemaVersion,
    project_id: state.source.project_id || state.manifest?.project_id || '',
    artifact_id: state.source.artifact_id || state.manifest?.artifact_id || '',
    revision: state.source.revision ?? state.manifest?.revision ?? 0,
    name: `${title} · ${CARRIERS[state.carrier].en} · ${LIGHTINGS[state.lighting].badge}`,
    title,
    carrier: state.carrier,
    lighting: state.lighting,
    fit_mode: state.fitMode,
    effects: state.effects,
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
    tex.anisotropy = renderer.capabilities.getMaxAnisotropy();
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

let _activeRecorder = null;
let _recordTimer = null;
let _recordChunks = [];
let _recordFormat = 'mp4';
let _recordFps = 30;

function notifyRecordState(payload) {
  if (window.parent && window.parent !== window) {
    try {
      window.parent.postMessage({ type: 'material:recordState', ...payload }, state.lastHostOrigin || location.origin);
    } catch {}
  }
}

function stopMaterialRecording() {
  if (_recordTimer) { clearTimeout(_recordTimer); _recordTimer = null; }
  if (_activeRecorder && _activeRecorder.state !== 'inactive') {
    try { _activeRecorder.stop(); } catch {}
  }
}

function startMaterialRecording(opts) {
  if (_activeRecorder && _activeRecorder.state !== 'inactive') return;
  if (!dom.canvas || typeof dom.canvas.captureStream !== 'function' || typeof MediaRecorder === 'undefined') {
    notifyRecordState({ status: 'error', error: '当前浏览器不支持 Canvas 录屏（MediaRecorder）' });
    return;
  }
  _recordFormat = opts.format === 'gif' ? 'gif' : 'mp4';
  _recordFps = _recordFormat === 'gif' ? Math.min(20, Math.max(10, opts.fps || 15)) : Math.min(60, Math.max(15, opts.fps || 30));
  const durationSec = Math.min(20, Math.max(2, opts.duration || 5));
  _recordChunks = [];
  try {
    const stream = dom.canvas.captureStream(_recordFps);
    const mime = MediaRecorder.isTypeSupported('video/webm;codecs=vp9')
      ? 'video/webm;codecs=vp9'
      : (MediaRecorder.isTypeSupported('video/webm;codecs=vp8') ? 'video/webm;codecs=vp8' : 'video/webm');
    const mr = new MediaRecorder(stream, { mimeType: mime, videoBitsPerSecond: 6000000 });
    _activeRecorder = mr;
    state.recording = true;
    mr.ondataavailable = (ev) => { if (ev.data && ev.data.size > 0) _recordChunks.push(ev.data); };
    mr.onstop = async () => {
      state.recording = false;
      _activeRecorder = null;
      if (_recordTimer) { clearTimeout(_recordTimer); _recordTimer = null; }
      const blob = new Blob(_recordChunks, { type: mime });
      _recordChunks = [];
      if (!blob.size) {
        notifyRecordState({ status: 'error', error: '录屏数据为空' });
        return;
      }
      notifyRecordState({ status: 'converting', format: _recordFormat });
      try {
        const resp = await fetch(`/api/material/convert-recording?format=${encodeURIComponent(_recordFormat)}&fps=${_recordFps}`, {
          method: 'POST',
          headers: { 'Content-Type': 'video/webm' },
          body: blob,
        });
        if (!resp.ok) {
          let msg = `转码失败 (HTTP ${resp.status})`;
          try { const j = await resp.json(); msg = j.detail || j.error || msg; } catch {}
          notifyRecordState({ status: 'error', error: msg });
          return;
        }
        const outBlob = await resp.blob();
        const url = URL.createObjectURL(outBlob);
        const a = document.createElement('a');
        a.href = url;
        a.download = `artboard-3d-${state.carrier || 'scene'}-${Date.now()}.${_recordFormat}`;
        document.body.appendChild(a);
        a.click();
        a.remove();
        setTimeout(() => URL.revokeObjectURL(url), 5000);
        notifyRecordState({ status: 'done', format: _recordFormat });
      } catch (err) {
        notifyRecordState({ status: 'error', error: String(err && err.message ? err.message : err) });
      }
    };
    mr.start(200);
    notifyRecordState({ status: 'recording', format: _recordFormat, duration: durationSec });
    _recordTimer = setTimeout(() => stopMaterialRecording(), durationSec * 1000);
  } catch (err) {
    state.recording = false;
    _activeRecorder = null;
    notifyRecordState({ status: 'error', error: String(err && err.message ? err.message : err) });
  }
}

// ── Custom HDR Skybox (Radiance .hdr / RGBE pure-JS loader) ──────────────────
let _customHdrEnvRT = null;
let _customHdrRawTex = null;
let _customHdrShowBg = false;

function notifyHdrState(payload) {
  if (window.parent && window.parent !== window) {
    try {
      window.parent.postMessage({ type: 'material:hdrState', ...payload }, state.lastHostOrigin || location.origin);
    } catch {}
  }
}

function parseRadianceHDR(buffer) {
  const bytes = new Uint8Array(buffer);
  let pos = 0;
  const readLine = () => {
    let line = '';
    while (pos < bytes.length) {
      const ch = bytes[pos++];
      if (ch === 10) break;
      if (ch !== 13) line += String.fromCharCode(ch);
    }
    return line;
  };
  const magic = readLine();
  if (!magic.startsWith('#?RADIANCE') && !magic.startsWith('#?RGBE')) {
    throw new Error('不是有效的 Radiance HDR (.hdr) 文件');
  }
  while (pos < bytes.length) {
    const line = readLine();
    if (line.trim() === '') break;
  }
  const resLine = readLine().trim();
  const match = resLine.match(/([+-])Y\s+(\d+)\s+([+-])X\s+(\d+)/);
  if (!match) throw new Error('无法解析 HDR 分辨率头：' + resLine);
  const flipY = match[1] === '-';
  const height = parseInt(match[2], 10);
  const width = parseInt(match[4], 10);
  if (!width || !height || width > 16384 || height > 8192) {
    throw new Error(`HDR 分辨率异常: ${width}x${height}`);
  }
  const floatData = new Float32Array(width * height * 4);
  const scanline = new Uint8Array(width * 4);
  for (let y = 0; y < height; y++) {
    const isNewRLE = (
      width >= 8 && width <= 0x7fff && pos + 4 <= bytes.length &&
      bytes[pos] === 2 && bytes[pos + 1] === 2 && (bytes[pos + 2] & 0x80) === 0 &&
      ((bytes[pos + 2] << 8) | bytes[pos + 3]) === width
    );
    if (isNewRLE) {
      pos += 4;
      for (let ch = 0; ch < 4; ch++) {
        let ptr = ch * width;
        const end = ptr + width;
        while (ptr < end && pos < bytes.length) {
          const count = bytes[pos++];
          if (count > 128) {
            const run = count - 128;
            const val = bytes[pos++];
            for (let k = 0; k < run && ptr < end; k++) scanline[ptr++] = val;
          } else {
            for (let k = 0; k < count && ptr < end && pos < bytes.length; k++) {
              scanline[ptr++] = bytes[pos++];
            }
          }
        }
      }
      const outRow = flipY ? (height - 1 - y) : y;
      const rowOff = outRow * width * 4;
      for (let x = 0; x < width; x++) {
        const e = scanline[3 * width + x];
        const idx = rowOff + x * 4;
        if (e > 0) {
          const f = Math.pow(2.0, e - 128 - 8);
          floatData[idx] = scanline[x] * f;
          floatData[idx + 1] = scanline[width + x] * f;
          floatData[idx + 2] = scanline[2 * width + x] * f;
        }
        floatData[idx + 3] = 1.0;
      }
    } else {
      const outRow = flipY ? (height - 1 - y) : y;
      const rowOff = outRow * width * 4;
      for (let x = 0; x < width && pos + 4 <= bytes.length; x++) {
        const r = bytes[pos++];
        const g = bytes[pos++];
        const b = bytes[pos++];
        const e = bytes[pos++];
        const idx = rowOff + x * 4;
        if (e > 0) {
          const f = Math.pow(2.0, e - 128 - 8);
          floatData[idx] = r * f;
          floatData[idx + 1] = g * f;
          floatData[idx + 2] = b * f;
        }
        floatData[idx + 3] = 1.0;
      }
    }
  }
  const tex = new THREE.DataTexture(floatData, width, height, THREE.RGBAFormat, THREE.FloatType);
  tex.mapping = THREE.EquirectangularReflectionMapping;
  tex.colorSpace = THREE.LinearSRGBColorSpace;
  tex.minFilter = THREE.LinearFilter;
  tex.magFilter = THREE.LinearFilter;
  tex.generateMipmaps = false;
  tex.needsUpdate = true;
  return tex;
}

function setHdrBackgroundVisible(show) {
  _customHdrShowBg = Boolean(show);
  if (!scene) return;
  if (_customHdrShowBg && _customHdrRawTex) {
    scene.background = _customHdrRawTex;
    if (backdrop) backdrop.visible = false;
  } else {
    scene.background = null;
    if (backdrop) backdrop.visible = true;
  }
  if (renderer && camera) renderer.render(scene, camera);
}

async function applyCustomHdr({ url, name, showBackground, intensity }) {
  if (!scene || !renderer) return;
  if (!url) {
    if (_customHdrEnvRT) { _customHdrEnvRT.dispose(); _customHdrEnvRT = null; }
    if (_customHdrRawTex) { _customHdrRawTex.dispose(); _customHdrRawTex = null; }
    if (window.__abDefaultEnvTex) scene.environment = window.__abDefaultEnvTex;
    scene.environmentIntensity = 1.0;
    setHdrBackgroundVisible(false);
    notifyHdrState({ status: 'ready', url: '', name: '内置棚拍光' });
    return;
  }
  notifyHdrState({ status: 'loading', url, name });
  try {
    const resp = await fetch(url);
    if (!resp.ok) throw new Error(`加载 HDR 失败 (HTTP ${resp.status})`);
    const buf = await resp.arrayBuffer();
    const rawTex = parseRadianceHDR(buf);
    const gen = new THREE.PMREMGenerator(renderer);
    gen.compileEquirectangularShader();
    const envRT = gen.fromEquirectangular(rawTex);
    gen.dispose();
    if (_customHdrEnvRT) _customHdrEnvRT.dispose();
    if (_customHdrRawTex) _customHdrRawTex.dispose();
    _customHdrEnvRT = envRT;
    _customHdrRawTex = rawTex;
    scene.environment = envRT.texture;
    if (typeof intensity === 'number' && Number.isFinite(intensity)) {
      scene.environmentIntensity = clamp(intensity, 0.2, 3.0);
    }
    setHdrBackgroundVisible(showBackground);
    notifyHdrState({ status: 'ready', url, name });
  } catch (err) {
    notifyHdrState({ status: 'error', url, name, error: String(err && err.message ? err.message : err) });
  }
}

let _lastIdleRender = 0;
function animate() {
  requestAnimationFrame(animate);
  if (document.hidden && !state.recording) {
    lastFrameTime = 0;
    return;
  }
  const now = performance.now();
  const activeMotion = state.autoOrbit || state.sweep || state.recording || state.carrier === 'quicksand_block' || state.pointerDragging;
  if (!activeMotion && _lastIdleRender && (now - _lastIdleRender) < 50) {
    return;
  }
  _lastIdleRender = now;
  const dt = lastFrameTime ? Math.min((now - lastFrameTime) / 1000, 0.05) : 0.016;
  lastFrameTime = now;
  elapsedTime += dt;
  const t = elapsedTime;
  updateSharedTime(t);
  updateOrbit(dt);
  updatePointLight(t);
  updateCarrierFx(t);
  updateCarrierSystems(dt);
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
    setEffects,
    applyFitMode,
    setFitMode: applyFitMode,
    setTheme: applyTheme,
    setCameraPreset,
    whenTexturesReady,
    exportPng,
    // V2.3.1 R6 automation surface
    shakeQuicksand,
    stepQuicksand,
    setQuicksandOptions,
    setQuicksandPalette(palette) { return setQuicksandOptions({ palette }); },
    setCarrierTilt,
    setBlockTilt: setCarrierTilt,
    setCardTilt: setCarrierTilt,
    flipCard,
    setCardFlip,
    setParallaxOptions,
    setCardFinish(finish) { return setParallaxOptions({ finish }); },
    getState,
    async setSource(source = {}) {
      const nextSource = {
        project_id: source.project_id ?? state.source.project_id ?? '',
        artifact_id: source.artifact_id ?? '',
        revision: source.revision ?? 0,
        image_url: source.image_url || source.image || '',
      };
      if (source.carrier && !state.userTouched.carrier) {
        const id = resolveCarrier(source.carrier);
        if (id) state.carrier = id;
      }
      return loadProject('', state.carrier, source.title || '', { source: nextSource });
    },
    snapshotDataUrl() {
      if (state.fallback2d) return fallback2dDataUrl(1600, 1600);
      renderer.render(scene, camera);
      return renderer.domElement.toDataURL('image/png');
    },
    getSummary() {
      refreshCarrierInfo();
      return {
        ready: state.ready,
        title: state.manifest?.title || '',
        carrier: state.carrier,
        carrier_id: state.carrier,
        lighting: state.lighting,
        theme: state.theme,
        fit_mode: state.fitMode,
        effects: state.effects,
        fallback2d: state.fallback2d,
        webgl: state.webgl,
        textures_ready: state.texturesReady,
        source: { ...state.source },
        preset_schema_version: state.presetSchemaVersion,
        carrier_info: state.carrierInfo || {},
        color: { input: 'sRGB', output: 'sRGB', toneMapping: 'ACESFilmic' },
        renderer_info: (renderer && !state.fallback2d) ? {
          pixel_ratio: renderer.getPixelRatio(),
          max_anisotropy: renderer.capabilities.getMaxAnisotropy(),
          max_texture_size: renderer.capabilities.maxTextureSize,
        } : null,
        fx: {
          tilt_deg: {
            x: +(state.tilt.x * 180 / Math.PI).toFixed(2),
            y: +(state.tilt.y * 180 / Math.PI).toFixed(2),
            z: +(state.tilt.z * 180 / Math.PI).toFixed(2),
          },
          quicksand: state.carrier === 'quicksand_block' && quicksandSystem
            ? quicksandSystem.getState(getGravityLocal()) : null,
          parallax: getParallaxState(),
          flip: {
            flip: !!state.parallax.flip,
            flip_deg: +(state.parallax.flipAngle * 180 / Math.PI).toFixed(2),
          },
        },
        layers: state.layers.map((l) => ({
          id: l.id,
          name: l.name,
          process: l.process,
          substrate: l.substrate,
          z: l.z,
          hasMask: l.hasMask,
          visible: l.visible,
          face: l.face || 'front',
        })),
      };
    },
    postMessageToHost: postToHost,
  };
}

installApi();
window.__MATERIAL_LAB__ = {
  shakeQuicksand: (...args) => MaterialViewer.shakeQuicksand(...args),
  flipCard: (...args) => MaterialViewer.flipCard(...args),
  getState: () => MaterialViewer.getState(),
  setCarrier: (id, opts) => MaterialViewer.setCarrier(id, opts),
  setCarrierTilt: (...args) => MaterialViewer.setCarrierTilt(...args),
  stepQuicksand: (...args) => MaterialViewer.stepQuicksand(...args),
  setQuicksandOptions: (...args) => MaterialViewer.setQuicksandOptions(...args),
  setParallaxOptions: (...args) => MaterialViewer.setParallaxOptions(...args),
  setCardFinish: (...args) => MaterialViewer.setCardFinish(...args),
};
boot();



