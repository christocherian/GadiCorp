"""Synthetic acoustic channel for the T25 robustness test (CONTRACTS 11.6) and the C WAV vectors.

Order: speed change (playback-rate resample, +-2 %) -> lead-in/tail silence -> small echo ->
300 Hz high-pass -> 3.4 kHz low-pass (-6 dB at 3.4 kHz) -> AGC-like level steps -> white noise at
the requested SNR (relative to the mean chime power at the noise point). Pure stdlib, seeded.
"""
from __future__ import annotations

import math
import random
from typing import List, Sequence, Tuple


def speed_change(x: Sequence[float], speed: float) -> List[float]:
    """y[n] = x(n * speed) by linear interpolation: speed 1.02 = 2 % faster and 2 % higher pitch."""
    n_out = int((len(x) - 1) / speed)
    out = []
    for n in range(n_out):
        t = n * speed
        i = int(t)
        f = t - i
        a = x[i]
        b = x[i + 1] if i + 1 < len(x) else 0.0
        out.append(a + (b - a) * f)
    return out


def _biquad(x: Sequence[float], b0, b1, b2, a1, a2) -> List[float]:
    y = []
    x1 = x2 = y1 = y2 = 0.0
    for v in x:
        o = b0 * v + b1 * x1 + b2 * x2 - a1 * y1 - a2 * y2
        x2, x1 = x1, v
        y2, y1 = y1, o
        y.append(o)
    return y


def lowpass(x, fc, fs=16000, q=1 / math.sqrt(2)):
    w0 = 2 * math.pi * fc / fs
    alpha = math.sin(w0) / (2 * q)
    cw = math.cos(w0)
    a0 = 1 + alpha
    return _biquad(x, (1 - cw) / 2 / a0, (1 - cw) / a0, (1 - cw) / 2 / a0, -2 * cw / a0, (1 - alpha) / a0)


def highpass(x, fc, fs=16000, q=1 / math.sqrt(2)):
    w0 = 2 * math.pi * fc / fs
    alpha = math.sin(w0) / (2 * q)
    cw = math.cos(w0)
    a0 = 1 + alpha
    return _biquad(x, (1 + cw) / 2 / a0, -(1 + cw) / a0, (1 + cw) / 2 / a0, -2 * cw / a0, (1 - alpha) / a0)


def echo(x: Sequence[float], taps: Sequence[Tuple[float, float]], fs=16000) -> List[float]:
    y = list(x)
    for delay_s, gain in taps:
        d = int(round(delay_s * fs))
        for n in range(d, len(x)):
            y[n] += gain * x[n - d]
    return y


def agc_steps(x: Sequence[float], rng: random.Random, fs=16000, step_db=6.0) -> List[float]:
    """Piecewise-constant gain, a new level every 0.25..0.6 s (+-step_db), 5 ms linear slews."""
    y = []
    g_db = 0.0
    g = 1.0
    n_next = 0
    slew = int(0.005 * fs)
    target = 1.0
    ramp_left = 0
    inc = 0.0
    for n, v in enumerate(x):
        if n >= n_next:
            g_db = max(-12.0, min(6.0, g_db + rng.uniform(-step_db, step_db)))
            target = 10 ** (g_db / 20)
            ramp_left = slew
            inc = (target - g) / slew
            n_next = n + int(rng.uniform(0.25, 0.6) * fs)
        if ramp_left:
            g += inc
            ramp_left -= 1
            if not ramp_left:
                g = target
        y.append(v * g)
    return y


def add_noise(x: Sequence[float], snr_db: float, span: Tuple[int, int], rng: random.Random) -> List[float]:
    a, b = span
    seg = x[a:b] if b > a else x
    p_sig = sum(v * v for v in seg) / max(1, len(seg))
    sigma = math.sqrt(p_sig / (10 ** (snr_db / 10)))
    return [v + rng.gauss(0.0, sigma) for v in x]


def simulate(chime: Sequence[float], seed: int, speed: float = 1.0, snr_db: float = 10.0,
             lp_hz: float = 3400.0, hp_hz: float = 300.0, agc: bool = True,
             echo_taps=((0.023, 0.30), (0.047, 0.15)), pre_s: float = None, post_s: float = 0.6,
             fs: int = 16000) -> List[float]:
    rng = random.Random(seed)
    if pre_s is None:
        pre_s = rng.uniform(0.2, 0.9)
    x = speed_change(chime, speed) if speed != 1.0 else list(chime)
    pre = int(pre_s * fs)
    n_sig = len(x)
    x = [0.0] * pre + x + [0.0] * int(post_s * fs)
    if echo_taps:
        x = echo(x, echo_taps, fs)
    if hp_hz:
        x = highpass(x, hp_hz, fs)
    if lp_hz:
        x = lowpass(lowpass(x, lp_hz, fs), lp_hz, fs)     # 2 x (-3 dB) = -6 dB at lp_hz
    if agc:
        x = agc_steps(x, rng, fs)
    if snr_db is not None:
        x = add_noise(x, snr_db, (pre, pre + n_sig), rng)
    peak = max(1e-9, max(abs(v) for v in x))
    if peak > 0.99:
        x = [v * 0.99 / peak for v in x]
    return x
