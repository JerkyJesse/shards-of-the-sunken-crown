/** World-matched, low-occlusion 3D HUD overlay (zero backdrop-filter over WebGL, throttled at 10Hz). */
import React, { useEffect, useRef, useState } from 'react';
import type { GameController, UiSnapshot } from '../game/controller';
import * as S from '../game/settings';
import type { HudData, Snapshot } from '../game/sim';
import { getMap } from '../game/worldData';

interface Hud3DProps {
  ctrl: GameController;
  ui: UiSnapshot;
}

interface LiveFrameState {
  snap: Snapshot | null;
  hud: HudData | null;
  promptVerb: string | null;
  bannerText: string | null;
  msgs: string[];
  boss: { name: string; hp: number; maxHp: number } | null;
  lowHp: boolean;
}

const PROMPT_VERBS: Record<string, string> = {
  npc: 'Talk',
  chest: 'Open',
  save: 'Rest',
  sign: 'Read',
  door: 'Enter',
  barrier: 'Look',
  pickup: 'Take',
  boss: 'Face',
};

export const Hud3D: React.FC<Hud3DProps> = ({ ctrl, ui }) => {
  const [live, setLive] = useState<LiveFrameState>({
    snap: null,
    hud: null,
    promptVerb: null,
    bannerText: null,
    msgs: [],
    boss: null,
    lowHp: false,
  });
  const minimapCanvasRef = useRef<HTMLCanvasElement | null>(null);

  // Throttled 10Hz HUD poll so React never reconciles at 60Hz
  useEffect(() => {
    if (ui.screen !== 'playing' || ui.renderMode !== '3d') return;
    const poll = () => {
      if (!ctrl.sim) return;
      const snap = ctrl.sim.snapshot();
      const hud = ctrl.sim.hudFor(0);
      const ent = ui.modal.type === 'none' && !ui.showMap ? ctrl.staticInFront() : null;
      const promptVerb = ent && PROMPT_VERBS[ent.type] ? PROMPT_VERBS[ent.type] : null;
      const bossActor = snap.actors.find((a) => a.kind === 1 && Boolean(a.flags & 4) && !(a.flags & 2));
      const mine = snap.actors.find((a) => a.pid === 0 && !(a.flags & 2));
      setLive({
        snap,
        hud,
        promptVerb,
        bannerText: ctrl.banner && ctrl.banner.t > 0 ? ctrl.banner.text : null,
        msgs: ctrl.view.msgs.map((m) => m.text),
        boss: bossActor ? { name: bossActor.name, hp: bossActor.hp, maxHp: bossActor.maxHp } : null,
        lowHp: Boolean(mine && mine.hp < mine.maxHp * 0.3),
      });

      if (ui.showMap && minimapCanvasRef.current) {
        const ctx = minimapCanvasRef.current.getContext('2d');
        if (ctx) {
          ctx.clearRect(0, 0, S.VIEW_W, S.VIEW_H);
          ctrl.view.drawMinimap(ctx, snap, 0, ctrl.sim.statics);
        }
      }
    };
    poll();
    const id = window.setInterval(poll, 100);
    return () => window.clearInterval(id);
  }, [ctrl, ui.screen, ui.renderMode, ui.modal.type, ui.showMap]);

  if (ui.screen !== 'playing' || ui.renderMode !== '3d' || !live.snap) return null;

  const { snap, hud, boss, promptVerb, bannerText, msgs, lowHp } = live;
  const party =
    snap.mode === 'arena' ? snap.party.filter((p) => p.pid === 0) : snap.party.slice(0, 4);
  const myEntry = party.find((p) => p.pid === 0) ?? snap.party.find((p) => p.pid === 0);
  const myMp = myEntry ? myEntry.mp : 0;
  const mapName = snap.map ? getMap(snap.map).name : '';
  const arenaScores =
    snap.mode === 'arena'
      ? snap.actors.filter((a) => a.kind === 0).sort((a, b) => b.score - a.score)
      : [];

  return (
    <div className="fixed inset-0 z-10 pointer-events-none select-none">
      {/* Low-HP peripheral red vignette */}
      {lowHp && (
        <div
          className="fixed inset-0 pointer-events-none"
          style={{ boxShadow: 'inset 0 0 90px rgba(200, 24, 36, 0.55)' }}
        />
      )}

      {/* Top-Left: Subtle Region Name & Live Event Log */}
      <div className="fixed top-3 left-3 flex flex-col gap-1.5 max-w-xs">
        <div className="hud-plate px-3 py-1.5 inline-flex items-center gap-2 self-start">
          <svg viewBox="0 0 18 18" className="w-3.5 h-3.5 text-[#f4c95d] shrink-0" aria-hidden="true">
            <path
              d="M2 13L3.5 5L7 9L9 3.5L11 9L14.5 5L16 13H2Z"
              fill="currentColor"
              stroke="#0a0f20"
              strokeWidth="1.2"
            />
          </svg>
          <span className="font-display text-xs font-bold tracking-wider text-[#f4df9e]">{mapName}</span>
        </div>
        {msgs.length > 0 && (
          <div className="flex flex-col gap-1">
            {msgs.map((m, idx) => (
              <div
                key={`${m}-${idx}`}
                className="px-2.5 py-1 text-xs font-medium text-[#eef4ff] bg-[#090e20]/85 border border-[#6e82b8]/40 rounded"
              >
                {m}
              </div>
            ))}
          </div>
        )}
      </div>

      {/* Top-Center: Boss HP Bar or Region Entrance Banner */}
      {boss ? (
        <div className="fixed top-3 left-1/2 -translate-x-1/2 w-[min(420px,54vw)] hud-plate px-4 py-2">
          <div className="flex items-center justify-between text-xs mb-1">
            <span className="font-display font-bold text-[#ffde78] tracking-wide">{boss.name}</span>
            <span className="font-mono-hud text-[#f2c4c4]">
              {Math.round(boss.hp)} / {Math.round(boss.maxHp)}
            </span>
          </div>
          <div className="h-2.5 w-full bg-[#1a0d14] border border-[#b44c58]/60 rounded-sm overflow-hidden">
            <div
              className="h-full bg-[#d83848] transition-[width] duration-150"
              style={{ width: `${Math.max(0, Math.min(100, (boss.hp / Math.max(1, boss.maxHp)) * 100))}%` }}
            />
          </div>
        </div>
      ) : bannerText ? (
        <div className="fixed top-14 left-1/2 -translate-x-1/2 hud-plate px-6 py-2">
          <div className="font-display text-sm sm:text-base font-bold tracking-widest text-[#ffde78] rpg-shadow">
            {bannerText}
          </div>
        </div>
      ) : null}

      {/* Top-Right (below utility bar): Arena Scoreboard */}
      {snap.mode === 'arena' && arenaScores.length > 0 && (
        <div className="fixed top-12 right-3 w-44 hud-plate px-3 py-2">
          <div className="text-[10px] font-bold uppercase tracking-wider text-[#9db0d8] mb-1">
            Arena &middot; First to 10
          </div>
          <div className="space-y-1">
            {arenaScores.map((a) => (
              <div key={a.id} className="flex items-center justify-between text-xs">
                <span className={a.pid === 0 ? 'font-bold text-[#ffde78]' : 'text-[#dbe4f8]'}>
                  {a.name.slice(0, 12)}
                </span>
                <span className="font-mono-hud font-bold text-[#ffde78]">{a.score}/10</span>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Center-Bottom Context Prompt (Z Talk / Open / Rest) */}
      {promptVerb && ui.modal.type === 'none' && !ui.showMap && (
        <div className="fixed bottom-24 left-1/2 -translate-x-1/2 hud-plate px-3.5 py-1.5 flex items-center gap-2">
          <span className="font-mono-hud text-xs font-bold px-1.5 py-0.5 bg-[#f4c95d] text-[#090e20] rounded-sm">
            Z
          </span>
          <span className="text-xs font-bold text-[#f6f1de] tracking-wide">{promptVerb}</span>
        </div>
      )}

      {/* Bottom-Left: Party Vitality Cluster */}
      <div className="fixed bottom-3 left-3 hud-plate p-2.5 flex items-center gap-2.5 min-w-[238px]">
        <div className="flex-1 space-y-1.5">
          {party.map((p, idx) => {
            const hpPct = Math.max(0, Math.min(100, (p.hp / Math.max(1, p.maxHp)) * 100));
            const mpPct = Math.max(0, Math.min(100, (p.mp / Math.max(1, p.maxMp)) * 100));
            return (
              <div key={`${p.name}-${idx}`} className="flex items-center gap-2">
                <div className="w-20 truncate text-xs font-bold">
                  <span className={p.pid === 0 ? 'text-[#ffde78]' : p.dead ? 'text-[#f06e78]' : 'text-[#e8eefc]'}>
                    {p.name.slice(0, 7)}
                  </span>{' '}
                  <span className="font-mono-hud text-[10px] text-[#9eb0d6]">L{p.level}</span>
                </div>
                {p.dead ? (
                  <span className="font-mono-hud text-[11px] font-bold text-[#f06e78]">
                    Down {Math.ceil(p.respawnT)}s
                  </span>
                ) : (
                  <div className="flex items-center gap-1.5 flex-1">
                    <div className="w-24 h-2.5 bg-[#121928] border border-[#3d564a] rounded-xs overflow-hidden">
                      <div className="h-full bg-[#44cc74] transition-[width] duration-150" style={{ width: `${hpPct}%` }} />
                    </div>
                    <div className="w-14 h-2.5 bg-[#121928] border border-[#3b5280] rounded-xs overflow-hidden">
                      <div className="h-full bg-[#5298ff] transition-[width] duration-150" style={{ width: `${mpPct}%` }} />
                    </div>
                  </div>
                )}
              </div>
            );
          })}
        </div>
      </div>

      {/* Bottom-Right: Dash, Potions, Gold & 4 Spell Slots */}
      {hud && (
        <div className="fixed bottom-3 right-3 flex flex-col items-end gap-1.5">
          <div className="flex items-center gap-1.5">
            <div className="hud-plate px-2.5 py-1 flex items-center gap-2 text-[11px]">
              <span className="font-mono-hud text-[#9bb0d8]">Shift</span>
              {hud.dash > 0 ? (
                <div className="w-12 h-1.5 bg-[#10182b] rounded-xs overflow-hidden">
                  <div
                    className="h-full bg-[#6cd2ff]"
                    style={{ width: `${Math.max(0, Math.min(100, (1 - hud.dash / 0.7) * 100))}%` }}
                  />
                </div>
              ) : (
                <span className="font-bold text-[#5ce488]">Ready</span>
              )}
            </div>
            <div className="hud-plate px-2.5 py-1 flex items-center gap-3 text-[11px] font-mono-hud text-[#e6eeff]">
              <span>Q Pot {hud.pot}</span>
              <span>E Eth {hud.eth}</span>
              <span className="text-[#ffde78] font-bold">{hud.gold}G</span>
            </div>
          </div>

          <div className="flex items-center gap-1.5 pointer-events-auto">
            {hud.slots.map((s, idx) => {
              const selected = idx === hud.sel;
              const lowMp = s ? myMp < s.cost : false;
              return (
                <button
                  key={idx}
                  type="button"
                  tabIndex={-1}
                  onClick={(e) => {
                    e.currentTarget.blur();
                    const inp = ctrl.sim?.inputs.get(0);
                    if (inp) {
                      inp.sel = idx;
                      inp.cast = idx;
                    }
                  }}
                  className={`relative w-24 h-12 px-2 py-1 text-left rounded overflow-hidden transition-colors ${
                    selected
                      ? 'bg-[#1f2c5c]/95 border-2 border-[#ffde78]'
                      : 'bg-[#0c1328]/90 border border-[#6c7da8]/60 hover:border-[#b2c2ec]'
                  }`}
                >
                  <div className="flex items-center justify-between text-[10px] font-mono-hud">
                    <span className="text-[#96a8d0]">{idx + 1}</span>
                    {s && <span className={lowMp ? 'text-[#ff6a78] font-bold' : 'text-[#72b8ff]'}>{s.cost} MP</span>}
                  </div>
                  <div
                    className="text-[11px] font-bold truncate mt-0.5"
                    style={{ color: s ? S.rgbStr(s.color) : '#606d90' }}
                  >
                    {s ? s.name : 'Empty'}
                  </div>
                  {s && s.cdFrac > 0 && (
                    <div
                      className="absolute inset-y-0 left-0 bg-black/55 pointer-events-none"
                      style={{ width: `${Math.min(100, s.cdFrac * 100)}%` }}
                    />
                  )}
                </button>
              );
            })}
          </div>
        </div>
      )}

      {/* Minimap Overlay (M) */}
      {ui.showMap && (
        <div className="fixed inset-0 z-20 flex items-center justify-center bg-black/45 pointer-events-auto">
          <div className="relative">
            <canvas
              ref={minimapCanvasRef}
              width={S.VIEW_W}
              height={S.VIEW_H}
              className="w-[min(80vw,640px)] aspect-[3/2] pixel-canvas"
            />
            <button
              type="button"
              onClick={() => ctrl.toggleMinimap()}
              className="absolute top-3 right-3 hud-plate px-3 py-1 text-xs font-bold text-[#ffde78]"
            >
              Close (M)
            </button>
          </div>
        </div>
      )}
    </div>
  );
};
