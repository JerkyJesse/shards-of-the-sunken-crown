# Scorecard: v2-realtime repair lane

Measured by Elo Star (measurement seat), 2026-12-04, all in the frozen worktree `.scratch/baseline` (HEAD 84641d6, no tracked edits; only an untracked `tools/balance_v2.py` that the coordinator dropped in, not imported by any test). Raw logs: `.scratch/elo/logs/`. Harnesses: `.scratch/elo/boss_seeds.py`, `.scratch/elo/arena_score.py`, `.scratch/elo/run_all.ps1`.
Wall seconds are machine-load dependent: other seats were running pytest on the same box during parts of this pass. Game seconds (steps x 1/30) are not load dependent.

## Environment
Env: Windows-10-10.0.19045-SP0 | Python 3.11.9 (MSC v.1938 64-bit) | pygame 2.6.1 (SDL 2.28.4, IS_CE=False) | pytest 8.3.3 | ruff 0.15.12 | pyinstaller 6.20.0 (versions per Mei, #13; no pins in the repo).

## BASELINE (84641d6): 16 collected, 16 passed, 0 failed, 0 skipped
Whole suite, `python -m pytest -q --durations=0 -p no:cacheprovider` in `.scratch/baseline`:

| run | result | pytest wall | shell wall |
|---|---|---|---|
| coordinator, 2026-12-03 22:05 (no `-p no:cacheprovider`) | 16 passed | 55.54s | 58.16s |
| Elo run 1 (`logs/suite_1.log`) | 16 passed | 46.39s | 49.70s |
| Elo run 2 (`logs/suite_2.log`) | 16 passed | 55.74s | 58.98s |

No test disagrees between the 3 whole-suite runs. But see RED below: `test_arena_bots` failed once in isolation.

### The three named gate tests
Command: `python -m pytest -q --durations=0 -p no:cacheprovider tests/test_game.py::test_full_story tests/test_reach.py::test_everything_reachable tests/test_reach.py::test_story_gates_seal_regions` (`logs/story.log`): `3 passed in 7.69s`.
- `test_full_story`: PASS, 3.56s (this run); 2.23s and 2.07s in suite runs 1 and 2; 2.03s in the coordinator run.
- `test_everything_reachable`: PASS, under 0.005s (hidden by `--durations`) in every run.
- `test_story_gates_seal_regions`: PASS, 0.01s in every run.

### Boss clear rate: `test_boss_fights` setup, seeds 0-9, ONE attempt per seed
Command, from `.scratch/baseline`: `python ../elo/boss_seeds.py 0 9` (`logs/boss_seeds_B.log`; run A, `logs/boss_seeds.log`, is the same harness before I added the fight-start marker).
Setup is the test's own: levels 9/14/18/22/28, parties, gear, `hi_potion` x12, `random.seed(seed)`, `bot_drive` 150s, then up to 600 settle steps.
Fight length = game steps from the first step with live enemies until the boss flag is set, times dt (1/30). Wall = test `t0` to the end of the settle loop.
The test itself gets 3 attempts with seeds 0,1,2 per boss (tests/test_action.py:122-165), so it passes whenever any one of them clears.

| boss | level | clears (seeds 0-9) | fight game-s mean | fight game-s max | wall s mean | wall s max |
|---|---|---|---|---|---|---|
| thornmother | 9 | 10/10 | 4.63 | 5.07 | 6.16 | 7.53 |
| brack | 14 | 10/10 | 2.82 | 3.20 | 7.10 | 8.23 |
| wyrm | 18 | 10/10 | 5.27 | 5.83 | 6.50 | 6.96 |
| lich | 22 | 10/10 | 9.70 | 13.10 | 5.83 | 6.25 |
| king | 28 | 10/10 | 11.05 | 14.30 | 12.82 | 13.13 |

- 50/50 clears. Every boss falls in under 15 game seconds (TODO 2a: "bosses may be too easy" is confirmed by number).
- Game-seconds reproduce the coordinator's `tools/balance.py 10` numbers (e.g. king 11.0/14.3, lich 9.7/13.1). They are also seed-deterministic: run A's `since_t0_s` for king seed 9 equals run B's, 12.97s.
- Run A (no fight-start marker; time counted from `t0`, so it includes the intro dialogue): thornmother 4.83/5.27, brack 3.02/3.40, wyrm 6.64/7.20, lich 9.90/13.30, king 11.38/14.63 (mean/max). Also 10/10 each.
- Wall seconds in run B ran 5.8-12.8s per fight because aria was running tests at the same time. Run A's wall means were 7.57/10.03/9.98/7.63/4.68s. Treat wall as noisy.
- The bot keeps driving for the full 150 game-s after the boss dies (`total_game_s` is about 150-151 in the logs), so the cost of the test is mostly the post-win idle.

### `test_arena_bots`: RED (flaky)
- Total score (probe `python ../elo/arena_score.py`, same body as the test, 3 runs, `logs/arenascore_*.log`): `[4, 1, 0]` total 5; `[1, 4, 0]` total 5; `[2, 1, 0]` total 3. The test needs total >= 1.
- Pytest, 3 runs of `python -m pytest -q -s --durations=0 -p no:cacheprovider tests/test_action.py::test_arena_bots`: run 1 PASS (5.46s), run 2 PASS (2.42s), **run 3 FAIL** (1.58s, `logs/arena_3.log`).
- Failure tail, pasted:
```
rpg\action.py:1042: ZeroDivisionError
tests\test_action.py:190: / rpg\engine.py:180: in step / rpg\scenes\play.py:461: in update / rpg\action.py:684: in step
>                   nx, ny = norm(p.vx / spd * (1 - k) + dx * k, p.vy / spd * (1 - k) + dy * k)
E                   ZeroDivisionError: float division by zero
FAILED tests/test_action.py::test_arena_bots - ZeroDivisionError: float divis...
1 failed in 4.14s
```
- Cause (read from code): `step_projectiles` homing branch, `spd = math.hypot(p.vx, p.vy)` is 0 for a stationary projectile and the next line divides by it. The test is unseeded (it never calls `random.seed`), so the failure is intermittent.
- Rate over my later isolated reruns, 20 more runs one at a time (`pytest ... tests/test_action.py::test_arena_bots`): 0/20 failed. Over all 25 pytest executions of this test I made (3 + 2 inside the whole-suite runs + 20), 1 failed. Rarely reproduces, but under the house rule a flaky test is red.

### `test_network_loopback`: PASS 3/3
Command (alone, port 7791, never in parallel with myself): `python -m pytest -q --durations=0 -p no:cacheprovider tests/test_action.py::test_network_loopback`, 3 runs: PASS 0.70s, PASS 0.76s, PASS 0.97s (`logs/net_1..3.log`). Also PASS in both whole-suite runs (1.12s and 0.65s, per-test table below).

### Whole-suite per-test wall (`--durations=0`, call phase)
| test | coordinator | Elo run 1 | Elo run 2 |
|---|---|---|---|
| test_action::test_boss_fights | 43.36s | 33.25s | 43.00s |
| test_action::test_thornwood_combat | 3.04s | 3.26s | 2.96s |
| test_action::test_arena_bots | 1.54s | 1.49s | 1.57s |
| test_action::test_network_loopback | 0.67s | 1.12s | 0.65s |
| test_action::test_campaign_boot_and_walk | 0.34s | 0.25s | 0.43s |
| test_action::test_spell_combos_compile | 0.12s | 0.13s | 0.12s |
| test_game::test_all_npc_scripts_run | 2.61s | 2.81s | 3.21s |
| test_game::test_full_story | 2.03s | 2.23s | 2.07s |
| test_game::test_menus_and_spellcraft | 0.59s | 0.67s | 0.59s |
| test_game::test_walk_between_regions | 0.08s | 0.16s | 0.08s |
| test_game::test_save_load_roundtrip | 0.01s | 0.01s | hidden (<0.005s) |
| test_reach::test_story_gates_seal_regions | 0.01s | 0.01s | 0.01s |
| test_reach (everything_reachable), test_game (maps_valid, runes_obtainable, db_consistency) | <0.005s | <0.005s | <0.005s |

Wall seconds per module (sum of the listed call durations; the hidden sub-0.005s ones add nothing visible):
| module | coordinator | Elo run 1 | Elo run 2 |
|---|---|---|---|
| test_action.py | 49.07s | 39.50s | 48.73s |
| test_game.py | 5.32s | 5.88s | 5.95s |
| test_reach.py | 0.01s | 0.02s | 0.01s |

`test_boss_fights` is 72-78% of the suite time. Its spread (33s to 43s) is load, not game time: all the fights are seed-deterministic.

Suite tails, pasted (run 2, `logs/suite_2.log`): `16 passed in 55.74s`. Run 1: `16 passed in 46.39s`.

## RED / flaky findings
1. RED (flaky): `test_arena_bots`, 1 failure in 25 pytest executions, ZeroDivisionError at `rpg/action.py:1042`. The cause is identified above; it was reported on the board as #16.
2. Nothing else disagreed between runs. All 16 tests passed in both whole-suite runs, the 3 named gate tests passed, `test_network_loopback` passed 3/3, and the boss bot cleared 50/50.

## TODO count (the denominator for the pack)
`TODO.md` at 84641d6, "Next steps" lines 14-30: 8 numbered items, 14 leaf lines: 1 ; 2a boss balance, 2b Thornwood L1 speed, 2c MP regen/costs/XP_MULT ; 3 hand playtest ; 4a CLASSES skill tables + SkillsPanel + "Next skill", 4b bombs/smoke bomb ; 5a client shops/inv/equip, 5b client dialogue, 5c guest saves, 5d warp wait-for-party ; 6 network hardening ; 7 docs/README/screenshots/balance.py ; 8 build and publish.

## After Wave 1

Measured by the coordinator on 2026-12-04 in the live tree (v2-realtime working copy, base 84641d6 plus the Wave 1 edits), with the same environment as above.

| item | baseline (84641d6) | after Wave 1 | seeds / command |
|---|---|---|---|
| whole suite | 16 passed in 55.54s, 46.39s, 55.74s | 16 passed in 42.95s, then 16 passed in 39.17s | `python -m pytest -q --durations=0 -p no:cacheprovider` |
| ruff | Found 12 errors, exit 1 | All checks passed!, exit 0 | `python -m ruff check .` (ruff 0.15.12 defaults; no config) |
| `test_full_story` | PASS 2.03s | PASS 1.73s | suite run 1 |
| `test_everything_reachable` | PASS <0.005s | PASS 0.01s | suite run 1 |
| `test_story_gates_seal_regions` | PASS 0.01s | PASS 0.01s | suite run 1 |
| `test_boss_fights` | PASS 43.36s | PASS 32.29s | suite run 1; the test uses seeds 0,1,2 |
| boss clear, thornmother L9 | 10/10, 4.6 / 5.1 game-s | 10/10, 30.5 / 34.9 game-s, hp_left 83% | `python tools/balance.py 10`, seeds 0-9, 1 attempt each |
| boss clear, brack L14 | 10/10, 2.8 / 3.2 | 10/10, 27.8 / 30.0, 91% | same |
| boss clear, wyrm L18 | 10/10, 5.3 / 5.8 | 10/10, 26.3 / 28.4, 80% | same |
| boss clear, lich L22 | 10/10, 9.7 / 13.1 | 10/10, 25.5 / 32.9, 87% | same |
| boss clear, king L28 | 10/10, 11.0 / 14.3 | 10/10, 27.9 / 30.7, 77% | same |
| `test_arena_bots` | RED (flaky): 1 fail in 25, ZeroDivisionError `rpg/action.py:1042` | 10/10 isolated PASS (2.15-2.26s) plus 2/2 suite PASS; cause guarded at `rpg/action.py:1056` | unseeded; `pytest tests/test_action.py::test_arena_bots` x10 |
| `test_network_loopback` | PASS 3/3 | PASS 2/2 (suite runs) | port 7791 |
| tests write to real `saves/` | RED: slot3.json and options.json rewritten (rin, #15) | none: hashes identical before and after (rin, #20) | `SOTSC_SAVE_DIR` temp dir, `rpg/settings.py:49`, `tests/helpers.py:8` |
| TODO.md | 0/14 leaves ended | 14/14: 6 DONE (1, 2a, 2b, 4a, 4b, 7), 8 PARKED 2026-12-10 (2c, 3, 5a-5d, 6, 8) | `TODO.md:14-30` |

Boss game-s cells are mean / max over winning seeds. Game seconds are load independent; wall seconds are not.

## After Wave 2

Measured by Elo Star (measurement seat) on 2026-12-05 in the live tree (`v2-realtime` working copy, `HEAD cdeb2d9` plus uncommitted Wave 2 edits across 9 tracked files and 6 new files: `requirements.txt` and the 5 new `tests/test_*.py` suites), after every Wave 2 seat (`rin`, `niko`, `yui`, `aria`, `mei`, `mechapip`) posted `[done]`, with `SDL_VIDEODRIVER=dummy`, `SDL_AUDIODRIVER=dummy`, and the same environment as above. Raw logs: `.scratch/elo/logs/w2*`. Seed-range harness: `.scratch/elo/balance_range.py` (wraps `tools/balance.fight` without editing `tools/`).

Machine-load caveat: wall seconds are load dependent. On the idle box after all seats parked, the 186-test suite completed in **106.72s** and **100.87s** pytest wall (108.62s and 103.16s shell wall); an earlier run while seats ran mutation harnesses in parallel took **185.59s** (`logs/w2_suite_1.log`). Game seconds (`steps * 1/30`) are seed-deterministic and load independent.

| item | baseline (84641d6) | after Wave 1 (cdeb2d9) | after Wave 2 | after Wave 2 (seeds 10-19) | seeds / command |
|---|---|---|---|---|---|
| whole suite | 16 passed in 55.54s, 46.39s, 55.74s | 16 passed in 42.95s, then 16 passed in 39.17s | 186 passed in 106.72s, then 186 passed in 100.87s (shell 108.62s, 103.16s; 185.59s under parallel load) | — | `python -m pytest -q --durations=0 -p no:cacheprovider` |
| ruff | Found 12 errors, exit 1 | All checks passed!, exit 0 | All checks passed!, exit 0 (0.17s shell) | — | `python -m ruff check .` |
| `test_full_story` | PASS 2.03s | PASS 1.73s | PASS 1.73s (1.86s in isolated 3-gate run: `3 passed in 2.79s`) | — | suite run 1 (`w2_final_suite_1.log`) & `w2_final_gates.log` |
| `test_everything_reachable` | PASS <0.005s | PASS 0.01s | PASS <0.005s (0.01s in isolated 3-gate run) | — | suite run 1 & `w2_final_gates.log` |
| `test_story_gates_seal_regions` | PASS 0.01s | PASS 0.01s | PASS 0.01s (0.01s in isolated 3-gate run) | — | suite run 1 & `w2_final_gates.log` |
| `test_boss_fights` | PASS 43.36s | PASS 32.29s | PASS 31.21s | — | suite run 1; the test uses seeds 0,1,2 |
| boss clear, thornmother L9 | 10/10, 4.6 / 5.1 game-s | 10/10, 30.5 / 34.9 game-s, hp_left 83% | 10/10, 30.5 / 34.9 game-s, hp_left 83% | 10/10, 32.3 / 40.5 game-s, hp_left 86% | `python tools/balance.py 10` (0-9); `python .scratch/elo/balance_range.py 10 19` (10-19) |
| boss clear, brack L14 | 10/10, 2.8 / 3.2 | 10/10, 27.8 / 30.0, 91% | 10/10, 27.8 / 30.0, 91% | 10/10, 27.9 / 30.0, 87% | same |
| boss clear, wyrm L18 | 10/10, 5.3 / 5.8 | 10/10, 26.3 / 28.4, 80% | 10/10, 26.3 / 28.4, 80% | 10/10, 27.7 / 32.0, 90% | same |
| boss clear, lich L22 | 10/10, 9.7 / 13.1 | 10/10, 25.5 / 32.9, 87% | 10/10, 25.5 / 32.9, 87% | 10/10, 26.1 / 32.4, 86% | same |
| boss clear, king L28 | 10/10, 11.0 / 14.3 | 10/10, 27.9 / 30.7, 77% | 10/10, 27.9 / 30.7, 77% | 10/10, 27.4 / 29.9, 82% | same |
| boss clear, total (falsifier) | 50/50 (100%) | 50/50 (100%) | 50/50 (100%) | 50/50 (100%), delta 0.0 pp — PASS | falsifier: 10-19 clear rate >10 pp below 0-9 fails wave |
| `test_arena_bots` | RED (flaky): 1 fail in 25, ZeroDivisionError `rpg/action.py:1042` | 10/10 isolated PASS (2.15-2.26s) plus 2/2 suite PASS; cause guarded at `rpg/action.py:1056` | 10/10 isolated PASS (1.99-2.43s) plus 2/2 suite PASS (1.82s in run 1) | — | unseeded; `python -m pytest -q -p no:cacheprovider tests/test_action.py::test_arena_bots` x10 |
| `test_network_loopback` | PASS 3/3 | PASS 2/2 (suite runs) | 3/3 isolated PASS (1.39-1.99s) plus 2/2 suite PASS (0.61s in run 1) | — | port 7791; isolated x3 + suite runs 1 & 2 |
| tests write to real `saves/` | RED: slot3.json and options.json rewritten (rin, #15) | none: hashes identical before and after (rin, #20) | none: SHA256 identical before and after all runs (`options.json` `FAEF22B8...DDDF`, `slot3.json` `D63AB7B5...A6B8`) | — | `Get-FileHash saves/* -Algorithm SHA256` (`w2_final_saves_before.txt`, `w2_final_saves_after.txt`) |
| TODO.md | 0/14 leaves ended | 14/14: 6 DONE (1, 2a, 2b, 4a, 4b, 7), 8 PARKED 2026-12-10 (2c, 3, 5a-5d, 6, 8) | unchanged (14/14 leaves ended) | — | `TODO.md:14-30` |
| `test_net_guard` (new, rin) | — | — | PASS: 32 passed in 5.02s (shell 6.96s; suite call sum 4.07s) | — | `python -m pytest -q -p no:cacheprovider tests/test_net_guard.py` |
| `test_save_migrate` (new, niko) | — | — | PASS: 33 passed in 1.27s (shell 3.32s; suite call sum 0.53s) | — | `python -m pytest -q -p no:cacheprovider tests/test_save_migrate.py` |
| `test_fuzz` (new, yui) | — | — | PASS: 47 passed in 43.45s (shell 45.47s; suite call sum 44.78s) | 19/20 (95.0%) stricter New-Story BFS bot fights (seed 15 lich 240s timeout; 10/10 seeds clear >=1 boss) | `python -m pytest -q -p no:cacheprovider tests/test_fuzz.py` (drives seeds 10-19 across 32 required scene/panel states) |
| `test_cold_input` (new, aria) | — | — | PASS: 21 passed in 12.99s (shell 15.48s; suite call sum 11.71s) | — | `python -m pytest -q -p no:cacheprovider tests/test_cold_input.py` |
| `test_readme` (new, mei) | — | — | PASS: 37 passed in 4.01s (shell 5.82s; suite call sum 3.10s) | — | `python -m pytest -q -p no:cacheprovider tests/test_readme.py` |

### Falsifier check (seeds 10-19 vs 0-9)
- `tools/balance.py` `fight()` harness (identical party levels, gear, `hi_potion` x12, and 150 game-s cap): **50/50 (100%)** on seeds 0-9 (`w2b_balance_0_9.log`) vs **50/50 (100%)** on unseen seeds 10-19 (`w2b_balance_10_19.log`). Delta is **0.0 percentage points**; mean fight lengths stay within 0.1-1.8 game-s per boss (thornmother +1.8s, wyrm +1.4s, lich +0.6s, brack +0.1s, king -0.5s).
- `tests/test_fuzz.py` stricter end-to-end New-Story BFS bot (real key inputs, 240 game-s cap, two rotated bosses per seed on seeds 10-19): **19/20 (95.0%)** fights cleared (single miss: seed 15 `lich` timeout at 240.0 game-s; 10/10 seeds clear at least one boss).
- **Verdict**: clear rate on seeds 10-19 is **not** more than 10 points below seeds 0-9 (0.0 pp delta on the `balance.py` harness; -5.0 pp against 100% even on the stricter BFS journey bot). **The wave passes the falsifier.**

### Whole-suite per-module wall (`--durations=0`, call phase, `w2_final_suite_1.log`)
| module | tests | call-phase sum | share of call sum (105.30s) |
|---|---|---|---|
| `test_fuzz.py` | 47 | 44.78s | 42.5% |
| `test_action.py` | 6 | 36.65s | 34.8% |
| `test_cold_input.py` | 21 | 11.71s | 11.1% |
| `test_game.py` | 8 | 4.45s | 4.2% |
| `test_net_guard.py` | 32 | 4.07s | 3.9% |
| `test_readme.py` | 37 | 3.10s | 2.9% |
| `test_save_migrate.py` | 33 | 0.53s | 0.5% |
| `test_reach.py` | 2 | 0.01s | <0.1% |

Suite tails, pasted:
- Idle run 1 (`logs/w2_final_suite_1.log`):
```
........................................................................ [ 38%]
........................................................................ [ 77%]
..........................................                               [100%]
...
0.01s call     tests/test_cold_input.py::test_save_options_is_atomic
0.01s call     tests/test_save_migrate.py::test_failed_replace_keeps_old_slot_and_cleans_tmp
0.01s setup    tests/test_save_migrate.py::test_save_fsyncs_before_replace
0.01s setup    tests/test_save_migrate.py::test_wrong_shape_raises_named_error[{"party": [{}], "inventory": {}}]

(409 durations < 0.005s hidden.  Use -vv to show these durations.)
186 passed in 106.72s (0:01:46)
```
- Idle run 2 (`logs/w2_final_suite_2.log`): `(420 durations < 0.005s hidden.  Use -vv to show these durations.)` / `186 passed in 100.87s (0:01:40)`.

## After Wave 4

Measured on 2026-12-05 on branch `v2-realtime` (base `7415f9f` plus Wave 4 co-op, smoothing, probe, remediation, and v2.0.0 release prep edits), with `SDL_VIDEODRIVER=dummy`, `SDL_AUDIODRIVER=dummy`, Python 3.11.9, pygame 2.6.1, pytest 8.3.3, ruff 0.15.12.

| item | result | command |
|---|---|---|
| whole suite | `229 passed in 111.00s (0:01:51)` (221 prior + 8 `tests/test_coop.py`) | `python -m pytest -q` |
| ruff | `All checks passed!`, exit 0 | `python -m ruff check .` |
| legacy runner | `all 16 tests passed`, exit 0 | `python tests/run_all.py` |
| boss clear (seeds 0-9) | `50/50 (100%)` — thornmother 30.5/34.9, brack 27.8/30.0, wyrm 26.3/28.4, lich 25.5/32.9, king 27.9/30.7 game-s | `python tools/balance.py 10` |
| saves isolation | SHA256 identical (`options.json` `FAEF22B8...DDDF`, `slot3.json` `D63AB7B5...A6B8`) | `Get-FileHash saves/* -Algorithm SHA256` |

### MP regen probe (`python tools/mp_probe.py 10`, XP-locked L10, real seeded Thornwood spawns, exact 30.0s window `[30s, 60s)`)
| hero & spell | MP cost | seeds | min (/5s) | mean (/5s) | note |
|---|---:|---|---:|---:|---|
| `kael_fire_bolt_4mp` | 4 | 0-9 | 1.17 | 1.30 | Warrior default bolt (`0.96 MP/s`) clears `>= 1.0/5s` |
| `kael_seeking_bolt_6mp` | 6 | 0-9 | 0.67 | 0.78 | Crafted modded bolt on Warrior `< 1.0/5s`; MP regen left unchanged (bumping to `1.05+0.02*mp` regressed `test_fuzz` seeds 10-19 boss clear rate from `19/20` to `16/20`), so TODO 2c remains PARKED for human playtest |
| `lyra_fire_nova_8mp` | 8 | 0-9 | 0.00 | 0.30 | Solo Mage in melee Nova range KO'd on several seeds; surviving seeds 0 & 8 hit `1.17/5s` (`1.70 MP/s`) |

### Snapshot size and bandwidth (`python tools/net_measure.py`, live 60 FPS `DT=1/60`, 20 Hz, 10.0 game-s, `snaps=200`, zero warps)
| map | address | clients | snaps | mean bytes | max bytes | per-client B/s | total host B/s |
|---|---|---:|---:|---:|---:|---:|---:|
| `brinehollow` | `127.0.0.1` | 1 | 200 | 593.6 | 778 | 11,872.9 | 11,872.9 |
| `brinehollow` | `192.168.86.137` | 1 | 200 | 593.7 | 779 | 11,873.4 | 11,873.4 |
| `thornwood` | `127.0.0.1` | 1 | 200 | 1,473.0 | 1,748 | 29,459.4 | 29,459.4 |
| `thornwood` | `192.168.86.137` | 1 | 200 | 1,477.0 | 1,752 | 29,539.4 | 29,539.4 |
| `thornwood` | `127.0.0.1` | 3 | 200 | 1,581.5 | 2,237 | 31,630.2 | 94,369.5 |
| `thornwood` | `192.168.86.137` | 3 | 200 | 1,581.5 | 2,237 | 31,630.2 | 94,369.5 |

## After Wave 5 (v2.1.0 Final Update)

Measured on 2026-12-06 on branch `v2.1-polish` (`1d1c2b0` plus Wave 5 v2.1.0 polish, wire hardening, `VERSION = "2.1.0"` at `rpg/settings.py:6`, and `dist/ShardsOfTheSunkenCrown.exe`), capturing `CHARGE_WIND = 0.45` (`rpg/action.py:16,1109-1113,1159-1164`), `flow_to`/`steer` wall pathfinding (`rpg/action.py:431-501,1002,1091,1100,1123`), `snapshot` flag bit `32` (`rpg/action.py:1258`), and `hud_for` `"aim"` (`rpg/action.py:1284-1288`), with `SDL_VIDEODRIVER=dummy`, `SDL_AUDIODRIVER=dummy`, Python 3.11.9, pygame 2.6.1, pytest 8.3.3, ruff 0.15.12, pyinstaller 6.20.0. Raw Round 1 logs: `.scratch/elo/logs/v21_*`.

### Gates & Suite Denominator (`v2.1-polish` -> `v2.1.0`)
| item | Round 1 baseline (`1d1c2b0`) | Round 2 post-build (`v2.1.0`) | command |
|---|---|---|---|
| whole suite | `238 passed in 133.05s (0:02:13)` (coordinator pre-descent: `238 passed in 122.44s`), exit 0 | `248 passed` (`238` + `2` `test_polish` (`yui`) + `3` `test_coop` (`niko`) + `5` `test_net_guard` (`rin`)); `bot_drive` in `tests/test_action.py:45` upgraded to `sim.steer` resolving 9/200 tree-stuck Thornwood seeds | `python -m pytest -q -p no:cacheprovider` |
| ruff | `All checks passed!`, exit 0 | `All checks passed!`, exit 0 | `python -m ruff check .` |
| `saves/` isolation | SHA256 identical (`options.json` `FAEF22B82A5D9D3A9CCA54843FC18DD56C22A9A384F27B39AD1E3DE0EFF1DDDF`, `slot3.json` `D63AB7B518B99C21D9DF11224E4990684073A8C360AE87A992844C641249A6B8`) | SHA256 identical before and after all Round 2 + rebuild checks | `Get-FileHash saves\* -Algorithm SHA256` |
| exe & screenshots (`aria`) | — | `11` `docs/*.png` regenerated, `icon.ico` `1,777 B`, `dist/ShardsOfTheSunkenCrown.exe` `28,826,109 B` (`28,150 KB`, SHA256 `4256E801...AE300`), `ALIVE_8S=True` (`8.06s`, zero `crash.log`), `tests/run_all.py` `16/16` | `python tools/screenshots.py`; `python tools/build_exe.py`; `python tests/run_all.py` |

### Boss Balance & Wall-Pathfinding Audit (`tools/balance.py 10` seeds 0-9 vs `.scratch/elo/balance_range.py 10 19` unseen seeds 10-19)
Measured on `1d1c2b0` (subsequent `yui` diff in `rpg/action.py:684-705,1283-1288` extracted `aim_target` and added `"aim"` to `hud_for` with zero combat, movement, or AI changes).

| boss | level | Wave 4 (0-9) | v2.1 seeds 0-9 (clear, mean/max game-s, hp_left) | v2.1 seeds 10-19 unseen (clear, mean/max game-s, hp_left) | note |
|---|---:|---|---|---|---|
| `thornmother` | 9 | 10/10, 30.5 / 34.9, 83% | 10/10, 30.7 / 39.4, 77% | 10/10, 31.7 / 50.4, 84% | seed 18 max 50.4 game-s |
| `brack` | 14 | 10/10, 27.8 / 30.0, 91% | 10/10, 26.2 / 29.3, 89% | 10/10, 26.1 / 28.9, 88% | faster mean (-1.6s vs Wave 4) |
| `wyrm` | 18 | 10/10, 26.3 / 28.4, 80% | 10/10, 25.8 / 28.3, 83% | 10/10, 26.0 / 28.6, 83% | flat across halves |
| `lich` | 22 | 10/10, 25.5 / 32.9, 87% | **9/10**, 29.5 / 34.9, 74% | 10/10, 28.9 / 35.0, 75% | seed 3 wiped at 41.1 game-s (`hp_left 0%`); `test_boss_fights` seeds 0-2 cleared (24.8, 29.4, 29.7s) |
| `king` | 28 | 10/10, 27.9 / 30.7, 77% | 10/10, 27.3 / 31.3, 86% | 10/10, 28.3 / 34.4, 79% | clears 20/20 across both halves |
| **total (falsifier)** | — | **50/50 (100.0%)** | **49/50 (98.0%)** | **50/50 (100.0%)** | **delta +2.0 pp** (10-19 is not >10 pp below 0-9: **PASS**) |

### MP Regen Probe on v2.1 (`python tools/mp_probe.py 10`, XP-locked L10, Thornwood spawns with `flow_to`/`steer`, `[30s, 60s)`)
Measured on `1d1c2b0` (`rpg/action.py:871` MP regen unchanged across Wave 5 edits).

| hero & spell | MP cost | seeds | min (/5s) | mean (/5s) | Wave 4 mean (/5s) | note |
|---|---:|---|---:|---:|---:|---|
| `kael_fire_bolt_4mp` | 4 | 0-9 | 1.17 | 1.58 | 1.30 | Warrior default bolt clears `>= 1.0/5s` across all 10 seeds |
| `kael_seeking_bolt_6mp` | 6 | 0-9 | 0.67 | 0.97 | 0.78 | Still `< 1.0/5s` min on seeds 0, 2 (0.67) and 1, 3-5, 9 (0.83); TODO 2c remains PARKED |
| `lyra_fire_nova_8mp` | 8 | 0-9 | 0.00 | 0.68 | 0.30 | 4/10 seeds survived into `[30s, 60s)` (seeds 0, 1: 1.17; 4: 2.33; 6: 2.17); 6/10 KO'd in melee Nova range |

### Snapshot Size & Bandwidth on v2.1.0 (`python tools/net_measure.py`, measured by `rin`, live 60 FPS `DT=1/60`, 20 Hz, 10.0 game-s, `snaps=200`, zero warps)
Measured post-`yui`/`niko` edits; `+6.0` to `+11.0 B` mean delta vs Wave 4 reflects `"aim"` in `Sim.hud_for` (`rpg/action.py:1284-1288` embedded via `rpg/scenes/play.py:1189-1190`) and `1d1c2b0` actor flag bit `32` (`rpg/action.py:1258`).

| map | address | clients | snaps | mean bytes | max bytes | per-client B/s | total host B/s |
|---|---|---:|---:|---:|---:|---:|---:|
| `brinehollow` | `127.0.0.1` | 1 | 200 | 604.6 | 789 | 12,092.9 | 12,092.9 |
| `brinehollow` | `192.168.86.137` | 1 | 200 | 604.7 | 790 | 12,093.4 | 12,093.4 |
| `thornwood` | `127.0.0.1` | 1 | 200 | 1,483.0 | 1,757 | 29,659.4 | 29,659.4 |
| `thornwood` | `192.168.86.137` | 1 | 200 | 1,487.0 | 1,761 | 29,739.4 | 29,739.4 |
| `thornwood` | `127.0.0.1` | 3 | 200 | 1,587.5 | 2,248 | 31,749.3 | 94,734.0 |
| `thornwood` | `192.168.86.137` | 3 | 200 | 1,587.5 | 2,248 | 31,749.3 | 94,734.0 |
