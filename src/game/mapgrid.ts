/** Map grid builder and deterministic PRNG used by world definitions. */

export const SOLID = new Set("TPY~w#HORrBb%MNLXfkSWQqtdKi AoZz&G3D".split(''));

export const LEGEND: Record<string, string> = {
  '.': 'grass',
  ',': 'flowers',
  '"': 'tallgrass',
  T: 'tree',
  P: 'pine',
  Y: 'snowpine',
  '~': 'water',
  w: 'deepwater',
  s: 'sand',
  '+': 'path',
  _: 'stone',
  '=': 'wood',
  '#': 'wall',
  H: 'housewall',
  O: 'window',
  R: 'roof',
  r: 'roofedge',
  B: 'roof2',
  b: 'roof2edge',
  D: 'door',
  C: 'cavedoor',
  '-': 'bridge',
  '|': 'vbridge',
  '%': 'rock',
  M: 'mountain',
  N: 'snowmountain',
  L: 'lava',
  I: 'ice',
  '*': 'snow',
  c: 'cave',
  a: 'ashfloor',
  X: 'cavewall',
  v: 'stairs',
  '^': 'stairsup',
  f: 'fence',
  k: 'counter',
  S: 'sign',
  W: 'well',
  Q: 'crystal',
  q: 'icecrystal',
  t: 'torch',
  d: 'bed',
  K: 'keepwall',
  u: 'keepfloor',
  i: 'pillar',
  ' ': 'void',
  A: 'altar',
  o: 'coral',
  Z: 'darkwall',
  z: 'icewallt',
  '&': 'rubble',
  G: 'deadtree',
  J: 'town',
  '1': 'ruins',
  '2': 'keepicon',
  '3': 'camp',
  '4': 'forestgate',
};

export class SeededRng {
  private s: number;
  constructor(seed: number) {
    this.s = (seed >>> 0) || 1;
  }
  next(): number {
    let t = (this.s += 0x6d2b79f5);
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  }
  randrange(min: number, max?: number): number {
    if (max === undefined) return Math.floor(this.next() * min);
    return min + Math.floor(this.next() * (max - min));
  }
  choice<T>(arr: readonly T[]): T {
    return arr[Math.floor(this.next() * arr.length)];
  }
}

export class Grid {
  w: number;
  h: number;
  cells: string[][];

  constructor(w: number, h: number, fill = '.') {
    this.w = w;
    this.h = h;
    this.cells = Array.from({ length: h }, () => Array(w).fill(fill));
  }

  inb(x: number, y: number): boolean {
    return x >= 0 && x < this.w && y >= 0 && y < this.h;
  }

  get(x: number, y: number): string | null {
    return this.inb(x, y) ? this.cells[y][x] : null;
  }

  put(x: number, y: number, ch: string): void {
    if (this.inb(x, y)) this.cells[y][x] = ch;
  }

  rect(x: number, y: number, w: number, h: number, ch: string): void {
    for (let yy = y; yy < y + h; yy++) {
      for (let xx = x; xx < x + w; xx++) {
        this.put(xx, yy, ch);
      }
    }
  }

  frame(ch: string, t = 1): void {
    for (let y = 0; y < this.h; y++) {
      for (let x = 0; x < this.w; x++) {
        if (x < t || y < t || x >= this.w - t || y >= this.h - t) {
          this.cells[y][x] = ch;
        }
      }
    }
  }

  line(x1: number, y1: number, x2: number, y2: number, ch: string, width = 1): void {
    const sx = x2 >= x1 ? 1 : -1;
    for (let x = x1; sx > 0 ? x <= x2 : x >= x2; x += sx) {
      for (let k = 0; k < width; k++) this.put(x, y1 + k, ch);
    }
    const sy = y2 >= y1 ? 1 : -1;
    for (let y = y1; sy > 0 ? y <= y2 : y >= y2; y += sy) {
      for (let k = 0; k < width; k++) this.put(x2 + k, y, ch);
    }
  }

  path(pts: [number, number][], ch: string, width = 1): void {
    for (let i = 0; i < pts.length - 1; i++) {
      this.line(pts[i][0], pts[i][1], pts[i + 1][0], pts[i + 1][1], ch, width);
    }
  }

  ellipse(cx: number, cy: number, rx: number, ry: number, ch: string, seed?: number, rough = 0, only?: string): void {
    const r = new SeededRng(seed ?? 0);
    for (let y = cy - ry - 2; y < cy + ry + 3; y++) {
      for (let x = cx - rx - 2; x < cx + rx + 3; x++) {
        if (!this.inb(x, y)) continue;
        const d = Math.pow((x - cx) / Math.max(0.5, rx), 2) + Math.pow((y - cy) / Math.max(0.5, ry), 2);
        let lim = 1.0;
        if (rough) {
          const ang = Math.atan2(y - cy, x - cx);
          lim +=
            rough *
            (Math.sin(ang * 3 + (seed ?? 0)) * 0.5 +
              Math.sin(ang * 7 + 1.3 * (seed ?? 0)) * 0.3 +
              (r.next() - 0.5) * 0.4);
        }
        if (d <= lim && (only === undefined || only.includes(this.cells[y][x]))) {
          this.cells[y][x] = ch;
        }
      }
    }
  }

  scatter(ch: string, n: number, seed: number, x = 0, y = 0, w?: number, h?: number, only = '.'): void {
    const r = new SeededRng(seed);
    const ww = w ?? this.w;
    const hh = h ?? this.h;
    for (let i = 0; i < n; i++) {
      const xx = r.randrange(x, x + ww);
      const yy = r.randrange(y, y + hh);
      const cur = this.get(xx, yy);
      if (cur !== null && only.includes(cur)) this.put(xx, yy, ch);
    }
  }

  house(x: number, y: number, w = 5, roof = 'R', windows = true): [number, number] {
    const edge = roof === 'R' ? 'r' : 'b';
    this.rect(x, y, w, 1, roof);
    this.rect(x, y + 1, w, 1, roof);
    this.rect(x, y + 2, w, 1, edge);
    for (let i = 0; i < w; i++) {
      this.put(x + i, y + 3, windows && i % 2 === 1 ? 'O' : 'H');
      this.put(x + i, y + 4, 'H');
    }
    const dx = x + Math.floor(w / 2);
    const dy = y + 4;
    this.put(dx, dy, 'D');
    return [dx, dy];
  }

  rows(): string[] {
    return this.cells.map((r) => r.join(''));
  }
}
