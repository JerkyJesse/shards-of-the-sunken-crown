/** Real-time action simulation: heroes, enemies, spells, projectiles, BFS pathfinding, boss AI. */
import * as db from './db';
import type { EnemyDef, StatKey } from './db';
import { SOLID } from './mapgrid';
import type { RGB } from './settings';
import { compileSpell, ELEMENTS, makeSpell, type CompiledSpell, type SpellDef } from './spells';
import type { Character, GameState } from './state';
import type { DirName, MapDef, MapEntity } from './worldData';

export const T = 16;
export const STATIC_SOLID = new Set(['npc', 'chest', 'save', 'barrier', 'boss', 'sign', 'door', 'pickup']);
export const HERO_SPEED = 92.0;
export const XP_MULT = 2.0;
export const BOSS_DMG_MULT: Record<string, number> = { frost_lich: 0.8, drowned_king: 0.5 };
export const BOSS_HP_MULT: Record<string, number> = {
  thornmother: 16.0,
  captain_brack: 15.0,
  magma_wyrm: 6.0,
  frost_lich: 7.0,
  drowned_king: 3.2,
};
export const CHARGE_WIND = 0.45;

export const BOT_LOADOUTS: Record<string, (SpellDef | null)[]>[] = [
  {
    warrior: [makeSpell(['fire'], 'bolt'), makeSpell(['earth', 'ice'], 'nova'), null, null],
    mage: [makeSpell(['bolt', 'water'], 'bolt', ['split']), makeSpell(['fire'], 'orb', ['homing']), makeSpell(['ice'], 'wall'), null],
    cleric: [makeSpell(['life'], 'nova'), makeSpell(['holy'], 'beam'), makeSpell(['dark'], 'bolt', ['homing']), null],
  },
  {
    warrior: [makeSpell(['dark', 'fire'], 'bolt'), makeSpell(['holy'], 'beam'), null, null],
    mage: [makeSpell(['fire', 'water'], 'orb', ['big']), makeSpell(['bolt'], 'beam', ['quick']), makeSpell(['ice', 'water'], 'bolt', ['pierce']), null],
    cleric: [makeSpell(['life', 'water'], 'nova'), makeSpell(['holy', 'dark'], 'bolt'), null, null],
  },
];

export function dist(a: { x: number; y: number }, b: { x: number; y: number }): number {
  return Math.hypot(a.x - b.x, a.y - b.y);
}

export function norm(x: number, y: number): [number, number] {
  const d = Math.hypot(x, y);
  return d > 1e-6 ? [x / d, y / d] : [0, 0];
}

export function dirName(fx: number, fy: number): DirName {
  if (Math.abs(fx) > Math.abs(fy)) return fx > 0 ? 'right' : 'left';
  return fy > 0 ? 'down' : 'up';
}

export class Inp {
  mx = 0;
  my = 0;
  atk = false;
  cast: number | null = null;
  dash = false;
  pot = false;
  eth = false;
  sel = 0;

  clearEdges(): void {
    this.atk = false;
    this.dash = false;
    this.pot = false;
    this.eth = false;
    this.cast = null;
  }
}

export interface SimEvent {
  k: 'pop' | 'ring' | 'beam' | 'slash' | 'warn' | 'spark' | 'burst' | 'sfx' | 'msg' | 'hitstop';
  x?: number;
  y?: number;
  x2?: number;
  y2?: number;
  fx?: number;
  fy?: number;
  r?: number;
  d?: number;
  w?: number;
  n?: number | string;
  t?: string;
  c?: RGB;
}

export class Actor {
  private static _next = 1;
  id: number;
  kind: 'hero' | 'enemy';
  x: number;
  y: number;
  team: string;
  fx = 0;
  fy = 1;
  dir: DirName = 'down';
  radius = 6;
  kvx = 0;
  kvy = 0;
  anim = 0;
  moving = false;
  status: Record<string, [number, number, number]> = {};
  hurtT = 0;
  flash = 0;
  atkCd = 0;
  swingT = 0;
  dashT = 0;
  dashCd = 0;
  dead = false;
  respawnT = 0;
  char: Character | null = null;
  edata: EnemyDef | null = null;
  eid: string | null = null;
  boss = false;
  leader: number | null = null;
  pid: number | null = null;
  ai: 'ally' | 'bot' | 'melee' | 'caster' | 'boss' | null = null;
  aiT = Math.random();
  wander: [number, number] = [0, 0];
  windup = 0;
  pattern = 0;
  chargeT = 0;
  cfx = 0;
  cfy = 0;
  spellCd: [number, number, number, number] = [0, 0, 0, 0];
  sel = 0;
  mpAcc = 0;
  eHp = 0;
  eMax = 1;
  name = '';
  sprite = '';
  palette = 0;
  score = 0;
  minions: string[] = [];
  compiled: (CompiledSpell | null)[] = [null, null, null, null];
  navT = 0;
  navWp: [number, number] | null = null;
  chargeWind = 0;
  aggro = false;
  caster = false;
  mskill: string | null = null;

  constructor(kind: 'hero' | 'enemy', x: number, y: number, team: string) {
    this.id = Actor._next++;
    this.kind = kind;
    this.x = x;
    this.y = y;
    this.team = team;
  }

  get hp(): number {
    return this.char ? this.char.hp : this.eHp;
  }
  set hp(v: number) {
    const clamped = Math.trunc(Math.max(0, Math.min(v, this.maxHp)));
    if (this.char) this.char.hp = clamped;
    else this.eHp = clamped;
  }

  get maxHp(): number {
    return this.char ? this.char.maxHp : this.eMax;
  }

  get mp(): number {
    return this.char ? this.char.mp : 999;
  }
  set mp(v: number) {
    if (this.char) this.char.mp = Math.trunc(Math.max(0, Math.min(v, this.char.maxMp)));
  }

  get maxMp(): number {
    return this.char ? this.char.maxMp : 999;
  }

  get alive(): boolean {
    return !this.dead && this.hp > 0;
  }

  stat(s: StatKey): number {
    const base = this.char ? this.char.stat(s) : s === 'mp' ? 0 : this.edata![s];
    return Math.max(1, base);
  }

  get isHero(): boolean {
    return this.char !== null;
  }

  refreshSpells(): void {
    if (this.char) {
      this.compiled = this.char.spells.map((s) => compileSpell(s));
    }
  }
}

export class Projectile {
  owner: Actor;
  team: string;
  x: number;
  y: number;
  vx: number;
  vy: number;
  spell: CompiledSpell;
  radius: number;
  life: number;
  powerMult: number;
  pierce: number;
  hit = new Set<Actor>();
  dead = false;
  color: RGB;
  shape: string;

  constructor(owner: Actor, x: number, y: number, vx: number, vy: number, spell: CompiledSpell, radius: number, life: number, powerMult = 1.0) {
    this.owner = owner;
    this.team = owner.team;
    this.x = x;
    this.y = y;
    this.vx = vx;
    this.vy = vy;
    this.spell = spell;
    this.radius = radius;
    this.life = life;
    this.powerMult = powerMult;
    this.pierce = spell.pierce;
    this.color = spell.color;
    this.shape = spell.shape;
  }
}

export class Zone {
  owner: Actor;
  team: string;
  x: number;
  y: number;
  radius: number;
  life: number;
  maxLife: number;
  spell: CompiledSpell;
  tick: number;
  acc = 0;
  powerMult: number;
  color: RGB;

  constructor(owner: Actor, x: number, y: number, radius: number, life: number, spell: CompiledSpell, tick = 0.5, powerMult = 1.0) {
    this.owner = owner;
    this.team = owner.team;
    this.x = x;
    this.y = y;
    this.radius = radius;
    this.life = life;
    this.maxLife = life;
    this.spell = spell;
    this.tick = tick;
    this.powerMult = powerMult;
    this.color = spell.color;
  }
}

export function enemySpell(skillId: string | null = null, shape: 'bolt' | 'orb' = 'bolt'): CompiledSpell {
  const sk = skillId ? db.SKILLS[skillId] : undefined;
  const elem = sk?.element ?? null;
  const color: RGB = elem && elem in ELEMENTS ? ELEMENTS[elem as keyof typeof ELEMENTS].color : [230, 120, 255];
  const effects: Record<string, number> = {};
  const st = sk?.status;
  if (st === 'poison') effects.poison = 4.0;
  else if (st === 'sleep' || st === 'stun') effects.stun = 0.6;
  if (elem === 'ice') effects.slow = 1.5;
  if (elem === 'fire') effects.burn = 2.0;
  return {
    els: elem && elem in ELEMENTS ? [elem as keyof typeof ELEMENTS] : [],
    shape,
    mods: [],
    count: 1,
    homing: 0,
    pierce: 0,
    chain: 0,
    linger: false,
    cd: 1.0,
    radius: 4,
    speed: 125,
    life: 1.7,
    explode: 0,
    length: 0,
    tick: 0,
    heal: false,
    harm: true,
    effects,
    power: sk?.power ?? 1.2,
    cost: 0,
    name: sk?.name ?? 'Spell',
    color,
    elem,
    enemy: true,
  };
}

export interface SnapshotActor {
  id: number;
  kind: 0 | 1;
  sprite: string;
  x: number;
  y: number;
  dir: DirName;
  frame: number;
  hp: number;
  maxHp: number;
  flags: number;
  name: string;
  palette: number;
  status: string;
  pid: number;
  score: number;
}

export interface SnapshotParty {
  name: string;
  hp: number;
  maxHp: number;
  mp: number;
  maxMp: number;
  level: number;
  pid: number;
  sprite: string;
  dead: boolean;
  respawnT: number;
}

export interface Snapshot {
  map: string | null;
  mode: 'campaign' | 'arena';
  actors: SnapshotActor[];
  proj: { x: number; y: number; r: number; c: RGB; shape: string }[];
  zones: { x: number; y: number; r: number; c: RGB; lifeFrac: number }[];
  party: SnapshotParty[];
  hidden: string[];
  winner: string | null;
}

export interface HudData {
  id: number;
  slots: ({ name: string; cost: number; cdFrac: number; color: RGB } | null)[];
  sel: number;
  pot: number;
  eth: number;
  gold: number;
  dash: number;
  aim: number | null;
}

export class Sim {
  state: GameState;
  mode: 'campaign' | 'arena';
  actors: Actor[] = [];
  projectiles: Projectile[] = [];
  zones: Zone[] = [];
  events: SimEvent[] = [];
  inputs: Map<number, Inp> = new Map();
  map: MapDef | null = null;
  grid: string[] = [];
  w = 0;
  h = 0;
  statics: MapEntity[] = [];
  hidden: Set<string> = new Set();
  time = 0;
  gameOver = false;
  arenaSpawns: [number, number][] = [];
  killLimit = 10;
  winner: string | null = null;
  private _navKey = '';
  private _nav: boolean[][] = [];
  private _flows: Map<string, number[][]> = new Map();

  constructor(state: GameState, mode: 'campaign' | 'arena' = 'campaign') {
    this.state = state;
    this.mode = mode;
  }

  loadMap(m: MapDef, arrival: [number, number], staticsVisible: MapEntity[]): void {
    this.map = m;
    this.grid = m.grid;
    this.h = this.grid.length;
    this.w = this.grid[0]?.length ?? 0;
    this.statics = staticsVisible;
    this.hidden = new Set();
    this.projectiles = [];
    this.zones = [];
    const heroes = this.actors.filter((a) => a.isHero);
    this.actors = [];
    const [ax, ay] = arrival;
    heroes.forEach((a, i) => {
      const [fx, fy] = this.freeNear(ax * T + 8, ay * T + 10, i);
      a.x = fx;
      a.y = fy;
      a.kvx = 0;
      a.kvy = 0;
      this.actors.push(a);
    });
    if (m.spawns && this.mode === 'campaign') {
      this.spawnMapEnemies(m.spawns, arrival);
    }
  }

  freeNear(px: number, py: number, i = 0): [number, number] {
    const offs: [number, number][] = [
      [0, 0],
      [-12, 6],
      [12, 6],
      [0, 12],
      [-12, -6],
      [12, -6],
    ];
    const [ox, oy] = offs[i % offs.length];
    if (!this.blocked(px + ox, py + oy, 5)) return [px + ox, py + oy];
    return [px, py];
  }

  setStatics(statics: MapEntity[]): void {
    this.statics = statics;
  }

  addHero(char: Character, pid: number | null = null, ai: 'ally' | 'bot' | null = null): Actor {
    const team = this.mode === 'campaign' ? 'hero' : `p${pid !== null ? pid : Math.random().toString(36).slice(2)}`;
    const a = new Actor('hero', 0, 0, team);
    a.char = char;
    a.pid = pid;
    a.ai = ai;
    a.name = char.name;
    a.sprite = char.sprite;
    a.refreshSpells();
    this.actors.push(a);
    if (pid !== null && !this.inputs.has(pid)) {
      this.inputs.set(pid, new Inp());
    }
    return a;
  }

  heroes(): Actor[] {
    return this.actors.filter((a) => a.isHero);
  }

  enemies(): Actor[] {
    return this.actors.filter((a) => a.edata !== null);
  }

  player(pid: number): Actor | null {
    return this.actors.find((a) => a.pid === pid) ?? null;
  }

  makeEnemy(eid: string, x: number, y: number): Actor {
    const d = db.ENEMIES[eid];
    const a = new Actor('enemy', x, y, 'enemy');
    a.edata = d;
    a.eid = eid;
    a.eHp = a.eMax = Math.trunc(d.hp * (BOSS_HP_MULT[eid] ?? 1.0));
    a.boss = d.boss;
    a.name = d.name;
    a.sprite = d.sprite;
    a.palette = d.palette;
    a.radius = a.boss ? 12 : 7;
    const mags = d.skills.map(([s]) => s).filter((s) => ['mag', 'drain', 'status'].includes(db.SKILLS[s]?.kind));
    a.caster = (d.mag > d.atk * 1.05 && mags.length > 0) || ['hawk', 'acolyte', 'siren', 'eye', 'wraith'].includes(eid);
    a.mskill = mags[0] ?? null;
    a.ai = a.boss ? 'boss' : a.caster ? 'caster' : 'melee';
    this.actors.push(a);
    return a;
  }

  walkableTiles(): [number, number][] {
    const out: [number, number][] = [];
    for (let y = 0; y < this.h; y++) {
      const row = this.grid[y];
      for (let x = 0; x < this.w; x++) {
        if (!SOLID.has(row[x]) && !this.staticAt(x, y)) out.push([x, y]);
      }
    }
    return out;
  }

  spawnMapEnemies(spawns: [string, number][], arrival: [number, number]): void {
    const warps: [number, number][] = [
      ...(this.map?.entities.filter((e) => e.type === 'warp').map((e) => [e.x, e.y] as [number, number]) ?? []),
      arrival,
    ];
    const tiles = this.walkableTiles().filter(([tx, ty]) => warps.every(([wx, wy]) => Math.abs(tx - wx) + Math.abs(ty - wy) > 7));
    for (let i = tiles.length - 1; i > 0; i--) {
      const j = Math.floor(Math.random() * (i + 1));
      [tiles[i], tiles[j]] = [tiles[j], tiles[i]];
    }
    for (const [grp, count] of spawns) {
      let n = 0;
      const encs = db.ENCOUNTERS[grp];
      while (n < count && tiles.length > 0) {
        const group = encs[Math.floor(Math.random() * encs.length)];
        for (const eid of group) {
          if (n >= count || tiles.length === 0) break;
          const [tx, ty] = tiles.pop()!;
          this.makeEnemy(eid, tx * T + 8, ty * T + 10);
          n++;
        }
      }
    }
  }

  spawnGroup(enemyIds: string[], cx: number, cy: number): number[] {
    const ids: number[] = [];
    const n = enemyIds.length;
    enemyIds.forEach((eid, i) => {
      const ang = (i - (n - 1) / 2) * 0.9;
      const r = n === 1 || db.ENEMIES[eid].boss ? 0 : 26;
      let x = cx + Math.sin(ang) * r;
      let y = cy + Math.cos(ang) * r * 0.5;
      if (this.blocked(x, y, 6)) {
        x = cx;
        y = cy;
      }
      const a = this.makeEnemy(eid, x, y);
      a.aggro = true;
      ids.push(a.id);
    });
    const bosses = this.actors.filter((a) => ids.includes(a.id) && a.boss);
    const minionIds = enemyIds.filter((e) => !db.ENEMIES[e].boss);
    for (const b of bosses) {
      b.minions = [...minionIds];
      for (const a of this.actors) {
        if (ids.includes(a.id) && !a.boss) a.leader = b.id;
      }
    }
    return ids;
  }

  // ------------------------------------------------------------ collision & BFS nav
  staticAt(tx: number, ty: number): MapEntity | null {
    for (const e of this.statics) {
      if (STATIC_SOLID.has(e.type) && e.x === tx && e.y === ty && !this.hidden.has(e.id)) {
        return e;
      }
    }
    return null;
  }

  warpAt(tx: number, ty: number): MapEntity | null {
    return this.statics.find((e) => e.type === 'warp' && e.x === tx && e.y === ty) ?? null;
  }

  tileSolid(tx: number, ty: number): boolean {
    if (tx < 0 || tx >= this.w || ty < 0 || ty >= this.h) return true;
    if (this.warpAt(tx, ty)) return false;
    return SOLID.has(this.grid[ty][tx]) || this.staticAt(tx, ty) !== null;
  }

  blocked(x: number, y: number, r: number): boolean {
    const pts: [number, number][] = [
      [x - r, y - r * 0.5],
      [x + r, y - r * 0.5],
      [x - r, y + r * 0.5],
      [x + r, y + r * 0.5],
    ];
    for (const [px, py] of pts) {
      if (this.tileSolid(Math.floor(px / T), Math.floor(py / T))) return true;
    }
    return false;
  }

  wallPoint(x: number, y: number): boolean {
    const tx = Math.floor(x / T);
    const ty = Math.floor(y / T);
    if (tx < 0 || tx >= this.w || ty < 0 || ty >= this.h) return true;
    const ch = this.grid[ty][tx];
    return SOLID.has(ch) && !'~wLo'.includes(ch) && !this.warpAt(tx, ty);
  }

  navGrid(): boolean[][] {
    const key = `${this.map?.id ?? ''}|${this.statics.length}|${Array.from(this.hidden).sort().join(',')}`;
    if (this._navKey !== key) {
      this._navKey = key;
      this._nav = Array.from({ length: this.h }, (_, y) => Array.from({ length: this.w }, (_, x) => this.tileSolid(x, y)));
      this._flows.clear();
    }
    return this._nav;
  }

  flowTo(tx: number, ty: number): number[][] {
    const nav = this.navGrid();
    const fk = `${tx},${ty}`;
    const cached = this._flows.get(fk);
    if (cached) return cached;
    if (this._flows.size >= 24) this._flows.clear();
    const f = Array.from({ length: this.h }, () => Array<number>(this.w).fill(-1));
    if (tx >= 0 && tx < this.w && ty >= 0 && ty < this.h) {
      f[ty][tx] = 0;
      const qx: number[] = [tx];
      const qy: number[] = [ty];
      let head = 0;
      while (head < qx.length) {
        const x = qx[head];
        const y = qy[head];
        head++;
        const d = f[y][x] + 1;
        const dirs: [number, number][] = [
          [x + 1, y],
          [x - 1, y],
          [x, y + 1],
          [x, y - 1],
        ];
        for (const [nx, ny] of dirs) {
          if (nx >= 0 && nx < this.w && ny >= 0 && ny < this.h && f[ny][nx] < 0 && !nav[ny][nx]) {
            f[ny][nx] = d;
            qx.push(nx);
            qy.push(ny);
          }
        }
      }
    }
    this._flows.set(fk, f);
    return f;
  }

  private navBlocked(nav: boolean[][], x: number, y: number, r: number): boolean {
    const pts: [number, number][] = [
      [x - r, y - r * 0.5],
      [x + r, y - r * 0.5],
      [x - r, y + r * 0.5],
      [x + r, y + r * 0.5],
    ];
    for (const [px, py] of pts) {
      const tx = Math.floor(px / T);
      const ty = Math.floor(py / T);
      if (tx < 0 || tx >= this.w || ty < 0 || ty >= this.h || nav[ty][tx]) return true;
    }
    return false;
  }

  clearLine(x0: number, y0: number, x1: number, y1: number, r: number): boolean {
    const nav = this.navGrid();
    const d = Math.hypot(x1 - x0, y1 - y0);
    const n = Math.floor(d / 6) + 1;
    for (let i = 1; i <= n; i++) {
      const k = i / n;
      if (this.navBlocked(nav, x0 + (x1 - x0) * k, y0 + (y1 - y0) * k, r)) return false;
    }
    return true;
  }

  waypoint(a: Actor, gx: number, gy: number): [number, number] | null {
    const r = a.boss ? 9 : a.radius;
    if (Math.hypot(gx - a.x, gy - a.y) < 260 && this.clearLine(a.x, a.y, gx, gy, r)) return null;
    const f = this.flowTo(Math.floor(gx / T), Math.floor(gy / T));
    const cx = Math.floor(a.x / T);
    const cy = Math.floor(a.y / T);
    if (cx < 0 || cx >= this.w || cy < 0 || cy >= this.h) return null;
    const cur = f[cy][cx];
    let best: [number, number] | null = null;
    let bd = cur >= 0 ? cur : 1 << 30;
    for (const [nx, ny] of [
      [cx + 1, cy],
      [cx - 1, cy],
      [cx, cy + 1],
      [cx, cy - 1],
    ]) {
      if (nx >= 0 && nx < this.w && ny >= 0 && ny < this.h && f[ny][nx] >= 0 && f[ny][nx] < bd) {
        best = [nx, ny];
        bd = f[ny][nx];
      }
    }
    return best ? [best[0] * T + 8, best[1] * T + 9] : null;
  }

  steer(a: Actor, gx: number, gy: number, dt: number): [number, number] {
    a.navT -= dt;
    if (a.navT <= 0) {
      a.navT = 0.2;
      a.navWp = this.waypoint(a, gx, gy);
    }
    if (!a.navWp) return norm(gx - a.x, gy - a.y);
    const [wx, wy] = a.navWp;
    if (Math.hypot(wx - a.x, wy - a.y) < 3) a.navT = 0;
    return norm(wx - a.x, wy - a.y);
  }

  move(a: Actor, dx: number, dy: number): void {
    const r = a.boss ? 9 : a.radius;
    if (dx && !this.blocked(a.x + dx, a.y, r)) a.x += dx;
    if (dy && !this.blocked(a.x, a.y + dy, r)) a.y += dy;
  }

  // ------------------------------------------------------------ events
  ev(event: SimEvent): void {
    this.events.push(event);
  }

  popup(a: Actor, text: string | number, c: RGB): void {
    this.ev({ k: 'pop', x: Math.trunc(a.x), y: Math.trunc(a.y - (a.boss ? 34 : 18)), t: String(text), c });
  }

  sfx(name: string): void {
    this.ev({ k: 'sfx', n: name });
  }

  drainEvents(): SimEvent[] {
    const out = this.events;
    this.events = [];
    return out;
  }

  // ------------------------------------------------------------ combat
  hostile(a: Actor, b: Actor): boolean {
    return a.team !== b.team;
  }

  damage(
    src: Actor,
    tgt: Actor,
    power: number,
    kind: 'mag' | 'phys' | 'melee' = 'mag',
    elems: (string | null | undefined)[] = [],
    effects: Record<string, number> | null = null,
    critOk = false,
    knock: [number, number] = [0, 0],
  ): number {
    if (!tgt.alive) return 0;
    if (tgt.isHero && tgt.hurtT > 0.2) return 0;
    const a = kind === 'phys' || kind === 'melee' ? src.stat('atk') : src.stat('mag');
    const d = kind === 'phys' || kind === 'melee' ? tgt.stat('def') : tgt.stat('res');
    const base = Math.max(power * (a * 2.0 - d), power * a * 0.3);
    let dmg = base * (0.9 + Math.random() * 0.2);
    const crit = critOk && Math.random() < 0.05 + src.stat('agi') / 900;
    if (crit) dmg *= 1.6;

    let mod = 1.0;
    if (tgt.edata) {
      const mods: number[] = [];
      for (const e of elems) {
        if (!e) continue;
        if (tgt.edata.absorb.includes(e)) mods.push(-1.0);
        else if (tgt.edata.weak.includes(e)) mods.push(1.5);
        else if (tgt.edata.resist.includes(e)) mods.push(0.5);
      }
      if (mods.length) {
        const mx = Math.max(...mods);
        mod = mx > 0 ? mx : -1.0;
      }
    }
    if (this.mode === 'arena' && tgt.isHero && src.isHero) dmg *= 0.55;
    if (src.boss && src.eid) dmg *= BOSS_DMG_MULT[src.eid] ?? 1.0;

    const finalDmg = Math.trunc(dmg * mod);
    if (mod < 0) {
      tgt.hp += -finalDmg;
      this.popup(tgt, -finalDmg, [120, 255, 140]);
      return 0;
    }
    const dealt = Math.max(1, finalDmg);
    tgt.hp -= dealt;
    tgt.flash = 0.18;
    tgt.hurtT = 0.12;
    this.popup(tgt, dealt, crit ? [255, 230, 90] : mod > 1 ? [255, 140, 140] : [255, 255, 255]);
    if (crit || tgt.boss) {
      this.ev({ k: 'hitstop', d: crit ? 0.045 : 0.03 });
    }
    if ((knock[0] !== 0 || knock[1] !== 0) && !tgt.boss) {
      tgt.kvx += knock[0];
      tgt.kvy += knock[1];
    }
    if (effects) this.applyEffects(src, tgt, effects, dealt);
    if (tgt.hp <= 0) this.kill(src, tgt);
    return dealt;
  }

  applyEffects(src: Actor, tgt: Actor, eff: Record<string, number>, dmg: number): void {
    const boss = tgt.boss;
    const immune = new Set(tgt.edata ? tgt.edata.immune : tgt.char ? Array.from(tgt.char.immunities()) : []);
    for (const [k, v] of Object.entries(eff)) {
      if (k === 'burn') {
        this.addStatus(tgt, 'burn', v, Math.max(1.0, dmg * (boss ? 0.12 : 0.3)));
      } else if (k === 'poison' && !immune.has('poison')) {
        this.addStatus(tgt, 'poison', v, Math.max(1.0, tgt.maxHp * (boss ? 0.004 : 0.03)));
      } else if (k === 'slow') {
        this.addStatus(tgt, 'slow', v * (boss ? 0.5 : 1.0), 0);
      } else if (k === 'stun' && !immune.has('stun')) {
        this.addStatus(tgt, 'stun', v * (boss ? 0.25 : 1.0), 0);
      } else if (k === 'knock' && !boss) {
        const [dx, dy] = norm(tgt.x - src.x, tgt.y - src.y);
        tgt.kvx += dx * 120 * v;
        tgt.kvy += dy * 120 * v;
      } else if (k === 'drain' && src.alive) {
        src.hp += Math.trunc(dmg * v);
      }
    }
  }

  addStatus(a: Actor, name: string, dur: number, dps: number): void {
    const cur = a.status[name];
    if (cur) {
      cur[0] = Math.max(cur[0], dur);
      cur[1] = Math.max(cur[1], dps);
    } else {
      a.status[name] = [dur, dps, 0];
    }
  }

  heal(src: Actor, tgt: Actor, power: number, regen = 0): void {
    if (!tgt.alive) return;
    const amt = Math.trunc(power * src.stat('mag') * 1.6 * (src.char?.cls === 'cleric' ? 1.3 : 1.0)) + 8;
    tgt.hp += amt;
    this.popup(tgt, amt, [120, 255, 140]);
    this.ev({ k: 'spark', x: Math.trunc(tgt.x), y: Math.trunc(tgt.y - 8), c: [140, 255, 160] });
    if (regen) this.addStatus(tgt, 'regen', regen, amt * 0.15);
  }

  kill(src: Actor, tgt: Actor): void {
    if (tgt.edata && !this.actors.includes(tgt)) return;
    tgt.hp = 0;
    tgt.dead = true;
    tgt.status = {};
    this.sfx('die');
    this.ev({ k: 'burst', x: Math.trunc(tgt.x), y: Math.trunc(tgt.y - 8), c: [255, 255, 255], n: tgt.boss ? 24 : 12 });
    this.ev({ k: 'hitstop', d: tgt.boss ? 0.08 : 0.035 });
    if (tgt.edata) {
      const idx = this.actors.indexOf(tgt);
      if (idx >= 0) this.actors.splice(idx, 1);
      if (tgt.boss) {
        for (const m of this.actors.filter((a) => a.leader === tgt.id)) {
          const mi = this.actors.indexOf(m);
          if (mi >= 0) this.actors.splice(mi, 1);
          m.hp = 0;
          m.dead = true;
          this.ev({ k: 'burst', x: Math.trunc(m.x), y: Math.trunc(m.y - 8), c: [255, 255, 255], n: 12 });
        }
      }
      if (this.mode === 'campaign') this.reward(tgt);
    } else {
      tgt.respawnT = this.mode === 'arena' ? 3.0 : 6.0;
      this.ev({ k: 'msg', t: `${tgt.name} has fallen!` });
      if (this.mode === 'arena' && src.isHero && src !== tgt) {
        src.score += 1;
        this.ev({ k: 'msg', t: `${src.name} defeated ${tgt.name}! (${src.score})` });
        if (src.score >= this.killLimit && !this.winner) {
          this.winner = src.name;
        }
      }
    }
  }

  reward(e: Actor): void {
    const st = this.state;
    const d = e.edata!;
    st.gold += d.gold;
    st.battlesWon += 1;
    if (e.eid) st.bestiary.add(e.eid);
    const xp = Math.trunc(d.xp * XP_MULT);
    for (const m of st.party) {
      const before = m.level;
      m.gainXp(xp);
      if (m.level > before) {
        this.sfx('levelup');
        const hero = this.heroes().find((h) => h.char === m);
        this.ev({ k: 'msg', t: `${m.name} reached level ${m.level}!` });
        if (hero) {
          this.popup(hero, 'LEVEL UP!', [255, 220, 90]);
          hero.refreshSpells();
        }
      }
    }
    for (const [item, chance] of d.drops) {
      if (Math.random() < chance * 0.6) {
        st.addItem(item);
        this.ev({ k: 'pop', x: Math.trunc(e.x), y: Math.trunc(e.y - 30), t: `+${db.ITEMS[item].name}`, c: [150, 220, 255] });
      }
    }
    if (d.gold > 0) {
      this.ev({ k: 'pop', x: Math.trunc(e.x), y: Math.trunc(e.y - 6), t: `+${d.gold}G`, c: [255, 220, 120] });
    }
  }

  // ------------------------------------------------------------ hero actions
  melee(a: Actor): void {
    const cls = a.char?.cls ?? 'warrior';
    a.atkCd = cls === 'warrior' ? 0.34 : cls === 'cleric' ? 0.42 : 0.5;
    a.swingT = 0.18;
    const cx = a.x + a.fx * 13;
    const cy = a.y - 4 + a.fy * 13;
    this.ev({ k: 'slash', x: Math.trunc(cx), y: Math.trunc(cy), fx: a.fx, fy: a.fy });
    this.sfx('miss');
    const elem = a.char?.weaponElement() ?? null;
    let hitAny = false;
    for (const t of [...this.actors]) {
      if (t === a || !t.alive || !this.hostile(a, t)) continue;
      if (Math.hypot(t.x - cx, t.y - 4 - cy) <= 16 + t.radius) {
        hitAny = true;
        this.damage(a, t, 1.0, 'melee', [elem], null, true, [a.fx * 160, a.fy * 160]);
      }
    }
    if (hitAny) this.sfx('hit');
  }

  aimTarget(a: Actor, healOnly = false): Actor | null {
    let best: Actor | null = null;
    let bd = 9e9;
    const pool = this.actors.filter(
      (t) => t !== a && t.alive && (healOnly ? !this.hostile(a, t) && t.hp < t.maxHp : this.hostile(a, t)),
    );
    for (const t of pool) {
      const dx = t.x - a.x;
      const dy = t.y - a.y;
      const d = Math.hypot(dx, dy);
      if (d > 230 || d < 1) continue;
      const cos = (dx * a.fx + dy * a.fy) / d;
      if (cos < (healOnly ? 0.3 : 0.75)) continue;
      const score = healOnly ? (t.hp / Math.max(1, t.maxHp)) * 100 + d * 0.1 : d * (2 - cos);
      if (score < bd) {
        best = t;
        bd = score;
      }
    }
    return best;
  }

  aim(a: Actor, healOnly = false): [number, number] {
    const best = this.aimTarget(a, healOnly);
    if (best) return norm(best.x - a.x, best.y - a.y);
    return [a.fx, a.fy];
  }

  cast(a: Actor, slot: number): boolean {
    const sp = a.char ? a.compiled[slot] : null;
    if (!sp || a.spellCd[slot] > 0 || !a.alive) return false;
    if (a.mp < sp.cost) {
      this.popup(a, 'No MP', [150, 170, 255]);
      return false;
    }
    a.mp -= sp.cost;
    a.spellCd[slot] = sp.cd;
    a.sel = slot;
    a.swingT = 0.15;
    const el0 = sp.els[0];
    const sfxMap: Record<string, string> = { fire: 'fire', ice: 'ice', bolt: 'bolt', life: 'heal' };
    this.sfx(sfxMap[el0] ?? 'magic');
    this.release(a, sp);
    return true;
  }

  release(a: Actor, sp: CompiledSpell, ox?: number, oy?: number, direction?: [number, number]): void {
    const shape = sp.shape;
    const healOnly = sp.heal && !sp.harm;
    const [dx, dy] = direction ?? this.aim(a, healOnly);
    const x0 = ox ?? a.x;
    const y0 = oy ?? a.y - 6;

    if (shape === 'bolt' || shape === 'orb') {
      const n = sp.count;
      for (let i = 0; i < n; i++) {
        const ang = (i - (n - 1) / 2) * 0.26;
        const c = Math.cos(ang);
        const s = Math.sin(ang);
        const vx = dx * c - dy * s;
        const vy = dx * s + dy * c;
        this.projectiles.push(
          new Projectile(a, x0 + vx * 8, y0 + vy * 8, vx * sp.speed, vy * sp.speed, sp, sp.radius || 4, sp.life || 1.0),
        );
      }
    } else if (shape === 'nova') {
      this.area(a, a.x, a.y - 4, sp.radius, sp);
      this.ev({ k: 'ring', x: Math.trunc(a.x), y: Math.trunc(a.y - 4), r: Math.trunc(sp.radius), c: sp.color });
      if (sp.linger) this.zones.push(new Zone(a, a.x, a.y, 20, 2.5, sp, 0.5, 0.3));
    } else if (shape === 'beam') {
      const length = sp.length;
      let ex = x0;
      let ey = y0;
      const step = 4;
      for (let i = 0; i < Math.floor(length / step); i++) {
        const nx = ex + dx * step;
        const ny = ey + dy * step;
        if (this.wallPoint(nx, ny + 6)) break;
        ex = nx;
        ey = ny;
      }
      this.ev({ k: 'beam', x: Math.trunc(x0), y: Math.trunc(y0), x2: Math.trunc(ex), y2: Math.trunc(ey), c: sp.color });
      for (const t of [...this.actors]) {
        if (t === a || !t.alive) continue;
        if (Sim.segDist(t.x, t.y - 6, x0, y0, ex, ey) <= 8 + t.radius) {
          this.affect(a, t, sp);
        }
      }
      if (sp.linger) this.zones.push(new Zone(a, ex, ey + 6, 20, 2.5, sp, 0.5, 0.3));
    } else if (shape === 'wall') {
      const wx = a.x + dx * 36;
      const wy = a.y + dy * 36;
      this.zones.push(new Zone(a, wx, wy, sp.radius, sp.life, sp, sp.tick || 0.5));
    }
  }

  static segDist(px: number, py: number, x1: number, y1: number, x2: number, y2: number): number {
    const vx = x2 - x1;
    const vy = y2 - y1;
    const L = vx * vx + vy * vy;
    const t = L === 0 ? 0 : Math.max(0, Math.min(1, ((px - x1) * vx + (py - y1) * vy) / L));
    return Math.hypot(px - (x1 + vx * t), py - (y1 + vy * t));
  }

  area(a: Actor, x: number, y: number, r: number, sp: CompiledSpell, mult = 1.0): void {
    for (const t of [...this.actors]) {
      if (!t.alive) continue;
      if (Math.hypot(t.x - x, t.y - 4 - y) <= r + t.radius) {
        this.affect(a, t, sp, mult);
      }
    }
  }

  affect(a: Actor, t: Actor, sp: CompiledSpell, mult = 1.0): boolean {
    const friendly = !this.hostile(a, t);
    if (friendly) {
      if (sp.heal) {
        this.heal(a, t, sp.power * mult, sp.effects.regen ?? 0);
        return true;
      }
      return false;
    }
    if (!sp.harm) return false;
    const elems = sp.els.length ? sp.els : sp.elem ? [sp.elem] : [];
    const eff: Record<string, number> = {};
    for (const [k, v] of Object.entries(sp.effects)) {
      if (k !== 'heal' && k !== 'regen') eff[k] = v;
    }
    this.damage(a, t, sp.power * mult, 'mag', elems, eff, false, [0, 0]);
    if (sp.chain && mult >= 0.69) {
      this.chain(a, t, sp, sp.chain);
    }
    return true;
  }

  chain(a: Actor, first: Actor, sp: CompiledSpell, n: number): void {
    const hit = new Set<Actor>([first]);
    let cur = first;
    for (let i = 0; i < n; i++) {
      let nxt: Actor | null = null;
      let bd = 80;
      for (const t of this.actors) {
        if (hit.has(t) || !t.alive || !this.hostile(a, t)) continue;
        const d = dist(cur, t);
        if (d < bd) {
          nxt = t;
          bd = d;
        }
      }
      if (!nxt) return;
      this.ev({ k: 'beam', x: Math.trunc(cur.x), y: Math.trunc(cur.y - 8), x2: Math.trunc(nxt.x), y2: Math.trunc(nxt.y - 8), c: sp.color });
      hit.add(nxt);
      this.affect(a, nxt, { ...sp, chain: 0 }, 0.7);
      cur = nxt;
    }
  }

  // ------------------------------------------------------------ step
  step(dt: number): void {
    this.time += dt;
    for (const a of [...this.actors]) {
      this.stepActor(a, dt);
    }
    this.stepProjectiles(dt);
    this.stepZones(dt);
    for (const inp of this.inputs.values()) inp.clearEdges();
    if (this.mode === 'campaign') {
      const heroes = this.heroes();
      if (heroes.length > 0 && heroes.every((h) => !h.alive)) {
        this.gameOver = true;
      }
    }
  }

  private stepActor(a: Actor, dt: number): void {
    a.flash = Math.max(0, a.flash - dt);
    a.hurtT = Math.max(0, a.hurtT - dt);
    a.atkCd = Math.max(0, a.atkCd - dt);
    a.swingT = Math.max(0, a.swingT - dt);
    a.dashCd = Math.max(0, a.dashCd - dt);
    for (let i = 0; i < 4; i++) a.spellCd[i] = Math.max(0, a.spellCd[i] - dt);

    if (a.isHero && a.hp <= 0 && !a.dead) {
      a.dead = true;
      a.respawnT = 6.0;
    }
    if (a.dead) {
      if (a.isHero) {
        a.respawnT -= dt;
        if (a.respawnT <= 0) this.respawn(a);
      }
      return;
    }

    for (const name of Object.keys(a.status)) {
      const s = a.status[name];
      s[0] -= dt;
      if (s[1]) {
        s[2] += dt;
        if (s[2] >= 0.5) {
          s[2] -= 0.5;
          const amt = Math.max(1, Math.trunc(s[1] * 0.5));
          if (name === 'regen') {
            a.hp += amt;
          } else {
            a.hp -= amt;
            this.popup(a, amt, name === 'poison' ? [200, 140, 255] : [255, 150, 60]);
            if (a.hp <= 0) {
              this.kill(a, a);
              return;
            }
          }
        }
      }
      if (s[0] <= 0) delete a.status[name];
    }

    if (a.char) {
      const regen = (0.6 + a.maxMp * 0.018) * (this.mode === 'arena' ? 2.5 : 1.0);
      a.mpAcc += regen * dt;
      if (a.mpAcc >= 1) {
        const whole = Math.trunc(a.mpAcc);
        a.mp += whole;
        a.mpAcc -= whole;
      }
    }

    if (a.kvx || a.kvy) {
      this.move(a, a.kvx * dt, a.kvy * dt);
      a.kvx *= 0.82;
      a.kvy *= 0.82;
      if (Math.abs(a.kvx) < 4 && Math.abs(a.kvy) < 4) {
        a.kvx = 0;
        a.kvy = 0;
      }
    }

    if ('stun' in a.status) {
      a.moving = false;
      return;
    }

    const speedMult = 'slow' in a.status ? 0.5 : 1.0;
    if (a.pid !== null && this.inputs.has(a.pid)) {
      this.stepPlayer(a, this.inputs.get(a.pid)!, dt, speedMult);
    } else if (a.isHero) {
      this.stepAlly(a, dt, speedMult);
    } else {
      this.stepEnemy(a, dt, speedMult);
    }
  }

  respawn(a: Actor): void {
    a.dead = false;
    if (this.mode === 'arena') {
      a.char?.fullRestore();
      if (this.arenaSpawns.length) {
        const [tx, ty] = this.arenaSpawns[Math.floor(Math.random() * this.arenaSpawns.length)];
        a.x = tx * T + 8;
        a.y = ty * T + 10;
      }
    } else {
      const alive = this.heroes().filter((h) => h.alive && h !== a);
      a.hp = Math.max(1, Math.trunc(a.maxHp * 0.3));
      if (alive.length) {
        a.x = alive[0].x;
        a.y = alive[0].y;
      }
    }
    a.hurtT = 1.5;
    this.ev({ k: 'ring', x: Math.trunc(a.x), y: Math.trunc(a.y - 4), r: 18, c: [255, 255, 200] });
  }

  private stepPlayer(a: Actor, inp: Inp, dt: number, speedMult: number): void {
    const mx = inp.mx;
    const my = inp.my;
    a.sel = inp.sel;
    if (inp.dash && a.dashCd <= 0 && (mx || my)) {
      a.dashT = 0.17;
      a.dashCd = 0.7;
      a.hurtT = Math.max(a.hurtT, 0.25);
      this.sfx('run');
    }
    const moving = Boolean(mx || my);
    if (moving) {
      const [nx, ny] = norm(mx, my);
      a.fx = nx;
      a.fy = ny;
      a.dir = dirName(nx, ny);
      const sp = HERO_SPEED * speedMult * (a.dashT > 0 ? 2.9 : 1.0);
      this.move(a, nx * sp * dt, ny * sp * dt);
      a.anim += dt * 8;
    }
    a.dashT = Math.max(0, a.dashT - dt);
    a.moving = moving;
    if (inp.atk && a.atkCd <= 0) this.melee(a);
    if (inp.cast !== null) this.cast(a, inp.cast);
    if (inp.pot) {
      this.quaff(a, a.maxHp - a.hp > 120 ? ['hi_potion', 'potion'] : ['potion', 'hi_potion'], 'heal');
    }
    if (inp.eth) {
      this.quaff(a, ['ether', 'hi_ether'], 'mp');
    }
  }

  quaff(a: Actor, order: string[], kind: 'heal' | 'mp'): void {
    if (this.mode === 'arena') return;
    const st = this.state;
    for (const item of order) {
      if (st.has(item)) {
        const val = Number(db.ITEMS[item].effect?.[1] ?? 0);
        st.removeItem(item);
        if (kind === 'heal') {
          a.hp += val;
          this.popup(a, val, [120, 255, 140]);
        } else {
          a.mp += val;
          this.popup(a, `${val} MP`, [120, 170, 255]);
        }
        this.sfx('heal');
        return;
      }
    }
    this.popup(a, 'None left', [200, 200, 200]);
  }

  private stepAlly(a: Actor, dt: number, speedMult: number): void {
    if (this.mode === 'arena') {
      this.stepBot(a, dt, speedMult);
      return;
    }
    const leaders = this.heroes().filter((h) => h.pid !== null && h.alive);
    const fallback = this.heroes().filter((h) => h.alive);
    const leader = leaders[0] ?? fallback[0];
    if (!leader || leader === a) return;
    if (dist(a, leader) > 220) {
      a.x = leader.x;
      a.y = leader.y;
    }
    const foes = this.actors.filter((e) => e.edata && e.alive && dist(e, leader) < 150);
    const hurt = this.heroes().filter((h) => h.alive && h.hp < h.maxHp * 0.55);
    a.aiT -= dt;
    let target: Actor | null = null;

    if (a.aiT <= 0) {
      a.aiT = 0.25 + Math.random() * 0.25;
      const healSlots = a.compiled
        .map((s, i) => (s && s.heal && a.spellCd[i] <= 0 && a.mp >= s.cost ? i : -1))
        .filter((i) => i >= 0);
      if (hurt.length && healSlots.length) {
        const h = hurt.reduce((best, cur) => (cur.hp / cur.maxHp < best.hp / best.maxHp ? cur : best));
        [a.fx, a.fy] = norm(h.x - a.x, h.y - a.y);
        this.cast(a, healSlots[0]);
      } else if (foes.length) {
        target = foes.reduce((best, cur) => (dist(a, cur) < dist(a, best) ? cur : best));
        [a.fx, a.fy] = norm(target.x - a.x, target.y - a.y);
        a.dir = dirName(a.fx, a.fy);
        const harm = a.compiled
          .map((s, i) => (s && s.harm && a.spellCd[i] <= 0 && a.mp >= s.cost + 4 ? i : -1))
          .filter((i) => i >= 0);
        const d = dist(a, target);
        if (harm.length && d < 150 && Math.random() < (a.char!.cls === 'mage' ? 0.8 : 0.35)) {
          const bestSlot = harm.reduce((best, i) => (a.compiled[i]!.power > a.compiled[best]!.power ? i : best));
          this.cast(a, bestSlot);
        } else if (d < 26 && a.atkCd <= 0) {
          this.melee(a);
        }
      }
    }

    let goal: [number, number];
    let keep: number;
    if (foes.length && a.char!.cls !== 'mage') {
      target = foes.reduce((best, cur) => (dist(a, cur) < dist(a, best) ? cur : best));
      goal = [target.x, target.y];
      keep = 18;
    } else if (foes.length) {
      target = foes.reduce((best, cur) => (dist(a, cur) < dist(a, best) ? cur : best));
      const ang = Math.atan2(a.y - target.y, a.x - target.x);
      goal = [target.x + Math.cos(ang) * 80, target.y + Math.sin(ang) * 80];
      keep = 8;
    } else {
      const companions = this.heroes().filter((h) => h.pid === null);
      const idx = Math.max(0, companions.indexOf(a));
      const ang = Math.atan2(leader.fy, leader.fx) + Math.PI + (idx - 0.5) * 0.9;
      goal = [leader.x + Math.cos(ang) * 20, leader.y + Math.sin(ang) * 16];
      keep = 6;
    }

    const dx = goal[0] - a.x;
    const dy = goal[1] - a.y;
    const d = Math.hypot(dx, dy);
    if (d > keep) {
      const [nx, ny] = d > 24 ? this.steer(a, goal[0], goal[1], dt) : [dx / d, dy / d];
      const sp = HERO_SPEED * 0.95 * speedMult;
      this.move(a, nx * sp * dt, ny * sp * dt);
      if (!target) {
        a.fx = nx;
        a.fy = ny;
        a.dir = dirName(nx, ny);
      }
      a.anim += dt * 8;
      a.moving = true;
    } else {
      a.moving = false;
    }
  }

  private stepBot(a: Actor, dt: number, speedMult: number): void {
    const foes = this.heroes().filter((t) => t.alive && this.hostile(a, t));
    if (!foes.length) return;
    const t = foes.reduce((best, cur) => (dist(a, cur) < dist(a, best) ? cur : best));
    const d = dist(a, t);
    [a.fx, a.fy] = norm(t.x - a.x, t.y - a.y);
    a.dir = dirName(a.fx, a.fy);
    a.aiT -= dt;
    if (a.aiT <= 0) {
      a.aiT = 0.3 + Math.random() * 0.4;
      if (a.hp < a.maxHp * 0.4) {
        const heal = a.compiled.map((s, i) => (s && s.heal && a.spellCd[i] <= 0 && a.mp >= s.cost ? i : -1)).filter((i) => i >= 0);
        if (heal.length) {
          this.cast(a, heal[0]);
          return;
        }
      }
      const harm = a.compiled.map((s, i) => (s && s.harm && a.spellCd[i] <= 0 && a.mp >= s.cost ? i : -1)).filter((i) => i >= 0);
      if (harm.length && d < 170) {
        this.cast(a, harm[Math.floor(Math.random() * harm.length)]);
      } else if (d < 24 && a.atkCd <= 0) {
        this.melee(a);
      }
    }
    const want = a.char!.cls === 'warrior' ? 20 : 90;
    if (Math.abs(d - want) > 10) {
      const sgn = d > want ? 1 : -1;
      const strafe = Math.sin(this.time * 1.7 + a.id);
      const mx = a.fx * sgn - a.fy * strafe * 0.6;
      const my = a.fy * sgn + a.fx * strafe * 0.6;
      const [nx, ny] = norm(mx, my);
      this.move(a, nx * HERO_SPEED * 0.85 * speedMult * dt, ny * HERO_SPEED * 0.85 * speedMult * dt);
      a.anim += dt * 8;
      a.moving = true;
    } else {
      a.moving = false;
    }
  }

  private stepEnemy(e: Actor, dt: number, speedMult: number): void {
    const heroes = this.heroes().filter((h) => h.alive);
    if (!heroes.length) return;
    const tgt = heroes.reduce((best, cur) => (dist(e, cur) < dist(e, best) ? cur : best));
    const d = dist(e, tgt);
    const rng = e.boss ? 160 : 105;
    if (d < rng || e.aggro) e.aggro = true;
    const speed = (32 + Math.min(55, e.edata!.agi * 1.6)) * speedMult * (e.boss ? 0.75 : 1.0);

    if (!e.aggro) {
      e.aiT -= dt;
      if (e.aiT <= 0) {
        e.aiT = 1.0 + Math.random() * 1.5;
        const dirs: [number, number][] = [
          [0, 0],
          [1, 0],
          [-1, 0],
          [0, 1],
          [0, -1],
        ];
        e.wander = dirs[Math.floor(Math.random() * dirs.length)];
      }
      if (e.wander[0] !== 0 || e.wander[1] !== 0) {
        this.move(e, e.wander[0] * speed * 0.4 * dt, e.wander[1] * speed * 0.4 * dt);
        e.dir = dirName(e.wander[0], e.wander[1]);
        e.anim += dt * 5;
      }
      return;
    }

    if (d > 400) {
      e.aggro = false;
      return;
    }

    [e.fx, e.fy] = norm(tgt.x - e.x, tgt.y - e.y);
    e.dir = dirName(e.fx, e.fy);

    if (e.windup > 0) {
      e.windup -= dt;
      if (e.windup <= 0) {
        const reach = e.radius + tgt.radius + 12;
        if (dist(e, tgt) <= reach) {
          this.damage(e, tgt, 1.0, 'phys', [], null, false, [e.fx * 120, e.fy * 120]);
          this.sfx('hit');
        }
      }
      return;
    }

    if (e.ai === 'boss') {
      this.bossAi(e, tgt, d, dt, speed);
      return;
    }

    if (e.ai === 'caster') {
      const want = 85;
      if (d < want - 15) {
        this.move(e, -e.fx * speed * dt, -e.fy * speed * dt);
      } else if (d > want + 25) {
        const [mx, my] = this.steer(e, tgt.x, tgt.y, dt);
        this.move(e, mx * speed * dt, my * speed * dt);
      }
      e.anim += dt * 5;
      if (e.atkCd <= 0 && d < 170) {
        e.atkCd = 1.8 + Math.random() * 0.8;
        const sp = enemySpell(e.mskill);
        this.release(e, { ...sp, speed: 125, radius: 4, life: 1.7 }, undefined, undefined, [e.fx, e.fy]);
      }
      return;
    }

    if (d > e.radius + tgt.radius + 4) {
      const [mx, my] = this.steer(e, tgt.x, tgt.y, dt);
      this.move(e, mx * speed * dt, my * speed * dt);
      e.anim += dt * 6;
    } else if (e.atkCd <= 0) {
      e.windup = 0.28;
      e.flash = 0.1;
      e.atkCd = 1.0 + Math.random() * 0.4;
    }
  }

  private bossAi(e: Actor, tgt: Actor, d: number, dt: number, speed: number): void {
    if (e.chargeWind > 0) {
      e.chargeWind -= dt;
      if (e.chargeWind <= 0) e.chargeT = 0.55;
      return;
    }
    if (e.chargeT > 0) {
      e.chargeT -= dt;
      this.move(e, e.cfx * 190 * dt, e.cfy * 190 * dt);
      for (const h of this.heroes()) {
        if (h.alive && dist(e, h) < e.radius + h.radius + 4 && h.hurtT <= 0) {
          this.damage(e, h, 1.3, 'phys', [], null, false, [e.cfx * 200, e.cfy * 200]);
          h.hurtT = 0.5;
        }
      }
      return;
    }
    if (d > e.radius + tgt.radius + 6) {
      const [mx, my] = this.steer(e, tgt.x, tgt.y, dt);
      this.move(e, mx * speed * dt, my * speed * dt);
      e.anim += dt * 4;
    } else if (e.atkCd <= 0) {
      e.windup = 0.35;
      e.flash = 0.15;
      e.atkCd = 1.1;
      return;
    }
    e.aiT -= dt;
    if (e.aiT > 0) return;
    const hpFrac = e.hp / e.eMax;
    e.aiT = hpFrac > 0.5 ? 2.6 : 1.9;
    const skills = e.edata!.skills.map(([s]) => s);
    const elemSk = skills.filter((s) => db.SKILLS[s]?.element && ['mag', 'drain'].includes(db.SKILLS[s].kind));
    const sk = elemSk.length ? elemSk[Math.floor(Math.random() * elemSk.length)] : null;
    const moves = ['volley', 'nova', 'charge', ...(e.minions.length ? ['summon'] : [])];
    if (skills.some((s) => db.SKILLS[s]?.kind === 'heal') && hpFrac < 0.4) moves.push('heal');
    const mv = moves[e.pattern % moves.length];
    e.pattern += 1;
    const sp = enemySpell(sk);

    if (mv === 'volley') {
      const n = hpFrac > 0.5 ? 5 : 7;
      for (let i = 0; i < n; i++) {
        const ang = Math.atan2(e.fy, e.fx) + (i - (n - 1) / 2) * 0.22;
        this.release(e, { ...sp, speed: 130, radius: 5, life: 2.0 }, e.x, e.y - 14, [Math.cos(ang), Math.sin(ang)]);
      }
      this.sfx('magic');
    } else if (mv === 'nova') {
      const n = hpFrac > 0.5 ? 12 : 16;
      for (let i = 0; i < n; i++) {
        const ang = (i * Math.PI * 2) / n + this.time;
        this.release(e, { ...sp, speed: 95, radius: 5, life: 2.4 }, e.x, e.y - 14, [Math.cos(ang), Math.sin(ang)]);
      }
      this.ev({ k: 'ring', x: Math.trunc(e.x), y: Math.trunc(e.y - 10), r: 30, c: sp.color });
      this.sfx('magic');
    } else if (mv === 'charge') {
      e.chargeWind = CHARGE_WIND;
      e.cfx = e.fx;
      e.cfy = e.fy;
      e.flash = CHARGE_WIND;
      const reach = 190 * 0.55;
      this.ev({
        k: 'warn',
        x: Math.trunc(e.x),
        y: Math.trunc(e.y - 6),
        x2: Math.trunc(e.x + e.cfx * reach),
        y2: Math.trunc(e.y - 6 + e.cfy * reach),
        d: CHARGE_WIND,
        w: Math.trunc(e.radius * 2),
      });
      this.sfx('encounter');
    } else if (mv === 'summon') {
      const aliveMin = this.enemies().filter((a) => !a.boss);
      if (aliveMin.length < 4) {
        for (let i = 0; i < 2; i++) {
          const eid = e.minions[Math.floor(Math.random() * e.minions.length)];
          const ang = Math.random() * Math.PI * 2;
          const x = e.x + Math.cos(ang) * 30;
          const y = e.y + Math.sin(ang) * 20;
          if (!this.blocked(x, y, 6)) {
            const m = this.makeEnemy(eid, x, y);
            m.aggro = true;
            m.leader = e.id;
            this.ev({ k: 'ring', x: Math.trunc(x), y: Math.trunc(y - 6), r: 14, c: [200, 120, 255] });
          }
        }
      }
    } else if (mv === 'heal') {
      const amt = Math.trunc(e.eMax * 0.08);
      e.hp += amt;
      this.popup(e, amt, [120, 255, 140]);
      this.sfx('heal');
    }
  }

  private stepProjectiles(dt: number): void {
    for (const p of this.projectiles) {
      const sp = p.spell;
      if (sp.homing) {
        let best: Actor | null = null;
        let bd = 160;
        for (const t of this.actors) {
          if (t.alive && this.hostile(p.owner, t) && !p.hit.has(t)) {
            const d = Math.hypot(t.x - p.x, t.y - 6 - p.y);
            if (d < bd) {
              best = t;
              bd = d;
            }
          }
        }
        const spd = Math.hypot(p.vx, p.vy);
        if (best && spd > 1e-6) {
          const [dx, dy] = norm(best.x - p.x, best.y - 6 - p.y);
          const k = Math.min(1.0, sp.homing * dt);
          const [nx, ny] = norm((p.vx / spd) * (1 - k) + dx * k, (p.vy / spd) * (1 - k) + dy * k);
          p.vx = nx * spd;
          p.vy = ny * spd;
        }
      }
      p.x += p.vx * dt;
      p.y += p.vy * dt;
      p.life -= dt;
      if (p.life <= 0 || this.wallPoint(p.x, p.y + 6)) {
        this.endProjectile(p);
        continue;
      }
      for (const t of [...this.actors]) {
        if (t === p.owner || !t.alive || p.hit.has(t)) continue;
        if (Math.hypot(t.x - p.x, t.y - 6 - p.y) > p.radius + t.radius + 2) continue;
        const friendly = !this.hostile(p.owner, t);
        if (friendly && !sp.heal) continue;
        if (!friendly && !sp.harm) continue;
        p.hit.add(t);
        if (sp.explode) {
          this.endProjectile(p);
          break;
        }
        this.affect(p.owner, t, sp, p.powerMult);
        this.ev({ k: 'spark', x: Math.trunc(p.x), y: Math.trunc(p.y), c: p.color });
        if (p.pierce > 0) {
          p.pierce -= 1;
        } else {
          this.endProjectile(p, false);
          break;
        }
      }
    }
    this.projectiles = this.projectiles.filter((p) => !p.dead);
  }

  private endProjectile(p: Projectile, explode = true): void {
    if (p.dead) return;
    p.dead = true;
    const sp = p.spell;
    if (explode && sp.explode) {
      this.ev({ k: 'ring', x: Math.trunc(p.x), y: Math.trunc(p.y), r: Math.trunc(sp.explode), c: p.color });
      this.area(p.owner, p.x, p.y, sp.explode, sp, p.powerMult);
      this.sfx(sp.els.includes('fire') ? 'fire' : 'magic');
    }
    if (sp.linger) {
      this.zones.push(new Zone(p.owner, p.x, p.y + 6, 18, 2.5, sp, 0.5, 0.3));
    }
    this.ev({ k: 'spark', x: Math.trunc(p.x), y: Math.trunc(p.y), c: p.color });
  }

  private stepZones(dt: number): void {
    for (const z of this.zones) {
      z.life -= dt;
      z.acc += dt;
      if (z.acc >= z.tick) {
        z.acc -= z.tick;
        if (this.actors.includes(z.owner) || z.owner.isHero) {
          this.area(z.owner, z.x, z.y - 4, z.radius, z.spell, z.powerMult);
        }
      }
    }
    this.zones = this.zones.filter((z) => z.life > 0);
  }

  // ------------------------------------------------------------ snapshot & hud
  snapshot(): Snapshot {
    const actors: SnapshotActor[] = this.actors.map((a) => {
      const flags =
        (a.flash > 0 ? 1 : 0) |
        (a.dead ? 2 : 0) |
        (a.boss ? 4 : 0) |
        (a.swingT > 0 ? 8 : 0) |
        (a.hurtT > 0.3 ? 16 : 0) |
        (a.windup > 0 || a.chargeWind > 0 ? 32 : 0);
      const st = Object.keys(a.status)
        .map((k) => k[0])
        .join('');
      return {
        id: a.id,
        kind: a.isHero ? 0 : 1,
        sprite: a.sprite,
        x: Math.round(a.x * 10) / 10,
        y: Math.round(a.y * 10) / 10,
        dir: a.dir,
        frame: a.moving ? Math.trunc(a.anim) % 4 : 0,
        hp: a.hp,
        maxHp: a.maxHp,
        flags,
        name: a.name,
        palette: a.palette,
        status: st,
        pid: a.pid ?? -1,
        score: a.score,
      };
    });
    const proj = this.projectiles.map((p) => ({
      x: Math.round(p.x * 10) / 10,
      y: Math.round(p.y * 10) / 10,
      r: p.radius,
      c: p.color,
      shape: p.shape,
    }));
    const zones = this.zones.map((z) => ({
      x: Math.round(z.x),
      y: Math.round(z.y),
      r: Math.trunc(z.radius),
      c: z.color,
      lifeFrac: Math.round((z.life / z.maxLife) * 100) / 100,
    }));
    const party: SnapshotParty[] = this.heroes().map((h) => ({
      name: h.name,
      hp: h.hp,
      maxHp: h.maxHp,
      mp: h.mp,
      maxMp: h.maxMp,
      level: h.char!.level,
      pid: h.pid ?? -1,
      sprite: h.sprite,
      dead: h.dead,
      respawnT: Math.round(h.respawnT * 10) / 10,
    }));
    return {
      map: this.map?.id ?? null,
      mode: this.mode,
      actors,
      proj,
      zones,
      party,
      hidden: Array.from(this.hidden).sort(),
      winner: this.winner,
    };
  }

  hudFor(pid: number): HudData | null {
    const a = this.player(pid);
    if (!a) return null;
    const slots = a.compiled.map((sp, i) =>
      sp ? { name: sp.name, cost: sp.cost, cdFrac: Math.round((a.spellCd[i] / Math.max(0.01, sp.cd)) * 100) / 100, color: sp.color } : null,
    );
    const sp = a.compiled[a.sel];
    const tgt = a.alive && sp && sp.shape !== 'nova' ? this.aimTarget(a, sp.heal && !sp.harm) : null;
    const st = this.state;
    return {
      id: a.id,
      slots,
      sel: a.sel,
      pot: st.count('potion') + st.count('hi_potion'),
      eth: st.count('ether') + st.count('hi_ether'),
      gold: st.gold,
      dash: Math.round(a.dashCd * 100) / 100,
      aim: tgt ? tgt.id : null,
    };
  }
}
