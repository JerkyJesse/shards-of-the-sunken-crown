"""v2.1 polish: retry-from-region checkpoint, pathfinding, telegraphs and feedback."""
from helpers import game, step, key, Z, DOWN

from rpg.state import GameState, Character


def make_state(level=5, party=("kael",), mid="thornwood", pos=None):
    from rpg.world_data import get_map
    st = GameState()
    st.party = [Character(h, level) for h in party]
    m = get_map(mid)
    if pos is None:
        w = next(e for e in m["entities"] if e["type"] == "warp")
        pos = (w["x"], w["y"])
    st.map_id, st.pos = mid, tuple(pos)
    return st


def wait_scene(g, name, frames=400):
    for _ in range(frames):
        if g.scene.__class__.__name__ == name and not g.busy:
            return True
        step(g, 1)
    return g.scene.__class__.__name__ == name


def test_checkpoint_stored_on_region_entry():
    from rpg.scenes.play import PlayScene
    g = game()
    g.checkpoint = None
    g.state = make_state()
    g.reset(PlayScene(g))
    cp = g.checkpoint
    assert cp and cp["state"]["map_id"] == "thornwood"
    assert cp["name"] == g.scene.map["name"]
    g.state.gold += 999
    g.state.inventory["potion"] = 42
    assert cp["state"]["gold"] != g.state.gold
    assert cp["state"]["inventory"].get("potion") != 42


def test_retry_after_party_wipe_restores_region_entry():
    from rpg.scenes.play import PlayScene
    g = game()
    g.state = make_state()
    gold0 = g.state.gold
    g.reset(PlayScene(g))
    p = g.scene
    g.state.gold += 500
    for h in p.sim.heroes():
        h.hp = 0
    assert wait_scene(g, "GameOverScene")
    go = g.scene
    assert go.checkpoint is not None
    assert go.menu.index == 0
    step(g, 40)
    step(g, 1, [key(Z)])
    assert wait_scene(g, "PlayScene")
    assert g.state.map_id == "thornwood"
    assert g.state.gold == gold0
    assert all(c.hp == c.max_hp for c in g.state.party)
    assert all(h.alive for h in g.scene.sim.heroes())


def test_gameover_without_checkpoint_keeps_two_options():
    from rpg.scenes.title import GameOverScene
    g = game()
    g.checkpoint = None
    g.reset(GameOverScene(g))
    assert g.scene.checkpoint is None
    assert len(g.scene.menu.options) == 2
    step(g, 40)
    step(g, 1, [key(DOWN)])


WALL_MAP = [
    "####################",
    "#..................#",
    "#..................#",
    "#........#.........#",
    "#........#.........#",
    "#........#.........#",
    "#........#.........#",
    "#........#.........#",
    "#........#.........#",
    "##########.........#",
    "####################",
]


def wall_sim(mode="campaign"):
    from rpg.action import Sim
    st = GameState()
    st.party = [Character("kael", 10)]
    sim = Sim(st, mode)
    sim.add_hero(st.party[0], pid=0)
    m = {"id": "test_wall", "name": "Test", "grid": WALL_MAP, "entities": []}
    sim.load_map(m, (3, 6), [])
    return sim


def test_flow_field_routes_around_wall():
    sim = wall_sim()
    f = sim.flow_to(3, 6)
    assert f[6][12] > 0
    assert f[6][12] > abs(12 - 3) + 2
    assert f[0][0] == -1


def test_enemy_paths_around_wall_to_reach_hero():
    from rpg.action import T
    sim = wall_sim()
    hero = sim.player(0)
    hero.char.hp = 10 ** 6
    e = sim.make_enemy("slime", 12 * T + 8, 6 * T + 10)
    e.aggro = True
    start = abs(e.x - hero.x)
    for _ in range(int(20 / (1 / 60))):
        sim.inputs[0].mx = sim.inputs[0].my = 0
        sim.step(1 / 60)
        if abs(e.x - hero.x) < 24 and abs(e.y - hero.y) < 24:
            break
    assert abs(e.x - hero.x) < 24 and abs(e.y - hero.y) < 24, (start, e.x, e.y, hero.x, hero.y)


def test_companion_follows_through_gap():
    from rpg.action import T
    sim = wall_sim()
    lyra = Character("lyra", 10)
    sim.state.party.append(lyra)
    ally = sim.add_hero(lyra, ai="ally")
    hero = sim.player(0)
    ally.x, ally.y = 12 * T + 8, 6 * T + 10
    hero.x, hero.y = 4 * T + 8, 6 * T + 10
    for _ in range(int(12 / (1 / 60))):
        sim.step(1 / 60)
    assert ally.x < 9 * T, (ally.x, ally.y)


def test_boss_charge_is_telegraphed_before_it_moves():
    from rpg import action
    from rpg.action import T
    sim = wall_sim()
    hero = sim.player(0)
    hero.char.hp = 10 ** 6
    hero.x, hero.y = 14 * T + 8, 3 * T + 10
    b = sim.make_enemy("thornmother", 14 * T + 8, 7 * T + 10)
    b.aggro = True
    b.minions = []
    b.ai_t = 0.0
    b.pattern = 2
    b.fx, b.fy = action.norm(hero.x - b.x, hero.y - b.y)
    d = action.dist(b, hero)
    sim.boss_ai(b, hero, d, 1 / 60, 0.0)
    evs = sim.drain_events()
    warns = [e for e in evs if e["k"] == "warn"]
    assert warns and b.charge_wind == action.CHARGE_WIND and b.charge_t == 0
    assert sim.snapshot()["actors"][-1][9] & 32
    x0, y0 = b.x, b.y
    t = 0.0
    while b.charge_wind > 0:
        sim.boss_ai(b, hero, d, 1 / 60, 0.0)
        t += 1 / 60
        if b.charge_wind > 0:
            assert (b.x, b.y) == (x0, y0)
    assert abs(t - action.CHARGE_WIND) < 0.05 and b.charge_t > 0
    sim.boss_ai(b, hero, d, 1 / 60, 0.0)
    assert (b.x, b.y) != (x0, y0)


def test_view_draws_telegraphs_low_hp_and_survives_bad_warn_events():
    from rpg.view import View
    from rpg.action import Sim
    from rpg.world_data import get_map
    g = game()
    st = make_state(10)
    sim = Sim(st)
    sim.add_hero(st.party[0], pid=0)
    m = get_map("thornwood")
    sim.load_map(m, st.pos, [])
    for a in list(sim.enemies()):
        sim.actors.remove(a)
    hero = sim.player(0)
    e = sim.make_enemy("slime", hero.x + 20, hero.y)
    e.windup = 0.2
    v = View(g)
    v.add_events([{"k": "warn", "x": 10, "y": 10, "x2": 90, "y2": 40, "d": 0.4, "w": 18},
                  {"k": "warn", "x": "a", "y": None},
                  {"k": "warn", "x": 0, "y": 0, "x2": 10 ** 9, "y2": 0},
                  {"k": "warn"}])
    assert len(v.warns) == 1
    hud = sim.hud_for(0)
    snap = sim.snapshot()
    v.draw(g.screen, snap, 0, hud, [], set())
    hero.hp = 1
    snap = sim.snapshot()
    v.draw(g.screen, snap, 0, hud, [], set())
    assert v.hurt_t > 0 and v.vignette is not None
    v.update(1.0)
    assert not v.warns


def test_interact_prompt_shows_when_facing_npc():
    from rpg.action import T
    from rpg.scenes.play import PlayScene
    g = game()
    g.state = make_state(5, mid="brinehollow", pos=(14, 13))
    g.reset(PlayScene(g))
    p = g.scene
    for a in list(p.sim.enemies()):
        p.sim.actors.remove(a)
    npc = next(e for e in p.sim.statics if e["type"] == "npc" and p.talk_script(e))
    h = p.local_hero()
    h.x, h.y = npc["x"] * T + 8, (npc["y"] + 1) * T + 10
    h.fx, h.fy, h.dir = 0.0, -1.0, "up"
    assert p.interact_target() is npc
    calls = []
    orig = p.view.draw_prompt
    p.view.draw_prompt = lambda *a: (calls.append(a), orig(*a))
    p.draw(g.screen)
    assert calls and calls[-1][-1] == "Talk"
    h.fx, h.fy, h.dir = 0.0, 1.0, "down"
    assert p.interact_target() is not npc
    h.fx, h.fy, h.dir = 0.0, -1.0, "up"
    p.show_map = True
    assert p.interact_target() is None
