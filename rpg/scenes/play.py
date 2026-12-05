"""Real-time play scene (single player, co-op host, PvP arena host) and the story script interpreter."""
import copy
import math
import random

import pygame

from .. import db, net as netmod, settings as S, spells as SP, ui
from ..action import Inp, Sim, T
from ..engine import Scene, FORCED
from ..view import View
from ..world_data import get_map
from .common import DialogueScene, ChoiceScene, Toast, Wait

ATTACK_KEYS = (pygame.K_z, pygame.K_j, pygame.K_SPACE, pygame.K_RETURN, pygame.K_KP_ENTER)
CAST_KEYS = (pygame.K_x, pygame.K_k)
SLOT_KEYS = {pygame.K_1: 0, pygame.K_2: 1, pygame.K_3: 2, pygame.K_4: 3}
MENU_KEYS = (pygame.K_ESCAPE, pygame.K_c)
ITEM_QUEST_HOOKS = {"lost_locket": ("locket", 0, 1), "moonpetal": ("moonpetal", 0, 1),
                    "treasure_map": ("treasure", -1, 0)}
DIRV = {"up": (0, -1), "down": (0, 1), "left": (-1, 0), "right": (1, 0)}
HOST_ONLY_OPS = frozenset(("battle", "warp", "save", "ending"))
SELLABLE_TYPES = ("consumable", "weapon", "armor", "acc")
EQUIP_SLOTS = ("weapon", "armor", "acc")
PROMPT_VERBS = {"npc": "Talk", "chest": "Open", "save": "Rest", "sign": "Read", "door": "Enter",
                "barrier": "Look", "pickup": "Take", "boss": "Face"}


def _strict_int(v):
    return isinstance(v, int) and not isinstance(v, bool)


def _script_shops(script):
    """Return shop ids referenced anywhere inside a script."""
    out = []
    for cmd in script or ():
        if not cmd:
            continue
        op = cmd[0]
        if op == "shop" and len(cmd) > 1 and cmd[1] in db.SHOPS:
            out.append(cmd[1])
        elif op == "choice" and len(cmd) > 2:
            for opt in cmd[2]:
                if len(opt) > 1:
                    out.extend(_script_shops(opt[1]))
        elif op == "if" and len(cmd) > 2:
            out.extend(_script_shops(cmd[2]))
            if len(cmd) > 3:
                out.extend(_script_shops(cmd[3]))
    return out


def _script_has_host_op(script):
    """Return True if a script contains any op that must run on the host."""
    for cmd in script or ():
        if not cmd:
            continue
        op = cmd[0]
        if op in HOST_ONLY_OPS:
            return True
        if op == "choice" and len(cmd) > 2:
            for opt in cmd[2]:
                if len(opt) > 1 and _script_has_host_op(opt[1]):
                    return True
        elif op == "if" and len(cmd) > 2:
            if _script_has_host_op(cmd[2]):
                return True
            if len(cmd) > 3 and _script_has_host_op(cmd[3]):
                return True
    return False


def read_move():
    if FORCED["dir"] is not None:
        return FORCED["dir"]
    keys = pygame.key.get_pressed()
    mx = (keys[pygame.K_RIGHT] or keys[pygame.K_d]) - (keys[pygame.K_LEFT] or keys[pygame.K_a])
    my = (keys[pygame.K_DOWN] or keys[pygame.K_s]) - (keys[pygame.K_UP] or keys[pygame.K_w])
    return mx, my


class Until:
    """Yielded by scripts to keep playing until a condition holds (used for real-time boss fights)."""

    def __init__(self, cond):
        self.cond = cond


class ScriptRunner:
    def __init__(self, scene, script, source=None):
        self.scene = scene
        self.game = scene.game
        self.state = scene.game.state
        self.source = source
        self.gen = self.run(script)
        self.waiting = None

    def step(self):
        if self.waiting is not None:
            if not self.waiting.cond():
                return "wait"
            self.waiting = None
        try:
            r = next(self.gen)
        except StopIteration:
            return None
        if isinstance(r, Until):
            self.waiting = r
            return "wait"
        return r

    def run(self, script):
        st = self.state
        g = self.game
        sc = self.scene
        for cmd in script:
            op = cmd[0]
            if op == "say":
                sc.net_say(cmd[1], cmd[2])
                yield DialogueScene(g, cmd[1], cmd[2])
            elif op == "choice":
                ch = ChoiceScene(g, cmd[1], [o[0] for o in cmd[2]])
                yield ch
                yield from self.run(cmd[2][ch.result][1])
            elif op == "if":
                branch = cmd[2] if st.check(cmd[1]) else (cmd[3] if len(cmd) > 3 else [])
                yield from self.run(branch)
            elif op == "flag":
                st.flags.add(cmd[1])
                sc.refresh_statics()
            elif op == "unflag":
                st.flags.discard(cmd[1])
                sc.refresh_statics()
            elif op == "give":
                item, n = cmd[1], cmd[2]
                st.add_item(item, n)
                g.audio.sfx("chest")
                name = db.ITEMS[item]["name"]
                msg = f"Obtained {name}" + (f" x{n}!" if n > 1 else "!")
                if db.ITEMS[item]["type"] == "rune":
                    msg += " New spellcraft option unlocked."
                sc.net_say(None, msg)
                yield DialogueScene(g, None, msg)
                hook = ITEM_QUEST_HOOKS.get(item)
                if hook and st.quest_stage(hook[0]) == hook[1]:
                    st.set_quest(hook[0], hook[2])
                    yield Toast(g, f"{'New quest' if hook[1] < 0 else 'Quest updated'}: {db.QUESTS[hook[0]]['name']}", 1.8)
                sc.refresh_statics()
            elif op == "take":
                st.remove_item(cmd[1], cmd[2])
            elif op == "gold":
                st.gold += cmd[1]
                g.audio.sfx("buy")
                yield DialogueScene(g, None, f"Received {cmd[1]} gold.")
            elif op == "quest":
                qid, stage = cmd[1], cmd[2]
                old = st.quest_stage(qid)
                st.set_quest(qid, stage)
                if stage != old and qid in db.QUESTS:
                    q = db.QUESTS[qid]
                    label = "Quest complete" if stage == max(q["stages"]) else ("New quest" if old < 0 else "Quest updated")
                    yield Toast(g, f"{label}: {q['name']}", 1.8)
                sc.refresh_statics()
            elif op == "heal":
                sc.heal_all_heroes()
            elif op == "inn":
                price, who = cmd[1], cmd[2]
                ch = ChoiceScene(g, f"Welcome, travelers! A warm bed is {price} gold per night. Stay?",
                                 ["Stay", "Leave"], who=who)
                yield ch
                if ch.result == 0:
                    if st.gold >= price:
                        st.gold -= price
                        sc.heal_all_heroes()
                        g.audio.jingle("fanfare")
                        sc.flash = 1.0
                        yield Wait(g, 1.6)
                        g.audio.music(sc.map["music"])
                        yield DialogueScene(g, who, "Good morning! Your party is fully rested.")
                    else:
                        yield DialogueScene(g, who, "Sorry, you can't afford it.")
            elif op == "shop":
                from .shop import ShopScene
                yield ShopScene(g, cmd[1])
            elif op == "recruit":
                c = st.recruit(cmd[1])
                if c:
                    sc.add_companion(c)
            elif op == "battle":
                group = cmd[1]
                enemies = group if isinstance(group, list) else db.BOSS_GROUPS[group]
                boss = cmd[2] if len(cmd) > 2 else False
                music = cmd[4] if len(cmd) > 4 else ("boss" if boss else "battle")
                if self.source is not None and self.source.get("type") in ("boss", "npc"):
                    sc.sim.hidden.add(self.source["id"])
                    cx = self.source["x"] * T + 8
                    cy = self.source["y"] * T + 12
                else:
                    p = sc.local_hero()
                    cx, cy = p.x + p.fx * 40, p.y + p.fy * 40
                g.audio.music(music)
                ids = set(sc.sim.spawn_group(enemies, cx, cy))
                sc.combat_music = True
                yield Until(lambda: sc.sim.game_over or not any(a.id in ids for a in sc.sim.actors))
                sc.combat_music = False
                if sc.sim.game_over:
                    return
                if self.source is not None and self.source.get("type") in ("boss", "npc"):
                    sc.sim.hidden.discard(self.source["id"])
                g.audio.jingle("victory")
                yield Wait(g, 1.2)
                g.audio.music(sc.map["music"])
            elif op == "sfx":
                g.audio.sfx(cmd[1])
            elif op == "music":
                g.audio.music(cmd[1])
            elif op == "save":
                from .shop import SaveLoadScene
                sc.sync_state_pos()
                sc.store_guests()
                yield SaveLoadScene(g, "save")
            elif op == "warp":
                sc.group_warp(cmd[1], cmd[2], cmd[3])
                yield Wait(g, 0.6)
            elif op == "shake":
                g.audio.sfx("quake")
                sc.shake = 1.2
                yield Wait(g, 1.2)
            elif op == "wait":
                yield Wait(g, cmd[1])
            elif op == "ending":
                from .title import EndingScene
                sc.end_net("The heroes saved the realm! Thanks for playing.")
                g.fade_to(lambda: g.reset(EndingScene(g)), 1.0)
                yield Wait(g, 3.0)
                return


class RemoteScriptRunner:
    """Runs a non-battle, non-warp script interactively for one connected network client."""

    def __init__(self, scene, cid, script, source=None):
        self.scene = scene
        self.cid = cid
        self.game = scene.game
        self.state = scene.game.state
        self.source = source
        self.waiting = None
        self.choice_result = 0
        self.done = False
        self.gen = self.run(script)

    def _dlg(self, who, text):
        mid = self.scene.next_dlg_id()
        self.waiting = ("dlg", mid)
        if self.scene.net:
            self.scene.net.send(self.cid, {"t": "dlg", "id": mid, "who": who, "text": text})
        yield ("dlg", mid)

    def _choice(self, prompt, options, who=None):
        mid = self.scene.next_dlg_id()
        opts = list(options)
        self.waiting = ("choice", mid, len(opts))
        if self.scene.net:
            self.scene.net.send(self.cid, {"t": "choice", "id": mid, "who": who, "prompt": prompt, "options": opts})
        yield ("choice", mid)
        return self.choice_result

    def step(self):
        if self.done or self.waiting is not None:
            return not self.done
        try:
            next(self.gen)
        except StopIteration:
            self.done = True
            return False
        return True

    def on_dlg_next(self, mid):
        if self.waiting and self.waiting[0] == "dlg" and _strict_int(mid) and self.waiting[1] == mid:
            self.waiting = None
            self.step()

    def on_choice_pick(self, mid, index):
        if self.waiting and self.waiting[0] == "choice" and _strict_int(mid) and self.waiting[1] == mid:
            if _strict_int(index) and 0 <= index < self.waiting[2]:
                self.choice_result = index
                self.waiting = None
                self.step()

    def run(self, script):
        st = self.state
        sc = self.scene
        for cmd in script:
            op = cmd[0]
            if op == "say":
                yield from self._dlg(cmd[1], cmd[2])
            elif op == "choice":
                opts = [o[0] for o in cmd[2]]
                if not opts:
                    continue
                idx = yield from self._choice(cmd[1], opts)
                yield from self.run(cmd[2][idx][1])
            elif op == "if":
                branch = cmd[2] if st.check(cmd[1]) else (cmd[3] if len(cmd) > 3 else [])
                yield from self.run(branch)
            elif op == "flag":
                st.flags.add(cmd[1])
                sc.refresh_statics()
            elif op == "unflag":
                st.flags.discard(cmd[1])
                sc.refresh_statics()
            elif op == "give":
                item, n = cmd[1], cmd[2]
                st.add_item(item, n)
                name = db.ITEMS[item]["name"]
                msg = f"Obtained {name}" + (f" x{n}!" if n > 1 else "!")
                if db.ITEMS[item]["type"] == "rune":
                    msg += " New spellcraft option unlocked."
                hook = ITEM_QUEST_HOOKS.get(item)
                if hook and st.quest_stage(hook[0]) == hook[1]:
                    st.set_quest(hook[0], hook[2])
                sc.refresh_statics()
                yield from self._dlg(None, msg)
            elif op == "take":
                st.remove_item(cmd[1], cmd[2])
            elif op == "gold":
                st.gold += cmd[1]
                yield from self._dlg(None, f"Received {cmd[1]} gold.")
            elif op == "quest":
                st.set_quest(cmd[1], cmd[2])
                sc.refresh_statics()
            elif op == "heal":
                sc.heal_all_heroes()
            elif op == "inn":
                price, who = cmd[1], cmd[2]
                idx = yield from self._choice(
                    f"Welcome, travelers! A warm bed is {price} gold per night. Stay?",
                    ["Stay", "Leave"], who=who)
                if idx == 0:
                    if st.gold >= price:
                        st.gold -= price
                        sc.heal_all_heroes()
                        self.game.audio.jingle("fanfare")
                        sc.flash = 1.0
                        yield from self._dlg(who, "Good morning! Your party is fully rested.")
                        self.game.audio.music(sc.map["music"])
                    else:
                        yield from self._dlg(who, "Sorry, you can't afford it.")
            elif op == "shop":
                sc.open_client_shop(self.cid, cmd[1])
            elif op == "recruit":
                c = st.recruit(cmd[1])
                if c:
                    sc.add_companion(c)
                    sc.flags_ver += 1
            elif op == "sfx":
                self.game.audio.sfx(cmd[1])
            elif op == "music":
                self.game.audio.music(cmd[1])
            elif op == "shake":
                self.game.audio.sfx("quake")
                sc.shake = max(sc.shake, 1.2)


class PlayScene(Scene):
    """Host-authoritative real-time scene. mode: 'campaign' or 'arena'."""

    def __init__(self, game, mode="campaign", host=None, bots=0):
        super().__init__(game)
        self.mode = mode
        self.net = host
        self.view = View(game)
        self.sim = Sim(game.state, mode)
        self.runner = None
        self.flash = 0.0
        self.shake = 0.0
        self.banner = None
        self.show_map = False
        self.combat_music = False
        self.net_clients = {}
        self.net_acc = 0.0
        self.pending_events = []
        self.flags_ver = 0
        self.sent_ver = {}
        self.cooldown_trigger = 0.0
        self.boss_lock = set()
        self.end_t = None
        self.remote_runners = {}
        self._dlg_seq = 0
        self.pending_warp = None
        st = game.state
        if mode == "arena":
            self.setup_arena(bots)
        else:
            self.sim.add_hero(st.party[0], pid=0)
            for c in st.party[1:]:
                self.sim.add_hero(c, ai="ally")
            self.load_map(st.map_id, st.pos)

    @property
    def always_update(self):
        return bool(self.net and self.net_clients)

    # ------------------------------------------------------------ setup
    def setup_arena(self, bots):
        from ..state import Character
        st = self.game.state
        for r in SP.ALL_RUNES:
            st.inventory[r] = 1
        me = st.party[0]
        self.prep_arena_char(me)
        self.sim.add_hero(me, pid=0)
        for i in range(bots):
            c = Character(random.choice(["kael", "lyra", "brom"]), 20)
            c.name = ["Bot Vex", "Bot Juno", "Bot Rook"][i % 3]
            self.prep_arena_char(c)
            c.spells = random.choice(BOT_LOADOUTS)[c.cls]
            self.sim.add_hero(c, ai="bot")
        m = get_map("arena")
        self.sim.arena_spawns = m["arena_spawns"]
        self.sim.kill_limit = 10
        self.load_map("arena", m["arena_spawns"][0])
        for i, h in enumerate(self.sim.heroes()):
            tx, ty = m["arena_spawns"][i % len(m["arena_spawns"])]
            h.x, h.y = tx * T + 8, ty * T + 10

    @staticmethod
    def prep_arena_char(c):
        c.level = 20
        c.xp = db.xp_for_level(20)
        gear = {"warrior": ("steel_blade", "scale_armor", "power_ring"),
                "mage": ("crystal_rod", "mystic_robe", "sage_ring"),
                "cleric": ("war_hammer", "scale_armor", "guard_amulet")}[c.cls]
        c.equip = dict(zip(("weapon", "armor", "acc"), gear))
        c.full_restore()

    def visible_statics(self):
        st = self.game.state
        return [e for e in self.map["entities"] if st.check(e.get("show"))]

    def refresh_statics(self):
        self.sim.set_statics(self.visible_statics())
        self.flags_ver += 1

    def load_map(self, mid, pos):
        st = self.game.state
        self.map = get_map(mid)
        st.map_id = mid
        st.pos = tuple(pos)
        self.sim.load_map(self.map, pos, self.visible_statics())
        self.banner = [self.map["name"], 2.5]
        self.game.audio.music(self.map["music"])
        self.runner = None
        self.remote_runners = {}
        self.pending_warp = None
        for info in self.net_clients.values():
            info.pop("shop", None)
        if self.net and self.net_clients:
            self.net.broadcast({"t": "ui_reset"})
        self.boss_lock = set()
        self.cooldown_trigger = 0.6
        self.flags_ver += 1
        lead = self.local_hero()
        if lead:
            d = {"up": (0, -1), "down": (0, 1), "left": (-1, 0), "right": (1, 0)}.get(st.facing, (0, 1))
            lead.fx, lead.fy = d
            lead.dir = st.facing
        if self.mode == "campaign":
            self.store_checkpoint()

    def store_checkpoint(self):
        """Remember the state at region entry so a party wipe can retry from here."""
        self.game.checkpoint = {"state": copy.deepcopy(self.game.state.to_dict()), "name": self.map["name"]}

    def group_warp(self, mid, x, y, facing="down"):
        self.game.audio.sfx("door")
        self.game.state.facing = facing

        def go():
            self.load_map(mid, (x, y))
        self.game.fade_to(go)

    def add_companion(self, char):
        a = self.sim.add_hero(char, ai="ally")
        lead = self.local_hero()
        if lead:
            a.x, a.y = lead.x, lead.y
        free = [cid for cid, info in self.net_clients.items() if info.get("guest")]
        if free:
            self.claim_for_client(free[0], a)

    def local_hero(self):
        return self.sim.player(0)

    def sync_state_pos(self):
        h = self.local_hero()
        if h and self.mode == "campaign":
            self.game.state.pos = (int(h.x // T), int(h.y // T))
            self.game.state.facing = h.dir

    def store_guests(self):
        """Persist connected guest characters into GameState.guests."""
        if self.mode != "campaign":
            return
        st = self.game.state
        for info in self.net_clients.values():
            gc = info.get("guest_char")
            if gc is not None:
                st.guests[info["name"]] = gc.to_dict()

    def heal_all_heroes(self):
        """Restore HP, MP, status and alive state on all party members and connected guests."""
        self.game.state.restore_all()
        for h in self.sim.heroes():
            if h.char:
                h.char.full_restore()
            h.dead = False
            h.respawn_t = 0.0
            h.status.clear()

    def _locked_sources(self):
        out = set()
        if self.runner and self.runner.source and "id" in self.runner.source:
            out.add(self.runner.source["id"])
        for rr in self.remote_runners.values():
            if rr.source and "id" in rr.source:
                out.add(rr.source["id"])
        return out

    def next_dlg_id(self):
        self._dlg_seq += 1
        return self._dlg_seq

    def cid_for_pid(self, pid):
        for cid, info in self.net_clients.items():
            if info["pid"] == pid:
                return cid
        return None

    def shop_near(self, actor):
        """Return the first shop id offered by a visible npc or door within 48 px of actor."""
        if not actor:
            return None
        for ent in self.sim.statics:
            if ent.get("type") not in ("npc", "door"):
                continue
            ex = ent["x"] * T + 8
            ey = ent["y"] * T + 8
            if math.hypot(actor.x - ex, actor.y - ey) <= 48.0:
                for _cond, script in ent.get("talk") or ():
                    shops = _script_shops(script)
                    if shops:
                        return shops[0]
        return None

    def send_shop_state(self, cid, sid, msg="Welcome! Take a look."):
        if not self.net or sid not in db.SHOPS:
            return
        st = self.game.state
        inv = {k: v for k, v in st.inventory.items() if k in db.ITEMS and db.ITEMS[k]["type"] in SELLABLE_TYPES}
        self.net.send(cid, {"t": "shop", "shop": sid, "stock": list(db.SHOPS[sid]),
                            "gold": st.gold, "inv": inv, "msg": msg})

    def open_client_shop(self, cid, sid, msg="Welcome! Take a look."):
        info = self.net_clients.get(cid)
        if not info or sid not in db.SHOPS:
            return
        info["shop"] = sid
        self.send_shop_state(cid, sid, msg)

    def send_inv(self, cid):
        info = self.net_clients.get(cid)
        if not info or not self.net:
            return
        a = self.sim.player(info["pid"])
        if not a:
            return
        st = self.game.state
        self.net.send(cid, {"t": "inv", "gold": st.gold, "items": dict(st.inventory),
                            "equip": dict(a.char.equip), "name": a.char.name, "cls": a.char.cls})

    def start_remote_script(self, cid, script, source=None):
        if cid in self.remote_runners:
            return
        rr = RemoteScriptRunner(self, cid, script, source)
        self.remote_runners[cid] = rr
        rr.step()
        if rr.done:
            self.remote_runners.pop(cid, None)

    # ------------------------------------------------------------ scripts
    def run_script(self, script, source=None):
        self.runner = ScriptRunner(self, script, source)
        self.pump()

    def pump(self):
        while self.runner and self.game.scene is self and not self.game.busy:
            r = self.runner.step()
            if r is None:
                self.runner = None
                break
            if r == "wait":
                break
            self.game.push(r)
            break

    def talk_script(self, ent):
        for cond, script in ent.get("talk", []) or []:
            if self.game.state.check(cond):
                return script
        return None

    def static_in_front(self, a):
        tx, ty = int((a.x + a.fx * 13) // T), int((a.y - 4 + a.fy * 13) // T)
        e = self.sim.static_at(tx, ty)
        if not e and 0 <= ty < self.sim.h and 0 <= tx < self.sim.w and self.sim.grid[ty][tx] == "k":
            e = self.sim.static_at(int((a.x + a.fx * 29) // T), int((a.y - 4 + a.fy * 29) // T))
        if not e:
            tx2, ty2 = int(a.x // T), int((a.y - 2) // T)
            e2 = self.sim.static_at(tx2 + (1 if a.fx > 0.5 else -1 if a.fx < -0.5 else 0),
                                    ty2 + (1 if a.fy > 0.5 else -1 if a.fy < -0.5 else 0))
            e = e2
        return e

    def interact(self, a, ent):
        st = self.game.state
        t = ent["type"]
        if ent.get("id") in self._locked_sources():
            return
        cid = self.cid_for_pid(a.pid) if a.pid is not None and a.pid != 0 else None
        if cid is not None:
            if cid in self.remote_runners:
                return
            if t == "chest":
                if ent["id"] in st.opened:
                    self.start_remote_script(cid, [("say", None, "The chest is empty.")], ent)
                    return
                st.opened.add(ent["id"])
                self.flags_ver += 1
                if ent.get("gold"):
                    self.start_remote_script(cid, [("gold", ent["gold"])], ent)
                else:
                    self.start_remote_script(cid, [("give", ent["item"], ent.get("n", 1))], ent)
                return
            if t != "save":
                script = self.talk_script(ent)
                if not script:
                    return
                if t != "boss" and not _script_has_host_op(script):
                    self.start_remote_script(cid, script, ent)
                    return
                self.run_script(script, ent)
                return
        if t == "chest":
            if ent["id"] in st.opened:
                self.run_script([("say", None, "The chest is empty.")], ent)
                return
            st.opened.add(ent["id"])
            self.flags_ver += 1
            if ent.get("gold"):
                self.run_script([("gold", ent["gold"])], ent)
            else:
                self.run_script([("give", ent["item"], ent.get("n", 1))], ent)
            return
        if t == "save":
            self.game.audio.sfx("heal")
            self.heal_all_heroes()
            self.flash = 0.8
            self.run_script([("say", None, "The crystal's light washes over you. Your party is fully restored."),
                             ("choice", "Save your progress?", [("Save", [("save",)]), ("Not now", [])])], ent)
            return
        script = self.talk_script(ent)
        if script:
            self.run_script(script, ent)

    # ------------------------------------------------------------ input
    def handle_event(self, ev):
        if ev.type != pygame.KEYDOWN:
            return
        if self.show_map:
            if ev.key in (pygame.K_m, pygame.K_x, pygame.K_ESCAPE, pygame.K_z, pygame.K_RETURN):
                self.show_map = False
            return
        inp = self.sim.inputs.get(0)
        if inp is None or self.end_t is not None:
            return
        if ev.key in ATTACK_KEYS:
            inp.atk = True
        elif ev.key in CAST_KEYS:
            inp.cast = inp.sel
        elif ev.key in SLOT_KEYS:
            inp.sel = SLOT_KEYS[ev.key]
            inp.cast = inp.sel
        elif ev.key == pygame.K_TAB:
            inp.sel = (inp.sel + 1) % 4
            self.game.audio.sfx("cursor")
        elif ev.key in (pygame.K_LSHIFT, pygame.K_RSHIFT):
            inp.dash = True
        elif ev.key == pygame.K_q:
            inp.pot = True
        elif ev.key == pygame.K_e:
            inp.eth = True
        elif ev.key == pygame.K_m:
            self.show_map = True
        elif ev.key in MENU_KEYS and not self.runner:
            if self.mode == "arena":
                from .spellcraft import SpellcraftScene
                self.game.push(SpellcraftScene(self.game, self.game.state.party[0], on_save=self.on_local_spells))
            else:
                from .menu import MenuScene
                self.game.audio.sfx("confirm")
                self.game.push(MenuScene(self.game, self))

    def on_local_spells(self, char):
        for h in self.sim.heroes():
            if h.char is char:
                h.refresh_spells()

    def resume(self):
        if not self.combat_music and self.map:
            self.game.audio.music(self.map["music"])
        for h in self.sim.heroes():
            h.refresh_spells()
        party_chars = {h.char for h in self.sim.heroes()}
        for c in self.game.state.party:
            if c not in party_chars:
                self.add_companion(c)

    # ------------------------------------------------------------ loop
    def update(self, dt):
        st = self.game.state
        st.play_time += dt
        self.view.update(dt)
        self.flash = max(0.0, self.flash - dt * 1.5)
        self.shake = max(0.0, self.shake - dt)
        if self.banner:
            self.banner[1] -= dt
        self.cooldown_trigger = max(0.0, self.cooldown_trigger - dt)
        self.poll_net()
        top = self.game.scene is self
        inp = self.sim.inputs.get(0)
        if inp is not None:
            if top and not self.show_map and self.end_t is None:
                inp.mx, inp.my = read_move()
            else:
                inp.mx = inp.my = 0.0
                inp.clear_edges()
        if self.game.busy:
            return
        if self.show_map and not self.net_clients:
            return
        if self.runner and top:
            self.pump()
        for cid, rr in list(self.remote_runners.items()):
            rr.step()
            if rr.done:
                self.remote_runners.pop(cid, None)
        for a in self.sim.heroes():
            if a.pid is None or a.pid not in self.sim.inputs:
                continue
            cid = self.cid_for_pid(a.pid) if a.pid != 0 else None
            if cid is not None and cid in self.remote_runners:
                pi = self.sim.inputs[a.pid]
                pi.mx = pi.my = 0.0
                pi.clear_edges()
                continue
            pi = self.sim.inputs[a.pid]
            if pi.atk and a.alive and not self.runner:
                ent = self.static_in_front(a)
                if ent and ent["type"] in ("npc", "chest", "save", "sign", "door", "barrier", "pickup", "boss"):
                    pi.atk = False
                    if top or a.pid != 0:
                        self.interact(a, ent)
        if self.runner and not top and not self.always_update:
            return
        self.sim.step(dt)
        evs = self.sim.drain_events()
        self.view.add_events(evs)
        self.pending_events.extend(evs)
        if self.sim.game_over and self.mode == "campaign":
            self.sim.game_over = False
            from .title import GameOverScene
            self.end_net("The party has fallen...")
            self.game.audio.jingle("gameover")
            self.game.fade_to(lambda: self.game.reset(GameOverScene(self.game)), 1.2)
            return
        if self.mode == "arena":
            self.update_arena(dt)
        elif not self.runner:
            if top:
                self.update_pending_warp(dt)
                self.check_world_triggers()
        self.send_net(dt)

    def update_pending_warp(self, dt):
        pw = self.pending_warp
        if not pw:
            return
        tx, ty = pw["tx"] * T + 8, pw["ty"] * T + 8
        trig = self.sim.player(pw["pid"])
        if not trig or not trig.alive or math.hypot(trig.x - tx, trig.y - ty) > 32.0:
            self.pending_warp = None
            return
        if not self.net_clients:
            w = pw["w"]
            self.pending_warp = None
            self.group_warp(w["to"], w["tx"], w["ty"], w["dir"])
            return
        pw["t"] += dt
        living = [h for h in self.sim.heroes() if h.pid is not None and h.alive]
        if all(math.hypot(h.x - tx, h.y - ty) <= 64.0 for h in living) or pw["t"] >= 15.0:
            w = pw["w"]
            self.pending_warp = None
            self.group_warp(w["to"], w["tx"], w["ty"], w["dir"])

    def check_world_triggers(self):
        if self.cooldown_trigger > 0:
            return
        for a in self.sim.heroes():
            if a.pid is None or not a.alive:
                continue
            tx, ty = int(a.x // T), int((a.y - 2) // T)
            w = self.sim.warp_at(tx, ty)
            if w:
                if self.pending_warp is not None:
                    continue
                if self.mode == "campaign" and self.net_clients:
                    wx, wy = tx * T + 8, ty * T + 8
                    living = [h for h in self.sim.heroes() if h.pid is not None and h.alive]
                    if not all(math.hypot(h.x - wx, h.y - wy) <= 64.0 for h in living):
                        self.pending_warp = {"w": w, "pid": a.pid, "tx": tx, "ty": ty, "t": 0.0}
                        msg = f"{a.name} is waiting at the exit. Gather up to travel together!"
                        self.net_say(None, msg)
                        self.view.msgs.append([msg, 4.0])
                        return
                self.group_warp(w["to"], w["tx"], w["ty"], w["dir"])
                return
            for e in self.sim.statics:
                if e["type"] == "trigger" and e["x"] <= tx < e["x"] + e["w"] and e["y"] <= ty < e["y"] + e["h"]:
                    src = next((n for n in self.sim.statics if n["type"] == "npc" and
                                abs(n["x"] - e["x"]) <= 3 and abs(n["y"] - e["y"]) <= 4), None)
                    self.run_script(e["script"], src)
                    return
                if e["type"] == "boss" and e["id"] not in self.boss_lock and e["id"] not in self.sim.hidden:
                    if abs(e["x"] * T + 8 - a.x) + abs(e["y"] * T + 8 - a.y) < 44 and e["id"] != "kraken":
                        self.boss_lock.add(e["id"])
                        self.run_script(self.talk_script(e) or [], e)
                        return

    def update_arena(self, dt):
        if self.sim.winner and self.end_t is None:
            self.end_t = 5.0
            self.game.audio.jingle("victory")
            self.view.msgs.append([f"{self.sim.winner} WINS THE ARENA!", 6.0])
        if self.end_t is not None:
            self.end_t -= dt
            if self.end_t <= 0:
                self.end_t = -99
                from .title import TitleScene
                self.end_net("Match over.")
                self.game.fade_to(lambda: self.game.reset(TitleScene(self.game)))

    # ------------------------------------------------------------ networking (host side)
    def net_say(self, who, text):
        if self.net:
            self.net.broadcast({"t": "say", "who": who, "text": text})

    def end_net(self, reason):
        if self.net:
            self.net.broadcast({"t": "end", "reason": reason})
            self.net.close(flush=True)
            self.net = None

    def claim_for_client(self, cid, actor):
        info = self.net_clients[cid]
        pid = info["pid"]
        old = self.sim.player(pid)
        if old and old is not actor and info.get("guest_char") is not None:
            if self.mode == "campaign":
                self.game.state.guests[info["name"]] = info["guest_char"].to_dict()
            if old in self.sim.actors:
                self.sim.actors.remove(old)
            info.pop("guest_char", None)
        actor.pid = pid
        actor.ai = None
        self.sim.inputs.setdefault(pid, Inp())
        info["guest"] = False
        if self.net:
            self.net.send(cid, {"t": "welcome", "pid": pid, "mode": self.mode, "cls": actor.char.cls,
                                "spells": actor.char.spells, "name": actor.char.name})

    def poll_net(self):
        """Process incoming peer messages while guarding malformed or duplicate protocol frames."""
        if not self.net:
            return
        for cid, msg in self.net.poll():
            if not isinstance(msg, dict):
                continue
            t = msg.get("t")
            if not isinstance(t, str):
                continue
            if t == "hello":
                if cid in self.net_clients:
                    continue
                if msg.get("version") != S.VERSION:
                    self.net.send(cid, {"t": "end", "reason": f"Version mismatch (host {S.VERSION})"})
                    continue
                pid = cid
                raw_name = msg.get("name")
                cleaned = "".join(ch for ch in raw_name if ch >= " ").strip()[:12] if isinstance(raw_name, str) else ""
                name = cleaned or f"Player{cid}"[:12]
                info = {"pid": pid, "name": name, "guest": False}
                self.net_clients[cid] = info
                raw_cls = msg.get("cls")
                want = raw_cls if isinstance(raw_cls, str) and raw_cls in ("warrior", "mage", "cleric") else "mage"
                actor = None
                if self.mode == "campaign":
                    for h in self.sim.heroes():
                        if h.pid is None and h.char.cls == want:
                            actor = h
                            break
                    if not actor:
                        for h in self.sim.heroes():
                            if h.pid is None:
                                actor = h
                                break
                if actor is None:
                    from ..state import Character
                    hid = {"warrior": "kael", "mage": "lyra", "cleric": "brom"}.get(want, "lyra")
                    active_guests = {inf["name"] for ocid, inf in self.net_clients.items()
                                     if ocid != cid and inf.get("guest_char") is not None}
                    duplicate_guest = info["name"] in active_guests
                    if duplicate_guest:
                        suf = f"_{cid}"
                        info["name"] = (info["name"][:max(0, 12 - len(suf))] + suf)[:12]
                    saved = (self.game.state.guests.get(info["name"])
                             if self.mode == "campaign" and not duplicate_guest else None)
                    if isinstance(saved, dict) and saved.get("id") == hid:
                        try:
                            c = Character.from_dict(saved)
                        except (KeyError, TypeError, ValueError):
                            c = Character(hid, self.game.state.party[0].level)
                        if c.hp <= 0:
                            c.hp = max(1, c.max_hp // 2)
                    else:
                        lvl = self.game.state.party[0].level if self.mode == "campaign" else 20
                        c = Character(hid, lvl)
                    if self.mode == "arena":
                        self.prep_arena_char(c)
                    c.name = info["name"]
                    actor = self.sim.add_hero(c, pid=pid)
                    lead = self.local_hero()
                    if self.mode == "arena":
                        tx, ty = random.choice(self.sim.arena_spawns)
                        actor.x, actor.y = tx * T + 8, ty * T + 10
                    elif lead:
                        actor.x, actor.y = lead.x, lead.y
                    info["guest"] = True
                    info["guest_char"] = c
                else:
                    actor.pid = pid
                    actor.ai = None
                    actor.char.name = info["name"] if self.mode == "arena" else actor.char.name
                self.sim.inputs[pid] = Inp()
                self.sent_ver[cid] = -1
                self.net.send(cid, {"t": "welcome", "pid": pid, "mode": self.mode, "cls": actor.char.cls,
                                    "spells": actor.char.spells, "name": actor.char.name})
                self.view.msgs.append([f"{info['name']} joined as {actor.char.name}!", 4.0])
                self.game.audio.sfx("levelup")
            elif t == "input" and cid in self.net_clients:
                pid = self.net_clients[cid]["pid"]
                if pid in self.sim.inputs:
                    self.sim.inputs[pid].merge(msg)
            elif t == "spells" and cid in self.net_clients:
                a = self.sim.player(self.net_clients[cid]["pid"])
                raw_spells = msg.get("spells")
                if a and isinstance(raw_spells, list):
                    slots = []
                    for s in raw_spells[:4]:
                        c = SP.compile_spell(s)
                        slots.append(SP.make(c["els"], c["shape"], c["mods"]) if c else None)
                    while len(slots) < 4:
                        slots.append(None)
                    a.char.spells = slots
                    a.refresh_spells()
            elif t == "shop_open" and cid in self.net_clients:
                info = self.net_clients[cid]
                a = self.sim.player(info["pid"])
                near = self.shop_near(a) if self.mode == "campaign" else None
                want = msg.get("shop")
                if want is None:
                    sid = near
                elif isinstance(want, str) and want in db.SHOPS and want == near:
                    sid = want
                else:
                    sid = None
                if sid:
                    self.open_client_shop(cid, sid)
                else:
                    self.net.send(cid, {"t": "shop_err", "msg": "No shop nearby."})
            elif t == "buy" and cid in self.net_clients:
                info = self.net_clients[cid]
                sid = info.get("shop")
                item = msg.get("item")
                n = msg.get("n", 1)
                if self.mode != "campaign" or not sid or sid not in db.SHOPS:
                    continue
                a = self.sim.player(info["pid"])
                if not a or not a.alive or self.shop_near(a) != sid:
                    info.pop("shop", None)
                    self.net.send(cid, {"t": "shop_err", "msg": "No shop nearby."})
                    continue
                if not isinstance(item, str) or item not in db.SHOPS[sid]:
                    continue
                if not _strict_int(n) or not (1 <= n <= 99):
                    continue
                st = self.game.state
                it = db.ITEMS[item]
                cost = it["price"] * n
                if st.gold >= cost:
                    st.gold -= cost
                    st.add_item(item, n)
                    if it["type"] == "rune":
                        self.flags_ver += 1
                    self.send_shop_state(cid, sid, f"Bought {n} {it['name']}. Thank you!")
                else:
                    self.send_shop_state(cid, sid, "You can't afford that.")
            elif t == "sell" and cid in self.net_clients:
                info = self.net_clients[cid]
                sid = info.get("shop")
                item = msg.get("item")
                n = msg.get("n", 1)
                if self.mode != "campaign" or not sid or sid not in db.SHOPS:
                    continue
                a = self.sim.player(info["pid"])
                if not a or not a.alive or self.shop_near(a) != sid:
                    info.pop("shop", None)
                    self.net.send(cid, {"t": "shop_err", "msg": "No shop nearby."})
                    continue
                if not isinstance(item, str) or item not in db.ITEMS:
                    continue
                if not _strict_int(n) or not (1 <= n <= 99):
                    continue
                it = db.ITEMS[item]
                if it["type"] not in SELLABLE_TYPES or it.get("price", 0) <= 0:
                    continue
                st = self.game.state
                have = st.count(item)
                if have <= 0:
                    continue
                qty = min(n, have)
                gain = it["price"] // 2 * qty
                st.gold += gain
                st.remove_item(item, qty)
                self.send_shop_state(cid, sid, f"Sold {qty} {it['name']} for {gain}G.")
            elif t == "shop_close" and cid in self.net_clients:
                self.net_clients[cid].pop("shop", None)
            elif t == "inv_req" and cid in self.net_clients:
                self.send_inv(cid)
            elif t == "use" and cid in self.net_clients:
                if self.mode != "campaign":
                    continue
                item = msg.get("item")
                if not isinstance(item, str) or item not in db.ITEMS:
                    continue
                it = db.ITEMS[item]
                if it["type"] != "consumable" or it.get("battle_only") or "effect" not in it:
                    continue
                st = self.game.state
                a = self.sim.player(self.net_clients[cid]["pid"])
                if not a or not st.has(item):
                    self.send_inv(cid)
                    continue
                eff, val = it["effect"]
                if eff == "heal_all":
                    targets = [(h, h.char) for h in self.sim.heroes()]
                elif eff == "revive":
                    if not a.char.alive:
                        targets = [(a, a.char)]
                    else:
                        fallen = next((h for h in self.sim.heroes() if not h.char.alive), None)
                        targets = [(fallen, fallen.char)] if fallen else []
                else:
                    targets = [(a, a.char)]
                ok = False
                for ha, m in targets:
                    if eff == "revive":
                        if not m.alive:
                            m.hp = max(1, int(m.max_hp * val))
                            ha.dead = False
                            ok = True
                        continue
                    if not m.alive:
                        continue
                    if eff in ("heal", "heal_all") and m.hp < m.max_hp:
                        m.hp = min(m.max_hp, m.hp + val)
                        ok = True
                    elif eff == "mp" and m.mp < m.max_mp:
                        m.mp = min(m.max_mp, m.mp + val)
                        ok = True
                    elif eff == "full":
                        m.hp, m.mp = m.max_hp, m.max_mp
                        ok = True
                    elif eff == "cure":
                        if val == "all":
                            if m.status or ha.status:
                                m.status.clear()
                                ha.status.clear()
                                ok = True
                        elif val in m.status or val in ha.status:
                            m.status.discard(val)
                            ha.status.pop(val, None)
                            ok = True
                if ok:
                    st.remove_item(item)
                self.send_inv(cid)
            elif t == "equip" and cid in self.net_clients:
                if self.mode != "campaign":
                    continue
                slot = msg.get("slot")
                item = msg.get("item")
                if not isinstance(slot, str) or slot not in EQUIP_SLOTS:
                    continue
                a = self.sim.player(self.net_clients[cid]["pid"])
                if not a:
                    continue
                st = self.game.state
                m = a.char
                old = m.equip.get(slot)
                if item is None:
                    if old and slot != "weapon":
                        st.add_item(old)
                        m.equip[slot] = None
                        m.clamp()
                elif isinstance(item, str) and item in db.ITEMS:
                    it = db.ITEMS[item]
                    if it["type"] == slot and m.can_equip(item) and st.has(item):
                        st.remove_item(item)
                        if old:
                            st.add_item(old)
                        m.equip[slot] = item
                        m.clamp()
                self.send_inv(cid)
            elif t == "dlg_next" and cid in self.net_clients:
                rr = self.remote_runners.get(cid)
                if rr:
                    rr.on_dlg_next(msg.get("id"))
                    if rr.done:
                        self.remote_runners.pop(cid, None)
            elif t == "choice_pick" and cid in self.net_clients:
                rr = self.remote_runners.get(cid)
                if rr:
                    rr.on_choice_pick(msg.get("id"), msg.get("index"))
                    if rr.done:
                        self.remote_runners.pop(cid, None)
            elif t == "_closed" and cid in self.net_clients:
                self.remote_runners.pop(cid, None)
                info = self.net_clients.pop(cid)
                self.sent_ver.pop(cid, None)
                if self.mode == "campaign" and info.get("guest_char") is not None:
                    self.game.state.guests[info["name"]] = info["guest_char"].to_dict()
                a = self.sim.player(info["pid"])
                if a:
                    if info.get("guest_char") is not None:
                        self.sim.actors.remove(a)
                    else:
                        a.pid = None
                        a.ai = "ally" if self.mode == "campaign" else "bot"
                self.sim.inputs.pop(info["pid"], None)
                self.view.msgs.append([f"{info['name']} left the game.", 4.0])

    def send_net(self, dt):
        if not self.net or not self.net_clients:
            self.pending_events = []
            return
        self.net_acc += dt
        if self.net_acc < 1 / 20:
            return
        self.net_acc = 0.0
        snap = self.sim.snapshot()
        snap["t"] = "snap"
        snap["ev"] = self.pending_events
        snap["mode"] = self.mode
        snap["banner"] = self.banner if self.banner and self.banner[1] > 0 else None
        self.pending_events = []
        st = self.game.state
        for cid, info in self.net_clients.items():
            msg = dict(snap)
            msg["hud"] = self.sim.hud_for(info["pid"])
            if self.sent_ver.get(cid) != self.flags_ver:
                msg["flags"] = sorted(st.flags)
                msg["opened"] = sorted(st.opened)
                msg["inv"] = {k: v for k, v in st.inventory.items() if db.ITEMS[k]["type"] == "rune" or k.startswith("shard_")}
                msg["party_ids"] = [m.id for m in st.party]
                msg["quests"] = dict(st.quests)
                self.sent_ver[cid] = self.flags_ver
            self.net.send(cid, msg)

    # ------------------------------------------------------------ draw
    def draw(self, surf):
        if not self.map:
            return
        snap = self.sim.snapshot()
        hud = self.sim.hud_for(0)
        cx, cy = self.view.draw(surf, snap, 0, hud, self.sim.statics, self.game.state.opened, self.banner,
                                self.shake)
        self.draw_interact_prompt(surf, cx, cy)
        if self.mode == "arena":
            self.draw_scores(surf, snap)
        if self.net:
            if not hasattr(self, "_ips"):
                self._ips = ", ".join(netmod.local_ips()[:2])
            ui_text = f"Hosting port {self.net.port} | {len(self.net_clients)} joined | {self._ips}"
            ui.text(surf, ui_text, (S.VIEW_W - 6, 4), S.UI_DIM, 10, right=True)
        if self.flash > 0:
            veil = pygame.Surface((S.VIEW_W, S.VIEW_H))
            veil.fill((255, 255, 255))
            veil.set_alpha(int(160 * min(1.0, self.flash)))
            surf.blit(veil, (0, 0))
        if self.show_map:
            self.view.draw_minimap(surf, snap, 0, self.sim.statics)

    def interact_target(self):
        """The static the local hero would talk to / open with the attack key right now, or None."""
        if self.mode != "campaign" or self.runner or self.game.scene is not self or self.show_map:
            return None
        h = self.local_hero()
        if not h or not h.alive:
            return None
        ent = self.static_in_front(h)
        if ent and ent["type"] in PROMPT_VERBS and ent.get("id") not in self._locked_sources():
            if ent["type"] in ("chest", "save") or self.talk_script(ent):
                return ent
        return None

    def draw_interact_prompt(self, surf, cx, cy):
        ent = self.interact_target()
        if not ent:
            return
        verb = PROMPT_VERBS[ent["type"]]
        if ent["type"] == "chest" and ent["id"] in self.game.state.opened:
            verb = "Empty"
        self.view.draw_prompt(surf, ent["x"] * T + 8 - cx, ent["y"] * T - cy, verb)

    def draw_scores(self, surf, snap):
        heroes = sorted([a for a in snap["actors"] if a[1] == 0], key=lambda a: -a[14])
        r = pygame.Rect(S.VIEW_W - 120, 18, 114, 10 + 12 * len(heroes))
        ui.window(surf, r, 200)
        for i, a in enumerate(heroes):
            ui.text(surf, f"{a[10][:10]}", (r.x + 6, r.y + 4 + i * 12), S.UI_HILITE if a[13] == 0 else S.UI_TEXT, 10)
            ui.text(surf, str(a[14]), (r.right - 6, r.y + 4 + i * 12), S.UI_TEXT, 10, right=True)
        ui.text(surf, f"First to {self.sim.kill_limit}", (r.centerx, r.bottom + 2), S.UI_DIM, 10, center=True)


BOT_LOADOUTS = [
    {"warrior": [SP.make(["fire"], "bolt"), SP.make(["earth", "ice"], "nova"), None, None],
     "mage": [SP.make(["bolt", "water"], "bolt", ["split"]), SP.make(["fire"], "orb", ["homing"]),
              SP.make(["ice"], "wall"), None],
     "cleric": [SP.make(["life"], "nova"), SP.make(["holy"], "beam"), SP.make(["dark"], "bolt", ["homing"]), None]},
    {"warrior": [SP.make(["dark", "fire"], "bolt"), SP.make(["holy"], "beam"), None, None],
     "mage": [SP.make(["fire", "water"], "orb", ["big"]), SP.make(["bolt"], "beam", ["quick"]),
              SP.make(["ice", "water"], "bolt", ["pierce"]), None],
     "cleric": [SP.make(["life", "water"], "nova"), SP.make(["holy", "dark"], "bolt"), None, None]},
]
