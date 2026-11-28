"""Codec: crypto primitives, payload layout, modulation, decoder behaviour (CONTRACTS 11.4 + 12.2)."""
import hashlib
import hmac
import io
import random
import wave

import pytest

from soundkey.py import codec, gen_vectors

KEY = bytes.fromhex(codec.TEST_KEY_HEX)
ROOM = codec.TEST_ROOM
E = gen_vectors.BASE_EPOCH


def decode(x, **kw):
    garbled = []
    got = codec.decode_pcm(x, garbled=garbled, **kw)
    return got, garbled


def test_crc8_check_value():
    assert codec.crc8(b"123456789") == 0xF4            # CRC-8/SMBUS check value
    assert codec.crc8(b"") == 0


def test_hmac_rfc4231_literals():
    # RFC 4231 test cases 1 and 2 (literal expected values)
    assert hmac.new(b"\x0b" * 20, b"Hi There", hashlib.sha256).hexdigest() == \
        "b0344c61d8db38535ca8afceaf0bf12b881dc200c9833da726e9376c2e32cff7"
    assert hmac.new(b"Jefe", b"what do ya want for nothing?", hashlib.sha256).hexdigest() == \
        "5bdcc146bf60754e6a042426089575c75a003f089d2739839dec58b964ec3843"
    assert hashlib.sha256(b"abc").hexdigest() == \
        "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"


def test_payload_layout():
    w = codec.window_index(E)
    p = codec.make_payload(KEY, ROOM, 7, E)
    mac = hmac.new(KEY, f"{ROOM}|7|{w}".encode(), hashlib.sha256).digest()
    tag, code, crc = codec.split_payload(p)
    assert tag == 7
    assert code == int.from_bytes(mac[:3], "big") >> 4      # first 20 bits, big-endian
    assert crc == codec.crc8(((tag << 20) | code).to_bytes(3, "big"))
    assert codec.crc_ok(p)
    assert codec.split_payload(codec.make_payload(KEY, ROOM, 0x123, E))[0] == 0x3   # tag = id & 0xF


def test_same_window_same_code_next_window_differs():
    w0 = codec.window_index(E) * 30
    assert codec.make_payload(KEY, ROOM, 7, w0) == codec.make_payload(KEY, ROOM, 7, w0 + 29)
    assert codec.make_payload(KEY, ROOM, 7, w0) != codec.make_payload(KEY, ROOM, 7, w0 + 30)
    assert codec.seconds_left_in_window(w0 + 10) == 20
    assert codec.valid_until_epoch(w0 + 10) == w0 + 60      # end of w+1: <= 90 s, >= 60 s


def test_tones_rules():
    rng = random.Random(1)
    for _ in range(500):
        p = rng.getrandbits(32)
        t = codec.payload_tones(p)
        assert len(t) == codec.N_SYMBOLS == 14
        assert t[:3] == [0, 4, 8]
        assert all(a != b for a, b in zip(t, t[1:]))            # consecutive tones never repeat
        bits = codec.tones_to_bits(t[3:])
        assert bits == codec.payload_bits(p) and bits[32] == 0
    assert codec.payload_bits(0, pad_bit=1)[-1] == 1


def test_render_length_level_and_wav_format():
    p = codec.make_payload(KEY, ROOM, 7, E)
    x = codec.render_pcm(p)
    assert len(x) == codec.TOTAL_SAMPLES == 39040              # 2 x 1.12 s + 0.2 s = 2.44 s
    peak = max(abs(v) for v in x)
    assert abs(20 * __import__("math").log10(peak) - (-12.0)) < 0.05
    assert all(v == 0.0 for v in x[codec.FRAME_SAMPLES:codec.FRAME_SAMPLES + codec.GAP_SAMPLES])
    wav = codec.render_wav(p)
    with wave.open(io.BytesIO(wav)) as w:
        assert (w.getnchannels(), w.getsampwidth(), w.getframerate(), w.getnframes()) == (1, 2, 16000, 39040)
    with wave.open(io.BytesIO(codec.render_wav(p, 48000))) as w:
        assert (w.getframerate(), w.getnframes()) == (48000, 3 * 39040)


def test_clean_roundtrip_many_alignments():
    rng = random.Random(2)
    for i in range(30):
        p = codec.make_payload(KEY, ROOM, i, E + 30 * i)
        x = [0.0] * rng.randrange(0, 4000) + codec.render_pcm(p) + [0.0] * rng.randrange(0, 2000)
        got, garbled = decode(x)
        assert got == [p], i                                    # the 2nd copy is deduped
        assert garbled == []


def test_streaming_is_chunk_size_invariant():
    p = codec.make_payload(KEY, ROOM, 9, E)
    x = [0.0] * 1234 + codec.render_pcm(p) + [0.0] * 3000
    got = []
    d = codec.Decoder(on_payload=got.append)
    rng = random.Random(3)
    i = 0
    while i < len(x):
        n = rng.randrange(1, 700)
        d.feed(x[i:i + n])
        i += n
    d.flush()
    assert got == [p]


def test_int16_and_bytes_inputs():
    p = codec.make_payload(KEY, ROOM, 11, E)
    pcm16 = codec.float_to_int16([0.0] * 500 + codec.render_pcm(p) + [0.0] * 500)
    assert codec.decode_pcm(pcm16) == [p]
    wav = codec.pcm16_to_wav_bytes(pcm16)
    x, sr = codec.read_wav(wav)
    assert sr == 16000 and codec.decode_pcm(x) == [p]


def test_resampled_48k_input():
    p = codec.make_payload(KEY, ROOM, 12, E)
    x = [0.0] * 4800 + codec.render_pcm(p, 48000) + [0.0] * 4800
    assert codec.decode_pcm(x, sample_rate=48000) == [p]


def test_decoder_only_runs_at_16k():
    with pytest.raises(ValueError):
        codec.Decoder(sample_rate=8000)


@pytest.mark.parametrize("case", [c for c in gen_vectors.wav_cases() if c[1] != "t25"], ids=lambda c: c[0])
def test_wav_vector_cases_python(case):
    """The same WAV cases the C harness decodes (pad1, crc flip, noise, dedup variants, clean)."""
    name, kind, x, expect, (gmin, gmax) = case
    got, garbled = decode(x)
    assert got == expect, name
    assert gmin <= len(garbled) <= gmax, (name, garbled)
    if kind == "pad1":
        assert all(pad == 1 for _, pad in garbled)             # pad bit != 0 -> rejected, reported as crc


def test_mute_suppresses_own_playback_then_recovers():
    p = codec.make_payload(KEY, ROOM, 13, E)
    q = codec.make_payload(KEY, ROOM, 14, E)
    got, garbled = [], []
    d = codec.Decoder(on_payload=got.append, on_garbled=lambda r, pad: garbled.append(r))
    d.mute_ms(2440 + 300)                                      # own clip + 300 ms
    d.feed(codec.render_pcm(p))
    d.feed([0.0] * 8000)
    d.feed(codec.render_pcm(q))
    d.flush()
    assert got == [q] and garbled == []


def test_noise_and_tone_soup_no_false_payloads():
    rng = random.Random(5)
    x = [rng.gauss(0.0, 0.1) for _ in range(16000 * 30)]
    got, garbled = decode(x)
    assert got == [] and garbled == []
    rng = random.Random(9)
    soup = []
    while len(soup) < 16000 * 30:                              # random tones of the chime alphabet
        soup += codec.synth_tones([rng.randrange(9)])[: rng.randrange(400, 3200)]
    got, garbled = decode(soup)
    assert got == []
