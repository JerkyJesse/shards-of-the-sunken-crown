"""README honesty guard: every key the README's Controls table promises must be
(a) referenced by rpg/ code (AST scan for pygame.K_*), and
(b) actually driven here: each (action, key) pair is injected into a real headless scene and the
    documented effect is asserted. An action label with no driver here, or a key the game ignores
    for that action, is a failure - so the README cannot promise a control nothing exercises.

Also checks requirements.txt / README version statements, the Tests section's file list and the
Build section against the real repo files.
"""
import ast
import os
import re

import pytest

from helpers import game, step, key, FORCED, ROOT
import pygame

from rpg import ui
from rpg.scenes import play as play_mod
from rpg.state import GameState, Character

README = os.path.join(ROOT, "README.md")


def read_readme():
    with open(README, encoding="utf-8") as f:
        return f.read()


def section(text, title):
    m = re.search(r"^## " + re.escape(title) + r"[^\n]*\n(.*?)(?=^## |\Z)", text, re.S | re.M)
    assert m, f"README has no '## {title}' section"
    return m.group(1)


def parse_controls(text):
    """Return [(action, key_token), ...] from the table in the Controls section."""
    rows = []
    for line in section(text, "Controls").splitlines():
        line = line.strip()
        if not line.startswith("|"):
            continue
        cells = [c.strip() for c in line.strip("|").split("|")]
        if len(cells) < 2 or cells[0] in ("Action", "") or set(cells[0]) <= set("-: "):
            continue
        for tok in cells[1].split(","):
            tok = tok.strip().strip("`")
            if tok:
                rows.append((cells[0], tok))
    return rows


NAMED = {
    "Arrow keys": ["K_UP", "K_DOWN", "K_LEFT", "K_RIGHT"],
    "WASD": ["K_w", "K_a", "K_s", "K_d"],
    "Space": ["K_SPACE"], "Enter": ["K_RETURN"], "Esc": ["K_ESCAPE"], "Backspace": ["K_BACKSPACE"],
    "Tab": ["K_TAB"], "Shift": ["K_LSHIFT", "K_RSHIFT"],
}


def resolve(token):
    if token in NAMED:
        names = NAMED[token]
    elif re.fullmatch(r"[A-Za-z0-9]", token):
        names = ["K_" + token.lower()]
    elif re.fullmatch(r"F\d{1,2}", token):
        names = ["K_" + token]
    else:
        raise KeyError(f"unknown key name {token!r}")
    return [(n, getattr(pygame, n)) for n in names]


def rpg_key_names():
    """Every pygame.K_* attribute referenced anywhere under rpg/ (AST, so comments don't count)."""
    names = set()
    for dirpath, _dirs, files in os.walk(os.path.join(ROOT, "rpg")):
        for fn in files:
            if fn.endswith(".py"):
                with open(os.path.join(dirpath, fn), encoding="utf-8") as f:
                    for node in ast.walk(ast.parse(f.read())):
                        if isinstance(node, ast.Attribute) and node.attr.startswith("K_"):
                            names.add(node.attr)
    return names


class Pressed:
    """Stand-in for pygame.key.get_pressed() so held-key movement can be driven headless."""

    def __init__(self, down):
        self.down = set(down)

    def __getitem__(self, k):
        return k in self.down


def make_state(party=("lyra", "kael"), mid="thornwood", pos=(19, 30), level=8):
    st = GameState()
    st.party = [Character(h, level) for h in party]
    st.map_id, st.pos = mid, pos
    return st


def fresh_play(g, mode="campaign", mid="thornwood", pos=(19, 30)):
    """A new PlayScene as the only scene; returns (scene, local hero)."""
    FORCED["dir"] = None
    if mode == "campaign":
        g.state = make_state(mid=mid, pos=pos)
        g.state.add_item("potion", 3)
        g.state.add_item("ether", 3)
        g.reset(play_mod.PlayScene(g))
    else:
        st = GameState()
        st.party = [Character("lyra", 20)]
        g.state = st
        g.reset(play_mod.PlayScene(g, mode="arena", bots=0))
    step(g, 12)
    p = g.scene
    assert p is g.stack[-1] and isinstance(p, play_mod.PlayScene), g.scene
    return p, p.sim.player(0)


def settle(g, n=25):
    step(g, n)


def reset_to_play(g, p):
    while g.scene is not p:
        g.pop()


DIRS = {"K_UP": (0, -1), "K_w": (0, -1), "K_DOWN": (0, 1), "K_s": (0, 1),
        "K_LEFT": (-1, 0), "K_a": (-1, 0), "K_RIGHT": (1, 0), "K_d": (1, 0)}


def drv_move(g, name, k, monkeypatch):
    p, me = fresh_play(g)
    monkeypatch.setattr(pygame.key, "get_pressed", lambda: Pressed({k}))
    step(g, 2)
    inp = p.sim.inputs[0]
    assert (inp.mx, inp.my) == DIRS[name], (name, inp.mx, inp.my)


def drv_attack(g, name, k, monkeypatch):
    p, me = fresh_play(g)
    assert me.atk_cd <= 0
    step(g, 1, [key(k)])
    assert me.atk_cd > 0.2, f"{name}: no melee swing started"


def drv_cast_selected(g, name, k, monkeypatch):
    p, me = fresh_play(g)
    assert p.game.state.party[0].spells[0], "lead hero has no spell in slot 1"
    mp0 = me.mp
    step(g, 1, [key(k)])
    assert me.mp < mp0, f"{name}: selected spell was not cast (mp {mp0} -> {me.mp})"


def drv_slot(g, name, k, monkeypatch):
    p, me = fresh_play(g)
    want = int(name[2:]) - 1
    step(g, 1, [key(k)])
    assert me.sel == want, (name, me.sel)


def drv_cycle(g, name, k, monkeypatch):
    p, me = fresh_play(g)
    assert me.sel == 0
    step(g, 1, [key(k)])
    assert me.sel == 1, me.sel
    for _ in range(3):
        step(g, 1, [key(k)])
    assert me.sel == 0, "Tab did not wrap after 4 presses"


def drv_dash(g, name, k, monkeypatch):
    p, me = fresh_play(g)
    assert me.hurt_t <= 0.2 and me.dash_cd <= 0
    FORCED["dir"] = (1, 0)
    try:
        step(g, 1, [key(k)])
        assert me.dash_cd == pytest.approx(0.7, abs=0.04), f"{name}: dash cooldown is not the documented 0.7 s"
        assert me.hurt_t > 0.2, "dash set no damage-immunity window"
        foe = p.sim.enemies()[0]
        hp0 = me.hp
        assert p.sim.damage(foe, me, 1.0, "phys") == 0 and me.hp == hp0, "hit landed during the dash window"
        step(g, 3)
        assert me.hurt_t <= 0.2
        assert p.sim.damage(foe, me, 1.0, "phys") > 0, "damage immunity outlasted the documented brief window"
    finally:
        FORCED["dir"] = None


def drv_potion(g, name, k, monkeypatch):
    p, me = fresh_play(g)
    st = g.state
    me.hp = me.max_hp // 2
    hp0, n0 = me.hp, st.count("potion")
    step(g, 1, [key(k)])
    assert me.hp > hp0 and st.count("potion") == n0 - 1, (name, me.hp, hp0, st.count("potion"))


def drv_ether(g, name, k, monkeypatch):
    p, me = fresh_play(g)
    st = g.state
    me.mp = 0
    n0 = st.count("ether")
    step(g, 1, [key(k)])
    assert me.mp > 5 and st.count("ether") == n0 - 1, (name, me.mp, st.count("ether"))


def drv_map(g, name, k, monkeypatch):
    p, me = fresh_play(g)
    assert not p.show_map
    step(g, 1, [key(k)])
    assert p.show_map, f"{name}: region map did not open"
    step(g, 1, [key(k)])
    assert not p.show_map, f"{name}: region map did not close"


def drv_pause(g, name, k, monkeypatch):
    from rpg.scenes.menu import MenuScene
    p, me = fresh_play(g)
    step(g, 1, [key(k)])
    assert isinstance(g.scene, MenuScene), f"{name}: pause menu did not open ({g.scene})"
    g.pop()


def _menu(columns=1):
    return ui.Menu(["a", "b", "c", "d"], (0, 0, 200, 100), columns=columns)


def drv_menu_move(g, name, k, monkeypatch):
    dx, dy = DIRS[name]
    m = _menu(columns=2 if dx else 1)
    m.index = 1
    r = m.handle(key(k), None)
    assert r and r[0] == "move" and m.index == 1 + (dx if dx else dy), (name, r, m.index)


def drv_menu_confirm(g, name, k, monkeypatch):
    m = _menu()
    assert m.handle(key(k), None) == ("select", 0), name


def drv_menu_cancel(g, name, k, monkeypatch):
    m = _menu()
    assert m.handle(key(k), None) == ("cancel", None), name


def drv_fullscreen(g, name, k, monkeypatch):
    calls = []
    monkeypatch.setattr(pygame.display, "toggle_fullscreen", lambda: calls.append(1))
    monkeypatch.setattr(g, "headless", False)
    step(g, 1, [key(k)])
    assert calls == [1], f"{name}: F11 did not toggle fullscreen"


DRIVERS = {
    "Move": drv_move,
    "Attack": drv_attack,
    "Cast selected spell": drv_cast_selected,
    "Cast spell slot": drv_slot,
    "Cycle spell slot": drv_cycle,
    "Dash": drv_dash,
    "Drink potion": drv_potion,
    "Drink ether": drv_ether,
    "Region map": drv_map,
    "Pause menu": drv_pause,
    "Menus: move cursor": drv_menu_move,
    "Menus: confirm": drv_menu_confirm,
    "Menus: cancel / back": drv_menu_cancel,
    "Fullscreen": drv_fullscreen,
}


def check_controls(text, g, monkeypatch, run_drivers=True):
    """Return a list of problems with the README Controls table (empty == honest)."""
    problems = []
    bound = rpg_key_names()
    seen = set()
    for action, token in parse_controls(text):
        try:
            consts = resolve(token)
        except KeyError as e:
            problems.append(f"{action}: {e}")
            continue
        driver = DRIVERS.get(action)
        if driver is None:
            problems.append(f"{action}: no test exercises this README action")
            continue
        for name, k in consts:
            if (action, name) in seen:
                continue
            seen.add((action, name))
            if name not in bound:
                problems.append(f"{action}: {token} ({name}) is not bound anywhere in rpg/")
                continue
            if not run_drivers:
                continue
            try:
                driver(g, name, k, monkeypatch)
            except Exception as e:  # noqa: BLE001
                problems.append(f"{action}: {token} ({name}) does not do what README says: "
                                f"{type(e).__name__}: {e}")
    return problems


@pytest.fixture()
def g():
    gm = game()
    gm.fade, gm.fade_dir, gm.fade_cb = 0.0, 0, None
    yield gm
    FORCED["dir"] = None
    gm.fade, gm.fade_dir, gm.fade_cb = 0.0, 0, None
    gm.stack = []


def test_readme_controls_are_bound_and_exercised(g, monkeypatch):
    text = read_readme()
    rows = parse_controls(text)
    assert len(rows) >= 25, f"Controls table parsed to only {len(rows)} keys"
    problems = check_controls(text, g, monkeypatch)
    assert not problems, "\n".join(problems)


def test_every_driver_is_used_by_readme():
    """No dead drivers: each documented action in this file must appear in the README table."""
    used = {a for a, _ in parse_controls(read_readme())}
    assert set(DRIVERS) == used, (set(DRIVERS) ^ used)


@pytest.mark.parametrize("extra, needle", [
    ("| Jump | P |", "no test exercises"),
    ("| Fullscreen | F12 |", "F12 (K_F12) is not bound anywhere in rpg/"),
    ("| Dash | Hyper |", "unknown key name"),
    ("| Attack | P |", "P (K_p) is not bound anywhere in rpg/"),
])
def test_guard_flags_false_promises(g, monkeypatch, extra, needle):
    text = read_readme().replace("| Move |", extra + "\n| Move |", 1)
    problems = check_controls(text, g, monkeypatch, run_drivers=False)
    assert any(needle in p for p in problems), problems


def test_guard_flags_bound_key_that_does_nothing(g, monkeypatch):
    """K_j is bound (Attack) but not a potion key: driver must catch the lie."""
    text = read_readme().replace("| Drink potion | Q |", "| Drink potion | Q, J |", 1)
    problems = check_controls(text, g, monkeypatch)
    assert any("Drink potion: J (K_j) does not do what README says" in p for p in problems), problems


def test_client_scene_uses_the_same_keys(g):
    """README: 'the same keys work as a co-op / PvP client'."""
    from rpg.scenes.netplay import ClientScene, ClientMenu

    class Conn:
        def send(self, *_a):
            pass

        def recv_all(self):
            return []

        def close(self):
            pass

    c = ClientScene(g, Conn(), "Tester")
    g.stack = [c]
    c.snap = {"map": "home"}
    for k in (pygame.K_z, pygame.K_j, pygame.K_SPACE, pygame.K_RETURN):
        c.inp["atk"] = False
        c.handle_event(key(k))
        assert c.inp["atk"], k
    for k in (pygame.K_x, pygame.K_k):
        c.inp["cast"] = None
        c.inp["sel"] = 2
        c.handle_event(key(k))
        assert c.inp["cast"] == 2, k
    for i, k in enumerate((pygame.K_1, pygame.K_2, pygame.K_3, pygame.K_4)):
        c.handle_event(key(k))
        assert c.inp["sel"] == i == c.inp["cast"]
    c.inp["sel"] = 0
    c.handle_event(key(pygame.K_TAB))
    assert c.inp["sel"] == 1
    for k in (pygame.K_LSHIFT, pygame.K_RSHIFT):
        c.inp["dash"] = False
        c.handle_event(key(k))
        assert c.inp["dash"], k
    c.handle_event(key(pygame.K_q))
    c.handle_event(key(pygame.K_e))
    assert c.inp["pot"] and c.inp["eth"]
    c.handle_event(key(pygame.K_m))
    assert c.show_map
    c.handle_event(key(pygame.K_m))
    assert not c.show_map
    for k in (pygame.K_c, pygame.K_ESCAPE):
        c.handle_event(key(k))
        assert isinstance(g.scene, ClientMenu), k
        g.pop()


def test_arena_pause_key_opens_spellbook_and_potions_are_off(g):
    """README: 'in the PvP arena C / Esc opens the spellbook; potions and ether are disabled'."""
    from rpg.scenes.spellcraft import SpellcraftScene
    for k in (pygame.K_c, pygame.K_ESCAPE):
        p, me = fresh_play(g, "arena")
        step(g, 1, [key(k)])
        assert isinstance(g.scene, SpellcraftScene), (k, g.scene)
    p, me = fresh_play(g, "arena")
    g.state.add_item("potion", 2)
    n0 = g.state.count("potion")
    assert n0 >= 2
    me.hp = me.max_hp // 2
    hp0 = me.hp
    step(g, 1, [key(pygame.K_q)])
    assert g.state.count("potion") == n0 and me.hp <= hp0 + 1
    g.state.add_item("ether", 2)
    e0 = g.state.count("ether")
    assert e0 >= 2
    me.mp = 0
    step(g, 1, [key(pygame.K_e)])
    assert g.state.count("ether") == e0 and me.mp <= 1


def test_readme_keys_are_in_the_fuzz_key_set():
    """tests/test_fuzz.py (Yui) drives every key in FUZZ_KEYS across every scene."""
    test_fuzz = pytest.importorskip("test_fuzz", reason="tests/test_fuzz.py not landed yet")
    missing = [(a, t) for a, t in parse_controls(read_readme())
               for _n, k in resolve(t) if k not in test_fuzz.FUZZ_KEYS]
    assert not missing, f"README keys the fuzz never presses: {missing}"


def _first_visible(mid, typ):
    from rpg.world_data import get_map
    for e in get_map(mid)["entities"]:
        if e["type"] == typ and not e.get("show"):
            return e
    raise AssertionError(f"no always-visible {typ} on {mid}")


@pytest.mark.parametrize("typ, mid", [("npc", "home"), ("chest", "home"), ("sign", "brinehollow"),
                                      ("door", "brinehollow"), ("save", "brinehollow")])
@pytest.mark.parametrize("k", [pygame.K_z, pygame.K_j, pygame.K_SPACE, pygame.K_RETURN])
def test_attack_keys_interact_with_what_readme_lists(g, monkeypatch, typ, mid, k):
    """README: facing an NPC, chest, sign, door or save crystal, the Attack key uses it (no swing)."""
    ent = _first_visible(mid, typ)
    p, me = fresh_play(g, mid=mid, pos=(ent["x"], ent["y"] + 2))
    T = play_mod.T
    me.x, me.y, me.fx, me.fy = (ent["x"] + 0.5) * T, (ent["y"] + 1) * T + 8, 0.0, -1.0
    assert (p.static_in_front(me) or {}).get("id") == ent["id"], "test placed the hero badly"
    calls = []
    monkeypatch.setattr(p, "interact", lambda a, e: calls.append(e["type"]))
    me.atk_cd = 0.0
    step(g, 1, [key(k)])
    assert calls == [typ], (typ, k, calls)
    assert me.atk_cd <= 0.0, "the key also swung the weapon instead of just interacting"


def test_attack_key_on_npc_really_starts_dialogue(g):
    ent = _first_visible("home", "npc")
    p, me = fresh_play(g, mid="home", pos=(ent["x"], ent["y"] + 2))
    T = play_mod.T
    me.x, me.y, me.fx, me.fy = (ent["x"] + 0.5) * T, (ent["y"] + 1) * T + 8, 0.0, -1.0
    step(g, 1, [key(pygame.K_z)])
    step(g, 3)
    assert g.scene is not p or p.runner is not None, "pressing Z facing an NPC started no dialogue"


def req_lines():
    with open(os.path.join(ROOT, "requirements.txt"), encoding="utf-8") as f:
        return [ln.strip() for ln in f if ln.strip() and not ln.strip().startswith("#")]


def test_requirements_pins_match_installed_tools():
    import sys
    import importlib.metadata as md
    pins = dict(ln.split("==") for ln in req_lines())
    assert set(pins) == {"pygame", "pytest", "ruff", "pyinstaller"}, pins
    assert pygame.version.ver == pins["pygame"]
    for dist in ("pytest", "ruff", "pyinstaller"):
        assert md.version(dist) == pins[dist], (dist, md.version(dist), pins[dist])
    py = "%d.%d.%d" % sys.version_info[:3]
    assert py in read_readme(), f"README does not state the measured Python {py}"
    assert pins["pygame"] in read_readme()


def test_readme_tests_section_lists_real_files_and_commands():
    sec = section(read_readme(), "Tests")
    tests_dir = os.path.join(ROOT, "tests")
    real = {fn for fn in os.listdir(tests_dir) if re.fullmatch(r"test_\w+\.py", fn)}
    named = set(re.findall(r"test_\w+\.py", sec))
    assert named == real, f"README Tests section vs tests/: missing {real - named}, stale {named - real}"
    assert "python -m pytest -q" in sec and "python -m ruff check ." in sec


def test_readme_build_section_matches_tools():
    sec = section(read_readme(), "Build the executable")
    assert os.path.exists(os.path.join(ROOT, "tools", "build_exe.py"))
    assert "python tools/build_exe.py" in sec
    assert "pip install -r requirements.txt" in sec or "pip install pyinstaller==" in sec
    with open(os.path.join(ROOT, "tools", "build_exe.py"), encoding="utf-8") as f:
        build = f.read()
    for flag in re.findall(r"--[a-z]+", sec):
        assert flag in build, f"README Build section mentions {flag}, tools/build_exe.py does not use it"
    assert "ShardsOfTheSunkenCrown.exe" in sec and "ShardsOfTheSunkenCrown" in build


def test_readme_has_no_turn_based_claims():
    text = read_readme()
    allowed_note = "replaces the turn-based battles and the overworld of v1.x"
    scrub = text.replace(allowed_note, "")
    scrub = re.sub(r"\*\*v1\.4\.0\*\* \(turn-based\)", "", scrub)
    scrub = scrub.replace("no overworld", "")
    for bad in ("ATB", "battle menu", "random encounter", "overworld", "turn order", "command menu"):
        assert bad.lower() not in scrub.lower(), f"README still mentions {bad!r}"
    assert "turn-based" not in scrub.lower(), "README still has a turn-based claim"


def test_readme_netplay_claims_match_code():
    from rpg import net
    sec = section(read_readme(), "Co-op and PvP over IP")
    assert str(net.DEFAULT_PORT) in sec and net.DEFAULT_PORT == 7777
    assert net.LOOPBACK in sec and "all network interfaces" in sec
    assert net.Host.__init__.__defaults__[1] == net.LOOPBACK, "net.Host() no longer binds loopback by default"


REF_NEEDLES = {
    "rpg/net.py:9": "MAX_CLIENTS = 3",
    "rpg/net.py:10": "LOOPBACK = ",
    "rpg/net.py:139": "bind=LOOPBACK",
    "rpg/scenes/title.py:76": "net.Host(bind=net.LAN)",
    "rpg/scenes/netplay.py:927": "net.Host(bind=net.LAN)",
}


def test_readme_code_references_point_at_the_claimed_line():
    text = read_readme()
    refs = set(re.findall(r"`(rpg/[\w/]+\.py:\d+)`", text))
    assert refs == set(REF_NEEDLES), f"README cites {sorted(refs)}; test knows {sorted(REF_NEEDLES)}"
    for ref, needle in REF_NEEDLES.items():
        path, line = ref.rsplit(":", 1)
        with open(os.path.join(ROOT, path), encoding="utf-8") as f:
            src = f.read().splitlines()
        assert needle in src[int(line) - 1], f"{ref} no longer contains {needle!r}: {src[int(line) - 1]!r}"
