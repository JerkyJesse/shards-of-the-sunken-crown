"""v2 real-time engine tests: boot, combat bot, bosses, spell combos, arena bots, network loopback."""
import itertools
import math
import os
import random
import time

from helpers import game, step, key, Z, X, FORCED, ROOT
import pygame

from rpg import db, spells as SP
from rpg.state import GameState, Character

SHOTS = os.path.join(ROOT, ".scratch")


def shot(g, name):
    os.makedirs(SHOTS, exist_ok=True)
    pygame.image.save(g.screen, os.path.join(SHOTS, name))


def make_state(level=1, party=("kael",), mid="home", pos=(2, 3)):
    st = GameState()
    st.party = [Character(h, level) for h in party]
    st.map_id, st.pos = mid, pos
    return st


def bot_drive(g, scene, seconds, cast_every=0.8):
    """Steer local player toward the nearest enemy, swing and cast. Returns kills."""
    sim = scene.sim
    kills0 = len(sim.state.bestiary)
    t = 0.0
    cast_t = 0.0
    dt = 1 / 30
    gone = 0
    start = len(sim.enemies())
    while t < seconds:
        me = sim.player(0)
        evs = []
        if me and me.alive and g.scene is scene:
            foes = [e for e in sim.enemies() if e.alive]
            if foes:
                f = min(foes, key=lambda e: math.hypot(e.x - me.x, e.y - me.y))
                dx, dy = f.x - me.x, f.y - me.y
                d = math.hypot(dx, dy)
                FORCED["dir"] = (dx / d, dy / d) if d > 18 else (0, 0)
                me.fx, me.fy = (dx / d, dy / d) if d else (me.fx, me.fy)
                if d < 30:
                    evs.append(key(Z))
                cast_t += dt
                if cast_t > cast_every and d < 160:
                    cast_t = 0
                    evs.append(key(pygame.K_1))
                if me.hp < me.max_hp * 0.35:
                    evs.append(key(pygame.K_q))
            else:
                FORCED["dir"] = (0, 0)
        elif g.scene is not scene:
            FORCED["dir"] = None
            evs.append(key(Z))
        g.step(dt, evs)
        t += dt
        if g.scene.__class__.__name__ in ("GameOverScene",):
            break
    FORCED["dir"] = None
    return start - len(sim.enemies())


def test_spell_combos_compile():
    els = list(SP.ELEMENTS)
    n = 0
    for e1, e2 in itertools.product(els, [None] + els):
        if e1 == e2:
            continue
        for shape in SP.SHAPES:
            for mods in itertools.chain([()], itertools.combinations(SP.MODS, 1), itertools.combinations(SP.MODS, 2)):
                c = SP.compile_spell(SP.make([e for e in (e1, e2) if e], shape, mods))
                assert c and c["cost"] > 0 and c["name"], (e1, e2, shape, mods)
                n += 1
    assert n > 8000


def test_campaign_boot_and_walk():
    from rpg.scenes.title import TitleScene, PrologueScene
    from rpg.scenes.play import PlayScene
    g = game()
    g.reset(TitleScene(g))
    step(g, 20)
    shot(g, "v2_title.png")
    g.scene.menu.index = 0
    step(g, 1, [key(Z)])
    step(g, 40)
    assert isinstance(g.scene, PrologueScene)
    step(g, 1, [key(X)])
    step(g, 60)
    assert isinstance(g.scene, PlayScene), g.scene
    p = g.scene
    me = p.sim.player(0)
    x0 = me.x
    FORCED["dir"] = (1, 0)
    step(g, 30)
    FORCED["dir"] = None
    assert me.x > x0 + 20
    shot(g, "v2_home.png")


def test_thornwood_combat():
    from rpg.scenes.play import PlayScene
    g = game()
    g.state = make_state(6, ("kael", "lyra"), "thornwood", (19, 30))
    g.state.add_item("potion", 10)
    g.reset(PlayScene(g))
    p = g.scene
    assert len(p.sim.enemies()) >= 10
    step(g, 10)
    kills = bot_drive(g, p, 60)
    shot(g, "v2_thornwood.png")
    assert kills >= 3, kills


def test_boss_fights():
    from rpg.scenes.play import PlayScene
    from rpg.world_data import get_map
    g = game()
    plan = [("thornwood", "thornmother", 9, ("kael", "lyra")), ("grotto", "brack", 14, ("kael", "lyra", "brom")),
            ("emberdeep", "wyrm", 18, ("kael", "lyra", "brom")), ("frostspire", "lich", 22, ("kael", "lyra", "brom")),
            ("sunken_keep", "king", 28, ("kael", "lyra", "brom"))]
    results = []
    for mid, bid, lvl, party in plan:
        won = False
        for attempt in range(3):
            random.seed(attempt)
            ent = next(e for e in get_map(mid)["entities"] if e["id"] == bid)
            st = make_state(lvl, party, mid, (ent["x"], ent["y"] + 3))
            st.add_item("hi_potion", 12)
            for m in st.party:
                m.equip = {"warrior": {"weapon": "steel_blade", "armor": "scale_armor", "acc": "power_ring"},
                           "mage": {"weapon": "crystal_rod", "armor": "mystic_robe", "acc": "sage_ring"},
                           "cleric": {"weapon": "war_hammer", "armor": "scale_armor", "acc": "guard_amulet"}}[m.cls]
                m.full_restore()
            g.state = st
            g.reset(PlayScene(g))
            p = g.scene
            for e in list(p.sim.enemies()):
                p.sim.actors.remove(e)
            p.run_script(p.talk_script(ent), ent)
            t0 = time.time()
            for _ in range(200):
                if g.scene is not p:
                    step(g, 1, [key(Z)])
                    continue
                if p.sim.enemies():
                    break
                step(g, 1)
            bot_drive(g, p, 150)
            for _ in range(600):
                if bid in {e for e in st.flags} or ("boss_" in "".join(st.flags) and st.check(_boss_flag(bid))):
                    break
                step(g, 1, [key(Z)] if g.scene is not p else [])
            if st.check(_boss_flag(bid)):
                won = True
                results.append((bid, attempt + 1, round(time.time() - t0, 1)))
                break
        assert won, (bid, "bot could not beat boss in 3 attempts")
    print("boss attempts:", results)


def _boss_flag(bid):
    return {"thornmother": "boss_thornmother", "brack": "boss_brack", "wyrm": "boss_wyrm", "lich": "boss_lich",
            "king": "boss_king"}[bid]


def test_arena_bots():
    from rpg.scenes.play import PlayScene
    g = game()
    st = make_state(20, ("lyra",))
    g.state = st
    g.reset(PlayScene(g, mode="arena", bots=2))
    p = g.scene
    assert len(p.sim.heroes()) == 3
    me = p.sim.player(0)
    me.char.spells = [SP.make(["fire", "water"], "orb", ["split", "homing"]), SP.make(["bolt"], "beam", ["chain"]),
                      SP.make(["ice", "earth"], "wall", ["linger"]), SP.make(["life", "holy"], "nova", ["big"])]
    me.refresh_spells()
    for i in range(900):
        evs = []
        if i % 20 == 0:
            evs.append(key([pygame.K_1, pygame.K_2, pygame.K_3, pygame.K_4][(i // 20) % 4]))
        g.step(1 / 30, evs)
    shot(g, "v2_arena.png")
    total = sum(h.score for h in p.sim.heroes())
    assert total >= 1, "nobody scored in 30s of arena"


def test_network_loopback():
    from rpg import net
    from rpg.scenes.play import PlayScene
    g = game()
    g.state = make_state(5, ("kael", "lyra"), "brinehollow", (15, 10))
    g.state.recruit("brom")
    host = net.Host(port=7791)
    g.reset(PlayScene(g, host=host))
    p = g.scene
    c = net.connect("127.0.0.1", 7791)
    c.send({"t": "hello", "name": "Tester", "cls": "cleric", "version": __import__("rpg.settings").settings.VERSION})
    welcome, snap = None, None
    for _ in range(120):
        g.step(1 / 30, [])
        for m in c.recv_all():
            if m["t"] == "welcome":
                welcome = m
            elif m["t"] == "snap":
                snap = m
        if welcome and snap:
            break
        time.sleep(0.01)
    assert welcome and welcome["cls"] == "cleric", welcome
    assert snap and snap["map"] == "brinehollow"
    pid = welcome["pid"]
    actor = p.sim.player(pid)
    assert actor is not None and actor.char.id == "brom", "client should take over Brom"
    x0 = actor.x
    for _ in range(40):
        c.send({"t": "input", "mx": -1, "my": 0, "sel": 0})
        g.step(1 / 30, [])
        time.sleep(0.005)
    assert actor.x < x0 - 10, (x0, actor.x)
    c.send({"t": "spells", "spells": [SP.make(["life", "water"], "nova"), None, None, None]})
    for _ in range(10):
        g.step(1 / 30, [])
        time.sleep(0.005)
    assert actor.compiled[0]["name"] == "Renewal Nova"
    c.close()
    for _ in range(30):
        g.step(1 / 30, [])
        time.sleep(0.005)
    assert actor.pid is None, "AI should take Brom back after disconnect"
    host.close()


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            t = time.time()
            fn()
            print(f"PASS {name} ({time.time() - t:.1f}s)")
