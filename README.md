# Shards of the Sunken Crown

A classic-style 2D real-time action RPG with procedural pixel art, procedural chiptune audio, and a rune-based Spellcraft system — ported to React, TypeScript, HTML5 Canvas, and the Web Audio API.

## Story & World

Three hundred years after the Sunken Crown was shattered, the black tide returns to Brinehollow. Explore 9 interconnected regions — from Kael's Home, Brinehollow, Thornwood, and Saltmere Harbor to the Coral Grotto, Emberdeep Mines, Frostspire, and the Sunken Keep — recruit Lyra and Brom, defeat 5 bosses, and recover all five crown shards.

## Features

- **Real-time action combat** with free movement, melee slashes, dash invulnerability frames, auto-aim lock-on reticle, knockback, hitstop, elemental weaknesses/resistances/absorbs, and BFS wall pathfinding.
- **Rune Spellcraft**: combine 8 element runes (including 12 named hybrids like Steam, Plasma, Magma, and Eclipse), 5 spell shapes, and 7 modifiers across 4 quick-cast slots per hero.
- **Full RPG progression**: 3 playable party members, shops (buy/sell), equipment with Optimize, quest log, bestiary, region minimap, checkpoint retries, and 3-slot save/load via `localStorage`.
- **PvP Arena vs Bots**: jump straight into a level-20 arena match with all runes unlocked (first to 10 KOs).
- **100% procedural art & audio**: every 16×16 tile, character sprite, enemy/boss drawing, chiptune loop, jingle, and sound effect is generated in code.

## Controls

| Action | Keys |
| --- | --- |
| Move | `WASD` or Arrow keys |
| Attack / Talk / Open | `Z`, `J`, `Space`, `Enter` |
| Cast selected spell | `X`, `K` |
| Cast spell slots 1–4 | `1`, `2`, `3`, `4` (`Tab` to cycle) |
| Dash | `Shift` |
| Drink Potion / Ether | `Q` / `E` |
| Region Minimap | `M` |
| Pause Menu (Spellcraft in Arena) | `C` or `Escape` |

## Development

```bash
npm install
npm run dev
npm run build
npm run lint
npx tsx --test src/game/game.test.ts
```

*Note: Raw TCP LAN co-op/PvP (port 7777) from the desktop Python version is omitted in the browser sandbox; solo campaign and PvP Arena vs Bots are fully playable.*
