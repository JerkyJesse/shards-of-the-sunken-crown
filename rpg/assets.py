"""Procedural pixel art: map tiles, character sprites, enemy portraits, icons."""
import math
import random

import pygame

T = 16
_tiles = {}
_sprites = {}
_enemies = {}
_misc = {}


def _rng(seed):
    return random.Random(seed)


def shade(c, k):
    return tuple(max(0, min(255, int(v * k))) for v in c)


def speckle(surf, colors, n, seed, rect=None):
    r = _rng(seed)
    rect = rect or surf.get_rect()
    for _ in range(n):
        surf.set_at((r.randrange(rect.x, rect.right), r.randrange(rect.y, rect.bottom)), r.choice(colors))


# ---------------------------------------------------------------- tiles
def t_grass(seed=0, base=(72, 160, 72)):
    s = pygame.Surface((T, T))
    s.fill(base)
    speckle(s, [shade(base, 0.82), shade(base, 1.12)], 22, seed)
    r = _rng(seed + 9)
    for _ in range(3):
        x, y = r.randrange(1, 15), r.randrange(2, 15)
        pygame.draw.line(s, shade(base, 0.7), (x, y), (x, y - 2))
    return s


def t_flowers(seed=0):
    s = t_grass(seed)
    r = _rng(seed + 3)
    for _ in range(4):
        x, y = r.randrange(2, 14), r.randrange(2, 14)
        col = r.choice([(250, 240, 120), (250, 140, 170), (240, 240, 250), (160, 180, 255)])
        s.set_at((x, y), col)
        s.set_at((x + 1, y), shade(col, 0.8))
        s.set_at((x, y + 1), shade(col, 0.8))
    return s


def t_tallgrass(seed=0):
    s = t_grass(seed, (64, 146, 64))
    r = _rng(seed + 5)
    for i in range(7):
        x = r.randrange(1, 15)
        y = r.randrange(9, 16)
        pygame.draw.line(s, (40, 110, 44), (x, y), (x - 1, y - 6))
        pygame.draw.line(s, (100, 190, 90), (x + 1, y), (x + 2, y - 5))
    return s


def t_tree(seed=0, ground=None, kind="oak"):
    s = ground.copy() if ground else t_grass(seed)
    if kind == "pine":
        pygame.draw.rect(s, (90, 60, 40), (7, 12, 2, 4))
        for i, (w, y) in enumerate(((12, 9), (10, 6), (7, 3), (4, 1))):
            pts = [(8 - w // 2 - 1, y + 4), (8 + w // 2, y + 4), (8, y - 2)]
            pygame.draw.polygon(s, (20, 80, 50), pts)
            pygame.draw.polygon(s, (40, 120, 70), [(8 - w // 2 + 1, y + 3), (8, y + 3), (8, y - 1)])
        if kind == "pine" and ground is not None and ground.get_at((0, 0))[0] > 200:
            pygame.draw.line(s, (240, 245, 255), (4, 12), (8, 9))
            pygame.draw.line(s, (240, 245, 255), (6, 6), (8, 4))
        return s
    pygame.draw.rect(s, (96, 64, 40), (6, 10, 4, 6))
    pygame.draw.line(s, (70, 44, 28), (6, 10), (6, 15))
    pygame.draw.circle(s, (24, 92, 40), (8, 7), 7)
    pygame.draw.circle(s, (40, 124, 52), (7, 6), 5)
    pygame.draw.circle(s, (70, 156, 70), (6, 4), 2)
    speckle(s, [(20, 80, 34), (60, 140, 60)], 10, seed + 2, pygame.Rect(3, 2, 10, 9))
    return s


def t_water(frame=0, deep=False):
    base = (40, 90, 190) if not deep else (24, 50, 130)
    s = pygame.Surface((T, T))
    s.fill(base)
    for y in range(0, T, 4):
        off = (frame * 2 + y) % T
        pygame.draw.line(s, shade(base, 1.35), (off, y + 1), ((off + 4) % T, y + 1))
        pygame.draw.line(s, shade(base, 0.8), ((off + 8) % T, y + 3), ((off + 11) % T, y + 3))
    return s


def t_sand(seed=0):
    s = pygame.Surface((T, T))
    s.fill((222, 202, 140))
    speckle(s, [(200, 180, 120), (236, 220, 170)], 18, seed)
    return s


def t_path(seed=0):
    s = pygame.Surface((T, T))
    s.fill((180, 144, 96))
    speckle(s, [(160, 124, 80), (200, 166, 116), (140, 110, 74)], 22, seed)
    return s


def t_stonefloor(seed=0, base=(130, 128, 136)):
    s = pygame.Surface((T, T))
    s.fill(base)
    pygame.draw.line(s, shade(base, 0.7), (0, 7), (15, 7))
    pygame.draw.line(s, shade(base, 0.7), (0, 15), (15, 15))
    pygame.draw.line(s, shade(base, 0.7), (7, 0), (7, 7))
    pygame.draw.line(s, shade(base, 0.7), (12, 8), (12, 15))
    pygame.draw.line(s, shade(base, 0.7), (3, 8), (3, 15))
    speckle(s, [shade(base, 0.9), shade(base, 1.1)], 10, seed)
    return s


def t_woodfloor(seed=0):
    s = pygame.Surface((T, T))
    s.fill((150, 100, 60))
    for y in (0, 4, 8, 12):
        pygame.draw.line(s, (110, 70, 40), (0, y), (15, y))
    r = _rng(seed)
    for y in (0, 4, 8, 12):
        x = r.randrange(2, 14)
        pygame.draw.line(s, (110, 70, 40), (x, y), (x, y + 3))
    return s


def t_wall(base=(110, 108, 120), seed=0):
    s = pygame.Surface((T, T))
    s.fill(base)
    dark = shade(base, 0.6)
    for row, y in enumerate((0, 5, 10)):
        pygame.draw.line(s, dark, (0, y), (15, y))
        off = 0 if row % 2 == 0 else 4
        for x in range(off, T, 8):
            pygame.draw.line(s, dark, (x, y), (x, y + 4))
    pygame.draw.line(s, dark, (0, 15), (15, 15))
    speckle(s, [shade(base, 1.15)], 8, seed)
    return s


def t_house_wall():
    s = pygame.Surface((T, T))
    s.fill((214, 196, 160))
    pygame.draw.line(s, (120, 84, 50), (0, 0), (0, 15), 2)
    pygame.draw.line(s, (120, 84, 50), (15, 0), (15, 15), 2)
    pygame.draw.line(s, (120, 84, 50), (0, 8), (15, 8))
    speckle(s, [(200, 182, 146)], 10, 4)
    return s


def t_window():
    s = t_house_wall()
    pygame.draw.rect(s, (90, 60, 30), (4, 3, 8, 8))
    pygame.draw.rect(s, (150, 200, 240), (5, 4, 6, 6))
    pygame.draw.line(s, (90, 60, 30), (8, 4), (8, 9))
    pygame.draw.line(s, (220, 240, 255), (5, 4), (6, 4))
    return s


def t_roof(color=(170, 60, 50), edge=False):
    s = pygame.Surface((T, T))
    s.fill(color)
    for y in range(0, T, 4):
        pygame.draw.line(s, shade(color, 0.72), (0, y + 3), (15, y + 3))
        off = 0 if (y // 4) % 2 == 0 else 4
        for x in range(off, T, 8):
            pygame.draw.line(s, shade(color, 0.8), (x, y), (x, y + 3))
    if edge:
        pygame.draw.rect(s, shade(color, 0.5), (0, 13, 16, 3))
    return s


def t_door(color=(110, 70, 40)):
    s = t_house_wall()
    pygame.draw.rect(s, shade(color, 0.6), (3, 2, 10, 14))
    pygame.draw.rect(s, color, (4, 3, 8, 13))
    pygame.draw.line(s, shade(color, 0.7), (8, 3), (8, 15))
    s.set_at((10, 10), (240, 210, 90))
    return s


def t_cavedoor(base=(70, 60, 56)):
    s = t_rock(base)
    pygame.draw.ellipse(s, (10, 8, 12), (2, 3, 12, 16))
    pygame.draw.rect(s, (10, 8, 12), (2, 11, 12, 5))
    return s


def t_bridge(vertical=False):
    s = pygame.Surface((T, T))
    s.fill((40, 90, 190))
    if vertical:
        pygame.draw.rect(s, (150, 104, 60), (2, 0, 12, 16))
        for y in range(0, T, 4):
            pygame.draw.line(s, (100, 66, 36), (2, y), (13, y))
        pygame.draw.line(s, (90, 56, 30), (2, 0), (2, 15))
        pygame.draw.line(s, (90, 56, 30), (13, 0), (13, 15))
    else:
        pygame.draw.rect(s, (150, 104, 60), (0, 2, 16, 12))
        for x in range(0, T, 4):
            pygame.draw.line(s, (100, 66, 36), (x, 2), (x, 13))
        pygame.draw.line(s, (90, 56, 30), (0, 2), (15, 2))
        pygame.draw.line(s, (90, 56, 30), (0, 13), (15, 13))
    return s


def t_rock(base=(120, 110, 100), seed=0):
    s = pygame.Surface((T, T))
    s.fill(shade(base, 0.7))
    r = _rng(seed + 31)
    for _ in range(5):
        x, y = r.randrange(0, 16), r.randrange(0, 16)
        rad = r.randrange(3, 7)
        pygame.draw.circle(s, base, (x, y), rad)
        pygame.draw.circle(s, shade(base, 1.2), (x - 1, y - 1), max(1, rad - 3))
    return s


def t_mountain(seed=0, snow=False):
    ground = t_snow(seed) if snow else t_grass(seed, (96, 150, 80))
    s = ground.copy()
    pygame.draw.polygon(s, (110, 96, 84), [(0, 15), (8, 1), (15, 15)])
    pygame.draw.polygon(s, (140, 124, 108), [(3, 15), (8, 1), (9, 15)])
    pygame.draw.polygon(s, (245, 245, 255) if snow else (220, 220, 230), [(6, 5), (8, 1), (10, 5), (8, 4)])
    return s


def t_lava(frame=0):
    s = pygame.Surface((T, T))
    s.fill((200, 60, 20))
    r = _rng(77)
    for i in range(6):
        x = (r.randrange(16) + frame) % 16
        y = (r.randrange(16) + frame // 2) % 16
        pygame.draw.circle(s, (250, 160, 40), (x, y), 2)
        s.set_at((x, y), (255, 240, 140))
    return s


def t_ice(seed=0):
    s = pygame.Surface((T, T))
    s.fill((180, 220, 240))
    pygame.draw.line(s, (230, 250, 255), (2, 12), (9, 5))
    pygame.draw.line(s, (230, 250, 255), (8, 14), (13, 9))
    speckle(s, [(160, 200, 230)], 8, seed)
    return s


def t_snow(seed=0):
    s = pygame.Surface((T, T))
    s.fill((236, 240, 248))
    speckle(s, [(210, 220, 236), (250, 250, 255)], 16, seed)
    return s


def t_cavefloor(seed=0, base=(92, 80, 72)):
    s = pygame.Surface((T, T))
    s.fill(base)
    speckle(s, [shade(base, 0.8), shade(base, 1.15)], 26, seed)
    return s


def t_stairs(down=True):
    s = t_stonefloor(3)
    for i in range(4):
        c = 60 + i * 30 if down else 180 - i * 30
        pygame.draw.rect(s, (c, c, c + 10), (2, 2 + i * 3, 12, 3))
    return s


def t_fence(ground=None):
    s = ground.copy() if ground else t_grass(5)
    pygame.draw.line(s, (130, 90, 50), (0, 6), (15, 6), 2)
    pygame.draw.line(s, (130, 90, 50), (0, 11), (15, 11), 2)
    for x in (2, 13):
        pygame.draw.rect(s, (110, 74, 40), (x, 3, 2, 12))
    return s


def t_thorns(ground=None):
    s = ground.copy() if ground else t_grass(7)
    r = _rng(12)
    for _ in range(9):
        x, y = r.randrange(1, 15), r.randrange(4, 15)
        pygame.draw.line(s, (60, 40, 50), (x, y), (x + r.randrange(-4, 5), y - r.randrange(3, 8)), 2)
    for _ in range(8):
        s.set_at((r.randrange(16), r.randrange(4, 16)), (180, 40, 60))
    return s


def t_icewall():
    s = pygame.Surface((T, T))
    s.fill((150, 210, 240))
    pygame.draw.polygon(s, (200, 240, 255), [(0, 15), (4, 2), (8, 15)])
    pygame.draw.polygon(s, (120, 190, 230), [(6, 15), (11, 0), (15, 15)])
    pygame.draw.line(s, (240, 255, 255), (4, 3), (5, 10))
    return s


def t_gate():
    s = t_wall((90, 90, 100))
    pygame.draw.rect(s, (40, 40, 48), (2, 1, 12, 15))
    for x in range(3, 14, 3):
        pygame.draw.line(s, (150, 150, 160), (x, 1), (x, 15))
    pygame.draw.rect(s, (220, 190, 60), (6, 7, 4, 4))
    return s


def t_whirlpool(frame=0):
    s = t_water(frame, deep=True)
    for i in range(3):
        a = frame * 0.6 + i * 2.1
        for k in range(10):
            ang = a + k * 0.35
            rad = 1 + k * 0.6
            x = int(8 + math.cos(ang) * rad)
            y = int(8 + math.sin(ang) * rad)
            if 0 <= x < 16 and 0 <= y < 16:
                s.set_at((x, y), (180, 220, 255))
    return s


def t_counter():
    s = t_woodfloor(2)
    pygame.draw.rect(s, (120, 76, 40), (0, 2, 16, 12))
    pygame.draw.rect(s, (170, 116, 66), (0, 2, 16, 4))
    return s


def t_sign(ground=None):
    s = ground.copy() if ground else t_grass(1)
    pygame.draw.rect(s, (110, 74, 40), (7, 8, 2, 8))
    pygame.draw.rect(s, (170, 120, 70), (2, 2, 12, 7))
    pygame.draw.rect(s, (110, 74, 40), (2, 2, 12, 7), 1)
    for y in (4, 6):
        pygame.draw.line(s, (90, 60, 30), (4, y), (11, y))
    return s


def t_well(ground=None):
    s = ground.copy() if ground else t_grass(2)
    pygame.draw.ellipse(s, (120, 120, 130), (1, 5, 14, 10))
    pygame.draw.ellipse(s, (30, 50, 110), (4, 7, 8, 5))
    pygame.draw.line(s, (100, 70, 40), (2, 9), (2, 0))
    pygame.draw.line(s, (100, 70, 40), (13, 9), (13, 0))
    pygame.draw.line(s, (100, 70, 40), (2, 1), (13, 1), 2)
    return s


def t_crystal(ground=None, color=(120, 200, 255)):
    s = ground.copy() if ground else t_cavefloor(4)
    pygame.draw.polygon(s, color, [(5, 15), (7, 3), (10, 15)])
    pygame.draw.polygon(s, shade(color, 1.3), [(7, 15), (7, 3), (8, 15)])
    pygame.draw.polygon(s, shade(color, 0.7), [(10, 15), (12, 7), (14, 15)])
    return s


def t_torch(base=None):
    s = base.copy() if base else t_wall()
    pygame.draw.rect(s, (90, 60, 30), (7, 7, 2, 6))
    pygame.draw.circle(s, (250, 150, 40), (8, 5), 3)
    pygame.draw.circle(s, (255, 240, 150), (8, 5), 1)
    return s


def t_bed():
    s = t_woodfloor(1)
    pygame.draw.rect(s, (130, 80, 40), (1, 1, 14, 15))
    pygame.draw.rect(s, (240, 240, 240), (3, 2, 10, 4))
    pygame.draw.rect(s, (60, 90, 170), (2, 6, 12, 9))
    return s


def t_coral(frame=0):
    s = t_water(frame, deep=True)
    pygame.draw.line(s, (240, 110, 140), (5, 15), (5, 6), 2)
    pygame.draw.line(s, (240, 110, 140), (5, 9), (9, 5), 2)
    pygame.draw.line(s, (250, 170, 90), (11, 15), (12, 8), 2)
    return s


def t_seaweed_floor(seed=0):
    s = t_stonefloor(seed, (70, 110, 120))
    speckle(s, [(40, 140, 100), (60, 170, 120)], 10, seed + 4)
    return s


def t_pillar(base=(120, 130, 150)):
    s = t_stonefloor(4, (70, 100, 110))
    pygame.draw.rect(s, shade(base, 0.6), (3, 0, 10, 16))
    pygame.draw.rect(s, base, (4, 0, 7, 16))
    pygame.draw.line(s, shade(base, 1.3), (5, 0), (5, 15))
    return s


def t_void():
    s = pygame.Surface((T, T))
    s.fill((6, 6, 14))
    return s


def t_altar():
    s = t_stonefloor(9, (90, 90, 120))
    pygame.draw.rect(s, (200, 190, 220), (2, 5, 12, 9))
    pygame.draw.rect(s, (150, 140, 180), (2, 5, 12, 9), 1)
    pygame.draw.circle(s, (120, 220, 255), (8, 4), 2)
    return s


def t_town():
    s = t_grass(2)
    for (x, y, c) in ((1, 6, (190, 70, 60)), (8, 3, (70, 100, 180)), (6, 9, (190, 70, 60))):
        pygame.draw.rect(s, (220, 200, 160), (x + 1, y + 3, 6, 4))
        pygame.draw.polygon(s, c, [(x, y + 3), (x + 4, y), (x + 8, y + 3)])
        s.set_at((x + 4, y + 5), (90, 60, 30))
    return s


def t_ruins():
    s = t_snow(4)
    for x in (2, 7, 12):
        pygame.draw.rect(s, (150, 170, 200), (x, 4, 3, 12))
        pygame.draw.rect(s, (200, 220, 240), (x, 4, 1, 12))
    pygame.draw.rect(s, (150, 170, 200), (1, 2, 14, 3))
    pygame.draw.rect(s, (20, 30, 60), (5, 8, 6, 8))
    return s


def t_keepicon(frame=0):
    s = t_water(frame, True)
    pygame.draw.rect(s, (50, 80, 100), (2, 6, 12, 10))
    for x in (2, 6, 10):
        pygame.draw.rect(s, (60, 100, 120), (x, 2, 4, 5))
    pygame.draw.rect(s, (10, 20, 30), (6, 10, 4, 6))
    pygame.draw.circle(s, (120, 230, 255), (8, 5), 1)
    return s


def t_camp():
    s = t_grass(6)
    pygame.draw.polygon(s, (200, 170, 110), [(1, 14), (8, 2), (15, 14)])
    pygame.draw.polygon(s, (150, 120, 70), [(6, 14), (8, 7), (10, 14)])
    pygame.draw.line(s, (100, 70, 40), (8, 2), (8, 0))
    return s


def t_forestgate():
    s = t_grass(1)
    pygame.draw.circle(s, (24, 80, 40), (3, 4), 5)
    pygame.draw.circle(s, (24, 80, 40), (13, 4), 5)
    pygame.draw.rect(s, (180, 144, 96), (6, 4, 4, 12))
    pygame.draw.circle(s, (40, 110, 50), (8, 1), 4)
    return s


def build_tiles():
    grass = t_grass(1)
    snow = t_snow(3)
    cave = t_cavefloor(2)
    keepfloor = t_seaweed_floor(2)
    tiles = {
        "town": [t_town()],
        "ruins": [t_ruins()],
        "keepicon": [t_keepicon(f) for f in range(8)],
        "camp": [t_camp()],
        "forestgate": [t_forestgate()],
        "grass": [t_grass(i) for i in range(4)],
        "flowers": [t_flowers(i) for i in range(2)],
        "tallgrass": [t_tallgrass(i) for i in range(2)],
        "tree": [t_tree(i) for i in range(2)],
        "pine": [t_tree(i, t_grass(i, (60, 130, 70)), "pine") for i in range(2)],
        "snowpine": [t_tree(i, snow, "pine") for i in range(2)],
        "deadtree": [t_tree(i, cave, "pine") for i in range(1)],
        "water": [t_water(f) for f in range(8)],
        "deepwater": [t_water(f, True) for f in range(8)],
        "sand": [t_sand(i) for i in range(2)],
        "path": [t_path(i) for i in range(2)],
        "stone": [t_stonefloor(i) for i in range(2)],
        "wood": [t_woodfloor(i) for i in range(2)],
        "wall": [t_wall()],
        "darkwall": [t_wall((70, 64, 80))],
        "icewallt": [t_wall((150, 180, 210))],
        "keepwall": [t_wall((50, 80, 96))],
        "housewall": [t_house_wall()],
        "window": [t_window()],
        "roof": [t_roof()],
        "roofedge": [t_roof(edge=True)],
        "roof2": [t_roof((60, 90, 160))],
        "roof2edge": [t_roof((60, 90, 160), True)],
        "door": [t_door()],
        "cavedoor": [t_cavedoor()],
        "bridge": [t_bridge()],
        "vbridge": [t_bridge(True)],
        "rock": [t_rock(seed=i) for i in range(2)],
        "cavewall": [t_rock((64, 56, 62), i) for i in range(2)],
        "mountain": [t_mountain(i) for i in range(2)],
        "snowmountain": [t_mountain(i, True) for i in range(2)],
        "lava": [t_lava(f) for f in range(8)],
        "ice": [t_ice(i) for i in range(2)],
        "snow": [t_snow(i) for i in range(2)],
        "cave": [t_cavefloor(i, (112, 100, 88)) for i in range(2)],
        "ashfloor": [t_cavefloor(i, (122, 92, 74)) for i in range(2)],
        "stairs": [t_stairs()],
        "stairsup": [t_stairs(False)],
        "fence": [t_fence(grass)],
        "thorns": [t_thorns(grass)],
        "icebarrier": [t_icewall()],
        "gate": [t_gate()],
        "whirlpool": [t_whirlpool(f) for f in range(8)],
        "counter": [t_counter()],
        "sign": [t_sign(grass)],
        "well": [t_well(grass)],
        "crystal": [t_crystal(cave)],
        "icecrystal": [t_crystal(t_ice(1), (200, 240, 255))],
        "torch": [t_torch()],
        "bed": [t_bed()],
        "coral": [t_coral(f) for f in range(8)],
        "keepfloor": [keepfloor, t_seaweed_floor(5)],
        "pillar": [t_pillar()],
        "void": [t_void()],
        "altar": [t_altar()],
        "rubble": [t_rock((110, 100, 90), 9)],
    }
    return tiles


ANIMATED = {"water", "deepwater", "lava", "whirlpool", "coral", "keepicon"}


def tile(name, x=0, y=0, frame=0):
    variants = _tiles.get(name) or _tiles["void"]
    if name in ANIMATED:
        return variants[frame % len(variants)]
    return variants[(x * 7 + y * 13) % len(variants)]


# ---------------------------------------------------------------- characters
DOWN = [
    "................",
    ".....oooooo.....",
    "....ohhhhhho....",
    "...ohhhhhhhho...",
    "...ohssssssho...",
    "...osessssеso...",
    "....osssssso....",
    "...occsssscco...",
    "..occcccccccco..",
    "..osccccccccso..",
    "..osllllllllso..",
    "...oddddddddo...",
    "...oddo..oddo...",
    "...obbo..obbo...",
    "...oooo..oooo...",
    "................",
]
UP = [
    "................",
    ".....oooooo.....",
    "....ohhhhhho....",
    "...ohhhhhhhho...",
    "...ohhhhhhhho...",
    "...ohhhhhhhho...",
    "....ohhhhhho....",
    "...occhhhhcco...",
    "..occcccccccco..",
    "..osccccccccso..",
    "..osllllllllso..",
    "...oddddddddo...",
    "...oddo..oddo...",
    "...obbo..obbo...",
    "...oooo..oooo...",
    "................",
]
SIDE = [
    "................",
    ".....ooooo......",
    "....ohhhhho.....",
    "...ohhhhhhho....",
    "...osshhhhho....",
    "...oseshhhho....",
    "...ossssshho....",
    "....osssso......",
    "....occccco.....",
    "....occscco.....",
    "....olllllo.....",
    "....oddddo......",
    "....oddddo......",
    "....obbbbo......",
    "....oooooo......",
    "................",
]
SIDE_WALK = [
    "....oddddo......",
    "...oddoddo......",
    "...obbo.obbo....",
    "...ooo...ooo....",
]

PALETTES = {
    "hero": {"h": (120, 70, 30), "s": (250, 206, 160), "c": (50, 90, 200), "d": (60, 50, 70),
             "l": (200, 160, 60), "b": (90, 60, 40)},
    "mage": {"h": (150, 70, 190), "s": (250, 214, 180), "c": (120, 50, 160), "d": (90, 30, 120),
             "l": (240, 200, 80), "b": (60, 30, 80), "long": True},
    "cleric": {"h": (230, 230, 220), "s": (230, 190, 150), "c": (236, 236, 236), "d": (200, 200, 210),
               "l": (220, 180, 60), "b": (120, 90, 60)},
    "elder": {"h": (235, 235, 235), "s": (240, 200, 160), "c": (130, 90, 60), "d": (100, 70, 50),
              "l": (60, 140, 60), "b": (70, 50, 30)},
    "villager": {"h": (60, 40, 20), "s": (240, 196, 150), "c": (70, 150, 70), "d": (90, 70, 50),
                 "l": (130, 100, 60), "b": (80, 60, 40)},
    "villager2": {"h": (200, 150, 60), "s": (250, 210, 170), "c": (200, 70, 60), "d": (80, 60, 90),
                  "l": (240, 220, 200), "b": (80, 60, 40), "long": True},
    "villager3": {"h": (30, 30, 30), "s": (180, 130, 90), "c": (220, 180, 60), "d": (60, 60, 90),
                  "l": (120, 60, 30), "b": (60, 40, 30)},
    "child": {"h": (240, 200, 90), "s": (250, 214, 180), "c": (90, 180, 220), "d": (60, 90, 160),
              "l": (250, 250, 250), "b": (100, 70, 40)},
    "guard": {"h": (150, 150, 160), "s": (240, 196, 150), "c": (160, 160, 175), "d": (90, 90, 110),
              "l": (190, 50, 50), "b": (60, 60, 70)},
    "merchant": {"h": (90, 50, 30), "s": (240, 196, 150), "c": (200, 140, 50), "d": (120, 70, 30),
                 "l": (90, 40, 20), "b": (70, 40, 20)},
    "sailor": {"h": (40, 30, 20), "s": (210, 160, 120), "c": (240, 240, 250), "d": (40, 60, 140),
               "l": (40, 60, 140), "b": (40, 30, 30)},
    "pirate": {"h": (30, 20, 20), "s": (210, 160, 120), "c": (150, 30, 40), "d": (40, 30, 30),
               "l": (230, 200, 60), "b": (30, 20, 20)},
    "oldwoman": {"h": (200, 200, 210), "s": (240, 200, 170), "c": (110, 80, 140), "d": (70, 50, 90),
                 "l": (220, 220, 220), "b": (60, 40, 30), "long": True},
    "miner": {"h": (230, 200, 40), "s": (220, 170, 130), "c": (120, 90, 60), "d": (70, 60, 50),
              "l": (60, 60, 60), "b": (50, 40, 30)},
    "spirit": {"h": (170, 230, 255), "s": (200, 240, 255), "c": (120, 190, 240), "d": (80, 140, 210),
               "l": (230, 250, 255), "b": (80, 140, 210), "long": True},
    "noble": {"h": (220, 180, 80), "s": (250, 214, 180), "c": (60, 120, 90), "d": (40, 60, 50),
              "l": (230, 200, 70), "b": (40, 30, 30), "long": True},
}
OUTLINE = (24, 20, 28)
EYE = (30, 30, 50)


def _render_template(rows, pal):
    s = pygame.Surface((T, T), pygame.SRCALPHA)
    for y, row in enumerate(rows):
        for x, ch in enumerate(row[:T]):
            if ch == ".":
                continue
            if ch == "o":
                col = OUTLINE
            elif ch in ("e", "е"):
                col = EYE
            else:
                col = pal.get(ch, (255, 0, 255))
            s.set_at((x, y), col)
    return s


def _with_long_hair(rows, side=False):
    rows = [list(r) for r in rows]
    for y in (7, 8, 9):
        if side:
            for x in (9, 10):
                if rows[y][x] == ".":
                    rows[y][x] = "h"
        else:
            for x in (3, 12):
                if rows[y][x] in ".o":
                    rows[y][x] = "h"
    return ["".join(r) for r in rows]


def _walk_variant(rows):
    rows = list(rows)
    rows[12] = "...oddo..oddo..."
    rows[13] = "...obbo..oooo..."
    rows[14] = "...oooo........."
    return rows


def _side_walk(rows):
    rows = list(rows)
    rows[11:15] = SIDE_WALK
    return rows


def build_character(name):
    pal = PALETTES.get(name, PALETTES["villager"])
    long_hair = pal.get("long")
    down, up, side = DOWN, UP, SIDE
    if long_hair:
        down = _with_long_hair(down)
        up = _with_long_hair(up)
        side = _with_long_hair(side, True)
    frames = {}
    d0 = _render_template(down, pal)
    d1 = _render_template(_walk_variant(down), pal)
    d2 = pygame.transform.flip(d1, True, False)
    frames["down"] = [d0, d1, d0, d2]
    u0 = _render_template(up, pal)
    u1 = _render_template(_walk_variant(up), pal)
    u2 = pygame.transform.flip(u1, True, False)
    frames["up"] = [u0, u1, u0, u2]
    l0 = _render_template(side, pal)
    l1 = _render_template(_side_walk(side), pal)
    frames["left"] = [l0, l1, l0, l1]
    frames["right"] = [pygame.transform.flip(f, True, False) for f in frames["left"]]
    return frames


def sprite(name, direction="down", frame=0):
    if name not in _sprites:
        _sprites[name] = build_character(name)
    return _sprites[name][direction][frame % 4]


def battle_hero(name, pose="idle"):
    key = ("bh", name, pose)
    if key not in _misc:
        base = sprite(name, "left", 1 if pose == "attack" else 0)
        img = pygame.transform.scale(base, (48, 48))
        if pose == "dead":
            img = pygame.transform.rotate(img, 90)
            dim = pygame.Surface(img.get_size(), pygame.SRCALPHA)
            dim.fill((80, 80, 120, 120))
            img.blit(dim, (0, 0), special_flags=pygame.BLEND_RGBA_MULT)
        _misc[key] = img
    return _misc[key]


# ---------------------------------------------------------------- objects
def chest(opened=False):
    key = ("chest", opened)
    if key not in _misc:
        s = pygame.Surface((T, T), pygame.SRCALPHA)
        pygame.draw.rect(s, OUTLINE, (1, 4, 14, 11))
        pygame.draw.rect(s, (160, 100, 40), (2, 5, 12, 9))
        pygame.draw.rect(s, (200, 170, 60), (2, 8, 12, 2))
        if opened:
            pygame.draw.rect(s, (40, 20, 10), (2, 5, 12, 3))
            pygame.draw.rect(s, OUTLINE, (1, 1, 14, 4))
            pygame.draw.rect(s, (140, 84, 30), (2, 2, 12, 2))
        else:
            pygame.draw.rect(s, (130, 76, 30), (2, 5, 12, 3))
            pygame.draw.rect(s, (230, 200, 70), (7, 8, 2, 3))
        _misc[key] = s
    return _misc[key]


def save_crystal(frame=0):
    key = ("savecrystal", frame % 8)
    if key not in _misc:
        s = pygame.Surface((T, T), pygame.SRCALPHA)
        off = int(math.sin(frame / 8 * math.tau) * 1.5)
        pts = [(8, 1 + off), (13, 7 + off), (8, 14 + off), (3, 7 + off)]
        pygame.draw.polygon(s, (120, 220, 255), pts)
        pygame.draw.polygon(s, (220, 250, 255), [(8, 2 + off), (8, 13 + off), (4, 7 + off)])
        pygame.draw.polygon(s, OUTLINE, pts, 1)
        _misc[key] = s
    return _misc[key]


def shard_glow(frame=0):
    key = ("shard", frame % 8)
    if key not in _misc:
        s = pygame.Surface((T, T), pygame.SRCALPHA)
        r = 5 + int(2 * math.sin(frame / 8 * math.tau))
        pygame.draw.circle(s, (255, 230, 120, 90), (8, 8), r + 2)
        pygame.draw.polygon(s, (255, 220, 90), [(8, 2), (12, 8), (8, 14), (4, 8)])
        pygame.draw.polygon(s, (255, 255, 220), [(8, 3), (8, 13), (5, 8)])
        _misc[key] = s
    return _misc[key]


def icon():
    s = pygame.Surface((32, 32), pygame.SRCALPHA)
    pygame.draw.polygon(s, (255, 210, 80), [(4, 24), (6, 10), (11, 17), (16, 6), (21, 17), (26, 10), (28, 24)])
    pygame.draw.rect(s, (255, 210, 80), (4, 24, 24, 4))
    pygame.draw.circle(s, (80, 200, 255), (16, 21), 3)
    pygame.draw.circle(s, (230, 60, 80), (9, 22), 2)
    pygame.draw.circle(s, (230, 60, 80), (23, 22), 2)
    return s


# ---------------------------------------------------------------- enemies
ENEMY_COLORS = {
    "slime": [(80, 200, 120), (90, 140, 230), (240, 100, 40)],
    "crab": [(220, 90, 60), (200, 120, 180)],
    "wolf": [(120, 110, 100), (100, 80, 120), (200, 220, 240)],
    "bandit": [(130, 90, 60), (60, 70, 110)],
    "bat": [(90, 60, 120), (200, 80, 40)],
    "skeleton": [(230, 226, 210), (200, 210, 190)],
}


def _eyes(s, positions, r=2, col=(255, 255, 255), pupil=(20, 20, 30)):
    for (x, y) in positions:
        pygame.draw.circle(s, col, (x, y), r)
        pygame.draw.circle(s, pupil, (x, y), max(1, r // 2))


def _outline(s):
    mask = pygame.mask.from_surface(s)
    out = mask.outline()
    if out:
        pygame.draw.lines(s, OUTLINE, True, out, 1)
    return s


def draw_enemy(kind, pal=0):
    c = ENEMY_COLORS.get(kind, [(150, 150, 150)])
    col = c[pal % len(c)]
    dk = shade(col, 0.65)
    lt = shade(col, 1.3)
    if kind == "slime":
        s = pygame.Surface((40, 34), pygame.SRCALPHA)
        pygame.draw.ellipse(s, col, (2, 8, 36, 26))
        pygame.draw.polygon(s, col, [(12, 14), (20, 1), (28, 14)])
        pygame.draw.ellipse(s, dk, (6, 24, 28, 8))
        pygame.draw.ellipse(s, lt, (10, 12, 8, 5))
        _eyes(s, [(15, 20), (25, 20)], 3)
        pygame.draw.arc(s, OUTLINE, (16, 22, 8, 6), 3.4, 6.0, 1)
    elif kind == "rat":
        s = pygame.Surface((44, 28), pygame.SRCALPHA)
        pygame.draw.ellipse(s, (120, 100, 90), (8, 8, 30, 18))
        pygame.draw.ellipse(s, (140, 120, 110), (2, 10, 16, 12))
        pygame.draw.circle(s, (200, 150, 150), (8, 9), 4)
        pygame.draw.line(s, (200, 150, 150), (36, 18), (44, 10), 2)
        _eyes(s, [(7, 15)], 2, (255, 60, 60), (60, 0, 0))
        s.set_at((2, 17), (240, 120, 140))
    elif kind == "crab":
        s = pygame.Surface((48, 32), pygame.SRCALPHA)
        pygame.draw.ellipse(s, col, (8, 10, 32, 18))
        for x in (6, 12, 34, 40):
            pygame.draw.line(s, dk, (x + 2, 24), (x - 2 if x < 24 else x + 4, 31), 2)
        pygame.draw.circle(s, col, (6, 10), 6)
        pygame.draw.circle(s, col, (42, 10), 6)
        pygame.draw.polygon(s, (0, 0, 0, 0), [(4, 4), (8, 10), (2, 8)])
        pygame.draw.line(s, dk, (18, 10), (16, 4), 2)
        pygame.draw.line(s, dk, (30, 10), (32, 4), 2)
        _eyes(s, [(16, 4), (32, 4)], 2)
        pygame.draw.ellipse(s, lt, (14, 12, 12, 5))
    elif kind == "wolf":
        s = pygame.Surface((56, 40), pygame.SRCALPHA)
        pygame.draw.ellipse(s, col, (14, 12, 36, 20))
        for x in (18, 26, 38, 44):
            pygame.draw.rect(s, dk, (x, 28, 4, 11))
        pygame.draw.polygon(s, col, [(48, 16), (56, 10), (52, 22)])
        pygame.draw.ellipse(s, col, (2, 8, 20, 16))
        pygame.draw.polygon(s, col, [(2, 16), (-4, 22), (8, 22)])
        pygame.draw.polygon(s, dk, [(8, 9), (10, 0), (14, 9)])
        pygame.draw.polygon(s, dk, [(14, 9), (17, 1), (19, 10)])
        pygame.draw.polygon(s, lt, [(20, 14), (44, 14), (40, 18), (22, 18)])
        _eyes(s, [(9, 14)], 2, (255, 230, 60), (40, 20, 0))
        pygame.draw.line(s, (255, 255, 255), (2, 20), (6, 20))
    elif kind == "sprite":
        s = pygame.Surface((40, 44), pygame.SRCALPHA)
        pygame.draw.ellipse(s, (170, 240, 160, 160), (0, 6, 16, 22))
        pygame.draw.ellipse(s, (170, 240, 160, 160), (24, 6, 16, 22))
        pygame.draw.ellipse(s, (70, 150, 60), (12, 14, 16, 22))
        pygame.draw.circle(s, (120, 200, 90), (20, 12), 8)
        pygame.draw.polygon(s, (40, 110, 40), [(12, 8), (20, 0), (28, 8)])
        _eyes(s, [(17, 12), (23, 12)], 2, (255, 255, 120), (80, 40, 0))
        pygame.draw.line(s, (60, 40, 30), (16, 36), (14, 43), 2)
        pygame.draw.line(s, (60, 40, 30), (24, 36), (26, 43), 2)
    elif kind == "spider":
        s = pygame.Surface((56, 40), pygame.SRCALPHA)
        for i in range(4):
            y = 14 + i * 5
            pygame.draw.lines(s, (40, 30, 40), False, [(22, y), (10 - i, y - 8), (2 + i, y + 12)], 2)
            pygame.draw.lines(s, (40, 30, 40), False, [(34, y), (46 + i, y - 8), (54 - i, y + 12)], 2)
        pygame.draw.ellipse(s, (60, 40, 60), (16, 4, 24, 22))
        pygame.draw.ellipse(s, (80, 50, 80), (20, 20, 16, 14))
        pygame.draw.polygon(s, (200, 40, 40), [(28, 8), (32, 14), (28, 20), (24, 14)])
        _eyes(s, [(24, 26), (32, 26), (27, 29), (30, 29)], 1, (255, 60, 60), (255, 60, 60))
    elif kind == "goblin":
        s = pygame.Surface((40, 48), pygame.SRCALPHA)
        pygame.draw.rect(s, (110, 80, 50), (12, 22, 16, 16))
        pygame.draw.rect(s, (60, 50, 40), (12, 38, 6, 10))
        pygame.draw.rect(s, (60, 50, 40), (22, 38, 6, 10))
        pygame.draw.circle(s, (100, 170, 70), (20, 14), 10)
        pygame.draw.polygon(s, (100, 170, 70), [(10, 12), (0, 6), (11, 17)])
        pygame.draw.polygon(s, (100, 170, 70), [(30, 12), (40, 6), (29, 17)])
        _eyes(s, [(16, 13), (24, 13)], 2, (255, 230, 50), (0, 0, 0))
        pygame.draw.line(s, (255, 255, 255), (16, 19), (24, 19))
        pygame.draw.line(s, (140, 120, 100), (32, 20), (38, 40), 3)
        pygame.draw.rect(s, (100, 170, 70), (28, 24, 6, 4))
    elif kind in ("bandit", "captain", "acolyte", "siren", "knight"):
        s = pygame.Surface((44, 56), pygame.SRCALPHA)
        body = col if kind == "bandit" else {"captain": (150, 30, 40), "acolyte": (70, 80, 140),
                                              "siren": (60, 160, 160), "knight": (70, 100, 110)}[kind]
        skin = {"siren": (170, 230, 210), "knight": (80, 110, 120), "acolyte": (190, 200, 220)}.get(
            kind, (220, 170, 130))
        pygame.draw.polygon(s, body, [(12, 20), (32, 20), (36, 48), (8, 48)])
        pygame.draw.rect(s, shade(body, 0.6), (8, 30, 28, 4))
        pygame.draw.circle(s, skin, (22, 13), 8)
        if kind == "bandit":
            pygame.draw.rect(s, (40, 30, 30), (14, 8, 16, 4))
            pygame.draw.rect(s, (60, 40, 40), (14, 14, 16, 4))
            pygame.draw.line(s, (200, 200, 210), (36, 22), (42, 44), 2)
        elif kind == "captain":
            pygame.draw.polygon(s, (30, 20, 20), [(8, 8), (22, -2), (36, 8), (22, 6)])
            pygame.draw.rect(s, (230, 200, 60), (20, 2, 4, 3))
            pygame.draw.circle(s, (20, 20, 20), (19, 13), 2)
            pygame.draw.line(s, (20, 20, 20), (14, 10), (26, 14))
            pygame.draw.polygon(s, (80, 50, 30), [(14, 18), (30, 18), (22, 26)])
            pygame.draw.line(s, (220, 220, 230), (38, 16), (42, 46), 3)
            pygame.draw.rect(s, (230, 200, 60), (12, 20, 20, 2))
        elif kind == "acolyte":
            pygame.draw.polygon(s, shade(body, 0.7), [(12, 14), (22, -2), (32, 14)])
            _eyes(s, [(19, 13), (25, 13)], 1, (120, 220, 255), (120, 220, 255))
            pygame.draw.line(s, (180, 160, 120), (38, 8), (38, 50), 2)
            pygame.draw.circle(s, (120, 220, 255), (38, 7), 3)
        elif kind == "siren":
            pygame.draw.lines(s, (40, 120, 140), False, [(14, 8), (8, 24), (10, 36)], 4)
            pygame.draw.lines(s, (40, 120, 140), False, [(30, 8), (36, 24), (34, 36)], 4)
            pygame.draw.polygon(s, (40, 140, 120), [(8, 44), (36, 44), (44, 56), (22, 50), (0, 56)])
            _eyes(s, [(19, 13), (25, 13)], 1, (255, 255, 255), (200, 40, 80))
        elif kind == "knight":
            pygame.draw.rect(s, (60, 90, 100), (13, 4, 18, 16))
            pygame.draw.line(s, (180, 255, 220), (16, 12), (28, 12), 2)
            pygame.draw.rect(s, (90, 120, 130), (0, 22, 10, 22))
            pygame.draw.line(s, (180, 200, 210), (38, 6), (38, 48), 3)
            for p in ((14, 36), (28, 26), (20, 44)):
                pygame.draw.circle(s, (40, 140, 100), p, 2)
        if kind not in ("knight", "acolyte", "siren"):
            _eyes(s, [(19, 13), (25, 13)], 1)
    elif kind == "hawk":
        s = pygame.Surface((56, 36), pygame.SRCALPHA)
        pygame.draw.polygon(s, (110, 90, 70), [(0, 8), (28, 18), (56, 8), (40, 24), (16, 24)])
        pygame.draw.ellipse(s, (150, 120, 90), (20, 12, 16, 20))
        pygame.draw.circle(s, (230, 230, 230), (28, 10), 6)
        pygame.draw.polygon(s, (240, 190, 40), [(26, 12), (30, 12), (28, 18)])
        _eyes(s, [(25, 9), (31, 9)], 1, (255, 200, 0), (0, 0, 0))
        pygame.draw.line(s, (255, 255, 120), (6, 30), (12, 26), 2)
    elif kind == "serpent":
        s = pygame.Surface((56, 52), pygame.SRCALPHA)
        pts = [(4, 50), (14, 40), (8, 28), (20, 18), (30, 24), (38, 12)]
        pygame.draw.lines(s, (40, 130, 120), False, pts, 9)
        pygame.draw.lines(s, (120, 210, 180), False, pts, 3)
        pygame.draw.ellipse(s, (40, 130, 120), (32, 2, 22, 14))
        pygame.draw.polygon(s, (60, 180, 160), [(36, 4), (40, -2), (44, 4)])
        _eyes(s, [(46, 7)], 2, (255, 220, 0), (0, 0, 0))
        pygame.draw.line(s, (240, 80, 80), (54, 11), (56, 14))
    elif kind == "skeleton":
        s = pygame.Surface((40, 56), pygame.SRCALPHA)
        pygame.draw.circle(s, col, (20, 10), 8)
        pygame.draw.rect(s, col, (14, 14, 12, 6))
        _eyes(s, [(17, 10), (23, 10)], 2, (20, 20, 20), (255, 80, 60))
        for y in range(22, 36, 4):
            pygame.draw.line(s, col, (12, y), (28, y), 2)
        pygame.draw.line(s, col, (20, 20), (20, 40), 2)
        pygame.draw.line(s, col, (16, 40), (12, 55), 3)
        pygame.draw.line(s, col, (24, 40), (28, 55), 3)
        pygame.draw.line(s, col, (12, 22), (4, 36), 2)
        pygame.draw.line(s, col, (28, 22), (36, 34), 2)
        pygame.draw.line(s, (180, 180, 190), (36, 20), (38, 48), 3)
        if pal == 1:
            pygame.draw.polygon(s, (150, 30, 40), [(10, 4), (20, -2), (30, 4)])
    elif kind == "bat":
        s = pygame.Surface((52, 30), pygame.SRCALPHA)
        pygame.draw.polygon(s, col, [(0, 4), (12, 8), (20, 4), (26, 14), (32, 4), (40, 8), (52, 4),
                                     (44, 22), (34, 16), (26, 26), (18, 16), (8, 22)])
        pygame.draw.circle(s, dk, (26, 14), 6)
        pygame.draw.polygon(s, dk, [(21, 10), (22, 3), (25, 9)])
        pygame.draw.polygon(s, dk, [(31, 10), (30, 3), (27, 9)])
        _eyes(s, [(24, 13), (28, 13)], 1, (255, 240, 60), (255, 240, 60))
    elif kind == "salamander":
        s = pygame.Surface((60, 32), pygame.SRCALPHA)
        pygame.draw.ellipse(s, (210, 80, 40), (10, 10, 36, 14))
        pygame.draw.lines(s, (210, 80, 40), False, [(44, 18), (54, 12), (60, 20)], 5)
        pygame.draw.ellipse(s, (220, 100, 50), (0, 8, 18, 12))
        for x in (14, 22, 34, 40):
            pygame.draw.line(s, (160, 50, 30), (x, 22), (x - 3, 30), 3)
        for x in range(14, 44, 6):
            pygame.draw.polygon(s, (250, 200, 60), [(x, 11), (x + 3, 4), (x + 6, 11)])
        _eyes(s, [(6, 12)], 2, (255, 255, 0), (0, 0, 0))
    elif kind == "golem":
        s = pygame.Surface((64, 64), pygame.SRCALPHA)
        rock = (130, 120, 110)
        pygame.draw.rect(s, rock, (16, 16, 32, 30), border_radius=6)
        pygame.draw.rect(s, shade(rock, 0.8), (22, 2, 20, 16), border_radius=4)
        pygame.draw.rect(s, rock, (2, 18, 14, 30), border_radius=5)
        pygame.draw.rect(s, rock, (48, 18, 14, 30), border_radius=5)
        pygame.draw.rect(s, shade(rock, 0.8), (18, 46, 12, 18))
        pygame.draw.rect(s, shade(rock, 0.8), (34, 46, 12, 18))
        _eyes(s, [(28, 10), (36, 10)], 2, (255, 170, 40), (255, 240, 120))
        pygame.draw.line(s, (90, 200, 220), (24, 26), (40, 36), 2)
        pygame.draw.line(s, (90, 200, 220), (30, 22), (26, 40), 1)
    elif kind == "wraith":
        s = pygame.Surface((48, 56), pygame.SRCALPHA)
        pygame.draw.polygon(s, (170, 220, 250, 200), [(24, 0), (44, 18), (40, 56), (32, 46), (24, 56),
                                                       (16, 46), (8, 56), (4, 18)])
        pygame.draw.ellipse(s, (20, 30, 60), (14, 10, 20, 18))
        _eyes(s, [(20, 18), (28, 18)], 2, (120, 255, 255), (220, 255, 255))
        pygame.draw.lines(s, (220, 245, 255), False, [(6, 26), (0, 34), (6, 40)], 2)
        pygame.draw.lines(s, (220, 245, 255), False, [(42, 26), (48, 34), (42, 40)], 2)
    elif kind == "yeti":
        s = pygame.Surface((60, 64), pygame.SRCALPHA)
        fur = (236, 240, 250)
        pygame.draw.ellipse(s, fur, (10, 14, 40, 40))
        pygame.draw.circle(s, fur, (30, 12), 11)
        pygame.draw.ellipse(s, fur, (0, 20, 16, 34))
        pygame.draw.ellipse(s, fur, (44, 20, 16, 34))
        pygame.draw.ellipse(s, (130, 160, 200), (22, 8, 16, 12))
        _eyes(s, [(26, 12), (34, 12)], 2, (255, 255, 255), (200, 20, 40))
        pygame.draw.polygon(s, (255, 255, 255), [(26, 17), (28, 21), (30, 17)])
        pygame.draw.rect(s, (200, 210, 230), (16, 52, 10, 12))
        pygame.draw.rect(s, (200, 210, 230), (34, 52, 10, 12))
    elif kind == "eye":
        s = pygame.Surface((52, 52), pygame.SRCALPHA)
        for i in range(6):
            a = i * math.tau / 6
            pygame.draw.line(s, (90, 40, 110), (26, 26), (26 + int(math.cos(a) * 26), 26 + int(math.sin(a) * 26)), 3)
        pygame.draw.circle(s, (120, 60, 140), (26, 26), 18)
        pygame.draw.circle(s, (240, 230, 220), (26, 26), 13)
        pygame.draw.circle(s, (200, 30, 60), (26, 26), 8)
        pygame.draw.circle(s, (10, 0, 10), (26, 26), 4)
        pygame.draw.circle(s, (255, 255, 255), (23, 22), 2)
    elif kind == "horror":
        s = pygame.Surface((72, 64), pygame.SRCALPHA)
        for i, x in enumerate(range(6, 70, 12)):
            pygame.draw.lines(s, (60, 110, 100), False, [(x, 64), (x + (6 if i % 2 else -6), 50), (x, 36)], 6)
        pygame.draw.ellipse(s, (60, 100, 110), (10, 4, 52, 40))
        pygame.draw.ellipse(s, (90, 140, 140), (18, 8, 30, 14))
        _eyes(s, [(24, 22), (36, 18), (48, 24)], 3, (250, 250, 140), (60, 0, 20))
        pygame.draw.arc(s, (20, 10, 20), (22, 26, 28, 12), 3.3, 6.1, 3)
    elif kind == "thornmother":
        s = pygame.Surface((96, 96), pygame.SRCALPHA)
        for i in range(7):
            a = math.pi + i * math.pi / 6
            ex, ey = 48 + int(math.cos(a) * 46), 70 + int(math.sin(a) * 50)
            pygame.draw.line(s, (60, 40, 50), (48, 70), (ex, ey), 4)
            pygame.draw.circle(s, (200, 40, 70), (ex, ey), 3)
        pygame.draw.ellipse(s, (60, 120, 50), (16, 46, 64, 50))
        pygame.draw.ellipse(s, (90, 160, 70), (26, 20, 44, 50))
        pygame.draw.circle(s, (160, 200, 120), (48, 26), 14)
        for i in range(5):
            a = math.pi + i * math.pi / 4
            pygame.draw.circle(s, (230, 90, 140), (48 + int(math.cos(a) * 16), 26 + int(math.sin(a) * 16)), 6)
        _eyes(s, [(43, 26), (53, 26)], 3, (255, 240, 100), (120, 0, 0))
        pygame.draw.arc(s, (40, 20, 20), (40, 28, 16, 10), 3.4, 6.0, 2)
    elif kind == "wyrm":
        s = pygame.Surface((112, 96), pygame.SRCALPHA)
        body = (170, 50, 30)
        pygame.draw.polygon(s, (120, 30, 20), [(40, 30), (10, 0), (30, 40)])
        pygame.draw.polygon(s, (120, 30, 20), [(70, 30), (110, 4), (80, 44)])
        pygame.draw.ellipse(s, body, (26, 36, 64, 50))
        pygame.draw.ellipse(s, (240, 150, 60), (40, 50, 34, 30))
        pygame.draw.lines(s, body, False, [(40, 44), (24, 26), (20, 10)], 14)
        pygame.draw.ellipse(s, body, (2, 0, 34, 22))
        pygame.draw.polygon(s, (60, 20, 10), [(10, 2), (6, -6), (16, 2)])
        pygame.draw.polygon(s, (60, 20, 10), [(22, 1), (24, -8), (28, 2)])
        _eyes(s, [(14, 8)], 3, (255, 255, 120), (255, 120, 0))
        pygame.draw.polygon(s, (255, 200, 60), [(2, 14), (-8, 20), (4, 18)])
        for x in (34, 74):
            pygame.draw.rect(s, (120, 30, 20), (x, 80, 10, 16))
        pygame.draw.lines(s, body, False, [(88, 70), (104, 80), (112, 70)], 8)
    elif kind == "lich":
        s = pygame.Surface((80, 96), pygame.SRCALPHA)
        robe = (60, 80, 140)
        pygame.draw.polygon(s, robe, [(24, 24), (56, 24), (72, 96), (8, 96)])
        pygame.draw.polygon(s, shade(robe, 0.7), [(30, 24), (50, 24), (40, 96)])
        pygame.draw.circle(s, (220, 230, 240), (40, 18), 12)
        pygame.draw.polygon(s, (120, 200, 255), [(26, 10), (30, -2), (34, 8), (40, -6), (46, 8), (50, -2), (54, 10)])
        _eyes(s, [(35, 18), (45, 18)], 3, (10, 20, 40), (120, 230, 255))
        pygame.draw.lines(s, (200, 220, 240), False, [(20, 34), (6, 48), (10, 60)], 4)
        pygame.draw.lines(s, (200, 220, 240), False, [(60, 34), (72, 44), (74, 20)], 4)
        pygame.draw.line(s, (170, 150, 120), (74, 20), (74, 96), 3)
        pygame.draw.polygon(s, (160, 230, 255), [(74, 2), (80, 12), (74, 22), (68, 12)])
    elif kind == "king":
        s = pygame.Surface((128, 120), pygame.SRCALPHA)
        robe = (30, 70, 90)
        for i in range(8):
            x = 8 + i * 16
            pygame.draw.lines(s, (40, 110, 110), False, [(x, 120), (x + 8, 100), (x - 4, 80)], 6)
        pygame.draw.polygon(s, robe, [(36, 40), (92, 40), (116, 116), (12, 116)])
        pygame.draw.polygon(s, (20, 50, 66), [(54, 40), (74, 40), (64, 116)])
        pygame.draw.circle(s, (130, 170, 170), (64, 30), 16)
        pygame.draw.polygon(s, (230, 200, 70), [(44, 22), (46, 2), (54, 14), (64, -2), (74, 14), (82, 2), (84, 22)])
        for x in (52, 64, 76):
            pygame.draw.circle(s, (80, 220, 255), (x, 14), 2)
        _eyes(s, [(57, 30), (71, 30)], 3, (230, 255, 255), (0, 200, 200))
        pygame.draw.arc(s, (10, 30, 40), (52, 34, 24, 10), 3.4, 6.0, 2)
        pygame.draw.lines(s, (130, 170, 170), False, [(36, 48), (14, 62), (8, 44)], 6)
        pygame.draw.lines(s, (130, 170, 170), False, [(92, 48), (114, 60), (120, 30)], 6)
        pygame.draw.line(s, (230, 200, 70), (120, 30), (120, 116), 3)
        pygame.draw.polygon(s, (230, 200, 70), [(112, 30), (120, 14), (128, 30)])
        pygame.draw.line(s, (230, 200, 70), (120, 10), (120, 30), 2)
    else:
        s = pygame.Surface((32, 32), pygame.SRCALPHA)
        pygame.draw.circle(s, col, (16, 16), 14)
        _eyes(s, [(12, 14), (20, 14)], 2)
    return _outline(s)


def enemy_image(kind, pal=0, boss=False):
    key = (kind, pal, boss)
    if key not in _enemies:
        img = draw_enemy(kind, pal)
        scale = 2 if not boss else (1.6 if img.get_width() >= 96 else 2.2)
        if kind in ("king",):
            scale = 1.5
        img = pygame.transform.scale(img, (int(img.get_width() * scale), int(img.get_height() * scale)))
        _enemies[key] = img
    return _enemies[key]


def white_flash(img):
    key = ("flash", id(img))
    if key not in _misc:
        f = img.copy()
        f.fill((255, 255, 255, 0), special_flags=pygame.BLEND_RGBA_MAX)
        _misc[key] = f
    return _misc[key]


# ---------------------------------------------------------------- backgrounds
BG_THEMES = {
    "field": ((110, 170, 230), (180, 220, 250), (70, 140, 70), (50, 110, 50)),
    "beach": ((110, 180, 240), (200, 230, 250), (220, 200, 140), (60, 120, 200)),
    "forest": ((40, 80, 60), (70, 120, 80), (50, 90, 50), (30, 60, 30)),
    "cave": ((30, 24, 30), (60, 50, 56), (80, 70, 64), (50, 44, 40)),
    "ember": ((60, 10, 10), (140, 40, 20), (90, 40, 30), (200, 70, 20)),
    "ice": ((150, 190, 230), (220, 240, 255), (220, 230, 245), (170, 200, 230)),
    "keep": ((10, 20, 40), (30, 60, 90), (40, 70, 80), (20, 40, 50)),
    "boss": ((30, 0, 30), (90, 20, 60), (50, 30, 50), (30, 10, 30)),
}


def battle_bg(theme):
    key = ("bg", theme)
    if key in _misc:
        return _misc[key]
    from . import settings as S
    sky1, sky2, ground1, ground2 = BG_THEMES.get(theme, BG_THEMES["field"])
    s = pygame.Surface((S.VIEW_W, S.VIEW_H))
    horizon = 130
    for y in range(horizon):
        t = y / horizon
        s.fill(tuple(int(sky1[i] * (1 - t) + sky2[i] * t) for i in range(3)), (0, y, S.VIEW_W, 1))
    for y in range(horizon, S.VIEW_H):
        t = (y - horizon) / (S.VIEW_H - horizon)
        s.fill(tuple(int(ground1[i] * (1 - t) + ground2[i] * t) for i in range(3)), (0, y, S.VIEW_W, 1))
    r = _rng(hash(theme) & 0xFFFF)
    if theme in ("field", "beach", "ice"):
        for i in range(5):
            x, y = r.randrange(0, S.VIEW_W), r.randrange(10, 70)
            for k in range(4):
                pygame.draw.ellipse(s, (250, 250, 255), (x + k * 12, y + (k % 2) * 4, 30, 14))
    if theme in ("field", "forest"):
        for i in range(14):
            x = i * 36 + r.randrange(-6, 6)
            h = r.randrange(30, 60)
            col = (40, 100, 50) if theme == "field" else (20, 50, 30)
            pygame.draw.circle(s, col, (x, horizon - h // 3), h // 2)
            pygame.draw.rect(s, (80, 54, 36), (x - 3, horizon - h // 3, 6, h // 3 + 4))
    if theme in ("cave", "ember", "keep", "boss"):
        for i in range(16):
            x = i * 32 + r.randrange(-8, 8)
            h = r.randrange(20, 70)
            col = shade(sky2, 0.6)
            pygame.draw.polygon(s, col, [(x - 12, 0), (x + 12, 0), (x, h)])
    if theme == "ember":
        for i in range(10):
            x = r.randrange(0, S.VIEW_W)
            pygame.draw.ellipse(s, (240, 120, 30), (x, horizon + r.randrange(10, 150), 60, 8))
    if theme == "ice":
        for i in range(8):
            x = i * 64 + r.randrange(-10, 10)
            pygame.draw.polygon(s, (240, 250, 255), [(x - 30, horizon), (x, horizon - r.randrange(40, 90)),
                                                     (x + 30, horizon)])
    if theme == "beach":
        pygame.draw.rect(s, (60, 120, 200), (0, horizon - 20, S.VIEW_W, 20))
    if theme == "keep":
        for i in range(30):
            pygame.draw.circle(s, (120, 200, 230), (r.randrange(S.VIEW_W), r.randrange(S.VIEW_H)), 1)
    _misc[key] = s
    return s


def init():
    global _tiles
    if not _tiles:
        _tiles = build_tiles()
