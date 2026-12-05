"""Shared helpers for headless tests."""
import os
import sys
import tempfile

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
os.environ["SOTSC_SAVE_DIR"] = tempfile.mkdtemp(prefix="sotsc_test_saves_")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import pygame  # noqa: E402

from rpg.engine import Game, FORCED  # noqa: E402, F401

_game = None


def game():
    global _game
    if _game is None:
        _game = Game(headless=True)
    return _game


def key(k):
    return pygame.event.Event(pygame.KEYDOWN, key=k, mod=0, unicode="")


Z = pygame.K_z
X = pygame.K_x
UP, DOWN, LEFT, RIGHT = pygame.K_UP, pygame.K_DOWN, pygame.K_LEFT, pygame.K_RIGHT


def step(g, n=1, events=None, dt=1 / 30):
    for i in range(n):
        g.step(dt, events if (events and i == 0) else [])


def press(g, k, frames=2):
    step(g, 1, [key(k)])
    step(g, frames)


def run_until(g, cond, max_frames=20000, auto_confirm=True, every=3):
    """Step until cond() is true, pressing Z periodically to advance dialogue/battles."""
    for i in range(max_frames):
        if cond():
            return True
        name = g.scene.__class__.__name__ if g.scene else ""
        k = X if name in ("ShopScene", "SaveLoadScene", "MenuScene") else Z
        evs = [key(k)] if auto_confirm and i % every == 0 else []
        g.step(1 / 30, evs)
    return cond()
