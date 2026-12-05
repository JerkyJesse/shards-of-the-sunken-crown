"""UI primitives: fonts, windows, text, bars, menus."""
import math

import pygame

from . import settings as S
from .engine import is_confirm, is_cancel, key_dir

_fonts = {}


def font(size=14, bold=False):
    key = (size, bold)
    if key not in _fonts:
        try:
            f = pygame.font.Font(None, size + 4)
        except Exception:
            f = pygame.font.SysFont("arial", size)
        f.set_bold(bold)
        _fonts[key] = f
    return _fonts[key]


def text(surf, s, pos, color=S.UI_TEXT, size=14, shadow=True, center=False, right=False, bold=False):
    f = font(size, bold)
    clean = str(s).replace("\x00", "")
    img = f.render(clean, True, color)
    x, y = pos
    if center:
        x -= img.get_width() // 2
    elif right:
        x -= img.get_width()
    if shadow:
        sh = f.render(clean, True, S.UI_SHADOW)
        surf.blit(sh, (x + 1, y + 1))
    surf.blit(img, (x, y))
    return img.get_width()


def text_width(s, size=14):
    return font(size).size(str(s).replace("\x00", ""))[0]


def wrap(s, width, size=14):
    f = font(size)
    lines = []
    for para in str(s).replace("\x00", "").split("\n"):
        words = para.split(" ")
        cur = ""
        for w in words:
            trial = (cur + " " + w).strip()
            if f.size(trial)[0] <= width:
                cur = trial
            else:
                if cur:
                    lines.append(cur)
                cur = w
        lines.append(cur)
    return lines


_win_cache = {}


def window(surf, rect, alpha=248):
    rect = pygame.Rect(rect)
    key = (rect.width, rect.height, alpha)
    box = _win_cache.get(key)
    if box is None:
        box = pygame.Surface(rect.size, pygame.SRCALPHA)
        h = rect.height
        for y in range(h):
            t = y / max(1, h - 1)
            c = [int(S.UI_BG2[i] * (1 - t) + S.UI_BG[i] * t) for i in range(3)]
            pygame.draw.line(box, (*c, alpha), (2, y), (rect.width - 3, y))
        if len(_win_cache) > 200:
            _win_cache.clear()
        _win_cache[key] = box
    surf.blit(box, rect.topleft)
    pygame.draw.rect(surf, S.UI_SHADOW, rect.inflate(2, 2), 1, border_radius=4)
    pygame.draw.rect(surf, S.UI_BORDER, rect, 2, border_radius=4)
    pygame.draw.rect(surf, (120, 120, 170), rect.inflate(-4, -4), 1, border_radius=3)


def bar(surf, rect, frac, color, back=(30, 30, 40)):
    rect = pygame.Rect(rect)
    pygame.draw.rect(surf, back, rect)
    w = int((rect.width - 2) * max(0.0, min(1.0, frac)))
    if w > 0:
        pygame.draw.rect(surf, color, (rect.x + 1, rect.y + 1, w, rect.height - 2))
        hi = tuple(min(255, c + 60) for c in color)
        pygame.draw.line(surf, hi, (rect.x + 1, rect.y + 1), (rect.x + w, rect.y + 1))
    pygame.draw.rect(surf, (0, 0, 0), rect, 1)


def cursor(surf, x, y, t=None):
    t = pygame.time.get_ticks() / 1000.0 if t is None else t
    off = int(math.sin(t * 8) * 1.5)
    x += off
    pts = [(x, y), (x + 6, y + 4), (x, y + 8)]
    pygame.draw.polygon(surf, S.UI_SHADOW, [(px + 1, py + 1) for px, py in pts])
    pygame.draw.polygon(surf, S.UI_HILITE, pts)


class Menu:
    """Vertical (optionally multi-column) list with scrolling.

    update via handle(ev) -> returns ('select', index) | ('cancel', None) | ('move', index) | None
    """

    def __init__(self, options, rect, columns=1, row_h=16, cancel=True, size=14, visible_rows=None):
        self.options = options
        self.rect = pygame.Rect(rect)
        self.columns = columns
        self.row_h = row_h
        self.index = 0
        self.scroll = 0
        self.cancel = cancel
        self.size = size
        self.visible_rows = visible_rows or max(1, (self.rect.height - 12) // row_h)
        self.audio = None

    def set_options(self, options):
        self.options = options
        self.index = min(self.index, max(0, len(options) - 1))
        self._fix_scroll()

    def label(self, i):
        o = self.options[i]
        return o[0] if isinstance(o, (tuple, list)) else o

    def enabled(self, i):
        o = self.options[i]
        return o[1] if isinstance(o, (tuple, list)) and len(o) > 1 else True

    def right_text(self, i):
        o = self.options[i]
        return o[2] if isinstance(o, (tuple, list)) and len(o) > 2 else None

    def _fix_scroll(self):
        row = self.index // self.columns
        if row < self.scroll:
            self.scroll = row
        elif row >= self.scroll + self.visible_rows:
            self.scroll = row - self.visible_rows + 1

    def handle(self, ev, audio=None):
        if not self.options:
            if is_cancel(ev) and self.cancel:
                return ("cancel", None)
            return None
        d = key_dir(ev)
        n = len(self.options)
        if d:
            dx, dy = d
            old = self.index
            if self.columns > 1 and dx:
                self.index = max(0, min(n - 1, self.index + dx))
            elif dy:
                self.index = (self.index + dy * self.columns) % n if n > self.columns else (
                    (self.index + dy) % n)
            if self.index != old:
                if audio:
                    audio.sfx("cursor")
                self._fix_scroll()
                return ("move", self.index)
            return None
        if is_confirm(ev):
            if self.enabled(self.index):
                if audio:
                    audio.sfx("confirm")
                return ("select", self.index)
            if audio:
                audio.sfx("buzz")
            return None
        if is_cancel(ev) and self.cancel:
            if audio:
                audio.sfx("cancel")
            return ("cancel", None)
        return None

    def draw(self, surf, active=True, frame=True):
        if frame:
            window(surf, self.rect)
        col_w = (self.rect.width - 24) // self.columns
        start = self.scroll * self.columns
        end = min(len(self.options), start + self.visible_rows * self.columns)
        for i in range(start, end):
            r = (i - start) // self.columns
            c = (i - start) % self.columns
            x = self.rect.x + 18 + c * col_w
            y = self.rect.y + 7 + r * self.row_h
            color = S.UI_TEXT if self.enabled(i) else S.UI_DIM
            text(surf, self.label(i), (x, y), color, self.size)
            rt = self.right_text(i)
            if rt is not None:
                text(surf, rt, (x + col_w - 8, y), color, self.size, right=True)
            if i == self.index and active:
                cursor(surf, x - 11, y + 2)
        rows = math.ceil(len(self.options) / self.columns)
        if self.scroll > 0:
            text(surf, "^", (self.rect.right - 10, self.rect.y + 3), S.UI_DIM, 12)
        if self.scroll + self.visible_rows < rows:
            text(surf, "v", (self.rect.right - 10, self.rect.bottom - 13), S.UI_DIM, 12)


def stat_line(surf, member, x, y, w=150, size=13):
    """Name/level/HP/MP block used across menus."""
    from . import db
    text(surf, member.name, (x, y), S.UI_TEXT if member.alive else S.BAD_COL, size)
    text(surf, f"Lv{member.level}", (x + w, y), S.UI_HILITE, size, right=True)
    tags = " ".join(db.STATUS_NAMES[s] for s in sorted(member.status) if s in db.STATUS_NAMES)
    if tags:
        text(surf, tags, (x + 50, y), (220, 150, 255), 11)
    text(surf, f"HP {member.hp}/{member.max_hp}", (x, y + 13), S.UI_TEXT, 12)
    bar(surf, (x, y + 25, w, 4), member.hp / max(1, member.max_hp), S.HP_COL)
    text(surf, f"MP {member.mp}/{member.max_mp}", (x, y + 30), S.UI_TEXT, 12)
    bar(surf, (x, y + 42, w, 4), member.mp / max(1, member.max_mp), S.MP_COL)
