"""Renders action snapshots: map, statics, actors, projectiles, effects, HUD. Shared by host and clients."""
import math
import random

import pygame

from . import assets, settings as S, ui
from .mapgrid import LEGEND
from .world_data import BUILDERS, get_map

T = S.TILE


def _finite_num(v, default=None):
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        try:
            f = float(v)
        except (OverflowError, TypeError, ValueError):
            return default
        if math.isfinite(f):
            return f
    return default


def _plain_int(v, default=None):
    if isinstance(v, int) and not isinstance(v, bool) and -1000000000 <= v <= 1000000000:
        return v
    return default


def _world_coord(v):
    f = _finite_num(v)
    if f is None or abs(f) > 100000.0:
        return None
    return f


def _screen_ok(sx, sy):
    return -2000.0 <= sx <= 2000.0 and -2000.0 <= sy <= 2000.0


def _rgb(v, default=S.UI_TEXT):
    if isinstance(v, (list, tuple)) and len(v) in (3, 4):
        out = []
        for ch in v[:3]:
            if not isinstance(ch, int) or isinstance(ch, bool):
                return default
            out.append(max(0, min(255, ch)))
        return tuple(out)
    return default


class View:
    def __init__(self, game):
        self.game = game
        self.pops = []
        self.rings = []
        self.beams = []
        self.slashes = []
        self.parts = []
        self.msgs = []
        self.t = 0.0
        self.img_cache = {}
        self.light_cache = {}
        self.shadow = pygame.Surface((12, 5), pygame.SRCALPHA)
        pygame.draw.ellipse(self.shadow, (0, 0, 0, 80), self.shadow.get_rect())
        self.prev = {}
        self.warns = []
        self.hurt_t = 0.0
        self.my_hp = None
        self.vignette = None

    # ------------------------------------------------------------ effects
    def add_events(self, evs, play_sound=True):
        if not isinstance(evs, list):
            return
        for e in evs:
            if not isinstance(e, dict):
                continue
            k = e.get("k")
            if k == "pop":
                x, y = _world_coord(e.get("x")), _world_coord(e.get("y"))
                t = e.get("t")
                if x is not None and y is not None and t is not None:
                    self.pops.append([x, y, str(t)[:48], _rgb(e.get("c")), 0.0])
            elif k == "ring":
                x, y, r = _world_coord(e.get("x")), _world_coord(e.get("y")), _finite_num(e.get("r"))
                if x is not None and y is not None and r is not None and 0 < r <= 400:
                    self.rings.append([x, y, r, _rgb(e.get("c")), 0.0])
            elif k == "beam":
                x, y = _world_coord(e.get("x")), _world_coord(e.get("y"))
                x2, y2 = _world_coord(e.get("x2")), _world_coord(e.get("y2"))
                if None not in (x, y, x2, y2):
                    self.beams.append([x, y, x2, y2, _rgb(e.get("c")), 0.0])
            elif k == "slash":
                x, y = _world_coord(e.get("x")), _world_coord(e.get("y"))
                fx, fy = _finite_num(e.get("fx")), _finite_num(e.get("fy"))
                if None not in (x, y, fx, fy):
                    self.slashes.append([x, y, fx, fy, 0.0])
            elif k == "warn":
                vals = (_world_coord(e.get("x")), _world_coord(e.get("y")),
                        _world_coord(e.get("x2")), _world_coord(e.get("y2")))
                d_val = _finite_num(e.get("d", 0.4))
                w_val = _finite_num(e.get("w", 16))
                if None not in vals and d_val is not None and w_val is not None:
                    w = [int(vals[0]), int(vals[1]), int(vals[2]), int(vals[3]), 0.0,
                         max(0.05, min(3.0, d_val)), max(4, min(40, int(w_val)))]
                    if abs(w[2] - w[0]) <= 400 and abs(w[3] - w[1]) <= 400:
                        self.warns.append(w)
                self.warns = self.warns[-8:]
            elif k in ("spark", "burst"):
                x, y = _world_coord(e.get("x")), _world_coord(e.get("y"))
                if x is not None and y is not None:
                    n = max(0, min(40, _plain_int(e.get("n", 6), 6)))
                    col = _rgb(e.get("c"))
                    for _ in range(n):
                        a = random.uniform(0, math.tau)
                        s = random.uniform(20, 70 if k == "burst" else 45)
                        self.parts.append([x, y, math.cos(a) * s, math.sin(a) * s - 20, col, 0.0,
                                           random.uniform(0.25, 0.6)])
            elif k == "sfx" and play_sound:
                name = e.get("n")
                if isinstance(name, str):
                    self.game.audio.sfx(name)
            elif k == "msg":
                t = e.get("t")
                if isinstance(t, str):
                    self.msgs.append([t[:120], 4.0])
                    self.msgs = self.msgs[-4:]

    def update(self, dt):
        self.t += dt
        for p in self.pops:
            p[4] += dt
        self.pops = [p for p in self.pops if p[4] < 0.9]
        for r in self.rings:
            r[4] += dt
        self.rings = [r for r in self.rings if r[4] < 0.35]
        for b in self.beams:
            b[5] += dt
        self.beams = [b for b in self.beams if b[5] < 0.22]
        for s in self.slashes:
            s[4] += dt
        self.slashes = [s for s in self.slashes if s[4] < 0.15]
        for w in self.warns:
            w[4] += dt
        self.warns = [w for w in self.warns if w[4] < w[5]]
        self.hurt_t = max(0.0, self.hurt_t - dt)
        for p in self.parts:
            p[5] += dt
            p[0] += p[2] * dt
            p[1] += p[3] * dt
            p[3] += 90 * dt
        self.parts = [p for p in self.parts if p[5] < p[6]]
        for m in self.msgs:
            m[1] -= dt
        self.msgs = [m for m in self.msgs if m[1] > 0]

    # ------------------------------------------------------------ images
    def enemy_img(self, kind, pal, boss, right):
        kind = kind if isinstance(kind, str) else "slime"
        pal = _plain_int(pal, 0)
        boss = bool(boss)
        right = bool(right)
        key = (kind, pal, boss, right)
        if key not in self.img_cache:
            big = assets.enemy_image(kind, pal, False)
            target = 26 if not boss else (72 if kind in ("king", "horror") else 56)
            k = target / max(big.get_height(), big.get_width() * 0.8)
            img = pygame.transform.scale(big, (max(1, int(big.get_width() * k)), max(1, int(big.get_height() * k))))
            if right:
                img = pygame.transform.flip(img, True, False)
            self.img_cache[key] = img
        return self.img_cache[key]

    # ------------------------------------------------------------ draw
    def camera(self, m, fx, fy):
        mw, mh = len(m["grid"][0]) * T, len(m["grid"]) * T
        cx = -(S.VIEW_W - mw) // 2 if mw <= S.VIEW_W else max(0, min(int(fx - S.VIEW_W / 2), mw - S.VIEW_W))
        cy = -(S.VIEW_H - mh) // 2 if mh <= S.VIEW_H else max(0, min(int(fy - S.VIEW_H / 2), mh - S.VIEW_H))
        return cx, cy

    @staticmethod
    def _clean_actors(raw_actors):
        actors = []
        if not isinstance(raw_actors, list):
            return actors
        for a in raw_actors:
            if not isinstance(a, (list, tuple)) or len(a) < 15:
                continue
            ax, ay = _world_coord(a[3]), _world_coord(a[4])
            if ax is None or ay is None:
                continue
            akind = 1 if _plain_int(a[1], 0) == 1 else 0
            asprite = a[2] if isinstance(a[2], str) else ("slime" if akind == 1 else "villager")
            adir = a[5] if a[5] in ("up", "down", "left", "right") else "down"
            afr = _plain_int(a[6], 0) % 4
            ahp = _finite_num(a[7], 0.0)
            amhp = max(1.0, _finite_num(a[8], 1.0))
            aflags = _plain_int(a[9], 0)
            aname = a[10] if isinstance(a[10], str) else ""
            apal = _plain_int(a[11], 0)
            ast = a[12] if isinstance(a[12], str) else ""
            apid = _plain_int(a[13], -1)
            ascore = _plain_int(a[14], 0)
            actors.append((_plain_int(a[0]), akind, asprite, ax, ay, adir, afr, ahp, amhp,
                           aflags, aname, apal, ast, apid, ascore))
        return actors

    def draw(self, surf, snap, me, hud, statics, opened, banner=None, shake=0.0):
        if not isinstance(snap, dict):
            return 0, 0
        mid = snap.get("map")
        if not isinstance(mid, str) or mid not in BUILDERS:
            return 0, 0
        m = get_map(mid)
        grid = m["grid"]
        actors = self._clean_actors(snap.get("actors"))
        mine = next((a for a in actors if a[13] >= 0 and a[13] == me), None)
        fx, fy = (mine[3], mine[4] - 8) if mine else (len(grid[0]) * 8, len(grid) * 8)
        cx, cy = self.camera(m, fx, fy)
        if mine and not mine[9] & 2:
            if self.my_hp is not None and mine[7] < self.my_hp:
                self.hurt_t = 0.18
            self.my_hp = mine[7]
        else:
            self.my_hp = None
        if shake > 0:
            cx += random.randint(-3, 3)
            cy += random.randint(-3, 3)
        elif self.hurt_t > 0:
            cx += random.randint(-2, 2)
            cy += random.randint(-2, 2)
        surf.fill((0, 0, 0))
        frame = int(self.t * 4)
        x0, y0 = max(0, cx // T), max(0, cy // T)
        x1, y1 = min(len(grid[0]), (cx + S.VIEW_W) // T + 2), min(len(grid), (cy + S.VIEW_H) // T + 2)
        for ty in range(y0, y1):
            row = grid[ty]
            for tx in range(x0, x1):
                surf.blit(assets.tile(LEGEND.get(row[tx], "void"), tx, ty, frame), (tx * T - cx, ty * T - cy))
        raw_hidden = snap.get("hidden")
        hidden = ({x for x in raw_hidden if isinstance(x, (str, int)) and not isinstance(x, bool)}
                  if isinstance(raw_hidden, (list, tuple, set)) else set())
        opened_set = ({x for x in opened if isinstance(x, (str, int)) and not isinstance(x, bool)}
                      if isinstance(opened, (list, tuple, set)) else set())
        raw_zones = snap.get("zones")
        if isinstance(raw_zones, list):
            for z in raw_zones:
                if not isinstance(z, (list, tuple)) or len(z) < 5:
                    continue
                zx, zy = _world_coord(z[0]), _world_coord(z[1])
                zr = _finite_num(z[2])
                zl = _finite_num(z[4], 0.0)
                if zx is None or zy is None or zr is None or zr <= 0 or zr > 300:
                    continue
                zr_i = max(1, int(zr))
                sx, sy = int(zx - zr_i - cx), int(zy - zr_i - cy)
                if not _screen_ok(sx, sy):
                    continue
                col = _rgb(z[3])
                zs = pygame.Surface((zr_i * 2, zr_i * 2), pygame.SRCALPHA)
                a = max(0, min(255, int(70 * min(1.0, max(0.0, zl) * 2))))
                pygame.draw.circle(zs, (*col, a), (zr_i, zr_i), zr_i)
                pygame.draw.circle(zs, (*col, min(255, a + 90)), (zr_i, zr_i), zr_i, 1)
                surf.blit(zs, (sx, sy))
        for w in self.warns:
            self.draw_warn(surf, w, cx, cy)
        draws = []
        for e in statics:
            if e["id"] in hidden:
                continue
            t = e["type"]
            ex, ey = e["x"] * T - cx, e["y"] * T - cy
            if t in ("trigger", "door", "sign"):
                continue
            if t == "warp":
                if e.get("tile"):
                    surf.blit(assets.tile(e["tile"], e["x"], e["y"], frame), (ex, ey))
                continue
            if t == "barrier":
                surf.blit(assets.tile(e["tile"], e["x"], e["y"], frame), (ex, ey))
                continue
            if t == "npc":
                img = assets.sprite(e["sprite"], e.get("dir", "down"), 0)
                draws.append((e["y"] * T + 14, img, ex, ey - 2, True))
            elif t == "chest":
                draws.append((e["y"] * T + 14, assets.chest(e["id"] in opened_set), ex, ey, False))
            elif t == "save":
                draws.append((e["y"] * T + 14, assets.save_crystal(frame), ex, ey, False))
            elif t == "pickup":
                draws.append((e["y"] * T + 14, assets.shard_glow(frame), ex, ey, False))
            elif t == "boss":
                img = self.enemy_img(e["kind"], 0, True, False)
                bob = int(2 * math.sin(self.t * 3))
                draws.append((e["y"] * T + 15, img, ex + 8 - img.get_width() // 2, ey + 16 - img.get_height() + bob,
                              False))
        boss_bar = None
        for a in actors:
            aid, kind, sprite, x, y, d, fr, hp, mhp, flags, name, pal, st, pid, score = a
            if not _screen_ok(x - cx, y - cy):
                continue
            if flags & 2:
                if kind == 0:
                    img = assets.battle_hero(sprite, "dead")
                    img = pygame.transform.scale(img, (20, 20))
                    draws.append((y, img, x - 10 - cx, y - 12 - cy, False))
                continue
            if kind == 0:
                img = assets.sprite(sprite, d, fr)
                if flags & 16 and int(self.t * 20) % 2:
                    continue
                draws.append((y, img, x - 8 - cx, y - 16 - cy, True, a))
            else:
                img = self.enemy_img(sprite, pal, bool(flags & 4), d == "right")
                bob = int(math.sin(self.t * 4 + (aid or 0)) * 1.5)
                draws.append((y, img, x - img.get_width() // 2 - cx, y + 3 - img.get_height() + bob - cy, False, a))
                if flags & 4:
                    boss_bar = (name, hp, mhp)
        draws.sort(key=lambda d: d[0])
        for item in draws:
            _, img, x, y, shadow = item[:5]
            if not _screen_ok(x, y):
                continue
            if shadow:
                surf.blit(self.shadow, (int(x) + 2, int(y) + img.get_height() - 4))
            surf.blit(img, (int(x), int(y)))
            if len(item) > 5:
                a = item[5]
                if a[9] & 1:
                    surf.blit(assets.white_flash(img), (int(x), int(y)))
                if a[1] == 1 and not a[9] & 4 and a[7] < a[8]:
                    w = max(14, img.get_width() - 6)
                    ui.bar(surf, (int(a[3] - w / 2 - cx), int(y) - 5, w, 3), a[7] / max(1, a[8]), (230, 80, 80))
                if a[1] == 0 and a[13] >= 0 and a[13] != me:
                    ui.text(surf, a[10], (int(a[3] - cx), int(y) - 11), (180, 220, 255), 10, center=True)
                if a[12]:
                    col = {"b": (255, 140, 40), "p": (190, 110, 255), "s": (150, 220, 255), "r": (120, 255, 140)}.get(
                        a[12][0], (255, 255, 120))
                    pygame.draw.circle(surf, col, (int(a[3] - cx), int(y) - 2), 2)
                if a[1] == 1 and a[9] & 32:
                    ui.text(surf, "!", (int(a[3] - cx), int(y) - 14), (255, 70, 60), 14, center=True, bold=True)
        aim = _plain_int(hud.get("aim")) if isinstance(hud, dict) else None
        if aim is not None:
            target = next((a for a in actors if a[0] is not None and a[0] == aim and not (a[9] & 2)), None)
            if target is not None:
                boss = bool(target[9] & 4)
                friendly = (target[1] == 0 and snap.get("mode") != "arena"
                            and getattr(self.game.scene, "mode", None) != "arena")
                sx, sy = int(target[3] - cx), int(target[4] - (22 if boss else 9) - cy)
                if _screen_ok(sx, sy):
                    self.draw_reticle(surf, sx, sy, boss, friendly)
        raw_proj = snap.get("proj")
        if isinstance(raw_proj, list):
            for p in raw_proj:
                if not isinstance(p, (list, tuple)) or len(p) < 5:
                    continue
                px0, py0 = _world_coord(p[0]), _world_coord(p[1])
                pr = _finite_num(p[2])
                if px0 is None or py0 is None or pr is None or pr <= 0 or pr > 64:
                    continue
                px, py = int(px0 - cx), int(py0 - cy)
                if not _screen_ok(px, py):
                    continue
                pr_i = max(1, int(pr))
                c = _rgb(p[3])
                glow = tuple(int(v * 0.5) for v in c)
                pygame.draw.circle(surf, glow, (px, py), pr_i + 2)
                pygame.draw.circle(surf, c, (px, py), pr_i)
                pygame.draw.circle(surf, (255, 255, 255), (px, py), max(1, pr_i // 2))
        for r in self.rings:
            sx, sy = int(r[0] - cx), int(r[1] - cy)
            if not _screen_ok(sx, sy):
                continue
            k = r[4] / 0.35
            rad = int(r[2] * (0.3 + 0.7 * k))
            pygame.draw.circle(surf, r[3], (sx, sy), max(2, rad), max(1, int(3 * (1 - k)) + 1))
        for b in self.beams:
            x1, y1, x2, y2 = int(b[0] - cx), int(b[1] - cy), int(b[2] - cx), int(b[3] - cy)
            if not (_screen_ok(x1, y1) and _screen_ok(x2, y2)):
                continue
            w = max(1, int(5 * (1 - b[5] / 0.22)))
            pygame.draw.line(surf, b[4], (x1, y1), (x2, y2), w + 2)
            pygame.draw.line(surf, (255, 255, 255), (x1, y1), (x2, y2), max(1, w - 1))
        for s in self.slashes:
            sx, sy = s[0] - cx, s[1] - cy
            if not _screen_ok(sx, sy):
                continue
            ang = math.atan2(s[3], s[2])
            k = s[4] / 0.15
            pts = []
            for i in range(7):
                a = ang - 1.1 + 2.2 * (i / 6) * min(1, k * 1.5)
                pts.append((sx + math.cos(a) * 14, sy + math.sin(a) * 14))
            if len(pts) > 1:
                pygame.draw.lines(surf, (255, 255, 255), False, pts, 2)
        for p in self.parts:
            sx, sy = int(p[0] - cx), int(p[1] - cy)
            if _screen_ok(sx, sy):
                pygame.draw.rect(surf, p[4], (sx, sy, 2, 2))
        for p in self.pops:
            sx, sy = int(p[0] - cx), int(p[1] - cy)
            if not _screen_ok(sx, sy):
                continue
            rise = min(p[4], 0.35) * 40
            ui.text(surf, p[2], (sx, sy - rise), p[3], 13, center=True, bold=True)
        if m.get("bg") in ("cave", "ember", "keep") and mine:
            self.draw_light(surf, m.get("bg"), mine[3] - cx, mine[4] - 8 - cy)
        if mine and not mine[9] & 2 and mine[7] < mine[8] * 0.3:
            self.draw_low_hp(surf)
        if boss_bar:
            name, hp, mhp = boss_bar
            r = pygame.Rect(90, 6, S.VIEW_W - 180, 20)
            ui.window(surf, r)
            ui.text(surf, name, (r.x + 8, r.y + 3), S.UI_HILITE, 12)
            ui.bar(surf, (r.x + 110, r.y + 7, r.width - 120, 7), hp / max(1, mhp), (220, 60, 70))
        self.draw_hud(surf, snap, me, hud)
        y = 30 if boss_bar else 8
        for text, t in self.msgs:
            c = tuple(int(v * min(1, t)) for v in (240, 240, 240))
            ui.text(surf, text, (8, y), c, 12)
            y += 13
        if isinstance(banner, (list, tuple)) and len(banner) >= 2 and isinstance(banner[0], str):
            bt = _finite_num(banner[1])
            if bt is not None and bt > 0:
                name = banner[0]
                w = ui.text_width(name, 16) + 40
                r = pygame.Rect((S.VIEW_W - w) // 2, 34 - int((1 - min(1, bt)) * 40), w, 26)
                ui.window(surf, r)
                ui.text(surf, name, (r.centerx, r.y + 5), S.UI_HILITE, 16, center=True)
        return cx, cy

    def draw_warn(self, surf, w, cx, cy):
        """Ground telegraph for a boss charge: a translucent lane that fills up until the charge fires."""
        x, y, x2, y2, t, d, width = w
        k = min(1.0, t / d)
        minx, miny = min(x, x2) - width, min(y, y2) - width
        if not _screen_ok(minx - cx, miny - cy):
            return
        lw, lh = abs(x2 - x) + width * 2, abs(y2 - y) + width * 2
        s = pygame.Surface((max(1, lw), max(1, lh)), pygame.SRCALPHA)
        p0, p1 = (x - minx, y - miny), (x2 - minx, y2 - miny)
        pulse = 0.5 + 0.5 * math.sin(self.t * 30)
        pygame.draw.line(s, (255, 60, 60, 70 + int(30 * pulse)), p0, p1, width)
        ux, uy = p1[0] - p0[0], p1[1] - p0[1]
        ln = math.hypot(ux, uy) or 1.0
        ox, oy = -uy / ln * width / 2, ux / ln * width / 2
        for sgn in (1, -1):
            pygame.draw.line(s, (255, 90, 80, 210), (p0[0] + ox * sgn, p0[1] + oy * sgn),
                             (p1[0] + ox * sgn, p1[1] + oy * sgn), 1)
        fill = (p0[0] + (p1[0] - p0[0]) * k, p0[1] + (p1[1] - p0[1]) * k)
        pygame.draw.line(s, (255, 70, 60, 130 + int(100 * k)), p0, fill, max(2, width - 4))
        surf.blit(s, (minx - cx, miny - cy))

    def draw_reticle(self, surf, x, y, boss, friendly):
        """Corner lock-on brackets drawn over the auto-aim target."""
        fx, fy = _finite_num(x), _finite_num(y)
        if fx is None or fy is None or not _screen_ok(fx, fy):
            return
        ix, iy = int(fx), int(fy)
        pulse = int(round(0.5 + 0.5 * math.sin(self.t * 10)))
        r = (22 if boss else 11) + pulse
        arm = 7 if boss else 4
        col = S.HEAL_COL if friendly else S.BAD_COL
        for sx, sy in ((-1, -1), (1, -1), (-1, 1), (1, 1)):
            cx0, cy0 = ix + sx * r, iy + sy * r
            hx, vy = cx0 - sx * arm, cy0 - sy * arm
            pygame.draw.line(surf, S.UI_SHADOW, (cx0 + 1, cy0 + 1), (hx + 1, cy0 + 1), 2 if boss else 1)
            pygame.draw.line(surf, S.UI_SHADOW, (cx0 + 1, cy0 + 1), (cx0 + 1, vy + 1), 2 if boss else 1)
            pygame.draw.line(surf, col, (cx0, cy0), (hx, cy0), 2 if boss else 1)
            pygame.draw.line(surf, col, (cx0, cy0), (cx0, vy), 2 if boss else 1)

    def draw_prompt(self, surf, x, y, verb):
        """Small 'Z <verb>' bubble above an interactable thing at screen position (x, y)."""
        label = f"Z  {verb}"
        w = ui.text_width(label, 10) + 10
        bob = int(round(math.sin(self.t * 5) * 1.5))
        r = pygame.Rect(int(x - w / 2), int(y - 20 + bob), w, 14)
        r.clamp_ip(pygame.Rect(0, 0, S.VIEW_W, S.VIEW_H))
        ui.window(surf, r, 220)
        ui.text(surf, label, (r.centerx, r.y + 1), S.UI_HILITE, 10, center=True)

    def draw_low_hp(self, surf):
        if self.vignette is None:
            v = pygame.Surface((S.VIEW_W, S.VIEW_H), pygame.SRCALPHA)
            for i in range(14):
                a = int(150 * (1 - i / 14) ** 2)
                pygame.draw.rect(v, (200, 0, 0, a), (i, i, S.VIEW_W - 2 * i, S.VIEW_H - 2 * i), 1)
            self.vignette = v
        self.vignette.set_alpha(int(110 + 110 * (0.5 + 0.5 * math.sin(self.t * 6))))
        surf.blit(self.vignette, (0, 0))

    def draw_hud(self, surf, snap, me, hud):
        raw_party = snap.get("party") if isinstance(snap, dict) else None
        party = []
        if isinstance(raw_party, list):
            for p in raw_party[:6]:
                if not isinstance(p, (list, tuple)) or len(p) < 10:
                    continue
                pname = p[0] if isinstance(p[0], str) else ""
                php = _finite_num(p[1], 0.0)
                pmhp = max(1.0, _finite_num(p[2], 1.0))
                pmp = _finite_num(p[3], 0.0)
                pmmp = max(1.0, _finite_num(p[4], 1.0))
                plvl = _plain_int(p[5], 1)
                ppid = _plain_int(p[6], -1)
                psprite = p[7] if isinstance(p[7], str) else "villager"
                pdead = bool(p[8])
                prt = max(0.0, _finite_num(p[9], 0.0))
                party.append((pname, php, pmhp, pmp, pmmp, plvl, ppid, psprite, pdead, prt))
        r = pygame.Rect(4, S.VIEW_H - 14 - 12 * len(party), 132, 10 + 12 * len(party))
        ui.window(surf, r, 200)
        for i, p in enumerate(party):
            name, hp, mhp, mp, mmp, lvl, pid, sprite, dead, rt = p
            y = r.y + 5 + i * 12
            col = S.UI_HILITE if pid >= 0 and pid == me else (S.BAD_COL if dead else S.UI_TEXT)
            ui.text(surf, f"{name[:6]} {lvl}", (r.x + 5, y - 2), col, 10)
            if dead:
                ui.text(surf, f"down {rt:.0f}s", (r.x + 60, y - 2), S.BAD_COL, 10)
            else:
                ui.bar(surf, (r.x + 56, y, 42, 4), hp / max(1, mhp), S.HP_COL)
                ui.bar(surf, (r.x + 101, y, 26, 4), mp / max(1, mmp), S.MP_COL)
        if not isinstance(hud, dict):
            return
        my_mp = next((p[3] for p in party if p[6] >= 0 and p[6] == me), None)
        bx = S.VIEW_W - 4 - 4 * 66
        by = S.VIEW_H - 30
        raw_slots = hud.get("slots")
        slots = raw_slots[:4] if isinstance(raw_slots, (list, tuple)) else []
        sel = _plain_int(hud.get("sel"), -1)
        for i in range(4):
            s = slots[i] if i < len(slots) else None
            rr = pygame.Rect(bx + i * 66, by, 62, 26)
            ui.window(surf, rr, 210)
            if i == sel:
                pygame.draw.rect(surf, S.UI_HILITE, rr, 2, border_radius=4)
            ui.text(surf, str(i + 1), (rr.x + 4, rr.y + 2), S.UI_DIM, 10)
            if isinstance(s, (list, tuple)) and len(s) >= 4:
                raw_name, raw_cost, raw_cdf, raw_col = s[:4]
                name = raw_name if isinstance(raw_name, str) else str(raw_name or "")
                if ui.text_width(name, 9) <= 54:
                    short = name
                else:
                    parts = name.split()
                    short = (parts[-2][:7] + " " + parts[-1]) if len(parts) >= 2 else name[:12]
                ui.text(surf, short[:12], (rr.x + 4, rr.y + 12), _rgb(raw_col), 9)
                cost = _finite_num(raw_cost)
                if cost is not None:
                    cost_txt = str(int(cost)) if cost.is_integer() else str(cost)
                    cost_col = S.BAD_COL if my_mp is not None and my_mp < cost else S.MP_COL
                else:
                    cost_txt = "?"
                    cost_col = S.UI_DIM
                ui.text(surf, cost_txt, (rr.right - 4, rr.y + 2), cost_col, 10, right=True)
                cdf = max(0.0, min(1.0, _finite_num(raw_cdf, 0.0)))
                if cdf > 0:
                    sh = pygame.Surface((int(58 * cdf), 22), pygame.SRCALPHA)
                    sh.fill((0, 0, 0, 140))
                    surf.blit(sh, (rr.x + 2, rr.y + 2))
            else:
                ui.text(surf, "-", (rr.centerx, rr.y + 8), S.UI_DIM, 11, center=True)
        dash = max(0.0, min(0.7, _finite_num(hud.get("dash"), 0.0)))
        pill = pygame.Surface((76, 12), pygame.SRCALPHA)
        pill.fill((16, 20, 42, 175))
        pygame.draw.rect(pill, (90, 105, 145, 200), pill.get_rect(), 1, border_radius=3)
        surf.blit(pill, (bx, by - 14))
        if dash > 0:
            ui.text(surf, "Shift", (bx + 4, by - 13), S.UI_DIM, 10)
            ui.bar(surf, (bx + 30, by - 10, 42, 5), 1.0 - dash / 0.7, (120, 210, 255))
        else:
            ui.text(surf, "Shift Ready", (bx + 11, by - 13), S.HEAL_COL, 10)
        pot = _plain_int(hud.get("pot"), 0)
        eth = _plain_int(hud.get("eth"), 0)
        gold = _plain_int(hud.get("gold"), 0)
        info = f"Q Potion x{pot}   E Ether x{eth}   {gold}G"
        ui.text(surf, info, (S.VIEW_W - 6, by - 13), S.UI_TEXT, 10, right=True)

    def draw_light(self, surf, theme, lx, ly):
        if theme not in self.light_cache:
            dark = pygame.Surface((S.VIEW_W * 2, S.VIEW_H * 2), pygame.SRCALPHA)
            tint = {"cave": (0, 0, 20), "ember": (40, 0, 0), "keep": (0, 10, 30)}[theme]
            dark.fill((*tint, 150))
            steps = 24
            for k in range(steps + 1):
                r = int(190 - k * (130 / steps))
                a = int(150 * (1 - k / steps) ** 1.4)
                pygame.draw.circle(dark, (*tint, a), (S.VIEW_W, S.VIEW_H), r)
            self.light_cache[theme] = dark
        fx, fy = _finite_num(lx), _finite_num(ly)
        if fx is None or fy is None or not _screen_ok(fx, fy):
            return
        surf.blit(self.light_cache[theme], (int(fx - S.VIEW_W), int(fy - S.VIEW_H)))

    def draw_minimap(self, surf, snap, me, statics):
        if not isinstance(snap, dict):
            return
        mid = snap.get("map")
        if not isinstance(mid, str) or mid not in BUILDERS:
            return
        m = get_map(mid)
        grid = m["grid"]
        w, h = len(grid[0]), len(grid)
        key = ("mm", m["id"])
        if key not in self.img_cache:
            scale = max(1, min(240 // w, 190 // h))
            s = pygame.Surface((w * scale, h * scale))
            colors = {}
            for y, row in enumerate(grid):
                for x, ch in enumerate(row):
                    if ch not in colors:
                        colors[ch] = pygame.transform.average_color(assets.tile(LEGEND.get(ch, "void"), 0, 0))[:3]
                    s.fill(colors[ch], (x * scale, y * scale, scale, scale))
            self.img_cache[key] = (s, scale)
        mm, scale = self.img_cache[key]
        frame = pygame.Rect(0, 0, mm.get_width() + 16, mm.get_height() + 46)
        frame.center = (S.VIEW_W // 2, S.VIEW_H // 2)
        ui.window(surf, frame)
        ui.text(surf, m["name"], (frame.centerx, frame.y + 6), S.UI_HILITE, 13, center=True)
        ox, oy = frame.x + 8, frame.y + 24
        surf.blit(mm, (ox, oy))
        for e in statics:
            col = {"warp": (255, 230, 90), "boss": (255, 70, 70), "save": (120, 220, 255)}.get(e["type"])
            if col:
                pygame.draw.rect(surf, col, (ox + e["x"] * scale - 1, oy + e["y"] * scale - 1, scale + 2, scale + 2), 1)
        raw_actors = snap.get("actors")
        if isinstance(raw_actors, list):
            for a in raw_actors:
                if not isinstance(a, (list, tuple)) or len(a) < 5:
                    continue
                ax, ay = _world_coord(a[3]), _world_coord(a[4])
                if ax is None or ay is None:
                    continue
                tx, ty = int(ax / T), int(ay / T)
                if not (0 <= tx < w and 0 <= ty < h):
                    continue
                akind = 1 if _plain_int(a[1], 0) == 1 else 0
                apid = _plain_int(a[13], -1) if len(a) >= 14 else -1
                if akind == 1:
                    pygame.draw.rect(surf, (230, 60, 60), (ox + tx * scale, oy + ty * scale, 2, 2))
                elif int(self.t * 4) % 2 == 0 or not (apid >= 0 and apid == me):
                    c = (255, 255, 255) if (apid >= 0 and apid == me) else (120, 200, 255)
                    pygame.draw.rect(surf, c, (ox + tx * scale - 1, oy + ty * scale - 1, 3, 3))
        ui.text(surf, "M / X: close", (frame.right - 8, frame.bottom - 16), S.UI_DIM, 11, right=True)
