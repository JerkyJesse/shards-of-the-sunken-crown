/** Full-viewport Three.js 3D engine rendering Title Shrine + all 9 RPG regions + Crystal Arena in PBR. */
import * as THREE from 'three';
import { RoomEnvironment } from 'three/addons/environments/RoomEnvironment.js';
import type { GameController } from './controller';
import { LEGEND } from './mapgrid';
import {
  buildChest3D,
  buildCottage3D,
  buildEnemyModel3D,
  buildHeroModel3D,
  buildSaveCrystal3D,
  buildSunkenCrown3D,
  createProceduralTextures,
  pixelToWorld3D,
  type ProceduralTexturePack,
} from './models3d';
import * as S from './settings';
import type { Snapshot, SnapshotActor } from './sim';
import { getMap, type MapDef, type MapEntity } from './worldData';

const T = S.TILE;

// Pre-allocated scratch math helpers (zero per-frame GC allocations)
const _v3a = new THREE.Vector3();
const _v3b = new THREE.Vector3();
const _v3c = new THREE.Vector3();
const _mat4 = new THREE.Matrix4();
const _quat = new THREE.Quaternion();
const _scale = new THREE.Vector3();
const _color = new THREE.Color();
const _up = new THREE.Vector3(0, 1, 0);

interface BiomeLighting {
  sky: number;
  fogDensity: number;
  sunColor: number;
  sunIntensity: number;
  hemiSky: number;
  hemiGround: number;
  hemiIntensity: number;
  outdoor: boolean;
  seaColor: number;
}

const BIOME_LIGHTING: Record<string, BiomeLighting> = {
  town: {
    sky: 0x162a48,
    fogDensity: 0.017,
    sunColor: 0xffe4b8,
    sunIntensity: 1.85,
    hemiSky: 0x8cc8ff,
    hemiGround: 0x2d4a3a,
    hemiIntensity: 0.85,
    outdoor: true,
    seaColor: 0x114975,
  },
  overworld: {
    sky: 0x1e385c,
    fogDensity: 0.014,
    sunColor: 0xfff0cc,
    sunIntensity: 1.95,
    hemiSky: 0x9ad4ff,
    hemiGround: 0x355c38,
    hemiIntensity: 0.9,
    outdoor: true,
    seaColor: 0x125484,
  },
  woods: {
    sky: 0x132724,
    fogDensity: 0.022,
    sunColor: 0xdff2b8,
    sunIntensity: 1.45,
    hemiSky: 0x6ca88a,
    hemiGround: 0x1d3424,
    hemiIntensity: 0.85,
    outdoor: true,
    seaColor: 0x123e3a,
  },
  ice: {
    sky: 0x1c314c,
    fogDensity: 0.018,
    sunColor: 0xdceeff,
    sunIntensity: 1.75,
    hemiSky: 0xaad8ff,
    hemiGround: 0x365070,
    hemiIntensity: 0.95,
    outdoor: true,
    seaColor: 0x1b4c74,
  },
  cave: {
    sky: 0x0b101e,
    fogDensity: 0.028,
    sunColor: 0x8aa8d8,
    sunIntensity: 0.9,
    hemiSky: 0x4b6490,
    hemiGround: 0x181c28,
    hemiIntensity: 0.65,
    outdoor: false,
    seaColor: 0x112a46,
  },
  ember: {
    sky: 0x1b0b0c,
    fogDensity: 0.026,
    sunColor: 0xffa062,
    sunIntensity: 1.25,
    hemiSky: 0xd85a32,
    hemiGround: 0x2b1210,
    hemiIntensity: 0.72,
    outdoor: false,
    seaColor: 0xd64818,
  },
  keep: {
    sky: 0x0a1628,
    fogDensity: 0.022,
    sunColor: 0x80c8ff,
    sunIntensity: 1.15,
    hemiSky: 0x4890c8,
    hemiGround: 0x14243a,
    hemiIntensity: 0.75,
    outdoor: false,
    seaColor: 0x0e345a,
  },
  indoor: {
    sky: 0x0e111d,
    fogDensity: 0.018,
    sunColor: 0xffdca8,
    sunIntensity: 1.35,
    hemiSky: 0x9aa8cc,
    hemiGround: 0x3b2c20,
    hemiIntensity: 0.8,
    outdoor: false,
    seaColor: 0x101420,
  },
};

export function detectSoftwareWebGL(): boolean {
  if (typeof document === 'undefined') return true;
  try {
    const gl = document.createElement('canvas').getContext('webgl2');
    if (!gl) return true;
    const ext = gl.getExtension('WEBGL_debug_renderer_info');
    const param = ext ? ext.UNMASKED_RENDERER_WEBGL : gl.RENDERER;
    const gpu = String(gl.getParameter(param) ?? '');
    gl.getExtension('WEBGL_lose_context')?.loseContext();
    return /SwiftShader|llvmpipe|softpipe|Software|Basic Render/i.test(gpu);
  } catch {
    return true;
  }
}

interface ActorVisual {
  group: THREE.Group;
  key: string;
  prevX: number;
  prevZ: number;
  walkPhase: number;
  baseEmissive: Map<THREE.MeshStandardMaterial, number>;
}

export class World3DEngine {
  readonly isSoftwareGl: boolean;
  private container: HTMLElement;
  private renderer: THREE.WebGLRenderer;
  private scene: THREE.Scene;
  private camera: THREE.PerspectiveCamera;
  private textures: ProceduralTexturePack;

  // Lights
  private sunLight: THREE.DirectionalLight;
  private hemiLight: THREE.HemisphereLight;
  private heroTorch: THREE.PointLight;

  // Root groups
  private titleGroup: THREE.Group;
  private worldGroup: THREE.Group;
  private dynamicGroup: THREE.Group;
  private vfxGroup: THREE.Group;

  // Title stage animated references
  private titleSeaUniforms = { uTime: { value: 0 } };
  private titleEmbers!: THREE.InstancedMesh;
  private titleEmberSeeds: { x: number; y: number; z: number; spd: number; ph: number }[] = [];

  // Map tracking
  private builtMapId: string | null = null;
  private staticMeshes = new Map<string, THREE.Group>();
  private actorVisuals = new Map<number, ActorVisual>();

  // Pooled 3D VFX meshes
  private projPool: THREE.Mesh[] = [];
  private zonePool: THREE.Mesh[] = [];
  private ringPool: THREE.Mesh[] = [];
  private beamPool: THREE.Mesh[] = [];
  private slashPool: THREE.Mesh[] = [];
  private warnPool: THREE.Mesh[] = [];
  private reticleMesh: THREE.Mesh;
  private particleMesh: THREE.InstancedMesh;

  // Camera damping state
  private camPos = new THREE.Vector3(0, 12, 16);
  private camTarget = new THREE.Vector3(0, 0.5, 0);
  private camSnap = true;
  private cameraAngleIdx = 0; // 0 = classic RPG angled, 1 = dramatic low hero, 2 = high tactical

  private disposed = false;
  private onContextLostBound: (e: Event) => void;
  private onContextRestoredBound: () => void;
  private resizeObserver: ResizeObserver;

  constructor(container: HTMLElement) {
    this.container = container;
    this.isSoftwareGl = detectSoftwareWebGL();

    this.renderer = new THREE.WebGLRenderer({
      antialias: !this.isSoftwareGl,
      powerPreference: 'high-performance',
      preserveDrawingBuffer: false,
    });
    this.renderer.outputColorSpace = THREE.SRGBColorSpace;
    this.renderer.toneMapping = THREE.ACESFilmicToneMapping;
    this.renderer.toneMappingExposure = 1.12;
    this.renderer.setPixelRatio(this.isSoftwareGl ? 1 : Math.min(window.devicePixelRatio || 1, 2));
    this.renderer.shadowMap.enabled = !this.isSoftwareGl;
    this.renderer.shadowMap.type = THREE.PCFSoftShadowMap;
    this.renderer.domElement.style.width = '100%';
    this.renderer.domElement.style.height = '100%';
    this.renderer.domElement.style.display = 'block';
    this.container.appendChild(this.renderer.domElement);

    this.scene = new THREE.Scene();
    this.scene.background = new THREE.Color(0x0b162c);
    this.scene.fog = new THREE.FogExp2(0x0b162c, 0.022);

    // Mandatory studio PBR environment map on every device
    const pmrem = new THREE.PMREMGenerator(this.renderer);
    this.scene.environment = pmrem.fromScene(new RoomEnvironment(), 0.04).texture;
    pmrem.dispose();

    const w = Math.max(1, container.clientWidth);
    const h = Math.max(1, container.clientHeight);
    this.camera = new THREE.PerspectiveCamera(44, w / h, 0.1, 180);
    this.camera.position.set(0, 4.15, 10.6);
    this.camera.lookAt(0, 0.72, 0);
    this.renderer.setSize(w, h, false);

    const maxAniso = this.renderer.capabilities.getMaxAnisotropy();
    this.textures = createProceduralTextures(maxAniso);

    // 3-Point Warm/Cool Lighting Rig
    this.hemiLight = new THREE.HemisphereLight(0x8cc8ff, 0x1d2b3c, 0.85);
    this.scene.add(this.hemiLight);

    this.sunLight = new THREE.DirectionalLight(0xffe6bd, 1.8);
    this.sunLight.position.set(16, 26, 14);
    if (!this.isSoftwareGl) {
      this.sunLight.castShadow = true;
      this.sunLight.shadow.mapSize.set(1024, 1024);
      this.sunLight.shadow.camera.near = 2;
      this.sunLight.shadow.camera.far = 70;
      const d = 22;
      this.sunLight.shadow.camera.left = -d;
      this.sunLight.shadow.camera.right = d;
      this.sunLight.shadow.camera.top = d;
      this.sunLight.shadow.camera.bottom = -d;
      this.sunLight.shadow.bias = -0.0005;
      this.sunLight.shadow.normalBias = 0.02;
    }
    this.scene.add(this.sunLight);
    this.scene.add(this.sunLight.target);

    this.heroTorch = new THREE.PointLight(0xffb45c, 2.2, 11, 1.8);
    this.heroTorch.position.set(0, 2.2, 0);
    this.scene.add(this.heroTorch);

    this.titleGroup = new THREE.Group();
    this.worldGroup = new THREE.Group();
    this.dynamicGroup = new THREE.Group();
    this.vfxGroup = new THREE.Group();
    this.scene.add(this.titleGroup, this.worldGroup, this.dynamicGroup, this.vfxGroup);

    this.buildTitleShrine();

    // Auto-aim ground lock-on reticle
    const retGeo = new THREE.RingGeometry(0.55, 0.72, 24);
    retGeo.rotateX(-Math.PI / 2);
    this.reticleMesh = new THREE.Mesh(
      retGeo,
      new THREE.MeshBasicMaterial({ color: 0xff5252, side: THREE.DoubleSide, transparent: true, opacity: 0.9 }),
    );
    this.reticleMesh.visible = false;
    this.vfxGroup.add(this.reticleMesh);

    // Pooled 3D particle InstancedMesh (256 instances)
    const pGeo = new THREE.BoxGeometry(0.14, 0.14, 0.14);
    const pMat = new THREE.MeshBasicMaterial({ color: 0xffffff });
    this.particleMesh = new THREE.InstancedMesh(pGeo, pMat, 256);
    this.particleMesh.instanceMatrix.setUsage(THREE.DynamicDrawUsage);
    this.particleMesh.frustumCulled = false;
    this.particleMesh.count = 0;
    this.vfxGroup.add(this.particleMesh);

    // Pre-allocate small VFX pools
    const projGeo = new THREE.SphereGeometry(0.24, 10, 10);
    for (let i = 0; i < 48; i++) {
      const m = new THREE.Mesh(
        projGeo,
        new THREE.MeshStandardMaterial({ color: 0xff8833, emissive: 0xff6622, emissiveIntensity: 1.6, roughness: 0.2 }),
      );
      m.visible = false;
      this.vfxGroup.add(m);
      this.projPool.push(m);
    }

    const zoneGeo = new THREE.CircleGeometry(1, 24);
    zoneGeo.rotateX(-Math.PI / 2);
    for (let i = 0; i < 16; i++) {
      const m = new THREE.Mesh(
        zoneGeo,
        new THREE.MeshBasicMaterial({ color: 0x55bbff, transparent: true, opacity: 0.35, depthWrite: false }),
      );
      m.visible = false;
      this.vfxGroup.add(m);
      this.zonePool.push(m);
    }

    const ringGeo = new THREE.RingGeometry(0.76, 1.0, 24);
    ringGeo.rotateX(-Math.PI / 2);
    for (let i = 0; i < 16; i++) {
      const m = new THREE.Mesh(
        ringGeo,
        new THREE.MeshBasicMaterial({ color: 0xffffff, transparent: true, opacity: 0.85, side: THREE.DoubleSide, depthWrite: false }),
      );
      m.visible = false;
      this.vfxGroup.add(m);
      this.ringPool.push(m);
    }

    const beamGeo = new THREE.CylinderGeometry(0.14, 0.14, 1, 8);
    beamGeo.rotateX(Math.PI / 2);
    for (let i = 0; i < 12; i++) {
      const m = new THREE.Mesh(
        beamGeo,
        new THREE.MeshBasicMaterial({ color: 0xffe466, transparent: true, opacity: 0.9 }),
      );
      m.visible = false;
      this.vfxGroup.add(m);
      this.beamPool.push(m);
    }

    const slashGeo = new THREE.RingGeometry(0.55, 1.05, 16, 1, -Math.PI * 0.45, Math.PI * 0.9);
    slashGeo.rotateX(-Math.PI / 2);
    for (let i = 0; i < 12; i++) {
      const m = new THREE.Mesh(
        slashGeo,
        new THREE.MeshBasicMaterial({ color: 0xffffff, transparent: true, opacity: 0.88, side: THREE.DoubleSide, depthWrite: false }),
      );
      m.visible = false;
      this.vfxGroup.add(m);
      this.slashPool.push(m);
    }

    const warnGeo = new THREE.PlaneGeometry(1, 1);
    warnGeo.rotateX(-Math.PI / 2);
    for (let i = 0; i < 8; i++) {
      const m = new THREE.Mesh(
        warnGeo,
        new THREE.MeshBasicMaterial({ color: 0xff3b3b, transparent: true, opacity: 0.4, depthWrite: false }),
      );
      m.visible = false;
      this.vfxGroup.add(m);
      this.warnPool.push(m);
    }

    this.onContextLostBound = (e: Event) => {
      e.preventDefault();
    };
    this.onContextRestoredBound = () => {
      this.handleResize();
    };
    this.renderer.domElement.addEventListener('webglcontextlost', this.onContextLostBound);
    this.renderer.domElement.addEventListener('webglcontextrestored', this.onContextRestoredBound);

    this.resizeObserver = new ResizeObserver(() => this.handleResize());
    this.resizeObserver.observe(this.container);

    if (!this.isSoftwareGl) {
      this.renderer.compile(this.scene, this.camera);
    }
  }

  get domElement(): HTMLCanvasElement {
    return this.renderer.domElement;
  }

  cycleCameraPreset(): number {
    this.cameraAngleIdx = (this.cameraAngleIdx + 1) % 3;
    return this.cameraAngleIdx;
  }

  getCameraPresetName(): string {
    return this.cameraAngleIdx === 0 ? 'Classic 3D' : this.cameraAngleIdx === 1 ? 'Hero Close' : 'Tactical';
  }

  private handleResize(): void {
    if (this.disposed) return;
    const w = Math.max(1, this.container.clientWidth);
    const h = Math.max(1, this.container.clientHeight);
    this.camera.aspect = w / h;
    this.camera.updateProjectionMatrix();
    this.renderer.setSize(w, h, false);
  }

  /** Pace software WebGL loop with fenceSync + 80ms breathing room. */
  scheduleNextFrame(cb: () => void): { cancel: () => void } {
    if (!this.isSoftwareGl) {
      const id = requestAnimationFrame(cb);
      return { cancel: () => cancelAnimationFrame(id) };
    }
    let timerId = 0;
    let cancelled = false;
    const gl = this.renderer.getContext() as WebGL2RenderingContext;
    const sync = typeof gl.fenceSync === 'function' ? gl.fenceSync(gl.SYNC_GPU_COMMANDS_COMPLETE, 0) : null;
    if (sync) gl.flush();

    const poll = () => {
      if (cancelled) {
        if (sync) gl.deleteSync(sync);
        return;
      }
      const st = sync ? gl.getSyncParameter(sync, gl.SYNC_STATUS) : gl.SIGNALED;
      if (st === gl.UNSIGNALED) {
        timerId = window.setTimeout(poll, 5);
      } else {
        if (sync) gl.deleteSync(sync);
        timerId = window.setTimeout(() => {
          if (!cancelled) cb();
        }, 80);
      }
    };
    timerId = window.setTimeout(poll, 5);
    return {
      cancel: () => {
        cancelled = true;
        window.clearTimeout(timerId);
        if (sync) {
          try {
            gl.deleteSync(sync);
          } catch {
            // already deleted
          }
        }
      },
    };
  }

  // ---------------------------------------------------------------- Title Shrine Stage
  private buildTitleShrine(): void {
    // Animated oceanic wave plane using MeshStandardMaterial + onBeforeCompile
    const seaGeo = new THREE.PlaneGeometry(140, 140, 48, 48);
    seaGeo.rotateX(-Math.PI / 2);
    const seaMat = new THREE.MeshStandardMaterial({
      color: 0x0f3b62,
      roughness: 0.22,
      metalness: 0.45,
      bumpMap: this.textures.bumpNoise,
      bumpScale: 0.06,
    });
    seaMat.onBeforeCompile = (shader) => {
      shader.uniforms.uTime = this.titleSeaUniforms.uTime;
      shader.vertexShader = shader.vertexShader
        .replace('#include <common>', '#include <common>\nuniform float uTime;')
        .replace(
          '#include <begin_vertex>',
          `#include <begin_vertex>
           transformed.y += sin(transformed.x * 0.45 + uTime * 1.35) * 0.18
                          + cos(transformed.z * 0.38 - uTime * 1.1) * 0.15;`,
        );
    };
    const sea = new THREE.Mesh(seaGeo, seaMat);
    sea.position.y = -0.15;
    sea.receiveShadow = true;
    this.titleGroup.add(sea);

    // Sunken Crown centerpiece on carved shrine pedestal
    const crown = buildSunkenCrown3D(this.isSoftwareGl, this.textures.bumpNoise);
    crown.name = 'titleCrownRoot';
    crown.position.set(0, 0, 0);
    this.titleGroup.add(crown);

    // Surrounding ancient weathered sea-pillars & rocky islets
    const rockMat = new THREE.MeshStandardMaterial({
      color: 0x1e2c42,
      roughness: 0.88,
      metalness: 0.08,
      bumpMap: this.textures.bumpNoise,
      bumpScale: 0.05,
    });
    const pillarRing = [
      { x: -5.4, z: -4.2, h: 4.4, r: 0.85 },
      { x: 5.8, z: -4.8, h: 5.1, r: 0.92 },
      { x: -8.2, z: -9.0, h: 6.4, r: 1.4 },
      { x: 8.6, z: -9.6, h: 5.8, r: 1.3 },
      { x: -3.2, z: -12.5, h: 7.2, r: 1.8 },
      { x: 3.8, z: -13.2, h: 6.2, r: 1.6 },
    ];
    for (const p of pillarRing) {
      const col = new THREE.Group();
      const shaft = new THREE.Mesh(new THREE.CylinderGeometry(p.r * 0.72, p.r, p.h, 8), rockMat);
      shaft.position.y = p.h / 2 - 0.4;
      shaft.castShadow = true;
      shaft.receiveShadow = true;
      const cap = new THREE.Mesh(new THREE.BoxGeometry(p.r * 1.9, 0.35, p.r * 1.9), rockMat);
      cap.position.y = p.h - 0.35;
      col.add(shaft, cap);
      col.position.set(p.x, 0, p.z);
      this.titleGroup.add(col);
    }

    // Moon disc high in the back sky
    const moon = new THREE.Mesh(
      new THREE.CircleGeometry(3.2, 24),
      new THREE.MeshBasicMaterial({ color: 0xeaf2ff, fog: false }),
    );
    moon.position.set(16, 15, -45);
    this.titleGroup.add(moon);

    // Floating golden & aqua tide embers (InstancedMesh)
    const count = 72;
    const moteGeo = new THREE.OctahedronGeometry(0.06, 0);
    const moteMat = new THREE.MeshBasicMaterial({ color: 0xffffff });
    this.titleEmbers = new THREE.InstancedMesh(moteGeo, moteMat, count);
    this.titleEmbers.frustumCulled = false;
    for (let i = 0; i < count; i++) {
      const ang = (i / count) * Math.PI * 2 + (i % 7) * 0.4;
      const rad = 1.6 + ((i * 37) % 100) / 14;
      this.titleEmberSeeds.push({
        x: Math.cos(ang) * rad,
        y: 0.4 + ((i * 29) % 100) / 22,
        z: Math.sin(ang) * rad,
        spd: 0.45 + ((i * 17) % 10) * 0.08,
        ph: i * 0.7,
      });
      _color.setHex(i % 3 === 0 ? 0xffdd6e : 0x62dcff);
      this.titleEmbers.setColorAt(i, _color);
    }
    if (this.titleEmbers.instanceColor) this.titleEmbers.instanceColor.needsUpdate = true;
    this.titleGroup.add(this.titleEmbers);
  }

  // ---------------------------------------------------------------- Dynamic RPG Map Builder
  private clearGroup(g: THREE.Group): void {
    while (g.children.length > 0) {
      const child = g.children[g.children.length - 1];
      g.remove(child);
    }
  }

  private buildMap3D(m: MapDef, statics: MapEntity[]): void {
    this.clearGroup(this.worldGroup);
    this.staticMeshes.clear();

    const biome = BIOME_LIGHTING[m.bg] ?? BIOME_LIGHTING.indoor;
    this.scene.background = new THREE.Color(biome.sky);
    this.scene.fog = new THREE.FogExp2(biome.sky, biome.fogDensity);
    this.sunLight.color.setHex(biome.sunColor);
    this.sunLight.intensity = biome.sunIntensity;
    this.hemiLight.color.setHex(biome.hemiSky);
    this.hemiLight.groundColor.setHex(biome.hemiGround);
    this.hemiLight.intensity = biome.hemiIntensity;

    const grid = m.grid;
    const h = grid.length;
    const w = grid[0].length;

    // Extended outdoor ocean/horizon bed so outdoor maps blend seamlessly into fog (never boxed in a void!)
    if (biome.outdoor) {
      const seaPlane = new THREE.Mesh(
        new THREE.PlaneGeometry(w + 120, h + 120),
        new THREE.MeshStandardMaterial({
          color: biome.seaColor,
          roughness: 0.28,
          metalness: 0.35,
          bumpMap: this.textures.bumpNoise,
          bumpScale: 0.04,
        }),
      );
      seaPlane.rotation.x = -Math.PI / 2;
      seaPlane.position.set(w / 2, -0.14, h / 2);
      seaPlane.receiveShadow = true;
      this.worldGroup.add(seaPlane);
    }

    // Group tiles by semantic layer for InstancedMesh batching
    const buckets: Record<string, [number, number][]> = {
      grass: [],
      sand: [],
      dirt: [],
      stone: [],
      wood: [],
      ice: [],
      carpet: [],
      water: [],
      lava: [],
      wall: [],
      cliff: [],
      tree: [],
      fence: [],
      pillar: [],
      torch: [],
      counter: [],
    };

    // Detect non-overlapping rectangular cottage blocks (matching roof rows + wall row beneath)
    const houseVisited = new Set<string>();
    const isRoofChar = (ch: string) => ch === 'R' || ch === 'B';

    for (let ty = 0; ty < h; ty++) {
      for (let tx = 0; tx < w; tx++) {
        const ch = grid[ty][tx];
        const key = `${tx},${ty}`;
        if (isRoofChar(ch) && !houseVisited.has(key)) {
          const roofChar = ch;
          const edgeChar = roofChar === 'R' ? 'r' : 'b';
          let maxX = tx;
          while (maxX + 1 < w && grid[ty][maxX + 1] === roofChar && !houseVisited.has(`${maxX + 1},${ty}`)) {
            maxX++;
          }
          let maxY = ty;
          let enteredWall = false;
          while (maxY + 1 < h) {
            const ny = maxY + 1;
            let allRoof = true;
            let allWall = true;
            for (let xx = tx; xx <= maxX; xx++) {
              if (houseVisited.has(`${xx},${ny}`)) {
                allRoof = false;
                allWall = false;
                break;
              }
              const nc = grid[ny][xx];
              if (nc !== roofChar && nc !== edgeChar) allRoof = false;
              if (nc !== 'H' && nc !== 'O' && nc !== 'D') allWall = false;
            }
            if (!enteredWall && allRoof) {
              maxY = ny;
            } else if (allWall) {
              enteredWall = true;
              maxY = ny;
            } else {
              break;
            }
          }
          for (let yy = ty; yy <= maxY; yy++) {
            for (let xx = tx; xx <= maxX; xx++) {
              houseVisited.add(`${xx},${yy}`);
              buckets.grass.push([xx, yy]);
            }
          }
          const bw = maxX - tx + 1;
          const bd = maxY - ty + 1;
          const cottage = buildCottage3D(
            bw,
            bd,
            roofChar === 'R' ? 0xb03c32 : 0x355c9e,
            this.textures.woodColor,
            this.textures.bumpNoise,
          );
          cottage.position.set(tx + bw / 2, 0, ty + bd / 2);
          this.worldGroup.add(cottage);
          continue;
        }
        if (houseVisited.has(key)) continue;
        if (ch === 'H') {
          buckets.grass.push([tx, ty]);
          buckets.wall.push([tx, ty]);
          continue;
        }

        const name = LEGEND[ch] ?? 'void';
        if (name === 'void') continue;
        if (name.includes('water') || name === 'sea') {
          buckets.water.push([tx, ty]);
        } else if (name.includes('lava') || name === 'magma') {
          buckets.lava.push([tx, ty]);
        } else if (name.includes('tree') || name === 'pine' || name === 'bush') {
          buckets.grass.push([tx, ty]);
          buckets.tree.push([tx, ty]);
        } else if (name.includes('wall') || name === 'brick') {
          buckets.stone.push([tx, ty]);
          buckets.wall.push([tx, ty]);
        } else if (name.includes('cliff') || name === 'rock' || name === 'mountain') {
          buckets.stone.push([tx, ty]);
          buckets.cliff.push([tx, ty]);
        } else if (name === 'fence') {
          buckets.grass.push([tx, ty]);
          buckets.fence.push([tx, ty]);
        } else if (name === 'pillar' || name === 'statue' || name === 'crystal') {
          buckets.stone.push([tx, ty]);
          buckets.pillar.push([tx, ty]);
        } else if (name === 'torch') {
          buckets.stone.push([tx, ty]);
          buckets.torch.push([tx, ty]);
        } else if (name === 'counter' || name === 'table' || name === 'bed') {
          buckets.wood.push([tx, ty]);
          buckets.counter.push([tx, ty]);
        } else if (name.includes('sand') || name === 'beach') {
          buckets.sand.push([tx, ty]);
        } else if (name.includes('dirt') || name === 'path' || name === 'road') {
          buckets.dirt.push([tx, ty]);
        } else if (name.includes('wood') || name === 'bridge' || name === 'dock' || name === 'plank') {
          buckets.wood.push([tx, ty]);
        } else if (name.includes('ice') || name === 'snow') {
          buckets.ice.push([tx, ty]);
        } else if (name.includes('carpet') || name === 'rug') {
          buckets.carpet.push([tx, ty]);
        } else if (name.includes('stone') || name.includes('floor') || name.includes('cave') || name.includes('keep') || name.includes('tile')) {
          buckets.stone.push([tx, ty]);
        } else {
          buckets.grass.push([tx, ty]);
        }
      }
    }

    // Helper to build ground InstancedMesh slabs
    const tileGeo = new THREE.BoxGeometry(1, 0.2, 1);
    const addGroundLayer = (coords: [number, number][], mat: THREE.Material, yPos = -0.1) => {
      if (coords.length === 0) return;
      const im = new THREE.InstancedMesh(tileGeo, mat, coords.length);
      im.receiveShadow = true;
      coords.forEach(([x, y], i) => {
        _v3a.set(x + 0.5, yPos, y + 0.5);
        _quat.identity();
        _scale.set(1, 1, 1);
        _mat4.compose(_v3a, _quat, _scale);
        im.setMatrixAt(i, _mat4);
      });
      im.instanceMatrix.needsUpdate = true;
      im.computeBoundingSphere();
      this.worldGroup.add(im);
    };

    addGroundLayer(
      buckets.grass,
      new THREE.MeshStandardMaterial({ map: this.textures.grassColor, color: 0xffffff, roughness: 0.88, bumpMap: this.textures.bumpNoise, bumpScale: 0.03 }),
    );
    addGroundLayer(
      buckets.sand,
      new THREE.MeshStandardMaterial({ map: this.textures.sandColor, color: 0xffffff, roughness: 0.9, bumpMap: this.textures.bumpNoise, bumpScale: 0.03 }),
    );
    addGroundLayer(
      buckets.dirt,
      new THREE.MeshStandardMaterial({ color: 0x9c7c52, roughness: 0.92, bumpMap: this.textures.bumpNoise, bumpScale: 0.04 }),
    );
    addGroundLayer(
      buckets.stone,
      new THREE.MeshStandardMaterial({ map: this.textures.stoneColor, color: 0xffffff, roughness: 0.78, bumpMap: this.textures.bumpNoise, bumpScale: 0.03 }),
    );
    addGroundLayer(
      buckets.wood,
      new THREE.MeshStandardMaterial({ map: this.textures.woodColor, color: 0xffffff, roughness: 0.76, bumpMap: this.textures.bumpNoise, bumpScale: 0.02 }),
      -0.08,
    );
    addGroundLayer(
      buckets.ice,
      new THREE.MeshStandardMaterial({ map: this.textures.iceColor, color: 0xffffff, roughness: 0.18, metalness: 0.12 }),
    );
    addGroundLayer(
      buckets.carpet,
      new THREE.MeshStandardMaterial({ color: 0x8e2b38, roughness: 0.9 }),
      -0.07,
    );
    addGroundLayer(
      buckets.water,
      new THREE.MeshStandardMaterial({ color: 0x1e6eb8, roughness: 0.16, metalness: 0.35 }),
      -0.16,
    );
    addGroundLayer(
      buckets.lava,
      new THREE.MeshStandardMaterial({ color: 0xf06218, emissive: 0xd83c0c, emissiveIntensity: 1.35, roughness: 0.3 }),
      -0.14,
    );

    // Extruded walls
    if (buckets.wall.length > 0) {
      const wallGeo = new THREE.BoxGeometry(1, 1.55, 1);
      const wallMat = new THREE.MeshStandardMaterial({
        map: this.textures.brickColor,
        color: 0xffffff,
        roughness: 0.82,
        bumpMap: this.textures.bumpNoise,
        bumpScale: 0.04,
      });
      const im = new THREE.InstancedMesh(wallGeo, wallMat, buckets.wall.length);
      im.castShadow = true;
      im.receiveShadow = true;
      buckets.wall.forEach(([x, y], i) => {
        _v3a.set(x + 0.5, 0.775, y + 0.5);
        _quat.identity();
        _scale.set(1, 1, 1);
        _mat4.compose(_v3a, _quat, _scale);
        im.setMatrixAt(i, _mat4);
      });
      im.instanceMatrix.needsUpdate = true;
      im.computeBoundingSphere();
      this.worldGroup.add(im);
    }

    // Cliffs / Rocks with height & tint variation
    if (buckets.cliff.length > 0) {
      const rockGeo = new THREE.DodecahedronGeometry(0.68, 0);
      const rockMat = new THREE.MeshStandardMaterial({ color: 0x626b7a, roughness: 0.9, bumpMap: this.textures.bumpNoise, bumpScale: 0.05 });
      const im = new THREE.InstancedMesh(rockGeo, rockMat, buckets.cliff.length);
      im.castShadow = true;
      im.receiveShadow = true;
      buckets.cliff.forEach(([x, y], i) => {
        const s = 0.88 + ((x * 13 + y * 29) % 30) / 100;
        _v3a.set(x + 0.5, 0.45 * s, y + 0.5);
        _quat.setFromAxisAngle(_up, (x * 7 + y * 11) * 0.4);
        _scale.set(s, s * 1.35, s);
        _mat4.compose(_v3a, _quat, _scale);
        im.setMatrixAt(i, _mat4);
        _color.setHSL(0.6, 0.1, 0.38 + ((x + y) % 5) * 0.03);
        im.setColorAt(i, _color);
      });
      im.instanceMatrix.needsUpdate = true;
      if (im.instanceColor) im.instanceColor.needsUpdate = true;
      im.computeBoundingSphere();
      this.worldGroup.add(im);
    }

    // Composite Multi-Part Instanced Trees (trunk + 2 layered foliage cones with ±15% scale & tint variation!)
    if (buckets.tree.length > 0) {
      const n = buckets.tree.length;
      const isSnow = m.bg === 'ice';
      const trunkIm = new THREE.InstancedMesh(
        new THREE.CylinderGeometry(0.11, 0.17, 0.72, 7),
        new THREE.MeshStandardMaterial({ color: 0x5c3c22, roughness: 0.92 }),
        n,
      );
      const lowConeIm = new THREE.InstancedMesh(
        new THREE.ConeGeometry(0.56, 0.88, 7),
        new THREE.MeshStandardMaterial({ color: isSnow ? 0x9ac6dc : 0x226636, roughness: 0.88, metalness: 0.02 }),
        n,
      );
      const topConeIm = new THREE.InstancedMesh(
        new THREE.ConeGeometry(0.42, 0.72, 7),
        new THREE.MeshStandardMaterial({ color: isSnow ? 0xc8e4f2 : 0x2e7e42, roughness: 0.85, metalness: 0.02 }),
        n,
      );
      trunkIm.castShadow = true;
      lowConeIm.castShadow = true;
      topConeIm.castShadow = true;

      buckets.tree.forEach(([x, y], i) => {
        const s = 0.86 + (((x * 19 + y * 37) % 30) / 100);
        const yaw = ((x * 7 + y * 13) % 10) * 0.6;
        _quat.setFromAxisAngle(_up, yaw);

        _v3a.set(x + 0.5, 0.36 * s, y + 0.5);
        _scale.set(s, s, s);
        _mat4.compose(_v3a, _quat, _scale);
        trunkIm.setMatrixAt(i, _mat4);

        _v3a.set(x + 0.5, 0.98 * s, y + 0.5);
        _mat4.compose(_v3a, _quat, _scale);
        lowConeIm.setMatrixAt(i, _mat4);

        _v3a.set(x + 0.5, 1.46 * s, y + 0.5);
        _mat4.compose(_v3a, _quat, _scale);
        topConeIm.setMatrixAt(i, _mat4);

        const shade = 0.86 + (((x * 11 + y * 5) % 10) / 10) * 0.24;
        _color.setRGB(shade, shade, shade);
        lowConeIm.setColorAt(i, _color);
        _color.setRGB(shade * 1.04, shade * 1.06, shade * 1.02);
        topConeIm.setColorAt(i, _color);
      });
      for (const im of [trunkIm, lowConeIm, topConeIm]) {
        im.instanceMatrix.needsUpdate = true;
        if (im.instanceColor) im.instanceColor.needsUpdate = true;
        im.computeBoundingSphere();
        this.worldGroup.add(im);
      }
    }

    // Fences / Pillars / Counters / Torches
    if (buckets.fence.length > 0) {
      const fIm = new THREE.InstancedMesh(
        new THREE.BoxGeometry(0.95, 0.55, 0.18),
        new THREE.MeshStandardMaterial({ map: this.textures.woodColor, color: 0xffffff, roughness: 0.85 }),
        buckets.fence.length,
      );
      buckets.fence.forEach(([x, y], i) => {
        _v3a.set(x + 0.5, 0.275, y + 0.5);
        _quat.identity();
        _scale.set(1, 1, 1);
        _mat4.compose(_v3a, _quat, _scale);
        fIm.setMatrixAt(i, _mat4);
      });
      fIm.instanceMatrix.needsUpdate = true;
      fIm.computeBoundingSphere();
      this.worldGroup.add(fIm);
    }

    if (buckets.pillar.length > 0) {
      const pIm = new THREE.InstancedMesh(
        new THREE.CylinderGeometry(0.34, 0.4, 1.85, 8),
        new THREE.MeshStandardMaterial({ color: 0x6280a6, roughness: 0.42, metalness: 0.35 }),
        buckets.pillar.length,
      );
      pIm.castShadow = true;
      buckets.pillar.forEach(([x, y], i) => {
        _v3a.set(x + 0.5, 0.925, y + 0.5);
        _quat.identity();
        _scale.set(1, 1, 1);
        _mat4.compose(_v3a, _quat, _scale);
        pIm.setMatrixAt(i, _mat4);
      });
      pIm.instanceMatrix.needsUpdate = true;
      pIm.computeBoundingSphere();
      this.worldGroup.add(pIm);
    }

    if (buckets.counter.length > 0) {
      const cIm = new THREE.InstancedMesh(
        new THREE.BoxGeometry(0.92, 0.65, 0.72),
        new THREE.MeshStandardMaterial({ map: this.textures.woodColor, color: 0xffffff, roughness: 0.76 }),
        buckets.counter.length,
      );
      cIm.castShadow = true;
      buckets.counter.forEach(([x, y], i) => {
        _v3a.set(x + 0.5, 0.325, y + 0.5);
        _quat.identity();
        _scale.set(1, 1, 1);
        _mat4.compose(_v3a, _quat, _scale);
        cIm.setMatrixAt(i, _mat4);
      });
      cIm.instanceMatrix.needsUpdate = true;
      cIm.computeBoundingSphere();
      this.worldGroup.add(cIm);
    }

    if (buckets.torch.length > 0) {
      const flameMat = new THREE.MeshStandardMaterial({
        color: 0xffcc55,
        emissive: 0xff7718,
        emissiveIntensity: 2.0,
        roughness: 0.2,
      });
      const tIm = new THREE.InstancedMesh(new THREE.OctahedronGeometry(0.22, 0), flameMat, buckets.torch.length);
      buckets.torch.forEach(([x, y], i) => {
        _v3a.set(x + 0.5, 1.35, y + 0.5);
        _quat.identity();
        _scale.set(1, 1.3, 1);
        _mat4.compose(_v3a, _quat, _scale);
        tIm.setMatrixAt(i, _mat4);
      });
      tIm.instanceMatrix.needsUpdate = true;
      tIm.computeBoundingSphere();
      this.worldGroup.add(tIm);
    }

    // Build static 3D interactive entities (NPCs, chests, save crystals, shards, standing bosses)
    this.syncStatics3D(statics, new Set(), new Set());
    this.builtMapId = m.id;
    this.camSnap = true;
  }

  private syncStatics3D(statics: MapEntity[], hidden: Set<string>, opened: Set<string>): void {
    const keepIds = new Set<string>();
    for (const e of statics) {
      if (e.type === 'trigger' || e.type === 'door' || e.type === 'sign' || e.type === 'warp' || e.type === 'barrier') {
        continue;
      }
      keepIds.add(e.id);
      let mesh = this.staticMeshes.get(e.id);
      if (!mesh) {
        if (e.type === 'npc') {
          mesh = buildHeroModel3D(e.sprite ?? 'villager', this.textures.contactShadow);
          const dirYaw: Record<string, number> = { down: 0, up: Math.PI, left: -Math.PI / 2, right: Math.PI / 2 };
          mesh.rotation.y = dirYaw[e.dir ?? 'down'] ?? 0;
        } else if (e.type === 'chest') {
          mesh = buildChest3D();
        } else if (e.type === 'save') {
          mesh = buildSaveCrystal3D(this.isSoftwareGl);
        } else if (e.type === 'pickup') {
          mesh = buildSaveCrystal3D(this.isSoftwareGl);
          mesh.scale.setScalar(0.75);
        } else if (e.type === 'boss') {
          mesh = buildEnemyModel3D(e.kind ?? 'kraken', 0, true, this.textures.contactShadow);
        }
        if (mesh) {
          mesh.position.set(e.x + 0.5, 0, e.y + 0.5);
          this.worldGroup.add(mesh);
          this.staticMeshes.set(e.id, mesh);
        }
      }
      if (mesh) {
        mesh.visible = !hidden.has(e.id);
        if (e.type === 'chest') {
          const lid = mesh.getObjectByName('lid');
          if (lid) lid.rotation.x = opened.has(e.id) ? -1.45 : 0;
        }
      }
    }
    for (const [id, mesh] of this.staticMeshes) {
      if (!keepIds.has(id)) {
        this.worldGroup.remove(mesh);
        this.staticMeshes.delete(id);
      }
    }
  }

  private syncActors3D(snap: Snapshot, dt: number, t: number): SnapshotActor | null {
    const seen = new Set<number>();
    let player0: SnapshotActor | null = null;

    for (const a of snap.actors) {
      seen.add(a.id);
      if (a.pid === 0) player0 = a;

      const key = `${a.kind}:${a.sprite}:${a.palette}:${a.flags & 4}`;
      let vis = this.actorVisuals.get(a.id);
      if (!vis || vis.key !== key) {
        if (vis) this.dynamicGroup.remove(vis.group);
        const group =
          a.kind === 0
            ? buildHeroModel3D(a.sprite, this.textures.contactShadow)
            : buildEnemyModel3D(a.sprite, a.palette, Boolean(a.flags & 4), this.textures.contactShadow);
        const baseEmissive = new Map<THREE.MeshStandardMaterial, number>();
        group.traverse((obj) => {
          if (obj instanceof THREE.Mesh && obj.material instanceof THREE.MeshStandardMaterial) {
            baseEmissive.set(obj.material, obj.material.emissiveIntensity);
          }
        });
        this.dynamicGroup.add(group);
        const pos = pixelToWorld3D(a.x, a.y, T);
        vis = { group, key, prevX: pos.x, prevZ: pos.z, walkPhase: 0, baseEmissive };
        this.actorVisuals.set(a.id, vis);
      }

      const dead = Boolean(a.flags & 2);
      vis.group.visible = !dead;
      if (dead) continue;

      const { x, z } = pixelToWorld3D(a.x, a.y, T);
      const dx = x - vis.prevX;
      const dz = z - vis.prevZ;
      const dist = Math.hypot(dx, dz);
      vis.prevX = x;
      vis.prevZ = z;
      vis.walkPhase += dist * 5.2;

      vis.group.position.set(x, 0, z);

      // Facing yaw
      const targetYaw =
        a.dir === 'right' ? Math.PI / 2 : a.dir === 'left' ? -Math.PI / 2 : a.dir === 'up' ? Math.PI : 0;
      const curYaw = vis.group.rotation.y;
      let diff = targetYaw - curYaw;
      while (diff > Math.PI) diff -= Math.PI * 2;
      while (diff < -Math.PI) diff += Math.PI * 2;
      vis.group.rotation.y += diff * (1 - Math.exp(-16 * dt));

      // Gait-synced limb swing + squash/bob
      const rig = vis.group.getObjectByName('bodyRig');
      if (rig) {
        const stride = dist > 0.002 ? Math.sin(vis.walkPhase) * 0.65 : 0;
        const legL = rig.getObjectByName('legL');
        const legR = rig.getObjectByName('legR');
        const armL = rig.getObjectByName('armL');
        const armR = rig.getObjectByName('armR');
        if (legL) legL.rotation.x = stride;
        if (legR) legR.rotation.x = -stride;
        if (armL) armL.rotation.x = -stride * 0.7;
        if (armR) armR.rotation.x = stride * 0.7;

        const isDashing = Boolean(a.flags & 16);
        const bob = a.kind === 1 ? Math.abs(Math.sin(t * 4.5 + a.id)) * 0.08 : Math.abs(stride) * 0.08;
        rig.position.y = bob;
        const baseScale = a.flags & 4 ? 1.85 : 1.0;
        if (isDashing) {
          rig.scale.set(baseScale * 0.86, baseScale * 1.15, baseScale * 1.12);
        } else {
          rig.scale.setScalar(baseScale);
        }
      }

      // White hit-flash emissive highlight
      const hitFlash = Boolean(a.flags & 1);
      for (const [mat, baseI] of vis.baseEmissive) {
        if (hitFlash) {
          mat.emissive.setHex(0xffffff);
          mat.emissiveIntensity = 1.6;
        } else {
          mat.emissiveIntensity = baseI;
          if (baseI === 0) mat.emissive.setHex(0x000000);
        }
      }
    }

    for (const [id, vis] of this.actorVisuals) {
      if (!seen.has(id)) {
        this.dynamicGroup.remove(vis.group);
        this.actorVisuals.delete(id);
      }
    }

    return player0;
  }

  private syncVfx3D(ctrl: GameController, snap: Snapshot, t: number): void {
    // Projectiles
    for (let i = 0; i < this.projPool.length; i++) {
      const m = this.projPool[i];
      const p = snap.proj[i];
      if (!p) {
        m.visible = false;
        continue;
      }
      const { x, z } = pixelToWorld3D(p.x, p.y, T);
      m.visible = true;
      m.position.set(x, 0.58, z);
      m.scale.setScalar(Math.max(0.6, p.r / 4.5));
      const mat = m.material as THREE.MeshStandardMaterial;
      mat.color.setRGB(p.c[0] / 255, p.c[1] / 255, p.c[2] / 255);
      mat.emissive.copy(mat.color);
    }

    // Spell ground zones
    for (let i = 0; i < this.zonePool.length; i++) {
      const m = this.zonePool[i];
      const zObj = snap.zones[i];
      if (!zObj) {
        m.visible = false;
        continue;
      }
      const { x, z } = pixelToWorld3D(zObj.x, zObj.y, T);
      m.visible = true;
      m.position.set(x, 0.04, z);
      const rad = zObj.r / T;
      m.scale.set(rad, 1, rad);
      const mat = m.material as THREE.MeshBasicMaterial;
      mat.color.setRGB(zObj.c[0] / 255, zObj.c[1] / 255, zObj.c[2] / 255);
      mat.opacity = Math.min(0.45, zObj.lifeFrac * 0.6);
    }

    // Expanding rings
    for (let i = 0; i < this.ringPool.length; i++) {
      const m = this.ringPool[i];
      const r = ctrl.view.rings[i];
      if (!r) {
        m.visible = false;
        continue;
      }
      const k = r.t / 0.35;
      const rad = Math.max(0.2, (r.r / T) * (0.3 + 0.7 * k));
      const { x, z } = pixelToWorld3D(r.x, r.y, T);
      m.visible = true;
      m.position.set(x, 0.16, z);
      m.scale.set(rad, 1, rad);
      const mat = m.material as THREE.MeshBasicMaterial;
      mat.color.setRGB(r.c[0] / 255, r.c[1] / 255, r.c[2] / 255);
      mat.opacity = Math.max(0.05, 1 - k);
    }

    // Beams
    for (let i = 0; i < this.beamPool.length; i++) {
      const m = this.beamPool[i];
      const b = ctrl.view.beams[i];
      if (!b) {
        m.visible = false;
        continue;
      }
      const p1 = pixelToWorld3D(b.x1, b.y1, T);
      const p2 = pixelToWorld3D(b.x2, b.y2, T);
      _v3a.set(p1.x, 0.62, p1.z);
      _v3b.set(p2.x, 0.62, p2.z);
      const len = Math.max(0.1, _v3a.distanceTo(_v3b));
      m.visible = true;
      m.position.copy(_v3a).add(_v3b).multiplyScalar(0.5);
      m.lookAt(_v3b);
      const fade = Math.max(0.2, 1 - b.t / 0.22);
      m.scale.set(fade * 1.4, fade * 1.4, len);
      const mat = m.material as THREE.MeshBasicMaterial;
      mat.color.setRGB(b.c[0] / 255, b.c[1] / 255, b.c[2] / 255);
      mat.opacity = fade;
    }

    // Melee slashes
    for (let i = 0; i < this.slashPool.length; i++) {
      const m = this.slashPool[i];
      const s = ctrl.view.slashes[i];
      if (!s) {
        m.visible = false;
        continue;
      }
      const { x, z } = pixelToWorld3D(s.x, s.y, T);
      m.visible = true;
      m.position.set(x, 0.58, z);
      m.rotation.y = Math.atan2(s.fx, s.fy);
      const k = s.t / 0.15;
      m.scale.setScalar(0.85 + k * 0.45);
      (m.material as THREE.MeshBasicMaterial).opacity = Math.max(0.1, 1 - k);
    }

    // Boss charge lane warnings
    for (let i = 0; i < this.warnPool.length; i++) {
      const m = this.warnPool[i];
      const w = ctrl.view.warns[i];
      if (!w) {
        m.visible = false;
        continue;
      }
      const p1 = pixelToWorld3D(w.x1, w.y1, T);
      const p2 = pixelToWorld3D(w.x2, w.y2, T);
      _v3a.set(p1.x, 0.05, p1.z);
      _v3b.set(p2.x, 0.05, p2.z);
      const len = Math.max(0.2, _v3a.distanceTo(_v3b));
      m.visible = true;
      m.position.copy(_v3a).add(_v3b).multiplyScalar(0.5);
      m.rotation.y = Math.atan2(p2.x - p1.x, p2.z - p1.z);
      m.scale.set(w.w / T, 1, len);
      (m.material as THREE.MeshBasicMaterial).opacity = 0.28 + 0.22 * Math.sin(t * 25);
    }

    // Auto-aim reticle
    const hud = ctrl.sim?.hudFor(0);
    if (hud?.aim !== null && hud?.aim !== undefined) {
      const tgt = snap.actors.find((a) => a.id === hud.aim && !(a.flags & 2));
      if (tgt) {
        const { x, z } = pixelToWorld3D(tgt.x, tgt.y, T);
        this.reticleMesh.visible = true;
        this.reticleMesh.position.set(x, 0.06, z);
        this.reticleMesh.rotation.z = t * 2.2;
        const sc = tgt.flags & 4 ? 1.85 : 1.0;
        this.reticleMesh.scale.setScalar(sc * (1 + Math.sin(t * 8) * 0.08));
        (this.reticleMesh.material as THREE.MeshBasicMaterial).color.setHex(
          tgt.kind === 0 && snap.mode !== 'arena' ? 0x5ae88a : 0xff4e50,
        );
      } else {
        this.reticleMesh.visible = false;
      }
    } else {
      this.reticleMesh.visible = false;
    }

    // Sync active 3D particle bursts from View's rings/pops/projectiles
    let pCount = 0;
    const viewAny = ctrl.view as unknown as {
      parts?: { active: boolean; x: number; y: number; c: [number, number, number]; t: number; life: number }[];
    };
    const parts = viewAny.parts;
    if (Array.isArray(parts)) {
      for (let i = 0; i < parts.length && pCount < 256; i++) {
        const p = parts[i];
        if (!p.active) continue;
        const { x, z } = pixelToWorld3D(p.x, p.y, T);
        const lifeFrac = 1 - p.t / Math.max(0.05, p.life);
        _v3a.set(x, 0.4 + Math.sin(lifeFrac * Math.PI) * 0.75, z);
        _quat.identity();
        _scale.setScalar(Math.max(0.2, lifeFrac));
        _mat4.compose(_v3a, _quat, _scale);
        this.particleMesh.setMatrixAt(pCount, _mat4);
        _color.setRGB(p.c[0] / 255, p.c[1] / 255, p.c[2] / 255);
        this.particleMesh.setColorAt(pCount, _color);
        pCount++;
      }
    }
    this.particleMesh.count = pCount;
    if (pCount > 0) {
      this.particleMesh.instanceMatrix.needsUpdate = true;
      if (this.particleMesh.instanceColor) this.particleMesh.instanceColor.needsUpdate = true;
    }
  }

  // ---------------------------------------------------------------- Frame Render
  render(ctrl: GameController, dt: number): void {
    if (this.disposed) return;
    const t = ctrl.bgTime;

    const isTitleStage =
      ctrl.screen === 'title' ||
      ctrl.screen === 'prologue' ||
      ctrl.screen === 'arena_setup' ||
      ctrl.screen === 'ending' ||
      ctrl.screen === 'gameover';

    this.titleGroup.visible = isTitleStage;
    this.worldGroup.visible = !isTitleStage;
    this.dynamicGroup.visible = !isTitleStage;
    this.vfxGroup.visible = !isTitleStage;

    if (isTitleStage) {
      this.scene.background = new THREE.Color(ctrl.screen === 'gameover' ? 0x16070c : 0x091326);
      this.scene.fog = new THREE.FogExp2(ctrl.screen === 'gameover' ? 0x16070c : 0x091326, 0.025);
      this.sunLight.color.setHex(ctrl.screen === 'gameover' ? 0xd94c5c : 0xffdf9e);
      this.sunLight.intensity = ctrl.screen === 'gameover' ? 1.1 : 1.85;
      this.sunLight.position.set(6, 12, 8);
      this.sunLight.target.position.set(0, 1.2, 0);
      this.hemiLight.color.setHex(0x64b4ff);
      this.hemiLight.groundColor.setHex(0x0c213a);
      this.hemiLight.intensity = 0.9;
      this.heroTorch.position.set(0, 2.2, 1.8);
      this.heroTorch.color.setHex(0x66d8ff);
      this.heroTorch.intensity = 2.6;

      this.titleSeaUniforms.uTime.value = t;

      const crownRoot = this.titleGroup.getObjectByName('titleCrownRoot');
      if (crownRoot) {
        const asm = crownRoot.getObjectByName('crownAssembly');
        if (asm) {
          asm.position.y = 1.28 + Math.sin(t * 1.6) * 0.14;
          asm.rotation.y = t * 0.42;
        }
        const core = crownRoot.getObjectByName('crownCore');
        if (core) {
          core.rotation.y = -t * 1.15;
          core.rotation.x = Math.sin(t * 1.4) * 0.18;
        }
      }

      // Update floating tide ember particles
      for (let i = 0; i < this.titleEmberSeeds.length; i++) {
        const s = this.titleEmberSeeds[i];
        const y = ((s.y + t * s.spd * 0.35) % 4.8) + 0.15;
        _v3a.set(s.x + Math.sin(t * 0.9 + s.ph) * 0.25, y, s.z + Math.cos(t * 0.8 + s.ph) * 0.25);
        _quat.setFromAxisAngle(_up, t + s.ph);
        _scale.setScalar(0.75 + 0.35 * Math.sin(t * 2.5 + s.ph));
        _mat4.compose(_v3a, _quat, _scale);
        this.titleEmbers.setMatrixAt(i, _mat4);
      }
      this.titleEmbers.instanceMatrix.needsUpdate = true;

      // Smooth gentle orbit framing the full Sunken Crown cleanly above the lower title lockup
      const orbitAng = Math.sin(t * 0.22) * 0.48;
      _v3a.set(Math.sin(orbitAng) * 10.6, 4.15 + Math.sin(t * 0.35) * 0.24, Math.cos(orbitAng) * 10.6);
      this.camera.position.lerp(_v3a, 1 - Math.exp(-3.5 * dt));
      this.camera.lookAt(0, 0.72, 0);

      this.renderer.render(this.scene, this.camera);
      return;
    }

    // Active 3D RPG Gameplay
    if (!ctrl.sim || !ctrl.map) return;
    const snap = ctrl.sim.snapshot();
    if (snap.map && this.builtMapId !== snap.map) {
      this.buildMap3D(getMap(snap.map), ctrl.sim.statics);
    }

    const hiddenSet = new Set(snap.hidden);
    this.syncStatics3D(ctrl.sim.statics, hiddenSet, ctrl.state.opened);

    // Animate spinning save crystals & shards
    for (const mesh of this.staticMeshes.values()) {
      const crys = mesh.getObjectByName('spinCrystal');
      if (crys) {
        crys.rotation.y = t * 1.4;
        crys.position.y = 0.86 + Math.sin(t * 2.8) * 0.08;
      }
      const ring = mesh.getObjectByName('spinRing');
      if (ring) {
        ring.rotation.x = t * 1.1;
        ring.rotation.y = t * 1.7;
      }
    }

    const p0 = this.syncActors3D(snap, dt, t);
    this.syncVfx3D(ctrl, snap, t);

    // Damped 3rd-person RPG camera follow + trauma shake
    const focusX = p0 ? p0.x / T : ctrl.map.grid[0].length / 2;
    const focusZ = p0 ? p0.y / T : ctrl.map.grid.length / 2;

    const presets: [number, number][] = [
      [10.2, 9.2], // Classic angled RPG
      [6.4, 7.6], // Dramatic hero close
      [15.2, 10.6], // High tactical
    ];
    const [camH, camBack] = presets[this.cameraAngleIdx] ?? presets[0];

    _v3b.set(focusX, 0.55, focusZ);
    _v3c.set(focusX, camH, focusZ + camBack);

    if (this.camSnap) {
      this.camPos.copy(_v3c);
      this.camTarget.copy(_v3b);
      this.camSnap = false;
    } else {
      const k = 1 - Math.exp(-8.5 * dt);
      this.camPos.lerp(_v3c, k);
      this.camTarget.lerp(_v3b, k);
    }

    // Trauma camera shake on heavy hits / quakes
    const trauma = Math.min(1, ctrl.shake + ctrl.view.hurtT * 1.6);
    const shakeMag = trauma * trauma * 0.45;
    const sx = shakeMag > 0.001 ? (Math.random() - 0.5) * shakeMag : 0;
    const sy = shakeMag > 0.001 ? (Math.random() - 0.5) * shakeMag : 0;

    this.camera.position.set(this.camPos.x + sx, this.camPos.y + sy, this.camPos.z);
    this.camera.lookAt(this.camTarget);

    // Move sun shadow frustum & hero torch to follow active hero
    this.sunLight.position.set(focusX + 12, 22, focusZ + 10);
    this.sunLight.target.position.set(focusX, 0, focusZ);
    this.sunLight.target.updateMatrixWorld();

    const isDark = ctrl.map.bg === 'cave' || ctrl.map.bg === 'ember' || ctrl.map.bg === 'keep';
    this.heroTorch.position.set(focusX, 2.2, focusZ + 0.5);
    this.heroTorch.color.setHex(ctrl.map.bg === 'keep' ? 0x62d2ff : 0xffb866);
    this.heroTorch.intensity = isDark ? 3.8 + Math.sin(t * 14) * 0.35 : 0.6;

    this.renderer.render(this.scene, this.camera);
  }

  dispose(): void {
    if (this.disposed) return;
    this.disposed = true;
    this.resizeObserver.disconnect();
    this.renderer.domElement.removeEventListener('webglcontextlost', this.onContextLostBound);
    this.renderer.domElement.removeEventListener('webglcontextrestored', this.onContextRestoredBound);
    this.textures.dispose();
    this.scene.traverse((obj) => {
      if (obj instanceof THREE.Mesh) {
        obj.geometry?.dispose();
        if (Array.isArray(obj.material)) obj.material.forEach((m) => m.dispose());
        else obj.material?.dispose();
      }
    });
    this.renderer.dispose();
    if (this.renderer.domElement.parentNode === this.container) {
      this.container.removeChild(this.renderer.domElement);
    }
  }
}
