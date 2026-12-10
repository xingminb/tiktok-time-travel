"""Game sound effects, synthesized (no API, free, deterministic).

  found.wav   two rising bell notes for a correct find
  wrong.wav   soft two-tone buzzer for a wrong tap
  cheer.wav   level complete: bright chime, a crowd's "yaaay" and applause

To use a recorded cheer instead, drop cheer.mp3 / cheer.wav into the game's resources/sfx/
folder (replacing this one); the game loads whatever file is named `cheer`.
"""
from __future__ import annotations

import wave
from pathlib import Path

import numpy as np

RATE = 32000


def _bandpass(x: np.ndarray, lo: float, hi: float) -> np.ndarray:
    f = np.fft.rfftfreq(len(x), 1 / RATE)
    X = np.fft.rfft(x)
    X[(f < lo) | (f > hi)] = 0
    return np.fft.irfft(X, len(x))


def _formants(x: np.ndarray, peaks: list[tuple[float, float, float]]) -> np.ndarray:
    """Shape a buzz into a vowel: sum of gaussian resonances (centre Hz, width Hz, gain)."""
    f = np.fft.rfftfreq(len(x), 1 / RATE)
    gain = sum(g * np.exp(-0.5 * ((f - c) / w) ** 2) for c, w, g in peaks)
    return np.fft.irfft(np.fft.rfft(x) * gain, len(x))


def _env(n: int, attack: float, release: float) -> np.ndarray:
    t = np.arange(n) / RATE
    a = np.clip(t / max(attack, 1e-4), 0, 1)
    r = np.clip((t[-1] - t) / max(release, 1e-4), 0, 1)
    return a * r


def _norm(x: np.ndarray, peak: float) -> np.ndarray:
    return x * (peak / (np.max(np.abs(x)) or 1))


def found() -> np.ndarray:
    """Correct find: two quick rising bell notes (G5 then C6), bright and short."""
    n = int(RATE * 0.55)
    out = np.zeros(n)
    for start, hz in ((0.0, 783.99), (0.09, 1046.5)):
        s = int(RATE * start)
        tt = np.arange(n - s) / RATE
        # bell: fundamental plus a few slightly inharmonic partials that die away faster
        bell = sum(a * np.sin(2 * np.pi * hz * k * tt) * np.exp(-tt * d)
                   for k, a, d in ((1, 1.0, 7), (2.01, 0.45, 11), (3.02, 0.2, 16), (4.1, 0.08, 22)))
        out[s:] += bell
    return _norm(out * _env(n, 0.002, 0.05), 0.6)


def wrong() -> np.ndarray:
    """Two short descending buzzes, rounded off so it warns without being harsh."""
    out = []
    for hz, dur in ((330, 0.11), (220, 0.20)):
        n = int(RATE * dur)
        t = np.arange(n) / RATE
        tone = np.sign(np.sin(2 * np.pi * hz * t)) * 0.6 + np.sin(2 * np.pi * hz * t) * 0.4
        tone = _bandpass(tone, 80, 2200) * _env(n, 0.005, 0.04)
        out += [tone, np.zeros(int(RATE * 0.03))]
    return _norm(np.concatenate(out), 0.55)


def cheer(seconds: float = 3.6, seed: int = 1940) -> np.ndarray:
    rng = np.random.default_rng(seed)
    n = int(RATE * seconds)
    t = np.arange(n) / RATE
    mix = np.zeros(n)

    # 1. a bright rising chime (C major arpeggio), the "you did it" cue
    for i, hz in enumerate((523.25, 659.25, 783.99, 1046.5)):
        s = int(RATE * 0.09 * i)
        m = int(RATE * 0.9)
        tt = np.arange(m) / RATE
        note = (np.sin(2 * np.pi * hz * tt) + 0.3 * np.sin(4 * np.pi * hz * tt)) * np.exp(-tt * 4.5)
        mix[s:s + m] += 0.35 * note[: n - s]

    # 2. crowd voices: buzzy glottal tones shaped into an "aah" / "eh" vowel, pitch rising then falling
    crowd = np.zeros(n)
    for _ in range(36):
        start = rng.uniform(0.05, 0.5)
        dur = rng.uniform(1.4, 2.6)
        s, m = int(RATE * start), int(RATE * dur)
        m = min(m, n - s)
        tt = np.arange(m) / RATE
        base = rng.uniform(150, 330) * (1.6 if rng.random() < 0.4 else 1.0)  # mix of low and high voices
        glide = 1 + 0.25 * np.sin(np.pi * np.clip(tt / dur, 0, 1)) - 0.08 * (tt / dur)
        vib = 1 + 0.02 * np.sin(2 * np.pi * rng.uniform(4, 7) * tt)
        phase = 2 * np.pi * np.cumsum(base * glide * vib) / RATE
        buzz = sum(np.sin(k * phase) / k for k in range(1, 18))  # sawtooth-like
        vowel = [(800, 120, 1.0), (1200, 150, 0.7), (2600, 300, 0.25)] if rng.random() < 0.6 \
            else [(600, 110, 1.0), (1800, 200, 0.6), (2600, 300, 0.25)]
        voice = _formants(buzz, vowel) * _env(m, 0.12, 0.6) * rng.uniform(0.5, 1.0)
        crowd[s:s + m] += voice
    crowd += 0.25 * _bandpass(rng.normal(0, 1, n), 300, 3500) * _env(n, 0.3, 1.2)  # room murmur
    mix += 0.5 * _norm(crowd, 1.0)

    # 3. applause: many short filtered noise bursts, dense in the middle, thinning out at the end
    claps = np.zeros(n)
    density = np.interp(t, [0, 0.4, 2.2, seconds], [10, 70, 55, 0])  # claps per second
    for i in np.nonzero(rng.random(n) < density / RATE)[0]:
        m = min(int(RATE * rng.uniform(0.006, 0.02)), n - i)
        burst = rng.normal(0, 1, m) * np.exp(-np.arange(m) / (RATE * 0.004))
        claps[i:i + m] += burst * rng.uniform(0.3, 1.0)
    mix += 0.45 * _norm(_bandpass(claps, 700, 6000), 1.0)

    return _norm(mix * _env(n, 0.002, 0.8), 0.8)


def write_wav(path: Path, x: np.ndarray) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes((np.clip(x, -1, 1) * 32767).astype("<i2").tobytes())
    return path


def make_sfx(out_dir: Path) -> list[Path]:
    return [write_wav(out_dir / "found.wav", found()), write_wav(out_dir / "wrong.wav", wrong()),
            write_wav(out_dir / "cheer.wav", cheer())]
