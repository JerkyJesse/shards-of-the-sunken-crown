/** All 9 maps, NPCs, events, chests, warps, bosses, and story scripts. */
import { Grid } from './mapgrid';

export type DirName = 'up' | 'down' | 'left' | 'right';

export interface ScriptList extends Array<ScriptCmd> {}

export type ScriptCmd =
  | ['say', string | null, string]
  | ['choice', string, [string, ScriptList][]]
  | ['if', string, ScriptList, ScriptList?]
  | ['flag', string]
  | ['unflag', string]
  | ['give', string, number]
  | ['take', string, number]
  | ['gold', number]
  | ['quest', string, number]
  | ['heal']
  | ['inn', number, string]
  | ['shop', string]
  | ['recruit', 'kael' | 'lyra' | 'brom']
  | ['battle', string | string[], boolean?, string?, string?]
  | ['sfx', string]
  | ['music', string]
  | ['save']
  | ['warp', string, number, number, DirName?]
  | ['shake']
  | ['wait', number]
  | ['ending'];

export type TalkEntry = [string | null, ScriptCmd[]];

export interface MapEntity {
  type: 'npc' | 'door' | 'warp' | 'chest' | 'save' | 'trigger' | 'barrier' | 'boss' | 'sign' | 'pickup';
  id: string;
  x: number;
  y: number;
  w?: number;
  h?: number;
  sprite?: string;
  dir?: DirName;
  talk?: TalkEntry[];
  script?: ScriptCmd[];
  show?: string | null;
  wander?: boolean;
  to?: string;
  tx?: number;
  ty?: number;
  tile?: string | null;
  item?: string | null;
  n?: number;
  gold?: number;
  kind?: string;
}

export interface MapDef {
  id: string;
  name: string;
  grid: string[];
  music: string;
  entities: MapEntity[];
  bg: string;
  indoor?: boolean;
  spawns?: [string, number][];
  arena_spawns?: [number, number][];
}

function npc(
  id: string,
  x: number,
  y: number,
  sprite: string,
  talk: TalkEntry[],
  dir: DirName = 'down',
  show: string | null = null,
  wander = false,
): MapEntity {
  return { type: 'npc', id, x, y, sprite, talk, dir, show, wander };
}

function door(x: number, y: number, script: ScriptCmd[], id?: string): MapEntity {
  return { type: 'door', id: id ?? `door_${x}_${y}`, x, y, talk: [[null, script]] };
}

function warp(
  x: number,
  y: number,
  to: string,
  tx: number,
  ty: number,
  dir: DirName = 'down',
  tile: string | null = null,
  show: string | null = null,
): MapEntity {
  return { type: 'warp', id: `warp_${x}_${y}`, x, y, to, tx, ty, dir, tile, show };
}

function chest(id: string, x: number, y: number, item: string | null = null, n = 1, gold = 0): MapEntity {
  return { type: 'chest', id, x, y, item, n, gold };
}

function crystal(x: number, y: number): MapEntity {
  return { type: 'save', id: `save_${x}_${y}`, x, y };
}

function trigger(id: string, x: number, y: number, w: number, h: number, script: ScriptCmd[], show: string | null = null): MapEntity {
  return { type: 'trigger', id, x, y, w, h, script, show };
}

function barrier(id: string, x: number, y: number, tile: string, script: ScriptCmd[], show: string | null = null): MapEntity {
  return { type: 'barrier', id, x, y, tile, talk: [[null, script]], show };
}

function boss(id: string, x: number, y: number, kind: string, script: ScriptCmd[], show: string | null = null): MapEntity {
  return { type: 'boss', id, x, y, kind, talk: [[null, script]], show };
}

function sign(x: number, y: number, txt: string): MapEntity {
  return { type: 'sign', id: `sign_${x}_${y}`, x, y, talk: [[null, [['say', null, txt]]]] };
}

function pickup(id: string, x: number, y: number, script: ScriptCmd[], show: string | null = null): MapEntity {
  return { type: 'pickup', id, x, y, talk: [[null, script]], show };
}

function say(who: string | null, ...lines: string[]): ScriptCmd[] {
  return lines.map((ln) => ['say', who, ln]);
}

function inn(price: number, who = 'Innkeeper'): ScriptCmd[] {
  return [['inn', price, who]];
}

// ------------------------------------------------------------- home
function buildHome(): MapDef {
  const g = new Grid(12, 9, '=');
  g.rect(0, 0, 12, 2, '#');
  g.frame('#');
  g.put(3, 1, 't');
  g.put(8, 1, 't');
  g.put(1, 2, 'd');
  g.put(5, 3, 'k');
  g.put(6, 3, 'k');
  g.put(5, 8, '+');
  const entities: MapEntity[] = [
    warp(5, 8, 'brinehollow', 5, 8, 'down', 'path'),
    chest('home_chest', 10, 2, 'potion', 2),
    npc(
      'mom',
      8,
      4,
      'villager2',
      [
        [
          '!talked_mom',
          [
            ...say(
              'Mother',
              "Kael, you're finally awake! Did you have that dream again?",
              'The one about the crown beneath the waves...',
              'Elder Maren came by at dawn. She wants to see you at her hall, east of here.',
              'Take the potions from the chest by the wall. And be careful.',
            ),
            ['flag', 'talked_mom'],
            ['quest', 'main', 0],
          ],
        ],
        [
          'shards>=1',
          [
            ...say('Mother', 'You look exhausted. Rest a moment, my brave boy.'),
            ['heal'],
            ['sfx', 'heal'],
            ['say', null, 'Your party was fully restored.'],
          ],
        ],
        [
          null,
          [
            ...say('Mother', 'Elder Maren is waiting at her hall. Go on now.'),
            ['heal'],
            ['say', null, 'Mother fusses over you. Your party was fully restored.'],
          ],
        ],
      ],
      'left',
    ),
  ];
  return { id: 'home', name: "Kael's House", grid: g.rows(), music: 'town', entities, bg: 'field', indoor: true };
}

// ------------------------------------------------------------- brinehollow
function buildBrinehollow(): MapDef {
  const g = new Grid(32, 24, '.');
  g.frame('T');
  g.rect(0, 0, 32, 2, 'T');
  g.rect(0, 19, 32, 2, 's');
  g.rect(0, 21, 32, 3, '~');
  g.scatter(',', 26, 4, 1, 2, 30, 16);
  g.rect(3, 8, 26, 1, '+');
  g.rect(3, 17, 26, 1, '+');
  g.rect(15, 0, 2, 18, '+');
  g.rect(11, 9, 10, 3, '+');
  g.put(13, 10, 'W');
  g.house(3, 3, 5, 'R');
  g.house(21, 3, 7, 'B');
  g.house(2, 12, 6, 'R');
  g.house(9, 12, 5, 'R');
  g.house(22, 12, 5, 'B');
  for (const x of [5, 24]) g.put(x, 7, 'D');
  g.rect(9, 5, 4, 1, 'f');
  g.rect(27, 21, 1, 3, '|');
  g.put(18, 3, 'S');
  for (const [px, py] of [
    [10, 3],
    [12, 3],
    [19, 14],
    [29, 13],
    [1, 10],
  ]) {
    g.put(px, py, 'T');
  }
  g.put(16, 16, '+');
  g.rect(29, 17, 3, 1, '+');
  const entities: MapEntity[] = [
    warp(15, 0, 'thornwood', 19, 30, 'up'),
    warp(16, 0, 'thornwood', 20, 30, 'up'),
    warp(31, 17, 'saltmere', 1, 12, 'right'),
    barrier(
      'east_thorns',
      30,
      17,
      'thorns',
      say(
        null,
        'A wall of black, writhing thorns chokes the east road to Saltmere.',
        'They seem to pulse in time with something deep in Thornwood, to the north...',
      ),
      '!boss_thornmother',
    ),
    warp(27, 23, 'sunken_keep', 19, 38, 'up', null, 'shards>=4'),
    barrier(
      'whirlpool',
      27,
      22,
      'whirlpool',
      say(
        null,
        'At the end of the dock, a violent whirlpool churns the black water.',
        'Something vast sleeps beneath it... waiting for the shards.',
      ),
      '!shards>=4',
    ),
    chest('ow_chest1', 30, 9, 'swift_boots', 1),
    boss(
      'kraken',
      2,
      20,
      'horror',
      [
        ...say(
          null,
          'A vast, ancient shape stirs in the tidal pool. Dozens of eyes open at once.',
          'This is no servant of the King. It is far older... and far stronger.',
        ),
        [
          'choice',
          'Challenge the Elder Kraken?',
          [
            [
              'Fight!',
              [
                ['battle', 'elder_kraken', true, 'beach', 'final'],
                ['flag', 'boss_kraken'],
                ['say', null, 'The Elder Kraken sinks beneath the waves, leaving a shimmering pearl.'],
                ['give', 'kraken_pearl', 1],
              ],
            ],
            ['Back away', [['say', null, 'You slowly back away. Perhaps when you are stronger...']]],
          ],
        ],
      ],
      '!boss_kraken',
    ),
    pickup(
      'buried_treasure',
      12,
      20,
      [
        ...say(null, "You dig into the sand where the map's X should be...", 'Your shovel strikes wood! An old pirate strongbox!'),
        ['gold', 1500],
        ['give', 'sage_staff', 1],
        ['give', 'elixir', 2],
        ['quest', 'treasure', 2],
        ['flag', 'dug_treasure'],
      ],
      'map_read&!dug_treasure',
    ),
    warp(5, 7, 'home', 5, 7, 'up'),
    door(24, 7, say(null, "Elder Maren's hall. The door is barred while she is out.")),
    door(5, 16, inn(10)),
    door(24, 16, [['shop', 'brine_general']]),
    door(11, 16, [
      ['if', 'quest:moonpetal==1', say(null, 'Nell is asleep. Her breathing is shallow.'), say(null, "Hilde's cottage. Someone coughs softly inside.")],
    ]),
    sign(18, 3, 'NORTH: Thornwood.   EAST: the road to Saltmere.   SOUTH: the old dock.'),
    crystal(8, 17),
    npc(
      'elder',
      23,
      9,
      'elder',
      [
        [
          '!met_elder',
          [
            ...say(
              'Elder Maren',
              'Kael. Thank the tides you came.',
              'Last night the sea glowed black, and the old bells rang without wind.',
              'Long ago the Drowned King ruled these shores. His crown was shattered into five shards and scattered so he could never rise again.',
              'But his power is waking. Should he reclaim the shards, he will drown the realm.',
              'Your father carried this map when he sought the shards. Now it falls to you.',
              'The first shard, the Verdant Shard, was hidden in Thornwood, just north of the village.',
              "Find it before the King's servants do. Take these, and go with the tides.",
            ),
            ['give', 'potion', 3],
            ['gold', 100],
            ['flag', 'met_elder'],
            ['quest', 'main', 1],
            ['say', 'Elder Maren', 'I have told the guard at the north road to let you pass.'],
          ],
        ],
        [
          'shards>=3&!got_crest',
          [
            ...say('Elder Maren', 'Three shards already... Your father would be proud.', 'This crest was his. It belongs to you now.'),
            ['give', 'heros_crest', 1],
            ['flag', 'got_crest'],
          ],
        ],
        [
          'item:shard_1&!party:brom',
          say(
            'Elder Maren',
            'The Verdant Shard! Its light is warm, like spring.',
            'Take the east road to Saltmere. The harbor folk have whispered of pirates who stole something that glows like the sea.',
          ),
        ],
        [null, say('Elder Maren', 'The shards call to one another. Trust their light, Kael.')],
      ],
      'down',
    ),
    npc(
      'guard_block1',
      15,
      2,
      'guard',
      [[null, say('Guard', 'The wilds are dangerous. Elder Maren asked to see you before you leave the village.')]],
      'down',
      '!met_elder',
    ),
    npc('guard_block2', 16, 2, 'guard', [[null, say('Guard', 'Speak with the Elder first. Her hall is east.')]], 'down', '!met_elder'),
    npc(
      'guard',
      17,
      2,
      'guard',
      [
        [
          null,
          say(
            'Guard',
            "Safe travels, Kael. Slimes and rats roam the fields - nothing a sword can't handle.",
            "Tall grass draws monsters. Stick to the road if you're hurt.",
          ),
        ],
      ],
      'down',
      'met_elder',
    ),
    npc(
      'hilde',
      10,
      17,
      'villager2',
      [
        [
          'item:moonpetal',
          [
            ...say('Hilde', 'Is that... a Moonpetal? Oh, Kael!'),
            ['take', 'moonpetal', 1],
            ['quest', 'moonpetal', 2],
            ['give', 'phoenix_feather', 1],
            ['gold', 150],
            ['say', 'Hilde', "Take this feather and some coin. It's all we have. Thank you!"],
          ],
        ],
        [
          'quest:moonpetal<0',
          [
            ...say(
              'Hilde',
              'Kael... my Nell has the marsh fever. The healer says only a Moonpetal can cure it.',
              'They bloom in Thornwood, in the eastern glade. Please, if you see one...',
            ),
            ['quest', 'moonpetal', 0],
          ],
        ],
        ['quest:moonpetal==2', say('Hilde', "Nell's fever broke this morning. She keeps asking about you!")],
        [null, say('Hilde', 'Moonpetals glow faintly blue. Please hurry...')],
      ],
      'up',
    ),
    npc(
      'child',
      18,
      10,
      'child',
      [
        [
          'quest:treasure==0',
          [
            ...say(
              'Pip',
              "Ooh, a pirate map! Lemme see... It's in Squiggle Code! Easy peasy.",
              "Three waves, a well, and an X... That's our beach! Right below Hilde's house, on the sand!",
              'If you find treasure, you have to tell me EVERYTHING.',
            ),
            ['quest', 'treasure', 1],
            ['flag', 'map_read'],
          ],
        ],
        [
          null,
          say('Pip', "When I grow up I'm gonna fight a sea serpent!", "Did you know you can dash with SHIFT? I'm super fast."),
        ],
      ],
      'down',
      null,
      true,
    ),
    npc(
      'fisher',
      26,
      20,
      'sailor',
      [
        [
          null,
          say(
            'Old Tamsin',
            "Fish won't bite. The sea's gone sour.",
            "Forty years I've fished here. Never seen the water this dark.",
            "There's a legend: a keep that sank south of here, with a king still sitting on his throne.",
          ),
        ],
      ],
      'down',
    ),
    npc(
      'villager',
      20,
      14,
      'villager',
      [[null, say('Bram', 'The east road to Saltmere is choked with black thorns.', 'Folk say they grew overnight, out of Thornwood.')]],
      'down',
      null,
      true,
    ),
    npc('shopkeep', 25, 18, 'merchant', [[null, [['shop', 'brine_general']]]], 'up'),
    npc(
      'villager3',
      6,
      10,
      'villager3',
      [
        [
          null,
          say(
            'Corin',
            'Z swings your weapon, X casts your selected spell, 1-4 cast a spell slot, Shift dashes.',
            'Craft new spells from runes in the menu: C, then Spellcraft. Blue crystals heal and save.',
          ),
        ],
      ],
      'down',
      null,
      true,
    ),
  ];
  return { id: 'brinehollow', name: 'Brinehollow', grid: g.rows(), music: 'town', entities, bg: 'field' };
}

// ------------------------------------------------------------- thornwood
const ICE_WALL: ScriptCmd[] = [
  [
    'if',
    'item:ember_heart',
    [...say(null, 'The Ember Heart flares! The ice wall hisses and melts away.'), ['sfx', 'fire'], ['flag', 'ice_melted']],
    say(null, 'A wall of ancient, enchanted ice seals a frozen passage west.', 'Ordinary flame would never melt it.'),
  ],
];

function buildThornwood(): MapDef {
  const g = new Grid(40, 32, 'T');
  g.path([[19, 31], [19, 24]], '.', 2);
  g.ellipse(20, 22, 4, 3, '.');
  g.path([[16, 22], [8, 22], [8, 12]], '.', 2);
  g.ellipse(8, 10, 4, 3, '.');
  g.path([[23, 21], [31, 21], [31, 12]], '.', 2);
  g.path([[31, 22], [31, 27], [35, 27]], '.', 2);
  g.ellipse(33, 9, 4, 3, '.');
  g.path([[8, 7], [8, 5], [18, 5]], '.', 2);
  g.path([[31, 6], [22, 6]], '.', 2);
  g.ellipse(20, 6, 3, 2, '.');
  g.ellipse(20, 2, 6, 2, '.');
  g.rect(0, 0, 40, 1, 'T');
  g.scatter('"', 90, 21, 0, 0, undefined, undefined, '.');
  g.scatter(',', 20, 22, 0, 0, undefined, undefined, '.');
  g.scatter('P', 60, 23, 0, 0, undefined, undefined, 'T');
  for (const [px, py] of [
    [15, 1],
    [25, 1],
    [14, 3],
    [26, 3],
  ]) {
    g.put(px, py, 'P');
  }
  const entities: MapEntity[] = [
    warp(19, 31, 'brinehollow', 15, 1, 'down'),
    warp(20, 31, 'brinehollow', 16, 1, 'down'),
    chest('tw_chest1', 35, 27, null, 1, 150),
    npc(
      'bandit_chief',
      33,
      28,
      'pirate',
      [
        [
          '!bandit_chief_down',
          [
            ...say('Bandit Chief Rourke', 'Well, well. Fresh pockets in my glade.', 'Hand over your gold, or we take it off your corpse!'),
            ['battle', 'bandit_chief', true, 'forest'],
            ['flag', 'bandit_chief_down'],
            ['if', 'quest:bandits==0', [['quest', 'bandits', 1]], []],
            ['say', 'Bandit Chief Rourke', "Argh! Fine, fine! We're leaving!"],
          ],
        ],
      ],
      'down',
      '!bandit_chief_down',
    ),
    chest('tw_chest2', 11, 10, 'form_orb', 1),
    chest('tw_chest3', 36, 9, 'rune_earth', 1),
    chest('tw_chest4', 5, 9, 'antidote', 3),
    crystal(22, 6),
    npc(
      'lyra_npc',
      8,
      9,
      'mage',
      [[null, say('Lyra', 'Stay back! These wolves are mine to... okay, maybe I could use a hand.')]],
      'down',
      '!lyra_joined',
    ),
    trigger(
      'lyra_event',
      7,
      12,
      3,
      1,
      [
        ...say('???', 'Get away from me, you mangy beasts! Ember! EMBER!'),
        ...say('Lyra', 'Out of mana... Hey! You with the sword! A little help?!'),
        ['battle', ['wolf', 'wolf', 'sprite'], false, 'forest'],
        ...say(
          'Lyra',
          "Phew. Thanks. I'm Lyra, apprentice of the Saltmere Mages' Circle.",
          'I came to study the corrupted thorns. Something in the heart of this forest is feeding on a powerful relic.',
          "A shard? Of the Sunken Crown? Then we want the same thing. I'm coming with you!",
        ),
        ['recruit', 'lyra'],
        ['sfx', 'levelup'],
        ['say', null, 'Lyra joined the party!'],
        ['flag', 'lyra_joined'],
      ],
      '!lyra_joined',
    ),
    pickup(
      'moonpetal',
      33,
      7,
      [['give', 'moonpetal', 1], ['flag', 'got_moonpetal'], ['if', 'quest:moonpetal==0', [['quest', 'moonpetal', 1]], []]],
      '!got_moonpetal',
    ),
    boss(
      'thornmother',
      20,
      2,
      'thornmother',
      [
        ...say(
          'Thornmother',
          'Little warm things... come to steal my pretty shard?',
          'It sings to me. It makes my roots so... very... strong.',
          'I will wrap you in thorns and drink you slowly!',
        ),
        ['battle', 'thornmother', true, 'forest', 'boss'],
        ['flag', 'boss_thornmother'],
        ['give', 'shard_1', 1],
        ['give', 'mod_split', 1],
        ['quest', 'main', 2],
        ['sfx', 'levelup'],
        ['say', null, 'As the Thornmother withers, the black thorns across the land crumble to dust.'],
        ['say', null, "The thorns blocking Brinehollow's east road to Saltmere are gone!"],
      ],
      '!boss_thornmother',
    ),
  ];
  return {
    id: 'thornwood',
    name: 'Thornwood',
    grid: g.rows(),
    music: 'dungeon',
    entities,
    bg: 'forest',
    spawns: [
      ['field_1', 5],
      ['forest', 7],
      ['field_2', 2],
    ],
  };
}

// ------------------------------------------------------------- saltmere
function buildSaltmere(): MapDef {
  const g = new Grid(36, 26, '.');
  g.rect(30, 0, 6, 26, '~');
  g.rect(0, 22, 36, 4, '~');
  g.rect(28, 0, 2, 22, 's');
  g.rect(0, 20, 30, 2, 's');
  g.rect(0, 0, 30, 1, 'T');
  g.rect(0, 0, 1, 20, 'T');
  g.scatter(',', 20, 31, 1, 1, 26, 18);
  g.rect(0, 11, 28, 2, '+');
  g.rect(14, 1, 2, 19, '+');
  const doors: Record<string, [number, number]> = {
    inn: g.house(2, 4, 6, 'R'),
    items: g.house(9, 4, 5, 'B'),
    arms: g.house(18, 4, 5, 'B'),
    chapel: g.house(23, 2, 5, 'R'),
    harbor: g.house(19, 14, 5, 'R'),
    mira: g.house(2, 14, 5, 'R'),
    tavern: g.house(8, 14, 5, 'B'),
  };
  for (const [, [x, y]] of Object.entries(doors)) {
    if (y < 11) g.line(x, y + 1, x, 10, '+');
    else g.line(x, 13, x, y - 5, '+');
  }
  g.put(25, 7, '+');
  g.rect(25, 7, 1, 4, '+');
  for (const [, [x, y]] of Object.entries(doors)) g.put(x, y, 'D');
  g.rect(30, 8, 4, 1, '-');
  g.rect(30, 16, 5, 1, '-');
  g.put(12, 2, 'S');
  g.put(0, 11, '+');
  g.put(0, 12, '+');

  const entities: MapEntity[] = [
    warp(0, 11, 'brinehollow', 30, 17, 'left'),
    warp(0, 12, 'brinehollow', 30, 17, 'left'),
    warp(14, 0, 'emberdeep', 21, 30, 'up'),
    warp(15, 0, 'emberdeep', 22, 30, 'up'),
    warp(34, 16, 'grotto', 20, 28, 'up', null, 'grotto_open'),
    barrier(
      'grotto_gate',
      33,
      16,
      'gate',
      [
        [
          'if',
          'item:grotto_key',
          [...say(null, 'You unlock the iron gate with the Grotto Key.'), ['sfx', 'door'], ['flag', 'grotto_open']],
          say(null, 'An iron gate seals the end of the south pier. Beyond it, a sea cave yawns.'),
        ],
      ],
      '!grotto_open',
    ),
    npc(
      'miner_block',
      14,
      1,
      'miner',
      [
        [
          null,
          [
            [
              'if',
              'item:miners_pass',
              [...say('Foreman Odo', 'A pass from Doran himself? Right then. Mind the lava, it bites.'), ['flag', 'miner_ok']],
              say(
                'Foreman Odo',
                "The north road leads to Emberdeep. It's closed. Salamanders, fire bats and worse.",
                "No one goes in without a Miner's Pass from the harbormaster.",
              ),
            ],
          ],
        ],
      ],
      'down',
      '!miner_ok',
    ),
    npc('miner_block2', 15, 1, 'miner', [[null, say('Miner', 'Talk to Foreman Odo.')]], 'down', '!miner_ok'),
    npc(
      'miner',
      16,
      1,
      'miner',
      [[null, say('Foreman Odo', "Something huge stirs at the bottom of the mine. The heat's never been this bad.")]],
      'down',
      'miner_ok',
    ),
    chest('ow_chest2', 1, 2, 'guard_amulet', 1),
    door(doors.inn[0], doors.inn[1], inn(25)),
    door(doors.items[0], doors.items[1], [['shop', 'saltmere_items']]),
    door(doors.arms[0], doors.arms[1], [['shop', 'saltmere_arms']]),
    door(doors.chapel[0], doors.chapel[1], say(null, 'The chapel of the Tide Mother. Candles flicker for the lost at sea.')),
    door(doors.harbor[0], doors.harbor[1], say(null, "The harbormaster's office. A sign reads: 'Ask for Doran outside.'")),
    door(doors.mira[0], doors.mira[1], say(null, "Old Mira's cottage. It smells of lavender and salt.")),
    door(
      doors.tavern[0],
      doors.tavern[1],
      say(
        null,
        'The Rusty Anchor tavern. Sailors sing off-key inside.',
        "Rumor: 'They say Brack's ghost crew walks the Grotto... and the Captain drinks from a glowing blue stone.'",
      ),
    ),
    sign(12, 2, 'SALTMERE - Jewel of the Eastern Coast. Mind the gulls.'),
    crystal(13, 13),
    npc(
      'doran',
      23,
      19,
      'sailor',
      [
        [
          '!saltmere_quest',
          [
            ...say(
              'Harbormaster Doran',
              "Travelers from the west? The bridge is open again? Then there's hope yet.",
              'Saltmere is strangled. Captain Brack and his pirates raid every ship.',
              'A month ago they hauled a glowing blue stone out of the sea - the Tidal Shard, the old priests called it.',
              "Since then his crew... changed. Bones and salt. They hide in the Smuggler's Grotto, past the gate at the end of our south pier.",
              'This key opens the grotto gate. Bring that shard back, and the town owes you everything.',
            ),
            ['give', 'grotto_key', 1],
            ['flag', 'saltmere_quest'],
            ['quest', 'main', 3],
          ],
        ],
        [
          'boss_brack&!item:miners_pass',
          [
            ...say(
              'Harbormaster Doran',
              'Brack is gone? The seas are ours again!',
              'The priests say the next shard burns in Emberdeep, the old mine up the north road.',
              'Foreman Odo guards it. Show him this pass.',
            ),
            ['give', 'miners_pass', 1],
            ['gold', 500],
            ['quest', 'main', 4],
          ],
        ],
        [null, say('Harbormaster Doran', 'May the tides carry you, friends.')],
      ],
      'up',
    ),
    npc(
      'brom',
      26,
      9,
      'cleric',
      [
        ['!saltmere_quest', say('Brother Brom', "Peace be with you. I pray for the sailors lost to Brack's raids. So many...")],
        [
          'saltmere_quest&!party:brom',
          [
            ...say(
              'Brother Brom',
              'You go to face Brack? Into the Grotto of the walking dead?',
              "Then you will need the Tide Mother's light. And a healer.",
              'I have mended sailors for twenty years. Let me mend you.',
            ),
            ['recruit', 'brom'],
            ['sfx', 'levelup'],
            ['say', null, 'Brom joined the party!'],
            ['flag', 'brom_joined'],
          ],
        ],
        [null, say('Brother Brom', '...')],
      ],
      'down',
      '!party:brom',
    ),
    npc(
      'mira',
      3,
      19,
      'oldwoman',
      [
        [
          'item:lost_locket',
          [
            ...say('Old Mira', 'My locket! You found it! Oh, bless you...', 'No, you keep it, dearie. It brought me luck for fifty years. Let it protect you now.'),
            ['take', 'lost_locket', 1],
            ['give', 'lucky_locket', 1],
            ['quest', 'locket', 2],
          ],
        ],
        [
          'quest:locket<0',
          [
            ...say('Old Mira', 'Oh, dearie, have you seen a silver locket? My late husband gave it to me.', "Those pirates snatched it and fled into their Grotto. I'll never see it again..."),
            ['quest', 'locket', 0],
          ],
        ],
        ['quest:locket==2', say('Old Mira', 'Wear it well, dearie.')],
        [null, say('Old Mira', 'Somewhere in that Grotto... my locket...')],
      ],
      'up',
    ),
    npc(
      'hale',
      16,
      10,
      'guard',
      [
        [
          'bandit_chief_down&quest:bandits<2',
          [
            ...say('Captain Hale', 'Rourke fled? Hah! Fine work.', "Here - a soldier's ring, and your bounty."),
            ['give', 'power_ring', 1],
            ['gold', 300],
            ['quest', 'bandits', 2],
          ],
        ],
        [
          'quest:bandits<0',
          [
            ...say(
              'Captain Hale',
              'Bandits have been raiding travelers. Chief Rourke camps in the eastern glade of Thornwood.',
              "Bring that rat down and I'll reward you from the town coffers.",
            ),
            ['quest', 'bandits', 0],
          ],
        ],
        [null, say('Captain Hale', 'Saltmere guard stands ready.')],
      ],
    ),
    npc(
      'sailor1',
      32,
      8,
      'sailor',
      [
        [
          null,
          say(
            'Sailor',
            "Ship's grounded until the pirates are dealt with.",
            'Ever seen a whirlpool the size of a town? I have. South of Brinehollow. Never sailing there again.',
          ),
        ],
      ],
      'left',
    ),
    npc(
      'kid',
      9,
      12,
      'child',
      [
        [
          null,
          say(
            'Tilly',
            'My papa says magic users are weak to physical attacks but strong against magic.',
            'And skeletons hate holy light! Everybody knows that.',
          ),
        ],
      ],
      'down',
      null,
      true,
    ),
    npc(
      'woman',
      22,
      11,
      'villager2',
      [
        [
          null,
          say(
            'Fishwife Greta',
            'The Wandering Trader camps north-east, by the frozen lands.',
            'Pricey, but the best steel this side of the sea.',
          ),
        ],
      ],
      'down',
      null,
      true,
    ),
  ];
  return { id: 'saltmere', name: 'Saltmere', grid: g.rows(), music: 'town', entities, bg: 'beach' };
}

// ------------------------------------------------------------- grotto
function buildGrotto(): MapDef {
  const g = new Grid(40, 30, 'X');
  g.path([[20, 29], [20, 24]], 'c', 2);
  g.ellipse(20, 21, 7, 3, 'c');
  g.rect(3, 17, 34, 2, '~');
  g.rect(20, 17, 2, 2, '|');
  g.ellipse(20, 13, 8, 3, 'c');
  g.path([[12, 13], [5, 13], [5, 6]], 'c', 2);
  g.ellipse(6, 4, 3, 2, 'c');
  g.path([[28, 13], [34, 13], [34, 6]], 'c', 2);
  g.ellipse(33, 4, 3, 2, 'c');
  g.path([[20, 10], [20, 5]], 'c', 2);
  g.ellipse(20, 3, 5, 2, 'c');
  for (const [px, py] of [
    [14, 21],
    [26, 21],
    [13, 13],
    [27, 13],
    [16, 3],
    [24, 3],
  ]) {
    g.put(px, py, 'Q');
  }
  g.ellipse(25, 22, 1, 1, '~');
  g.ellipse(15, 12, 1, 0, '~');
  const entities: MapEntity[] = [
    warp(20, 29, 'saltmere', 32, 16, 'left'),
    warp(21, 29, 'saltmere', 32, 16, 'left'),
    chest('gr_locket', 5, 3, 'lost_locket', 1),
    chest('gr_chest1', 34, 3, null, 1, 400),
    chest('gr_chest2', 32, 3, 'rune_water', 1),
    chest('gr_chest3', 8, 4, 'silk_robe', 1),
    chest('gr_chest4', 26, 20, 'hi_potion', 2),
    chest('gr_map', 16, 23, 'treasure_map', 1),
    crystal(21, 8),
    npc('ghost_sailor', 18, 20, 'spirit', [
      [null, say('Drowned Sailor', 'Brack... made us dig... the stone...', 'It whispered of a king beneath the waves. Free us... please...')],
    ]),
    boss(
      'brack',
      20,
      2,
      'captain',
      [
        ...say(
          'Captain Brack',
          "Arr, so the landlubbers finally came knockin'.",
          'This shard gave me an undying crew! The King below promised me the whole sea!',
          "Ye'll make fine deckhands... once ye're DEAD!",
        ),
        ['battle', 'captain_brack', true, 'cave', 'boss'],
        ['flag', 'boss_brack'],
        ['give', 'shard_2', 1],
        ['give', 'mod_homing', 1],
        ['sfx', 'levelup'],
        ['say', null, 'Captain Brack crumbles to salt and bone. The Tidal Shard is yours!'],
        ['say', 'Lyra', "Two shards. Let's get back to Harbormaster Doran in Saltmere."],
      ],
      '!boss_brack',
    ),
  ];
  return { id: 'grotto', name: "Smuggler's Grotto", grid: g.rows(), music: 'cave', entities, bg: 'cave', spawns: [['grotto', 11]] };
}

// ------------------------------------------------------------- emberdeep
function buildEmberdeep(): MapDef {
  const g = new Grid(44, 32, 'X');
  g.path([[21, 31], [21, 25]], 'a', 2);
  g.ellipse(22, 22, 8, 3, 'a');
  g.ellipse(22, 22, 3, 1, 'L');
  g.path([[14, 22], [6, 22], [6, 8]], 'a', 2);
  g.ellipse(7, 6, 4, 2, 'a');
  g.path([[30, 22], [37, 22], [37, 8]], 'a', 2);
  g.ellipse(36, 6, 4, 2, 'a');
  g.path([[10, 5], [33, 5]], 'a', 2);
  g.ellipse(22, 4, 6, 2, 'a');
  g.rect(10, 12, 24, 6, 'a');
  g.rect(10, 14, 24, 2, 'L');
  g.path([[21, 7], [21, 11]], 'a', 2);
  g.rect(8, 12, 2, 2, 'L');
  g.rect(0, 5, 4, 2, 'a');
  g.ellipse(36, 16, 1, 1, 'L');
  for (const [px, py] of [
    [4, 15],
    [39, 15],
    [16, 22],
    [28, 22],
  ]) {
    g.put(px, py, 'Q');
  }
  const entities: MapEntity[] = [
    warp(21, 31, 'saltmere', 14, 2, 'down'),
    warp(22, 31, 'saltmere', 15, 2, 'down'),
    warp(0, 5, 'frostspire', 19, 32, 'up'),
    warp(0, 6, 'frostspire', 20, 32, 'up'),
    barrier('ice_wall', 1, 5, 'icebarrier', ICE_WALL, '!ice_melted'),
    barrier('ice_wall2', 1, 6, 'icebarrier', ICE_WALL, '!ice_melted'),
    chest('em_chest1', 4, 7, 'form_beam', 1),
    chest('em_chest2', 39, 6, 'steel_blade', 1),
    chest('em_chest3', 9, 6, 'mod_pierce', 1),
    chest('em_chest4', 34, 6, 'scale_armor', 1),
    chest('em_chest5', 22, 11, 'phoenix_feather', 1),
    crystal(21, 11),
    npc('miner_ghost', 6, 18, 'miner', [
      [
        null,
        say(
          'Trapped Miner',
          'The wyrm... it woke when the red stone started to glow.',
          "Water and ice hurt it. Don't let it breathe on all of you at once!",
        ),
      ],
    ]),
    boss(
      'wyrm',
      22,
      3,
      'wyrm',
      [
        ...say(
          null,
          'The ground trembles. A colossal wyrm uncoils from the magma.',
          'Its eyes blaze with the light of the Ember Shard embedded in its brow.',
        ),
        ['shake'],
        ['battle', 'magma_wyrm', true, 'ember', 'boss'],
        ['flag', 'boss_wyrm'],
        ['give', 'shard_3', 1],
        ['give', 'mod_linger', 1],
        ['give', 'ember_heart', 1],
        ['quest', 'main', 5],
        ['sfx', 'levelup'],
        ['say', null, "You obtained the Ember Shard and the wyrm's Ember Heart!"],
        ['say', 'Brom', 'That heart still burns... It could melt the frozen passage in the west of this mine. It leads to Frostspire.'],
      ],
      '!boss_wyrm',
    ),
  ];
  return {
    id: 'emberdeep',
    name: 'Emberdeep',
    grid: g.rows(),
    music: 'cave',
    entities,
    bg: 'ember',
    spawns: [
      ['ember', 10],
      ['field_3', 3],
    ],
  };
}

// ------------------------------------------------------------- frostspire
function buildFrostspire(): MapDef {
  const g = new Grid(40, 34, 'z');
  g.path([[19, 33], [19, 27]], '*', 2);
  g.ellipse(20, 25, 8, 2, 'I');
  g.path([[13, 25], [5, 25], [5, 18], [30, 18], [30, 11], [10, 11], [10, 5], [18, 5]], '*', 2);
  g.path([[28, 25], [33, 25]], '*', 2);
  g.ellipse(34, 25, 3, 2, '*');
  g.path([[31, 11], [33, 11]], 'I', 2);
  g.ellipse(34, 11, 3, 2, 'I');
  g.ellipse(25, 4, 6, 2, '*');
  g.path([[18, 5], [20, 5]], '*', 2);
  g.ellipse(18, 18, 4, 1, 'I');
  for (const [px, py] of [
    [13, 25],
    [27, 24],
    [14, 3],
    [36, 3],
    [22, 11],
    [8, 18],
  ]) {
    const ch = g.get(px, py);
    if (ch === '*' || ch === 'I') g.put(px, py, 'q');
  }
  g.put(13, 25, 'q');
  const entities: MapEntity[] = [
    warp(19, 33, 'emberdeep', 2, 5, 'right'),
    warp(20, 33, 'emberdeep', 2, 6, 'right'),
    npc('trader', 15, 25, 'merchant', [
      [null, [...say('Wandering Trader', 'Ah, a customer! Out here, you need the best gear. And I have it.'), ['shop', 'camp_trader']]],
    ]),
    chest('fs_chest1', 36, 25, 'sage_ring', 1),
    chest('fs_chest2', 36, 11, 'form_wall', 1),
    chest('fs_chest3', 6, 19, 'mystic_robe', 1),
    chest('fs_chest4', 11, 6, 'rune_ice', 1),
    crystal(20, 6),
    npc('frozen_knight', 29, 19, 'guard', [
      [null, say('Frozen Knight', "So... cold... The Lich... was once the King's court wizard.", 'Fire... and holy light... are its bane.')],
    ]),
    boss(
      'lich',
      25,
      3,
      'lich',
      [
        ...say(
          'Frost Lich',
          'The Ember Heart... clever. But warmth always fades.',
          'I served the King in life. I serve him still in death.',
          'Your hearts will freeze, and the shards will go home to my master!',
        ),
        ['battle', 'frost_lich', true, 'ice', 'boss'],
        ['flag', 'boss_lich'],
        ['give', 'shard_4', 1],
        ['give', 'mod_chain', 1],
        ['quest', 'main', 6],
        ['sfx', 'levelup'],
        ['say', null, 'You obtained the Frost Shard! The four shards begin to hum together...'],
        ['shake'],
        ['say', 'Lyra', "Did you feel that? Something just rose from the sea... at Brinehollow's old dock!"],
        ['say', 'Kael', "The Sunken Keep. The Drowned King holds the last shard. Let's end this."],
      ],
      '!boss_lich',
    ),
  ];
  return {
    id: 'frostspire',
    name: 'Frostspire Ruins',
    grid: g.rows(),
    music: 'ice',
    entities,
    bg: 'ice',
    spawns: [
      ['frost', 10],
      ['field_4', 4],
    ],
  };
}

// ------------------------------------------------------------- sunken keep
function buildKeep(): MapDef {
  const g = new Grid(40, 40, 'K');
  g.path([[19, 39], [19, 33]], 'u', 2);
  g.rect(10, 26, 20, 7, 'u');
  for (const [px, py] of [
    [12, 28],
    [12, 31],
    [27, 28],
    [27, 31],
  ]) {
    g.put(px, py, 'i');
  }
  g.path([[10, 29], [4, 29], [4, 10]], 'u', 2);
  g.rect(2, 5, 8, 5, 'u');
  g.path([[29, 29], [35, 29], [35, 10]], 'u', 2);
  g.rect(31, 5, 8, 5, 'u');
  g.rect(2, 18, 36, 3, '~');
  g.rect(4, 18, 2, 3, '|');
  g.rect(35, 18, 2, 3, '|');
  g.rect(9, 8, 22, 2, 'u');
  g.rect(14, 1, 12, 6, 'u');
  g.rect(19, 7, 2, 1, 'u');
  for (const [px, py] of [
    [15, 2],
    [24, 2],
    [15, 5],
    [24, 5],
  ]) {
    g.put(px, py, 'i');
  }
  const entities: MapEntity[] = [
    warp(19, 39, 'brinehollow', 27, 21, 'down'),
    warp(20, 39, 'brinehollow', 27, 21, 'down'),
    npc('keep_spirit', 20, 27, 'spirit', [
      [
        null,
        [
          ...say('Spirit of the Keep', 'I was a merchant, before the sea took this place.', 'Coin means nothing to me now... but I still like to haggle.'),
          ['shop', 'keep_spirit'],
        ],
      ],
    ]),
    npc('queen_spirit', 17, 30, 'noble', [
      [
        null,
        say(
          "Queen Ysolde's Echo",
          'My husband was a just king, once.',
          "The crown's power drowned his heart long before the sea drowned his keep.",
          'The Keep Sigil lies in the east wing. Please... set him free.',
        ),
      ],
    ]),
    trigger('keep_enter', 19, 36, 2, 1, [['flag', 'keep_entered'], ['quest', 'main', 7]], '!keep_entered&quest:main==6'),
    crystal(22, 27),
    crystal(23, 9),
    chest('kp_sigil', 37, 6, 'keep_sigil', 1),
    chest('kp_chest1', 33, 6, 'tidecaller_mail', 1),
    chest('kp_chest2', 3, 6, 'crownsworn', 1),
    chest('kp_chest3', 8, 6, 'starseer', 1),
    chest('kp_chest4', 5, 8, 'rune_dark', 1),
    chest('kp_chest5', 36, 8, 'rune_holy', 1),
    barrier(
      'sanctum_gate1',
      19,
      7,
      'gate',
      [
        [
          'if',
          'item:keep_sigil',
          [...say(null, 'The Keep Sigil glows. The great gate grinds open.'), ['sfx', 'quake'], ['flag', 'sanctum_open']],
          say(null, 'A massive gate engraved with a crown. There is a sigil-shaped hollow in its center.'),
        ],
      ],
      '!sanctum_open',
    ),
    barrier(
      'sanctum_gate2',
      20,
      7,
      'gate',
      [
        [
          'if',
          'item:keep_sigil',
          [...say(null, 'The Keep Sigil glows. The great gate grinds open.'), ['sfx', 'quake'], ['flag', 'sanctum_open']],
          say(null, 'The gate will not budge.'),
        ],
      ],
      '!sanctum_open',
    ),
    boss(
      'king',
      20,
      2,
      'king',
      [
        ...say(
          'The Drowned King',
          "So. The fisherman's son brings my crown home.",
          'Four shards, carried so lovingly to my door. How thoughtful.',
          'I drowned my kingdom to keep this crown. Do you think I fear a boy with a sword?',
          'Kneel, and become the tide!',
        ),
        ...say('Kael', 'For Brinehollow. For my father. For everyone you drowned!'),
        ['battle', 'drowned_king', true, 'boss', 'final'],
        ['flag', 'boss_king'],
        ['give', 'shard_5', 1],
        ['quest', 'main', 8],
        ['ending'],
      ],
      '!boss_king',
    ),
  ];
  return { id: 'sunken_keep', name: 'The Sunken Keep', grid: g.rows(), music: 'keep', entities, bg: 'keep', spawns: [['keep', 13]] };
}

function buildArena(): MapDef {
  const g = new Grid(40, 28, '_');
  g.frame('Z', 2);
  for (const [x, y] of [
    [10, 8],
    [29, 8],
    [10, 19],
    [29, 19],
    [19, 6],
    [20, 6],
    [19, 21],
    [20, 21],
  ]) {
    g.put(x, y, 'i');
  }
  g.ellipse(20, 14, 3, 2, 'L');
  g.rect(6, 13, 3, 2, '~');
  g.rect(31, 13, 3, 2, '~');
  for (const [x, y] of [
    [14, 11],
    [25, 11],
    [14, 17],
    [25, 17],
  ]) {
    g.put(x, y, 'Q');
  }
  const spawns: [number, number][] = [
    [4, 4],
    [35, 4],
    [4, 23],
    [35, 23],
    [20, 3],
    [20, 24],
    [4, 14],
    [35, 14],
  ];
  return { id: 'arena', name: 'Crystal Arena', grid: g.rows(), music: 'boss', entities: [], bg: 'boss', arena_spawns: spawns };
}

export const MAP_BUILDERS: Record<string, () => MapDef> = {
  arena: buildArena,
  home: buildHome,
  brinehollow: buildBrinehollow,
  thornwood: buildThornwood,
  saltmere: buildSaltmere,
  grotto: buildGrotto,
  emberdeep: buildEmberdeep,
  frostspire: buildFrostspire,
  sunken_keep: buildKeep,
};

const MAPS: Record<string, MapDef> = {};

export function getMap(mid: string): MapDef {
  if (!MAPS[mid]) {
    MAPS[mid] = MAP_BUILDERS[mid]();
  }
  return MAPS[mid];
}
