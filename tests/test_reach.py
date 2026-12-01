"""Reachability: every chest, NPC, boss, door and exit can be reached on foot from each map's entrances."""
from collections import deque

import helpers  # noqa: F401
from rpg import world_data
from rpg.mapgrid import SOLID

INTERACTIVE = {"npc", "chest", "save", "boss", "door", "sign", "pickup", "barrier"}
SKIP_NPC = {"guard_block1", "guard_block2", "miner_block"}


def reachable_cells(m, starts, open_barriers=True):
    grid = m["grid"]
    h, w = len(grid), len(grid[0])
    warps = {(e["x"], e["y"]) for e in m["entities"] if e["type"] == "warp"}
    blockers = set()
    for e in m["entities"]:
        if e["type"] in INTERACTIVE and not (open_barriers and e["type"] == "barrier"):
            blockers.add((e["x"], e["y"]))
        if e["type"] == "npc" and e["id"] in SKIP_NPC:
            blockers.discard((e["x"], e["y"]))

    def ok(x, y):
        if not (0 <= x < w and 0 <= y < h):
            return False
        if (x, y) in warps:
            return True
        return grid[y][x] not in SOLID and (x, y) not in blockers

    seen = set()
    dq = deque(s for s in starts if ok(*s))
    seen.update(dq)
    while dq:
        x, y = dq.popleft()
        if (x, y) in warps and (x, y) not in starts:
            continue
        for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            n = (x + dx, y + dy)
            if n not in seen and ok(*n):
                seen.add(n)
                dq.append(n)
    return seen


def arrival_points(mid):
    pts = []
    for other in world_data.BUILDERS:
        for e in world_data.get_map(other)["entities"]:
            if e["type"] == "warp" and e["to"] == mid:
                pts.append((e["tx"], e["ty"]))
    if mid == "home":
        pts.append((2, 3))
    return pts


def test_everything_reachable():
    problems = []
    for mid in world_data.BUILDERS:
        m = world_data.get_map(mid)
        starts = arrival_points(mid)
        assert starts, mid
        seen = reachable_cells(m, set(starts))
        grid = m["grid"]
        for e in m["entities"]:
            x, y = e["x"], e["y"]
            if e["type"] == "warp":
                near = (x, y) in seen or any((x + dx, y + dy) in seen for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)))
                if not near:
                    problems.append((mid, e["id"], "warp unreachable"))
            elif e["type"] == "trigger":
                cells = [(x + i, y + j) for i in range(e["w"]) for j in range(e["h"])]
                if not any(c in seen for c in cells):
                    problems.append((mid, e["id"], "trigger unreachable"))
            elif e["type"] in INTERACTIVE:
                adj = []
                for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                    adj.append((x + dx, y + dy))
                    if 0 <= y + dy < len(grid) and 0 <= x + dx < len(grid[0]) and grid[y + dy][x + dx] == "k":
                        adj.append((x + 2 * dx, y + 2 * dy))
                if not any(a in seen for a in adj):
                    problems.append((mid, e["id"], "unreachable"))
    assert not problems, problems


def test_bosses_gate_progress():
    """With barriers closed, gated areas must actually be sealed."""
    ow = world_data.get_map("overworld")
    start = {(12, 35)}
    closed = reachable_cells(ow, start, open_barriers=False)
    for target, label in (((53, 32), "Saltmere"), ((54, 6), "Frostspire"), ((22, 45), "Sunken Keep"),
                          ((50, 37), "Grotto")):
        assert target not in closed, f"{label} reachable before its gate opens"


if __name__ == "__main__":
    test_everything_reachable()
    test_bosses_gate_progress()
    print("reachability ok")
