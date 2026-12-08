/** Shop (buy/sell) and 3-slot Save/Load modals. */
import React, { useState } from 'react';
import type { GameController } from '../game/controller';
import * as db from '../game/db';
import { SAVE_SLOTS } from '../game/settings';
import { fmtTime, slotSummary } from '../game/state';

interface ShopProps {
  ctrl: GameController;
  shopId: string;
  onClose: () => void;
}

export const ShopModal: React.FC<ShopProps> = ({ ctrl, shopId, onClose }) => {
  const [tab, setTab] = useState<'buy' | 'sell'>('buy');
  const [selKey, setSelKey] = useState<string>(db.SHOPS[shopId]?.[0] ?? '');
  const [msg, setMsg] = useState('Welcome! Take a look.');
  const [, setTick] = useState(0);

  const st = ctrl.state;
  const buyList = db.SHOPS[shopId] ?? [];
  const sellList = st.itemsOf('consumable', 'weapon', 'armor', 'acc');

  const activeItem = selKey && db.ITEMS[selKey] ? db.ITEMS[selKey] : null;

  const doBuy = (key: string, qty = 1) => {
    const it = db.ITEMS[key];
    if (!it) return;
    const cost = (it.price ?? 0) * qty;
    if (st.gold < cost) {
      ctrl.audio.sfx('buzz');
      setMsg("You can't afford that.");
      return;
    }
    st.gold -= cost;
    st.addItem(key, qty);
    ctrl.audio.sfx('buy');
    setMsg(`Bought ${qty > 1 ? `${qty} ` : ''}${it.name}. Thank you!`);
    setTick((t) => t + 1);
    ctrl.notifyStateChanged();
  };

  const doSell = (key: string, qty = 1) => {
    const it = db.ITEMS[key];
    const have = st.count(key);
    const price = it?.price ?? 0;
    if (!it || have <= 0 || price <= 0) return;
    const n = Math.min(qty, have);
    const gain = Math.trunc(price / 2) * n;
    st.gold += gain;
    st.removeItem(key, n);
    ctrl.audio.sfx('buy');
    setMsg(`Sold ${n} ${it.name} for ${gain}G.`);
    if (st.count(key) === 0) setSelKey('');
    setTick((t) => t + 1);
    ctrl.notifyStateChanged();
  };

  return (
    <div className="fixed inset-0 z-30 flex items-center justify-center bg-black/55 p-3">
      <div className="w-full max-w-2xl rpg-window p-3.5 text-[#f0f0f0] space-y-2.5">
        <div className="flex items-center justify-between border-b border-[#4c5286] pb-2">
          <div className="flex gap-2">
            <button
              type="button"
              onClick={() => {
                ctrl.audio.sfx('cursor');
                setTab('buy');
                setSelKey(buyList[0] ?? '');
              }}
              className={`px-3 py-1 text-xs font-bold border ${
                tab === 'buy' ? 'bg-[#35408e] text-[#ffde5a] border-[#ffde5a]' : 'bg-[#1a1f4a] text-[#9aa0c4] border-[#52588a]'
              }`}
            >
              Buy
            </button>
            <button
              type="button"
              onClick={() => {
                ctrl.audio.sfx('cursor');
                setTab('sell');
                setSelKey(sellList[0]?.[0] ?? '');
              }}
              className={`px-3 py-1 text-xs font-bold border ${
                tab === 'sell' ? 'bg-[#35408e] text-[#ffde5a] border-[#ffde5a]' : 'bg-[#1a1f4a] text-[#9aa0c4] border-[#52588a]'
              }`}
            >
              Sell
            </button>
          </div>
          <div className="flex items-center gap-3">
            <span className="text-xs font-bold text-[#ffde5a] tabular-nums">Gold: {st.gold}G</span>
            <button
              type="button"
              onClick={() => {
                ctrl.audio.sfx('cancel');
                onClose();
              }}
              className="px-2.5 py-1 text-xs bg-[#2b326e] hover:bg-[#3b4592] border border-[#989ec4]"
            >
              Leave
            </button>
          </div>
        </div>

        <div className="text-xs text-[#c8dcff] bg-[#141838] px-2.5 py-1.5 border border-[#454b7e]">{msg}</div>

        <div className="grid grid-cols-1 md:grid-cols-[1fr_210px] gap-2.5">
          {/* Item List */}
          <div className="max-h-60 overflow-y-auto space-y-1 pr-1">
            {tab === 'buy' ? (
              buyList.map((key) => {
                const it = db.ITEMS[key];
                const owned = st.count(key);
                const price = it.price ?? 0;
                const canAfford = st.gold >= price;
                return (
                  <div
                    key={key}
                    className={`flex items-center justify-between gap-2 px-2 py-1.5 text-xs border ${
                      selKey === key ? 'bg-[#2a3375] border-[#ffde5a]' : 'bg-[#171c44] border-[#444a7c]'
                    }`}
                  >
                    <button
                      type="button"
                      onClick={() => setSelKey(key)}
                      className="flex-1 text-left truncate"
                    >
                      <span className="font-bold">{it.name}</span>
                      {owned > 0 && <span className="ml-1.5 text-[#9aa0c4]">(own {owned})</span>}
                    </button>
                    <span className={`tabular-nums ${canAfford ? 'text-[#ffde5a]' : 'text-[#ff6a6a]'}`}>{it.price}G</span>
                    <button
                      type="button"
                      disabled={!canAfford}
                      onClick={() => {
                        setSelKey(key);
                        doBuy(key, 1);
                      }}
                      className="px-2 py-0.5 text-[11px] font-bold bg-[#23543a] hover:bg-[#2d6e4b] disabled:opacity-40 border border-[#6ad490]"
                    >
                      Buy
                    </button>
                  </div>
                );
              })
            ) : sellList.length === 0 ? (
              <div className="text-xs text-[#9aa0c4] p-3">Nothing to sell.</div>
            ) : (
              sellList.map(([key, count]) => {
                const it = db.ITEMS[key];
                const sellVal = Math.trunc((it.price ?? 0) / 2);
                return (
                  <div
                    key={key}
                    className={`flex items-center justify-between gap-2 px-2 py-1.5 text-xs border ${
                      selKey === key ? 'bg-[#2a3375] border-[#ffde5a]' : 'bg-[#171c44] border-[#444a7c]'
                    }`}
                  >
                    <button
                      type="button"
                      onClick={() => setSelKey(key)}
                      className="flex-1 text-left truncate"
                    >
                      <span className="font-bold">{it.name}</span>
                      <span className="ml-1.5 text-[#9aa0c4]">x{count}</span>
                    </button>
                    <span className="text-[#ffde5a] tabular-nums">{sellVal}G</span>
                    <button
                      type="button"
                      onClick={() => {
                        setSelKey(key);
                        doSell(key, 1);
                      }}
                      className="px-2 py-0.5 text-[11px] font-bold bg-[#5c3e1e] hover:bg-[#785127] border border-[#d6a35e]"
                    >
                      Sell
                    </button>
                  </div>
                );
              })
            )}
          </div>

          {/* Item Details & Party Compatibility */}
          <div className="bg-[#141838] border border-[#4c5286] p-2.5 text-xs space-y-2">
            {activeItem ? (
              <>
                <div className="font-bold text-[#ffde5a]">{activeItem.name}</div>
                {activeItem.desc && <p className="text-[#d6daf0]">{activeItem.desc}</p>}
                {activeItem.stats && (
                  <div className="text-[#9affb8]">
                    {Object.entries(activeItem.stats)
                      .map(([k, v]) => `${k.toUpperCase()} +${v}`)
                      .join(', ')}
                  </div>
                )}
                {(activeItem.type === 'weapon' || activeItem.type === 'armor' || activeItem.type === 'acc') && (
                  <div className="pt-1.5 border-t border-[#3b4172] space-y-1">
                    <div className="text-[11px] text-[#9aa0c4]">Party Gear Check:</div>
                    {st.party.map((m) => {
                      const can = m.canEquip(selKey);
                      return (
                        <div key={m.id} className="flex justify-between text-[11px]">
                          <span>{m.name}</span>
                          <span className={can ? 'text-[#9affb8]' : 'text-[#8d92b4]'}>{can ? 'Can equip' : 'Cannot'}</span>
                        </div>
                      );
                    })}
                  </div>
                )}
              </>
            ) : (
              <div className="text-[#9aa0c4]">Select an item to inspect.</div>
            )}
          </div>
        </div>
      </div>
    </div>
  );
};

interface SaveLoadProps {
  ctrl: GameController;
  mode: 'save' | 'load';
  onClose: () => void;
}

export const SaveLoadModal: React.FC<SaveLoadProps> = ({ ctrl, mode, onClose }) => {
  const [, setTick] = useState(0);
  const slots = Array.from({ length: SAVE_SLOTS }, (_, i) => ({
    slot: i + 1,
    info: slotSummary(i + 1),
  }));

  return (
    <div className="fixed inset-0 z-30 flex items-center justify-center bg-black/60 p-3">
      <div className="w-full max-w-md rpg-window p-4 text-[#f0f0f0] space-y-3">
        <div className="flex items-center justify-between border-b border-[#4c5286] pb-2">
          <h2 className="text-sm font-bold text-[#ffde5a]">{mode === 'save' ? 'Save Game' : 'Load Game'}</h2>
          <button
            type="button"
            onClick={() => {
              ctrl.audio.sfx('cancel');
              onClose();
            }}
            className="px-2.5 py-0.5 text-xs bg-[#2b326e] hover:bg-[#3b4592] border border-[#989ec4]"
          >
            Close
          </button>
        </div>

        <div className="space-y-2">
          {slots.map(({ slot, info }) => {
            const disabled = mode === 'load' && !info;
            return (
              <button
                key={slot}
                type="button"
                disabled={disabled}
                onClick={() => {
                  if (mode === 'save') {
                    ctrl.saveToSlot(slot);
                    setTick((t) => t + 1);
                  } else {
                    ctrl.loadFromSlot(slot);
                  }
                }}
                className="w-full text-left p-2.5 bg-[#181d48] hover:bg-[#273073] disabled:opacity-45 border border-[#6c72a6] hover:border-[#ffde5a] transition-colors"
              >
                <div className="flex items-center justify-between text-xs">
                  <span className="font-bold text-[#ffde5a]">Slot {slot}</span>
                  {info && <span className="text-[11px] text-[#9aa0c4]">{info.savedAt}</span>}
                </div>
                {info ? (
                  <div className="mt-1 flex items-center justify-between text-xs text-[#e6e8f6]">
                    <span>
                      Lv.{info.level} · {info.mapName}
                    </span>
                    <span className="tabular-nums text-[#c8dcff]">
                      {info.shards}/5 Shards · {fmtTime(info.time)}
                    </span>
                  </div>
                ) : (
                  <div className="mt-1 text-xs text-[#8d92b4] italic">- Empty Slot -</div>
                )}
              </button>
            );
          })}
        </div>
      </div>
    </div>
  );
};
