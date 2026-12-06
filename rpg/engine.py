"""Main loop, scene stack and input mapping."""
import pygame

from . import settings as S

CONFIRM_KEYS = (pygame.K_z, pygame.K_RETURN, pygame.K_SPACE, pygame.K_KP_ENTER)
CANCEL_KEYS = (pygame.K_x, pygame.K_ESCAPE, pygame.K_BACKSPACE)
MENU_KEYS = (pygame.K_ESCAPE, pygame.K_c, pygame.K_TAB)
UP_KEYS = (pygame.K_UP, pygame.K_w)
DOWN_KEYS = (pygame.K_DOWN, pygame.K_s)
LEFT_KEYS = (pygame.K_LEFT, pygame.K_a)
RIGHT_KEYS = (pygame.K_RIGHT, pygame.K_d)


def is_confirm(ev):
    return ev.type == pygame.KEYDOWN and ev.key in CONFIRM_KEYS


def is_cancel(ev):
    return ev.type == pygame.KEYDOWN and ev.key in CANCEL_KEYS


def key_dir(ev):
    """Return (dx, dy) for a KEYDOWN direction key, else None."""
    if ev.type != pygame.KEYDOWN:
        return None
    if ev.key in UP_KEYS:
        return (0, -1)
    if ev.key in DOWN_KEYS:
        return (0, 1)
    if ev.key in LEFT_KEYS:
        return (-1, 0)
    if ev.key in RIGHT_KEYS:
        return (1, 0)
    return None


FORCED = {"dir": None, "run": False}


def held_dir():
    if FORCED["dir"] is not None:
        return FORCED["dir"]
    keys = pygame.key.get_pressed()
    if any(keys[k] for k in UP_KEYS):
        return (0, -1)
    if any(keys[k] for k in DOWN_KEYS):
        return (0, 1)
    if any(keys[k] for k in LEFT_KEYS):
        return (-1, 0)
    if any(keys[k] for k in RIGHT_KEYS):
        return (1, 0)
    return None


class Scene:
    """Base scene. Overlay scenes draw on top of the scene beneath them."""
    overlay = False

    def __init__(self, game):
        self.game = game

    def enter(self):
        pass

    def resume(self):
        pass

    def handle_event(self, ev):
        pass

    def update(self, dt):
        pass

    def draw(self, surf):
        pass


class Game:
    def __init__(self, headless=False):
        self.headless = headless
        pygame.init()
        flags = pygame.SCALED if not headless else 0
        try:
            self.window = pygame.display.set_mode((S.VIEW_W, S.VIEW_H), flags)
        except pygame.error:
            self.window = pygame.display.set_mode((S.VIEW_W, S.VIEW_H))
        pygame.display.set_caption(S.TITLE)
        self.screen = pygame.Surface((S.VIEW_W, S.VIEW_H))
        self.clock = pygame.time.Clock()
        self.stack = []
        self.running = True
        self.state = None
        self.checkpoint = None
        self.time = 0.0
        self.fade = 0.0
        self.fade_dir = 0
        self.fade_cb = None
        from . import audio, assets
        self.options = S.load_options() if not headless else dict(S.DEFAULT_OPTIONS)
        self.audio = audio.Audio(enabled=not headless)
        self.audio.music_vol = self.options["music"]
        self.audio.sfx_vol = self.options["sfx"]
        assets.init()
        try:
            pygame.display.set_icon(assets.icon())
        except pygame.error:
            pass

    @property
    def scene(self):
        return self.stack[-1] if self.stack else None

    def push(self, scene):
        self.stack.append(scene)
        scene.enter()

    def pop(self):
        if self.stack:
            self.stack.pop()
        if self.stack:
            self.stack[-1].resume()

    def replace(self, scene):
        if self.stack:
            self.stack.pop()
        self.push(scene)

    def reset(self, scene):
        self.stack = []
        self.push(scene)

    def pop_to(self, cls):
        while self.stack and not isinstance(self.stack[-1], cls):
            self.stack.pop()
        if self.stack:
            self.stack[-1].resume()

    def find(self, cls):
        for sc in reversed(self.stack):
            if isinstance(sc, cls):
                return sc
        return None

    def fade_to(self, callback, speed=4.0):
        """Fade out, run callback, fade back in; returns True if scheduled, False if already fading out."""
        if self.fade_dir == 1:
            return False
        self.fade_dir = 1
        self.fade_speed = speed
        self.fade_cb = callback
        return True

    @property
    def busy(self):
        return self.fade_dir != 0

    def step(self, dt, events):
        self.time += dt
        for ev in events:
            if ev.type == pygame.QUIT:
                self.running = False
            elif ev.type == pygame.KEYDOWN and ev.key == pygame.K_F11 and not self.headless:
                pygame.display.toggle_fullscreen()
            elif self.fade_dir != 1 and self.scene:
                self.scene.handle_event(ev)
        if self.fade_dir == 1:
            self.fade = min(1.0, self.fade + dt * self.fade_speed)
            if self.fade >= 1.0:
                cb, self.fade_cb = self.fade_cb, None
                if cb:
                    cb()
                self.fade_dir = -1
        elif self.fade_dir == -1:
            self.fade = max(0.0, self.fade - dt * self.fade_speed)
            if self.fade <= 0.0:
                self.fade_dir = 0
        for sc in self.stack[:-1]:
            if getattr(sc, "always_update", False):
                sc.update(dt)
        if self.scene:
            self.scene.update(dt)
        self.audio.update()
        self.render()

    def render(self):
        idx = len(self.stack) - 1
        while idx > 0 and self.stack[idx].overlay:
            idx -= 1
        for sc in self.stack[idx:]:
            sc.draw(self.screen)
        if self.fade > 0:
            veil = pygame.Surface((S.VIEW_W, S.VIEW_H))
            veil.set_alpha(int(255 * self.fade))
            self.screen.blit(veil, (0, 0))
        self.window.blit(self.screen, (0, 0))
        pygame.display.flip()

    def run(self):
        while self.running and self.stack:
            dt = min(self.clock.tick(S.FPS) / 1000.0, 0.05)
            self.step(dt, pygame.event.get())
        self.audio.close()
        pygame.quit()
