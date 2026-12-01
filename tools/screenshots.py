"""Capture gameplay screenshots into docs/ (headless)."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tests"))
from helpers import game, step, key, Z, ROOT  # noqa: E402
from test_game import fresh_state  # noqa: E402
import pygame  # noqa: E402

OUT = os.path.join(ROOT, "docs")
os.makedirs(OUT, exist_ok=True)


def save(g, name, scale=2):
    img = pygame.transform.scale(g.screen, (g.screen.get_width() * scale, g.screen.get_height() * scale))
    pygame.image.save(img, os.path.join(OUT, name))


def main():
    from rpg.scenes.title import TitleScene
    from rpg.scenes.world import WorldScene
    from rpg.scenes.battle import BattleScene
    from rpg.scenes.menu import MenuScene
    from rpg.scenes.shop import ShopScene
    from rpg.scenes.common import DialogueScene
    g = game()
    g.reset(TitleScene(g))
    step(g, 40)
    save(g, "title.png")

    g.state = fresh_state(6, ("kael", "lyra"))
    g.state.flags.update({"met_elder", "talked_mom"})
    g.state.map_id, g.state.pos = "brinehollow", (17, 10)
    g.reset(WorldScene(g))
    step(g, 100)
    g.push(DialogueScene(g, "Elder Maren", "Long ago the Drowned King ruled these shores. His crown was shattered "
                                           "into five shards and scattered so he could never rise again."))
    step(g, 120)
    save(g, "village.png")

    g.state.map_id, g.state.pos = "overworld", (26, 33)
    g.reset(WorldScene(g))
    step(g, 100)
    save(g, "overworld.png")
    g.state.map_id, g.state.pos = "overworld", (13, 35)
    g.reset(WorldScene(g))
    step(g, 100)
    g.scene.show_map = True
    step(g, 2)
    save(g, "worldmap.png")

    g.state = fresh_state(14, ("kael", "lyra", "brom"))
    g.state.map_id, g.state.pos = "emberdeep", (21, 22)
    g.reset(WorldScene(g))
    step(g, 100)
    save(g, "dungeon.png")

    b = BattleScene(g, ["fire_bat", "magma_slime", "salamander"], bg="ember")
    g.push(b)
    step(g, 90)
    while b.mode != "command":
        step(g, 1)
    step(g, 1, [key(Z)])
    step(g, 10)
    save(g, "battle.png")
    g.reset(WorldScene(g))
    step(g, 30)
    b = BattleScene(g, ["magma_wyrm"], bg="ember", boss=True, music="boss")
    g.push(b)
    while b.mode != "command":
        step(g, 1)
    b.cmd_menu.index = 1
    step(g, 1, [key(Z)])
    step(g, 10)
    save(g, "boss.png")

    g.reset(WorldScene(g))
    step(g, 30)
    g.push(MenuScene(g))
    step(g, 20)
    save(g, "menu.png")
    g.state.bestiary.update(["slime", "rat", "crab", "wolf", "sprite", "spider", "thornmother", "salamander"])
    g.scene.main.index = 5
    step(g, 1, [key(Z)])
    g.scene.sub.list.index = 9
    step(g, 5)
    save(g, "bestiary.png")
    g.reset(WorldScene(g))
    g.push(ShopScene(g, "camp_trader"))
    step(g, 2, [key(Z)])
    step(g, 10)
    save(g, "shop.png")
    print("screenshots saved to", OUT)


if __name__ == "__main__":
    main()
