"""Persistent game state: party, inventory, flags, quests, save/load."""
import json
import math
import os
import shutil
import time

from . import db
from . import settings as S

STATS = ("hp", "mp", "atk", "def", "mag", "res", "agi")


class Character:
    def __init__(self, hid, level=None):
        info = db.HEROES[hid]
        self.id = hid
        self.name = info["name"]
        self.cls = info["cls"]
        self.sprite = info["sprite"]
        self.level = level or info["level"]
        self.xp = db.xp_for_level(self.level)
        self.equip = dict(info["equip"])
        self.status = set()
        from .spells import DEFAULT_SPELLS
        self.spells = [dict(s) if s else None for s in DEFAULT_SPELLS[self.cls]]
        self.hp = self.max_hp
        self.mp = self.max_mp

    def base_stat(self, stat):
        c = db.CLASSES[self.cls]
        return int(c["base"][stat] + c["growth"][stat] * (self.level - 1))

    def gear_bonus(self, stat):
        total = 0
        for item in self.equip.values():
            if item:
                total += db.ITEMS[item].get("stats", {}).get(stat, 0)
        return total

    def stat(self, stat):
        return self.base_stat(stat) + self.gear_bonus(stat)

    @property
    def max_hp(self):
        return self.stat("hp")

    @property
    def max_mp(self):
        return self.stat("mp")

    @property
    def alive(self):
        return self.hp > 0

    def immunities(self):
        out = set()
        for item in self.equip.values():
            if item:
                out.update(db.ITEMS[item].get("immune", []))
        return out

    def weapon_element(self):
        w = self.equip.get("weapon")
        return db.ITEMS[w].get("element") if w else None

    def can_equip(self, item_id):
        it = db.ITEMS[item_id]
        return it.get("cat") in db.CLASSES[self.cls]["gear"]

    def slot_for(self, item_id):
        t = db.ITEMS[item_id]["type"]
        return {"weapon": "weapon", "armor": "armor", "acc": "acc"}.get(t)

    def xp_to_next(self):
        if self.level >= S.MAX_LEVEL:
            return 0
        return db.xp_for_level(self.level + 1) - self.xp

    def gain_xp(self, amount):
        """Add XP, return list of (new_level, []) tuples; v2 has no class skill tables."""
        if not self.alive:
            return []
        self.xp += amount
        ups = []
        while self.level < S.MAX_LEVEL and self.xp >= db.xp_for_level(self.level + 1):
            old_hp, old_mp = self.max_hp, self.max_mp
            self.level += 1
            self.hp += self.max_hp - old_hp
            self.mp += self.max_mp - old_mp
            ups.append((self.level, []))
        return ups

    def clamp(self):
        self.hp = max(0, min(self.hp, self.max_hp))
        self.mp = max(0, min(self.mp, self.max_mp))

    def full_restore(self):
        self.hp = self.max_hp
        self.mp = self.max_mp
        self.status.clear()

    def to_dict(self):
        return {"id": self.id, "level": self.level, "xp": self.xp, "hp": self.hp, "mp": self.mp,
                "equip": dict(self.equip), "status": sorted(self.status),
                "spells": [dict(s) if isinstance(s, dict) else None for s in self.spells]}

    @classmethod
    def from_dict(cls, d):
        from . import spells as SP
        if not isinstance(d, dict):
            raise ValueError("character must be a dict")
        hid = d["id"]
        if not isinstance(hid, str) or hid not in db.HEROES:
            raise ValueError(f"unknown hero id: {hid!r}")
        lvl = d["level"]
        if isinstance(lvl, bool) or not isinstance(lvl, int) or not (1 <= lvl <= S.MAX_LEVEL):
            raise ValueError(f"invalid level: {lvl!r}")
        xp = d["xp"]
        if isinstance(xp, bool) or not isinstance(xp, int) or xp < 0:
            raise ValueError(f"invalid xp: {xp!r}")
        hp = d["hp"]
        mp = d["mp"]
        if isinstance(hp, bool) or not isinstance(hp, int) or hp < 0:
            raise ValueError(f"invalid hp: {hp!r}")
        if isinstance(mp, bool) or not isinstance(mp, int) or mp < 0:
            raise ValueError(f"invalid mp: {mp!r}")
        raw_eq = d["equip"]
        if not isinstance(raw_eq, dict):
            raise ValueError("equip must be a dict")
        c = cls(hid, lvl)
        c.xp = xp
        eq = {"weapon": None, "armor": None, "acc": None}
        for slot, item in raw_eq.items():
            if slot not in eq:
                raise ValueError(f"invalid equip slot: {slot!r}")
            if item is not None:
                if not isinstance(item, str) or item not in db.ITEMS:
                    raise ValueError(f"unknown equip item: {item!r}")
                if db.ITEMS[item]["type"] != slot or not c.can_equip(item):
                    raise ValueError(f"invalid equip {item!r} for slot {slot!r}")
            eq[slot] = item
        c.equip = eq
        raw_st = d.get("status", [])
        if not isinstance(raw_st, list) or not all(isinstance(s, str) for s in raw_st):
            raise ValueError("status must be a list of strings")
        c.status = set(raw_st)
        if "spells" in d and d["spells"] is not None:
            raw_sp = d["spells"]
            if not isinstance(raw_sp, list):
                raise ValueError("spells must be a list")
            slots = []
            for s in raw_sp[:4]:
                if s is None:
                    slots.append(None)
                else:
                    comp = SP.compile_spell(s)
                    if comp is None:
                        raise ValueError(f"invalid spell: {s!r}")
                    slots.append(SP.make(comp["els"], comp["shape"], comp["mods"]))
            while len(slots) < 4:
                slots.append(None)
            c.spells = slots
        c.hp = hp
        c.mp = mp
        c.clamp()
        return c


class GameState:
    def __init__(self):
        self.party = [Character("kael")]
        self.inventory = {"potion": 3, "antidote": 1, "old_map": 1, "rune_fire": 1, "rune_life": 1, "form_bolt": 1,
                          "form_nova": 1}
        self.gold = 80
        self.flags = set()
        self.counters = {}
        self.quests = {}
        self.map_id = "brinehollow"
        self.pos = (14, 13)
        self.facing = "down"
        self.play_time = 0.0
        self.steps = 0
        self.opened = set()
        self.battles_won = 0
        self.bestiary = set()
        self.guests = {}

    # inventory -----------------------------------------------------------
    def add_item(self, item, n=1):
        self.inventory[item] = self.inventory.get(item, 0) + n
        if self.inventory[item] <= 0:
            del self.inventory[item]

    def remove_item(self, item, n=1):
        self.add_item(item, -n)

    def has(self, item, n=1):
        return self.inventory.get(item, 0) >= n

    def count(self, item):
        return self.inventory.get(item, 0)

    def items_of(self, *types):
        return [(k, v) for k, v in sorted(self.inventory.items(), key=lambda kv: db.ITEMS[kv[0]]["name"])
                if db.ITEMS[k]["type"] in types]

    # party ---------------------------------------------------------------
    def member(self, hid):
        for m in self.party:
            if m.id == hid:
                return m
        return None

    def recruit(self, hid):
        if self.member(hid) or len(self.party) >= S.MAX_PARTY:
            return None
        avg = max(1, round(sum(m.level for m in self.party) / len(self.party)))
        c = Character(hid, max(db.HEROES[hid]["level"], avg))
        self.party.append(c)
        return c

    def alive_members(self):
        return [m for m in self.party if m.alive]

    def all_dead(self):
        return not self.alive_members()

    def restore_all(self):
        for m in self.party:
            m.full_restore()

    # flags / quests ------------------------------------------------------
    def shards(self):
        return sum(1 for i in range(1, 6) if self.has(f"shard_{i}"))

    def set_quest(self, qid, stage):
        self.quests[qid] = stage

    def quest_stage(self, qid):
        return self.quests.get(qid, -1)

    def check(self, cond):
        """Evaluate a condition string. Supports: flag, !flag, item:x, !item:x, shards>=n,
        quest:id>=n, quest:id==n, party:hid, gold>=n, and '&'-joined conjunctions."""
        if cond is None or cond == "":
            return True
        if "&" in cond:
            return all(self.check(c.strip()) for c in cond.split("&"))
        neg = cond.startswith("!")
        if neg:
            cond = cond[1:]
        res = self._check(cond)
        return not res if neg else res

    def _check(self, cond):
        if cond.startswith("item:"):
            return self.has(cond[5:])
        if cond.startswith("party:"):
            return self.member(cond[6:]) is not None
        if cond.startswith("shards>="):
            return self.shards() >= int(cond[8:])
        if cond.startswith("gold>="):
            return self.gold >= int(cond[6:])
        if cond.startswith("quest:"):
            body = cond[6:]
            for op in (">=", "==", "<"):
                if op in body:
                    qid, n = body.split(op)
                    st = self.quest_stage(qid)
                    n = int(n)
                    return st >= n if op == ">=" else st == n if op == "==" else st < n
            return self.quest_stage(body) >= 0
        return cond in self.flags

    # save/load -----------------------------------------------------------
    def to_dict(self):
        return {"version": S.VERSION, "save_version": SAVE_VERSION, "party": [m.to_dict() for m in self.party], "inventory": self.inventory,
                "gold": self.gold, "flags": sorted(self.flags), "counters": self.counters,
                "quests": self.quests, "map_id": self.map_id, "pos": list(self.pos), "facing": self.facing,
                "play_time": self.play_time, "steps": self.steps, "opened": sorted(self.opened),
                "battles_won": self.battles_won, "bestiary": sorted(self.bestiary),
                "guests": {k: dict(v) for k, v in self.guests.items()},
                "saved_at": time.strftime("%Y-%m-%d %H:%M")}

    @classmethod
    def from_dict(cls, d):
        g = cls()
        party = d["party"]
        if not isinstance(party, list) or not party:
            raise ValueError("party must be a non-empty list")
        g.party = [Character.from_dict(m) for m in party]
        if not isinstance(d["inventory"], dict):
            raise ValueError("inventory must be a dict")
        g.inventory = {k: v for k, v in d["inventory"].items() if k in db.ITEMS}
        g.gold = d["gold"]
        g.flags = set(d["flags"])
        g.counters = d.get("counters", {})
        g.quests = d.get("quests", {})
        g.map_id, g.pos = _validate_map_and_pos(d["map_id"], d["pos"])
        g.facing = d.get("facing", "down")
        g.play_time = d.get("play_time", 0.0)
        g.steps = d.get("steps", 0)
        g.opened = set(d.get("opened", []))
        g.battles_won = d.get("battles_won", 0)
        g.bestiary = {e for e in d.get("bestiary", []) if e in db.ENEMIES}
        g.guests = _validate_guests(d.get("guests", {}))
        return g


def _validate_guests(raw_guests):
    if not isinstance(raw_guests, dict):
        raise ValueError("guests must be a dict")
    guests = {}
    for name, gd in raw_guests.items():
        if not isinstance(name, str) or name.strip() != name or not (1 <= len(name) <= 12) or "\x00" in name:
            raise ValueError(f"invalid guest key: {name!r}")
        if not isinstance(gd, dict):
            raise ValueError(f"invalid guest entry: {name!r}")
        guests[name] = Character.from_dict(gd).to_dict()
    return guests


SAVE_VERSION = 2
V1_MAP_REMAP = {"overworld": ("brinehollow", (15, 10))}


def _validate_pos_shape(pos):
    """Validate that pos is a 2-element sequence of non-bool integers and return (x, y)."""
    if not isinstance(pos, (list, tuple)) or len(pos) != 2:
        raise ValueError(f"invalid pos: {pos!r}")
    x, y = pos
    if isinstance(x, bool) or isinstance(y, bool) or not isinstance(x, int) or not isinstance(y, int):
        raise ValueError(f"invalid pos coordinates: {pos!r}")
    return (x, y)


def _validate_map_and_pos(mid, pos):
    """Validate map_id against world_data.BUILDERS and pos within the map grid bounds."""
    from . import world_data
    if not isinstance(mid, str) or mid not in world_data.BUILDERS:
        raise ValueError(f"unknown map_id: {mid!r}")
    x, y = _validate_pos_shape(pos)
    grid = world_data.get_map(mid)["grid"]
    if not (0 <= y < len(grid) and 0 <= x < len(grid[0])):
        raise ValueError(f"pos out of bounds for {mid}: {pos!r}")
    return mid, (x, y)


class SaveError(Exception):
    """A save slot could not be written or read."""


class CorruptSaveError(SaveError):
    """A save slot exists but is truncated, not valid JSON, or structurally unusable."""


def slot_path(slot):
    return os.path.join(S.save_dir(), f"slot{slot}.json")


def _remove_quiet(path):
    try:
        os.remove(path)
    except OSError:
        pass


def _write_json_atomic(path, data):
    """Write JSON to path.tmp, flush+fsync, then os.replace. On any failure the tmp is removed and
    the existing file at `path` is left untouched."""
    tmp = path + ".tmp"
    try:
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=1)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
    except BaseException as exc:
        _remove_quiet(tmp)
        if isinstance(exc, Exception):
            raise SaveError(f"could not write save {path}: {exc}") from exc
        raise


def save_game(state, slot):
    path = slot_path(slot)
    try:
        data = state.to_dict()
    except Exception as exc:
        raise SaveError(f"could not serialise state for save {path}: {exc}") from exc
    _write_json_atomic(path, data)


def is_v1_save(d):
    """v1 saves predate "save_version" and per-character "spells"."""
    if d.get("save_version") is not None:
        return False
    party = d.get("party")
    if not isinstance(party, list):
        return False
    return any(isinstance(m, dict) and "spells" not in m for m in party)


def migrate_v1_to_v2(d):
    """Return a v2-shaped copy of a v1 save dict (the input is not modified)."""
    from .spells import DEFAULT_SPELLS
    out = json.loads(json.dumps(d))
    for m in out["party"]:
        cls = db.HEROES[m["id"]]["cls"]
        m["spells"] = [dict(s) if s else None for s in DEFAULT_SPELLS[cls]]
    inv = out["inventory"]
    for item in ("rune_fire", "rune_life", "form_bolt", "form_nova"):
        inv.setdefault(item, 1)
    mid = out.get("map_id")
    if isinstance(mid, str) and mid in V1_MAP_REMAP:
        _validate_pos_shape(out["pos"])
        new_mid, new_pos = V1_MAP_REMAP[mid]
        out["map_id"] = new_mid
        out["pos"] = list(new_pos)
    out["save_version"] = SAVE_VERSION
    return out


def _backup_v1(path):
    """Copy the original v1 file to <path>.v1.bak (byte-identical, never overwritten)."""
    bak = path + ".v1.bak"
    if os.path.exists(bak):
        return bak
    tmp = bak + ".tmp"
    try:
        shutil.copyfile(path, tmp)
        os.replace(tmp, bak)
    except BaseException:
        _remove_quiet(tmp)
        raise
    return bak


def load_game(slot):
    """Load a slot, migrating v1 saves in place (after backing them up). Raises SaveError /
    CorruptSaveError (message names the slot file) instead of raw JSON/Key errors."""
    path = slot_path(slot)
    try:
        with open(path, "rb") as f:
            raw = f.read()
    except OSError as exc:
        raise SaveError(f"cannot read save {path}: {exc}") from exc
    try:
        d = json.loads(raw.decode("utf-8"))
        if not isinstance(d, dict):
            raise ValueError("top level is not an object")
        migrated = None
        if is_v1_save(d):
            migrated = migrate_v1_to_v2(d)
            d = migrated
        state = GameState.from_dict(d)
    except (ValueError, KeyError, IndexError, TypeError, AttributeError) as exc:
        raise CorruptSaveError(f"corrupt or unreadable save {path}: {type(exc).__name__}: {exc}") from exc
    if migrated is not None:
        try:
            _backup_v1(path)
        except OSError:
            return state
        try:
            _write_json_atomic(path, migrated)
        except SaveError:
            pass
    return state


def slot_summary(slot):
    """Return a short dict describing a save slot, or None if empty/corrupt."""
    path = slot_path(slot)
    if not os.path.exists(path):
        return None
    try:
        with open(path, encoding="utf-8") as f:
            d = json.load(f)
        if not isinstance(d, dict):
            return None
        party = d["party"]
        if not isinstance(party, list) or not party:
            return None
        lead = party[0]
        level = lead["level"]
        if isinstance(level, bool) or not isinstance(level, int):
            return None
        inv = d["inventory"]
        if not isinstance(inv, dict):
            return None
        mid = d["map_id"]
        pos = d["pos"]
        if is_v1_save(d) and isinstance(mid, str) and mid in V1_MAP_REMAP:
            _validate_pos_shape(pos)
            mid, pos = V1_MAP_REMAP[mid]
        mid, _ = _validate_map_and_pos(mid, pos)
        play_time = d.get("play_time", 0)
        if isinstance(play_time, bool) or not isinstance(play_time, (int, float)) or not math.isfinite(play_time):
            return None
        saved_at = d.get("saved_at", "")
        if not isinstance(saved_at, str):
            return None
        _validate_guests(d.get("guests", {}))
        return {"level": level, "map_id": mid, "time": play_time,
                "saved_at": saved_at, "shards": sum(1 for i in range(1, 6)
                                                    if inv.get(f"shard_{i}"))}
    except (OSError, ValueError, KeyError, IndexError, TypeError, AttributeError):
        return None


def fmt_time(seconds):
    s = int(seconds)
    return f"{s // 3600}:{(s // 60) % 60:02d}:{s % 60:02d}"
