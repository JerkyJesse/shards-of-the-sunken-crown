"""Shop (buy/sell) and save/load slot screens."""
import pygame

from .. import db, settings as S, ui
from ..engine import Scene, key_dir
from .. import state as statemod


class ShopScene(Scene):
    overlay = True

    def __init__(self, game, shop_id):
        super().__init__(game)
        self.st = game.state
        self.stock = db.SHOPS[shop_id]
        self.mode = None
        self.top = ui.Menu(["Buy", "Sell", "Leave"], (8, 8, 100, 66), row_h=18)
        self.list = None
        self.qty = 1
        self.msg = "Welcome! Take a look."

    def build_buy(self):
        self.keys = list(self.stock)
        self.list = ui.Menu([(db.ITEMS[k]["name"], self.st.gold >= db.ITEMS[k]["price"], f"{db.ITEMS[k]['price']}G")
                             for k in self.keys], (8, 80, 260, 180), row_h=16)

    def build_sell(self):
        items = [(k, n) for k, n in self.st.items_of("consumable", "weapon", "armor", "acc")
                 if db.ITEMS[k].get("price", 0) > 0]
        self.keys = [k for k, _ in items]
        idx = self.list.index if self.list else 0
        self.list = ui.Menu([(f"{db.ITEMS[k]['name']} x{n}", True, f"{db.ITEMS[k]['price'] // 2}G")
                             for k, n in items], (8, 80, 260, 180), row_h=16)
        self.list.index = min(idx, max(0, len(self.keys) - 1))
        self.list._fix_scroll()

    def handle_event(self, ev):
        a = self.game.audio
        if self.mode is None:
            r = self.top.handle(ev, a)
            if not r:
                return
            if r[0] == "cancel" or (r[0] == "select" and r[1] == 2):
                self.game.pop()
            elif r[0] == "select":
                self.mode = "buy" if r[1] == 0 else "sell"
                self.qty = 1
                self.build_buy() if self.mode == "buy" else self.build_sell()
                self.msg = "What would you like?" if self.mode == "buy" else "What will you sell?"
            return
        d = key_dir(ev)
        if d and d[0] and self.keys:
            self.qty = max(1, min(99, self.qty + d[0] * (1 if self.mode == "buy" else 1)))
            if self.mode == "sell":
                self.qty = min(self.qty, self.st.count(self.keys[self.list.index]))
            a.sfx("cursor")
            return
        r = self.list.handle(ev, a)
        if not r:
            return
        if r[0] == "move":
            self.qty = 1
        elif r[0] == "cancel":
            self.mode = None
            self.list = None
            self.msg = "Anything else?"
        elif r[0] == "select" and self.keys:
            key = self.keys[r[1]]
            it = db.ITEMS[key]
            if self.mode == "buy":
                cost = it["price"] * self.qty
                if self.st.gold >= cost:
                    self.st.gold -= cost
                    self.st.add_item(key, self.qty)
                    a.sfx("buy")
                    self.msg = f"Bought {self.qty} {it['name']}. Thank you!"
                else:
                    a.sfx("buzz")
                    self.msg = "You can't afford that."
                self.build_buy()
                self.list.index = r[1]
                self.list._fix_scroll()
            else:
                n = min(self.qty, self.st.count(key))
                self.st.gold += it["price"] // 2 * n
                self.st.remove_item(key, n)
                a.sfx("buy")
                self.msg = f"Sold {n} {it['name']} for {it['price'] // 2 * n}G."
                self.qty = 1
                self.build_sell()

    def draw(self, surf):
        self.top.draw(surf, active=self.mode is None)
        box = pygame.Rect(116, 8, S.VIEW_W - 124, 66)
        ui.window(surf, box)
        ui.text(surf, self.msg, (box.x + 10, box.y + 10))
        ui.text(surf, f"Gold: {self.st.gold}", (box.right - 10, box.y + 44), S.UI_HILITE, 14, right=True)
        if not self.list:
            return
        self.list.draw(surf)
        info = pygame.Rect(276, 80, S.VIEW_W - 284, 180)
        ui.window(surf, info)
        if self.keys:
            key = self.keys[self.list.index]
            it = db.ITEMS[key]
            ui.text(surf, it["name"], (info.x + 10, info.y + 8), S.UI_HILITE, 14)
            ui.text(surf, f"Owned: {self.st.count(key)}", (info.x + 10, info.y + 26), S.UI_DIM, 12)
            y = info.y + 44
            if it["type"] in ("weapon", "armor", "acc"):
                slot = {"weapon": "weapon", "armor": "armor", "acc": "acc"}[it["type"]]
                for m in self.st.party:
                    if not m.can_equip(key):
                        ui.text(surf, f"{m.name}: can't equip", (info.x + 10, y), S.UI_DIM, 12)
                    else:
                        cur = m.equip.get(slot)
                        parts = []
                        for stat, v in it["stats"].items():
                            old = db.ITEMS[cur]["stats"].get(stat, 0) if cur else 0
                            dv = v - old
                            parts.append(f"{stat.upper()}{'+' if dv >= 0 else ''}{dv}")
                        txt = " ".join(parts) if cur != key else "equipped"
                        ui.text(surf, f"{m.name}: {txt}", (info.x + 10, y), S.UI_TEXT, 12)
                    y += 16
            else:
                for ln in ui.wrap(it.get("desc", ""), info.width - 20, 12):
                    ui.text(surf, ln, (info.x + 10, y), S.UI_TEXT, 12)
                    y += 15
            price = it["price"] if self.mode == "buy" else it["price"] // 2
            ui.text(surf, f"Qty < {self.qty} >   Total {price * self.qty}G", (info.x + 10, info.bottom - 22),
                    S.UI_HILITE, 13)
        desc = pygame.Rect(8, 266, S.VIEW_W - 16, 46)
        ui.window(surf, desc)
        ui.text(surf, "Up/Down: choose   Left/Right: quantity   Z: confirm   X: back", (desc.x + 10, desc.y + 14),
                S.UI_DIM, 12)


class SaveLoadScene(Scene):
    overlay = True

    def __init__(self, game, mode, host=None):
        super().__init__(game)
        self.mode = mode
        self.host = host
        self.result = None
        self.menu = ui.Menu(["", "", ""], (40, 50, S.VIEW_W - 80, 3 * 60 + 14), row_h=60)
        self.msg = "Save to which slot?" if mode == "save" else "Load which file?"
        self.done_t = 0.0

    def handle_event(self, ev):
        if self.done_t > 0:
            return
        r = self.menu.handle(ev, self.game.audio)
        if not r:
            return
        if r[0] == "cancel":
            if self.host:
                self.host.close()
            self.game.pop()
            return
        if r[0] != "select":
            return
        slot = r[1] + 1
        if self.mode == "save":
            try:
                statemod.save_game(self.game.state, slot)
            except statemod.SaveError:
                self.game.audio.sfx("buzz")
                self.msg = "Save failed"
                return
            self.game.audio.sfx("save")
            self.msg = f"Saved to slot {slot}."
            self.done_t = 0.9
        else:
            if statemod.slot_summary(slot) is None:
                self.game.audio.sfx("buzz")
                return
            try:
                state = statemod.load_game(slot)
            except statemod.SaveError:
                self.game.audio.sfx("buzz")
                self.msg = f"Slot {slot} is corrupt"
                return
            self.game.audio.sfx("save")
            from .play import PlayScene

            def go():
                self.game.state = state
                self.game.reset(PlayScene(self.game, host=self.host))
            self.game.fade_to(go)
            self.result = slot

    def update(self, dt):
        if self.done_t > 0:
            self.done_t -= dt
            if self.done_t <= 0:
                self.game.pop()

    def draw(self, surf):
        top = pygame.Rect(40, 12, S.VIEW_W - 80, 30)
        ui.window(surf, top)
        ui.text(surf, self.msg, (top.centerx, top.y + 7), S.UI_HILITE, 14, center=True)
        ui.window(surf, self.menu.rect)
        from .. import world_data
        for i in range(3):
            y = self.menu.rect.y + 8 + i * 60
            info = statemod.slot_summary(i + 1)
            x = self.menu.rect.x + 24
            ui.text(surf, f"File {i + 1}", (x, y), S.UI_HILITE, 15)
            if info:
                mid = info["map_id"]
                if isinstance(mid, str) and mid in world_data.BUILDERS:
                    mname = world_data.get_map(mid)["name"]
                else:
                    mname = str(mid)
                ui.text(surf, f"Kael  Lv {info['level']}", (x + 70, y), S.UI_TEXT, 14)
                ui.text(surf, mname, (x + 70, y + 18), S.UI_TEXT, 13)
                ui.text(surf, f"Time {statemod.fmt_time(info['time'])}", (self.menu.rect.right - 16, y), S.UI_TEXT,
                        13, right=True)
                ui.text(surf, f"Shards {info['shards']}/5   {info['saved_at']}", (self.menu.rect.right - 16, y + 18),
                        S.UI_DIM, 12, right=True)
            else:
                ui.text(surf, "- Empty -", (x + 70, y + 8), S.UI_DIM, 14)
            if i < 2:
                pygame.draw.line(surf, (90, 90, 140), (self.menu.rect.x + 10, y + 50),
                                 (self.menu.rect.right - 10, y + 50))
            if i == self.menu.index:
                ui.cursor(surf, x - 14, y + 3)
