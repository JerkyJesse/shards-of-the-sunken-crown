/** Spellcraft modal: combine unlocked element runes, shapes, and modifiers into custom hero spells. */
import React, { useMemo, useState } from 'react';
import type { GameController } from '../game/controller';
import { rgbStr } from '../game/settings';
import * as SP from '../game/spells';

interface Props {
  ctrl: GameController;
  initialCharIndex?: number;
  onClose: () => void;
}

export const SpellcraftModal: React.FC<Props> = ({ ctrl, initialCharIndex = 0, onClose }) => {
  const chars = ctrl.state.party;
  const [charIdx, setCharIdx] = useState(Math.min(initialCharIndex, chars.length - 1));
  const [slotIdx, setSlotIdx] = useState(0);
  const [editing, setEditing] = useState(false);

  const unlocked = useMemo(() => SP.unlockedRunes((item) => ctrl.state.has(item)), [ctrl.state.inventory]);
  const char = chars[charIdx] ?? chars[0];

  const [el1, setEl1] = useState<SP.ElementKey>('fire');
  const [el2, setEl2] = useState<SP.ElementKey | ''>('');
  const [shape, setShape] = useState<SP.ShapeKey>('bolt');
  const [mod1, setMod1] = useState<SP.ModKey | ''>('');
  const [mod2, setMod2] = useState<SP.ModKey | ''>('');

  const startEdit = (idx: number) => {
    ctrl.audio.sfx('confirm');
    setSlotIdx(idx);
    const cur = char.spells[idx];
    if (cur) {
      setEl1(cur.els[0] ?? unlocked.element[0] ?? 'fire');
      setEl2(cur.els[1] ?? '');
      setShape(cur.shape);
      setMod1(cur.mods[0] ?? '');
      setMod2(cur.mods[1] ?? '');
    } else {
      setEl1(unlocked.element[0] ?? 'fire');
      setEl2('');
      setShape(unlocked.shape[0] ?? 'bolt');
      setMod1('');
      setMod2('');
    }
    setEditing(true);
  };

  const draftSpell = useMemo(() => {
    const els: SP.ElementKey[] = el2 ? [el1, el2] : [el1];
    const mods: SP.ModKey[] = [mod1, mod2].filter((m): m is SP.ModKey => Boolean(m));
    return SP.makeSpell(els, shape, mods);
  }, [el1, el2, shape, mod1, mod2]);

  const compiled = useMemo(() => SP.compileSpell(draftSpell), [draftSpell]);

  const saveDraft = () => {
    if (!compiled) {
      ctrl.audio.sfx('buzz');
      return;
    }
    char.spells[slotIdx] = draftSpell;
    ctrl.refreshHeroSpells();
    ctrl.audio.sfx('save');
    setEditing(false);
    ctrl.notifyStateChanged();
  };

  const clearSlot = () => {
    char.spells[slotIdx] = null;
    ctrl.refreshHeroSpells();
    ctrl.audio.sfx('cancel');
    setEditing(false);
    ctrl.notifyStateChanged();
  };

  const knownHybrids = useMemo(() => {
    const out: { a: string; b: string; name: string }[] = [];
    for (const [key, def] of Object.entries(SP.HYBRIDS)) {
      const [a, b] = key.split('+') as [SP.ElementKey, SP.ElementKey];
      if (unlocked.element.includes(a) && unlocked.element.includes(b)) {
        out.push({ a: SP.ELEMENTS[a].name, b: SP.ELEMENTS[b].name, name: def.name });
      }
    }
    return out;
  }, [unlocked]);

  return (
    <div className="fixed inset-0 z-30 flex items-center justify-center bg-black/55 p-3">
      <div className="w-full max-w-3xl grid grid-cols-1 md:grid-cols-[260px_1fr] gap-2.5 text-[#f0f0f0]">
        {/* Left: Hero Spellbook Slots */}
        <div className="rpg-window p-3 flex flex-col justify-between gap-2">
          <div>
            <div className="flex items-center justify-between mb-1">
              {chars.length > 1 ? (
                <button
                  type="button"
                  onClick={() => {
                    ctrl.audio.sfx('cursor');
                    setCharIdx((charIdx - 1 + chars.length) % chars.length);
                    setEditing(false);
                  }}
                  className="px-2 py-0.5 text-xs bg-[#2c3370] hover:bg-[#3e4896] border border-[#7878aa]"
                  aria-label="Previous Hero"
                >
                  &lt;
                </button>
              ) : (
                <span />
              )}
              <div className="text-center">
                <div className="text-sm font-bold text-[#ffde5a]">{char.name}</div>
                <div className="text-[10px] tracking-widest text-[#9aa0c4]">SPELLBOOK</div>
              </div>
              {chars.length > 1 ? (
                <button
                  type="button"
                  onClick={() => {
                    ctrl.audio.sfx('cursor');
                    setCharIdx((charIdx + 1) % chars.length);
                    setEditing(false);
                  }}
                  className="px-2 py-0.5 text-xs bg-[#2c3370] hover:bg-[#3e4896] border border-[#7878aa]"
                  aria-label="Next Hero"
                >
                  &gt;
                </button>
              ) : (
                <span />
              )}
            </div>

            <div className="space-y-2 mt-2">
              {[0, 1, 2, 3].map((i) => {
                const c = SP.compileSpell(char.spells[i]);
                const active = i === slotIdx;
                return (
                  <button
                    key={i}
                    type="button"
                    onClick={() => startEdit(i)}
                    className={`w-full text-left p-2 rounded border transition-colors ${
                      active
                        ? 'bg-[#2b3478] border-[#ffde5a]'
                        : 'bg-[#1a1f4a] border-[#52588a] hover:border-[#a0a8d8]'
                    }`}
                  >
                    <div className="flex items-center justify-between text-xs">
                      <span className="text-[#9aa0c4] mr-1.5">Slot {i + 1}</span>
                      {c && <span className="text-[#6aa8ff] tabular-nums">{c.cost} MP</span>}
                    </div>
                    {c ? (
                      <div className="mt-0.5">
                        <div className="text-xs font-bold truncate" style={{ color: rgbStr(c.color) }}>
                          {c.name}
                        </div>
                        <div className="text-[11px] text-[#c8cce4] tabular-nums">CD {c.cd}s</div>
                      </div>
                    ) : (
                      <div className="text-xs text-[#8d92b4] italic mt-0.5">- empty -</div>
                    )}
                  </button>
                );
              })}
            </div>
          </div>

          <button
            type="button"
            onClick={() => {
              ctrl.audio.sfx('cancel');
              onClose();
            }}
            className="w-full py-1.5 text-xs font-bold bg-[#2b326e] hover:bg-[#3b4592] border border-[#989ec4]"
          >
            Back (Esc)
          </button>
        </div>

        {/* Right: Known Runes or Slot Crafter */}
        <div className="rpg-window p-3.5 flex flex-col justify-between min-h-[340px]">
          {!editing ? (
            <div className="space-y-3">
              <div className="flex items-center justify-between border-b border-[#4c5286] pb-1.5">
                <h2 className="text-sm font-bold text-[#ffde5a]">Runes You Know</h2>
                <span className="text-[11px] text-[#9aa0c4]">Click a slot to craft</span>
              </div>

              <div className="space-y-2 text-xs">
                <div>
                  <span className="text-[#ffde5a] font-bold">Elements: </span>
                  <span>{unlocked.element.map((k) => SP.ELEMENTS[k].name).join(', ') || 'none yet'}</span>
                </div>
                <div>
                  <span className="text-[#ffde5a] font-bold">Shapes: </span>
                  <span>{unlocked.shape.map((k) => SP.SHAPES[k].name).join(', ') || 'none yet'}</span>
                </div>
                <div>
                  <span className="text-[#ffde5a] font-bold">Modifiers: </span>
                  <span>{unlocked.mod.map((k) => SP.MODS[k].name).join(', ') || 'none yet'}</span>
                </div>
              </div>

              <div className="pt-2 border-t border-[#4c5286]">
                <div className="text-xs text-[#9aa0c4] mb-1.5">Discovered Hybrids (combine two elements):</div>
                {knownHybrids.length > 0 ? (
                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-1 text-xs">
                    {knownHybrids.map((h) => (
                      <div key={h.name} className="text-[#c8dcff]">
                        {h.a} + {h.b} = <span className="text-[#ffde5a] font-bold">{h.name}</span>
                      </div>
                    ))}
                  </div>
                ) : (
                  <p className="text-xs text-[#9aa0c4]">Find more element runes in chests and shops to discover hybrids.</p>
                )}
              </div>
            </div>
          ) : (
            <div className="space-y-2.5">
              <div className="flex items-center justify-between border-b border-[#4c5286] pb-1.5">
                <h2 className="text-sm font-bold text-[#ffde5a]">Crafting Slot {slotIdx + 1}</h2>
                <button
                  type="button"
                  onClick={() => {
                    ctrl.audio.sfx('cancel');
                    setEditing(false);
                  }}
                  className="text-xs text-[#b0b6dc] hover:text-white"
                >
                  Cancel
                </button>
              </div>

              <div className="grid grid-cols-[100px_1fr] gap-y-2 gap-x-2 items-center text-xs">
                <label className="text-[#c8cce4]">Element 1</label>
                <select
                  aria-label="Element 1"
                  value={el1}
                  onChange={(e) => {
                    const v = e.target.value as SP.ElementKey;
                    setEl1(v);
                    if (el2 === v) setEl2('');
                    ctrl.audio.sfx('cursor');
                  }}
                  className="bg-[#15193c] border border-[#7878aa] px-2 py-1 text-[#ffde5a]"
                >
                  {unlocked.element.map((k) => (
                    <option key={k} value={k}>
                      {SP.ELEMENTS[k].name}
                    </option>
                  ))}
                </select>

                <label className="text-[#c8cce4]">Element 2</label>
                <select
                  aria-label="Element 2"
                  value={el2}
                  onChange={(e) => {
                    setEl2(e.target.value as SP.ElementKey | '');
                    ctrl.audio.sfx('cursor');
                  }}
                  className="bg-[#15193c] border border-[#7878aa] px-2 py-1 text-[#f0f0f0]"
                >
                  <option value="">(none)</option>
                  {unlocked.element
                    .filter((k) => k !== el1)
                    .map((k) => (
                      <option key={k} value={k}>
                        {SP.ELEMENTS[k].name}
                      </option>
                    ))}
                </select>

                <label className="text-[#c8cce4]">Shape</label>
                <select
                  aria-label="Shape"
                  value={shape}
                  onChange={(e) => {
                    setShape(e.target.value as SP.ShapeKey);
                    ctrl.audio.sfx('cursor');
                  }}
                  className="bg-[#15193c] border border-[#7878aa] px-2 py-1 text-[#ffde5a]"
                >
                  {unlocked.shape.map((k) => (
                    <option key={k} value={k}>
                      {SP.SHAPES[k].name} — {SP.SHAPES[k].desc}
                    </option>
                  ))}
                </select>

                <label className="text-[#c8cce4]">Modifier 1</label>
                <select
                  aria-label="Modifier 1"
                  value={mod1}
                  onChange={(e) => {
                    const v = e.target.value as SP.ModKey | '';
                    setMod1(v);
                    if (mod2 === v) setMod2('');
                    ctrl.audio.sfx('cursor');
                  }}
                  className="bg-[#15193c] border border-[#7878aa] px-2 py-1 text-[#f0f0f0]"
                >
                  <option value="">(none)</option>
                  {unlocked.mod.map((k) => (
                    <option key={k} value={k}>
                      {SP.MODS[k].name} — {SP.MODS[k].desc}
                    </option>
                  ))}
                </select>

                <label className="text-[#c8cce4]">Modifier 2</label>
                <select
                  aria-label="Modifier 2"
                  value={mod2}
                  onChange={(e) => {
                    setMod2(e.target.value as SP.ModKey | '');
                    ctrl.audio.sfx('cursor');
                  }}
                  className="bg-[#15193c] border border-[#7878aa] px-2 py-1 text-[#f0f0f0]"
                >
                  <option value="">(none)</option>
                  {unlocked.mod
                    .filter((k) => k !== mod1)
                    .map((k) => (
                      <option key={k} value={k}>
                        {SP.MODS[k].name} — {SP.MODS[k].desc}
                      </option>
                    ))}
                </select>
              </div>

              {/* Live Compiled Preview */}
              {compiled && (
                <div className="bg-[#141838] border border-[#4c5286] p-2.5 rounded space-y-1">
                  <div className="flex items-center justify-between">
                    <span className="text-sm font-bold" style={{ color: rgbStr(compiled.color) }}>
                      {compiled.name}
                    </span>
                    <span className="text-xs text-[#c8dcff] tabular-nums">
                      MP {compiled.cost} · CD {compiled.cd}s
                    </span>
                  </div>
                  <div className="text-xs text-[#c8e6ff]">{SP.describeSpell(compiled)}</div>
                </div>
              )}

              <div className="flex gap-2 pt-1">
                <button
                  type="button"
                  onClick={saveDraft}
                  className="flex-1 py-1.5 text-xs font-bold bg-[#23543a] hover:bg-[#2d6e4b] text-[#9affb8] border border-[#6ad490]"
                >
                  Save Spell
                </button>
                <button
                  type="button"
                  onClick={clearSlot}
                  className="px-3 py-1.5 text-xs font-bold bg-[#54232d] hover:bg-[#6e2d3b] text-[#ff9ea8] border border-[#c46a74]"
                >
                  Clear Slot
                </button>
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  );
};
