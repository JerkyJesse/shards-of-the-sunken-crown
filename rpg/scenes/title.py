"""Title, prologue, game over and ending scenes."""
import math
import random

import pygame

from .. import settings as S, ui
from ..engine import Scene, is_confirm, is_cancel
from .common import ChoiceScene, DialogueScene
from ..state import GameState, slot_summary, fmt_time


def draw_sea_backdrop(surf, t, tint=(0, 0, 0)):
    for y in range(S.VIEW_H):
        k = y / S.VIEW_H
        c = (int(10 + 20 * k), int(14 + 40 * k), int(40 + 70 * k))
        surf.fill(c, (0, y, S.VIEW_W, 1))
    rnd = random.Random(7)
    for i in range(60):
        x, y = rnd.randrange(S.VIEW_W), rnd.randrange(150)
        tw = 0.5 + 0.5 * math.sin(t * 2 + i)
        c = int(140 + 115 * tw)
        surf.set_at((x, y), (c, c, c))
    pygame.draw.circle(surf, (230, 230, 210), (390, 60), 22)
    pygame.draw.circle(surf, (20, 30, 70), (380, 54), 20)
    for row in range(10):
        y = 200 + row * 12
        amp = 2 + row
        col = (20 + row * 4, 50 + row * 8, 100 + row * 10)
        pts = [(x, y + math.sin(x * 0.04 + t * (1.2 + row * 0.1) + row) * amp) for x in range(0, S.VIEW_W + 8, 8)]
        pygame.draw.lines(surf, col, False, pts, 2)


def draw_crown(surf, cx, cy, t, scale=1.0):
    glow = pygame.Surface((160, 120))
    r = int(50 + 6 * math.sin(t * 2))
    for k in range(6):
        pygame.draw.circle(glow, (8 + k * 7, 6 + k * 6, k * 2), (80, 60), max(4, r - k * 8))
    surf.blit(glow, (cx - 80, cy - 60), special_flags=pygame.BLEND_RGB_ADD)
    s = scale
    pts = [(-40, 20), (-44, -16), (-22, 4), (0, -28), (22, 4), (44, -16), (40, 20)]
    poly = [(cx + x * s, cy + y * s) for x, y in pts]
    pygame.draw.polygon(surf, (120, 90, 30), [(x + 2, y + 2) for x, y in poly])
    pygame.draw.polygon(surf, (250, 210, 80), poly)
    pygame.draw.rect(surf, (230, 180, 60), (cx - 40 * s, cy + 18 * s, 80 * s, 10 * s))
    for i, (gx, col) in enumerate(((-24, (230, 60, 80)), (0, (80, 200, 255)), (24, (90, 220, 120)))):
        pygame.draw.circle(surf, col, (int(cx + gx * s), int(cy + 23 * s)), int(4 * s))
    for i, x in enumerate((-44, 0, 44)):
        pygame.draw.circle(surf, (255, 240, 180), (int(cx + x * s), int(cy + (-16 if x else -28) * s)), int(3 * s))
    crack = [(cx + 4, cy - 20), (cx - 2, cy - 6), (cx + 6, cy + 4), (cx, cy + 18)]
    pygame.draw.lines(surf, (60, 40, 10), False, crack, 2)


class TitleScene(Scene):
    def __init__(self, game):
        super().__init__(game)
        self.t, game.checkpoint = 0.0, None
        has_save = any(slot_summary(i) for i in range(1, S.SAVE_SLOTS + 1))
        self.menu = ui.Menu([("New Story", True), ("Continue", has_save), ("Host Co-op", True), ("Join Game", True),
                             ("PvP Arena", True), ("Quit", True)],
                            (S.VIEW_W // 2 - 64, 160, 128, 112), row_h=16, cancel=False)
        if has_save:
            self.menu.index = 1

    def enter(self):
        self.game.audio.music("title")

    def resume(self):
        self.game.audio.music("title")
        hc = getattr(self, "host_choice", None)
        self.host_choice = None
        if hc is None or hc.result == 2:
            return
        from .. import net
        try:
            host = net.Host(bind=net.LAN)
        except OSError as e:
            self.game.push(DialogueScene(self.game, None, f"Could not open port {net.DEFAULT_PORT}: {e}"))
            return
        if hc.result == 0:
            self.game.fade_to(lambda: self.game.replace(PrologueScene(self.game, host)))
        else:
            from .shop import SaveLoadScene
            self.game.push(SaveLoadScene(self.game, "load", host=host))

    def handle_event(self, ev):
        r = self.menu.handle(ev, self.game.audio)
        if not r or r[0] != "select":
            return
        if r[1] == 0:
            self.game.fade_to(lambda: self.game.replace(PrologueScene(self.game)))
        elif r[1] == 1:
            from .shop import SaveLoadScene
            self.game.push(SaveLoadScene(self.game, "load"))
        elif r[1] == 2:
            self.host_choice = ChoiceScene(self.game, "Host a co-op game. Friends join with Join Game and your IP "
                                           "(TCP port 7777).", ["New story", "Load a save", "Cancel"])
            self.game.push(self.host_choice)
        elif r[1] == 3:
            from .netplay import JoinScene
            self.game.reset(JoinScene(self.game))
        elif r[1] == 4:
            from .netplay import ArenaSetupScene
            self.game.reset(ArenaSetupScene(self.game))
        else:
            self.game.running = False

    def update(self, dt):
        self.t += dt

    def draw(self, surf):
        draw_sea_backdrop(surf, self.t)
        draw_crown(surf, S.VIEW_W // 2, 70 + math.sin(self.t * 1.5) * 3, self.t)
        ui.text(surf, "SHARDS of the", (S.VIEW_W // 2, 112), (220, 230, 255), 16, center=True)
        ui.text(surf, "SUNKEN CROWN", (S.VIEW_W // 2, 128), S.UI_HILITE, 34, center=True, bold=True)
        self.menu.draw(surf)
        ui.text(surf, "WASD move  Z attack/talk  X cast  1-4 spells  Shift dash  Q/E potions  C menu",
                (S.VIEW_W // 2, S.VIEW_H - 32), S.UI_DIM, 11, center=True)
        ui.text(surf, f"v{S.VERSION}  -  made with Python + pygame", (S.VIEW_W // 2, S.VIEW_H - 16), S.UI_DIM, 11,
                center=True)


PROLOGUE = [
    "Long ago, the Drowned King ruled the eastern sea from a keep of coral and pearl.",
    "His crown granted dominion over every tide, but it hungered for more than water.",
    "When the King drowned his own kingdom to feed it, the sea priests rose against him.",
    "They shattered the Sunken Crown into five shards and hid them across the realm.",
    "Three hundred years have passed.",
    "In the fishing village of Brinehollow, the sea has begun to turn black...",
]


class PrologueScene(Scene):
    def __init__(self, game, host=None):
        super().__init__(game)
        self.host = host
        self.t = 0.0
        self.idx = 0
        self.line_t = 0.0
        self.started = False

    def enter(self):
        self.game.audio.music("ending")

    def handle_event(self, ev):
        if is_cancel(ev):
            self.start()
        elif is_confirm(ev):
            if self.line_t < 1.0:
                self.line_t = 1.0
            else:
                self.next_line()

    def next_line(self):
        self.idx += 1
        self.line_t = 0.0
        if self.idx >= len(PROLOGUE):
            self.start()

    def start(self):
        if getattr(self, "started", False):
            return
        from .play import PlayScene

        def go():
            self.game.state = GameState()
            self.game.state.map_id = "home"
            self.game.state.pos = (2, 3)
            self.game.reset(PlayScene(self.game, host=self.host))
        if self.game.fade_to(go, 1.5):
            self.started = True

    def update(self, dt):
        self.t += dt
        self.line_t += dt * 0.5
        if self.line_t > 3.0 and self.idx < len(PROLOGUE):
            self.next_line()

    def draw(self, surf):
        draw_sea_backdrop(surf, self.t)
        veil = pygame.Surface((S.VIEW_W, S.VIEW_H))
        veil.set_alpha(130)
        surf.blit(veil, (0, 0))
        if self.idx < len(PROLOGUE):
            a = min(1.0, self.line_t)
            lines = ui.wrap(PROLOGUE[self.idx], 380, 16)
            for i, ln in enumerate(lines):
                c = tuple(int(v * a) for v in (240, 240, 250))
                ui.text(surf, ln, (S.VIEW_W // 2, 140 + i * 20 - len(lines) * 10), c, 16, center=True)
        ui.text(surf, "Z: next   X: skip", (S.VIEW_W - 10, S.VIEW_H - 16), S.UI_DIM, 11, right=True)


class GameOverScene(Scene):
    def __init__(self, game):
        super().__init__(game)
        self.t = 0.0
        has_save = any(slot_summary(i) for i in range(1, S.SAVE_SLOTS + 1))
        cp = getattr(game, "checkpoint", None)
        self.checkpoint = cp if isinstance(cp, dict) and isinstance(cp.get("state"), dict) and isinstance(cp.get("name"), str) else None
        items = [("Load Game", has_save), ("Title Screen", True)]
        if self.checkpoint:
            items.insert(0, (f"Retry: {self.checkpoint['name']}"[:24], True))
        w = 176 if self.checkpoint else 128
        self.menu = ui.Menu(items, (S.VIEW_W // 2 - w // 2, 190, w, 14 + 18 * len(items)), row_h=18, cancel=False)
        if not has_save and not self.checkpoint:
            self.menu.index = 1

    def retry(self):
        """Restart the region the party fell in, from the state it had on arrival, fully restored."""
        from .play import PlayScene
        try:
            state = GameState.from_dict(self.checkpoint["state"])
        except (KeyError, TypeError, ValueError, IndexError, AttributeError):
            self.game.audio.sfx("buzz")
            return
        state.facing = state.facing if isinstance(state.facing, str) else "down"
        state.restore_all()

        def go():
            self.game.state = state
            self.game.reset(PlayScene(self.game))
        if self.game.fade_to(go):
            self.game.audio.sfx("save")

    def handle_event(self, ev):
        if self.t < 1.0 or self.game.fade_dir == 1:
            return
        r = self.menu.handle(ev, self.game.audio)
        if r and r[0] == "select":
            choice = r[1] - (1 if self.checkpoint else 0)
            if choice < 0:
                self.retry()
            elif choice == 0:
                from .shop import SaveLoadScene
                self.game.push(SaveLoadScene(self.game, "load"))
            else:
                self.game.fade_to(lambda: self.game.reset(TitleScene(self.game)))

    def update(self, dt):
        self.t += dt

    def draw(self, surf):
        surf.fill((10, 0, 8))
        a = min(1.0, self.t / 1.5)
        ui.text(surf, "GAME OVER", (S.VIEW_W // 2, 110), (int(200 * a), int(40 * a), int(60 * a)), 40,
                center=True, bold=True)
        ui.text(surf, "The tide claims another soul...", (S.VIEW_W // 2, 150), (int(160 * a),) * 3, 14, center=True)
        if self.t > 1.0:
            self.menu.draw(surf)


ENDING = [
    ("", "The Drowned King's form dissolves into sea foam."),
    ("", "As the fifth shard touches the other four, the Sunken Crown is made whole..."),
    ("", "...and with Lyra's spell and Brom's prayer, it crumbles into harmless light."),
    ("", "The black tide recedes. Fish return to Brinehollow's nets."),
    ("", "Saltmere's ships sail again, and Old Mira tells the tale to anyone who will listen."),
    ("", "Kael returns home to a feast, a mother's embrace, and a quiet sea."),
    ("", "But on calm nights, he still dreams of the keep beneath the waves..."),
]
CREDITS = [
    ("SHARDS OF THE SUNKEN CROWN", S.UI_HILITE, 22),
    ("", None, 10),
    ("Design, Code, Art & Music", S.UI_DIM, 13),
    ("Built entirely in Python + pygame", S.UI_TEXT, 15),
    ("Every pixel and every note generated by code", S.UI_TEXT, 13),
    ("", None, 10),
    ("Starring", S.UI_DIM, 13),
    ("Kael - Warrior of Brinehollow", S.UI_TEXT, 15),
    ("Lyra - Apprentice of the Mages' Circle", S.UI_TEXT, 15),
    ("Brom - Brother of the Tide Mother", S.UI_TEXT, 15),
    ("", None, 10),
    ("With", S.UI_DIM, 13),
    ("Elder Maren, Hilde, Nell, Doran, Mira, Captain Hale", S.UI_TEXT, 13),
    ("and the Wandering Trader", S.UI_TEXT, 13),
    ("", None, 10),
    ("Villains", S.UI_DIM, 13),
    ("The Thornmother, Captain Brack, the Magma Wyrm,", S.UI_TEXT, 13),
    ("the Frost Lich, and the Drowned King", S.UI_TEXT, 13),
    ("", None, 20),
    ("Thank you for playing!", S.UI_HILITE, 18),
]


class EndingScene(Scene):
    def __init__(self, game):
        super().__init__(game)
        self.t = 0.0
        self.phase = 0
        self.idx = 0
        self.line_t = 0.0
        self.scroll = 0.0

    def enter(self):
        self.game.audio.music("ending")

    def handle_event(self, ev):
        if is_confirm(ev):
            if self.phase == 0:
                self.idx += 1
                self.line_t = 0
                if self.idx >= len(ENDING):
                    self.phase = 1
            elif self.phase == 2:
                self.game.fade_to(lambda: self.game.reset(TitleScene(self.game)), 1.0)

    def update(self, dt):
        self.t += dt
        if self.phase == 0:
            self.line_t += dt
            if self.line_t > 5.0:
                self.idx += 1
                self.line_t = 0
                if self.idx >= len(ENDING):
                    self.phase = 1
        elif self.phase == 1:
            self.scroll += dt * 22
            total = sum(c[2] + 10 for c in CREDITS) + S.VIEW_H
            if self.scroll > total - 80:
                self.phase = 2

    def draw(self, surf):
        draw_sea_backdrop(surf, self.t)
        if self.phase == 0 and self.idx < len(ENDING):
            veil = pygame.Surface((S.VIEW_W, S.VIEW_H))
            veil.set_alpha(110)
            surf.blit(veil, (0, 0))
            a = min(1.0, self.line_t)
            for i, ln in enumerate(ui.wrap(ENDING[self.idx][1], 400, 16)):
                ui.text(surf, ln, (S.VIEW_W // 2, 130 + i * 20), tuple(int(240 * a) for _ in range(3)), 16,
                        center=True)
        elif self.phase >= 1:
            veil = pygame.Surface((S.VIEW_W, S.VIEW_H))
            veil.set_alpha(150)
            surf.blit(veil, (0, 0))
            y = S.VIEW_H - self.scroll
            for txt, col, size in CREDITS:
                if txt and -30 < y < S.VIEW_H + 10:
                    ui.text(surf, txt, (S.VIEW_W // 2, y), col, size, center=True)
                y += size + 10
            if self.phase == 2:
                draw_crown(surf, S.VIEW_W // 2, 110, self.t, 0.8)
                st = self.game.state
                if st:
                    ui.text(surf, f"Play time {fmt_time(st.play_time)}   Level {st.party[0].level}   "
                                  f"Battles won {st.battles_won}", (S.VIEW_W // 2, 200), S.UI_TEXT, 13, center=True)
                ui.text(surf, "THE END", (S.VIEW_W // 2, 150), S.UI_HILITE, 28, center=True, bold=True)
                ui.text(surf, "Press Z to return to the title", (S.VIEW_W // 2, 240), S.UI_DIM, 12, center=True)
