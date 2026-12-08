import test from 'node:test';
import assert from 'node:assert/strict';
import * as db from './db';
import { SOLID } from './mapgrid';
import { Inp, Sim, T } from './sim';
import * as SP from './spells';
import { Character, GameState } from './state';
import { getMap, MAP_BUILDERS } from './worldData';

test('Spellcraft compiles single elements, all 12 hybrids, and modifiers', () => {
  const fireBolt = SP.compileSpell(SP.makeSpell(['fire'], 'bolt'));
  assert.ok(fireBolt);
  assert.equal(fireBolt.name, 'Fire Bolt');
  assert.equal(fireBolt.harm, true);
  assert.equal(fireBolt.heal, false);

  const healNova = SP.compileSpell(SP.makeSpell(['life'], 'nova'));
  assert.ok(healNova);
  assert.equal(healNova.heal, true);
  assert.equal(healNova.harm, false);

  // Check all 12 hybrids resolve by name regardless of element order
  for (const [key, hdef] of Object.entries(SP.HYBRIDS)) {
    const [a, b] = key.split('+') as [SP.ElementKey, SP.ElementKey];
    const c1 = SP.compileSpell(SP.makeSpell([a, b], 'orb'));
    const c2 = SP.compileSpell(SP.makeSpell([b, a], 'orb'));
    assert.ok(c1 && c2);
    assert.equal(c1.name, `${hdef.name} Orb`);
    assert.equal(c2.name, `${hdef.name} Orb`);
  }

  // Modifiers adjust count/cost/cd/homing/pierce/chain/linger
  const modSpell = SP.compileSpell(SP.makeSpell(['bolt', 'fire'], 'bolt', ['split', 'homing']));
  assert.ok(modSpell);
  assert.equal(modSpell.count, 3);
  assert.ok(modSpell.homing > 0);
  assert.ok(modSpell.name.includes('Plasma'));

  // Invalid spell rejected
  assert.equal(SP.compileSpell(null), null);
  assert.equal(SP.compileSpell({ els: [], shape: 'bolt', mods: [] }), null);
});

test('All 9 maps build cleanly with valid warps, encounters, enemies, and shop items', () => {
  const mapIds = Object.keys(MAP_BUILDERS);
  assert.equal(mapIds.length, 9);

  for (const id of mapIds) {
    const m = getMap(id);
    assert.equal(m.id, id);
    assert.ok(m.grid.length > 0 && m.grid[0].length > 0);
    const w = m.grid[0].length;
    for (const row of m.grid) assert.equal(row.length, w);

    for (const e of m.entities) {
      if (e.type === 'warp') {
        assert.ok(e.to && e.to in MAP_BUILDERS, `Invalid warp destination ${e.to} in ${id}`);
        const dest = getMap(e.to);
        assert.ok(e.tx !== undefined && e.ty !== undefined);
        assert.ok(e.tx >= 0 && e.tx < dest.grid[0].length);
        assert.ok(e.ty >= 0 && e.ty < dest.grid.length);
        assert.ok(!SOLID.has(dest.grid[e.ty][e.tx]), `Warp target (${e.tx},${e.ty}) in ${e.to} is solid`);
      }
    }
    for (const [zone] of m.spawns ?? []) {
      assert.ok(zone in db.ENCOUNTERS, `Unknown encounter zone ${zone} in ${id}`);
      for (const grp of db.ENCOUNTERS[zone]) {
        for (const eid of grp) assert.ok(eid in db.ENEMIES, `Unknown enemy ${eid} in encounter ${zone}`);
      }
    }
  }

  for (const [sid, stock] of Object.entries(db.SHOPS)) {
    for (const item of stock) {
      assert.ok(item in db.ITEMS, `Unknown shop item ${item} in ${sid}`);
    }
  }

  for (const [gid, list] of Object.entries(db.BOSS_GROUPS)) {
    for (const eid of list) {
      assert.ok(eid in db.ENEMIES, `Unknown boss group enemy ${eid} in ${gid}`);
    }
  }
});

test('GameState condition evaluator, Character leveling, and serialization round-trip', () => {
  const st = new GameState();
  assert.equal(st.check(null), true);
  assert.equal(st.check('!started'), true);
  st.flags.add('started');
  assert.equal(st.check('started'), true);
  assert.equal(st.check('!started'), false);
  assert.equal(st.check('started&item:potion'), true);
  assert.equal(st.check('party:kael&!party:lyra'), true);

  st.recruit('lyra');
  assert.equal(st.check('party:lyra'), true);
  st.addItem('shard_1', 1);
  st.addItem('shard_2', 1);
  assert.equal(st.check('shards>=2'), true);
  assert.equal(st.check('shards>=3'), false);

  st.setQuest('main', 2);
  assert.equal(st.check('quest:main==2'), true);
  assert.equal(st.check('quest:main>=2'), true);
  assert.equal(st.check('quest:main<3'), true);

  const kael = st.party[0];
  const ups = kael.gainXp(500);
  assert.ok(ups.length >= 2);
  assert.ok(kael.level >= 3);

  const round = GameState.fromDict(st.toDict());
  assert.equal(round.party.length, 2);
  assert.equal(round.party[0].level, kael.level);
  assert.equal(round.flags.has('started'), true);
  assert.equal(round.shards(), 2);
  assert.equal(round.questStage('main'), 2);
});

test('Sim handles hero movement, BFS wall pathfinding, combat, and arena KO victory', () => {
  const st = new GameState();
  const sim = new Sim(st, 'campaign');
  const hero = sim.addHero(st.party[0], 0, null);
  const m = getMap('brinehollow');
  sim.loadMap(m, [14, 13], m.entities.filter((e) => st.check(e.show)));

  const startX = hero.x;
  const inp = sim.inputs.get(0) ?? new Inp();
  sim.inputs.set(0, inp);
  inp.mx = 1;
  for (let i = 0; i < 20; i++) sim.step(0.03);
  assert.ok(hero.x > startX + 10, 'Hero should move right');

  // Test melee combat & BFS steering in Thornwood
  const tw = getMap('thornwood');
  sim.loadMap(tw, [3, 18], tw.entities.filter((e) => st.check(e.show)));
  const e = sim.makeEnemy('slime', hero.x + 18, hero.y);
  assert.ok(e.alive);
  const initialHp = e.hp;
  inp.mx = 0;
  inp.my = 0;
  hero.fx = 1;
  hero.fy = 0;
  inp.atk = true;
  sim.step(0.03);
  assert.ok(e.hp < initialHp || !e.alive, 'Melee attack should damage enemy in front');

  // Test BFS waypoint steering returns finite unit vector
  const [sx, sy] = sim.steer(hero, 20 * T, 10 * T, 0.25);
  assert.ok(Number.isFinite(sx) && Number.isFinite(sy));
  assert.ok(Math.hypot(sx, sy) > 0.5);

  // Arena mode kill limit
  const ast = new GameState();
  const h1 = new Character('kael', 20);
  const h2 = new Character('lyra', 20);
  h2.name = 'Bot Juno';
  ast.party = [h1];
  const asim = new Sim(ast, 'arena');
  const a1 = asim.addHero(h1, 0, null);
  const a2 = asim.addHero(h2, null, 'bot');
  const amap = getMap('arena');
  asim.arenaSpawns = amap.arena_spawns ?? [[3, 3], [22, 3]];
  asim.killLimit = 1;
  asim.loadMap(amap, [3, 3], []);
  a1.x = 6 * T;
  a1.y = 6 * T;
  a2.x = 6 * T + 10;
  a2.y = 6 * T;
  a2.hp = 1;
  asim.damage(a1, a2, 5.0, 'melee');
  assert.equal(asim.winner, a1.name);
});

test('resolveQuestTracker updates primary objective, side quests, and Crown Shards dynamically', async () => {
  const { resolveQuestTracker } = await import('./questTracker');
  const st = new GameState();

  // 1. Prologue start inside Kael's house before speaking with Mother
  st.mapId = 'home';
  let snap = resolveQuestTracker(st);
  assert.equal(snap.primary.title, 'The Sunken Crown');
  assert.match(snap.primary.objective, /Speak with Mother/i);
  assert.equal(snap.shardsCollected, 0);
  assert.equal(snap.sideQuests.length, 0);

  // 2. Outside in Brinehollow before speaking with Elder Maren
  st.mapId = 'brinehollow';
  snap = resolveQuestTracker(st);
  assert.equal(snap.primary.objective, db.QUESTS.main.stages[0]);

  // 3. Advancing main quest + collecting Crown Shards + starting side quests
  st.setQuest('main', 1);
  st.addItem('shard_1', 1);
  st.setQuest('moonpetal', 0);
  st.setQuest('bandits', 1);
  snap = resolveQuestTracker(st);
  assert.equal(snap.primary.objective, db.QUESTS.main.stages[1]);
  assert.equal(snap.shardsCollected, 1);
  assert.deepEqual(snap.shardMask, [true, false, false, false, false]);
  assert.equal(snap.sideQuests.length, 2);
  assert.equal(snap.sideQuests[0].id, 'moonpetal');
  assert.equal(snap.sideQuests[1].id, 'bandits');

  // 4. Stage 4 dynamically refines objective once Miner's Pass is acquired
  st.setQuest('main', 4);
  snap = resolveQuestTracker(st);
  assert.match(snap.primary.objective, /Miner's Pass/i);
  st.addItem('miners_pass', 1);
  snap = resolveQuestTracker(st);
  assert.doesNotMatch(snap.primary.objective, /Miner's Pass/i);
  assert.match(snap.primary.objective, /Ember Shard/i);

  // 5. Completed side quests automatically clear from active corner objectives
  st.setQuest('moonpetal', 2);
  snap = resolveQuestTracker(st);
  assert.equal(snap.sideQuests.length, 1);
  assert.equal(snap.sideQuests[0].id, 'bandits');
});

