"""Content validation, scripts, menus, saves and a full critical-path story run (v2 real-time)."""
import random

from helpers import game, step, run_until, key, Z, X, FORCED

from rpg import db, spells as SP
from rpg.mapgrid import SOLID
from rpg.state import GameState, Character, save_game, load_game, slot_summary
from rpg import world_data


def fresh_state(level=1, party=("kael",), mid="brinehollow", pos=(15, 10)):
    st = GameState()
    st.party = [Character(h, level) for h in party]
    st.map_id, st.pos = mid, pos
    return st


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
            ids = cmd[1] if isinstance(cmd[1], list) else db.BOSS_GROUPS[cmd[1]]
            assert all(i in db.ENEMIES for i in ids), (ctx, cmd)
        elif op == "if":
            check_script(cmd[2], ctx)
            if len(cmd) > 3:
                check_script(cmd[3], ctx)
        elif op == "choice":
            for _, sub in cmd[2]:
                check_script(sub, ctx)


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
                assert tr[e["ty"]][e["tx"]] not in SOLID, (mid, e)
            for cond, script in e.get("talk", []) or []:
                check_script(script, (mid, e["id"]))
            if e["type"] == "trigger":
                check_script(e["script"], (mid, e["id"]))
            if e["type"] == "chest" and e.get("item"):
                assert e["item"] in db.ITEMS, e
    for mid in ("thornwood", "grotto", "emberdeep", "frostspire", "sunken_keep"):
        assert world_data.get_map(mid).get("spawns"), mid


def test_runes_obtainable():
    found = set(SP.STARTER_RUNES)
    for mid in world_data.BUILDERS:
        for e in world_data.get_map(mid)["entities"]:
            if e["type"] == "chest" and e.get("item", "") in SP.RUNE_ITEMS:
                found.add(e["item"])
            for _c, script in e.get("talk", []) or []:
                stack = list(script)
                while stack:
                    cmd = stack.pop()
                    if cmd[0] == "give" and cmd[1] in SP.RUNE_ITEMS:
                        found.add(cmd[1])
                    elif cmd[0] == "if":
                        stack += cmd[2] + (cmd[3] if len(cmd) > 3 else [])
                    elif cmd[0] == "choice":
                        for _, sub in cmd[2]:
                            stack += sub
    for shop in db.SHOPS.values():
        found.update(i for i in shop if i in SP.RUNE_ITEMS)
    missing = set(SP.RUNE_ITEMS) - found
    assert not missing, missing


def test_db_consistency():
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
    for cls, sp in SP.DEFAULT_SPELLS.items():
        assert SP.compile_spell(sp[0]), cls


def test_save_load_roundtrip():
    st = fresh_state(5, ("kael", "lyra"))
    st.gold = 1234
    st.flags.add("met_elder")
    st.add_item("hi_potion", 4)
    st.opened.add("home_chest")
    st.party[1].spells[2] = SP.make(["fire", "water"], "orb", ["homing"])
    save_game(st, 3)
    st2 = load_game(3)
    assert st2.gold == 1234 and "met_elder" in st2.flags and st2.count("hi_potion") == 4
    assert [m.id for m in st2.party] == ["kael", "lyra"] and st2.party[1].level == 5
    assert st2.party[1].spells[2]["shape"] == "orb"
    assert slot_summary(3)["level"] == 5


def drive(g, scene, cond, max_frames=20000):
    """Advance scripts: confirm dialogue, and instantly defeat spawned script battles."""
    for i in range(max_frames):
        if cond():
            return True
        if g.scene is scene and scene.runner and scene.runner.waiting is not None:
            for e in list(scene.sim.enemies()):
                scene.sim.kill(scene.sim.player(0), e)
        name = g.scene.__class__.__name__
        k = X if name in ("ShopScene", "SaveLoadScene", "MenuScene", "SpellcraftScene") else Z
        g.step(1 / 30, [key(k)] if i % 3 == 0 else [])
    return cond()


def test_all_npc_scripts_run():
    from rpg.scenes.play import PlayScene
    g = game()
    for mid in world_data.BUILDERS:
        m = world_data.get_map(mid)
        warps = [e for e in m["entities"] if e["type"] == "warp"]
        for e in m["entities"]:
            for cond, script in e.get("talk", []) or []:
                pos = (warps[0]["x"], warps[0]["y"]) if warps else (5, 5)
                g.state = fresh_state(20, ("kael", "lyra", "brom"), mid, pos)
                g.reset(PlayScene(g))
                p = g.scene
                p.run_script([c for c in script if c[0] != "ending"], e)
                ok = drive(g, p, lambda: (p.runner is None and g.scene is p and not g.busy) or
                           any(s.__class__.__name__ == "GameOverScene" for s in g.stack), 30000)
                assert ok, (mid, e["id"], g.scene)


def test_full_story():
    """Play the critical path via scripts, verifying gates open in order."""
    from rpg.scenes.play import PlayScene
    random.seed(7)
    g = game()
    g.state = fresh_state(1, ("kael",), "home", (2, 3))
    g.reset(PlayScene(g))
    st = g.state

    def talk(mid, eid):
        p = g.scene
        if p.map["id"] != mid:
            m = world_data.get_map(mid)
            w = next(e for e in m["entities"] if e["type"] == "warp")
            p.load_map(mid, (w["x"], w["y"]))
        ent = next(e for e in p.map["entities"] if e["id"] == eid)
        assert st.check(ent.get("show")), (eid, "not visible")
        script = ent["script"] if ent["type"] == "trigger" else p.talk_script(ent)
        src = ent if ent["type"] in ("npc", "boss") else None
        if ent["type"] == "trigger":
            src = next((n for n in p.map["entities"] if n["id"] == "lyra_npc"), None)
        p.run_script(script, src)
        assert drive(g, p, lambda: g.scene is p and p.runner is None and not g.busy), (eid, g.scene)

    talk("home", "mom")
    assert "talked_mom" in st.flags
    talk("brinehollow", "elder")
    assert "met_elder" in st.flags and st.quest_stage("main") == 1
    talk("brinehollow", "hilde")
    talk("thornwood", "lyra_event")
    assert st.member("lyra")
    talk("thornwood", "moonpetal")
    assert st.has("moonpetal")
    talk("thornwood", "thornmother")
    assert st.has("shard_1") and st.has("mod_split") and "boss_thornmother" in st.flags
    talk("brinehollow", "hilde")
    assert st.quest_stage("moonpetal") == 2
    talk("thornwood", "bandit_chief")
    talk("saltmere", "doran")
    assert st.has("grotto_key")
    talk("saltmere", "brom")
    assert st.member("brom")
    talk("saltmere", "hale")
    assert st.quest_stage("bandits") == 2
    talk("saltmere", "grotto_gate")
    assert "grotto_open" in st.flags
    talk("grotto", "brack")
    assert st.has("shard_2")
    st.add_item("treasure_map")
    st.set_quest("treasure", 0)
    talk("brinehollow", "child")
    talk("brinehollow", "buried_treasure")
    assert st.quest_stage("treasure") == 2
    talk("saltmere", "doran")
    assert st.has("miners_pass")
    talk("saltmere", "miner_block")
    assert "miner_ok" in st.flags
    talk("emberdeep", "wyrm")
    assert st.has("shard_3") and st.has("ember_heart")
    talk("emberdeep", "ice_wall")
    assert "ice_melted" in st.flags
    talk("frostspire", "lich")
    assert st.shards() == 4
    p = g.scene
    p.load_map("brinehollow", (27, 20))
    assert any(e["id"] == "warp_27_23" for e in p.sim.statics), "keep entrance should be open"
    st.add_item("keep_sigil")
    talk("sunken_keep", "sanctum_gate1")
    assert "sanctum_open" in st.flags
    p = g.scene
    ent = next(e for e in p.map["entities"] if e["id"] == "king")
    p.run_script(ent["talk"][0][1], ent)
    from rpg.scenes.title import EndingScene
    assert drive(g, p, lambda: isinstance(g.scene, EndingScene), 40000)
    assert st.has("shard_5")


def test_menus_and_spellcraft():
    from rpg.scenes.play import PlayScene
    from rpg.scenes.menu import MenuScene, EquipPanel
    from rpg.scenes.shop import ShopScene
    from rpg.scenes.spellcraft import SpellcraftScene
    from helpers import UP, DOWN, LEFT, RIGHT
    g = game()
    g.state = fresh_state(12, ("kael", "lyra", "brom"))
    for r in SP.ALL_RUNES:
        g.state.add_item(r)
    g.state.add_item("steel_blade", 1)
    g.state.bestiary.update(["slime", "magma_wyrm"])
    g.reset(PlayScene(g))
    p = g.scene
    for idx in range(8):
        if idx == 6:
            continue
        g.push(MenuScene(g, p))
        g.scene.main.index = idx
        step(g, 1, [key(Z)])
        for k in (DOWN, RIGHT, Z, DOWN, Z, LEFT, UP, Z, X, X, X):
            step(g, 2, [key(k)])
        while g.scene is not p:
            step(g, 2, [key(X)])
    g.push(SpellcraftScene(g, list(g.state.party), on_save=p.on_local_spells))
    step(g, 1, [key(DOWN)])
    step(g, 1, [key(Z)])
    for k in (RIGHT, DOWN, RIGHT, RIGHT, DOWN, RIGHT, DOWN, RIGHT, DOWN, Z):
        step(g, 1, [key(k)])
    step(g, 1, [key(Z)])
    spell = g.state.party[0].spells[1]
    assert spell and len(spell["els"]) == 2 and spell["mods"], spell
    assert p.sim.player(0).compiled[1]["name"] == SP.compile_spell(spell)["name"]
    while g.scene is not p:
        step(g, 1, [key(X)])
    g.push(MenuScene(g, p))
    EquipPanel(g.scene).optimize()
    assert g.state.party[0].equip["weapon"] == "steel_blade"
    g.pop()
    for shop in db.SHOPS:
        g.push(ShopScene(g, shop))
        for k in (Z, Z, RIGHT, Z, X, DOWN, Z, Z, Z, X, X):
            step(g, 2, [key(k)])
        assert not isinstance(g.scene, ShopScene)


def test_walk_between_regions():
    from rpg.scenes.play import PlayScene
    g = game()
    g.state = fresh_state(3)
    g.state.flags.add("met_elder")
    g.state.pos = (15, 3)
    g.reset(PlayScene(g))
    p = g.scene
    FORCED["dir"] = (0, -1)
    run_until(g, lambda: p.map["id"] == "thornwood", 600, auto_confirm=False)
    FORCED["dir"] = None
    step(g, 30)
    assert p.map["id"] == "thornwood", p.map["id"]
    assert p.sim.enemies(), "thornwood should spawn enemies"


if __name__ == "__main__":
    import time
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            t = time.time()
            fn()
            print(f"PASS {name} ({time.time() - t:.1f}s)")
