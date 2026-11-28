#!/usr/bin/env python3
"""
Build the v1.2 door audio clips OFFLINE (CONTRACTS §9 + §11.3 key clips), 16 kHz / 16-bit / mono, <= 3.0 s each.

  EN  Windows SAPI (System.Speech, en-GB "Hazel" preferred), synthesised locally, no network.
  DE  No German SAPI voice is installed on this laptop, so DE comes from, in order:
        1. a human recording  demo/audio/recordings/de/<clip>.wav  (any rate/format ffmpeg reads)
        2. the de-AT half of the v1.0 clip demo/audio/legacy_v1_0/<clip>.wav, ONLY where its wording still
           matches the v1.2 text below (split at the DE/EN pause)
        3. otherwise: missing -> listed in demo/audio/RECORDING_SCRIPT.md for Christo / the teammate
  chime  synthesised (a warm C5-E5-G5 triad), language-neutral.

Outputs:
  demo/audio/en/<clip>.wav, demo/audio/de/<clip>.wav
  demo/audio/handover_audio_clips.h   (firmware: "<clip>" = EN, "<clip>_de" = DE; same struct as v1.0)
  demo/audio/clips_manifest.json      (text, source, duration, peak for every file)
  demo/audio/RECORDING_SCRIPT.md      (what a human still has to record, and how)

Run from the workspace root:  .venv\\Scripts\\python demo\\audio\\build_clips.py
"""
from __future__ import annotations

import json
import math
import shutil
import struct
import subprocess
import sys
import tempfile
import wave
from pathlib import Path

AUDIO = Path(__file__).resolve().parent
EN_DIR, DE_DIR, REC_DIR = AUDIO / "en", AUDIO / "de", AUDIO / "recordings" / "de"
SR = 16000
MAX_S = 3.0
EN_VOICES = ("Microsoft Hazel Desktop", "Microsoft Zira Desktop", "Microsoft David Desktop")

# clip id, EN text (spoken), DE text (to record / to match), legacy DE text that is still acceptable
# (None = the v1.0 DE half must NOT be reused), group (contract | key | key_extra), note
CLIPS = [
    ("lent", "Room lent. Thank you.", "Raum geliehen. Danke.", "Raum geliehen.", "contract", "evt lent"),
    ("refused", "Sorry, the room is already lent.", "Leider schon verliehen.", None, "contract", "evt refused (already_lent)"),
    ("return_notice", "Please wrap up within five minutes.", "Bitte in fünf Minuten abschließen.", None, "contract",
     "owner_arrived (phone tap, no presence proof)"),
    ("check_desk_window", "Moment! Please check the window desk!", "Moment! Bitte Fensterplatz prüfen!",
     "Moment! Fensterplatz prüfen.", "contract", "desk change, window zone (Beat 2)"),
    ("check_desk_center", "Moment! Please check the centre desk!", "Moment! Bitte Mitteltisch prüfen!",
     "Moment! Mitteltisch prüfen.", "contract", "desk change, centre zone"),
    ("desk_clear", "No change detected in checked zones.", "Keine Änderung in den geprüften Zonen.", None, "contract",
     "desk_resolved by=diff (v1.0 said 'desk checked, thanks', which overclaims)"),
    ("owner_ready", "The room is ready for the booking holder.", "Raum bereit für die Buchung.", None, "contract",
     "OWNER_READY"),
    ("status_free", "Room free.", "Raum frei.", "Raum frei.", "contract", "BTN2 spoken status"),
    ("status_in_use", "Room occupied.", "Raum belegt.", "Raum belegt.", "contract", "BTN2 spoken status"),
    ("status_lent", "Room lent. It returns to the booking holder.", "Raum verliehen.", "Raum ausgeliehen.", "contract",
     "BTN2 spoken status"),
    ("chime", None, None, None, "contract", "neutral attention chime (C5-E5-G5), not the Sound Key"),
    ("key_welcome", "Welcome. You are checked in.", "Willkommen, du bist eingecheckt.", None, "key", "key_ok, empty room"),
    ("key_handback", "The booking holder has arrived.", "Die buchende Person ist da.", None, "key",
     "key_ok with someone inside -> RETURN_NOTICE. Play key_handback THEN return_notice (2 clips, ~4 s) = the "
     "§11.3 sentence without the time (the time is on the card); one clip cannot hold it in 3 s"),
    ("key_rejected", "Sorry, that code was not accepted.", "Code nicht akzeptiert.", None, "key", "any key_bad"),
    ("key_replay", "Already used.", "Schon benutzt.", None, "key_extra", "optional: key_bad replay (§12.2)"),
    ("key_expired", "Code expired.", "Code abgelaufen.", None, "key_extra", "optional: key_bad expired (§12.2)"),
    ("key_cooldown", "Please wait one minute, or use the app.", "Bitte eine Minute warten oder die App nutzen.", None,
     "key_extra", "optional: 5 failed attempts / 60 s (§12.2)"),
]


# ------------------------------------------------------------------ wav helpers (pure Python)
def read_wav(path: Path) -> tuple[list[float], int]:
    with wave.open(str(path), "rb") as wf:
        ch, sw, sr, n = wf.getnchannels(), wf.getsampwidth(), wf.getframerate(), wf.getnframes()
        raw = wf.readframes(n)
    if sw != 2:
        raise ValueError(f"{path.name}: {sw * 8}-bit, expected 16-bit")
    vals = struct.unpack(f"<{len(raw) // 2}h", raw)
    mono = [sum(vals[i:i + ch]) / ch / 32768.0 for i in range(0, len(vals), ch)]
    return mono, sr


def write_wav(path: Path, x: list[float]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    pcm = [max(-32767, min(32767, int(round(v * 32767)))) for v in x]
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(SR)
        wf.writeframes(struct.pack(f"<{len(pcm)}h", *pcm))


def trim(x: list[float], thr_db: float = -42.0, pad_s: float = 0.03) -> list[float]:
    thr = 10 ** (thr_db / 20)
    win = int(0.01 * SR)
    loud = [i for i in range(0, max(1, len(x) - win), win) if max(abs(v) for v in x[i:i + win]) > thr]
    if not loud:
        return x
    a = max(0, loud[0] - int(pad_s * SR))
    b = min(len(x), loud[-1] + win + int(pad_s * SR))
    return x[a:b]


def highpass(x: list[float], fc: float = 120.0) -> list[float]:
    """One-pole high-pass: removes rumble the 1 W speaker cannot play anyway."""
    rc = 1.0 / (2 * math.pi * fc)
    a = rc / (rc + 1.0 / SR)
    out, prev_x, prev_y = [], 0.0, 0.0
    for v in x:
        y = a * (prev_y + v - prev_x)
        out.append(y)
        prev_x, prev_y = v, y
    return out


def normalize(x: list[float], peak_db: float = -1.0) -> list[float]:
    peak = max((abs(v) for v in x), default=0.0) or 1.0
    g = (10 ** (peak_db / 20)) / peak
    return [v * g for v in x]


def fade(x: list[float], ms: float = 8.0) -> list[float]:
    n = min(len(x) // 2, int(ms / 1000 * SR))
    for i in range(n):
        g = i / n
        x[i] *= g
        x[-1 - i] *= g
    return x


def ffmpeg() -> str | None:
    return shutil.which("ffmpeg")


def to_16k_mono(src: Path, dst: Path, tempo: float = 1.0) -> None:
    ff = ffmpeg()
    if ff is None:
        raise RuntimeError("ffmpeg not found (needed for resampling / tempo)")
    af = f"atempo={tempo:.4f}" if abs(tempo - 1.0) > 1e-3 else "anull"
    subprocess.run([ff, "-y", "-hide_banner", "-loglevel", "error", "-i", str(src), "-af", af,
                    "-ar", str(SR), "-ac", "1", "-c:a", "pcm_s16le", str(dst)], check=True)


def finish(x: list[float], out: Path, tmp: Path) -> tuple[float, str]:
    """Trim + HPF + fit <= 3.0 s (ffmpeg atempo, max x1.30) + normalise + fade. -> (duration, note)."""
    x = trim(highpass(x))
    note = ""
    dur = len(x) / SR
    if dur > MAX_S - 0.02:
        factor = dur / (MAX_S - 0.06)
        if factor > 1.25:
            # never cut words off: fail loudly so the text gets shortened instead
            raise SystemExit(f"{out.name}: TOO LONG ({dur:.2f} s); shorten the text (max tempo x1.25)")
        else:
            note = f"tempo x{factor:.2f} to fit 3 s"
        a, b = tmp / "fit_in.wav", tmp / "fit_out.wav"
        write_wav(a, x)
        to_16k_mono(a, b, factor)
        x, _ = read_wav(b)
        x = x[: int((MAX_S - 0.01) * SR)]
    x = fade(normalize(x))
    write_wav(out, x)
    return len(x) / SR, note


# ------------------------------------------------------------------ sources
def sapi_batch(items: list[tuple[str, str, Path]], tmp: Path) -> str:
    """Synthesise every (id, text, out) in ONE PowerShell process. Returns the voice used."""
    ps = [
        "Add-Type -AssemblyName System.Speech",
        "$s = New-Object System.Speech.Synthesis.SpeechSynthesizer",
        "$names = $s.GetInstalledVoices() | ForEach-Object { $_.VoiceInfo.Name }",
        "$voice = $null",
    ]
    for v in EN_VOICES:
        ps.append(f"if (-not $voice -and ($names -contains '{v}')) {{ $voice = '{v}' }}")
    ps += [
        "if ($voice) { $s.SelectVoice($voice) }",
        "$s.Rate = 1",
        "$fmt = New-Object System.Speech.AudioFormat.SpeechAudioFormatInfo(16000, "
        "[System.Speech.AudioFormat.AudioBitsPerSample]::Sixteen, [System.Speech.AudioFormat.AudioChannel]::Mono)",
    ]
    for _cid, text, out in items:
        t = text.replace("'", "''")
        ps.append(f"$s.SetOutputToWaveFile('{out}', $fmt); $s.Speak('{t}')")
    ps += ["$s.SetOutputToNull(); $s.Dispose()", "Write-Output \"VOICE=$voice\""]
    script = tmp / "sapi.ps1"
    script.write_text("\n".join(ps), encoding="utf-8-sig")
    res = subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(script)],
                         capture_output=True, text=True, check=True)
    voice = next((ln.split("=", 1)[1] for ln in res.stdout.splitlines() if ln.startswith("VOICE=")), "")
    return voice or "(default SAPI voice)"


def split_legacy_de(path: Path, has_ping: bool) -> list[float] | None:
    """The v1.0 clips are '[ping] <DE> <EN>' joined with ~90 ms pauses. Return the DE segment, or None
    when the pauses are not clear (then a human records it)."""
    x, sr = read_wav(path)
    if sr != SR:
        return None
    win = int(0.01 * SR)
    env = [max(abs(v) for v in x[i:i + win]) for i in range(0, len(x) - win, win)]
    thr = 10 ** (-36 / 20)
    segs, cur = [], None
    quiet = 0
    for i, e in enumerate(env):
        if e >= thr:
            if cur is None:
                cur = [i, i]
            elif quiet >= 6:          # >= 60 ms of quiet closes a segment
                segs.append(cur)
                cur = [i, i]
            cur[1] = i
            quiet = 0
        else:
            quiet += 1
    if cur:
        segs.append(cur)
    want = 1 if has_ping else 0
    if len(segs) < want + 2:          # need [ping] + DE + EN
        return None
    a, b = segs[want]
    seg = x[a * win:(b + 1) * win]
    if not 0.35 <= len(seg) / SR <= 2.2:
        return None
    return seg


def synth_chime() -> list[float]:
    notes = [(523.25, 0.00, 0.42), (659.25, 0.14, 0.44), (783.99, 0.28, 0.52)]
    total = max(s + d for _, s, d in notes) + 0.05
    buf = [0.0] * int(total * SR)
    for f, s, d in notes:
        i0, n, att = int(s * SR), int(d * SR), int(0.012 * SR)
        for k in range(n):
            t = k / SR
            env = k / att if k < att else math.exp(-5.2 * (t - 0.012) / max(0.08, d))
            buf[i0 + k] += env * (0.70 * math.sin(2 * math.pi * f * t) + 0.22 * math.sin(4 * math.pi * f * t)
                                  + 0.08 * math.sin(6 * math.pi * f * t))
    return buf


# ------------------------------------------------------------------ C header (v1.0 struct, EN default)
def write_header(entries: list[tuple[str, Path]]) -> int:
    L = [
        "/* AUTO-GENERATED by demo/audio/build_clips.py (v1.2). DO NOT EDIT BY HAND.",
        " * 16 kHz, 16-bit signed PCM, mono, <= 3.0 s each, const (XIP flash .rodata).",
        " * \"<clip>\" = English (offline Windows SAPI), \"<clip>_de\" = German where a recording exists.",
        " * handover_audio_find(\"lent\") keeps working as in v1.0. key_handback is spoken without the time. */",
        "#ifndef HANDOVER_AUDIO_CLIPS_H",
        "#define HANDOVER_AUDIO_CLIPS_H",
        "",
        "#include <stddef.h>",
        "#include <stdint.h>",
        "#include <string.h>",
        "",
        "#define HANDOVER_AUDIO_SAMPLE_RATE_HZ  (16000u)",
        "#define HANDOVER_AUDIO_CHANNELS        (1u)",
        "#define HANDOVER_AUDIO_BITS_PER_SAMPLE (16u)",
        "",
    ]
    table, total = [], 0
    for name, path in entries:
        with wave.open(str(path), "rb") as wf:
            assert (wf.getnchannels(), wf.getsampwidth(), wf.getframerate()) == (1, 2, SR), path
            frames = wf.readframes(wf.getnframes())
        s = struct.unpack(f"<{len(frames) // 2}h", frames)
        ms = int(round(len(s) * 1000 / SR))
        total += len(s) * 2
        ident = name.replace("-", "_")
        L.append(f"/* {name}: {ms} ms, {len(s)} samples */")
        L.append(f"static const int16_t handover_clip_{ident}_pcm[{len(s)}] = {{")
        for i in range(0, len(s), 16):
            L.append("    " + ", ".join(str(v) for v in s[i:i + 16]) + ",")
        L += ["};", ""]
        table.append(f'    {{ "{name}", handover_clip_{ident}_pcm, {len(s)}u, {ms}u }},')
    L += [
        "typedef struct {",
        "    const char    *name;",
        "    const int16_t *pcm;",
        "    uint32_t       sample_count;",
        "    uint16_t       duration_ms;",
        "} handover_audio_clip_t;",
        "",
        f"#define HANDOVER_AUDIO_CLIP_COUNT ({len(entries)}u)",
        f"#define HANDOVER_AUDIO_TOTAL_BYTES ({total}u)",
        "",
        "static const handover_audio_clip_t handover_audio_clips[HANDOVER_AUDIO_CLIP_COUNT] = {",
        *table,
        "};",
        "",
        "static inline const handover_audio_clip_t *handover_audio_find(const char *clip_name) {",
        "    if (!clip_name) return NULL;",
        "    for (size_t i = 0; i < HANDOVER_AUDIO_CLIP_COUNT; ++i) {",
        "        if (strcmp(handover_audio_clips[i].name, clip_name) == 0) return &handover_audio_clips[i];",
        "    }",
        "    return NULL;",
        "}",
        "",
        "#endif /* HANDOVER_AUDIO_CLIPS_H */",
        "",
    ]
    (AUDIO / "handover_audio_clips.h").write_text("\n".join(L), encoding="utf-8")
    return total


def write_recording_script(manifest: dict) -> None:
    missing = [m for m in manifest["clips"] if m["de"]["source"] == "missing"]
    legacy = [m for m in manifest["clips"] if m["de"]["source"].startswith("legacy")]
    L = [
        "# Audio clips: what a human still has to record (DE)",
        "",
        f"Generated by `demo/audio/build_clips.py` on this laptop. EN clips are synthesised **offline** with Windows SAPI "
        f"(`{manifest['en_voice']}`). **No German SAPI voice is installed**, so the German clips below need a human voice "
        "(Christo or the teammate). Until then the board plays the EN clip (`handover_audio_find(\"<clip>\")`).",
        "",
        "## How to record (5 minutes, any phone or laptop)",
        "1. Quiet room, phone ~20 cm from the mouth, normal speaking pace, a short pause before and after.",
        "2. Save each take as `demo/audio/recordings/de/<clip>.wav` (any sample rate or channel count; m4a/mp3 also work "
        "if you name it `<clip>.wav` after converting, or put the file there and run `ffmpeg -i in.m4a <clip>.wav`).",
        "3. Run `.\\.venv\\Scripts\\python demo\\audio\\build_clips.py`. It trims, filters, normalises, fits each take to "
        "≤ 3.0 s at 16 kHz mono, and rebuilds `handover_audio_clips.h` with `<clip>_de` entries.",
        "4. Each spoken line must fit 3 s. If the script reports `TOO LONG`, say it a little faster.",
        "",
        "## Lines to record (German)",
        "",
        "| Clip | Say (DE) | When the board plays it |",
        "|---|---|---|",
    ]
    for m in missing:
        L.append(f"| `{m['id']}` | {m['de']['text']} | {m['note']} |")
    if legacy:
        L += [
            "",
            "## Already usable (re-record only if you want one consistent voice)",
            "These DE clips were split from the v1.0 recordings (de-AT neural voice, generated online on Fri 20:02 by the "
            "previous build). Their wording still matches v1.2 closely enough:",
            "",
            "| Clip | v1.0 recording says | v1.2 text |",
            "|---|---|---|",
        ]
        for m in legacy:
            L.append(f"| `{m['id']}` | {m['de']['legacy_text']} | {m['de']['text']} |")
    L += ["", "## English (done, offline)", "", "| Clip | Text | Duration |", "|---|---|---|"]
    for m in manifest["clips"]:
        if m["en"]["text"]:
            L.append(f"| `{m['id']}` | {m['en']['text']} | {m['en']['duration_s']:.2f} s{(' · ' + m['en']['note']) if m['en']['note'] else ''} |")
    L += ["", "`chime` is synthesised (C5-E5-G5), language-neutral. It is **not** the Sound Key (the key is 1.0–2.6 kHz FSK, rendered by the backend)."]
    (AUDIO / "RECORDING_SCRIPT.md").write_text("\n".join(L) + "\n", encoding="utf-8")


def main() -> int:
    EN_DIR.mkdir(exist_ok=True)
    DE_DIR.mkdir(exist_ok=True)
    manifest: dict = {"sample_rate": SR, "max_s": MAX_S, "clips": []}
    with tempfile.TemporaryDirectory() as tdir:
        tmp = Path(tdir)
        raw = [(cid, en, tmp / f"{cid}_en_raw.wav") for cid, en, *_ in CLIPS if en]
        manifest["en_voice"] = sapi_batch(raw, tmp)
        for cid, en, de, legacy_de, group, note in CLIPS:
            entry = {"id": cid, "group": group, "note": note}
            if cid == "chime":
                x = synth_chime()
                d, _ = finish(x, EN_DIR / "chime.wav", tmp)
                shutil.copyfile(EN_DIR / "chime.wav", DE_DIR / "chime.wav")
                entry["en"] = {"text": None, "source": "synthesised", "duration_s": d, "note": ""}
                entry["de"] = {"text": None, "source": "synthesised", "duration_s": d}
                manifest["clips"].append(entry)
                continue
            x, sr = read_wav(tmp / f"{cid}_en_raw.wav")
            assert sr == SR
            d, n = finish(x, EN_DIR / f"{cid}.wav", tmp)
            entry["en"] = {"text": en, "source": f"SAPI {manifest['en_voice']} (offline)", "duration_s": round(d, 3), "note": n}

            de_entry = {"text": de, "source": "missing", "duration_s": None}
            rec = REC_DIR / f"{cid}.wav"
            leg = AUDIO / "legacy_v1_0" / f"{cid}.wav"
            if rec.is_file():
                conv = tmp / f"{cid}_de_rec.wav"
                to_16k_mono(rec, conv)
                xd, _ = read_wav(conv)
                dd, nd = finish(xd, DE_DIR / f"{cid}.wav", tmp)
                de_entry.update(source="human recording", duration_s=round(dd, 3), note=nd)
            elif legacy_de and leg.is_file():
                part = split_legacy_de(leg, has_ping=cid in ("return_notice", "check_desk_window", "check_desk_center"))
                if part:
                    dd, nd = finish(part, DE_DIR / f"{cid}.wav", tmp)
                    de_entry.update(source="legacy v1.0 de-AT split", duration_s=round(dd, 3), note=nd, legacy_text=legacy_de)
            if de_entry["source"] == "missing" and (DE_DIR / f"{cid}.wav").exists():
                (DE_DIR / f"{cid}.wav").unlink()  # never ship a stale DE clip with old wording
            entry["de"] = de_entry
            manifest["clips"].append(entry)

    entries = []
    for m in manifest["clips"]:
        entries.append((m["id"], EN_DIR / f"{m['id']}.wav"))
        if m["id"] != "chime" and m["de"]["source"] != "missing":
            entries.append((f"{m['id']}_de", DE_DIR / f"{m['id']}.wav"))
    total = write_header(entries)
    manifest["header_bytes"] = total
    (AUDIO / "clips_manifest.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")
    write_recording_script(manifest)

    bad = 0
    for m in manifest["clips"]:
        for lang in ("en", "de"):
            p = (EN_DIR if lang == "en" else DE_DIR) / f"{m['id']}.wav"
            if not p.exists():
                continue
            with wave.open(str(p), "rb") as wf:
                fmt = (wf.getframerate(), wf.getnchannels(), wf.getsampwidth())
                dur = wf.getnframes() / wf.getframerate()
            ok = fmt == (SR, 1, 2) and dur <= MAX_S
            bad += not ok
            print(f"{'OK ' if ok else 'BAD'} {lang}/{m['id']:<18} {dur:4.2f} s {fmt}  {m[lang].get('source', '')} {m[lang].get('note', '') or ''}")
    missing = [m["id"] for m in manifest["clips"] if m["de"]["source"] == "missing"]
    print(f"EN voice: {manifest['en_voice']}; header {total / 1024:.0f} KB; DE missing ({len(missing)}): {', '.join(missing)}")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
