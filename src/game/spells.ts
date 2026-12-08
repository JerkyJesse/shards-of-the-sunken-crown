/** Rune-based spell crafting: element(s) + shape + modifiers -> compiled spell. */
import type { RGB } from './settings';

export type ElementKey = 'fire' | 'ice' | 'bolt' | 'water' | 'earth' | 'holy' | 'dark' | 'life';
export type ShapeKey = 'bolt' | 'orb' | 'nova' | 'beam' | 'wall';
export type ModKey = 'split' | 'homing' | 'pierce' | 'chain' | 'big' | 'quick' | 'linger';

export interface ElementDef {
  name: string;
  color: RGB;
  effects: Record<string, number>;
  power?: number;
  speed?: number;
}

export interface ShapeDef {
  name: string;
  cost: number;
  power: number;
  cd: number;
  speed?: number;
  radius?: number;
  life?: number;
  explode?: number;
  length?: number;
  tick?: number;
  desc: string;
}

export interface ModDef {
  name: string;
  adj: string;
  cost: number;
  desc: string;
}

export interface SpellDef {
  els: ElementKey[];
  shape: ShapeKey;
  mods: ModKey[];
}

export interface CompiledSpell {
  els: ElementKey[];
  shape: ShapeKey;
  mods: ModKey[];
  count: number;
  homing: number;
  pierce: number;
  chain: number;
  linger: boolean;
  cd: number;
  radius: number;
  speed: number;
  life: number;
  explode: number;
  length: number;
  tick: number;
  heal: boolean;
  harm: boolean;
  effects: Record<string, number>;
  power: number;
  cost: number;
  name: string;
  color: RGB;
  elem?: string | null;
  enemy?: boolean;
}

export const ELEMENTS: Record<ElementKey, ElementDef> = {
  fire: { name: 'Fire', color: [255, 140, 40], effects: { burn: 3.0 } },
  ice: { name: 'Ice', color: [150, 220, 255], effects: { slow: 2.0 } },
  bolt: { name: 'Lightning', color: [255, 240, 90], effects: { stun: 0.35 }, speed: 1.4 },
  water: { name: 'Water', color: [70, 150, 255], effects: { knock: 1.6 } },
  earth: { name: 'Earth', color: [180, 130, 70], effects: { knock: 1.2 }, power: 1.15, speed: 0.8 },
  holy: { name: 'Holy', color: [255, 255, 210], effects: {}, power: 1.1 },
  dark: { name: 'Dark', color: [170, 80, 220], effects: { poison: 4.0, drain: 0.2 } },
  life: { name: 'Life', color: [130, 255, 150], effects: { heal: 1.0 } },
};

export const ELEMENT_KEYS = Object.keys(ELEMENTS) as ElementKey[];

export interface HybridDef {
  pair: [ElementKey, ElementKey];
  name: string;
  extra: Record<string, number>;
  pmult: number;
}

export const HYBRID_LIST: HybridDef[] = [
  { pair: ['fire', 'water'], name: 'Steam', extra: { slow: 2.0, burn: 2.0 }, pmult: 1.0 },
  { pair: ['earth', 'fire'], name: 'Magma', extra: { burn: 3.0, linger: 1.0 }, pmult: 1.0 },
  { pair: ['ice', 'water'], name: 'Frost', extra: { stun: 1.0, slow: 3.0 }, pmult: 1.0 },
  { pair: ['bolt', 'water'], name: 'Storm', extra: { chain: 2.0, stun: 0.3 }, pmult: 1.0 },
  { pair: ['dark', 'holy'], name: 'Twilight', extra: { pierce: 3.0 }, pmult: 1.25 },
  { pair: ['bolt', 'fire'], name: 'Plasma', extra: { burn: 2.0 }, pmult: 1.3 },
  { pair: ['fire', 'ice'], name: 'Shatter', extra: { stun: 0.6 }, pmult: 1.15 },
  { pair: ['earth', 'ice'], name: 'Glacier', extra: { knock: 2.5, slow: 2.5 }, pmult: 1.0 },
  { pair: ['dark', 'fire'], name: 'Hellfire', extra: { burn: 3.0, poison: 3.0 }, pmult: 1.0 },
  { pair: ['holy', 'life'], name: 'Radiance', extra: { heal: 1.0 }, pmult: 1.0 },
  { pair: ['life', 'water'], name: 'Renewal', extra: { heal: 1.0, regen: 4.0 }, pmult: 1.0 },
  { pair: ['bolt', 'earth'], name: 'Quake', extra: { stun: 0.5, knock: 2.0 }, pmult: 1.0 },
];

export const HYBRIDS: Record<string, HybridDef> = {};
for (const h of HYBRID_LIST) {
  const key = [...h.pair].sort().join('+');
  HYBRIDS[key] = h;
}

export const SHAPES: Record<ShapeKey, ShapeDef> = {
  bolt: { name: 'Bolt', cost: 4, power: 1.0, cd: 0.45, speed: 230, radius: 4, life: 0.9, desc: 'Fast projectile.' },
  orb: { name: 'Orb', cost: 7, power: 1.4, cd: 0.9, speed: 120, radius: 7, life: 1.6, explode: 30, desc: 'Slow orb that bursts on impact.' },
  nova: { name: 'Nova', cost: 8, power: 1.2, cd: 1.2, radius: 50, desc: 'Ring around the caster.' },
  beam: { name: 'Beam', cost: 9, power: 1.35, cd: 1.0, length: 170, desc: 'Instant piercing line.' },
  wall: { name: 'Wall', cost: 10, power: 0.45, cd: 2.0, radius: 24, life: 4.0, tick: 0.5, desc: 'Field that pulses for 4 seconds.' },
};

export const SHAPE_KEYS = Object.keys(SHAPES) as ShapeKey[];

export const MODS: Record<ModKey, ModDef> = {
  split: { name: 'Split', adj: 'Scatter', cost: 1.5, desc: 'Three projectiles (bolt/orb).' },
  homing: { name: 'Homing', adj: 'Seeking', cost: 2, desc: 'Projectiles steer to foes.' },
  pierce: { name: 'Pierce', adj: 'Piercing', cost: 2, desc: 'Passes through 3 targets.' },
  chain: { name: 'Chain', adj: 'Chain', cost: 3, desc: 'Hits jump to 2 nearby foes.' },
  big: { name: 'Big', adj: 'Grand', cost: 1.4, desc: 'Bigger and 30% stronger.' },
  quick: { name: 'Quick', adj: 'Swift', cost: 1, desc: '40% shorter cooldown.' },
  linger: { name: 'Linger', adj: 'Lingering', cost: 3, desc: 'Leaves a damaging pool.' },
};

export const MOD_KEYS = Object.keys(MODS) as ModKey[];

export interface RuneMeta {
  kind: 'element' | 'shape' | 'mod';
  key: string;
  name: string;
  desc: string;
}

export const RUNE_ITEMS: Record<string, RuneMeta> = {};
for (const k of ELEMENT_KEYS) {
  RUNE_ITEMS[`rune_${k}`] = { kind: 'element', key: k, name: `${ELEMENTS[k].name} Rune`, desc: `Unlocks the ${ELEMENTS[k].name} element.` };
}
for (const k of SHAPE_KEYS) {
  RUNE_ITEMS[`form_${k}`] = { kind: 'shape', key: k, name: `${SHAPES[k].name} Form`, desc: `Unlocks the ${SHAPES[k].name} shape.` };
}
for (const k of MOD_KEYS) {
  RUNE_ITEMS[`mod_${k}`] = { kind: 'mod', key: k, name: `${MODS[k].name} Glyph`, desc: `Unlocks the ${MODS[k].name} modifier.` };
}

export const ALL_RUNES = Object.keys(RUNE_ITEMS);
export const STARTER_RUNES = ['rune_fire', 'rune_life', 'form_bolt', 'form_nova'];

export interface UnlockedRunes {
  element: ElementKey[];
  shape: ShapeKey[];
  mod: ModKey[];
}

export function unlockedRunes(hasItem: (item: string) => boolean): UnlockedRunes {
  const out: UnlockedRunes = { element: [], shape: [], mod: [] };
  for (const [item, meta] of Object.entries(RUNE_ITEMS)) {
    if (hasItem(item)) {
      if (meta.kind === 'element') out.element.push(meta.key as ElementKey);
      else if (meta.kind === 'shape') out.shape.push(meta.key as ShapeKey);
      else out.mod.push(meta.key as ModKey);
    }
  }
  return out;
}

export function makeSpell(els: ElementKey[], shape: ShapeKey, mods: ModKey[] = []): SpellDef {
  return { els: [...els], shape, mods: [...mods] };
}

export const DEFAULT_SPELLS: Record<string, (SpellDef | null)[]> = {
  warrior: [makeSpell(['fire'], 'bolt'), null, null, null],
  mage: [makeSpell(['fire'], 'bolt'), makeSpell(['fire'], 'nova'), null, null],
  cleric: [makeSpell(['life'], 'nova'), makeSpell(['life'], 'bolt'), null, null],
};

export function compileSpell(d: SpellDef | null | undefined): CompiledSpell | null {
  if (!d || typeof d !== 'object') return null;
  const shape = d.shape;
  if (!(shape in SHAPES)) return null;
  if (!Array.isArray(d.els) || d.els.length === 0) return null;
  const els = d.els.filter((e): e is ElementKey => e in ELEMENTS).slice(0, 2);
  if (els.length === 0) return null;
  const rawMods = Array.isArray(d.mods) ? d.mods : [];
  const mods = rawMods.filter((m): m is ModKey => m in MODS).slice(0, 2);

  const sh = SHAPES[shape];
  const effects: Record<string, number> = {};
  let power = sh.power;
  let speedMult = 1.0;

  for (const e of els) {
    const ed = ELEMENTS[e];
    for (const [k, v] of Object.entries(ed.effects)) {
      effects[k] = Math.max(effects[k] ?? 0, v);
    }
    power *= ed.power ?? 1.0;
    speedMult *= ed.speed ?? 1.0;
  }

  let cost = sh.cost;
  let ename: string;
  if (els.length === 2) {
    cost += 3;
    power *= 1.1;
    const hkey = [...els].sort().join('+');
    const hyb = HYBRIDS[hkey];
    if (hyb) {
      ename = hyb.name;
      for (const [k, v] of Object.entries(hyb.extra)) {
        effects[k] = Math.max(effects[k] ?? 0, v);
      }
      power *= hyb.pmult;
    } else {
      ename = `${ELEMENTS[els[0]].name}-${ELEMENTS[els[1]].name}`;
    }
  } else {
    ename = ELEMENTS[els[0]].name;
  }

  let count = 1;
  let homing = 0.0;
  let pierce = 0;
  let chain = 0;
  let linger = false;
  let cd = sh.cd;
  let radius = sh.radius ?? 0;
  const speed = (sh.speed ?? 0) * speedMult;
  let life = sh.life ?? 0;
  let explode = sh.explode ?? 0;
  let length = sh.length ?? 0;
  const tick = sh.tick ?? 0;

  for (const m of mods) {
    const mc = MODS[m].cost;
    if (m === 'big') {
      cost *= mc;
      power *= 1.3;
      radius *= 1.6;
      explode *= 1.5;
      length *= 1.25;
    } else if (m === 'split') {
      cost *= mc;
      if (shape === 'bolt' || shape === 'orb') {
        count = 3;
        power *= 0.75;
      }
    } else {
      cost += mc;
      if (m === 'homing') homing = 6.0;
      else if (m === 'pierce') pierce = 3;
      else if (m === 'chain') chain = 2;
      else if (m === 'quick') cd *= 0.6;
      else if (m === 'linger') {
        linger = true;
        if (shape === 'wall') life *= 1.6;
      }
    }
  }

  if (effects.linger) {
    linger = true;
    delete effects.linger;
  }
  if (effects.pierce) {
    pierce = Math.max(pierce, Math.trunc(effects.pierce));
    delete effects.pierce;
  }
  if (effects.chain) {
    chain = Math.max(chain, Math.trunc(effects.chain));
    delete effects.chain;
  }

  const heal = 'heal' in effects;
  const harm = els.some((e) => e !== 'life');
  const adjs = mods.map((m) => MODS[m].adj).join(' ');
  const name = [adjs, ename, sh.name].filter(Boolean).join(' ');
  const c0 = ELEMENTS[els[0]].color;
  const color: RGB =
    els.length === 1
      ? [c0[0], c0[1], c0[2]]
      : [
          Math.floor((c0[0] + ELEMENTS[els[1]].color[0]) / 2),
          Math.floor((c0[1] + ELEMENTS[els[1]].color[1]) / 2),
          Math.floor((c0[2] + ELEMENTS[els[1]].color[2]) / 2),
        ];

  return {
    els,
    shape,
    mods,
    count,
    homing,
    pierce,
    chain,
    linger,
    cd: Math.round(cd * 100) / 100,
    radius,
    speed,
    life,
    explode,
    length,
    tick,
    heal,
    harm,
    effects,
    power: Math.round(power * 100) / 100,
    cost: Math.round(cost),
    name,
    color,
  };
}

export function describeSpell(c: CompiledSpell | null): string {
  if (!c) return 'Empty slot.';
  const parts: string[] = [];
  if (c.harm) parts.push(`Power ${c.power.toFixed(2)}`);
  if (c.heal) parts.push('Heals allies');
  const names: Record<string, string> = {
    burn: 'Burns',
    slow: 'Slows',
    stun: 'Stuns',
    poison: 'Poisons',
    knock: 'Knockback',
    drain: 'Drains life',
    regen: 'Regen',
  };
  for (const k of Object.keys(c.effects)) {
    if (names[k]) parts.push(names[k]);
  }
  if (c.count > 1) parts.push('x3 shots');
  if (c.homing) parts.push('Homing');
  if (c.pierce) parts.push(`Pierce ${c.pierce}`);
  if (c.chain) parts.push(`Chain ${c.chain}`);
  if (c.linger) parts.push('Lingers');
  return parts.join(', ');
}
