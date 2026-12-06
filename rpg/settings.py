"""Global constants for Shards of the Sunken Crown."""
import os
import sys

TITLE = "Shards of the Sunken Crown"
VERSION = "2.1.0"

VIEW_W, VIEW_H = 480, 320
SCALE = 2
WINDOW_W, WINDOW_H = VIEW_W * SCALE, VIEW_H * SCALE
FPS = 60
TILE = 16

MAX_PARTY = 3
MAX_LEVEL = 30
SAVE_SLOTS = 3

WHITE = (255, 255, 255)
BLACK = (0, 0, 0)
UI_BG = (20, 24, 56)
UI_BG2 = (34, 40, 92)
UI_BORDER = (230, 230, 240)
UI_SHADOW = (8, 8, 20)
UI_TEXT = (240, 240, 240)
UI_DIM = (140, 140, 160)
UI_HILITE = (255, 222, 90)
HP_COL = (90, 220, 110)
MP_COL = (90, 150, 255)
DMG_COL = (255, 255, 255)
HEAL_COL = (120, 255, 140)
BAD_COL = (255, 90, 90)


def base_dir():
    """Directory that holds the executable (frozen) or the project root (source)."""
    if getattr(sys, "frozen", False):
        return os.path.dirname(os.path.abspath(sys.executable))
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def resource_path(rel):
    """Path to a bundled read-only resource, PyInstaller-aware."""
    root = getattr(sys, "_MEIPASS", base_dir())
    return os.path.join(root, rel)


def save_dir():
    """Save folder: SOTSC_SAVE_DIR when set (tests use a temp dir), else <base_dir>/saves."""
    path = os.environ.get("SOTSC_SAVE_DIR") or os.path.join(base_dir(), "saves")
    os.makedirs(path, exist_ok=True)
    return path


DEFAULT_OPTIONS = {"music": 0.55, "sfx": 0.7, "text_speed": 1.0}


def load_options():
    import json
    opts = dict(DEFAULT_OPTIONS)
    try:
        with open(os.path.join(save_dir(), "options.json"), encoding="utf-8") as f:
            data = json.load(f)
        opts.update({k: float(v) for k, v in data.items() if k in DEFAULT_OPTIONS})
    except (OSError, ValueError, TypeError):
        pass
    return opts


def save_options(opts):
    import json
    tmp = None
    try:
        path = os.path.join(save_dir(), "options.json")
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(opts, f, indent=1)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
        tmp = None
    except OSError:
        pass
    finally:
        if tmp:
            try:
                os.remove(tmp)
            except OSError:
                pass
