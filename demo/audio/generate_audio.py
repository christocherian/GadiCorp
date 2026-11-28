#!/usr/bin/env python3
"""
LEGACY (v1.0). Superseded by demo/audio/build_clips.py (v1.2, offline Windows SAPI, per-language clips,
the key_* clips). Kept only to regenerate the v1.0 combined DE+EN clips in demo/audio/legacy_v1_0/; it
uses edge-tts, an ONLINE service, so v1.2 does not use it.

Generate all 11 CONTRACTS.md v1.0.1 §9 DE + EN audio clips for HANDOVER.

Output format (strictly verified):
  - WAV, 16000 Hz sample rate, 16-bit signed PCM, mono (1 channel)
  - Duration <= 3.00 seconds per clip (~32 KB/s, matching mtb-example-psoc-edge-i2s)

Primary synthesis: edge-tts (Austrian German de-AT-IngridNeural + English en-GB-SoniaNeural)
Fallback (if offline): Windows SpeechSynthesizer (System.Speech) + clean tone synthesis.
The 'chime' clip is always synthesized cleanly in Python (zero external dependency).

Usage (PowerShell from workspace root):
  python demo\\audio\\generate_audio.py
"""

from __future__ import annotations

import asyncio
import math
import os
import shutil
import struct
import subprocess
import tempfile
import wave
from pathlib import Path

OUT_DIR = Path(__file__).resolve().parent / "legacy_v1_0"
SAMPLE_RATE = 16000
MAX_DURATION_S = 3.00

DE_VOICE = "de-AT-IngridNeural"
EN_VOICE = "en-GB-SoniaNeural"

# Exact 11 clip IDs from CONTRACTS.md §9 (and backend/protocol.py AUDIO_CLIPS)
SPOKEN_CLIPS: list[tuple[str, str, str, str, bool]] = [
    # (clip_id, de_text, en_text, rate_boost, add_pre_chime)
    ("lent",              "Raum geliehen.",              "Room lent.",                    "+5%",  False),
    ("refused",           "Raum belegt.",                "Room unavailable.",             "+8%",  False),
    ("return_notice",     "Rückgabe fünf Minuten.",      "Five minute return notice.",    "+14%", True),
    ("check_desk_window", "Moment! Fensterplatz prüfen.", "Please check the window desk!", "+16%", True),
    ("check_desk_center", "Moment! Mitteltisch prüfen.",  "Please check the center desk!", "+16%", True),
    ("desk_clear",        "Tisch geprüft, danke.",       "No change detected. Thanks.",   "+14%", False),
    ("owner_ready",       "Raum bereit.",                "Owner ready.",                  "+5%",  False),
    ("status_free",       "Raum frei.",                  "Room free.",                    "+5%",  False),
    ("status_in_use",     "Raum belegt.",                "Room in use.",                  "+5%",  False),
    ("status_lent",       "Raum ausgeliehen.",           "Room lent.",                    "+5%",  False),
]


def write_pcm_wav(path: Path, samples: list[int], sr: int = SAMPLE_RATE) -> None:
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(struct.pack(f"<{len(samples)}h", *samples))


def synth_chime_samples(
    notes: list[tuple[float, float, float]],
    sr: int = SAMPLE_RATE,
    gain: float = 0.72,
) -> list[int]:
    """Synthesize warm bell-like harmonic chime (pure math, click-free envelope)."""
    total_s = max(start + dur for _, start, dur in notes) + 0.05
    n_samples = int(total_s * sr)
    buf = [0.0] * n_samples

    for freq, start_s, dur_s in notes:
        i0 = int(start_s * sr)
        n_note = int(dur_s * sr)
        attack = max(1, int(0.012 * sr))
        for k in range(n_note):
            idx = i0 + k
            if idx >= n_samples:
                break
            t = k / sr
            env = (k / attack) if k < attack else math.exp(-5.2 * (t - 0.012) / max(0.08, dur_s))
            # Fundamental + gentle 2nd & 3rd partials for clear small-speaker audibility
            val = (
                0.70 * math.sin(2.0 * math.pi * freq * t)
                + 0.22 * math.sin(2.0 * math.pi * (freq * 2.0) * t)
                + 0.08 * math.sin(2.0 * math.pi * (freq * 3.0) * t)
            )
            buf[idx] += env * val

    peak = max((abs(x) for x in buf), default=1.0) or 1.0
    scale = (32767.0 * gain) / peak
    return [max(-32767, min(32767, int(round(x * scale)))) for x in buf]


def generate_chime(out_path: Path) -> None:
    # Warm rising triad: C5 (523.25) -> E5 (659.25) -> G5 (783.99), ~0.85 s
    samples = synth_chime_samples([
        (523.25, 0.00, 0.42),
        (659.25, 0.14, 0.44),
        (783.99, 0.28, 0.52),
    ])
    write_pcm_wav(out_path, samples)


def generate_alert_ping(out_path: Path) -> None:
    # Crisp 0.28 s two-note attention cue prepended to desk-check / return notice
    samples = synth_chime_samples([
        (659.25, 0.00, 0.14),
        (880.00, 0.10, 0.18),
    ], gain=0.62)
    write_pcm_wav(out_path, samples)


def run_ffmpeg(args: list[str]) -> None:
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise RuntimeError("ffmpeg not found on PATH")
    subprocess.run([ffmpeg, "-y", "-hide_banner", "-loglevel", "error", *args], check=True)


def wav_info(path: Path) -> tuple[int, int, int, float]:
    with wave.open(str(path), "rb") as wf:
        ch = wf.getnchannels()
        sw = wf.getsampwidth()
        sr = wf.getframerate()
        dur = wf.getnframes() / float(sr)
        return ch, sw, sr, dur


async def edge_synth(text: str, voice: str, rate: str, out_mp3: Path) -> None:
    import edge_tts

    comm = edge_tts.Communicate(text=text, voice=voice, rate=rate)
    await comm.save(str(out_mp3))


def sapi_fallback_synth(text: str, out_wav: Path) -> None:
    escaped = text.replace("'", "''")
    ps = (
        "Add-Type -AssemblyName System.Speech; "
        "$s = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
        "$s.Rate = 1; "
        f"$s.SetOutputToWaveFile('{str(out_wav)}'); "
        f"$s.Speak('{escaped}'); "
        "$s.Dispose()"
    )
    subprocess.run(["powershell", "-NoProfile", "-Command", ps], check=True)


def trim_and_convert(in_path: Path, out_wav: Path) -> None:
    # Highpass 110 Hz (clear on tiny EVK speaker), trim leading/trailing silence, 16 kHz mono s16le
    af = (
        "highpass=f=110,"
        "silenceremove=start_periods=1:start_duration=0.01:start_threshold=-42dB:"
        "stop_periods=-1:stop_duration=0.06:stop_threshold=-42dB"
    )
    run_ffmpeg(["-i", str(in_path), "-af", af, "-ar", str(SAMPLE_RATE), "-ac", "1", "-c:a", "pcm_s16le", str(out_wav)])


def concat_and_fit(parts: list[Path], out_wav: Path, work_dir: Path, max_s: float = MAX_DURATION_S) -> None:
    """Concatenate WAV parts with short pauses, normalize peak, and fit strictly <= max_s."""
    gap = work_dir / "_gap.wav"
    write_pcm_wav(gap, [0] * int(0.09 * SAMPLE_RATE))

    seq: list[Path] = []
    for i, p in enumerate(parts):
        seq.append(p)
        if i + 1 < len(parts):
            seq.append(gap)

    inputs: list[str] = []
    for p in seq:
        inputs.extend(["-i", str(p)])
    filter_in = "".join(f"[{i}:a]" for i in range(len(seq)))
    raw_concat = work_dir / "_raw_concat.wav"
    run_ffmpeg([
        *inputs,
        "-filter_complex", f"{filter_in}concat=n={len(seq)}:v=0:a=1[a]",
        "-map", "[a]",
        "-ar", str(SAMPLE_RATE), "-ac", "1", "-c:a", "pcm_s16le",
        str(raw_concat),
    ])

    _, _, _, dur = wav_info(raw_concat)
    tempo_filter = ""
    if dur > (max_s - 0.04):
        factor = min(1.45, dur / (max_s - 0.06))
        tempo_filter = f"atempo={factor:.4f},"

    # Normalize loudness clearly for TLV320DAC3100 1W speaker & Live Lab mic pickup
    af = f"{tempo_filter}dynaudnorm=p=0.92:m=6:s=5,alimiter=limit=0.92"
    run_ffmpeg([
        "-i", str(raw_concat),
        "-af", af,
        "-t", f"{max_s:.2f}",
        "-ar", str(SAMPLE_RATE), "-ac", "1", "-c:a", "pcm_s16le",
        str(out_wav),
    ])


async def build_all() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    chime_path = OUT_DIR / "chime.wav"
    generate_chime(chime_path)
    print(f"OK  chime.wav                 ({wav_info(chime_path)[3]:.2f}s, {chime_path.stat().st_size:,} B)")

    use_edge = True
    try:
        import edge_tts  # noqa: F401
    except ImportError:
        use_edge = False

    with tempfile.TemporaryDirectory() as tmp_str:
        tmp = Path(tmp_str)
        ping_wav = tmp / "ping.wav"
        generate_alert_ping(ping_wav)

        for clip_id, de_text, en_text, rate, add_ping in SPOKEN_CLIPS:
            de_clean = tmp / f"{clip_id}_de.wav"
            en_clean = tmp / f"{clip_id}_en.wav"

            if use_edge:
                try:
                    de_raw = tmp / f"{clip_id}_de.mp3"
                    en_raw = tmp / f"{clip_id}_en.mp3"
                    await edge_synth(de_text, DE_VOICE, rate, de_raw)
                    await edge_synth(en_text, EN_VOICE, rate, en_raw)
                    trim_and_convert(de_raw, de_clean)
                    trim_and_convert(en_raw, en_clean)
                except Exception as exc:
                    print(f"WARN edge-tts failed ({exc}); falling back to Windows SAPI for {clip_id}")
                    use_edge = False

            if not use_edge:
                de_sapi = tmp / f"{clip_id}_de_sapi.wav"
                en_sapi = tmp / f"{clip_id}_en_sapi.wav"
                sapi_fallback_synth(de_text, de_sapi)
                sapi_fallback_synth(en_text, en_sapi)
                trim_and_convert(de_sapi, de_clean)
                trim_and_convert(en_sapi, en_clean)

            parts = [ping_wav, de_clean, en_clean] if add_ping else [de_clean, en_clean]
            out_wav = OUT_DIR / f"{clip_id}.wav"
            concat_and_fit(parts, out_wav, tmp, MAX_DURATION_S)

            ch, sw, sr, dur = wav_info(out_wav)
            assert ch == 1 and sw == 2 and sr == SAMPLE_RATE, f"Bad format in {out_wav}"
            assert dur <= MAX_DURATION_S + 0.01, f"{out_wav} exceeds {MAX_DURATION_S}s ({dur:.2f}s)"
            print(f"OK  {out_wav.name:<25} ({dur:.2f}s, {out_wav.stat().st_size:,} B) [{de_text} | {en_text}]")


if __name__ == "__main__":
    asyncio.run(build_all())
