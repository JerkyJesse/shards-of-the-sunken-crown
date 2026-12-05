"""Save hardening: atomic writes, named corrupt-save errors, v1 -> v2 migration with .v1.bak."""
import copy
import hashlib
import json
import os
import subprocess

import pytest

import rpg.state as statemod
from rpg.state import GameState, load_game, save_game, slot_path, slot_summary

V1_COMMIT = "8c91131"
REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class _NeverRaised(Exception):
    """Stand-in when the production error class does not exist yet (keeps the guard failing, not erroring)."""


SaveError = getattr(statemod, "SaveError", _NeverRaised)
CorruptSaveError = getattr(statemod, "CorruptSaveError", _NeverRaised)

V1_SAVE = {
    "version": "1.4.0",
    "party": [
        {"id": "kael", "level": 5, "xp": 402, "hp": 104, "mp": 13,
         "equip": {"weapon": "bronze_sword", "armor": "leather_vest", "acc": None}, "status": []},
        {"id": "lyra", "level": 5, "xp": 402, "hp": 40, "mp": 30,
         "equip": {"weapon": None, "armor": None, "acc": None}, "status": ["poison"]},
    ],
    "inventory": {"potion": 3, "antidote": 1, "old_map": 1},
    "gold": 321, "flags": ["met_elder"], "counters": {"steps_taken": 7}, "quests": {},
    "map_id": "brinehollow", "pos": [14, 13], "facing": "down", "play_time": 123.5, "steps": 77,
    "opened": ["home_chest"], "battles_won": 4, "bestiary": [], "saved_at": "2024-01-01 12:00",
}

V1_OVERWORLD_SAVE = {
    "version": "1.4.0",
    "party": [
        {"id": "kael", "level": 6, "xp": 620, "hp": 116, "mp": 15,
         "equip": {"weapon": "bronze_sword", "armor": "leather_vest", "acc": None}, "status": []},
        {"id": "lyra", "level": 6, "xp": 620, "hp": 68, "mp": 38,
         "equip": {"weapon": "oak_staff", "armor": "cloth_robe", "acc": None}, "status": []},
    ],
    "inventory": {"potion": 2, "fire_bomb": 2, "smoke_bomb": 1, "old_map": 1},
    "gold": 480, "flags": ["met_elder"], "counters": {"steps_taken": 19}, "quests": {"main": 1},
    "map_id": "overworld", "pos": [12, 35], "facing": "down", "play_time": 412.5, "steps": 144,
    "opened": ["home_chest"], "battles_won": 9, "bestiary": [], "saved_at": "2024-05-01 18:30",
}


def _sha(path):
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def _tree_hashes(root):
    out = {}
    for base, _dirs, files in os.walk(root):
        for n in files:
            p = os.path.join(base, n)
            out[os.path.relpath(p, root)] = _sha(p)
    return out


@pytest.fixture(autouse=True)
def save_dir(tmp_path, monkeypatch):
    """Redirect saves to tmp and prove the real saves/ folder is never touched."""
    d = tmp_path / "saves"
    d.mkdir()
    monkeypatch.setenv("SOTSC_SAVE_DIR", str(d))
    real = os.path.join(REPO, "saves")
    before = _tree_hashes(real) if os.path.isdir(real) else {}
    yield d
    after = _tree_hashes(real) if os.path.isdir(real) else {}
    assert before == after, "tests modified the real saves/ folder"


def _write_v1(slot=1, data=None):
    path = slot_path(slot)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(V1_SAVE if data is None else data, f, indent=1)
    return path


def _bytes(path):
    with open(path, "rb") as f:
        return f.read()


def _make_state():
    st = GameState()
    st.gold = 999
    st.flags.add("hello")
    return st


def test_v1_fixture_matches_v1_source():
    try:
        src = subprocess.run(["git", "show", f"{V1_COMMIT}:rpg/state.py"], cwd=REPO, capture_output=True,
                             text=True, check=True, timeout=30).stdout
    except (OSError, subprocess.SubprocessError):
        pytest.skip("v1 commit not available")
    assert '"spells"' not in src and "save_version" not in src
    for key in list(V1_SAVE) + list(V1_SAVE["party"][0]):
        assert f'"{key}"' in src, key


def test_save_fsyncs_before_replace(monkeypatch):
    calls = []
    real_fsync, real_replace = os.fsync, os.replace
    monkeypatch.setattr(os, "fsync", lambda fd: (calls.append("fsync"), real_fsync(fd))[1])
    monkeypatch.setattr(os, "replace", lambda a, b: (calls.append("replace"), real_replace(a, b))[1])
    save_game(_make_state(), 1)
    assert calls == ["fsync", "replace"]


def _tmp_files(d):
    return [n for n in os.listdir(d) if n.endswith(".tmp")]


def test_failed_write_midway_keeps_old_slot(monkeypatch, save_dir):
    save_game(_make_state(), 1)
    path = slot_path(1)
    before = _bytes(path)

    def boom(obj, f, **kw):
        f.write('{"version": "1.4.0", "par')
        raise RuntimeError("disk full")

    monkeypatch.setattr(statemod.json, "dump", boom)
    st = _make_state()
    st.gold = 1
    with pytest.raises(SaveError):
        save_game(st, 1)
    assert _bytes(path) == before
    assert _tmp_files(save_dir) == []


def test_failed_to_dict_keeps_old_slot(monkeypatch, save_dir):
    save_game(_make_state(), 1)
    path = slot_path(1)
    before = _bytes(path)

    def boom(self):
        raise RuntimeError("bad state")

    monkeypatch.setattr(GameState, "to_dict", boom)
    with pytest.raises(SaveError):
        save_game(_make_state(), 1)
    assert _bytes(path) == before
    assert _tmp_files(save_dir) == []


def test_failed_replace_keeps_old_slot_and_cleans_tmp(monkeypatch, save_dir):
    save_game(_make_state(), 1)
    path = slot_path(1)
    before = _bytes(path)

    def boom(a, b):
        raise PermissionError("locked")

    monkeypatch.setattr(os, "replace", boom)
    with pytest.raises(SaveError):
        save_game(_make_state(), 1)
    assert _bytes(path) == before
    assert _tmp_files(save_dir) == []


def test_failed_first_write_leaves_no_slot(monkeypatch, save_dir):
    monkeypatch.setattr(statemod.json, "dump", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("x")))
    with pytest.raises(SaveError):
        save_game(_make_state(), 2)
    assert os.listdir(save_dir) == []
    assert slot_summary(2) is None


def test_truncated_save_raises_named_error():
    save_game(_make_state(), 1)
    path = slot_path(1)
    full = _bytes(path)
    offsets = sorted({0, 1, 2, 17, len(full) // 4, len(full) // 2, len(full) - 40, len(full) - 2, len(full) - 1})
    for cut in offsets:
        with open(path, "wb") as f:
            f.write(full[:cut])
        with pytest.raises(CorruptSaveError) as ei:
            load_game(1)
        assert path in str(ei.value), cut
        assert slot_summary(1) is None, cut


def test_truncated_inside_multibyte_char_raises_named_error():
    st = _make_state()
    st.flags.add("caf\u00e9\u2603")
    path = slot_path(1)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(st.to_dict(), f, ensure_ascii=False)
    full = _bytes(path)
    cut = full.index("\u2603".encode("utf-8")) + 1
    with open(path, "wb") as f:
        f.write(full[:cut])
    with pytest.raises(CorruptSaveError):
        load_game(1)


@pytest.mark.parametrize("text", ["[]", "{}", "null", '{"party": [{}], "inventory": {}}',
                                  '{"party": "x"}', "\x00\x00\x00"])
def test_wrong_shape_raises_named_error(text):
    path = slot_path(1)
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)
    with pytest.raises(CorruptSaveError) as ei:
        load_game(1)
    assert path in str(ei.value)
    assert slot_summary(1) is None


def test_missing_slot_raises_save_error():
    with pytest.raises(SaveError):
        load_game(3)


def test_corrupt_load_does_not_modify_file():
    path = slot_path(1)
    with open(path, "wb") as f:
        f.write(b'{"version": "1.4.0", "party": [')
    before = _bytes(path)
    with pytest.raises(CorruptSaveError):
        load_game(1)
    assert _bytes(path) == before
    assert not os.path.exists(path + ".v1.bak")


def test_v1_migrates_with_byte_identical_backup():
    path = _write_v1(1)
    original = _bytes(path)
    st = load_game(1)
    bak = path + ".v1.bak"
    assert os.path.exists(bak) and _bytes(bak) == original
    assert isinstance(st, GameState)
    assert st.gold == 321 and "met_elder" in st.flags and st.steps == 77 and st.map_id == "brinehollow"
    assert [m.id for m in st.party] == ["kael", "lyra"]
    assert st.party[1].status == {"poison"} and st.party[0].level == 5
    for m in st.party:
        assert len(m.spells) == 4 and m.spells[0] and m.spells[0]["shape"]
    assert st.count("potion") == 3 and st.count("rune_fire") == 1 and st.count("form_bolt") == 1
    v2 = json.loads(_bytes(path))
    assert v2["save_version"] == 2
    assert all(m.get("spells") for m in v2["party"])
    assert slot_summary(1)["level"] == 5
    again = load_game(1)
    assert again.gold == 321 and _bytes(bak) == original


def test_v1_backup_never_overwritten():
    path = _write_v1(1)
    original = _bytes(path)
    bak = path + ".v1.bak"
    with open(bak, "wb") as f:
        f.write(b"precious earlier backup")
    load_game(1)
    assert _bytes(bak) == b"precious earlier backup"
    assert json.loads(_bytes(path))["save_version"] == 2
    assert original != _bytes(path)


def test_v1_migration_does_not_touch_other_slots():
    p1 = _write_v1(1)
    save_game(_make_state(), 2)
    other = _bytes(slot_path(2))
    load_game(1)
    assert _bytes(slot_path(2)) == other
    assert not os.path.exists(slot_path(2) + ".v1.bak")
    assert os.path.exists(p1 + ".v1.bak")


def test_v2_save_is_not_migrated():
    save_game(_make_state(), 1)
    path = slot_path(1)
    before = _bytes(path)
    load_game(1)
    assert _bytes(path) == before
    assert not os.path.exists(path + ".v1.bak")


def test_slot_summary_does_not_migrate_or_write():
    path = _write_v1(1)
    before = _bytes(path)
    info = slot_summary(1)
    assert info and info["level"] == 5
    assert _bytes(path) == before
    assert not os.path.exists(path + ".v1.bak")


def test_failed_migration_leaves_v1_intact():
    bad = copy.deepcopy(V1_SAVE)
    bad["party"][0]["id"] = "not_a_hero"
    path = _write_v1(1, bad)
    original = _bytes(path)
    with pytest.raises(CorruptSaveError) as ei:
        load_game(1)
    assert path in str(ei.value)
    assert _bytes(path) == original
    assert not os.path.exists(path + ".v1.bak.tmp")


def test_failed_migrated_write_leaves_v1_and_backup(monkeypatch, save_dir):
    path = _write_v1(1)
    original = _bytes(path)

    def boom(obj, f, **kw):
        f.write("{")
        raise RuntimeError("disk full")

    monkeypatch.setattr(statemod.json, "dump", boom)
    st = load_game(1)
    assert st.gold == 321
    assert _bytes(path) == original
    assert _bytes(path + ".v1.bak") == original
    assert _tmp_files(save_dir) == []


def test_failed_backup_prevents_rewrite(monkeypatch, save_dir):
    path = _write_v1(1)
    original = _bytes(path)

    def boom(src, dst):
        with open(dst, "wb") as f:
            f.write(b"partial")
        raise OSError("read-only")

    monkeypatch.setattr(statemod.shutil, "copyfile", boom)
    st = load_game(1)
    assert st.gold == 321
    assert _bytes(path) == original
    assert not os.path.exists(path + ".v1.bak")
    assert _tmp_files(save_dir) == []


def test_head_v2_save_without_save_version_is_not_migrated():
    st = _make_state()
    custom = {"els": ["ice"], "shape": "nova", "mods": []}
    st.party[0].spells[1] = custom
    d = st.to_dict()
    del d["save_version"]
    assert all("spells" in m for m in d["party"])
    path = slot_path(1)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(d, f, indent=1)
    before = _bytes(path)
    loaded = load_game(1)
    assert loaded.party[0].spells[1] == custom
    assert _bytes(path) == before
    assert not os.path.exists(path + ".v1.bak")


def test_v1_migration_keeps_existing_spellcraft_counts():
    d = copy.deepcopy(V1_SAVE)
    d["inventory"]["rune_fire"] = 3
    path = _write_v1(1, d)
    st = load_game(1)
    assert st.count("rune_fire") == 3
    assert st.count("rune_life") == 1
    assert json.loads(_bytes(path))["inventory"]["rune_fire"] == 3


def test_migrate_function_is_pure():
    before = copy.deepcopy(V1_SAVE)
    out = statemod.migrate_v1_to_v2(V1_SAVE)
    assert V1_SAVE == before
    assert out["save_version"] == 2 and all(m["spells"] for m in out["party"])


@pytest.fixture
def scene_env(monkeypatch):
    from helpers import game
    g = game()
    saved_stack, saved_state = list(g.stack), g.state
    g.state = GameState()
    g.state.gold = 4242
    g.stack = []
    sfx = []
    monkeypatch.setattr(g.audio, "sfx", lambda name, *a, **k: sfx.append(name))
    yield g, sfx
    g.stack, g.state = saved_stack, saved_state
    g.fade_dir, g.fade, g.fade_cb = 0, 0.0, None


def _open_scene(g, mode):
    from rpg.scenes.shop import SaveLoadScene
    sc = SaveLoadScene(g, mode)
    g.push(sc)
    return sc


def _choose(g, slot):
    from helpers import key, step, DOWN, Z
    for _ in range(slot - 1):
        step(g, 1, [key(DOWN)])
    step(g, 1, [key(Z)])


def test_scene_save_failure_does_not_crash(scene_env, monkeypatch):
    g, sfx = scene_env
    sc = _open_scene(g, "save")

    def boom(state, slot):
        raise SaveError("disk full")

    if SaveError is _NeverRaised:
        pytest.fail("SaveError does not exist yet")
    monkeypatch.setattr(statemod, "save_game", boom)
    _choose(g, 1)
    assert "buzz" in sfx and "save" not in sfx
    assert "Save failed" in sc.msg
    assert g.scene is sc and sc.done_t == 0


def test_scene_save_real_failure_keeps_old_slot(scene_env, monkeypatch):
    g, sfx = scene_env
    save_game(_make_state(), 1)
    before = _bytes(slot_path(1))
    sc = _open_scene(g, "save")
    monkeypatch.setattr(statemod.json, "dump", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("x")))
    _choose(g, 1)
    assert "Save failed" in sc.msg and _bytes(slot_path(1)) == before and g.scene is sc


def test_scene_save_success_unchanged(scene_env):
    g, sfx = scene_env
    sc = _open_scene(g, "save")
    _choose(g, 2)
    assert "save" in sfx and sc.msg == "Saved to slot 2." and sc.done_t > 0
    assert load_game(2).gold == 4242


def test_scene_load_corrupt_slot_passing_summary(scene_env):
    g, sfx = scene_env
    bad = copy.deepcopy(V1_SAVE)
    bad["party"][0]["id"] = "not_a_hero"
    path = _write_v1(2, bad)
    original = _bytes(path)
    assert slot_summary(2) is not None
    state_before = g.state
    sc = _open_scene(g, "load")
    _choose(g, 2)
    assert "buzz" in sfx
    assert "slot 2" in sc.msg.lower() and "corrupt" in sc.msg.lower()
    assert g.state is state_before and g.scene is sc and sc.result is None and not g.busy
    assert _bytes(path) == original


def test_scene_load_truncated_slot(scene_env):
    g, sfx = scene_env
    save_game(_make_state(), 3)
    path = slot_path(3)
    full = _bytes(path)
    with open(path, "wb") as f:
        f.write(full[: len(full) // 2])
    sc = _open_scene(g, "load")
    _choose(g, 3)
    assert "buzz" in sfx and g.scene is sc and sc.result is None


def test_v1_save_loads_end_to_end_through_scene(scene_env):
    from helpers import step
    from rpg.scenes.play import PlayScene
    g, sfx = scene_env
    path = _write_v1(1)
    original = _bytes(path)
    assert slot_summary(1)["level"] == 5
    sc = _open_scene(g, "load")
    _choose(g, 1)
    assert sc.result == 1
    step(g, 60)
    assert isinstance(g.scene, PlayScene)
    assert g.state.gold == 321 and [m.id for m in g.state.party] == ["kael", "lyra"]
    assert _bytes(path + ".v1.bak") == original
    assert json.loads(_bytes(path))["save_version"] == 2


def test_v1_overworld_save_renders_and_migrates_to_walkable_v2_tile(scene_env):
    """A real v1.4.0 overworld save renders in SaveLoadScene, migrates to walkable v2 spawn, and steps in PlayScene."""
    from helpers import FORCED, step
    from rpg import mapgrid, world_data
    from rpg.scenes.play import PlayScene
    g, _sfx = scene_env
    path = _write_v1(2, V1_OVERWORLD_SAVE)
    original = _bytes(path)

    info = slot_summary(2)
    assert info is not None and info["level"] == 6
    assert info["map_id"] in world_data.BUILDERS
    assert _bytes(path) == original and not os.path.exists(path + ".v1.bak")

    sc = _open_scene(g, "load")
    sc.draw(g.screen)
    assert _bytes(path) == original and not os.path.exists(path + ".v1.bak")

    st = load_game(2)
    bak = path + ".v1.bak"
    assert os.path.exists(bak) and _bytes(bak) == original
    assert st.map_id == "brinehollow" and st.map_id in world_data.BUILDERS
    assert st.pos == (15, 10)
    grid = world_data.get_map(st.map_id)["grid"]
    assert grid[st.pos[1]][st.pos[0]] not in mapgrid.SOLID
    assert st.count("fire_bomb") == 2 and st.count("smoke_bomb") == 1
    assert st.count("rune_fire") == 1 and st.count("form_bolt") == 1
    migrated = json.loads(_bytes(path))
    assert migrated["save_version"] == 2
    assert migrated["map_id"] == "brinehollow" and migrated["pos"] == [15, 10]

    g.state = st
    play = PlayScene(g)
    g.reset(play)
    lead = play.local_hero()
    assert lead is not None and not play.sim.blocked(lead.x, lead.y, 5)
    start_xy = (lead.x, lead.y)
    try:
        FORCED["dir"] = (1, 0)
        step(g, 15)
        FORCED["dir"] = (0, 1)
        step(g, 15)
    finally:
        FORCED["dir"] = None
    assert g.scene is play
    assert (lead.x, lead.y) != start_xy


def test_v1_overworld_loads_end_to_end_through_scene(scene_env):
    """Selecting a pre-migration v1.4.0 overworld slot in SaveLoadScene renders and transitions cleanly to PlayScene."""
    from helpers import step
    from rpg.scenes.play import PlayScene
    g, _sfx = scene_env
    path = _write_v1(1, V1_OVERWORLD_SAVE)
    original = _bytes(path)
    sc = _open_scene(g, "load")
    sc.draw(g.screen)
    _choose(g, 1)
    assert sc.result == 1
    step(g, 60)
    assert isinstance(g.scene, PlayScene)
    assert g.state.map_id == "brinehollow" and g.state.pos == (15, 10)
    assert _bytes(path + ".v1.bak") == original
    migrated = json.loads(_bytes(path))
    assert migrated["save_version"] == 2 and migrated["map_id"] == "brinehollow"


@pytest.mark.parametrize("bad_map", ["overworld", "bogus_map", "", 123, None, ["overworld"]])
def test_v2_unknown_map_id_fails_closed(bad_map):
    """Corrupt v2 saves with unknown or non-string map_id raise CorruptSaveError and fail closed in slot_summary."""
    d = _make_state().to_dict()
    assert d["save_version"] == 2
    d["map_id"] = bad_map
    path = slot_path(1)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(d, f, indent=1)
    before = _bytes(path)
    assert slot_summary(1) is None
    with pytest.raises(CorruptSaveError) as ei:
        load_game(1)
    assert path in str(ei.value)
    assert _bytes(path) == before and not os.path.exists(path + ".v1.bak")


@pytest.mark.parametrize("bad_pos", [
    "bad", None, [14], [14, 13, 0], ["14", 13], [True, 13], [-1, 13], [999, 13], [14, 999],
])
def test_v2_malformed_pos_fails_closed(bad_pos):
    """Corrupt v2 saves with malformed or out-of-bounds pos raise CorruptSaveError and return None in slot_summary."""
    d = _make_state().to_dict()
    d["pos"] = bad_pos
    path = slot_path(1)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(d, f, indent=1)
    before = _bytes(path)
    assert slot_summary(1) is None
    with pytest.raises(CorruptSaveError) as ei:
        load_game(1)
    assert path in str(ei.value)
    assert _bytes(path) == before


@pytest.mark.parametrize("patch", [
    {"map_id": "bogus_map"},
    {"map_id": "overworld", "pos": "bad"},
    {"map_id": "overworld", "pos": [12]},
])
def test_v1_unknown_map_id_or_malformed_pos_fails_closed(patch):
    """Corrupt v1 saves with unknown map_id or malformed pos fail closed without rewriting or backing up."""
    d = copy.deepcopy(V1_SAVE)
    d.update(patch)
    path = _write_v1(1, d)
    before = _bytes(path)
    assert slot_summary(1) is None
    with pytest.raises(CorruptSaveError) as ei:
        load_game(1)
    assert path in str(ei.value)
    assert _bytes(path) == before and not os.path.exists(path + ".v1.bak")


def test_scene_draw_guards_unknown_map_id(scene_env, monkeypatch):
    """SaveLoadScene.draw never raises KeyError even if slot_summary returns an unmapped map_id."""
    g, _sfx = scene_env
    fake = {"level": 6, "map_id": "overworld", "time": 412.5, "saved_at": "2024-05-01 18:30", "shards": 0}
    monkeypatch.setattr(statemod, "slot_summary", lambda slot: fake if slot == 1 else None)
    sc = _open_scene(g, "load")
    sc.draw(g.screen)
