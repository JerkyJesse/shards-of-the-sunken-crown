/** Pause Menu modal: Party overview, Items, Equip (with Optimize), Status, Quests, Bestiary, Options, Quit. */
import React, { useMemo, useState } from 'react';
import { getEnemyDataUrl, getSpriteDataUrl } from '../game/assets';
import type { GameController } from '../game/controller';
import * as db from '../game/db';
import type { StatKey } from '../game/db';
import { compileSpell } from '../game/spells';
import { fmtTime, type Character } from '../game/state';
import { getMap } from '../game/worldData';

interface Props {
  ctrl: GameController;
  onClose: () => void;
}

type SubPanel = 'main' | 'items' | 'equip' | 'status' | 'quests' | 'bestiary' | 'options' | 'quit';

const STAT_LABELS: [StatKey, string][] = [
  ['atk', 'Attack'],
  ['def', 'Defense'],
  ['mag', 'Magic'],
  ['res', 'Resist'],
  ['agi', 'Agility'],
];

const EQUIP_SLOTS: ['weapon' | 'armor' | 'acc', string][] = [
  ['weapon', 'Weapon'],
  ['armor', 'Armor'],
  ['acc', 'Accessory'],
];

const OPT_WEIGHTS: Record<string, Partial<Record<StatKey, number>>> = {
  warrior: { atk: 2.0, def: 1.2, hp: 0.2, agi: 0.8, res: 0.6, mag: 0.1, mp: 0.1 },
  mage: { mag: 2.0, res: 1.0, mp: 0.5, def: 0.8, hp: 0.2, agi: 0.6, atk: 0.1 },
  cleric: { mag: 1.4, def: 1.2, res: 1.2, atk: 1.0, mp: 0.4, hp: 0.2, agi: 0.5 },
};

function equipScore(m: Character, itemId: string | null): number {
  if (!itemId) return 0;
  const it = db.ITEMS[itemId];
  if (!it?.stats) return 0;
  const w = OPT_WEIGHTS[m.cls] ?? {};
  let s = 0;
  for (const [k, v] of Object.entries(it.stats)) {
    s += (w[k as StatKey] ?? 0) * (v ?? 0);
  }
  return s;
}

export const MenuModal: React.FC<Props> = ({ ctrl, onClose }) => {
  const [panel, setPanel] = useState<SubPanel>('main');
  const [itemTab, setItemTab] = useState<'consumable' | 'gear' | 'key'>('consumable');
  const [selectedItem, setSelectedItem] = useState<string | null>(null);
  const [heroIdx, setHeroIdx] = useState(0);
  const [bestiaryIdx, setBestiaryIdx] = useState(0);
  const [statusMsg, setStatusMsg] = useState('');
  const [, setTick] = useState(0);

  const st = ctrl.state;
  const hero = st.party[heroIdx] ?? st.party[0];
  const mapName = getMap(st.mapId).name;

  const spriteUrls = useMemo(() => {
    const out: Record<string, string> = {};
    for (const m of st.party) out[m.id] = getSpriteDataUrl(m.sprite, 'down');
    return out;
  }, [st.party]);

  const useConsumable = (itemKey: string, target: Character | null) => {
    const it = db.ITEMS[itemKey];
    if (!it?.effect || it.battle_only) {
      ctrl.audio.sfx('buzz');
      return;
    }
    const [eff, val] = it.effect;
    const targets = eff === 'heal_all' ? st.party : target ? [target] : [];
    let ok = false;
    for (const m of targets) {
      if (eff === 'revive') {
        if (!m.alive && typeof val === 'number') {
          m.hp = Math.max(1, Math.trunc(m.maxHp * val));
          ok = true;
        }
        continue;
      }
      if (!m.alive) continue;
      if ((eff === 'heal' || eff === 'heal_all') && typeof val === 'number' && m.hp < m.maxHp) {
        m.hp = Math.min(m.maxHp, m.hp + val);
        ok = true;
      } else if (eff === 'mp' && typeof val === 'number' && m.mp < m.maxMp) {
        m.mp = Math.min(m.maxMp, m.mp + val);
        ok = true;
      } else if (eff === 'full' && (m.hp < m.maxHp || m.mp < m.maxMp)) {
        m.hp = m.maxHp;
        m.mp = m.maxMp;
        ok = true;
      } else if (eff === 'cure' && m.status.size > 0) {
        if (val === 'all') m.status.clear();
        else if (typeof val === 'string') m.status.delete(val);
        ok = true;
      }
    }
    if (ok) {
      st.removeItem(itemKey, 1);
      ctrl.audio.sfx('heal');
      setStatusMsg(`Used ${it.name}.`);
      if (!st.has(itemKey)) setSelectedItem(null);
      setTick((t) => t + 1);
      ctrl.notifyStateChanged();
    } else {
      ctrl.audio.sfx('buzz');
      setStatusMsg('No effect.');
    }
  };

  const changeEquip = (slot: 'weapon' | 'armor' | 'acc', nextItem: string | null) => {
    const old = hero.equip[slot];
    if (old === nextItem) return;
    if (old) st.addItem(old, 1);
    if (nextItem) st.removeItem(nextItem, 1);
    hero.equip[slot] = nextItem;
    hero.clamp();
    ctrl.audio.sfx('confirm');
    setTick((t) => t + 1);
    ctrl.notifyStateChanged();
  };

  const optimizeHero = () => {
    for (const [slot] of EQUIP_SLOTS) {
      const old = hero.equip[slot];
      const pool: (string | null)[] = [old];
      for (const [k] of st.itemsOf(slot)) {
        if (hero.canEquip(k)) pool.push(k);
      }
      let best: string | null = old;
      let bestScore = equipScore(hero, old);
      for (const cand of pool) {
        const sc = equipScore(hero, cand);
        if (sc > bestScore) {
          best = cand;
          bestScore = sc;
        }
      }
      if (best !== old) {
        if (old) st.addItem(old, 1);
        if (best) st.removeItem(best, 1);
        hero.equip[slot] = best;
      }
    }
    hero.clamp();
    ctrl.audio.sfx('save');
    setTick((t) => t + 1);
    ctrl.notifyStateChanged();
  };

  const bestiaryIds = useMemo(() => Object.keys(db.ENEMIES), []);
  const activeBestiaryId = bestiaryIds[bestiaryIdx] ?? bestiaryIds[0];
  const bestiarySeen = st.bestiary.has(activeBestiaryId);
  const bestiaryImg = useMemo(
    () => (bestiarySeen ? getEnemyDataUrl(db.ENEMIES[activeBestiaryId].sprite, db.ENEMIES[activeBestiaryId].palette ?? 0) : ''),
    [activeBestiaryId, bestiarySeen],
  );

  return (
    <div className="fixed inset-0 z-30 flex items-center justify-center bg-black/55 p-3">
      <div className="w-full max-w-3xl text-[#f0f0f0]">
        {panel === 'main' && (
          <div className="grid grid-cols-1 md:grid-cols-[1fr_170px] gap-2.5">
            {/* Party Overview */}
            <div className="rpg-window p-3.5 space-y-3 min-h-[340px]">
              <div className="text-xs tracking-widest text-[#9aa0c4] border-b border-[#4c5286] pb-1">PARTY</div>
              <div className="space-y-3">
                {st.party.map((m) => {
                  const nxt = m.xpToNext();
                  return (
                    <div key={m.id} className="flex items-center gap-3 bg-[#151a40] border border-[#454b7e] p-2.5">
                      <img
                        src={spriteUrls[m.id]}
                        alt={m.name}
                        className="w-10 h-10 shrink-0"
                        style={{ imageRendering: 'pixelated' }}
                      />
                      <div className="flex-1 min-w-0 space-y-1">
                        <div className="flex items-baseline justify-between gap-2">
                          <span className="font-bold text-sm text-[#ffde5a]">{m.name}</span>
                          <span className="text-xs text-[#9aa0c4]">
                            Lv.{m.level} {db.CLASSES[m.cls].name}
                          </span>
                        </div>
                        <div className="grid grid-cols-2 gap-2 text-[11px] tabular-nums">
                          <div>
                            <div className="flex justify-between">
                              <span className="text-[#9aa0c4]">HP</span>
                              <span>
                                {m.hp}/{m.maxHp}
                              </span>
                            </div>
                            <div className="h-2 bg-[#141422] border border-[#6c7092]">
                              <div
                                className="h-full bg-[#5adc6e]"
                                style={{ width: `${Math.max(0, Math.min(100, (m.hp / Math.max(1, m.maxHp)) * 100))}%` }}
                              />
                            </div>
                          </div>
                          <div>
                            <div className="flex justify-between">
                              <span className="text-[#9aa0c4]">MP</span>
                              <span>
                                {m.mp}/{m.maxMp}
                              </span>
                            </div>
                            <div className="h-2 bg-[#141422] border border-[#6c7092]">
                              <div
                                className="h-full bg-[#5a96ff]"
                                style={{ width: `${Math.max(0, Math.min(100, (m.mp / Math.max(1, m.maxMp)) * 100))}%` }}
                              />
                            </div>
                          </div>
                        </div>
                        <div className="flex justify-between text-[11px] text-[#b4b8d8] tabular-nums">
                          <span>EXP {m.xp}</span>
                          <span>{nxt > 0 ? `Next ${nxt}` : 'MAX'}</span>
                        </div>
                      </div>
                    </div>
                  );
                })}
              </div>
            </div>

            {/* Right Sidebar: Commands + Summary */}
            <div className="flex flex-col gap-2.5">
              <div className="rpg-window p-2 flex flex-col gap-1">
                {(
                  [
                    ['Items', () => setPanel('items')],
                    ['Spellcraft', () => ctrl.openSpellcraft(0)],
                    ['Equip', () => setPanel('equip')],
                    ['Status', () => setPanel('status')],
                    ['Quests', () => setPanel('quests')],
                    ['Bestiary', () => setPanel('bestiary')],
                    ['Save', () => ctrl.openSaveModal()],
                    ['Options', () => setPanel('options')],
                    ['Quit', () => setPanel('quit')],
                  ] as [string, () => void][]
                ).map(([label, fn]) => (
                  <button
                    key={label}
                    type="button"
                    onClick={() => {
                      ctrl.audio.sfx('confirm');
                      setStatusMsg('');
                      fn();
                    }}
                    className="w-full text-left px-2.5 py-1 text-xs font-bold hover:bg-[#323c84] hover:text-[#ffde5a] transition-colors"
                  >
                    {label}
                  </button>
                ))}
                <button
                  type="button"
                  onClick={() => {
                    ctrl.audio.sfx('cancel');
                    onClose();
                  }}
                  className="mt-1 w-full text-center py-1 text-xs bg-[#2b326e] hover:bg-[#3b4592] border border-[#989ec4]"
                >
                  Resume (Esc)
                </button>
              </div>

              <div className="rpg-window p-2.5 text-xs space-y-1.5">
                <div className="flex justify-between">
                  <span className="text-[#9aa0c4]">Gold</span>
                  <span className="font-bold text-[#ffde5a] tabular-nums">{st.gold}G</span>
                </div>
                <div className="flex justify-between">
                  <span className="text-[#9aa0c4]">Time</span>
                  <span className="tabular-nums">{fmtTime(st.playTime)}</span>
                </div>
                <div>
                  <div className="text-[#9aa0c4] mb-1">Crown Shards</div>
                  <div className="flex justify-between px-1">
                    {[1, 2, 3, 4, 5].map((k) => (
                      <span
                        key={k}
                        aria-label={`Shard ${k} ${st.has(`shard_${k}`) ? 'collected' : 'missing'}`}
                        className={`inline-block w-3.5 h-3.5 rotate-45 border ${
                          st.has(`shard_${k}`)
                            ? 'bg-[#ffde5a] border-[#fff6c0]'
                            : 'bg-[#2a2e4a] border-[#525882]'
                        }`}
                      />
                    ))}
                  </div>
                </div>
                <div className="text-center text-[11px] text-[#9aa0c4] pt-1 border-t border-[#454b7e] truncate">
                  {mapName}
                </div>
              </div>
            </div>
          </div>
        )}

        {panel === 'items' && (
          <div className="rpg-window p-3.5 space-y-2.5">
            <div className="flex items-center justify-between border-b border-[#4c5286] pb-2">
              <div className="flex gap-1.5">
                {(
                  [
                    ['consumable', 'Items'],
                    ['gear', 'Equipment'],
                    ['key', 'Key / Runes'],
                  ] as const
                ).map(([t, label]) => (
                  <button
                    key={t}
                    type="button"
                    onClick={() => {
                      ctrl.audio.sfx('cursor');
                      setItemTab(t);
                      setSelectedItem(null);
                      setStatusMsg('');
                    }}
                    className={`px-2.5 py-1 text-xs font-bold border ${
                      itemTab === t
                        ? 'bg-[#35408e] text-[#ffde5a] border-[#ffde5a]'
                        : 'bg-[#1a1f4a] text-[#9aa0c4] border-[#52588a]'
                    }`}
                  >
                    {label}
                  </button>
                ))}
              </div>
              <button
                type="button"
                onClick={() => {
                  ctrl.audio.sfx('cancel');
                  setPanel('main');
                }}
                className="px-2.5 py-1 text-xs bg-[#2b326e] hover:bg-[#3b4592] border border-[#989ec4]"
              >
                Back
              </button>
            </div>

            {statusMsg && <div className="text-xs text-[#9affb8]">{statusMsg}</div>}

            <div className="grid grid-cols-1 md:grid-cols-[1fr_220px] gap-2.5">
              <div className="max-h-60 overflow-y-auto space-y-1 pr-1">
                {(() => {
                  const list =
                    itemTab === 'consumable'
                      ? st.itemsOf('consumable')
                      : itemTab === 'gear'
                        ? st.itemsOf('weapon', 'armor', 'acc')
                        : st.itemsOf('key', 'rune');
                  if (list.length === 0) return <div className="text-xs text-[#9aa0c4] p-2">Nothing here.</div>;
                  return list.map(([k, n]) => {
                    const it = db.ITEMS[k];
                    return (
                      <button
                        key={k}
                        type="button"
                        onClick={() => {
                          ctrl.audio.sfx('cursor');
                          setSelectedItem(k);
                        }}
                        className={`w-full flex justify-between px-2.5 py-1.5 text-xs border ${
                          selectedItem === k ? 'bg-[#2a3375] border-[#ffde5a]' : 'bg-[#171c44] border-[#444a7c]'
                        }`}
                      >
                        <span className="font-bold">{it.name}</span>
                        <span className="text-[#c8dcff] tabular-nums">x{n}</span>
                      </button>
                    );
                  });
                })()}
              </div>

              <div className="bg-[#141838] border border-[#4c5286] p-2.5 text-xs space-y-2">
                {selectedItem && db.ITEMS[selectedItem] ? (
                  <>
                    <div className="font-bold text-[#ffde5a]">{db.ITEMS[selectedItem].name}</div>
                    <p className="text-[#d6daf0]">{db.ITEMS[selectedItem].desc}</p>
                    {db.ITEMS[selectedItem].stats && (
                      <div className="text-[#9affb8]">
                        {Object.entries(db.ITEMS[selectedItem].stats!)
                          .map(([k, v]) => `${k.toUpperCase()} +${v}`)
                          .join(', ')}
                      </div>
                    )}
                    {itemTab === 'consumable' && db.ITEMS[selectedItem].effect && !db.ITEMS[selectedItem].battle_only && (
                      <div className="pt-2 border-t border-[#3b4172] space-y-1">
                        {db.ITEMS[selectedItem].effect![0] === 'heal_all' ? (
                          <button
                            type="button"
                            onClick={() => useConsumable(selectedItem, null)}
                            className="w-full py-1 text-xs font-bold bg-[#23543a] hover:bg-[#2d6e4b] border border-[#6ad490]"
                          >
                            Use on Party
                          </button>
                        ) : (
                          <>
                            <div className="text-[11px] text-[#9aa0c4]">Use on:</div>
                            {st.party.map((m) => (
                              <button
                                key={m.id}
                                type="button"
                                onClick={() => useConsumable(selectedItem, m)}
                                className="w-full flex justify-between px-2 py-1 text-[11px] bg-[#212961] hover:bg-[#313d8c] border border-[#5c639c]"
                              >
                                <span>{m.name}</span>
                                <span className="tabular-nums">
                                  {m.hp}/{m.maxHp} HP
                                </span>
                              </button>
                            ))}
                          </>
                        )}
                      </div>
                    )}
                  </>
                ) : (
                  <div className="text-[#9aa0c4]">Select an item to inspect or use.</div>
                )}
              </div>
            </div>
          </div>
        )}

        {panel === 'equip' && (
          <div className="rpg-window p-3.5 space-y-3">
            <div className="flex items-center justify-between border-b border-[#4c5286] pb-2">
              <div className="flex items-center gap-2">
                {st.party.map((m, idx) => (
                  <button
                    key={m.id}
                    type="button"
                    onClick={() => {
                      ctrl.audio.sfx('cursor');
                      setHeroIdx(idx);
                    }}
                    className={`px-2.5 py-1 text-xs font-bold border ${
                      idx === heroIdx
                        ? 'bg-[#35408e] text-[#ffde5a] border-[#ffde5a]'
                        : 'bg-[#1a1f4a] text-[#9aa0c4] border-[#52588a]'
                    }`}
                  >
                    {m.name}
                  </button>
                ))}
              </div>
              <div className="flex gap-2">
                <button
                  type="button"
                  onClick={optimizeHero}
                  className="px-2.5 py-1 text-xs font-bold bg-[#23543a] hover:bg-[#2d6e4b] text-[#9affb8] border border-[#6ad490]"
                >
                  Optimize
                </button>
                <button
                  type="button"
                  onClick={() => {
                    ctrl.audio.sfx('cancel');
                    setPanel('main');
                  }}
                  className="px-2.5 py-1 text-xs bg-[#2b326e] hover:bg-[#3b4592] border border-[#989ec4]"
                >
                  Back
                </button>
              </div>
            </div>

            <div className="grid grid-cols-1 md:grid-cols-2 gap-3 text-xs">
              <div className="space-y-2.5">
                {EQUIP_SLOTS.map(([slot, label]) => {
                  const equipped = hero.equip[slot];
                  const invOpts = st.itemsOf(slot).filter(([k]) => hero.canEquip(k));
                  return (
                    <div key={slot} className="space-y-1">
                      <label className="text-[#9aa0c4] block">{label}</label>
                      <select
                        aria-label={label}
                        value={equipped ?? ''}
                        onChange={(e) => changeEquip(slot, e.target.value || null)}
                        className="w-full bg-[#15193c] border border-[#7878aa] px-2 py-1.5 text-[#ffde5a]"
                      >
                        <option value="">(Unequipped)</option>
                        {equipped && <option value={equipped}>{db.ITEMS[equipped].name} (Equipped)</option>}
                        {invOpts.map(([k, count]) => (
                          <option key={k} value={k}>
                            {db.ITEMS[k].name} (x{count})
                          </option>
                        ))}
                      </select>
                    </div>
                  );
                })}
              </div>

              <div className="bg-[#141838] border border-[#4c5286] p-3 space-y-1.5 tabular-nums">
                <div className="font-bold text-[#ffde5a] mb-1">
                  {hero.name} — {db.CLASSES[hero.cls].name} Lv.{hero.level}
                </div>
                <div className="flex justify-between">
                  <span className="text-[#9aa0c4]">Max HP</span>
                  <span>{hero.maxHp}</span>
                </div>
                <div className="flex justify-between">
                  <span className="text-[#9aa0c4]">Max MP</span>
                  <span>{hero.maxMp}</span>
                </div>
                {STAT_LABELS.map(([k, label]) => (
                  <div key={k} className="flex justify-between">
                    <span className="text-[#9aa0c4]">{label}</span>
                    <span>{hero.stat(k)}</span>
                  </div>
                ))}
              </div>
            </div>
          </div>
        )}

        {panel === 'status' && (
          <div className="rpg-window p-3.5 space-y-3">
            <div className="flex items-center justify-between border-b border-[#4c5286] pb-2">
              <div className="flex gap-2">
                {st.party.map((m, idx) => (
                  <button
                    key={m.id}
                    type="button"
                    onClick={() => {
                      ctrl.audio.sfx('cursor');
                      setHeroIdx(idx);
                    }}
                    className={`px-2.5 py-1 text-xs font-bold border ${
                      idx === heroIdx
                        ? 'bg-[#35408e] text-[#ffde5a] border-[#ffde5a]'
                        : 'bg-[#1a1f4a] text-[#9aa0c4] border-[#52588a]'
                    }`}
                  >
                    {m.name}
                  </button>
                ))}
              </div>
              <button
                type="button"
                onClick={() => {
                  ctrl.audio.sfx('cancel');
                  setPanel('main');
                }}
                className="px-2.5 py-1 text-xs bg-[#2b326e] hover:bg-[#3b4592] border border-[#989ec4]"
              >
                Back
              </button>
            </div>

            <div className="grid grid-cols-1 md:grid-cols-2 gap-3 text-xs">
              <div className="bg-[#141838] border border-[#4c5286] p-3 space-y-1.5 tabular-nums">
                <div className="flex items-center gap-3 pb-2 border-b border-[#3a4070]">
                  <img src={spriteUrls[hero.id]} alt={hero.name} className="w-10 h-10" style={{ imageRendering: 'pixelated' }} />
                  <div>
                    <div className="text-sm font-bold text-[#ffde5a]">{hero.name}</div>
                    <div className="text-[#9aa0c4]">
                      Lv.{hero.level} {db.CLASSES[hero.cls].name}
                    </div>
                  </div>
                </div>
                <div className="flex justify-between">
                  <span className="text-[#9aa0c4]">HP</span>
                  <span>
                    {hero.hp} / {hero.maxHp}
                  </span>
                </div>
                <div className="flex justify-between">
                  <span className="text-[#9aa0c4]">MP</span>
                  <span>
                    {hero.mp} / {hero.maxMp}
                  </span>
                </div>
                {STAT_LABELS.map(([k, label]) => (
                  <div key={k} className="flex justify-between">
                    <span className="text-[#9aa0c4]">{label}</span>
                    <span>
                      {hero.stat(k)} ({hero.baseStat(k)} + {hero.gearBonus(k)})
                    </span>
                  </div>
                ))}
              </div>

              <div className="bg-[#141838] border border-[#4c5286] p-3 space-y-2">
                <div className="font-bold text-[#ffde5a]">Equipped Spells</div>
                {hero.spells.map((s, i) => {
                  const c = compileSpell(s);
                  return (
                    <div key={i} className="flex justify-between bg-[#1b2050] px-2 py-1 border border-[#454b7e]">
                      <span>
                        {i + 1}. {c ? c.name : '- empty -'}
                      </span>
                      {c && <span className="text-[#6aa8ff] tabular-nums">{c.cost} MP</span>}
                    </div>
                  );
                })}
                <div className="pt-2 border-t border-[#3a4070] text-[#b8bedc] space-y-1">
                  <div>Weapon Element: {hero.weaponElement() ?? 'None'}</div>
                  <div>Immunities: {Array.from(hero.immunities()).join(', ') || 'None'}</div>
                </div>
              </div>
            </div>
          </div>
        )}

        {panel === 'quests' && (
          <div className="rpg-window p-3.5 space-y-3">
            <div className="flex items-center justify-between border-b border-[#4c5286] pb-2">
              <h2 className="text-sm font-bold text-[#ffde5a]">Quest Log</h2>
              <button
                type="button"
                onClick={() => {
                  ctrl.audio.sfx('cancel');
                  setPanel('main');
                }}
                className="px-2.5 py-1 text-xs bg-[#2b326e] hover:bg-[#3b4592] border border-[#989ec4]"
              >
                Back
              </button>
            </div>
            <div className="max-h-72 overflow-y-auto space-y-2 text-xs pr-1">
              {Object.entries(st.quests).length === 0 ? (
                <div className="text-[#9aa0c4] p-2">No active quests yet. Speak with Elder Maren in Brinehollow.</div>
              ) : (
                Object.entries(st.quests).map(([qid, stage]) => {
                  const q = db.QUESTS[qid];
                  if (!q) return null;
                  const maxStage = Math.max(...Object.keys(q.stages).map(Number));
                  const complete = stage >= maxStage;
                  return (
                    <div key={qid} className="bg-[#151a40] border border-[#454b7e] p-2.5 space-y-1">
                      <div className="flex items-center justify-between">
                        <span className="font-bold text-[#ffde5a]">{q.name}</span>
                        <span className={complete ? 'text-[#9affb8]' : 'text-[#c8dcff]'}>
                          {complete ? 'Complete' : 'Active'}
                        </span>
                      </div>
                      <p className="text-[#d6daf0]">{q.stages[stage] ?? ''}</p>
                    </div>
                  );
                })
              )}
            </div>
          </div>
        )}

        {panel === 'bestiary' && (
          <div className="rpg-window p-3.5 space-y-3">
            <div className="flex items-center justify-between border-b border-[#4c5286] pb-2">
              <h2 className="text-sm font-bold text-[#ffde5a]">
                Bestiary ({st.bestiary.size}/{bestiaryIds.length})
              </h2>
              <button
                type="button"
                onClick={() => {
                  ctrl.audio.sfx('cancel');
                  setPanel('main');
                }}
                className="px-2.5 py-1 text-xs bg-[#2b326e] hover:bg-[#3b4592] border border-[#989ec4]"
              >
                Back
              </button>
            </div>
            <div className="grid grid-cols-1 md:grid-cols-[200px_1fr] gap-2.5 text-xs">
              <div className="max-h-64 overflow-y-auto space-y-1 pr-1">
                {bestiaryIds.map((eid, idx) => {
                  const seen = st.bestiary.has(eid);
                  return (
                    <button
                      key={eid}
                      type="button"
                      onClick={() => {
                        ctrl.audio.sfx('cursor');
                        setBestiaryIdx(idx);
                      }}
                      className={`w-full text-left px-2 py-1 border ${
                        idx === bestiaryIdx
                          ? 'bg-[#2a3375] border-[#ffde5a] text-[#ffde5a]'
                          : 'bg-[#171c44] border-[#444a7c] text-[#d6daf0]'
                      }`}
                    >
                      {seen ? db.ENEMIES[eid].name : '???'}
                    </button>
                  );
                })}
              </div>
              <div className="bg-[#141838] border border-[#4c5286] p-3 flex flex-col justify-between">
                {bestiarySeen ? (
                  (() => {
                    const e = db.ENEMIES[activeBestiaryId];
                    return (
                      <div className="space-y-2">
                        <div className="flex items-center gap-4">
                          <img
                            src={bestiaryImg}
                            alt={e.name}
                            className="max-h-24 max-w-28 object-contain"
                            style={{ imageRendering: 'pixelated' }}
                          />
                          <div className="space-y-1 tabular-nums">
                            <div className="text-sm font-bold text-[#ffde5a]">{e.name}</div>
                            <div>
                              HP {e.hp} · ATK {e.atk} · DEF {e.def}
                            </div>
                            <div>
                              MAG {e.mag} · RES {e.res} · AGI {e.agi}
                            </div>
                            <div className="text-[#c8dcff]">
                              EXP {e.xp} · Gold {e.gold}G
                            </div>
                          </div>
                        </div>
                        <div className="pt-2 border-t border-[#3b4172] space-y-1 text-[#d6daf0]">
                          <div>Weak: {e.weak.join(', ') || 'None'}</div>
                          <div>Resist: {e.resist.join(', ') || 'None'}</div>
                          <div>Absorb: {e.absorb.join(', ') || 'None'}</div>
                        </div>
                      </div>
                    );
                  })()
                ) : (
                  <div className="text-[#9aa0c4] m-auto">Defeat this creature to record its entry.</div>
                )}
              </div>
            </div>
          </div>
        )}

        {panel === 'options' && (
          <div className="rpg-window p-4 max-w-md mx-auto space-y-3 text-xs">
            <div className="flex items-center justify-between border-b border-[#4c5286] pb-2">
              <h2 className="text-sm font-bold text-[#ffde5a]">Options</h2>
              <button
                type="button"
                onClick={() => {
                  ctrl.audio.sfx('cancel');
                  setPanel('main');
                }}
                className="px-2.5 py-1 bg-[#2b326e] hover:bg-[#3b4592] border border-[#989ec4]"
              >
                Back
              </button>
            </div>
            <label className="block space-y-1">
              <div className="flex justify-between">
                <span>Music Volume</span>
                <span className="tabular-nums">{Math.round(ctrl.options.music * 100)}%</span>
              </div>
              <input
                type="range"
                min={0}
                max={1}
                step={0.05}
                value={ctrl.options.music}
                onChange={(e) => ctrl.updateOptions({ music: parseFloat(e.target.value) })}
                className="w-full accent-[#ffde5a]"
              />
            </label>
            <label className="block space-y-1">
              <div className="flex justify-between">
                <span>SFX Volume</span>
                <span className="tabular-nums">{Math.round(ctrl.options.sfx * 100)}%</span>
              </div>
              <input
                type="range"
                min={0}
                max={1}
                step={0.05}
                value={ctrl.options.sfx}
                onChange={(e) => ctrl.updateOptions({ sfx: parseFloat(e.target.value) })}
                className="w-full accent-[#ffde5a]"
              />
            </label>
          </div>
        )}

        {panel === 'quit' && (
          <div className="rpg-window p-4 max-w-sm mx-auto space-y-3 text-xs text-center">
            <p className="text-sm text-[#f0f0f0]">Return to the title screen? Unsaved progress will be lost.</p>
            <div className="flex gap-2 justify-center">
              <button
                type="button"
                onClick={() => ctrl.goToTitle()}
                className="px-4 py-1.5 font-bold bg-[#54232d] hover:bg-[#6e2d3b] text-[#ff9ea8] border border-[#c46a74]"
              >
                Quit to Title
              </button>
              <button
                type="button"
                onClick={() => {
                  ctrl.audio.sfx('cancel');
                  setPanel('main');
                }}
                className="px-4 py-1.5 font-bold bg-[#2b326e] hover:bg-[#3b4592] border border-[#989ec4]"
              >
                Cancel
              </button>
            </div>
          </div>
        )}
      </div>
    </div>
  );
};
