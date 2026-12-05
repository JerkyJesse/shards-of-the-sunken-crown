"""Measure XP-locked L10 hero spell-cast cadence over game-seconds 30-60 in Thornwood.

Usage: python tools/mp_probe.py [seeds=10]
"""
import math
import os
import random
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tests"))
from helpers import game, key, Z, FORCED  # noqa: E402
import pygame  # noqa: E402
from rpg import spells as SP  # noqa: E402
from rpg.scenes.play import PlayScene  # noqa: E402
from rpg.state import Character, GameState  # noqa: E402
from test_fuzz import bfs, hero_tile  # noqa: E402

DT = 1 / 30
TOTAL_STEPS = 1800
WINDOW_START_STEP = 900
GEAR = {
    "kael": {"weapon": "iron_sword", "armor": "chain_mail", "acc": "power_ring"},
    "lyra": {"weapon": "ash_rod", "armor": "silk_robe", "acc": "sage_ring"},
}
PROBES = [
    ("kael_fire_bolt_4mp", "kael", SP.make(["fire"], "bolt")),
    ("kael_seeking_bolt_6mp", "kael", SP.make(["fire"], "bolt", ["homing"])),
    ("lyra_fire_nova_8mp", "lyra", SP.make(["fire"], "nova")),
]


def probe_seed(seed, hid, spell_def):
    """Run solo XP-locked L10 hero on real seeded Thornwood spawns for 60.0 game-s."""
    g = game()
    random.seed(seed)
    st = GameState()
    h = Character(hid, 10)
    h.equip = dict(GEAR[hid])
    h.spells[0] = dict(spell_def)
    h.gain_xp = lambda _amt: []
    h.full_restore()
    st.party = [h]
    st.map_id, st.pos = "thornwood", (19, 25)
    st.flags.update({"met_lyra", "boss_thornmother"})
    st.add_item("hi_potion", 30)
    g.state = st
    g.reset(PlayScene(g))
    p = g.scene
    sim = p.sim
    me = sim.player(0)
    casts_window = 0
    casts_total = 0
    for step_i in range(TOTAL_STEPS):
        foes = [e for e in sim.enemies() if e.alive]
        if len(foes) < 3:
            tiles = sim.walkable_tiles()
            tx, ty = random.choice(tiles)
            pack = random.choice([["slime", "wolf"], ["goblin", "wolf"], ["spider", "slime"]])
            sim.spawn_group(pack, tx * 16 + 8, ty * 16 + 10)
            foes = [e for e in sim.enemies() if e.alive]
        evs = []
        if me.alive and g.scene is p and foes:
            f = min(foes, key=lambda e: math.hypot(e.x - me.x, e.y - me.y))
            dx, dy = f.x - me.x, f.y - me.y
            d = math.hypot(dx, dy)
            if d > 110:
                ft = (int(f.x // 16), int(f.y // 16))
                path = bfs(sim, hero_tile(me), lambda x, y: abs(x - ft[0]) + abs(y - ft[1]) <= 2)
                if path and len(path) > 1:
                    wx, wy = path[1][0] * 16 + 8 - me.x, path[1][1] * 16 + 10 - me.y
                    wd = max(1e-6, math.hypot(wx, wy))
                    FORCED["dir"] = (wx / wd, wy / wd)
                else:
                    FORCED["dir"] = (dx / d, dy / d)
            else:
                FORCED["dir"] = (dx / d, dy / d) if d > 20 else (0, 0)
            if d:
                me.fx, me.fy = dx / d, dy / d
            if d < 28:
                evs.append(key(Z))
            sp0 = me.compiled[0]
            cast_range = 45 if sp0 and sp0["shape"] == "nova" else 155
            if sp0 and d < cast_range and me.spell_cd[0] <= 0 and me.mp >= sp0["cost"]:
                evs.append(key(pygame.K_1))
            if me.hp < me.max_hp * 0.45:
                evs.append(key(pygame.K_q))
        elif g.scene is not p:
            FORCED["dir"] = None
            evs.append(key(Z))
        else:
            FORCED["dir"] = None
        cd_before = me.spell_cd[0]
        g.step(DT, evs)
        if me.spell_cd[0] > cd_before + 0.05:
            casts_total += 1
            if step_i >= WINDOW_START_STEP:
                casts_window += 1
    FORCED["dir"] = None
    assert h.level == 10, f"{hid} leveled to {h.level} during L10 probe"
    assert p.map["id"] == "thornwood", f"{hid} left thornwood to {p.map['id']}"
    window_s = (TOTAL_STEPS - WINDOW_START_STEP) * DT
    return casts_total, casts_window, casts_window / (window_s / 5.0)


if __name__ == "__main__":
    seeds = int(sys.argv[1]) if len(sys.argv) > 1 else 10
    for label, hid, sp_def in PROBES:
        rates = []
        for s in range(seeds):
            tot, win, per5 = probe_seed(s, hid, sp_def)
            rates.append(per5)
            print(f"MP {label:22s} seed={s} total={tot:3d} win_30_60={win:2d} rate={per5:.2f}/5s")
        print(f"MP SUMMARY {label:22s} seeds=0-{seeds - 1} min={min(rates):.2f}/5s mean={sum(rates) / len(rates):.2f}/5s")
