/** Procedural PBR CanvasTextures & composite 3-12 part 3D models for Shards of the Sunken Crown. */
import * as THREE from 'three';

export interface ProceduralTexturePack {
  grassColor: THREE.CanvasTexture;
  sandColor: THREE.CanvasTexture;
  stoneColor: THREE.CanvasTexture;
  woodColor: THREE.CanvasTexture;
  iceColor: THREE.CanvasTexture;
  brickColor: THREE.CanvasTexture;
  bumpNoise: THREE.CanvasTexture;
  contactShadow: THREE.CanvasTexture;
  dispose: () => void;
}

function makeCanvasTexture(
  size: number,
  draw: (ctx: CanvasRenderingContext2D, s: number) => void,
  opts: { isColor?: boolean; maxAniso?: number; repeat?: number } = {},
): THREE.CanvasTexture {
  const c = document.createElement('canvas');
  c.width = size;
  c.height = size;
  const ctx = c.getContext('2d')!;
  draw(ctx, size);
  const tex = new THREE.CanvasTexture(c);
  if (opts.isColor) {
    tex.colorSpace = THREE.SRGBColorSpace;
  }
  tex.wrapS = THREE.RepeatWrapping;
  tex.wrapT = THREE.RepeatWrapping;
  if (opts.repeat && opts.repeat > 1) {
    tex.repeat.set(opts.repeat, opts.repeat);
  }
  if (opts.maxAniso) {
    tex.anisotropy = opts.maxAniso;
  }
  tex.needsUpdate = true;
  return tex;
}

function seededNoise(x: number, y: number, seed: number): number {
  const n = Math.sin(x * 127.1 + y * 311.7 + seed * 74.7) * 43758.5453;
  return n - Math.floor(n);
}

export function createProceduralTextures(maxAniso: number): ProceduralTexturePack {
  const grassColor = makeCanvasTexture(
    128,
    (ctx, s) => {
      ctx.fillStyle = '#3b7440';
      ctx.fillRect(0, 0, s, s);
      for (let i = 0; i < 480; i++) {
        const x = seededNoise(i, 1, 1) * s;
        const y = seededNoise(i, 2, 1) * s;
        const v = seededNoise(i, 3, 1);
        ctx.fillStyle = v > 0.65 ? '#4c8e4d' : v > 0.3 ? '#326638' : '#29542f';
        ctx.fillRect(x, y, 2 + v * 3, 5 + v * 4);
      }
      // Subtle clover specks
      for (let i = 0; i < 24; i++) {
        const x = seededNoise(i, 4, 2) * s;
        const y = seededNoise(i, 5, 2) * s;
        ctx.fillStyle = i % 3 === 0 ? '#a9d678' : '#5aa655';
        ctx.fillRect(x, y, 2, 2);
      }
    },
    { isColor: true, maxAniso },
  );

  const sandColor = makeCanvasTexture(
    128,
    (ctx, s) => {
      ctx.fillStyle = '#d8be84';
      ctx.fillRect(0, 0, s, s);
      for (let y = 0; y < s; y += 6) {
        ctx.fillStyle = 'rgba(180,145,86,0.22)';
        ctx.fillRect(0, y + Math.sin(y * 0.4) * 2, s, 2);
      }
      for (let i = 0; i < 500; i++) {
        const x = seededNoise(i, 1, 3) * s;
        const y = seededNoise(i, 2, 3) * s;
        ctx.fillStyle = seededNoise(i, 3, 3) > 0.5 ? '#e7d29d' : '#c0a268';
        ctx.fillRect(x, y, 2, 2);
      }
    },
    { isColor: true, maxAniso },
  );

  const stoneColor = makeCanvasTexture(
    128,
    (ctx, s) => {
      ctx.fillStyle = '#52596b';
      ctx.fillRect(0, 0, s, s);
      const rows = 4;
      const rh = s / rows;
      for (let r = 0; r < rows; r++) {
        const offset = (r % 2) * 20;
        for (let c = -1; c < 4; c++) {
          const x = c * 40 + offset;
          const y = r * rh;
          const v = seededNoise(c + 5, r + 3, 9);
          const shade = Math.round(76 + v * 28);
          ctx.fillStyle = `rgb(${shade},${shade + 5},${shade + 15})`;
          ctx.fillRect(x + 2, y + 2, 36, rh - 4);
          ctx.fillStyle = 'rgba(255,255,255,0.08)';
          ctx.fillRect(x + 2, y + 2, 36, 2);
        }
      }
    },
    { isColor: true, maxAniso },
  );

  const woodColor = makeCanvasTexture(
    128,
    (ctx, s) => {
      ctx.fillStyle = '#7b5231';
      ctx.fillRect(0, 0, s, s);
      for (let row = 0; row < 8; row++) {
        const y = row * 16;
        const v = seededNoise(row, 1, 14);
        ctx.fillStyle = v > 0.5 ? '#875b37' : '#6f482b';
        ctx.fillRect(0, y + 1, s, 14);
        ctx.fillStyle = '#472c18';
        ctx.fillRect(0, y, s, 1);
        for (let k = 0; k < 24; k++) {
          const gx = seededNoise(row, k, 15) * s;
          ctx.fillStyle = 'rgba(45,25,12,0.16)';
          ctx.fillRect(gx, y + 3 + (k % 9), 18, 1);
        }
      }
    },
    { isColor: true, maxAniso },
  );

  const iceColor = makeCanvasTexture(
    128,
    (ctx, s) => {
      const grad = ctx.createLinearGradient(0, 0, s, s);
      grad.addColorStop(0, '#a8dbf2');
      grad.addColorStop(0.5, '#c6ecfb');
      grad.addColorStop(1, '#92cce8');
      ctx.fillStyle = grad;
      ctx.fillRect(0, 0, s, s);
      ctx.strokeStyle = 'rgba(255,255,255,0.45)';
      ctx.lineWidth = 1.5;
      for (let i = 0; i < 8; i++) {
        const x1 = seededNoise(i, 1, 21) * s;
        const y1 = seededNoise(i, 2, 21) * s;
        ctx.beginPath();
        ctx.moveTo(x1, y1);
        ctx.lineTo(x1 + 26, y1 + 14);
        ctx.stroke();
      }
    },
    { isColor: true, maxAniso },
  );

  const brickColor = makeCanvasTexture(
    128,
    (ctx, s) => {
      ctx.fillStyle = '#383d52';
      ctx.fillRect(0, 0, s, s);
      for (let r = 0; r < 6; r++) {
        const y = r * (s / 6);
        const off = (r % 2) * 16;
        for (let c = -1; c < 5; c++) {
          const x = c * 32 + off;
          const v = seededNoise(c + 4, r, 31);
          const g = Math.round(70 + v * 26);
          ctx.fillStyle = `rgb(${g},${g + 4},${g + 16})`;
          ctx.fillRect(x + 2, y + 2, 28, s / 6 - 4);
        }
      }
    },
    { isColor: true, maxAniso },
  );

  const bumpNoise = makeCanvasTexture(
    128,
    (ctx, s) => {
      ctx.fillStyle = '#808080';
      ctx.fillRect(0, 0, s, s);
      for (let i = 0; i < 1200; i++) {
        const x = seededNoise(i, 1, 41) * s;
        const y = seededNoise(i, 2, 41) * s;
        const v = Math.round(90 + seededNoise(i, 3, 41) * 75);
        ctx.fillStyle = `rgb(${v},${v},${v})`;
        ctx.fillRect(x, y, 3, 3);
      }
    },
    { isColor: false, maxAniso },
  );

  const contactShadow = makeCanvasTexture(
    64,
    (ctx, s) => {
      const grad = ctx.createRadialGradient(s / 2, s / 2, 2, s / 2, s / 2, s / 2);
      grad.addColorStop(0, 'rgba(0,0,0,0.62)');
      grad.addColorStop(0.55, 'rgba(0,0,0,0.32)');
      grad.addColorStop(1, 'rgba(0,0,0,0)');
      ctx.fillStyle = grad;
      ctx.fillRect(0, 0, s, s);
    },
    { isColor: false },
  );

  return {
    grassColor,
    sandColor,
    stoneColor,
    woodColor,
    iceColor,
    brickColor,
    bumpNoise,
    contactShadow,
    dispose: () => {
      grassColor.dispose();
      sandColor.dispose();
      stoneColor.dispose();
      woodColor.dispose();
      iceColor.dispose();
      brickColor.dispose();
      bumpNoise.dispose();
      contactShadow.dispose();
    },
  };
}

// ---------------------------------------------------------------- Hero & NPC Palette Table
interface CharacterStyle {
  tunic: number;
  cloak: number;
  hair: number;
  skin: number;
  trim: number;
  weapon?: 'sword' | 'staff' | 'hammer' | 'none';
}

const CHAR_STYLES: Record<string, CharacterStyle> = {
  hero: { tunic: 0x2654b8, cloak: 0xa62639, hair: 0x5c361c, skin: 0xf4c8a2, trim: 0xf2c95c, weapon: 'sword' },
  kael: { tunic: 0x2654b8, cloak: 0xa62639, hair: 0x5c361c, skin: 0xf4c8a2, trim: 0xf2c95c, weapon: 'sword' },
  mage: { tunic: 0x6b32a8, cloak: 0x3f1b6e, hair: 0xa254d8, skin: 0xf6cfb4, trim: 0x6ce0ff, weapon: 'staff' },
  lyra: { tunic: 0x6b32a8, cloak: 0x3f1b6e, hair: 0xe6c15c, skin: 0xf6cfb4, trim: 0x6ce0ff, weapon: 'staff' },
  cleric: { tunic: 0xdce4ee, cloak: 0x2f6c56, hair: 0xe8e4d8, skin: 0xe8ba95, trim: 0xf2c95c, weapon: 'hammer' },
  brom: { tunic: 0xdce4ee, cloak: 0x2f6c56, hair: 0x6e4425, skin: 0xe8ba95, trim: 0xf2c95c, weapon: 'hammer' },
  mother: { tunic: 0xb83c48, cloak: 0x822832, hair: 0xd9a760, skin: 0xf2c6a0, trim: 0xead7b0 },
  elder: { tunic: 0x6b4f3a, cloak: 0x2d5e48, hair: 0xe8ecf4, skin: 0xe4b898, trim: 0xe8c468, weapon: 'staff' },
  merchant: { tunic: 0x247858, cloak: 0x18523b, hair: 0x3a2618, skin: 0xe9be96, trim: 0xf2cf62 },
  shop: { tunic: 0x247858, cloak: 0x18523b, hair: 0x3a2618, skin: 0xe9be96, trim: 0xf2cf62 },
  sailor: { tunic: 0x2a669c, cloak: 0x194066, hair: 0x422a16, skin: 0xe0ac82, trim: 0xe8e4d4 },
  guard: { tunic: 0x7e88a0, cloak: 0x9e2c38, hair: 0x342820, skin: 0xedc098, trim: 0xe6c468, weapon: 'sword' },
  villager: { tunic: 0x3b844e, cloak: 0x2a5c38, hair: 0x4b311d, skin: 0xefc29c, trim: 0xd8be8c },
  villager2: { tunic: 0xb84038, cloak: 0x7d2926, hair: 0xd8a246, skin: 0xf5ccaa, trim: 0xf0e4d2 },
  villager3: { tunic: 0xc89a32, cloak: 0x7e5a20, hair: 0x26201c, skin: 0xd89f72, trim: 0xf0d68a },
  mage_npc: { tunic: 0x3a488c, cloak: 0x242e60, hair: 0xb2c0d8, skin: 0xf0c8a8, trim: 0x82d8ff, weapon: 'staff' },
  smith: { tunic: 0x52423a, cloak: 0x362822, hair: 0x221b18, skin: 0xd8a27c, trim: 0xd67c3a, weapon: 'hammer' },
};

// Shared shadow geometry
const SHADOW_GEO = new THREE.CircleGeometry(0.46, 16);
SHADOW_GEO.rotateX(-Math.PI / 2);

/**
 * Composite 11-part procedural 3D Sunken Crown centerpiece on a carved coral-stone shrine plinth.
 * Uses LatheGeometry (gold band & pedestal), ExtrudeGeometry (beveled crown prongs), and MeshPhysicalMaterial jewels.
 */
export function buildSunkenCrown3D(isSoftwareGl: boolean, bumpMap: THREE.CanvasTexture): THREE.Group {
  const root = new THREE.Group();

  // 1. Sculpted stone shrine pedestal (LatheGeometry, matte weathered stone roughness 0.85)
  const plinthPts = [
    new THREE.Vector2(0.0, 0.0),
    new THREE.Vector2(1.45, 0.0),
    new THREE.Vector2(1.38, 0.16),
    new THREE.Vector2(1.12, 0.24),
    new THREE.Vector2(0.96, 0.42),
    new THREE.Vector2(1.15, 0.58),
    new THREE.Vector2(1.08, 0.7),
    new THREE.Vector2(0.0, 0.7),
  ];
  const plinthGeo = new THREE.LatheGeometry(plinthPts, 24);
  const plinthMat = new THREE.MeshStandardMaterial({
    color: 0x24344c,
    roughness: 0.86,
    metalness: 0.08,
    bumpMap,
    bumpScale: 0.04,
  });
  const plinth = new THREE.Mesh(plinthGeo, plinthMat);
  plinth.receiveShadow = true;
  plinth.castShadow = true;
  root.add(plinth);

  // 2. Glowing inlaid tide-rune ring around pedestal top
  const runeRing = new THREE.Mesh(
    new THREE.TorusGeometry(0.92, 0.035, 10, 36),
    new THREE.MeshStandardMaterial({
      color: 0x56d8ff,
      emissive: 0x2698d8,
      emissiveIntensity: 1.6,
      roughness: 0.2,
      metalness: 0.4,
    }),
  );
  runeRing.rotation.x = Math.PI / 2;
  runeRing.position.y = 0.71;
  root.add(runeRing);

  // Crown floating assembly (animated bob + rotation)
  const crownGroup = new THREE.Group();
  crownGroup.name = 'crownAssembly';
  crownGroup.position.y = 1.25;

  // 3. Hammered anisotropic brushed gold crown band (LatheGeometry, metalness 0.94, roughness 0.18)
  const bandPts = [
    new THREE.Vector2(0.68, 0.0),
    new THREE.Vector2(0.76, 0.04),
    new THREE.Vector2(0.8, 0.16),
    new THREE.Vector2(0.84, 0.34),
    new THREE.Vector2(0.76, 0.36),
    new THREE.Vector2(0.71, 0.18),
    new THREE.Vector2(0.66, 0.04),
  ];
  const goldMat = new THREE.MeshPhysicalMaterial({
    color: 0xf4c54c,
    metalness: 0.94,
    roughness: 0.18,
    clearcoat: 0.4,
    clearcoatRoughness: 0.2,
    bumpMap,
    bumpScale: 0.015,
  });
  const bandMesh = new THREE.Mesh(new THREE.LatheGeometry(bandPts, 32), goldMat);
  bandMesh.castShadow = true;
  crownGroup.add(bandMesh);

  // 4. Engraved lower rim beading
  const lowerBead = new THREE.Mesh(new THREE.TorusGeometry(0.74, 0.035, 10, 32), goldMat);
  lowerBead.rotation.x = Math.PI / 2;
  lowerBead.position.y = 0.05;
  crownGroup.add(lowerBead);

  // 5-9. Five beveled crown spires (ExtrudeGeometry with bevels)
  const prongShape = new THREE.Shape();
  prongShape.moveTo(-0.22, 0);
  prongShape.lineTo(-0.14, 0.42);
  prongShape.lineTo(0, 0.78);
  prongShape.lineTo(0.14, 0.42);
  prongShape.lineTo(0.22, 0);
  prongShape.closePath();

  const prongGeo = new THREE.ExtrudeGeometry(prongShape, {
    depth: 0.07,
    bevelEnabled: true,
    bevelThickness: 0.025,
    bevelSize: 0.025,
    bevelSegments: 2,
  });
  prongGeo.center();

  const tipOrbGeo = new THREE.SphereGeometry(0.065, 12, 12);
  const tipOrbMat = new THREE.MeshStandardMaterial({
    color: 0xfff0b2,
    emissive: 0xffc84a,
    emissiveIntensity: 0.7,
    metalness: 0.6,
    roughness: 0.15,
  });

  for (let i = 0; i < 5; i++) {
    const ang = (i / 5) * Math.PI * 2;
    const isFront = i === 0;
    const spire = new THREE.Group();
    const m = new THREE.Mesh(prongGeo, goldMat);
    m.scale.set(isFront ? 1.18 : 0.96, isFront ? 1.24 : 0.98, 1);
    m.castShadow = true;
    spire.add(m);

    const orb = new THREE.Mesh(tipOrbGeo, tipOrbMat);
    orb.position.y = isFront ? 0.54 : 0.44;
    spire.add(orb);

    const r = 0.79;
    spire.position.set(Math.sin(ang) * r, 0.62, Math.cos(ang) * r);
    spire.rotation.y = ang;
    spire.rotation.x = -0.14;
    crownGroup.add(spire);
  }

  // 10. Three faceted jewels around the front arc (ruby, ocean sapphire, sea emerald)
  const jewelSpecs: { ang: number; color: number; emissive: number }[] = [
    { ang: 0, color: 0x44d0ff, emissive: 0x1680c8 },
    { ang: 0.9, color: 0xe83b58, emissive: 0x8a1026 },
    { ang: -0.9, color: 0x3ed684, emissive: 0x147a44 },
  ];
  const jewelGeo = new THREE.OctahedronGeometry(0.11, 0);
  const bezelGeo = new THREE.TorusGeometry(0.125, 0.025, 8, 16);
  for (const j of jewelSpecs) {
    const jMat = new THREE.MeshPhysicalMaterial({
      color: j.color,
      emissive: j.emissive,
      emissiveIntensity: 0.75,
      roughness: 0.08,
      metalness: 0.05,
      clearcoat: 1.0,
      transmission: isSoftwareGl ? 0 : 0.65,
      ior: 1.8,
      thickness: 0.5,
      transparent: isSoftwareGl,
      opacity: isSoftwareGl ? 0.92 : 1.0,
    });
    const jGroup = new THREE.Group();
    const gem = new THREE.Mesh(jewelGeo, jMat);
    gem.scale.set(0.9, 1.15, 0.65);
    jGroup.add(gem);
    const bezel = new THREE.Mesh(bezelGeo, goldMat);
    jGroup.add(bezel);
    jGroup.position.set(Math.sin(j.ang) * 0.84, 0.2, Math.cos(j.ang) * 0.84);
    jGroup.rotation.y = j.ang;
    crownGroup.add(jGroup);
  }

  // 11. Abyssal cracked core shard floating inside the shattered crown
  const coreShard = new THREE.Mesh(
    new THREE.OctahedronGeometry(0.32, 0),
    new THREE.MeshStandardMaterial({
      color: 0x76e8ff,
      emissive: 0x2cb4f2,
      emissiveIntensity: 1.85,
      roughness: 0.12,
      metalness: 0.25,
    }),
  );
  coreShard.name = 'crownCore';
  coreShard.scale.set(0.72, 1.45, 0.72);
  coreShard.position.y = 0.56;
  crownGroup.add(coreShard);

  root.add(crownGroup);
  return root;
}

/**
 * Composite 9-part articulated 3D hero/NPC model grounded at y = 0.
 */
export function buildHeroModel3D(spriteId: string, contactShadowTex: THREE.CanvasTexture): THREE.Group {
  const style = CHAR_STYLES[spriteId] ?? CHAR_STYLES.villager;
  const root = new THREE.Group();

  // Contact shadow disc
  const shadow = new THREE.Mesh(
    SHADOW_GEO,
    new THREE.MeshBasicMaterial({ map: contactShadowTex, transparent: true, depthWrite: false, opacity: 0.55 }),
  );
  shadow.position.y = 0.015;
  root.add(shadow);

  const bodyRig = new THREE.Group();
  bodyRig.name = 'bodyRig';

  const tunicMat = new THREE.MeshStandardMaterial({ color: style.tunic, roughness: 0.78, metalness: 0.08 });
  const cloakMat = new THREE.MeshStandardMaterial({ color: style.cloak, roughness: 0.85, metalness: 0.04 });
  const trimMat = new THREE.MeshStandardMaterial({ color: style.trim, roughness: 0.28, metalness: 0.82 });
  const skinMat = new THREE.MeshStandardMaterial({ color: style.skin, roughness: 0.65, metalness: 0.0 });
  const hairMat = new THREE.MeshStandardMaterial({ color: style.hair, roughness: 0.82, metalness: 0.05 });
  const bootMat = new THREE.MeshStandardMaterial({ color: 0x2b221e, roughness: 0.72, metalness: 0.1 });

  // 1 & 2. Articulated Left & Right Legs (pivoted at hip y = 0.34)
  const legGeo = new THREE.BoxGeometry(0.16, 0.34, 0.18);
  const legL = new THREE.Group();
  legL.name = 'legL';
  legL.position.set(-0.12, 0.34, 0);
  const legLMesh = new THREE.Mesh(legGeo, bootMat);
  legLMesh.position.y = -0.17;
  legLMesh.castShadow = true;
  legL.add(legLMesh);
  bodyRig.add(legL);

  const legR = new THREE.Group();
  legR.name = 'legR';
  legR.position.set(0.12, 0.34, 0);
  const legRMesh = new THREE.Mesh(legGeo, bootMat);
  legRMesh.position.y = -0.17;
  legRMesh.castShadow = true;
  legR.add(legRMesh);
  bodyRig.add(legR);

  // 3. Armored/cloth torso
  const torso = new THREE.Mesh(new THREE.BoxGeometry(0.46, 0.48, 0.28), tunicMat);
  torso.position.y = 0.56;
  torso.castShadow = true;
  bodyRig.add(torso);

  // 4. Belt buckle + metallic trim
  const belt = new THREE.Mesh(new THREE.BoxGeometry(0.49, 0.09, 0.31), trimMat);
  belt.position.y = 0.37;
  bodyRig.add(belt);

  // 5. Flowing cape / shoulder mantle
  const cape = new THREE.Mesh(new THREE.BoxGeometry(0.42, 0.48, 0.08), cloakMat);
  cape.position.set(0, 0.54, -0.17);
  cape.rotation.x = 0.14;
  cape.castShadow = true;
  bodyRig.add(cape);

  // 6. Sculpted Head + Hair Crown + Eyes
  const headGroup = new THREE.Group();
  headGroup.position.set(0, 0.97, 0);
  const head = new THREE.Mesh(new THREE.BoxGeometry(0.36, 0.34, 0.34), skinMat);
  head.castShadow = true;
  headGroup.add(head);

  const hairTop = new THREE.Mesh(new THREE.BoxGeometry(0.4, 0.14, 0.38), hairMat);
  hairTop.position.y = 0.14;
  headGroup.add(hairTop);

  const hairBack = new THREE.Mesh(new THREE.BoxGeometry(0.38, 0.24, 0.12), hairMat);
  hairBack.position.set(0, 0.02, -0.15);
  headGroup.add(hairBack);

  const eyeMat = new THREE.MeshBasicMaterial({ color: 0x161a24 });
  const eyeGeo = new THREE.BoxGeometry(0.05, 0.06, 0.02);
  const eyeL = new THREE.Mesh(eyeGeo, eyeMat);
  eyeL.position.set(-0.08, 0.0, 0.175);
  const eyeR = new THREE.Mesh(eyeGeo, eyeMat);
  eyeR.position.set(0.08, 0.0, 0.175);
  headGroup.add(eyeL, eyeR);
  bodyRig.add(headGroup);

  // 7 & 8. Articulated Arms + Class Weapon (9)
  const armGeo = new THREE.BoxGeometry(0.14, 0.36, 0.16);
  const armL = new THREE.Group();
  armL.name = 'armL';
  armL.position.set(-0.3, 0.72, 0);
  const armLMesh = new THREE.Mesh(armGeo, tunicMat);
  armLMesh.position.y = -0.14;
  armLMesh.castShadow = true;
  armL.add(armLMesh);
  bodyRig.add(armL);

  const armR = new THREE.Group();
  armR.name = 'armR';
  armR.position.set(0.3, 0.72, 0);
  const armRMesh = new THREE.Mesh(armGeo, tunicMat);
  armRMesh.position.y = -0.14;
  armRMesh.castShadow = true;
  armR.add(armRMesh);

  if (style.weapon === 'sword') {
    const blade = new THREE.Mesh(
      new THREE.BoxGeometry(0.07, 0.62, 0.03),
      new THREE.MeshStandardMaterial({ color: 0xdce6f2, metalness: 0.9, roughness: 0.18 }),
    );
    blade.position.set(0, -0.26, 0.32);
    blade.rotation.x = Math.PI * 0.42;
    const guard = new THREE.Mesh(new THREE.BoxGeometry(0.22, 0.05, 0.06), trimMat);
    guard.position.set(0, -0.26, 0.1);
    armR.add(blade, guard);
  } else if (style.weapon === 'staff') {
    const shaft = new THREE.Mesh(
      new THREE.CylinderGeometry(0.03, 0.035, 0.95, 8),
      new THREE.MeshStandardMaterial({ color: 0x624228, roughness: 0.75 }),
    );
    shaft.position.set(0, -0.1, 0.22);
    shaft.rotation.x = 0.22;
    const orb = new THREE.Mesh(
      new THREE.OctahedronGeometry(0.11, 0),
      new THREE.MeshStandardMaterial({
        color: 0x6ee2ff,
        emissive: 0x2698e8,
        emissiveIntensity: 1.4,
        roughness: 0.12,
      }),
    );
    orb.position.set(0, 0.38, 0.32);
    armR.add(shaft, orb);
  } else if (style.weapon === 'hammer') {
    const handle = new THREE.Mesh(
      new THREE.CylinderGeometry(0.035, 0.035, 0.66, 8),
      new THREE.MeshStandardMaterial({ color: 0x5c3c22, roughness: 0.75 }),
    );
    handle.position.set(0, -0.22, 0.22);
    handle.rotation.x = Math.PI * 0.36;
    const headHammer = new THREE.Mesh(new THREE.BoxGeometry(0.24, 0.18, 0.18), trimMat);
    headHammer.position.set(0, -0.14, 0.44);
    armR.add(handle, headHammer);
  }
  bodyRig.add(armR);

  root.add(bodyRig);
  return root;
}

const ENEMY_PALETTES = [0x42b86a, 0xd85a4a, 0x5288e0, 0x9c56d8, 0xd8a63c];

/**
 * Composite 5-11 part 3D enemy & boss models with distinct silhouettes per archetype.
 */
export function buildEnemyModel3D(
  kind: string,
  paletteIdx: number,
  isBoss: boolean,
  contactShadowTex: THREE.CanvasTexture,
): THREE.Group {
  const root = new THREE.Group();
  const scale = isBoss ? 1.85 : 1.0;

  const shadow = new THREE.Mesh(
    SHADOW_GEO,
    new THREE.MeshBasicMaterial({ map: contactShadowTex, transparent: true, depthWrite: false, opacity: 0.58 }),
  );
  shadow.scale.setScalar(isBoss ? 2.2 : 1.15);
  shadow.position.y = 0.015;
  root.add(shadow);

  const rig = new THREE.Group();
  rig.name = 'bodyRig';
  rig.scale.setScalar(scale);

  const accentColor = ENEMY_PALETTES[Math.abs(paletteIdx) % ENEMY_PALETTES.length];
  const eyeMat = new THREE.MeshStandardMaterial({
    color: 0xffee66,
    emissive: 0xff8822,
    emissiveIntensity: 1.5,
    roughness: 0.2,
  });

  if (kind.includes('kraken') || kind.includes('drowned') || kind.includes('king')) {
    // Abyssal Boss: towering mantle + curved tentacles + glowing tri-eyes + jagged crown
    const bodyMat = new THREE.MeshStandardMaterial({ color: 0x1d4a5c, roughness: 0.38, metalness: 0.22 });
    const trimMat = new THREE.MeshStandardMaterial({ color: 0xe6be56, roughness: 0.24, metalness: 0.88 });
    const dome = new THREE.Mesh(new THREE.SphereGeometry(0.55, 16, 12), bodyMat);
    dome.scale.set(1.0, 1.25, 0.92);
    dome.position.y = 0.88;
    dome.castShadow = true;
    rig.add(dome);

    const mantle = new THREE.Mesh(new THREE.ConeGeometry(0.66, 0.72, 10), bodyMat);
    mantle.position.y = 0.42;
    rig.add(mantle);

    // 6 TubeGeometry tentacles radiating outward
    for (let i = 0; i < 6; i++) {
      const a = (i / 6) * Math.PI * 2;
      const curve = new THREE.CatmullRomCurve3([
        new THREE.Vector3(Math.cos(a) * 0.25, 0.45, Math.sin(a) * 0.25),
        new THREE.Vector3(Math.cos(a) * 0.68, 0.24, Math.sin(a) * 0.68),
        new THREE.Vector3(Math.cos(a) * 0.92, 0.08, Math.sin(a) * 0.92),
        new THREE.Vector3(Math.cos(a) * 1.02, 0.32, Math.sin(a) * 1.02),
      ]);
      const tent = new THREE.Mesh(new THREE.TubeGeometry(curve, 10, 0.08, 6, false), bodyMat);
      tent.castShadow = true;
      rig.add(tent);
    }

    // Crown ring
    const crown = new THREE.Mesh(new THREE.TorusGeometry(0.38, 0.06, 8, 18), trimMat);
    crown.rotation.x = Math.PI / 2;
    crown.position.y = 1.42;
    rig.add(crown);

    // Three glowing abyssal eyes
    for (const ex of [-0.22, 0, 0.22]) {
      const eye = new THREE.Mesh(new THREE.SphereGeometry(0.075, 8, 8), eyeMat);
      eye.position.set(ex, ex === 0 ? 1.05 : 0.94, 0.48);
      rig.add(eye);
    }
  } else if (kind.includes('wyrm') || kind.includes('dragon') || kind.includes('thorn')) {
    // Wyrm / Thornmother: sinuous torso + twin swept wings + horned crest + glowing core
    const bodyCol = kind.includes('thorn') ? 0x2c6e3d : 0xa62e24;
    const bodyMat = new THREE.MeshStandardMaterial({ color: bodyCol, roughness: 0.58, metalness: 0.18 });
    const glowMat = new THREE.MeshStandardMaterial({
      color: kind.includes('thorn') ? 0xb4ff62 : 0xff9a38,
      emissive: kind.includes('thorn') ? 0x4ca820 : 0xe84812,
      emissiveIntensity: 1.4,
      roughness: 0.2,
    });
    const torso = new THREE.Mesh(new THREE.CylinderGeometry(0.28, 0.44, 0.95, 10), bodyMat);
    torso.position.y = 0.48;
    torso.castShadow = true;
    rig.add(torso);

    const head = new THREE.Mesh(new THREE.BoxGeometry(0.46, 0.36, 0.52), bodyMat);
    head.position.set(0, 1.08, 0.14);
    rig.add(head);

    const core = new THREE.Mesh(new THREE.OctahedronGeometry(0.22, 0), glowMat);
    core.position.set(0, 0.65, 0.3);
    rig.add(core);

    const wingGeo = new THREE.BoxGeometry(0.75, 0.5, 0.08);
    const wL = new THREE.Mesh(wingGeo, bodyMat);
    wL.position.set(-0.56, 0.86, -0.06);
    wL.rotation.z = 0.35;
    const wR = new THREE.Mesh(wingGeo, bodyMat);
    wR.position.set(0.56, 0.86, -0.06);
    wR.rotation.z = -0.35;
    rig.add(wL, wR);

    for (const sx of [-0.16, 0.16]) {
      const horn = new THREE.Mesh(new THREE.ConeGeometry(0.07, 0.35, 6), glowMat);
      horn.position.set(sx, 1.38, 0.02);
      horn.rotation.z = sx > 0 ? -0.3 : 0.3;
      rig.add(horn);
      const eye = new THREE.Mesh(new THREE.SphereGeometry(0.06, 8, 8), eyeMat);
      eye.position.set(sx * 0.9, 1.12, 0.41);
      rig.add(eye);
    }
  } else if (kind.includes('slime') || kind.includes('jelly') || kind.includes('ooze')) {
    // Translucent glossy slime + inner nucleus + twin eyes + puddle base
    const slimeMat = new THREE.MeshPhysicalMaterial({
      color: accentColor,
      roughness: 0.12,
      metalness: 0.05,
      clearcoat: 1.0,
      transparent: true,
      opacity: 0.84,
    });
    const base = new THREE.Mesh(new THREE.CylinderGeometry(0.48, 0.54, 0.16, 14), slimeMat);
    base.position.y = 0.08;
    rig.add(base);

    const dome = new THREE.Mesh(new THREE.SphereGeometry(0.45, 14, 10), slimeMat);
    dome.scale.set(1.05, 0.88, 1.0);
    dome.position.y = 0.36;
    dome.castShadow = true;
    rig.add(dome);

    const nucleus = new THREE.Mesh(
      new THREE.OctahedronGeometry(0.16, 0),
      new THREE.MeshStandardMaterial({ color: 0xffffff, emissive: accentColor, emissiveIntensity: 0.9, roughness: 0.3 }),
    );
    nucleus.position.y = 0.34;
    rig.add(nucleus);

    for (const ex of [-0.14, 0.14]) {
      const eye = new THREE.Mesh(new THREE.SphereGeometry(0.06, 8, 8), eyeMat);
      eye.position.set(ex, 0.44, 0.39);
      rig.add(eye);
    }
  } else if (kind.includes('crab') || kind.includes('spider') || kind.includes('beetle') || kind.includes('scorpion')) {
    // Armored carapace + 6 splayed legs + twin pincers + glowing eyes
    const shellMat = new THREE.MeshStandardMaterial({ color: accentColor, roughness: 0.35, metalness: 0.35 });
    const legMat = new THREE.MeshStandardMaterial({ color: 0x3b2c26, roughness: 0.78 });
    const shell = new THREE.Mesh(new THREE.SphereGeometry(0.42, 12, 10), shellMat);
    shell.scale.set(1.25, 0.62, 1.0);
    shell.position.y = 0.34;
    shell.castShadow = true;
    rig.add(shell);

    const clawGeo = new THREE.BoxGeometry(0.18, 0.16, 0.32);
    const cL = new THREE.Mesh(clawGeo, shellMat);
    cL.position.set(-0.42, 0.3, 0.38);
    const cR = new THREE.Mesh(clawGeo, shellMat);
    cR.position.set(0.42, 0.3, 0.38);
    rig.add(cL, cR);

    for (let i = 0; i < 6; i++) {
      const side = i < 3 ? -1 : 1;
      const zOff = ((i % 3) - 1) * 0.24;
      const leg = new THREE.Mesh(new THREE.BoxGeometry(0.32, 0.08, 0.08), legMat);
      leg.position.set(side * 0.52, 0.18, zOff);
      leg.rotation.z = side * -0.45;
      rig.add(leg);
    }
    for (const ex of [-0.14, 0.14]) {
      const eye = new THREE.Mesh(new THREE.SphereGeometry(0.055, 8, 8), eyeMat);
      eye.position.set(ex, 0.46, 0.38);
      rig.add(eye);
    }
  } else {
    // Default armored warrior / skeleton / lich / goblin / golem
    const armorCol = kind.includes('lich') || kind.includes('frost') ? 0x5098d8 : kind.includes('skel') ? 0xd2ccb8 : accentColor;
    const armorMat = new THREE.MeshStandardMaterial({ color: armorCol, roughness: 0.42, metalness: 0.45 });
    const darkMat = new THREE.MeshStandardMaterial({ color: 0x262834, roughness: 0.8 });

    const legs = new THREE.Mesh(new THREE.BoxGeometry(0.38, 0.34, 0.24), darkMat);
    legs.position.y = 0.17;
    rig.add(legs);

    const chest = new THREE.Mesh(new THREE.BoxGeometry(0.5, 0.48, 0.32), armorMat);
    chest.position.y = 0.56;
    chest.castShadow = true;
    rig.add(chest);

    const pauldronGeo = new THREE.SphereGeometry(0.16, 10, 8);
    const pL = new THREE.Mesh(pauldronGeo, armorMat);
    pL.position.set(-0.34, 0.74, 0);
    const pR = new THREE.Mesh(pauldronGeo, armorMat);
    pR.position.set(0.34, 0.74, 0);
    rig.add(pL, pR);

    const head = new THREE.Mesh(new THREE.BoxGeometry(0.34, 0.34, 0.34), armorMat);
    head.position.y = 0.98;
    rig.add(head);

    const weapon = new THREE.Mesh(
      new THREE.BoxGeometry(0.08, 0.72, 0.06),
      new THREE.MeshStandardMaterial({ color: 0xe6ebf2, metalness: 0.88, roughness: 0.2 }),
    );
    weapon.position.set(0.4, 0.62, 0.24);
    weapon.rotation.x = 0.5;
    rig.add(weapon);

    for (const ex of [-0.08, 0.08]) {
      const eye = new THREE.Mesh(new THREE.SphereGeometry(0.045, 8, 8), eyeMat);
      eye.position.set(ex, 1.0, 0.18);
      rig.add(eye);
    }
  }

  root.add(rig);
  return root;
}

/**
 * Composite 7-part fantasy cottage spanning (wTiles x hTiles) with pitched shingled roof & glowing windows.
 */
export function buildCottage3D(
  wTiles: number,
  dTiles: number,
  roofHex: number,
  woodTex: THREE.CanvasTexture,
  bumpMap: THREE.CanvasTexture,
): THREE.Group {
  const g = new THREE.Group();
  const w = Math.max(2, wTiles);
  const d = Math.max(2, dTiles);
  const wallH = 1.65;

  // 1. Stone foundation plinth
  const base = new THREE.Mesh(
    new THREE.BoxGeometry(w + 0.14, 0.28, d + 0.14),
    new THREE.MeshStandardMaterial({ color: 0x5a6270, roughness: 0.88, bumpMap, bumpScale: 0.04 }),
  );
  base.position.y = 0.14;
  base.receiveShadow = true;
  base.castShadow = true;
  g.add(base);

  // 2. Plaster wall body
  const wallMat = new THREE.MeshStandardMaterial({ color: 0xe2d5b8, roughness: 0.84, bumpMap, bumpScale: 0.02 });
  const walls = new THREE.Mesh(new THREE.BoxGeometry(w - 0.08, wallH, d - 0.08), wallMat);
  walls.position.y = 0.28 + wallH / 2;
  walls.castShadow = true;
  walls.receiveShadow = true;
  g.add(walls);

  // 3. Timber corner beams
  const beamMat = new THREE.MeshStandardMaterial({ map: woodTex, color: 0xffffff, roughness: 0.78 });
  const beamGeo = new THREE.BoxGeometry(0.16, wallH + 0.04, 0.16);
  for (const sx of [-1, 1]) {
    for (const sz of [-1, 1]) {
      const b = new THREE.Mesh(beamGeo, beamMat);
      b.position.set(sx * (w / 2 - 0.06), 0.28 + wallH / 2, sz * (d / 2 - 0.06));
      g.add(b);
    }
  }

  // 4. Pitched triangular roof (ExtrudeGeometry)
  const roofShape = new THREE.Shape();
  roofShape.moveTo(-(w / 2 + 0.28), 0);
  roofShape.lineTo(0, 1.35);
  roofShape.lineTo(w / 2 + 0.28, 0);
  roofShape.closePath();
  const roofGeo = new THREE.ExtrudeGeometry(roofShape, {
    depth: d + 0.36,
    bevelEnabled: true,
    bevelThickness: 0.06,
    bevelSize: 0.06,
    bevelSegments: 1,
  });
  roofGeo.translate(0, 0, -(d + 0.36) / 2);
  const roofMat = new THREE.MeshStandardMaterial({
    color: roofHex,
    roughness: 0.62,
    metalness: 0.06,
    bumpMap,
    bumpScale: 0.03,
  });
  const roof = new THREE.Mesh(roofGeo, roofMat);
  roof.position.y = 0.28 + wallH - 0.06;
  roof.castShadow = true;
  roof.receiveShadow = true;
  g.add(roof);

  // 5. Stone chimney
  const chimney = new THREE.Mesh(
    new THREE.BoxGeometry(0.42, 0.95, 0.42),
    new THREE.MeshStandardMaterial({ color: 0x585e6a, roughness: 0.88 }),
  );
  chimney.position.set(w * 0.26, 0.28 + wallH + 0.75, -d * 0.16);
  chimney.castShadow = true;
  g.add(chimney);

  // 6. Framed doorway + jambs on front facade (+Z)
  const door = new THREE.Mesh(new THREE.BoxGeometry(0.68, 1.08, 0.1), beamMat);
  door.position.set(0, 0.28 + 0.54, d / 2 - 0.02);
  g.add(door);

  // 7. Warm glowing leaded windows
  const winMat = new THREE.MeshStandardMaterial({
    color: 0xffe49e,
    emissive: 0xffb84a,
    emissiveIntensity: 0.85,
    roughness: 0.15,
  });
  for (const wx of [-w * 0.28, w * 0.28]) {
    if (Math.abs(wx) < 0.65) continue;
    const win = new THREE.Mesh(new THREE.BoxGeometry(0.46, 0.46, 0.08), winMat);
    win.position.set(wx, 0.28 + 0.96, d / 2 - 0.02);
    g.add(win);
  }

  return g;
}

/**
 * Composite 5-part Save Crystal shrine grounded at y = 0.
 */
export function buildSaveCrystal3D(isSoftwareGl: boolean): THREE.Group {
  const g = new THREE.Group();
  const plinth = new THREE.Mesh(
    new THREE.CylinderGeometry(0.36, 0.46, 0.22, 8),
    new THREE.MeshStandardMaterial({ color: 0x455068, roughness: 0.85 }),
  );
  plinth.position.y = 0.11;
  g.add(plinth);

  const crystal = new THREE.Mesh(
    new THREE.OctahedronGeometry(0.28, 0),
    new THREE.MeshPhysicalMaterial({
      color: 0x6ce8ff,
      emissive: 0x1ca4e8,
      emissiveIntensity: 1.35,
      roughness: 0.1,
      metalness: 0.1,
      clearcoat: 1.0,
      transmission: isSoftwareGl ? 0 : 0.6,
    }),
  );
  crystal.name = 'spinCrystal';
  crystal.scale.set(0.8, 1.45, 0.8);
  crystal.position.y = 0.85;
  g.add(crystal);

  const ring = new THREE.Mesh(
    new THREE.TorusGeometry(0.4, 0.028, 8, 24),
    new THREE.MeshStandardMaterial({ color: 0xf0ca64, emissive: 0x906c20, emissiveIntensity: 0.6, metalness: 0.85, roughness: 0.2 }),
  );
  ring.name = 'spinRing';
  ring.position.y = 0.85;
  g.add(ring);

  return g;
}

/**
 * Composite 5-part Treasure Chest with articulated lid.
 */
export function buildChest3D(): THREE.Group {
  const g = new THREE.Group();
  const wood = new THREE.MeshStandardMaterial({ color: 0x7c4a24, roughness: 0.78 });
  const gold = new THREE.MeshStandardMaterial({ color: 0xe6be54, metalness: 0.86, roughness: 0.24 });

  const box = new THREE.Mesh(new THREE.BoxGeometry(0.68, 0.36, 0.48), wood);
  box.position.y = 0.18;
  box.castShadow = true;
  g.add(box);

  const clasp = new THREE.Mesh(new THREE.BoxGeometry(0.14, 0.14, 0.06), gold);
  clasp.position.set(0, 0.34, 0.25);
  g.add(clasp);

  const lidPivot = new THREE.Group();
  lidPivot.name = 'lid';
  lidPivot.position.set(0, 0.36, -0.24);
  const lid = new THREE.Mesh(new THREE.BoxGeometry(0.72, 0.18, 0.5), wood);
  lid.position.set(0, 0.09, 0.24);
  lid.castShadow = true;
  const strap = new THREE.Mesh(new THREE.BoxGeometry(0.74, 0.2, 0.1), gold);
  strap.position.set(0, 0.09, 0.24);
  lidPivot.add(lid, strap);
  g.add(lidPivot);

  return g;
}

/**
 * Pure helper converting 2D RPG pixel coordinates (TILE = 16) to 3D world meters (1 tile = 1 unit).
 */
export function pixelToWorld3D(px: number, py: number, tileSize = 16): { x: number; z: number } {
  return { x: px / tileSize, z: py / tileSize };
}
