"""Spellcraft: combine element runes, a shape and modifiers into custom spells for each hero."""
import pygame

from .. import settings as S, spells as SP, ui
from ..engine import Scene, is_confirm, is_cancel, key_dir

ROWS = ["Element 1", "Element 2", "Shape", "Modifier 1", "Modifier 2", "Save Spell", "Clear Slot"]


class SpellcraftScene(Scene):
    overlay = True

    def __init__(self, game, chars, on_save=None, unlocked=None):
        super().__init__(game)
        self.chars = chars if isinstance(chars, list) else [chars]
        self.ci = 0
        self.on_save = on_save
        self.fixed_unlocked = unlocked
        self.slot = 0
        self.mode = "slots"
        self.row = 0
        self.draft = None
        self.msg = ""

    @property
    def char(self):
        return self.chars[self.ci]

    def unlocked(self):
        if self.fixed_unlocked is not None:
            return self.fixed_unlocked
        return SP.unlocked(self.game.state.has)

    def start_edit(self):
        u = self.unlocked()
        cur = self.char.spells[self.slot]
        if cur:
            self.draft = {"els": list(cur["els"]) + [None] * (2 - len(cur["els"])), "shape": cur["shape"],
                          "mods": list(cur.get("mods", [])) + [None] * (2 - len(cur.get("mods", [])))}
        else:
            self.draft = {"els": [u["element"][0] if u["element"] else "fire", None],
                          "shape": u["shape"][0] if u["shape"] else "bolt", "mods": [None, None]}
        self.mode = "edit"
        self.row = 0
        self.msg = ""

    def options(self, row):
        u = self.unlocked()
        d = self.draft
        if row == 0:
            return u["element"]
        if row == 1:
            return [None] + [e for e in u["element"] if e != d["els"][0]]
        if row == 2:
            return u["shape"]
        if row == 3:
            return [None] + u["mod"]
        if row == 4:
            return [None] + [m for m in u["mod"] if m != d["mods"][0]]
        return []

    def get(self, row):
        d = self.draft
        return [d["els"][0], d["els"][1], d["shape"], d["mods"][0], d["mods"][1]][row]

    def set(self, row, v):
        d = self.draft
        if row == 0:
            d["els"][0] = v
            if d["els"][1] == v:
                d["els"][1] = None
        elif row == 1:
            d["els"][1] = v
        elif row == 2:
            d["shape"] = v
        elif row == 3:
            d["mods"][0] = v
            if d["mods"][1] == v:
                d["mods"][1] = None
        elif row == 4:
            d["mods"][1] = v

    def draft_def(self):
        d = self.draft
        return SP.make([e for e in d["els"] if e], d["shape"], [m for m in d["mods"] if m])

    def handle_event(self, ev):
        a = self.game.audio
        d = key_dir(ev)
        if self.mode == "slots":
            if d and d[1]:
                self.slot = (self.slot + d[1]) % 4
                a.sfx("cursor")
            elif d and d[0] and len(self.chars) > 1:
                self.ci = (self.ci + d[0]) % len(self.chars)
                a.sfx("cursor")
            elif is_confirm(ev):
                a.sfx("confirm")
                self.start_edit()
            elif is_cancel(ev):
                a.sfx("cancel")
                self.game.pop()
            return
        if d and d[1]:
            self.row = (self.row + d[1]) % len(ROWS)
            a.sfx("cursor")
        elif d and d[0] and self.row < 5:
            opts = self.options(self.row)
            if opts:
                cur = self.get(self.row)
                i = opts.index(cur) if cur in opts else 0
                self.set(self.row, opts[(i + d[0]) % len(opts)])
                a.sfx("cursor")
        elif is_confirm(ev):
            if self.row == 5:
                spell = self.draft_def()
                if SP.compile_spell(spell):
                    self.char.spells[self.slot] = spell
                    a.sfx("save")
                    self.mode = "slots"
                    if self.on_save:
                        self.on_save(self.char)
                else:
                    a.sfx("buzz")
            elif self.row == 6:
                self.char.spells[self.slot] = None
                a.sfx("cancel")
                self.mode = "slots"
                if self.on_save:
                    self.on_save(self.char)
            else:
                self.row = min(self.row + 1, 5)
                a.sfx("cursor")
        elif is_cancel(ev):
            a.sfx("cancel")
            self.mode = "slots"

    def draw(self, surf):
        left = pygame.Rect(8, 8, 176, S.VIEW_H - 16)
        ui.window(surf, left)
        title = f"< {self.char.name} >" if len(self.chars) > 1 else self.char.name
        ui.text(surf, title, (left.centerx, left.y + 8), S.UI_HILITE, 14, center=True)
        ui.text(surf, "SPELLBOOK", (left.centerx, left.y + 26), S.UI_DIM, 11, center=True)
        for i in range(4):
            y = left.y + 46 + i * 46
            r = pygame.Rect(left.x + 8, y, left.width - 16, 40)
            pygame.draw.rect(surf, (40, 46, 100) if i == self.slot else (28, 32, 70), r, border_radius=4)
            if i == self.slot:
                pygame.draw.rect(surf, S.UI_HILITE, r, 1, border_radius=4)
            c = SP.compile_spell(self.char.spells[i])
            ui.text(surf, f"{i + 1}", (r.x + 6, r.y + 4), S.UI_DIM, 11)
            if c:
                ui.text(surf, c["name"][:22], (r.x + 18, r.y + 4), c["color"], 11)
                ui.text(surf, f"{c['cost']} MP   cd {c['cd']}s", (r.x + 18, r.y + 20), S.UI_TEXT, 10)
            else:
                ui.text(surf, "- empty -", (r.x + 18, r.y + 12), S.UI_DIM, 11)
        ui.text(surf, "Z edit  X back", (left.centerx, left.bottom - 18), S.UI_DIM, 10, center=True)
        right = pygame.Rect(192, 8, S.VIEW_W - 200, S.VIEW_H - 16)
        ui.window(surf, right)
        if self.mode != "edit":
            u = self.unlocked()
            ui.text(surf, "Runes you know", (right.x + 12, right.y + 10), S.UI_HILITE, 14)
            y = right.y + 32
            for kind, label, table in (("element", "Elements", SP.ELEMENTS), ("shape", "Shapes", SP.SHAPES),
                                       ("mod", "Modifiers", SP.MODS)):
                names = ", ".join(table[k]["name"] for k in u[kind]) or "none yet"
                for ln in ui.wrap(f"{label}: {names}", right.width - 24, 12):
                    ui.text(surf, ln, (right.x + 12, y), S.UI_TEXT, 12)
                    y += 15
                y += 4
            y += 6
            ui.text(surf, "Hybrids (combine two elements):", (right.x + 12, y), S.UI_DIM, 11)
            y += 14
            known = [(sorted(k), v[0]) for k, v in SP.HYBRIDS.items() if all(e in u["element"] for e in k)]
            for pair, name in known[:9]:
                ui.text(surf, f"{SP.ELEMENTS[pair[0]]['name']} + {SP.ELEMENTS[pair[1]]['name']} = {name}",
                        (right.x + 16, y), (200, 220, 255), 11)
                y += 13
            if not known:
                ui.text(surf, "Find more element runes to discover hybrids.", (right.x + 16, y), S.UI_DIM, 11)
            return
        ui.text(surf, f"Crafting slot {self.slot + 1}", (right.x + 12, right.y + 8), S.UI_HILITE, 14)
        for i, label in enumerate(ROWS):
            y = right.y + 30 + i * 18
            active = i == self.row
            if i < 5:
                v = self.get(i)
                table = SP.ELEMENTS if i < 2 else (SP.SHAPES if i == 2 else SP.MODS)
                val = table[v]["name"] if v else "(none)"
                ui.text(surf, label, (right.x + 22, y), S.UI_TEXT if active else S.UI_DIM, 13)
                ui.text(surf, f"< {val} >" if active else val, (right.x + 200, y), S.UI_HILITE if active else S.UI_TEXT,
                        13, center=True)
            else:
                ui.text(surf, label, (right.x + 22, y + 4), (140, 255, 160) if i == 5 else (255, 150, 150), 13)
            if active:
                ui.cursor(surf, right.x + 10, y + 3 + (4 if i >= 5 else 0))
        c = SP.compile_spell(self.draft_def())
        box = pygame.Rect(right.x + 8, right.y + 166, right.width - 16, right.height - 174)
        pygame.draw.rect(surf, (24, 28, 64), box, border_radius=4)
        if c:
            ui.text(surf, c["name"], (box.x + 8, box.y + 6), c["color"], 14)
            ui.text(surf, f"MP {c['cost']}    Cooldown {c['cd']}s", (box.x + 8, box.y + 24), S.UI_TEXT, 12)
            y = box.y + 40
            for ln in ui.wrap(SP.describe(c), box.width - 16, 12)[:3]:
                ui.text(surf, ln, (box.x + 8, y), (200, 230, 255), 12)
                y += 14
            hint = ""
            if self.row == 2:
                hint = SP.SHAPES[self.draft["shape"]]["desc"]
            elif self.row in (3, 4) and self.get(self.row):
                hint = SP.MODS[self.get(self.row)]["desc"]
            if hint:
                ui.text(surf, hint, (box.x + 8, box.bottom - 16), S.UI_DIM, 11)
        ui.text(surf, "Up/Down row  Left/Right change  Z confirm  X back", (right.centerx, right.bottom - 4 - 12),
                S.UI_DIM, 10, center=True)
