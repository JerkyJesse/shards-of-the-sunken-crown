"""Print nearest walkable cells of a region map for candidate coordinates: python tools/find_spot.py <map_id> x,y ..."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from rpg import world_data  # noqa: E402

mid = sys.argv[1]
g = world_data.get_map(mid)["grid"]
for arg in sys.argv[2:]:
    tx, ty = map(int, arg.split(","))
    best = None
    for r in range(6):
        for y in range(ty - r, ty + r + 1):
            for x in range(tx - r, tx + r + 1):
                if best is None and 0 <= y < len(g) and 0 <= x < len(g[0]) and g[y][x] in '.,"s*_cauI=+':
                    best = (x, y, g[y][x])
    print((tx, ty), best)
