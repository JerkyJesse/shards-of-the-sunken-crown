import os
import sys

os.environ["SDL_VIDEODRIVER"] = "dummy"
ROOT = sys.argv[1]
OUT = sys.argv[2]
sys.path.insert(0, ROOT)
import pygame  # noqa: E402

pygame.init()
pygame.display.set_mode((10, 10))
from rpg import assets, world_data, mapgrid  # noqa: E402

assets.init()
for mid in world_data.BUILDERS:
    m = world_data.get_map(mid)
    rows = m["grid"]
    h, w = len(rows), max(len(r) for r in rows)
    bad = [i for i, r in enumerate(rows) if len(r) != w]
    surf = pygame.Surface((w * 16, h * 16))
    for y, r in enumerate(rows):
        for x, ch in enumerate(r):
            surf.blit(assets.tile(mapgrid.LEGEND.get(ch, "void"), x, y), (x * 16, y * 16))
    for e in m["entities"]:
        col = {"npc": (255, 0, 255), "warp": (0, 255, 255), "chest": (255, 200, 0), "save": (0, 120, 255),
               "barrier": (255, 0, 0), "boss": (255, 60, 0), "trigger": (0, 255, 0), "door": (255, 255, 255),
               "pickup": (200, 255, 200), "sign": (200, 200, 200)}[e["type"]]
        ww, hh = e.get("w", 1), e.get("h", 1)
        pygame.draw.rect(surf, col, (e["x"] * 16 + 2, e["y"] * 16 + 2, ww * 16 - 4, hh * 16 - 4), 2)
        under = rows[e["y"]][e["x"]]
        if e["type"] in ("npc", "chest", "save", "trigger", "pickup", "boss") and under in mapgrid.SOLID:
            print(f"  {mid}: {e['type']} {e['id']} on solid '{under}' at {e['x']},{e['y']}")
    pygame.image.save(surf, os.path.join(OUT, f"map_{mid}.png"))
    print(mid, w, h, "bad rows" if bad else "ok")
