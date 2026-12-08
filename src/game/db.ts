/** Game database: classes, skills, items, equipment, enemies, encounters, shops, quests. */
import { RUNE_ITEMS } from './spells';

export type StatKey = 'hp' | 'mp' | 'atk' | 'def' | 'mag' | 'res' | 'agi';
export const STATS: StatKey[] = ['hp', 'mp', 'atk', 'def', 'mag', 'res', 'agi'];

export type ClassKey = 'warrior' | 'mage' | 'cleric';
export type HeroId = 'kael' | 'lyra' | 'brom';

export interface ClassDef {
  name: string;
  base: Record<StatKey, number>;
  growth: Record<StatKey, number>;
  gear: string[];
}

export const CLASSES: Record<ClassKey, ClassDef> = {
  warrior: {
    name: 'Warrior',
    base: { hp: 62, mp: 8, atk: 13, def: 10, mag: 4, res: 6, agi: 8 },
    growth: { hp: 10.5, mp: 1.4, atk: 2.7, def: 2.2, mag: 0.6, res: 1.3, agi: 1.3 },
    gear: ['sword', 'heavy', 'light', 'acc'],
  },
  mage: {
    name: 'Mage',
    base: { hp: 44, mp: 24, atk: 6, def: 6, mag: 14, res: 11, agi: 10 },
    growth: { hp: 7.2, mp: 4.2, atk: 0.9, def: 1.3, mag: 3.0, res: 2.2, agi: 1.6 },
    gear: ['staff', 'light', 'robe', 'acc'],
  },
  cleric: {
    name: 'Cleric',
    base: { hp: 52, mp: 20, atk: 10, def: 9, mag: 10, res: 12, agi: 7 },
    growth: { hp: 8.5, mp: 3.4, atk: 1.8, def: 1.8, mag: 2.2, res: 2.4, agi: 1.1 },
    gear: ['mace', 'heavy', 'light', 'robe', 'acc'],
  },
};

export interface HeroDef {
  name: string;
  cls: ClassKey;
  sprite: string;
  level: number;
  equip: { weapon: string | null; armor: string | null; acc: string | null };
}

export const HEROES: Record<HeroId, HeroDef> = {
  kael: {
    name: 'Kael',
    cls: 'warrior',
    sprite: 'hero',
    level: 1,
    equip: { weapon: 'bronze_sword', armor: 'leather_vest', acc: null },
  },
  lyra: {
    name: 'Lyra',
    cls: 'mage',
    sprite: 'mage',
    level: 4,
    equip: { weapon: 'oak_staff', armor: 'cloth_robe', acc: null },
  },
  brom: {
    name: 'Brom',
    cls: 'cleric',
    sprite: 'cleric',
    level: 8,
    equip: { weapon: 'iron_mace', armor: 'chain_mail', acc: 'prayer_beads' },
  },
};

export interface SkillDef {
  name: string;
  mp: number;
  target: string;
  kind: 'phys' | 'mag' | 'heal' | 'buff' | 'status' | 'revive' | 'cure' | 'drain';
  power?: number;
  element?: string;
  status?: string;
  chance?: number;
  desc?: string;
}

export const SKILLS: Record<string, SkillDef> = {
  bite: { name: 'Bite', mp: 0, target: 'enemy', kind: 'phys', power: 1.3 },
  poison_fang: { name: 'Poison Fang', mp: 0, target: 'enemy', kind: 'phys', power: 1.0, status: 'poison', chance: 0.5 },
  web: { name: 'Web', mp: 0, target: 'enemy', kind: 'status', status: 'stun', chance: 0.45 },
  spore: { name: 'Sleep Spores', mp: 0, target: 'enemies', kind: 'status', status: 'sleep', chance: 0.35 },
  vine_lash: { name: 'Vine Lash', mp: 0, target: 'enemies', kind: 'phys', power: 0.8, element: 'earth' },
  e_fire: { name: 'Fire Breath', mp: 0, target: 'enemies', kind: 'mag', power: 1.2, element: 'fire' },
  e_ice: { name: 'Ice Shard', mp: 0, target: 'enemy', kind: 'mag', power: 1.6, element: 'ice' },
  e_blizzard: { name: 'Blizzard', mp: 0, target: 'enemies', kind: 'mag', power: 1.3, element: 'ice' },
  e_bolt: { name: 'Thunder', mp: 0, target: 'enemy', kind: 'mag', power: 1.6, element: 'bolt' },
  e_dark: { name: 'Shadow', mp: 0, target: 'enemy', kind: 'mag', power: 1.6, element: 'dark' },
  e_darkwave: { name: 'Dark Wave', mp: 0, target: 'enemies', kind: 'mag', power: 1.3, element: 'dark' },
  e_tide: { name: 'Tidal Crash', mp: 0, target: 'enemies', kind: 'mag', power: 1.4, element: 'water' },
  e_heal: { name: 'Mend', mp: 0, target: 'self', kind: 'heal', power: 2.5 },
  e_rage: { name: 'Rage', mp: 0, target: 'self', kind: 'buff' },
  e_harden: { name: 'Harden', mp: 0, target: 'self', kind: 'buff' },
  e_song: { name: 'Siren Song', mp: 0, target: 'enemies', kind: 'status', status: 'sleep', chance: 0.4 },
  e_crush: { name: 'Crush', mp: 0, target: 'enemy', kind: 'phys', power: 2.0 },
  e_stun: { name: 'Headbutt', mp: 0, target: 'enemy', kind: 'phys', power: 1.1, status: 'stun', chance: 0.35 },
  e_steal: { name: 'Pilfer', mp: 0, target: 'enemy', kind: 'phys', power: 0.7 },
  e_toxic: { name: 'Toxic Cloud', mp: 0, target: 'enemies', kind: 'status', status: 'poison', chance: 0.5 },
  e_gaze: { name: 'Abyssal Gaze', mp: 0, target: 'enemy', kind: 'status', status: 'stun', chance: 0.5 },
  e_drain: { name: 'Life Siphon', mp: 0, target: 'enemy', kind: 'drain', power: 1.5, element: 'dark' },
  e_cannon: { name: 'Cannon Blast', mp: 0, target: 'enemies', kind: 'phys', power: 1.1, element: 'fire' },
  e_maelstrom: { name: 'Maelstrom', mp: 0, target: 'enemies', kind: 'mag', power: 1.8, element: 'water' },
  e_crown: { name: 'Crown of Tides', mp: 0, target: 'enemies', kind: 'mag', power: 2.2, element: 'dark' },
};

export const STATUS_NAMES: Record<string, string> = { poison: 'PSN', sleep: 'SLP', stun: 'STN' };

export type ItemType = 'consumable' | 'key' | 'weapon' | 'armor' | 'acc' | 'rune';

export interface ItemDef {
  name: string;
  type: ItemType;
  price?: number;
  effect?: [string, number | string];
  target?: string;
  desc?: string;
  battle_only?: boolean;
  cat?: string;
  stats?: Partial<Record<StatKey, number>>;
  element?: string;
  immune?: string[];
}

export const ITEMS: Record<string, ItemDef> = {
  potion: { name: 'Potion', type: 'consumable', price: 15, effect: ['heal', 60], target: 'ally', desc: 'Restores 60 HP.' },
  hi_potion: { name: 'Hi-Potion', type: 'consumable', price: 60, effect: ['heal', 200], target: 'ally', desc: 'Restores 200 HP.' },
  mega_potion: { name: 'Mega Potion', type: 'consumable', price: 220, effect: ['heal_all', 250], target: 'allies', desc: 'Restores 250 HP to party.' },
  ether: { name: 'Ether', type: 'consumable', price: 45, effect: ['mp', 30], target: 'ally', desc: 'Restores 30 MP.' },
  hi_ether: { name: 'Hi-Ether', type: 'consumable', price: 150, effect: ['mp', 100], target: 'ally', desc: 'Restores 100 MP.' },
  elixir: { name: 'Elixir', type: 'consumable', price: 600, effect: ['full', 0], target: 'ally', desc: 'Fully restores HP and MP.' },
  antidote: { name: 'Antidote', type: 'consumable', price: 10, effect: ['cure', 'poison'], target: 'ally', desc: 'Cures poison.' },
  smelling_salts: { name: 'Smelling Salts', type: 'consumable', price: 20, effect: ['cure', 'all'], target: 'ally', desc: 'Cures all ailments.' },
  phoenix_feather: { name: 'Phoenix Feather', type: 'consumable', price: 200, effect: ['revive', 0.5], target: 'dead_ally', desc: 'Revives with half HP.' },
  fire_bomb: { name: 'Fire Bomb', type: 'consumable', price: 50, effect: ['bomb', 70], element: 'fire', target: 'enemies', desc: '70 fire damage to all foes.', battle_only: true },
  frost_bomb: { name: 'Frost Bomb', type: 'consumable', price: 80, effect: ['bomb', 110], element: 'ice', target: 'enemies', desc: '110 ice damage to all foes.', battle_only: true },
  smoke_bomb: { name: 'Smoke Bomb', type: 'consumable', price: 30, effect: ['escape', 0], target: 'none', desc: 'Guaranteed escape.', battle_only: true },
  // key items
  old_map: { name: 'Old Map', type: 'key', desc: "Your father's map of the realm." },
  grotto_key: { name: 'Grotto Key', type: 'key', desc: "Opens the Smuggler's Grotto gate." },
  miners_pass: { name: "Miner's Pass", type: 'key', desc: 'Permits entry to Emberdeep.' },
  ember_heart: { name: 'Ember Heart', type: 'key', desc: 'A burning core. Melts any ice.' },
  keep_sigil: { name: 'Keep Sigil', type: 'key', desc: "Unlocks the Sunken Keep's inner sanctum." },
  moonpetal: { name: 'Moonpetal', type: 'key', desc: 'A glowing flower from Thornwood.' },
  lost_locket: { name: 'Lost Locket', type: 'key', desc: "A silver locket engraved 'M'." },
  treasure_map: { name: 'Pirate Map', type: 'key', desc: 'A stained map in pirate code. A child might read it.' },
  shard_1: { name: 'Verdant Shard', type: 'key', desc: 'First shard of the Sunken Crown.' },
  shard_2: { name: 'Tidal Shard', type: 'key', desc: 'Second shard of the Sunken Crown.' },
  shard_3: { name: 'Ember Shard', type: 'key', desc: 'Third shard of the Sunken Crown.' },
  shard_4: { name: 'Frost Shard', type: 'key', desc: 'Fourth shard of the Sunken Crown.' },
  shard_5: { name: 'Abyssal Shard', type: 'key', desc: 'Final shard of the Sunken Crown.' },
  // weapons
  bronze_sword: { name: 'Bronze Sword', type: 'weapon', cat: 'sword', price: 40, stats: { atk: 5 } },
  iron_sword: { name: 'Iron Sword', type: 'weapon', cat: 'sword', price: 180, stats: { atk: 12 } },
  steel_blade: { name: 'Steel Blade', type: 'weapon', cat: 'sword', price: 520, stats: { atk: 22 } },
  flame_brand: { name: 'Flame Brand', type: 'weapon', cat: 'sword', price: 1200, stats: { atk: 32, mag: 5 }, element: 'fire' },
  mythril_sword: { name: 'Mythril Sword', type: 'weapon', cat: 'sword', price: 2400, stats: { atk: 44 } },
  crownsworn: { name: 'Crownsworn', type: 'weapon', cat: 'sword', price: 0, stats: { atk: 60, agi: 6 }, element: 'holy' },
  oak_staff: { name: 'Oak Staff', type: 'weapon', cat: 'staff', price: 35, stats: { atk: 2, mag: 4 } },
  ash_rod: { name: 'Ash Rod', type: 'weapon', cat: 'staff', price: 200, stats: { atk: 4, mag: 10 } },
  crystal_rod: { name: 'Crystal Rod', type: 'weapon', cat: 'staff', price: 560, stats: { atk: 6, mag: 18 } },
  sage_staff: { name: 'Sage Staff', type: 'weapon', cat: 'staff', price: 1500, stats: { atk: 8, mag: 28, mp: 20 } },
  starseer: { name: 'Starseer', type: 'weapon', cat: 'staff', price: 0, stats: { atk: 10, mag: 40, res: 8 } },
  iron_mace: { name: 'Iron Mace', type: 'weapon', cat: 'mace', price: 120, stats: { atk: 9, mag: 2 } },
  war_hammer: { name: 'War Hammer', type: 'weapon', cat: 'mace', price: 600, stats: { atk: 18, mag: 5 } },
  holy_mace: { name: 'Holy Mace', type: 'weapon', cat: 'mace', price: 1600, stats: { atk: 28, mag: 12 }, element: 'holy' },
  // armor
  leather_vest: { name: 'Leather Vest', type: 'armor', cat: 'light', price: 30, stats: { def: 4 } },
  cloth_robe: { name: 'Cloth Robe', type: 'armor', cat: 'robe', price: 25, stats: { def: 2, res: 3 } },
  chain_mail: { name: 'Chain Mail', type: 'armor', cat: 'heavy', price: 150, stats: { def: 10 } },
  silk_robe: { name: 'Silk Robe', type: 'armor', cat: 'robe', price: 180, stats: { def: 5, res: 8 } },
  scale_armor: { name: 'Scale Armor', type: 'armor', cat: 'heavy', price: 480, stats: { def: 18, res: 3 } },
  ranger_coat: { name: 'Ranger Coat', type: 'armor', cat: 'light', price: 420, stats: { def: 12, agi: 4 } },
  mystic_robe: { name: 'Mystic Robe', type: 'armor', cat: 'robe', price: 900, stats: { def: 10, res: 16, mp: 15 } },
  knight_plate: { name: 'Knight Plate', type: 'armor', cat: 'heavy', price: 1400, stats: { def: 28, res: 8 } },
  tidecaller_mail: { name: 'Tidecaller Mail', type: 'armor', cat: 'heavy', price: 0, stats: { def: 36, res: 16 } },
  // accessories
  prayer_beads: { name: 'Prayer Beads', type: 'acc', cat: 'acc', price: 120, stats: { res: 5, mp: 10 } },
  power_ring: { name: 'Power Ring', type: 'acc', cat: 'acc', price: 300, stats: { atk: 6 } },
  swift_boots: { name: 'Swift Boots', type: 'acc', cat: 'acc', price: 350, stats: { agi: 8 } },
  guard_amulet: { name: 'Guard Amulet', type: 'acc', cat: 'acc', price: 400, stats: { def: 6, res: 6 } },
  sage_ring: { name: 'Sage Ring', type: 'acc', cat: 'acc', price: 500, stats: { mag: 8, mp: 15 } },
  antitoxin_charm: { name: 'Ward Charm', type: 'acc', cat: 'acc', price: 450, stats: { res: 4 }, immune: ['poison', 'sleep'] },
  heros_crest: { name: "Hero's Crest", type: 'acc', cat: 'acc', price: 0, stats: { atk: 8, def: 8, mag: 8, res: 8, agi: 8, hp: 50 } },
  kraken_pearl: { name: 'Kraken Pearl', type: 'acc', cat: 'acc', price: 0, stats: { hp: 80, atk: 12, def: 12, mag: 12, res: 12, agi: 10 }, immune: ['poison', 'sleep', 'stun'] },
  lucky_locket: { name: "Mira's Locket", type: 'acc', cat: 'acc', price: 0, stats: { hp: 30, res: 6, agi: 4 } },
};

for (const [rid, meta] of Object.entries(RUNE_ITEMS)) {
  ITEMS[rid] = { name: meta.name, type: 'rune', desc: meta.desc, price: meta.kind === 'mod' ? 300 : 400 };
}

export interface EnemyDef {
  name: string;
  sprite: string;
  level: number;
  hp: number;
  atk: number;
  def: number;
  mag: number;
  res: number;
  agi: number;
  xp: number;
  gold: number;
  skills: [string, number][];
  weak: string[];
  resist: string[];
  drops: [string, number][];
  boss: boolean;
  absorb: string[];
  palette: number;
  immune: string[];
}

function E(
  name: string,
  sprite: string,
  level: number,
  hp: number,
  atk: number,
  def: number,
  mag: number,
  res: number,
  agi: number,
  xp: number,
  gold: number,
  opts: Partial<Pick<EnemyDef, 'skills' | 'weak' | 'resist' | 'drops' | 'boss' | 'absorb' | 'palette' | 'immune'>> = {},
): EnemyDef {
  return {
    name,
    sprite,
    level,
    hp,
    atk,
    def,
    mag,
    res,
    agi,
    xp,
    gold,
    skills: opts.skills ?? [],
    weak: opts.weak ?? [],
    resist: opts.resist ?? [],
    drops: opts.drops ?? [],
    boss: opts.boss ?? false,
    absorb: opts.absorb ?? [],
    palette: opts.palette ?? 0,
    immune: opts.immune ?? [],
  };
}

export const ENEMIES: Record<string, EnemyDef> = {
  slime: E('Slime', 'slime', 1, 22, 9, 4, 3, 3, 5, 6, 5, { weak: ['fire'], drops: [['potion', 0.2]] }),
  rat: E('Sewer Rat', 'rat', 1, 18, 10, 3, 1, 2, 9, 5, 4, { skills: [['bite', 2]], drops: [['antidote', 0.15]] }),
  crab: E('Shore Crab', 'crab', 2, 30, 11, 9, 2, 3, 4, 8, 7, { weak: ['bolt'], resist: ['water'], skills: [['e_harden', 1]], drops: [['potion', 0.2]], palette: 1 }),
  wolf: E('Thorn Wolf', 'wolf', 3, 38, 14, 6, 2, 4, 12, 13, 10, { skills: [['bite', 3]], weak: ['fire'], drops: [['potion', 0.2]] }),
  sprite: E('Bramble Sprite', 'sprite', 3, 30, 9, 5, 12, 9, 13, 14, 12, { skills: [['vine_lash', 2], ['spore', 1]], weak: ['fire', 'ice'], resist: ['earth'], drops: [['ether', 0.15]] }),
  spider: E('Giant Spider', 'spider', 4, 44, 15, 7, 3, 5, 10, 18, 14, { skills: [['poison_fang', 3], ['web', 1]], weak: ['fire'], drops: [['antidote', 0.3]] }),
  goblin: E('Goblin', 'goblin', 4, 48, 16, 8, 2, 4, 9, 20, 22, { skills: [['e_steal', 1]], drops: [['potion', 0.3]] }),
  thornmother: E('Thornmother', 'thornmother', 7, 560, 22, 10, 18, 12, 10, 220, 300, {
    skills: [['vine_lash', 3], ['spore', 1], ['e_heal', 1], ['e_toxic', 1]],
    weak: ['fire'],
    resist: ['earth', 'water'],
    boss: true,
    immune: ['sleep', 'stun'],
    drops: [['hi_potion', 1.0]],
  }),
  bandit: E('Road Bandit', 'bandit', 6, 70, 22, 10, 3, 6, 12, 30, 40, { skills: [['e_steal', 1], ['e_stun', 1]] }),
  bandit_chief: E('Chief Rourke', 'captain', 9, 380, 28, 14, 6, 10, 14, 260, 400, {
    skills: [['e_crush', 2], ['e_rage', 1], ['e_stun', 1]],
    boss: true,
    immune: ['sleep'],
    drops: [['hi_potion', 1.0]],
    palette: 1,
  }),
  hawk: E('Storm Hawk', 'hawk', 6, 52, 20, 7, 10, 8, 18, 28, 20, { skills: [['e_bolt', 1]], weak: ['ice'], resist: ['bolt'], drops: [['ether', 0.15]] }),
  smuggler: E('Smuggler', 'bandit', 8, 96, 26, 12, 4, 8, 13, 42, 55, { skills: [['e_steal', 1], ['e_stun', 1]], drops: [['hi_potion', 0.12]], palette: 1 }),
  serpent: E('Sea Serpent', 'serpent', 9, 120, 25, 12, 18, 12, 12, 50, 40, { skills: [['e_tide', 2], ['bite', 1]], weak: ['bolt'], absorb: ['water'], drops: [['ether', 0.2]] }),
  skel_pirate: E('Bone Pirate', 'skeleton', 9, 105, 28, 14, 2, 6, 10, 52, 45, { skills: [['e_crush', 1]], weak: ['holy', 'earth'], resist: ['dark', 'ice'], immune: ['poison', 'sleep'], drops: [['potion', 0.4]], palette: 1 }),
  captain_brack: E('Captain Brack', 'captain', 12, 980, 34, 16, 12, 14, 14, 600, 900, {
    skills: [['e_cannon', 2], ['e_crush', 2], ['e_rage', 1], ['e_heal', 1]],
    weak: ['bolt'],
    boss: true,
    immune: ['sleep', 'stun'],
    drops: [['hi_ether', 1.0]],
  }),
  fire_bat: E('Fire Bat', 'bat', 11, 90, 30, 11, 18, 12, 20, 60, 40, { skills: [['e_fire', 1], ['bite', 2]], weak: ['ice', 'water'], absorb: ['fire'], drops: [['ether', 0.2]], palette: 1 }),
  magma_slime: E('Magma Slime', 'slime', 12, 140, 32, 18, 20, 14, 8, 70, 50, { skills: [['e_fire', 1]], weak: ['ice', 'water'], absorb: ['fire'], palette: 2 }),
  salamander: E('Salamander', 'salamander', 13, 160, 38, 16, 18, 12, 14, 85, 70, { skills: [['e_fire', 2], ['bite', 2]], weak: ['ice'], resist: ['fire'], drops: [['hi_potion', 0.15]] }),
  golem: E('Rock Golem', 'golem', 14, 240, 42, 30, 4, 8, 5, 110, 90, { skills: [['e_crush', 1], ['e_harden', 1]], weak: ['water', 'bolt'], resist: ['fire', 'earth'], immune: ['poison', 'sleep'], drops: [['hi_potion', 0.25]] }),
  magma_wyrm: E('Magma Wyrm', 'wyrm', 16, 1750, 46, 22, 30, 18, 16, 1300, 1500, {
    skills: [['e_fire', 3], ['e_crush', 2], ['e_rage', 1], ['bite', 2]],
    weak: ['ice', 'water'],
    absorb: ['fire'],
    boss: true,
    immune: ['sleep', 'stun', 'poison'],
    drops: [['elixir', 1.0]],
  }),
  ice_wraith: E('Ice Wraith', 'wraith', 16, 170, 30, 14, 34, 24, 18, 120, 90, { skills: [['e_ice', 2], ['e_drain', 1]], weak: ['fire', 'holy'], absorb: ['ice'], drops: [['ether', 0.3]] }),
  frost_wolf: E('Frost Wolf', 'wolf', 16, 210, 46, 18, 8, 14, 22, 125, 85, { skills: [['bite', 2], ['e_ice', 1]], weak: ['fire'], resist: ['ice'], drops: [['hi_potion', 0.2]], palette: 2 }),
  yeti: E('Yeti', 'yeti', 17, 320, 54, 22, 6, 14, 10, 150, 110, { skills: [['e_crush', 2], ['e_rage', 1]], weak: ['fire'], resist: ['ice'], drops: [['hi_potion', 0.3]] }),
  acolyte: E('Lich Acolyte', 'acolyte', 17, 220, 28, 16, 38, 26, 15, 145, 130, { skills: [['e_blizzard', 2], ['e_heal', 1], ['e_dark', 1]], weak: ['holy', 'fire'], drops: [['hi_ether', 0.15]] }),
  frost_lich: E('Frost Lich', 'lich', 20, 3200, 40, 24, 48, 30, 20, 2400, 2500, {
    skills: [['e_blizzard', 3], ['e_ice', 2], ['e_drain', 2], ['e_darkwave', 1], ['e_heal', 1]],
    weak: ['fire', 'holy'],
    absorb: ['ice'],
    boss: true,
    immune: ['sleep', 'stun', 'poison'],
    drops: [['elixir', 1.0]],
  }),
  drowned_knight: E('Drowned Knight', 'knight', 21, 380, 62, 30, 10, 20, 14, 220, 160, { skills: [['e_crush', 2], ['e_harden', 1]], weak: ['bolt', 'holy'], resist: ['water'], immune: ['poison', 'sleep'], drops: [['hi_potion', 0.3]] }),
  siren: E('Siren', 'siren', 21, 260, 34, 18, 44, 28, 22, 200, 150, { skills: [['e_song', 1], ['e_tide', 2]], weak: ['bolt'], absorb: ['water'], drops: [['hi_ether', 0.2]] }),
  abyss_eye: E('Abyss Eye', 'eye', 22, 300, 30, 20, 50, 34, 18, 240, 170, { skills: [['e_gaze', 1], ['e_dark', 2], ['e_darkwave', 1]], weak: ['holy'], resist: ['dark'], drops: [['smelling_salts', 0.4]] }),
  deep_horror: E('Deep Horror', 'horror', 23, 520, 66, 26, 36, 22, 12, 300, 220, { skills: [['e_crush', 2], ['e_toxic', 1], ['e_tide', 1]], weak: ['bolt', 'fire'], absorb: ['water'], drops: [['mega_potion', 0.15]] }),
  drowned_king: E('The Drowned King', 'king', 28, 6200, 66, 34, 58, 36, 24, 0, 0, {
    skills: [['e_maelstrom', 3], ['e_crush', 2], ['e_drain', 2], ['e_crown', 1], ['e_gaze', 1], ['e_heal', 1]],
    weak: ['holy', 'bolt'],
    absorb: ['water'],
    resist: ['dark'],
    boss: true,
    immune: ['sleep', 'stun', 'poison'],
  }),
  elder_kraken: E('Elder Kraken', 'horror', 32, 9800, 84, 38, 70, 38, 22, 9000, 6000, {
    skills: [['e_maelstrom', 3], ['e_crush', 2], ['e_toxic', 1], ['e_tide', 2], ['e_gaze', 1], ['e_heal', 1]],
    weak: ['bolt'],
    absorb: ['water'],
    resist: ['dark', 'ice'],
    boss: true,
    immune: ['sleep', 'stun', 'poison'],
  }),
};

// Apply v2 real-time tuning for regular enemies
for (const e of Object.values(ENEMIES)) {
  if (!e.boss) {
    e.hp = Math.trunc(e.hp * 1.9);
    e.atk = Math.trunc(e.atk * 1.28);
    e.mag = Math.trunc(e.mag * 1.28);
    e.xp = Math.trunc(e.xp * 1.15);
  }
}

export const ENCOUNTERS: Record<string, string[][]> = {
  field_1: [['slime'], ['slime', 'slime'], ['rat', 'slime'], ['rat', 'rat'], ['crab']],
  beach_1: [['crab'], ['crab', 'slime'], ['crab', 'crab']],
  forest: [['wolf'], ['wolf', 'sprite'], ['spider'], ['goblin', 'sprite'], ['sprite', 'sprite', 'wolf'], ['goblin', 'goblin']],
  field_2: [['bandit'], ['hawk', 'hawk'], ['bandit', 'hawk'], ['goblin', 'bandit'], ['wolf', 'wolf', 'hawk']],
  grotto: [['smuggler'], ['serpent'], ['skel_pirate', 'smuggler'], ['skel_pirate', 'skel_pirate'], ['serpent', 'smuggler']],
  field_3: [['hawk', 'bandit', 'hawk'], ['salamander'], ['golem'], ['bandit', 'bandit', 'bandit']],
  ember: [['fire_bat', 'fire_bat'], ['magma_slime'], ['salamander', 'fire_bat'], ['golem'], ['magma_slime', 'magma_slime', 'fire_bat']],
  field_4: [['frost_wolf'], ['frost_wolf', 'frost_wolf'], ['yeti'], ['ice_wraith', 'frost_wolf']],
  frost: [['ice_wraith', 'ice_wraith'], ['yeti'], ['acolyte', 'frost_wolf'], ['acolyte', 'ice_wraith'], ['frost_wolf', 'frost_wolf', 'ice_wraith']],
  keep: [['drowned_knight'], ['siren', 'siren'], ['abyss_eye', 'drowned_knight'], ['deep_horror'], ['siren', 'abyss_eye', 'siren'], ['drowned_knight', 'drowned_knight']],
};

export const BOSS_GROUPS: Record<string, string[]> = {
  thornmother: ['sprite', 'thornmother', 'sprite'],
  captain_brack: ['skel_pirate', 'captain_brack', 'skel_pirate'],
  magma_wyrm: ['magma_wyrm'],
  frost_lich: ['acolyte', 'frost_lich', 'acolyte'],
  drowned_king: ['drowned_king'],
  bandit_chief: ['bandit', 'bandit_chief', 'bandit'],
  elder_kraken: ['elder_kraken'],
};

export const SHOPS: Record<string, string[]> = {
  brine_general: ['potion', 'antidote', 'ether', 'bronze_sword', 'oak_staff', 'leather_vest', 'cloth_robe'],
  saltmere_items: ['potion', 'hi_potion', 'ether', 'antidote', 'smelling_salts', 'phoenix_feather', 'mod_quick', 'rune_bolt'],
  saltmere_arms: ['iron_sword', 'ash_rod', 'iron_mace', 'chain_mail', 'silk_robe', 'power_ring', 'prayer_beads', 'swift_boots'],
  camp_trader: ['hi_potion', 'ether', 'hi_ether', 'phoenix_feather', 'smelling_salts', 'steel_blade', 'crystal_rod', 'war_hammer', 'scale_armor', 'ranger_coat', 'guard_amulet', 'sage_ring', 'antitoxin_charm', 'mod_big', 'rune_earth'],
  keep_spirit: ['hi_potion', 'mega_potion', 'hi_ether', 'elixir', 'phoenix_feather', 'mythril_sword', 'sage_staff', 'holy_mace', 'knight_plate', 'mystic_robe', 'flame_brand'],
};

export interface QuestDef {
  name: string;
  stages: Record<number, string>;
}

export const QUESTS: Record<string, QuestDef> = {
  main: {
    name: 'The Sunken Crown',
    stages: {
      0: 'Speak with Elder Maren in Brinehollow.',
      1: 'Find the Verdant Shard in Thornwood, north of the village.',
      2: "Take Brinehollow's east road to the port town of Saltmere.",
      3: "Recover the Tidal Shard from Captain Brack's Smuggler's Grotto (end of the south pier).",
      4: "Get a Miner's Pass from Doran, then seek the Ember Shard in Emberdeep, up Saltmere's north road.",
      5: 'Melt the frozen passage in western Emberdeep and claim the Frost Shard in Frostspire.',
      6: "With four shards, the Sunken Keep has risen. Its gate opens from Brinehollow's old dock.",
      7: 'Defeat the Drowned King.',
      8: 'The realm is saved.',
    },
  },
  moonpetal: {
    name: 'A Flower for Nell',
    stages: {
      0: 'Nell in Brinehollow is sick. Find a Moonpetal in Thornwood.',
      1: "Bring the Moonpetal to Nell's mother, Hilde.",
      2: 'Completed. Nell is recovering.',
    },
  },
  locket: {
    name: 'The Lost Locket',
    stages: {
      0: 'Old Mira in Saltmere lost her locket in the Grotto.',
      1: 'Return the locket to Mira.',
      2: 'Completed. Mira was overjoyed.',
    },
  },
  treasure: {
    name: 'X Marks the Spot',
    stages: {
      0: "A pirate map from the Grotto. The code looks like a children's game... ask Pip in Brinehollow.",
      1: "Pip says the X is Brinehollow's own beach, on the sand below Hilde's house.",
      2: "Completed. Brack's hidden hoard is yours.",
    },
  },
  bandits: {
    name: 'Bandits on the Road',
    stages: {
      0: 'Defeat the bandit chief camped in the eastern glade of Thornwood.',
      1: 'Report to Captain Hale in Saltmere.',
      2: 'Completed. The road is safe.',
    },
  },
};

export function xpForLevel(lvl: number): number {
  return Math.trunc(18 * Math.pow(lvl - 1, 2.15) + 12 * (lvl - 1));
}
