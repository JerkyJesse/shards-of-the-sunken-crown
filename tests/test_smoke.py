"""Boot-to-world smoke test plus screenshots."""
from helpers import game, step, press, run_until, Z, X, DOWN, RIGHT, FORCED, ROOT
import os

import pygame


def shot(g, name):
    out = os.path.join(ROOT, ".scratch")
    os.makedirs(out, exist_ok=True)
    pygame.image.save(g.screen, os.path.join(out, name))


def test_boot_to_world():
    from rpg.scenes.title import TitleScene, PrologueScene
    from rpg.scenes.world import WorldScene
    g = game()
    g.reset(TitleScene(g))
    step(g, 30)
    shot(g, "title.png")
    g.scene.menu.index = 0
    press(g, Z, 40)
    assert isinstance(g.scene, PrologueScene), g.scene
    step(g, 10)
    shot(g, "prologue.png")
    press(g, X, 60)
    assert isinstance(g.scene, WorldScene), g.scene
    w = g.scene
    assert w.map["id"] == "home"
    step(g, 20)
    shot(g, "home.png")
    FORCED["dir"] = (1, 0)
    step(g, 60)
    FORCED["dir"] = None
    step(g, 10)
    assert w.player.x > 2


if __name__ == "__main__":
    test_boot_to_world()
    print("smoke ok")
