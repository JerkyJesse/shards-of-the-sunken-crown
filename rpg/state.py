"""Persistent game state: party, inventory, flags, quests, save/load."""
import json
import os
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

    def skills(self):
        table = db.CLASSES[self.cls]["skills"]
        return [sid for lvl, sid in sorted(table.items()) if lvl <= self.level]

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
        """Add XP, return list of (new_level, learned_skill_ids)."""
        if not self.alive:
            return []
        self.xp += amount
        ups = []
        while self.level < S.MAX_LEVEL and self.xp >= db.xp_for_level(self.level + 1):
            old_hp, old_mp = self.max_hp, self.max_mp
            self.level += 1
            learned = [sid for lvl, sid in db.CLASSES[self.cls]["skills"].items() if lvl == self.level]
            self.hp += self.max_hp - old_hp
            self.mp += self.max_mp - old_mp
            ups.append((self.level, learned))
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
                "equip": self.equip, "status": sorted(self.status), "spells": self.spells}

    @classmethod
    def from_dict(cls, d):
        c = cls(d["id"], d["level"])
        c.xp = d["xp"]
        c.equip = dict(d["equip"])
        c.status = set(d.get("status", []))
        if d.get("spells"):
            c.spells = (list(d["spells"]) + [None] * 4)[:4]
        c.hp = d["hp"]
        c.mp = d["mp"]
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
        return {"version": S.VERSION, "party": [m.to_dict() for m in self.party], "inventory": self.inventory,
                "gold": self.gold, "flags": sorted(self.flags), "counters": self.counters,
                "quests": self.quests, "map_id": self.map_id, "pos": list(self.pos), "facing": self.facing,
                "play_time": self.play_time, "steps": self.steps, "opened": sorted(self.opened),
                "battles_won": self.battles_won, "bestiary": sorted(self.bestiary),
                "saved_at": time.strftime("%Y-%m-%d %H:%M")}

    @classmethod
    def from_dict(cls, d):
        g = cls()
        g.party = [Character.from_dict(m) for m in d["party"]]
        g.inventory = {k: v for k, v in d["inventory"].items() if k in db.ITEMS}
        g.gold = d["gold"]
        g.flags = set(d["flags"])
        g.counters = d.get("counters", {})
        g.quests = d.get("quests", {})
        g.map_id = d["map_id"]
        g.pos = tuple(d["pos"])
        g.facing = d.get("facing", "down")
        g.play_time = d.get("play_time", 0.0)
        g.steps = d.get("steps", 0)
        g.opened = set(d.get("opened", []))
        g.battles_won = d.get("battles_won", 0)
        g.bestiary = {e for e in d.get("bestiary", []) if e in db.ENEMIES}
        return g


def slot_path(slot):
    return os.path.join(S.save_dir(), f"slot{slot}.json")


def save_game(state, slot):
    path = slot_path(slot)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(state.to_dict(), f, indent=1)
    os.replace(tmp, path)


def load_game(slot):
    with open(slot_path(slot), encoding="utf-8") as f:
        return GameState.from_dict(json.load(f))


def slot_summary(slot):
    """Return a short dict describing a save slot, or None if empty/corrupt."""
    path = slot_path(slot)
    if not os.path.exists(path):
        return None
    try:
        with open(path, encoding="utf-8") as f:
            d = json.load(f)
        lead = d["party"][0]
        return {"level": lead["level"], "map_id": d["map_id"], "time": d.get("play_time", 0),
                "saved_at": d.get("saved_at", ""), "shards": sum(1 for i in range(1, 6)
                                                                  if d["inventory"].get(f"shard_{i}"))}
    except (OSError, ValueError, KeyError, IndexError):
        return None


def fmt_time(seconds):
    s = int(seconds)
    return f"{s // 3600}:{(s // 60) % 60:02d}:{s % 60:02d}"
