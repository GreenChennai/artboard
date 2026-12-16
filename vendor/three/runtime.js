/* Artboard Three.js runtime — offline classic-script host bridge (three.js r187, MIT).
 *
 * Load order (classic scripts work from both http:// and file://):
 *   1. vendor/three/three.min.js  (global THREE: core + RoomEnvironment, RoundedBoxGeometry,
 *                                  GLTFLoader, BufferGeometryUtils)
 *   2. optional assets/vendor/artboard-clock.js
 *   3. vendor/three/runtime.js    (this file; exposes window.ABThree)
 *
 * Deterministic contract:
 *   - window.__seek(t) / window.__SEEK__ / window.render(t) / ABThree.renderAt(t) render a frame
 *     purely as a function of t (no wall-clock requestAnimationFrame drift).
 *   - window.__abThreeReady = true once the first frame is rendered (or window.__abThreeError on failure).
 *   - With artboard-clock.js loaded, ABThree registers itself through window.__ab.onRender(t).
 *   - data-t="1.25" on the canvas pins a static timestamp (no live preview loop).
 */
(function (W) {
  'use strict';

  var T = W.THREE;
  if (!T) {
    W.__abThreeError = 'THREE_MISSING: vendor/three/three.min.js must load before runtime.js';
    throw new Error(W.__abThreeError);
  }

  var VERSION = '2.2.3';
  var THREE_VERSION = (T.REVISION ? 'r' + T.REVISION : 'r187');
  var DEG = Math.PI / 180;

  /* ------------------------------------------------------------------ palette + seeded rng */

  var DEFAULT_COLORS = {
    'text-3d': ['#FFD76A', '#FF7A3D', '#6AD7FF'],
    'glass-ring': ['#7C5CFF', '#22D3EE', '#FF5CA8'],
    'chrome-blob': ['#E8ECF2', '#FF4FD8', '#39E6FF'],
    'clay-shapes': ['#FF9A8B', '#FFD36E', '#7FD1AE', '#7CA8FF', '#C59BFF'],
    'wireframe-vortex': ['#00F0FF', '#7C4DFF', '#FF2E93'],
    'podium-stage': ['#EDE7DD', '#FFB24D', '#39C6FF'],
    'crystal-prism': ['#BFE9FF', '#FF4FD8', '#4DF2FF'],
    'piano-stage': ['#F5F3EE', '#FF3B6B', '#23D5FF'],
    'custom': ['#EDE7DD', '#FF7A3D', '#6AD7FF']
  };

  function seeded(seed) {
    var a = (seed >>> 0) || 1;
    return function () {
      a |= 0; a = (a + 0x6D2B79F5) | 0;
      var t = Math.imul(a ^ (a >>> 15), 1 | a);
      t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
      return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
    };
  }

  function assign(target) {
    for (var i = 1; i < arguments.length; i++) {
      var src = arguments[i];
      if (src) for (var k in src) if (Object.prototype.hasOwnProperty.call(src, k)) target[k] = src[k];
    }
    return target;
  }

  function buildPalette(preset, colors) {
    var defaults = (DEFAULT_COLORS[preset] || DEFAULT_COLORS.custom).slice();
    var given = Array.isArray(colors) ? colors : [];
    var out = [];
    for (var i = 0; i < Math.max(defaults.length, given.length); i++) {
      out.push(given[i] || defaults[i % defaults.length]);
    }
    return out;
  }

  /* ------------------------------------------------------------------ materials */

  var MATERIAL_FACTORIES = {
    chrome: function (c, extra) {
      return new T.MeshPhysicalMaterial(assign({
        color: 0xF2F5FA, metalness: 1, roughness: 0.07, clearcoat: 1, clearcoatRoughness: 0.04,
        envMapIntensity: 2.0
      }, extra));
    },
    gold: function (c, extra) {
      return new T.MeshPhysicalMaterial(assign({
        color: 0xFFC44F, metalness: 1, roughness: 0.19, clearcoat: 1, clearcoatRoughness: 0.06,
        envMapIntensity: 2.0
      }, extra));
    },
    glass: function (c, extra) {
      var attenuation = new T.Color(c[0] || '#BFE9FF');
      return new T.MeshPhysicalMaterial(assign({
        color: 0xFFFFFF, metalness: 0, roughness: 0.05, transmission: 0.96, thickness: 1.05, ior: 1.5,
        iridescence: 0.65, iridescenceIOR: 1.35, iridescenceThicknessRange: [120, 620],
        clearcoat: 1, clearcoatRoughness: 0.05, attenuationColor: attenuation, attenuationDistance: 2.4,
        envMapIntensity: 1.35, specularIntensity: 1
      }, extra));
    },
    'frosted-glass': function (c, extra) {
      var attenuation = new T.Color(c[0] || '#BFE9FF');
      return new T.MeshPhysicalMaterial(assign({
        color: 0xFFFFFF, metalness: 0, roughness: 0.46, transmission: 0.92, thickness: 0.85, ior: 1.45,
        iridescence: 0.35, clearcoat: 0.35, clearcoatRoughness: 0.4,
        attenuationColor: attenuation, attenuationDistance: 2.0, envMapIntensity: 1.15
      }, extra));
    },
    clay: function (c, extra) {
      var base = new T.Color(c[0] || '#FF9A8B');
      var sheen = base.clone().lerp(new T.Color(0xffffff), 0.55);
      return new T.MeshPhysicalMaterial(assign({
        color: base, roughness: 0.76, metalness: 0, clearcoat: 0.18, clearcoatRoughness: 0.65,
        sheen: 0.5, sheenRoughness: 0.75, sheenColor: sheen, envMapIntensity: 0.75
      }, extra));
    },
    neon: function (c, extra) {
      return new T.MeshPhysicalMaterial(assign({
        color: new T.Color(c[0] || '#00F0FF'), emissive: new T.Color(c[1] || '#FF2E93'),
        emissiveIntensity: 1.5, metalness: 0.25, roughness: 0.22, clearcoat: 1, clearcoatRoughness: 0.15,
        envMapIntensity: 1.2
      }, extra));
    },
    wireframe: function (c, extra) {
      return new T.MeshBasicMaterial(assign({
        color: new T.Color(c[1] || '#00F0FF'), wireframe: true, transparent: true, opacity: 0.92,
        toneMapped: false
      }, extra));
    },
    matte: function (c, extra) {
      return new T.MeshStandardMaterial(assign({
        color: new T.Color(c[0] || '#E9E9EE'), roughness: 0.86, metalness: 0, envMapIntensity: 0.85
      }, extra));
    }
  };

  function makeMaterial(name, colors, extra) {
    var key = name || 'matte';
    var factory = MATERIAL_FACTORIES[key];
    if (!factory) throw new Error('UNKNOWN_MATERIAL: ' + key + ' (available: ' + Object.keys(MATERIAL_FACTORIES).join(', ') + ')');
    var mat = factory(colors || [], extra || {});
    mat.name = 'ab-material-' + key;
    return mat;
  }

  function applyMaterial(root, material) {
    root.traverse(function (o) { if (o.isMesh) o.material = material; });
    return root;
  }

  /* ------------------------------------------------------------------ renderer / scene / env */

  function createRenderer(canvas, opts) {
    opts = opts || {};
    var renderer;
    try {
      renderer = new T.WebGLRenderer({
        canvas: canvas, antialias: true, alpha: true, premultipliedAlpha: true,
        preserveDrawingBuffer: true, powerPreference: 'high-performance'
      });
    } catch (err) {
      throw new Error('WEBGL_UNAVAILABLE: ' + (err && err.message || err));
    }
    var width = opts.width || 800, height = opts.height || 800;
    var pr = opts.pixelRatio || 1;
    renderer.setPixelRatio(pr);
    renderer.setSize(width, height, false);
    renderer.outputColorSpace = T.SRGBColorSpace;
    renderer.toneMapping = T.ACESFilmicToneMapping;
    renderer.toneMappingExposure = opts.exposure || 1.05;
    renderer.shadowMap.enabled = true;
    renderer.shadowMap.type = T.PCFSoftShadowMap;
    renderer.setClearColor(0x000000, 0);
    return renderer;
  }

  function createScene(opts) {
    var scene = new T.Scene();
    if (opts && opts.background) scene.background = new T.Color(opts.background);
    return scene;
  }

  function buildEnvironment(renderer) {
    try {
      if (!T.RoomEnvironment || !T.PMREMGenerator) return null;
      var pmrem = new T.PMREMGenerator(renderer);
      var envScene = new T.RoomEnvironment();
      var rt = pmrem.fromScene(envScene, 0.04);
      pmrem.dispose();
      if (typeof envScene.dispose === 'function') envScene.dispose();
      return rt;
    } catch (err) {
      return null;
    }
  }

  function createCamera(width, height, fov) {
    var aspect = (width || 1) / (height || 1);
    return new T.PerspectiveCamera(fov || 35, aspect, 0.05, 200);
  }

  function setCameraOrbit(camera, opts) {
    opts = opts || {};
    var target = new T.Vector3().fromArray(opts.target || [0, 0, 0]);
    var az = (opts.azim == null ? 0 : opts.azim) * DEG;
    var el = (opts.elev == null ? 0 : opts.elev) * DEG;
    var dist = opts.dist == null ? 7 : opts.dist;
    camera.position.set(
      target.x + Math.sin(az) * Math.cos(el) * dist,
      target.y + Math.sin(el) * dist,
      target.z + Math.cos(az) * Math.cos(el) * dist
    );
    camera.up.set(0, 1, 0);
    camera.lookAt(target);
    var baseFov = opts.fov == null ? 35 : opts.fov;
    var aspect = camera.aspect || 1;
    camera.fov = aspect < 1 ? 2 * Math.atan(Math.tan(baseFov * DEG / 2) / aspect) / DEG : baseFov;
    camera.near = 0.05;
    camera.far = 200;
    camera.updateProjectionMatrix();
    return camera;
  }

  function frameBox(camera, box, opts) {
    opts = opts || {};
    var center = box.getCenter(new T.Vector3());
    var sphere = box.getBoundingSphere(new T.Sphere());
    var radius = Math.max(sphere.radius, 0.01);
    var fov = opts.fov == null ? 35 : opts.fov;
    var aspect = camera.aspect || 1;
    var tanV = Math.tan(fov * DEG / 2);
    var tanLim = aspect < 1 ? tanV * aspect : tanV;
    var dist = radius / Math.sin(Math.atan(tanLim)) * 1.12;
    return { target: [center.x, center.y, center.z], azim: opts.azim == null ? 24 : opts.azim,
      elev: opts.elev == null ? 12 : opts.elev, dist: dist, fov: fov };
  }

  /* ------------------------------------------------------------------ glow sprites */

  var _glowTex = null;
  function glowTexture() {
    if (_glowTex) return _glowTex;
    var c = document.createElement('canvas');
    c.width = c.height = 128;
    var g = c.getContext('2d');
    var grd = g.createRadialGradient(64, 64, 0, 64, 64, 64);
    grd.addColorStop(0, 'rgba(255,255,255,1)');
    grd.addColorStop(0.3, 'rgba(255,255,255,0.6)');
    grd.addColorStop(0.65, 'rgba(255,255,255,0.16)');
    grd.addColorStop(1, 'rgba(255,255,255,0)');
    g.fillStyle = grd;
    g.fillRect(0, 0, 128, 128);
    _glowTex = new T.CanvasTexture(c);
    _glowTex.colorSpace = T.SRGBColorSpace;
    return _glowTex;
  }

  function addGlow(parent, color, x, y, z, scale, opacity) {
    var mat = new T.SpriteMaterial({
      map: glowTexture(), color: new T.Color(color), transparent: true,
      opacity: opacity == null ? 0.55 : opacity, blending: T.AdditiveBlending, depthWrite: false,
      toneMapped: false
    });
    var s = new T.Sprite(mat);
    s.position.set(x, y, z);
    s.scale.set(scale, scale, 1);
    parent.add(s);
    return s;
  }

  /* ------------------------------------------------------------------ lights */

  function addDirectional(scene, color, intensity, pos, opts) {
    opts = opts || {};
    var l = new T.DirectionalLight(color, intensity);
    l.position.set(pos[0], pos[1], pos[2]);
    if (opts.castShadow) {
      l.castShadow = true;
      l.shadow.mapSize.set(opts.mapSize || 1024, opts.mapSize || 1024);
      var s = opts.shadowSize || 10;
      l.shadow.camera.left = -s; l.shadow.camera.right = s;
      l.shadow.camera.top = s; l.shadow.camera.bottom = -s;
      l.shadow.camera.near = 0.5; l.shadow.camera.far = 40;
      l.shadow.bias = opts.bias == null ? -0.0005 : opts.bias;
      l.shadow.normalBias = opts.normalBias == null ? 0.02 : opts.normalBias;
      l.shadow.radius = opts.radius || 4;
    }
    if (opts.target) {
      l.target.position.set(opts.target[0], opts.target[1], opts.target[2]);
      scene.add(l.target);
    }
    scene.add(l);
    return l;
  }

  function addPoint(scene, color, intensity, pos, distance, decay) {
    var l = new T.PointLight(color, intensity, distance == null ? 20 : distance, decay == null ? 2 : decay);
    l.position.set(pos[0], pos[1], pos[2]);
    scene.add(l);
    return l;
  }

  function addSpot(scene, color, intensity, pos, target, opts) {
    opts = opts || {};
    var l = new T.SpotLight(color, intensity, opts.distance || 32, opts.angle || 0.55, opts.penumbra || 0.65, opts.decay || 1.5);
    l.position.set(pos[0], pos[1], pos[2]);
    l.target.position.set(target[0], target[1], target[2]);
    scene.add(l.target);
    if (opts.castShadow) {
      l.castShadow = true;
      l.shadow.mapSize.set(opts.mapSize || 1024, opts.mapSize || 1024);
      l.shadow.camera.near = 0.5;
      l.shadow.camera.far = 30;
      l.shadow.bias = opts.bias == null ? -0.0005 : opts.bias;
      l.shadow.normalBias = opts.normalBias == null ? 0.02 : opts.normalBias;
      l.shadow.radius = opts.radius || 4;
    }
    scene.add(l);
    return l;
  }

  function softShadowFloor(scene, y, size, opacity) {
    var floor = new T.Mesh(
      new T.PlaneGeometry(size || 26, size || 26),
      new T.ShadowMaterial({ opacity: opacity == null ? 0.28 : opacity, transparent: true })
    );
    floor.rotation.x = -Math.PI / 2;
    floor.position.y = y;
    floor.receiveShadow = true;
    floor.name = 'ab-shadow-floor';
    scene.add(floor);
    return floor;
  }

  /* ------------------------------------------------------------------ studio lighting rigs */

  function pickColor(c, i, fallback) {
    return (c && c[i]) || fallback;
  }

  var LIGHTING_RIGS = {
    'studio-soft': function (scene, c) {
      addDirectional(scene, 0xFFF4E6, 2.2, [4.2, 6.5, 5.5], {
        castShadow: true, mapSize: 2048, shadowSize: 14, radius: 5, bias: -0.0005, normalBias: 0.02
      });
      scene.add(new T.HemisphereLight(0xE8F0FF, 0xFFE4D2, 0.72));
      addDirectional(scene, pickColor(c, 2, '#BFD4FF'), 1.45, [-5, 2.5, -5]);
      addDirectional(scene, 0xFFE0C0, 0.55, [0, -3, 3]);
      return { envIntensity: 0.92, exposure: 1.03 };
    },
    'cyber-neon': function (scene, c) {
      var c1 = pickColor(c, 1, '#22D3EE'), c2 = pickColor(c, 2, '#FF2E93');
      addDirectional(scene, 0xEAF4FF, 1.15, [2.5, 5.5, 5.5], { castShadow: true, shadowSize: 10, radius: 4 });
      addPoint(scene, c1, 28, [-3.6, 1.2, 2.8], 22, 2);
      addPoint(scene, c2, 34, [3.4, 0.4, 2.2], 22, 2);
      addDirectional(scene, c1, 1.5, [-2, 3, -5]);
      addDirectional(scene, c2, 1.1, [3, 1.5, -4.5]);
      scene.add(new T.HemisphereLight(0x1A3550, 0x0A0614, 0.7));
      return { envIntensity: 0.5, exposure: 1.08 };
    },
    'warm-sunset': function (scene, c) {
      addDirectional(scene, 0xFFB26B, 3.0, [-5, 3.2, 4.2], { castShadow: true, shadowSize: 10, radius: 5 });
      scene.add(new T.HemisphereLight(0xFFD9B8, 0x402030, 0.75));
      addDirectional(scene, pickColor(c, 2, '#FF5C9A'), 2.0, [4, 2, -4.5]);
      addPoint(scene, 0xFFD08A, 26, [0, 2.5, -2], 20, 2);
      return { envIntensity: 0.55, exposure: 1.05 };
    },
    'dark-rim': function (scene, c) {
      var c1 = pickColor(c, 1, '#FF7A3D'), c2 = pickColor(c, 2, '#6AD7FF');
      addDirectional(scene, 0xFFF0E0, 1.5, [3, 5, 5], { castShadow: true, shadowSize: 9, radius: 4 });
      addDirectional(scene, c2, 3.2, [-4, 3.2, -4.2]);
      addDirectional(scene, c1, 2.6, [4.2, 1.4, -3.2]);
      scene.add(new T.HemisphereLight(0x22305A, 0x08080F, 0.46));
      return { envIntensity: 0.46, exposure: 1.2 };
    },
    'clay-pastel': function (scene, c) {
      addDirectional(scene, 0xFFF3E5, 1.85, [3.8, 7.5, 6], { castShadow: true, shadowSize: 9, radius: 6 });
      scene.add(new T.HemisphereLight(0xFFF6EE, 0xFFD2C0, 0.92));
      addDirectional(scene, pickColor(c, 2, '#FFC0D8'), 0.7, [-4.5, 2, -3]);
      addDirectional(scene, 0xDBE9FF, 0.42, [-3, 3, 5]);
      return { envIntensity: 0.5, exposure: 0.98 };
    },
    'volumetric-stage': function (scene, c) {
      var c1 = pickColor(c, 1, '#FFB24D'), c2 = pickColor(c, 2, '#39C6FF');
      addSpot(scene, 0xFFF4E0, 280, [0.5, 7.5, 3.2], [0, 0.4, 0], { castShadow: true, angle: 0.5, penumbra: 0.7, decay: 1.4, distance: 30, mapSize: 1024 });
      addDirectional(scene, c2, 2.4, [-4.5, 2.2, -4.5]);
      addDirectional(scene, c1, 1.8, [4.5, 3.5, -4]);
      scene.add(new T.HemisphereLight(0x1B2B44, 0x090810, 0.5));
      return { envIntensity: 0.3, exposure: 1.15 };
    }
  };

  function setupLighting(scene, rigName, colorsHex) {
    var fn = LIGHTING_RIGS[rigName] || LIGHTING_RIGS['studio-soft'];
    var rig = fn(scene, colorsHex || []);
    rig.name = rigName || 'studio-soft';
    return rig;
  }

  /* ------------------------------------------------------------------ SVG path → THREE.Shape */

  function tokenizeSvgPath(d) {
    var tokens = [];
    var re = /([a-zA-Z])|([-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?)/g;
    var m;
    while ((m = re.exec(d))) {
      if (m[1]) tokens.push({ type: 'cmd', value: m[1] });
      else tokens.push({ type: 'num', value: parseFloat(m[2]) });
    }
    return tokens;
  }

  function svgPathToShapePath(d) {
    var sp = new T.ShapePath();
    var tokens = tokenizeSvgPath(d);
    var i = 0, cmd = null, cx = 0, cy = 0, sx = 0, sy = 0;
    var lastCtrlX = 0, lastCtrlY = 0, lastCmd = '';
    function num() {
      var tk = tokens[i];
      if (!tk || tk.type !== 'num') throw new Error('SVG_PATH_PARSE: expected number at token ' + i);
      i++;
      return tk.value;
    }
    function hasNum() { return i < tokens.length && tokens[i].type === 'num'; }
    var guard = 0;
    while (i < tokens.length) {
      if (++guard > 200000) throw new Error('SVG_PATH_PARSE: token guard exceeded');
      if (tokens[i].type === 'cmd') {
        cmd = tokens[i].value;
        i++;
        if (cmd === 'Z' || cmd === 'z') {
          cx = sx; cy = sy; lastCmd = 'Z'; cmd = null;
          continue;
        }
      } else if (!cmd) { i++; continue; }
      var rel = cmd >= 'a' && cmd <= 'z';
      var C = cmd.toUpperCase();
      if (C === 'M') {
        var mx = num(), my = num();
        if (rel) { mx += cx; my += cy; }
        sp.moveTo(mx, my);
        cx = sx = mx; cy = sy = my; lastCmd = 'M';
        cmd = rel ? 'l' : 'L';
      } else if (C === 'L') {
        var lx = num(), ly = num();
        if (rel) { lx += cx; ly += cy; }
        sp.lineTo(lx, ly);
        cx = lx; cy = ly; lastCmd = 'L';
      } else if (C === 'H') {
        var hx = num();
        if (rel) hx += cx;
        sp.lineTo(hx, cy);
        cx = hx; lastCmd = 'H';
      } else if (C === 'V') {
        var vy = num();
        if (rel) vy += cy;
        sp.lineTo(cx, vy);
        cy = vy; lastCmd = 'V';
      } else if (C === 'Q') {
        var qx = num(), qy = num(), qex = num(), qey = num();
        if (rel) { qx += cx; qy += cy; qex += cx; qey += cy; }
        sp.quadraticCurveTo(qx, qy, qex, qey);
        lastCtrlX = qx; lastCtrlY = qy; cx = qex; cy = qey; lastCmd = 'Q';
      } else if (C === 'T') {
        var tx = num(), ty = num();
        if (rel) { tx += cx; ty += cy; }
        var rcx = (lastCmd === 'Q' || lastCmd === 'T') ? 2 * cx - lastCtrlX : cx;
        var rcy = (lastCmd === 'Q' || lastCmd === 'T') ? 2 * cy - lastCtrlY : cy;
        sp.quadraticCurveTo(rcx, rcy, tx, ty);
        lastCtrlX = rcx; lastCtrlY = rcy; cx = tx; cy = ty; lastCmd = 'T';
      } else if (C === 'C') {
        var c1x = num(), c1y = num(), c2x = num(), c2y = num(), cex = num(), cey = num();
        if (rel) { c1x += cx; c1y += cy; c2x += cx; c2y += cy; cex += cx; cey += cy; }
        sp.bezierCurveTo(c1x, c1y, c2x, c2y, cex, cey);
        lastCtrlX = c2x; lastCtrlY = c2y; cx = cex; cy = cey; lastCmd = 'C';
      } else if (C === 'S') {
        var s2x = num(), s2y = num(), sex = num(), sey = num();
        if (rel) { s2x += cx; s2y += cy; sex += cx; sey += cy; }
        var sc1x = (lastCmd === 'C' || lastCmd === 'S') ? 2 * cx - lastCtrlX : cx;
        var sc1y = (lastCmd === 'C' || lastCmd === 'S') ? 2 * cy - lastCtrlY : cy;
        sp.bezierCurveTo(sc1x, sc1y, s2x, s2y, sex, sey);
        lastCtrlX = s2x; lastCtrlY = s2y; cx = sex; cy = sey; lastCmd = 'S';
      } else if (C === 'Z') {
        cx = sx; cy = sy; lastCmd = 'Z'; cmd = null;
      } else {
        var skipped = 0;
        while (hasNum()) { num(); skipped++; }
        if (!skipped) throw new Error('SVG_PATH_PARSE: unsupported command ' + cmd);
      }
    }
    return sp;
  }

  function svgPathToShapes(d) {
    if (!d || !String(d).trim()) return [];
    return svgPathToShapePath(String(d)).toShapes() || [];
  }

  /* ------------------------------------------------------------------ 3D text from glyph outlines */

  function text3D(opts) {
    opts = opts || {};
    var glyphs = opts.glyphs || [];
    var colors = opts.colors || DEFAULT_COLORS.custom;
    var matName = opts.material || 'gold';
    var material = (opts.materialInstance) || makeMaterial(matName, colors, opts.materialExtra || {});
    var depth = opts.depth == null ? 0.24 : +opts.depth;
    var bevel = opts.bevel == null ? 0.022 : +opts.bevel;
    if (!(depth > 0)) depth = 0.24;
    if (!(bevel >= 0)) bevel = 0;
    var inner = new T.Group();
    var cursor = 0;
    var count = 0;
    for (var i = 0; i < glyphs.length; i++) {
      var g = glyphs[i] || {};
      var d = g.d || '';
      if (d) {
        var shapes = svgPathToShapes(d);
        if (shapes.length) {
          var geo = new T.ExtrudeGeometry(shapes, {
            depth: depth, steps: 1, curveSegments: opts.curveSegments || 10,
            bevelEnabled: bevel > 0,
            bevelThickness: bevel, bevelSize: bevel * 0.9, bevelOffset: 0, bevelSegments: 4
          });
          geo.translate(0, 0, -depth / 2);
          geo.computeVertexNormals();
          var mesh = new T.Mesh(geo, material);
          mesh.position.x = cursor;
          mesh.castShadow = true;
          mesh.receiveShadow = true;
          inner.add(mesh);
          count++;
        }
      }
      cursor += (g.adv == null ? 0.6 : +g.adv);
    }
    if (!count) throw new Error('TEXT3D_EMPTY: no glyph outlines were provided');
    inner.updateMatrixWorld(true);
    var box = new T.Box3().setFromObject(inner);
    var center = box.getCenter(new T.Vector3());
    var size = box.getSize(new T.Vector3());
    inner.position.set(-center.x, -center.y, -center.z);
    var fitW = opts.fitWidth == null ? 3.4 : opts.fitWidth;
    var fitH = opts.fitHeight == null ? 2.1 : opts.fitHeight;
    var scale = Math.min(fitW / Math.max(size.x, 1e-4), fitH / Math.max(size.y, 1e-4));
    scale = Math.min(scale, opts.maxScale == null ? 4.6 : opts.maxScale);
    var stage = new T.Group();
    stage.scale.setScalar(scale);
    stage.add(inner);
    var group = new T.Group();
    group.add(stage);
    return { group: group, inner: inner, stage: stage, material: material, size: size, scale: scale };
  }

  /* ------------------------------------------------------------------ preset: text-3d */

  function presetText3D(ctx) {
    var p = ctx.params;
    var matName = ctx.material || 'gold';
    var out = text3D({
      glyphs: p.glyphs || [], material: matName, colors: ctx.colors,
      depth: p.depth, bevel: p.bevel
    });
    ctx.scene.add(out.group);
    var metallic = matName === 'gold' || matName === 'chrome';
    if (metallic) {
      /* 提亮金属前脸：环境反射强度翻倍 + 金色粗糙度控制在 0.18~0.22，并抬高暗场环境光底 */
      out.material.envMapIntensity = Math.max(out.material.envMapIntensity || 0, 2.0);
      if (matName === 'gold') out.material.roughness = 0.19;
      ctx.envBoost = Math.max(ctx.envBoost || 0, 0.95);
      /* 相机上方约 25°(elev 7° + 25° = 32°)的柔和前上方补光/高光主光，让正脸呈现金箔般通透高光 */
      var camAz = 21 * DEG, fillEl = 32 * DEG, fillR = 6;
      addDirectional(ctx.scene, 0xFFF6E2, 2.4, [
        Math.sin(camAz) * Math.cos(fillEl) * fillR,
        Math.sin(fillEl) * fillR,
        Math.cos(camAz) * Math.cos(fillEl) * fillR
      ]);
    }
    var halfH = out.size.y * out.scale / 2;
    var halfW = out.size.x * out.scale / 2;
    /* 透明底悬浮字撤掉生硬落影平面，保证叠贴海报时边缘干净；不透明棚拍保留贴近且柔和的接触影 */
    if (!p.transparent) softShadowFloor(ctx.scene, -halfH - 0.22, 18, 0.14);
    if (matName === 'neon' || matName === 'wireframe') {
      addGlow(ctx.scene, ctx.color(1, '#FF7A3D'), 0, 0, -0.45,
        Math.max(out.size.x * out.scale * 1.8, 3.2), 0.32);
    }
    /* 依据挤出字包围盒 + 旋转/浮动动画余量解析求解相机距离，使字宽稳定占画布 ~72–78% */
    var fov = 34, azim = 21, elev = 7, fillX = 0.77, fillY = 0.82;
    var aspect = ctx.width / ctx.height;
    var tanBase = Math.tan(fov * DEG / 2);
    var tanV = tanBase * Math.max(1, 1 / aspect);
    var tanH = tanBase * Math.max(1, aspect);
    var camDir = new T.Vector3(
      Math.sin(azim * DEG) * Math.cos(elev * DEG),
      Math.sin(elev * DEG),
      Math.cos(azim * DEG) * Math.cos(elev * DEG)
    );
    var camRight = new T.Vector3(Math.cos(azim * DEG), 0, -Math.sin(azim * DEG));
    var camUp = new T.Vector3().crossVectors(camDir, camRight).normalize();
    var hw = halfW, hh = halfH, hd = Math.max(out.size.z * out.scale / 2, 0.02);
    var yawMax = 0.31, pitchMax = 0.045, bobMax = 0.07;
    var yaws = [0, yawMax, -yawMax, yawMax * 0.5, -yawMax * 0.5], pitches = [0, pitchMax, -pitchMax], yOffs = [0, bobMax, -bobMax];
    var corner = new T.Vector3(), euler = new T.Euler(), maxZc = 0;
    var pts0 = [], ptsAll = [];
    for (var ey = -1; ey <= 1; ey += 2) {
      for (var eyy = -1; eyy <= 1; eyy += 2) {
        for (var ez = -1; ez <= 1; ez += 2) {
          corner.set(ey * hw, eyy * hh, ez * hd);
          pts0.push(corner.clone());
          if (corner.dot(camDir) > maxZc) maxZc = corner.dot(camDir);
        }
      }
    }
    for (var yi = 0; yi < yaws.length; yi++) {
      for (var pi = 0; pi < pitches.length; pi++) {
        euler.set(pitches[pi], yaws[yi], 0);
        for (var sx = -1; sx <= 1; sx += 2) {
          for (var sy = -1; sy <= 1; sy += 2) {
            for (var sz = -1; sz <= 1; sz += 2) {
              for (var bo = 0; bo < yOffs.length; bo++) {
                corner.set(sx * hw, sy * hh + yOffs[bo], sz * hd).applyEuler(euler);
                ptsAll.push(corner.clone());
                if (corner.dot(camDir) > maxZc) maxZc = corner.dot(camDir);
              }
            }
          }
        }
      }
    }
    function fitExtents(points, d, sr, su) {
      var minX = Infinity, maxX = -Infinity, minY = Infinity, maxY = -Infinity;
      for (var i = 0; i < points.length; i++) {
        var p = points[i];
        var depth = d - p.dot(camDir);
        var nx = (p.dot(camRight) - (sr || 0)) / (depth * tanH);
        var ny = (p.dot(camUp) - (su || 0)) / (depth * tanV);
        if (nx < minX) minX = nx;
        if (nx > maxX) maxX = nx;
        if (ny < minY) minY = ny;
        if (ny > maxY) maxY = ny;
      }
      return { minX: minX, maxX: maxX, minY: minY, maxY: maxY };
    }
    function fitScore(d) {
      var e = fitExtents(pts0, d, 0, 0);
      return Math.max(((e.maxX - e.minX) * 0.5) / fillX, ((e.maxY - e.minY) * 0.5) / fillY);
    }
    var lo = maxZc + 0.05, hi = 60;
    for (var bi = 0; bi < 40; bi++) {
      var bm = (lo + hi) / 2;
      if (fitScore(bm) > 1) lo = bm; else hi = bm;
    }
    var fitDist = (lo + hi) / 2;
    /* 透视会让近侧略大/远侧略小，平移相机(保持视向)把 t=0 静止姿态的投影包围盒精确居中 */
    var shiftRange = maxZc + 8, srLo = -shiftRange, srHi = shiftRange;
    for (var si = 0; si < 36; si++) {
      var sm = (srLo + srHi) / 2, se = fitExtents(pts0, fitDist, sm, 0);
      if (se.maxX + se.minX > 0) srLo = sm; else srHi = sm;
    }
    var sr = (srLo + srHi) / 2, suLo = -shiftRange, suHi = shiftRange;
    for (var ui = 0; ui < 36; ui++) {
      var um = (suLo + suHi) / 2, ue = fitExtents(pts0, fitDist, sr, um);
      if (ue.maxY + ue.minY > 0) suLo = um; else suHi = um;
    }
    var su = (suLo + suHi) / 2;
    /* 保险：若旋转/浮动极值帧接近裁切，则略拉远相机 */
    for (var ci = 0; ci < 3; ci++) {
      var ce = fitExtents(ptsAll, fitDist, sr, su);
      var clip = Math.max(ce.maxX, -ce.minX, ce.maxY, -ce.minY);
      if (clip <= 0.92) break;
      fitDist *= clip / 0.92;
    }
    var target = camRight.clone().multiplyScalar(sr).add(camUp.clone().multiplyScalar(su));
    ctx.setCamera({ azim: azim, elev: elev, dist: fitDist, target: [target.x, target.y, target.z], fov: fov });
    return {
      update: function (t) {
        out.group.rotation.y = Math.sin(t * 0.9) * 0.26 + Math.sin(t * 0.37) * 0.05;
        out.group.rotation.x = Math.sin(t * 0.7) * 0.045;
        out.group.position.y = Math.sin(t * 1.05) * 0.07;
      }
    };
  }

  /* ------------------------------------------------------------------ preset: glass-ring */

  function presetGlassRing(ctx) {
    var colors = ctx.colors;
    var c0 = ctx.color(0, '#7C5CFF'), c1 = ctx.color(1, '#22D3EE'), c2 = ctx.color(2, '#FF5CA8');
    var group = new T.Group();
    ctx.scene.add(group);

    var glassMat = new T.MeshPhysicalMaterial({
      color: 0xFFFFFF, metalness: 0, roughness: 0.08, transmission: 0.96, thickness: 0.8, ior: 1.45,
      iridescence: 0.9, iridescenceIOR: 1.32, iridescenceThicknessRange: [120, 620],
      clearcoat: 1, clearcoatRoughness: 0.05, attenuationColor: new T.Color(c0), attenuationDistance: 2.2,
      envMapIntensity: 1.5, specularIntensity: 1
    });
    if (ctx.material) glassMat = ctx.materialFor(ctx.material, colors);

    var ring = new T.Mesh(new T.TorusGeometry(1.5, 0.46, 64, 180), glassMat);
    ring.rotation.set(0.88, 0.25, 0.15);
    ring.castShadow = true;
    group.add(ring);

    /* 次级轨道环改用高光不透明 PBR(transmission: 0)，避免两个透射缓冲叠加产生排序接缝 */
    var ring2Mat = new T.MeshPhysicalMaterial({
      color: new T.Color(c1).lerp(new T.Color(0xffffff), 0.22), metalness: 0.45, roughness: 0.06,
      transmission: 0, iridescence: 1, iridescenceIOR: 1.5, iridescenceThicknessRange: [140, 560],
      clearcoat: 1, clearcoatRoughness: 0.04, envMapIntensity: 1.8
    });
    var ring2 = new T.Mesh(new T.TorusGeometry(1.78, 0.17, 48, 170), ring2Mat);
    ring2.rotation.set(1.25, -0.55, 0.3);
    group.add(ring2);

    /* 金属扭结丝带为封闭 TorusKnotGeometry，无开放截断端口 */
    var iriMat = new T.MeshPhysicalMaterial({
      color: new T.Color(c2), metalness: 0.92, roughness: 0.06, iridescence: 1, iridescenceIOR: 1.6,
      clearcoat: 1, clearcoatRoughness: 0.04, envMapIntensity: 1.8
    });
    var knot = new T.Mesh(new T.TorusKnotGeometry(1.18, 0.055, 220, 12, 2, 3), iriMat);
    knot.rotation.set(0.35, 0.5, 0.1);
    group.add(knot);

    var drops = [];
    var spots = [
      [1.65, 0.44, 0.27, 0.32], [-1.52, -0.56, 0.42, 0.25], [1.19, -0.88, -0.19, 0.19],
      [-1.04, 0.92, 0.31, 0.21], [0.42, 1.19, 0.53, 0.15], [-0.42, -1.19, -0.44, 0.17]
    ];
    for (var i = 0; i < spots.length; i++) {
      var d = spots[i];
      /* 水滴同样采用不透明高光 PBR + 虹彩，避免多透射体互相遮挡产生排序接缝 */
      var dm = new T.MeshPhysicalMaterial({
        color: new T.Color(i % 2 ? c1 : c2).lerp(new T.Color(0xffffff), 0.35),
        metalness: 0.35 + (i % 3) * 0.12, roughness: 0.06, transmission: 0,
        iridescence: 1, iridescenceIOR: 1.45, iridescenceThicknessRange: [140, 560],
        clearcoat: 1, clearcoatRoughness: 0.04, envMapIntensity: 1.8
      });
      var drop = new T.Mesh(new T.SphereGeometry(d[3], 40, 28), dm);
      drop.position.set(d[0], d[1], d[2]);
      drop.castShadow = true;
      group.add(drop);
      drops.push({ mesh: drop, base: drop.position.clone(), phase: i * 1.7, amp: 0.1 + (i % 3) * 0.05 });
    }

    var cores = [
      [c1, 0.5, [0.55, 0.15, 0.2]], [c2, 0.32, [-0.72, -0.22, -0.12]], [c0, 0.4, [0.05, -0.52, 0.42]]
    ];
    for (var k = 0; k < cores.length; k++) {
      var core = cores[k];
      var cm = new T.Mesh(new T.SphereGeometry(core[1], 32, 24),
        new T.MeshStandardMaterial({ color: 0x000000, emissive: new T.Color(core[0]), emissiveIntensity: 2.8, roughness: 0.4 }));
      cm.position.set(core[2][0], core[2][1], core[2][2]);
      group.add(cm);
      addGlow(ctx.scene, core[0], core[2][0], core[2][1], core[2][2], core[1] * 5.4, 0.34);
    }

    var haloMat = new T.MeshBasicMaterial({ color: new T.Color(c1), transparent: true, opacity: 0.34, blending: T.AdditiveBlending, depthWrite: false, toneMapped: false });
    var halo = new T.Mesh(new T.TorusGeometry(2.0, 0.012, 6, 180), haloMat);
    halo.rotation.set(1.42, 0.15, 0.2);
    ctx.scene.add(halo);

    /* 轨道半径收紧 + 相机后拉，四周保留 ≥10% 安全边距，杜绝边缘裁切 */
    ctx.setCamera({ azim: 16, elev: 10, dist: 9.1, target: [0, 0, 0], fov: 34 });
    return {
      update: function (t) {
        group.rotation.y = 0.25 + Math.sin(t * 0.42) * 0.38;
        group.rotation.x = Math.sin(t * 0.31) * 0.12;
        ring.rotation.x = 0.88 + Math.sin(t * 0.5) * 0.18;
        ring2.rotation.y = -0.55 + Math.sin(t * 0.36) * 0.22;
        knot.rotation.z = 0.1 + t * 0.24;
        halo.rotation.z = 0.2 + t * 0.16;
        halo.material.opacity = 0.26 + 0.1 * Math.sin(t * 1.6);
        for (var j = 0; j < drops.length; j++) {
          var dr = drops[j];
          dr.mesh.position.y = dr.base.y + Math.sin(t * 1.1 + dr.phase) * dr.amp;
          dr.mesh.position.x = dr.base.x + Math.cos(t * 0.8 + dr.phase) * dr.amp * 0.6;
        }
      }
    };
  }

  /* ------------------------------------------------------------------ preset: chrome-blob */

  function sculptGeometry(geo, amp) {
    var pos = geo.attributes.position;
    var v = new T.Vector3();
    for (var i = 0; i < pos.count; i++) {
      v.fromBufferAttribute(pos, i);
      var d = amp * (Math.sin(v.x * 2.3 + v.y * 1.7) * 0.5 + Math.sin(v.y * 3.1 - v.z * 2.1) * 0.3 + Math.sin(v.z * 4.2 + v.x * 1.3) * 0.2);
      v.multiplyScalar(1 + d);
      pos.setXYZ(i, v.x, v.y, v.z);
    }
    pos.needsUpdate = true;
    geo.computeVertexNormals();
    return geo;
  }

  function presetChromeBlob(ctx) {
    var colors = ctx.colors;
    var c1 = ctx.color(1, '#FF4FD8'), c2 = ctx.color(2, '#39E6FF');
    var group = new T.Group();
    ctx.scene.add(group);

    var chromeMat = ctx.material ? ctx.materialFor(ctx.material, colors) : makeMaterial('chrome', colors);
    var knotGeo = sculptGeometry(new T.TorusKnotGeometry(1.15, 0.4, 260, 56, 2, 3), 0.07);
    var knot = new T.Mesh(knotGeo, chromeMat);
    knot.rotation.set(0.35, 0.2, 0.1);
    knot.castShadow = true;
    knot.receiveShadow = true;
    group.add(knot);

    var brushedMat = new T.MeshPhysicalMaterial({
      color: 0xDDE4ED, metalness: 1, roughness: 0.26, anisotropy: 0.7, clearcoat: 0.6, envMapIntensity: 1.5
    });
    var halo = new T.Mesh(new T.TorusGeometry(1.92, 0.085, 28, 160), brushedMat);
    halo.rotation.set(1.12, 0.2, 0.25);
    halo.castShadow = true;
    group.add(halo);

    var blobGeo = sculptGeometry(new T.IcosahedronGeometry(0.62, 16), 0.16);
    var blob = new T.Mesh(blobGeo, makeMaterial(ctx.material || 'chrome', [ctx.color(0, '#E8ECF2')]));
    blob.position.set(1.5, -0.82, 0.65);
    blob.castShadow = true;
    group.add(blob);

    var sphere = new T.Mesh(new T.SphereGeometry(0.26, 48, 32), makeMaterial(ctx.material || 'chrome', [ctx.color(0, '#E8ECF2')]));
    sphere.position.set(-1.75, 1.05, 0.35);
    sphere.castShadow = true;
    group.add(sphere);

    var dropA = new T.Mesh(new T.SphereGeometry(0.2, 36, 24),
      new T.MeshPhysicalMaterial({ color: new T.Color(c2), metalness: 1, roughness: 0.06, clearcoat: 1, envMapIntensity: 1.7 }));
    dropA.position.set(-1.5, -1.15, 0.75);
    group.add(dropA);
    var dropB = new T.Mesh(new T.SphereGeometry(0.14, 32, 22),
      new T.MeshPhysicalMaterial({ color: new T.Color(c1), metalness: 1, roughness: 0.05, clearcoat: 1, envMapIntensity: 1.7 }));
    dropB.position.set(1.15, 1.35, 0.25);
    group.add(dropB);

    addGlow(ctx.scene, c1, -2.2, -0.9, -1.4, 2.6, 0.35);
    addGlow(ctx.scene, c2, 2.3, 0.9, -1.2, 2.8, 0.32);
    softShadowFloor(ctx.scene, -2.1, 24, 0.24);

    ctx.setCamera({ azim: 28, elev: 12, dist: 7.5, target: [0, 0, 0], fov: 34 });
    return {
      update: function (t) {
        group.rotation.y = 0.12 + Math.sin(t * 0.38) * 0.42;
        group.rotation.x = Math.sin(t * 0.29) * 0.14;
        knot.rotation.z = 0.1 + t * 0.16;
        halo.rotation.z = 0.25 - t * 0.2;
        blob.position.y = -0.82 + Math.sin(t * 0.9 + 0.8) * 0.12;
        sphere.position.y = 1.05 + Math.sin(t * 1.1 + 2.0) * 0.1;
        dropA.position.y = -1.15 + Math.sin(t * 1.3 + 0.4) * 0.12;
        dropB.position.y = 1.35 + Math.sin(t * 1.2 + 1.7) * 0.1;
      }
    };
  }

  /* ------------------------------------------------------------------ preset: clay-shapes */

  function starShape(outer, inner, points) {
    var s = new T.Shape();
    for (var i = 0; i < points * 2; i++) {
      var r = i % 2 ? inner : outer;
      var a = (i / (points * 2)) * Math.PI * 2 - Math.PI / 2;
      var x = Math.cos(a) * r, y = Math.sin(a) * r;
      if (i === 0) s.moveTo(x, y); else s.lineTo(x, y);
    }
    s.closePath();
    return s;
  }

  function presetClayShapes(ctx) {
    var colors = ctx.colors;
    var c0 = ctx.color(0, '#FF9A8B'), c1 = ctx.color(1, '#FFD36E'), c2 = ctx.color(2, '#7FD1AE');
    var c3 = ctx.color(3, '#7CA8FF'), c4 = ctx.color(4, '#C59BFF');
    var group = new T.Group();
    ctx.scene.add(group);

    function clay(hex) {
      return ctx.material ? ctx.materialFor(ctx.material, [hex]) : makeMaterial('clay', [hex]);
    }
    function add(geo, mat, pos, rot) {
      var m = new T.Mesh(geo, mat);
      m.position.set(pos[0], pos[1], pos[2]);
      if (rot) m.rotation.set(rot[0], rot[1], rot[2]);
      m.castShadow = true;
      m.receiveShadow = true;
      group.add(m);
      return m;
    }

    var baseMat = new T.MeshPhysicalMaterial({ color: 0xEADCC8, roughness: 0.82, metalness: 0, clearcoat: 0.12, clearcoatRoughness: 0.8, envMapIntensity: 0.6 });
    var base = add(new T.RoundedBoxGeometry(5.8, 0.36, 3.9, 6, 0.18), baseMat, [0, -0.18, 0]);
    base.receiveShadow = true;

    var capsule = add(new T.CapsuleGeometry(0.34, 0.68, 12, 32), clay(c0), [-1.55, 0.68, 0.25], [0.08, 0.1, -0.12]);
    var ball = add(new T.SphereGeometry(0.44, 48, 36), clay(c1), [-0.55, 0.44, 0.62]);
    var starGeo = new T.ExtrudeGeometry(starShape(0.62, 0.3, 5), {
      depth: 0.22, bevelEnabled: true, bevelThickness: 0.06, bevelSize: 0.055, bevelSegments: 4, curveSegments: 8
    });
    starGeo.translate(0, 0, -0.11);
    var star = add(starGeo, clay(c4), [0.62, 0.86, 0.25], [-0.12, -0.25, 0.08]);
    star.scale.setScalar(0.85);
    var arch = add(new T.TorusGeometry(0.55, 0.2, 24, 64, Math.PI), clay(c2), [1.72, 0.2, 0.2], [0, -0.28, 0]);
    var donut = add(new T.TorusGeometry(0.34, 0.155, 24, 64), clay(c3), [1.25, 0.18, -0.95], [Math.PI / 2, 0, 0.2]);
    var cube = add(new T.RoundedBoxGeometry(0.72, 0.72, 0.72, 6, 0.16), clay(c3), [-0.42, 0.36, -0.86], [0, 0.5, 0]);
    var s1 = add(new T.SphereGeometry(0.2, 32, 24), clay(c2), [0.28, 0.2, 1.15]);
    var s2 = add(new T.SphereGeometry(0.16, 32, 24), clay(c0), [2.25, 0.16, -0.42]);
    var s3 = add(new T.SphereGeometry(0.18, 32, 24), clay(c1), [-2.2, 0.18, -0.5]);
    var s4 = add(new T.SphereGeometry(0.13, 28, 22), clay(c4), [-2.35, 0.13, 0.72]);

    softShadowFloor(ctx.scene, -0.38, 20, 0.2);
    ctx.setCamera({ azim: 24, elev: 21, dist: 11.8, target: [0, 0.35, 0], fov: 34 });
    return {
      update: function (t) {
        capsule.position.y = 0.68 + Math.sin(t * 1.1) * 0.03;
        capsule.rotation.y = 0.1 + Math.sin(t * 0.6) * 0.35;
        ball.position.y = 0.44 + Math.abs(Math.sin(t * 1.25)) * 0.12;
        star.position.y = 0.86 + Math.sin(t * 1.0 + 0.6) * 0.04;
        star.rotation.y = -0.25 + Math.sin(t * 0.8) * 0.65;
        arch.rotation.y = -0.28 + Math.sin(t * 0.5) * 0.2;
        donut.position.x = 1.25 + Math.sin(t * 0.7) * 0.06;
        cube.rotation.y = 0.5 + Math.sin(t * 0.7) * 0.4;
        s1.position.y = 0.2 + Math.abs(Math.sin(t * 1.5 + 1.0)) * 0.1;
        s2.position.y = 0.16 + Math.abs(Math.sin(t * 1.35 + 2.2)) * 0.08;
        s3.position.y = 0.18 + Math.abs(Math.sin(t * 1.2 + 0.4)) * 0.09;
        s4.position.y = 0.13 + Math.abs(Math.sin(t * 1.6 + 2.8)) * 0.07;
      }
    };
  }

  /* ------------------------------------------------------------------ preset: wireframe-vortex */

  function presetWireframeVortex(ctx) {
    var c0 = ctx.color(0, '#00F0FF'), c1 = ctx.color(1, '#7C4DFF'), c2 = ctx.color(2, '#FF2E93');
    var group = new T.Group();
    ctx.scene.add(group);
    var col = [new T.Color(c0), new T.Color(c1), new T.Color(c2)];

    var count = 26, spacing = 1.35, tunnelLen = count * spacing;
    var rings = [];
    for (var i = 0; i < count; i++) {
      var mat = new T.MeshBasicMaterial({
        color: col[i % 3].clone(), transparent: true, opacity: 0.7,
        blending: T.AdditiveBlending, depthWrite: false, toneMapped: false
      });
      var ring = new T.Mesh(new T.TorusGeometry(1.0, 0.012, 5, 72), mat);
      group.add(ring);
      rings.push(ring);
    }

    var spokes = 10;
    for (var s = 0; s < spokes; s++) {
      var pts = [];
      for (var k = 0; k <= 40; k++) {
        var z = 3.0 - (k / 40) * (tunnelLen + 7);
        var ang = s * Math.PI * 2 / spokes + z * 0.16;
        var rad = 2.15 + 0.18 * Math.sin(z * 0.42);
        pts.push(new T.Vector3(Math.cos(ang) * rad, Math.sin(ang) * rad, z));
      }
      var curve = new T.CatmullRomCurve3(pts);
      var tubeMat = new T.MeshBasicMaterial({
        color: col[s % 3].clone(), transparent: true, opacity: 0.42,
        blending: T.AdditiveBlending, depthWrite: false, toneMapped: false
      });
      group.add(new T.Mesh(new T.TubeGeometry(curve, 180, 0.011, 4, false), tubeMat));
    }

    var coreZ = -tunnelLen + 1.5;
    var core = new T.Mesh(new T.SphereGeometry(0.55, 24, 18), new T.MeshBasicMaterial({ color: new T.Color(c2), toneMapped: false }));
    core.position.z = coreZ;
    group.add(core);
    addGlow(ctx.scene, c2, 0, 0, coreZ, 8.0, 0.65);
    addGlow(ctx.scene, c0, 0, 0, -1.5, 9.0, 0.2);

    var rng = seeded(19);
    var pcount = 70;
    var pgeo = new T.BufferGeometry();
    var parr = new Float32Array(pcount * 3);
    var pdata = [];
    for (var p = 0; p < pcount; p++) {
      var pz = 2.0 - rng() * tunnelLen;
      var pa = rng() * Math.PI * 2;
      var pr = 0.4 + rng() * 1.5;
      pdata.push({ x: Math.cos(pa) * pr, y: Math.sin(pa) * pr, z: pz, sp: 0.4 + rng() * 1.2 });
    }
    pgeo.setAttribute('position', new T.BufferAttribute(parr, 3));
    var pmat = new T.PointsMaterial({ color: new T.Color(c0), size: 0.055, transparent: true, opacity: 0.85, blending: T.AdditiveBlending, depthWrite: false, toneMapped: false, sizeAttenuation: true });
    var points = new T.Points(pgeo, pmat);
    group.add(points);

    ctx.setCamera({ azim: 0, elev: 2, dist: 12, target: [0, 0, -8], fov: 70 });
    return {
      update: function (t) {
        var speed = 2.2;
        for (var i = 0; i < rings.length; i++) {
          var ring = rings[i];
          var zz = (((i * spacing + t * speed) % tunnelLen) + tunnelLen) % tunnelLen;
          var z = 2.8 - zz;
          var rad = 2.0 + 0.16 * Math.sin(z * 0.45);
          ring.position.set(0, 0, z);
          ring.scale.set(rad, rad, 1);
          ring.rotation.z = z * 0.14 + t * 0.12;
          var distFade = Math.max(0, Math.min(1, (z + tunnelLen) / tunnelLen));
          ring.material.color.copy(col[i % 3]);
          ring.material.opacity = 0.2 + 0.74 * Math.pow(distFade, 1.25);
        }
        for (var j = 0; j < pcount; j++) {
          var d = pdata[j];
          var pz2 = ((d.z + 2.0 + t * d.sp) % tunnelLen + tunnelLen) % tunnelLen;
          parr[j * 3] = d.x; parr[j * 3 + 1] = d.y; parr[j * 3 + 2] = 2.0 - pz2;
        }
        pgeo.attributes.position.needsUpdate = true;
        group.rotation.z = Math.sin(t * 0.25) * 0.22;
      }
    };
  }

  /* ------------------------------------------------------------------ preset: podium-stage */

  function roundedCylinderGeometry(radius, height, bevel, seg) {
    var pts = [];
    var b = Math.min(bevel == null ? 0.04 : bevel, radius * 0.5, height * 0.45);
    pts.push(new T.Vector2(0, 0));
    pts.push(new T.Vector2(radius - b, 0));
    for (var i = 1; i <= 4; i++) {
      var a = -Math.PI / 2 + (i / 4) * Math.PI / 2;
      pts.push(new T.Vector2(radius - b + Math.cos(a) * b, b + Math.sin(a) * b));
    }
    pts.push(new T.Vector2(radius, height - b));
    for (var j = 1; j <= 4; j++) {
      var a2 = (j / 4) * Math.PI / 2;
      pts.push(new T.Vector2(radius - b + Math.cos(a2) * b, height - b + Math.sin(a2) * b));
    }
    pts.push(new T.Vector2(0, height));
    var geo = new T.LatheGeometry(pts, seg || 96);
    geo.computeVertexNormals();
    return geo;
  }

  function presetPodiumStage(ctx) {
    var c0 = ctx.color(0, '#EDE7DD'), c1 = ctx.color(1, '#FFB24D'), c2 = ctx.color(2, '#39C6FF');
    var group = new T.Group();
    ctx.scene.add(group);
    var stoneColor = new T.Color(c0);
    var stoneMat = ctx.material ? ctx.materialFor(ctx.material, ctx.colors) : new T.MeshPhysicalMaterial({
      color: stoneColor, roughness: 0.38, metalness: 0.05, clearcoat: 0.26, clearcoatRoughness: 0.3, envMapIntensity: 1.0
    });
    var stoneDark = new T.MeshPhysicalMaterial({ color: stoneColor.clone().multiplyScalar(0.84), roughness: 0.72, metalness: 0, clearcoat: 0.15, envMapIntensity: 0.8 });
    var brass = new T.MeshPhysicalMaterial({ color: new T.Color(c1), metalness: 1, roughness: 0.18, clearcoat: 0.7, envMapIntensity: 1.5 });

    var matDisc = new T.Mesh(roundedCylinderGeometry(2.72, 0.07, 0.03, 96), stoneDark);
    matDisc.position.y = -0.07; matDisc.receiveShadow = true; matDisc.castShadow = true; group.add(matDisc);
    var tiers = [[2.0, 0.26, 0.0], [1.4, 0.46, 0.23], [0.82, 0.34, 0.67]];
    for (var i = 0; i < tiers.length; i++) {
      var tr = tiers[i];
      var tier = new T.Mesh(roundedCylinderGeometry(tr[0], tr[1], 0.05, 112), stoneMat);
      tier.position.y = tr[2];
      tier.castShadow = true; tier.receiveShadow = true;
      group.add(tier);
    }
    var bands = [[1.405, 0.022, 0.31], [0.825, 0.016, 0.94], [2.005, 0.02, 0.115]];
    for (var b = 0; b < bands.length; b++) {
      var band = new T.Mesh(new T.TorusGeometry(bands[b][0], bands[b][1], 12, 140), brass);
      band.rotation.x = Math.PI / 2; band.position.y = bands[b][2]; group.add(band);
    }
    var glowMat = new T.MeshBasicMaterial({ color: new T.Color(c2), transparent: true, opacity: 0.75, blending: T.AdditiveBlending, depthWrite: false, toneMapped: false });
    var glowRing = new T.Mesh(new T.TorusGeometry(2.06, 0.014, 6, 180), glowMat);
    glowRing.rotation.x = Math.PI / 2; glowRing.position.y = 0.02; group.add(glowRing);

    var archMat = new T.MeshPhysicalMaterial({ color: stoneColor.clone().lerp(new T.Color(c1), 0.08), roughness: 0.5, metalness: 0.12, clearcoat: 0.3, envMapIntensity: 0.95 });
    var arch = new T.Mesh(new T.TorusGeometry(1.55, 0.085, 24, 96, Math.PI), archMat);
    arch.position.set(0, 0.72, -1.15); arch.castShadow = true; arch.receiveShadow = true; group.add(arch);
    for (var sgn = -1; sgn <= 1; sgn += 2) {
      var leg = new T.Mesh(roundedCylinderGeometry(0.135, 0.74, 0.03, 40), archMat);
      leg.position.set(sgn * 1.55, 0, -1.15); leg.castShadow = true; leg.receiveShadow = true; group.add(leg);
    }
    var arcMat = new T.MeshBasicMaterial({ color: new T.Color(c2), transparent: true, opacity: 0.95, depthWrite: false, toneMapped: false });
    var arcGlow = new T.Mesh(new T.TorusGeometry(1.32, 0.012, 6, 120, Math.PI), arcMat);
    /* 与白色拱门同心、x=0 对称居中，两侧竖向延伸段把弧线两端稳稳落在展台台面(y=0.26)上 */
    arcGlow.position.set(0, 0.72, -1.15); group.add(arcGlow);
    for (var ag = -1; ag <= 1; ag += 2) {
      var arcLeg = new T.Mesh(new T.CylinderGeometry(0.012, 0.012, 0.465, 8), arcMat);
      arcLeg.position.set(ag * 1.32, 0.4875, -1.15);
      group.add(arcLeg);
    }

    var orbit = new T.Group(); orbit.position.y = 0.48; group.add(orbit);
    var orbitRing = new T.Mesh(new T.TorusGeometry(2.5, 0.013, 6, 200),
      new T.MeshBasicMaterial({ color: new T.Color(c1), transparent: true, opacity: 0.65, blending: T.AdditiveBlending, depthWrite: false, toneMapped: false }));
    orbitRing.rotation.x = Math.PI / 2 + 0.16; orbit.add(orbitRing);
    var bead = new T.Mesh(new T.SphereGeometry(0.065, 20, 16), new T.MeshBasicMaterial({ color: new T.Color(c1), toneMapped: false }));
    bead.position.set(2.5, 0, 0); orbit.add(bead);
    addGlow(orbit, c1, 2.5, 0, 0, 0.85, 0.7);
    addGlow(ctx.scene, '#ffffff', 0, 1.3, 0.05, 2.4, 0.14);
    softShadowFloor(ctx.scene, -0.075, 28, 0.34);

    /* 相机后拉，使外底座、橙色轨道环与光珠全部落在画布安全区内(四周 ≥10% 余量，零裁切) */
    ctx.setCamera({ azim: 24, elev: 12, dist: 12.5, target: [0, 0.74, 0], fov: 32 });
    return {
      update: function (t) {
        orbit.rotation.y = t * 0.55 + 0.6;
        orbitRing.rotation.z = Math.sin(t * 0.5) * 0.08;
        glowMat.opacity = 0.55 + 0.2 * Math.sin(t * 1.4);
      }
    };
  }

  /* ------------------------------------------------------------------ preset: crystal-prism */

  function presetCrystalPrism(ctx) {
    var colors = ctx.colors;
    var c0 = ctx.color(0, '#BFE9FF'), c1 = ctx.color(1, '#FF4FD8'), c2 = ctx.color(2, '#4DF2FF');
    var group = new T.Group();
    ctx.scene.add(group);
    var crystalMat = ctx.material ? ctx.materialFor(ctx.material, colors) : new T.MeshPhysicalMaterial({
      color: 0xE4F5FF, metalness: 0, roughness: 0.03, transmission: 0.95, thickness: 1.3, ior: 1.8,
      iridescence: 1, iridescenceIOR: 1.8, iridescenceThicknessRange: [90, 680],
      attenuationColor: new T.Color(c0), attenuationDistance: 0.55, envMapIntensity: 2.1,
      clearcoat: 1, clearcoatRoughness: 0.03, dispersion: 2.6, flatShading: true,
      specularIntensity: 1.25, specularColor: new T.Color(c1), sheen: 0.4, sheenColor: new T.Color(c2), sheenRoughness: 0.3
    });
    var crystals = [];
    function addCrystal(geo, pos, rot, scale, bob) {
      var m = new T.Mesh(geo, crystalMat);
      m.position.set(pos[0], pos[1], pos[2]);
      m.rotation.set(rot[0], rot[1], rot[2]);
      if (Array.isArray(scale)) m.scale.set(scale[0], scale[1], scale[2]); else m.scale.setScalar(scale);
      m.castShadow = true;
      group.add(m);
      crystals.push({ mesh: m, baseY: pos[1], baseRot: rot.slice(), phase: crystals.length * 1.3, bob: bob || 0.03, spin: 0.18 + (crystals.length % 3) * 0.08 });
      return m;
    }
    var oct = new T.OctahedronGeometry(1, 0);
    var shard = new T.ConeGeometry(0.42, 1.3, 6);
    addCrystal(oct, [0, 1.25, 0], [0.12, 0.35, 0.1], [0.78, 1.38, 0.78], 0.05);
    addCrystal(oct, [-1.05, 0.85, 0.25], [0.18, 0.9, -0.28], [0.55, 1.0, 0.55], 0.04);
    addCrystal(oct, [1.02, 0.8, 0.1], [-0.15, -0.4, 0.35], [0.48, 0.9, 0.48], 0.04);
    addCrystal(shard, [0.55, 0.56, 0.85], [0.35, 0.5, -0.3], [0.8, 0.85, 0.8], 0.03);
    addCrystal(oct, [-0.62, 0.42, 0.86], [0.3, 0.2, 0.5], [0.28, 0.5, 0.28], 0.03);
    addCrystal(oct, [1.5, 0.3, -0.55], [0.4, 0.4, 0.4], [0.22, 0.4, 0.22], 0.03);
    addCrystal(oct, [-1.45, 1.65, -0.3], [0.5, 0.3, 0.2], [0.2, 0.34, 0.2], 0.11);
    addCrystal(oct, [1.35, 1.78, -0.2], [0.2, 0.6, 0.5], [0.18, 0.3, 0.18], 0.12);
    addCrystal(oct, [0.1, 2.18, -0.5], [0.4, 0.1, 0.35], [0.15, 0.26, 0.15], 0.09);

    var ringPivot = new T.Group(); ringPivot.position.set(0, 0.95, 0); group.add(ringPivot);
    var metalRing = new T.Mesh(new T.TorusGeometry(1.72, 0.035, 20, 160),
      new T.MeshPhysicalMaterial({ color: new T.Color(c1), metalness: 1, roughness: 0.14, clearcoat: 1, envMapIntensity: 1.7 }));
    metalRing.rotation.set(1.22, 0.25, 0.2); ringPivot.add(metalRing);
    var ring2 = new T.Mesh(new T.TorusGeometry(1.95, 0.015, 8, 160),
      new T.MeshBasicMaterial({ color: new T.Color(c2), transparent: true, opacity: 0.65, blending: T.AdditiveBlending, depthWrite: false, toneMapped: false }));
    ring2.rotation.set(1.05, -0.35, 0.5); ringPivot.add(ring2);

    var rng = seeded(31);
    var pcount = 60;
    var parr = new Float32Array(pcount * 3);
    for (var p = 0; p < pcount; p++) {
      var a = rng() * Math.PI * 2;
      var r = 1.1 + rng() * 1.5;
      parr[p * 3] = Math.cos(a) * r;
      parr[p * 3 + 1] = 0.25 + rng() * 2.3;
      parr[p * 3 + 2] = Math.sin(a) * r * 0.7 - 0.2;
    }
    var pgeo = new T.BufferGeometry();
    pgeo.setAttribute('position', new T.BufferAttribute(parr, 3));
    var points = new T.Points(pgeo, new T.PointsMaterial({ color: new T.Color(c2), size: 0.045, transparent: true, opacity: 0.8, blending: T.AdditiveBlending, depthWrite: false, toneMapped: false }));
    group.add(points);

    addGlow(ctx.scene, c1, -1.8, 1.1, -1.5, 3.4, 0.35);
    addGlow(ctx.scene, c2, 1.9, 1.3, -1.4, 3.4, 0.32);
    softShadowFloor(ctx.scene, 0, 26, 0.26);

    ctx.setCamera({ azim: 20, elev: 14, dist: 8.2, target: [0, 1.05, 0], fov: 34 });
    return {
      update: function (t) {
        group.rotation.y = 0.15 + Math.sin(t * 0.35) * 0.35;
        for (var i = 0; i < crystals.length; i++) {
          var c = crystals[i];
          c.mesh.position.y = c.baseY + Math.sin(t * 0.9 + c.phase) * c.bob;
          c.mesh.rotation.y = c.baseRot[1] + Math.sin(t * 0.6 + c.phase) * c.spin;
        }
        ringPivot.rotation.y = 0.25 + Math.sin(t * 0.4) * 0.5;
        points.rotation.y = Math.sin(t * 0.3) * 0.3;
      }
    };
  }

  /* ------------------------------------------------------------------ preset: piano-stage */

  function presetPianoStage(ctx) {
    var c0 = ctx.color(0, '#F5F3EE'), c1 = ctx.color(1, '#FF3B6B'), c2 = ctx.color(2, '#23D5FF');
    var group = new T.Group();
    ctx.scene.add(group);

    var nWhite = 14;
    var pitch = 0.362, keyW = 0.35;
    var totalW = (nWhite - 1) * pitch + keyW;
    var whiteMat = ctx.material ? ctx.materialFor(ctx.material, [c0]) : new T.MeshPhysicalMaterial({
      color: new T.Color(c0), roughness: 0.16, metalness: 0, clearcoat: 1, clearcoatRoughness: 0.07, envMapIntensity: 1.25
    });
    var blackMat = new T.MeshPhysicalMaterial({ color: 0x0B0B10, roughness: 0.12, metalness: 0.1, clearcoat: 1, clearcoatRoughness: 0.05, envMapIntensity: 1.45 });
    var lacquer = new T.MeshPhysicalMaterial({ color: 0x13131B, roughness: 0.26, metalness: 0.45, clearcoat: 1, clearcoatRoughness: 0.06, envMapIntensity: 1.35 });
    var chrome = new T.MeshPhysicalMaterial({ color: 0xE9EEF5, metalness: 1, roughness: 0.1, clearcoat: 1, envMapIntensity: 1.7 });

    var slab = new T.Mesh(new T.RoundedBoxGeometry(totalW + 0.55, 0.18, 3.15, 4, 0.06), lacquer);
    slab.position.set(0, -0.09, 0.02); slab.castShadow = true; slab.receiveShadow = true; group.add(slab);
    var fallboard = new T.Mesh(new T.RoundedBoxGeometry(totalW + 0.55, 0.52, 0.22, 4, 0.05), lacquer);
    fallboard.position.set(0, 0.24, -1.42); fallboard.castShadow = true; fallboard.receiveShadow = true; group.add(fallboard);
    var lip = new T.Mesh(new T.RoundedBoxGeometry(totalW + 0.55, 0.075, 0.1, 3, 0.02), lacquer);
    lip.position.set(0, -0.02, 1.36); group.add(lip);
    var strip = new T.Mesh(new T.RoundedBoxGeometry(1.05, 0.028, 0.018, 2, 0.008), chrome);
    strip.position.set(0, 0.37, -1.305); group.add(strip);

    var whiteKeys = [];
    var whiteWGeo = new T.RoundedBoxGeometry(keyW, 0.18, 2.6, 3, 0.035);
    for (var i = 0; i < nWhite; i++) {
      var x = (i - (nWhite - 1) / 2) * pitch;
      var pivot = new T.Group();
      pivot.position.set(x, 0.18, -1.25);
      var mesh = new T.Mesh(whiteWGeo, whiteMat);
      mesh.position.set(0, -0.09, 1.25);
      mesh.castShadow = true; mesh.receiveShadow = true;
      pivot.add(mesh);
      group.add(pivot);
      whiteKeys.push({ pivot: pivot, index: i, phase: ((i * 7) % 11) * 0.62 });
    }

    var blackKeys = [];
    var blackGeo = new T.RoundedBoxGeometry(0.21, 0.16, 1.55, 3, 0.03);
    for (var b = 0; b < nWhite - 1; b++) {
      var note = b % 7;
      if (note === 2 || note === 6) continue;
      var bx = (b - (nWhite - 1) / 2 + 0.5) * pitch;
      var bp = new T.Group();
      bp.position.set(bx, 0.18, -1.25);
      var bm = new T.Mesh(blackGeo, blackMat);
      bm.position.set(0, 0.08, 0.775);
      bm.castShadow = true; bm.receiveShadow = true;
      bp.add(bm);
      group.add(bp);
      blackKeys.push({ pivot: bp, index: b, phase: ((b * 5) % 9) * 0.74 });
    }

    var tubeMat = new T.MeshBasicMaterial({ color: new T.Color(c1), toneMapped: false });
    var tube = new T.Mesh(new T.CylinderGeometry(0.03, 0.03, totalW + 0.15, 16), tubeMat);
    tube.rotation.z = Math.PI / 2;
    tube.position.set(0, 0.62, -1.62);
    group.add(tube);
    var glows = [];
    for (var g = -2; g <= 2; g++) {
      glows.push(addGlow(ctx.scene, c1, g * (totalW / 5), 0.62, -1.6, 1.9, 0.42));
    }
    var underMat = new T.MeshBasicMaterial({ color: new T.Color(c2), transparent: true, opacity: 0.5, blending: T.AdditiveBlending, depthWrite: false, toneMapped: false });
    var under = new T.Mesh(new T.CylinderGeometry(0.014, 0.014, totalW + 0.2, 10), underMat);
    under.rotation.z = Math.PI / 2;
    under.position.set(0, -0.03, 1.43);
    group.add(under);

    softShadowFloor(ctx.scene, -0.19, 24, 0.33);
    ctx.setCamera({ azim: -32, elev: 22, dist: 7.6, target: [0, 0.32, 0.1], fov: 40 });
    return {
      update: function (t) {
        for (var k = 0; k < whiteKeys.length; k++) {
          var wk = whiteKeys[k];
          var s = Math.sin(t * 2.5 + wk.phase * 0.8);
          var dip = s > 0.86 ? Math.pow((s - 0.86) / 0.14, 2) * 0.055 : 0;
          wk.pivot.rotation.x = dip;
        }
        for (var j = 0; j < blackKeys.length; j++) {
          var bk = blackKeys[j];
          var sb = Math.sin(t * 2.1 + bk.phase);
          var db = sb > 0.9 ? Math.pow((sb - 0.9) / 0.1, 2) * 0.04 : 0;
          bk.pivot.rotation.x = db;
        }
        var pulse = 0.36 + 0.12 * Math.sin(t * 1.8);
        for (var q = 0; q < glows.length; q++) glows[q].material.opacity = pulse;
        underMat.opacity = 0.36 + 0.16 * Math.sin(t * 2.3 + 1.0);
      }
    };
  }

  /* ------------------------------------------------------------------ presets registry */

  var PRESET_BUILDERS = {
    'text-3d': presetText3D,
    'glass-ring': presetGlassRing,
    'chrome-blob': presetChromeBlob,
    'clay-shapes': presetClayShapes,
    'wireframe-vortex': presetWireframeVortex,
    'podium-stage': presetPodiumStage,
    'crystal-prism': presetCrystalPrism,
    'piano-stage': presetPianoStage
  };

  /* ------------------------------------------------------------------ GLB / glTF model */

  function loadGLTF(url, options) {
    options = options || {};
    return new Promise(function (resolve, reject) {
      if (!T.GLTFLoader) { reject(new Error('GLTF_LOADER_MISSING: three.min.js has no GLTFLoader')); return; }
      var loader = new T.GLTFLoader();
      try {
        if (options.base64) {
          var bin = atob(options.base64);
          var bytes = new Uint8Array(bin.length);
          for (var i = 0; i < bin.length; i++) bytes[i] = bin.charCodeAt(i);
          loader.parse(bytes.buffer, '', resolve, reject);
        } else {
          loader.load(url, resolve, undefined, function (err) {
            reject(new Error('GLTF_LOAD_FAILED: ' + (err && err.message || err)));
          });
        }
      } catch (err) {
        reject(new Error('GLTF_LOAD_FAILED: ' + (err && err.message || err)));
      }
    });
  }

  function mountModel(ctx, gltf) {
    var root = gltf.scene || (gltf.scenes && gltf.scenes[0]);
    if (!root) throw new Error('GLTF_EMPTY: asset has no scene');
    ctx.scene.add(root);
    root.updateMatrixWorld(true);
    var box = new T.Box3().setFromObject(root);
    if (box.isEmpty()) throw new Error('GLTF_EMPTY: asset bounding box is empty');
    var center = box.getCenter(new T.Vector3());
    root.position.sub(center);
    root.updateMatrixWorld(true);
    var centered = new T.Box3().setFromObject(root);
    var size = centered.getSize(new T.Vector3());
    root.traverse(function (o) {
      if (o.isMesh) {
        o.castShadow = true;
        o.receiveShadow = true;
        if (o.material && typeof o.material === 'object' && o.material.envMapIntensity != null) {
          o.material.envMapIntensity = Math.max(o.material.envMapIntensity, 0.95);
        }
      }
    });
    if (ctx.material) {
      var overrideMat = ctx.materialFor(ctx.material, ctx.colors);
      root.traverse(function (o) {
        if (!o.isMesh) return;
        if (Array.isArray(o.material)) o.material = o.material.map(function () { return overrideMat; });
        else o.material = overrideMat;
      });
    }
    softShadowFloor(ctx.scene, centered.min.y - 0.01, Math.max(size.x, size.z, size.y) * 3.6, 0.28);
    var fit = frameBox(ctx.camera, centered, { fov: 35 });
    var baseRotY = root.rotation.y;
    ctx.setCamera(fit);
    return {
      update: function (t) {
        root.rotation.y = baseRotY + 0.35 + t * 0.45;
      }
    };
  }

  function findCustomBuild() {
    if (typeof W.buildScene === 'function') return W.buildScene;
    if (typeof W.__ABThreeCustomBuild === 'function') return W.__ABThreeCustomBuild;
    try { if (typeof buildScene === 'function') return buildScene; } catch (err) { /* not declared */ }
    return null;
  }

  async function mountCustom(ctx, buildFn) {
    if (typeof buildFn !== 'function') {
      throw new Error('CUSTOM_SCRIPT_MISSING: buildScene(THREE, ctx) not found in custom script');
    }
    var updates = [];
    var api = {
      THREE: T, scene: ctx.scene, camera: ctx.camera, renderer: ctx.renderer,
      width: ctx.width, height: ctx.height, aspect: ctx.width / ctx.height,
      params: ctx.params, colors: ctx.colors,
      palette: ctx.colors.map(function (h) { return new T.Color(h); }),
      material: ctx.material, lighting: ctx.lighting, time: ctx.time,
      add: function (obj) { ctx.scene.add(obj); return obj; },
      onUpdate: function (fn) { if (typeof fn === 'function') updates.push(fn); return api; },
      setCamera: function (info) { ctx.setCamera(info); },
      makeMaterial: function (name, extra) { return makeMaterial(name || ctx.material || 'matte', ctx.colors, extra || {}); },
      glow: function (color, x, y, z, scale, opacity) { return addGlow(ctx.scene, color, x, y, z, scale, opacity); },
      random: seeded(ctx.params.seed || 7)
    };
    var result = buildFn(T, api);
    if (result && typeof result.then === 'function') result = await result;
    if (result) {
      if (typeof result.update === 'function') updates.push(result.update);
      if (result.camera && result.camera.isCamera) ctx.setCustomCamera(result.camera);
      else if (result.camera && typeof result.camera === 'object') ctx.setCamera(result.camera);
    } else if (typeof api._resultUpdate === 'function') {
      updates.push(api._resultUpdate);
    }
    return {
      update: function (t) {
        for (var i = 0; i < updates.length; i++) updates[i](t);
      }
    };
  }

  /* ------------------------------------------------------------------ mount */

  async function mount(canvasOrSelector, rawConfig) {
    var canvas = typeof canvasOrSelector === 'string' ? document.querySelector(canvasOrSelector) : canvasOrSelector;
    if (!canvas) throw new Error('MOUNT_NO_CANVAS');
    var config = assign({}, rawConfig || {});
    var d = canvas.dataset || {};
    if (d.preset) config.preset = d.preset;
    if (d.lighting) config.lighting = d.lighting;
    if (d.material) config.material = d.material;
    if (d.colors) config.colors = String(d.colors).split(',').map(function (s) { return s.trim(); }).filter(Boolean);
    if (d.time !== undefined && d.time !== '') config.time = parseFloat(d.time);
    if (d.pixelRatio) config.pixelRatio = parseFloat(d.pixelRatio);
    if (d.width) config.width = parseFloat(d.width);
    if (d.height) config.height = parseFloat(d.height);

    var dataT = d.t;
    var pinnedT = (dataT !== undefined && dataT !== '') ? parseFloat(dataT) : null;
    var width = Math.max(1, Math.round(+config.width || canvas.clientWidth || 800));
    var height = Math.max(1, Math.round(+config.height || canvas.clientHeight || 800));
    var pixelRatio = +config.pixelRatio || Math.min(W.devicePixelRatio || 1, 2);
    var time = pinnedT != null && isFinite(pinnedT) ? pinnedT : (isFinite(+config.time) ? +config.time : 0);

    var renderer = createRenderer(canvas, { width: width, height: height, pixelRatio: pixelRatio });
    var scene = createScene();
    var camera = createCamera(width, height, 35);

    var embedModel = W.ABTHREE_EMBED_MODEL || null;
    var mode = config.mode || ((config.modelUrl || config.modelBase64 || embedModel) ? 'model' : (config.custom ? 'custom' : 'preset'));
    var presetName = config.preset || 'glass-ring';
    if (mode === 'preset' && !PRESET_BUILDERS[presetName]) {
      throw new Error('UNKNOWN_PRESET: ' + presetName + ' (available: ' + Object.keys(PRESET_BUILDERS).join(', ') + ')');
    }
    var lightingName = config.lighting || 'studio-soft';
    if (!LIGHTING_RIGS[lightingName]) {
      throw new Error('UNKNOWN_LIGHTING: ' + lightingName + ' (available: ' + Object.keys(LIGHTING_RIGS).join(', ') + ')');
    }
    var colors = buildPalette(mode === 'preset' ? presetName : 'custom', config.colors);

    var envRT = buildEnvironment(renderer);
    if (envRT && envRT.texture) scene.environment = envRT.texture;

    var defaultCam = null;
    var activeCamera = null;
    var ctx = {
      T: T, THREE: T, scene: scene, camera: camera, renderer: renderer,
      width: width, height: height, params: config, colors: colors,
      material: config.material || null, lighting: lightingName, time: time,
      color: function (i, fallback) { return colors[i] || fallback; },
      materialFor: function (name, colorsOverride, extra) {
        return makeMaterial(name, colorsOverride || colors, extra || {});
      },
      setCamera: function (info) { defaultCam = assign({}, info); },
      setCustomCamera: function (cam) { activeCamera = cam; }
    };

    var controller;
    if (mode === 'preset') {
      controller = PRESET_BUILDERS[presetName](ctx);
    } else if (mode === 'model') {
      var modelBase64 = config.modelBase64 || (embedModel && embedModel.base64) || '';
      var gltf = await loadGLTF(config.modelUrl, { base64: modelBase64 });
      controller = mountModel(ctx, gltf);
    } else {
      controller = await mountCustom(ctx, findCustomBuild());
    }
    var rig = setupLighting(scene, lightingName, colors);
    scene.environmentIntensity = Math.max(rig.envIntensity == null ? 0.8 : rig.envIntensity, ctx.envBoost || 0);
    renderer.toneMappingExposure = rig.exposure == null ? 1.05 : rig.exposure;

    var orbit = defaultCam || { azim: 24, elev: 12, dist: 7.2, target: [0, 0, 0], fov: 35 };
    if (config.camera && typeof config.camera === 'object') {
      orbit = assign({}, orbit);
      if (config.camera.azim != null) orbit.azim = +config.camera.azim;
      if (config.camera.elev != null) orbit.elev = +config.camera.elev;
      if (config.camera.dist != null) orbit.dist = +config.camera.dist;
      if (config.camera.target) orbit.target = config.camera.target;
      if (config.camera.fov != null) orbit.fov = +config.camera.fov;
    }
    var cameraTouched = camera.position.lengthSq() > 1e-8 || Math.abs(camera.quaternion.w - 1) > 1e-6;
    if (activeCamera && !config.camera) {
      camera = activeCamera;
    } else if (defaultCam || !cameraTouched || config.camera) {
      camera.fov = 35;
      setCameraOrbit(camera, orbit);
    }

    var currentT = time;
    var renderAt = function (t) {
      var tt = isFinite(+t) ? +t : 0;
      if (controller && typeof controller.update === 'function') controller.update(tt);
      if (rig && typeof rig.update === 'function') rig.update(tt);
      renderer.render(scene, camera);
      canvas.dataset.threeTime = String(tt);
      return tt;
    };

    renderAt(time);
    canvas.dataset.threeReady = 'true';
    W.__abThreeReady = true;

    var rafId = 0, startWall = 0, live = false;
    var hasClock = !!(W.__ab && typeof W.__ab.onRender === 'function');
    var inClock = false;
    function stopLive() {
      if (rafId) { cancelAnimationFrame(rafId); rafId = 0; }
      live = false;
    }
    function tick(now) {
      if (!live) return;
      renderAt((now - startWall) / 1000);
      rafId = requestAnimationFrame(tick);
    }
    /* 纯渲染核心:不触碰 artboard-clock,供 clock.apply 直接回调 */
    var coreTick = 0;
    function coreSeek(t) {
      coreTick++;
      stopLive();
      currentT = renderAt(t);
      return currentT;
    }
    /* 冻结外部虚拟时钟(若存在)再渲染,避免其实时 RAF 循环覆盖静态帧 */
    function freezeClock(t) {
      if (inClock || !hasClock) return;
      inClock = true;
      try { W.__ab.seek(t); } catch (err) { /* clock integration is best-effort */ }
      finally { inClock = false; }
    }
    function seek(t) {
      var before = coreTick;
      freezeClock(t);
      /* clock.apply 已通过 window.render 回调过本场景时不再重复渲染 */
      if (coreTick === before) return coreSeek(t);
      return currentT;
    }
    function play() {
      if (W.__seekRender || pinnedT != null || config.static) return;
      if (hasClock && W.__ab && typeof W.__ab.play === 'function') {
        try { W.__ab.play(); } catch (err) {}
        return;
      }
      stopLive();
      live = true;
      startWall = performance.now();
      rafId = requestAnimationFrame(tick);
    }
    function dispose() {
      stopLive();
      if (envRT && typeof envRT.dispose === 'function') envRT.dispose();
      renderer.dispose();
    }

    var handle = {
      canvas: canvas, renderer: renderer, scene: scene, camera: camera,
      controller: controller, rig: rig, config: config, mode: mode,
      preset: mode === 'preset' ? presetName : null,
      get time() { return currentT; },
      renderAt: seek, seek: seek, coreSeek: coreSeek, play: play, dispose: dispose
    };
    canvas.__ABThreeHandle = handle;
    ABThree.last = handle;

    W.__seek = function (t) { return seek(t); };
    W.__SEEK__ = W.__seek;
    W.render = function (t) { return coreSeek(t); };
    if (!(Number.isFinite(W.DUR) && W.DUR > 0)) {
      W.DUR = isFinite(+config.dur) && +config.dur > 0 ? +config.dur : 3;
    }

    var clockStatic = !!(W.__seekRender || pinnedT != null || config.static);
    if (hasClock) {
      if (document.readyState !== 'loading') {
        try {
          W.__ab.onRender(W.render);
          if (clockStatic) W.__ab.seek(time);
          else if (W.__ab.play) W.__ab.play();
        } catch (err) { /* clock integration is best-effort */ }
      } else {
        /* clock 的 DOMContentLoaded 监听先注册,随后才轮到 boot;
           若处于静态模式(seek/data-t),在其自动 play 之后再冻结时钟。 */
        document.addEventListener('DOMContentLoaded', function () {
          try {
            if (W.__ab && typeof W.__ab.onRender === 'function') W.__ab.onRender(W.render);
            if (W.__seekRender || pinnedT != null || config.static) W.__ab.seek(time);
          } catch (err) { /* clock integration is best-effort */ }
        });
      }
    } else if (!clockStatic) {
      play();
    }
    return handle;
  }

  /* ------------------------------------------------------------------ exports + auto boot */

  var ABThree = {
    version: VERSION,
    threeVersion: THREE_VERSION,
    THREE: T,
    presets: PRESET_BUILDERS,
    lightingRigs: LIGHTING_RIGS,
    materials: MATERIAL_FACTORIES,
    defaultColors: DEFAULT_COLORS,
    createRenderer: createRenderer,
    createScene: createScene,
    createCamera: createCamera,
    setCameraOrbit: setCameraOrbit,
    frameBox: frameBox,
    setupLighting: setupLighting,
    makeMaterial: makeMaterial,
    applyMaterial: applyMaterial,
    parseSvgPath: svgPathToShapePath,
    svgPathToShapes: svgPathToShapes,
    text3D: text3D,
    addGlow: addGlow,
    softShadowFloor: softShadowFloor,
    loadGLTF: loadGLTF,
    mount: mount,
    seeded: seeded,
    last: null,
    renderAt: function (t) {
      if (!ABThree.last) throw new Error('ABThree: no mounted scene');
      return ABThree.last.seek(t);
    }
  };
  ABThree.ready = Promise.resolve(ABThree);
  W.ABThree = ABThree;

  function boot() {
    var cfg = W.ABTHREE_CONFIG ? assign({}, W.ABTHREE_CONFIG) : {};
    var selector = cfg.canvas;
    var canvas = selector ? (typeof selector === 'string' ? document.querySelector(selector) : selector)
      : (document.querySelector('canvas.ab-three-canvas') || document.querySelector('[data-ab-three]'));
    if (!canvas) return;
    if (canvas.__ABThreeHandle || canvas.dataset.abThreeBooted === 'true') return;
    canvas.dataset.abThreeBooted = 'true';
    mount(canvas, cfg).catch(function (err) {
      var msg = String(err && err.message || err);
      W.__abThreeError = msg;
      canvas.dataset.threeError = msg;
      try { console.error('ABThree: ' + msg); } catch (e) {}
    });
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', boot);
  else boot();

})(window);
