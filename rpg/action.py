"""Real-time action simulation: heroes, enemies, spells, projectiles, AI. Host-authoritative and render-agnostic."""
import math
import random
from collections import deque

from . import db
from . import spells as SP
from .mapgrid import SOLID

T = 16
STATIC_SOLID = {"npc", "chest", "save", "barrier", "boss", "sign", "door", "pickup"}
HERO_SPEED = 92.0
XP_MULT = 2.0
BOSS_DMG_MULT = {"frost_lich": 0.8, "drowned_king": 0.5}
BOSS_HP_MULT = {"thornmother": 16.0, "captain_brack": 15.0, "magma_wyrm": 6.0, "frost_lich": 7.0, "drowned_king": 3.2}
CHARGE_WIND = 0.45


def dist(a, b):
    return math.hypot(a.x - b.x, a.y - b.y)


def norm(x, y):
    d = math.hypot(x, y)
    return (x / d, y / d) if d > 1e-6 else (0.0, 0.0)


def dir_name(fx, fy):
    if abs(fx) > abs(fy):
        return "right" if fx > 0 else "left"
    return "down" if fy > 0 else "up"


class Inp:
    """Per-player input. Movement is held; buttons are edge-triggered counters consumed by the sim."""
    __slots__ = ("mx", "my", "atk", "cast", "dash", "pot", "eth", "sel")

    def __init__(self):
        self.mx = self.my = 0.0
        self.atk = self.dash = self.pot = self.eth = False
        self.cast = None
        self.sel = 0

    def to_dict(self):
        return {"mx": self.mx, "my": self.my, "atk": self.atk, "cast": self.cast, "dash": self.dash,
                "pot": self.pot, "eth": self.eth, "sel": self.sel}

    @staticmethod
    def _axis(v):
        if isinstance(v, bool):
            return 0.0
        try:
            f = float(v)
        except (TypeError, ValueError, OverflowError):
            return 0.0
        if not math.isfinite(f):
            return 0.0
        return max(-1.0, min(1.0, f))

    @staticmethod
    def _slot(v):
        if isinstance(v, bool):
            return None
        if isinstance(v, float) and not math.isfinite(v):
            return None
        try:
            return int(v) % 4
        except (TypeError, ValueError, OverflowError):
            return None

    def merge(self, d):
        """Merge an untrusted input mapping while rejecting non-finite and malformed fields."""
        if not isinstance(d, dict):
            return
        self.mx = self._axis(d.get("mx", 0))
        self.my = self._axis(d.get("my", 0))
        self.atk = self.atk or bool(d.get("atk"))
        self.dash = self.dash or bool(d.get("dash"))
        self.pot = self.pot or bool(d.get("pot"))
        self.eth = self.eth or bool(d.get("eth"))
        if "cast" in d and d["cast"] is not None:
            cast = self._slot(d["cast"])
            if cast is not None:
                self.cast = cast
        if "sel" in d:
            sel = self._slot(d["sel"])
            if sel is not None:
                self.sel = sel

    def clear_edges(self):
        self.atk = self.dash = self.pot = self.eth = False
        self.cast = None


class Actor:
    _next = 1

    def __init__(self, kind, x, y, team):
        self.id = Actor._next
        Actor._next += 1
        self.kind = kind
        self.x, self.y = float(x), float(y)
        self.team = team
        self.fx, self.fy = 0.0, 1.0
        self.dir = "down"
        self.radius = 6
        self.kvx = self.kvy = 0.0
        self.anim = 0.0
        self.moving = False
        self.status = {}
        self.hurt_t = 0.0
        self.flash = 0.0
        self.atk_cd = 0.0
        self.swing_t = 0.0
        self.dash_t = 0.0
        self.dash_cd = 0.0
        self.dead = False
        self.respawn_t = 0.0
        self.char = None
        self.edata = None
        self.eid = None
        self.boss = False
        self.leader = None
        self.pid = None
        self.ai = None
        self.ai_t = random.uniform(0, 1)
        self.wander = (0.0, 0.0)
        self.windup = 0.0
        self.pattern = 0
        self.charge_t = 0.0
        self.spell_cd = [0.0, 0.0, 0.0, 0.0]
        self.sel = 0
        self.mp_acc = 0.0
        self.e_hp = 0
        self.e_max = 1
        self.name = ""
        self.sprite = ""
        self.palette = 0
        self.score = 0
        self.home = (x, y)
        self.minions = []
        self.compiled = [None] * 4
        self.nav_t = 0.0
        self.nav_wp = None
        self.charge_wind = 0.0

    @property
    def hp(self):
        return self.char.hp if self.char else self.e_hp

    @hp.setter
    def hp(self, v):
        v = int(max(0, min(v, self.max_hp)))
        if self.char:
            self.char.hp = v
        else:
            self.e_hp = v

    @property
    def max_hp(self):
        return self.char.max_hp if self.char else self.e_max

    @property
    def mp(self):
        return self.char.mp if self.char else 999

    @mp.setter
    def mp(self, v):
        if self.char:
            self.char.mp = int(max(0, min(v, self.char.max_mp)))

    @property
    def max_mp(self):
        return self.char.max_mp if self.char else 999

    @property
    def alive(self):
        return not self.dead and self.hp > 0

    def stat(self, s):
        base = self.char.stat(s) if self.char else self.edata[s]
        return max(1, base)

    @property
    def is_hero(self):
        return self.char is not None

    def refresh_spells(self):
        if self.char:
            self.compiled = [SP.compile_spell(s) for s in self.char.spells]


class Projectile:
    def __init__(self, owner, x, y, vx, vy, spell, radius, life, power_mult=1.0):
        self.owner = owner
        self.team = owner.team
        self.x, self.y, self.vx, self.vy = x, y, vx, vy
        self.spell = spell
        self.radius = radius
        self.life = life
        self.power_mult = power_mult
        self.pierce = spell.get("pierce", 0)
        self.hit = set()
        self.dead = False
        self.color = spell.get("color", (255, 255, 255))
        self.shape = spell.get("shape", "bolt")


class Zone:
    def __init__(self, owner, x, y, radius, life, spell, tick=0.5, power_mult=1.0):
        self.owner = owner
        self.team = owner.team
        self.x, self.y = x, y
        self.radius = radius
        self.life = life
        self.max_life = life
        self.spell = spell
        self.tick = tick
        self.acc = 0.0
        self.power_mult = power_mult
        self.color = spell.get("color", (255, 255, 255))


def enemy_spell(eid, skill_id=None, shape="bolt"):
    """Wrap an enemy elemental attack as a pseudo spell for the projectile system."""
    sk = db.SKILLS.get(skill_id) if skill_id else None
    elem = (sk or {}).get("element")
    color = SP.ELEMENTS.get(elem, {}).get("color", (230, 120, 255))
    effects = {}
    st = (sk or {}).get("status")
    if st == "poison":
        effects["poison"] = 4.0
    elif st in ("sleep", "stun"):
        effects["stun"] = 0.6
    if elem == "ice":
        effects["slow"] = 1.5
    if elem == "fire":
        effects["burn"] = 2.0
    return {"els": [elem] if elem else [], "shape": shape, "power": (sk or {}).get("power", 1.2), "harm": True,
            "heal": False, "effects": effects, "color": color, "pierce": 0, "chain": 0, "linger": False,
            "explode": 0, "homing": 0.0, "elem": elem, "enemy": True}


class Sim:
    def __init__(self, state, mode="campaign"):
        self.state = state
        self.mode = mode
        self.actors = []
        self.projectiles = []
        self.zones = []
        self.events = []
        self.inputs = {}
        self.map = None
        self.grid = []
        self.statics = []
        self.hidden = set()
        self.time = 0.0
        self.game_over = False
        self.requests = []
        self.guest_chars = {}
        self.arena_spawns = []
        self.kill_limit = 10
        self.winner = None
        self._nav_key = None
        self._nav = None
        self._flows = {}

    # ------------------------------------------------------------ setup
    def load_map(self, m, arrival, statics_visible):
        self.map = m
        self.grid = m["grid"]
        self.h, self.w = len(self.grid), len(self.grid[0])
        self.statics = statics_visible
        self.hidden = set()
        self.projectiles = []
        self.zones = []
        heroes = [a for a in self.actors if a.is_hero]
        self.actors = []
        ax, ay = arrival
        for i, a in enumerate(heroes):
            a.x, a.y = self.free_near(ax * T + 8, ay * T + 10, i)
            a.kvx = a.kvy = 0
            self.actors.append(a)
        if m.get("spawns") and self.mode == "campaign":
            self.spawn_map_enemies(m["spawns"], arrival)

    def free_near(self, px, py, i=0):
        offs = [(0, 0), (-12, 6), (12, 6), (0, 12), (-12, -6), (12, -6)]
        ox, oy = offs[i % len(offs)]
        if not self.blocked(px + ox, py + oy, 5):
            return px + ox, py + oy
        return px, py

    def set_statics(self, statics):
        self.statics = statics

    def add_hero(self, char, pid=None, ai=None):
        a = Actor("hero", 0, 0, "hero" if self.mode == "campaign" else f"p{pid if pid is not None else id(char)}")
        a.char = char
        a.pid = pid
        a.ai = ai
        a.name = char.name
        a.sprite = char.sprite
        a.refresh_spells()
        self.actors.append(a)
        if pid is not None:
            self.inputs.setdefault(pid, Inp())
        return a

    def heroes(self):
        return [a for a in self.actors if a.is_hero]

    def enemies(self):
        return [a for a in self.actors if a.edata is not None]

    def player(self, pid):
        for a in self.actors:
            if a.pid == pid:
                return a
        return None

    def make_enemy(self, eid, x, y):
        d = db.ENEMIES[eid]
        a = Actor("enemy", x, y, "enemy")
        a.edata = d
        a.eid = eid
        a.e_hp = a.e_max = int(d["hp"] * BOSS_HP_MULT.get(eid, 1.0))
        a.boss = d["boss"]
        a.name = d["name"]
        a.sprite = d["sprite"]
        a.palette = d.get("palette", 0)
        a.radius = 12 if a.boss else 7
        mags = [s for s, _ in d["skills"] if db.SKILLS[s]["kind"] in ("mag", "drain", "status")]
        a.caster = (d["mag"] > d["atk"] * 1.05 and bool(mags)) or eid in ("hawk", "acolyte", "siren", "eye", "wraith")
        a.mskill = mags[0] if mags else None
        a.ai = "boss" if a.boss else ("caster" if a.caster else "melee")
        self.actors.append(a)
        return a

    def walkable_tiles(self):
        out = []
        for y in range(self.h):
            row = self.grid[y]
            for x in range(self.w):
                if row[x] not in SOLID and not self.static_at(x, y):
                    out.append((x, y))
        return out

    def spawn_map_enemies(self, spawns, arrival):
        tiles = self.walkable_tiles()
        warps = [(e["x"], e["y"]) for e in self.statics_all() if e["type"] == "warp"] + [tuple(arrival)]
        tiles = [t for t in tiles if all(abs(t[0] - w[0]) + abs(t[1] - w[1]) > 7 for w in warps)]
        random.shuffle(tiles)
        for grp, count in spawns:
            n = 0
            while n < count and tiles:
                group = random.choice(db.ENCOUNTERS[grp])
                for eid in group:
                    if n >= count or not tiles:
                        break
                    tx, ty = tiles.pop()
                    self.make_enemy(eid, tx * T + 8, ty * T + 10)
                    n += 1

    def statics_all(self):
        return self.map.get("entities", []) if self.map else []

    def spawn_group(self, enemy_ids, cx, cy):
        ids = []
        n = len(enemy_ids)
        for i, eid in enumerate(enemy_ids):
            ang = (i - (n - 1) / 2) * 0.9
            r = 0 if (n == 1 or db.ENEMIES[eid]["boss"]) else 26
            x, y = cx + math.sin(ang) * r, cy + math.cos(ang) * r * 0.5
            if self.blocked(x, y, 6):
                x, y = cx, cy
            a = self.make_enemy(eid, x, y)
            a.aggro = True
            ids.append(a.id)
        bosses = [a for a in self.actors if a.id in ids and a.boss]
        minions = [db.ENEMIES[e] for e in enemy_ids if not db.ENEMIES[e]["boss"]]
        for b in bosses:
            b.minions = [e for e in enemy_ids if not db.ENEMIES[e]["boss"]] if minions else []
            for a in self.actors:
                if a.id in ids and not a.boss:
                    a.leader = b.id
        return ids

    # ------------------------------------------------------------ collision
    def static_at(self, tx, ty):
        for e in self.statics:
            if e["type"] in STATIC_SOLID and e["x"] == tx and e["y"] == ty and e["id"] not in self.hidden:
                return e
        return None

    def warp_at(self, tx, ty):
        for e in self.statics:
            if e["type"] == "warp" and e["x"] == tx and e["y"] == ty:
                return e
        return None

    def tile_solid(self, tx, ty):
        if not (0 <= tx < self.w and 0 <= ty < self.h):
            return True
        if self.warp_at(tx, ty):
            return False
        return self.grid[ty][tx] in SOLID or self.static_at(tx, ty) is not None

    def blocked(self, x, y, r):
        for px, py in ((x - r, y - r * 0.5), (x + r, y - r * 0.5), (x - r, y + r * 0.5), (x + r, y + r * 0.5)):
            if self.tile_solid(int(px // T), int(py // T)):
                return True
        return False

    def wall_point(self, x, y):
        tx, ty = int(x // T), int(y // T)
        if not (0 <= tx < self.w and 0 <= ty < self.h):
            return True
        ch = self.grid[ty][tx]
        return ch in SOLID and ch not in "~wLo" and not self.warp_at(tx, ty)

    def nav_grid(self):
        """Per-tile solidity (terrain + visible solid statics), rebuilt when the map, statics or hidden set change."""
        k = (id(self.map), id(self.statics), len(self.statics), frozenset(self.hidden))
        if self._nav_key != k:
            self._nav_key = k
            self._nav = [[self.tile_solid(x, y) for x in range(self.w)] for y in range(self.h)]
            self._flows = {}
        return self._nav

    def flow_to(self, tx, ty):
        """BFS step-distance field toward tile (tx, ty); -1 marks unreachable tiles."""
        nav = self.nav_grid()
        f = self._flows.get((tx, ty))
        if f is not None:
            return f
        if len(self._flows) >= 24:
            self._flows.clear()
        w, h = self.w, self.h
        f = [[-1] * w for _ in range(h)]
        if 0 <= tx < w and 0 <= ty < h:
            f[ty][tx] = 0
            dq = deque([(tx, ty)])
            while dq:
                x, y = dq.popleft()
                d = f[y][x] + 1
                for nx, ny in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
                    if 0 <= nx < w and 0 <= ny < h and f[ny][nx] < 0 and not nav[ny][nx]:
                        f[ny][nx] = d
                        dq.append((nx, ny))
        self._flows[(tx, ty)] = f
        return f

    def nav_blocked(self, nav, x, y, r):
        for px, py in ((x - r, y - r * 0.5), (x + r, y - r * 0.5), (x - r, y + r * 0.5), (x + r, y + r * 0.5)):
            tx, ty = int(px // T), int(py // T)
            if not (0 <= tx < self.w and 0 <= ty < self.h) or nav[ty][tx]:
                return True
        return False

    def clear_line(self, x0, y0, x1, y1, r):
        """True when a body of radius r can slide straight from (x0, y0) to (x1, y1)."""
        nav = self.nav_grid()
        d = math.hypot(x1 - x0, y1 - y0)
        n = int(d / 6) + 1
        for i in range(1, n + 1):
            k = i / n
            if self.nav_blocked(nav, x0 + (x1 - x0) * k, y0 + (y1 - y0) * k, r):
                return False
        return True

    def waypoint(self, a, gx, gy):
        """Next tile centre on the shortest walkable route to (gx, gy), or None to head straight there."""
        r = a.radius if not a.boss else 9
        if math.hypot(gx - a.x, gy - a.y) < 260 and self.clear_line(a.x, a.y, gx, gy, r):
            return None
        f = self.flow_to(int(gx // T), int(gy // T))
        cx, cy = int(a.x // T), int(a.y // T)
        if not (0 <= cx < self.w and 0 <= cy < self.h):
            return None
        cur = f[cy][cx]
        best, bd = None, cur if cur >= 0 else 1 << 30
        for nx, ny in ((cx + 1, cy), (cx - 1, cy), (cx, cy + 1), (cx, cy - 1)):
            if 0 <= nx < self.w and 0 <= ny < self.h and 0 <= f[ny][nx] < bd:
                best, bd = (nx, ny), f[ny][nx]
        if best is None:
            return None
        return best[0] * T + 8, best[1] * T + 9

    def steer(self, a, gx, gy, dt):
        """Unit direction toward (gx, gy) that routes around walls; re-plans every 0.2 s."""
        a.nav_t -= dt
        if a.nav_t <= 0:
            a.nav_t = 0.2
            a.nav_wp = self.waypoint(a, gx, gy)
        if a.nav_wp is None:
            return norm(gx - a.x, gy - a.y)
        wx, wy = a.nav_wp
        if math.hypot(wx - a.x, wy - a.y) < 3:
            a.nav_t = 0.0
        return norm(wx - a.x, wy - a.y)

    def move(self, a, dx, dy):
        r = a.radius if not a.boss else 9
        if dx and not self.blocked(a.x + dx, a.y, r):
            a.x += dx
        if dy and not self.blocked(a.x, a.y + dy, r):
            a.y += dy

    # ------------------------------------------------------------ events
    def ev(self, kind, **kw):
        kw["k"] = kind
        self.events.append(kw)

    def popup(self, a, text, color):
        self.ev("pop", x=int(a.x), y=int(a.y - (34 if a.boss else 18)), t=str(text), c=color)

    def sfx(self, name):
        self.ev("sfx", n=name)

    def drain_events(self):
        out, self.events = self.events, []
        return out

    # ------------------------------------------------------------ combat
    def hostile(self, a, b):
        return a.team != b.team

    def damage(self, src, tgt, power, kind="mag", elems=(), effects=None, crit_ok=False, knock=(0, 0)):
        if not tgt.alive:
            return 0
        if tgt.is_hero and tgt.hurt_t > 0.2:
            return 0
        a = src.stat("atk") if kind in ("phys", "melee") else src.stat("mag")
        d = tgt.stat("def") if kind in ("phys", "melee") else tgt.stat("res")
        base = max(power * (a * 2.0 - d), power * a * 0.3)
        dmg = base * random.uniform(0.9, 1.1)
        crit = crit_ok and random.random() < 0.05 + src.stat("agi") / 900
        if crit:
            dmg *= 1.6
        mod = 1.0
        if tgt.edata:
            mods = []
            for e in elems:
                if not e:
                    continue
                if e in tgt.edata["absorb"]:
                    mods.append(-1.0)
                elif e in tgt.edata["weak"]:
                    mods.append(1.5)
                elif e in tgt.edata["resist"]:
                    mods.append(0.5)
            if mods:
                mod = max(mods) if max(mods) > 0 else -1.0
        if self.mode == "arena" and tgt.is_hero and src.is_hero:
            dmg *= 0.55
        if src.boss:
            dmg *= BOSS_DMG_MULT.get(src.eid, 1.0)
        dmg = int(dmg * mod)
        if mod < 0:
            tgt.hp += -dmg
            self.popup(tgt, -dmg, (120, 255, 140))
            return 0
        dmg = max(1, dmg)
        tgt.hp -= dmg
        tgt.flash = 0.18
        tgt.hurt_t = 0.12
        self.popup(tgt, dmg, (255, 230, 90) if crit else ((255, 140, 140) if mod > 1 else (255, 255, 255)))
        if knock != (0, 0) and not tgt.boss:
            tgt.kvx += knock[0]
            tgt.kvy += knock[1]
        if effects:
            self.apply_effects(src, tgt, effects, dmg)
        if tgt.hp <= 0:
            self.kill(src, tgt)
        return dmg

    def apply_effects(self, src, tgt, eff, dmg):
        boss = tgt.boss
        immune = set(tgt.edata.get("immune", [])) if tgt.edata else (tgt.char.immunities() if tgt.char else set())
        for k, v in eff.items():
            if k == "burn":
                self.add_status(tgt, "burn", v, max(1.0, dmg * (0.12 if boss else 0.3)))
            elif k == "poison" and "poison" not in immune:
                self.add_status(tgt, "poison", v, max(1.0, tgt.max_hp * (0.004 if boss else 0.03)))
            elif k == "slow":
                self.add_status(tgt, "slow", v * (0.5 if boss else 1.0), 0)
            elif k == "stun" and "stun" not in immune:
                self.add_status(tgt, "stun", v * (0.25 if boss else 1.0), 0)
            elif k == "knock" and not boss:
                dx, dy = norm(tgt.x - src.x, tgt.y - src.y)
                tgt.kvx += dx * 120 * v
                tgt.kvy += dy * 120 * v
            elif k == "drain" and src.alive:
                src.hp += int(dmg * v)

    def add_status(self, a, name, dur, dps):
        cur = a.status.get(name)
        if cur:
            cur[0] = max(cur[0], dur)
            cur[1] = max(cur[1], dps)
        else:
            a.status[name] = [dur, dps, 0.0]

    def heal(self, src, tgt, power, regen=0.0):
        if not tgt.alive:
            return
        amt = int(power * src.stat("mag") * 1.6 * (1.3 if src.char and src.char.cls == "cleric" else 1.0)) + 8
        tgt.hp += amt
        self.popup(tgt, amt, (120, 255, 140))
        self.ev("spark", x=int(tgt.x), y=int(tgt.y - 8), c=(140, 255, 160))
        if regen:
            self.add_status(tgt, "regen", regen, amt * 0.15)

    def kill(self, src, tgt):
        if tgt.edata and tgt not in self.actors:
            return
        tgt.hp = 0
        tgt.dead = True
        tgt.status.clear()
        self.sfx("die")
        self.ev("burst", x=int(tgt.x), y=int(tgt.y - 8), c=(255, 255, 255), n=24 if tgt.boss else 12)
        if tgt.edata:
            self.actors.remove(tgt)
            if tgt.boss:
                for m in [a for a in self.actors if a.leader == tgt.id]:
                    self.actors.remove(m)
                    m.hp = 0
                    m.dead = True
                    self.ev("burst", x=int(m.x), y=int(m.y - 8), c=(255, 255, 255), n=12)
            if self.mode == "campaign":
                self.reward(tgt)
        else:
            tgt.respawn_t = 3.0 if self.mode == "arena" else 6.0
            self.ev("msg", t=f"{tgt.name} has fallen!")
            if self.mode == "arena" and src.is_hero and src is not tgt:
                src.score += 1
                self.ev("msg", t=f"{src.name} defeated {tgt.name}! ({src.score})")
                if src.score >= self.kill_limit and not self.winner:
                    self.winner = src.name

    def reward(self, e):
        st = self.state
        d = e.edata
        st.gold += d["gold"]
        st.bestiary.add(e.eid)
        xp = int(d["xp"] * XP_MULT)
        for m in st.party:
            before = m.level
            for lvl, _learned in m.gain_xp(xp):
                pass
            if m.level > before:
                self.sfx("levelup")
                hero = next((h for h in self.heroes() if h.char is m), None)
                self.ev("msg", t=f"{m.name} reached level {m.level}!")
                if hero:
                    self.popup(hero, "LEVEL UP!", (255, 220, 90))
                    hero.refresh_spells()
        for item, chance in d["drops"]:
            if random.random() < chance * 0.6:
                st.add_item(item)
                self.ev("pop", x=int(e.x), y=int(e.y - 30), t=f"+{db.ITEMS[item]['name']}", c=(150, 220, 255))
        self.ev("pop", x=int(e.x), y=int(e.y - 6), t=f"+{d['gold']}G", c=(255, 220, 120))

    # ------------------------------------------------------------ hero actions
    def melee(self, a):
        cls = a.char.cls if a.char else "warrior"
        a.atk_cd = {"warrior": 0.34, "cleric": 0.42, "mage": 0.5}.get(cls, 0.4)
        a.swing_t = 0.18
        cx, cy = a.x + a.fx * 13, a.y - 4 + a.fy * 13
        self.ev("slash", x=int(cx), y=int(cy), fx=a.fx, fy=a.fy)
        self.sfx("miss")
        elem = a.char.weapon_element() if a.char else None
        hit_any = False
        for t in list(self.actors):
            if t is a or not t.alive or not self.hostile(a, t):
                continue
            if math.hypot(t.x - cx, (t.y - 4) - cy) <= 16 + t.radius:
                hit_any = True
                self.damage(a, t, 1.0, "melee", (elem,), None, True, (a.fx * 160, a.fy * 160))
        if hit_any:
            self.sfx("hit")

    def aim_target(self, a, heal_only=False):
        """Return the auto-aim target Actor in front of a within 230 px, or None."""
        best, bd = None, 9e9
        pool = [t for t in self.actors if t is not a and t.alive and
                ((not self.hostile(a, t) and t.hp < t.max_hp) if heal_only else self.hostile(a, t))]
        for t in pool:
            dx, dy = t.x - a.x, t.y - a.y
            d = math.hypot(dx, dy)
            if d > 230 or d < 1:
                continue
            cos = (dx * a.fx + dy * a.fy) / d
            if cos < (0.3 if heal_only else 0.75):
                continue
            score = d * (2 - cos)
            if heal_only:
                score = t.hp / max(1, t.max_hp) * 100 + d * 0.1
            if score < bd:
                best, bd = t, score
        return best

    def aim(self, a, heal_only=False):
        best = self.aim_target(a, heal_only)
        if best:
            return norm(best.x - a.x, best.y - a.y)
        return a.fx, a.fy

    def cast(self, a, slot):
        sp = a.compiled[slot] if a.char else None
        if not sp or a.spell_cd[slot] > 0 or not a.alive:
            return False
        if a.mp < sp["cost"]:
            self.popup(a, "No MP", (150, 170, 255))
            return False
        a.mp -= sp["cost"]
        a.spell_cd[slot] = sp["cd"]
        a.sel = slot
        a.swing_t = 0.15
        self.sfx({"fire": "fire", "ice": "ice", "bolt": "bolt", "life": "heal"}.get(sp["els"][0], "magic"))
        self.release(a, sp)
        return True

    def release(self, a, sp, ox=None, oy=None, direction=None):
        shape = sp["shape"]
        heal_only = sp["heal"] and not sp["harm"]
        dx, dy = direction or self.aim(a, heal_only)
        x0 = a.x if ox is None else ox
        y0 = (a.y - 6) if oy is None else oy
        if shape in ("bolt", "orb"):
            n = sp.get("count", 1)
            for i in range(n):
                ang = (i - (n - 1) / 2) * 0.26
                c, s = math.cos(ang), math.sin(ang)
                vx, vy = dx * c - dy * s, dx * s + dy * c
                p = Projectile(a, x0 + vx * 8, y0 + vy * 8, vx * sp["speed"], vy * sp["speed"], sp,
                               sp.get("radius", 4), sp.get("life", 1.0))
                self.projectiles.append(p)
        elif shape == "nova":
            self.area(a, a.x, a.y - 4, sp["radius"], sp)
            self.ev("ring", x=int(a.x), y=int(a.y - 4), r=int(sp["radius"]), c=sp["color"])
            if sp.get("linger"):
                self.zones.append(Zone(a, a.x, a.y, 20, 2.5, sp, 0.5, 0.3))
        elif shape == "beam":
            length = sp["length"]
            ex, ey = x0, y0
            step = 4
            for i in range(int(length / step)):
                nx, ny = ex + dx * step, ey + dy * step
                if self.wall_point(nx, ny + 6):
                    break
                ex, ey = nx, ny
            self.ev("beam", x=int(x0), y=int(y0), x2=int(ex), y2=int(ey), c=sp["color"])
            for t in list(self.actors):
                if t is a or not t.alive:
                    continue
                if self.seg_dist(t.x, t.y - 6, x0, y0, ex, ey) <= 8 + t.radius:
                    self.affect(a, t, sp)
            if sp.get("linger"):
                self.zones.append(Zone(a, ex, ey + 6, 20, 2.5, sp, 0.5, 0.3))
        elif shape == "wall":
            wx, wy = a.x + dx * 36, a.y + dy * 36
            self.zones.append(Zone(a, wx, wy, sp["radius"], sp["life"], sp, sp.get("tick", 0.5)))

    @staticmethod
    def seg_dist(px, py, x1, y1, x2, y2):
        vx, vy = x2 - x1, y2 - y1
        L = vx * vx + vy * vy
        t = 0 if L == 0 else max(0, min(1, ((px - x1) * vx + (py - y1) * vy) / L))
        return math.hypot(px - (x1 + vx * t), py - (y1 + vy * t))

    def area(self, a, x, y, r, sp, mult=1.0, exclude=()):
        for t in list(self.actors):
            if t in exclude or not t.alive:
                continue
            if math.hypot(t.x - x, (t.y - 4) - y) <= r + t.radius:
                self.affect(a, t, sp, mult)

    def affect(self, a, t, sp, mult=1.0):
        """Apply a spell's effect to one target: heal friends (life) and/or harm foes."""
        friendly = not self.hostile(a, t)
        if friendly:
            if sp.get("heal"):
                self.heal(a, t, sp["power"] * mult, sp["effects"].get("regen", 0.0))
                return True
            return False
        if not sp.get("harm"):
            return False
        kind = "mag"
        elems = sp.get("els") or ([sp.get("elem")] if sp.get("elem") else [])
        eff = {k: v for k, v in sp["effects"].items() if k not in ("heal", "regen")}
        kn = (0, 0)
        self.damage(a, t, sp["power"] * mult, kind, elems, eff, False, kn)
        if sp.get("chain") and mult >= 0.69:
            self.chain(a, t, sp, sp["chain"])
        return True

    def chain(self, a, first, sp, n):
        hit = {first}
        cur = first
        for _ in range(n):
            nxt = None
            bd = 80
            for t in self.actors:
                if t in hit or not t.alive or not self.hostile(a, t):
                    continue
                d = dist(cur, t)
                if d < bd:
                    nxt, bd = t, d
            if not nxt:
                return
            self.ev("beam", x=int(cur.x), y=int(cur.y - 8), x2=int(nxt.x), y2=int(nxt.y - 8), c=sp["color"])
            hit.add(nxt)
            sp2 = dict(sp)
            sp2["chain"] = 0
            self.affect(a, nxt, sp2, 0.7)
            cur = nxt

    # ------------------------------------------------------------ step
    def step(self, dt):
        self.time += dt
        for a in list(self.actors):
            self.step_actor(a, dt)
        self.step_projectiles(dt)
        self.step_zones(dt)
        for inp in self.inputs.values():
            inp.clear_edges()
        if self.mode == "campaign":
            heroes = self.heroes()
            if heroes and all(not h.alive for h in heroes):
                self.game_over = True

    def step_actor(self, a, dt):
        a.flash = max(0.0, a.flash - dt)
        a.hurt_t = max(0.0, a.hurt_t - dt)
        a.atk_cd = max(0.0, a.atk_cd - dt)
        a.swing_t = max(0.0, a.swing_t - dt)
        a.dash_cd = max(0.0, a.dash_cd - dt)
        for i in range(4):
            a.spell_cd[i] = max(0.0, a.spell_cd[i] - dt)
        if a.is_hero and a.hp <= 0 and not a.dead:
            a.dead = True
            a.respawn_t = 6.0
        if a.dead:
            if a.is_hero:
                a.respawn_t -= dt
                if a.respawn_t <= 0:
                    self.respawn(a)
            return
        for name in list(a.status):
            s = a.status[name]
            s[0] -= dt
            if s[1]:
                s[2] += dt
                if s[2] >= 0.5:
                    s[2] -= 0.5
                    amt = max(1, int(s[1] * 0.5))
                    if name == "regen":
                        a.hp += amt
                    else:
                        a.hp -= amt
                        self.popup(a, amt, (200, 140, 255) if name == "poison" else (255, 150, 60))
                        if a.hp <= 0:
                            self.kill(a, a)
                            return
            if s[0] <= 0:
                del a.status[name]
        if a.char:
            regen = (0.6 + a.max_mp * 0.018) * (2.5 if self.mode == "arena" else 1.0)
            a.mp_acc += regen * dt
            if a.mp_acc >= 1:
                a.mp += int(a.mp_acc)
                a.mp_acc -= int(a.mp_acc)
        if a.kvx or a.kvy:
            self.move(a, a.kvx * dt, a.kvy * dt)
            a.kvx *= 0.82
            a.kvy *= 0.82
            if abs(a.kvx) < 4 and abs(a.kvy) < 4:
                a.kvx = a.kvy = 0.0
        if "stun" in a.status:
            a.moving = False
            return
        speed_mult = 0.5 if "slow" in a.status else 1.0
        if a.pid is not None and a.pid in self.inputs:
            self.step_player(a, self.inputs[a.pid], dt, speed_mult)
        elif a.is_hero:
            self.step_ally(a, dt, speed_mult)
        else:
            self.step_enemy(a, dt, speed_mult)

    def respawn(self, a):
        a.dead = False
        if self.mode == "arena":
            a.char.full_restore()
            if self.arena_spawns:
                tx, ty = random.choice(self.arena_spawns)
                a.x, a.y = tx * T + 8, ty * T + 10
        else:
            alive = [h for h in self.heroes() if h.alive and h is not a]
            a.hp = max(1, int(a.max_hp * 0.3))
            if alive:
                a.x, a.y = alive[0].x, alive[0].y
        a.hurt_t = 1.5
        self.ev("ring", x=int(a.x), y=int(a.y - 4), r=18, c=(255, 255, 200))

    def step_player(self, a, inp, dt, speed_mult):
        mx, my = inp.mx, inp.my
        a.sel = inp.sel
        if inp.dash and a.dash_cd <= 0 and (mx or my):
            a.dash_t = 0.17
            a.dash_cd = 0.7
            a.hurt_t = max(a.hurt_t, 0.25)
            self.sfx("run")
        moving = bool(mx or my)
        if moving:
            nx, ny = norm(mx, my)
            a.fx, a.fy = nx, ny
            a.dir = dir_name(nx, ny)
            sp = HERO_SPEED * speed_mult * (2.9 if a.dash_t > 0 else 1.0)
            self.move(a, nx * sp * dt, ny * sp * dt)
            a.anim += dt * 8
        a.dash_t = max(0.0, a.dash_t - dt)
        a.moving = moving
        if inp.atk and a.atk_cd <= 0:
            self.melee(a)
        if inp.cast is not None:
            self.cast(a, inp.cast)
        if inp.pot:
            self.quaff(a, ("hi_potion", "potion") if a.max_hp - a.hp > 120 else ("potion", "hi_potion"), "heal")
        if inp.eth:
            self.quaff(a, ("ether", "hi_ether"), "mp")

    def quaff(self, a, order, kind):
        if self.mode == "arena":
            return
        st = self.state
        for item in order:
            if st.has(item):
                eff, val = db.ITEMS[item]["effect"]
                st.remove_item(item)
                if kind == "heal":
                    a.hp += val
                    self.popup(a, val, (120, 255, 140))
                else:
                    a.mp += val
                    self.popup(a, f"{val} MP", (120, 170, 255))
                self.sfx("heal")
                return
        self.popup(a, "None left", (200, 200, 200))

    def step_ally(self, a, dt, speed_mult):
        if self.mode == "arena":
            self.step_bot(a, dt, speed_mult)
            return
        leaders = [h for h in self.heroes() if h.pid is not None and h.alive] or [h for h in self.heroes() if h.alive]
        leader = leaders[0] if leaders else None
        if not leader or leader is a:
            return
        if dist(a, leader) > 220:
            a.x, a.y = leader.x, leader.y
        foes = [e for e in self.actors if e.edata and e.alive and dist(e, leader) < 150]
        hurt = [h for h in self.heroes() if h.alive and h.hp < h.max_hp * 0.55]
        a.ai_t -= dt
        target = None
        if a.ai_t <= 0:
            a.ai_t = random.uniform(0.25, 0.5)
            heal_slots = [i for i, s in enumerate(a.compiled) if s and s["heal"] and a.spell_cd[i] <= 0
                          and a.mp >= s["cost"]]
            if hurt and heal_slots:
                h = min(hurt, key=lambda x: x.hp / x.max_hp)
                a.fx, a.fy = norm(h.x - a.x, h.y - a.y)
                self.cast(a, heal_slots[0])
            elif foes:
                target = min(foes, key=lambda e: dist(a, e))
                a.fx, a.fy = norm(target.x - a.x, target.y - a.y)
                a.dir = dir_name(a.fx, a.fy)
                harm = [i for i, s in enumerate(a.compiled) if s and s["harm"] and a.spell_cd[i] <= 0
                        and a.mp >= s["cost"] + 4]
                d = dist(a, target)
                if harm and d < 150 and random.random() < (0.8 if a.char.cls == "mage" else 0.35):
                    self.cast(a, max(harm, key=lambda i: a.compiled[i]["power"]))
                elif d < 26 and a.atk_cd <= 0:
                    self.melee(a)
        if foes and a.char.cls != "mage":
            target = min(foes, key=lambda e: dist(a, e))
            goal = (target.x, target.y)
            keep = 18
        elif foes:
            target = min(foes, key=lambda e: dist(a, e))
            ang = math.atan2(a.y - target.y, a.x - target.x)
            goal = (target.x + math.cos(ang) * 80, target.y + math.sin(ang) * 80)
            keep = 8
        else:
            idx = [h for h in self.heroes() if h.pid is None].index(a) if a.pid is None else 0
            ang = math.atan2(leader.fy, leader.fx) + math.pi + (idx - 0.5) * 0.9
            goal = (leader.x + math.cos(ang) * 20, leader.y + math.sin(ang) * 16)
            keep = 6
        dx, dy = goal[0] - a.x, goal[1] - a.y
        d = math.hypot(dx, dy)
        if d > keep:
            nx, ny = self.steer(a, goal[0], goal[1], dt) if d > 24 else (dx / d, dy / d)
            sp = HERO_SPEED * 0.95 * speed_mult
            self.move(a, nx * sp * dt, ny * sp * dt)
            if not target:
                a.fx, a.fy = nx, ny
                a.dir = dir_name(nx, ny)
            a.anim += dt * 8
            a.moving = True
        else:
            a.moving = False

    def step_bot(self, a, dt, speed_mult):
        foes = [t for t in self.heroes() if t.alive and self.hostile(a, t)]
        if not foes:
            return
        t = min(foes, key=lambda f: dist(a, f))
        d = dist(a, t)
        a.fx, a.fy = norm(t.x - a.x, t.y - a.y)
        a.dir = dir_name(a.fx, a.fy)
        a.ai_t -= dt
        if a.ai_t <= 0:
            a.ai_t = random.uniform(0.3, 0.7)
            if a.hp < a.max_hp * 0.4:
                heal = [i for i, s in enumerate(a.compiled) if s and s["heal"] and a.spell_cd[i] <= 0 and
                        a.mp >= s["cost"]]
                if heal:
                    self.cast(a, heal[0])
                    return
            harm = [i for i, s in enumerate(a.compiled) if s and s["harm"] and a.spell_cd[i] <= 0 and
                    a.mp >= s["cost"]]
            if harm and d < 170:
                self.cast(a, random.choice(harm))
            elif d < 24 and a.atk_cd <= 0:
                self.melee(a)
        want = 20 if a.char.cls == "warrior" else 90
        if abs(d - want) > 10:
            sgn = 1 if d > want else -1
            strafe = math.sin(self.time * 1.7 + a.id)
            mx = a.fx * sgn - a.fy * strafe * 0.6
            my = a.fy * sgn + a.fx * strafe * 0.6
            nx, ny = norm(mx, my)
            self.move(a, nx * HERO_SPEED * 0.85 * speed_mult * dt, ny * HERO_SPEED * 0.85 * speed_mult * dt)
            a.anim += dt * 8
            a.moving = True
        else:
            a.moving = False

    def step_enemy(self, e, dt, speed_mult):
        heroes = [h for h in self.heroes() if h.alive]
        if not heroes:
            return
        tgt = min(heroes, key=lambda h: dist(e, h))
        d = dist(e, tgt)
        rng = 160 if e.boss else 105
        if d < rng or getattr(e, "aggro", False):
            e.aggro = True
        speed = (32 + min(55, e.edata["agi"] * 1.6)) * speed_mult * (0.75 if e.boss else 1.0)
        if not getattr(e, "aggro", False):
            e.ai_t -= dt
            if e.ai_t <= 0:
                e.ai_t = random.uniform(1.0, 2.5)
                e.wander = random.choice([(0, 0), (1, 0), (-1, 0), (0, 1), (0, -1)])
            if e.wander != (0, 0):
                self.move(e, e.wander[0] * speed * 0.4 * dt, e.wander[1] * speed * 0.4 * dt)
                e.dir = dir_name(*e.wander)
                e.anim += dt * 5
            return
        if d > 400:
            e.aggro = False
            return
        e.fx, e.fy = norm(tgt.x - e.x, tgt.y - e.y)
        e.dir = dir_name(e.fx, e.fy)
        if e.windup > 0:
            e.windup -= dt
            if e.windup <= 0:
                reach = (e.radius + tgt.radius + 12)
                if dist(e, tgt) <= reach:
                    self.damage(e, tgt, 1.0, "phys", (), None, False, (e.fx * 120, e.fy * 120))
                    self.sfx("hit")
            return
        if e.ai == "boss":
            self.boss_ai(e, tgt, d, dt, speed)
            return
        e.atk_cd = max(0.0, e.atk_cd)
        if e.ai == "caster":
            want = 85
            if d < want - 15:
                self.move(e, -e.fx * speed * dt, -e.fy * speed * dt)
            elif d > want + 25:
                mx, my = self.steer(e, tgt.x, tgt.y, dt)
                self.move(e, mx * speed * dt, my * speed * dt)
            e.anim += dt * 5
            if e.atk_cd <= 0 and d < 170:
                e.atk_cd = random.uniform(1.8, 2.6)
                sp = enemy_spell(e.eid, e.mskill)
                self.release(e, dict(sp, speed=125, radius=4, life=1.7), direction=(e.fx, e.fy))
            return
        if d > e.radius + tgt.radius + 4:
            mx, my = self.steer(e, tgt.x, tgt.y, dt)
            self.move(e, mx * speed * dt, my * speed * dt)
            e.anim += dt * 6
        elif e.atk_cd <= 0:
            e.windup = 0.28
            e.flash = 0.1
            e.atk_cd = random.uniform(1.0, 1.4)

    def boss_ai(self, e, tgt, d, dt, speed):
        if e.charge_wind > 0:
            e.charge_wind -= dt
            if e.charge_wind <= 0:
                e.charge_t = 0.55
            return
        if e.charge_t > 0:
            e.charge_t -= dt
            self.move(e, e.cfx * 190 * dt, e.cfy * 190 * dt)
            for h in self.heroes():
                if h.alive and dist(e, h) < e.radius + h.radius + 4 and h.hurt_t <= 0:
                    self.damage(e, h, 1.3, "phys", (), None, False, (e.cfx * 200, e.cfy * 200))
                    h.hurt_t = 0.5
            return
        if d > e.radius + tgt.radius + 6:
            mx, my = self.steer(e, tgt.x, tgt.y, dt)
            self.move(e, mx * speed * dt, my * speed * dt)
            e.anim += dt * 4
        elif e.atk_cd <= 0:
            e.windup = 0.35
            e.flash = 0.15
            e.atk_cd = 1.1
            return
        e.ai_t -= dt
        if e.ai_t > 0:
            return
        hp_frac = e.hp / e.e_max
        e.ai_t = 2.6 if hp_frac > 0.5 else 1.9
        skills = [s for s, _ in e.edata["skills"]]
        elem_sk = [s for s in skills if db.SKILLS[s].get("element") and db.SKILLS[s]["kind"] in ("mag", "drain")]
        sk = random.choice(elem_sk) if elem_sk else None
        moves = ["volley", "nova", "charge"] + (["summon"] if e.minions else [])
        if any(db.SKILLS[s]["kind"] == "heal" for s in skills) and hp_frac < 0.4:
            moves.append("heal")
        mv = moves[e.pattern % len(moves)]
        e.pattern += 1
        sp = enemy_spell(e.eid, sk)
        if mv == "volley":
            n = 5 if hp_frac > 0.5 else 7
            for i in range(n):
                ang = math.atan2(e.fy, e.fx) + (i - (n - 1) / 2) * 0.22
                self.release(e, dict(sp, speed=130, radius=5, life=2.0), e.x, e.y - 14, (math.cos(ang), math.sin(ang)))
            self.sfx("magic")
        elif mv == "nova":
            n = 12 if hp_frac > 0.5 else 16
            for i in range(n):
                ang = i * math.tau / n + self.time
                self.release(e, dict(sp, speed=95, radius=5, life=2.4), e.x, e.y - 14, (math.cos(ang), math.sin(ang)))
            self.ev("ring", x=int(e.x), y=int(e.y - 10), r=30, c=sp["color"])
            self.sfx("magic")
        elif mv == "charge":
            e.charge_wind = CHARGE_WIND
            e.cfx, e.cfy = e.fx, e.fy
            e.flash = CHARGE_WIND
            reach = 190 * 0.55
            self.ev("warn", x=int(e.x), y=int(e.y - 6), x2=int(e.x + e.cfx * reach), y2=int(e.y - 6 + e.cfy * reach),
                    d=CHARGE_WIND, w=int(e.radius * 2))
            self.sfx("encounter")
        elif mv == "summon":
            alive_min = [a for a in self.enemies() if not a.boss]
            if len(alive_min) < 4:
                for i in range(2):
                    eid = random.choice(e.minions)
                    ang = random.uniform(0, math.tau)
                    x, y = e.x + math.cos(ang) * 30, e.y + math.sin(ang) * 20
                    if not self.blocked(x, y, 6):
                        m = self.make_enemy(eid, x, y)
                        m.aggro = True
                        m.leader = e.id
                        self.ev("ring", x=int(x), y=int(y - 6), r=14, c=(200, 120, 255))
        elif mv == "heal":
            amt = int(e.e_max * 0.08)
            e.hp += amt
            self.popup(e, amt, (120, 255, 140))
            self.sfx("heal")

    def step_projectiles(self, dt):
        for p in self.projectiles:
            sp = p.spell
            if sp.get("homing"):
                best, bd = None, 160
                for t in self.actors:
                    if t.alive and self.hostile(p.owner, t) and t not in p.hit:
                        d = math.hypot(t.x - p.x, t.y - 6 - p.y)
                        if d < bd:
                            best, bd = t, d
                spd = math.hypot(p.vx, p.vy)
                if best and spd > 1e-6:
                    dx, dy = norm(best.x - p.x, best.y - 6 - p.y)
                    k = min(1.0, sp["homing"] * dt)
                    nx, ny = norm(p.vx / spd * (1 - k) + dx * k, p.vy / spd * (1 - k) + dy * k)
                    p.vx, p.vy = nx * spd, ny * spd
            p.x += p.vx * dt
            p.y += p.vy * dt
            p.life -= dt
            if p.life <= 0 or self.wall_point(p.x, p.y + 6):
                self.end_projectile(p)
                continue
            for t in self.actors:
                if t is p.owner or not t.alive or t in p.hit:
                    continue
                if math.hypot(t.x - p.x, (t.y - 6) - p.y) > p.radius + t.radius + 2:
                    continue
                friendly = not self.hostile(p.owner, t)
                if friendly and not sp.get("heal"):
                    continue
                if not friendly and not sp.get("harm"):
                    continue
                p.hit.add(t)
                if sp.get("explode"):
                    self.end_projectile(p)
                    break
                self.affect(p.owner, t, sp, p.power_mult)
                self.ev("spark", x=int(p.x), y=int(p.y), c=p.color)
                if p.pierce > 0:
                    p.pierce -= 1
                else:
                    self.end_projectile(p, explode=False)
                    break
        self.projectiles = [p for p in self.projectiles if not p.dead]

    def end_projectile(self, p, explode=True):
        if p.dead:
            return
        p.dead = True
        sp = p.spell
        if explode and sp.get("explode"):
            self.ev("ring", x=int(p.x), y=int(p.y), r=int(sp["explode"]), c=p.color)
            self.area(p.owner, p.x, p.y, sp["explode"], sp, p.power_mult)
            self.sfx("fire" if "fire" in sp.get("els", []) else "magic")
        if sp.get("linger"):
            self.zones.append(Zone(p.owner, p.x, p.y + 6, 18, 2.5, sp, 0.5, 0.3))
        self.ev("spark", x=int(p.x), y=int(p.y), c=p.color)

    def step_zones(self, dt):
        for z in self.zones:
            z.life -= dt
            z.acc += dt
            if z.acc >= z.tick:
                z.acc -= z.tick
                if z.owner in self.actors or z.owner.is_hero:
                    self.area(z.owner, z.x, z.y - 4, z.radius, z.spell, z.power_mult)
        self.zones = [z for z in self.zones if z.life > 0]

    # ------------------------------------------------------------ snapshot
    def snapshot(self):
        acts = []
        for a in self.actors:
            flags = (1 if a.flash > 0 else 0) | (2 if a.dead else 0) | (4 if a.boss else 0) | \
                    (8 if a.swing_t > 0 else 0) | (16 if a.hurt_t > 0.3 else 0) | \
                    (32 if a.windup > 0 or a.charge_wind > 0 else 0)
            st = "".join(k[0] for k in a.status)
            acts.append([a.id, 0 if a.is_hero else 1, a.sprite, round(a.x, 1), round(a.y, 1), a.dir,
                         int(a.anim) % 4 if a.moving else 0, a.hp, a.max_hp, flags, a.name, a.palette, st,
                         a.pid if a.pid is not None else -1, a.score])
        proj = [[round(p.x, 1), round(p.y, 1), p.radius, list(p.color), p.shape] for p in self.projectiles]
        zones = [[round(z.x), round(z.y), int(z.radius), list(z.color), round(z.life / z.max_life, 2)]
                 for z in self.zones]
        party = []
        for h in self.heroes():
            party.append([h.name, h.hp, h.max_hp, h.mp, h.max_mp, h.char.level, h.pid if h.pid is not None else -1,
                          h.sprite, 1 if h.dead else 0, round(h.respawn_t, 1)])
        return {"map": self.map["id"] if self.map else None, "actors": acts, "proj": proj, "zones": zones,
                "party": party, "hidden": sorted(self.hidden), "winner": self.winner}

    def hud_for(self, pid):
        a = self.player(pid)
        if not a:
            return None
        slots = []
        for i, sp in enumerate(a.compiled):
            if sp:
                slots.append([sp["name"], sp["cost"], round(a.spell_cd[i] / max(0.01, sp["cd"]), 2), list(sp["color"])])
            else:
                slots.append(None)
        sp = a.compiled[a.sel] if 0 <= a.sel < len(a.compiled) else None
        tgt = self.aim_target(a, bool(sp["heal"] and not sp["harm"])) if (a.alive and sp and sp["shape"] != "nova") else None
        st = self.state
        return {"id": a.id, "slots": slots, "sel": a.sel, "pot": st.count("potion") + st.count("hi_potion"),
                "eth": st.count("ether") + st.count("hi_ether"), "gold": st.gold, "dash": round(a.dash_cd, 2),
                "aim": tgt.id if tgt else None}
