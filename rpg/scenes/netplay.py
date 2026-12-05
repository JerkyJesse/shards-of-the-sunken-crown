"""Join screen, network client scene, and the host/arena setup menus."""
import math
import os

import pygame

from .. import db, net, settings as S, spells as SP, ui
from ..engine import Scene, is_confirm, is_cancel, key_dir
from ..view import View
from ..world_data import get_map
from .common import DialogueScene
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


def _s_int(v, default=0):
    return v if isinstance(v, int) and not isinstance(v, bool) else default


def _s_str(v, default=""):
    return v.replace("\x00", "") if isinstance(v, str) else default


def _s_num(v):
    if isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v):
        return float(v)
    return None


def _clean_shop(raw):
    if not isinstance(raw, dict):
        return {"stock": [], "gold": 0, "inv": {}, "msg": "Welcome!"}
    raw_stock = raw.get("stock")
    stock = []
    if isinstance(raw_stock, list):
        for k in raw_stock:
            if isinstance(k, str) and k in db.ITEMS and _s_int(db.ITEMS[k].get("price"), 0) > 0:
                stock.append(k)
    raw_inv = raw.get("inv")
    inv = {}
    if isinstance(raw_inv, dict):
        for k, v in raw_inv.items():
            n = _s_int(v, 0)
            if isinstance(k, str) and k in db.ITEMS and n > 0:
                inv[k] = n
    return {"stock": stock, "gold": _s_int(raw.get("gold"), 0), "inv": inv, "msg": _s_str(raw.get("msg"), "Welcome!")}


def _clean_inv(raw, fallback_name, fallback_cls):
    if not isinstance(raw, dict):
        return None
    raw_items = raw.get("items")
    items = {}
    if isinstance(raw_items, dict):
        for k, v in raw_items.items():
            n = _s_int(v, 0)
            if isinstance(k, str) and k in db.ITEMS and n > 0:
                items[k] = n
    raw_eq = raw.get("equip")
    equip = {}
    if isinstance(raw_eq, dict):
        for slot in ("weapon", "armor", "acc"):
            val = raw_eq.get(slot)
            equip[slot] = val if isinstance(val, str) and val in db.ITEMS else None
    raw_cls = raw.get("cls")
    fb_cls = fallback_cls if isinstance(fallback_cls, str) and fallback_cls in db.CLASSES else "mage"
    cls = raw_cls if isinstance(raw_cls, str) and raw_cls in db.CLASSES else fb_cls
    return {"gold": _s_int(raw.get("gold"), 0), "items": items, "equip": equip,
            "name": _s_str(raw.get("name"), fallback_name), "cls": cls}


def interp_snapshot(prev, cur, alpha):
    """Interpolate actor positions between two snapshots without mutating either input."""
    if not isinstance(cur, dict):
        return cur
    fa = _s_num(alpha)
    a = 1.0 if fa is None else max(0.0, min(1.0, fa))
    raw_cur = cur.get("actors")
    if not isinstance(raw_cur, list):
        return dict(cur)
    prev_pos = {}
    if a < 1.0 and isinstance(prev, dict) and prev.get("map") == cur.get("map"):
        raw_prev = prev.get("actors")
        if isinstance(raw_prev, list):
            for act in raw_prev:
                if isinstance(act, (list, tuple)) and len(act) >= 5:
                    px, py = _s_num(act[3]), _s_num(act[4])
                    if px is not None and py is not None:
                        try:
                            prev_pos[act[0]] = (px, py)
                        except TypeError:
                            pass
    acts = []
    for act in raw_cur:
        if not isinstance(act, (list, tuple)) or len(act) < 5:
            continue
        row = list(act)
        cx, cy = _s_num(row[3]), _s_num(row[4])
        row[3] = cx if cx is not None else 0.0
        row[4] = cy if cy is not None else 0.0
        if prev_pos:
            try:
                old = prev_pos.get(row[0])
            except TypeError:
                old = None
            if old is not None:
                dx = row[3] - old[0]
                dy = row[4] - old[1]
                if math.hypot(dx, dy) <= 48.0:
                    row[3] = old[0] + dx * a
                    row[4] = old[1] + dy * a
        acts.append(row)
    out = dict(cur)
    out["actors"] = acts
    return out


class ClientMenu(Scene):
    overlay = True

    def __init__(self, game, client):
        super().__init__(game)
        self.client = client
        if client.mode == "arena":
            self.labels = ["Spellcraft", "Leave Game", "Back"]
            rect = (S.VIEW_W // 2 - 70, 100, 140, 70)
        else:
            self.labels = ["Spellcraft", "Items", "Equipment", "Shop", "Leave Game", "Back"]
            rect = (S.VIEW_W // 2 - 70, 82, 140, 124)
        self.menu = ui.Menu(self.labels, rect, row_h=18)

    def handle_event(self, ev):
        r = self.menu.handle(ev, self.game.audio)
        if not r:
            return
        if r[0] == "cancel":
            self.game.pop()
            return
        if r[0] != "select":
            return
        pick = self.labels[r[1]]
        if pick == "Back":
            self.game.pop()
        elif pick == "Spellcraft":
            from .spellcraft import SpellcraftScene
            self.game.pop()
            self.game.push(SpellcraftScene(self.game, self.client.me_char, on_save=self.client.send_spells,
                                           unlocked=self.client.unlocked()))
        elif pick == "Items":
            self.game.pop()
            self.client.conn.send({"t": "inv_req"})
            self.game.push(ClientItemsScene(self.game, self.client))
        elif pick == "Equipment":
            self.game.pop()
            self.client.conn.send({"t": "inv_req"})
            self.game.push(ClientEquipScene(self.game, self.client))
        elif pick == "Shop":
            self.game.pop()
            self.client.conn.send({"t": "shop_open"})
        elif pick == "Leave Game":
            self.client.leave("You left the game.")

    def draw(self, surf):
        self.menu.draw(surf)


class ClientShopScene(Scene):
    overlay = True

    def __init__(self, game, client):
        super().__init__(game)
        self.client = client
        self.mode = None
        self.top = ui.Menu(["Buy", "Sell", "Leave"], (8, 8, 100, 66), row_h=18)
        self.list = None
        self.keys = []
        self.qty = 1

    def _data(self):
        return _clean_shop(self.client.shop_data)

    def build_buy(self):
        d = self._data()
        gold = d["gold"]
        self.keys = list(d["stock"])
        idx = self.list.index if self.list else 0
        self.list = ui.Menu([(db.ITEMS[k]["name"], gold >= db.ITEMS[k]["price"], f"{db.ITEMS[k]['price']}G")
                             for k in self.keys], (8, 80, 260, 180), row_h=16)
        self.list.index = min(idx, max(0, len(self.keys) - 1))
        self.list._fix_scroll()

    def build_sell(self):
        d = self._data()
        items = sorted([(k, v) for k, v in d["inv"].items()
                        if _s_int(db.ITEMS[k].get("price"), 0) > 0],
                       key=lambda kv: db.ITEMS[kv[0]]["name"])
        self.keys = [k for k, _ in items]
        idx = self.list.index if self.list else 0
        self.list = ui.Menu([(f"{db.ITEMS[k]['name']} x{n}", True, f"{db.ITEMS[k]['price'] // 2}G")
                             for k, n in items], (8, 80, 260, 180), row_h=16)
        self.list.index = min(idx, max(0, len(self.keys) - 1))
        self.list._fix_scroll()

    def sync(self):
        if self.mode == "buy":
            self.build_buy()
        elif self.mode == "sell":
            self.build_sell()
            if self.keys:
                have = max(1, self._data()["inv"].get(self.keys[self.list.index], 1))
                self.qty = max(1, min(self.qty, have))
            else:
                self.qty = 1

    def _close(self):
        self.client.conn.send({"t": "shop_close"})
        self.game.pop()

    def handle_event(self, ev):
        a = self.game.audio
        if self.mode is None:
            r = self.top.handle(ev, a)
            if not r:
                return
            if r[0] == "cancel" or (r[0] == "select" and r[1] == 2):
                self._close()
            elif r[0] == "select":
                self.mode = "buy" if r[1] == 0 else "sell"
                self.qty = 1
                self.build_buy() if self.mode == "buy" else self.build_sell()
            return
        d = key_dir(ev)
        if d and d[0] and self.keys:
            self.qty = max(1, min(99, self.qty + d[0]))
            if self.mode == "sell":
                have = max(1, self._data()["inv"].get(self.keys[self.list.index], 1))
                self.qty = min(self.qty, have)
            a.sfx("cursor")
            return
        if not self.keys:
            if is_cancel(ev):
                self.mode = None
                self.list = None
                a.sfx("cancel")
            return
        r = self.list.handle(ev, a)
        if not r:
            return
        if r[0] == "move":
            self.qty = 1
        elif r[0] == "cancel":
            self.mode = None
            self.list = None
        elif r[0] == "select" and self.keys:
            key = self.keys[r[1]]
            if self.mode == "buy":
                self.client.conn.send({"t": "buy", "item": key, "n": self.qty})
            else:
                self.client.conn.send({"t": "sell", "item": key, "n": self.qty})
            a.sfx("confirm")

    def draw(self, surf):
        d = self._data()
        self.top.draw(surf, active=self.mode is None)
        box = pygame.Rect(116, 8, S.VIEW_W - 124, 66)
        ui.window(surf, box)
        ui.text(surf, d["msg"], (box.x + 10, box.y + 10))
        ui.text(surf, f"Gold: {d['gold']}", (box.right - 10, box.y + 44), S.UI_HILITE, 14, right=True)
        if not self.list:
            return
        self.list.draw(surf)
        info = pygame.Rect(276, 80, S.VIEW_W - 284, 180)
        ui.window(surf, info)
        if self.keys:
            key = self.keys[self.list.index]
            it = db.ITEMS[key]
            ui.text(surf, it["name"], (info.x + 10, info.y + 8), S.UI_HILITE, 14)
            ui.text(surf, f"Owned: {d['inv'].get(key, 0)}", (info.x + 10, info.y + 26), S.UI_DIM, 12)
            y = info.y + 44
            if it["type"] in ("weapon", "armor", "acc"):
                stat_txt = ", ".join(f"{k.upper()} +{v}" for k, v in it.get("stats", {}).items())
                users = [db.CLASSES[c]["name"] for c in db.CLASSES if it.get("cat") in db.CLASSES[c]["gear"]]
                for ln in ui.wrap(stat_txt, info.width - 20, 12)[:3]:
                    ui.text(surf, ln, (info.x + 10, y), S.UI_TEXT, 12)
                    y += 15
                if users:
                    ui.text(surf, "For: " + "/".join(users), (info.x + 10, y), S.UI_DIM, 12)
            else:
                for ln in ui.wrap(it.get("desc", ""), info.width - 20, 12)[:5]:
                    ui.text(surf, ln, (info.x + 10, y), S.UI_TEXT, 12)
                    y += 15
            price = it["price"] if self.mode == "buy" else it["price"] // 2
            ui.text(surf, f"Qty < {self.qty} >   Total {price * self.qty}G", (info.x + 10, info.bottom - 22),
                    S.UI_HILITE, 13)
        else:
            ui.text(surf, "Nothing here.", (info.x + 10, info.y + 12), S.UI_DIM, 13)
        desc = pygame.Rect(8, 266, S.VIEW_W - 16, 46)
        ui.window(surf, desc)
        ui.text(surf, "Up/Down: choose   Left/Right: quantity   Z: confirm   X: back", (desc.x + 10, desc.y + 14),
                S.UI_DIM, 12)


class ClientItemsScene(Scene):
    overlay = True

    def __init__(self, game, client):
        super().__init__(game)
        self.client = client
        self.keys = []
        self.list = ui.Menu([], (16, 36, 260, 224), row_h=16)
        self.sync()

    def _data(self):
        return _clean_inv(self.client.inv_data, self.client.me_char.name, self.client.cls)

    def sync(self):
        d = self._data() or {"items": {}}
        items = sorted([(k, v) for k, v in d["items"].items()
                        if db.ITEMS[k]["type"] == "consumable" and not db.ITEMS[k].get("battle_only")],
                       key=lambda kv: db.ITEMS[kv[0]]["name"])
        self.keys = [k for k, _ in items]
        idx = self.list.index
        self.list.set_options([(db.ITEMS[k]["name"], True, f"x{n}") for k, n in items])
        self.list.index = min(idx, max(0, len(self.keys) - 1))
        self.list._fix_scroll()

    def handle_event(self, ev):
        a = self.game.audio
        if not self.keys:
            if is_cancel(ev):
                a.sfx("cancel")
                self.game.pop()
            return
        r = self.list.handle(ev, a)
        if not r:
            return
        if r[0] == "cancel":
            self.game.pop()
        elif r[0] == "select":
            key = self.keys[r[1]]
            self.client.conn.send({"t": "use", "item": key})

    def draw(self, surf):
        d = self._data()
        top = pygame.Rect(16, 8, S.VIEW_W - 32, 24)
        ui.window(surf, top)
        title = f"ITEMS - {d['name']}" if d else "ITEMS (loading...)"
        ui.text(surf, title, (top.x + 10, top.y + 5), S.UI_HILITE, 13)
        if d:
            ui.text(surf, f"Gold: {d['gold']}", (top.right - 10, top.y + 5), S.UI_HILITE, 13, right=True)
        self.list.draw(surf)
        info = pygame.Rect(284, 36, S.VIEW_W - 300, 224)
        ui.window(surf, info)
        if self.keys:
            it = db.ITEMS[self.keys[self.list.index]]
            ui.text(surf, it["name"], (info.x + 10, info.y + 10), S.UI_HILITE, 14)
            y = info.y + 32
            for ln in ui.wrap(it.get("desc", ""), info.width - 20, 12)[:6]:
                ui.text(surf, ln, (info.x + 10, y), S.UI_TEXT, 12)
                y += 15
        else:
            ui.text(surf, "No usable items." if d else "Waiting for host...", (info.x + 10, info.y + 12), S.UI_DIM, 13)
        ui.text(surf, "Z: use   X: back", (24, 270), S.UI_DIM, 12)


class ClientEquipScene(Scene):
    overlay = True
    SLOTS = [("weapon", "Weapon"), ("armor", "Armor"), ("acc", "Accessory")]

    def __init__(self, game, client):
        super().__init__(game)
        self.client = client
        self.slots = ui.Menu(["Weapon", "Armor", "Accessory"], (16, 36, 220, 96), row_h=24)
        self.choose = None
        self.choice_keys = []
        self.sync()

    def _data(self):
        return _clean_inv(self.client.inv_data, self.client.me_char.name, self.client.cls)

    def _options_for(self, slot):
        d = self._data()
        if not d:
            return []
        gear = db.CLASSES[d["cls"]]["gear"]
        out = []
        for k, n in sorted(d["items"].items(), key=lambda kv: db.ITEMS[kv[0]]["name"]):
            if n > 0 and db.ITEMS[k]["type"] == slot and db.ITEMS[k].get("cat") in gear:
                out.append(k)
        return out

    def sync(self):
        if self.choose is not None:
            self._open_slot(self.SLOTS[self.slots.index][0])

    def _open_slot(self, slot):
        opts = self._options_for(slot)
        d = self._data() or {"equip": {}}
        cur = d["equip"].get(slot)
        self.choice_keys = opts + (["__none__"] if slot != "weapon" and cur else [])
        labels = [(db.ITEMS[k]["name"], True, "") if k != "__none__" else ("- Unequip -", True, "")
                  for k in self.choice_keys]
        if labels:
            self.choose = ui.Menu(labels, (244, 36, S.VIEW_W - 260, 200), row_h=18)
        else:
            self.choose = None

    def handle_event(self, ev):
        a = self.game.audio
        if self.choose is not None:
            r = self.choose.handle(ev, a)
            if not r:
                return
            if r[0] == "cancel":
                self.choose = None
            elif r[0] == "select":
                slot = self.SLOTS[self.slots.index][0]
                key = self.choice_keys[r[1]]
                self.client.conn.send({"t": "equip", "slot": slot, "item": None if key == "__none__" else key})
                self.choose = None
            return
        r = self.slots.handle(ev, a)
        if not r:
            return
        if r[0] == "cancel":
            self.game.pop()
        elif r[0] == "select":
            slot = self.SLOTS[r[1]][0]
            self._open_slot(slot)
            if self.choose is None:
                a.sfx("buzz")

    def draw(self, surf):
        d = self._data()
        top = pygame.Rect(16, 8, S.VIEW_W - 32, 24)
        ui.window(surf, top)
        title = f"EQUIPMENT - {d['name']}" if d else "EQUIPMENT (loading...)"
        ui.text(surf, title, (top.x + 10, top.y + 5), S.UI_HILITE, 13)
        eq = d["equip"] if d else {}
        ui.window(surf, self.slots.rect)
        for i, (slot, label) in enumerate(self.SLOTS):
            y = self.slots.rect.y + 8 + i * 24
            it = eq.get(slot)
            name = db.ITEMS[it]["name"] if it and it in db.ITEMS else "- None -"
            ui.text(surf, label, (self.slots.rect.x + 20, y), S.UI_DIM, 13)
            ui.text(surf, name, (self.slots.rect.x + 90, y), S.UI_TEXT, 13)
            if i == self.slots.index and self.choose is None:
                ui.cursor(surf, self.slots.rect.x + 8, y + 3)
        if self.choose is not None:
            self.choose.draw(surf)
        else:
            info = pygame.Rect(244, 36, S.VIEW_W - 260, 96)
            ui.window(surf, info)
            ui.text(surf, "Z: change slot   X: back", (info.x + 10, info.y + 12), S.UI_DIM, 12)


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
        self.snap_prev = None
        self.since_snap = 0.0
        self._snap_age = 0.0
        self.snap_interval = 0.05
        self.hud = None
        self.pid = None
        self.cls = "mage"
        self.flags = set()
        self.opened = set()
        self.inv = {}
        self.party_ids = []
        self.quests = {}
        self.me_char = _Char(name, [])
        self.mode = "campaign"
        self.say = None
        self.dlg = None
        self.choice = None
        self.shop_data = None
        self.inv_data = None
        self.notice = None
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
        chk = _FlagCheck(self.flags, self.inv, self.party_ids, self.quests)
        return [e for e in m["entities"] if chk.check(e.get("show"))]

    def _reset_remote_ui(self, pop_all=False):
        self.dlg = None
        self.choice = None
        self.shop_data = None
        if pop_all:
            while self.game.scene is not self and len(self.game.stack) > 1:
                self.game.pop()
        elif self.game.find(ClientShopScene):
            while self.game.scene is not self and len(self.game.stack) > 1:
                self.game.pop()

    def handle_event(self, ev):
        if ev.type != pygame.KEYDOWN:
            return
        if self.ended:
            if is_confirm(ev) or is_cancel(ev):
                self.leave(self.ended)
            return
        if self.show_map:
            if ev.key in (pygame.K_m, pygame.K_x, pygame.K_ESCAPE, pygame.K_z, pygame.K_RETURN):
                self.show_map = False
            return
        if self.choice is not None:
            d = key_dir(ev)
            if d and d[1]:
                self.choice["index"] = (self.choice["index"] + d[1]) % len(self.choice["options"])
                self.game.audio.sfx("cursor")
            elif is_confirm(ev):
                self.conn.send({"t": "choice_pick", "id": self.choice["id"], "index": self.choice["index"]})
                self.game.audio.sfx("confirm")
                self.choice = None
            elif is_cancel(ev):
                self.conn.send({"t": "choice_pick", "id": self.choice["id"], "index": len(self.choice["options"]) - 1})
                self.game.audio.sfx("cancel")
                self.choice = None
            return
        if self.dlg is not None:
            if is_confirm(ev) or is_cancel(ev) or ev.key in ATTACK_KEYS:
                self.conn.send({"t": "dlg_next", "id": self.dlg["id"]})
                self.game.audio.sfx("confirm")
                self.dlg = None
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
        self.since_snap += dt
        self._snap_age += dt
        for msg in self.conn.recv_all():
            self.timeout = 0.0
            t = msg.get("t")
            if t == "welcome":
                self.pid = msg["pid"]
                self.mode = msg.get("mode", "campaign")
                wcls = msg.get("cls")
                if isinstance(wcls, str) and wcls in db.CLASSES:
                    self.cls = wcls
                self.me_char = _Char(_s_str(msg.get("name"), self.me_char.name), msg.get("spells", []))
                self.status = ""
            elif t == "snap":
                had_snap = self.snap is not None
                same_map = had_snap and self.snap.get("map") == msg.get("map")
                if had_snap and not same_map:
                    self._reset_remote_ui(pop_all=False)
                if same_map and 0.01 <= self._snap_age <= 0.5:
                    self.snap_interval = self.snap_interval * 0.7 + self._snap_age * 0.3
                self.snap_prev = self.snap if same_map else None
                self.snap = msg
                self.since_snap = 0.0
                self._snap_age = 0.0
                self.hud = msg.get("hud")
                if "flags" in msg:
                    self.flags = set(msg["flags"])
                    self.opened = set(msg.get("opened", []))
                    self.inv = msg.get("inv", {})
                    if isinstance(msg.get("party_ids"), list):
                        self.party_ids = [h for h in msg["party_ids"] if isinstance(h, str)]
                    if isinstance(msg.get("quests"), dict):
                        self.quests = dict(msg["quests"])
                self.view.add_events(msg.get("ev", []))
                m = get_map(msg["map"])
                if self.music != m["music"]:
                    self.music = m["music"]
                    self.game.audio.music(self.music)
                if msg.get("banner"):
                    self.banner = msg["banner"]
            elif t == "ui_reset":
                self._reset_remote_ui(pop_all=False)
            elif t == "say":
                who = _s_str(msg.get("who")) if msg.get("who") is not None else None
                self.say = [who, _s_str(msg.get("text")), 4.5]
            elif t == "dlg":
                self.choice = None
                who = _s_str(msg.get("who")) if msg.get("who") is not None else None
                self.dlg = {"id": msg.get("id"), "who": who, "text": _s_str(msg.get("text"))}
            elif t == "choice":
                opts = msg.get("options")
                if isinstance(opts, list) and opts:
                    self.dlg = None
                    who = _s_str(msg.get("who")) if msg.get("who") is not None else None
                    self.choice = {"id": msg.get("id"), "who": who,
                                   "prompt": _s_str(msg.get("prompt")),
                                   "options": [_s_str(o) for o in opts], "index": 0}
            elif t == "shop":
                self.shop_data = _clean_shop(msg)
                sc = self.game.find(ClientShopScene)
                if sc:
                    sc.sync()
                else:
                    self.game.push(ClientShopScene(self.game, self))
            elif t == "shop_err":
                self.shop_data = None
                if self.game.find(ClientShopScene):
                    while self.game.scene is not self and len(self.game.stack) > 1:
                        self.game.pop()
                self.notice = [_s_str(msg.get("msg"), "No shop nearby."), 3.0]
                self.game.audio.sfx("buzz")
            elif t == "inv":
                self.inv_data = msg
                for cls in (ClientItemsScene, ClientEquipScene):
                    sc = self.game.find(cls)
                    if sc:
                        sc.sync()
            elif t in ("end", "full", "_closed"):
                reason = _s_str(msg.get("reason")) or ("The game is full." if t == "full" else "Disconnected from host.")
                self._reset_remote_ui(pop_all=True)
                if not self.ended:
                    self.ended = reason
        if self.say:
            self.say[2] -= dt
            if self.say[2] <= 0:
                self.say = None
        if self.notice:
            self.notice[1] -= dt
            if self.notice[1] <= 0:
                self.notice = None
        if getattr(self, "banner", None):
            self.banner[1] -= dt
        top = self.game.scene is self
        if top and not self.ended and not self.show_map and self.dlg is None and self.choice is None:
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
            self._reset_remote_ui(pop_all=True)
            self.ended = "Lost connection to the host."

    def draw(self, surf):
        if not self.snap or self.pid is None:
            from .title import draw_sea_backdrop
            draw_sea_backdrop(surf, pygame.time.get_ticks() / 1000)
            ui.text(surf, self.ended or self.status, (S.VIEW_W // 2, S.VIEW_H // 2), S.UI_HILITE, 16, center=True)
            return
        statics = self.statics()
        alpha = min(1.0, self.since_snap / max(0.01, self.snap_interval))
        snap = interp_snapshot(self.snap_prev, self.snap, alpha)
        self.view.draw(surf, snap, self.pid, self.hud, statics, self.opened, getattr(self, "banner", None))
        if snap.get("mode") == "arena":
            heroes = sorted([a for a in snap["actors"] if a[1] == 0], key=lambda a: -a[14])
            r = pygame.Rect(S.VIEW_W - 120, 18, 114, 10 + 12 * len(heroes))
            ui.window(surf, r, 200)
            for i, a in enumerate(heroes):
                ui.text(surf, a[10][:10], (r.x + 6, r.y + 4 + i * 12), S.UI_HILITE if a[13] == self.pid else S.UI_TEXT, 10)
                ui.text(surf, str(a[14]), (r.right - 6, r.y + 4 + i * 12), S.UI_TEXT, 10, right=True)
            if snap.get("winner"):
                ui.text(surf, f"{snap['winner']} WINS!", (S.VIEW_W // 2, 60), S.UI_HILITE, 22, center=True)
        if self.choice is not None:
            box = pygame.Rect(8, S.VIEW_H - 112, S.VIEW_W - 16, 70)
            ui.window(surf, box, 230)
            if self.choice["who"]:
                ui.text(surf, self.choice["who"], (box.x + 10, box.y + 6), S.UI_HILITE, 12)
            for i, ln in enumerate(ui.wrap(self.choice["prompt"], box.width - 20, 13)[:3]):
                ui.text(surf, ln, (box.x + 10, box.y + 22 + i * 15), S.UI_TEXT, 13)
            opts = self.choice["options"]
            ch_h = 12 + len(opts) * 18
            ch_box = pygame.Rect(S.VIEW_W - 168, box.y - ch_h - 6, 160, ch_h)
            ui.window(surf, ch_box, 235)
            for i, opt in enumerate(opts):
                y = ch_box.y + 6 + i * 18
                ui.text(surf, opt, (ch_box.x + 22, y), S.UI_HILITE if i == self.choice["index"] else S.UI_TEXT, 13)
                if i == self.choice["index"]:
                    ui.cursor(surf, ch_box.x + 8, y + 3)
        elif self.dlg is not None:
            box = pygame.Rect(8, S.VIEW_H - 112, S.VIEW_W - 16, 70)
            ui.window(surf, box, 230)
            if self.dlg["who"]:
                ui.text(surf, self.dlg["who"], (box.x + 10, box.y + 6), S.UI_HILITE, 12)
            for i, ln in enumerate(ui.wrap(self.dlg["text"], box.width - 20, 13)[:3]):
                ui.text(surf, ln, (box.x + 10, box.y + 22 + i * 15), S.UI_TEXT, 13)
            ui.text(surf, "Z: next", (box.right - 10, box.bottom - 14), S.UI_DIM, 10, right=True)
        elif self.say:
            box = pygame.Rect(8, S.VIEW_H - 112, S.VIEW_W - 16, 70)
            ui.window(surf, box, 220)
            if self.say[0]:
                ui.text(surf, self.say[0], (box.x + 10, box.y + 6), S.UI_HILITE, 12)
            for i, ln in enumerate(ui.wrap(self.say[1], box.width - 20, 13)[:3]):
                ui.text(surf, ln, (box.x + 10, box.y + 22 + i * 15), S.UI_TEXT, 13)
        if self.notice:
            nb = pygame.Rect(S.VIEW_W // 2 - 110, 26, 220, 24)
            ui.window(surf, nb, 220)
            ui.text(surf, self.notice[0], (nb.centerx, nb.y + 5), S.UI_HILITE, 12, center=True)
        if self.show_map:
            self.view.draw_minimap(surf, snap, self.pid, statics)
        if self.ended:
            box = pygame.Rect(80, 120, S.VIEW_W - 160, 70)
            ui.window(surf, box)
            ui.text(surf, self.ended, (box.centerx, box.y + 18), S.UI_HILITE, 14, center=True)
            ui.text(surf, "Press Z to return to the title", (box.centerx, box.y + 42), S.UI_DIM, 11, center=True)


class _FlagCheck:
    """Evaluates map show-conditions on a client from the host's flag list."""

    def __init__(self, flags, inv, party_ids=(), quests=None):
        from ..state import Character, GameState
        self.gs = GameState()
        self.gs.flags = set(flags)
        self.gs.inventory = dict(inv)
        if party_ids:
            self.gs.party = [Character(h) for h in party_ids if h in db.HEROES]
        self.gs.quests = dict(quests or {})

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
                hosting = net.Host(bind=net.LAN)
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
