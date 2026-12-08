/** Minimal corner Quest Tracker displaying live campaign objectives and Crown Shard progress. */
import React, { useEffect, useRef, useState } from 'react';
import type { GameController, UiSnapshot } from '../game/controller';
import { resolveQuestTracker } from '../game/questTracker';

interface Props {
  ctrl: GameController;
  ui: UiSnapshot;
}

export const QuestTracker: React.FC<Props> = ({ ctrl, ui }) => {
  const [collapsed, setCollapsed] = useState(false);
  const [pulse, setPulse] = useState(false);
  const prevSigRef = useRef<string | null>(null);

  const isBlockingOverlay =
    ui.showMap ||
    ui.modal.type === 'menu' ||
    ui.modal.type === 'spellcraft' ||
    ui.modal.type === 'shop' ||
    ui.modal.type === 'saveload';

  const visible = ui.screen === 'playing' && ui.playMode === 'campaign' && !isBlockingOverlay;
  const tracker = resolveQuestTracker(ctrl.state);

  // Brief gold highlight pulse whenever objectives or collected shards change during play
  useEffect(() => {
    if (!visible) return;
    if (prevSigRef.current !== null && prevSigRef.current !== tracker.signature) {
      setPulse(true);
      const id = window.setTimeout(() => setPulse(false), 1400);
      prevSigRef.current = tracker.signature;
      return () => window.clearTimeout(id);
    }
    prevSigRef.current = tracker.signature;
  }, [tracker.signature, visible]);

  // Optional 'O' hotkey to collapse or expand the objective tracker
  useEffect(() => {
    if (!visible) return;
    const onKey = (e: KeyboardEvent) => {
      const tag = (e.target as HTMLElement | null)?.tagName;
      if (tag === 'INPUT' || tag === 'TEXTAREA' || tag === 'SELECT') return;
      if (e.code === 'KeyO' && !e.repeat && ctrl.modal.type === 'none' && !ctrl.showMap) {
        ctrl.audio.sfx('cursor');
        setCollapsed((c) => !c);
      }
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [ctrl, visible]);

  if (!visible) return null;

  const visibleSides = tracker.sideQuests.slice(0, 2);
  const extraSides = Math.max(0, tracker.sideQuests.length - visibleSides.length);

  return (
    <aside
      aria-label="Active Objectives"
      data-testid="quest-tracker"
      className={`fixed top-12 right-2.5 z-10 w-56 select-none hud-plate transition-colors duration-300 ${
        pulse ? 'border-[#ffd970]' : ''
      }`}
    >
      {/* Compact Header Bar (clickable to collapse/expand) */}
      <button
        type="button"
        tabIndex={-1}
        aria-expanded={!collapsed}
        aria-label={collapsed ? 'Expand quest objectives' : 'Collapse quest objectives'}
        onClick={(e) => {
          e.currentTarget.blur();
          ctrl.audio.sfx('cursor');
          setCollapsed((c) => !c);
        }}
        className="w-full px-2.5 py-1.5 flex items-center justify-between gap-2 text-left pointer-events-auto hover:brightness-110"
      >
        <div className="flex items-center gap-1.5 min-w-0">
          <span className="text-[10px] font-bold uppercase tracking-widest text-[#d8c488]">
            {collapsed ? 'Quest' : 'Objective'}
          </span>
          {pulse && (
            <span className="inline-block w-1.5 h-1.5 rounded-full bg-[#ffd970]" aria-hidden="true" />
          )}
        </div>

        {/* 5 Crown Shard Diamond Pips + Collapse Indicator */}
        <div className="flex items-center gap-2 shrink-0">
          <div
            className="flex items-center gap-1"
            title={`Crown Shards: ${tracker.shardsCollected} / ${tracker.shardsTotal}`}
            aria-label={`Crown Shards ${tracker.shardsCollected} of ${tracker.shardsTotal}`}
          >
            {tracker.shardMask.map((owned, idx) => (
              <span
                key={idx}
                className={`inline-block w-2 h-2 rotate-45 border ${
                  owned
                    ? 'bg-[#ffde6a] border-[#fff6c4]'
                    : 'bg-[#172042] border-[#5d6fa3]/70'
                }`}
              />
            ))}
          </div>
          <span className="font-mono-hud text-[10px] text-[#9eb0d6] leading-none">
            {collapsed ? '+' : '−'}
          </span>
        </div>
      </button>

      {/* Active Primary & Side Objectives */}
      {!collapsed && (
        <div className="px-2.5 pb-2 pt-0.5 space-y-1.5 border-t border-[#5a6c9e]/30 pointer-events-none">
          <div>
            <div className="flex items-baseline justify-between gap-1.5">
              <span className="text-[11px] font-bold text-[#ffde78] truncate">
                {tracker.primary.title}
              </span>
              <span className="font-mono-hud text-[10px] text-[#8fa2cc] shrink-0">
                {tracker.shardsCollected}/{tracker.shardsTotal}
              </span>
            </div>
            <p className="text-[11px] leading-snug text-[#e2ebff] mt-0.5">
              {tracker.primary.objective}
            </p>
          </div>

          {visibleSides.length > 0 && (
            <div className="pt-1.5 border-t border-[#5a6c9e]/30 space-y-1">
              {visibleSides.map((sq) => (
                <div key={sq.id} className="text-[10.5px] leading-snug">
                  <div className="font-semibold text-[#9fd4ff] truncate">{sq.title}</div>
                  <div className="text-[#c4d2f0]">{sq.objective}</div>
                </div>
              ))}
              {extraSides > 0 && (
                <div className="text-[10px] text-[#8fa2cc]">+{extraSides} more in Menu (C)</div>
              )}
            </div>
          )}
        </div>
      )}
    </aside>
  );
};
