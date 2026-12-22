// Artboard V2.3.1 — Quicksand block (流麻砖 / 流沙麻将) gravity-driven particle system.
// Pure offline WebGL2 (THREE.Points + custom point-sprite shader). No external deps.
import * as THREE from 'three';

export const QUICKSAND_PALETTES = [
  { id: 'cherry',   zh: '樱桃粉金', en: 'Cherry Gold',   dust: ['#ffd0e2', '#ff8fbd', '#ffc77a', '#ff7aa8', '#ffe2b8'], flakes: ['#ff4f95', '#ffcf5c', '#fff0c4'] },
  { id: 'iceblue',  zh: '星空冰蓝', en: 'Starry Ice',    dust: ['#bfe2ff', '#6fb8ff', '#a6efff', '#9d9cff', '#e0f2ff'], flakes: ['#4fc8ff', '#9a7dff', '#eaf9ff'] },
  { id: 'mint',     zh: '薄荷晴空', en: 'Mint Sky',      dust: ['#b8fbe6', '#62e0c0', '#cdf5ff', '#e8ffc0', '#f0fff8'], flakes: ['#35cfa8', '#74dcff', '#ffe98f'] },
  { id: 'blackgold', zh: '黑金流沙', en: 'Black Gold',   dust: ['#2b2419', '#a37f3d', '#e3bd6b', '#4f3e24', '#8d7444'], flakes: ['#f0bd45', '#ffe9a8', '#c18a26'] },
];

// R7: slim 9–10mm acrylic quicksand block — inner oil cavity range 0.14–0.28.
export const QUICKSAND_CAVITY_MIN = 0.14;
export const QUICKSAND_CAVITY_MAX = 0.28;
export const QUICKSAND_DEFAULTS = {
  palette: 'cherry',
  density: 900,
  flow: 1.0,
  shimmer: 1.0,
  cavity: 0.22,
  subjectAvoid: 0.34,
};

export function quicksandPalette(id) {
  return QUICKSAND_PALETTES.find((p) => p.id === id) || QUICKSAND_PALETTES[0];
}

function mulberry32(seed) {
  let a = seed >>> 0;
  return function rand() {
    a |= 0;
    a = (a + 0x6D2B79F5) | 0;
    let t = Math.imul(a ^ (a >>> 15), 1 | a);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

const VERTEX_SHADER = /* glsl */`
  attribute float aSize;
  attribute float aShape;
  attribute float aPhase;
  attribute vec3 aColor;

  uniform float uTime;
  uniform float uPointScale;
  uniform float uShimmer;
  uniform mat4 uInvModel;
  uniform vec3 uCavityHalf;

  varying vec3 vColor;
  varying float vShape;
  varying float vFlash;
  varying vec2 vNorm;

  void main() {
    vec4 world = modelMatrix * vec4(position, 1.0);
    vec4 mv = viewMatrix * world;
    gl_Position = projectionMatrix * mv;

    // Local-space view direction for view-driven iridescent glitter flash.
    vec3 localCam = (uInvModel * vec4(cameraPosition, 1.0)).xyz;
    vec3 viewLocal = normalize(localCam - position);
    vec3 N = normalize(vec3(sin(aPhase * 37.0), cos(aPhase * 29.0), 0.45 + 0.55 * sin(aPhase * 11.0)));
    vec3 L = normalize(vec3(-0.35, 0.55, 0.76));
    float spec = pow(max(dot(reflect(-L, N), viewLocal), 0.0), 4.0);
    float tw = 0.55 + 0.45 * sin(uTime * 2.4 + aPhase * 43.0);
    vFlash = clamp((0.35 + 0.65 * tw + 0.85 * spec * tw) * uShimmer, 0.0, 1.9);

    vColor = aColor;
    vShape = aShape;
    vNorm = position.xy / max(uCavityHalf.xy, vec2(0.001));

    float sz = aSize * uPointScale / max(-mv.z, 0.2) * (0.82 + 0.34 * min(vFlash, 1.6));
    gl_PointSize = clamp(sz, 1.0, 56.0);
  }
`;

const FRAGMENT_SHADER = /* glsl */`
  precision highp float;

  varying vec3 vColor;
  varying float vShape;
  varying float vFlash;
  varying vec2 vNorm;

  uniform float uAvoid;
  uniform float uOpacity;

  void main() {
    vec2 p = gl_PointCoord * 2.0 - 1.0;
    float ang = atan(p.y, p.x);
    float mask = 0.0;

    if (vShape < 0.5) {
      // fine pearl dust — soft glowing microbead
      float r = length(p);
      mask = smoothstep(1.0, 0.12, r) * (0.58 + 0.42 * smoothstep(0.55, 0.0, r));
    } else if (vShape < 1.5) {
      // four-point sparkle star
      vec2 q = abs(p);
      float cross = max(smoothstep(0.13, 0.0, q.x) * smoothstep(0.98, 0.08, q.y),
                        smoothstep(0.13, 0.0, q.y) * smoothstep(0.98, 0.08, q.x));
      float core = smoothstep(0.42, 0.0, length(p));
      mask = clamp(cross * 1.25 + core * 0.85, 0.0, 1.0);
    } else if (vShape < 2.5) {
      // mini heart confetti
      vec2 q = vec2(p.x, -p.y) * 1.32;
      q.y += 0.10;
      float h = pow(q.x * q.x + q.y * q.y - 0.46, 3.0) - q.x * q.x * q.y * q.y * q.y * 0.9;
      mask = smoothstep(0.10, -0.02, h) * smoothstep(1.02, 0.72, length(p));
    } else {
      // hexagonal gold foil flake
      vec2 q = abs(p);
      float d = max(q.x * 0.8660254 + q.y * 0.5, q.y);
      float hex = smoothstep(0.80, 0.62, d);
      mask = hex * (0.72 + 0.28 * sin(ang * 3.0 + 0.7));
    }

    float edgeFade = smoothstep(1.0, 0.55, length(p));
    mask *= edgeFade;
    if (mask < 0.012) discard;

    // Soft subject-avoidance ellipse: keeps the character face readable while
    // the glitter still catches light around the artwork's edges.
    float av = smoothstep(0.20, 0.74, length(vNorm * vec2(0.92, 0.86)));
    float subject = mix(uAvoid, 1.0, av);
    float alphaBase = vShape < 0.5 ? 0.62 : 0.94;
    float lum = 0.55 + 0.70 * vFlash;
    vec3 col = vColor * lum;
    gl_FragColor = vec4(col, mask * alphaBase * uOpacity * subject);
    #include <tonemapping_fragment>
    #include <colorspace_fragment>
  }
`;

export class QuicksandSystem {
  constructor(options = {}) {
    this.options = { ...QUICKSAND_DEFAULTS, ...options };
    this.palette = quicksandPalette(this.options.palette);
    this.group = null;
    this.points = null;
    this.material = null;
    this.geometry = null;
    this.attributes = null;
    this.half = new THREE.Vector3(1.2, 1.7, 0.21);
    this.zCenter = 0.14;
    this.printZ = -0.06;
    this.count = 0;
    this.rad = null;
    this.damp = null;
    this.rest = null;
    this.shape = null;
    this.kind = null;
    this.rng = mulberry32(20261219);
    this.time = 0;
    this.shakeCount = 0;
    this.lastShake = -10;
    this.centroid = [0, 0, 0];
    this._dirtyPos = false;
    this._dirtyColor = false;
    this._dirtyShape = false;
    this._invModel = new THREE.Matrix4();
  }

  build(metrics, group) {
    this.dispose();
    this.group = group;
    const m = metrics;
    const wall = 0.15;
    const cx = Math.max(0.42, m.w / 2 - wall);
    const cy = Math.max(0.42, m.h / 2 - wall);
    this.depth = m.depth;
    const maxCavity = Math.max(QUICKSAND_CAVITY_MIN, Math.min(QUICKSAND_CAVITY_MAX, m.depth - 0.18));
    const cd = Math.min(this.options.cavity, maxCavity);
    const cz = Math.max(0.04, cd / 2);
    this.half.set(cx, cy, cz);
    this.zCenter = 0.0;
    this.printZ = this.zCenter - cz - 0.012;
    this.count = THREE.MathUtils.clamp(Math.round(this.options.density), 600, 1200);
    this._allocate(this.count, { fresh: true });

    const geo = new THREE.BufferGeometry();
    this.positionAttr = new THREE.BufferAttribute(this.pos, 3).setUsage(THREE.DynamicDrawUsage);
    this.colorAttr = new THREE.BufferAttribute(this.col, 3).setUsage(THREE.DynamicDrawUsage);
    this.sizeAttr = new THREE.BufferAttribute(this.size, 1).setUsage(THREE.DynamicDrawUsage);
    this.shapeAttr = new THREE.BufferAttribute(this.shape, 1).setUsage(THREE.DynamicDrawUsage);
    this.phaseAttr = new THREE.BufferAttribute(this.phase, 1).setUsage(THREE.DynamicDrawUsage);
    geo.setAttribute('position', this.positionAttr);
    geo.setAttribute('aColor', this.colorAttr);
    geo.setAttribute('aSize', this.sizeAttr);
    geo.setAttribute('aShape', this.shapeAttr);
    geo.setAttribute('aPhase', this.phaseAttr);
    this.geometry = geo;

    const pal = this.palette;
    this.material = new THREE.ShaderMaterial({
      uniforms: {
        uTime: { value: 0 },
        uPointScale: { value: 1400 },
        uShimmer: { value: this.options.shimmer },
        uAvoid: { value: this.options.subjectAvoid },
        uOpacity: { value: 0.86 },
        uCavityHalf: { value: this.half.clone() },
        uInvModel: { value: new THREE.Matrix4() },
      },
      vertexShader: VERTEX_SHADER,
      fragmentShader: FRAGMENT_SHADER,
      transparent: true,
      depthWrite: false,
      depthTest: true,
      blending: THREE.NormalBlending,
      toneMapped: true,
    });
    this.material.name = 'QuicksandParticles';
    const points = new THREE.Points(geo, this.material);
    points.frustumCulled = false;
    points.renderOrder = 40;
    points.name = 'QuicksandParticles';
    points.userData.quicksand = true;
    this.points = points;
    group.add(points);
    this._writeUniforms();
    this._computeCentroid();
    return this;
  }

  _allocate(count, { fresh = false } = {}) {
    const rand = this.rng;
    this.pos = new Float32Array(count * 3);
    this.vel = new Float32Array(count * 3);
    this.col = new Float32Array(count * 3);
    this.size = new Float32Array(count);
    this.shape = new Float32Array(count);
    this.phase = new Float32Array(count);
    this.rad = new Float32Array(count);
    this.damp = new Float32Array(count);
    this.rest = new Float32Array(count);
    this.kind = new Uint8Array(count);
    const { x: cx, y: cy, z: cz } = this.half;
    const tmp = new THREE.Color();
    for (let i = 0; i < count; i++) {
      const rShape = rand();
      let shape = 0;
      if (rShape < 0.56) shape = 0;
      else if (rShape < 0.74) shape = 1;
      else if (rShape < 0.87) shape = 2;
      else shape = 3;
      this.shape[i] = shape;
      this.kind[i] = shape;
      const sizeWorld = shape === 0
        ? 0.016 + rand() * 0.014
        : 0.038 + rand() * 0.034;
      this.size[i] = sizeWorld;
      this.rad[i] = sizeWorld * 0.40;
      this.phase[i] = rand();
      this.damp[i] = shape === 0 ? (1.75 + rand() * 0.7) : (0.82 + rand() * 0.46);
      this.rest[i] = shape === 0 ? 0.05 : (0.14 + rand() * 0.16);
      // Initial fill: mostly resting along the floor like real settled sand.
      const px = (rand() * 2 - 1) * cx * 0.93;
      const py = -cy + Math.pow(rand(), 1.45) * cy * 2 * 0.96;
      const pz = (rand() * 2 - 1) * cz * 0.86;
      this.pos[i * 3] = px;
      this.pos[i * 3 + 1] = py;
      this.pos[i * 3 + 2] = pz;
      if (fresh) {
        this.vel[i * 3] = 0;
        this.vel[i * 3 + 1] = 0;
        this.vel[i * 3 + 2] = 0;
      }
    }
    this._recolor();
  }

  _recolor() {
    const pal = this.palette;
    const tmp = new THREE.Color();
    const dust = pal.dust.map((h) => new THREE.Color(h));
    const flakes = pal.flakes.map((h) => new THREE.Color(h));
    const rand = mulberry32(9173 + this.count);
    for (let i = 0; i < this.count; i++) {
      const list = this.kind[i] === 0 ? dust : flakes;
      const shade = 0.82 + rand() * 0.36;
      const c = list[Math.floor(rand() * list.length) % list.length].clone().multiplyScalar(shade);
      this.col[i * 3] = c.r;
      this.col[i * 3 + 1] = c.g;
      this.col[i * 3 + 2] = c.b;
    }
    this._dirtyColor = true;
  }

  _syncAttributes() {
    if (!this.geometry) return;
    if (this._dirtyPos) {
      this.positionAttr.needsUpdate = true;
      this._dirtyPos = false;
    }
    if (this._dirtyColor) {
      this.colorAttr.needsUpdate = true;
      this._dirtyColor = false;
    }
    if (this._dirtyShape) {
      this.shapeAttr.needsUpdate = true;
      this.sizeAttr.needsUpdate = true;
      this.phaseAttr.needsUpdate = true;
      this._dirtyShape = false;
    }
  }

  _writeUniforms() {
    if (!this.material) return;
    const u = this.material.uniforms;
    u.uTime.value = this.time;
    u.uShimmer.value = this.options.shimmer;
    u.uAvoid.value = this.options.subjectAvoid;
    u.uCavityHalf.value.copy(this.half);
  }

  _cellKeyRaw(ix, iy, iz) {
    return ((ix + 64) * 128 + (iy + 64)) * 128 + (iz + 64);
  }

  _cellKey(x, y, z, cs) {
    return this._cellKeyRaw(Math.floor(x / cs), Math.floor(y / cs), Math.floor(z / cs));
  }

  simulate(dt, gLocal) {
    dt = Math.min(Math.max(dt, 0.0005), 0.04);
    const n = this.count;
    if (!n) return;
    this.time += dt;
    const { x: cx, y: cy, z: cz } = this.half;
    const flow = this.options.flow;
    const gScale = 8.6 * flow;
    const gx = gLocal.x * gScale;
    const gy = gLocal.y * gScale;
    const gz = gLocal.z * gScale;
    const pos = this.pos;
    const vel = this.vel;
    const dragBase = 1.55 - 0.55 * Math.min(1.4, flow);
    const turb = 0.42 * (0.35 + flow * 0.35);
    const t = this.time;

    for (let i = 0; i < n; i++) {
      const i3 = i * 3;
      const ph = this.phase[i];
      vel[i3] += (gx + Math.sin(t * 1.7 + ph * 21.0) * turb) * dt;
      vel[i3 + 1] += (gy + Math.cos(t * 1.3 + ph * 17.0) * turb) * dt;
      vel[i3 + 2] += (gz + Math.sin(t * 0.9 + ph * 13.0) * turb * 0.6) * dt;
      const drag = Math.exp(-this.damp[i] * dragBase * dt);
      vel[i3] *= drag;
      vel[i3 + 1] *= drag;
      vel[i3 + 2] *= drag;
      pos[i3] += vel[i3] * dt;
      pos[i3 + 1] += vel[i3 + 1] * dt;
      pos[i3 + 2] += vel[i3 + 2] * dt;
    }

    // Soft granular packing on a coarse spatial grid — gives the settled pile
    // volume and slows the avalanche the way sand + glycerin behaves.
    const cs = 0.105;
    const grid = new Map();
    for (let i = 0; i < n; i++) {
      const i3 = i * 3;
      const key = this._cellKey(pos[i3], pos[i3 + 1], pos[i3 + 2], cs);
      let arr = grid.get(key);
      if (!arr) { arr = []; grid.set(key, arr); }
      arr.push(i);
    }
    const cell = (v) => Math.floor(v / cs);
    for (let i = 0; i < n; i++) {
      const i3 = i * 3;
      const ix = cell(pos[i3]);
      const iy = cell(pos[i3 + 1]);
      const iz = cell(pos[i3 + 2]);
      for (let ox = -1; ox <= 1; ox++) {
        for (let oy = -1; oy <= 1; oy++) {
          for (let oz = -1; oz <= 1; oz++) {
            const arr = grid.get(this._cellKeyRaw(ix + ox, iy + oy, iz + oz));
            if (!arr) continue;
            for (let k = 0; k < arr.length; k++) {
              const j = arr[k];
              if (j <= i) continue;
              const j3 = j * 3;
              const dx = pos[j3] - pos[i3];
              const dy = pos[j3 + 1] - pos[i3 + 1];
              const dz = pos[j3 + 2] - pos[i3 + 2];
              const minD = this.rad[i] + this.rad[j];
              const d2 = dx * dx + dy * dy + dz * dz;
              if (d2 >= minD * minD || d2 < 1e-10) continue;
              const d = Math.sqrt(d2);
              const inv = 1 / d;
              const nx = dx * inv;
              const ny = dy * inv;
              const nz = dz * inv;
              const push = (minD - d) * 0.34;
              pos[i3] -= nx * push; pos[i3 + 1] -= ny * push; pos[i3 + 2] -= nz * push;
              pos[j3] += nx * push; pos[j3 + 1] += ny * push; pos[j3 + 2] += nz * push;
              const vn = (vel[j3] - vel[i3]) * nx + (vel[j3 + 1] - vel[i3 + 1]) * ny + (vel[j3 + 2] - vel[i3 + 2]) * nz;
              if (vn < 0) {
                const imp = vn * 0.25;
                vel[i3] += nx * imp; vel[i3 + 1] += ny * imp; vel[i3 + 2] += nz * imp;
                vel[j3] -= nx * imp; vel[j3 + 1] -= ny * imp; vel[j3 + 2] -= nz * imp;
              }
            }
          }
        }
      }
    }

    // Cavity wall collisions + contact friction.
    for (let i = 0; i < n; i++) {
      const i3 = i * 3;
      const r = this.rad[i];
      const lx = Math.max(0.02, cx - r);
      const ly = Math.max(0.02, cy - r);
      const lz = Math.max(0.02, cz - r * 0.5);
      let contact = false;
      if (pos[i3] > lx) { pos[i3] = lx; if (vel[i3] > 0) { vel[i3] *= -this.rest[i]; contact = true; } }
      else if (pos[i3] < -lx) { pos[i3] = -lx; if (vel[i3] < 0) { vel[i3] *= -this.rest[i]; contact = true; } }
      if (pos[i3 + 1] > ly) { pos[i3 + 1] = ly; if (vel[i3 + 1] > 0) { vel[i3 + 1] *= -this.rest[i]; contact = true; } }
      else if (pos[i3 + 1] < -ly) { pos[i3 + 1] = -ly; if (vel[i3 + 1] < 0) { vel[i3 + 1] *= -this.rest[i]; contact = true; } }
      if (pos[i3 + 2] > lz) { pos[i3 + 2] = lz; if (vel[i3 + 2] > 0) { vel[i3 + 2] *= -this.rest[i]; contact = true; } }
      else if (pos[i3 + 2] < -lz) { pos[i3 + 2] = -lz; if (vel[i3 + 2] < 0) { vel[i3 + 2] *= -this.rest[i]; contact = true; } }
      if (contact) {
        const fr = Math.exp(-3.1 * dt);
        vel[i3] *= fr;
        vel[i3 + 1] *= fr;
        vel[i3 + 2] *= fr;
      }
    }

    this._dirtyPos = true;
    this._computeCentroid();
  }

  _computeCentroid() {
    const n = this.count;
    if (!n) { this.centroid = [0, 0, 0]; return; }
    let sx = 0; let sy = 0; let sz = 0;
    const pos = this.pos;
    for (let i = 0; i < n; i++) {
      sx += pos[i * 3];
      sy += pos[i * 3 + 1];
      sz += pos[i * 3 + 2];
    }
    this.centroid = [sx / n, sy / n, sz / n];
  }

  shake(gLocal) {
    if (!this.count) return this.getState(gLocal);
    const g = gLocal || { x: 0, y: -1, z: 0 };
    const rand = this.rng;
    for (let i = 0; i < this.count; i++) {
      const i3 = i * 3;
      const up = 2.2 + rand() * 4.4;
      const lat = 2.4 + rand() * 3.4;
      const a = this.phase[i] * 6.283 + rand() * 6.283;
      this.vel[i3] += -g.x * up + Math.cos(a) * lat;
      this.vel[i3 + 1] += -g.y * up + Math.sin(a) * lat;
      this.vel[i3 + 2] += -g.z * up + (rand() - 0.5) * 2.8;
    }
    this.shakeCount += 1;
    this.lastShake = this.time;
    this._writeUniforms();
    return this.getState(g);
  }

  stepSeconds(seconds, gLocal) {
    const total = Math.max(0, Math.min(Number(seconds) || 0, 12));
    const dt = 1 / 120;
    const steps = Math.max(1, Math.round(total / dt));
    const g = gLocal || { x: 0, y: -1, z: 0 };
    for (let s = 0; s < steps; s++) this.simulate(dt, g);
    this.syncModel();
    this._syncAttributes();
    this._writeUniforms();
    return this.getState(g);
  }

  update(dt, gLocal) {
    if (!this.count || !this.points) return;
    this.simulate(Math.min(dt, 0.04), gLocal || { x: 0, y: -1, z: 0 });
    this.syncModel();
    this._syncAttributes();
    this._writeUniforms();
  }

  syncViewport(renderer, camera) {
    if (!this.material || !renderer || !camera) return;
    const size = renderer.getDrawingBufferSize(new THREE.Vector2());
    const scale = size.y / (2 * Math.tan(THREE.MathUtils.degToRad(camera.fov) / 2));
    this.material.uniforms.uPointScale.value = scale;
  }

  syncModel() {
    if (!this.points || !this.material) return;
    this.points.updateWorldMatrix(true, false);
    this._invModel.copy(this.points.matrixWorld).invert();
    this.material.uniforms.uInvModel.value.copy(this._invModel);
  }

  _replaceGeometryAttributes() {
    if (!this.geometry) return;
    this.positionAttr = new THREE.BufferAttribute(this.pos, 3).setUsage(THREE.DynamicDrawUsage);
    this.colorAttr = new THREE.BufferAttribute(this.col, 3).setUsage(THREE.DynamicDrawUsage);
    this.sizeAttr = new THREE.BufferAttribute(this.size, 1).setUsage(THREE.DynamicDrawUsage);
    this.shapeAttr = new THREE.BufferAttribute(this.shape, 1).setUsage(THREE.DynamicDrawUsage);
    this.phaseAttr = new THREE.BufferAttribute(this.phase, 1).setUsage(THREE.DynamicDrawUsage);
    this.geometry.setAttribute('position', this.positionAttr);
    this.geometry.setAttribute('aColor', this.colorAttr);
    this.geometry.setAttribute('aSize', this.sizeAttr);
    this.geometry.setAttribute('aShape', this.shapeAttr);
    this.geometry.setAttribute('aPhase', this.phaseAttr);
    this._dirtyPos = true;
    this._dirtyColor = true;
    this._dirtyShape = true;
  }

  setOptions(partial = {}) {
    const prevDensity = this.count;
    const prevCavity = this.options.cavity;
    const prevPalette = this.options.palette;
    if (partial.palette !== undefined) {
      const pal = quicksandPalette(partial.palette);
      this.options.palette = pal.id;
      this.palette = pal;
    }
    if (partial.density !== undefined) {
      this.options.density = THREE.MathUtils.clamp(Math.round(Number(partial.density) || 900), 600, 1200);
    }
    if (partial.flow !== undefined) this.options.flow = THREE.MathUtils.clamp(Number(partial.flow) || 1, 0.4, 1.8);
    if (partial.shimmer !== undefined) this.options.shimmer = THREE.MathUtils.clamp(Number(partial.shimmer), 0, 1.6);
    if (partial.cavity !== undefined) this.options.cavity = THREE.MathUtils.clamp(Number(partial.cavity), QUICKSAND_CAVITY_MIN, QUICKSAND_CAVITY_MAX);
    if (partial.subjectAvoid !== undefined) {
      this.options.subjectAvoid = THREE.MathUtils.clamp(Number(partial.subjectAvoid), 0.05, 1);
    }

    if (this.geometry) {
      if (this.options.density !== prevDensity) {
        this.count = this.options.density;
        this._allocate(this.count, { fresh: true });
        this._replaceGeometryAttributes();
        this._computeCentroid();
      } else if (this.options.palette !== prevPalette) {
        this._recolor();
      }
      if (this.options.cavity !== prevCavity) {
        const depth = this.depth || 0.46;
        const maxCavity = Math.max(QUICKSAND_CAVITY_MIN, Math.min(QUICKSAND_CAVITY_MAX, depth - 0.18));
        const cd = Math.min(this.options.cavity, maxCavity);
        this.half.z = Math.max(0.04, cd / 2);
        this.printZ = this.zCenter - this.half.z - 0.012;
        const lz = Math.max(0.02, this.half.z - 0.03);
        for (let i = 0; i < this.count; i++) {
          const i3 = i * 3 + 2;
          this.pos[i3] = THREE.MathUtils.clamp(this.pos[i3], -lz, lz);
        }
        this._dirtyPos = true;
      }
      this._syncAttributes();
      this._writeUniforms();
    }
    return this.getState();
  }

  setVisible(visible) {
    if (this.points) this.points.visible = !!visible;
  }

  getState(gLocal = null) {
    const r4 = (v) => Math.round(v * 10000) / 10000;
    const r3 = (v) => Math.round(v * 1000) / 1000;
    let shapeCounts = [0, 0, 0, 0];
    if (this.kind) {
      shapeCounts = [0, 0, 0, 0];
      for (let i = 0; i < this.count; i++) shapeCounts[this.kind[i] || 0] += 1;
    }
    return {
      palette: this.options.palette,
      palette_zh: this.palette?.zh || '',
      density: this.count,
      particle_count: this.count,
      flow: this.options.flow,
      shimmer: this.options.shimmer,
      cavity: this.options.cavity,
      subject_avoid: this.options.subjectAvoid,
      cavity_half: [r3(this.half.x), r3(this.half.y), r3(this.half.z)],
      cavity_center_z: r3(this.zCenter),
      print_z: r3(this.printZ),
      centroid: this.centroid.map(r4),
      shake_count: this.shakeCount,
      last_shake: r3(this.lastShake),
      sim_time: r3(this.time),
      shapes: { dust: shapeCounts[0], star: shapeCounts[1], heart: shapeCounts[2], hexagon: shapeCounts[3] },
      gravity_local: gLocal ? [r4(gLocal.x), r4(gLocal.y), r4(gLocal.z)] : null,
    };
  }

  dispose() {
    if (this.points) {
      this.points.parent?.remove(this.points);
      this.points = null;
    }
    if (this.geometry) { this.geometry.dispose(); this.geometry = null; }
    if (this.material) { this.material.dispose(); this.material = null; }
    this.attributes = null;
    this.group = null;
  }
}
