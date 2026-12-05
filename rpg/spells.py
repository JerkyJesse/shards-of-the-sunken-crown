"""Rune-based spell crafting: element(s) + shape + modifiers -> a compiled spell."""

ELEMENTS = {
    "fire": {"name": "Fire", "color": (255, 140, 40), "effects": {"burn": 3.0}},
    "ice": {"name": "Ice", "color": (150, 220, 255), "effects": {"slow": 2.0}},
    "bolt": {"name": "Lightning", "color": (255, 240, 90), "effects": {"stun": 0.35}, "speed": 1.4},
    "water": {"name": "Water", "color": (70, 150, 255), "effects": {"knock": 1.6}},
    "earth": {"name": "Earth", "color": (180, 130, 70), "effects": {"knock": 1.2}, "power": 1.15, "speed": 0.8},
    "holy": {"name": "Holy", "color": (255, 255, 210), "effects": {}, "power": 1.1},
    "dark": {"name": "Dark", "color": (170, 80, 220), "effects": {"poison": 4.0, "drain": 0.2}},
    "life": {"name": "Life", "color": (130, 255, 150), "effects": {"heal": 1.0}},
}

HYBRIDS = {
    frozenset(("fire", "water")): ("Steam", {"slow": 2.0, "burn": 2.0}, 1.0),
    frozenset(("fire", "earth")): ("Magma", {"burn": 3.0, "linger": 1.0}, 1.0),
    frozenset(("ice", "water")): ("Frost", {"stun": 1.0, "slow": 3.0}, 1.0),
    frozenset(("bolt", "water")): ("Storm", {"chain": 2.0, "stun": 0.3}, 1.0),
    frozenset(("holy", "dark")): ("Twilight", {"pierce": 3.0}, 1.25),
    frozenset(("fire", "bolt")): ("Plasma", {"burn": 2.0}, 1.3),
    frozenset(("fire", "ice")): ("Shatter", {"stun": 0.6}, 1.15),
    frozenset(("earth", "ice")): ("Glacier", {"knock": 2.5, "slow": 2.5}, 1.0),
    frozenset(("dark", "fire")): ("Hellfire", {"burn": 3.0, "poison": 3.0}, 1.0),
    frozenset(("holy", "life")): ("Radiance", {"heal": 1.0}, 1.0),
    frozenset(("life", "water")): ("Renewal", {"heal": 1.0, "regen": 4.0}, 1.0),
    frozenset(("bolt", "earth")): ("Quake", {"stun": 0.5, "knock": 2.0}, 1.0),
}

SHAPES = {
    "bolt": {"name": "Bolt", "cost": 4, "power": 1.0, "cd": 0.45, "speed": 230, "radius": 4, "life": 0.9,
             "desc": "Fast projectile."},
    "orb": {"name": "Orb", "cost": 7, "power": 1.4, "cd": 0.9, "speed": 120, "radius": 7, "life": 1.6, "explode": 30,
            "desc": "Slow orb that bursts on impact."},
    "nova": {"name": "Nova", "cost": 8, "power": 1.2, "cd": 1.2, "radius": 50, "desc": "Ring around the caster."},
    "beam": {"name": "Beam", "cost": 9, "power": 1.35, "cd": 1.0, "length": 170, "desc": "Instant piercing line."},
    "wall": {"name": "Wall", "cost": 10, "power": 0.45, "cd": 2.0, "radius": 24, "life": 4.0, "tick": 0.5,
             "desc": "Field that pulses for 4 seconds."},
}

MODS = {
    "split": {"name": "Split", "adj": "Scatter", "cost": 1.5, "desc": "Three projectiles (bolt/orb)."},
    "homing": {"name": "Homing", "adj": "Seeking", "cost": 2, "desc": "Projectiles steer to foes."},
    "pierce": {"name": "Pierce", "adj": "Piercing", "cost": 2, "desc": "Passes through 3 targets."},
    "chain": {"name": "Chain", "adj": "Chain", "cost": 3, "desc": "Hits jump to 2 nearby foes."},
    "big": {"name": "Big", "adj": "Grand", "cost": 1.4, "desc": "Bigger and 30% stronger."},
    "quick": {"name": "Quick", "adj": "Swift", "cost": 1, "desc": "40% shorter cooldown."},
    "linger": {"name": "Linger", "adj": "Lingering", "cost": 3, "desc": "Leaves a damaging pool."},
}

RUNE_ITEMS = {}
for _k, _v in ELEMENTS.items():
    RUNE_ITEMS[f"rune_{_k}"] = ("element", _k, f"{_v['name']} Rune", f"Unlocks the {_v['name']} element.")
for _k, _v in SHAPES.items():
    RUNE_ITEMS[f"form_{_k}"] = ("shape", _k, f"{_v['name']} Form", f"Unlocks the {_v['name']} shape.")
for _k, _v in MODS.items():
    RUNE_ITEMS[f"mod_{_k}"] = ("mod", _k, f"{_v['name']} Glyph", f"Unlocks the {_v['name']} modifier.")

ALL_RUNES = list(RUNE_ITEMS)
STARTER_RUNES = ["rune_fire", "rune_life", "form_bolt", "form_nova"]


def unlocked(has_item):
    """Return dict kind -> list of keys the holder can use."""
    out = {"element": [], "shape": [], "mod": []}
    for item, (kind, key, _n, _d) in RUNE_ITEMS.items():
        if has_item(item):
            out[kind].append(key)
    return out


def make(els, shape, mods=()):
    return {"els": list(els), "shape": shape, "mods": list(mods)}


DEFAULT_SPELLS = {
    "warrior": [make(["fire"], "bolt"), None, None, None],
    "mage": [make(["fire"], "bolt"), make(["fire"], "nova"), None, None],
    "cleric": [make(["life"], "nova"), make(["life"], "bolt"), None, None],
}


def compile_spell(d):
    """Turn a spell definition into concrete numbers. Returns None for an invalid definition."""
    if not isinstance(d, dict):
        return None
    shape = d.get("shape")
    if not isinstance(shape, str) or shape not in SHAPES:
        return None
    raw_els = d.get("els")
    if not isinstance(raw_els, (list, tuple)) or not raw_els:
        return None
    if not all(isinstance(e, str) for e in raw_els):
        return None
    raw_mods = d.get("mods", [])
    if not isinstance(raw_mods, (list, tuple)):
        return None
    if not all(isinstance(m, str) for m in raw_mods):
        return None
    els = [e for e in raw_els if e in ELEMENTS][:2]
    if not els:
        return None
    mods = [m for m in raw_mods if m in MODS][:2]
    sh = dict(SHAPES[shape])
    effects = {}
    power = sh["power"]
    speed_mult = 1.0
    for e in els:
        for k, v in ELEMENTS[e]["effects"].items():
            effects[k] = max(effects.get(k, 0), v)
        power *= ELEMENTS[e].get("power", 1.0)
        speed_mult *= ELEMENTS[e].get("speed", 1.0)
    cost = sh["cost"]
    if len(els) == 2:
        cost += 3
        power *= 1.1
        hyb = HYBRIDS.get(frozenset(els))
        if hyb:
            ename, extra, pmult = hyb
            for k, v in extra.items():
                effects[k] = max(effects.get(k, 0), v)
            power *= pmult
        else:
            ename = f"{ELEMENTS[els[0]]['name']}-{ELEMENTS[els[1]]['name']}"
    else:
        ename = ELEMENTS[els[0]]["name"]
    out = {"els": els, "shape": d["shape"], "mods": mods, "count": 1, "homing": 0.0, "pierce": 0, "chain": 0,
           "linger": False, "cd": sh["cd"], "radius": sh.get("radius", 0), "speed": sh.get("speed", 0) * speed_mult,
           "life": sh.get("life", 0), "explode": sh.get("explode", 0), "length": sh.get("length", 0),
           "tick": sh.get("tick", 0)}
    for m in mods:
        mc = MODS[m]["cost"]
        if m == "big":
            cost *= mc
            power *= 1.3
            out["radius"] *= 1.6
            out["explode"] *= 1.5
            out["length"] *= 1.25
        elif m == "split":
            cost *= mc
            if d["shape"] in ("bolt", "orb"):
                out["count"] = 3
                power *= 0.75
        else:
            cost += mc
            if m == "homing":
                out["homing"] = 6.0
            elif m == "pierce":
                out["pierce"] = 3
            elif m == "chain":
                out["chain"] = 2
            elif m == "quick":
                out["cd"] *= 0.6
            elif m == "linger":
                out["linger"] = True
                if d["shape"] == "wall":
                    out["life"] *= 1.6
    if effects.pop("linger", 0):
        out["linger"] = True
    if effects.get("pierce"):
        out["pierce"] = max(out["pierce"], int(effects.pop("pierce")))
    if effects.get("chain"):
        out["chain"] = max(out["chain"], int(effects.pop("chain")))
    out["heal"] = "heal" in effects
    out["harm"] = any(e != "life" for e in els)
    out["effects"] = effects
    out["power"] = round(power, 2)
    out["cost"] = int(round(cost))
    out["cd"] = round(out["cd"], 2)
    adjs = " ".join(MODS[m]["adj"] for m in mods)
    out["name"] = " ".join(p for p in (adjs, ename, sh["name"]) if p)
    out["color"] = ELEMENTS[els[0]]["color"] if len(els) == 1 else tuple(
        (a + b) // 2 for a, b in zip(ELEMENTS[els[0]]["color"], ELEMENTS[els[1]]["color"]))
    return out


def describe(c):
    """Short human-readable effect list for the crafting preview."""
    if not c:
        return "Empty slot."
    parts = []
    if c["harm"]:
        parts.append(f"Power {c['power']:.2f}")
    if c["heal"]:
        parts.append("Heals allies")
    names = {"burn": "Burns", "slow": "Slows", "stun": "Stuns", "poison": "Poisons", "knock": "Knockback",
             "drain": "Drains life", "regen": "Regen"}
    parts += [names[k] for k in c["effects"] if k in names]
    if c["count"] > 1:
        parts.append("x3 shots")
    if c["homing"]:
        parts.append("Homing")
    if c["pierce"]:
        parts.append(f"Pierce {c['pierce']}")
    if c["chain"]:
        parts.append(f"Chain {c['chain']}")
    if c["linger"]:
        parts.append("Lingers")
    return ", ".join(parts)
