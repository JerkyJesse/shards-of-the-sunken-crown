"""Exploration scene: tile movement, NPCs, events, encounters and the script interpreter."""
import random

import pygame

from .. import assets, db, settings as S, ui
from ..engine import Scene, is_confirm, held_dir, MENU_KEYS
from ..mapgrid import LEGEND, SOLID
from ..world_data import get_map
from .common import DialogueScene, ChoiceScene, Toast, Wait

T = S.TILE
DIRS = {(0, -1): "up", (0, 1): "down", (-1, 0): "left", (1, 0): "right"}
VEC = {v: k for k, v in DIRS.items()}
BLOCKING = {"npc", "chest", "save", "barrier", "boss", "sign", "door", "pickup"}
ITEM_QUEST_HOOKS = {"lost_locket": ("locket", 0, 1), "moonpetal": ("moonpetal", 0, 1),
                    "treasure_map": ("treasure", -1, 0)}


class Actor:
    def __init__(self, x, y, sprite, d="down"):
        self.x, self.y = x, y
        self.fx, self.fy = x, y
        self.sprite = sprite
        self.dir = d
        self.progress = 1.0
        self.anim = 0.0

    @property
    def moving(self):
        return self.progress < 1.0

    def start(self, nx, ny):
        self.fx, self.fy = self.x, self.y
        self.x, self.y = nx, ny
        self.progress = 0.0

    def advance(self, amount):
        if self.progress < 1.0:
            self.progress = min(1.0, self.progress + amount)
            self.anim += amount * 2
            return self.progress >= 1.0
        return False

    def pixel(self):
        t = self.progress
        return (self.fx + (self.x - self.fx) * t) * T, (self.fy + (self.y - self.fy) * t) * T

    def frame(self):
        return int(self.anim) % 4 if self.moving else 0


class Entity(Actor):
    def __init__(self, data):
        super().__init__(data["x"], data["y"], data.get("sprite"), data.get("dir", "down"))
        self.data = data
        self.type = data["type"]
        self.id = data["id"]
        self.home = (data["x"], data["y"])
        self.wander_t = random.uniform(1.5, 4.0)


class ScriptRunner:
    def __init__(self, world, script, source=None):
        self.world = world
        self.game = world.game
        self.state = world.game.state
        self.source = source
        self.gen = self.run(script)
        self.done = False

    def step(self):
        """Advance until a scene must be shown. Returns a scene or None when finished."""
        try:
            return next(self.gen)
        except StopIteration:
            self.done = True
            return None

    def run(self, script):
        st = self.state
        g = self.game
        for cmd in script:
            op = cmd[0]
            if op == "say":
                yield DialogueScene(g, cmd[1], cmd[2])
            elif op == "choice":
                sc = ChoiceScene(g, cmd[1], [o[0] for o in cmd[2]])
                yield sc
                yield from self.run(cmd[2][sc.result][1])
            elif op == "if":
                branch = cmd[2] if st.check(cmd[1]) else (cmd[3] if len(cmd) > 3 else [])
                yield from self.run(branch)
            elif op == "flag":
                st.flags.add(cmd[1])
                self.world.refresh_entities()
            elif op == "unflag":
                st.flags.discard(cmd[1])
                self.world.refresh_entities()
            elif op == "give":
                item, n = cmd[1], cmd[2]
                st.add_item(item, n)
                g.audio.sfx("chest")
                name = db.ITEMS[item]["name"]
                yield DialogueScene(g, None, f"Obtained {name}" + (f" x{n}!" if n > 1 else "!"))
                hook = ITEM_QUEST_HOOKS.get(item)
                if hook and st.quest_stage(hook[0]) == hook[1]:
                    st.set_quest(hook[0], hook[2])
                    yield Toast(g, f"{'New quest' if hook[1] < 0 else 'Quest updated'}: {db.QUESTS[hook[0]]['name']}", 1.8)
                self.world.refresh_entities()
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
                    label = "Quest complete" if stage == max(q["stages"]) else (
                        "New quest" if old < 0 else "Quest updated")
                    yield Toast(g, f"{label}: {q['name']}", 1.8)
                self.world.refresh_entities()
            elif op == "heal":
                st.restore_all()
            elif op == "inn":
                price, who = cmd[1], cmd[2]
                sc = ChoiceScene(g, f"Welcome, travelers! A warm bed is {price} gold per night. Stay?",
                                 ["Stay", "Leave"], who=who)
                yield sc
                if sc.result == 0:
                    if st.gold >= price:
                        st.gold -= price
                        st.restore_all()
                        g.audio.jingle("fanfare")
                        self.world.flash = 1.0
                        yield Wait(g, 1.6)
                        g.audio.music(self.world.map["music"])
                        yield DialogueScene(g, who, "Good morning! Your party is fully rested.")
                    else:
                        yield DialogueScene(g, who, "Sorry, you can't afford it.")
            elif op == "shop":
                from .shop import ShopScene
                yield ShopScene(g, cmd[1])
            elif op == "recruit":
                st.recruit(cmd[1])
                self.world.build_followers()
            elif op == "battle":
                from .battle import BattleScene
                group = cmd[1]
                enemies = group if isinstance(group, list) else db.BOSS_GROUPS[group]
                boss = cmd[2] if len(cmd) > 2 else False
                bg = cmd[3] if len(cmd) > 3 else self.world.map.get("bg", "field")
                music = cmd[4] if len(cmd) > 4 else ("boss" if boss else "battle")
                sc = BattleScene(g, enemies, bg=bg, boss=boss, music=music)
                yield sc
                if sc.result != "win":
                    return
            elif op == "sfx":
                g.audio.sfx(cmd[1])
            elif op == "music":
                g.audio.music(cmd[1])
            elif op == "save":
                from .saveload import SaveLoadScene
                yield SaveLoadScene(g, "save")
            elif op == "warp":
                self.world.warp(cmd[1], cmd[2], cmd[3], cmd[4] if len(cmd) > 4 else "down")
                yield Wait(g, 0.6)
            elif op == "shake":
                g.audio.sfx("quake")
                self.world.shake = 1.2
                yield Wait(g, 1.2)
            elif op == "wait":
                yield Wait(g, cmd[1])
            elif op == "ending":
                from .ending import EndingScene
                g.fade_to(lambda: g.reset(EndingScene(g)), 1.0)
                yield Wait(g, 3.0)
                return


class WorldScene(Scene):
    def __init__(self, game):
        super().__init__(game)
        self.runner = None
        self.shake = 0.0
        self.flash = 0.0
        self.banner = 0.0
        self.anim_t = 0.0
        self.encounter_steps = 20
        self.pending_battle = None
        self.show_map = False
        self.load_map(game.state.map_id, *game.state.pos, game.state.facing, initial=True)

    # -- map management ----------------------------------------------------
    def load_map(self, mid, x, y, d="down", initial=False):
        st = self.game.state
        self.map = get_map(mid)
        self.grid = self.map["grid"]
        self.h = len(self.grid)
        self.w = len(self.grid[0])
        st.map_id = mid
        st.pos = (x, y)
        st.facing = d
        self.player = Actor(x, y, st.party[0].sprite, d)
        self.entities = [Entity(e) for e in self.map["entities"]]
        self.refresh_entities()
        self.build_followers()
        self.reset_encounter()
        self.banner = 2.5
        self.game.audio.music(self.map["music"])
        self.runner = None

    def build_followers(self):
        st = self.game.state
        self.player.sprite = st.party[0].sprite
        self.followers = []
        for m in st.party[1:]:
            self.followers.append(Actor(self.player.x, self.player.y, m.sprite, self.player.dir))

    def refresh_entities(self):
        st = self.game.state
        self.visible = [e for e in self.entities if st.check(e.data.get("show"))]

    def reset_encounter(self):
        lo, hi = self.map.get("rate", (14, 28))
        self.encounter_steps = random.randint(lo, hi)

    def warp(self, mid, x, y, d):
        self.game.audio.sfx("door")
        self.game.fade_to(lambda: self.load_map(mid, x, y, d))

    def resume(self):
        self.game.audio.music(self.map["music"])
        self.build_followers_if_changed()

    def build_followers_if_changed(self):
        if len(self.followers) != len(self.game.state.party) - 1:
            self.build_followers()
        self.player.sprite = self.game.state.party[0].sprite

    # -- queries -------------------------------------------------------------
    def tile_at(self, x, y):
        if 0 <= x < self.w and 0 <= y < self.h:
            return self.grid[y][x]
        return None

    def entity_at(self, x, y, types=None):
        for e in self.visible:
            if types and e.type not in types:
                continue
            if e.type == "trigger":
                if e.x <= x < e.x + e.data["w"] and e.y <= y < e.y + e.data["h"]:
                    return e
            elif e.x == x and e.y == y:
                return e
        return None

    def passable(self, x, y, ignore=None):
        ch = self.tile_at(x, y)
        if ch is None:
            return False
        warp = self.entity_at(x, y, ("warp",))
        if warp:
            return True
        if ch in SOLID:
            return False
        for e in self.visible:
            if e is ignore:
                continue
            if e.type in BLOCKING and e.x == x and e.y == y:
                return False
        if ignore is not None and (self.player.x, self.player.y) == (x, y):
            return False
        return True

    def zone_group(self, x, y):
        for zx, zy, zw, zh, grp in self.map.get("zones", []):
            if zx <= x < zx + zw and zy <= y < zy + zh:
                return grp
        return None

    # -- scripting -------------------------------------------------------------
    def run_script(self, script, source=None):
        self.runner = ScriptRunner(self, script, source)
        self.pump_runner()

    def pump_runner(self):
        while self.runner and self.game.scene is self and not self.game.busy:
            sc = self.runner.step()
            if sc is None:
                self.runner = None
                break
            self.game.push(sc)
            break

    def talk_script(self, ent):
        for cond, script in ent.data.get("talk", []):
            if self.game.state.check(cond):
                return script
        return None

    def interact(self):
        st = self.game.state
        dx, dy = VEC[self.player.dir]
        tx, ty = self.player.x + dx, self.player.y + dy
        if self.tile_at(tx, ty) == "k":
            tx, ty = tx + dx, ty + dy
        ent = self.entity_at(tx, ty)
        if not ent or ent.type in ("warp", "trigger"):
            return
        if ent.type == "chest":
            if ent.id in st.opened:
                self.run_script([("say", None, "The chest is empty.")])
                return
            st.opened.add(ent.id)
            d = ent.data
            if d.get("gold"):
                self.run_script([("gold", d["gold"])])
            else:
                self.run_script([("give", d["item"], d.get("n", 1))])
            return
        if ent.type == "save":
            self.game.audio.sfx("heal")
            st.restore_all()
            self.flash = 0.8
            self.run_script([("say", None, "The crystal's light washes over you. Your party is fully restored."),
                             ("choice", "Save your progress?", [("Save", [("save",)]), ("Not now", [])])])
            return
        if ent.type == "npc":
            ent.dir = {"up": "down", "down": "up", "left": "right", "right": "left"}[self.player.dir]
        script = self.talk_script(ent)
        if script:
            self.run_script(script, ent)

    # -- loop --------------------------------------------------------------------
    def handle_event(self, ev):
        if self.show_map:
            if ev.type == pygame.KEYDOWN and ev.key in (pygame.K_m, pygame.K_x, pygame.K_ESCAPE, pygame.K_z,
                                                        pygame.K_RETURN):
                self.show_map = False
                self.game.audio.sfx("cancel")
            return
        if self.runner or self.player.moving:
            if ev.type == pygame.KEYDOWN and ev.key in MENU_KEYS:
                return
            if not self.runner and is_confirm(ev):
                self.queued_interact = True
            return
        if ev.type == pygame.KEYDOWN and ev.key == pygame.K_m:
            self.show_map = True
            self.game.audio.sfx("confirm")
            return
        if is_confirm(ev):
            self.interact()
        elif ev.type == pygame.KEYDOWN and ev.key in MENU_KEYS:
            from .menu import MenuScene
            self.game.audio.sfx("confirm")
            self.game.push(MenuScene(self.game))

    def update(self, dt):
        st = self.game.state
        st.play_time += dt
        self.anim_t += dt
        self.banner = max(0.0, self.banner - dt)
        self.shake = max(0.0, self.shake - dt)
        self.flash = max(0.0, self.flash - dt * 1.5)
        if self.game.busy or self.show_map:
            return
        if self.pending_battle:
            sc, self.pending_battle = self.pending_battle, None
            self.game.push(sc)
            return
        if self.runner:
            self.pump_runner()
            return
        for e in self.visible:
            if e.type == "npc":
                self.update_npc(e, dt)
        running = pygame.key.get_pressed()[pygame.K_LSHIFT] or pygame.key.get_pressed()[pygame.K_RSHIFT]
        speed = (9.0 if running else 5.0) * dt
        if self.player.moving:
            done = self.player.advance(speed)
            for f in self.followers:
                f.advance(speed)
            if done:
                self.on_step()
            return
        if getattr(self, "queued_interact", False):
            self.queued_interact = False
            self.interact()
            return
        d = held_dir()
        if d:
            self.player.dir = DIRS[d]
            nx, ny = self.player.x + d[0], self.player.y + d[1]
            if self.passable(nx, ny):
                trail = [(self.player.x, self.player.y)] + [(f.x, f.y) for f in self.followers]
                self.player.start(nx, ny)
                for f, (tx, ty) in zip(self.followers, trail):
                    if (f.x, f.y) != (tx, ty):
                        f.dir = DIRS.get((tx - f.x, ty - f.y), f.dir)
                        f.start(tx, ty)
                st.facing = self.player.dir

    def update_npc(self, e, dt):
        if e.moving:
            e.advance(dt * 3.0)
            return
        if not e.data.get("wander"):
            e.wander_t -= dt
            if e.wander_t <= 0:
                e.wander_t = random.uniform(3.0, 7.0)
                if random.random() < 0.5:
                    e.dir = random.choice(("down", "left", "right", e.data.get("dir", "down")))
            return
        e.wander_t -= dt
        if e.wander_t > 0:
            return
        e.wander_t = random.uniform(1.5, 4.0)
        d = random.choice(list(DIRS))
        nx, ny = e.x + d[0], e.y + d[1]
        if abs(nx - e.home[0]) > 3 or abs(ny - e.home[1]) > 3:
            return
        e.dir = DIRS[d]
        if self.passable(nx, ny, ignore=e) and not self.entity_at(nx, ny, ("warp", "trigger")) and \
                (nx, ny) not in [(f.x, f.y) for f in self.followers]:
            e.start(nx, ny)

    def on_step(self):
        st = self.game.state
        st.steps += 1
        x, y = self.player.x, self.player.y
        st.pos = (x, y)
        w = self.entity_at(x, y, ("warp",))
        if w:
            d = w.data
            self.warp(d["to"], d["tx"], d["ty"], d["dir"])
            return
        trig = self.entity_at(x, y, ("trigger",))
        if trig:
            self.run_script(trig.data["script"], trig)
            return
        grp = self.zone_group(x, y)
        if grp and st.party:
            ch = self.tile_at(x, y)
            self.encounter_steps -= 2 if ch == '"' else (0.5 if ch in "+-|" else 1)
            if self.encounter_steps <= 0:
                self.reset_encounter()
                self.start_encounter(grp)

    def start_encounter(self, grp):
        from .battle import BattleScene
        enemies = random.choice(db.ENCOUNTERS[grp])
        bg = self.map.get("bg", "field")
        if self.map.get("overworld"):
            ch = self.tile_at(self.player.x, self.player.y)
            bg = "ice" if ch in "*Y" else ("beach" if ch == "s" else ("forest" if grp == "field_1" and
                                                                     self.player.y < 22 else "field"))
        self.pending_battle = BattleScene(self.game, list(enemies), bg=bg)

    # -- drawing ---------------------------------------------------------------------
    def camera(self):
        px, py = self.player.pixel()
        mw, mh = self.w * T, self.h * T
        if mw <= S.VIEW_W:
            cx = -(S.VIEW_W - mw) // 2
        else:
            cx = max(0, min(int(px + T / 2 - S.VIEW_W / 2), mw - S.VIEW_W))
        if mh <= S.VIEW_H:
            cy = -(S.VIEW_H - mh) // 2
        else:
            cy = max(0, min(int(py + T / 2 - S.VIEW_H / 2), mh - S.VIEW_H))
        if self.shake > 0:
            cx += random.randint(-3, 3)
            cy += random.randint(-3, 3)
        return cx, cy

    def draw(self, surf):
        surf.fill((0, 0, 0))
        cx, cy = self.camera()
        frame = int(self.anim_t * 4)
        x0, y0 = max(0, cx // T), max(0, cy // T)
        x1, y1 = min(self.w, (cx + S.VIEW_W) // T + 2), min(self.h, (cy + S.VIEW_H) // T + 2)
        for ty in range(y0, y1):
            row = self.grid[ty]
            for tx in range(x0, x1):
                surf.blit(assets.tile(LEGEND.get(row[tx], "void"), tx, ty, frame), (tx * T - cx, ty * T - cy))
        st = self.game.state
        drawables = []
        for e in self.visible:
            if e.type in ("warp", "trigger", "door", "sign"):
                if e.type == "warp" and e.data.get("tile"):
                    surf.blit(assets.tile(e.data["tile"], e.x, e.y, frame), (e.x * T - cx, e.y * T - cy))
                continue
            if e.type == "barrier":
                surf.blit(assets.tile(e.data["tile"], e.x, e.y, frame), (e.x * T - cx, e.y * T - cy))
                continue
            px, py = e.pixel()
            if e.type == "npc":
                img = assets.sprite(e.sprite, e.dir, e.frame())
            elif e.type == "chest":
                img = assets.chest(e.id in st.opened)
            elif e.type == "save":
                img = assets.save_crystal(frame)
            elif e.type == "pickup":
                img = assets.shard_glow(frame)
            elif e.type == "boss":
                big = assets.enemy_image(e.data["kind"], 0, False)
                scale = 28 / max(big.get_width(), big.get_height())
                img = pygame.transform.scale(big, (max(1, int(big.get_width() * scale)),
                                                   max(1, int(big.get_height() * scale))))
                bob = int(2 * __import__("math").sin(self.anim_t * 3))
                drawables.append((py + T, img, px + T / 2 - img.get_width() / 2, py + T - img.get_height() + bob))
                continue
            else:
                continue
            drawables.append((py, img, px, py - 2 if e.type == "npc" else py))
        for f in reversed(self.followers):
            px, py = f.pixel()
            drawables.append((py - 0.1, assets.sprite(f.sprite, f.dir, f.frame()), px, py - 2))
        px, py = self.player.pixel()
        drawables.append((py, assets.sprite(self.player.sprite, self.player.dir, self.player.frame()), px, py - 2))
        drawables.sort(key=lambda d: d[0])
        for _, img, x, y in drawables:
            if img.get_width() <= 20:
                surf.blit(self.shadow_img(), (int(x - cx) + 3, int(y - cy) + img.get_height() - 4))
            surf.blit(img, (int(x - cx), int(y - cy)))
        if self.map.get("bg") in ("cave", "ember", "keep") and not self.map.get("overworld"):
            self.draw_light(surf, px - cx + T / 2, py - cy + T / 2)
        if self.map.get("overworld") and self.game.scene is self and not self.player.moving:
            self.draw_location_label(surf, cx, cy)
        if self.flash > 0:
            veil = pygame.Surface((S.VIEW_W, S.VIEW_H))
            veil.fill((255, 255, 255))
            veil.set_alpha(int(160 * min(1.0, self.flash)))
            surf.blit(veil, (0, 0))
        if self.show_map:
            self.draw_minimap(surf)
        if self.banner > 0 and self.game.scene is self:
            a = min(1.0, self.banner)
            name = self.map["name"]
            w = ui.text_width(name, 16) + 40
            r = pygame.Rect((S.VIEW_W - w) // 2, 14 - int((1 - a) * 30), w, 26)
            ui.window(surf, r)
            ui.text(surf, name, (r.centerx, r.y + 5), S.UI_HILITE, 16, center=True)

    _light_cache = {}
    _minimap_cache = {}
    _shadow = None

    @classmethod
    def shadow_img(cls):
        if cls._shadow is None:
            cls._shadow = pygame.Surface((10, 4), pygame.SRCALPHA)
            pygame.draw.ellipse(cls._shadow, (0, 0, 0, 70), cls._shadow.get_rect())
        return cls._shadow

    def minimap_surface(self):
        mid = self.map["id"]
        if mid not in self._minimap_cache:
            scale = max(1, min(240 // self.w, 190 // self.h))
            s = pygame.Surface((self.w * scale, self.h * scale))
            colors = {}
            for y, row in enumerate(self.grid):
                for x, ch in enumerate(row):
                    if ch not in colors:
                        colors[ch] = pygame.transform.average_color(assets.tile(LEGEND.get(ch, "void"), 0, 0))[:3]
                    s.fill(colors[ch], (x * scale, y * scale, scale, scale))
            self._minimap_cache[mid] = (s, scale)
        return self._minimap_cache[mid]

    def draw_minimap(self, surf):
        mm, scale = self.minimap_surface()
        frame = pygame.Rect(0, 0, mm.get_width() + 16, mm.get_height() + 46)
        frame.center = (S.VIEW_W // 2, S.VIEW_H // 2)
        ui.window(surf, frame)
        ui.text(surf, self.map["name"], (frame.centerx, frame.y + 6), S.UI_HILITE, 13, center=True)
        ox, oy = frame.x + 8, frame.y + 24
        surf.blit(mm, (ox, oy))
        for e in self.visible:
            if e.type == "warp" and self.map.get("overworld"):
                pygame.draw.rect(surf, (255, 230, 90), (ox + e.x * scale - 1, oy + e.y * scale - 1, scale + 2,
                                                        scale + 2), 1)
            elif e.type == "boss":
                pygame.draw.rect(surf, (255, 70, 70), (ox + e.x * scale, oy + e.y * scale, scale + 1, scale + 1))
            elif e.type == "save":
                pygame.draw.rect(surf, (120, 220, 255), (ox + e.x * scale, oy + e.y * scale, scale + 1, scale + 1))
        if int(self.anim_t * 4) % 2 == 0:
            pygame.draw.rect(surf, (255, 255, 255), (ox + self.player.x * scale - 1, oy + self.player.y * scale - 1,
                                                     scale + 2, scale + 2))
        ui.text(surf, "M / X: close", (frame.right - 8, frame.bottom - 16), S.UI_DIM, 11, right=True)

    def draw_location_label(self, surf, cx, cy):
        for e in self.visible:
            if e.type != "warp" or abs(e.x - self.player.x) + abs(e.y - self.player.y) > 2:
                continue
            name = get_map(e.data["to"])["name"]
            w = ui.text_width(name, 12) + 12
            r = pygame.Rect(e.x * T - cx + T // 2 - w // 2, e.y * T - cy - 20, w, 16)
            r.clamp_ip(surf.get_rect())
            pygame.draw.rect(surf, (20, 24, 56), r, border_radius=3)
            pygame.draw.rect(surf, S.UI_BORDER, r, 1, border_radius=3)
            ui.text(surf, name, (r.centerx, r.y + 1), S.UI_HILITE, 12, center=True)
            break

    def draw_light(self, surf, lx, ly):
        theme = self.map.get("bg")
        key = theme
        if key not in self._light_cache:
            dark = pygame.Surface((S.VIEW_W * 2, S.VIEW_H * 2), pygame.SRCALPHA)
            tint = {"cave": (0, 0, 20), "ember": (40, 0, 0), "keep": (0, 10, 30)}[theme]
            dark.fill((*tint, 165))
            steps = 24
            for k in range(steps + 1):
                r = int(170 - k * (120 / steps))
                a = int(165 * (1 - k / steps) ** 1.4)
                pygame.draw.circle(dark, (*tint, a), (S.VIEW_W, S.VIEW_H), r)
            self._light_cache[key] = dark
        surf.blit(self._light_cache[key], (int(lx - S.VIEW_W), int(ly - S.VIEW_H)))
