# Cold Verification Report — `v2-realtime` (`4e78a5a39fa1f4379ad9f78109980f20e45e2843`)

**Rin's One Sentence ("How is this allowed to fail?"):** This build is allowed to fail loudly with a named `CorruptSaveError` on truncated or structurally invalid saves, drop or neutralize hostile/malformed network frames at bounded caps without harming good peers, and hold zero soft-locks across unseen seeds — it is not allowed to brick the prologue during fade-in, crash Continue/Play on a real v1.4.0 overworld save, or crash a live host on malformed post-`hello` JSON fields.

**Status:** `VERIFIED: 4e78a5a39fa1f4379ad9f78109980f20e45e2843`

**Rin Verdict:** `VERDICT: ACCEPT`

**Audit Ledger:**
- Branch: `v2-realtime` (`ahead 3` vs `origin/v2-realtime`)
- Round 1 Audited SHA (FAILED): `cb7fcd49ac9547a2417750d4213c506dc5102021` (3 reds found: 2 blocking falsifiers + 1 secondary live-host crash)
- Round 2 Re-Verified SHA (VERIFIED): `4e78a5a39fa1f4379ad9f78109980f20e45e2843` (`cb7fcd49..4e78a5a`: `10 files changed, +678/-28`; `84641d6..4e78a5a`: `43 files changed, +4236/-350`)
- Auditor: `rin-cold` (cold verification against `README.md`, `TODO.md`, and `"Fully Finish My Game"` brief, not build reasoning)
- Date: 2026-12-05
- Summary: `reds=3/3/0/0`, `gates=6/6` green, all falsification attacks (a)–(e) green, Wave 1 TODO denominator `14/14`, non-gate PyInstaller exe build green

---

## Round 1 -> Round 2 Remediation History (`reds=3/3/0/0`)

Round 1 cold verification of `cb7fcd49ac9547a2417750d4213c506dc5102021` tripped **3 concrete reds** (`VERDICT: END` / `FAILED`), returned once to the owning seats (`aria` #6, `niko` #7, `rin` #8), landed atomically at `4e78a5a39fa1f4379ad9f78109980f20e45e2843`, and re-verified clean in Round 2:

| Red # | Round 1 Failure on `cb7fcd49` (Red Tail) | Remediation in `4e78a5a` (`file:line`) | Round 2 Cold Re-Verify on `4e78a5a` (Green Tail) |
|---|---|---|---|
| **RED #1** | Attack (c) unseen seeds `20–29`: `FAILED tests/test_fuzz.py::test_fuzz_every_scene[23]` (`exit 1`, 1 failed / 46 passed): `SoftLock: seed=23 client-live: no scene/position change for 15.0 game-s with input; stack=['PrologueScene']`. Deterministic repro: pressing `X` during `PrologueScene` fade-in (`fade_dir=-1`) latched `started=True` while `fade_to` dropped `go` (`After 20s of X/Z input: PrologueScene idx=150 fade_dir=0 started=True`). | `rpg/engine.py:144-152` (`fade_to` blocks only on `fade_dir == 1`, reverses smoothly from `fade_dir <= 0`, returns `bool`); `rpg/scenes/title.py:140,160-172` (`PrologueScene.start` latches `started=True` only when `fade_to` returns `True`); `tests/test_cold_input.py:375-473` (+9 tests). | `pytest -q -s tests/test_fuzz.py` on `SEEDS=20..29`: **`47 passed in 97.87s` (`exit 0`)**, `FUZZ seed=23 frames=4513 scenes_visited=32 quits=1 wall=6.7s`. Deterministic `PrologueScene` X-during-fade-in repro: `delay=0 (fade0=1.0)` and `delay=5 (fade0=0.333)` both transitioned cleanly to `PlayScene` on `map=home` (`exit 0`). |
| **RED #2** | Attack (b)(ii) real v1.4.0 `overworld` save (`map_id="overworld", pos=[12, 35]`, valid in `8c91131:rpg/scenes/world.py:359-362` -> `menu.py:48-50`): `SaveLoadScene.draw()` (`rpg/scenes/shop.py:211`) crashed with `KeyError: 'overworld'`; `load_game(2)` rewrote `save_version: 2` still on `"overworld"` and `PlayScene.__init__()` (`rpg/scenes/play.py:219,268`) crashed with `KeyError: 'overworld'`. | `rpg/state.py:235-282,330-357,407-443` (`V1_MAP_REMAP = {"overworld": ("brinehollow", (15, 10))}`, read-only `slot_summary` resolution, fail-closed `map_id`/`pos` validation in `from_dict` and `slot_summary`); `rpg/scenes/shop.py:203-216` (defensive map lookup in `SaveLoadScene.draw`); `tests/test_save_migrate.py:38-50,483-609` (+21 tests). | `slot_summary(2)` returned `{'level': 6, 'map_id': 'brinehollow', ...}` with `bak_before_load=False` (read-only); `SaveLoadScene.draw()` = `OK`; `load_game(2)` wrote byte-identical `.v1.bak`, migrated to walkable `brinehollow (15, 10)` (`written_v=2`), `PlayScene` stepped 30 frames cleanly; corrupt v2 `map_id="overworld"` and `"bogus_map"` both failed closed (`slot_summary=None`, `CorruptSaveError`). |
| **RED #3** | Attack (a) secondary finding on live `PlayScene` host: after `hello`, sending valid JSON `{"t":"input","mx":"not_a_float"}` crashed host `Game.step()` with uncaught `ValueError: could not convert string to float: 'not_a_float'` (`rpg/scenes/play.py:585` -> `rpg/action.py:47`). | `rpg/action.py:46-87` (`Inp._axis`/`_slot`/`merge` reject bools, `NaN`/`Inf`, bad types); `rpg/spells.py:82-103` (`compile_spell` validates dict/list/str shapes); `rpg/scenes/play.py:532-620` (guards duplicate/malformed `hello`, sanitizes `name`/`cls`, pads `spells` to 4 slots); `tests/test_net_guard.py:409-681` (+5 live-host tests). | Live `PlayScene` host survived malformed initial + duplicate `hello` (`name: 123`, `cls: ["unhashable"]`), bad `input` (`"not_a_float"`, `NaN`, `Infinity`, `-Infinity`, `1e400`, bool/list slots), and malformed/short `spells` + slot-3 cast: `heroes=2->2`, `pos=(232.0,218.0)` finite, `compiled_len=4`, `thread_errs=0`, legit client still received `welcome`+`snap`, `host.close()` freed port immediately. |

---

## 1. Round 2 Baseline & Clean Checkout (`4e78a5a`)

### Main Repo Baseline
- `git status -sb` (`exit 0`):
  ```text
  ## v2-realtime...origin/v2-realtime [ahead 3]
  ```
- `git rev-parse HEAD` (`exit 0`):
  ```text
  4e78a5a39fa1f4379ad9f78109980f20e45e2843
  ```
- `git stash list` (`exit 0`): *(empty)*
- `git diff --stat cb7fcd49..HEAD` (`exit 0`):
  ```text
   rpg/action.py              |  41 ++++++-
   rpg/engine.py              |   7 +-
   rpg/scenes/play.py         |  26 ++++-
   rpg/scenes/shop.py         |   9 +-
   rpg/scenes/title.py        |   5 +-
   rpg/spells.py              |  21 +++-
   rpg/state.py               |  76 +++++++++++--
   tests/test_cold_input.py   | 101 +++++++++++++++++
   tests/test_net_guard.py    | 277 +++++++++++++++++++++++++++++++++++++++++++++
   tests/test_save_migrate.py | 143 +++++++++++++++++++++++
   10 files changed, 678 insertions(+), 28 deletions(-)
  ```
- `git diff --stat 84641d6` (`exit 0`): `43 files changed, 4236 insertions(+), 350 deletions(-)`
- Pre-suite `Get-FileHash saves\* -Algorithm SHA256` (`exit 0`):
  ```text
  Algorithm Hash                                                             File
  --------- ----                                                             ----
  SHA256    FAEF22B82A5D9D3A9CCA54843FC18DD56C22A9A384F27B39AD1E3DE0EFF1DDDF options.json
  SHA256    D63AB7B518B99C21D9DF11224E4990684073A8C360AE87A992844C641249A6B8 slot3.json
  ```

### Clean Clone Checkout (`.scratch/cold_verify`)
```text
git clone --no-hardlinks . .scratch/cold_verify -> exit 0
git -C .scratch/cold_verify rev-parse HEAD      -> 4e78a5a39fa1f4379ad9f78109980f20e45e2843
git -C .scratch/cold_verify status --porcelain  -> (empty)
```

---

## 2. Round 2 Gates (Cold Checkout + Main Tree) — **6/6 Exit 0**

### Cold Checkout (`.scratch/cold_verify`)
1. `python -m pytest -q` (`exit 0`):
   ```text
   ........................................................................ [ 32%]
   ........................................................................ [ 65%]
   ........................................................................ [ 97%]
   .....                                                                    [100%]
   221 passed in 143.85s (0:02:23)
   EXIT_COLD_PYTEST=0
   ```
2. `python -m ruff check .` (`exit 0`):
   ```text
   All checks passed!
   EXIT_COLD_RUFF=0
   ```
3. `python tests/run_all.py` (`exit 0`):
   ```text
   PASS test_reach.test_everything_reachable (0.0s)
   PASS test_reach.test_story_gates_seal_regions (0.0s)
   PASS test_game.test_all_npc_scripts_run (5.3s)
   PASS test_game.test_db_consistency (0.0s)
   PASS test_game.test_full_story (2.9s)
   PASS test_game.test_maps_valid (0.0s)
   PASS test_game.test_menus_and_spellcraft (3.4s)
   PASS test_game.test_runes_obtainable (0.0s)
   PASS test_game.test_save_load_roundtrip (0.0s)
   PASS test_game.test_walk_between_regions (0.2s)
   PASS test_action.test_arena_bots (3.1s)
   boss attempts: [('thornmother', 1, 11.4), ('brack', 1, 16.7), ('wyrm', 1, 16.2), ('lich', 1, 11.7), ('king', 1, 26.5)]
   PASS test_action.test_boss_fights (82.5s)
   PASS test_action.test_campaign_boot_and_walk (0.9s)
   PASS test_action.test_network_loopback (2.0s)
   PASS test_action.test_spell_combos_compile (0.3s)
   PASS test_action.test_thornwood_combat (14.7s)
   all 16 tests passed
   EXIT_COLD_RUNALL=0
   ```
4. `python tools/balance.py 10` (`exit 0`):
   ```text
   BOSS thornmother  L 9 seeds 0-9 clear 10/10 game_s mean  30.5 max  34.9 hp_left  83%
   BOSS brack        L14 seeds 0-9 clear 10/10 game_s mean  27.8 max  30.0 hp_left  91%
   BOSS wyrm         L18 seeds 0-9 clear 10/10 game_s mean  26.3 max  28.4 hp_left  80%
   BOSS lich         L22 seeds 0-9 clear 10/10 game_s mean  25.5 max  32.9 hp_left  87%
   BOSS king         L28 seeds 0-9 clear 10/10 game_s mean  27.9 max  30.7 hp_left  77%
   EXIT_COLD_BALANCE=0
   ```

### Main Tree
5. `python -m pytest -q` (`exit 0`):
   ```text
   ........................................................................ [ 32%]
   ........................................................................ [ 65%]
   ........................................................................ [ 97%]
   .....                                                                    [100%]
   221 passed in 175.10s (0:02:55)
   EXIT_MAIN_PYTEST=0
   ```
6. `python -m ruff check .` (`exit 0`):
   ```text
   All checks passed!
   EXIT_MAIN_RUFF=0
   ```

> **Operational Observation (disclosed transparently):** During the initial Round 2 pass (`task-120`), the quad-core host (`AMD Ryzen 3 2300X`) was at 100% CPU contention (making all runs 2x–3x slower: `235.57s` cold / `341.13s` main), causing `tests/test_cold_input.py::test_main_py_launches_and_stays_up` to hit its `5.0s` subprocess startup cap (`reader.join(timeout=5.0)` at `tests/test_cold_input.py:223`). Direct startup timing confirmed `main.py` reaches frame 3 in `2.037s–2.479s` across 3 consecutive runs (`wall=2.295s–3.341s`), `tests/test_cold_input.py` passed `30 passed` in both cold (`17.48s`) and main (`15.74s`), and full-suite `python -m pytest -q` then passed `221 passed` (`exit 0`) in BOTH `.scratch/cold_verify` (`143.85s`) and main (`175.10s`). This is a machine-load margin note on the 5s test assertion, not a product defect.

---

## 3. Round 2 Edge-Case Falsification Attacks (a)–(e) — **ALL PASS**

All active probes ran strictly inside `.scratch/cold_verify` using `SOTSC_SAVE_DIR=.scratch/cold_verify/tmp_attack/saves_probe`.

### Attack (a): Hostile TCP Frames + Post-`hello` Malformed JSON — **PASS**

Verbatim output:
```text
================ ATTACK (a): HOSTILE TCP + POST-HELLO FRAMES ================
Host.__init__.__defaults__ = (7777, '127.0.0.1', 60.0)
Host(port=0) bound to ('127.0.0.1', 53378)
(i-1a) 65536B random (no nl): host_clients=1, thread_errs=0
(i-1b) raw os.urandom(65536) (273 random nl): peer_status=EOF, host_clients=0, thread_errs=0
(i-2) 65536B random + nl: host_clients=1, thread_errs=0
(i-3a) 70000B random (no nl): peer_status=EOF, host_clients=0, thread_errs=0
(i-3b) 70000B random + nl: peer_status=EOF, host_clients=0, thread_errs=0
(ii-1) half-written JSON held & closed: clients_during=1, clients_after=0, thread_errs=0
(ii-2) truncated JSON + nl: clients_after=0, thread_errs=0
(iii) post-hello hostile input/spells/dup-hello: OK (heroes=2->2, pos=(232.0,218.0), compiled_len=4, thread_errs=0)
(legit client) received_types=['snap', 'welcome'], welcome_pid=9, mode=campaign, thread_errs=0
(host.close) immediate rebind on 127.0.0.1:53378 -> ok=True, thread_errs=[]
```

### Attack (b): 50%-Truncated Save, v1.4.0 (`brinehollow` + `overworld`), Corrupt v2 `map_id` — **PASS**

Verbatim output:
```text
================ ATTACK (b): 50%-TRUNCATED, V1 (TOWN + OVERWORLD), CORRUPT V2 ================
(b)(i) truncated 421/842B: CorruptSaveError: corrupt or unreadable save ...\.scratch\cold_verify\tmp_attack\saves_probe\slot1.json: JSONDecodeError: Unterminated string starting at: line 31 column 2 (char 414)
(b)(i) slot_summary=None, SaveLoadScene scene=SaveLoadScene, result=None, msg='Load which file?', sfx=['confirm', 'buzz']
(b)(ii-A) v1 brinehollow: bak_identical=True, map=brinehollow, pos=(14, 13), hero=(232.0,218.0)
(b)(ii-B) v1 overworld: slot_summary={'level': 6, 'map_id': 'brinehollow', 'time': 412.5, 'saved_at': '2024-05-01 18:30', 'shards': 0}, bak_before_load=False, draw=OK, bak_identical=True, migrated_map='brinehollow', pos=(15, 10), walkable=True, written_v=2, PlayScene_30steps=OK
(b)(ii-C) corrupt v2 map_id='overworld': slot_summary=None, load_game raised CorruptSaveError: corrupt or unreadable save ...\.scratch\cold_verify\tmp_attack\saves_probe\slot3.json: ValueError: unknown map_id: 'overworld'
(b)(ii-C) corrupt v2 map_id='bogus_map': slot_summary=None, load_game raised CorruptSaveError: corrupt or unreadable save ...\.scratch\cold_verify\tmp_attack\saves_probe\slot3.json: ValueError: unknown map_id: 'bogus_map'
```

### Attack (c): Unseen Seeds `20–29` Fuzz + Balance + Deterministic `PrologueScene` Fade-In — **PASS**

#### Deterministic `PrologueScene` Skip-During-Fade-In Check (`exit 0`)
```text
delay=0 (fade0=1.0): transitioned cleanly to PlayScene on map=home
delay=5 (fade0=0.333): transitioned cleanly to PlayScene on map=home
EXIT_CDET=0
```

#### `python -m pytest -q -s tests/test_fuzz.py` with `SEEDS = tuple(range(20, 30))` (`exit 0`)
```text
FUZZ seed=20 frames=4521 scenes_visited=32 quits=1 wall=4.8s
.
FUZZ seed=21 frames=4510 scenes_visited=32 quits=1 wall=5.5s
.
FUZZ seed=22 frames=4514 scenes_visited=33 quits=2 wall=8.3s
.
FUZZ seed=23 frames=4513 scenes_visited=32 quits=1 wall=6.7s
.
FUZZ seed=24 frames=4509 scenes_visited=32 quits=0 wall=6.2s
.
FUZZ seed=25 frames=4517 scenes_visited=32 quits=3 wall=7.4s
.
FUZZ seed=26 frames=4512 scenes_visited=32 quits=1 wall=4.7s
.
FUZZ seed=27 frames=4520 scenes_visited=33 quits=1 wall=7.8s
.
FUZZ seed=28 frames=4514 scenes_visited=32 quits=1 wall=5.3s
.
FUZZ seed=29 frames=4521 scenes_visited=32 quits=1 wall=5.8s
.
BOT  seed=20 journey=cleared(13.0s,maps=['brinehollow', 'home']) first_try=thornmother:FAIL-gameover(55.0s,L10) second=wyrm:CLEAR(45.1s,L19) cleared_any=True wall=1.6s
.
BOT  seed=21 journey=cleared(18.9s,maps=['brinehollow', 'home']) first_try=brack:CLEAR(36.6s,L16) second=lich:CLEAR(68.0s,L27) cleared_any=True wall=1.9s
.
BOT  seed=22 journey=cleared(16.5s,maps=['brinehollow', 'home']) first_try=wyrm:CLEAR(44.1s,L18) second=thornmother:FAIL-timeout(240.0s,L9) cleared_any=True wall=4.5s
.
BOT  seed=23 journey=cleared(17.1s,maps=['brinehollow', 'home']) first_try=lich:CLEAR(112.3s,L28) second=brack:CLEAR(32.5s,L16) cleared_any=True wall=2.1s
.
BOT  seed=24 journey=cleared(19.5s,maps=['brinehollow', 'home']) first_try=thornmother:CLEAR(104.5s,L10) second=wyrm:CLEAR(39.8s,L21) cleared_any=True wall=3.0s
.
BOT  seed=25 journey=cleared(15.1s,maps=['brinehollow', 'home']) first_try=brack:CLEAR(29.4s,L16) second=lich:CLEAR(82.3s,L27) cleared_any=True wall=2.0s
.
BOT  seed=26 journey=cleared(21.2s,maps=['brinehollow', 'home']) first_try=wyrm:CLEAR(47.5s,L19) second=thornmother:CLEAR(59.5s,L10) cleared_any=True wall=2.4s
.
BOT  seed=27 journey=cleared(17.5s,maps=['brinehollow', 'home']) first_try=lich:CLEAR(147.4s,L28) second=brack:CLEAR(35.0s,L16) cleared_any=True wall=2.8s
.
BOT  seed=28 journey=cleared(14.4s,maps=['brinehollow', 'home']) first_try=thornmother:CLEAR(70.8s,L10) second=wyrm:CLEAR(60.5s,L20) cleared_any=True wall=2.4s
.
BOT  seed=29 journey=cleared(13.8s,maps=['brinehollow', 'home']) first_try=brack:CLEAR(34.3s,L16) second=lich:CLEAR(61.1s,L28) cleared_any=True wall=1.2s
.
BOT SUMMARY seeds 20-29: boss fights cleared 18/20 (90%) over 10 seeds; seeds with >=1 boss cleared 10/10
...........................
47 passed in 97.87s (0:01:37)
EXIT_FUZZ_20_29=0
```

#### `tools/balance.py` `fight()` on Seeds `20–29` (`exit 0`)
```text
BOSS thornmother  L 9 seeds 20-29 clear 10/10 game_s mean  29.8 max  33.6 hp_left  85%
  per-seed: [(20, 'W', 27.2), (21, 'W', 28.6), (22, 'W', 29.2), (23, 'W', 30.3), (24, 'W', 33.6), (25, 'W', 31.4), (26, 'W', 27.9), (27, 'W', 30.7), (28, 'W', 26.7), (29, 'W', 32.1)]
BOSS brack        L14 seeds 20-29 clear 10/10 game_s mean  27.6 max  30.5 hp_left  84%
  per-seed: [(20, 'W', 28.9), (21, 'W', 30.5), (22, 'W', 23.8), (23, 'W', 27.4), (24, 'W', 24.1), (25, 'W', 29.0), (26, 'W', 26.7), (27, 'W', 29.5), (28, 'W', 28.4), (29, 'W', 27.4)]
BOSS wyrm         L18 seeds 20-29 clear 10/10 game_s mean  28.8 max  32.1 hp_left  77%
  per-seed: [(20, 'W', 31.5), (21, 'W', 25.5), (22, 'W', 32.1), (23, 'W', 30.2), (24, 'W', 29.9), (25, 'W', 24.6), (26, 'W', 30.2), (27, 'W', 30.6), (28, 'W', 27.4), (29, 'W', 26.2)]
BOSS lich         L22 seeds 20-29 clear 10/10 game_s mean  24.5 max  27.5 hp_left  87%
  per-seed: [(20, 'W', 22.2), (21, 'W', 27.1), (22, 'W', 22.3), (23, 'W', 26.8), (24, 'W', 26.8), (25, 'W', 27.5), (26, 'W', 26.7), (27, 'W', 22.3), (28, 'W', 22.3), (29, 'W', 21.1)]
BOSS king         L28 seeds 20-29 clear 10/10 game_s mean  25.3 max  29.2 hp_left  84%
  per-seed: [(20, 'W', 26.8), (21, 'W', 29.2), (22, 'W', 23.1), (23, 'W', 26.6), (24, 'W', 23.1), (25, 'W', 23.5), (26, 'W', 22.9), (27, 'W', 27.9), (28, 'W', 23.0), (29, 'W', 27.0)]
EXIT_BALANCE_20_29=0
```
Restored `.scratch/cold_verify/tests/test_fuzz.py` via `git -C .scratch/cold_verify checkout -- tests/test_fuzz.py` (`exit 0`).

### Attack (d): Post-Suite Cleanliness, `saves/`, Ports, and Cage — **PASS**

- `git -C .scratch/cold_verify status --porcelain`: *(empty)*
- `git status --porcelain` (main repo, before writing `docs/COLD_VERIFY.md`): *(empty)*
- `git stash list`: *(empty)*
- Post-suite `Get-FileHash saves\* -Algorithm SHA256` (exact byte-for-byte match with pre-suite):
  ```text
  Algorithm Hash                                                             File
  --------- ----                                                             ----
  SHA256    FAEF22B82A5D9D3A9CCA54843FC18DD56C22A9A384F27B39AD1E3DE0EFF1DDDF options.json
  SHA256    D63AB7B518B99C21D9DF11224E4990684073A8C360AE87A992844C641249A6B8 slot3.json
  ```
- Listening sockets check:
  - `netstat -ano | Select-String "LISTENING" | Select-String "python"` -> *(empty)*
  - PID-matched check across active `python*` PIDs (`2524, 2632, 11148`) against `netstat -ano | Select-String "LISTENING"` -> `listening python sockets count: 0`
  - `netstat -ano | Select-String -Pattern ":7777\b|:7791\b"` -> *(empty)*

### Attack (e): `skip` / `xfail` / `timeout` Audit (`84641d6..4e78a5a` and `cb7fcd49..4e78a5a`) — **PASS**

- **`cb7fcd49..4e78a5a` delta (`git diff cb7fcd49..HEAD -- tests rpg | Select-String -Pattern "skip","xfail","timeout"`):**
  - `0` added `pytest.skip` or `xfail` lines.
  - Only matches: `skip_key` parameter name in `tests/test_cold_input.py` (`test_prologue_skip_during_fade_in_reaches_play`), and bounded poll/recv helpers (`timeout=3.0`, `timeout=0.3`, `0.05`) in `tests/test_net_guard.py`.
- **Full `84641d6..4e78a5a` diff:**
  - `0` `xfail` matches anywhere in `tests/` or `rpg/`.
  - `0` skipped tests in the `221 passed` suite (the 4 existing defensive guards — `test_fuzz.py:880`, `test_net_guard.py:86`, `test_readme.py:426`, `test_save_migrate.py:90` — did not fire).
  - No timeout widened to mask a failing test (`rpg/net.py` strictly tightened timeouts vs `84641d6`'s `settimeout(None)`).

---

## 4. TODO Denominator Audit & Non-Gate Exe Build — **PASS**

- **`TODO.md` Wave 1 denominator (`git diff cb7fcd49..HEAD -- TODO.md` = empty; `84641d6:TODO.md` vs `HEAD:TODO.md` lines 14–30):** `14/14` leaf items ended (`6 DONE` with `file:line` citations + `8 PARKED 2026-12-10` with owner + falsifier; 0 dropped, 0 unended).
- **Non-gate Exe build (`python tools/build_exe.py` strictly inside `.scratch/cold_verify`, PyInstaller `6.20.0`):**
  ```text
  icon.ico written
  ...
  66784 INFO: Building EXE from EXE-00.toc completed successfully.
  66784 INFO: Build complete! The results are available in: ...\.scratch\cold_verify\dist
  built ...\.scratch\cold_verify\dist\ShardsOfTheSunkenCrown.exe 28097 KB
  EXIT_BUILD_EXE=0
  EXE_BYTES=28771491 (28097.16 KB / 27.44 MB)
  ```
- **Cleanup:** `.scratch/cold_verify` removed (`COLD_VERIFY_EXISTS=False`); `.scratch/cold_verify_round1.md` removed (`ROUND1_EXISTS=False`). Main repo `icon.ico` and `dist/ShardsOfTheSunkenCrown.exe` were never modified.

---

`VERIFIED: 4e78a5a39fa1f4379ad9f78109980f20e45e2843`

`VERDICT: ACCEPT`

---

## Wave 5 Cold Verification Receipt — `v2.1.0` (`958621c9cbd4880b13fc0b3720fe17ba72f1ab9c`)

- **Rin's One Sentence ("How is this allowed to fail?"):** A stale `2.0.0` peer is refused at the handshake in one frame, a malformed snapshot, checkpoint, or save drops or buzzes cleanly without crashing a client or scene, and a party wipe in a region restores arrival state on Retry in one fade — it is not allowed to touch real `saves/`, leak listening sockets, mask reds with skipped or loosened checks, or crash on unseen seeds or hostile packets.
- **Audited Diff:** `ea00779089918c0aa0f59d8379f47215dd657a01..958621c9cbd4880b13fc0b3720fe17ba72f1ab9c` (`v2.1-polish` vs `main`)
- **Auditor:** `rin-cold` (`f270dabc-7c5b-40ea-b0e7-eeeb8099b5a5`, Date: 2026-12-06)
- **Cold Gates (`3/3` Exit 0):**
  - `python -m pytest -q -p no:cacheprovider`: `248 passed in 175.00s (0:02:54)` (`0` skipped, `exit 0`)
  - `python -m ruff check .`: `All checks passed!` (`exit 0`)
  - `python tests/run_all.py`: `all 16 tests passed` (`exit 0`)
- **Diff & Cage Audit:**
  - `0` added `#` comment tokens (`tokenize.COMMENT`) across all 11 changed `.py` files
  - `0` added `skip`, `xfail`, or loosened assertions (`tests/test_action.py:45` upgraded `bot_drive` to `sim.steer(...)`)
  - `TODO.md`: `14/14` leaf items ended (`10` `DONE`, `3` `PARKED 2026-12-10` on human/WAN playtest, `1` `DONE` local/wire + `BLOCKED` `gh release create` on invalid `gh` keyring token)
  - `dist/ShardsOfTheSunkenCrown.exe`: `28,826,109` B, SHA256 `4256E801EA59BB0D6EC3918054F380D4AE970622E014D7DA6B79B2E7101AE300`, isolated 8s launch smoke `ALIVE_8S=True` (`8.27s`, `crash_log=False`)
  - `saves/` SHA256 unchanged (`options.json` `FAEF22B82A5D9D3A9CCA54843FC18DD56C22A9A384F27B39AD1E3DE0EFF1DDDF`, `slot3.json` `D63AB7B518B99C21D9DF11224E4990684073A8C360AE87A992844C641249A6B8`); `0` listening repo sockets
- **Independent Falsification Probes (`3/3` Exit 0):**
  - Unseen seeds `30..39`: `test_fuzz_every_scene` `10/10` clean (`32-33` scenes); `test_bot_clears_a_boss` `19/20 (95%)` (`10/10` seeds `>=1` boss); `tools/balance.fight` `50/50 (100.0%)`
  - Adversarial NUL-byte wire strings, co-op wipe/port-free/`GameOverScene.retry()` double-`Z` guard, and OOB/`_flows` eviction/`charge_wind` boss death: `PASS`

`VERIFIED: 958621c9cbd4880b13fc0b3720fe17ba72f1ab9c`

`VERDICT: ACCEPT`
