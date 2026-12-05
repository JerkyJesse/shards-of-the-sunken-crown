# v2.0 "Real-Time" — Status & To-Do

Branch: `v2-realtime` (not released yet). `main` / release **v1.4.0** is still the stable turn-based game.

## Done so far (all headless tests passing)
- **Real-time combat** (`rpg/action.py`): free movement with collision, melee swings, dash with i-frames, knockback, burn/poison/slow/stun/regen, enemy AI (melee chasers, ranged casters), boss patterns (volley, nova, charge, summon, heal), XP/gold/drops, AI companions (Lyra/Brom fight and heal), respawn after knockout, game over.
- **No overworld**: regions are linked directly — Brinehollow ↔ Thornwood (north), Brinehollow ↔ Saltmere (east road, thorn-gated), Saltmere ↔ Emberdeep (north road, miner-gated), Saltmere pier ↔ Grotto (key-gated), Emberdeep ↔ Frostspire (ice-gated passage), Brinehollow dock ↔ Sunken Keep (opens with 4 shards). Monsters spawn in every dungeon.
- **Spellcraft** (`rpg/spells.py`, `scenes/spellcraft.py`): 8 elements × 5 shapes × 7 modifiers, 12 named hybrids (Steam, Magma, Frost, Storm, Twilight, Plasma, ...). 4 spell slots per hero, live preview. Runes come from chests, bosses and shops (a test checks every rune can be obtained).
- **Multiplayer over IP** (`rpg/net.py`, `scenes/netplay.py`): TCP port 7777, host-authoritative. Co-op campaign (up to 3 joiners take over Lyra/Brom or join as guests). PvP arena (host, join, or practice vs bots; first to 10 knockouts). Loopback network test passes.
- **Title menu**: New Story / Continue / Host Co-op / Join Game / PvP Arena.
- **Tests**: `tests/run_all.py` → test_reach, test_game (maps, scripts, full story, menus, spellcraft), test_action (5,000+ spell combos, combat bot, all 5 bosses, arena bots, network).

## To-do before releasing v2.0
1. **Run the full suite on the branch** (`cd tests && python run_all.py`). test_reach now passes after a fix (removed the Frostspire save crystal that blocked a chest). Rerun the whole suite. DONE docs/SCORECARD.md:9-18
2. **Balance for real time**:
   - Bosses fell to the test bot on the first try, so they may be too easy. Measure fight length in game time and tune boss HP/damage. DONE rpg/action.py:13-14 rpg/action.py:288 rpg/action.py:438 rpg/action.py:496 rpg/action.py:506 rpg/action.py:1056 (boss fights now 20.9-29.9 game-s vs 2.8-11.0 baseline; probe 10/10 per boss)
   - Check how fast early enemies in Thornwood are at level 1. DONE rpg/action.py:926 rpg/action.py:788 rpg/action.py:11 (measured, no change: max enemy 60.8 px/s vs hero walk 92, dash 266.8)
   - Tune MP regen and spell costs. `XP_MULT = 2.0` in `action.py` has not been checked. PARKED 2026-12-10 owner=human falsifier=human playtest: Kael cannot cast >=1 spell per 5s at L10 after 30s of combat, or is below L12 on reaching Emberdeep without grinding; else leave MP regen/XP_MULT
3. **Playtest by hand** (things the headless tests can't judge): how controls feel, where the auto-aim cone points, the dash, companions getting stuck on walls, boss telegraphs being readable. PARKED 2026-12-10 owner=human falsifier=human playtest sheet rates auto-aim cone, dash, companion wall-stuck, boss telegraph; zero rows filled = still parked
4. **Remove leftover turn-based bits**:
   - Class skill tables in `db.CLASSES`; the unused `SkillsPanel` in `scenes/menu.py`; the "Next skill" text. DONE rpg/db.py:8-24 rpg/state.py:78-89 rpg/scenes/menu.py:235 rpg/settings.py:54 rpg/scenes/menu.py:499
   - Battle-only items (bombs, smoke bomb) currently do nothing in real time. Make them throwable or remove them from shops. DONE rpg/db.py:348-358 rpg/db.py:251 rpg/db.py:258 rpg/db.py:270 rpg/scenes/menu.py:227
5. **Co-op polish**:
   - Clients can't open shops, inventory or equipment (shared inventory is host-only). PARKED 2026-12-10 owner=coordinator falsifier=5a: client sends open-shop in loopback test and host replies with stock; no such message type exists today
   - Dialogue is shown read-only to clients. PARKED 2026-12-10 owner=coordinator falsifier=5b: client advances a dialogue line in loopback test and host state reflects it
   - Guest characters aren't saved. PARKED 2026-12-10 owner=coordinator falsifier=5c: guest char absent from slot JSON after save+load with 1 joiner
   - A warp moves the whole group at once; consider a "wait for party" prompt. PARKED 2026-12-10 owner=coordinator falsifier=5d: host warps while joiner is a screen away and joiner is moved with no prompt
6. **Network hardening**: test over a real LAN and over the internet (port forwarding), measure snapshot size and bandwidth, and add client-side smoothing of movement between snapshots (clients currently snap to 20 Hz updates). PARKED 2026-12-10 owner=coordinator falsifier=6: no snapshot bytes/s recorded over a real LAN, and client position jumps >1 tile between 20 Hz snapshots
7. **Update the docs**: README for v2 (new controls: Z attack/talk, X cast, 1-4 slots, Tab select, Shift dash, Q/E potions, M map, C menu; spellcraft; co-op and arena how-to including firewall/port 7777), new screenshots (`tools/screenshots.py` still targets v1 scenes and needs rewriting), and update `tools/balance.py` (it imports the removed turn-based battle scene). DONE README.md:34-49 README.md:60-65 README.md:99-113 tools/balance.py:1-26 tools/screenshots.py:41 tools/find_spot.py:1
8. **Build and publish**: `python tools/build_exe.py`, check the exe launches (crash.log), merge `v2-realtime` into `main`, then `gh release create v2.0.0`. PARKED 2026-12-10 owner=coordinator falsifier=8: `gh release view v2.0.0` returns not found and main lacks the v2-realtime merge
