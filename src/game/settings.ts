/** Global constants and options persistence for Shards of the Sunken Crown. */

export const TITLE = 'Shards of the Sunken Crown';
export const VERSION = '2.1.0';

export const VIEW_W = 480;
export const VIEW_H = 320;
export const TILE = 16;
export const FPS = 60;

export const MAX_PARTY = 3;
export const MAX_LEVEL = 30;
export const SAVE_SLOTS = 3;

export type RGB = [number, number, number];

export const WHITE: RGB = [255, 255, 255];
export const BLACK: RGB = [0, 0, 0];
export const UI_BG: RGB = [20, 24, 56];
export const UI_BG2: RGB = [34, 40, 92];
export const UI_BORDER: RGB = [230, 230, 240];
export const UI_SHADOW: RGB = [8, 8, 20];
export const UI_TEXT: RGB = [240, 240, 240];
export const UI_DIM: RGB = [140, 140, 160];
export const UI_HILITE: RGB = [255, 222, 90];
export const HP_COL: RGB = [90, 220, 110];
export const MP_COL: RGB = [90, 150, 255];
export const DMG_COL: RGB = [255, 255, 255];
export const HEAL_COL: RGB = [120, 255, 140];
export const BAD_COL: RGB = [255, 90, 90];

export function rgbStr(c: RGB, alpha = 1): string {
  return alpha >= 1 ? `rgb(${c[0]},${c[1]},${c[2]})` : `rgba(${c[0]},${c[1]},${c[2]},${alpha})`;
}

export interface GameOptions {
  music: number;
  sfx: number;
  textSpeed: number;
}

export const DEFAULT_OPTIONS: GameOptions = {
  music: 0.55,
  sfx: 0.7,
  textSpeed: 1.0,
};

const OPTIONS_KEY = 'sotsc_options_v2';

export function loadOptions(): GameOptions {
  const opts: GameOptions = { ...DEFAULT_OPTIONS };
  try {
    if (typeof localStorage !== 'undefined') {
      const raw = localStorage.getItem(OPTIONS_KEY);
      if (raw) {
        const data = JSON.parse(raw);
        if (typeof data.music === 'number' && Number.isFinite(data.music)) opts.music = Math.max(0, Math.min(1, data.music));
        if (typeof data.sfx === 'number' && Number.isFinite(data.sfx)) opts.sfx = Math.max(0, Math.min(1, data.sfx));
        if (typeof data.textSpeed === 'number' && Number.isFinite(data.textSpeed)) opts.textSpeed = data.textSpeed;
      }
    }
  } catch {
    // ignore storage errors
  }
  return opts;
}

export function saveOptions(opts: GameOptions): void {
  try {
    if (typeof localStorage !== 'undefined') {
      localStorage.setItem(OPTIONS_KEY, JSON.stringify(opts));
    }
  } catch {
    // ignore storage errors
  }
}
