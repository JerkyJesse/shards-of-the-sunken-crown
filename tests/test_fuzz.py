"""Seeded fuzz + bot drives on seeds 10-19 (Wave 1 tuned/measured on 0-9; nothing here was tuned on 10-19).

(a) Random-input fuzz over every scene: title, prologue, field play, real-time combat, boss rooms, the pause menu and all
    its panels, spellcraft, shops, save/load, dialogue/choice/toast, world-map overlay, game over, ending, the PvP arena
    (practice + hosted), Host Co-op, Join (refused port and a live loopback host) and the network client scene.
(b) A bot that plays through the real input path (Z/1/Q keys + held direction, BFS over tiles the sim says are walkable)
    - fresh new game from the title screen (seed-chosen route) into Thornwood, then two bosses per seed (seed % 4 and
      (seed + 2) % 4, from the region's arrival warp, foes alive); the king is only tried if both fail. >= 1 must clear.
Guards (each has an injected-fault twin below, `test_guard_*`, and was shown failing before being trusted):
  * crash catcher - any exception inside Game.step is re-raised as FuzzCrash with seed/scenario/frame.
  * soft-lock detector - same scene stack (and sub-panel), same hero position for STALL_S game-seconds while input is
    sent, AND every bound key has been tried during the stall window -> SoftLock.
Run with `-s` to see one summary line per seed (fuzz coverage + bot clear/fail) for the scorecard.

Runtime note: whole file ~50 s wall on an idle dev box, ~80 s under load (10 fuzz seeds ~3-5 s each, 10 bot seeds ~1-2 s each, guards ~20 s;
bot drives skip rendering, fuzz renders every 4th frame).
"""
import inspect
import math
import os
import random
import re
import shutil
import tempfile
import time
from collections import deque

from helpers import game, key, FORCED, ROOT, Z, X

import pygame
import pytest

from rpg import db, net, spells as SP, world_data
from rpg.action import T
from rpg.scenes import menu as menu_mod, netplay, play as play_mod, shop as shop_mod, title as title_mod
from rpg.scenes.common import ChoiceScene, DialogueScene, Toast
from rpg.scenes.spellcraft import SpellcraftScene
from rpg.state import Character, GameState, save_game

SEEDS = tuple(range(10, 20))
STALL_S = 15.0
MIN_INPUT_FRAMES = 30
SWEEP_AFTER_S = 3.0
RENDER_EVERY = 4
MENU_DT = 0.25
SPAWN_MAPS = ("thornwood", "grotto", "emberdeep", "frostspire", "sunken_keep")
BOSS_PLAN = [("thornwood", "thornmother", 9, ("kael", "lyra")), ("grotto", "brack", 14, ("kael", "lyra", "brom")),
             ("emberdeep", "wyrm", 18, ("kael", "lyra", "brom")), ("frostspire", "lich", 22, ("kael", "lyra", "brom")),
             ("sunken_keep", "king", 28, ("kael", "lyra", "brom"))]
GEAR = {"warrior": {"weapon": "steel_blade", "armor": "scale_armor", "acc": "power_ring"},
        "mage": {"weapon": "crystal_rod", "armor": "mystic_robe", "acc": "sage_ring"},
        "cleric": {"weapon": "war_hammer", "armor": "scale_armor", "acc": "guard_amulet"}}

K = pygame
BOUND_KEYS = frozenset({
    K.K_UP, K.K_DOWN, K.K_LEFT, K.K_RIGHT, K.K_w, K.K_a, K.K_s, K.K_d,
    K.K_z, K.K_j, K.K_SPACE, K.K_RETURN, K.K_KP_ENTER,
    K.K_x, K.K_k, K.K_ESCAPE, K.K_BACKSPACE,
    K.K_c, K.K_TAB, K.K_m, K.K_q, K.K_e, K.K_1, K.K_2, K.K_3, K.K_4,
    K.K_LSHIFT, K.K_RSHIFT, K.K_F11,
})
JUNK_KEYS = frozenset({K.K_p, K.K_5, K.K_9, K.K_F1, K.K_LCTRL, K.K_b})
FUZZ_KEYS = BOUND_KEYS | JUNK_KEYS
_W = {K.K_z: 5, K.K_x: 3, K.K_RETURN: 3, K.K_UP: 3, K.K_DOWN: 3, K.K_LEFT: 3, K.K_RIGHT: 3, K.K_ESCAPE: 2, K.K_c: 2,
      K.K_1: 2, K.K_2: 2, K.K_q: 2, K.K_LSHIFT: 2, K.K_TAB: 2, K.K_SPACE: 2}
_POOL = [k for k in sorted(FUZZ_KEYS) for _ in range(_W.get(k, 1))]
BACKOUT = (K.K_BACKSPACE, K.K_x, K.K_ESCAPE)
DIRS = [None, None, (1, 0), (-1, 0), (0, 1), (0, -1), (1, 1), (-1, -1), (1, -1), (-1, 1)]
REQUIRED = {
    "TitleScene", "PrologueScene", "PlayScene", "PlayScene.map", "PlayScene.script", "PlayScene.combat",
    "PlayScene.arena", "PlayScene.host", "MenuScene", "MenuScene.ItemsPanel", "MenuScene.EquipPanel",
    "MenuScene.StatusPanel", "MenuScene.QuestPanel", "MenuScene.BestiaryPanel", "MenuScene.OptionsPanel",
    "SpellcraftScene", "SpellcraftScene.edit", "ShopScene", "ShopScene.buy", "SaveLoadScene", "SaveLoadScene.save",
    "SaveLoadScene.load", "DialogueScene", "ChoiceScene", "Toast", "GameOverScene", "EndingScene", "JoinScene",
    "JoinScene.editing", "ArenaSetupScene", "ClientScene", "ClientMenu",
}


class FuzzCrash(AssertionError):
    """An exception escaped Game.step during a fuzz/bot drive."""


class SoftLock(AssertionError):
    """Scene stack (+ sub-panel) and hero position unchanged for STALL_S game-seconds while input was being sent and
    every bound key had been tried. STALL_S=15: the longest legitimate dwell in the code with no scene change is the
    client's 8 s wait for a silent host (netplay.py:290) and the 3.4 s dialogue page; 15 s clears both with margin and
    is ~half a 30 s scenario so a stall that starts mid-run is still caught. The 32 s credits roll is non-interactive
    but moves (EndingScene.scroll is part of the signature), so it is not a stall."""


class Rig:
    """Owns one seed's isolated environment: temp save dir, patched net, visited-scene record, cleanup."""

    def __init__(self, seed):
        self.seed = seed
        self.g = game()
        self.visited = set()
        self.frames = 0
        self.quits = 0
        self.hosts, self.conns = [], []
        self.save_dir = tempfile.mkdtemp(prefix=f"sotsc_fuzz{seed}_")
        self.mp = pytest.MonkeyPatch()
        self._opts = dict(self.g.options)
        self._vol = (self.g.audio.music_vol, self.g.audio.sfx_vol)
        self._state = self.g.state

    def __enter__(self):
        g = self.g
        self.mp.setenv("SOTSC_SAVE_DIR", self.save_dir)
        real_host, real_connect = net.Host, net.connect
        takes_bind = "bind" in inspect.signature(real_host).parameters

        def host(*a, **k):
            k["port"] = 0
            if takes_bind:
                k["bind"] = net.LOOPBACK
            h = real_host(**k)
            self.hosts.append(h)
            return h

        def connect(addr, port=net.DEFAULT_PORT, *a, **k):
            if port not in {h.port for h in self.hosts}:
                raise ConnectionRefusedError(f"fuzz rig: nothing listens on {addr}:{port}")
            c = real_connect(addr, port, *a, **k)
            self.conns.append(c)
            return c

        self.mp.setattr(net, "Host", host)
        self.mp.setattr(net, "connect", connect)
        real_render = type(g).render
        n = [0]

        def render():
            n[0] += 1
            if n[0] % RENDER_EVERY == 0:
                real_render(g)

        g.render = render
        self.clean()
        return self

    def clean(self):
        g = self.g
        g.stack = []
        g.running = True
        g.fade, g.fade_dir, g.fade_cb = 0.0, 0, None
        FORCED["dir"], FORCED["run"] = None, False
        pygame.key.stop_text_input()

    def __exit__(self, *exc):
        g = self.g
        for c in self.conns:
            c.close()
        for sc in g.stack:
            h = getattr(sc, "net", None) or getattr(sc, "host", None)
            if h is not None and hasattr(h, "close"):
                h.close()
        for h in self.hosts:
            h.close()
        g.__dict__.pop("render", None)
        self.clean()
        g.options.clear()
        g.options.update(self._opts)
        g.audio.music_vol, g.audio.sfx_vol = self._vol
        g.state = self._state
        self.mp.undo()
        shutil.rmtree(self.save_dir, ignore_errors=True)


def story_flags():
    """Every flag any script can set (so random flag subsets exercise the conditional branches)."""
    out = set()

    def walk(script):
        for cmd in script or []:
            if cmd[0] == "flag":
                out.add(cmd[1])
            elif cmd[0] == "if":
                walk(cmd[2])
                walk(cmd[3] if len(cmd) > 3 else [])
            elif cmd[0] == "choice":
                for _, sub in cmd[2]:
                    walk(sub)
    for mid in world_data.BUILDERS:
        for e in world_data.get_map(mid)["entities"]:
            for _c, sc in e.get("talk", []) or []:
                walk(sc)
            walk(e.get("script"))
    return sorted(out)


FLAGS = story_flags()
MAPS = [m for m in world_data.BUILDERS if m != "arena"]


def rich_state(rng, mid, pos, level=None, party_n=None):
    st = GameState()
    lvl = level or rng.randint(1, 30)
    st.party = [Character(h, lvl) for h in ("kael", "lyra", "brom")[:party_n or rng.randint(1, 3)]]
    for m in st.party:
        m.equip = dict(GEAR[m.cls]) if rng.random() < 0.6 else m.equip
        m.full_restore()
    st.map_id, st.pos = mid, pos
    for it in db.ITEMS:
        if rng.random() < 0.7:
            st.add_item(it, rng.randint(1, 6))
    for r in SP.ALL_RUNES:
        st.add_item(r)
    st.gold = rng.choice([0, 30, 500, 99999])
    st.flags = {f for f in FLAGS if rng.random() < 0.4}
    st.bestiary = {e for e in db.ENEMIES if rng.random() < 0.5}
    for q in db.QUESTS:
        if rng.random() < 0.6:
            st.set_quest(q, rng.choice(sorted(db.QUESTS[q]["stages"])))
    st.opened = {f"{mid}_x{i}" for i in range(rng.randint(0, 3))}
    return st


def walkable_near(sim, tx, ty):
    for r in range(0, 6):
        for dx in range(-r, r + 1):
            for dy in range(-r, r + 1):
                x, y = tx + dx, ty + dy
                if 0 <= x < sim.w and 0 <= y < sim.h and not sim.tile_solid(x, y) and not sim.warp_at(x, y):
                    return x, y
    return tx, ty


def play_scene(rig, rng, mid=None, near=None, **kw):
    """Fresh PlayScene on `mid` with a rich random state, hero beside entity type(s) `near` (or the arrival point)."""
    g = rig.g
    mid = mid or rng.choice(MAPS)
    m = world_data.get_map(mid)
    ents = [e for e in m["entities"] if near is None or e["type"] in near]
    pos = (2, 3) if mid == "home" else next(((e["tx"], e["ty"]) for src in MAPS for e in world_data.get_map(src)["entities"]
                                             if e["type"] == "warp" and e["to"] == mid), (5, 5))
    if ents and near is not None:
        e = rng.choice(ents)
        pos = (e["x"], e["y"] + 1)
    g.state = rich_state(rng, mid, pos, **kw)
    g.reset(play_mod.PlayScene(g))
    sim = g.scene.sim
    me = sim.player(0)
    pos = walkable_near(sim, *pos)
    me.x, me.y = pos[0] * T + 8, pos[1] * T + 10
    return g.scene


def ensure_saves(rig, rng):
    for slot in (1, 2):
        save_game(rich_state(rng, rng.choice(MAPS), (5, 5)), slot)


def progress(sc):
    """Autonomous progress counters for scenes that legitimately run unattended for > STALL_S."""
    if isinstance(sc, title_mod.EndingScene):
        return (sc.phase, sc.idx, int(sc.scroll))
    return ()


class Watch:
    def __init__(self, g, label, n=STALL_S, world=False):
        self.g, self.label, self.n, self.world = g, label, n, world
        self.last, self.still, self.frames_in, self.tried = None, 0.0, 0, set()

    def sig(self):
        out = []
        for sc in self.g.stack:
            out.append(type(sc).__name__)
            sub = getattr(sc, "sub", None)
            if sub is not None:
                out.append(type(sub).__name__)
            out.append(progress(sc))
            if isinstance(sc, play_mod.PlayScene):
                me = sc.sim.player(0)
                out += [sc.map["id"], sc.show_map, bool(sc.runner), round(me.x * 2), round(me.y * 2) if me else None]
                if self.world:
                    out += [sum(e.hp for e in sc.sim.enemies()), len(sc.sim.enemies())]
            if isinstance(sc, netplay.ClientScene):
                out += [sc.pid, bool(sc.ended), bool(sc.snap), sc.show_map]
        out += [self.g.busy]
        return tuple(out)

    @property
    def need_sweep(self):
        return self.still > SWEEP_AFTER_S

    def observe(self, dt, keys_sent, held):
        s = self.sig()
        if s != self.last:
            self.last, self.still, self.frames_in, self.tried = s, 0.0, 0, set()
            return
        self.still += dt
        if keys_sent or held:
            self.frames_in += 1
        self.tried |= keys_sent
        if self.still >= self.n and self.frames_in >= MIN_INPUT_FRAMES and self.tried >= FUZZ_KEYS:
            raise SoftLock(f"{self.label}: no scene/position change for {self.still:.1f} game-s with input; "
                           f"stack={[type(x).__name__ for x in self.g.stack]}")


def mark(rig):
    v = rig.visited
    for sc in rig.g.stack:
        n = type(sc).__name__
        v.add(n)
        sub = getattr(sc, "sub", None)
        if sub is not None:
            v.add(f"{n}.{type(sub).__name__}")
        if isinstance(sc, play_mod.PlayScene):
            sim = sc.sim
            me = sim.player(0)
            if sc.show_map:
                v.add("PlayScene.map")
            if sc.runner:
                v.add("PlayScene.script")
            if sc.mode == "arena":
                v.add("PlayScene.arena")
            if sc.net:
                v.add("PlayScene.host")
            if me and any(math.hypot(e.x - me.x, e.y - me.y) < 90 for e in sim.enemies()):
                v.add("PlayScene.combat")
        elif isinstance(sc, SpellcraftScene) and sc.mode == "edit":
            v.add("SpellcraftScene.edit")
        elif isinstance(sc, shop_mod.ShopScene) and sc.mode:
            v.add(f"ShopScene.{sc.mode}")
        elif isinstance(sc, shop_mod.SaveLoadScene):
            v.add(f"SaveLoadScene.{sc.mode}")
        elif isinstance(sc, netplay.JoinScene) and sc.editing:
            v.add("JoinScene.editing")


def rand_events(rng, rate, text):
    evs = []
    for _ in range(2 if rng.random() < 0.08 else 1):
        if rng.random() >= rate:
            continue
        r = rng.random()
        if text and r < 0.25:
            evs.append(pygame.event.Event(pygame.TEXTINPUT, text=rng.choice("abz09.:- ")))
        elif r < 0.94:
            evs.append(key(rng.choice(_POOL)))
        else:
            evs.append(rng.choice([pygame.event.Event(pygame.KEYUP, key=rng.choice(_POOL), mod=0),
                                   pygame.event.Event(pygame.MOUSEBUTTONDOWN, pos=(9, 9), button=1),
                                   pygame.event.Event(pygame.MOUSEMOTION, pos=(5, 5), rel=(1, 1), buttons=(0, 0, 0)),
                                   pygame.event.Event(pygame.KEYDOWN, key=rng.randint(0, 1 << 20), mod=0, unicode="")]))
    return evs


def sweep_gen():
    """Systematic probe used once a stall is suspected: frame A presses one key, frame B backs out (Backspace, X, Esc).
    Back-out is a separate frame so the key's effect (pushed scene, opened picker) is seen by the detector first."""
    while True:
        for i, k in enumerate(sorted(FUZZ_KEYS)):
            yield [key(k)], DIRS[i % len(DIRS)]
            yield [key(c) for c in BACKOUT], DIRS[i % len(DIRS)]


def drive(rig, rng, label, frames, dt=0.1, rate=0.3, move=False, text=False, post=None, scripted=()):
    """Fuzz the current game for `frames` frames (+ drain a stalled scene). `scripted` = (frame, key) presses used only to
    *reach* a state."""
    g = rig.g
    w = Watch(g, f"seed={rig.seed} {label}")
    script = dict(scripted)
    sweep = None
    i, drained = -1, 0.0
    while True:
        i += 1
        if i >= frames:
            if w.still < SWEEP_AFTER_S or drained >= 4 * STALL_S:
                break
            drained += dt
        if not g.running:
            rig.quits += 1
            g.running = True
            g.reset(title_mod.TitleScene(g))
            w.last = None
        if not g.stack:
            raise FuzzCrash(f"seed={rig.seed} {label} frame={i}: scene stack emptied while the game was running")
        if w.need_sweep:
            sweep = sweep or sweep_gen()
            evs, hold = next(sweep)
            if move:
                FORCED["dir"] = hold
        else:
            sweep = None
            evs = [key(script[i])] if i in script else rand_events(rng, rate, text)
            if move and rng.random() < 0.08:
                FORCED["dir"] = rng.choice(DIRS)
        try:
            g.step(dt, evs)
            if post:
                post(dt)
            mark(rig)
        except Exception as e:  # noqa: BLE001
            raise FuzzCrash(f"seed={rig.seed} {label} frame={i} stack={[type(x).__name__ for x in g.stack]}: "
                            f"{type(e).__name__}: {e}") from e
        rig.frames += 1
        w.observe(dt, {e.key for e in evs if e.type == pygame.KEYDOWN}, bool(move and FORCED["dir"]))
    FORCED["dir"] = None


def sc_title_entries(rig, rng):
    """Every title entry (New Story, Continue, Host Co-op, Join, PvP Arena, Quit) pressed, then fuzzed."""
    g = rig.g
    ensure_saves(rig, rng)
    for i in range(6):
        g.reset(title_mod.TitleScene(g))
        g.scene.menu.index = i
        drive(rig, rng, f"title[{i}]", 70, dt=MENU_DT, move=True, text=True, scripted=[(0, pygame.K_z)])
    g.reset(title_mod.TitleScene(g))
    drive(rig, rng, "title-walk", 120, dt=MENU_DT, move=True, text=True)


def sc_prologue(rig, rng):
    rig.g.state = GameState()
    rig.g.reset(title_mod.PrologueScene(rig.g))
    drive(rig, rng, "prologue", 80, dt=MENU_DT)


def stand_facing(sc, e):
    """Put the hero on a free tile beside entity e, facing it (so one confirm press talks / opens / saves)."""
    sim = sc.sim
    me = sim.player(0)
    for dx, dy in ((0, 1), (0, -1), (1, 0), (-1, 0)):
        tx, ty = e["x"] + dx, e["y"] + dy
        if 0 <= tx < sim.w and 0 <= ty < sim.h and not sim.tile_solid(tx, ty) and not sim.warp_at(tx, ty):
            me.x, me.y = tx * T + 8, ty * T + 10
            me.fx, me.fy = -dx, -dy
            me.dir = {(0, -1): "up", (0, 1): "down", (-1, 0): "left", (1, 0): "right"}[(-dx, -dy)]
            return True
    return False


def sc_field(rig, rng):
    """Field play on random maps: one run with the world map overlay open, one standing at an entity (Z runs its script)."""
    sc = play_scene(rig, rng)
    sc.show_map = True
    drive(rig, rng, f"field-map[{sc.map['id']}]", 320, dt=0.05, rate=0.4, move=True)
    for _ in range(8):
        sc = play_scene(rig, rng)
        usable = [e for e in sc.sim.statics if e["type"] in ("chest", "save") or
                  (e["type"] in ("npc", "sign", "door", "pickup", "barrier") and sc.talk_script(e))]
        if usable and stand_facing(sc, rng.choice(usable)):
            break
    drive(rig, rng, f"field-talk[{sc.map['id']}]", 320, dt=0.05, rate=0.4, move=True, scripted=[(0, pygame.K_z)])


def sc_combat(rig, rng):
    for mid in rng.sample(SPAWN_MAPS, 2):
        play_scene(rig, rng, mid=mid, level=rng.randint(4, 30))
        drive(rig, rng, f"combat[{mid}]", 400, dt=0.05, rate=0.5, move=True)


def sc_boss(rig, rng):
    mid, bid, lvl, _ = rng.choice(BOSS_PLAN)
    st_pos = next(e for e in world_data.get_map(mid)["entities"] if e["id"] == bid)
    rig.g.state = rich_state(rng, mid, (st_pos["x"], st_pos["y"] + 4), level=lvl, party_n=3)
    rig.g.reset(play_mod.PlayScene(rig.g))
    FORCED["dir"] = (0, -1)
    for _ in range(40):
        rig.g.step(0.05, [key(Z)] if rig.g.scene is not None and not isinstance(rig.g.scene, play_mod.PlayScene) else [])
    drive(rig, rng, f"boss[{bid}]", 320, dt=0.05, rate=0.5, move=True)


def sc_pause_menu(rig, rng):
    g = rig.g
    for idx in range(9):
        play_scene(rig, rng, mid=rng.choice(["brinehollow", "thornwood", "saltmere", "home"]), level=rng.randint(3, 30), party_n=3)
        p = g.scene
        g.push(menu_mod.MenuScene(g, p))
        g.scene.main.index = idx
        drive(rig, rng, f"pause[{idx}]", 64, dt=MENU_DT, text=True, scripted=[(0, pygame.K_z)])
    play_scene(rig, rng, level=15, party_n=3)
    g.push(menu_mod.MenuScene(g, g.scene))
    drive(rig, rng, "pause-walk", 70, dt=MENU_DT)


def sc_spellcraft(rig, rng):
    sc = play_scene(rig, rng, party_n=3)
    rig.g.push(SpellcraftScene(rig.g, list(rig.g.state.party), on_save=sc.on_local_spells))
    drive(rig, rng, "spellcraft", 70, dt=MENU_DT, scripted=[(0, pygame.K_z)])


def sc_shop(rig, rng):
    for sid in rng.sample(sorted(db.SHOPS), 2):
        play_scene(rig, rng, party_n=3)
        rig.g.push(shop_mod.ShopScene(rig.g, sid))
        drive(rig, rng, f"shop[{sid}]", 70, dt=MENU_DT, scripted=[(0, pygame.K_z), (1, pygame.K_z)])


def sc_saveload(rig, rng):
    ensure_saves(rig, rng)
    for mode in ("save", "load"):
        play_scene(rig, rng)
        rig.g.push(shop_mod.SaveLoadScene(rig.g, mode))
        drive(rig, rng, f"saveload[{mode}]", 70, dt=MENU_DT)


def sc_dialogue(rig, rng):
    play_scene(rig, rng)
    g = rig.g
    g.push(Toast(g, "Quest updated: fuzz", 2.0))
    g.push(DialogueScene(g, "Fuzzer", "A long line of text that wraps over several pages. " * 9))
    g.push(ChoiceScene(g, "Pick one?", ["Alpha", "Beta", "Gamma"], who="Fuzzer"))
    drive(rig, rng, "dialogue", 70, dt=MENU_DT)


def sc_gameover_ending(rig, rng):
    g = rig.g
    ensure_saves(rig, rng)
    g.state = rich_state(rng, "brinehollow", (14, 13), level=20)
    g.reset(title_mod.GameOverScene(g))
    drive(rig, rng, "gameover", 70, dt=MENU_DT)
    g.state = rich_state(rng, "sunken_keep", (20, 3), level=30)
    g.reset(title_mod.EndingScene(g))
    drive(rig, rng, "ending", 150, dt=0.5, rate=0.15)


def sc_arena(rig, rng):
    g = rig.g
    for row in (1, 2, 3, 4, 5):
        g.reset(netplay.ArenaSetupScene(g))
        g.scene.cls = rng.randint(0, 2)
        g.scene.row = row
        drive(rig, rng, f"arena-setup[{row}]", 100, dt=0.05, move=True, text=True, scripted=[(0, pygame.K_z)])


def sc_join_refused(rig, rng):
    g = rig.g
    import socket
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    netplay.save_join_cfg(f"127.0.0.1:{port}", "Fuzz", "cleric")
    g.reset(netplay.JoinScene(g))
    g.scene.row = 3
    drive(rig, rng, "join-refused", 70, dt=MENU_DT, text=True, scripted=[(0, pygame.K_z)])
    netplay.save_join_cfg("127.0.0.1:1", "Fuzz", "mage")
    g.reset(netplay.JoinScene(g))
    g.scene.row = 0
    drive(rig, rng, "join-edit", 70, dt=MENU_DT, text=True, scripted=[(0, pygame.K_z)])


def sc_join_live(rig, rng):
    """A real host PlayScene on an ephemeral loopback port (stepped by hand beside the game) and a ClientScene."""
    g = rig.g
    host = net.Host(port=0)
    g.state = rich_state(rng, "brinehollow", (15, 10), level=8, party_n=2)
    hostp = play_mod.PlayScene(g, host=host)
    netplay.save_join_cfg(f"127.0.0.1:{host.port}", "Fuzz", rng.choice(["warrior", "mage", "cleric"]))
    g.reset(netplay.JoinScene(g))
    g.scene.row = 3

    def host_step(dt):
        hostp.update(dt)
        if hostp.net_clients:
            rig.visited.add("PlayScene.host")
        time.sleep(0.002)

    drive(rig, rng, "client-live", 200, dt=0.05, rate=0.4, move=True, text=True, post=host_step,
          scripted=[(0, pygame.K_z), (120, pygame.K_ESCAPE), (121, pygame.K_UP), (122, pygame.K_z)])
    host.close()


SCENARIOS = [sc_title_entries, sc_prologue, sc_field, sc_combat, sc_boss, sc_pause_menu, sc_spellcraft, sc_shop,
             sc_saveload, sc_dialogue, sc_gameover_ending, sc_arena, sc_join_refused, sc_join_live]


def hero_tile(a):
    return int(a.x // T), int((a.y - 2) // T)


def bfs(sim, start, goal, avoid=()):
    """4-neighbour BFS over tiles the sim reports walkable (statics included). goal(tx, ty) -> bool."""
    seen = {start: None}
    q = deque([start])
    while q:
        cur = q.popleft()
        if goal(*cur):
            path = []
            while cur is not None:
                path.append(cur)
                cur = seen[cur]
            return path[::-1]
        for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            n = (cur[0] + dx, cur[1] + dy)
            if n in seen or n in avoid or (sim.tile_solid(*n) and not goal(*n)):
                continue
            seen[n] = cur
            q.append(n)
    return None


def warp_tiles(sim, to=None):
    """Tiles of the map's warp entities (optionally only those leading to region `to`) - read from map data."""
    return {(e["x"], e["y"]) for e in sim.statics if e["type"] == "warp" and (to is None or e["to"] == to)}


def flood(sim, start):
    """Every tile reachable on foot from `start` (same walkability the sim uses for movement)."""
    seen, q = {start}, deque([start])
    while q:
        cx, cy = q.popleft()
        for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            n = (cx + dx, cy + dy)
            if n not in seen and not sim.tile_solid(*n):
                seen.add(n)
                q.append(n)
    return seen


class Bot:
    """Plays through real inputs only: held direction (FORCED, the test stand-in for held keys) + KEYDOWN Z/1/Q."""

    def __init__(self):
        self.path, self.path_age, self.goal_key = [], 99, None
        self.cast_t, self.tries, self.tried = 0.0, {}, set()

    def steer(self, me, sim, goals):
        """Walk the BFS path to any goal tile. True = arrived, False = walking, None = unreachable."""
        st = hero_tile(me)
        gk = (tuple(sorted(goals)), sim.map["id"])
        if gk != self.goal_key or self.path_age > 12:
            self.goal_key, self.path_age = gk, 0
            gs = set(goals)
            warps = {(e["x"], e["y"]) for e in sim.statics if e["type"] == "warp"} - gs
            self.path = bfs(sim, st, lambda x, y: (x, y) in gs, warps) or []
        self.path_age += 1
        if not self.path:
            return None
        while len(self.path) > 1 and self.path[0] == st:
            self.path.pop(0)
        if len(self.path) == 1 and self.path[0] == st:
            return True
        nx, ny = self.path[0] if self.path[0] != st else self.path[1]
        cx, cy = st[0] * T + 8, st[1] * T + 10
        if nx != st[0]:
            off = cy - me.y
            FORCED["dir"] = (0, 1 if off > 0 else -1) if abs(off) > 2 else (1 if nx > st[0] else -1, 0)
        else:
            off = cx - me.x
            FORCED["dir"] = (1 if off > 0 else -1, 0) if abs(off) > 2 else (0, 1 if ny > st[1] else -1)
        return False

    def interact(self, me, sim, e):
        """Walk beside entity e, face it, press Z. None = cannot reach it."""
        adj = {(e["x"] + dx, e["y"] + dy) for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1))
               if not sim.tile_solid(e["x"] + dx, e["y"] + dy)}
        r = self.steer(me, sim, adj)
        if r is None:
            return None
        if not r:
            return []
        n = self.tries[e["id"]] = self.tries.get(e["id"], 0) + 1
        FORCED["dir"] = (e["x"] * T + 8 - me.x, e["y"] * T + 8 - me.y)
        return [key(Z)] if n % 6 == 4 else []

    def unblock(self, me, sim, st):
        """Goal unreachable: loot the nearest unopened chest, else try the nearest barrier (gate). None = nothing left."""
        cands = [e for e in sim.statics if (e["type"] == "chest" and e["id"] not in st.opened and self.tries.get(e["id"], 0) < 40)
                 or (e["type"] == "barrier" and e["id"] not in self.tried)]
        cands.sort(key=lambda e: (e["type"] != "chest", abs(e["x"] * T - me.x) + abs(e["y"] * T - me.y)))
        for e in cands:
            evs = self.interact(me, sim, e)
            if evs is None:
                continue
            if e["type"] == "barrier" and self.tries.get(e["id"], 0) > 18:
                self.tried.add(e["id"])
            return evs
        return None

    def fight(self, me, sim, foes, dt):
        """Key events for this frame, or None when no foe is reachable on foot."""
        evs = []
        for f in sorted(foes, key=lambda e: math.hypot(e.x - me.x, e.y - me.y)):
            dx, dy = f.x - me.x, f.y - me.y
            d = math.hypot(dx, dy) or 1
            if d > 36:
                if self.steer(me, sim, {(int(f.x // T), int((f.y - 2) // T))}) is None:
                    continue
            else:
                FORCED["dir"] = (dx / d, dy / d)
                self.path_age = 99
            if d < 30:
                evs.append(key(Z))
            self.cast_t += dt
            if self.cast_t > 0.8 and d < 170:
                self.cast_t = 0
                evs.append(key(pygame.K_1))
            if me.hp < me.max_hp * 0.4:
                evs.append(key(pygame.K_q))
            return evs
        return None


def run_bot(rig, bot, plan, limit_s, label, dt=1 / 30):
    """Step the game under `plan` until it returns DONE / the party falls / time runs out. Returns (outcome, game_s)."""
    g = rig.g
    w = Watch(g, label, world=True)
    g.render = lambda: None
    t = 0.0
    while t < limit_s:
        evs, held = [], False
        sc = g.scene
        if g.busy:
            pass
        elif not isinstance(sc, play_mod.PlayScene):
            cn = type(sc).__name__
            if cn == "GameOverScene":
                FORCED["dir"] = None
                return "gameover", t
            evs = [key(X if cn in ("ShopScene", "SaveLoadScene", "MenuScene") else Z)]
            FORCED["dir"] = (0, 0)
        else:
            me = sc.sim.player(0)
            if not me or not me.alive:
                FORCED["dir"] = (0, 0)
            else:
                res = plan(sc, me, bot)
                if res == "done":
                    FORCED["dir"] = None
                    return "cleared", t
                if res is None:
                    FORCED["dir"] = None
                    return "no path", t
                evs = res
                held = bool(FORCED["dir"] and any(FORCED["dir"]))
        try:
            g.step(dt, evs)
        except Exception as e:  # noqa: BLE001
            raise FuzzCrash(f"{label} t={t:.1f}: {type(e).__name__}: {e}") from e
        t += dt
        rig.frames += 1
        w.observe(dt, {e.key for e in evs}, held)
        w.tried = set(FUZZ_KEYS)
    FORCED["dir"] = None
    return "timeout", t


def bot_clear_boss(rig, seed, idx):
    g = rig.g
    mid, bid, lvl, party = BOSS_PLAN[idx]
    random.seed(seed)
    arrival = next((e["tx"], e["ty"]) for src in MAPS for e in world_data.get_map(src)["entities"]
                   if e["type"] == "warp" and e["to"] == mid)
    st = GameState()
    st.party = [Character(h, lvl) for h in party]
    st.map_id, st.pos = mid, arrival
    st.add_item("hi_potion", 12)
    for m in st.party:
        m.equip = dict(GEAR[m.cls])
        m.full_restore()
    g.state = st
    g.reset(play_mod.PlayScene(g))
    bot = Bot()

    def plan(sc, me, b):
        sim = sc.sim
        if f"boss_{bid}" in st.flags:
            return "done"
        foes = [e for e in sim.enemies() if e.alive and math.hypot(e.x - me.x, e.y - me.y) < 110]
        evs = b.fight(me, sim, foes, 1 / 30) if foes else None
        if evs is not None:
            return evs
        bt = next(e for e in sim.statics_all() if e["id"] == bid)
        r = b.steer(me, sim, {(bt["x"] + dx, bt["y"] + dy) for dx, dy in ((0, 1), (0, -1), (1, 0), (-1, 0))})
        if r is None:
            return b.unblock(me, sim, st)
        return []

    outcome, t = run_bot(rig, bot, plan, 240.0, f"seed={seed} bot[{bid}]")
    return {"boss": bid, "level": st.party[0].level, "outcome": outcome, "game_s": round(t, 1)}


def bot_journey(rig, seed):
    """New game from the title screen (real keys) -> talk to the elder -> walk the north road into Thornwood."""
    g = rig.g
    random.seed(seed)
    ensure = rich_state(random.Random(seed), "home", (2, 3))
    save_game(ensure, 1)
    g.reset(title_mod.TitleScene(g))
    for _ in range(3):
        g.step(1 / 30, [])
    for _ in range(6):
        if g.scene.menu.index == 0:
            break
        g.step(1 / 30, [key(pygame.K_UP)])
    assert g.scene.menu.index == 0, "could not move the title cursor to New Story with Up"
    for k in (Z, X):
        g.step(1 / 30, [key(k)])
        for _ in range(60):
            g.step(1 / 30, [])
    assert isinstance(g.scene, play_mod.PlayScene), g.scene
    st = g.state
    bot = Bot()
    rng = random.Random(seed)
    detours = {}

    def plan(sc, me, b):
        sim = sc.sim
        mid = sc.map["id"]
        if mid == "thornwood" and "met_elder" in st.flags:
            return "done"
        if mid not in detours:
            warps = {(e["x"], e["y"]) for e in sim.statics if e["type"] == "warp"}
            far = sorted(t for t in flood(sim, hero_tile(me)) if t not in warps
                         and abs(t[0] - hero_tile(me)[0]) + abs(t[1] - hero_tile(me)[1]) >= 6)
            detours[mid] = rng.sample(far, min(2, len(far)))
        if detours[mid]:
            r = b.steer(me, sim, {detours[mid][0]})
            if r is not False:
                detours[mid].pop(0)
            return []
        if mid == "home":
            return [] if b.steer(me, sim, warp_tiles(sim)) is not None else None
        if mid == "brinehollow" and "met_elder" not in st.flags:
            el = next(e for e in sim.statics if e["id"] == "elder")
            return b.interact(me, sim, el)
        if mid == "brinehollow":
            return [] if b.steer(me, sim, warp_tiles(sim, to="thornwood")) is not None else None
        return None

    outcome, t = run_bot(rig, bot, plan, 120.0, f"seed={seed} journey")
    return {"outcome": outcome, "game_s": round(t, 1), "met_elder": "met_elder" in st.flags,
            "detours": {m: len(v) for m, v in detours.items()}}


RESULTS = {}


@pytest.mark.parametrize("seed", SEEDS)
def test_fuzz_every_scene(seed):
    """Random-key fuzz across every scene; any exception or soft-lock fails; every REQUIRED scene must be visited."""
    t0 = time.time()
    with Rig(seed) as rig:
        for n, scenario in enumerate(SCENARIOS):
            rig.clean()
            scenario(rig, random.Random(seed * 1000 + n))
        missing = REQUIRED - rig.visited
        assert not missing, f"seed {seed}: fuzz never reached {sorted(missing)}"
        line = (f"FUZZ seed={seed} frames={rig.frames} scenes_visited={len(rig.visited)} "
                f"quits={rig.quits} wall={time.time() - t0:.1f}s")
    RESULTS.setdefault(seed, {})["fuzz"] = line
    print("\n" + line)


@pytest.mark.parametrize("seed", SEEDS)
def test_bot_clears_a_boss(seed):
    """Fresh new game reaches Thornwood on real input, then the bot clears >= 1 boss (boss seed % 4 and (seed+2) % 4)."""
    t0 = time.time()
    with Rig(seed) as rig:
        j = bot_journey(rig, seed)
        assert j["outcome"] == "cleared" and j["met_elder"], f"seed {seed}: journey failed {j}"
        attempts = []
        for idx in ((seed % 4), ((seed + 2) % 4)):
            attempts.append(bot_clear_boss(rig, seed, idx))
        if not any(a["outcome"] == "cleared" for a in attempts):
            attempts.append(bot_clear_boss(rig, seed, 4))
        cleared = [a for a in attempts if a["outcome"] == "cleared"]
        first = attempts[0]
        second = attempts[1]
        line = (f"BOT  seed={seed} journey={j['outcome']}({j['game_s']}s,maps={sorted(j['detours'])}) first_try={first['boss']}:"
                f"{'CLEAR' if first['outcome'] == 'cleared' else 'FAIL-' + first['outcome']}({first['game_s']}s,L{first['level']}) "
                f"second={second['boss']}:{'CLEAR' if second['outcome'] == 'cleared' else 'FAIL-' + second['outcome']}"
                f"({second['game_s']}s,L{second['level']}) cleared_any={bool(cleared)} "
                f"wall={time.time() - t0:.1f}s")
    RESULTS.setdefault(seed, {})["bot"] = {"first_clear": first["outcome"] == "cleared", "any": bool(cleared),
                                           "both": [a["outcome"] == "cleared" for a in attempts[:2]]}
    print("\n" + line)
    assert cleared, f"seed {seed}: bot cleared no boss: {attempts}"


def test_zz_summary():
    """Last test: enforce >=90% boss-fight clear floor over seeds 10-19 (within 10 points of 0-9's 100%)."""
    done = {s: r["bot"] for s, r in RESULTS.items() if "bot" in r}
    if len(done) < len(SEEDS):
        pytest.skip("per-seed bot tests not all run in this session")
    fights = [c for r in done.values() for c in r["both"]]
    rate = sum(fights) / len(fights)
    print(f"\nBOT SUMMARY seeds {SEEDS[0]}-{SEEDS[-1]}: boss fights cleared {sum(fights)}/{len(fights)} "
          f"({100 * rate:.0f}%) over {len(done)} seeds; seeds with >=1 boss cleared "
          f"{sum(r['any'] for r in done.values())}/{len(done)}")
    assert rate >= 0.90, f"boss clear rate {sum(fights)}/{len(fights)} ({rate:.0%}) below 90% floor"
    assert all(r["any"] for r in done.values()), "not every seed cleared at least one boss"


def _dialogue_rig(rig, rng):
    play_scene(rig, rng)
    rig.g.push(DialogueScene(rig.g, "Fuzzer", "stuck?"))


def test_guard_softlock_detector_fires_on_a_stall(monkeypatch):
    monkeypatch.setattr(DialogueScene, "handle_event", lambda self, ev: None)
    rng = random.Random(1)
    with Rig(99) as rig:
        _dialogue_rig(rig, rng)
        with pytest.raises(SoftLock):
            drive(rig, rng, "guard-stall", 200, dt=MENU_DT)


def test_guard_softlock_detector_quiet_on_healthy_scene():
    rng = random.Random(1)
    with Rig(99) as rig:
        _dialogue_rig(rig, rng)
        drive(rig, rng, "guard-control", 200, dt=MENU_DT)


def test_guard_crash_catcher_fires_on_exception(monkeypatch):
    def boom(self, ev):
        raise RuntimeError("injected")
    monkeypatch.setattr(menu_mod.MenuScene, "handle_event", boom)
    rng = random.Random(2)
    with Rig(99) as rig:
        sc = play_scene(rig, rng)
        rig.g.push(menu_mod.MenuScene(rig.g, sc))
        with pytest.raises(FuzzCrash, match="injected"):
            drive(rig, rng, "guard-crash", 50, dt=MENU_DT, rate=1.0)


def test_guard_bot_crash_catcher_fires_on_exception(monkeypatch):
    def boom(self, dt):
        raise RuntimeError("bot-injected")
    monkeypatch.setattr(play_mod.PlayScene, "update", boom)
    rng = random.Random(4)
    with Rig(99) as rig:
        play_scene(rig, rng)
        with pytest.raises(FuzzCrash, match="guard-bot-crash.*bot-injected"):
            run_bot(rig, Bot(), lambda sc, me, b: [key(Z)], 2.0, "guard-bot-crash")


def test_guard_stall_detector_needs_every_key_tried():
    """The stall only counts after a full key sweep, so a menu that merely ignores *some* keys is not flagged."""
    rng = random.Random(3)
    with Rig(99) as rig:
        _dialogue_rig(rig, rng)
        w = Watch(rig.g, "sweep-check")
        for _ in range(200):
            w.observe(0.1, {pygame.K_z}, False)
        assert w.still > STALL_S and w.frames_in >= MIN_INPUT_FRAMES
        with pytest.raises(SoftLock):
            w.observe(0.1, set(FUZZ_KEYS), False)


DEAD_SCENES = [
    (title_mod.TitleScene, sc_title_entries), (title_mod.PrologueScene, sc_prologue),
    (title_mod.GameOverScene, sc_gameover_ending), (title_mod.EndingScene, sc_gameover_ending),
    (play_mod.PlayScene, sc_field), (menu_mod.MenuScene, sc_pause_menu), (menu_mod.ItemsPanel, sc_pause_menu),
    (menu_mod.EquipPanel, sc_pause_menu), (menu_mod.StatusPanel, sc_pause_menu), (menu_mod.QuestPanel, sc_pause_menu),
    (menu_mod.BestiaryPanel, sc_pause_menu), (menu_mod.OptionsPanel, sc_pause_menu),
    (SpellcraftScene, sc_spellcraft), (shop_mod.ShopScene, sc_shop), (shop_mod.SaveLoadScene, sc_saveload),
    (ChoiceScene, sc_dialogue), (netplay.JoinScene, sc_join_refused), (netplay.ArenaSetupScene, sc_arena),
    (netplay.ClientScene, sc_join_live), (netplay.ClientMenu, sc_join_live),
]


@pytest.mark.parametrize("cls,scenario", DEAD_SCENES, ids=[c.__name__ for c, _ in DEAD_SCENES])
def test_guard_softlock_detector_fires_for_every_scene_family(monkeypatch, cls, scenario):
    """Make ONE scene class ignore all input (a real soft-lock: no way out); the real fuzz scenario must flag it."""
    monkeypatch.setattr(cls, "handle_event", lambda self, ev: None)
    with Rig(10) as rig:
        with pytest.raises(SoftLock):
            scenario(rig, random.Random(10_000 + len(cls.__name__)))


def test_key_set_covers_every_key_bound_in_rpg():
    names = set()
    for root, _d, files in os.walk(os.path.join(ROOT, "rpg")):
        for f in files:
            if f.endswith(".py"):
                with open(os.path.join(root, f), encoding="utf-8") as fh:
                    names |= set(re.findall(r"\bK_[A-Za-z0-9_]+", fh.read()))
    assert names, "scan found no key names - regex/path broken"
    missing = sorted(n for n in names if getattr(pygame, n) not in FUZZ_KEYS)
    assert not missing, f"rpg/ binds keys the fuzz never presses: {missing}"
    assert {getattr(pygame, n) for n in names} <= BOUND_KEYS, "a bound key is only in JUNK_KEYS"
