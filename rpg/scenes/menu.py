"""Pause menu: items, skills, equipment, status, quests, save, options."""
import pygame

from .. import db, settings as S, ui
from ..engine import Scene, is_confirm, is_cancel, key_dir
from ..state import fmt_time

STAT_LABELS = [("atk", "Attack"), ("def", "Defense"), ("mag", "Magic"), ("res", "Resist"), ("agi", "Agility")]


class MenuScene(Scene):
    overlay = True

    def __init__(self, game, play=None):
        super().__init__(game)
        self.st = game.state
        self.play = play
        self.main = ui.Menu(["Items", "Spellcraft", "Equip", "Status", "Quests", "Bestiary", "Save", "Options", "Quit"],
                            (S.VIEW_W - 108, 8, 100, 166), row_h=17)
        self.sub = None

    def handle_event(self, ev):
        if self.sub:
            self.sub.handle_event(ev)
            if self.sub.done:
                self.sub = None
            return
        r = self.main.handle(ev, self.game.audio)
        if not r:
            return
        if r[0] == "cancel":
            self.game.pop()
            return
        if r[0] != "select":
            return
        i = r[1]
        if i == 0:
            self.sub = ItemsPanel(self)
        elif i == 1:
            from .spellcraft import SpellcraftScene
            cb = self.play.on_local_spells if self.play else None
            self.game.push(SpellcraftScene(self.game, list(self.st.party), on_save=cb))
        elif i == 2:
            self.sub = EquipPanel(self)
        elif i == 3:
            self.sub = StatusPanel(self)
        elif i == 4:
            self.sub = QuestPanel(self)
        elif i == 5:
            self.sub = BestiaryPanel(self)
        elif i == 6:
            from .saveload import SaveLoadScene
            self.game.push(SaveLoadScene(self.game, "save"))
        elif i == 7:
            self.sub = OptionsPanel(self)
        elif i == 8:
            from .common import ChoiceScene
            self.quit_choice = ChoiceScene(self.game, "Return to the title screen? Unsaved progress will be lost.",
                                           ["Quit to Title", "Cancel"])
            self.game.push(self.quit_choice)

    def resume(self):
        qc = getattr(self, "quit_choice", None)
        if qc is not None:
            self.quit_choice = None
            if qc.result == 0:
                from .title import TitleScene
                self.game.fade_to(lambda: self.game.reset(TitleScene(self.game)))

    def draw(self, surf):
        if self.sub:
            self.sub.draw(surf)
            return
        party_box = pygame.Rect(8, 8, S.VIEW_W - 124, S.VIEW_H - 16)
        ui.window(surf, party_box)
        for i, m in enumerate(self.st.party):
            y = party_box.y + 12 + i * 70
            from .. import assets
            surf.blit(pygame.transform.scale(assets.sprite(m.sprite, "down", 0), (32, 32)),
                      (party_box.x + 12, y + 4))
            ui.stat_line(surf, m, party_box.x + 56, y, 150)
            ui.text(surf, db.CLASSES[m.cls]["name"], (party_box.x + 224, y), S.UI_DIM, 12)
            ui.text(surf, f"EXP {m.xp}", (party_box.x + 224, y + 14), S.UI_TEXT, 12)
            nxt = m.xp_to_next()
            ui.text(surf, f"Next {nxt}" if nxt else "MAX", (party_box.x + 224, y + 28), S.UI_TEXT, 12)
        self.main.draw(surf)
        info = pygame.Rect(S.VIEW_W - 108, 180, 100, 132)
        ui.window(surf, info)
        ui.text(surf, "Gold", (info.x + 10, info.y + 6), S.UI_DIM, 12)
        ui.text(surf, str(self.st.gold), (info.right - 10, info.y + 18), S.UI_HILITE, 14, right=True)
        ui.text(surf, "Time", (info.x + 10, info.y + 36), S.UI_DIM, 12)
        ui.text(surf, fmt_time(self.st.play_time), (info.right - 10, info.y + 48), S.UI_TEXT, 14, right=True)
        ui.text(surf, "Shards", (info.x + 10, info.y + 68), S.UI_DIM, 12)
        for k in range(5):
            col = (255, 220, 90) if self.st.has(f"shard_{k + 1}") else (60, 60, 80)
            x = info.x + 14 + k * 16
            y = info.y + 86
            pygame.draw.polygon(surf, col, [(x + 5, y), (x + 10, y + 7), (x + 5, y + 14), (x, y + 7)])
        from ..world_data import get_map
        ui.text(surf, get_map(self.st.map_id)["name"], (info.centerx, info.y + 112), S.UI_DIM, 11, center=True)


class Panel:
    def __init__(self, menu):
        self.menu = menu
        self.game = menu.game
        self.st = menu.st
        self.done = False

    def close(self):
        self.done = True


class PartyPicker:
    """Small helper to pick a party member (used by items/skills)."""

    def __init__(self, st, rect, dead_ok=False):
        self.st = st
        self.menu = ui.Menu([m.name for m in st.party], rect, row_h=46)
        self.dead_ok = dead_ok

    def draw(self, surf):
        ui.window(surf, self.menu.rect)
        for i, m in enumerate(self.st.party):
            y = self.menu.rect.y + 8 + i * 46
            ui.stat_line(surf, m, self.menu.rect.x + 20, y, 130, 12)
            if i == self.menu.index:
                ui.cursor(surf, self.menu.rect.x + 7, y + 2)


class ItemsPanel(Panel):
    def __init__(self, menu):
        super().__init__(menu)
        self.tab = 0
        self.list = ui.Menu([], (8, 30, 260, 230), row_h=16)
        self.picker = None
        self.refresh()

    def refresh(self):
        types = ("consumable",) if self.tab == 0 else ("weapon", "armor", "acc") if self.tab == 1 else ("key", "rune")
        self.items = self.st.items_of(*types)
        self.list.set_options([(db.ITEMS[k]["name"], self.tab == 0 and not db.ITEMS[k].get("battle_only"), f"x{n}")
                               for k, n in self.items])

    def handle_event(self, ev):
        if self.picker:
            r = self.picker.menu.handle(ev, self.game.audio)
            if r and r[0] == "select":
                self.use(self.items[self.list.index][0], self.st.party[r[1]])
            elif r and r[0] == "cancel":
                self.picker = None
            return
        d = key_dir(ev)
        if d and d[0]:
            self.tab = (self.tab + d[0]) % 3
            self.list.index = 0
            self.list.scroll = 0
            self.refresh()
            self.game.audio.sfx("cursor")
            return
        r = self.list.handle(ev, self.game.audio)
        if r and r[0] == "cancel":
            self.close()
        elif r and r[0] == "select" and self.items:
            key = self.items[self.list.index][0]
            it = db.ITEMS[key]
            if it["effect"][0] == "heal_all":
                self.use(key, None)
            else:
                self.picker = PartyPicker(self.st, (276, 30, 196, 150))

    def use(self, key, member):
        it = db.ITEMS[key]
        eff, val = it["effect"]
        targets = self.st.party if eff == "heal_all" else [member]
        ok = False
        for m in targets:
            if eff == "revive":
                if not m.alive:
                    m.hp = max(1, int(m.max_hp * val))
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
            elif eff == "cure" and m.status:
                if val == "all":
                    m.status.clear()
                else:
                    m.status.discard(val)
                ok = True
        if ok:
            self.st.remove_item(key)
            self.game.audio.sfx("heal")
        else:
            self.game.audio.sfx("buzz")
        self.refresh()
        if not self.st.has(key):
            self.picker = None

    def draw(self, surf):
        tabs = ["Items", "Equipment", "Key/Runes"]
        for i, t in enumerate(tabs):
            r = pygame.Rect(8 + i * 88, 6, 84, 22)
            ui.window(surf, r)
            ui.text(surf, t, (r.centerx, r.y + 4), S.UI_HILITE if i == self.tab else S.UI_DIM, 13, center=True)
        self.list.draw(surf, active=not self.picker)
        desc = pygame.Rect(8, 266, S.VIEW_W - 16, 46)
        ui.window(surf, desc)
        if self.items:
            it = db.ITEMS[self.items[self.list.index][0]]
            txt = it.get("desc", "")
            if it["type"] in ("weapon", "armor", "acc"):
                txt = ", ".join(f"{k.upper()} +{v}" for k, v in it.get("stats", {}).items())
                users = [db.CLASSES[c]["name"] for c in db.CLASSES if it.get("cat") in db.CLASSES[c]["gear"]]
                txt += "   (" + "/".join(users) + ")"
            ui.text(surf, txt, (desc.x + 10, desc.y + 8))
            if it["type"] == "consumable" and it.get("battle_only"):
                ui.text(surf, "Can only be used in battle.", (desc.x + 10, desc.y + 25), S.UI_DIM, 12)
        else:
            ui.text(surf, "Nothing here.", (desc.x + 10, desc.y + 8), S.UI_DIM)
        ui.text(surf, "< > change tab", (S.VIEW_W - 12, 10), S.UI_DIM, 11, right=True)
        if self.picker:
            self.picker.draw(surf)


class SkillsPanel(Panel):
    def __init__(self, menu):
        super().__init__(menu)
        self.member = 0
        self.list = ui.Menu([], (8, 30, 260, 230), row_h=16)
        self.picker = None
        self.refresh()

    def refresh(self):
        m = self.st.party[self.member]
        self.skills = m.skills()
        self.list.set_options([(db.SKILLS[s]["name"], db.SKILLS[s]["kind"] in ("heal", "cure", "revive")
                                and m.mp >= db.SKILLS[s]["mp"] and m.alive, f"{db.SKILLS[s]['mp']} MP")
                               for s in self.skills])

    def handle_event(self, ev):
        if self.picker:
            r = self.picker.menu.handle(ev, self.game.audio)
            if r and r[0] == "select":
                self.cast(self.skills[self.list.index], self.st.party[r[1]])
            elif r and r[0] == "cancel":
                self.picker = None
            return
        d = key_dir(ev)
        if d and d[0]:
            self.member = (self.member + d[0]) % len(self.st.party)
            self.refresh()
            self.game.audio.sfx("cursor")
            return
        r = self.list.handle(ev, self.game.audio)
        if r and r[0] == "cancel":
            self.close()
        elif r and r[0] == "select":
            sk = db.SKILLS[self.skills[self.list.index]]
            if sk["target"] == "allies":
                self.cast(self.skills[self.list.index], None)
            else:
                self.picker = PartyPicker(self.st, (276, 30, 196, 150))

    def cast(self, sid, target):
        caster = self.st.party[self.member]
        sk = db.SKILLS[sid]
        if caster.mp < sk["mp"] or not caster.alive:
            self.game.audio.sfx("buzz")
            return
        targets = self.st.party if target is None else [target]
        ok = False
        for t in targets:
            if sk["kind"] == "heal" and t.alive and t.hp < t.max_hp:
                t.hp = min(t.max_hp, t.hp + int(sk["power"] * caster.stat("mag") * 2.0) + 10)
                if sk.get("cure"):
                    t.status.clear()
                ok = True
            elif sk["kind"] == "cure" and t.alive and t.status:
                t.status.clear()
                ok = True
            elif sk["kind"] == "revive" and not t.alive:
                t.hp = max(1, int(t.max_hp * sk["power"]))
                ok = True
        if ok:
            caster.mp -= sk["mp"]
            self.game.audio.sfx("heal")
        else:
            self.game.audio.sfx("buzz")
        self.refresh()

    def draw(self, surf):
        m = self.st.party[self.member]
        r = pygame.Rect(8, 6, 260, 22)
        ui.window(surf, r)
        ui.text(surf, f"< {m.name} the {db.CLASSES[m.cls]['name']} >", (r.centerx, r.y + 4), S.UI_HILITE, 13,
                center=True)
        self.list.draw(surf, active=not self.picker)
        desc = pygame.Rect(8, 266, S.VIEW_W - 16, 46)
        ui.window(surf, desc)
        if self.skills:
            sk = db.SKILLS[self.skills[self.list.index]]
            ui.text(surf, sk.get("desc", ""), (desc.x + 10, desc.y + 8))
            ui.text(surf, f"MP {m.mp}/{m.max_mp}", (desc.right - 10, desc.y + 25), S.MP_COL, 12, right=True)
        side = pygame.Rect(276, 190, 196, 70)
        ui.window(surf, side)
        nxt = [(lvl, sid) for lvl, sid in sorted(db.CLASSES[m.cls]["skills"].items()) if lvl > m.level]
        if nxt:
            ui.text(surf, "Next skill:", (side.x + 10, side.y + 8), S.UI_DIM, 12)
            ui.text(surf, f"{db.SKILLS[nxt[0][1]]['name']} at Lv{nxt[0][0]}", (side.x + 10, side.y + 26), S.UI_TEXT, 13)
        else:
            ui.text(surf, "All skills mastered.", (side.x + 10, side.y + 8), S.UI_DIM, 12)
        if self.picker:
            self.picker.draw(surf)


class EquipPanel(Panel):
    SLOTS = [("weapon", "Weapon"), ("armor", "Armor"), ("acc", "Accessory")]
    WEIGHTS = {"warrior": {"atk": 2.0, "def": 1.2, "hp": 0.2, "agi": 0.8, "res": 0.6, "mag": 0.1, "mp": 0.1},
               "mage": {"mag": 2.0, "res": 1.0, "mp": 0.5, "def": 0.8, "hp": 0.2, "agi": 0.6, "atk": 0.1},
               "cleric": {"mag": 1.4, "def": 1.2, "res": 1.2, "atk": 1.0, "mp": 0.4, "hp": 0.2, "agi": 0.5}}

    def __init__(self, menu):
        super().__init__(menu)
        self.member = 0
        self.slots = ui.Menu([s[1] for s in self.SLOTS] + ["Optimize"], (8, 30, 220, 84), row_h=17)
        self.choose = None

    def score(self, m, item):
        if not item:
            return 0.0
        w = self.WEIGHTS[m.cls]
        return sum(w.get(k, 0) * v for k, v in db.ITEMS[item].get("stats", {}).items())

    def optimize(self):
        m = self.st.party[self.member]
        for slot, _ in self.SLOTS:
            best = max(self.options_for(slot), key=lambda k: self.score(m, k), default=None)
            cur = m.equip.get(slot)
            if best and self.score(m, best) > self.score(m, cur):
                self.st.remove_item(best)
                if cur:
                    self.st.add_item(cur)
                m.equip[slot] = best
        m.clamp()
        self.game.audio.sfx("confirm")

    def options_for(self, slot):
        m = self.st.party[self.member]
        types = {"weapon": "weapon", "armor": "armor", "acc": "acc"}[slot]
        return [k for k, n in self.st.items_of(types) if m.can_equip(k)]

    def handle_event(self, ev):
        m = self.st.party[self.member]
        if self.choose:
            r = self.choose.handle(ev, self.game.audio)
            if r and r[0] == "select":
                slot = self.SLOTS[self.slots.index][0]
                key = self.choice_keys[r[1]]
                old = m.equip.get(slot)
                if key == "__none__":
                    if old and slot != "weapon":
                        self.st.add_item(old)
                        m.equip[slot] = None
                else:
                    self.st.remove_item(key)
                    if old:
                        self.st.add_item(old)
                    m.equip[slot] = key
                m.clamp()
                self.game.audio.sfx("confirm")
                self.choose = None
            elif r and r[0] == "cancel":
                self.choose = None
            return
        d = key_dir(ev)
        if d and d[0]:
            self.member = (self.member + d[0]) % len(self.st.party)
            self.game.audio.sfx("cursor")
            return
        r = self.slots.handle(ev, self.game.audio)
        if r and r[0] == "cancel":
            self.close()
        elif r and r[0] == "select":
            if r[1] == len(self.SLOTS):
                self.optimize()
                return
            slot = self.SLOTS[r[1]][0]
            self.choice_keys = self.options_for(slot)
            opts = [db.ITEMS[k]["name"] for k in self.choice_keys]
            if slot != "weapon":
                self.choice_keys.append("__none__")
                opts.append("(Remove)")
            if not opts:
                self.game.audio.sfx("buzz")
                return
            self.choose = ui.Menu(opts, (8, 120, 220, 140), row_h=16)

    def preview(self):
        if not self.choose:
            return None
        m = self.st.party[self.member]
        slot = self.SLOTS[self.slots.index][0]
        key = self.choice_keys[self.choose.index]
        old = m.equip.get(slot)
        diff = {}
        for stat in ("hp", "mp", "atk", "def", "mag", "res", "agi"):
            new_v = db.ITEMS[key]["stats"].get(stat, 0) if key != "__none__" else 0
            old_v = db.ITEMS[old]["stats"].get(stat, 0) if old else 0
            diff[stat] = new_v - old_v
        return diff

    def draw(self, surf):
        m = self.st.party[self.member]
        r = pygame.Rect(8, 6, 220, 22)
        ui.window(surf, r)
        ui.text(surf, f"< {m.name} >", (r.centerx, r.y + 4), S.UI_HILITE, 13, center=True)
        self.slots.draw(surf, active=not self.choose)
        for i, (slot, _) in enumerate(self.SLOTS):
            it = m.equip.get(slot)
            ui.text(surf, db.ITEMS[it]["name"] if it else "-", (self.slots.rect.right - 10, self.slots.rect.y + 7 + i * 17),
                    S.UI_TEXT, 13, right=True)
        if self.choose:
            self.choose.draw(surf)
        else:
            box = pygame.Rect(8, 120, 220, 140)
            ui.window(surf, box)
            ui.text(surf, "Choose a slot to change,", (box.x + 10, box.y + 10), S.UI_DIM, 12)
            ui.text(surf, "or Optimize to auto-equip", (box.x + 10, box.y + 26), S.UI_DIM, 12)
            ui.text(surf, "the best gear you own.", (box.x + 10, box.y + 42), S.UI_DIM, 12)
        stats = pygame.Rect(236, 30, 236, 230)
        ui.window(surf, stats)
        ui.text(surf, f"{m.name}  Lv{m.level} {db.CLASSES[m.cls]['name']}", (stats.x + 10, stats.y + 8), S.UI_HILITE, 13)
        diff = self.preview() or {}
        rows = [("hp", "Max HP"), ("mp", "Max MP")] + STAT_LABELS
        for i, (k, lab) in enumerate(rows):
            y = stats.y + 32 + i * 22
            ui.text(surf, lab, (stats.x + 12, y), S.UI_DIM, 13)
            cur = m.stat(k)
            ui.text(surf, str(cur), (stats.x + 140, y), S.UI_TEXT, 13, right=True)
            dv = diff.get(k, 0)
            if dv:
                col = (120, 255, 140) if dv > 0 else (255, 110, 110)
                ui.text(surf, f"-> {cur + dv}", (stats.x + 210, y), col, 13, right=True)
        desc = pygame.Rect(8, 266, S.VIEW_W - 16, 46)
        ui.window(surf, desc)
        ui.text(surf, "Left/Right: switch member. Sell old gear at any shop.", (desc.x + 10, desc.y + 8), S.UI_DIM, 12)


class StatusPanel(Panel):
    def __init__(self, menu):
        super().__init__(menu)
        self.member = 0

    def handle_event(self, ev):
        d = key_dir(ev)
        if d and (d[0] or d[1]):
            self.member = (self.member + (d[0] or d[1])) % len(self.st.party)
            self.game.audio.sfx("cursor")
        elif is_cancel(ev) or is_confirm(ev):
            self.game.audio.sfx("cancel")
            self.close()

    def draw(self, surf):
        from .. import assets
        m = self.st.party[self.member]
        box = pygame.Rect(8, 8, S.VIEW_W - 16, S.VIEW_H - 16)
        ui.window(surf, box)
        surf.blit(pygame.transform.scale(assets.sprite(m.sprite, "down", 0), (64, 64)), (box.x + 16, box.y + 16))
        ui.text(surf, m.name, (box.x + 96, box.y + 16), S.UI_HILITE, 18)
        ui.text(surf, f"Level {m.level} {db.CLASSES[m.cls]['name']}", (box.x + 96, box.y + 38), S.UI_TEXT, 14)
        ui.text(surf, f"EXP {m.xp}   Next {m.xp_to_next()}", (box.x + 96, box.y + 56), S.UI_DIM, 13)
        ui.stat_line(surf, m, box.x + 280, box.y + 16, 160)
        for i, (k, lab) in enumerate(STAT_LABELS):
            y = box.y + 100 + i * 20
            ui.text(surf, lab, (box.x + 24, y), S.UI_DIM, 14)
            ui.text(surf, str(m.stat(k)), (box.x + 150, y), S.UI_TEXT, 14, right=True)
        ui.text(surf, "Equipment", (box.x + 200, box.y + 100), S.UI_DIM, 14)
        for i, slot in enumerate(("weapon", "armor", "acc")):
            it = m.equip.get(slot)
            ui.text(surf, db.ITEMS[it]["name"] if it else "-", (box.x + 200, box.y + 120 + i * 18), S.UI_TEXT, 14)
        from .. import spells as SP
        names = [SP.compile_spell(s)["name"] for s in m.spells if SP.compile_spell(s)]
        lines = ui.wrap("Spells: " + (", ".join(names) or "none"), box.width - 48, 12)
        for i, ln in enumerate(lines[:4]):
            ui.text(surf, ln, (box.x + 24, box.y + 210 + i * 15), S.UI_TEXT, 12)
        ui.text(surf, "Up/Down: switch member", (box.right - 12, box.bottom - 18), S.UI_DIM, 11, right=True)


class QuestPanel(Panel):
    def __init__(self, menu):
        super().__init__(menu)
        self.ids = [q for q in db.QUESTS if self.st.quest_stage(q) >= 0]
        self.list = ui.Menu([db.QUESTS[q]["name"] for q in self.ids], (8, 8, 170, S.VIEW_H - 16), row_h=18)

    def handle_event(self, ev):
        r = self.list.handle(ev, self.game.audio)
        if r and r[0] in ("cancel", "select"):
            self.close()

    def draw(self, surf):
        self.list.draw(surf)
        box = pygame.Rect(186, 8, S.VIEW_W - 194, S.VIEW_H - 16)
        ui.window(surf, box)
        if not self.ids:
            ui.text(surf, "No quests yet.", (box.x + 12, box.y + 12), S.UI_DIM)
            return
        qid = self.ids[self.list.index]
        q = db.QUESTS[qid]
        stage = self.st.quest_stage(qid)
        ui.text(surf, q["name"], (box.x + 12, box.y + 10), S.UI_HILITE, 16)
        done = stage == max(q["stages"])
        ui.text(surf, "COMPLETE" if done else "In progress", (box.right - 12, box.y + 12),
                (120, 255, 140) if done else S.UI_DIM, 12, right=True)
        y = box.y + 38
        for s in sorted(q["stages"]):
            if s > stage:
                break
            col = S.UI_TEXT if s == stage else S.UI_DIM
            for ln in ui.wrap(("> " if s == stage else "- ") + q["stages"][s], box.width - 24, 13):
                ui.text(surf, ln, (box.x + 12, y), col, 13)
                y += 15
            y += 4


class BestiaryPanel(Panel):
    def __init__(self, menu):
        super().__init__(menu)
        order = sorted(db.ENEMIES, key=lambda e: (db.ENEMIES[e]["level"], db.ENEMIES[e]["name"]))
        self.ids = order
        opts = [(db.ENEMIES[e]["name"] if e in self.st.bestiary else "???", e in self.st.bestiary) for e in order]
        self.list = ui.Menu(opts, (8, 30, 170, S.VIEW_H - 38), row_h=16)

    def handle_event(self, ev):
        r = self.list.handle(ev, self.game.audio)
        if r and r[0] == "cancel":
            self.close()

    def draw(self, surf):
        from .. import assets
        r = pygame.Rect(8, 6, 170, 22)
        ui.window(surf, r)
        ui.text(surf, f"Bestiary {len(self.st.bestiary)}/{len(self.ids)}", (r.centerx, r.y + 4), S.UI_HILITE, 13,
                center=True)
        self.list.draw(surf)
        box = pygame.Rect(186, 6, S.VIEW_W - 194, S.VIEW_H - 14)
        ui.window(surf, box)
        eid = self.ids[self.list.index]
        if eid not in self.st.bestiary:
            ui.text(surf, "Not yet defeated.", (box.centerx, box.centery), S.UI_DIM, 14, center=True)
            return
        e = db.ENEMIES[eid]
        img = assets.enemy_image(e["sprite"], e.get("palette", 0), e["boss"])
        scale = min(1.0, 110 / img.get_height(), 150 / img.get_width())
        if scale < 1.0:
            img = pygame.transform.scale(img, (int(img.get_width() * scale), int(img.get_height() * scale)))
        surf.blit(img, (box.right - img.get_width() - 14, box.y + 30))
        ui.text(surf, e["name"] + ("  (BOSS)" if e["boss"] else ""), (box.x + 12, box.y + 10), S.UI_HILITE, 15)
        rows = [("Level", e["level"]), ("HP", e["hp"]), ("Attack", e["atk"]), ("Defense", e["def"]),
                ("Magic", e["mag"]), ("Resist", e["res"]), ("Agility", e["agi"]), ("EXP", e["xp"]),
                ("Gold", e["gold"])]
        for i, (lab, v) in enumerate(rows):
            y = box.y + 34 + i * 16
            ui.text(surf, lab, (box.x + 12, y), S.UI_DIM, 13)
            ui.text(surf, str(v), (box.x + 110, y), S.UI_TEXT, 13, right=True)
        y = box.y + 186
        for lab, key, col in (("Weak", "weak", (255, 140, 140)), ("Resists", "resist", S.UI_TEXT),
                              ("Absorbs", "absorb", (120, 255, 140))):
            vals = ", ".join(x.title() for x in e[key]) or "-"
            ui.text(surf, f"{lab}: {vals}", (box.x + 12, y), col, 13)
            y += 16
        drops = ", ".join(db.ITEMS[i]["name"] for i, _ in e["drops"]) or "-"
        ui.text(surf, f"Drops: {drops}", (box.x + 12, y), S.UI_TEXT, 13)


class OptionsPanel(Panel):
    SPEEDS = [(1.0, "Normal"), (1.6, "Fast"), (2.5, "Turbo")]

    def __init__(self, menu):
        super().__init__(menu)
        self.list = ui.Menu(["Music Volume", "Sound Volume", "Battle Speed", "Text Speed", "Back"],
                            (90, 80, 300, 110), row_h=20)

    def cycle(self, key, d):
        opts = self.game.options
        vals = [v for v, _ in self.SPEEDS]
        cur = min(range(len(vals)), key=lambda i: abs(vals[i] - opts.get(key, 1.0)))
        opts[key] = vals[(cur + d) % len(vals)]

    def handle_event(self, ev):
        a = self.game.audio
        opts = self.game.options
        d = key_dir(ev)
        if d and d[0]:
            i = self.list.index
            if i == 0:
                a.set_music_volume(round(a.music_vol + d[0] * 0.1, 1))
                opts["music"] = a.music_vol
            elif i == 1:
                a.sfx_vol = max(0.0, min(1.0, round(a.sfx_vol + d[0] * 0.1, 1)))
                opts["sfx"] = a.sfx_vol
                a.sfx("cursor")
            elif i == 2:
                self.cycle("battle_speed", d[0])
                a.sfx("cursor")
            elif i == 3:
                self.cycle("text_speed", d[0])
                a.sfx("cursor")
            return
        r = self.list.handle(ev, a)
        if r and (r[0] == "cancel" or (r[0] == "select" and r[1] == 4)):
            S.save_options(opts)
            self.close()

    def draw(self, surf):
        self.list.draw(surf)
        a = self.game.audio
        for i, v in enumerate((a.music_vol, a.sfx_vol)):
            y = self.list.rect.y + 9 + i * 20
            ui.bar(surf, (self.list.rect.x + 160, y, 120, 8), v, S.UI_HILITE)
        for i, key in enumerate(("battle_speed", "text_speed")):
            y = self.list.rect.y + 7 + (i + 2) * 20
            v = self.game.options.get(key, 1.0)
            label = min(self.SPEEDS, key=lambda s: abs(s[0] - v))[1]
            ui.text(surf, f"< {label} >", (self.list.rect.x + 220, y), S.UI_HILITE, 14, center=True)
        ui.text(surf, "Left/Right to adjust.  F11 toggles fullscreen.", (S.VIEW_W // 2, 200), S.UI_DIM, 12,
                center=True)
