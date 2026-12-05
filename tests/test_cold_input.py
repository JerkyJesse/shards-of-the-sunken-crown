"""Cold-launch input latency: the first key and every menu / HUD key lands within ONE frame.

Every test builds its OWN Game (never helpers._game) with a private SOTSC_SAVE_DIR, under the dummy
video/audio drivers.  A key injected into frame k must have changed state by the END of frame k.

Fault hook: COLD_INPUT_FAULT=delay|clear (env) makes Game.step deliver events one frame late or drop
the first frame's events.  It is inert unless set; a scratch runner uses it to prove each guard can
fail (see .scratch/aria/mutrun.py).  The subprocess in test_cold_launch_* applies it too.
"""
import json
import os
import subprocess
import sys
import threading
import time

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import pygame  # noqa: E402
import pytest  # noqa: E402

DT = 1 / 60


def apply_fault_from_env():
    """Install the optional fault (test-only) on rpg.engine.Game.step. No-op when unset."""
    kind = os.environ.get("COLD_INPUT_FAULT")
    if not kind:
        return
    from rpg.engine import Game
    if getattr(Game, "_cold_fault", None) == kind:
        return
    orig = getattr(Game, "_cold_orig_step", None) or Game.step
    Game._cold_orig_step = orig
    Game._cold_fault = kind

    def faulty(self, dt, events):
        if kind == "delay":
            held, self._cold_held = getattr(self, "_cold_held", []), list(events)
            events = held
        elif kind == "clear" and not getattr(self, "_cold_seen", False):
            events = []
        self._cold_seen = True
        return orig(self, dt, events)
    Game.step = faulty


def key(k):
    return pygame.event.Event(pygame.KEYDOWN, key=k, mod=0, unicode="")


@pytest.fixture
def fresh(tmp_path, monkeypatch):
    """A brand-new Game (not helpers._game), dummy drivers, own save dir. The real main.py path is
    covered by the subprocess tests above.  No pygame.quit() here: rpg.assets caches fonts/surfaces
    across Games and a quit/re-init crashes natively in draw_hud."""
    monkeypatch.setenv("SOTSC_SAVE_DIR", str(tmp_path))
    from rpg import engine
    apply_fault_from_env()
    engine.FORCED["dir"] = None
    g = engine.Game(headless=True)
    yield g
    engine.FORCED["dir"] = None


def frame(g, *keys, dt=DT):
    g.step(dt, [key(k) for k in keys])


def idle(g, n):
    for _ in range(n):
        g.step(DT, [])


def play_scene(g, level=5):
    from rpg.scenes.play import PlayScene
    from rpg.state import GameState, Character
    st = GameState()
    st.party = [Character("kael", level)]
    st.map_id, st.pos = "home", (2, 3)
    g.state = st
    g.reset(PlayScene(g))
    idle(g, 5)
    ps = g.scene
    ps.sim.set_statics([])
    assert not g.busy
    return ps


_CHILD = r"""
import json, os, sys
sys.path.insert(0, {root!r}); sys.path.insert(0, {tests!r})
import pygame
import test_cold_input as T
T.apply_fault_from_env()
import runpy
from rpg.engine import Game
rec = {{}}
orig_init, orig_step = Game.__init__, Game.step
def init(self, *a, **k):
    orig_init(self, *a, **k)
    pygame.event.post(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_DOWN, mod=0, unicode=""))
Game.__init__ = init
def step(self, dt, events):
    if "dt" not in rec:
        rec["dt"] = dt
        rec["scene"] = type(self.scene).__name__
        rec["idx_before"] = self.scene.menu.index
        rec["n_events"] = sum(1 for e in events if e.type == pygame.KEYDOWN)
    orig_step(self, dt, events)
    if "idx_after" not in rec:
        rec["idx_after"] = self.scene.menu.index
        self.running = False
        print("RESULT" + json.dumps(rec), flush=True)
Game.step = step
runpy.run_path({main!r}, run_name="__main__")
"""


def run_child(tmp_path):
    env = dict(os.environ, SDL_VIDEODRIVER="dummy", SDL_AUDIODRIVER="dummy", SOTSC_SAVE_DIR=str(tmp_path))
    code = _CHILD.format(root=ROOT, tests=os.path.dirname(os.path.abspath(__file__)), main=os.path.join(ROOT, "main.py"))
    p = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=120, env=env, cwd=ROOT)
    assert p.returncode == 0, p.stderr[-2000:]
    line = [ln for ln in p.stdout.splitlines() if ln.startswith("RESULT")][-1]
    return json.loads(line[len("RESULT"):])


def test_cold_launch_first_key_not_swallowed(tmp_path):
    """main.py startup path (run as __main__) + the real run-loop frame: key queued during load moves the cursor on frame 1."""
    rec = run_child(tmp_path)
    assert rec["scene"] == "TitleScene"
    assert rec["n_events"] == 1, "first KEYDOWN missing from the first frame's event list"
    assert rec["idx_before"] == 0
    assert rec["idx_after"] == 1, "first key after cold launch did not move the title cursor on frame 1"


def test_cold_launch_first_frame_dt_is_clamped(tmp_path):
    """Loading assets takes seconds; the first frame must not receive that as dt (run() clamps at 0.05)."""
    rec = run_child(tmp_path)
    assert 0 < rec["dt"] <= 0.05 + 1e-9, rec["dt"]


_QUIT_CHILD = r"""
import json, sys, threading, time
sys.path.insert(0, {root!r})
from rpg.engine import Game
from rpg import audio
errors = []
threading.excepthook = lambda args: errors.append(repr(args.exc_value))
real_sfx = audio.render_sfx
def slow_sfx(synth, name):
    time.sleep(0.3)
    return real_sfx(synth, name)
audio.render_sfx = slow_sfx
orig = Game.step
def step(self, dt, events):
    orig(self, dt, events)
    self.running = False
Game.step = step
sys.path.insert(0, {root!r})
import main
main.main()
alive_now = [t.name for t in threading.enumerate() if t is not threading.main_thread() and t.is_alive()]
time.sleep(1.5)
alive = [t.name for t in threading.enumerate() if t is not threading.main_thread() and t.is_alive()]
print("RESULT" + json.dumps({{"alive": alive, "alive_now": alive_now, "errors": errors}}), flush=True)
"""


def test_quit_stops_audio_worker_before_mixer_teardown(tmp_path):
    """Quitting mid-audio-render: worker joined by Game.run (no live thread, no late pygame.error/MemoryError)."""
    env = dict(os.environ, SDL_VIDEODRIVER="dummy", SDL_AUDIODRIVER="dummy", SOTSC_SAVE_DIR=str(tmp_path))
    code = _QUIT_CHILD.format(root=ROOT)
    p = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=120, env=env, cwd=ROOT)
    line = [ln for ln in p.stdout.splitlines() if ln.startswith("RESULT")]
    assert line, (p.returncode, p.stderr[-1500:])
    rec = json.loads(line[-1][len("RESULT"):])
    assert rec["errors"] == [], rec["errors"]
    assert rec["alive_now"] == [], f"Game.run returned with the audio worker still running (close() must join): {rec['alive_now']}"
    assert rec["alive"] == [], f"audio render worker still running after quit: {rec['alive']}"
    assert p.returncode == 0, (p.returncode, p.stderr[-1500:])


_LAUNCH_CHILD = r"""
import json, runpy, sys
sys.path.insert(0, {root!r})
from rpg.engine import Game
frames = 0
orig_step = Game.step
def step(self, dt, events):
    global frames
    orig_step(self, dt, events)
    frames += 1
    if frames == 3:
        print("READY" + json.dumps({{"frames": frames, "scene": type(self.scene).__name__, "running": self.running}}), flush=True)
Game.step = step
runpy.run_path({main!r}, run_name="__main__")
"""


def test_main_py_launches_and_stays_up(tmp_path):
    """python main.py under the dummy driver reaches Game.step and keeps looping without exiting."""
    env = dict(os.environ, SDL_VIDEODRIVER="dummy", SDL_AUDIODRIVER="dummy", SOTSC_SAVE_DIR=str(tmp_path))
    code = _LAUNCH_CHILD.format(root=ROOT, main=os.path.join(ROOT, "main.py"))
    p = subprocess.Popen([sys.executable, "-c", code], cwd=ROOT, env=env,
                         stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    got = []

    def read_ready():
        for ln in iter(p.stdout.readline, ""):
            if ln.startswith("READY"):
                got.append(ln)
                return

    reader = threading.Thread(target=read_ready, daemon=True)
    reader.start()
    try:
        reader.join(timeout=5.0)
        if reader.is_alive() or not got or not got[0].startswith("READY"):
            err = p.stderr.read()[-1500:] if p.poll() is not None else ""
            pytest.fail(f"main.py did not reach Game.step frame 3 within 5s (poll={p.poll()}, got={got!r}): {err}")
        rec = json.loads(got[0][len("READY"):])
        assert rec == {"frames": 3, "scene": "TitleScene", "running": True}
        time.sleep(0.15)
        assert p.poll() is None, f"main.py exited early with code {p.returncode}: {p.stderr.read()[-1500:]}"
    finally:
        if p.poll() is None:
            p.kill()
        p.wait()
        p.stdout.close()
        p.stderr.close()


def test_title_first_key_on_first_frame(fresh):
    from rpg.scenes.title import TitleScene
    fresh.push(TitleScene(fresh))
    assert fresh.scene.menu.index == 0
    frame(fresh, pygame.K_DOWN)
    assert fresh.scene.menu.index == 1


@pytest.mark.parametrize("k,expect", [(pygame.K_DOWN, 1), (pygame.K_s, 1), (pygame.K_UP, 5), (pygame.K_w, 5)])
def test_title_cursor_moves_within_one_frame(fresh, k, expect):
    from rpg.scenes.title import TitleScene
    fresh.push(TitleScene(fresh))
    idle(fresh, 3)
    frame(fresh, k)
    assert fresh.scene.menu.index == expect


def test_title_confirm_selects_within_one_frame(fresh):
    from rpg.scenes.title import TitleScene
    fresh.push(TitleScene(fresh))
    idle(fresh, 3)
    frame(fresh, pygame.K_z)
    assert fresh.busy and fresh.fade > 0


@pytest.mark.parametrize("k", [pygame.K_ESCAPE, pygame.K_c])
def test_pause_menu_opens_within_one_frame(fresh, k):
    from rpg.scenes.menu import MenuScene
    play_scene(fresh)
    frame(fresh, k)
    assert isinstance(fresh.scene, MenuScene)


def test_pause_menu_cursor_moves_within_one_frame(fresh):
    from rpg.scenes.menu import MenuScene
    play_scene(fresh)
    frame(fresh, pygame.K_c)
    assert isinstance(fresh.scene, MenuScene)
    assert fresh.scene.main.index == 0
    frame(fresh, pygame.K_DOWN)
    assert fresh.scene.main.index == 1
    frame(fresh, pygame.K_UP)
    assert fresh.scene.main.index == 0


def test_pause_menu_select_and_close_within_one_frame(fresh):
    from rpg.scenes.menu import MenuScene
    from rpg.scenes.play import PlayScene
    ps = play_scene(fresh)
    frame(fresh, pygame.K_c)
    frame(fresh, pygame.K_z)
    assert fresh.scene.sub is not None
    frame(fresh, pygame.K_x)
    assert isinstance(fresh.scene, MenuScene) and fresh.scene.sub is None
    frame(fresh, pygame.K_x)
    assert fresh.scene is ps and isinstance(fresh.scene, PlayScene)


def test_hud_spell_select_within_one_frame(fresh):
    ps = play_scene(fresh)
    inp = ps.sim.inputs[0]
    assert inp.sel == 0
    frame(fresh, pygame.K_TAB)
    assert inp.sel == 1
    frame(fresh, pygame.K_3)
    assert inp.sel == 2
    hero = ps.local_hero()
    assert hero.sel == 2, "HUD slot highlight (hero.sel) must follow the key on the same frame"


def test_hud_attack_registers_within_one_frame(fresh):
    ps = play_scene(fresh)
    hero = ps.local_hero()
    assert hero.atk_cd <= 0 and hero.swing_t <= 0
    frame(fresh, pygame.K_z)
    assert hero.swing_t > 0 and hero.atk_cd > 0, "attack key did not start a swing on the same frame"


def test_hud_cast_registers_within_one_frame(fresh):
    ps = play_scene(fresh)
    hero = ps.local_hero()
    assert hero.compiled[0], "level-5 Kael must have a spell in slot 1"
    mp0 = hero.mp
    assert hero.spell_cd[0] <= 0 and mp0 >= hero.compiled[0]["cost"]
    frame(fresh, pygame.K_x)
    assert hero.spell_cd[0] > 0 and hero.mp < mp0, "cast key did not fire the spell on the same frame"


def test_hud_potion_registers_within_one_frame(fresh):
    ps = play_scene(fresh)
    hero = ps.local_hero()
    fresh.state.add_item("potion", 1)
    hero.hp = max(1, hero.max_hp // 4)
    hp0, n0 = hero.hp, fresh.state.inventory.get("potion", 0)
    frame(fresh, pygame.K_q)
    assert fresh.state.inventory.get("potion", 0) == n0 - 1 and hero.hp > hp0


def _prologue_to_play(g):
    """Skip the prologue (X) and step until the PlayScene exists and the fade-IN has begun."""
    from rpg.scenes.title import PrologueScene
    from rpg.scenes.play import PlayScene
    g.push(PrologueScene(g))
    idle(g, 2)
    frame(g, pygame.K_x)
    assert g.fade_dir == 1
    for _ in range(600):
        if isinstance(g.scene, PlayScene) and g.fade_dir == -1:
            return g.scene
        idle(g, 1)
    raise AssertionError("never reached PlayScene fade-in")


def test_input_during_fade_in_reaches_scene(fresh):
    """First frame after the scene starts revealing: a key must reach PlayScene (HUD slot changes)."""
    ps = _prologue_to_play(fresh)
    assert fresh.busy and fresh.fade > 0
    inp = ps.sim.inputs[0]
    assert inp.sel == 0
    frame(fresh, pygame.K_TAB)
    assert inp.sel == 1, "key pressed while the scene fades IN was swallowed by Game.step"


def test_input_during_fade_out_is_still_swallowed(fresh):
    """Fade-OUT keeps eating input (no double-activation while the old scene is leaving)."""
    from rpg.scenes.title import TitleScene
    fresh.push(TitleScene(fresh))
    idle(fresh, 3)
    frame(fresh, pygame.K_z)
    assert fresh.fade_dir == 1
    idx = fresh.scene.menu.index
    frame(fresh, pygame.K_DOWN)
    assert fresh.scene.menu.index == idx


def test_fade_to_reverses_fade_in_and_blocks_fade_out(fresh):
    """fade_to returns False during fade-out (dir==1) and reverses smoothly during fade-in (dir==-1)."""
    called = []

    def cb1():
        called.append("cb1")

    def cb2():
        called.append("cb2")

    assert fresh.fade_to(cb1, speed=2.0) is True
    assert fresh.fade_dir == 1 and fresh.fade_cb is cb1
    assert fresh.fade_to(cb2, speed=5.0) is False
    assert fresh.fade_dir == 1 and fresh.fade_cb is cb1 and fresh.fade_speed == 2.0
    for _ in range(120):
        idle(fresh, 1)
        if called == ["cb1"] and fresh.fade_dir == -1:
            break
    assert called == ["cb1"] and fresh.fade_dir == -1
    idle(fresh, 10)
    assert fresh.fade_dir == -1 and 0.0 < fresh.fade < 1.0
    mid = fresh.fade
    assert fresh.fade_to(cb2, speed=3.0) is True
    assert fresh.fade_dir == 1 and fresh.fade == mid and fresh.fade_cb is cb2 and fresh.fade_speed == 3.0
    idle(fresh, 1)
    assert fresh.fade > mid
    for _ in range(120):
        if called == ["cb1", "cb2"]:
            break
        idle(fresh, 1)
    assert called == ["cb1", "cb2"]


@pytest.mark.parametrize("skip_key", [pygame.K_x, pygame.K_ESCAPE, pygame.K_BACKSPACE])
@pytest.mark.parametrize("delay_frames", [0, 5])
def test_prologue_skip_during_fade_in_reaches_play(fresh, skip_key, delay_frames):
    """Pressing Skip on PrologueScene while fade_dir == -1 must transition cleanly to PlayScene."""
    from rpg.scenes.title import TitleScene, PrologueScene
    from rpg.scenes.play import PlayScene
    fresh.push(TitleScene(fresh))
    idle(fresh, 2)
    frame(fresh, pygame.K_z)
    for _ in range(120):
        if isinstance(fresh.scene, PrologueScene) and fresh.fade_dir == -1:
            break
        idle(fresh, 1)
    assert isinstance(fresh.scene, PrologueScene) and fresh.fade_dir == -1
    if delay_frames:
        idle(fresh, delay_frames)
        assert fresh.fade_dir == -1 and 0.0 < fresh.fade < 1.0
    fade_before = fresh.fade
    frame(fresh, skip_key)
    if delay_frames:
        assert fresh.fade_dir == 1 and fresh.fade > fade_before
        assert fresh.scene.started is True
    for _ in range(180):
        if isinstance(fresh.scene, PlayScene):
            break
        idle(fresh, 1)
    assert isinstance(fresh.scene, PlayScene), "PrologueScene soft-locked after skip during fade-in"


def test_prologue_start_does_not_latch_when_fade_out_active(fresh):
    """PrologueScene.start must not latch started=True when fade_to declines during an active fade-out."""
    from rpg.scenes.title import PrologueScene
    from rpg.scenes.play import PlayScene
    fresh.reset(PrologueScene(fresh))
    assert fresh.fade_to(lambda: None, speed=2.0) is True
    assert fresh.fade_dir == 1
    fresh.scene.start()
    assert not getattr(fresh.scene, "started", False)
    for _ in range(120):
        if fresh.fade_dir == -1:
            break
        idle(fresh, 1)
    assert fresh.fade_dir == -1
    frame(fresh, pygame.K_x)
    for _ in range(180):
        if isinstance(fresh.scene, PlayScene):
            break
        idle(fresh, 1)
    assert isinstance(fresh.scene, PlayScene)


def test_ending_confirm_during_fade_in_reaches_title(fresh):
    """Confirming on EndingScene phase 2 while fade_dir == -1 reverses into fade-out to TitleScene."""
    from rpg.scenes.title import EndingScene, TitleScene
    fresh.reset(EndingScene(fresh))
    fresh.scene.phase = 2
    fresh.fade = 0.5
    fresh.fade_dir = -1
    fresh.fade_speed = 2.0
    frame(fresh, pygame.K_z)
    assert fresh.fade_dir == 1 and fresh.fade > 0.5
    for _ in range(120):
        if isinstance(fresh.scene, TitleScene):
            break
        idle(fresh, 1)
    assert isinstance(fresh.scene, TitleScene)


def test_save_options_is_atomic(tmp_path, monkeypatch):
    """save_options flushes + fsyncs .tmp before os.replace, and a failed write keeps old options.json with no .tmp."""
    from rpg import settings as S
    monkeypatch.setenv("SOTSC_SAVE_DIR", str(tmp_path))
    calls = []
    real_fsync = os.fsync
    real_replace = os.replace

    def spy_fsync(fd):
        calls.append(("fsync", os.fstat(fd).st_size > 0))
        return real_fsync(fd)

    def spy_replace(src, dst):
        calls.append(("replace", os.path.basename(src), os.path.basename(dst)))
        return real_replace(src, dst)

    monkeypatch.setattr(os, "fsync", spy_fsync)
    monkeypatch.setattr(os, "replace", spy_replace)
    good = dict(S.DEFAULT_OPTIONS, music=0.25)
    S.save_options(good)
    assert calls == [("fsync", True), ("replace", "options.json.tmp", "options.json")]
    assert S.load_options()["music"] == 0.25
    real_dump = json.dump

    def dying_dump(obj, f, **kw):
        f.write('{"music": 0.9, "sf')
        raise OSError("disk full")

    monkeypatch.setattr(json, "dump", dying_dump)
    S.save_options(dict(good, music=0.9))
    monkeypatch.setattr(json, "dump", real_dump)
    assert S.load_options()["music"] == 0.25, "failed write clobbered the old options.json"
    assert sorted(os.listdir(tmp_path)) == ["options.json"], "stray temp file left behind"
