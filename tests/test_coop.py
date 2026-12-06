"""Co-op multiplayer tests: client shops/items/equipment (5a), client dialogue & concurrency (5b),
guest persistence & lifecycle (5c), wait-for-party warps (5d), client interpolation (6), and wire/UI hardening.
"""
import copy
import json
import time

import pytest
import pygame

from helpers import game, key, step, Z, X, FORCED
from rpg import db, net, settings as S
from rpg.action import T
from rpg.scenes.menu import MenuScene
from rpg.scenes.netplay import (
    ClientEquipScene, ClientItemsScene, ClientMenu, ClientScene, ClientShopScene, interp_snapshot,
)
from rpg.scenes.play import PlayScene
from rpg.scenes.shop import SaveLoadScene, ShopScene
from rpg.state import Character, CorruptSaveError, GameState, load_game, slot_path, slot_summary
from rpg.world_data import get_map


def _pump(g, conn, frames=60, delay=0.004):
    msgs = []
    for _ in range(frames):
        g.step(1 / 30, [])
        msgs.extend(conn.recv_all())
        time.sleep(delay)
    return msgs


def _pump_pair(host_p, client_g, frames=40, dt=1 / 30, delay=0.003):
    for _ in range(frames):
        host_p.update(dt)
        client_g.step(dt, [])
        time.sleep(delay)


def _connect_client(g, host, name="Buddy", cls="mage"):
    conn = net.connect("127.0.0.1", host.port)
    conn.send({"t": "hello", "name": name, "cls": cls, "version": S.VERSION})
    welcome = None
    for _ in range(120):
        g.step(1 / 30, [])
        for m in conn.recv_all():
            if m.get("t") == "welcome":
                welcome = m
        if welcome:
            break
        time.sleep(0.005)
    assert welcome is not None, "client did not receive welcome"
    return conn, welcome


def _make_campaign(mid="brinehollow", pos=(15, 10), party=("kael", "lyra"), level=8):
    g = game()
    st = GameState()
    st.party = [Character(h, level) for h in party]
    st.map_id, st.pos = mid, pos
    st.gold = 300
    g.state = st
    host = net.Host(port=0)
    g.reset(PlayScene(g, host=host))
    return g, g.scene, host


def test_coop_shop_buy_sell_guards_distance_and_warp_close():
    g, p, host = _make_campaign()
    conn, welcome = _connect_client(g, host, name="Shopper", cls="mage")
    try:
        actor = p.sim.player(welcome["pid"])
        shop_ent = next(e for e in p.sim.statics if e.get("id") == "shopkeep")
        actor.x, actor.y = shop_ent["x"] * T + 8, (shop_ent["y"] + 1) * T + 8

        conn.send({"t": "shop_open"})
        msgs = _pump(g, conn, 20)
        shop_msgs = [m for m in msgs if m.get("t") == "shop"]
        assert shop_msgs and shop_msgs[-1]["shop"] == "brine_general"
        assert shop_msgs[-1]["stock"] == list(db.SHOPS["brine_general"])

        gold0 = g.state.gold
        pot0 = g.state.count("potion")
        conn.send({"t": "buy", "item": "potion", "n": 2})
        msgs = _pump(g, conn, 20)
        assert any(m.get("t") == "shop" for m in msgs)
        assert g.state.gold == gold0 - 2 * db.ITEMS["potion"]["price"]
        assert g.state.count("potion") == pot0 + 2

        gold1, pot1 = g.state.gold, g.state.count("potion")
        for bad in (
            {"t": "buy", "item": "potion", "n": True},
            {"t": "buy", "item": "potion", "n": 0},
            {"t": "buy", "item": "potion", "n": 100},
            {"t": "buy", "item": "not_in_stock_item", "n": 1},
            {"t": "buy", "item": "elixir", "n": 1},
            {"t": "buy", "item": "bronze_sword", "n": 99},
            {"t": "buy", "item": ["bad"], "n": 1},
        ):
            conn.send(bad)
        _pump(g, conn, 25)
        assert g.state.gold == gold1 and g.state.count("potion") == pot1

        conn.send({"t": "sell", "item": "potion", "n": 1})
        _pump(g, conn, 20)
        assert g.state.count("potion") == pot1 - 1
        assert g.state.gold == gold1 + db.ITEMS["potion"]["price"] // 2

        gold2, pot2 = g.state.gold, g.state.count("potion")
        conn.send({"t": "sell", "item": "potion", "n": True})
        conn.send({"t": "sell", "item": "old_map", "n": 1})
        _pump(g, conn, 20)
        assert g.state.gold == gold2 and g.state.count("potion") == pot2

        actor.x, actor.y = 4 * T + 8, 4 * T + 8
        conn.send({"t": "buy", "item": "potion", "n": 1})
        msgs = _pump(g, conn, 20)
        assert any(m.get("t") == "shop_err" for m in msgs)
        assert g.state.gold == gold2 and g.state.count("potion") == pot2

        actor.x, actor.y = shop_ent["x"] * T + 8, (shop_ent["y"] + 1) * T + 8
        actor.fx, actor.fy = 0.0, -1.0
        conn.send({"t": "input", "mx": 0, "my": 0, "atk": True, "sel": 0})
        msgs = _pump(g, conn, 20)
        assert any(m.get("t") == "shop" and m.get("shop") == "brine_general" for m in msgs)
        assert not g.find(ShopScene), "client shop interaction must not push ShopScene on host"

        conn.send({"t": "shop_close"})
        conn.send({"t": "buy", "item": "potion", "n": 1})
        _pump(g, conn, 20)
        assert g.state.gold == gold2 and g.state.count("potion") == pot2
    finally:
        conn.close()
        host.close()


def test_coop_inv_use_revive_and_equip():
    g, p, host = _make_campaign()
    g.state.add_item("potion", 2)
    g.state.add_item("phoenix_feather", 2)
    g.state.add_item("silk_robe", 1)
    g.state.add_item("iron_sword", 1)
    conn, welcome = _connect_client(g, host, name="MagePal", cls="mage")
    try:
        actor = p.sim.player(welcome["pid"])
        actor.char.hp = max(1, actor.char.max_hp - 40)
        hp0 = actor.char.hp
        pot0 = g.state.count("potion")

        conn.send({"t": "inv_req"})
        msgs = _pump(g, conn, 15)
        assert any(m.get("t") == "inv" and "items" in m and "equip" in m for m in msgs)

        conn.send({"t": "use", "item": "potion"})
        msgs = _pump(g, conn, 15)
        assert actor.char.hp > hp0
        assert g.state.count("potion") == pot0 - 1
        assert any(m.get("t") == "inv" for m in msgs)

        lead = p.local_hero()
        lead.hp = 0
        lead.dead = True
        lead.respawn_t = 6.0
        conn.send({"t": "use", "item": "phoenix_feather"})
        _pump(g, conn, 15)
        assert lead.alive and not lead.dead
        assert g.state.count("phoenix_feather") == 1

        old_armor = actor.char.equip["armor"]
        conn.send({"t": "equip", "slot": "armor", "item": "silk_robe"})
        msgs = _pump(g, conn, 15)
        assert actor.char.equip["armor"] == "silk_robe"
        assert g.state.count("silk_robe") == 0
        if old_armor:
            assert g.state.count(old_armor) >= 1
        assert any(m.get("t") == "inv" and m["equip"]["armor"] == "silk_robe" for m in msgs)

        conn.send({"t": "equip", "slot": "armor", "item": None})
        _pump(g, conn, 15)
        assert actor.char.equip["armor"] is None
        assert g.state.count("silk_robe") == 1

        old_weapon = actor.char.equip["weapon"]
        conn.send({"t": "equip", "slot": "weapon", "item": None})
        conn.send({"t": "equip", "slot": "weapon", "item": "iron_sword"})
        conn.send({"t": "equip", "slot": "armor", "item": "iron_sword"})
        _pump(g, conn, 15)
        assert actor.char.equip["weapon"] == old_weapon
    finally:
        conn.close()
        host.close()


def test_coop_remote_dialogue_choice_lock_and_rtt_suppression():
    g, p, host = _make_campaign(party=("kael", "lyra", "brom"))
    conn, welcome = _connect_client(g, host, name="Talker", cls="mage")
    conn2, welcome2 = _connect_client(g, host, name="Second", cls="cleric")
    try:
        actor = p.sim.player(welcome["pid"])
        actor2 = p.sim.player(welcome2["pid"])
        syn_dlg = {"type": "npc", "id": "syn_dlg", "x": 15, "y": 9, "sprite": "villager1", "dir": "down",
                   "talk": [(None, [("say", "T", "one"), ("sfx", "heal"), ("gold", 50), ("flag", "dlg_test")])]}
        syn_choice = {"type": "npc", "id": "syn_choice", "x": 17, "y": 9, "sprite": "villager2", "dir": "down",
                      "talk": [(None, [("choice", "Pick one?",
                                        [("Left", [("flag", "picked_left")]),
                                         ("Right", [("flag", "picked_right")])])])]}
        orig_vis = p.visible_statics
        p.visible_statics = lambda: orig_vis() + [syn_dlg, syn_choice]
        p.refresh_statics()

        gold0 = g.state.gold
        actor.x, actor.y, actor.fx, actor.fy = 15 * T + 8, 10 * T + 8, 0.0, -1.0
        actor2.x, actor2.y, actor2.fx, actor2.fy = 15 * T + 8, 10 * T + 8, 0.0, -1.0
        conn.send({"t": "input", "mx": 0, "my": 0, "atk": True, "sel": 0})
        msgs = _pump(g, conn, 20)
        dlgs = [m for m in msgs if m.get("t") == "dlg"]
        assert dlgs and dlgs[-1]["who"] == "T" and dlgs[-1]["text"] == "one"
        assert "dlg_test" not in g.state.flags
        assert g.scene is p

        x_locked = actor.x
        conn.send({"t": "input", "mx": 1, "my": 0, "atk": True, "sel": 0})
        conn2.send({"t": "input", "mx": 0, "my": 0, "atk": True, "sel": 0})
        msgs2 = _pump(g, conn2, 15)
        assert not [m for m in msgs2 if m.get("t") == "dlg"], "locked NPC must not start duplicate runner"
        assert actor.x == x_locked and actor.atk_cd == 0.0, "remote runner must suppress client movement and swing"

        conn.send({"t": "dlg_next", "id": dlgs[-1]["id"] + 999})
        _pump(g, conn, 10)
        assert "dlg_test" not in g.state.flags

        conn.send({"t": "dlg_next", "id": dlgs[-1]["id"]})
        msgs = _pump(g, conn, 15)
        gold_dlgs = [m for m in msgs if m.get("t") == "dlg"]
        assert gold_dlgs and g.state.gold == gold0 + 50
        conn.send({"t": "dlg_next", "id": gold_dlgs[-1]["id"]})
        _pump(g, conn, 15)
        assert "dlg_test" in g.state.flags

        actor.x, actor.y, actor.fx, actor.fy = 17 * T + 8, 10 * T + 8, 0.0, -1.0
        conn.send({"t": "input", "mx": 0, "my": 0, "atk": True, "sel": 0})
        msgs = _pump(g, conn, 20)
        choices = [m for m in msgs if m.get("t") == "choice"]
        assert choices and choices[-1]["options"] == ["Left", "Right"]
        assert "picked_left" not in g.state.flags and "picked_right" not in g.state.flags

        conn.send({"t": "choice_pick", "id": choices[-1]["id"], "index": True})
        conn.send({"t": "choice_pick", "id": choices[-1]["id"], "index": 5})
        _pump(g, conn, 10)
        assert "picked_left" not in g.state.flags and "picked_right" not in g.state.flags

        conn.send({"t": "choice_pick", "id": choices[-1]["id"], "index": 1})
        _pump(g, conn, 15)
        assert "picked_right" in g.state.flags and "picked_left" not in g.state.flags
    finally:
        conn2.close()
        conn.close()
        host.close()


def test_coop_guest_lifecycle_menu_save_heal_duplicate_and_corrupt():
    g, p, host = _make_campaign(party=("kael", "lyra", "brom"), level=5)
    c_lyra, _ = _connect_client(g, host, name="P2", cls="mage")
    c_brom, _ = _connect_client(g, host, name="P3", cls="cleric")
    conn, welcome = _connect_client(g, host, name="Gus", cls="mage")
    try:
        actor = p.sim.player(welcome["pid"])
        assert actor is not None and actor.char.name == "Gus"
        actor.char.level = 7
        actor.char.xp = db.xp_for_level(7)
        actor.char.full_restore()

        actor.hp = 0
        actor.dead = True
        p.heal_all_heroes()
        assert actor.alive and not actor.dead and actor.hp == actor.max_hp

        g.push(MenuScene(g, p))
        g.scene.main.index = 6
        step(g, 1, [key(Z)])
        assert isinstance(g.scene, SaveLoadScene)
        step(g, 1, [key(Z)])
        step(g, 35)
        assert g.scene is not p
        g.pop()

        actor.hp = 0
        actor.dead = True
        actor.respawn_t = 6.0
    finally:
        conn.close()
        _pump(g, c_lyra, 25)
        assert "Gus" in g.state.guests and g.state.guests["Gus"]["hp"] == 0
        c_brom.close()
        c_lyra.close()
        host.close()

    loaded = load_game(1)
    assert "Gus" in loaded.guests and loaded.guests["Gus"]["level"] == 7

    g2 = game()
    loaded.guests["Gus"]["hp"] = 0
    g2.state = loaded
    host2 = net.Host(port=0)
    g2.reset(PlayScene(g2, host=host2))
    c2_lyra, _ = _connect_client(g2, host2, name="P2", cls="mage")
    c2_brom, _ = _connect_client(g2, host2, name="P3", cls="cleric")
    conn2, welcome2 = _connect_client(g2, host2, name="Gus", cls="mage")
    try:
        actor2 = g2.scene.sim.player(welcome2["pid"])
        assert actor2 is not None and actor2.char.level == 7
        assert actor2.alive and actor2.hp > 0 and not actor2.dead
    finally:
        conn2.close()
        c2_brom.close()
        c2_lyra.close()
        host2.close()

    g3, p3, host3 = _make_campaign(party=("kael",), level=5)
    host3.next_id = 100
    c_saved = Character("lyra", 6)
    c_saved.equip["armor"] = "mystic_robe"
    g3.state.guests["LongGuest"] = c_saved.to_dict()
    dup1, w1 = _connect_client(g3, host3, name="LongGuest", cls="mage")
    dup2, w2 = _connect_client(g3, host3, name="LongGuest", cls="mage")
    try:
        a1 = p3.sim.player(w1["pid"])
        a2 = p3.sim.player(w2["pid"])
        assert a1.char.equip["armor"] == "mystic_robe"
        assert a2.char.name != "LongGuest" and len(a2.char.name) <= 12
        assert a2.char.equip["armor"] != "mystic_robe"
        p3.store_guests()
        from rpg.state import save_game
        save_game(g3.state, 2)
        assert slot_summary(2) is not None and load_game(2).guests[a2.char.name]["id"] == "lyra"
    finally:
        dup2.close()
        dup1.close()
        host3.close()

    path = slot_path(1)
    with open(path, encoding="utf-8") as f:
        good = json.load(f)
    bad_payloads = [
        dict(good, guests=["not", "a", "dict"]),
        dict(good, guests={"   ": good["guests"]["Gus"]}),
        dict(good, guests={"Gus": dict(good["guests"]["Gus"], level=True)}),
        dict(good, guests={"Gus": dict(good["guests"]["Gus"], xp=-5)}),
        dict(good, guests={"Gus": dict(good["guests"]["Gus"], equip={"weapon": "potion"})}),
        dict(good, guests={"Gus": dict(good["guests"]["Gus"], spells="abcd")}),
    ]
    for bad in bad_payloads:
        with open(path, "w", encoding="utf-8") as f:
            json.dump(bad, f)
        assert slot_summary(1) is None
        with pytest.raises(CorruptSaveError):
            load_game(1)


def test_coop_wait_for_party_warp_gather_cancel_disconnect_and_timeout():
    g, p, host = _make_campaign()
    conn, welcome = _connect_client(g, host, name="Straggler", cls="mage")
    try:
        warp_ent = next(e for e in get_map("brinehollow")["entities"] if e["type"] == "warp")
        lead = p.local_hero()
        peer = p.sim.player(welcome["pid"])
        wx, wy = warp_ent["x"] * T + 8, warp_ent["y"] * T + 8
        far_x = max(32.0, wx - 200.0) if wx > 240 else wx + 200.0

        lead.x, lead.y = wx, wy
        peer.x, peer.y = far_x, wy
        p.cooldown_trigger = 0.0
        msgs = _pump(g, conn, 30)
        assert p.map["id"] == "brinehollow" and p.pending_warp is not None
        assert any(m.get("t") == "say" and "waiting" in m.get("text", "").lower() for m in msgs)

        lead.x = wx + 50.0
        _pump(g, conn, 5)
        assert p.pending_warp is None and p.map["id"] == "brinehollow"

        lead.x, lead.y = far_x, wy
        peer.x, peer.y = wx, wy
        _pump(g, conn, 10)
        assert p.pending_warp is not None and p.pending_warp["pid"] == welcome["pid"]
        conn.close()
        for _ in range(30):
            g.step(1 / 30, [])
            time.sleep(0.004)
        assert p.map["id"] == "brinehollow" and p.pending_warp is None

        conn2, w2 = _connect_client(g, host, name="Straggler2", cls="mage")
        peer2 = p.sim.player(w2["pid"])
        lead.x, lead.y = wx, wy
        peer2.x, peer2.y = far_x, wy
        _pump(g, conn2, 10)
        assert p.pending_warp is not None
        p.pending_warp["t"] = 14.95
        _pump(g, conn2, 35)
        assert p.map["id"] == warp_ent["to"] and p.pending_warp is None
        conn2.close()
    finally:
        conn.close()
        host.close()


def test_coop_menu_quit_closes_host_socket():
    g, p, host = _make_campaign()
    port = host.port
    conn, _ = _connect_client(g, host, name="Peer", cls="mage")
    try:
        g.push(MenuScene(g, p))
        g.scene.main.index = 8
        step(g, 1, [key(Z)])
        step(g, 1, [key(Z)])
        msgs = _pump(g, conn, 30)
        assert any(m.get("t") == "end" for m in msgs)
        assert not host.running and not host._thread.is_alive()
        probe = net.Host(port=port)
        probe.close()
    finally:
        conn.close()
        host.close()


def test_interp_snapshot_end_to_end_and_hostile_resilience():
    base_actor = [1, 0, "hero", 100.0, 100.0, "right", 0, 50, 50, 0, "Kael", 0, "", 0, 0]
    jump_actor = [2, 1, "slime", 20.0, 20.0, "down", 0, 20, 20, 0, "Slime", 0, "", -1, 0]
    prev = {"map": "brinehollow", "actors": [list(base_actor), list(jump_actor)], "proj": [], "zones": [], "party": []}
    next_base = list(base_actor)
    next_base[3] = 110.0
    next_jump = list(jump_actor)
    next_jump[3] = 120.0
    cur = {"map": "brinehollow", "actors": [next_base, next_jump], "proj": [], "zones": [], "party": []}

    class FakeConn:
        def __init__(self):
            self.inbox = []
            self.sent = []

        def send(self, obj):
            self.sent.append(obj)

        def recv_all(self):
            out, self.inbox = self.inbox, []
            return out

        def close(self):
            pass

    g = game()
    conn = FakeConn()
    cs = ClientScene(g, conn, "Smooth")
    g.reset(cs)
    drawn = []
    orig_draw = cs.view.draw

    def spy_draw(surf, snap, *args, **kwargs):
        drawn.append(copy.deepcopy(snap["actors"]))
        return orig_draw(surf, snap, *args, **kwargs)

    cs.view.draw = spy_draw
    conn.inbox.append({"t": "welcome", "pid": 1, "mode": "campaign", "cls": "mage", "spells": [], "name": "Lyra"})
    conn.inbox.append(dict(prev, t="snap", ev=[], hidden=[], winner=None))
    g.step(1 / 60, [])
    g.step(1 / 60, [])
    g.step(1 / 60, [])
    conn.inbox.append(dict(cur, t="snap", ev=[], hidden=[], winner=None))
    drawn.clear()
    for _ in range(4):
        g.step(1 / 60, [])
    xs = [frame[0][3] for frame in drawn]
    assert xs[0] == pytest.approx(100.0)
    assert 100.0 < xs[1] < 110.0 and 100.0 < xs[2] < 110.0
    assert xs[3] == pytest.approx(110.0)
    deltas = [xs[i] - xs[i - 1] for i in range(1, len(xs))]
    assert all(0.0 < dx <= 6.0 for dx in deltas), deltas
    assert all(frame[1][3] == 120.0 for frame in drawn)
    assert prev["actors"][0][3] == 100.0 and cur["actors"][0][3] == 110.0

    other_map = dict(cur, map="thornwood")
    assert interp_snapshot(prev, other_map, 0.2)["actors"][0][3] == 110.0
    hostile_cur = {"map": "brinehollow", "actors": [[1, 0, "hero", float("nan"), "bad"], [1, 0], "junk", [[1], 0, "x", 1, 2]]}
    cleaned = interp_snapshot({"map": "brinehollow", "actors": None}, hostile_cur, 0.5)
    assert cleaned["actors"][0][3] == 0.0 and cleaned["actors"][0][4] == 0.0


def test_client_scene_live_overlays_cancel_nul_and_hostile_wire():
    g, p, host = _make_campaign()
    g.state.add_item("potion", 3)
    g.state.add_item("silk_robe", 1)
    conn = net.connect("127.0.0.1", host.port)
    conn.send({"t": "hello", "name": "Evil\x00Pal", "cls": "mage", "version": S.VERSION})
    cs = ClientScene(g, conn, "Evil\x00Pal")
    g.reset(cs)
    try:
        _pump_pair(p, g, frames=40)
        assert cs.pid is not None and cs.snap is not None
        actor = p.sim.player(cs.pid)
        assert "\x00" not in actor.char.name

        shop_ent = next(e for e in p.sim.statics if e.get("id") == "shopkeep")
        actor.x, actor.y = shop_ent["x"] * T + 8, (shop_ent["y"] + 1) * T + 8
        g.step(1 / 30, [key(pygame.K_c)])
        assert isinstance(g.scene, ClientMenu)
        g.scene.menu.index = 3
        g.step(1 / 30, [key(Z)])
        _pump_pair(p, g, frames=25)
        assert isinstance(g.scene, ClientShopScene)
        g.step(1 / 30, [key(Z)])
        g.step(1 / 30, [key(pygame.K_DOWN)])
        g.step(1 / 30, [key(pygame.K_DOWN)])
        g.step(1 / 30, [key(pygame.K_DOWN)])
        g.step(1 / 30, [key(Z)])
        _pump_pair(p, g, frames=20)
        g.render()

        p.load_map("thornwood", (19, 25))
        _pump_pair(p, g, frames=25)
        assert g.scene is cs, "map warp must close ClientShopScene on client"

        cs.show_map = True
        FORCED["dir"] = (1, 0)
        g.step(1 / 30, [])
        FORCED["dir"] = None
        assert cs.inp["mx"] == 0 and cs.inp["my"] == 0

        cs.show_map = False
        cs.dlg = {"id": 10, "who": "N\x00PC", "text": "Hi\x00there"}
        g.render()
        g.step(1 / 30, [key(X)])
        assert cs.dlg is None
        cs.choice = {"id": 11, "who": "Inn\x00", "prompt": "Stay\x00?", "options": ["Yes", "No\x00"], "index": 0}
        g.render()
        g.step(1 / 30, [key(X)])
        assert cs.choice is None

        cs.shop_data = {"stock": [None, ["bad"], "old_map", "potion"], "gold": "bad", "inv": {"potion": "bad"}}
        g.push(ClientShopScene(g, cs))
        g.scene.mode = "buy"
        g.scene.build_buy()
        g.render()
        g.scene.mode = "sell"
        g.scene.build_sell()
        g.render()
        g.pop()

        cs.cls = ["bad"]
        cs.inv_data = {"gold": 10, "items": {}, "equip": {}}
        eq_sc = ClientEquipScene(g, cs)
        eq_sc._open_slot("weapon")
        g.push(eq_sc)
        g.render()
        g.pop()

        cs.inv_data = {"gold": True, "items": {"potion": "bad"}, "equip": {"weapon": ["bad"]}, "cls": ["bad"], "name": "A\x00B"}
        g.push(ClientItemsScene(g, cs))
        g.render()
        g.pop()
        g.push(ClientEquipScene(g, cs))
        g.render()
        g.pop()

        cs.mode = "arena"
        cm = ClientMenu(g, cs)
        assert cm.labels == ["Spellcraft", "Leave Game", "Back"]

        g.push(ClientItemsScene(g, cs))
        p.end_net("Host closed.")
        _pump_pair(p, g, frames=25)
        assert g.scene is cs and cs.ended
    finally:
        conn.close()
        host.close()


def test_coop_version_is_2_1_0_and_handshake_rejects_2_0_0():
    assert S.VERSION == "2.1.0"
    g, _p, host = _make_campaign()
    stale = net.connect("127.0.0.1", host.port)
    good = None
    try:
        stale.send({"t": "hello", "name": "OldClient", "cls": "mage", "version": "2.0.0"})
        msgs = _pump(g, stale, 20)
        ends = [m for m in msgs if m.get("t") == "end"]
        assert ends and "2.1.0" in ends[-1].get("reason", "")

        good, welcome = _connect_client(g, host, name="NewClient", cls="mage")
        assert welcome["pid"] is not None
    finally:
        if good:
            good.close()
        stale.close()
        host.close()


def test_coop_client_interact_prompt_parity_and_suppression(monkeypatch):
    from rpg.scenes.netplay import client_interact_target

    g, p, host = _make_campaign(mid="brinehollow", pos=(14, 13), party=("kael", "lyra"))
    for a in list(p.sim.enemies()):
        p.sim.actors.remove(a)
    conn = net.connect("127.0.0.1", host.port)
    conn.send({"t": "hello", "name": "Prompter", "cls": "mage", "version": S.VERSION})
    g_c = game()
    cs = ClientScene(g_c, conn, "Prompter")
    g_c.reset(cs)
    try:
        _pump_pair(p, g_c, frames=40)
        assert cs.pid is not None and cs.snap is not None
        actor = p.sim.player(cs.pid)
        npc = next(e for e in p.sim.statics if e.get("id") == "elder")
        actor.x, actor.y, actor.fx, actor.fy, actor.dir = npc["x"] * T + 8, (npc["y"] + 1) * T + 10, 0.0, -1.0, "up"
        _pump_pair(p, g_c, frames=20)

        calls = []
        orig_prompt = cs.view.draw_prompt
        monkeypatch.setattr(cs.view, "draw_prompt", lambda *a: (calls.append(a), orig_prompt(*a))[-1])

        assert client_interact_target(cs, cs.snap) == npc
        cs.draw(g_c.screen)
        assert calls and calls[-1][-1] == "Talk"

        actor.fx, actor.fy, actor.dir = 0.0, 1.0, "down"
        _pump_pair(p, g_c, frames=20)
        calls.clear()
        assert client_interact_target(cs, cs.snap) is None
        cs.draw(g_c.screen)
        assert not calls

        chest = next(e for e in p.sim.statics if e.get("id") == "ow_chest1")
        actor.x, actor.y, actor.fx, actor.fy, actor.dir = chest["x"] * T + 8, (chest["y"] + 1) * T + 10, 0.0, -1.0, "up"
        _pump_pair(p, g_c, frames=20)
        calls.clear()
        assert client_interact_target(cs, cs.snap) == chest
        cs.draw(g_c.screen)
        assert calls and calls[-1][-1] == "Open"

        p.interact(actor, chest)
        _pump_pair(p, g_c, frames=20)
        assert chest["id"] in cs.opened
        assert cs.dlg is not None
        assert client_interact_target(cs, cs.snap) is None

        g_c.step(1 / 30, [key(Z)])
        assert cs.dlg is None
        calls.clear()
        assert client_interact_target(cs, cs.snap) == chest
        cs.draw(g_c.screen)
        assert calls and calls[-1][-1] == "Empty"

        cs.show_map = True
        assert client_interact_target(cs, cs.snap) is None
        cs.show_map = False

        cs.dlg = {"id": 99, "who": "NPC", "text": "Wait"}
        assert client_interact_target(cs, cs.snap) is None
        cs.dlg = None

        cs.choice = {"id": 100, "who": None, "prompt": "Pick?", "options": ["Yes"], "index": 0}
        assert client_interact_target(cs, cs.snap) is None
        cs.choice = None

        cs.ended = "Lost connection"
        assert client_interact_target(cs, cs.snap) is None
        cs.ended = None

        g_c.push(ClientMenu(g_c, cs))
        assert client_interact_target(cs, cs.snap) is None
        g_c.pop()

        assert client_interact_target(cs, dict(cs.snap, mode="arena")) is None
        cs.mode = "arena"
        arena_snap = dict(cs.snap)
        arena_snap.pop("mode", None)
        assert client_interact_target(cs, arena_snap) is None
    finally:
        conn.close()
        host.close()


def test_title_clears_checkpoint_and_gameover_rejects_malformed_checkpoints(monkeypatch):
    from rpg.scenes.title import GameOverScene, TitleScene

    g = game()
    st = GameState()
    st.party = [Character("kael", 5)]
    st.map_id, st.pos = "thornwood", (19, 30)
    g.checkpoint = {"name": "Thornwood", "state": st.to_dict()}
    TitleScene(g)
    assert g.checkpoint is None

    for bad_cp in (
        {"state": {}},
        {"state": {}, "name": 123},
        {"state": ["bad"], "name": "Bad"},
    ):
        g.checkpoint = bad_cp
        go = GameOverScene(g)
        assert go.checkpoint is None
        assert len(go.menu.options) == 2

    sfx_calls = []
    monkeypatch.setattr(g.audio, "sfx", lambda k: sfx_calls.append(k))
    for bad_state in (
        {},
        {"party": [{"id": "kael", "level": 1, "xp": 0, "hp": 10, "mp": 10, "equip": {}}], "inventory": None},
        dict(st.to_dict(), flags=123),
    ):
        sfx_calls.clear()
        g.checkpoint = {"name": "Corrupt", "state": bad_state}
        go = GameOverScene(g)
        assert go.checkpoint is not None
        go.retry()
        assert sfx_calls == ["buzz"]
        assert g.fade_dir == 0

    bad_facing = st.to_dict()
    bad_facing["facing"] = ["up"]
    g.checkpoint = {"name": "Thornwood", "state": bad_facing}
    go = GameOverScene(g)
    g.reset(go)
    sfx_calls.clear()
    step(g, 40)
    step(g, 1, [key(Z)])
    assert g.fade_dir == 1
    assert sfx_calls.count("save") == 1
    step(g, 1, [key(Z)])
    assert sfx_calls.count("save") == 1
    for _ in range(120):
        if isinstance(g.scene, PlayScene) and not g.busy:
            break
        step(g, 1)
    assert isinstance(g.scene, PlayScene)
    assert g.state.facing == "down"
