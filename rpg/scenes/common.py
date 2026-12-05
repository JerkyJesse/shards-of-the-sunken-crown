"""Overlay scenes shared by every other scene: dialogue, choices, notices."""
import pygame

from .. import settings as S
from .. import ui
from ..engine import Scene, is_confirm, is_cancel


class DialogueScene(Scene):
    overlay = True
    CPS = 70

    def __init__(self, game, who, text_):
        super().__init__(game)
        self.who = who
        lines = ui.wrap(text_, 440, 14)
        self.pages = [lines[i:i + 4] for i in range(0, len(lines), 4)] or [[""]]
        self.page = 0
        self.shown = 0.0
        self.rect = pygame.Rect(8, S.VIEW_H - 92, S.VIEW_W - 16, 84)

    def page_len(self):
        return sum(len(line) for line in self.pages[self.page])

    def handle_event(self, ev):
        if is_confirm(ev) or is_cancel(ev):
            if self.shown < self.page_len():
                self.shown = self.page_len()
            elif self.page + 1 < len(self.pages):
                self.page += 1
                self.shown = 0
                self.game.audio.sfx("cursor")
            else:
                self.game.audio.sfx("cursor")
                self.game.pop()

    def update(self, dt):
        if self.shown < self.page_len():
            speed = self.CPS * getattr(self.game, "options", {}).get("text_speed", 1.0)
            self.shown += dt * speed
            if pygame.key.get_pressed()[pygame.K_LSHIFT]:
                self.shown += dt * speed * 3

    def draw(self, surf):
        ui.window(surf, self.rect)
        if self.who:
            w = ui.text_width(self.who, 13) + 16
            tab = pygame.Rect(self.rect.x + 8, self.rect.y - 18, w, 20)
            ui.window(surf, tab)
            ui.text(surf, self.who, (tab.x + 8, tab.y + 4), S.UI_HILITE, 13)
        left = int(self.shown)
        y = self.rect.y + 10
        for line in self.pages[self.page]:
            seg = line[:max(0, left)]
            left -= len(line)
            ui.text(surf, seg, (self.rect.x + 12, y))
            y += 17
        if self.shown >= self.page_len():
            t = pygame.time.get_ticks() // 300 % 2
            pygame.draw.polygon(surf, S.UI_HILITE, [(self.rect.right - 18, self.rect.bottom - 14 + t),
                                                     (self.rect.right - 10, self.rect.bottom - 14 + t),
                                                     (self.rect.right - 14, self.rect.bottom - 9 + t)])


class ChoiceScene(Scene):
    overlay = True

    def __init__(self, game, prompt, options, who=None):
        super().__init__(game)
        self.prompt = prompt
        self.who = who
        self.result = len(options) - 1
        w = max(ui.text_width(o, 14) for o in options) + 40
        h = len(options) * 18 + 14
        self.menu = ui.Menu(options, (S.VIEW_W - w - 12, S.VIEW_H - 100 - h, w, h), row_h=18)
        self.box = pygame.Rect(8, S.VIEW_H - 92, S.VIEW_W - 16, 84)
        self.lines = ui.wrap(prompt, 440, 14)[:4] if prompt else []

    def handle_event(self, ev):
        r = self.menu.handle(ev, self.game.audio)
        if r:
            if r[0] == "select":
                self.result = r[1]
                self.game.pop()
            elif r[0] == "cancel":
                self.result = len(self.menu.options) - 1
                self.game.pop()

    def draw(self, surf):
        if self.lines:
            ui.window(surf, self.box)
            if self.who:
                w = ui.text_width(self.who, 13) + 16
                tab = pygame.Rect(self.box.x + 8, self.box.y - 18, w, 20)
                ui.window(surf, tab)
                ui.text(surf, self.who, (tab.x + 8, tab.y + 4), S.UI_HILITE, 13)
            for i, line in enumerate(self.lines):
                ui.text(surf, line, (self.box.x + 12, self.box.y + 10 + i * 17))
        self.menu.draw(surf)


class Toast(Scene):
    """Brief centered notice that dismisses itself."""
    overlay = True

    def __init__(self, game, msg, secs=1.4):
        super().__init__(game)
        self.msg = msg
        self.t = secs

    def handle_event(self, ev):
        if is_confirm(ev) or is_cancel(ev):
            self.game.pop()

    def update(self, dt):
        self.t -= dt
        if self.t <= 0:
            self.game.pop()

    def draw(self, surf):
        w = ui.text_width(self.msg, 14) + 30
        r = pygame.Rect((S.VIEW_W - w) // 2, 40, w, 28)
        ui.window(surf, r)
        ui.text(surf, self.msg, (r.centerx, r.y + 7), S.UI_TEXT, 14, center=True)


class Wait(Scene):
    overlay = True

    def __init__(self, game, secs):
        super().__init__(game)
        self.t = secs

    def update(self, dt):
        self.t -= dt
        if self.t <= 0:
            self.game.pop()
