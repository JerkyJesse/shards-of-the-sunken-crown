"""Content validation, combat automation, script coverage and a full story run."""
import random

from helpers import game, step, run_until, key, Z, X, FORCED

from rpg import db
from rpg.mapgrid import SOLID
from rpg.state import GameState, Character, save_game, load_game, slot_summary
from rpg import world_data


GEAR_TIERS = [
    (1, {"kael": ("bronze_sword", "leather_vest", None), "lyra": ("oak_staff", "cloth_robe", None),
         "brom": ("iron_mace", "chain_mail", "prayer_beads")}),
    (9, {"kael": ("iron_sword", "chain_mail", None), "lyra": ("ash_rod", "silk_robe", None),
         "brom": ("iron_mace", "chain_mail", "prayer_beads")}),
    (12, {"kael": ("iron_sword", "chain_mail", "power_ring"), "lyra": ("ash_rod", "silk_robe", "lucky_locket"),
          "brom": ("iron_mace", "chain_mail", "prayer_beads")}),
    (15, {"kael": ("steel_blade", "scale_armor", "power_ring"), "lyra": ("crystal_rod", "silk_robe", "lucky_locket"),
          "brom": ("war_hammer", "chain_mail", "guard_amulet")}),
    (19, {"kael": ("steel_blade", "scale_armor", "heros_crest"), "lyra": ("crystal_rod", "mystic_robe", "sage_ring"),
          "brom": ("war_hammer", "ranger_coat", "guard_amulet")}),
    (23, {"kael": ("crownsworn", "tidecaller_mail", "heros_crest"), "lyra": ("starseer", "mystic_robe", "sage_ring"),
          "brom": ("holy_mace", "knight_plate", "lucky_locket")}),
]


def fresh_state(level=1, party=("kael",)):
    st = GameState()
    st.party = [Character(h, level) for h in party]
    gear = [g for lvl, g in GEAR_TIERS if lvl <= level][-1]
    for m in st.party:
        w, a, acc = gear[m.id]
        m.equip = {"weapon": w, "armor": a, "acc": acc}
        m.full_restore()
    return st


def test_maps_valid():
    for mid in world_data.BUILDERS:
        m = world_data.get_map(mid)
        rows = m["grid"]
        w = len(rows[0])
        assert all(len(r) == w for r in rows), mid
        for e in m["entities"]:
            x, y = e["x"], e["y"]
            assert 0 <= x < w and 0 <= y < len(rows), (mid, e["id"])
            if e["type"] in ("npc", "chest", "save", "pickup", "boss", "trigger"):
                assert rows[y][x] not in SOLID, (mid, e["id"], rows[y][x])
            if e["type"] == "warp":
                t = world_data.get_map(e["to"])
                tr = t["grid"]
                assert 0 <= e["tx"] < len(tr[0]) and 0 <= e["ty"] < len(tr), (mid, e)
                ch = tr[e["ty"]][e["tx"]]
                blockers = [b for b in t["entities"] if b["x"] == e["tx"] and b["y"] == e["ty"]
                            and b["type"] in ("npc", "chest", "save")]
                assert ch not in SOLID or ch == "D", (mid, e, ch)
                assert not blockers, (mid, e, blockers)
            for cond, script in e.get("talk", []) or []:
                check_script(script, (mid, e["id"]))
            if e["type"] == "trigger":
                check_script(e["script"], (mid, e["id"]))
            if e["type"] == "chest" and e.get("item"):
                assert e["item"] in db.ITEMS, e


def check_script(script, ctx):
    for cmd in script:
        op = cmd[0]
        if op in ("give", "take"):
            assert cmd[1] in db.ITEMS, (ctx, cmd)
        elif op == "shop":
            assert cmd[1] in db.SHOPS, (ctx, cmd)
        elif op == "recruit":
            assert cmd[1] in db.HEROES, (ctx, cmd)
        elif op == "quest":
            assert cmd[1] in db.QUESTS and cmd[2] in db.QUESTS[cmd[1]]["stages"], (ctx, cmd)
        elif op == "battle":
            grp = cmd[1]
            ids = grp if isinstance(grp, list) else db.BOSS_GROUPS[grp]
            assert all(i in db.ENEMIES for i in ids), (ctx, cmd)
        elif op == "if":
            check_script(cmd[2], ctx)
            if len(cmd) > 3:
                check_script(cmd[3], ctx)
        elif op == "choice":
            for _, sub in cmd[2]:
                check_script(sub, ctx)


def test_db_consistency():
    for cid, c in db.CLASSES.items():
        for lvl, sid in c["skills"].items():
            assert sid in db.SKILLS, (cid, sid)
    for eid, e in db.ENEMIES.items():
        for sid, w in e["skills"]:
            assert sid in db.SKILLS, (eid, sid)
        for item, ch in e["drops"]:
            assert item in db.ITEMS, (eid, item)
    for grp in db.ENCOUNTERS.values():
        for g in grp:
            assert all(i in db.ENEMIES for i in g), g
    for shop in db.SHOPS.values():
        for item in shop:
            assert item in db.ITEMS and db.ITEMS[item].get("price", 0) > 0, item
    for hid, h in db.HEROES.items():
        for slot, item in h["equip"].items():
            assert item is None or item in db.ITEMS


def test_save_load_roundtrip():
    st = fresh_state(5, ("kael", "lyra"))
    st.gold = 1234
    st.flags.add("met_elder")
    st.add_item("hi_potion", 4)
    st.opened.add("home_chest")
    save_game(st, 3)
    st2 = load_game(3)
    assert st2.gold == 1234 and "met_elder" in st2.flags and st2.count("hi_potion") == 4
    assert [m.id for m in st2.party] == ["kael", "lyra"] and st2.party[1].level == 5
    assert slot_summary(3)["level"] == 5


def auto_battle(g, battle, max_frames=60000):
    """Drive a battle by confirming everything (attack first target / first option)."""
    for i in range(max_frames):
        if battle.result is not None or battle not in g.stack:
            while g.busy:
                g.step(1 / 30, [])
            return battle.result
        evs = []
        if battle.mode == "command":
            if battle.target_mode or battle.submenu:
                evs = [key(Z)]
            else:
                member = battle.party[battle.cur]
                skills = [s for s in member.ref.skills() if member.mp >= db.SKILLS[s]["mp"]
                          and db.SKILLS[s]["kind"] in ("mag", "phys")]
                low = [p for p in battle.party if p.alive and p.hp < p.max_hp * 0.35]
                heal = [s for s in member.ref.skills() if db.SKILLS[s]["kind"] == "heal" and
                        member.mp >= db.SKILLS[s]["mp"]]
                if low and heal:
                    battle.cmd_menu.index = 1
                    evs = [key(Z)]
                    g.step(1 / 30, evs)
                    if battle.submenu:
                        battle.submenu.index = battle.sub_keys.index(heal[-1])
                        g.step(1 / 30, [key(Z)])
                        if battle.target_mode == "ally":
                            battle.target_idx = battle.target_list.index(low[0]) if low[0] in battle.target_list else 0
                        g.step(1 / 30, [key(Z)])
                    continue
                potions = [k for k in ("hi_potion", "potion") if g.state.has(k)]
                if low and potions and random.random() < 0.8:
                    battle.cmd_menu.index = 2
                    g.step(1 / 30, [key(Z)])
                    if battle.submenu and potions[0] in battle.sub_keys:
                        battle.submenu.index = battle.sub_keys.index(potions[0])
                        g.step(1 / 30, [key(Z)])
                        if battle.target_mode == "ally":
                            battle.target_idx = battle.target_list.index(low[0]) if low[0] in battle.target_list else 0
                        g.step(1 / 30, [key(Z)])
                    elif battle.submenu:
                        g.step(1 / 30, [key(X)])
                    continue
                if skills and random.random() < 0.7:
                    battle.cmd_menu.index = 1
                    g.step(1 / 30, [key(Z)])
                    if battle.submenu:
                        best = max(skills, key=lambda s: db.SKILLS[s].get("power", 0))
                        battle.submenu.index = battle.sub_keys.index(best)
                        g.step(1 / 30, [key(Z)])
                        g.step(1 / 30, [key(Z)])
                    continue
                battle.cmd_menu.index = 0
                evs = [key(Z)]
        elif battle.mode in ("victory_wait", "defeat_wait"):
            evs = [key(Z)] if i % 4 == 0 else []
        g.step(1 / 30, evs)
    return battle.result


def test_every_encounter_group():
    from rpg.scenes.battle import BattleScene
    from rpg.scenes.world import WorldScene
    g = game()
    levels = {"field_1": 3, "beach_1": 3, "forest": 6, "field_2": 9, "grotto": 11, "field_3": 13, "ember": 15,
              "field_4": 18, "frost": 20, "keep": 25}
    for grp, groups in db.ENCOUNTERS.items():
        for enemies in groups:
            g.state = fresh_state(levels[grp], ("kael", "lyra", "brom"))
            g.reset(WorldScene(g))
            b = BattleScene(g, list(enemies))
            g.push(b)
            res = auto_battle(g, b)
            assert res in ("win", "lose", "flee"), (grp, enemies, res)


def test_bosses_beatable():
    from rpg.scenes.battle import BattleScene
    from rpg.scenes.world import WorldScene
    g = game()
    plan = [("thornmother", 7, ("kael", "lyra")), ("bandit_chief", 9, ("kael", "lyra")),
            ("captain_brack", 12, ("kael", "lyra", "brom")), ("magma_wyrm", 16, ("kael", "lyra", "brom")),
            ("frost_lich", 20, ("kael", "lyra", "brom")), ("drowned_king", 27, ("kael", "lyra", "brom"))]
    report = []
    for boss, lvl, party in plan:
        wins = 0
        for trial in range(3):
            random.seed(trial)
            g.state = fresh_state(lvl, party)
            g.state.add_item("hi_potion", 5)
            g.reset(WorldScene(g))
            b = BattleScene(g, db.BOSS_GROUPS[boss], boss=True)
            g.push(b)
            res = auto_battle(g, b)
            wins += res == "win"
        report.append((boss, wins))
        assert wins >= 1, (boss, "auto-battler could not win any of 3 tries")
    print("boss wins/3:", report)


def test_all_npc_scripts_run():
    from rpg.scenes.world import WorldScene, ScriptRunner
    g = game()
    for mid in world_data.BUILDERS:
        m = world_data.get_map(mid)
        for e in m["entities"]:
            for cond, script in e.get("talk", []) or []:
                g.state = fresh_state(20, ("kael", "lyra", "brom"))
                g.state.map_id = mid
                g.state.pos = (m["entities"][0]["x"], m["entities"][0]["y"])
                g.reset(WorldScene(g))
                w = g.scene
                w.run_script([c for c in script if c[0] not in ("ending",)])
                ok = run_until(g, lambda: (w.runner is None and g.scene is w and not g.busy) or
                               any(s.__class__.__name__ == "GameOverScene" for s in g.stack), 30000)
                assert ok, (mid, e["id"], g.scene)


def test_full_story():
    """Play the critical path via scripts, verifying gates open in order."""
    random.seed(12345)
    from rpg.scenes.world import WorldScene
    g = game()
    g.state = fresh_state(1)
    g.state.map_id, g.state.pos = "home", (2, 3)
    g.reset(WorldScene(g))

    def talk(mid, eid, level_up=None):
        st = g.state
        if level_up:
            gear = [gr for lvl, gr in GEAR_TIERS if lvl <= level_up][-1]
            for m in st.party:
                if m.level < level_up:
                    m.level = level_up
                    m.xp = db.xp_for_level(level_up)
                w_, a_, acc_ = gear[m.id]
                m.equip = {"weapon": w_, "armor": a_, "acc": acc_}
                m.full_restore()
            st.add_item("hi_potion", 3)
        if g.scene.map["id"] != mid:
            w = g.scene
            w.load_map(mid, *find_free(mid))
        w = g.scene
        ent = next(e for e in w.entities if e.id == eid)
        assert st.check(ent.data.get("show")), (eid, "not visible")
        if ent.type == "trigger":
            script = ent.data["script"]
        else:
            script = w.talk_script(ent)
        snapshot = st.to_dict()
        for attempt in range(5):
            w.run_script(script)
            assert drive(g, lambda: (g.scene is w and w.runner is None and not g.busy) or
                         any(s.__class__.__name__ == "GameOverScene" for s in g.stack)), (eid, g.scene)
            if g.scene is w:
                return
            restored = GameState.from_dict(snapshot)
            g.state = restored
            st.__dict__.update(restored.__dict__)
            g.state = st
            g.reset(WorldScene(g))
            w = g.scene
        raise AssertionError(f"{eid}: lost 5 times")

    def drive(g, cond, max_frames=80000):
        from rpg.scenes.battle import BattleScene
        for i in range(max_frames):
            if cond():
                return True
            if isinstance(g.scene, BattleScene) and g.scene.result is None:
                auto_battle(g, g.scene)
                continue
            g.step(1 / 30, [key(Z)] if i % 3 == 0 else [])
        return cond()

    def find_free(mid):
        m = world_data.get_map(mid)
        warps = [e for e in m["entities"] if e["type"] == "warp"]
        return warps[0]["x"], warps[0]["y"]

    st = g.state
    talk("home", "mom")
    assert "talked_mom" in st.flags
    talk("brinehollow", "elder")
    assert "met_elder" in st.flags and st.quest_stage("main") == 1
    talk("brinehollow", "hilde")
    talk("thornwood", "lyra_event", level_up=5)
    assert st.member("lyra")
    talk("thornwood", "moonpetal")
    assert st.has("moonpetal")
    talk("thornwood", "thornmother", level_up=8)
    assert st.has("shard_1") and "boss_thornmother" in st.flags
    talk("brinehollow", "hilde")
    assert st.quest_stage("moonpetal") == 2
    talk("overworld", "bandit_chief", level_up=11)
    talk("saltmere", "doran")
    assert st.has("grotto_key")
    talk("saltmere", "brom")
    assert st.member("brom")
    talk("saltmere", "hale")
    assert st.quest_stage("bandits") == 2
    talk("saltmere", "mira")
    talk("overworld", "grotto_gate")
    assert "grotto_open" in st.flags
    talk("grotto", "brack", level_up=13)
    assert st.has("shard_2")
    st.add_item("treasure_map")
    st.set_quest("treasure", 0)
    talk("brinehollow", "child")
    assert "map_read" in st.flags and st.quest_stage("treasure") == 1
    talk("overworld", "buried_treasure")
    assert st.quest_stage("treasure") == 2 and st.has("sage_staff")
    talk("saltmere", "doran")
    assert st.has("miners_pass")
    talk("overworld", "miner_block")
    assert "miner_ok" in st.flags
    talk("emberdeep", "wyrm", level_up=17)
    assert st.has("shard_3") and st.has("ember_heart")
    talk("brinehollow", "elder")
    assert st.has("heros_crest")
    talk("overworld", "ice_wall")
    assert "ice_melted" in st.flags
    talk("frostspire", "lich", level_up=21)
    assert st.has("shard_4") and st.shards() == 4
    w = g.scene
    w.load_map("overworld", 22, 42)
    assert any(e.id == "warp_22_45" for e in w.visible), "keep warp should be visible"
    assert not any(e.id == "whirlpool" for e in w.visible)
    w.load_map("sunken_keep", 19, 38)
    st.add_item("keep_sigil")
    talk("sunken_keep", "sanctum_gate1")
    assert "sanctum_open" in st.flags
    for m in st.party:
        m.equip["acc"] = "heros_crest" if m.id == "kael" else m.equip["acc"]
    talk_final = g.scene
    for m in st.party:
        m.equip = dict(zip(("weapon", "armor", "acc"), GEAR_TIERS[-1][1][m.id]))
        m.level = 28
        m.xp = db.xp_for_level(28)
        m.full_restore()
    st.add_item("elixir", 5)
    ent = next(e for e in talk_final.entities if e.id == "king")
    talk_final.run_script(ent.data["talk"][0][1])
    from rpg.scenes.title import EndingScene
    assert drive(g, lambda: isinstance(g.scene, EndingScene) or
                 any(s.__class__.__name__ == "GameOverScene" for s in g.stack), 120000)
    assert isinstance(g.scene, EndingScene), g.scene
    assert st.has("shard_5")
    run_until(g, lambda: g.scene.__class__.__name__ == "TitleScene", 20000, every=2)


def test_menus_and_shops():
    from rpg.scenes.world import WorldScene
    from rpg.scenes.menu import MenuScene
    from rpg.scenes.shop import ShopScene
    from helpers import UP, DOWN, LEFT, RIGHT
    g = game()
    g.state = fresh_state(12, ("kael", "lyra", "brom"))
    g.state.add_item("hi_potion", 3)
    g.state.add_item("steel_blade", 1)
    g.state.add_item("phoenix_feather", 1)
    g.state.bestiary.update(["slime", "magma_wyrm", "drowned_king"])
    g.state.party[1].hp = 10
    g.state.party[2].hp = 0
    g.state.map_id, g.state.pos = "brinehollow", (15, 10)
    g.reset(WorldScene(g))
    for idx in range(8):
        if idx == 6:
            continue
        g.push(MenuScene(g))
        m = g.scene
        m.main.index = idx
        step(g, 1, [key(Z)])
        for k in (DOWN, RIGHT, Z, DOWN, Z, LEFT, UP, Z, X, X, X):
            step(g, 2, [key(k)])
        while g.scene is not g.stack[0]:
            step(g, 2, [key(X)])
            if isinstance(g.scene, MenuScene) and not g.scene.sub:
                step(g, 2, [key(X)])
    from rpg.scenes.menu import EquipPanel
    g.push(MenuScene(g))
    panel = EquipPanel(g.scene)
    panel.optimize()
    assert g.state.party[0].equip["weapon"] == "steel_blade", g.state.party[0].equip
    assert g.state.has("iron_sword")
    g.pop()
    for shop in db.SHOPS:
        g.push(ShopScene(g, shop))
        for k in (Z, Z, RIGHT, Z, X, DOWN, Z, Z, Z, X, X):
            step(g, 2, [key(k)])
        assert not isinstance(g.scene, ShopScene)
    assert g.state.gold >= 0


def test_walk_and_warp():
    from rpg.scenes.world import WorldScene
    g = game()
    g.state = fresh_state(3)
    g.state.flags.add("met_elder")
    g.state.map_id, g.state.pos = "brinehollow", (15, 3)
    g.reset(WorldScene(g))
    w = g.scene
    FORCED["dir"] = (0, -1)
    run_until(g, lambda: w.map["id"] == "overworld", 600, auto_confirm=False)
    FORCED["dir"] = None
    step(g, 30)
    assert w.map["id"] == "overworld", w.map["id"]


if __name__ == "__main__":
    import time
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            t = time.time()
            fn()
            print(f"PASS {name} ({time.time() - t:.1f}s)")
