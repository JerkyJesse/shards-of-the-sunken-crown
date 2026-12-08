/** Procedural pixel art: map tiles, character sprites, interactive objects, enemy/boss drawings. */
import { SeededRng } from './mapgrid';
import type { RGB } from './settings';
import type { DirName } from './worldData';

const T = 16;
const OUTLINE: RGB = [24, 20, 28];
const EYE: RGB = [30, 30, 50];

export const ANIMATED_TILES = new Set(['water', 'deepwater', 'lava', 'whirlpool', 'coral', 'keepicon']);

let tilesCache: Record<string, HTMLCanvasElement[]> | null = null;
const spriteCache = new Map<string, Record<DirName, HTMLCanvasElement[]>>();
const enemyCache = new Map<string, HTMLCanvasElement>();
const scaledEnemyCache = new Map<string, HTMLCanvasElement>();
const miscCache = new Map<string, HTMLCanvasElement>();
const flashCache = new WeakMap<HTMLCanvasElement, HTMLCanvasElement>();
const avgColorCache = new Map<string, RGB>();

function makeCanvas(w: number, h: number): [HTMLCanvasElement, CanvasRenderingContext2D] {
  const c = document.createElement('canvas');
  c.width = w;
  c.height = h;
  const ctx = c.getContext('2d')!;
  ctx.imageSmoothingEnabled = false;
  return [c, ctx];
}

function cloneCanvas(src: HTMLCanvasElement): [HTMLCanvasElement, CanvasRenderingContext2D] {
  const [c, ctx] = makeCanvas(src.width, src.height);
  ctx.drawImage(src, 0, 0);
  return [c, ctx];
}

function flipH(src: HTMLCanvasElement): HTMLCanvasElement {
  const [c, ctx] = makeCanvas(src.width, src.height);
  ctx.translate(src.width, 0);
  ctx.scale(-1, 1);
  ctx.drawImage(src, 0, 0);
  return c;
}

function shade(c: RGB, k: number): RGB {
  return [
    Math.max(0, Math.min(255, Math.trunc(c[0] * k))),
    Math.max(0, Math.min(255, Math.trunc(c[1] * k))),
    Math.max(0, Math.min(255, Math.trunc(c[2] * k))),
  ];
}

function rgba(c: RGB, a = 1): string {
  return a >= 1 ? `rgb(${c[0]},${c[1]},${c[2]})` : `rgba(${c[0]},${c[1]},${c[2]},${a})`;
}

function px(ctx: CanvasRenderingContext2D, x: number, y: number, c: RGB, a = 1): void {
  ctx.fillStyle = rgba(c, a);
  ctx.fillRect(Math.trunc(x), Math.trunc(y), 1, 1);
}

function fillRect(ctx: CanvasRenderingContext2D, c: RGB, x: number, y: number, w: number, h: number, a = 1): void {
  ctx.fillStyle = rgba(c, a);
  ctx.fillRect(Math.trunc(x), Math.trunc(y), Math.trunc(w), Math.trunc(h));
}

function strokeRect(ctx: CanvasRenderingContext2D, c: RGB, x: number, y: number, w: number, h: number): void {
  const ix = Math.trunc(x);
  const iy = Math.trunc(y);
  const iw = Math.trunc(w);
  const ih = Math.trunc(h);
  ctx.fillStyle = rgba(c);
  ctx.fillRect(ix, iy, iw, 1);
  ctx.fillRect(ix, iy + ih - 1, iw, 1);
  ctx.fillRect(ix, iy, 1, ih);
  ctx.fillRect(ix + iw - 1, iy, 1, ih);
}

function line(ctx: CanvasRenderingContext2D, c: RGB, x0: number, y0: number, x1: number, y1: number, width = 1, a = 1): void {
  if (width <= 1) {
    ctx.fillStyle = rgba(c, a);
    let ix0 = Math.round(x0);
    let iy0 = Math.round(y0);
    const ix1 = Math.round(x1);
    const iy1 = Math.round(y1);
    const dx = Math.abs(ix1 - ix0);
    const dy = Math.abs(iy1 - iy0);
    const sx = ix0 < ix1 ? 1 : -1;
    const sy = iy0 < iy1 ? 1 : -1;
    let err = dx - dy;
    while (true) {
      ctx.fillRect(ix0, iy0, 1, 1);
      if (ix0 === ix1 && iy0 === iy1) break;
      const e2 = 2 * err;
      if (e2 > -dy) {
        err -= dy;
        ix0 += sx;
      }
      if (e2 < dx) {
        err += dx;
        iy0 += sy;
      }
    }
    return;
  }
  ctx.strokeStyle = rgba(c, a);
  ctx.lineWidth = width;
  ctx.lineCap = 'round';
  ctx.lineJoin = 'round';
  ctx.beginPath();
  ctx.moveTo(x0, y0);
  ctx.lineTo(x1, y1);
  ctx.stroke();
}

function polyline(ctx: CanvasRenderingContext2D, c: RGB, pts: [number, number][], width = 1, closed = false, a = 1): void {
  if (pts.length < 2) return;
  if (width <= 1) {
    for (let i = 0; i < pts.length - 1; i++) {
      line(ctx, c, pts[i][0], pts[i][1], pts[i + 1][0], pts[i + 1][1], 1, a);
    }
    if (closed) line(ctx, c, pts[pts.length - 1][0], pts[pts.length - 1][1], pts[0][0], pts[0][1], 1, a);
    return;
  }
  ctx.strokeStyle = rgba(c, a);
  ctx.lineWidth = width;
  ctx.lineCap = 'round';
  ctx.lineJoin = 'round';
  ctx.beginPath();
  ctx.moveTo(pts[0][0], pts[0][1]);
  for (let i = 1; i < pts.length; i++) ctx.lineTo(pts[i][0], pts[i][1]);
  if (closed) ctx.closePath();
  ctx.stroke();
}

function circle(ctx: CanvasRenderingContext2D, c: RGB, cx: number, cy: number, r: number, a = 1): void {
  ctx.fillStyle = rgba(c, a);
  ctx.beginPath();
  ctx.arc(cx, cy, r, 0, Math.PI * 2);
  ctx.fill();
}

function ellipse(ctx: CanvasRenderingContext2D, c: RGB, x: number, y: number, w: number, h: number, a = 1): void {
  ctx.fillStyle = rgba(c, a);
  ctx.beginPath();
  ctx.ellipse(x + w / 2, y + h / 2, Math.max(0.5, w / 2), Math.max(0.5, h / 2), 0, 0, Math.PI * 2);
  ctx.fill();
}

function polygon(ctx: CanvasRenderingContext2D, c: RGB, pts: [number, number][], a = 1): void {
  ctx.fillStyle = rgba(c, a);
  ctx.beginPath();
  ctx.moveTo(pts[0][0], pts[0][1]);
  for (let i = 1; i < pts.length; i++) ctx.lineTo(pts[i][0], pts[i][1]);
  ctx.closePath();
  ctx.fill();
}

function roundRect(ctx: CanvasRenderingContext2D, c: RGB, x: number, y: number, w: number, h: number, r: number): void {
  ctx.fillStyle = rgba(c);
  ctx.beginPath();
  ctx.roundRect(x, y, w, h, r);
  ctx.fill();
}

function arc(ctx: CanvasRenderingContext2D, c: RGB, x: number, y: number, w: number, h: number, a0: number, a1: number, lw = 1): void {
  ctx.strokeStyle = rgba(c);
  ctx.lineWidth = lw;
  ctx.beginPath();
  // Pygame angles are counter-clockwise with Y flipped; smile arcs (3.4..6.0) correspond to bottom half in canvas (0.28..2.88)
  ctx.ellipse(x + w / 2, y + h / 2, w / 2, h / 2, 0, Math.PI * 2 - a1, Math.PI * 2 - a0);
  ctx.stroke();
}

function speckle(
  ctx: CanvasRenderingContext2D,
  colors: RGB[],
  n: number,
  seed: number,
  rect: [number, number, number, number] = [0, 0, T, T],
): void {
  const r = new SeededRng(seed);
  const [rx, ry, rw, rh] = rect;
  for (let i = 0; i < n; i++) {
    const x = r.randrange(rx, rx + rw);
    const y = r.randrange(ry, ry + rh);
    px(ctx, x, y, r.choice(colors));
  }
}

// ---------------------------------------------------------------- tiles
function tGrass(seed = 0, base: RGB = [72, 160, 72]): HTMLCanvasElement {
  const [c, ctx] = makeCanvas(T, T);
  fillRect(ctx, base, 0, 0, T, T);
  speckle(ctx, [shade(base, 0.82), shade(base, 1.12)], 22, seed);
  const r = new SeededRng(seed + 9);
  for (let i = 0; i < 3; i++) {
    const x = r.randrange(1, 15);
    const y = r.randrange(2, 15);
    line(ctx, shade(base, 0.7), x, y, x, y - 2);
  }
  return c;
}

function tFlowers(seed = 0): HTMLCanvasElement {
  const [c, ctx] = cloneCanvas(tGrass(seed));
  const r = new SeededRng(seed + 3);
  const cols: RGB[] = [
    [250, 240, 120],
    [250, 140, 170],
    [240, 240, 250],
    [160, 180, 255],
  ];
  for (let i = 0; i < 4; i++) {
    const x = r.randrange(2, 14);
    const y = r.randrange(2, 14);
    const col = r.choice(cols);
    px(ctx, x, y, col);
    px(ctx, x + 1, y, shade(col, 0.8));
    px(ctx, x, y + 1, shade(col, 0.8));
  }
  return c;
}

function tTallgrass(seed = 0): HTMLCanvasElement {
  const [c, ctx] = cloneCanvas(tGrass(seed, [64, 146, 64]));
  const r = new SeededRng(seed + 5);
  for (let i = 0; i < 7; i++) {
    const x = r.randrange(1, 15);
    const y = r.randrange(9, 16);
    line(ctx, [40, 110, 44], x, y, x - 1, y - 6);
    line(ctx, [100, 190, 90], x + 1, y, x + 2, y - 5);
  }
  return c;
}

function tTree(seed = 0, ground?: HTMLCanvasElement, kind: 'oak' | 'pine' = 'oak', snowy = false): HTMLCanvasElement {
  const [c, ctx] = cloneCanvas(ground ?? tGrass(seed));
  if (kind === 'pine') {
    fillRect(ctx, [90, 60, 40], 7, 12, 2, 4);
    const tiers: [number, number][] = [
      [12, 9],
      [10, 6],
      [7, 3],
      [4, 1],
    ];
    for (const [w, y] of tiers) {
      polygon(ctx, [20, 80, 50], [
        [8 - Math.trunc(w / 2) - 1, y + 4],
        [8 + Math.trunc(w / 2), y + 4],
        [8, y - 2],
      ]);
      polygon(ctx, [40, 120, 70], [
        [8 - Math.trunc(w / 2) + 1, y + 3],
        [8, y + 3],
        [8, y - 1],
      ]);
    }
    if (snowy) {
      line(ctx, [240, 245, 255], 4, 12, 8, 9);
      line(ctx, [240, 245, 255], 6, 6, 8, 4);
    }
    return c;
  }
  fillRect(ctx, [96, 64, 40], 6, 10, 4, 6);
  line(ctx, [70, 44, 28], 6, 10, 6, 15);
  circle(ctx, [24, 92, 40], 8, 7, 7);
  circle(ctx, [40, 124, 52], 7, 6, 5);
  circle(ctx, [70, 156, 70], 6, 4, 2);
  speckle(ctx, [[20, 80, 34], [60, 140, 60]], 10, seed + 2, [3, 2, 10, 9]);
  return c;
}

function tWater(frame = 0, deep = false): HTMLCanvasElement {
  const base: RGB = deep ? [24, 50, 130] : [40, 90, 190];
  const [c, ctx] = makeCanvas(T, T);
  fillRect(ctx, base, 0, 0, T, T);
  for (let y = 0; y < T; y += 4) {
    const off = (frame * 2 + y) % T;
    for (let k = 0; k <= 4; k++) px(ctx, (off + k) % T, y + 1, shade(base, 1.35));
    for (let k = 0; k <= 3; k++) px(ctx, (off + 8 + k) % T, y + 3, shade(base, 0.8));
  }
  return c;
}

function tSand(seed = 0): HTMLCanvasElement {
  const [c, ctx] = makeCanvas(T, T);
  fillRect(ctx, [222, 202, 140], 0, 0, T, T);
  speckle(ctx, [[200, 180, 120], [236, 220, 170]], 18, seed);
  return c;
}

function tPath(seed = 0): HTMLCanvasElement {
  const [c, ctx] = makeCanvas(T, T);
  fillRect(ctx, [180, 144, 96], 0, 0, T, T);
  speckle(ctx, [[160, 124, 80], [200, 166, 116], [140, 110, 74]], 22, seed);
  return c;
}

function tStonefloor(seed = 0, base: RGB = [130, 128, 136]): HTMLCanvasElement {
  const [c, ctx] = makeCanvas(T, T);
  fillRect(ctx, base, 0, 0, T, T);
  const dk = shade(base, 0.7);
  line(ctx, dk, 0, 7, 15, 7);
  line(ctx, dk, 0, 15, 15, 15);
  line(ctx, dk, 7, 0, 7, 7);
  line(ctx, dk, 12, 8, 12, 15);
  line(ctx, dk, 3, 8, 3, 15);
  speckle(ctx, [shade(base, 0.9), shade(base, 1.1)], 10, seed);
  return c;
}

function tWoodfloor(seed = 0): HTMLCanvasElement {
  const [c, ctx] = makeCanvas(T, T);
  fillRect(ctx, [150, 100, 60], 0, 0, T, T);
  for (const y of [0, 4, 8, 12]) line(ctx, [110, 70, 40], 0, y, 15, y);
  const r = new SeededRng(seed);
  for (const y of [0, 4, 8, 12]) {
    const x = r.randrange(2, 14);
    line(ctx, [110, 70, 40], x, y, x, y + 3);
  }
  return c;
}

function tWall(base: RGB = [110, 108, 120], seed = 0): HTMLCanvasElement {
  const [c, ctx] = makeCanvas(T, T);
  fillRect(ctx, base, 0, 0, T, T);
  const dark = shade(base, 0.6);
  [0, 5, 10].forEach((y, row) => {
    line(ctx, dark, 0, y, 15, y);
    const off = row % 2 === 0 ? 0 : 4;
    for (let x = off; x < T; x += 8) line(ctx, dark, x, y, x, y + 4);
  });
  line(ctx, dark, 0, 15, 15, 15);
  speckle(ctx, [shade(base, 1.15)], 8, seed);
  return c;
}

function tHouseWall(): HTMLCanvasElement {
  const [c, ctx] = makeCanvas(T, T);
  fillRect(ctx, [214, 196, 160], 0, 0, T, T);
  fillRect(ctx, [120, 84, 50], 0, 0, 2, 16);
  fillRect(ctx, [120, 84, 50], 14, 0, 2, 16);
  line(ctx, [120, 84, 50], 0, 8, 15, 8);
  speckle(ctx, [[200, 182, 146]], 10, 4);
  return c;
}

function tWindow(): HTMLCanvasElement {
  const [c, ctx] = cloneCanvas(tHouseWall());
  fillRect(ctx, [90, 60, 30], 4, 3, 8, 8);
  fillRect(ctx, [150, 200, 240], 5, 4, 6, 6);
  line(ctx, [90, 60, 30], 8, 4, 8, 9);
  line(ctx, [220, 240, 255], 5, 4, 6, 4);
  return c;
}

function tRoof(color: RGB = [170, 60, 50], edge = false): HTMLCanvasElement {
  const [c, ctx] = makeCanvas(T, T);
  fillRect(ctx, color, 0, 0, T, T);
  for (let y = 0; y < T; y += 4) {
    line(ctx, shade(color, 0.72), 0, y + 3, 15, y + 3);
    const off = Math.trunc(y / 4) % 2 === 0 ? 0 : 4;
    for (let x = off; x < T; x += 8) line(ctx, shade(color, 0.8), x, y, x, y + 3);
  }
  if (edge) fillRect(ctx, shade(color, 0.5), 0, 13, 16, 3);
  return c;
}

function tDoor(color: RGB = [110, 70, 40]): HTMLCanvasElement {
  const [c, ctx] = cloneCanvas(tHouseWall());
  fillRect(ctx, shade(color, 0.6), 3, 2, 10, 14);
  fillRect(ctx, color, 4, 3, 8, 13);
  line(ctx, shade(color, 0.7), 8, 3, 8, 15);
  px(ctx, 10, 10, [240, 210, 90]);
  return c;
}

function tRock(base: RGB = [120, 110, 100], seed = 0): HTMLCanvasElement {
  const [c, ctx] = makeCanvas(T, T);
  fillRect(ctx, shade(base, 0.7), 0, 0, T, T);
  const r = new SeededRng(seed + 31);
  for (let i = 0; i < 5; i++) {
    const x = r.randrange(0, 16);
    const y = r.randrange(0, 16);
    const rad = r.randrange(3, 7);
    circle(ctx, base, x, y, rad);
    circle(ctx, shade(base, 1.2), x - 1, y - 1, Math.max(1, rad - 3));
  }
  return c;
}

function tCavedoor(base: RGB = [70, 60, 56]): HTMLCanvasElement {
  const [c, ctx] = cloneCanvas(tRock(base));
  ellipse(ctx, [10, 8, 12], 2, 3, 12, 16);
  fillRect(ctx, [10, 8, 12], 2, 11, 12, 5);
  return c;
}

function tBridge(vertical = false): HTMLCanvasElement {
  const [c, ctx] = makeCanvas(T, T);
  fillRect(ctx, [40, 90, 190], 0, 0, T, T);
  if (vertical) {
    fillRect(ctx, [150, 104, 60], 2, 0, 12, 16);
    for (let y = 0; y < T; y += 4) line(ctx, [100, 66, 36], 2, y, 13, y);
    line(ctx, [90, 56, 30], 2, 0, 2, 15);
    line(ctx, [90, 56, 30], 13, 0, 13, 15);
  } else {
    fillRect(ctx, [150, 104, 60], 0, 2, 16, 12);
    for (let x = 0; x < T; x += 4) line(ctx, [100, 66, 36], x, 2, x, 13);
    line(ctx, [90, 56, 30], 0, 2, 15, 2);
    line(ctx, [90, 56, 30], 0, 13, 15, 13);
  }
  return c;
}

function tSnow(seed = 0): HTMLCanvasElement {
  const [c, ctx] = makeCanvas(T, T);
  fillRect(ctx, [236, 240, 248], 0, 0, T, T);
  speckle(ctx, [[210, 220, 236], [250, 250, 255]], 16, seed);
  return c;
}

function tMountain(seed = 0, snow = false): HTMLCanvasElement {
  const [c, ctx] = cloneCanvas(snow ? tSnow(seed) : tGrass(seed, [96, 150, 80]));
  polygon(ctx, [110, 96, 84], [[0, 15], [8, 1], [15, 15]]);
  polygon(ctx, [140, 124, 108], [[3, 15], [8, 1], [9, 15]]);
  polygon(ctx, snow ? [245, 245, 255] : [220, 220, 230], [[6, 5], [8, 1], [10, 5], [8, 4]]);
  return c;
}

function tLava(frame = 0): HTMLCanvasElement {
  const [c, ctx] = makeCanvas(T, T);
  fillRect(ctx, [200, 60, 20], 0, 0, T, T);
  const r = new SeededRng(77);
  for (let i = 0; i < 6; i++) {
    const x = (r.randrange(0, 16) + frame) % 16;
    const y = (r.randrange(0, 16) + Math.trunc(frame / 2)) % 16;
    circle(ctx, [250, 160, 40], x, y, 2);
    px(ctx, x, y, [255, 240, 140]);
  }
  return c;
}

function tIce(seed = 0): HTMLCanvasElement {
  const [c, ctx] = makeCanvas(T, T);
  fillRect(ctx, [180, 220, 240], 0, 0, T, T);
  line(ctx, [230, 250, 255], 2, 12, 9, 5);
  line(ctx, [230, 250, 255], 8, 14, 13, 9);
  speckle(ctx, [[160, 200, 230]], 8, seed);
  return c;
}

function tCavefloor(seed = 0, base: RGB = [92, 80, 72]): HTMLCanvasElement {
  const [c, ctx] = makeCanvas(T, T);
  fillRect(ctx, base, 0, 0, T, T);
  speckle(ctx, [shade(base, 0.8), shade(base, 1.15)], 26, seed);
  return c;
}

function tStairs(down = true): HTMLCanvasElement {
  const [c, ctx] = cloneCanvas(tStonefloor(3));
  for (let i = 0; i < 4; i++) {
    const v = down ? 60 + i * 30 : 180 - i * 30;
    fillRect(ctx, [v, v, v + 10], 2, 2 + i * 3, 12, 3);
  }
  return c;
}

function tFence(ground?: HTMLCanvasElement): HTMLCanvasElement {
  const [c, ctx] = cloneCanvas(ground ?? tGrass(5));
  fillRect(ctx, [130, 90, 50], 0, 5, 16, 2);
  fillRect(ctx, [130, 90, 50], 0, 10, 16, 2);
  for (const x of [2, 13]) fillRect(ctx, [110, 74, 40], x, 3, 2, 12);
  return c;
}

function tThorns(ground?: HTMLCanvasElement): HTMLCanvasElement {
  const [c, ctx] = cloneCanvas(ground ?? tGrass(7));
  const r = new SeededRng(12);
  for (let i = 0; i < 9; i++) {
    const x = r.randrange(1, 15);
    const y = r.randrange(4, 15);
    line(ctx, [60, 40, 50], x, y, x + r.randrange(-4, 5), y - r.randrange(3, 8), 2);
  }
  for (let i = 0; i < 8; i++) px(ctx, r.randrange(0, 16), r.randrange(4, 16), [180, 40, 60]);
  return c;
}

function tIcewall(): HTMLCanvasElement {
  const [c, ctx] = makeCanvas(T, T);
  fillRect(ctx, [150, 210, 240], 0, 0, T, T);
  polygon(ctx, [200, 240, 255], [[0, 15], [4, 2], [8, 15]]);
  polygon(ctx, [120, 190, 230], [[6, 15], [11, 0], [15, 15]]);
  line(ctx, [240, 255, 255], 4, 3, 5, 10);
  return c;
}

function tGate(): HTMLCanvasElement {
  const [c, ctx] = cloneCanvas(tWall([90, 90, 100]));
  fillRect(ctx, [40, 40, 48], 2, 1, 12, 15);
  for (let x = 3; x < 14; x += 3) line(ctx, [150, 150, 160], x, 1, x, 15);
  fillRect(ctx, [220, 190, 60], 6, 7, 4, 4);
  return c;
}

function tWhirlpool(frame = 0): HTMLCanvasElement {
  const [c, ctx] = cloneCanvas(tWater(frame, true));
  for (let i = 0; i < 3; i++) {
    const a = frame * 0.6 + i * 2.1;
    for (let k = 0; k < 10; k++) {
      const ang = a + k * 0.35;
      const rad = 1 + k * 0.6;
      const x = Math.trunc(8 + Math.cos(ang) * rad);
      const y = Math.trunc(8 + Math.sin(ang) * rad);
      if (x >= 0 && x < 16 && y >= 0 && y < 16) px(ctx, x, y, [180, 220, 255]);
    }
  }
  return c;
}

function tCounter(): HTMLCanvasElement {
  const [c, ctx] = cloneCanvas(tWoodfloor(2));
  fillRect(ctx, [120, 76, 40], 0, 2, 16, 12);
  fillRect(ctx, [170, 116, 66], 0, 2, 16, 4);
  return c;
}

function tSign(ground?: HTMLCanvasElement): HTMLCanvasElement {
  const [c, ctx] = cloneCanvas(ground ?? tGrass(1));
  fillRect(ctx, [110, 74, 40], 7, 8, 2, 8);
  fillRect(ctx, [170, 120, 70], 2, 2, 12, 7);
  strokeRect(ctx, [110, 74, 40], 2, 2, 12, 7);
  for (const y of [4, 6]) line(ctx, [90, 60, 30], 4, y, 11, y);
  return c;
}

function tWell(ground?: HTMLCanvasElement): HTMLCanvasElement {
  const [c, ctx] = cloneCanvas(ground ?? tGrass(2));
  ellipse(ctx, [120, 120, 130], 1, 5, 14, 10);
  ellipse(ctx, [30, 50, 110], 4, 7, 8, 5);
  line(ctx, [100, 70, 40], 2, 9, 2, 0);
  line(ctx, [100, 70, 40], 13, 9, 13, 0);
  fillRect(ctx, [100, 70, 40], 2, 0, 12, 2);
  return c;
}

function tCrystal(ground?: HTMLCanvasElement, color: RGB = [120, 200, 255]): HTMLCanvasElement {
  const [c, ctx] = cloneCanvas(ground ?? tCavefloor(4));
  polygon(ctx, color, [[5, 15], [7, 3], [10, 15]]);
  polygon(ctx, shade(color, 1.3), [[7, 15], [7, 3], [8, 15]]);
  polygon(ctx, shade(color, 0.7), [[10, 15], [12, 7], [14, 15]]);
  return c;
}

function tTorch(): HTMLCanvasElement {
  const [c, ctx] = cloneCanvas(tWall());
  fillRect(ctx, [90, 60, 30], 7, 7, 2, 6);
  circle(ctx, [250, 150, 40], 8, 5, 3);
  circle(ctx, [255, 240, 150], 8, 5, 1);
  return c;
}

function tBed(): HTMLCanvasElement {
  const [c, ctx] = cloneCanvas(tWoodfloor(1));
  fillRect(ctx, [130, 80, 40], 1, 1, 14, 15);
  fillRect(ctx, [240, 240, 240], 3, 2, 10, 4);
  fillRect(ctx, [60, 90, 170], 2, 6, 12, 9);
  return c;
}

function tCoral(frame = 0): HTMLCanvasElement {
  const [c, ctx] = cloneCanvas(tWater(frame, true));
  line(ctx, [240, 110, 140], 5, 15, 5, 6, 2);
  line(ctx, [240, 110, 140], 5, 9, 9, 5, 2);
  line(ctx, [250, 170, 90], 11, 15, 12, 8, 2);
  return c;
}

function tSeaweedFloor(seed = 0): HTMLCanvasElement {
  const [c, ctx] = cloneCanvas(tStonefloor(seed, [70, 110, 120]));
  speckle(ctx, [[40, 140, 100], [60, 170, 120]], 10, seed + 4);
  return c;
}

function tPillar(base: RGB = [120, 130, 150]): HTMLCanvasElement {
  const [c, ctx] = cloneCanvas(tStonefloor(4, [70, 100, 110]));
  fillRect(ctx, shade(base, 0.6), 3, 0, 10, 16);
  fillRect(ctx, base, 4, 0, 7, 16);
  line(ctx, shade(base, 1.3), 5, 0, 5, 15);
  return c;
}

function tVoid(): HTMLCanvasElement {
  const [c, ctx] = makeCanvas(T, T);
  fillRect(ctx, [6, 6, 14], 0, 0, T, T);
  return c;
}

function tAltar(): HTMLCanvasElement {
  const [c, ctx] = cloneCanvas(tStonefloor(9, [90, 90, 120]));
  fillRect(ctx, [200, 190, 220], 2, 5, 12, 9);
  strokeRect(ctx, [150, 140, 180], 2, 5, 12, 9);
  circle(ctx, [120, 220, 255], 8, 4, 2);
  return c;
}

function tTown(): HTMLCanvasElement {
  const [c, ctx] = cloneCanvas(tGrass(2));
  const huts: [number, number, RGB][] = [
    [1, 6, [190, 70, 60]],
    [8, 3, [70, 100, 180]],
    [6, 9, [190, 70, 60]],
  ];
  for (const [x, y, col] of huts) {
    fillRect(ctx, [220, 200, 160], x + 1, y + 3, 6, 4);
    polygon(ctx, col, [[x, y + 3], [x + 4, y], [x + 8, y + 3]]);
    px(ctx, x + 4, y + 5, [90, 60, 30]);
  }
  return c;
}

function tRuins(): HTMLCanvasElement {
  const [c, ctx] = cloneCanvas(tSnow(4));
  for (const x of [2, 7, 12]) {
    fillRect(ctx, [150, 170, 200], x, 4, 3, 12);
    fillRect(ctx, [200, 220, 240], x, 4, 1, 12);
  }
  fillRect(ctx, [150, 170, 200], 1, 2, 14, 3);
  fillRect(ctx, [20, 30, 60], 5, 8, 6, 8);
  return c;
}

function tKeepicon(frame = 0): HTMLCanvasElement {
  const [c, ctx] = cloneCanvas(tWater(frame, true));
  fillRect(ctx, [50, 80, 100], 2, 6, 12, 10);
  for (const x of [2, 6, 10]) fillRect(ctx, [60, 100, 120], x, 2, 4, 5);
  fillRect(ctx, [10, 20, 30], 6, 10, 4, 6);
  circle(ctx, [120, 230, 255], 8, 5, 1);
  return c;
}

function tCamp(): HTMLCanvasElement {
  const [c, ctx] = cloneCanvas(tGrass(6));
  polygon(ctx, [200, 170, 110], [[1, 14], [8, 2], [15, 14]]);
  polygon(ctx, [150, 120, 70], [[6, 14], [8, 7], [10, 14]]);
  line(ctx, [100, 70, 40], 8, 2, 8, 0);
  return c;
}

function tForestgate(): HTMLCanvasElement {
  const [c, ctx] = cloneCanvas(tGrass(1));
  circle(ctx, [24, 80, 40], 3, 4, 5);
  circle(ctx, [24, 80, 40], 13, 4, 5);
  fillRect(ctx, [180, 144, 96], 6, 4, 4, 12);
  circle(ctx, [40, 110, 50], 8, 1, 4);
  return c;
}

function ensureTiles(): Record<string, HTMLCanvasElement[]> {
  if (tilesCache) return tilesCache;
  const grass = tGrass(1);
  const snow = tSnow(3);
  const cave = tCavefloor(2);
  const keepfloor = tSeaweedFloor(2);
  const frames = [0, 1, 2, 3, 4, 5, 6, 7];
  tilesCache = {
    town: [tTown()],
    ruins: [tRuins()],
    keepicon: frames.map((f) => tKeepicon(f)),
    camp: [tCamp()],
    forestgate: [tForestgate()],
    grass: [0, 1, 2, 3].map((i) => tGrass(i)),
    flowers: [0, 1].map((i) => tFlowers(i)),
    tallgrass: [0, 1].map((i) => tTallgrass(i)),
    tree: [0, 1].map((i) => tTree(i)),
    pine: [0, 1].map((i) => tTree(i, tGrass(i), 'pine', false)),
    snowpine: [0, 1].map((i) => tTree(i, snow, 'pine', true)),
    deadtree: [tTree(0, cave, 'pine', false)],
    water: frames.map((f) => tWater(f, false)),
    deepwater: frames.map((f) => tWater(f, true)),
    sand: [0, 1].map((i) => tSand(i)),
    path: [0, 1].map((i) => tPath(i)),
    stone: [0, 1].map((i) => tStonefloor(i)),
    wood: [0, 1].map((i) => tWoodfloor(i)),
    wall: [tWall()],
    darkwall: [tWall([70, 64, 80])],
    icewallt: [tWall([150, 180, 210])],
    keepwall: [tWall([50, 80, 96])],
    housewall: [tHouseWall()],
    window: [tWindow()],
    roof: [tRoof()],
    roofedge: [tRoof([170, 60, 50], true)],
    roof2: [tRoof([60, 90, 160])],
    roof2edge: [tRoof([60, 90, 160], true)],
    door: [tDoor()],
    cavedoor: [tCavedoor()],
    bridge: [tBridge(false)],
    vbridge: [tBridge(true)],
    rock: [0, 1].map((i) => tRock([120, 110, 100], i)),
    cavewall: [0, 1].map((i) => tRock([64, 56, 62], i)),
    mountain: [0, 1].map((i) => tMountain(i, false)),
    snowmountain: [0, 1].map((i) => tMountain(i, true)),
    lava: frames.map((f) => tLava(f)),
    ice: [0, 1].map((i) => tIce(i)),
    snow: [0, 1].map((i) => tSnow(i)),
    cave: [0, 1].map((i) => tCavefloor(i, [112, 100, 88])),
    ashfloor: [0, 1].map((i) => tCavefloor(i, [122, 92, 74])),
    stairs: [tStairs(true)],
    stairsup: [tStairs(false)],
    fence: [tFence(grass)],
    thorns: [tThorns(grass)],
    icebarrier: [tIcewall()],
    gate: [tGate()],
    whirlpool: frames.map((f) => tWhirlpool(f)),
    counter: [tCounter()],
    sign: [tSign(grass)],
    well: [tWell(grass)],
    crystal: [tCrystal(cave)],
    icecrystal: [tCrystal(tIce(1), [200, 240, 255])],
    torch: [tTorch()],
    bed: [tBed()],
    coral: frames.map((f) => tCoral(f)),
    keepfloor: [keepfloor, tSeaweedFloor(5)],
    pillar: [tPillar()],
    void: [tVoid()],
    altar: [tAltar()],
    rubble: [tRock([110, 100, 90], 9)],
  };
  return tilesCache;
}

export function getTile(name: string, x = 0, y = 0, frame = 0): HTMLCanvasElement {
  const tiles = ensureTiles();
  const variants = tiles[name] ?? tiles.void;
  if (ANIMATED_TILES.has(name)) {
    return variants[((frame % variants.length) + variants.length) % variants.length];
  }
  const idx = (((x * 7 + y * 13) % variants.length) + variants.length) % variants.length;
  return variants[idx];
}

export function getTileAvgColor(name: string): RGB {
  const hit = avgColorCache.get(name);
  if (hit) return hit;
  const img = getTile(name, 0, 0, 0);
  const ctx = img.getContext('2d')!;
  const data = ctx.getImageData(0, 0, img.width, img.height).data;
  let r = 0;
  let g = 0;
  let b = 0;
  const n = img.width * img.height;
  for (let i = 0; i < data.length; i += 4) {
    r += data[i];
    g += data[i + 1];
    b += data[i + 2];
  }
  const avg: RGB = [Math.trunc(r / n), Math.trunc(g / n), Math.trunc(b / n)];
  avgColorCache.set(name, avg);
  return avg;
}

// ---------------------------------------------------------------- characters
const DOWN = [
  '................',
  '.....oooooo.....',
  '....ohhhhhho....',
  '...ohhhhhhhho...',
  '...ohssssssho...',
  '...osesssseso...',
  '....osssssso....',
  '...occsssscco...',
  '..occcccccccco..',
  '..osccccccccso..',
  '..osllllllllso..',
  '...oddddddddo...',
  '...oddo..oddo...',
  '...obbo..obbo...',
  '...oooo..oooo...',
  '................',
];
const UP = [
  '................',
  '.....oooooo.....',
  '....ohhhhhho....',
  '...ohhhhhhhho...',
  '...ohhhhhhhho...',
  '...ohhhhhhhho...',
  '....ohhhhhho....',
  '...occhhhhcco...',
  '..occcccccccco..',
  '..osccccccccso..',
  '..osllllllllso..',
  '...oddddddddo...',
  '...oddo..oddo...',
  '...obbo..obbo...',
  '...oooo..oooo...',
  '................',
];
const SIDE = [
  '................',
  '.....ooooo......',
  '....ohhhhho.....',
  '...ohhhhhhho....',
  '...osshhhhho....',
  '...oseshhhho....',
  '...ossssshho....',
  '....osssso......',
  '....occccco.....',
  '....occscco.....',
  '....olllllo.....',
  '....oddddo......',
  '....oddddo......',
  '....obbbbo......',
  '....oooooo......',
  '................',
];
const SIDE_WALK = ['....oddddo......', '...oddoddo......', '...obbo.obbo....', '...ooo...ooo....'];

interface CharPal {
  h: RGB;
  s: RGB;
  c: RGB;
  d: RGB;
  l: RGB;
  b: RGB;
  long?: boolean;
}

const PALETTES: Record<string, CharPal> = {
  hero: { h: [120, 70, 30], s: [250, 206, 160], c: [50, 90, 200], d: [60, 50, 70], l: [200, 160, 60], b: [90, 60, 40] },
  mage: { h: [150, 70, 190], s: [250, 214, 180], c: [120, 50, 160], d: [90, 30, 120], l: [240, 200, 80], b: [60, 30, 80], long: true },
  cleric: { h: [230, 230, 220], s: [230, 190, 150], c: [236, 236, 236], d: [200, 200, 210], l: [220, 180, 60], b: [120, 90, 60] },
  elder: { h: [235, 235, 235], s: [240, 200, 160], c: [130, 90, 60], d: [100, 70, 50], l: [60, 140, 60], b: [70, 50, 30] },
  villager: { h: [60, 40, 20], s: [240, 196, 150], c: [70, 150, 70], d: [90, 70, 50], l: [130, 100, 60], b: [80, 60, 40] },
  villager2: { h: [200, 150, 60], s: [250, 210, 170], c: [200, 70, 60], d: [80, 60, 90], l: [240, 220, 200], b: [80, 60, 40], long: true },
  villager3: { h: [30, 30, 30], s: [180, 130, 90], c: [220, 180, 60], d: [60, 60, 90], l: [120, 60, 30], b: [60, 40, 30] },
  child: { h: [240, 200, 90], s: [250, 214, 180], c: [90, 180, 220], d: [60, 90, 160], l: [250, 250, 250], b: [100, 70, 40] },
  guard: { h: [150, 150, 160], s: [240, 196, 150], c: [160, 160, 175], d: [90, 90, 110], l: [190, 50, 50], b: [60, 60, 70] },
  merchant: { h: [90, 50, 30], s: [240, 196, 150], c: [200, 140, 50], d: [120, 70, 30], l: [90, 40, 20], b: [70, 40, 20] },
  sailor: { h: [40, 30, 20], s: [210, 160, 120], c: [240, 240, 250], d: [40, 60, 140], l: [40, 60, 140], b: [40, 30, 30] },
  pirate: { h: [30, 20, 20], s: [210, 160, 120], c: [150, 30, 40], d: [40, 30, 30], l: [230, 200, 60], b: [30, 20, 20] },
  oldwoman: { h: [200, 200, 210], s: [240, 200, 170], c: [110, 80, 140], d: [70, 50, 90], l: [220, 220, 220], b: [60, 40, 30], long: true },
  miner: { h: [230, 200, 40], s: [220, 170, 130], c: [120, 90, 60], d: [70, 60, 50], l: [60, 60, 60], b: [50, 40, 30] },
  spirit: { h: [170, 230, 255], s: [200, 240, 255], c: [120, 190, 240], d: [80, 140, 210], l: [230, 250, 255], b: [80, 140, 210], long: true },
  noble: { h: [220, 180, 80], s: [250, 214, 180], c: [60, 120, 90], d: [40, 60, 50], l: [230, 200, 70], b: [40, 30, 30], long: true },
};

function renderTemplate(rows: string[], pal: CharPal): HTMLCanvasElement {
  const [c, ctx] = makeCanvas(T, T);
  for (let y = 0; y < rows.length; y++) {
    const row = rows[y];
    for (let x = 0; x < Math.min(T, row.length); x++) {
      const ch = row[x];
      if (ch === '.') continue;
      let col: RGB;
      if (ch === 'o') col = OUTLINE;
      else if (ch === 'e') col = EYE;
      else col = (pal[ch as keyof CharPal] as RGB) ?? [255, 0, 255];
      px(ctx, x, y, col);
    }
  }
  return c;
}

function withLongHair(rows: string[], side = false): string[] {
  const grid = rows.map((r) => r.split(''));
  for (const y of [7, 8, 9]) {
    if (side) {
      for (const x of [9, 10]) if (grid[y][x] === '.') grid[y][x] = 'h';
    } else {
      for (const x of [3, 12]) if (grid[y][x] === '.' || grid[y][x] === 'o') grid[y][x] = 'h';
    }
  }
  return grid.map((r) => r.join(''));
}

function walkVariant(rows: string[]): string[] {
  const out = [...rows];
  out[12] = '...oddo..oddo...';
  out[13] = '...obbo..oooo...';
  out[14] = '...oooo.........';
  return out;
}

function sideWalk(rows: string[]): string[] {
  const out = [...rows];
  for (let i = 0; i < 4; i++) out[11 + i] = SIDE_WALK[i];
  return out;
}

function buildCharacter(name: string): Record<DirName, HTMLCanvasElement[]> {
  const pal = PALETTES[name] ?? PALETTES.villager;
  let down = DOWN;
  let up = UP;
  let side = SIDE;
  if (pal.long) {
    down = withLongHair(down, false);
    up = withLongHair(up, false);
    side = withLongHair(side, true);
  }
  const d0 = renderTemplate(down, pal);
  const d1 = renderTemplate(walkVariant(down), pal);
  const d2 = flipH(d1);
  const u0 = renderTemplate(up, pal);
  const u1 = renderTemplate(walkVariant(up), pal);
  const u2 = flipH(u1);
  const l0 = renderTemplate(side, pal);
  const l1 = renderTemplate(sideWalk(side), pal);
  const left = [l0, l1, l0, l1];
  const right = left.map((f) => flipH(f));
  return {
    down: [d0, d1, d0, d2],
    up: [u0, u1, u0, u2],
    left,
    right,
  };
}

export function getSprite(name: string, dir: DirName = 'down', frame = 0): HTMLCanvasElement {
  let set = spriteCache.get(name);
  if (!set) {
    set = buildCharacter(name);
    spriteCache.set(name, set);
  }
  const arr = set[dir] ?? set.down;
  return arr[((frame % 4) + 4) % 4];
}

export function getDeadHeroSprite(name: string): HTMLCanvasElement {
  const key = `dead:${name}`;
  const hit = miscCache.get(key);
  if (hit) return hit;
  const base = getSprite(name, 'left', 0);
  const [c, ctx] = makeCanvas(20, 20);
  ctx.save();
  ctx.translate(10, 10);
  ctx.rotate(-Math.PI / 2);
  ctx.globalAlpha = 0.6;
  ctx.drawImage(base, -10, -10, 20, 20);
  ctx.restore();
  miscCache.set(key, c);
  return c;
}

// ---------------------------------------------------------------- objects
export function getChest(opened = false): HTMLCanvasElement {
  const key = `chest:${opened ? 1 : 0}`;
  const hit = miscCache.get(key);
  if (hit) return hit;
  const [c, ctx] = makeCanvas(T, T);
  fillRect(ctx, OUTLINE, 1, 4, 14, 11);
  fillRect(ctx, [160, 100, 40], 2, 5, 12, 9);
  fillRect(ctx, [200, 170, 60], 2, 8, 12, 2);
  if (opened) {
    fillRect(ctx, [40, 20, 10], 2, 5, 12, 3);
    fillRect(ctx, OUTLINE, 1, 1, 14, 4);
    fillRect(ctx, [140, 84, 30], 2, 2, 12, 2);
  } else {
    fillRect(ctx, [130, 76, 30], 2, 5, 12, 3);
    fillRect(ctx, [230, 200, 70], 7, 8, 2, 3);
  }
  miscCache.set(key, c);
  return c;
}

export function getSaveCrystal(frame = 0): HTMLCanvasElement {
  const f = ((frame % 8) + 8) % 8;
  const key = `savecrystal:${f}`;
  const hit = miscCache.get(key);
  if (hit) return hit;
  const [c, ctx] = makeCanvas(T, T);
  const off = Math.trunc(Math.sin((f / 8) * Math.PI * 2) * 1.5);
  const pts: [number, number][] = [
    [8, 1 + off],
    [13, 7 + off],
    [8, 14 + off],
    [3, 7 + off],
  ];
  polygon(ctx, [120, 220, 255], pts);
  polygon(ctx, [220, 250, 255], [[8, 2 + off], [8, 13 + off], [4, 7 + off]]);
  polyline(ctx, OUTLINE, pts, 1, true);
  miscCache.set(key, c);
  return c;
}

export function getShardGlow(frame = 0): HTMLCanvasElement {
  const f = ((frame % 8) + 8) % 8;
  const key = `shard:${f}`;
  const hit = miscCache.get(key);
  if (hit) return hit;
  const [c, ctx] = makeCanvas(T, T);
  const r = 5 + Math.trunc(2 * Math.sin((f / 8) * Math.PI * 2));
  circle(ctx, [255, 230, 120], 8, 8, r + 2, 90 / 255);
  polygon(ctx, [255, 220, 90], [[8, 2], [12, 8], [8, 14], [4, 8]]);
  polygon(ctx, [255, 255, 220], [[8, 3], [8, 13], [5, 8]]);
  miscCache.set(key, c);
  return c;
}

// ---------------------------------------------------------------- enemies
const ENEMY_COLORS: Record<string, RGB[]> = {
  slime: [[80, 200, 120], [90, 140, 230], [240, 100, 40]],
  crab: [[220, 90, 60], [200, 120, 180]],
  wolf: [[120, 110, 100], [100, 80, 120], [200, 220, 240]],
  bandit: [[130, 90, 60], [60, 70, 110]],
  bat: [[90, 60, 120], [200, 80, 40]],
  skeleton: [[230, 226, 210], [200, 210, 190]],
};

function drawEyes(
  ctx: CanvasRenderingContext2D,
  positions: [number, number][],
  r = 2,
  col: RGB = [255, 255, 255],
  pupil: RGB = [20, 20, 30],
): void {
  for (const [x, y] of positions) {
    circle(ctx, col, x, y, r);
    circle(ctx, pupil, x, y, Math.max(1, Math.trunc(r / 2)));
  }
}

function addOutline(canvas: HTMLCanvasElement): HTMLCanvasElement {
  const ctx = canvas.getContext('2d')!;
  const w = canvas.width;
  const h = canvas.height;
  const img = ctx.getImageData(0, 0, w, h);
  const d = img.data;
  const edges: [number, number][] = [];
  for (let y = 0; y < h; y++) {
    for (let x = 0; x < w; x++) {
      const a = d[(y * w + x) * 4 + 3];
      if (a < 80) continue;
      let border = x === 0 || y === 0 || x === w - 1 || y === h - 1;
      if (!border) {
        if (
          d[(y * w + x - 1) * 4 + 3] < 80 ||
          d[(y * w + x + 1) * 4 + 3] < 80 ||
          d[((y - 1) * w + x) * 4 + 3] < 80 ||
          d[((y + 1) * w + x) * 4 + 3] < 80
        ) {
          border = true;
        }
      }
      if (border) edges.push([x, y]);
    }
  }
  ctx.fillStyle = rgba(OUTLINE);
  for (const [x, y] of edges) ctx.fillRect(x, y, 1, 1);
  return canvas;
}

export function drawEnemyRaw(kind: string, pal = 0): HTMLCanvasElement {
  const key = `raw:${kind}:${pal}`;
  const hit = enemyCache.get(key);
  if (hit) return hit;

  const palette = ENEMY_COLORS[kind] ?? [[150, 150, 150]];
  const col = palette[((pal % palette.length) + palette.length) % palette.length];
  const dk = shade(col, 0.65);
  const lt = shade(col, 1.3);

  let canvas: HTMLCanvasElement;
  let ctx: CanvasRenderingContext2D;

  if (kind === 'slime') {
    [canvas, ctx] = makeCanvas(40, 34);
    ellipse(ctx, col, 2, 8, 36, 26);
    polygon(ctx, col, [[12, 14], [20, 1], [28, 14]]);
    ellipse(ctx, dk, 6, 24, 28, 8);
    ellipse(ctx, lt, 10, 12, 8, 5);
    drawEyes(ctx, [[15, 20], [25, 20]], 3);
    arc(ctx, OUTLINE, 16, 22, 8, 6, 3.4, 6.0, 1);
  } else if (kind === 'rat') {
    [canvas, ctx] = makeCanvas(44, 28);
    ellipse(ctx, [120, 100, 90], 8, 8, 30, 18);
    ellipse(ctx, [140, 120, 110], 2, 10, 16, 12);
    circle(ctx, [200, 150, 150], 8, 9, 4);
    line(ctx, [200, 150, 150], 36, 18, 44, 10, 2);
    drawEyes(ctx, [[7, 15]], 2, [255, 60, 60], [60, 0, 0]);
    px(ctx, 2, 17, [240, 120, 140]);
  } else if (kind === 'crab') {
    [canvas, ctx] = makeCanvas(48, 32);
    ellipse(ctx, col, 8, 10, 32, 18);
    for (const x of [6, 12, 34, 40]) line(ctx, dk, x + 2, 24, x < 24 ? x - 2 : x + 4, 31, 2);
    circle(ctx, col, 6, 10, 6);
    circle(ctx, col, 42, 10, 6);
    line(ctx, dk, 18, 10, 16, 4, 2);
    line(ctx, dk, 30, 10, 32, 4, 2);
    drawEyes(ctx, [[16, 4], [32, 4]], 2);
    ellipse(ctx, lt, 14, 12, 12, 5);
  } else if (kind === 'wolf') {
    [canvas, ctx] = makeCanvas(56, 40);
    ellipse(ctx, col, 14, 12, 36, 20);
    for (const x of [18, 26, 38, 44]) fillRect(ctx, dk, x, 28, 4, 11);
    polygon(ctx, col, [[48, 16], [56, 10], [52, 22]]);
    ellipse(ctx, col, 2, 8, 20, 16);
    polygon(ctx, col, [[2, 16], [0, 22], [8, 22]]);
    polygon(ctx, dk, [[8, 9], [10, 0], [14, 9]]);
    polygon(ctx, dk, [[14, 9], [17, 1], [19, 10]]);
    polygon(ctx, lt, [[20, 14], [44, 14], [40, 18], [22, 18]]);
    drawEyes(ctx, [[9, 14]], 2, [255, 230, 60], [40, 20, 0]);
    line(ctx, [255, 255, 255], 2, 20, 6, 20);
  } else if (kind === 'sprite') {
    [canvas, ctx] = makeCanvas(40, 44);
    ellipse(ctx, [170, 240, 160], 0, 6, 16, 22, 0.65);
    ellipse(ctx, [170, 240, 160], 24, 6, 16, 22, 0.65);
    ellipse(ctx, [70, 150, 60], 12, 14, 16, 22);
    circle(ctx, [120, 200, 90], 20, 12, 8);
    polygon(ctx, [40, 110, 40], [[12, 8], [20, 0], [28, 8]]);
    drawEyes(ctx, [[17, 12], [23, 12]], 2, [255, 255, 120], [80, 40, 0]);
    line(ctx, [60, 40, 30], 16, 36, 14, 43, 2);
    line(ctx, [60, 40, 30], 24, 36, 26, 43, 2);
  } else if (kind === 'spider') {
    [canvas, ctx] = makeCanvas(56, 40);
    for (let i = 0; i < 4; i++) {
      const y = 14 + i * 5;
      polyline(ctx, [40, 30, 40], [[22, y], [10 - i, y - 8], [2 + i, y + 12]], 2);
      polyline(ctx, [40, 30, 40], [[34, y], [46 + i, y - 8], [54 - i, y + 12]], 2);
    }
    ellipse(ctx, [60, 40, 60], 16, 4, 24, 22);
    ellipse(ctx, [80, 50, 80], 20, 20, 16, 14);
    polygon(ctx, [200, 40, 40], [[28, 8], [32, 14], [28, 20], [24, 14]]);
    drawEyes(ctx, [[24, 26], [32, 26], [27, 29], [30, 29]], 1, [255, 60, 60], [255, 60, 60]);
  } else if (kind === 'goblin') {
    [canvas, ctx] = makeCanvas(40, 48);
    fillRect(ctx, [110, 80, 50], 12, 22, 16, 16);
    fillRect(ctx, [60, 50, 40], 12, 38, 6, 10);
    fillRect(ctx, [60, 50, 40], 22, 38, 6, 10);
    circle(ctx, [100, 170, 70], 20, 14, 10);
    polygon(ctx, [100, 170, 70], [[10, 12], [0, 6], [11, 17]]);
    polygon(ctx, [100, 170, 70], [[30, 12], [40, 6], [29, 17]]);
    drawEyes(ctx, [[16, 13], [24, 13]], 2, [255, 230, 50], [0, 0, 0]);
    line(ctx, [255, 255, 255], 16, 19, 24, 19);
    line(ctx, [140, 120, 100], 32, 20, 38, 40, 3);
    fillRect(ctx, [100, 170, 70], 28, 24, 6, 4);
  } else if (['bandit', 'captain', 'acolyte', 'siren', 'knight'].includes(kind)) {
    [canvas, ctx] = makeCanvas(44, 56);
    const bodyMap: Record<string, RGB> = {
      bandit: col,
      captain: [150, 30, 40],
      acolyte: [70, 80, 140],
      siren: [60, 160, 160],
      knight: [70, 100, 110],
    };
    const skinMap: Record<string, RGB> = {
      siren: [170, 230, 210],
      knight: [80, 110, 120],
      acolyte: [190, 200, 220],
    };
    const body = bodyMap[kind];
    const skin = skinMap[kind] ?? [220, 170, 130];
    polygon(ctx, body, [[12, 20], [32, 20], [36, 48], [8, 48]]);
    fillRect(ctx, shade(body, 0.6), 8, 30, 28, 4);
    circle(ctx, skin, 22, 13, 8);
    if (kind === 'bandit') {
      fillRect(ctx, [40, 30, 30], 14, 8, 16, 4);
      fillRect(ctx, [60, 40, 40], 14, 14, 16, 4);
      line(ctx, [200, 200, 210], 36, 22, 42, 44, 2);
      drawEyes(ctx, [[19, 13], [25, 13]], 1);
    } else if (kind === 'captain') {
      polygon(ctx, [30, 20, 20], [[8, 8], [22, 0], [36, 8], [22, 6]]);
      fillRect(ctx, [230, 200, 60], 20, 2, 4, 3);
      circle(ctx, [20, 20, 20], 19, 13, 2);
      line(ctx, [20, 20, 20], 14, 10, 26, 14);
      polygon(ctx, [80, 50, 30], [[14, 18], [30, 18], [22, 26]]);
      line(ctx, [220, 220, 230], 38, 16, 42, 46, 3);
      fillRect(ctx, [230, 200, 60], 12, 20, 20, 2);
      drawEyes(ctx, [[25, 13]], 1);
    } else if (kind === 'acolyte') {
      polygon(ctx, shade(body, 0.7), [[12, 14], [22, 0], [32, 14]]);
      drawEyes(ctx, [[19, 13], [25, 13]], 1, [120, 220, 255], [120, 220, 255]);
      line(ctx, [180, 160, 120], 38, 8, 38, 50, 2);
      circle(ctx, [120, 220, 255], 38, 7, 3);
    } else if (kind === 'siren') {
      polyline(ctx, [40, 120, 140], [[14, 8], [8, 24], [10, 36]], 4);
      polyline(ctx, [40, 120, 140], [[30, 8], [36, 24], [34, 36]], 4);
      polygon(ctx, [40, 140, 120], [[8, 44], [36, 44], [44, 56], [22, 50], [0, 56]]);
      drawEyes(ctx, [[19, 13], [25, 13]], 1, [255, 255, 255], [200, 40, 80]);
    } else if (kind === 'knight') {
      fillRect(ctx, [60, 90, 100], 13, 4, 18, 16);
      line(ctx, [180, 255, 220], 16, 12, 28, 12, 2);
      fillRect(ctx, [90, 120, 130], 0, 22, 10, 22);
      line(ctx, [180, 200, 210], 38, 6, 38, 48, 3);
      for (const [px0, py0] of [[14, 36], [28, 26], [20, 44]]) circle(ctx, [40, 140, 100], px0, py0, 2);
    }
  } else if (kind === 'hawk') {
    [canvas, ctx] = makeCanvas(56, 36);
    polygon(ctx, [110, 90, 70], [[0, 8], [28, 18], [56, 8], [40, 24], [16, 24]]);
    ellipse(ctx, [150, 120, 90], 20, 12, 16, 20);
    circle(ctx, [230, 230, 230], 28, 10, 6);
    polygon(ctx, [240, 190, 40], [[26, 12], [30, 12], [28, 18]]);
    drawEyes(ctx, [[25, 9], [31, 9]], 1, [255, 200, 0], [0, 0, 0]);
    line(ctx, [255, 255, 120], 6, 30, 12, 26, 2);
  } else if (kind === 'serpent') {
    [canvas, ctx] = makeCanvas(56, 52);
    const pts: [number, number][] = [[4, 50], [14, 40], [8, 28], [20, 18], [30, 24], [38, 12]];
    polyline(ctx, [40, 130, 120], pts, 9);
    polyline(ctx, [120, 210, 180], pts, 3);
    ellipse(ctx, [40, 130, 120], 32, 2, 22, 14);
    polygon(ctx, [60, 180, 160], [[36, 4], [40, 0], [44, 4]]);
    drawEyes(ctx, [[46, 7]], 2, [255, 220, 0], [0, 0, 0]);
    line(ctx, [240, 80, 80], 54, 11, 56, 14);
  } else if (kind === 'skeleton') {
    [canvas, ctx] = makeCanvas(40, 56);
    circle(ctx, col, 20, 10, 8);
    fillRect(ctx, col, 14, 14, 12, 6);
    drawEyes(ctx, [[17, 10], [23, 10]], 2, [20, 20, 20], [255, 80, 60]);
    for (let y = 22; y < 36; y += 4) line(ctx, col, 12, y, 28, y, 2);
    line(ctx, col, 20, 20, 20, 40, 2);
    line(ctx, col, 16, 40, 12, 55, 3);
    line(ctx, col, 24, 40, 28, 55, 3);
    line(ctx, col, 12, 22, 4, 36, 2);
    line(ctx, col, 28, 22, 36, 34, 2);
    line(ctx, [180, 180, 190], 36, 20, 38, 48, 3);
    if (pal === 1) polygon(ctx, [150, 30, 40], [[10, 4], [20, 0], [30, 4]]);
  } else if (kind === 'bat') {
    [canvas, ctx] = makeCanvas(52, 30);
    polygon(ctx, col, [[0, 4], [12, 8], [20, 4], [26, 14], [32, 4], [40, 8], [52, 4], [44, 22], [34, 16], [26, 26], [18, 16], [8, 22]]);
    circle(ctx, dk, 26, 14, 6);
    polygon(ctx, dk, [[21, 10], [22, 3], [25, 9]]);
    polygon(ctx, dk, [[31, 10], [30, 3], [27, 9]]);
    drawEyes(ctx, [[24, 13], [28, 13]], 1, [255, 240, 60], [255, 240, 60]);
  } else if (kind === 'salamander') {
    [canvas, ctx] = makeCanvas(60, 32);
    ellipse(ctx, [210, 80, 40], 10, 10, 36, 14);
    polyline(ctx, [210, 80, 40], [[44, 18], [54, 12], [60, 20]], 5);
    ellipse(ctx, [220, 100, 50], 0, 8, 18, 12);
    for (const x of [14, 22, 34, 40]) line(ctx, [160, 50, 30], x, 22, x - 3, 30, 3);
    for (let x = 14; x < 44; x += 6) polygon(ctx, [250, 200, 60], [[x, 11], [x + 3, 4], [x + 6, 11]]);
    drawEyes(ctx, [[6, 12]], 2, [255, 255, 0], [0, 0, 0]);
  } else if (kind === 'golem') {
    [canvas, ctx] = makeCanvas(64, 64);
    const rock: RGB = [130, 120, 110];
    roundRect(ctx, rock, 16, 16, 32, 30, 6);
    roundRect(ctx, shade(rock, 0.8), 22, 2, 20, 16, 4);
    roundRect(ctx, rock, 2, 18, 14, 30, 5);
    roundRect(ctx, rock, 48, 18, 14, 30, 5);
    fillRect(ctx, shade(rock, 0.8), 18, 46, 12, 18);
    fillRect(ctx, shade(rock, 0.8), 34, 46, 12, 18);
    drawEyes(ctx, [[28, 10], [36, 10]], 2, [255, 170, 40], [255, 240, 120]);
    line(ctx, [90, 200, 220], 24, 26, 40, 36, 2);
    line(ctx, [90, 200, 220], 30, 22, 26, 40, 1);
  } else if (kind === 'wraith') {
    [canvas, ctx] = makeCanvas(48, 56);
    polygon(ctx, [170, 220, 250], [[24, 0], [44, 18], [40, 56], [32, 46], [24, 56], [16, 46], [8, 56], [4, 18]], 0.82);
    ellipse(ctx, [20, 30, 60], 14, 10, 20, 18);
    drawEyes(ctx, [[20, 18], [28, 18]], 2, [120, 255, 255], [220, 255, 255]);
    polyline(ctx, [220, 245, 255], [[6, 26], [0, 34], [6, 40]], 2);
    polyline(ctx, [220, 245, 255], [[42, 26], [48, 34], [42, 40]], 2);
  } else if (kind === 'yeti') {
    [canvas, ctx] = makeCanvas(60, 64);
    const fur: RGB = [236, 240, 250];
    ellipse(ctx, fur, 10, 14, 40, 40);
    circle(ctx, fur, 30, 12, 11);
    ellipse(ctx, fur, 0, 20, 16, 34);
    ellipse(ctx, fur, 44, 20, 16, 34);
    ellipse(ctx, [130, 160, 200], 22, 8, 16, 12);
    drawEyes(ctx, [[26, 12], [34, 12]], 2, [255, 255, 255], [200, 20, 40]);
    polygon(ctx, [255, 255, 255], [[26, 17], [28, 21], [30, 17]]);
    fillRect(ctx, [200, 210, 230], 16, 52, 10, 12);
    fillRect(ctx, [200, 210, 230], 34, 52, 10, 12);
  } else if (kind === 'eye') {
    [canvas, ctx] = makeCanvas(52, 52);
    for (let i = 0; i < 6; i++) {
      const a = (i * Math.PI * 2) / 6;
      line(ctx, [90, 40, 110], 26, 26, 26 + Math.trunc(Math.cos(a) * 26), 26 + Math.trunc(Math.sin(a) * 26), 3);
    }
    circle(ctx, [120, 60, 140], 26, 26, 18);
    circle(ctx, [240, 230, 220], 26, 26, 13);
    circle(ctx, [200, 30, 60], 26, 26, 8);
    circle(ctx, [10, 0, 10], 26, 26, 4);
    circle(ctx, [255, 255, 255], 23, 22, 2);
  } else if (kind === 'horror') {
    [canvas, ctx] = makeCanvas(72, 64);
    let idx = 0;
    for (let x = 6; x < 70; x += 12) {
      polyline(ctx, [60, 110, 100], [[x, 64], [x + (idx % 2 ? 6 : -6), 50], [x, 36]], 6);
      idx++;
    }
    ellipse(ctx, [60, 100, 110], 10, 4, 52, 40);
    ellipse(ctx, [90, 140, 140], 18, 8, 30, 14);
    drawEyes(ctx, [[24, 22], [36, 18], [48, 24]], 3, [250, 250, 140], [60, 0, 20]);
    arc(ctx, [20, 10, 20], 22, 26, 28, 12, 3.3, 6.1, 3);
  } else if (kind === 'thornmother') {
    [canvas, ctx] = makeCanvas(96, 96);
    for (let i = 0; i < 7; i++) {
      const a = Math.PI + (i * Math.PI) / 6;
      const ex = 48 + Math.trunc(Math.cos(a) * 46);
      const ey = 70 + Math.trunc(Math.sin(a) * 50);
      line(ctx, [60, 40, 50], 48, 70, ex, ey, 4);
      circle(ctx, [200, 40, 70], ex, ey, 3);
    }
    ellipse(ctx, [60, 120, 50], 16, 46, 64, 50);
    ellipse(ctx, [90, 160, 70], 26, 20, 44, 50);
    circle(ctx, [160, 200, 120], 48, 26, 14);
    for (let i = 0; i < 5; i++) {
      const a = Math.PI + (i * Math.PI) / 4;
      circle(ctx, [230, 90, 140], 48 + Math.trunc(Math.cos(a) * 16), 26 + Math.trunc(Math.sin(a) * 16), 6);
    }
    drawEyes(ctx, [[43, 26], [53, 26]], 3, [255, 240, 100], [120, 0, 0]);
    arc(ctx, [40, 20, 20], 40, 28, 16, 10, 3.4, 6.0, 2);
  } else if (kind === 'wyrm') {
    [canvas, ctx] = makeCanvas(112, 96);
    const body: RGB = [170, 50, 30];
    polygon(ctx, [120, 30, 20], [[40, 30], [10, 0], [30, 40]]);
    polygon(ctx, [120, 30, 20], [[70, 30], [110, 4], [80, 44]]);
    ellipse(ctx, body, 26, 36, 64, 50);
    ellipse(ctx, [240, 150, 60], 40, 50, 34, 30);
    polyline(ctx, body, [[40, 44], [24, 26], [20, 10]], 14);
    ellipse(ctx, body, 2, 2, 34, 22);
    polygon(ctx, [60, 20, 10], [[10, 4], [6, 0], [16, 4]]);
    polygon(ctx, [60, 20, 10], [[22, 3], [24, 0], [28, 4]]);
    drawEyes(ctx, [[14, 10]], 3, [255, 255, 120], [255, 120, 0]);
    polygon(ctx, [255, 200, 60], [[2, 16], [0, 22], [6, 20]]);
    for (const x of [34, 74]) fillRect(ctx, [120, 30, 20], x, 80, 10, 16);
    polyline(ctx, body, [[88, 70], [104, 80], [112, 70]], 8);
  } else if (kind === 'lich') {
    [canvas, ctx] = makeCanvas(80, 96);
    const robe: RGB = [60, 80, 140];
    polygon(ctx, robe, [[24, 24], [56, 24], [72, 96], [8, 96]]);
    polygon(ctx, shade(robe, 0.7), [[30, 24], [50, 24], [40, 96]]);
    circle(ctx, [220, 230, 240], 40, 18, 12);
    polygon(ctx, [120, 200, 255], [[26, 12], [30, 2], [34, 10], [40, 0], [46, 10], [50, 2], [54, 12]]);
    drawEyes(ctx, [[35, 18], [45, 18]], 3, [10, 20, 40], [120, 230, 255]);
    polyline(ctx, [200, 220, 240], [[20, 34], [6, 48], [10, 60]], 4);
    polyline(ctx, [200, 220, 240], [[60, 34], [72, 44], [74, 20]], 4);
    line(ctx, [170, 150, 120], 74, 20, 74, 96, 3);
    polygon(ctx, [160, 230, 255], [[74, 2], [80, 12], [74, 22], [68, 12]]);
  } else if (kind === 'king') {
    [canvas, ctx] = makeCanvas(128, 120);
    const robe: RGB = [30, 70, 90];
    for (let i = 0; i < 8; i++) {
      const x = 8 + i * 16;
      polyline(ctx, [40, 110, 110], [[x, 120], [x + 8, 100], [x - 4, 80]], 6);
    }
    polygon(ctx, robe, [[36, 40], [92, 40], [116, 116], [12, 116]]);
    polygon(ctx, [20, 50, 66], [[54, 40], [74, 40], [64, 116]]);
    circle(ctx, [130, 170, 170], 64, 30, 16);
    polygon(ctx, [230, 200, 70], [[44, 22], [46, 4], [54, 14], [64, 0], [74, 14], [82, 4], [84, 22]]);
    for (const x of [52, 64, 76]) circle(ctx, [80, 220, 255], x, 14, 2);
    drawEyes(ctx, [[57, 30], [71, 30]], 3, [230, 255, 255], [0, 200, 200]);
    arc(ctx, [10, 30, 40], 52, 34, 24, 10, 3.4, 6.0, 2);
    polyline(ctx, [130, 170, 170], [[36, 48], [14, 62], [8, 44]], 6);
    polyline(ctx, [130, 170, 170], [[92, 48], [114, 60], [120, 30]], 6);
    line(ctx, [230, 200, 70], 120, 30, 120, 116, 3);
    polygon(ctx, [230, 200, 70], [[112, 30], [120, 14], [128, 30]]);
    line(ctx, [230, 200, 70], 120, 10, 120, 30, 2);
  } else {
    [canvas, ctx] = makeCanvas(32, 32);
    circle(ctx, col, 16, 16, 14);
    drawEyes(ctx, [[12, 14], [20, 14]], 2);
  }

  addOutline(canvas);
  enemyCache.set(key, canvas);
  return canvas;
}

export function getEnemySprite(kind: string, pal = 0, boss = false, right = false): HTMLCanvasElement {
  const key = `sc:${kind}:${pal}:${boss ? 1 : 0}:${right ? 1 : 0}`;
  const hit = scaledEnemyCache.get(key);
  if (hit) return hit;

  const raw = drawEnemyRaw(kind, pal);
  const target = !boss ? 26 : kind === 'king' || kind === 'horror' ? 72 : 56;
  const k = target / Math.max(raw.height, raw.width * 0.8);
  const w = Math.max(1, Math.trunc(raw.width * k));
  const h = Math.max(1, Math.trunc(raw.height * k));
  const [c, ctx] = makeCanvas(w, h);
  if (right) {
    ctx.translate(w, 0);
    ctx.scale(-1, 1);
  }
  ctx.drawImage(raw, 0, 0, w, h);
  scaledEnemyCache.set(key, c);
  return c;
}

export function getEnemyDataUrl(kind: string, pal = 0): string {
  if (typeof document === 'undefined') return '';
  return drawEnemyRaw(kind, pal).toDataURL();
}

export function getSpriteDataUrl(name: string, dir: DirName = 'down'): string {
  if (typeof document === 'undefined') return '';
  return getSprite(name, dir, 0).toDataURL();
}

export function getWhiteFlash(img: HTMLCanvasElement): HTMLCanvasElement {
  const hit = flashCache.get(img);
  if (hit) return hit;
  const [c, ctx] = makeCanvas(img.width, img.height);
  ctx.drawImage(img, 0, 0);
  ctx.globalCompositeOperation = 'source-in';
  ctx.fillStyle = '#ffffff';
  ctx.fillRect(0, 0, img.width, img.height);
  flashCache.set(img, c);
  return c;
}
