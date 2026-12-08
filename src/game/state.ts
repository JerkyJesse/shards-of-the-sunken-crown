/** Persistent game state: party, inventory, flags, quests, save/load via localStorage. */
import * as db from './db';
import type { ClassKey, HeroId, ItemType, StatKey } from './db';
import { MAX_LEVEL, MAX_PARTY, VERSION } from './settings';
import { compileSpell, DEFAULT_SPELLS, makeSpell, type SpellDef } from './spells';
import { getMap, MAP_BUILDERS, type DirName } from './worldData';

export interface CharacterData {
  id: HeroId;
  name?: string;
  level: number;
  xp: number;
  hp: number;
  mp: number;
  equip: { weapon: string | null; armor: string | null; acc: string | null };
  status: string[];
  spells: (SpellDef | null)[];
}

export class Character {
  id: HeroId;
  name: string;
  cls: ClassKey;
  sprite: string;
  level: number;
  xp: number;
  equip: { weapon: string | null; armor: string | null; acc: string | null };
  status: Set<string>;
  spells: (SpellDef | null)[];
  hp: number;
  mp: number;

  constructor(hid: HeroId, level?: number) {
    const info = db.HEROES[hid];
    this.id = hid;
    this.name = info.name;
    this.cls = info.cls;
    this.sprite = info.sprite;
    this.level = level ?? info.level;
    this.xp = db.xpForLevel(this.level);
    this.equip = { ...info.equip };
    this.status = new Set();
    this.spells = DEFAULT_SPELLS[this.cls].map((s) => (s ? makeSpell(s.els, s.shape, s.mods) : null));
    this.hp = this.maxHp;
    this.mp = this.maxMp;
  }

  baseStat(stat: StatKey): number {
    const c = db.CLASSES[this.cls];
    return Math.trunc(c.base[stat] + c.growth[stat] * (this.level - 1));
  }

  gearBonus(stat: StatKey): number {
    let total = 0;
    for (const item of Object.values(this.equip)) {
      if (item && db.ITEMS[item]?.stats?.[stat]) {
        total += db.ITEMS[item].stats![stat]!;
      }
    }
    return total;
  }

  stat(stat: StatKey): number {
    return this.baseStat(stat) + this.gearBonus(stat);
  }

  get maxHp(): number {
    return this.stat('hp');
  }

  get maxMp(): number {
    return this.stat('mp');
  }

  get alive(): boolean {
    return this.hp > 0;
  }

  immunities(): Set<string> {
    const out = new Set<string>();
    for (const item of Object.values(this.equip)) {
      if (item && db.ITEMS[item]?.immune) {
        for (const im of db.ITEMS[item].immune!) out.add(im);
      }
    }
    return out;
  }

  weaponElement(): string | null {
    const w = this.equip.weapon;
    return w ? db.ITEMS[w]?.element ?? null : null;
  }

  canEquip(itemId: string): boolean {
    const it = db.ITEMS[itemId];
    return Boolean(it && it.cat && db.CLASSES[this.cls].gear.includes(it.cat));
  }

  xpToNext(): number {
    if (this.level >= MAX_LEVEL) return 0;
    return db.xpForLevel(this.level + 1) - this.xp;
  }

  gainXp(amount: number): number[] {
    if (!this.alive) return [];
    this.xp += amount;
    const ups: number[] = [];
    while (this.level < MAX_LEVEL && this.xp >= db.xpForLevel(this.level + 1)) {
      const oldHp = this.maxHp;
      const oldMp = this.maxMp;
      this.level += 1;
      this.hp += this.maxHp - oldHp;
      this.mp += this.maxMp - oldMp;
      ups.push(this.level);
    }
    return ups;
  }

  clamp(): void {
    this.hp = Math.max(0, Math.min(this.hp, this.maxHp));
    this.mp = Math.max(0, Math.min(this.mp, this.maxMp));
  }

  fullRestore(): void {
    this.hp = this.maxHp;
    this.mp = this.maxMp;
    this.status.clear();
  }

  toDict(): CharacterData {
    return {
      id: this.id,
      name: this.name,
      level: this.level,
      xp: this.xp,
      hp: this.hp,
      mp: this.mp,
      equip: { ...this.equip },
      status: Array.from(this.status).sort(),
      spells: this.spells.map((s) => (s ? { els: [...s.els], shape: s.shape, mods: [...s.mods] } : null)),
    };
  }

  static fromDict(d: CharacterData): Character {
    if (!d || typeof d !== 'object' || !(d.id in db.HEROES)) {
      throw new Error(`Invalid hero id: ${d?.id}`);
    }
    const lvl = Math.max(1, Math.min(MAX_LEVEL, Math.trunc(d.level)));
    const c = new Character(d.id, lvl);
    if (d.name) c.name = d.name;
    c.xp = Math.max(0, Math.trunc(d.xp));
    c.equip = {
      weapon: d.equip?.weapon && d.equip.weapon in db.ITEMS ? d.equip.weapon : null,
      armor: d.equip?.armor && d.equip.armor in db.ITEMS ? d.equip.armor : null,
      acc: d.equip?.acc && d.equip.acc in db.ITEMS ? d.equip.acc : null,
    };
    c.status = new Set(Array.isArray(d.status) ? d.status : []);
    if (Array.isArray(d.spells)) {
      const slots: (SpellDef | null)[] = [];
      for (const s of d.spells.slice(0, 4)) {
        if (!s) slots.push(null);
        else {
          const comp = compileSpell(s);
          slots.push(comp ? makeSpell(comp.els, comp.shape, comp.mods) : null);
        }
      }
      while (slots.length < 4) slots.push(null);
      c.spells = slots;
    }
    c.hp = Math.max(0, Math.trunc(d.hp));
    c.mp = Math.max(0, Math.trunc(d.mp));
    c.clamp();
    return c;
  }
}

export interface SaveData {
  version: string;
  save_version: number;
  party: CharacterData[];
  inventory: Record<string, number>;
  gold: number;
  flags: string[];
  counters: Record<string, number>;
  quests: Record<string, number>;
  map_id: string;
  pos: [number, number];
  facing: DirName;
  play_time: number;
  steps: number;
  opened: string[];
  battles_won: number;
  bestiary: string[];
  saved_at: string;
}

export class GameState {
  party: Character[];
  inventory: Record<string, number>;
  gold: number;
  flags: Set<string>;
  counters: Record<string, number>;
  quests: Record<string, number>;
  mapId: string;
  pos: [number, number];
  facing: DirName;
  playTime: number;
  steps: number;
  opened: Set<string>;
  battlesWon: number;
  bestiary: Set<string>;

  constructor() {
    this.party = [new Character('kael')];
    this.inventory = {
      potion: 3,
      antidote: 1,
      old_map: 1,
      rune_fire: 1,
      rune_life: 1,
      form_bolt: 1,
      form_nova: 1,
    };
    this.gold = 80;
    this.flags = new Set();
    this.counters = {};
    this.quests = {};
    this.mapId = 'brinehollow';
    this.pos = [14, 13];
    this.facing = 'down';
    this.playTime = 0;
    this.steps = 0;
    this.opened = new Set();
    this.battlesWon = 0;
    this.bestiary = new Set();
  }

  addItem(item: string, n = 1): void {
    const next = (this.inventory[item] ?? 0) + n;
    if (next <= 0) delete this.inventory[item];
    else this.inventory[item] = next;
  }

  removeItem(item: string, n = 1): void {
    this.addItem(item, -n);
  }

  has(item: string, n = 1): boolean {
    return (this.inventory[item] ?? 0) >= n;
  }

  count(item: string): number {
    return this.inventory[item] ?? 0;
  }

  itemsOf(...types: ItemType[]): [string, number][] {
    return Object.entries(this.inventory)
      .filter(([k]) => db.ITEMS[k] && types.includes(db.ITEMS[k].type))
      .sort(([a], [b]) => db.ITEMS[a].name.localeCompare(db.ITEMS[b].name));
  }

  member(hid: string): Character | null {
    return this.party.find((m) => m.id === hid) ?? null;
  }

  recruit(hid: HeroId): Character | null {
    if (this.member(hid) || this.party.length >= MAX_PARTY) return null;
    const avg = Math.max(1, Math.round(this.party.reduce((s, m) => s + m.level, 0) / this.party.length));
    const c = new Character(hid, Math.max(db.HEROES[hid].level, avg));
    this.party.push(c);
    return c;
  }

  aliveMembers(): Character[] {
    return this.party.filter((m) => m.alive);
  }

  allDead(): boolean {
    return this.aliveMembers().length === 0;
  }

  restoreAll(): void {
    for (const m of this.party) m.fullRestore();
  }

  shards(): number {
    let n = 0;
    for (let i = 1; i <= 5; i++) {
      if (this.has(`shard_${i}`)) n++;
    }
    return n;
  }

  setQuest(qid: string, stage: number): void {
    this.quests[qid] = stage;
  }

  questStage(qid: string): number {
    return qid in this.quests ? this.quests[qid] : -1;
  }

  check(cond?: string | null): boolean {
    if (!cond) return true;
    if (cond.includes('&')) {
      return cond.split('&').every((c) => this.check(c.trim()));
    }
    if (cond.startsWith('!')) {
      return !this._check(cond.slice(1));
    }
    return this._check(cond);
  }

  private _check(cond: string): boolean {
    if (cond.startsWith('item:')) return this.has(cond.slice(5));
    if (cond.startsWith('party:')) return this.member(cond.slice(6)) !== null;
    if (cond.startsWith('shards>=')) return this.shards() >= parseInt(cond.slice(8), 10);
    if (cond.startsWith('gold>=')) return this.gold >= parseInt(cond.slice(6), 10);
    if (cond.startsWith('quest:')) {
      const body = cond.slice(6);
      for (const op of ['>=', '==', '<'] as const) {
        if (body.includes(op)) {
          const [qid, rawN] = body.split(op);
          const st = this.questStage(qid);
          const n = parseInt(rawN, 10);
          return op === '>=' ? st >= n : op === '==' ? st === n : st < n;
        }
      }
      return this.questStage(body) >= 0;
    }
    return this.flags.has(cond);
  }

  toDict(): SaveData {
    const now = new Date();
    const pad = (v: number) => String(v).padStart(2, '0');
    const savedAt = `${now.getFullYear()}-${pad(now.getMonth() + 1)}-${pad(now.getDate())} ${pad(now.getHours())}:${pad(now.getMinutes())}`;
    return {
      version: VERSION,
      save_version: 2,
      party: this.party.map((m) => m.toDict()),
      inventory: { ...this.inventory },
      gold: this.gold,
      flags: Array.from(this.flags).sort(),
      counters: { ...this.counters },
      quests: { ...this.quests },
      map_id: this.mapId,
      pos: [this.pos[0], this.pos[1]],
      facing: this.facing,
      play_time: this.playTime,
      steps: this.steps,
      opened: Array.from(this.opened).sort(),
      battles_won: this.battlesWon,
      bestiary: Array.from(this.bestiary).sort(),
      saved_at: savedAt,
    };
  }

  static fromDict(d: SaveData): GameState {
    const g = new GameState();
    if (!Array.isArray(d.party) || d.party.length === 0) throw new Error('Invalid party');
    g.party = d.party.map((m) => Character.fromDict(m));
    g.inventory = {};
    for (const [k, v] of Object.entries(d.inventory ?? {})) {
      if (k in db.ITEMS && typeof v === 'number' && v > 0) g.inventory[k] = v;
    }
    g.gold = Math.max(0, Math.trunc(d.gold ?? 0));
    g.flags = new Set(Array.isArray(d.flags) ? d.flags : []);
    g.counters = { ...(d.counters ?? {}) };
    g.quests = { ...(d.quests ?? {}) };
    const mid = d.map_id in MAP_BUILDERS ? d.map_id : 'brinehollow';
    const grid = getMap(mid).grid;
    const px = Math.max(0, Math.min(grid[0].length - 1, Math.trunc(d.pos?.[0] ?? 14)));
    const py = Math.max(0, Math.min(grid.length - 1, Math.trunc(d.pos?.[1] ?? 13)));
    g.mapId = mid;
    g.pos = [px, py];
    g.facing = (['up', 'down', 'left', 'right'].includes(d.facing) ? d.facing : 'down') as DirName;
    g.playTime = typeof d.play_time === 'number' && Number.isFinite(d.play_time) ? d.play_time : 0;
    g.steps = Math.trunc(d.steps ?? 0);
    g.opened = new Set(Array.isArray(d.opened) ? d.opened : []);
    g.battlesWon = Math.trunc(d.battles_won ?? 0);
    g.bestiary = new Set((Array.isArray(d.bestiary) ? d.bestiary : []).filter((e) => e in db.ENEMIES));
    return g;
  }
}

export interface SlotSummary {
  level: number;
  mapId: string;
  mapName: string;
  time: number;
  savedAt: string;
  shards: number;
}

const slotKey = (slot: number) => `sotsc_save_slot_${slot}`;

export function saveGame(state: GameState, slot: number): boolean {
  try {
    if (typeof localStorage === 'undefined') return false;
    localStorage.setItem(slotKey(slot), JSON.stringify(state.toDict()));
    return true;
  } catch {
    return false;
  }
}

export function loadGame(slot: number): GameState | null {
  try {
    if (typeof localStorage === 'undefined') return null;
    const raw = localStorage.getItem(slotKey(slot));
    if (!raw) return null;
    const d = JSON.parse(raw) as SaveData;
    return GameState.fromDict(d);
  } catch {
    return null;
  }
}

export function slotSummary(slot: number): SlotSummary | null {
  try {
    if (typeof localStorage === 'undefined') return null;
    const raw = localStorage.getItem(slotKey(slot));
    if (!raw) return null;
    const d = JSON.parse(raw) as SaveData;
    if (!d || !Array.isArray(d.party) || !d.party.length) return null;
    const mid = d.map_id in MAP_BUILDERS ? d.map_id : 'brinehollow';
    const inv = d.inventory ?? {};
    let shards = 0;
    for (let i = 1; i <= 5; i++) if (inv[`shard_${i}`]) shards++;
    return {
      level: d.party[0].level,
      mapId: mid,
      mapName: getMap(mid).name,
      time: d.play_time ?? 0,
      savedAt: d.saved_at ?? '',
      shards,
    };
  } catch {
    return null;
  }
}

export function hasAnySave(): boolean {
  return [1, 2, 3].some((s) => slotSummary(s) !== null);
}

export function fmtTime(seconds: number): string {
  const s = Math.max(0, Math.floor(seconds));
  const h = Math.floor(s / 3600);
  const m = Math.floor((s / 60) % 60);
  const sec = s % 60;
  return `${h}:${String(m).padStart(2, '0')}:${String(sec).padStart(2, '0')}`;
}
