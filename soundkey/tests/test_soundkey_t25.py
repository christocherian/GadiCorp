"""T25 (CONTRACTS 11.6): the host decoder decodes >= 19/20 synthetic chimes through a channel with
SNR 10 dB white noise, +-2 % speed (resample), a 300 Hz high-pass, a 3.4 kHz low-pass (-6 dB at
3.4 kHz), AGC-like level steps (+-6 dB every 0.25-0.6 s) and a small echo (23 ms @ -10 dB, 47 ms @ -16 dB).
"""
from soundkey.py import channel, codec, gen_vectors


def run(snr_db=10.0, speeds=None):
    ok = wrong = 0
    misses = []
    for i, (p, seed, speed) in enumerate(gen_vectors.t25_trials()):
        if speeds is not None:
            speed = speeds[i]
        x = channel.simulate(codec.render_pcm(p), seed=seed, speed=speed, snr_db=snr_db)
        got = codec.decode_pcm(x)
        ok += got == [p]
        wrong += sum(1 for g in got if g != p)
        if got != [p]:
            misses.append((i, speed, [hex(g) for g in got]))
    return ok, wrong, misses


def test_t25_python_decoder():
    ok, wrong, misses = run()
    print(f"T25 python decoder: {ok}/20 (misses {misses})")
    assert ok >= 19, misses
    assert wrong == 0


def test_t25_speed_extremes():
    ok, wrong, misses = run(speeds=[0.98] * 10 + [1.02] * 10)
    assert ok >= 19, misses
    assert wrong == 0


def test_margin_at_0db_snr():
    """Regression guard beyond the contract: measured 20/20 at 0 dB and at -6 dB when written."""
    ok, wrong, misses = run(snr_db=0.0)
    assert ok >= 19, misses
    assert wrong == 0
