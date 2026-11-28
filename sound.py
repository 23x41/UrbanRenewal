"""
Procedural audio for Urban Renewal.

Everything is synthesized with numpy at startup (in a background thread):
  * two looping noir-jazz music tracks ("calm" for Phases I-II and the title,
    "tense" for Phases III-IV)
  * ~25 sound effects

If numpy or an audio device is unavailable, Audio silently does nothing.
"""
import threading

import pygame

try:
    import numpy as np
except Exception:  # pragma: no cover
    np = None

SR = 44100
TAU = 2 * 3.141592653589793


def mtof(m):
    return 440.0 * 2 ** ((m - 69) / 12)


# --------------------------------------------------------------------------
# DSP helpers
# --------------------------------------------------------------------------
def _t(dur):
    return np.arange(max(1, int(SR * dur))) / SR


def _env(n, attack=0.005, decay=3.0):
    t = np.arange(n) / SR
    e = np.exp(-t * decay)
    a = min(n, int(SR * attack))
    if a > 1:
        e[:a] *= np.linspace(0, 1, a)
    return e


def _fade(sig, r=0.02):
    n = min(len(sig), int(SR * r))
    if n > 1:
        sig[-n:] *= np.linspace(1, 0, n)
    return sig


def band(x, lo=None, hi=None):
    """FFT band-pass with soft edges."""
    X = np.fft.rfft(x)
    f = np.fft.rfftfreq(len(x), 1 / SR)
    m = np.ones_like(f)
    if lo:
        m *= 1 / (1 + (lo / np.maximum(f, 1)) ** 4)
    if hi:
        m *= 1 / (1 + (f / hi) ** 4)
    return np.fft.irfft(X * m, len(x))


def sweep(f0, f1, dur, curve=4.0):
    t = _t(dur)
    f = f1 + (f0 - f1) * np.exp(-t * curve)
    return np.sin(TAU * np.cumsum(f) / SR)


def saw(f, t, harmonics=10):
    s = np.zeros_like(t)
    for k in range(1, harmonics + 1):
        if f * k > SR / 2.2:
            break
        s += np.sin(TAU * f * k * t) / k
    return s


def square(f, t, harmonics=7):
    s = np.zeros_like(t)
    for k in range(1, harmonics * 2, 2):
        s += np.sin(TAU * f * k * t) / k
    return s


# --------------------------------------------------------------------------
# Instruments
# --------------------------------------------------------------------------
def bass(m, dur):
    t = _t(dur)
    f = mtof(m)
    s = (np.sin(TAU * f * t) + 0.45 * np.sin(2 * TAU * f * t) * np.exp(-t * 6)
         + 0.2 * np.sin(3 * TAU * f * t) * np.exp(-t * 10))
    return _fade(s * _env(len(t), 0.004, 2.2), 0.03)


def epiano(m, dur, bright=1.0, decay=1.6):
    t = _t(dur)
    f = mtof(m)
    idx = bright * (1.8 * np.exp(-t * 4) + 0.3)
    s = np.sin(TAU * f * t + idx * np.sin(TAU * f * t))
    s += 0.2 * np.sin(TAU * f * 7 * t) * np.exp(-t * 30)
    return _fade(s * _env(len(t), 0.002, decay), 0.05)


def vibes(m, dur, decay=1.1):
    t = _t(dur)
    f = mtof(m)
    s = np.sin(TAU * f * t) + 0.15 * np.sin(TAU * f * 4 * t) * np.exp(-t * 8)
    s *= (1 + 0.35 * np.sin(TAU * 5.5 * t)) * _env(len(t), 0.003, decay)
    return _fade(s, 0.05)


def brass(m, dur, attack=0.05):
    t = _t(dur)
    f = mtof(m) * (1 + 0.004 * np.sin(TAU * 5 * t) * np.minimum(1, t * 3))
    s = band(saw(mtof(m), t, 12) * 0.6 + 0.4 * np.sin(TAU * np.cumsum(f) / SR), hi=2600)
    e = np.minimum(1, t / attack) * np.exp(-t * 0.6)
    return _fade(s * e, 0.12)


def pad(ms, dur):
    t = _t(dur)
    s = np.zeros_like(t)
    for m in ms:
        for det in (-0.12, 0.12):
            s += saw(mtof(m + det), t, 8)
    s = band(s, 60, 900)
    e = np.minimum(1, t / (dur * 0.3)) * np.minimum(1, (dur - t) / (dur * 0.3))
    return s * e / len(ms)


def kick(dur=0.45, f0=120, f1=42):
    return sweep(f0, f1, dur, 22) * _env(int(SR * dur), 0.001, 7)


def noise(rng, dur):
    return rng.standard_normal(max(1, int(SR * dur)))


def ride(rng, dur=0.6):
    t = _t(dur)
    x = band(noise(rng, dur), lo=5500) * 0.5
    metal = sum(np.sin(TAU * f * t) for f in (5230, 6740, 8150, 3310)) * 0.12
    return (x + metal) * _env(len(t), 0.001, 8)


def hat(rng, dur=0.08):
    return band(noise(rng, dur), lo=7000) * _env(int(SR * dur), 0.0005, 60)


def brush(rng, dur=0.28):
    t = _t(dur)
    return band(noise(rng, dur), 1500, 7000) * np.sin(np.pi * t / dur) ** 2 * 0.5


def rim(rng):
    t = _t(0.06)
    return (np.sin(TAU * 1700 * t) * 0.6 + band(noise(rng, 0.06), lo=2000) * 0.4) * _env(len(t), 0.0005, 70)


# --------------------------------------------------------------------------
# Mixing
# --------------------------------------------------------------------------
class Mix:
    def __init__(self, dur, wrap=True):
        self.N = max(1, int(SR * dur))
        self.L = np.zeros(self.N)
        self.R = np.zeros(self.N)
        self.wrap = wrap

    def add(self, sig, at, pan=0.0, gain=1.0):
        sig = sig * gain
        lg, rg = np.sqrt(0.5 * (1 - pan)), np.sqrt(0.5 * (1 + pan))
        i = int(at * SR) % self.N if self.wrap else int(at * SR)
        pos = 0
        while pos < len(sig) and i < self.N:
            j = min(self.N, i + len(sig) - pos)
            seg = sig[pos:pos + (j - i)]
            self.L[i:j] += seg * lg
            self.R[i:j] += seg * rg
            pos += j - i
            if not self.wrap:
                break
            i = 0

    def out(self, peak=0.85, drive=1.2):
        st = np.stack([self.L, self.R], 1)
        m = np.abs(st).max() + 1e-9
        st = np.tanh(st / m * drive)
        st *= peak / (np.abs(st).max() + 1e-9)
        return (st * 32767).astype(np.int16)


def mono_fx(sig, peak=0.8):
    m = Mix(len(sig) / SR + 0.01, wrap=False)
    m.add(sig, 0)
    return m.out(peak, 1.0)


# --------------------------------------------------------------------------
# Music
# --------------------------------------------------------------------------
# (root midi in octave 2, intervals)
MIN7 = (0, 3, 7, 10)
MAJ7 = (0, 4, 7, 11)
DOM7 = (0, 4, 7, 10)
MIN = (0, 3, 7, 14)
BLUES = [62, 65, 67, 68, 69, 72, 74, 77, 79, 80, 81]


def voicing(root, ivs):
    """Rootless-ish piano voicing in the middle register."""
    notes = []
    for iv in (ivs[1], ivs[3], ivs[2] + 7 if len(ivs) > 2 else 14, 14):
        n = root + 12 + iv
        while n < 53:
            n += 12
        while n > 68:
            n -= 12
        notes.append(n)
    return sorted(set(notes))


def render_calm(seed=11):
    rng = np.random.default_rng(seed)
    bpm = 84
    beat = 60 / bpm
    sw = beat * 2 / 3  # swung eighth offset
    prog = [(38, MIN7), (38, MIN7), (46, MAJ7), (46, MAJ7), (43, MIN7), (43, MIN7), (45, DOM7), (45, DOM7)] * 2
    bars = len(prog)
    mix = Mix(bars * 4 * beat)
    R = ride(rng)
    B = brush(rng)
    K = kick(0.4, 90, 40)
    for b, (root, ivs) in enumerate(prog):
        t0 = b * 4 * beat
        nroot = prog[(b + 1) % bars][0]
        # walking bass
        line = [root, root + rng.choice([ivs[1], ivs[2]]), root + rng.choice([7, 12, ivs[3]]),
                nroot + rng.choice([-1, 1, 2])]
        for i, n in enumerate(line):
            while n > 52:
                n -= 12
            mix.add(bass(n, beat * 1.1), t0 + i * beat, -0.1, 0.9)
        # piano comping (charleston and variations)
        pat = [[0, 1 + 2 / 3], [0.66, 2 + 2 / 3], [0, 2], [1 + 2 / 3, 3]][rng.integers(4)]
        for p in pat:
            for k, n in enumerate(voicing(root, ivs)):
                mix.add(epiano(n, beat * 1.6, 0.8), t0 + p * beat + k * 0.006, 0.25, 0.16)
        # ride (ding, ding-da, ding, ding-da) + brushes on 2 and 4
        for i in range(4):
            mix.add(R, t0 + i * beat, 0.35, 0.22 + 0.04 * rng.random())
            if i in (1, 3):
                mix.add(R, t0 + i * beat + sw, 0.35, 0.13)
                mix.add(B, t0 + i * beat - 0.05, -0.3, 0.32)
        mix.add(K, t0, 0, 0.25)
        # sparse vibraphone melody
        if b % 8 in (1, 2, 3, 5, 6):
            slots = sorted(rng.choice([0, 0.66, 1, 1.66, 2, 2.66, 3], size=rng.integers(2, 5), replace=False))
            idx = rng.integers(2, len(BLUES) - 3)
            for s in slots:
                idx = int(np.clip(idx + rng.choice([-2, -1, 1, 1, 2]), 0, len(BLUES) - 1))
                mix.add(vibes(BLUES[idx], beat * 2), t0 + s * beat, -0.35, 0.2)
    return mix.out(0.8)


def render_tense(seed=23):
    rng = np.random.default_rng(seed)
    bpm = 104
    beat = 60 / bpm
    prog = [(38, MIN), (38, MIN), (39, MAJ7), (38, MIN), (46, DOM7), (46, DOM7), (45, DOM7), (45, (0, 4, 7, 13))] * 2
    bars = len(prog)
    mix = Mix(bars * 4 * beat)
    K = kick(0.5, 110, 38)
    RM = rim(rng)
    for b, (root, ivs) in enumerate(prog):
        t0 = b * 4 * beat
        # pedal ostinato bass in straight eighths
        for e in range(8):
            n = root - 12 if e % 4 == 0 else root
            if e == 7:
                n = root + ivs[2] - 12
            mix.add(bass(max(n, 26), beat * 0.45), t0 + e * beat / 2, 0, 0.75 if e % 2 == 0 else 0.5)
        # dark pad
        mix.add(pad([root + 12 + iv for iv in ivs[:3]], 4 * beat * 1.05), t0, 0, 0.35)
        # drums: kick on 1 & 3, clock-like rims, hats
        for i in range(4):
            if i in (0, 2):
                mix.add(K, t0 + i * beat, 0, 0.55)
            mix.add(RM, t0 + i * beat + beat / 2, 0.4 if i % 2 else -0.4, 0.18)
            for e in range(2):
                mix.add(hat(rng), t0 + i * beat + e * beat / 2, 0.3, 0.1 if e else 0.14)
        # stabs
        if b % 2 == 1:
            for n in voicing(root, ivs if len(ivs) == 4 else MIN7):
                mix.add(epiano(n - 12, beat, 1.4, 3.0), t0 + 3.5 * beat, -0.2, 0.12)
        # ominous descending vibes
        if b % 4 == 2:
            start = rng.integers(6, len(BLUES))
            for k in range(3):
                mix.add(vibes(BLUES[max(0, start - k * 2)], beat * 2.5, 0.8), t0 + k * 1.5 * beat, -0.4, 0.18)
    return mix.out(0.8)


# --------------------------------------------------------------------------
# Sound effects
# --------------------------------------------------------------------------
def build_sfx(rng):
    S = {}

    def seq(items, dur):
        m = Mix(dur, wrap=False)
        for sig, at, pan, gain in items:
            m.add(sig, at, pan, gain)
        return m.out(0.8, 1.0)

    t = _t(0.03)
    S["click"] = mono_fx(np.sin(TAU * 1900 * t) * _env(len(t), 0.0005, 160) + band(noise(rng, 0.03), lo=3000) * 0.2 * _env(len(t), 0, 200), 0.35)
    t = _t(0.02)
    S["hover"] = mono_fx(np.sin(TAU * 2600 * t) * _env(len(t), 0.0005, 250), 0.12)
    S["select"] = seq([(vibes(76, 0.3, 6), 0, 0, 1), (vibes(83, 0.3, 6), 0.05, 0, 0.8)], 0.4)
    S["error"] = mono_fx(band(square(110, _t(0.16), 9), hi=1500) * _env(int(SR * 0.16), 0.003, 12), 0.4)
    # money
    coin = lambda m: (np.sin(TAU * mtof(m) * _t(0.5)) + 0.4 * np.sin(TAU * mtof(m) * 2.76 * _t(0.5))) * _env(int(SR * 0.5), 0.001, 9)
    S["coin"] = seq([(coin(88), 0, 0.1, 0.6), (coin(95), 0.08, -0.1, 0.6)], 0.7)
    S["chime"] = seq([(vibes(n, 1.0, 3), i * 0.07, -0.3 + i * 0.2, 0.6) for i, n in enumerate([69, 73, 76, 81])], 1.4)
    S["calm"] = seq([(pad([62, 66, 69], 1.4), 0, 0, 0.8)] + [(vibes(n, 1, 3), 0.15 + i * 0.18, 0, 0.4) for i, n in enumerate([81, 78, 74])], 1.6)
    S["discord"] = seq([(epiano(n, 1.2, 2.2, 2.5), 0.01 * i, -0.2 + i * 0.2, 0.5) for i, n in enumerate([50, 51, 57, 58])]
                       + [(band(noise(rng, 0.8), 2000, 6000) * np.sin(np.pi * _t(0.8) / 0.8) ** 2, 0.1, 0.4, 0.15)], 1.3)
    stamp = kick(0.3, 160, 60) * 0.9 + band(noise(rng, 0.3), 200, 2500) * _env(int(SR * 0.3), 0.001, 25) * 0.7
    S["stamp"] = mono_fx(stamp, 0.7)
    rise = band(noise(rng, 1.0), 400, 3000) * np.linspace(0, 1, int(SR * 1.0)) ** 2
    S["tower"] = seq([(rise, 0, 0, 0.5), (saw(110, _t(1.0), 6) * np.linspace(0, 0.4, int(SR * 1.0)), 0, 0, 0.3),
                      (vibes(86, 1.4, 2), 0.95, 0.2, 0.7), (vibes(93, 1.4, 2), 1.0, -0.2, 0.4)], 2.4)
    tb = _t(1.2)
    hum = np.sin(TAU * 60 * tb) * 0.3 + np.sin(TAU * 120 * tb) * 0.2
    S["blackout"] = seq([(sweep(700, 30, 1.2, 2.5) * _env(len(tb), 0.001, 1.5), 0, 0, 0.6),
                         (hum * np.linspace(1, 0, len(tb)) ** 2, 0, 0, 0.5),
                         (kick(0.5, 80, 30), 1.05, 0, 0.9)], 1.7)
    S["acquire"] = seq([(stamp, 0, 0, 1.0)] + [(brass(n, 1.6), 0.12, -0.3 + i * 0.3, 0.45) for i, n in enumerate([50, 57, 62, 65])], 1.9)
    S["bribe"] = seq([(coin(84), 0, 0, 0.5), (epiano(45, 1.0, 1.5), 0.1, 0, 0.5), (epiano(46, 1.0, 1.5), 0.1, 0, 0.4)], 1.2)
    ts = _t(1.6)
    siren = np.sin(TAU * np.cumsum(500 + 160 * np.sin(TAU * 1.6 * ts)) / SR)
    S["shortage"] = seq([(siren * np.minimum(1, (1.6 - ts) * 3), 0, 0, 0.35), (band(noise(rng, 1.6), 30, 200) * 1.5 * np.linspace(1, 0, len(ts)), 0, 0, 0.6)], 1.7)
    key = lambda: band(noise(rng, 0.04), 1500, 6000) * _env(int(SR * 0.04), 0.0005, 90) + np.sin(TAU * 300 * _t(0.04)) * _env(int(SR * 0.04), 0.0005, 90) * 0.5
    typing = [(key(), 0.07 * i + 0.02 * rng.random(), rng.uniform(-0.4, 0.4), 0.6) for i in range(7)]
    S["typewriter"] = seq(typing + [(vibes(96, 0.8, 4), 0.55, 0.3, 0.6)], 1.2)
    S["bond"] = seq(typing[:4] + [(coin(86), 0.32, 0, 0.5), (coin(93), 0.4, 0, 0.5)], 0.9)
    paper = lambda: band(noise(rng, 0.15), 1200, 8000) * np.sin(np.pi * _t(0.15) / 0.15) ** 2
    S["shell"] = seq([(paper(), 0, -0.3, 0.6), (paper(), 0.14, 0.3, 0.5), (stamp, 0.35, 0, 0.8)], 0.8)
    S["press"] = seq([(band(noise(rng, 0.09), 300, 3000) * _env(int(SR * 0.09), 0.001, 35), i * 0.16, 0, 0.7) for i in range(8)]
                     + [(kick(0.2, 140, 70), i * 0.32, 0, 0.5) for i in range(4)], 1.5)
    S["gavel"] = seq([(np.sin(TAU * 190 * _t(0.15)) * _env(int(SR * 0.15), 0.001, 30) + band(noise(rng, 0.15), 800, 4000) * _env(int(SR * 0.15), 0, 60) * 0.5, i * 0.22, 0, 0.8) for i in range(2)], 0.6)
    page = band(noise(rng, 0.35), 1000, 6000) * np.sin(np.pi * _t(0.35) / 0.35) ** 3
    S["turn"] = seq([(page, 0, -0.3, 0.5), (vibes(74, 1.2, 2.5), 0.25, 0.2, 0.45), (vibes(69, 1.2, 2.5), 0.45, -0.2, 0.4)], 1.7)
    tr = _t(2.0)
    crowd = band(noise(rng, 2.0), 250, 1800) * (0.6 + 0.4 * np.sin(TAU * 3.1 * tr) * np.sin(TAU * 0.7 * tr))
    crowd *= np.minimum(1, tr * 3) * np.minimum(1, (2.0 - tr) * 2)
    glass = band(noise(rng, 0.4), 4000) * _env(int(SR * 0.4), 0.0005, 10)
    S["riot"] = seq([(crowd, 0, 0, 0.8), (glass, 0.5, 0.5, 0.5), (kick(0.4, 90, 40), 0.3, 0, 0.6)], 2.1)
    tone = lambda f: band(square(f, _t(0.18), 5), hi=3000) * _env(int(SR * 0.18), 0.003, 3)
    S["alarm"] = seq([(tone(880 if i % 2 == 0 else 660), i * 0.2, 0, 0.35) for i in range(6)], 1.3)
    beeps = [0, 0.09, 0.18, 0.36, 0.45, 0.63]
    lens_ = [0.05, 0.05, 0.12, 0.05, 0.12, 0.05]
    S["telegraph"] = seq([(np.sin(TAU * 1050 * _t(l)) * _env(int(SR * l), 0.003, 5), a, 0.2, 0.3) for a, l in zip(beeps, lens_)], 0.8)
    # fanfares
    items = []
    for i, ch in enumerate([[50, 57, 62, 65], [46, 58, 62, 65], [48, 55, 60, 64], [50, 57, 62, 66]]):
        for n in ch:
            items.append((brass(n, 1.0 if i < 3 else 2.2), i * 0.42, (n - 58) / 20, 0.32))
    items.append((vibes(86, 2, 1.5), 1.26, 0, 0.5))
    S["phase"] = seq(items, 3.6)
    items = []
    for i, ch in enumerate([[50, 57, 62, 66], [52, 59, 64, 67], [55, 62, 67, 71], [57, 64, 69, 73], [50, 62, 66, 69, 74]]):
        for n in ch:
            items.append((brass(n, 1.0 if i < 4 else 3.0), i * 0.35, (n - 60) / 20, 0.28))
    items += [(vibes(n, 2.5, 1.2), 1.4 + i * 0.12, 0, 0.35) for i, n in enumerate([74, 78, 81, 86])]
    S["win"] = seq(items, 5.0)
    items = [(brass(n, 1.3), i * 0.6, 0, 0.45) for i, n in enumerate([62, 61, 60])]
    items += [(brass(n, 3.0), 1.8, 0, 0.35) for n in (45, 52, 57, 60)]
    items.append((pad([38, 45], 4.0), 1.8, 0, 0.6))
    S["lose"] = seq(items, 5.2)
    return S


# --------------------------------------------------------------------------
# Public interface
# --------------------------------------------------------------------------
class Audio:
    MUSIC_VOL = 0.42
    SFX_VOL = 0.75

    def __init__(self):
        global SR
        self.ok = False
        self.music_on = True
        self.sfx_on = True
        self.sounds = {}
        self.tracks = {}
        self._raw = None
        self.current = None
        self.cur_ch = 0
        self.duck = 0.0
        self.last_hover = 0
        if np is None:
            return
        try:
            if not pygame.mixer.get_init():
                pygame.mixer.init(44100, -16, 2, 512)
            freq, _, ch = pygame.mixer.get_init()
            SR = freq
            self.nch = ch
            pygame.mixer.set_num_channels(24)
            pygame.mixer.set_reserved(2)
            self.music_ch = [pygame.mixer.Channel(0), pygame.mixer.Channel(1)]
            self.ok = True
        except Exception:
            return
        threading.Thread(target=self._generate, daemon=True).start()

    def _generate(self):
        try:
            rng = np.random.default_rng(1958)
            raw = {"sfx": build_sfx(rng)}
            raw["calm"] = render_calm()
            raw["tense"] = render_tense()
            self._raw = raw
        except Exception as e:  # never crash the game over audio
            print("audio generation failed:", e)
            self.ok = False

    def _to_sound(self, arr):
        if self.nch == 1:
            arr = arr.mean(axis=1).astype(np.int16)
        elif self.nch > 2:
            arr = np.repeat(arr[:, :1], self.nch, axis=1)
        return pygame.sndarray.make_sound(np.ascontiguousarray(arr))

    @property
    def ready(self):
        return self.ok and bool(self.tracks)

    def update(self, want, dt):
        """Call every frame. `want` is 'calm', 'tense' or None."""
        if not self.ok:
            return
        if self._raw is not None and not self.tracks:
            try:
                for k, v in self._raw["sfx"].items():
                    self.sounds[k] = self._to_sound(v)
                self.tracks = {"calm": self._to_sound(self._raw["calm"]),
                               "tense": self._to_sound(self._raw["tense"])}
            except Exception as e:
                print("audio init failed:", e)
                self.ok = False
                return
            self._raw = None
        if not self.tracks:
            return
        if not self.music_on:
            want = None
        if want != self.current:
            self.music_ch[self.cur_ch].fadeout(1800)
            self.cur_ch = 1 - self.cur_ch
            if want:
                self.music_ch[self.cur_ch].play(self.tracks[want], loops=-1, fade_ms=2200)
            self.current = want
        self.duck = max(0.0, self.duck - dt)
        vol = self.MUSIC_VOL * (0.25 if self.duck > 0 else 1.0)
        self.music_ch[self.cur_ch].set_volume(vol)

    def play(self, name, vol=1.0):
        if not (self.ok and self.sfx_on) or name not in self.sounds:
            return
        ch = pygame.mixer.find_channel(True)
        if ch:
            ch.set_volume(self.SFX_VOL * vol)
            ch.play(self.sounds[name])

    def hover(self):
        now = pygame.time.get_ticks()
        if now - self.last_hover > 60:
            self.last_hover = now
            self.play("hover", 0.6)

    def duck_music(self, seconds):
        self.duck = max(self.duck, seconds)

    def toggle_music(self):
        self.music_on = not self.music_on

    def toggle_sfx(self):
        self.sfx_on = not self.sfx_on
