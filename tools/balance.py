"""Balance probe: auto-battles each boss and sample encounters, prints win rate and HP left."""
import os
import random
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tests"))
from helpers import game  # noqa: E402
from test_game import fresh_state, auto_battle  # noqa: E402
from rpg import db  # noqa: E402
from rpg.scenes.battle import BattleScene  # noqa: E402
from rpg.scenes.world import WorldScene  # noqa: E402

PLAN = [("thornmother", 7, ("kael", "lyra")), ("bandit_chief", 9, ("kael", "lyra")),
        ("captain_brack", 12, ("kael", "lyra", "brom")), ("magma_wyrm", 16, ("kael", "lyra", "brom")),
        ("frost_lich", 20, ("kael", "lyra", "brom")), ("drowned_king", 26, ("kael", "lyra", "brom"))]
ENC = [("field_1", 2, ("kael",)), ("forest", 5, ("kael", "lyra")), ("field_2", 9, ("kael", "lyra")),
       ("grotto", 11, ("kael", "lyra", "brom")), ("ember", 14, ("kael", "lyra", "brom")),
       ("frost", 18, ("kael", "lyra", "brom")), ("keep", 23, ("kael", "lyra", "brom"))]


def run(enemies, lvl, party, boss, trials):
    g = game()
    wins, hp_left, rounds = 0, 0.0, 0
    for t in range(trials):
        random.seed(t * 7 + 1)
        g.state = fresh_state(lvl, party)
        g.state.add_item("hi_potion" if lvl > 8 else "potion", 4)
        g.reset(WorldScene(g))
        b = BattleScene(g, list(enemies), boss=boss)
        g.push(b)
        res = auto_battle(g, b)
        wins += res == "win"
        rounds += b.round
        hp_left += sum(m.hp for m in g.state.party) / sum(m.max_hp for m in g.state.party)
    return wins / trials, hp_left / trials, rounds / trials


if __name__ == "__main__":
    which = sys.argv[1] if len(sys.argv) > 1 else "all"
    if which in ("all", "boss"):
        for boss, lvl, party in PLAN:
            w, hp, r = run(db.BOSS_GROUPS[boss], lvl, party, True, 4)
            print(f"BOSS {boss:14s} L{lvl:2d} win {w:4.0%} hp_left {hp:4.0%} rounds {r:4.1f}")
    if which in ("all", "enc"):
        for grp, lvl, party in ENC:
            tot_w = tot_hp = tot_r = 0
            for enemies in db.ENCOUNTERS[grp]:
                w, hp, r = run(enemies, lvl, party, False, 2)
                tot_w += w
                tot_hp += hp
                tot_r += r
            n = len(db.ENCOUNTERS[grp])
            print(f"ENC  {grp:14s} L{lvl:2d} win {tot_w / n:4.0%} hp_left {tot_hp / n:4.0%} rounds {tot_r / n:4.1f}")
