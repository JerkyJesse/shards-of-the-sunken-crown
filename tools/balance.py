"""Real-time balance probe (v2): bot-fights each boss on N seeds and prints clear rate and fight length.

Usage: python tools/balance.py [seeds=10] [bot_seconds=150]
Fight length is reported in game seconds (sim steps * dt) from the first boss spawn to the boss flag.
"""
import math
import os
import random
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tests"))
from helpers import game, key, Z, FORCED  # noqa: E402
import pygame  # noqa: E402
from test_action import make_state, _boss_flag  # noqa: E402
from rpg.world_data import get_map  # noqa: E402

PLAN = [("thornwood", "thornmother", 9, ("kael", "lyra")), ("grotto", "brack", 14, ("kael", "lyra", "brom")),
        ("emberdeep", "wyrm", 18, ("kael", "lyra", "brom")), ("frostspire", "lich", 22, ("kael", "lyra", "brom")),
        ("sunken_keep", "king", 28, ("kael", "lyra", "brom"))]
GEAR = {"warrior": {"weapon": "steel_blade", "armor": "scale_armor", "acc": "power_ring"},
        "mage": {"weapon": "crystal_rod", "armor": "mystic_robe", "acc": "sage_ring"},
        "cleric": {"weapon": "war_hammer", "armor": "scale_armor", "acc": "guard_amulet"}}
DT = 1 / 30


def fight(mid, bid, lvl, party, seed, bot_seconds):
    """One seeded boss fight with the test_boss_fights setup. Returns (won, game_seconds, party_hp_left)."""
    from rpg.scenes.play import PlayScene
    g = game()
    random.seed(seed)
    ent = next(e for e in get_map(mid)["entities"] if e["id"] == bid)
    st = make_state(lvl, party, mid, (ent["x"], ent["y"] + 3))
    st.add_item("hi_potion", 12)
    for m in st.party:
        m.equip = dict(GEAR[m.cls])
        m.full_restore()
    g.state = st
    g.reset(PlayScene(g))
    p = g.scene
    for e in list(p.sim.enemies()):
        p.sim.actors.remove(e)
    p.run_script(p.talk_script(ent), ent)
    for _ in range(200):
        if g.scene is not p:
            g.step(DT, [key(Z)])
            continue
        if p.sim.enemies():
            break
        g.step(DT, [])
    sim, t, cast_t, flag = p.sim, 0.0, 0.0, _boss_flag(bid)
    while t < bot_seconds and not st.check(flag):
        me, evs = sim.player(0), []
        if me and me.alive and g.scene is p:
            foes = [e for e in sim.enemies() if e.alive]
            if foes:
                f = min(foes, key=lambda e: math.hypot(e.x - me.x, e.y - me.y))
                dx, dy = f.x - me.x, f.y - me.y
                d = math.hypot(dx, dy)
                FORCED["dir"] = (dx / d, dy / d) if d > 18 else (0, 0)
                if d:
                    me.fx, me.fy = dx / d, dy / d
                if d < 30:
                    evs.append(key(Z))
                cast_t += DT
                if cast_t > 0.8 and d < 160:
                    cast_t = 0
                    evs.append(key(pygame.K_1))
                if me.hp < me.max_hp * 0.35:
                    evs.append(key(pygame.K_q))
        elif g.scene is not p:
            FORCED["dir"] = None
            evs.append(key(Z))
        g.step(DT, evs)
        t += DT
        if g.scene.__class__.__name__ == "GameOverScene":
            break
    FORCED["dir"] = None
    for _ in range(600):
        if st.check(flag):
            break
        g.step(DT, [key(Z)] if g.scene is not p else [])
    hp = sum(m.hp for m in st.party) / max(1, sum(m.max_hp for m in st.party))
    return st.check(flag), t, hp


if __name__ == "__main__":
    seeds = int(sys.argv[1]) if len(sys.argv) > 1 else 10
    bot_seconds = float(sys.argv[2]) if len(sys.argv) > 2 else 150.0
    for mid, bid, lvl, party in PLAN:
        runs = [fight(mid, bid, lvl, party, s, bot_seconds) for s in range(seeds)]
        wins = [r for r in runs if r[0]]
        mean_t = sum(r[1] for r in wins) / len(wins) if wins else float("nan")
        max_t = max((r[1] for r in wins), default=float("nan"))
        hp = sum(r[2] for r in runs) / len(runs)
        print(f"BOSS {bid:12s} L{lvl:2d} seeds 0-{seeds - 1} clear {len(wins)}/{seeds} "
              f"game_s mean {mean_t:5.1f} max {max_t:5.1f} hp_left {hp:4.0%}")
