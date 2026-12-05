"""Capture v2 real-time gameplay screenshots into docs/ (headless)."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tests"))
from helpers import game, step, key, Z, FORCED, ROOT  # noqa: E402
from test_action import make_state  # noqa: E402
import pygame  # noqa: E402

OUT = os.path.join(ROOT, "docs")
os.makedirs(OUT, exist_ok=True)


def save(g, name, scale=2):
    img = pygame.transform.scale(g.screen, (g.screen.get_width() * scale, g.screen.get_height() * scale))
    pygame.image.save(img, os.path.join(OUT, name))


def drive_at_enemies(g, scene, frames, cast_every=24, stop_near=0):
    """Walk the local hero toward the nearest enemy, swinging and casting slot 1; stop early when one is close."""
    sim = scene.sim
    for i in range(frames):
        me, evs = sim.player(0), []
        foes = [e for e in sim.enemies() if e.alive]
        if me and me.alive and foes and g.scene is scene:
            f = min(foes, key=lambda e: (e.x - me.x) ** 2 + (e.y - me.y) ** 2)
            dx, dy = f.x - me.x, f.y - me.y
            d = max(1e-6, (dx * dx + dy * dy) ** 0.5)
            if stop_near and i > 30 and d < stop_near:
                break
            FORCED["dir"] = (dx / d, dy / d) if d > 18 else (0, 0)
            me.fx, me.fy = dx / d, dy / d
            if d < 30:
                evs.append(key(Z))
            if i % cast_every == 0 and d < 160:
                evs.append(key(pygame.K_1))
        g.step(1 / 30, evs)
    FORCED["dir"] = None


def main():
    from rpg import spells as SP
    from rpg.scenes.title import TitleScene
    from rpg.scenes.play import PlayScene
    from rpg.scenes.menu import MenuScene
    from rpg.scenes.shop import ShopScene
    from rpg.scenes.spellcraft import SpellcraftScene
    from rpg.scenes.common import DialogueScene
    from rpg.world_data import get_map
    g = game()
    g.reset(TitleScene(g))
    step(g, 40)
    save(g, "title.png")

    g.state = make_state(6, ("kael", "lyra"), "brinehollow", (17, 10))
    g.state.flags.update({"met_elder", "talked_mom"})
    g.reset(PlayScene(g))
    step(g, 60)
    g.push(DialogueScene(g, "Elder Maren", "Long ago the Drowned King ruled these shores. His crown was shattered "
                                           "into five shards and scattered so he could never rise again."))
    step(g, 120)
    save(g, "village.png")

    g.state = make_state(6, ("kael", "lyra"), "thornwood", (19, 30))
    g.state.add_item("potion", 5)
    g.reset(PlayScene(g))
    step(g, 10)
    drive_at_enemies(g, g.scene, 300, cast_every=40, stop_near=40)
    save(g, "combat.png")
    g.scene.show_map = True
    step(g, 2)
    save(g, "worldmap.png")

    g.state = make_state(14, ("kael", "lyra", "brom"), "emberdeep", (21, 22))
    g.reset(PlayScene(g))
    step(g, 60)
    save(g, "dungeon.png")

    ent = next(e for e in get_map("emberdeep")["entities"] if e["id"] == "wyrm")
    g.state = make_state(18, ("kael", "lyra", "brom"), "emberdeep", (ent["x"], ent["y"] + 3))
    g.state.add_item("hi_potion", 6)
    g.reset(PlayScene(g))
    p = g.scene
    for e in list(p.sim.enemies()):
        p.sim.actors.remove(e)
    p.run_script(p.talk_script(ent), ent)
    for _ in range(200):
        if g.scene is not p:
            step(g, 1, [key(Z)])
        elif p.sim.enemies():
            break
        else:
            step(g, 1)
    drive_at_enemies(g, p, 45)
    save(g, "boss.png")

    g.state = make_state(12, ("kael", "lyra", "brom"), "brinehollow", (17, 10))
    g.state.bestiary.update(["slime", "rat", "crab", "wolf", "sprite", "spider", "thornmother", "salamander"])
    g.reset(PlayScene(g))
    step(g, 30)
    g.push(MenuScene(g, g.scene))
    step(g, 20)
    save(g, "menu.png")
    g.scene.main.index = 5
    step(g, 1, [key(Z)])
    step(g, 5)
    save(g, "bestiary.png")
    g.pop()

    lyra = g.state.party[1]
    lyra.spells = [SP.make(["fire", "water"], "orb", ["split", "homing"]), SP.make(["bolt"], "beam", ["chain"]),
                   None, None]
    for rune in ("rune_water", "rune_bolt", "rune_ice", "form_orb", "form_beam", "mod_split", "mod_homing",
                 "mod_chain"):
        g.state.add_item(rune, 1)
    g.push(SpellcraftScene(g, list(g.state.party)))
    g.scene.ci = 1
    step(g, 10)
    save(g, "spellcraft.png")
    g.pop()

    g.push(ShopScene(g, "brine_general"))
    step(g, 2, [key(Z)])
    step(g, 10)
    save(g, "shop.png")

    g.state = make_state(20, ("lyra",))
    g.reset(PlayScene(g, mode="arena", bots=2))
    a = g.scene
    me = a.sim.player(0)
    me.char.spells = [SP.make(["fire", "water"], "orb", ["split", "homing"]), SP.make(["bolt"], "beam", ["chain"]),
                      SP.make(["ice", "earth"], "wall", ["linger"]), SP.make(["life", "holy"], "nova", ["big"])]
    me.refresh_spells()
    for i in range(240):
        g.step(1 / 30, [key([pygame.K_1, pygame.K_2, pygame.K_3, pygame.K_4][(i // 20) % 4])] if i % 20 == 0 else [])
    save(g, "arena.png")
    print("screenshots saved to", OUT)


if __name__ == "__main__":
    main()
