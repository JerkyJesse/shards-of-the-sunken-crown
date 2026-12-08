/** Procedural Web Audio chiptune music, jingles, and sound effects (zero external assets). */

const NOTE_IDX: Record<string, number> = {
  C: 0, 'C#': 1, DB: 1, D: 2, 'D#': 3, EB: 3, E: 4, F: 5, 'F#': 6, GB: 6,
  G: 7, 'G#': 8, AB: 8, A: 9, 'A#': 10, BB: 10, B: 11,
};

function noteFreq(name: string): number {
  const up = name.toUpperCase();
  const octave = parseInt(up.slice(-1), 10);
  const idx = NOTE_IDX[up.slice(0, -1)];
  const midi = 12 * (octave + 1) + idx;
  return 440.0 * Math.pow(2, (midi - 69) / 12);
}

const CHORDS: Record<string, number[]> = {
  '': [0, 4, 7],
  m: [0, 3, 7],
  '7': [0, 4, 7, 10],
  m7: [0, 3, 7, 10],
  dim: [0, 3, 6],
  sus: [0, 5, 7],
  maj7: [0, 4, 7, 11],
};

function chordNotes(sym: string, octave: number): number[] {
  let root = sym[0].toUpperCase();
  let rest = sym.slice(1);
  if (rest[0] === '#' || rest[0] === 'b') {
    root += rest[0] === '#' ? '#' : 'B';
    rest = rest.slice(1);
  }
  const base = 12 * (octave + 1) + NOTE_IDX[root];
  return (CHORDS[rest] ?? CHORDS['']).map((iv) => 440.0 * Math.pow(2, (base + iv - 69) / 12));
}

interface TrackSpec {
  bpm: number;
  chords: string;
  melody: string;
  drums: boolean;
  arp: 'slow' | 'fast';
  bass?: 'drive';
}

interface JingleSpec {
  bpm: number;
  notes: string;
  chord: string;
}

const TRACKS: Record<string, TrackSpec> = {
  title: {
    bpm: 84,
    chords: 'Am F C G Am F G E',
    melody:
      'E5:3 D5:1 C5:2 B4:2 A4:4 C5:4 F5:3 E5:1 D5:2 C5:2 C5:6 -:2 ' +
      'G4:2 C5:2 E5:4 D5:4 B4:4 G4:4 A4:3 B4:1 C5:2 E5:2 F5:4 D5:4 ' +
      'E5:6 D5:1 C5:1 B4:4 G#4:4',
    drums: false,
    arp: 'slow',
  },
  town: {
    bpm: 112,
    chords: 'C Am F G C Am Dm7 G',
    melody:
      'E5:2 G5:2 E5:2 C5:2 D5:2 E5:2 C5:4 A4:2 C5:2 F5:2 E5:2 D5:4 B4:4 ' +
      'C5:2 E5:2 G5:2 C6:2 B5:2 A5:2 G5:4 F5:2 E5:2 D5:2 F5:2 E5:2 D5:2 C5:2 B4:2 ' +
      'C5:8 -:8',
    drums: true,
    arp: 'fast',
  },
  overworld: {
    bpm: 120,
    chords: 'D G A D Bm G A A',
    melody:
      'D5:3 E5:1 F#5:2 A5:2 G5:2 F#5:2 E5:4 E5:3 F#5:1 G5:2 E5:2 F#5:4 D5:4 ' +
      'B4:2 D5:2 F#5:4 E5:2 D5:2 B4:4 G4:2 B4:2 D5:2 G5:2 A5:4 C#5:4 ' +
      'A4:2 C#5:2 E5:2 A5:2 G5:4 E5:4',
    drums: true,
    arp: 'fast',
  },
  dungeon: {
    bpm: 92,
    chords: 'Em C Em B Am Em C B',
    melody:
      'E4:4 G4:2 B4:2 C5:6 B4:2 G4:4 F#4:2 E4:2 D#4:8 ' +
      'A4:4 C5:2 E5:2 B4:6 G4:2 C5:4 B4:2 A4:2 B4:8',
    drums: false,
    arp: 'slow',
  },
  cave: {
    bpm: 100,
    chords: 'Dm Bb Dm A Gm Dm Bb A',
    melody:
      'D5:2 -:2 A4:2 D5:2 F5:4 E5:4 D5:2 C5:2 Bb4:4 A4:8 ' +
      'G4:2 Bb4:2 D5:2 G5:2 F5:4 D5:4 Bb4:4 C5:4 C#5:8',
    drums: true,
    arp: 'slow',
  },
  ice: {
    bpm: 88,
    chords: 'F#m D A E F#m D E E',
    melody:
      'C#6:4 A5:2 F#5:2 A5:6 -:2 E5:4 F#5:2 A5:2 B5:8 ' +
      'C#6:2 B5:2 A5:2 F#5:2 A5:4 E5:4 G#5:8 B5:8',
    drums: false,
    arp: 'fast',
  },
  keep: {
    bpm: 96,
    chords: 'Cm Ab Fm G Cm Ab Bb G',
    melody:
      'C5:4 Eb5:2 G5:2 Ab5:6 G5:2 F5:4 Eb5:2 D5:2 B4:8 ' +
      'C5:2 D5:2 Eb5:2 G5:2 Ab5:4 C6:4 Bb5:4 G5:4 B4:8',
    drums: true,
    arp: 'slow',
  },
  battle: {
    bpm: 150,
    chords: 'Am Am F G Am Am F E',
    melody:
      'A4:1 A4:1 E5:2 A4:1 A4:1 F5:2 E5:2 D5:2 C5:2 B4:2 C5:3 D5:1 E5:4 D5:2 B4:2 ' +
      'A4:1 A4:1 E5:2 A4:1 A4:1 G5:2 F5:2 E5:2 D5:2 E5:2 F5:2 E5:2 D5:2 C5:2 B4:4 G#4:4',
    drums: true,
    arp: 'fast',
    bass: 'drive',
  },
  boss: {
    bpm: 160,
    chords: 'Dm Dm Bb C Dm Dm Bb A',
    melody:
      'D5:1 D5:1 F5:1 D5:1 A5:2 G5:2 F5:2 E5:2 D5:4 Bb4:2 C5:2 D5:2 F5:2 E5:2 C5:2 ' +
      'D5:1 D5:1 F5:1 D5:1 A5:2 Bb5:2 A5:2 G5:2 F5:4 D5:2 F5:2 E5:4 C#5:4',
    drums: true,
    arp: 'fast',
    bass: 'drive',
  },
  final: {
    bpm: 168,
    chords: 'Cm Cm Ab Bb Cm Fm G G',
    melody:
      'C5:1 C5:1 G5:2 C5:1 C5:1 Ab5:2 G5:2 F5:2 Eb5:2 D5:2 Eb5:2 F5:2 G5:4 ' +
      'Ab5:2 G5:2 F5:2 Eb5:2 F5:4 C5:4 D5:2 Eb5:2 F5:2 G5:2 B5:4 G5:4',
    drums: true,
    arp: 'fast',
    bass: 'drive',
  },
  ending: {
    bpm: 80,
    chords: 'F C Dm Bb F C Bb C',
    melody:
      'A5:3 G5:1 F5:2 C5:2 E5:4 G5:4 F5:3 E5:1 D5:2 A4:2 Bb4:4 D5:4 ' +
      'C5:2 F5:2 A5:2 C6:2 G5:4 E5:4 D5:2 F5:2 Bb5:2 A5:2 G5:8',
    drums: false,
    arp: 'slow',
  },
};

const JINGLES: Record<string, JingleSpec> = {
  victory: { bpm: 150, notes: 'C5:1 C5:1 C5:1 C5:3 Ab4:3 Bb4:3 C5:2 Bb4:1 C5:8', chord: 'C' },
  gameover: { bpm: 70, notes: 'E4:4 D#4:4 D4:4 C#4:8', chord: 'Am' },
  fanfare: { bpm: 140, notes: 'G4:1 C5:1 E5:1 G5:3 E5:1 G5:6', chord: 'C' },
};

const SAMPLE_RATE = 22050;

class Synth {
  rate = SAMPLE_RATE;

  blank(seconds: number): Float32Array {
    return new Float32Array(Math.max(1, Math.trunc(this.rate * seconds)));
  }

  addTone(
    buf: Float32Array,
    start: number,
    dur: number,
    freq: number,
    vol: number,
    wave: 'square' | 'tri' | 'saw' | 'sine' = 'square',
    duty = 0.5,
    attack = 0.005,
    release = 0.06,
    vibrato = 0.0,
    slide = 0.0,
  ): void {
    const s0 = Math.trunc(start * this.rate);
    if (s0 >= buf.length) return;
    const n = Math.trunc(dur * this.rate);
    const m = Math.min(n, buf.length - s0);
    if (m <= 0) return;
    const rate = this.rate;
    const inv = 1.0 / rate;
    const a = Math.max(1, Math.trunc(attack * rate));
    const r = Math.max(1, Math.trunc(Math.min(release, dur * 0.8) * rate));
    let phase = 0;
    for (let i = 0; i < m; i++) {
      let f = freq + slide * (i * inv);
      if (vibrato) f *= 1 + vibrato * Math.sin(i * inv * 34.0);
      phase += f * inv;
      const p = phase - Math.floor(phase);
      let v: number;
      if (wave === 'square') v = p < duty ? 1.0 : -1.0;
      else if (wave === 'tri') v = p < 0.5 ? 4 * p - 1 : 3 - 4 * p;
      else if (wave === 'saw') v = 2 * p - 1;
      else v = Math.sin(6.283185 * p);
      let env = 1.0;
      if (i < a) env = i / a;
      else if (i > n - r) env = (n - i) / r;
      buf[s0 + i] += v * vol * env;
    }
  }

  addNoise(buf: Float32Array, start: number, dur: number, vol: number, decay = 30.0, lowpass = 0.0): void {
    const s0 = Math.trunc(start * this.rate);
    if (s0 >= buf.length) return;
    const n = Math.trunc(dur * this.rate);
    const m = Math.min(n, buf.length - s0);
    if (m <= 0) return;
    let last = 0;
    const inv = 1.0 / this.rate;
    for (let i = 0; i < m; i++) {
      let v = Math.random() * 2 - 1;
      if (lowpass) {
        last = last + (v - last) * (1 - lowpass);
        v = last;
      }
      buf[s0 + i] += v * vol * Math.exp(-decay * i * inv);
    }
  }
}

function parseNotes(s: string): [string | null, number][] {
  return s
    .trim()
    .split(/\s+/)
    .map((tok) => {
      const [n, d] = tok.split(':');
      return [n === '-' ? null : n, parseInt(d, 10)];
    });
}

function renderTrack(synth: Synth, spec: TrackSpec): Float32Array {
  const beat = 60.0 / spec.bpm;
  const eighth = beat / 2;
  const chords = spec.chords.split(/\s+/);
  const bar = beat * 4;
  const total = bar * chords.length;
  const buf = synth.blank(total);
  let t = 0;
  for (const [name, d] of parseNotes(spec.melody)) {
    if (t >= total) break;
    if (name) {
      const f = noteFreq(name);
      synth.addTone(buf, t, d * eighth * 0.95, f, 0.16, 'square', 0.5, 0.005, Math.min(0.12, d * eighth * 0.4), d >= 4 ? 0.004 : 0);
      synth.addTone(buf, t + eighth * 0.75, d * eighth * 0.8, f, 0.04, 'square', 0.25);
    }
    t += d * eighth;
  }
  chords.forEach((sym, bi) => {
    const b0 = bi * bar;
    const notes = chordNotes(sym, 3);
    const root = chordNotes(sym, 2)[0];
    if (spec.bass === 'drive') {
      for (let k = 0; k < 8; k++) {
        synth.addTone(buf, b0 + k * eighth, eighth * 0.9, k % 2 === 0 ? root : root * 2, 0.22, 'tri');
      }
    } else {
      for (let k = 0; k < 4; k++) {
        synth.addTone(buf, b0 + k * beat, beat * 0.9, k % 2 === 0 ? root : root * 1.4983, 0.24, 'tri');
      }
    }
    if (spec.arp === 'fast') {
      const step = eighth / 2;
      const seq = notes.length > 2 ? [...notes, ...notes.slice(1, -1).reverse()] : notes;
      for (let k = 0; k < 16; k++) {
        synth.addTone(buf, b0 + k * step, step * 0.8, seq[k % seq.length] * 2, 0.045, 'square', 0.125, 0.005, 0.02);
      }
    } else {
      for (let k = 0; k < 8; k++) {
        synth.addTone(buf, b0 + k * eighth, eighth * 1.6, notes[k % notes.length] * 2, 0.05, 'tri', 0.5, 0.005, 0.15);
      }
    }
    if (spec.drums) {
      for (let k = 0; k < 8; k++) {
        const tt = b0 + k * eighth;
        if (k === 0 || k === 4) synth.addTone(buf, tt, 0.12, 110, 0.32, 'sine', 0.5, 0.005, 0.08, 0, -500);
        if (k === 2 || k === 6) synth.addNoise(buf, tt, 0.12, 0.15, 25, 0.3);
        synth.addNoise(buf, tt, 0.03, 0.05, 120);
      }
    }
  });
  return buf;
}

function renderJingle(synth: Synth, spec: JingleSpec): Float32Array {
  const beat = 60.0 / spec.bpm;
  const eighth = beat / 2;
  const notes = parseNotes(spec.notes);
  const total = notes.reduce((s, [, d]) => s + d, 0) * eighth + 0.6;
  const buf = synth.blank(total);
  let t = 0;
  for (const [name, d] of notes) {
    if (name) {
      const f = noteFreq(name);
      synth.addTone(buf, t, d * eighth * 0.95, f, 0.2, 'square', 0.5, 0.005, 0.08);
      synth.addTone(buf, t, d * eighth * 0.95, f / 2, 0.15, 'tri');
    }
    t += d * eighth;
  }
  for (const f of chordNotes(spec.chord, 4)) {
    synth.addTone(buf, t > eighth * 8 ? t - eighth * 8 : 0, eighth * 8, f, 0.05, 'tri', 0.5, 0.005, 0.4);
  }
  return buf;
}

function renderSfx(synth: Synth, name: string): Float32Array {
  let buf = synth.blank(0.6);
  if (name === 'cursor') {
    buf = synth.blank(0.05);
    synth.addTone(buf, 0, 0.04, 1320, 0.15, 'square', 0.25, 0.003, 0.01);
  } else if (name === 'confirm') {
    buf = synth.blank(0.12);
    synth.addTone(buf, 0, 0.05, 880, 0.18, 'square', 0.25);
    synth.addTone(buf, 0.05, 0.06, 1320, 0.18, 'square', 0.25);
  } else if (name === 'cancel') {
    buf = synth.blank(0.12);
    synth.addTone(buf, 0, 0.05, 660, 0.18, 'square', 0.25);
    synth.addTone(buf, 0.05, 0.06, 440, 0.18, 'square', 0.25);
  } else if (name === 'buzz') {
    buf = synth.blank(0.15);
    synth.addTone(buf, 0, 0.14, 120, 0.25, 'saw');
  } else if (name === 'hit') {
    buf = synth.blank(0.2);
    synth.addNoise(buf, 0, 0.18, 0.45, 22);
    synth.addTone(buf, 0, 0.1, 180, 0.3, 'square', 0.5, 0.005, 0.06, 0, -900);
  } else if (name === 'crit') {
    buf = synth.blank(0.35);
    synth.addNoise(buf, 0, 0.3, 0.5, 12);
    synth.addTone(buf, 0, 0.2, 400, 0.3, 'saw', 0.5, 0.005, 0.06, 0, -1500);
  } else if (name === 'magic') {
    buf = synth.blank(0.45);
    for (let i = 0; i < 6; i++) synth.addTone(buf, i * 0.05, 0.12, 600 + i * 180, 0.12, 'sine', 0.5, 0.005, 0.05);
    synth.addNoise(buf, 0, 0.4, 0.08, 6, 0.6);
  } else if (name === 'fire') {
    buf = synth.blank(0.5);
    synth.addNoise(buf, 0, 0.5, 0.45, 5, 0.7);
  } else if (name === 'ice') {
    buf = synth.blank(0.45);
    for (let i = 0; i < 8; i++) synth.addTone(buf, i * 0.04, 0.08, 1800 + (i % 3) * 400, 0.1, 'square', 0.2, 0.003, 0.03);
  } else if (name === 'bolt') {
    buf = synth.blank(0.45);
    synth.addNoise(buf, 0, 0.4, 0.5, 9);
    synth.addTone(buf, 0, 0.3, 90, 0.25, 'saw', 0.5, 0.005, 0.06, 0, 200);
  } else if (name === 'heal') {
    buf = synth.blank(0.6);
    [523, 659, 784, 1046].forEach((f, i) => synth.addTone(buf, i * 0.08, 0.3, f, 0.12, 'sine', 0.5, 0.005, 0.2));
  } else if (name === 'levelup') {
    buf = synth.blank(0.9);
    [523, 659, 784, 1046, 784, 1046].forEach((f, i) => synth.addTone(buf, i * 0.09, i < 5 ? 0.14 : 0.4, f, 0.16, 'square', 0.25));
  } else if (name === 'chest') {
    buf = synth.blank(0.6);
    [392, 523, 659, 784].forEach((f, i) => synth.addTone(buf, i * 0.07, 0.2, f, 0.15, 'square', 0.5));
  } else if (name === 'door') {
    buf = synth.blank(0.25);
    synth.addNoise(buf, 0, 0.22, 0.25, 12, 0.85);
    synth.addTone(buf, 0, 0.2, 140, 0.15, 'tri', 0.5, 0.005, 0.06, 0, -200);
  } else if (name === 'encounter') {
    buf = synth.blank(0.6);
    for (let i = 0; i < 10; i++) synth.addTone(buf, i * 0.04, 0.06, 1200 - i * 80, 0.14, 'square', 0.5);
    synth.addNoise(buf, 0.3, 0.3, 0.2, 8);
  } else if (name === 'run') {
    buf = synth.blank(0.4);
    for (let i = 0; i < 5; i++) synth.addTone(buf, i * 0.06, 0.05, 500 + i * 120, 0.12, 'square', 0.25);
  } else if (name === 'die') {
    buf = synth.blank(0.6);
    synth.addTone(buf, 0, 0.5, 400, 0.22, 'square', 0.5, 0.005, 0.06, 0, -700);
    synth.addNoise(buf, 0, 0.5, 0.15, 6);
  } else if (name === 'buy') {
    buf = synth.blank(0.25);
    synth.addTone(buf, 0, 0.06, 1568, 0.15, 'square', 0.25);
    synth.addTone(buf, 0.06, 0.15, 2093, 0.15, 'square', 0.25);
  } else if (name === 'save') {
    buf = synth.blank(0.7);
    [659, 784, 988, 1318].forEach((f, i) => synth.addTone(buf, i * 0.1, 0.3, f, 0.12, 'tri', 0.5, 0.005, 0.2));
  } else if (name === 'miss') {
    buf = synth.blank(0.2);
    synth.addTone(buf, 0, 0.15, 900, 0.1, 'sine', 0.5, 0.005, 0.06, 0, -2500);
  } else if (name === 'step') {
    buf = synth.blank(0.05);
    synth.addNoise(buf, 0, 0.04, 0.06, 80, 0.8);
  } else if (name === 'quake') {
    buf = synth.blank(1.2);
    synth.addNoise(buf, 0, 1.2, 0.5, 2, 0.92);
  }
  return buf;
}

export class AudioEngine {
  private ctx: AudioContext | null = null;
  private musicGain: GainNode | null = null;
  private sfxGain: GainNode | null = null;
  private synth = new Synth();
  private sfxBuffers = new Map<string, AudioBuffer>();
  private musicBuffers = new Map<string, AudioBuffer>();
  private musicSource: AudioBufferSourceNode | null = null;
  private currentTrack: string | null = null;
  private wantedTrack: { name: string; loop: boolean } | null = null;

  musicVol = 0.55;
  sfxVol = 0.7;
  muted = false;

  private ensureContext(): AudioContext | null {
    if (typeof window === 'undefined') return null;
    if (!this.ctx) {
      const AC = window.AudioContext || (window as unknown as { webkitAudioContext?: typeof AudioContext }).webkitAudioContext;
      if (!AC) return null;
      this.ctx = new AC();
      this.musicGain = this.ctx.createGain();
      this.sfxGain = this.ctx.createGain();
      this.musicGain.connect(this.ctx.destination);
      this.sfxGain.connect(this.ctx.destination);
      this.applyGains();
    }
    return this.ctx;
  }

  private applyGains(): void {
    const now = this.ctx?.currentTime ?? 0;
    if (this.musicGain) this.musicGain.gain.setValueAtTime(this.muted ? 0 : this.musicVol * 0.5, now);
    if (this.sfxGain) this.sfxGain.gain.setValueAtTime(this.muted ? 0 : this.sfxVol * 0.65, now);
  }

  unlock(): void {
    const ctx = this.ensureContext();
    if (!ctx) return;
    if (ctx.state === 'suspended') {
      ctx.resume().then(() => {
        if (this.wantedTrack) {
          const { name, loop } = this.wantedTrack;
          this.wantedTrack = null;
          this.startTrack(name, loop);
        }
      }).catch(() => {});
    } else if (this.wantedTrack) {
      const { name, loop } = this.wantedTrack;
      this.wantedTrack = null;
      this.startTrack(name, loop);
    }
  }

  private toAudioBuffer(ctx: AudioContext, pcm: Float32Array): AudioBuffer {
    const ab = ctx.createBuffer(1, pcm.length, SAMPLE_RATE);
    const ch = ab.getChannelData(0);
    for (let i = 0; i < pcm.length; i++) {
      ch[i] = Math.max(-1, Math.min(1, pcm[i]));
    }
    return ab;
  }

  private getMusicBuffer(ctx: AudioContext, name: string): AudioBuffer | null {
    const hit = this.musicBuffers.get(name);
    if (hit) return hit;
    let pcm: Float32Array;
    if (name in TRACKS) pcm = renderTrack(this.synth, TRACKS[name]);
    else if (name in JINGLES) pcm = renderJingle(this.synth, JINGLES[name]);
    else return null;
    const ab = this.toAudioBuffer(ctx, pcm);
    this.musicBuffers.set(name, ab);
    return ab;
  }

  private getSfxBuffer(ctx: AudioContext, name: string): AudioBuffer {
    const hit = this.sfxBuffers.get(name);
    if (hit) return hit;
    const ab = this.toAudioBuffer(ctx, renderSfx(this.synth, name));
    this.sfxBuffers.set(name, ab);
    return ab;
  }

  private startTrack(name: string, loop: boolean): void {
    const ctx = this.ctx;
    if (!ctx || !this.musicGain || ctx.state === 'suspended') {
      this.wantedTrack = { name, loop };
      return;
    }
    this.stopMusicSource();
    const buf = this.getMusicBuffer(ctx, name);
    if (!buf) return;
    const src = ctx.createBufferSource();
    src.buffer = buf;
    src.loop = loop;
    src.connect(this.musicGain);
    src.start(0);
    this.musicSource = src;
  }

  private stopMusicSource(): void {
    if (this.musicSource) {
      try {
        this.musicSource.stop();
        this.musicSource.disconnect();
      } catch {
        // already stopped
      }
      this.musicSource = null;
    }
  }

  music(name: string, loop = true): void {
    if (name === this.currentTrack && this.musicSource) return;
    this.currentTrack = name;
    this.startTrack(name, loop);
  }

  jingle(name: string): void {
    this.currentTrack = name;
    this.startTrack(name, false);
  }

  stopMusic(): void {
    this.currentTrack = null;
    this.wantedTrack = null;
    this.stopMusicSource();
  }

  sfx(name: string): void {
    if (this.muted) return;
    const ctx = this.ctx;
    if (!ctx || !this.sfxGain || ctx.state === 'suspended') return;
    const buf = this.getSfxBuffer(ctx, name);
    const src = ctx.createBufferSource();
    src.buffer = buf;
    src.connect(this.sfxGain);
    src.start(0);
  }

  setMusicVolume(v: number): void {
    this.musicVol = Math.max(0, Math.min(1, v));
    this.applyGains();
  }

  setSfxVolume(v: number): void {
    this.sfxVol = Math.max(0, Math.min(1, v));
    this.applyGains();
  }

  setMuted(m: boolean): void {
    this.muted = m;
    this.applyGains();
  }

  toggleMute(): boolean {
    this.setMuted(!this.muted);
    return this.muted;
  }
}
