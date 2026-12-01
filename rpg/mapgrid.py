"""Map grid builder used by the world definitions."""
import math
import random

SOLID = set("TPY~w#HORrBb%MNLXfkSWQqtdKi AoZz&G3D")
LEGEND = {
    ".": "grass", ",": "flowers", '"': "tallgrass", "T": "tree", "P": "pine", "Y": "snowpine",
    "~": "water", "w": "deepwater", "s": "sand", "+": "path", "_": "stone", "=": "wood", "#": "wall",
    "H": "housewall", "O": "window", "R": "roof", "r": "roofedge", "B": "roof2", "b": "roof2edge",
    "D": "door", "C": "cavedoor", "-": "bridge", "|": "vbridge", "%": "rock", "M": "mountain",
    "N": "snowmountain", "L": "lava", "I": "ice", "*": "snow", "c": "cave", "a": "ashfloor",
    "X": "cavewall", "v": "stairs", "^": "stairsup", "f": "fence", "k": "counter", "S": "sign",
    "W": "well", "Q": "crystal", "q": "icecrystal", "t": "torch", "d": "bed", "K": "keepwall",
    "u": "keepfloor", "i": "pillar", " ": "void", "A": "altar", "o": "coral", "Z": "darkwall",
    "z": "icewallt", "&": "rubble", "G": "deadtree", "J": "town", "1": "ruins", "2": "keepicon",
    "3": "camp", "4": "forestgate",
}


class Grid:
    def __init__(self, w, h, fill="."):
        self.w, self.h = w, h
        self.cells = [[fill] * w for _ in range(h)]

    def inb(self, x, y):
        return 0 <= x < self.w and 0 <= y < self.h

    def get(self, x, y):
        return self.cells[y][x] if self.inb(x, y) else None

    def put(self, x, y, ch):
        if self.inb(x, y):
            self.cells[y][x] = ch

    def rect(self, x, y, w, h, ch):
        for yy in range(y, y + h):
            for xx in range(x, x + w):
                self.put(xx, yy, ch)

    def frame(self, ch, t=1):
        for y in range(self.h):
            for x in range(self.w):
                if x < t or y < t or x >= self.w - t or y >= self.h - t:
                    self.cells[y][x] = ch

    def outline(self, x, y, w, h, ch):
        for xx in range(x, x + w):
            self.put(xx, y, ch)
            self.put(xx, y + h - 1, ch)
        for yy in range(y, y + h):
            self.put(x, yy, ch)
            self.put(x + w - 1, yy, ch)

    def line(self, x1, y1, x2, y2, ch, width=1):
        """Axis-aligned L path: horizontal first, then vertical."""
        sx = 1 if x2 >= x1 else -1
        for x in range(x1, x2 + sx, sx):
            for k in range(width):
                self.put(x, y1 + k, ch)
        sy = 1 if y2 >= y1 else -1
        for y in range(y1, y2 + sy, sy):
            for k in range(width):
                self.put(x2 + k, y, ch)

    def path(self, pts, ch, width=1):
        for a, b in zip(pts, pts[1:]):
            self.line(a[0], a[1], b[0], b[1], ch, width)

    def ellipse(self, cx, cy, rx, ry, ch, seed=None, rough=0.0, only=None):
        r = random.Random(seed)
        for y in range(cy - ry - 2, cy + ry + 3):
            for x in range(cx - rx - 2, cx + rx + 3):
                if not self.inb(x, y):
                    continue
                d = ((x - cx) / max(0.5, rx)) ** 2 + ((y - cy) / max(0.5, ry)) ** 2
                lim = 1.0
                if rough:
                    ang = math.atan2(y - cy, x - cx)
                    lim += rough * (math.sin(ang * 3 + (seed or 0)) * 0.5 + math.sin(ang * 7 + 1.3 * (seed or 0)) * 0.3
                                    + (r.random() - 0.5) * 0.4)
                if d <= lim and (only is None or self.cells[y][x] in only):
                    self.cells[y][x] = ch

    def scatter(self, ch, n, seed, x=0, y=0, w=None, h=None, only="."):
        r = random.Random(seed)
        w = w or self.w
        h = h or self.h
        for _ in range(n):
            xx, yy = r.randrange(x, x + w), r.randrange(y, y + h)
            if self.get(xx, yy) in only:
                self.put(xx, yy, ch)

    def house(self, x, y, w=5, roof="R", windows=True):
        """5-row-tall building footprint, returns the door coordinate."""
        edge = "r" if roof == "R" else "b"
        self.rect(x, y, w, 1, roof)
        self.rect(x, y + 1, w, 1, roof)
        self.rect(x, y + 2, w, 1, edge)
        for i in range(w):
            self.put(x + i, y + 3, "O" if windows and i % 2 == 1 else "H")
            self.put(x + i, y + 4, "H")
        door = (x + w // 2, y + 4)
        self.put(*door, "D")
        return door

    def stamp(self, x, y, rows):
        for j, row in enumerate(rows):
            for i, ch in enumerate(row):
                if ch != "?":
                    self.put(x + i, y + j, ch)

    def shore(self, land=".", water="w", sand="s", shallow="~"):
        """Sand on land cells touching water, shallow water on water cells touching land."""
        to_sand, to_shallow = [], []
        for y in range(self.h):
            for x in range(self.w):
                c = self.cells[y][x]
                near = [self.get(x + dx, y + dy) for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1))]
                if c == land and water in near:
                    to_sand.append((x, y))
                elif c == water and any(n not in (water, shallow, None) for n in near):
                    to_shallow.append((x, y))
        for x, y in to_sand:
            self.cells[y][x] = sand
        for x, y in to_shallow:
            self.cells[y][x] = shallow

    def rows(self):
        return ["".join(r) for r in self.cells]
