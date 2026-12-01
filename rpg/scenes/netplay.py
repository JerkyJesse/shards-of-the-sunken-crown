"""Join screen, network client scene, and the host/arena setup menus."""
import os

import pygame

from .. import net, settings as S, spells as SP, ui
from ..engine import Scene, is_confirm, is_cancel, key_dir
from ..view import View
from ..world_data import get_map
from .common import ChoiceScene, DialogueScene
from .play import ATTACK_KEYS, CAST_KEYS, SLOT_KEYS, read_move

CLASSES = [("warrior", "Warrior (Kael)"), ("mage", "Mage (Lyra)"), ("cleric", "Cleric (Brom)")]


def _cfg_path():
    return os.path.join(S.save_dir(), "net.txt")


def load_join_cfg():
    try:
        with open(_cfg_path(), encoding="utf-8") as f:
            parts = f.read().split("\n")
        return parts[0] or "127.0.0.1", parts[1] or "Player", parts[2] if len(parts) > 2 else "mage"
    except OSError:
        return "127.0.0.1", "Player", "mage"


def save_join_cfg(addr, name, cls):
    try:
        with open(_cfg_path(), "w", encoding="utf-8") as f:
            f.write(f"{addr}\n{name}\n{cls}")
    except OSError:
        pass


class JoinScene(Scene):
    def __init__(self, game):
        super().__init__(game)
        self.addr, self.name, cls = load_join_cfg()
        self.cls = [c for c, _ in CLASSES].index(cls) if cls in [c for c, _ in CLASSES] else 1
        self.row = 0
        self.msg = "Enter the host's IP address (ask the host - it is shown on their screen)."
        self.editing = None
        pygame.key.start_text_input()

    def handle_event(self, ev):
        a = self.game.audio
        if self.editing is not None:
            if ev.type == pygame.TEXTINPUT:
                txt = getattr(self, self.editing) + ev.text
                setattr(self, self.editing, txt[:40 if self.editing == "addr" else 12])
            elif ev.type == pygame.KEYDOWN:
                if ev.key == pygame.K_BACKSPACE:
                    setattr(self, self.editing, getattr(self, self.editing)[:-1])
                elif ev.key in (pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_ESCAPE, pygame.K_TAB):
                    self.editing = None
                    a.sfx("confirm")
            return
        d = key_dir(ev)
        if d and d[1]:
            self.row = (self.row + d[1]) % 5
            a.sfx("cursor")
        elif d and d[0] and self.row == 2:
            self.cls = (self.cls + d[0]) % 3
            a.sfx("cursor")
        elif is_confirm(ev):
            if self.row == 0:
                self.editing = "addr"
            elif self.row == 1:
                self.editing = "name"
            elif self.row == 3:
                self.connect()
            elif self.row == 4:
                self.back()
        elif is_cancel(ev):
            self.back()

    def back(self):
        from .title import TitleScene
        pygame.key.stop_text_input()
        self.game.reset(TitleScene(self.game))

    def connect(self):
        host, port = self.addr.strip(), net.DEFAULT_PORT
        if ":" in host:
            host, p = host.rsplit(":", 1)
            try:
                port = int(p)
            except ValueError:
                pass
        cls = CLASSES[self.cls][0]
        save_join_cfg(self.addr, self.name, cls)
        self.msg = f"Connecting to {host}:{port} ..."
        self.game.render()
        try:
            conn = net.connect(host, port)
        except OSError as e:
            self.msg = f"Could not connect: {e}"
            self.game.audio.sfx("buzz")
            return
        conn.send({"t": "hello", "name": self.name or "Player", "cls": cls, "version": S.VERSION})
        pygame.key.stop_text_input()
        self.game.reset(ClientScene(self.game, conn, self.name))

    def draw(self, surf):
        from .title import draw_sea_backdrop
        draw_sea_backdrop(surf, pygame.time.get_ticks() / 1000)
        box = pygame.Rect(60, 40, S.VIEW_W - 120, 230)
        ui.window(surf, box)
        ui.text(surf, "JOIN A GAME", (box.centerx, box.y + 10), S.UI_HILITE, 18, center=True)
        rows = [("Host IP", self.addr + ("_" if self.editing == "addr" else "")),
                ("Your name", self.name + ("_" if self.editing == "name" else "")),
                ("Class", f"< {CLASSES[self.cls][1]} >"), ("Connect", ""), ("Back", "")]
        for i, (k, v) in enumerate(rows):
            y = box.y + 44 + i * 24
            ui.text(surf, k, (box.x + 40, y), S.UI_TEXT if i < 3 else S.UI_HILITE, 14)
            if v:
                ui.text(surf, v, (box.x + 150, y), (200, 230, 255), 14)
            if i == self.row:
                ui.cursor(surf, box.x + 26, y + 3)
        for i, ln in enumerate(ui.wrap(self.msg, box.width - 40, 12)[:3]):
            ui.text(surf, ln, (box.x + 20, box.bottom - 50 + i * 14), S.UI_DIM, 12)
        ui.text(surf, "Z on a field to type, Enter to finish. Port 7777 by default (use ip:port).",
                (box.centerx, box.bottom - 8 - 10), S.UI_DIM, 10, center=True)


class ClientMenu(Scene):
    overlay = True

    def __init__(self, game, client):
        super().__init__(game)
        self.client = client
        self.menu = ui.Menu(["Spellcraft", "Leave Game", "Back"], (S.VIEW_W // 2 - 70, 100, 140, 70), row_h=18)

    def handle_event(self, ev):
        r = self.menu.handle(ev, self.game.audio)
        if not r:
            return
        if r[0] == "cancel" or (r[0] == "select" and r[1] == 2):
            self.game.pop()
        elif r[0] == "select" and r[1] == 0:
            from .spellcraft import SpellcraftScene
            self.game.pop()
            self.game.push(SpellcraftScene(self.game, self.client.me_char, on_save=self.client.send_spells,
                                           unlocked=self.client.unlocked()))
        elif r[0] == "select" and r[1] == 1:
            self.client.leave("You left the game.")

    def draw(self, surf):
        self.menu.draw(surf)


class _Char:
    def __init__(self, name, spells):
        self.name = name
        self.spells = (list(spells) + [None] * 4)[:4]


class ClientScene(Scene):
    def __init__(self, game, conn, name):
        super().__init__(game)
        self.conn = conn
        self.view = View(game)
        self.snap = None
        self.hud = None
        self.pid = None
        self.flags = set()
        self.opened = set()
        self.inv = {}
        self.me_char = _Char(name, [])
        self.mode = "campaign"
        self.say = None
        self.status = "Waiting for host..."
        self.inp = {"mx": 0, "my": 0, "atk": False, "cast": None, "dash": False, "pot": False, "eth": False, "sel": 0}
        self.send_t = 0.0
        self.last_sent = None
        self.show_map = False
        self.music = None
        self.ended = None
        self.timeout = 0.0

    @property
    def always_update(self):
        return True

    def unlocked(self):
        return SP.unlocked(lambda k: self.inv.get(k, 0) > 0)

    def send_spells(self, char):
        self.conn.send({"t": "spells", "spells": char.spells})

    def leave(self, reason):
        self.conn.close()
        from .title import TitleScene
        self.game.reset(TitleScene(self.game))
        self.game.push(DialogueScene(self.game, None, reason))

    def statics(self):
        if not self.snap:
            return []
        m = get_map(self.snap["map"])
        chk = _FlagCheck(self.flags, self.inv)
        return [e for e in m["entities"] if chk.check(e.get("show"))]

    def handle_event(self, ev):
        if ev.type != pygame.KEYDOWN:
            return
        if self.ended:
            if is_confirm(ev) or is_cancel(ev):
                self.leave(self.ended)
            return
        if self.show_map:
            self.show_map = False
            return
        i = self.inp
        if ev.key in ATTACK_KEYS:
            i["atk"] = True
        elif ev.key in CAST_KEYS:
            i["cast"] = i["sel"]
        elif ev.key in SLOT_KEYS:
            i["sel"] = SLOT_KEYS[ev.key]
            i["cast"] = i["sel"]
        elif ev.key == pygame.K_TAB:
            i["sel"] = (i["sel"] + 1) % 4
        elif ev.key in (pygame.K_LSHIFT, pygame.K_RSHIFT):
            i["dash"] = True
        elif ev.key == pygame.K_q:
            i["pot"] = True
        elif ev.key == pygame.K_e:
            i["eth"] = True
        elif ev.key == pygame.K_m and self.snap:
            self.show_map = True
        elif ev.key in (pygame.K_ESCAPE, pygame.K_c):
            self.game.push(ClientMenu(self.game, self))

    def update(self, dt):
        self.view.update(dt)
        self.timeout += dt
        for msg in self.conn.recv_all():
            self.timeout = 0.0
            t = msg.get("t")
            if t == "welcome":
                self.pid = msg["pid"]
                self.mode = msg.get("mode", "campaign")
                self.me_char = _Char(msg.get("name", self.me_char.name), msg.get("spells", []))
                self.status = ""
            elif t == "snap":
                self.snap = msg
                self.hud = msg.get("hud")
                if "flags" in msg:
                    self.flags = set(msg["flags"])
                    self.opened = set(msg.get("opened", []))
                    self.inv = msg.get("inv", {})
                self.view.add_events(msg.get("ev", []))
                m = get_map(msg["map"])
                if self.music != m["music"]:
                    self.music = m["music"]
                    self.game.audio.music(self.music)
                if msg.get("banner"):
                    self.banner = msg["banner"]
            elif t == "say":
                self.say = [msg.get("who"), msg.get("text", ""), 4.5]
            elif t in ("end", "full", "_closed"):
                reason = msg.get("reason") or ("The game is full." if t == "full" else "Disconnected from host.")
                if not self.ended:
                    self.ended = reason
        if self.say:
            self.say[2] -= dt
            if self.say[2] <= 0:
                self.say = None
        if getattr(self, "banner", None):
            self.banner[1] -= dt
        top = self.game.scene is self
        if top and not self.ended:
            mx, my = read_move()
            self.inp["mx"], self.inp["my"] = mx, my
        else:
            self.inp["mx"] = self.inp["my"] = 0
        self.send_t += dt
        key = (self.inp["mx"], self.inp["my"], self.inp["sel"])
        edge = self.inp["atk"] or self.inp["cast"] is not None or self.inp["dash"] or self.inp["pot"] or self.inp["eth"]
        if self.pid is not None and (edge or key != self.last_sent or self.send_t > 0.25):
            self.conn.send(dict(self.inp, t="input"))
            self.last_sent = key
            self.send_t = 0.0
            for k in ("atk", "dash", "pot", "eth"):
                self.inp[k] = False
            self.inp["cast"] = None
        if self.timeout > 8 and not self.ended:
            self.ended = "Lost connection to the host."

    def draw(self, surf):
        if not self.snap or self.pid is None:
            from .title import draw_sea_backdrop
            draw_sea_backdrop(surf, pygame.time.get_ticks() / 1000)
            ui.text(surf, self.ended or self.status, (S.VIEW_W // 2, S.VIEW_H // 2), S.UI_HILITE, 16, center=True)
            return
        statics = self.statics()
        self.view.draw(surf, self.snap, self.pid, self.hud, statics, self.opened, getattr(self, "banner", None))
        if self.snap.get("mode") == "arena":
            heroes = sorted([a for a in self.snap["actors"] if a[1] == 0], key=lambda a: -a[14])
            r = pygame.Rect(S.VIEW_W - 120, 18, 114, 10 + 12 * len(heroes))
            ui.window(surf, r, 200)
            for i, a in enumerate(heroes):
                ui.text(surf, a[10][:10], (r.x + 6, r.y + 4 + i * 12), S.UI_HILITE if a[13] == self.pid else S.UI_TEXT, 10)
                ui.text(surf, str(a[14]), (r.right - 6, r.y + 4 + i * 12), S.UI_TEXT, 10, right=True)
            if self.snap.get("winner"):
                ui.text(surf, f"{self.snap['winner']} WINS!", (S.VIEW_W // 2, 60), S.UI_HILITE, 22, center=True)
        if self.say:
            box = pygame.Rect(8, S.VIEW_H - 112, S.VIEW_W - 16, 70)
            ui.window(surf, box, 220)
            if self.say[0]:
                ui.text(surf, self.say[0], (box.x + 10, box.y + 6), S.UI_HILITE, 12)
            for i, ln in enumerate(ui.wrap(self.say[1], box.width - 20, 13)[:3]):
                ui.text(surf, ln, (box.x + 10, box.y + 22 + i * 15), S.UI_TEXT, 13)
        if self.show_map:
            self.view.draw_minimap(surf, self.snap, self.pid, statics)
        if self.ended:
            box = pygame.Rect(80, 120, S.VIEW_W - 160, 70)
            ui.window(surf, box)
            ui.text(surf, self.ended, (box.centerx, box.y + 18), S.UI_HILITE, 14, center=True)
            ui.text(surf, "Press Z to return to the title", (box.centerx, box.y + 42), S.UI_DIM, 11, center=True)


class _FlagCheck:
    """Evaluates map show-conditions on a client from the host's flag list."""

    def __init__(self, flags, inv):
        from ..state import GameState
        self.gs = GameState()
        self.gs.flags = set(flags)
        self.gs.inventory = dict(inv)
        self.gs.quests = {}

    def check(self, cond):
        return self.gs.check(cond)


class ArenaSetupScene(Scene):
    def __init__(self, game):
        super().__init__(game)
        self.cls = 0
        self.row = 0
        self.items = ["Class", "Practice vs 2 bots", "Host arena (others join)", "Host arena + 1 bot",
                      "Join an arena", "Back"]

    def handle_event(self, ev):
        a = self.game.audio
        d = key_dir(ev)
        if d and d[1]:
            self.row = (self.row + d[1]) % len(self.items)
            a.sfx("cursor")
        elif d and d[0] and self.row == 0:
            self.cls = (self.cls + d[0]) % 3
            a.sfx("cursor")
        elif is_confirm(ev) and self.row > 0:
            a.sfx("confirm")
            if self.row == 5:
                from .title import TitleScene
                self.game.reset(TitleScene(self.game))
            elif self.row == 4:
                self.game.reset(JoinScene(self.game))
            else:
                self.start(bots={1: 2, 2: 0, 3: 1}[self.row], host=self.row in (2, 3))
        elif is_cancel(ev):
            from .title import TitleScene
            self.game.reset(TitleScene(self.game))

    def start(self, bots, host):
        from ..state import GameState, Character
        from .play import PlayScene
        hosting = None
        if host:
            try:
                hosting = net.Host()
            except OSError as e:
                self.game.push(DialogueScene(self.game, None, f"Could not host on port {net.DEFAULT_PORT}: {e}"))
                return
        st = GameState()
        hid = ["kael", "lyra", "brom"][self.cls]
        st.party = [Character(hid, 20)]
        self.game.state = st

        def go():
            self.game.reset(PlayScene(self.game, mode="arena", host=hosting, bots=bots))
        self.game.fade_to(go)

    def draw(self, surf):
        from .title import draw_sea_backdrop
        draw_sea_backdrop(surf, pygame.time.get_ticks() / 1000)
        box = pygame.Rect(90, 40, S.VIEW_W - 180, 236)
        ui.window(surf, box)
        ui.text(surf, "PVP ARENA", (box.centerx, box.y + 10), S.UI_HILITE, 18, center=True)
        for i, label in enumerate(self.items):
            y = box.y + 44 + i * 24
            txt = f"Class: < {CLASSES[self.cls][1]} >" if i == 0 else label
            ui.text(surf, txt, (box.x + 44, y), S.UI_TEXT, 14)
            if i == self.row:
                ui.cursor(surf, box.x + 28, y + 3)
        ui.text(surf, "All runes unlocked. Level 20. First to 10 knockouts wins.", (box.centerx, box.bottom - 34),
                S.UI_DIM, 11, center=True)
        ui.text(surf, f"Hosting uses TCP port {net.DEFAULT_PORT}. Press C in the arena to craft spells.",
                (box.centerx, box.bottom - 20), S.UI_DIM, 11, center=True)
