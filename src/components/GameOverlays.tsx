/** Screen overlays (Title with inline SVG crest, Prologue, Arena Setup, Dialogue, Choice, Toast, Game Over, Ending) and gameplay utility bar. */
import React from 'react';
import {
  CREDITS_LINES,
  ENDING_LINES,
  PROLOGUE,
  type GameController,
  type UiSnapshot,
} from '../game/controller';
import { fmtTime } from '../game/state';

interface Props {
  ctrl: GameController;
  ui: UiSnapshot;
  onCycleCamera?: () => void;
  cameraLabel?: string;
}

export const GameOverlays: React.FC<Props> = ({ ctrl, ui, onCycleCamera, cameraLabel }) => {
  if (ui.screen === 'title' && ui.modal.type === 'none') {
    return (
      <div className="fixed inset-0 z-10 flex flex-col items-center justify-between py-6 px-4 pointer-events-none">
        {/* Top-Right: Subtle 3D/2D Mode Switcher */}
        <div className="w-full max-w-6xl flex items-center justify-end pointer-events-auto">
          <button
            type="button"
            tabIndex={-1}
            onClick={(e) => {
              e.currentTarget.blur();
              ctrl.toggleRenderMode();
            }}
            className="hud-plate px-3 py-1.5 text-xs font-semibold text-[#dce6ff] hover:text-[#ffde78] transition-colors"
          >
            View: {ui.renderMode === '3d' ? '3D Realm' : 'Classic 2D'}
          </button>
        </div>

        {/* Spacer leaving center focal window unobstructed for the rotating 3D Sunken Crown */}
        <div className="flex-1 min-h-[28vh]" />

        {/* Lower Negative-Space Title Lockup + Primary CTA Menu */}
        <div className="flex flex-col items-center gap-4 w-full max-w-xl">
          {/* Bespoke inline SVG Title Crest & Lockup */}
          <svg
            viewBox="0 0 640 120"
            className="w-[min(560px,90vw)] h-auto drop-shadow-[0_6px_18px_rgba(0,0,0,0.92)]"
            role="img"
            aria-label="Shards of the Sunken Crown"
          >
            <g fill="none" stroke="#d8b55d" strokeWidth="1.5" opacity="0.85">
              <path d="M90 30 H225" />
              <path d="M415 30 H550" />
              <polygon points="320,10 328,22 320,34 312,22" fill="#5ce0ff" stroke="#ffe599" strokeWidth="1.5" />
            </g>
            <text
              x="320"
              y="34"
              textAnchor="middle"
              fill="#dce8ff"
              fontSize="15"
              fontWeight="700"
              letterSpacing="6"
              fontFamily="Cinzel, Georgia, serif"
            >
              SHARDS OF THE
            </text>
            <text
              x="320"
              y="88"
              textAnchor="middle"
              fill="#ffde72"
              stroke="#070c1c"
              strokeWidth="6"
              paintOrder="stroke fill"
              fontSize="52"
              fontWeight="800"
              letterSpacing="4"
              fontFamily="Cinzel, Georgia, serif"
            >
              SUNKEN CROWN
            </text>
            <path d="M165 104 Q320 116 475 104" stroke="#d8b55d" strokeWidth="1.8" fill="none" opacity="0.7" />
          </svg>

          {/* Compact Primary Actions */}
          <div className="hud-plate p-2.5 w-[min(360px,92vw)] pointer-events-auto flex flex-col gap-2">
            <button
              type="button"
              data-start="true"
              onClick={() => ctrl.startNewStory()}
              className="w-full py-2.5 px-4 text-center text-sm font-bold tracking-wide text-[#091024] bg-[#f4c95d] hover:bg-[#ffd978] rounded transition-colors"
            >
              Start Adventure
            </button>
            <div className="grid grid-cols-2 gap-1.5">
              <button
                type="button"
                disabled={!ui.hasSave}
                onClick={() => ctrl.openLoadFromTitle()}
                className="py-2 px-3 text-center text-xs font-semibold text-[#eef2ff] bg-[#162044] hover:bg-[#233268] disabled:opacity-40 border border-[#6e82b4]/55 rounded transition-colors whitespace-nowrap"
              >
                Continue
              </button>
              <button
                type="button"
                onClick={() => ctrl.openArenaSetup()}
                className="py-2 px-3 text-center text-xs font-semibold text-[#eef2ff] bg-[#162044] hover:bg-[#233268] border border-[#6e82b4]/55 rounded transition-colors whitespace-nowrap"
              >
                PvP Arena
              </button>
            </div>
          </div>

          {/* Flat single-line control hint */}
          <div className="flex flex-wrap items-center justify-center gap-x-3 gap-y-1 text-xs text-[#c8d4ee] rpg-shadow tracking-wide">
            <span>WASD Move</span>
            <span>&middot;</span>
            <span>Z Attack / Talk</span>
            <span>&middot;</span>
            <span>X Cast</span>
            <span>&middot;</span>
            <span>1-4 Spells</span>
            <span>&middot;</span>
            <span>Shift Dash</span>
            <span>&middot;</span>
            <span>V 3D/2D</span>
            <span>&middot;</span>
            <span>M Map</span>
            <span>&middot;</span>
            <span>C Menu</span>
          </div>
        </div>
      </div>
    );
  }

  if (ui.screen === 'prologue') {
    const line = PROLOGUE[ui.prologueIdx] ?? '';
    return (
      <div className="fixed inset-0 z-10 flex flex-col items-center justify-between p-8 bg-[#050814]/55">
        <div />
        <p className="max-w-2xl text-center font-display text-lg sm:text-2xl leading-relaxed text-[#f2f5ff] rpg-shadow">
          {line}
        </p>
        <div className="w-full max-w-4xl flex items-center justify-end gap-2">
          <button
            type="button"
            onClick={() => ctrl.advancePrologue(false)}
            className="hud-plate px-4 py-1.5 text-xs font-bold text-[#ffde78] hover:brightness-110"
          >
            Next (Z)
          </button>
          <button
            type="button"
            onClick={() => ctrl.advancePrologue(true)}
            className="hud-plate px-4 py-1.5 text-xs text-[#cbd4ec] hover:brightness-110"
          >
            Skip (X)
          </button>
        </div>
      </div>
    );
  }

  if (ui.screen === 'arena_setup') {
    const classes: { id: 'warrior' | 'mage' | 'cleric'; name: string; role: string }[] = [
      { id: 'warrior', name: 'Warrior', role: 'High HP & melee' },
      { id: 'mage', name: 'Mage', role: 'High MP & spells' },
      { id: 'cleric', name: 'Cleric', role: 'Healing & holy' },
    ];
    return (
      <div className="fixed inset-0 z-10 flex items-center justify-center p-4 bg-[#050814]/60">
        <div className="rpg-window p-6 w-full max-w-md space-y-4 text-[#f0f0f0]">
          <div className="text-center">
            <h2 className="font-display text-xl font-bold text-[#ffde78]">Crystal Arena</h2>
            <p className="text-xs text-[#b8c6e4] mt-1">
              All runes unlocked. First to 10 KOs wins. Press C for Spellcraft.
            </p>
          </div>
          <div className="grid grid-cols-3 gap-2">
            {classes.map((c) => (
              <button
                key={c.id}
                type="button"
                onClick={() => ctrl.setArenaClass(c.id)}
                className={`p-2.5 text-center rounded border transition-colors ${
                  ui.arenaClass === c.id
                    ? 'bg-[#26356b] border-[#ffde78] text-[#ffde78]'
                    : 'bg-[#121a36] border-[#526290] text-[#d6dff4] hover:border-[#96a8d8]'
                }`}
              >
                <div className="text-xs font-bold">{c.name}</div>
                <div className="text-[11px] text-[#a4b4d8] mt-0.5">{c.role}</div>
              </button>
            ))}
          </div>
          <div className="flex flex-col gap-2">
            <button
              type="button"
              data-start="true"
              onClick={() => ctrl.startArenaVsBots()}
              className="w-full py-2.5 text-sm font-bold text-[#091024] bg-[#f4c95d] hover:bg-[#ffd978] rounded transition-colors"
            >
              Start Arena vs 2 Bots
            </button>
            <button
              type="button"
              onClick={() => ctrl.goToTitle()}
              className="w-full py-2 text-xs font-semibold bg-[#182246] hover:bg-[#243266] border border-[#6e82b4]/55 rounded"
            >
              Back to Title
            </button>
          </div>
        </div>
      </div>
    );
  }

  if (ui.screen === 'gameover' && ui.modal.type === 'none') {
    const lead = ctrl.state.party[0];
    return (
      <div className="fixed inset-0 z-10 flex flex-col items-center justify-center gap-5 p-4 bg-[#120408]/75">
        <div className="text-center">
          <h2 className="font-display text-4xl sm:text-5xl font-extrabold tracking-widest text-[#e64658] rpg-shadow">
            GAME OVER
          </h2>
          <p className="text-sm text-[#c4b4bc] mt-1.5">The tide claims another soul...</p>
          <div className="mt-3 text-xs font-mono-hud text-[#d8c8d0]">
            Level {lead?.level ?? 1} &middot; Battles Won {ctrl.state.battlesWon} &middot; Time{' '}
            {fmtTime(ctrl.state.playTime)}
          </div>
        </div>
        <div className="rpg-window p-4 w-72 flex flex-col gap-2">
          {ui.checkpointName && (
            <button
              type="button"
              data-start="true"
              onClick={() => ctrl.retryCheckpoint()}
              className="w-full py-2 px-3 text-sm font-bold text-[#091024] bg-[#f4c95d] hover:bg-[#ffd978] rounded"
            >
              Retry: {ui.checkpointName}
            </button>
          )}
          <button
            type="button"
            disabled={!ui.hasSave}
            onClick={() => ctrl.openLoadFromTitle()}
            className="w-full py-2 px-3 text-xs font-semibold text-[#f0f0f0] bg-[#162044] hover:bg-[#233268] disabled:opacity-40 border border-[#5a6b9c] rounded"
          >
            Load Game
          </button>
          <button
            type="button"
            data-start={!ui.checkpointName ? 'true' : undefined}
            onClick={() => ctrl.goToTitle()}
            className="w-full py-2 px-3 text-xs font-semibold text-[#f0f0f0] bg-[#162044] hover:bg-[#233268] border border-[#5a6b9c] rounded"
          >
            Title Screen
          </button>
        </div>
      </div>
    );
  }

  if (ui.screen === 'ending') {
    if (ui.endingPhase === 0) {
      return (
        <div className="fixed inset-0 z-10 flex flex-col items-center justify-between p-8 bg-[#050814]/55">
          <div />
          <p className="max-w-2xl text-center font-display text-lg sm:text-2xl leading-relaxed text-[#f2f5ff] rpg-shadow">
            {ENDING_LINES[ui.endingIdx] ?? ''}
          </p>
          <button
            type="button"
            onClick={() => ctrl.advanceEnding()}
            className="hud-plate px-5 py-2 text-xs font-bold text-[#ffde78]"
          >
            Continue (Z)
          </button>
        </div>
      );
    }
    if (ui.endingPhase === 1) {
      return (
        <div className="fixed inset-0 z-10 flex flex-col items-center justify-between p-6 overflow-y-auto bg-[#050814]/70">
          <div className="my-auto text-center space-y-2 py-4">
            {CREDITS_LINES.map((ln, idx) =>
              ln.kind === 'space' ? (
                <div key={idx} className="h-2" />
              ) : (
                <div
                  key={idx}
                  className={
                    ln.kind === 'title'
                      ? 'font-display text-xl font-extrabold text-[#ffde78] rpg-shadow'
                      : ln.kind === 'heading'
                        ? 'text-xs uppercase tracking-widest text-[#9cb0d8]'
                        : ln.kind === 'gold'
                          ? 'font-display text-lg font-bold text-[#ffde78]'
                          : 'text-sm text-[#eef2ff]'
                  }
                >
                  {ln.text}
                </div>
              ),
            )}
          </div>
          <button
            type="button"
            onClick={() => ctrl.advanceEnding()}
            className="hud-plate px-5 py-2 text-xs font-bold text-[#ffde78]"
          >
            Finish (Z)
          </button>
        </div>
      );
    }
    const lead = ctrl.state.party[0];
    return (
      <div className="fixed inset-0 z-10 flex flex-col items-center justify-end pb-12 gap-3 p-4">
        <div className="font-display text-4xl font-extrabold tracking-widest text-[#ffde78] rpg-shadow">THE END</div>
        <div className="text-sm font-mono-hud text-[#e8eefc] rpg-shadow">
          Play time {fmtTime(ctrl.state.playTime)} &middot; Level {lead?.level ?? 1} &middot; Battles won{' '}
          {ctrl.state.battlesWon}
        </div>
        <button
          type="button"
          data-start="true"
          onClick={() => ctrl.goToTitle()}
          className="hud-plate px-6 py-2.5 text-sm font-bold text-[#ffde78]"
        >
          Return to Title
        </button>
      </div>
    );
  }

  // Playing screen overlays
  return (
    <>
      {/* Top-right compact utility controls (non-focusable so Space/Enter never re-triggers) */}
      {ui.screen === 'playing' && ui.modal.type === 'none' && (
        <div className="fixed top-2.5 right-2.5 z-20 flex items-center gap-1.5">
          <button
            type="button"
            tabIndex={-1}
            aria-label="Toggle 3D or Classic 2D view"
            onClick={(e) => {
              e.currentTarget.blur();
              ctrl.toggleRenderMode();
            }}
            className="hud-plate px-2.5 py-1 text-[11px] font-bold text-[#dce6ff] hover:text-[#ffde78] whitespace-nowrap"
          >
            {ui.renderMode === '3d' ? '3D (V)' : '2D (V)'}
          </button>
          {ui.renderMode === '3d' && onCycleCamera && (
            <button
              type="button"
              tabIndex={-1}
              aria-label="Cycle 3D camera angle"
              onClick={(e) => {
                e.currentTarget.blur();
                onCycleCamera();
              }}
              className="hud-plate px-2.5 py-1 text-[11px] font-bold text-[#dce6ff] hover:text-[#ffde78] whitespace-nowrap"
            >
              {cameraLabel || 'Cam'}
            </button>
          )}
          <button
            type="button"
            tabIndex={-1}
            aria-label={ui.muted ? 'Unmute audio' : 'Mute audio'}
            onClick={(e) => {
              e.currentTarget.blur();
              ctrl.toggleMute();
            }}
            className="hud-plate px-2.5 py-1 text-[11px] font-bold text-[#dce6ff] hover:text-[#ffde78] whitespace-nowrap"
          >
            {ui.muted ? 'Muted' : 'SFX'}
          </button>
          <button
            type="button"
            tabIndex={-1}
            aria-label="Toggle minimap"
            onClick={(e) => {
              e.currentTarget.blur();
              ctrl.toggleMinimap();
            }}
            className="hud-plate px-2.5 py-1 text-[11px] font-bold text-[#dce6ff] hover:text-[#ffde78] whitespace-nowrap"
          >
            Map (M)
          </button>
          <button
            type="button"
            tabIndex={-1}
            aria-label={ui.playMode === 'arena' ? 'Open Spellcraft' : 'Open Menu'}
            onClick={(e) => {
              e.currentTarget.blur();
              ctrl.openPauseMenu();
            }}
            className="hud-plate px-2.5 py-1 text-[11px] font-bold text-[#ffde78] hover:brightness-110 whitespace-nowrap"
          >
            {ui.playMode === 'arena' ? 'Spells (C)' : 'Menu (C)'}
          </button>
        </div>
      )}

      {/* Dialogue Box */}
      {ui.modal.type === 'dialogue' && (
        <div className="fixed inset-x-4 bottom-4 z-30">
          <div className="max-w-2xl mx-auto">
            {ui.modal.who && (
              <div className="inline-block rpg-window px-3.5 py-1 mb-1 text-xs font-display font-bold text-[#ffde78]">
                {ui.modal.who}
              </div>
            )}
            <button
              type="button"
              onClick={() => ctrl.dismissDialogue()}
              className="w-full text-left rpg-window p-4 min-h-[92px] flex flex-col justify-between gap-2"
            >
              <p className="text-sm leading-relaxed text-[#f0f4ff]">{ui.modal.text}</p>
              <div className="flex justify-end items-center gap-1.5 text-xs text-[#ffde78] font-semibold">
                <span>Continue (Z)</span>
                <span>&#9660;</span>
              </div>
            </button>
          </div>
        </div>
      )}

      {/* Choice Box */}
      {ui.modal.type === 'choice' && (
        <div className="fixed inset-x-4 bottom-4 z-30">
          <div className="max-w-2xl mx-auto space-y-2">
            <div className="flex justify-end">
              <div className="rpg-window p-2 flex flex-col gap-1 min-w-[180px]">
                {ui.modal.options.map((opt, idx) => (
                  <button
                    key={opt}
                    type="button"
                    onClick={() => ctrl.pickChoice(idx)}
                    className="text-left px-3 py-1.5 text-sm font-bold text-[#f0f4ff] hover:bg-[#26356b] hover:text-[#ffde78] rounded transition-colors"
                  >
                    &#9654; {opt}
                  </button>
                ))}
              </div>
            </div>
            {ui.modal.prompt && (
              <div>
                {ui.modal.who && (
                  <div className="inline-block rpg-window px-3.5 py-1 mb-1 text-xs font-display font-bold text-[#ffde78]">
                    {ui.modal.who}
                  </div>
                )}
                <div className="rpg-window p-4 text-sm text-[#f0f4ff]">{ui.modal.prompt}</div>
              </div>
            )}
          </div>
        </div>
      )}

      {/* Toast Notification */}
      {ui.modal.type === 'toast' && (
        <div className="fixed top-14 inset-x-0 z-30 flex justify-center px-4">
          <button
            type="button"
            onClick={() => ctrl.dismissToast()}
            className="rpg-window px-5 py-2 text-sm font-bold text-[#ffde78]"
          >
            {ui.modal.msg}
          </button>
        </div>
      )}
    </>
  );
};
