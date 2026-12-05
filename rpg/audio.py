"""Procedural chiptune music and sound effects (stdlib synthesis, no asset files)."""
import array
import math
import random
import threading
from operator import add

import pygame

NOTE_IDX = {"C": 0, "C#": 1, "DB": 1, "D": 2, "D#": 3, "EB": 3, "E": 4, "F": 5, "F#": 6, "GB": 6,
            "G": 7, "G#": 8, "AB": 8, "A": 9, "A#": 10, "BB": 10, "B": 11}


def note_freq(name):
    name = name.upper()
    octave = int(name[-1])
    idx = NOTE_IDX[name[:-1]]
    midi = 12 * (octave + 1) + idx
    return 440.0 * 2 ** ((midi - 69) / 12)


CHORDS = {"": (0, 4, 7), "m": (0, 3, 7), "7": (0, 4, 7, 10), "m7": (0, 3, 7, 10), "dim": (0, 3, 6),
          "sus": (0, 5, 7), "maj7": (0, 4, 7, 11)}


def chord_notes(sym, octave):
    root = sym[0].upper()
    rest = sym[1:]
    if rest[:1] in ("#", "b"):
        root += "#" if rest[0] == "#" else "B"
        rest = rest[1:]
    base = 12 * (octave + 1) + NOTE_IDX[root]
    return [440.0 * 2 ** ((base + iv - 69) / 12) for iv in CHORDS[rest]]


# Each track: bpm, chords (one per bar), melody "NOTE:eighths" tokens ("-" = rest), style flags.
TRACKS = {
    "title": {"bpm": 84, "chords": "Am F C G Am F G E",
              "melody": "E5:3 D5:1 C5:2 B4:2 A4:4 C5:4 F5:3 E5:1 D5:2 C5:2 C5:6 -:2 "
                        "G4:2 C5:2 E5:4 D5:4 B4:4 G4:4 A4:3 B4:1 C5:2 E5:2 F5:4 D5:4 "
                        "E5:6 D5:1 C5:1 B4:4 G#4:4",
              "drums": False, "arp": "slow"},
    "town": {"bpm": 112, "chords": "C Am F G C Am Dm7 G",
             "melody": "E5:2 G5:2 E5:2 C5:2 D5:2 E5:2 C5:4 A4:2 C5:2 F5:2 E5:2 D5:4 B4:4 "
                       "C5:2 E5:2 G5:2 C6:2 B5:2 A5:2 G5:4 F5:2 E5:2 D5:2 F5:2 E5:2 D5:2 C5:2 B4:2 "
                       "C5:8 -:8",
             "drums": True, "arp": "fast"},
    "overworld": {"bpm": 120, "chords": "D G A D Bm G A A",
                  "melody": "D5:3 E5:1 F#5:2 A5:2 G5:2 F#5:2 E5:4 E5:3 F#5:1 G5:2 E5:2 F#5:4 D5:4 "
                            "B4:2 D5:2 F#5:4 E5:2 D5:2 B4:4 G4:2 B4:2 D5:2 G5:2 A5:4 C#5:4 "
                            "A4:2 C#5:2 E5:2 A5:2 G5:4 E5:4",
                  "drums": True, "arp": "fast"},
    "dungeon": {"bpm": 92, "chords": "Em C Em B Am Em C B",
                "melody": "E4:4 G4:2 B4:2 C5:6 B4:2 G4:4 F#4:2 E4:2 D#4:8 "
                          "A4:4 C5:2 E5:2 B4:6 G4:2 C5:4 B4:2 A4:2 B4:8",
                "drums": False, "arp": "slow"},
    "cave": {"bpm": 100, "chords": "Dm Bb Dm A Gm Dm Bb A",
             "melody": "D5:2 -:2 A4:2 D5:2 F5:4 E5:4 D5:2 C5:2 Bb4:4 A4:8 "
                       "G4:2 Bb4:2 D5:2 G5:2 F5:4 D5:4 Bb4:4 C5:4 C#5:8",
             "drums": True, "arp": "slow"},
    "ice": {"bpm": 88, "chords": "F#m D A E F#m D E E",
            "melody": "C#6:4 A5:2 F#5:2 A5:6 -:2 E5:4 F#5:2 A5:2 B5:8 "
                      "C#6:2 B5:2 A5:2 F#5:2 A5:4 E5:4 G#5:8 B5:8",
            "drums": False, "arp": "fast"},
    "keep": {"bpm": 96, "chords": "Cm Ab Fm G Cm Ab Bb G",
             "melody": "C5:4 Eb5:2 G5:2 Ab5:6 G5:2 F5:4 Eb5:2 D5:2 B4:8 "
                       "C5:2 D5:2 Eb5:2 G5:2 Ab5:4 C6:4 Bb5:4 G5:4 B4:8",
             "drums": True, "arp": "slow"},
    "battle": {"bpm": 150, "chords": "Am Am F G Am Am F E",
               "melody": "A4:1 A4:1 E5:2 A4:1 A4:1 F5:2 E5:2 D5:2 C5:2 B4:2 C5:3 D5:1 E5:4 D5:2 B4:2 "
                         "A4:1 A4:1 E5:2 A4:1 A4:1 G5:2 F5:2 E5:2 D5:2 E5:2 F5:2 E5:2 D5:2 C5:2 B4:4 G#4:4",
               "drums": True, "arp": "fast", "bass": "drive"},
    "boss": {"bpm": 160, "chords": "Dm Dm Bb C Dm Dm Bb A",
             "melody": "D5:1 D5:1 F5:1 D5:1 A5:2 G5:2 F5:2 E5:2 D5:4 Bb4:2 C5:2 D5:2 F5:2 E5:2 C5:2 "
                       "D5:1 D5:1 F5:1 D5:1 A5:2 Bb5:2 A5:2 G5:2 F5:4 D5:2 F5:2 E5:4 C#5:4",
             "drums": True, "arp": "fast", "bass": "drive"},
    "final": {"bpm": 168, "chords": "Cm Cm Ab Bb Cm Fm G G",
              "melody": "C5:1 C5:1 G5:2 C5:1 C5:1 Ab5:2 G5:2 F5:2 Eb5:2 D5:2 Eb5:2 F5:2 G5:4 "
                        "Ab5:2 G5:2 F5:2 Eb5:2 F5:4 C5:4 D5:2 Eb5:2 F5:2 G5:2 B5:4 G5:4",
              "drums": True, "arp": "fast", "bass": "drive"},
    "ending": {"bpm": 80, "chords": "F C Dm Bb F C Bb C",
               "melody": "A5:3 G5:1 F5:2 C5:2 E5:4 G5:4 F5:3 E5:1 D5:2 A4:2 Bb4:4 D5:4 "
                         "C5:2 F5:2 A5:2 C6:2 G5:4 E5:4 D5:2 F5:2 Bb5:2 A5:2 G5:8",
               "drums": False, "arp": "slow"},
}

JINGLES = {
    "victory": {"bpm": 150, "notes": "C5:1 C5:1 C5:1 C5:3 Ab4:3 Bb4:3 C5:2 Bb4:1 C5:8", "chord": "C"},
    "gameover": {"bpm": 70, "notes": "E4:4 D#4:4 D4:4 C#4:8", "chord": "Am"},
    "fanfare": {"bpm": 140, "notes": "G4:1 C5:1 E5:1 G5:3 E5:1 G5:6", "chord": "C"},
}


class Synth:
    def __init__(self, rate, channels):
        self.rate = rate
        self.channels = channels
        self.cache = {}

    def blank(self, seconds):
        return [0.0] * int(self.rate * seconds)

    def tone(self, n, freq, vol, wave, duty, attack, release, vibrato, slide):
        """Rendered samples for one note (cached: melodies repeat the same notes)."""
        key = (n, round(freq, 2), vol, wave, duty, attack, release, vibrato, slide)
        hit = self.cache.get(key)
        if hit is not None:
            return hit
        rate = self.rate
        dur = n / rate
        out = [0.0] * n
        phase = 0.0
        a = max(1, int(attack * rate))
        r = max(1, int(min(release, dur * 0.8) * rate))
        inv = 1.0 / rate
        for i in range(n):
            f = freq + slide * (i * inv)
            if vibrato:
                f *= 1 + vibrato * math.sin(i * inv * 34.0)
            phase += f * inv
            p = phase - int(phase)
            if wave == "square":
                v = 1.0 if p < duty else -1.0
            elif wave == "tri":
                v = 4 * p - 1 if p < 0.5 else 3 - 4 * p
            elif wave == "saw":
                v = 2 * p - 1
            else:
                v = math.sin(6.283185 * p)
            if i < a:
                env = i / a
            elif i > n - r:
                env = (n - i) / r
            else:
                env = 1.0
            out[i] = v * vol * env
        if len(self.cache) > 4000:
            self.cache.clear()
        self.cache[key] = out
        return out

    def add_tone(self, buf, start, dur, freq, vol, wave="square", duty=0.5, attack=0.005, release=0.06,
                 vibrato=0.0, slide=0.0):
        s0 = int(start * self.rate)
        if s0 >= len(buf):
            return
        data = self.tone(int(dur * self.rate), freq, vol, wave, duty, attack, release, vibrato, slide)
        m = min(len(data), len(buf) - s0)
        buf[s0:s0 + m] = map(add, buf[s0:s0 + m], data[:m] if m < len(data) else data)

    def add_noise(self, buf, start, dur, vol, decay=30.0, lowpass=0.0):
        n = int(dur * self.rate)
        s0 = int(start * self.rate)
        key = ("noise", n, vol, decay, lowpass)
        data = self.cache.get(key)
        if data is None:
            data = [0.0] * n
            last = 0.0
            rnd = random.random
            for i in range(n):
                v = rnd() * 2 - 1
                if lowpass:
                    last = last + (v - last) * (1 - lowpass)
                    v = last
                data[i] = v * vol * math.exp(-decay * i / self.rate)
            self.cache[key] = data
        m = min(n, len(buf) - s0)
        if m > 0:
            buf[s0:s0 + m] = map(add, buf[s0:s0 + m], data[:m])

    def to_sound(self, buf, volume=1.0):
        k = 32000 * volume
        mono = array.array("h", [int(k * (1.0 if v > 1.0 else (-1.0 if v < -1.0 else v))) for v in buf])
        if self.channels == 2:
            out = array.array("h", bytes(len(mono) * 4))
            out[0::2] = mono
            out[1::2] = mono
            mono = out
        return pygame.mixer.Sound(buffer=mono.tobytes())


def parse_notes(s):
    out = []
    for tok in s.split():
        n, d = tok.split(":")
        out.append((None if n == "-" else n, int(d)))
    return out


def render_track(synth, spec):
    beat = 60.0 / spec["bpm"]
    eighth = beat / 2
    chords = spec["chords"].split()
    bar = beat * 4
    total = bar * len(chords)
    buf = synth.blank(total + 0.01)
    t = 0.0
    for name, d in parse_notes(spec["melody"]):
        if t >= total:
            break
        if name:
            synth.add_tone(buf, t, d * eighth * 0.95, note_freq(name), 0.16, "square", 0.5,
                           release=min(0.12, d * eighth * 0.4), vibrato=0.004 if d >= 4 else 0.0)
            synth.add_tone(buf, t + eighth * 0.75, d * eighth * 0.8, note_freq(name), 0.04, "square", 0.25)
        t += d * eighth
    for bi, sym in enumerate(chords):
        b0 = bi * bar
        notes = chord_notes(sym, 3)
        root = chord_notes(sym, 2)[0]
        if spec.get("bass") == "drive":
            for k in range(8):
                f = root if k % 2 == 0 else root * 2
                synth.add_tone(buf, b0 + k * eighth, eighth * 0.9, f, 0.22, "tri")
        else:
            for k in range(4):
                f = root if k % 2 == 0 else root * 1.4983
                synth.add_tone(buf, b0 + k * beat, beat * 0.9, f, 0.24, "tri")
        if spec.get("arp") == "fast":
            step = eighth / 2
            seq = notes + notes[1:-1][::-1] if len(notes) > 2 else notes
            for k in range(16):
                synth.add_tone(buf, b0 + k * step, step * 0.8, seq[k % len(seq)] * 2, 0.045, "square", 0.125,
                               release=0.02)
        else:
            for k in range(8):
                synth.add_tone(buf, b0 + k * eighth, eighth * 1.6, notes[k % len(notes)] * 2, 0.05, "tri",
                               release=0.15)
        if spec.get("drums"):
            for k in range(8):
                tt = b0 + k * eighth
                if k in (0, 4):
                    synth.add_tone(buf, tt, 0.12, 110, 0.32, "sine", slide=-500, release=0.08)
                if k in (2, 6):
                    synth.add_noise(buf, tt, 0.12, 0.15, decay=25, lowpass=0.3)
                synth.add_noise(buf, tt, 0.03, 0.05, decay=120)
    return buf


def render_jingle(synth, spec):
    beat = 60.0 / spec["bpm"]
    eighth = beat / 2
    notes = parse_notes(spec["notes"])
    total = sum(d for _, d in notes) * eighth + 0.6
    buf = synth.blank(total)
    t = 0.0
    for name, d in notes:
        if name:
            f = note_freq(name)
            synth.add_tone(buf, t, d * eighth * 0.95, f, 0.2, "square", 0.5, release=0.08)
            synth.add_tone(buf, t, d * eighth * 0.95, f / 2, 0.15, "tri")
        t += d * eighth
    for f in chord_notes(spec["chord"], 4):
        synth.add_tone(buf, t - eighth * 8 if t > eighth * 8 else 0, eighth * 8, f, 0.05, "tri", release=0.4)
    return buf


def render_sfx(synth, name):
    buf = synth.blank(0.6)
    if name == "cursor":
        buf = synth.blank(0.05)
        synth.add_tone(buf, 0, 0.04, 1320, 0.15, "square", 0.25, release=0.01)
    elif name == "confirm":
        buf = synth.blank(0.12)
        synth.add_tone(buf, 0, 0.05, 880, 0.18, "square", 0.25)
        synth.add_tone(buf, 0.05, 0.06, 1320, 0.18, "square", 0.25)
    elif name == "cancel":
        buf = synth.blank(0.12)
        synth.add_tone(buf, 0, 0.05, 660, 0.18, "square", 0.25)
        synth.add_tone(buf, 0.05, 0.06, 440, 0.18, "square", 0.25)
    elif name == "buzz":
        buf = synth.blank(0.15)
        synth.add_tone(buf, 0, 0.14, 120, 0.25, "saw")
    elif name == "hit":
        buf = synth.blank(0.2)
        synth.add_noise(buf, 0, 0.18, 0.45, decay=22)
        synth.add_tone(buf, 0, 0.1, 180, 0.3, "square", slide=-900)
    elif name == "crit":
        buf = synth.blank(0.35)
        synth.add_noise(buf, 0, 0.3, 0.5, decay=12)
        synth.add_tone(buf, 0, 0.2, 400, 0.3, "saw", slide=-1500)
    elif name == "magic":
        buf = synth.blank(0.45)
        for i in range(6):
            synth.add_tone(buf, i * 0.05, 0.12, 600 + i * 180, 0.12, "sine", release=0.05)
        synth.add_noise(buf, 0, 0.4, 0.08, decay=6, lowpass=0.6)
    elif name == "fire":
        buf = synth.blank(0.5)
        synth.add_noise(buf, 0, 0.5, 0.45, decay=5, lowpass=0.7)
    elif name == "ice":
        buf = synth.blank(0.45)
        for i in range(8):
            synth.add_tone(buf, i * 0.04, 0.08, 1800 + (i % 3) * 400, 0.1, "square", 0.2, release=0.03)
    elif name == "bolt":
        buf = synth.blank(0.45)
        synth.add_noise(buf, 0, 0.4, 0.5, decay=9)
        synth.add_tone(buf, 0, 0.3, 90, 0.25, "saw", slide=200)
    elif name == "heal":
        buf = synth.blank(0.6)
        for i, f in enumerate((523, 659, 784, 1046)):
            synth.add_tone(buf, i * 0.08, 0.3, f, 0.12, "sine", release=0.2)
    elif name == "levelup":
        buf = synth.blank(0.9)
        for i, f in enumerate((523, 659, 784, 1046, 784, 1046)):
            synth.add_tone(buf, i * 0.09, 0.14 if i < 5 else 0.4, f, 0.16, "square", 0.25)
    elif name == "chest":
        buf = synth.blank(0.6)
        for i, f in enumerate((392, 523, 659, 784)):
            synth.add_tone(buf, i * 0.07, 0.2, f, 0.15, "square", 0.5)
    elif name == "door":
        buf = synth.blank(0.25)
        synth.add_noise(buf, 0, 0.22, 0.25, decay=12, lowpass=0.85)
        synth.add_tone(buf, 0, 0.2, 140, 0.15, "tri", slide=-200)
    elif name == "encounter":
        buf = synth.blank(0.6)
        for i in range(10):
            synth.add_tone(buf, i * 0.04, 0.06, 1200 - i * 80, 0.14, "square", 0.5)
        synth.add_noise(buf, 0.3, 0.3, 0.2, decay=8)
    elif name == "run":
        buf = synth.blank(0.4)
        for i in range(5):
            synth.add_tone(buf, i * 0.06, 0.05, 500 + i * 120, 0.12, "square", 0.25)
    elif name == "die":
        buf = synth.blank(0.6)
        synth.add_tone(buf, 0, 0.5, 400, 0.22, "square", 0.5, slide=-700)
        synth.add_noise(buf, 0, 0.5, 0.15, decay=6)
    elif name == "buy":
        buf = synth.blank(0.25)
        synth.add_tone(buf, 0, 0.06, 1568, 0.15, "square", 0.25)
        synth.add_tone(buf, 0.06, 0.15, 2093, 0.15, "square", 0.25)
    elif name == "save":
        buf = synth.blank(0.7)
        for i, f in enumerate((659, 784, 988, 1318)):
            synth.add_tone(buf, i * 0.1, 0.3, f, 0.12, "tri", release=0.2)
    elif name == "miss":
        buf = synth.blank(0.2)
        synth.add_tone(buf, 0, 0.15, 900, 0.1, "sine", slide=-2500)
    elif name == "step":
        buf = synth.blank(0.05)
        synth.add_noise(buf, 0, 0.04, 0.06, decay=80, lowpass=0.8)
    elif name == "quake":
        buf = synth.blank(1.2)
        synth.add_noise(buf, 0, 1.2, 0.5, decay=2, lowpass=0.92)
    return buf


class Audio:
    def __init__(self, enabled=True):
        self.enabled = False
        self.music_vol = 0.55
        self.sfx_vol = 0.7
        self.sounds = {}
        self.music_cache = {}
        self.current = None
        self.channel = None
        self.lock = threading.Lock()
        self.pending = {}
        self.closing = threading.Event()
        self.worker = None
        if not enabled:
            return
        try:
            if pygame.mixer.get_init():
                pygame.mixer.quit()
            pygame.mixer.init(22050, -16, 1, 512)
            freq, _size, channels = pygame.mixer.get_init()
            pygame.mixer.set_num_channels(16)
            self.channel = pygame.mixer.Channel(0)
            pygame.mixer.set_reserved(1)
            self.synth = Synth(freq, channels)
            self.enabled = True
        except (pygame.error, TypeError):
            self.enabled = False
            return
        for n in ("cursor", "confirm", "cancel", "buzz"):
            self._sfx(n)
        self.requests = []
        self.wake = threading.Event()
        self.wanted = None
        self.worker = threading.Thread(target=self._work, daemon=True)
        self.worker.start()

    PREWARM = ["title", "town", "overworld", "battle", "victory", "dungeon", "boss", "cave", "ice", "keep",
               "final", "ending", "gameover", "fanfare"]
    SFX = ("hit", "crit", "magic", "fire", "ice", "bolt", "heal", "levelup", "chest", "door",
           "encounter", "run", "die", "buy", "save", "miss", "step", "quake")

    def close(self, timeout=3.0):
        """Stop the render worker and wait for it (bounded) so the mixer can be torn down safely."""
        self.closing.set()
        w = self.worker
        if w is not None:
            self.wake.set()
            if w.is_alive() and w is not threading.current_thread():
                w.join(timeout)
        self.enabled = False

    def _work(self):
        todo = list(self.PREWARM)
        for n in self.SFX:
            if self.closing.is_set():
                return
            self._sfx(n)
        while not self.closing.is_set():
            with self.lock:
                name = self.requests.pop(0) if self.requests else None
            if name is None and todo:
                name = todo.pop(0)
            if name is not None:
                self._render_music(name)
                continue
            self.wake.wait(1.0)
            self.wake.clear()

    def ready(self, name):
        with self.lock:
            return name in self.pending

    def _render_music(self, name):
        with self.lock:
            if name in self.pending:
                return self.pending[name]
        if name in TRACKS:
            buf = render_track(self.synth, TRACKS[name])
        else:
            buf = render_jingle(self.synth, JINGLES[name])
        if self.closing.is_set():
            return None
        snd = self.synth.to_sound(buf)
        with self.lock:
            self.pending[name] = snd
        return snd

    def _sfx(self, name):
        snd = self.sounds.get(name)
        if snd is None:
            buf = render_sfx(self.synth, name)
            if self.closing.is_set():
                return None
            snd = self.synth.to_sound(buf)
            self.sounds[name] = snd
        return snd

    def sfx(self, name):
        if not self.enabled:
            return
        try:
            snd = self.sounds.get(name)
            if snd is None:
                return
            snd.set_volume(self.sfx_vol)
            snd.play()
        except pygame.error:
            pass

    def music(self, name, loop=True):
        if not self.enabled or name == self.current:
            return
        self.current = name
        self.channel.fadeout(250)
        self.wanted = (name, loop)
        if not self.ready(name):
            with self.lock:
                if name in self.requests:
                    self.requests.remove(name)
                self.requests.insert(0, name)
            self.wake.set()
        self.update()

    def update(self):
        """Start the wanted track once it has been synthesized (called every frame)."""
        if not self.enabled or not self.wanted:
            return
        name, loop = self.wanted
        if not self.ready(name):
            return
        self.wanted = None
        try:
            with self.lock:
                snd = self.pending[name]
            self.channel.stop()
            snd.set_volume(self.music_vol)
            self.channel.play(snd, loops=-1 if loop else 0, fade_ms=300)
        except pygame.error:
            pass

    def jingle(self, name):
        self.current = None
        self.music(name, loop=False)
        self.current = name

    def stop_music(self, fade=400):
        self.current = None
        self.wanted = None
        if self.enabled:
            self.channel.fadeout(fade)

    def set_music_volume(self, v):
        self.music_vol = max(0.0, min(1.0, v))
        if self.enabled:
            for snd in list(self.pending.values()):
                snd.set_volume(self.music_vol)
