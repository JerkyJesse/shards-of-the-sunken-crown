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


def test_hud_reports_auto_aim_target_and_respects_shape_and_life():
    from rpg import spells as SP
    from rpg.action import Sim
    from rpg.world_data import get_map
    st = make_state(10, party=("lyra",))
    sim = Sim(st)
    hero = sim.add_hero(st.party[0], pid=0)
    m = get_map("thornwood")
    sim.load_map(m, st.pos, [])
    for a in list(sim.enemies()):
        sim.actors.remove(a)
    hero.x, hero.y = 160.0, 160.0
    hero.fx, hero.fy, hero.dir = 1.0, 0.0, "right"
    e_near = sim.make_enemy("slime", hero.x + 80, hero.y)
    sim.make_enemy("slime", hero.x + 250, hero.y)
    sim.make_enemy("slime", hero.x + 100, hero.y + 120)
    for shape in ("bolt", "orb", "beam", "wall"):
        hero.char.spells = [SP.make(["fire"], shape), None, None, None]
        hero.refresh_spells()
        hero.sel = 0
        assert sim.hud_for(0)["aim"] == e_near.id, shape
    hero.fx, hero.fy, hero.dir = -1.0, 0.0, "left"
    assert sim.hud_for(0)["aim"] is None
    hero.fx, hero.fy, hero.dir = 1.0, 0.0, "right"
    e_near.x = hero.x + 240
    assert sim.hud_for(0)["aim"] is None
    e_near.x = hero.x + 80
    assert sim.hud_for(0)["aim"] == e_near.id
    hero.char.spells = [SP.make(["fire"], "nova"), None, None, None]
    hero.refresh_spells()
    assert sim.hud_for(0)["aim"] is None
    hero.char.spells = [SP.make(["fire"], "bolt"), None, None, None]
    hero.refresh_spells()
    hero.sel = 1
    assert sim.hud_for(0)["aim"] is None
    hero.sel = 0
    hero.hp = 0
    hero.dead = True
    assert sim.hud_for(0)["aim"] is None
    hero.dead = False
    hero.hp = hero.max_hp
    c1 = Character("kael", 10)
    c2 = Character("brom", 10)
    c3 = Character("lyra", 10)
    st.party.extend([c1, c2, c3])
    ally_full = sim.add_hero(c1, ai="ally")
    ally_mid = sim.add_hero(c2, ai="ally")
    ally_low = sim.add_hero(c3, ai="ally")
    ally_full.x, ally_full.y = hero.x + 50, hero.y
    ally_mid.x, ally_mid.y = hero.x + 40, hero.y + 80
    ally_mid.hp = int(ally_mid.max_hp * 0.7)
    ally_low.x, ally_low.y = hero.x + 60, hero.y + 100
    ally_low.hp = int(ally_low.max_hp * 0.3)
    hero.char.spells = [SP.make(["life"], "bolt"), None, None, None]
    hero.refresh_spells()
    assert sim.hud_for(0)["aim"] == ally_low.id
    hero.fx, hero.fy, hero.dir = -1.0, 0.0, "left"
    assert sim.hud_for(0)["aim"] is None


def test_view_draws_reticle_dash_indicator_and_survives_malformed_hud_and_warn(monkeypatch):
    import pygame
    import pytest
    from rpg import spells as SP, settings as S, ui
    from rpg.action import Sim
    from rpg.view import View
    from rpg.world_data import get_map
    g = game()
    st = make_state(10, party=("lyra",))
    sim = Sim(st)
    hero = sim.add_hero(st.party[0], pid=0)
    sim.load_map(get_map("thornwood"), st.pos, [])
    for a in list(sim.enemies()):
        sim.actors.remove(a)
    hero.x, hero.y = 160.0, 160.0
    hero.fx, hero.fy, hero.dir = 1.0, 0.0, "right"
    hero.char.spells = [SP.make(["fire"], "bolt"), None, None, None]
    hero.refresh_spells()
    e = sim.make_enemy("slime", hero.x + 60, hero.y)
    boss = sim.make_enemy("thornmother", hero.x + 120, hero.y + 10)
    v = View(g)
    v.add_events([
        {"k": "warn", "x": True, "y": 10, "x2": 20, "y2": 20},
        {"k": "warn", "x": 10, "y": 10, "x2": 20, "y2": 20, "d": True},
        {"k": "warn", "x": 10, "y": 10, "x2": 20, "y2": 20, "w": False},
        {"k": "warn", "x": 10, "y": 10, "x2": 20, "y2": 20, "d": float("nan")},
    ])
    assert not v.warns
    hud = sim.hud_for(0)
    assert hud["aim"] == e.id
    snap = sim.snapshot()
    s_no_aim = pygame.Surface(g.screen.get_size())
    v.draw(s_no_aim, snap, 0, dict(hud, aim=None), [], set())
    calls = []
    orig_ret = v.draw_reticle
    monkeypatch.setattr(v, "draw_reticle", lambda *a: (calls.append(a), orig_ret(*a))[-1])
    v.draw(g.screen, snap, 0, hud, [], set())
    assert len(calls) == 1 and calls[0][3] is False and calls[0][4] is False
    assert pygame.image.tostring(g.screen, "RGB") != pygame.image.tostring(s_no_aim, "RGB")
    calls.clear()
    v.draw(g.screen, snap, 0, dict(hud, aim=boss.id), [], set())
    assert len(calls) == 1 and calls[0][3] is True and calls[0][4] is False
    calls.clear()
    v.draw(g.screen, snap, 0, dict(hud, aim=hero.id), [], set())
    assert len(calls) == 1 and calls[0][3] is False and calls[0][4] is True
    snap_with_id1 = dict(snap, actors=[[1, 1, "slime", 200.0, 160.0, "left", 0, 10, 10, 0, "S", 0, "", -1, 0]] + snap["actors"])
    calls.clear()
    v.draw(g.screen, snap_with_id1, 0, dict(hud, aim=True), [], set())
    v.draw(g.screen, snap, 0, dict(hud, aim=999999), [], set())
    dead_snap = dict(snap, actors=[[e.id, 1, "slime", e.x, e.y, "left", 0, 0, 10, 2, "S", 0, "", -1, 0]])
    v.draw(g.screen, dead_snap, 0, dict(hud, aim=e.id), [], set())
    assert not calls
    texts = []
    bars = []
    orig_text = ui.text
    orig_bar = ui.bar
    monkeypatch.setattr(ui, "text", lambda *a, **kw: (texts.append((a[1], a[2])), orig_text(*a, **kw))[-1])
    monkeypatch.setattr(ui, "bar", lambda *a, **kw: (bars.append((a[1], a[2])), orig_bar(*a, **kw))[-1])
    bx = S.VIEW_W - 4 - 4 * 66
    by = S.VIEW_H - 30
    s_ready = pygame.Surface(g.screen.get_size())
    v.draw_hud(s_ready, snap, 0, dict(hud, dash=0.0))
    assert any(t == "Shift Ready" and bx <= pos[0] <= bx + 20 and by - 16 <= pos[1] <= by for t, pos in texts)
    texts.clear()
    bars.clear()
    s_cd = pygame.Surface(g.screen.get_size())
    v.draw_hud(s_cd, snap, 0, dict(hud, dash=0.35))
    assert any(t == "Shift" and bx <= pos[0] <= bx + 20 and by - 16 <= pos[1] <= by for t, pos in texts)
    assert any(bx <= rect[0] <= bx + 60 and by - 14 <= rect[1] <= by and frac == pytest.approx(0.5, abs=0.02)
               for rect, frac in bars)
    assert pygame.image.tostring(s_ready, "RGB") != pygame.image.tostring(s_cd, "RGB")
    v.draw(g.screen, snap, 0, [1], [], set())
    v.draw_hud(g.screen, snap, 0, [1])
    v.draw_hud(g.screen, snap, 0, {
        "id": 1,
        "slots": [["Supercalifragilistic", "bad", float("inf"), "bad"], ["x", True, float("nan"), [999, -5, "x"]], "bad", None],
        "sel": True,
        "pot": "bad",
        "eth": True,
        "gold": None,
        "dash": float("inf"),
        "aim": True,
    })
    v.draw_hud(g.screen, snap, 0, {
        "slots": [["LongSingleWordName", 5, "bad", [255, 255, 255]]],
        "sel": 0,
        "dash": "bad",
    })
