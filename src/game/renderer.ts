/** Canvas2D pixel-art renderer for backdrop, title crown, real-time action world, VFX, HUD, and minimap. */
import * as assets from './assets';
import type { AudioEngine } from './audio';
import { LEGEND, SeededRng } from './mapgrid';
import * as S from './settings';
import type { RGB } from './settings';
import type { HudData, SimEvent, Snapshot, SnapshotActor } from './sim';
import { getMap, MAP_BUILDERS, type MapDef, type MapEntity } from './worldData';

const T = S.TILE;
const FONT_FAMILY = 'ui-monospace, "Cascadia Mono", "DejaVu Sans Mono", Menlo, Consolas, monospace';

// Precompute deterministic title starfield
const TITLE_STARS: [number, number][] = (() => {
  const r = new SeededRng(7);
  const out: [number, number][] = [];
  for (let i = 0; i < 60; i++) out.push([r.randrange(0, S.VIEW_W), r.randrange(0, 150)]);
  return out;
})();

export function drawWindow(
  ctx: CanvasRenderingContext2D,
  x: number,
  y: number,
  w: number,
  h: number,
  alpha = 1,
): void {
  const ix = Math.trunc(x);
  const iy = Math.trunc(y);
  const iw = Math.trunc(w);
  const ih = Math.trunc(h);
  ctx.save();
  ctx.globalAlpha = alpha;
  // Drop shadow
  ctx.fillStyle = S.rgbStr(S.UI_SHADOW);
  ctx.fillRect(ix + 2, iy + 2, iw, ih);
  // Blue gradient fill
  const grad = ctx.createLinearGradient(0, iy, 0, iy + ih);
  grad.addColorStop(0, S.rgbStr(S.UI_BG2));
  grad.addColorStop(1, S.rgbStr(S.UI_BG));
  ctx.fillStyle = grad;
  ctx.fillRect(ix + 1, iy + 1, iw - 2, ih - 2);
  // Inner border
  ctx.strokeStyle = 'rgb(120,120,170)';
  ctx.lineWidth = 1;
  ctx.strokeRect(ix + 2.5, iy + 2.5, iw - 5, ih - 5);
  // Outer border
  ctx.strokeStyle = S.rgbStr(S.UI_BORDER);
  ctx.lineWidth = 1;
  ctx.strokeRect(ix + 0.5, iy + 0.5, iw - 1, ih - 1);
  ctx.restore();
}

export function drawBar(
  ctx: CanvasRenderingContext2D,
  x: number,
  y: number,
  w: number,
  h: number,
  ratio: number,
  color: RGB,
): void {
  const ix = Math.trunc(x);
  const iy = Math.trunc(y);
  const iw = Math.trunc(w);
  const ih = Math.trunc(h);
  const clamped = Math.max(0, Math.min(1, ratio));
  ctx.fillStyle = 'rgb(20,20,30)';
  ctx.fillRect(ix, iy, iw, ih);
  const fillW = Math.trunc(iw * clamped);
  if (fillW > 0) {
    ctx.fillStyle = S.rgbStr(color);
    ctx.fillRect(ix, iy, fillW, ih);
  }
  ctx.strokeStyle = 'rgb(120,120,140)';
  ctx.lineWidth = 1;
  ctx.strokeRect(ix + 0.5, iy + 0.5, iw - 1, ih - 1);
}

export function drawText(
  ctx: CanvasRenderingContext2D,
  str: string,
  x: number,
  y: number,
  color: RGB = S.UI_TEXT,
  size = 11,
  opts: { align?: CanvasTextAlign; bold?: boolean } = {},
): void {
  ctx.font = `${opts.bold ? 'bold ' : ''}${size}px ${FONT_FAMILY}`;
  ctx.textAlign = opts.align ?? 'left';
  ctx.textBaseline = 'top';
  const ix = Math.round(x);
  const iy = Math.round(y);
  ctx.fillStyle = S.rgbStr(S.UI_SHADOW);
  ctx.fillText(str, ix + 1, iy + 1);
  ctx.fillStyle = S.rgbStr(color);
  ctx.fillText(str, ix, iy);
}

export function drawSeaBackdrop(ctx: CanvasRenderingContext2D, t: number): void {
  const grad = ctx.createLinearGradient(0, 0, 0, S.VIEW_H);
  grad.addColorStop(0, 'rgb(10,14,40)');
  grad.addColorStop(1, 'rgb(30,54,110)');
  ctx.fillStyle = grad;
  ctx.fillRect(0, 0, S.VIEW_W, S.VIEW_H);

  // Twinkling stars
  for (let i = 0; i < TITLE_STARS.length; i++) {
    const [sx, sy] = TITLE_STARS[i];
    const tw = 0.5 + 0.5 * Math.sin(t * 2 + i);
    const v = Math.trunc(140 + 115 * tw);
    ctx.fillStyle = `rgb(${v},${v},${v})`;
    ctx.fillRect(sx, sy, 1, 1);
  }

  // Crescent moon
  ctx.fillStyle = 'rgb(230,230,210)';
  ctx.beginPath();
  ctx.arc(390, 60, 22, 0, Math.PI * 2);
  ctx.fill();
  ctx.fillStyle = 'rgb(16,24,58)';
  ctx.beginPath();
  ctx.arc(380, 54, 20, 0, Math.PI * 2);
  ctx.fill();

  // Animated sea waves
  ctx.lineWidth = 2;
  for (let row = 0; row < 10; row++) {
    const y0 = 200 + row * 12;
    const amp = 2 + row;
    ctx.strokeStyle = `rgb(${20 + row * 4},${50 + row * 8},${100 + row * 10})`;
    ctx.beginPath();
    for (let x = 0; x <= S.VIEW_W + 8; x += 8) {
      const y = y0 + Math.sin(x * 0.04 + t * (1.2 + row * 0.1) + row) * amp;
      if (x === 0) ctx.moveTo(x, y);
      else ctx.lineTo(x, y);
    }
    ctx.stroke();
  }
}

export function drawCrown(ctx: CanvasRenderingContext2D, cx: number, cy: number, t: number, scale = 1.0): void {
  ctx.save();
  // Additive golden halo
  ctx.globalCompositeOperation = 'lighter';
  const r = 50 + 6 * Math.sin(t * 2);
  for (let k = 0; k < 6; k++) {
    ctx.fillStyle = `rgb(${8 + k * 7},${6 + k * 6},${k * 2})`;
    ctx.beginPath();
    ctx.arc(cx, cy, Math.max(4, r - k * 8) * scale, 0, Math.PI * 2);
    ctx.fill();
  }
  ctx.restore();

  const s = scale;
  const pts: [number, number][] = [
    [-40, 20],
    [-44, -16],
    [-22, 4],
    [0, -28],
    [22, 4],
    [44, -16],
    [40, 20],
  ];
  // Shadow
  ctx.fillStyle = 'rgb(120,90,30)';
  ctx.beginPath();
  pts.forEach(([x, y], i) => {
    if (i === 0) ctx.moveTo(cx + x * s + 2, cy + y * s + 2);
    else ctx.lineTo(cx + x * s + 2, cy + y * s + 2);
  });
  ctx.closePath();
  ctx.fill();

  // Main gold crown
  ctx.fillStyle = 'rgb(250,210,80)';
  ctx.beginPath();
  pts.forEach(([x, y], i) => {
    if (i === 0) ctx.moveTo(cx + x * s, cy + y * s);
    else ctx.lineTo(cx + x * s, cy + y * s);
  });
  ctx.closePath();
  ctx.fill();

  // Band
  ctx.fillStyle = 'rgb(230,180,60)';
  ctx.fillRect(cx - 40 * s, cy + 18 * s, 80 * s, 10 * s);

  // Jewels
  const jewels: [number, RGB][] = [
    [-24, [230, 60, 80]],
    [0, [80, 200, 255]],
    [24, [90, 220, 120]],
  ];
  for (const [gx, col] of jewels) {
    ctx.fillStyle = S.rgbStr(col);
    ctx.beginPath();
    ctx.arc(cx + gx * s, cy + 23 * s, 4 * s, 0, Math.PI * 2);
    ctx.fill();
  }

  // Tips
  ctx.fillStyle = 'rgb(255,240,180)';
  for (const x of [-44, 0, 44]) {
    ctx.beginPath();
    ctx.arc(cx + x * s, cy + (x ? -16 : -28) * s, 3 * s, 0, Math.PI * 2);
    ctx.fill();
  }

  // Crack down center
  ctx.strokeStyle = 'rgb(60,40,10)';
  ctx.lineWidth = 2;
  ctx.beginPath();
  ctx.moveTo(cx + 4 * s, cy - 20 * s);
  ctx.lineTo(cx - 2 * s, cy - 6 * s);
  ctx.lineTo(cx + 6 * s, cy + 4 * s);
  ctx.lineTo(cx, cy + 18 * s);
  ctx.stroke();
}

// ---------------------------------------------------------------- Pooled Particles & VFX
interface Particle {
  active: boolean;
  x: number;
  y: number;
  vx: number;
  vy: number;
  c: RGB;
  t: number;
  life: number;
}

interface Pop {
  x: number;
  y: number;
  text: string;
  c: RGB;
  t: number;
}

interface Ring {
  x: number;
  y: number;
  r: number;
  c: RGB;
  t: number;
}

interface Beam {
  x1: number;
  y1: number;
  x2: number;
  y2: number;
  c: RGB;
  t: number;
}

interface Slash {
  x: number;
  y: number;
  fx: number;
  fy: number;
  t: number;
}

interface Warn {
  x1: number;
  y1: number;
  x2: number;
  y2: number;
  t: number;
  dur: number;
  w: number;
}

const MAX_PARTS = 256;

export class View {
  pops: Pop[] = [];
  rings: Ring[] = [];
  beams: Beam[] = [];
  slashes: Slash[] = [];
  warns: Warn[] = [];
  msgs: { text: string; t: number }[] = [];
  private parts: Particle[];
  private partCursor = 0;

  t = 0;
  hurtT = 0;
  myHp: number | null = null;
  private minimapCache = new Map<string, { canvas: HTMLCanvasElement; scale: number }>();

  constructor() {
    this.parts = Array.from({ length: MAX_PARTS }, () => ({
      active: false,
      x: 0,
      y: 0,
      vx: 0,
      vy: 0,
      c: [255, 255, 255] as RGB,
      t: 0,
      life: 0,
    }));
  }

  resetEffects(): void {
    this.pops.length = 0;
    this.rings.length = 0;
    this.beams.length = 0;
    this.slashes.length = 0;
    this.warns.length = 0;
    this.hurtT = 0;
    this.myHp = null;
    for (const p of this.parts) p.active = false;
  }

  private spawnParticle(x: number, y: number, vx: number, vy: number, c: RGB, life: number): void {
    const p = this.parts[this.partCursor];
    this.partCursor = (this.partCursor + 1) % MAX_PARTS;
    p.active = true;
    p.x = x;
    p.y = y;
    p.vx = vx;
    p.vy = vy;
    p.c = c;
    p.t = 0;
    p.life = life;
  }

  addMessage(text: string, secs = 4.0): void {
    this.msgs.push({ text: text.slice(0, 120), t: secs });
    if (this.msgs.length > 4) this.msgs.shift();
  }

  addEvents(evs: SimEvent[], audio?: AudioEngine, playSound = true): number {
    let hitstop = 0;
    for (const e of evs) {
      if (e.k === 'hitstop') {
        hitstop = Math.max(hitstop, e.d ?? 0.045);
      } else if (e.k === 'pop' && e.x !== undefined && e.y !== undefined && e.t !== undefined) {
        this.pops.push({ x: e.x, y: e.y, text: e.t.slice(0, 48), c: e.c ?? S.UI_TEXT, t: 0 });
      } else if (e.k === 'ring' && e.x !== undefined && e.y !== undefined && e.r) {
        this.rings.push({ x: e.x, y: e.y, r: e.r, c: e.c ?? S.UI_TEXT, t: 0 });
      } else if (e.k === 'beam' && e.x !== undefined && e.y !== undefined && e.x2 !== undefined && e.y2 !== undefined) {
        this.beams.push({ x1: e.x, y1: e.y, x2: e.x2, y2: e.y2, c: e.c ?? S.UI_TEXT, t: 0 });
      } else if (e.k === 'slash' && e.x !== undefined && e.y !== undefined && e.fx !== undefined && e.fy !== undefined) {
        this.slashes.push({ x: e.x, y: e.y, fx: e.fx, fy: e.fy, t: 0 });
      } else if (e.k === 'warn' && e.x !== undefined && e.y !== undefined && e.x2 !== undefined && e.y2 !== undefined) {
        this.warns.push({
          x1: e.x,
          y1: e.y,
          x2: e.x2,
          y2: e.y2,
          t: 0,
          dur: Math.max(0.05, Math.min(3.0, e.d ?? 0.45)),
          w: Math.max(4, Math.min(40, e.w ?? 18)),
        });
        if (this.warns.length > 8) this.warns.shift();
      } else if ((e.k === 'spark' || e.k === 'burst') && e.x !== undefined && e.y !== undefined) {
        const n = Math.max(0, Math.min(36, typeof e.n === 'number' ? e.n : 6));
        const col = e.c ?? S.UI_TEXT;
        for (let i = 0; i < n; i++) {
          const a = Math.random() * Math.PI * 2;
          const spd = 20 + Math.random() * (e.k === 'burst' ? 50 : 25);
          this.spawnParticle(e.x, e.y, Math.cos(a) * spd, Math.sin(a) * spd - 20, col, 0.25 + Math.random() * 0.35);
        }
      } else if (e.k === 'sfx' && playSound && audio && typeof e.n === 'string') {
        audio.sfx(e.n);
      } else if (e.k === 'msg' && typeof e.t === 'string') {
        this.addMessage(e.t, 4.0);
      }
    }
    return hitstop;
  }

  update(dt: number): void {
    this.t += dt;
    this.hurtT = Math.max(0, this.hurtT - dt);
    for (let i = this.pops.length - 1; i >= 0; i--) {
      this.pops[i].t += dt;
      if (this.pops[i].t >= 0.9) this.pops.splice(i, 1);
    }
    for (let i = this.rings.length - 1; i >= 0; i--) {
      this.rings[i].t += dt;
      if (this.rings[i].t >= 0.35) this.rings.splice(i, 1);
    }
    for (let i = this.beams.length - 1; i >= 0; i--) {
      this.beams[i].t += dt;
      if (this.beams[i].t >= 0.22) this.beams.splice(i, 1);
    }
    for (let i = this.slashes.length - 1; i >= 0; i--) {
      this.slashes[i].t += dt;
      if (this.slashes[i].t >= 0.15) this.slashes.splice(i, 1);
    }
    for (let i = this.warns.length - 1; i >= 0; i--) {
      this.warns[i].t += dt;
      if (this.warns[i].t >= this.warns[i].dur) this.warns.splice(i, 1);
    }
    for (const p of this.parts) {
      if (!p.active) continue;
      p.t += dt;
      if (p.t >= p.life) {
        p.active = false;
        continue;
      }
      p.x += p.vx * dt;
      p.y += p.vy * dt;
      p.vy += 90 * dt;
    }
    for (let i = this.msgs.length - 1; i >= 0; i--) {
      this.msgs[i].t -= dt;
      if (this.msgs[i].t <= 0) this.msgs.splice(i, 1);
    }
  }

  camera(m: MapDef, fx: number, fy: number): [number, number] {
    const mw = m.grid[0].length * T;
    const mh = m.grid.length * T;
    const cx = mw <= S.VIEW_W ? -Math.trunc((S.VIEW_W - mw) / 2) : Math.max(0, Math.min(Math.trunc(fx - S.VIEW_W / 2), mw - S.VIEW_W));
    const cy = mh <= S.VIEW_H ? -Math.trunc((S.VIEW_H - mh) / 2) : Math.max(0, Math.min(Math.trunc(fy - S.VIEW_H / 2), mh - S.VIEW_H));
    return [cx, cy];
  }

  draw(
    ctx: CanvasRenderingContext2D,
    snap: Snapshot,
    me: number,
    hud: HudData | null,
    statics: MapEntity[],
    opened: Set<string>,
    banner: { text: string; t: number } | null,
    shake = 0,
    prompt?: { x: number; y: number; verb: string } | null,
  ): [number, number] {
    if (!snap.map || !(snap.map in MAP_BUILDERS)) return [0, 0];
    const m = getMap(snap.map);
    const grid = m.grid;
    const mine = snap.actors.find((a) => a.pid >= 0 && a.pid === me) ?? null;
    const fx = mine ? mine.x : grid[0].length * 8;
    const fy = mine ? mine.y - 8 : grid.length * 8;
    let [cx, cy] = this.camera(m, fx, fy);

    if (mine && !(mine.flags & 2)) {
      if (this.myHp !== null && mine.hp < this.myHp) this.hurtT = 0.18;
      this.myHp = mine.hp;
    } else {
      this.myHp = null;
    }

    if (shake > 0) {
      cx += Math.trunc((Math.random() - 0.5) * 6);
      cy += Math.trunc((Math.random() - 0.5) * 6);
    } else if (this.hurtT > 0) {
      cx += Math.trunc((Math.random() - 0.5) * 4);
      cy += Math.trunc((Math.random() - 0.5) * 4);
    }

    ctx.fillStyle = '#000000';
    ctx.fillRect(0, 0, S.VIEW_W, S.VIEW_H);

    const frame = Math.trunc(this.t * 4);
    const x0 = Math.max(0, Math.floor(cx / T));
    const y0 = Math.max(0, Math.floor(cy / T));
    const x1 = Math.min(grid[0].length, Math.floor((cx + S.VIEW_W) / T) + 2);
    const y1 = Math.min(grid.length, Math.floor((cy + S.VIEW_H) / T) + 2);

    for (let ty = y0; ty < y1; ty++) {
      const row = grid[ty];
      for (let tx = x0; tx < x1; tx++) {
        const tileImg = assets.getTile(LEGEND[row[tx]] ?? 'void', tx, ty, frame);
        ctx.drawImage(tileImg, tx * T - cx, ty * T - cy);
      }
    }

    const hidden = new Set(snap.hidden);

    // Persistent spell zones (ground layer)
    for (const z of snap.zones) {
      const sx = z.x - cx;
      const sy = z.y - cy;
      const alpha = Math.max(0, Math.min(0.45, 0.28 * Math.min(1, z.lifeFrac * 2)));
      ctx.fillStyle = S.rgbStr(z.c, alpha);
      ctx.beginPath();
      ctx.arc(sx, sy, z.r, 0, Math.PI * 2);
      ctx.fill();
      ctx.strokeStyle = S.rgbStr(z.c, Math.min(1, alpha + 0.35));
      ctx.lineWidth = 1;
      ctx.stroke();
    }

    // Boss charge lane warnings
    for (const w of this.warns) this.drawWarn(ctx, w, cx, cy);

    // Collect depth-sorted drawables
    interface Drawable {
      ySort: number;
      img: HTMLCanvasElement;
      x: number;
      y: number;
      shadow: boolean;
      actor?: SnapshotActor;
    }
    const draws: Drawable[] = [];

    for (const e of statics) {
      if (hidden.has(e.id)) continue;
      const ex = e.x * T - cx;
      const ey = e.y * T - cy;
      if (e.type === 'trigger' || e.type === 'door' || e.type === 'sign') continue;
      if (e.type === 'warp') {
        if (e.tile) ctx.drawImage(assets.getTile(e.tile, e.x, e.y, frame), ex, ey);
        continue;
      }
      if (e.type === 'barrier') {
        if (e.tile) ctx.drawImage(assets.getTile(e.tile, e.x, e.y, frame), ex, ey);
        continue;
      }
      if (e.type === 'npc') {
        const img = assets.getSprite(e.sprite ?? 'villager', e.dir ?? 'down', 0);
        draws.push({ ySort: e.y * T + 14, img, x: ex, y: ey - 2, shadow: true });
      } else if (e.type === 'chest') {
        draws.push({ ySort: e.y * T + 14, img: assets.getChest(opened.has(e.id)), x: ex, y: ey, shadow: false });
      } else if (e.type === 'save') {
        draws.push({ ySort: e.y * T + 14, img: assets.getSaveCrystal(frame), x: ex, y: ey, shadow: false });
      } else if (e.type === 'pickup') {
        draws.push({ ySort: e.y * T + 14, img: assets.getShardGlow(frame), x: ex, y: ey, shadow: false });
      } else if (e.type === 'boss') {
        const img = assets.getEnemySprite(e.kind ?? 'slime', 0, true, false);
        const bob = Math.trunc(2 * Math.sin(this.t * 3));
        draws.push({
          ySort: e.y * T + 15,
          img,
          x: ex + 8 - Math.trunc(img.width / 2),
          y: ey + 16 - img.height + bob,
          shadow: false,
        });
      }
    }

    let bossBar: { name: string; hp: number; maxHp: number } | null = null;
    for (const a of snap.actors) {
      if (a.flags & 2) {
        if (a.kind === 0) {
          const img = assets.getDeadHeroSprite(a.sprite);
          draws.push({ ySort: a.y, img, x: a.x - 10 - cx, y: a.y - 12 - cy, shadow: false });
        }
        continue;
      }
      if (a.kind === 0) {
        if (a.flags & 16 && Math.trunc(this.t * 20) % 2 === 1) continue;
        const img = assets.getSprite(a.sprite, a.dir, a.frame);
        draws.push({ ySort: a.y, img, x: a.x - 8 - cx, y: a.y - 16 - cy, shadow: true, actor: a });
      } else {
        const isBoss = Boolean(a.flags & 4);
        const img = assets.getEnemySprite(a.sprite, a.palette, isBoss, a.dir === 'right');
        const bob = Math.trunc(Math.sin(this.t * 4 + a.id) * 1.5);
        draws.push({
          ySort: a.y,
          img,
          x: a.x - Math.trunc(img.width / 2) - cx,
          y: a.y + 3 - img.height + bob - cy,
          shadow: false,
          actor: a,
        });
        if (isBoss) bossBar = { name: a.name, hp: a.hp, maxHp: a.maxHp };
      }
    }

    draws.sort((a, b) => a.ySort - b.ySort);
    for (const item of draws) {
      const ix = Math.trunc(item.x);
      const iy = Math.trunc(item.y);
      if (item.shadow) {
        ctx.fillStyle = 'rgba(0,0,0,0.32)';
        ctx.beginPath();
        ctx.ellipse(ix + 8, iy + item.img.height - 1.5, 6, 2.5, 0, 0, Math.PI * 2);
        ctx.fill();
      }
      ctx.drawImage(item.img, ix, iy);
      const a = item.actor;
      if (a) {
        if (a.flags & 1) {
          ctx.drawImage(assets.getWhiteFlash(item.img), ix, iy);
        }
        if (a.kind === 1 && !(a.flags & 4) && a.hp < a.maxHp) {
          const w = Math.max(14, item.img.width - 6);
          drawBar(ctx, a.x - w / 2 - cx, iy - 5, w, 3, a.hp / Math.max(1, a.maxHp), [230, 80, 80]);
        }
        if (a.kind === 0 && a.pid !== me && snap.mode === 'arena') {
          drawText(ctx, a.name, a.x - cx, iy - 11, [180, 220, 255], 9, { align: 'center' });
        }
        if (a.status) {
          const sCol: Record<string, RGB> = {
            b: [255, 140, 40],
            p: [190, 110, 255],
            s: [150, 220, 255],
            r: [120, 255, 140],
          };
          ctx.fillStyle = S.rgbStr(sCol[a.status[0]] ?? [255, 255, 120]);
          ctx.beginPath();
          ctx.arc(a.x - cx, iy - 2, 2, 0, Math.PI * 2);
          ctx.fill();
        }
        if (a.kind === 1 && a.flags & 32) {
          drawText(ctx, '!', a.x - cx, iy - 14, [255, 70, 60], 13, { align: 'center', bold: true });
        }
      }
    }

    // Auto-aim lock-on reticle
    if (hud?.aim !== null && hud?.aim !== undefined) {
      const target = snap.actors.find((a) => a.id === hud.aim && !(a.flags & 2));
      if (target) {
        const isBoss = Boolean(target.flags & 4);
        const friendly = target.kind === 0 && snap.mode !== 'arena';
        this.drawReticle(ctx, target.x - cx, target.y - (isBoss ? 22 : 9) - cy, isBoss, friendly);
      }
    }

    // Projectiles
    for (const p of snap.proj) {
      const px0 = p.x - cx;
      const py0 = p.y - cy;
      ctx.fillStyle = S.rgbStr(p.c, 0.45);
      ctx.beginPath();
      ctx.arc(px0, py0, p.r + 2, 0, Math.PI * 2);
      ctx.fill();
      ctx.fillStyle = S.rgbStr(p.c);
      ctx.beginPath();
      ctx.arc(px0, py0, p.r, 0, Math.PI * 2);
      ctx.fill();
      ctx.fillStyle = '#ffffff';
      ctx.beginPath();
      ctx.arc(px0, py0, Math.max(1, p.r / 2), 0, Math.PI * 2);
      ctx.fill();
    }

    // Expanding nova/explosion rings
    for (const r of this.rings) {
      const k = r.t / 0.35;
      const rad = Math.max(2, r.r * (0.3 + 0.7 * k));
      ctx.strokeStyle = S.rgbStr(r.c, Math.max(0.15, 1 - k * 0.7));
      ctx.lineWidth = Math.max(1, 3 * (1 - k) + 1);
      ctx.beginPath();
      ctx.arc(r.x - cx, r.y - cy, rad, 0, Math.PI * 2);
      ctx.stroke();
    }

    // Beams
    for (const b of this.beams) {
      const w = Math.max(1, 5 * (1 - b.t / 0.22));
      ctx.lineCap = 'round';
      ctx.strokeStyle = S.rgbStr(b.c);
      ctx.lineWidth = w + 2;
      ctx.beginPath();
      ctx.moveTo(b.x1 - cx, b.y1 - cy);
      ctx.lineTo(b.x2 - cx, b.y2 - cy);
      ctx.stroke();
      ctx.strokeStyle = '#ffffff';
      ctx.lineWidth = Math.max(1, w - 1);
      ctx.stroke();
    }

    // Melee slash arcs
    for (const s of this.slashes) {
      const sx = s.x - cx;
      const sy = s.y - cy;
      const ang = Math.atan2(s.fy, s.fx);
      const k = s.t / 0.15;
      ctx.strokeStyle = '#ffffff';
      ctx.lineWidth = 2;
      ctx.beginPath();
      for (let i = 0; i < 7; i++) {
        const a = ang - 1.1 + 2.2 * (i / 6) * Math.min(1, k * 1.5);
        const vx = sx + Math.cos(a) * 14;
        const vy = sy + Math.sin(a) * 14;
        if (i === 0) ctx.moveTo(vx, vy);
        else ctx.lineTo(vx, vy);
      }
      ctx.stroke();
    }

    // Pooled particles
    for (const p of this.parts) {
      if (!p.active) continue;
      ctx.fillStyle = S.rgbStr(p.c);
      ctx.fillRect(Math.trunc(p.x - cx), Math.trunc(p.y - cy), 2, 2);
    }

    // Floating damage/heal popups
    for (const p of this.pops) {
      const rise = Math.min(p.t, 0.35) * 40;
      drawText(ctx, p.text, p.x - cx, p.y - cy - rise, p.c, 11, { align: 'center', bold: true });
    }

    // Dungeon torchlight overlay
    if ((m.bg === 'cave' || m.bg === 'ember' || m.bg === 'keep') && mine) {
      this.drawLight(ctx, m.bg, mine.x - cx, mine.y - 8 - cy);
    }

    // Interact prompt bubble ("Z Talk / Open / Read")
    if (prompt) {
      this.drawPrompt(ctx, prompt.x - cx, prompt.y - cy, prompt.verb);
    }

    // Low HP pulsing red vignette
    if (mine && !(mine.flags & 2) && mine.hp < mine.maxHp * 0.3) {
      this.drawLowHp(ctx);
    }

    // Boss HP bar
    if (bossBar) {
      const bx = 90;
      const by = 6;
      const bw = S.VIEW_W - 180;
      drawWindow(ctx, bx, by, bw, 20);
      drawText(ctx, bossBar.name, bx + 8, by + 4, S.UI_HILITE, 10, { bold: true });
      drawBar(ctx, bx + 112, by + 7, bw - 122, 7, bossBar.hp / Math.max(1, bossBar.maxHp), [220, 60, 70]);
    }

    // Arena scoreboard
    if (snap.mode === 'arena') {
      const scores = snap.actors
        .filter((a) => a.kind === 0)
        .sort((a, b) => b.score - a.score);
      const sh = 12 + scores.length * 13;
      const sw = 112;
      const sy = 26;
      drawWindow(ctx, S.VIEW_W - sw - 6, sy, sw, sh, 0.88);
      scores.forEach((a, i) => {
        const col: RGB = a.pid === me ? S.UI_HILITE : S.UI_TEXT;
        drawText(ctx, `${a.name.slice(0, 9)}`, S.VIEW_W - sw, sy + 5 + i * 13, col, 9);
        drawText(ctx, `${a.score}/10`, S.VIEW_W - 12, sy + 5 + i * 13, S.UI_HILITE, 9, { align: 'right' });
      });
    }

    // Core gameplay HUD
    this.drawHud(ctx, snap, me, hud);

    // Floating event messages
    let my = bossBar ? 30 : 8;
    for (const msg of this.msgs) {
      const fade = Math.min(1, msg.t);
      const col: RGB = [Math.trunc(240 * fade), Math.trunc(240 * fade), Math.trunc(240 * fade)];
      drawText(ctx, msg.text, 8, my, col, 10);
      my += 13;
    }

    // Map entrance banner
    if (banner && banner.t > 0) {
      ctx.font = `bold 13px ${FONT_FAMILY}`;
      const w = Math.ceil(ctx.measureText(banner.text).width) + 34;
      const bx = Math.trunc((S.VIEW_W - w) / 2);
      const by = 34 - Math.trunc((1 - Math.min(1, banner.t)) * 40);
      drawWindow(ctx, bx, by, w, 24);
      drawText(ctx, banner.text, bx + w / 2, by + 5, S.UI_HILITE, 13, { align: 'center', bold: true });
    }

    return [cx, cy];
  }

  private drawWarn(ctx: CanvasRenderingContext2D, w: Warn, cx: number, cy: number): void {
    const k = Math.min(1, w.t / w.dur);
    const x1 = w.x1 - cx;
    const y1 = w.y1 - cy;
    const x2 = w.x2 - cx;
    const y2 = w.y2 - cy;
    const pulse = 0.5 + 0.5 * Math.sin(this.t * 30);

    ctx.save();
    ctx.lineCap = 'butt';
    ctx.strokeStyle = `rgba(255,60,60,${(70 + 30 * pulse) / 255})`;
    ctx.lineWidth = w.w;
    ctx.beginPath();
    ctx.moveTo(x1, y1);
    ctx.lineTo(x2, y2);
    ctx.stroke();

    const ux = x2 - x1;
    const uy = y2 - y1;
    const ln = Math.hypot(ux, uy) || 1;
    const ox = (-uy / ln) * (w.w / 2);
    const oy = (ux / ln) * (w.w / 2);
    ctx.strokeStyle = 'rgba(255,90,80,0.85)';
    ctx.lineWidth = 1;
    for (const sgn of [1, -1]) {
      ctx.beginPath();
      ctx.moveTo(x1 + ox * sgn, y1 + oy * sgn);
      ctx.lineTo(x2 + ox * sgn, y2 + oy * sgn);
      ctx.stroke();
    }

    ctx.strokeStyle = `rgba(255,70,60,${(130 + 100 * k) / 255})`;
    ctx.lineWidth = Math.max(2, w.w - 4);
    ctx.beginPath();
    ctx.moveTo(x1, y1);
    ctx.lineTo(x1 + ux * k, y1 + uy * k);
    ctx.stroke();
    ctx.restore();
  }

  private drawReticle(ctx: CanvasRenderingContext2D, x: number, y: number, boss: boolean, friendly: boolean): void {
    const ix = Math.trunc(x);
    const iy = Math.trunc(y);
    const pulse = Math.round(0.5 + 0.5 * Math.sin(this.t * 10));
    const r = (boss ? 22 : 11) + pulse;
    const arm = boss ? 7 : 4;
    const col = friendly ? S.HEAL_COL : S.BAD_COL;
    const lw = boss ? 2 : 1;

    ctx.lineWidth = lw;
    for (const [sx, sy] of [[-1, -1], [1, -1], [-1, 1], [1, 1]]) {
      const cx0 = ix + sx * r;
      const cy0 = iy + sy * r;
      const hx = cx0 - sx * arm;
      const vy = cy0 - sy * arm;
      ctx.strokeStyle = S.rgbStr(S.UI_SHADOW);
      ctx.beginPath();
      ctx.moveTo(hx + 1, cy0 + 1);
      ctx.lineTo(cx0 + 1, cy0 + 1);
      ctx.lineTo(cx0 + 1, vy + 1);
      ctx.stroke();
      ctx.strokeStyle = S.rgbStr(col);
      ctx.beginPath();
      ctx.moveTo(hx, cy0);
      ctx.lineTo(cx0, cy0);
      ctx.lineTo(cx0, vy);
      ctx.stroke();
    }
  }

  private drawPrompt(ctx: CanvasRenderingContext2D, x: number, y: number, verb: string): void {
    const label = `Z  ${verb}`;
    ctx.font = `bold 9px ${FONT_FAMILY}`;
    const w = Math.ceil(ctx.measureText(label).width) + 12;
    const bob = Math.round(Math.sin(this.t * 5) * 1.5);
    const rx = Math.max(4, Math.min(S.VIEW_W - w - 4, Math.trunc(x - w / 2)));
    const ry = Math.max(4, Math.min(S.VIEW_H - 18, Math.trunc(y - 20 + bob)));
    drawWindow(ctx, rx, ry, w, 14, 0.9);
    drawText(ctx, label, rx + w / 2, ry + 2, S.UI_HILITE, 9, { align: 'center', bold: true });
  }

  private drawLight(ctx: CanvasRenderingContext2D, theme: string, lx: number, ly: number): void {
    const tint: Record<string, RGB> = {
      cave: [0, 0, 20],
      ember: [40, 0, 0],
      keep: [0, 10, 30],
    };
    const c = tint[theme] ?? [0, 0, 20];
    const grad = ctx.createRadialGradient(lx, ly, 45, lx, ly, 195);
    grad.addColorStop(0, S.rgbStr(c, 0));
    grad.addColorStop(0.55, S.rgbStr(c, 0.25));
    grad.addColorStop(1, S.rgbStr(c, 0.62));
    ctx.fillStyle = grad;
    ctx.fillRect(0, 0, S.VIEW_W, S.VIEW_H);
  }

  private drawLowHp(ctx: CanvasRenderingContext2D): void {
    const pulse = 0.45 + 0.45 * (0.5 + 0.5 * Math.sin(this.t * 6));
    ctx.save();
    for (let i = 0; i < 12; i++) {
      const a = 0.55 * Math.pow(1 - i / 12, 2) * pulse;
      ctx.strokeStyle = `rgba(210,0,0,${a})`;
      ctx.lineWidth = 1;
      ctx.strokeRect(i + 0.5, i + 0.5, S.VIEW_W - 2 * i - 1, S.VIEW_H - 2 * i - 1);
    }
    ctx.restore();
  }

  private drawHud(ctx: CanvasRenderingContext2D, snap: Snapshot, me: number, hud: HudData | null): void {
    const party = snap.party.slice(0, 4);
    const ph = 10 + 12 * Math.max(1, party.length);
    const px = 4;
    const py = S.VIEW_H - 4 - ph;
    drawWindow(ctx, px, py, 134, ph, 0.85);
    party.forEach((p, i) => {
      const y = py + 5 + i * 12;
      const col = p.pid >= 0 && p.pid === me ? S.UI_HILITE : p.dead ? S.BAD_COL : S.UI_TEXT;
      drawText(ctx, `${p.name.slice(0, 6)} ${p.level}`, px + 5, y - 1, col, 9);
      if (p.dead) {
        drawText(ctx, `down ${Math.ceil(p.respawnT)}s`, px + 60, y - 1, S.BAD_COL, 9);
      } else {
        drawBar(ctx, px + 58, y + 1, 42, 5, p.hp / Math.max(1, p.maxHp), S.HP_COL);
        drawBar(ctx, px + 103, y + 1, 26, 5, p.mp / Math.max(1, p.maxMp), S.MP_COL);
      }
    });

    if (!hud) return;
    const myEntry = party.find((p) => p.pid >= 0 && p.pid === me);
    const myMp = myEntry ? myEntry.mp : null;

    const bx = S.VIEW_W - 4 - 4 * 66;
    const by = S.VIEW_H - 30;
    for (let i = 0; i < 4; i++) {
      const s = hud.slots[i];
      const rx = bx + i * 66;
      drawWindow(ctx, rx, by, 62, 26, 0.88);
      if (i === hud.sel) {
        ctx.strokeStyle = S.rgbStr(S.UI_HILITE);
        ctx.lineWidth = 2;
        ctx.strokeRect(rx + 1, by + 1, 60, 24);
      }
      drawText(ctx, String(i + 1), rx + 4, by + 2, S.UI_DIM, 9);
      if (s) {
        const parts = s.name.split(' ');
        const short = s.name.length <= 10 ? s.name : parts.length >= 2 ? `${parts[parts.length - 2].slice(0, 5)} ${parts[parts.length - 1]}` : s.name.slice(0, 10);
        drawText(ctx, short.slice(0, 10), rx + 4, by + 13, s.color, 8);
        const costCol = myMp !== null && myMp < s.cost ? S.BAD_COL : S.MP_COL;
        drawText(ctx, String(s.cost), rx + 58, by + 2, costCol, 9, { align: 'right' });
        if (s.cdFrac > 0) {
          ctx.fillStyle = 'rgba(0,0,0,0.58)';
          ctx.fillRect(rx + 2, by + 2, Math.trunc(58 * Math.min(1, s.cdFrac)), 22);
        }
      } else {
        drawText(ctx, '-', rx + 31, by + 9, S.UI_DIM, 10, { align: 'center' });
      }
    }

    // Shift dash indicator + potions + gold
    ctx.fillStyle = 'rgba(16,20,42,0.75)';
    ctx.fillRect(bx, by - 14, 78, 12);
    ctx.strokeStyle = 'rgba(90,105,145,0.85)';
    ctx.lineWidth = 1;
    ctx.strokeRect(bx + 0.5, by - 13.5, 77, 11);
    if (hud.dash > 0) {
      drawText(ctx, 'Shift', bx + 4, by - 12, S.UI_DIM, 8);
      drawBar(ctx, bx + 32, by - 10, 42, 5, 1 - hud.dash / 0.7, [120, 210, 255]);
    } else {
      drawText(ctx, 'Shift Ready', bx + 10, by - 12, S.HEAL_COL, 8);
    }

    const info = `Q Pot x${hud.pot}  E Eth x${hud.eth}  ${hud.gold}G`;
    const infoX = bx + 82;
    const infoW = S.VIEW_W - 4 - infoX;
    ctx.fillStyle = 'rgba(16,20,42,0.78)';
    ctx.fillRect(infoX, by - 14, infoW, 12);
    ctx.strokeStyle = 'rgba(90,105,145,0.85)';
    ctx.lineWidth = 1;
    ctx.strokeRect(infoX + 0.5, by - 13.5, infoW - 1, 11);
    drawText(ctx, info, S.VIEW_W - 8, by - 12, S.UI_TEXT, 9, { align: 'right' });
  }

  drawMinimap(ctx: CanvasRenderingContext2D, snap: Snapshot, me: number, statics: MapEntity[]): void {
    if (!snap.map || !(snap.map in MAP_BUILDERS)) return;
    const m = getMap(snap.map);
    const grid = m.grid;
    const w = grid[0].length;
    const h = grid.length;
    let cached = this.minimapCache.get(m.id);
    if (!cached) {
      const scale = Math.max(1, Math.min(Math.trunc(240 / w), Math.trunc(190 / h)));
      const c = document.createElement('canvas');
      c.width = w * scale;
      c.height = h * scale;
      const mctx = c.getContext('2d')!;
      const colCache: Record<string, string> = {};
      for (let y = 0; y < h; y++) {
        const row = grid[y];
        for (let x = 0; x < w; x++) {
          const ch = row[x];
          if (!colCache[ch]) {
            const avg = assets.getTileAvgColor(LEGEND[ch] ?? 'void');
            colCache[ch] = S.rgbStr(avg);
          }
          mctx.fillStyle = colCache[ch];
          mctx.fillRect(x * scale, y * scale, scale, scale);
        }
      }
      cached = { canvas: c, scale };
      this.minimapCache.set(m.id, cached);
    }

    const { canvas: mm, scale } = cached;
    const fw = mm.width + 18;
    const fh = mm.height + 46;
    const fx = Math.trunc((S.VIEW_W - fw) / 2);
    const fy = Math.trunc((S.VIEW_H - fh) / 2);
    drawWindow(ctx, fx, fy, fw, fh, 0.96);
    drawText(ctx, m.name, fx + fw / 2, fy + 6, S.UI_HILITE, 11, { align: 'center', bold: true });
    const ox = fx + 9;
    const oy = fy + 24;
    ctx.drawImage(mm, ox, oy);

    for (const e of statics) {
      const col = e.type === 'warp' ? [255, 230, 90] : e.type === 'boss' ? [255, 70, 70] : e.type === 'save' ? [120, 220, 255] : null;
      if (col) {
        ctx.strokeStyle = S.rgbStr(col as RGB);
        ctx.lineWidth = 1;
        ctx.strokeRect(ox + e.x * scale - 0.5, oy + e.y * scale - 0.5, scale + 1, scale + 1);
      }
    }

    for (const a of snap.actors) {
      const tx = Math.trunc(a.x / T);
      const ty = Math.trunc(a.y / T);
      if (tx < 0 || tx >= w || ty < 0 || ty >= h) continue;
      if (a.kind === 1) {
        ctx.fillStyle = 'rgb(230,60,60)';
        ctx.fillRect(ox + tx * scale, oy + ty * scale, 2, 2);
      } else if (Math.trunc(this.t * 4) % 2 === 0 || a.pid !== me) {
        ctx.fillStyle = a.pid === me ? '#ffffff' : 'rgb(120,200,255)';
        ctx.fillRect(ox + tx * scale - 1, oy + ty * scale - 1, 3, 3);
      }
    }
    drawText(ctx, 'M / Esc: close', fx + fw - 8, fy + fh - 15, S.UI_DIM, 9, { align: 'right' });
  }
}
