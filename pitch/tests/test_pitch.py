"""Claims-and-structure linter for the HANDOVER pitch materials (v1.2).

Heuristic guard, not a proof. It catches banned claims (BLUEPRINT §0, CONTRACTS §12.1,
demo/CHOREOGRAPHY.md §7), board claims that are not gated while MORNING_REPORT.md says nothing has
run on the E84, spoken lines that don't fit their beat, drift from the v1.2 stage script
(demo/CHOREOGRAPHY.md), missing Q&A topics and invented protocol identifiers. It also replays the
CHOREOGRAPHY beats through the v1.2 reference policy in sim/ (read-only), with a real Sound Key chime
rendered and decoded by soundkey/py/codec.py (the PUBLIC test key). Run:
    .\\.venv\\Scripts\\python -m pytest pitch -q -rw
"""
from __future__ import annotations

import ast
import re
import warnings
from collections import defaultdict, deque
from functools import lru_cache
from pathlib import Path

import pytest

PITCH_DIR = Path(__file__).resolve().parents[1]
ROOT = PITCH_DIR.parent
CONTRACTS = ROOT / "01_plan" / "CONTRACTS.md"
BLUEPRINT = ROOT / "01_plan" / "BLUEPRINT.md"
CHOREO = ROOT / "demo" / "CHOREOGRAPHY.md"
MORNING = ROOT / "MORNING_REPORT.md"
DESIGN_SPEC = ROOT / "design" / "door_card_spec.md"
BACKEND_PROTOCOL = ROOT / "backend" / "protocol.py"
WEB_DIR = ROOT / "web"

MD_FILES = ["PITCH.md", "QA.md", "SLIDES.md", "REHEARSAL.md", "README.md"]
MAX_WORDS_PER_SECOND = 2.6  # ~156 wpm: the ceiling for clear stage speech

# --- banned claims (BLUEPRINT §0, CONTRACTS §12.1/§12.4, CHOREOGRAPHY §7, the v1.0 PLAN §9) --------
OBJECTS = r"(?:umbrella|keys?|bottle|phone|earbuds?|laptop|bag|wallet|charger|id card)s?"
BANNED = {
    "head/people count": r"head\s*-?\s*counts?|people[- ]counts?|count(?:s|ing)?\s+(?:the\s+)?(?:people|heads|persons|students)|how many (?:people|students|persons)|\b\d+\s+(?:people|persons|students)\s+(?:are\s+)?(?:in|inside|present|detected)\b|rough count|blob",
    "object naming": rf"\b(?:detect\w*|recogni[sz]\w*|identif\w*|classif\w*|spots?|sees?)\s+(?:an?\s+|the\s+|your\s+|her\s+|his\s+|their\s+)?{OBJECTS}\b|object (?:detection|recognition|names?|naming|classification)",
    "desk overclaim": r"\bforg[eo]t(?:ten)?\b|lost[- ]items? detect\w*",
    "Sound Key overclaim": r"\bencrypt\w*|proof of identity|identity proof|certified (?:presence|access)|proof of presence|presence proof",
    "signing/attestation": r"\bsign(?:ed|ing|atures?)\b|attest\w*|tamper[- ]?proof",
    "CO2/HVAC": r"\bco2\b|co₂|carbon|\bhvac\b|emissions?",
    "energy savings": r"energy[- ]sav\w*|\bkwh\b|saves?\s+\d|\d+\s?(?:%|percent)\s+(?:less|lower|energy|power|saving)",
    "utilisation overclaim": r"fewer rooms",
    "image export overclaim": r"no (?:raw )?(?:video|image|images|imagery|frames?|pixels?) (?:ever )?(?:leaves?|is sent|are sent)|never leaves the board|only an integer",
    "lost-state overclaim": r"no lost state|nobody loses|never loses",
    "absolutes": r"100\s?%|guarantee[sd]?|zero fake|proof of privacy|privacy[- ]proof|\bcompliant\b|\binstant(?:ly)?\b|within (?:a |one |\d+ )?(?:few )?seconds?",
    "voice control": r"\bvoice[- ](?:control\w*|commands?|requests?|assistant)",
    "emotion recognition": r"emotion",
    "price/BOM": r"[€$]\s?\d|\bBOM\b|bill of materials",
}
BANNED_RX = {k: re.compile(v, re.IGNORECASE) for k, v in BANNED.items()}
NEGATION_RX = re.compile(
    r"\b(?:no|not|never|none|nothing|don['’]t|doesn['’]t|didn['’]t|won['’]t|isn['’]t|aren['’]t|wasn['’]t|"
    r"can['’]t|cannot|without|nor|neither|limitation|next steps?|instead|rather than|avoid|ban|bans|banned|"
    r"clear of|refuses?|refused|unless)\b",
    re.IGNORECASE,
)
# Categories that are themselves phrased as negations or absolutes: a "no"/"not" in the
# sentence does not excuse them. They may appear only in meta lines that list banned phrases.
ALWAYS_BANNED = {"image export overclaim", "absolutes", "lost-state overclaim"}
META_RX = re.compile(r"never (?:say|claim)|banned claims|banned phrases", re.IGNORECASE)


def unexcused_hits(unit: str) -> list[str]:
    hits = []
    for label, rx in BANNED_RX.items():
        if not rx.search(unit):
            continue
        if label in ALWAYS_BANNED:
            if not META_RX.search(unit):
                hits.append(label)
        elif not NEGATION_RX.search(unit):
            hits.append(label)
    return hits


# --- honesty gates (PITCH §0) ----------------------------------------------------------------------
# A spoken line is `> **CHRISTO:** "..."`, `> **CHRISTO [KEY]:** "..."` (said only if gate KEY passed)
# or `> **ALT [KEY failed]:** "..."` (said instead, when the gate failed).
SPEAKER_RX = re.compile(r"^>\s*\*\*(CHRISTO|TEAMMATE|ALT)(?:\s*\[([^\]]+)\])?[^*:]*:?\*\*:?\s*(.*)$")
GATE_TAG_RX = re.compile(r"^\|\s*`\[([A-Z]+)\]`\s*\|", re.MULTILINE)
# a spoken line that says something ran or was checked on the board must carry a gate
BOARD_CLAIM_RX = re.compile(r"\bon (?:the )?(?:chip|board)\b|on-chip|on-device|\bran on\b|\bverified\b|Ethos|\bU55\b|\bNPU\b|\bcrypto\b",
                            re.IGNORECASE)
# written text: "verified/ran/tested ... on the board" needs a negation, a placeholder or a gate
VERIFIED_ON_BOARD_RX = re.compile(
    r"\b(?:verified|ran|runs|tested|measured|passed|works|worked|proven|confirmed)\b[^.;:]{0,50}?"
    r"(?:\bon (?:the |our |a |real )?(?:E84|board|chip|hardware|kit)\b|\bon-board\b|\bon-chip\b|\bin the Live Lab\b)",
    re.IGNORECASE)
GATE_MARK_RX = re.compile(r"\[(?:KEY|DESK|REL|AUDIO|BOARD|EGG)\]|\bonly if\b|\bif (?:Slot|the gate|it passed)|\bafter Slot\b")
NOTHING_RAN_RX = re.compile(r"Nothing has run on real hardware yet|nothing in this repository has run on an E84", re.IGNORECASE)

PLACEHOLDER_RX = re.compile(r"\[\[(MEASURED|RESULT): [^\]]+\]\]")
MEASURED_UNIT_RX = re.compile(r"\b\d+(?:\.\d+)?\s?(?:ms|mW|mA|µA|uA|kWh|fps)\b", re.IGNORECASE)
EMOJI_RX = re.compile("[\U0001F300-\U0001FAFF\U0001F000-\U0001F2FF☀-➿️]")
ABBREV = ["e.g.", "i.e.", "vs.", "etc.", "Art.", "approx.", "No.", "Fig."]
PAUSE_RX = re.compile(r"\*\(Pause (\d+) s")


def read(name: str) -> str:
    return (PITCH_DIR / name).read_text(encoding="utf-8")


def strip_code_blocks(text: str) -> str:
    return re.sub(r"```.*?```", "", text, flags=re.DOTALL)


def split_sentences(text: str) -> list[str]:
    t = text
    for a in ABBREV:
        t = t.replace(a, a.replace(".", "․"))
    parts = re.split(r"(?<=[.!?])\s+|(?<=[.!?][\"')\]”])\s+", t.strip())
    return [p for p in parts if re.search(r"[A-Za-z0-9]", p)]


def spoken(text: str) -> list[dict]:
    """Every spoken line: who, gate (None = always said), alt (True = a fallback line), text."""
    out = []
    for line in text.splitlines():
        m = SPEAKER_RX.match(line.strip())
        if m:
            tag = (m.group(2) or "").strip()
            out.append({"who": m.group(1), "gate": tag.split()[0].rstrip(",") if tag else None,
                        "tag": tag, "alt": m.group(1) == "ALT", "text": m.group(3)})
    return out


def word_count(text: str) -> int:
    return sum(1 for tok in text.split() if re.search(r"[A-Za-z0-9]", tok))


def to_seconds(mmss: str) -> int:
    m, s = mmss.split(":")
    return int(m) * 60 + int(s)


def fmt(sec: int) -> str:
    return f"{sec // 60}:{sec % 60:02d}"


def sections(text: str) -> dict[str, str]:
    """Split on level-2 headings: {'1': body, ...} keyed by the leading number or the title."""
    out: dict[str, str] = {}
    for m in re.finditer(r"^## (.+?)\n(.*?)(?=^## |\Z)", text, flags=re.MULTILINE | re.DOTALL):
        title = m.group(1).strip()
        key = title.split(".")[0] if re.match(r"^\d+\.", title) else title
        out[key] = m.group(2)
    return out


BEAT_RX = re.compile(r"^### (\d+:\d{2})\s*[–-]\s*(\d+:\d{2})\s*·\s*(.+?)\n(.*?)(?=^### |\Z)", re.MULTILINE | re.DOTALL)


def beats(section_text: str) -> list[dict]:
    return [
        {"start": to_seconds(m.group(1)), "end": to_seconds(m.group(2)), "title": m.group(3).strip(), "body": m.group(4)}
        for m in BEAT_RX.finditer(section_text)
    ]


def norm_umlaut(s: str) -> str:
    for a, b in (("Ä", "AE"), ("Ö", "OE"), ("Ü", "UE"), ("ä", "ae"), ("ö", "oe"), ("ü", "ue")):
        s = s.replace(a, b)
    return s


def units_of(text: str):
    """Table rows as whole units, every other line split into sentences (code blocks removed)."""
    for line in strip_code_blocks(text).splitlines():
        for unit in ([line] if line.lstrip().startswith("|") else split_sentences(line)):
            yield unit


# --- demo/CHOREOGRAPHY.md, the v1.2 source of truth for the stage script ----------------------------
def _choreo() -> str:
    if not CHOREO.exists():
        pytest.skip("demo/CHOREOGRAPHY.md not present")
    return CHOREO.read_text(encoding="utf-8")


def choreo_beats() -> list[dict]:
    """[{n, title, start, end, rows: {m:ss: row text}}] for Beat 1..3, then the Close."""
    text = _choreo()
    heads = list(re.finditer(r'^### Beat (\d) · "(.+?)" \((\d+:\d{2})–(\d+:\d{2})\)', text, re.MULTILINE))
    out = []
    for i, h in enumerate(heads):
        stop = heads[i + 1].start() if i + 1 < len(heads) else text.find("### Close")
        body = text[h.end():stop]
        rows = {m.group(1): m.group(0) for m in re.finditer(r"^\| (\d+:\d{2}) \|.*$", body, re.MULTILINE)}
        out.append({"n": int(h.group(1)), "title": h.group(2), "start": to_seconds(h.group(3)),
                    "end": to_seconds(h.group(4)), "rows": rows})
    assert len(out) == 3, "CHOREOGRAPHY must have Beat 1..3"
    return out


def choreo_close() -> tuple[int, int, str]:
    text = _choreo()
    m = re.search(r"^### Close \((\d+:\d{2})–(\d+:\d{2})\)\n(.*?)(?=^### )", text, re.MULTILINE | re.DOTALL)
    assert m, "CHOREOGRAPHY Close heading not found"
    return to_seconds(m.group(1)), to_seconds(m.group(2)), m.group(3)


def choreo_rows() -> dict[str, str]:
    rows: dict[str, str] = {}
    for b in choreo_beats():
        rows.update(b["rows"])
    return rows


def choreo_preflight() -> dict[str, str]:
    text = _choreo()
    return {m.group(1): m.group(0) for m in re.finditer(r"^\| (T−\d+:\d{2}) \|.*$", text, re.MULTILINE)}


def choreo_say_lists() -> tuple[list[str], list[str]]:
    text = _choreo()
    say = re.search(r"^- \*\*Say:\*\*(.*)$", text, re.MULTILINE)
    never = re.search(r"^- \*\*Never say:\*\*(.*)$", text, re.MULTILINE)
    assert say and never, "CHOREOGRAPHY §7 Say / Never say lines not found"
    return re.findall(r'"([^"]+)"', say.group(1)), re.findall(r'"([^"]+)"', never.group(1))


def choreo_say_out_loud() -> list[str]:
    m = re.search(r"^- Say out loud:(.*)$", _choreo(), re.MULTILINE)
    assert m, "CHOREOGRAPHY close 'Say out loud' line not found"
    return re.findall(r'\*\*"([^"]+)"\*\*', m.group(1))


# --- files -------------------------------------------------------------------
@pytest.mark.parametrize("name", MD_FILES + ["requirements.txt"])
def test_files_exist_and_nonempty(name):
    p = PITCH_DIR / name
    assert p.is_file(), f"missing {name}"
    assert p.read_text(encoding="utf-8").strip(), f"empty {name}"


def test_requirements_pinned():
    for line in read("requirements.txt").splitlines():
        if line.strip() and not line.startswith("#"):
            assert re.match(r"^[A-Za-z0-9_.\-]+==\d", line.strip()), f"unpinned: {line}"


# --- honesty -----------------------------------------------------------------
@pytest.mark.parametrize("name", MD_FILES)
def test_spoken_lines_have_no_banned_terms(name):
    hits = []
    for s in spoken(read(name)):
        for label, rx in BANNED_RX.items():
            if rx.search(s["text"]):
                hits.append(f"{s['who']}: [{label}] {s['text']}")
    assert not hits, "banned terms in spoken lines:\n" + "\n".join(hits)


@pytest.mark.parametrize("name", MD_FILES)
def test_banned_terms_elsewhere_only_negated(name):
    hits = [f"[{label}] {unit.strip()}" for unit in units_of(read(name)) for label in unexcused_hits(unit)]
    assert not hits, "un-negated banned claims:\n" + "\n".join(hits)


def test_choreography_never_say_phrases_are_never_spoken():
    """CHOREOGRAPHY §7 'Never say' (parsed live): never in a spoken line; elsewhere only negated or in a
    meta line that lists them."""
    _, never = choreo_say_lists()
    assert never, "no Never-say phrases parsed"
    hits = []
    for name in MD_FILES:
        for s in spoken(read(name)):
            hits += [f"{name} spoken: {p!r} in {s['text']}" for p in never if p.lower() in s["text"].lower()]
        for unit in units_of(read(name)):
            for p in never:
                if p.lower() in unit.lower() and not (META_RX.search(unit) or NEGATION_RX.search(unit)):
                    hits.append(f"{name}: {p!r} in {unit.strip()}")
    assert not hits, "\n".join(hits)


def test_choreography_say_phrases_are_used():
    """Every CHOREOGRAPHY §7 'Say' phrase appears in the script, the Q&A or the slides."""
    say, _ = choreo_say_lists()
    corpus = " ".join(read(n) for n in ("PITCH.md", "QA.md", "SLIDES.md")).lower()
    missing = [p for p in say if p.lower() not in corpus]
    assert say and not missing, f"CHOREOGRAPHY §7 Say phrases missing: {missing}"


def test_say_out_loud_phrases_in_spoken_lines():
    """The close's 'Say out loud' phrases (on-device AI on the Ethos-U55 NPU, our firmware sends no
    images) are in a spoken, non-fallback line of PITCH.md."""
    phrases = choreo_say_out_loud()
    lines = " ".join(s["text"] for s in spoken(read("PITCH.md")) if not s["alt"]).lower()
    missing = [p for p in phrases if p.lower() not in lines]
    assert phrases and not missing, f"not said out loud: {missing}"


def test_approved_wording_present():
    pitch = read("PITCH.md")
    lines = " ".join(s["text"] for s in spoken(pitch) if not s["alt"])
    assert "one-time code" in lines and "each code works once" in lines
    assert re.search(r"didn't cancel him: it lent", lines)
    assert "Nothing becomes lost property until a person confirms it" in lines
    assert "Please check the window desk" in pitch
    assert re.search(r"no change detected in checked zones", pitch, re.IGNORECASE)
    qa_slides = read("QA.md") + read("SLIDES.md")
    for phrase in ("exports no camera imagery over its message channel",   # BLUEPRINT §0.8
                   "authenticated acoustic check-in",                       # CONTRACTS §12.1
                   "recovers to the last confirmed state"):                 # CONTRACTS §12.4
        assert phrase in qa_slides, phrase


@pytest.mark.parametrize("name", MD_FILES)
def test_no_unattributed_measurements(name):
    """A number with a measurement unit must say where it was measured (or be a placeholder)."""
    bad = []
    for line in strip_code_blocks(read(name)).splitlines():
        if MEASURED_UNIT_RX.search(line) and not re.search(r"measured|recorded|\blog\b|csv", line, re.IGNORECASE):
            bad.append(line.strip())
    assert not bad, "numbers without a measurement source:\n" + "\n".join(bad)


@pytest.mark.parametrize("name", MD_FILES)
def test_no_emoji(name):
    found = EMOJI_RX.findall(read(name))
    assert not found, f"emoji found: {found}"


@pytest.mark.parametrize("name", MD_FILES)
def test_no_secrets(name):
    text = read(name)
    assert not re.search(r"(?i)(password|passwd|secret|api[_-]?key|token)\s*[:=]\s*['\"]?[A-Za-z0-9_\-]{12,}", text)
    assert not re.search(r"BRIDGE_TOKEN\s*=\s*\S+", text)
    assert not re.search(r"SOUNDKEY_ROOM_KEY_HEX\s*=\s*\S+", text)
    assert not re.search(r"\b[0-9a-f]{64}\b", text), "a 64-hex string (a room key?) in the pitch materials"


def test_placeholders_well_formed_and_reported():
    pending = []
    for name in MD_FILES:
        text = read(name)
        for m in re.finditer(r"\[\[[^\]]*\]\]", text):
            references = ("[[MEASURED: ...]]", "[[RESULT: ...]]", "[[MEASURED]]", "[[RESULT]]")
            assert PLACEHOLDER_RX.fullmatch(m.group(0)) or m.group(0) in references, m.group(0)
            if name in ("PITCH.md", "QA.md", "SLIDES.md") and m.group(0) not in references:
                pending.append(f"{name}: {m.group(0)}")
    if pending:
        warnings.warn(UserWarning(f"{len(pending)} unfilled placeholders (fill from real logs or delete): " + "; ".join(pending)))


def _nothing_ran_on_the_board() -> bool:
    return MORNING.exists() and bool(NOTHING_RAN_RX.search(MORNING.read_text(encoding="utf-8")))


@pytest.mark.parametrize("name", MD_FILES)
def test_no_ungated_board_verification_claims(name):
    """While MORNING_REPORT.md says nothing has run on the E84, written text may say something was
    verified/ran/passed on the board only negated, as a placeholder, or behind a gate."""
    if not _nothing_ran_on_the_board():
        pytest.skip("MORNING_REPORT.md no longer says that nothing has run on the board")
    bad = []
    for unit in units_of(read(name)):
        if SPEAKER_RX.match(unit.strip()):
            continue                                     # spoken lines: test_board_claims_in_spoken_lines_are_gated
        if VERIFIED_ON_BOARD_RX.search(unit) and not (NEGATION_RX.search(unit) or PLACEHOLDER_RX.search(unit)
                                                      or GATE_MARK_RX.search(unit) or META_RX.search(unit)):
            bad.append(unit.strip())
    assert not bad, "board claims without a gate, negation or placeholder:\n" + "\n".join(bad)


def _gates() -> set[str]:
    return set(GATE_TAG_RX.findall(_pitch_sections()["0"]))


def test_gate_table_lists_the_slot_criteria():
    gates = _gates()
    assert {"KEY", "DESK", "REL", "AUDIO", "BOARD", "EGG"} <= gates, gates
    table = _pitch_sections()["0"]
    for g in gates:
        row = re.search(rf"^\|\s*`\[{g}\]`.*$", table, re.MULTILINE).group(0)
        assert PLACEHOLDER_RX.search(row), f"gate {g} needs a [[RESULT: ...]] until the slot fills it"


def test_board_claims_in_spoken_lines_are_gated():
    """Nothing has run on the E84: every spoken claim that something ran or was checked on the board
    carries a gate; ALT lines are the honest fallbacks and name a defined gate."""
    gates = _gates()
    bad = []
    for name in ("PITCH.md", "REHEARSAL.md"):
        for s in spoken(read(name)):
            if s["gate"] is not None and s["gate"] not in gates:
                bad.append(f"{name}: unknown gate [{s['tag']}] in {s['text']}")
            if s["alt"] and s["gate"] is None:
                bad.append(f"{name}: ALT line without a gate: {s['text']}")
            if not s["alt"] and s["gate"] is None and BOARD_CLAIM_RX.search(s["text"]):
                bad.append(f"{name}: ungated board claim: {s['text']}")
    assert not bad, "\n".join(bad)


def test_every_gated_line_has_a_fallback():
    for sec in ("1", "2"):
        for b in beats(_pitch_sections()[sec]):
            lines = spoken(b["body"])
            alts = {s["gate"] for s in lines if s["alt"]}
            for s in lines:
                if s["gate"] and not s["alt"]:
                    assert s["gate"] in alts, f"'{b['title']}': [{s['gate']}] line has no ALT [{s['gate']} ...]"
    egg = spoken(_pitch_sections()["3"])
    assert any(s["gate"] == "EGG" and not s["alt"] for s in egg) and any(s["gate"] == "EGG" and s["alt"] for s in egg)


# --- PITCH.md structure + timing ---------------------------------------------
def _pitch_sections():
    s = sections(read("PITCH.md"))
    assert {"0", "1", "2", "3"} <= set(s), f"PITCH.md needs sections 0/1/2/3, found {list(s)}"
    return s


def test_demo_and_close_bounds_match_choreography():
    """Section 1 = Beat 1 start .. Beat 3 end, section 2 = the CHOREOGRAPHY Close; contiguous beats."""
    cb = choreo_beats()
    c0, c1, _ = choreo_close()
    for key, start, end in (("1", cb[0]["start"], cb[-1]["end"]), ("2", c0, c1)):
        bs = beats(_pitch_sections()[key])
        assert bs, f"no beats in section {key}"
        assert bs[0]["start"] == start and bs[-1]["end"] == end, (key, bs[0]["start"], bs[-1]["end"])
        for a, b in zip(bs, bs[1:]):
            assert a["end"] == b["start"], f"gap/overlap between '{a['title']}' and '{b['title']}'"
            assert a["end"] > a["start"]


def test_beats_follow_the_choreography_rows():
    """Each CHOREOGRAPHY beat = the PITCH sub-beats titled 'Beat N', starting exactly at its row times."""
    ours = beats(_pitch_sections()["1"])
    for cb in choreo_beats():
        mine = [b for b in ours if re.match(rf"Beat {cb['n']}\b", b["title"])]
        assert mine, f"no PITCH beats titled 'Beat {cb['n']}'"
        assert (mine[0]["start"], mine[-1]["end"]) == (cb["start"], cb["end"]), (cb["n"], mine[0]["start"], mine[-1]["end"])
        assert sorted(fmt(b["start"]) for b in mine) == sorted(cb["rows"]), \
            f"Beat {cb['n']}: PITCH starts {[fmt(b['start']) for b in mine]} vs CHOREOGRAPHY rows {sorted(cb['rows'])}"


# what CHOREOGRAPHY says to click or do at each row, which the PITCH beat starting there must repeat
ACTION_CUES = {"0:00": "Cam 2", "0:12": "I'm here", "0:35": "Play the last chime again",
               "0:45": "Play an expired chime", "1:00": "I've left", "1:20": "takes the umbrella",
               "1:40": "Staff tab", "1:50": "Set clock", "2:20": "Demo inbox", "2:25": "Release"}


@pytest.mark.parametrize("mark", ACTION_CUES)
def test_action_cues_match_the_choreography(mark):
    needle = ACTION_CUES[mark]
    row = choreo_rows().get(mark)
    assert row and needle.lower() in row.lower(), f"CHOREOGRAPHY row {mark} no longer says {needle!r}: {row}"
    b = next((x for x in beats(_pitch_sections()["1"]) if fmt(x["start"]) == mark), None)
    assert b, f"no PITCH beat starts at {mark}"
    do = re.search(r"\*\*Do:\*\*(.*)", b["body"]).group(1)
    assert needle.lower() in do.lower(), f"PITCH {mark} **Do:** lacks {needle!r}: {do}"


def _budget(b: dict) -> tuple[float, float]:
    pause = sum(int(p) for p in PAUSE_RX.findall(b["body"]))
    dur = b["end"] - b["start"]
    return (dur - pause) * MAX_WORDS_PER_SECOND, dur * MAX_WORDS_PER_SECOND


@pytest.mark.parametrize("key", ["1", "2"])
def test_spoken_words_fit_each_beat(key):
    """Main path: every non-ALT line (pauses for the board subtracted). Each fallback path: the
    ungated lines plus that one ALT line."""
    for b in beats(_pitch_sections()[key]):
        lines = spoken(b["body"])
        base = sum(word_count(s["text"]) for s in lines if not s["alt"] and s["gate"] is None)
        main = base + sum(word_count(s["text"]) for s in lines if not s["alt"] and s["gate"] is not None)
        main_limit, alt_limit = _budget(b)
        assert main <= main_limit, f"'{b['title']}': {main} words > {main_limit:.0f} allowed"
        for s in lines:
            if s["alt"]:
                assert base + word_count(s["text"]) <= alt_limit, f"'{b['title']}' ALT [{s['tag']}] too long"


def test_demo_beats_have_do_expect_and_speech():
    for b in beats(_pitch_sections()["1"]):
        assert "**Do:**" in b["body"] and "**Expect:**" in b["body"], b["title"]
        assert any(not s["alt"] for s in spoken(b["body"])), f"'{b['title']}' has no spoken line"


def test_demo_uses_v12_controls_and_actor_cues():
    full = _pitch_sections()["1"]
    for needle in ("BTN2", "I'm here without sound", "Door heard the last chime", "Desk checked", "Mira",
                   "umbrella", "Booker tab", "Demo inbox", "GET", "POST", "×20"):
        assert needle in full, needle
    assert "×1 " in _pitch_sections()["0"] and "TEAMMATE" in read("PITCH.md")


def test_criteria_close_has_three_lines_with_evidence():
    close = _pitch_sections()["2"]
    titles = [b["title"] for b in beats(close)]
    for crit in ("Creativity", "User interaction", "Use of the board"):
        b = next((x for x in beats(close) if x["title"] == crit), None)
        assert b, f"missing criterion '{crit}' in {titles}"
        assert "**Line:**" in b["body"] and "**Evidence:**" in b["body"], crit
        assert spoken(b["body"]), crit


def test_close_speakers_match_the_choreography():
    """CHOREOGRAPHY: Creativity (Christo), Interaction (teammate), Board (Christo)."""
    _, _, body = choreo_close()
    names = {"Creativity": "Creativity", "Interaction": "User interaction", "Board": "Use of the board"}
    want = {names[k]: who.upper() for k, who in re.findall(r"\*\*(Creativity|Interaction|Board) \((\w+)\):\*\*", body)}
    assert set(want) == set(names.values()), want
    for b in beats(_pitch_sections()["2"]):
        whos = {s["who"] for s in spoken(b["body"]) if not s["alt"]}
        assert whos == {want[b["title"]]}, f"'{b['title']}' spoken by {whos}, CHOREOGRAPHY says {want[b['title']]}"


CRITERIA_KEYWORDS = {  # the CHOREOGRAPHY close lines
    "Creativity": [r"\blend\b", r"cancel", r"authenticated acoustic check-in", r"at the door"],
    "User interaction": [r"nothing to do", r"one action", r"awkward conversation"],
    "Use of the board": [r"camera", r"\bNPU\b", r"microphones", r"crypto", r"speaker", r"screen"],
}


@pytest.mark.parametrize("crit", CRITERIA_KEYWORDS)
def test_criteria_lines_carry_choreography_keywords(crit):
    b = next(x for x in beats(_pitch_sections()["2"]) if x["title"] == crit)
    said = " ".join(s["text"] for s in spoken(b["body"]) if not s["alt"])
    missing = [rx for rx in CRITERIA_KEYWORDS[crit] if not re.search(rx, said, re.IGNORECASE)]
    assert not missing, f"'{crit}' line lacks {missing}"


def test_sound_key_is_the_centrepiece():
    """Beat 1 carries the Sound Key (one-time code, used once, expired); Q1 answers the security-camera
    objection with it; a slide explains it."""
    beat1 = " ".join(s["text"] for b in beats(_pitch_sections()["1"]) if b["title"].startswith("Beat 1")
                     for s in spoken(b["body"]) if not s["alt"])
    for rx in (r"one-time code", r"works once", r"expires", r"booking account"):
        assert re.search(rx, beat1), rx
    q1 = next(a for n, _, q, a in qa_entries() if n == 1)
    assert "Sound Key" in q1 and re.search(r"security camera", next(q for n, _, q, _a in qa_entries() if n == 1))
    assert any("Sound Key" in t for _, t, _ in slides())


def test_egg_section_says_recovers_never_within_seconds():
    egg = _pitch_sections()["3"]
    assert "**Do:**" in egg and "Power Cycle" in egg
    said = " ".join(s["text"] for s in spoken(egg) if not s["alt"])
    assert "recovers to the last confirmed state" in said
    assert PLACEHOLDER_RX.search(egg), "the restore time must stay a [[MEASURED: ...]] until a slot measures it"


# --- QA.md ---------------------------------------------------------------------
QA_RX = re.compile(r"^### Q(\d+) · \[(Infineon|HCI|Creativity)\] (.+?)\n(.*?)(?=^### |\Z)", re.MULTILINE | re.DOTALL)


def qa_entries():
    return [(int(m.group(1)), m.group(2), m.group(3), m.group(4).strip()) for m in QA_RX.finditer(read("QA.md"))]


def test_qa_has_twenty_numbered_questions():
    nums = [n for n, *_ in qa_entries()]
    assert nums == list(range(1, 21)), nums


def test_qa_answers_are_two_to_four_sentences():
    for n, _, q, a in qa_entries():
        k = len(split_sentences(a))
        assert 2 <= k <= 4, f"Q{n} ({q}) has {k} sentences"


def test_qa_covers_all_juror_types():
    assert {j for _, j, *_ in qa_entries()} == {"Infineon", "HCI", "Creativity"}


QA_TOPICS = {
    "security camera -> Sound Key": [r"security camera", r"Sound Key", r"exports no camera imagery", r"face"],
    "Sound Key mechanics (§11.4, §12.2)": [r"HMAC", r"20-bit", r"90 s", r"\bonce\b", r"cooldown", r"not encrypt"],
    "record or relay the chime": [r"record", r"relay", r"accomplice", r"demo-grade", r"cross-check"],
    "real vs simulated labels": [r"`source`", r"`scene`", r"recorded hardware run", r"simulat", r"Velxio"],
    "is this common already (market)": [r"common", r"Logitech", r"Joan", r"Density", r"Butlr", r"auto-release",
                                        r"lends", r"hands it back", r"cloud"],
    "lend, don't cancel (R2-R5)": [r"cancel", r"lend_ok", r"email", r"booking end", r"five minutes"],
    "RFID/NFC/radar/PIR": [r"RFID", r"NFC", r"radar", r"PIR", r"remotely", r"microphone"],
    "BTN1 hold rule (§12.6)": [r"BTN1", r"every state", r"staff", r"booking period", r"60 min"],
    "borrower won't leave": [r"won't leave", r"HANDOVER_CHECK", r"resolve_handover", r"timer"],
    "reset and restore (§12.4)": [r"reset", r"unbound", r"CHECKING", r"128-bit", r"bind_session", r"board_reset",
                                  r"last confirmed state", r"lost"],
    "UART and the trust model (§12.3)": [r"UART", r"Wi-Fi", r"unauthenticated", r"trust boundary", r"freshness"],
    "NPU + infer_ms": [r"U55", r"infer_ms"],
    "fresh presence": [r"frame_id", r"sensor_ttl_ms", r"unknown"],
    "small items + found property": [r"keys", r"earbuds", r"limitation", r"confirms"],
    "scale / MRBS / cost (§0.10)": [r"MRBS", r"campus", r"cost", r"BOM", r"existing rooms"],
    "energy (measured only)": [r"energy", r"J25", r"measured"],
    "accessibility": [r"accessib", r"BTN2", r"pattern", r"without sound"],
    "GDPR/DSG/AI Act/works council (§0.8-0.9)": [r"GDPR", r"DSG", r"DPIA", r"works council", r"AI Act", r"emotion"],
    "magic links (GET shows, POST acts)": [r"GET", r"POST", r"single-use", r"preview", r"Keep"],
    "next steps": [r"next steps", r"MRBS", r"cross-check", r"user study"],
}


@pytest.mark.parametrize("topic", QA_TOPICS)
def test_qa_topic_covered_in_one_entry(topic):
    rxs = QA_TOPICS[topic]
    ok = any(all(re.search(rx, f"{q}\n{a}", re.IGNORECASE) for rx in rxs) for _, _, q, a in qa_entries())
    assert ok, f"no single Q&A entry covers '{topic}' ({rxs})"


# --- SLIDES.md ---------------------------------------------------------------------
SLIDE_RX = re.compile(r"^## Slide (\d+) · (.+?)\n(.*?)(?=^## |\Z)", re.MULTILINE | re.DOTALL)


def slides():
    return [(int(m.group(1)), m.group(2), m.group(3)) for m in SLIDE_RX.finditer(read("SLIDES.md"))]


def test_at_most_five_slides_with_three_bullets_and_visual():
    ss = slides()
    assert 1 <= len(ss) <= 5, len(ss)
    for n, title, body in ss:
        head = body.split("**Visual:**")[0]
        bullets = [l for l in head.splitlines() if l.startswith("- ")]
        assert len(bullets) == 3, f"slide {n} '{title}' has {len(bullets)} bullets"
        assert "**Visual:**" in body, f"slide {n} lacks a visual"


def mermaid_blocks():
    return re.findall(r"```mermaid\n(.*?)```", read("SLIDES.md"), re.DOTALL)


def test_mermaid_blocks_are_sane():
    blocks = mermaid_blocks()
    kinds = [blk.strip().splitlines()[0] for blk in blocks]
    assert any(k.startswith("flowchart") for k in kinds) and "stateDiagram-v2" in kinds and "sequenceDiagram" in kinds, kinds
    for blk in blocks:
        first = blk.strip().splitlines()[0]
        assert re.match(r"^(flowchart (LR|TD|TB|RL)|stateDiagram-v2|sequenceDiagram)$", first), first
        opens = len(re.findall(r"^\s*(?:subgraph|alt|opt|loop|par|critical|rect)\b", blk, re.MULTILINE))
        ends = len(re.findall(r"^\s*end\s*$", blk, re.MULTILINE))
        assert opens == ends, "unbalanced subgraph/alt ... end"
        for line in blk.splitlines():
            assert line.count("[") == line.count("]"), line
            assert line.count('"') % 2 == 0, line
            assert ";" not in line and "#" not in line, f"risky char for Mermaid: {line}"
            for label in re.findall(r'\["(.*?)"\]', line):
                assert not re.search(r'[()<>]', label.replace("<br/>", "")), f"risky char in label: {label}"


def test_sequence_diagram_uses_declared_participants():
    blk = next(b for b in mermaid_blocks() if b.strip().startswith("sequenceDiagram"))
    parts = set(re.findall(r"^\s*participant (\w+) as ", blk, re.MULTILINE))
    assert len(parts) >= 3, parts
    msgs = re.findall(r"^\s*(\w+)\s*-{1,2}>>\s*(\w+)\s*:\s*(.+)$", blk, re.MULTILINE)
    assert msgs, "no messages"
    for a, b, _ in msgs:
        assert a in parts and b in parts, f"undeclared participant in {a}->>{b}"
    text = " ".join(m for *_, m in msgs)
    for needle in ("HMAC", "2.44 s", "key_ok", "replay", "expired", "ALREADY USED", "CODE EXPIRED"):
        assert needle in text, needle


def _flowchart_graph(blk: str):
    labels, parent, edges, stack = {}, {}, defaultdict(set), []
    for raw in blk.splitlines():
        line = raw.strip()
        m = re.match(r'^subgraph (\w+) \["(.+?)"\]$', line)
        if m:
            labels[m.group(1)] = m.group(2)
            if stack:
                parent[m.group(1)] = stack[-1]
            stack.append(m.group(1))
            continue
        if line == "end":
            stack.pop()
            continue
        for nid, lab in re.findall(r'(\w+)\["(.*?)"\]', line):
            labels[nid] = lab
            if stack and not re.search(r"-->|<-->|\.->", line):
                parent[nid] = stack[-1]
        e = re.match(r'^(\w+)(?:\[".*?"\])?\s*(<-->|-->|-\.\s.*?\s\.->)\s*(?:\|[^|]*\|)?\s*(\w+)', line)
        if e:
            a, arrow, b = e.group(1), e.group(2), e.group(3)
            edges[a].add(b)
            if arrow == "<-->":
                edges[b].add(a)
    return labels, parent, edges


def _reachable(edges, a, b):
    seen, q = {a}, deque([a])
    while q:
        x = q.popleft()
        if x == b:
            return True
        for y in edges[x] - seen:
            seen.add(y)
            q.append(y)
    return False


def test_architecture_chains_camera_and_sound_key_to_the_policy():
    blk = next(b for b in mermaid_blocks() if b.strip().startswith("flowchart"))
    labels, parent, edges = _flowchart_graph(blk)

    def find(word):
        hits = [k for k, v in labels.items() if word.lower() in v.lower()]
        assert hits, f"no node labelled with '{word}'"
        return hits[0]

    cam, u55, pol, uart = find("USB camera"), find("person segmentation"), find("Policy"), find("UART")
    bridge, backend, pwa = find("bridge"), find("FastAPI"), find("PWA")
    phone, mic, skd, hmac = find("Booker phone"), find("PDM mic"), find("Sound Key decoder"), find("HMAC")
    for chain in ([cam, u55, pol, uart, bridge, backend, pwa], [pwa, phone, mic, skd, hmac, pol]):
        for a, b in zip(chain, chain[1:]):
            assert _reachable(edges, a, b), f"no path {labels[a]} -> {labels[b]}"
    m55 = find("Cortex-M55")
    for node in (u55, pol, uart, skd, hmac):
        assert parent.get(node) == m55, f"{labels[node]} should sit inside the Cortex-M55 subgraph"
    assert any("Cortex-M33" in v for v in labels.values()), "board cores missing"
    assert "COM4" in blk


def _contract_enum(name: str) -> list[str]:
    text = CONTRACTS.read_text(encoding="utf-8")
    m = re.search(rf"^{name}\s*:=\s*(.+?)(?=^\w+\s*:=|```)", text, re.MULTILINE | re.DOTALL)
    assert m, f"enum {name} not found in CONTRACTS"
    body = re.sub(r"#.*", "", m.group(1))
    return re.findall(r'"([A-Za-z_]+)"', body)


@pytest.mark.skipif(not CONTRACTS.exists(), reason="CONTRACTS.md not present")
def test_provenance_table_lists_every_contract_label():
    slide = next(body for n, t, body in slides() if "real" in t.lower())
    for value in _contract_enum("source") + _contract_enum("scene"):
        assert f"`{value}`" in slide, f"provenance table misses `{value}`"
    for needle in ("Velxio", "INJECTED OBS", "×1", "×20", "demo fixtures", "RECORDED HARDWARE RUN"):
        assert needle in slide, needle


@pytest.mark.skipif(not CONTRACTS.exists(), reason="CONTRACTS.md not present")
def test_state_diagram_uses_only_contract_states():
    states = set(_contract_enum("state"))
    blk = next(b for b in mermaid_blocks() if b.strip().startswith("stateDiagram"))
    used = set(re.findall(r"\b([A-Z][A-Z_]{2,})\b", blk))
    assert used <= states, f"invented states: {used - states}"
    assert {"BOOKED_HELD", "OFFERED", "LENT", "RETURN_NOTICE", "HANDOVER_CHECK", "DESK_CHECK", "OWNER_READY",
            "FREE"} <= used
    assert re.search(r"LENT --> RETURN_NOTICE : key_ok", blk), "the Sound Key arrival edge is missing"
    assert re.search(r"OWNER_READY --> FREE : release", blk), "the R10 release edge is missing"


# --- consistency with the v1.2 contract ----------------------------------------
@lru_cache(maxsize=1)
def _vocabulary() -> frozenset:
    texts = [p.read_text(encoding="utf-8") for p in (CONTRACTS, BLUEPRINT, CHOREO, DESIGN_SPEC) if p.exists()]
    if WEB_DIR.exists():
        texts += [p.read_text(encoding="utf-8", errors="ignore") for p in WEB_DIR.glob("*.js")]
    return frozenset(re.findall(r"\b[a-z][a-z0-9]*(?:_[a-z0-9]+)+\b", "\n".join(texts)))


@pytest.mark.skipif(not CONTRACTS.exists(), reason="CONTRACTS.md not present")
@pytest.mark.parametrize("name", MD_FILES)
def test_no_invented_protocol_identifiers(name):
    vocab = _vocabulary()
    unknown = set()
    for span in re.findall(r"`([^`\n]+)`", strip_code_blocks(read(name))):
        if re.search(r"[/\\]|\.py|\.md|\.txt|\.wav", span):
            continue
        for ident in re.findall(r"\b[a-z][a-z0-9]*(?:_[a-z0-9]+)+\b", span):
            if ident not in vocab:
                unknown.add(ident)
    assert not unknown, f"identifiers not in CONTRACTS/BLUEPRINT/CHOREOGRAPHY/design/web: {sorted(unknown)}"


@pytest.mark.skipif(not CONTRACTS.exists(), reason="CONTRACTS.md not present")
@pytest.mark.parametrize("name", ["PITCH.md", "QA.md", "SLIDES.md", "REHEARSAL.md"])
def test_upper_snake_names_are_contract_states(name):
    """Every UPPER_SNAKE word is a CONTRACTS §2 state; file names (MORNING_REPORT.md) are not words."""
    states = set(_contract_enum("state"))
    used = set(re.findall(r"\b[A-Z][A-Z0-9]*(?:_[A-Z0-9]+)+\b(?!\.md)", read(name)))
    assert used <= states, f"not CONTRACTS §2 states: {sorted(used - states)}"


@pytest.mark.skipif(not DESIGN_SPEC.exists(), reason="design/door_card_spec.md not present")
@pytest.mark.parametrize("name", ["PITCH.md", "REHEARSAL.md"])
def test_card_words_exist_in_the_design_spec(name):
    ref = norm_umlaut(DESIGN_SPEC.read_text(encoding="utf-8"))
    pairs = re.findall(r"\b([A-ZÄÖÜ]{4,}(?: [A-ZÄÖÜ]{4,})?) / ([A-Z]{2,}(?: [A-Z]{2,})*)\b", read(name))
    assert len(pairs) >= 5, pairs
    for de, en in pairs:
        assert norm_umlaut(de) in ref, f"card word '{de}' not in design/door_card_spec.md"
        assert en in ref, f"card word '{en}' not in design/door_card_spec.md"


def test_v10_hero_moves_are_gone():
    """v1.2: BTN1 never resolves the desk, blue LENT and the BTN1-veto/potentiometer hero are gone."""
    for name in ("PITCH.md", "REHEARSAL.md"):
        text = read(name)
        assert not re.search(r"BTN1[^.\n]{0,40}resolve_desk|press (?:USER )?BTN1", text), name
        assert not re.search(r"GELIEHEN|blue, ", text), name
        assert "×10" not in text and "x10" not in text, name


# --- REHEARSAL.md -----------------------------------------------------------------
def test_rehearsal_has_required_items():
    text = read("REHEARSAL.md")
    for needle in ("OBS", "exposure", "white balance", "umbrella", "Lab audio ON", "Close Tera Term",
                   "Capture baseline", "reset_scenario first", "Fetch a chime for later", "BTN2", "Power Cycle",
                   "Demo inbox", "RECORDED HARDWARE RUN", "Never say \"live\"", "Timing marks", "Fallback lines",
                   "before 10:00", "Slot 2"):
        assert needle in text, needle
    for i in range(1, 10):
        assert f"| F{i} |" in text, f"fallback F{i} missing"


def test_rehearsal_marks_cover_the_choreography():
    text = read("REHEARSAL.md")
    marks = set(re.findall(r"^\| (?:~)?(\d+:\d{2}) \|", text, re.MULTILINE))
    missing = set(choreo_rows()) - marks
    c0, c1, _ = choreo_close()
    assert not missing and {fmt(c0), fmt(c1)} <= marks, f"REHEARSAL timing marks miss {sorted(missing)}"
    pre = set(re.findall(r"^\| (T−\d+:\d{2}) \|", text, re.MULTILINE))
    assert set(choreo_preflight()) <= pre, f"REHEARSAL pre-flight misses {sorted(set(choreo_preflight()) - pre)}"


# =====================================================================================================
# The CHOREOGRAPHY beats, replayed through the v1.2 reference policy in sim/ (read-only).
# It acts as the room (our webcam scene, with an optical delay), the booker's phone (a real chime,
# rendered and decoded by the shared codec) and the host (bridge + backend: bind_session, the hero
# scenario with booking.id / next_booking / epoch_s / the §11.1 policy, time_sync every 60 s).
# It tests the simulator, not the board.
# =====================================================================================================
# demo seconds: 0 = the first spoken word; pre-flight marks are T-minus (negative)
PRE = {"out_of_frame": -480, "baseline": -450, "load": -420, "offered_by": -380, "borrow": -360,
       "x1": -350, "stash": -30}
CUES = {"lent": 0, "im_here": 12, "verified_by": 16, "replay": 35, "expired": 45, "still": 55,
        "left": 60, "back": 80, "staff": 100, "x20": 110, "inbox": 140, "release": 145, "close": 150, "end": 180}
SIT_DELAY_S, TAKE_AT_S, BACK_FOR_S = 2, 3, 6      # sit 2 s after the borrow ack; at 1:20 take the umbrella at +3 s, out at +6 s
FETCH_S, AUDIO_PATH_S = 0.5, 1.0                  # phone fetch, then laptop mic -> Live Lab -> lab speaker -> PDM mic 1
FRAME_MS, START_S, EPOCH0 = 200, -600, 1_800_000_000
ROOM = "Z.2.11b"


def _backend_hero() -> dict:
    """HERO_* constants from backend/protocol.py, read with ast (backend/ is not imported)."""
    if not BACKEND_PROTOCOL.exists():
        pytest.skip("backend/protocol.py not present")
    env: dict = {}
    for node in ast.parse(BACKEND_PROTOCOL.read_text(encoding="utf-8")).body:
        if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
            name = node.targets[0].id
            if name.startswith("HERO_"):
                src = ast.unparse(node.value)
                for k, v in env.items():
                    src = re.sub(rf"\b{k}\b", repr(v), src)
                try:
                    env[name] = ast.literal_eval(src)
                except (ValueError, SyntaxError):
                    continue                        # not a plain literal: the `need` check below decides
    need = {"HERO_BOOKING", "HERO_NEXT_BOOKING", "HERO_POLICY", "HERO_POLICY_TIME", "HERO_CLOCK_SCALE"}
    assert need <= set(env), f"backend/protocol.py lacks {need - set(env)}"
    return env


def _load_sim():
    import sys
    old = sys.dont_write_bytecode
    sys.dont_write_bytecode = True          # never write __pycache__ into sim/ or soundkey/ (not our folders)
    if str(ROOT) not in sys.path:
        sys.path.insert(0, str(ROOT))
    try:
        from sim import policy                # noqa: PLC0415
        from soundkey.py import codec         # noqa: PLC0415
        return policy, codec
    except Exception as e:                    # sim/ or soundkey/ missing, or mid-edit by its owner (as in v1.0)
        pytest.skip(f"sim/ or soundkey/ not importable: {e}")
    finally:
        sys.dont_write_bytecode = old


@lru_cache(maxsize=64)
def _heard(payload: int) -> tuple[tuple[int, float], ...]:
    """What the board's decoder takes from the phone's 2.44 s chime: (payload, seconds into playback)."""
    _, codec = _load_sim()
    got = []
    dec = codec.Decoder(on_payload=lambda p: got.append((p, dec.fed / codec.SAMPLE_RATE)))
    pcm = codec.render_pcm(payload)
    for i in range(0, len(pcm), codec.HOP):
        dec.feed(pcm[i:i + codec.HOP])
    dec.flush()
    return tuple(got)


class Stage:
    """The board (sim/policy.py) + the room in front of our webcam + the host side, on one fake clock."""

    def __init__(self, latency_s: float, phase_s: float):
        self.sp, self.codec = _load_sim()
        self.hero = _backend_hero()
        self.room_key = self.codec.key_from_hex(self.codec.TEST_KEY_HEX)   # the PUBLIC test key
        self.clk = self.sp.ManualClock(1_000_000)
        self.latency_ms = int(latency_s * 1000)
        self.epoch0 = EPOCH0 + phase_s
        self.t_ms = START_S * 1000
        self.log: list = []                 # (t, frame) for every frame the board sent
        self.acks: dict = {}                # tag -> ack frame
        self.ids = iter(range(2, 1_000_000))
        self.fid = 0
        self.heard: list = []               # (t_ms, payload) the mic will hear
        self.chimes: dict = {}
        self.next_time_sync_ms = None
        self.borrowed_at_ms = None
        self.back_at_ms = None
        try:
            self.board = self._new_board()
        except (TypeError, ValueError) as e:
            pytest.skip(f"sim/ API changed: {e}")

    def _new_board(self):
        b = self.sp.BoardPolicy(self.clk, source="camera_live_optical", scene="live_webcam", room_key=self.room_key)
        self._take(b.drain())
        return b

    @property
    def t(self) -> float:
        return self.t_ms / 1000

    def epoch(self) -> float:
        return self.epoch0 + (self.t_ms - START_S * 1000) / 1000

    def _take(self, outs):
        for o in outs:
            if isinstance(o, dict):
                self.log.append((self.t, o))
        return outs

    # ---------------------------------------------------------------- host side
    def cmd(self, tag: str, action: str, role: str = "director", **params) -> dict:
        b = self.board
        c = {"v": 1, "kind": "cmd", "room": ROOM, "boot": b.boot, "id": next(self.ids), "action": action, "role": role}
        if action not in ("time_sync", "say", "query_state"):
            c["expect_rev"] = b.rev
        c.update(params)
        acks = [o for o in self._take(b.handle_cmd(c)) if isinstance(o, dict) and o.get("kind") == "ack"]
        assert len(acks) == 1, (tag, acks)
        self.acks[tag] = acks[0]
        return acks[0]

    def bind(self, nonce: str) -> None:
        acks = [o for o in self._take(self.board.handle_cmd({"v": 1, "kind": "cmd", "action": "bind_session",
                                                             "boot": "unbound", "nonce": nonce, "id": 1}))
                if isinstance(o, dict) and o.get("kind") == "ack"]
        self.acks[f"bind {nonce[:4]}"] = acks[0]
        self.ids = iter(range(2, 1_000_000))            # ordinary ids start at 2 per bound session

    def load_hero(self) -> None:
        """Judge drawer -> Load scenario hero, reset_scenario first (backend/campus.py hero_scenario)."""
        h = self.hero
        self.cmd("reset", "reset_scenario")
        self.cmd("sync", "sync_policy", booking=dict(h["HERO_BOOKING"]), next_booking=dict(h["HERO_NEXT_BOOKING"]),
                 policy=dict(h["HERO_POLICY"]), policy_time=h["HERO_POLICY_TIME"],
                 clock_scale=h["HERO_CLOCK_SCALE"], epoch_s=int(self.epoch()))
        self.next_time_sync_ms = self.t_ms + 60_000

    def shown_time(self) -> str:
        return self.board.snapshot()["policy_time"]

    # ---------------------------------------------------------------- the booker's phone
    def fetch_chime(self, name: str) -> int:
        """GET chime.wav with the owner token: the code for the current 30-s window."""
        p = self.codec.make_payload(self.room_key, ROOM, self.hero["HERO_BOOKING"]["id"], self.epoch())
        self.chimes[name] = p
        return p

    def play(self, name: str, start_in_s: float = 0.0) -> None:
        got = _heard(self.chimes[name])
        assert len(got) == 1 and got[0][0] == self.chimes[name], f"decoder heard {got}"   # 2nd copy ignored (§12.2)
        self.heard.append((self.t_ms + int((start_in_s + AUDIO_PATH_S + got[0][1]) * 1000), got[0][0]))

    # ---------------------------------------------------------------- the room in front of our webcam
    def scene(self, t_ms: int) -> tuple[bool, bool]:
        """(a person in the camera's desk zone, the umbrella on the window desk) at stage time t_ms."""
        t = t_ms / 1000
        seated = self.borrowed_at_ms is not None and self.borrowed_at_ms / 1000 + SIT_DELAY_S <= t < CUES["left"]
        back = self.back_at_ms is not None and self.back_at_ms / 1000 <= t < self.back_at_ms / 1000 + BACK_FOR_S
        person = t < PRE["out_of_frame"] or seated or back
        umbrella = (self.borrowed_at_ms is not None and t >= self.borrowed_at_ms / 1000 + SIT_DELAY_S
                    and not (self.back_at_ms is not None and t >= self.back_at_ms / 1000 + TAKE_AT_S))
        return person, umbrella

    # ---------------------------------------------------------------- run
    def run_until(self, t_s: float, plan: list) -> None:
        """Advance in camera frames up to t_s; due plan items run (and are consumed from `plan`)."""
        plan.sort(key=lambda x: x[0])
        while self.t_ms <= t_s * 1000:
            while plan and self.t_ms >= plan[0][0] * 1000:
                plan.pop(0)[1]()
            while self.heard and self.t_ms >= self.heard[0][0]:
                self._take(self.board.key_event(self.heard.pop(0)[1]))
            if self.next_time_sync_ms is not None and self.t_ms >= self.next_time_sync_ms:
                self.next_time_sync_ms += 60_000            # the backend's time_sync every 60 real s (§12.2)
                self.cmd(f"time_sync {self.t:.0f}", "time_sync", epoch_s=int(self.epoch()))
            person, umbrella = self.scene(self.t_ms - self.latency_ms)
            self.fid += 1
            obs = self.sp.Observation(self.fid, self.clk.real_ms(), "person" if person else "none",
                                      desk={"window": int(umbrella), "center": 0, "door": 0})
            self._take(self.board.on_observation(obs))
            self._take(self.board.tick())
            self.clk.advance(FRAME_MS)
            self.t_ms += FRAME_MS

    # ---------------------------------------------------------------- what the backend saw
    def states(self, boot: str | None = None) -> list:
        return [(t, f) for t, f in self.log if f["kind"] == "state" and (boot is None or f["boot"] == boot)]

    def evts(self, etype: str) -> list:
        return [(t, f) for t, f in self.log if f["kind"] == "evt" and f["type"] == etype]

    def clips(self) -> list:
        return [(t, f["clip"]) for t, f in self.evts("audio")]

    def at(self, t_s: float) -> dict:
        return [f for t, f in self.states() if t <= t_s][-1]

    def first(self, pred) -> float | None:
        return next((t for t, f in self.states() if pred(f)), None)


def _hero_plan(st: Stage) -> list:
    def borrow():
        st.cmd("borrow", "borrow", "borrower", session="s-mira", duration_s=1200)
        st.borrowed_at_ms = st.t_ms

    def back():
        st.back_at_ms = st.t_ms

    return [
        (START_S, lambda: st.bind("ab" * 16)),
        (PRE["baseline"], lambda: st.cmd("baseline", "capture_baseline", confirmed_clean=True)),
        (PRE["load"], st.load_hero),
        (PRE["borrow"], borrow),
        (PRE["x1"], lambda: st.cmd("x1", "set_clock", policy_time=st.shown_time(), clock_scale=1)),
        (PRE["stash"], lambda: st.fetch_chime("for later")),
        (CUES["im_here"], lambda: (st.fetch_chime("now"), st.play("now", FETCH_S))),
        (CUES["replay"], lambda: st.play("now")),
        (CUES["expired"], lambda: st.play("for later")),
        (CUES["left"], lambda: st.cmd("left", "borrower_left", "borrower", session="s-mira")),
        (CUES["back"], back),
        (CUES["x20"], lambda: st.cmd("x20", "set_clock", policy_time="14:30", clock_scale=20)),
    ]


@lru_cache(maxsize=16)
def _hero_run(latency_s: float, phase_s: float) -> Stage:
    st = Stage(latency_s, phase_s)
    st.run_until(CUES["release"] - 0.2, _hero_plan(st))
    if st.evts("early_leave_suspected"):            # the email is in the demo inbox ...
        # ... [Release]: the GET page changes nothing, the POST sends release as the owner (§12.3)
        st.run_until(CUES["release"], [(CUES["release"], lambda: st.cmd("release", "release", "owner"))])
    st.run_until(CUES["end"], [])
    return st


def test_replay_cues_come_from_the_choreography():
    rows = set(choreo_rows())
    c0, c1, _ = choreo_close()
    for name, sec in CUES.items():
        assert fmt(sec) in rows | {fmt(c0), fmt(c1)}, f"cue {name} at {fmt(sec)} is not a CHOREOGRAPHY row"
    pre = set(choreo_preflight())
    for name, sec in PRE.items():
        assert f"T−{fmt(-sec)}" in pre, f"pre-flight cue {name} at T−{fmt(-sec)} is not a CHOREOGRAPHY row"
    assert "14:30" in choreo_rows()["1:50"] and "×20" in choreo_rows()["1:50"]
    assert "×1" in choreo_preflight()["T−5:50"]


def test_replay_uses_the_backend_hero_defaults():
    h = _backend_hero()
    assert h["HERO_POLICY_TIME"] == "14:00" and h["HERO_CLOCK_SCALE"] == 20, h
    assert {"id", "start", "end", "lend_ok"} <= set(h["HERO_BOOKING"]) and h["HERO_BOOKING"]["lend_ok"] is True
    for k in ("grace_s", "max_loan_s", "notice_s", "obs_window_s", "sensor_ttl_ms", "soon_s", "on_way_s", "early_leave_s"):
        assert k in h["HERO_POLICY"], k                                       # the §11.1 policy fields
    pre = read("REHEARSAL.md")
    assert "14:00, ×20" in pre and "×1" in pre and "14:30" in pre


@pytest.mark.parametrize("phase_s", [0, 11, 23])
@pytest.mark.parametrize("latency_s", [2, 5, 8])
def test_hero_timeline_on_reference_sim(latency_s, phase_s):
    st = _hero_run(latency_s, phase_s)
    h = st.hero
    bid = h["HERO_BOOKING"]["id"]
    ok_tags = [k for k, a in st.acks.items() if not a["ok"]]
    assert not ok_tags, {k: st.acks[k]["reason"] for k in ok_tags}                 # every request accepted
    assert {"baseline", "reset", "sync", "borrow", "x1", "left", "x20", "release"} <= set(st.acks), sorted(st.acks)
    trans = [(t, f["state"], f["color"]) for t, f in st.states()]
    path = [s for i, (_, s, _c) in enumerate(trans) if i == 0 or s != trans[i - 1][1]]
    assert "HANDOVER_CHECK" not in path, f"a notice or loan ran out on stage: {trans}"

    # pre-flight: yellow + the no-show email, purple, red (lent), x1
    load = PRE["load"]
    assert st.at(load + 1)["state"] == "BOOKED_HELD" and st.at(load + 1)["color"] == "yellow"
    ns = st.evts("no_show_suspected")
    assert len(ns) == 1 and ns[0][1]["booking"] == bid and ns[0][0] < PRE["offered_by"], ns       # R12: one email
    off = st.first(lambda f: f["state"] == "OFFERED")
    assert off is not None and load + 30 <= off <= PRE["offered_by"], off                  # grace 30 s + vacancy 6 s
    assert st.at(off)["color"] == "purple"
    lent = st.at(PRE["borrow"] + 1)
    assert lent["state"] == "LENT" and lent["color"] == "red" and lent["lease"]["session"] == "s-mira"
    assert lent["lease"]["until"] <= h["HERO_BOOKING"]["end"]                               # R4
    assert st.at(PRE["x1"] + 1)["clock_scale"] == 1

    # beat 1: lent -> the Sound Key -> the hand-back; used once; expired
    s0 = st.at(CUES["lent"])
    assert s0["state"] == "LENT" and s0["color"] == "red" and s0["presence"] == "person", s0
    assert s0["lease"]["remaining_s"] >= h["HERO_POLICY"]["notice_s"], "the notice would not be the full 5 min"
    keys = st.evts("key_ok") + st.evts("key_bad")
    keys.sort(key=lambda x: x[0])
    assert [f.get("reason", "ok") for _, f in keys] == ["ok", "replay", "expired"], keys
    t_ok, ok = keys[0]
    assert CUES["im_here"] < t_ok <= CUES["verified_by"] and ok["booking"] == bid, (t_ok, ok)
    assert ok["source"] == "camera_live_optical"                                            # heard, not injected
    assert CUES["replay"] < keys[1][0] < CUES["expired"] and CUES["expired"] < keys[2][0] < CUES["still"]
    claimed = st.evts("claimed")
    assert claimed and claimed[0][1]["by"] == "sound_key"
    rn = st.evts("return_notice")
    assert len(rn) == 1 and rn[0][1]["by"] == "sound_key" and rn[0][1]["notice_for"] == "loan"
    s16 = st.at(CUES["verified_by"])
    assert s16["state"] == "RETURN_NOTICE" and s16["color"] == "red" and s16["claimed"] is True
    assert s16["notice_remaining_s"] >= h["HERO_POLICY"]["notice_s"] - 3, s16                # the full 5 min (R5)
    clips = st.clips()
    assert ("key_handback" in [c for t, c in clips if t_ok <= t < t_ok + 1]), clips
    assert [c for t, c in clips if CUES["replay"] <= t < CUES["still"]] == ["key_rejected", "key_rejected"], clips
    s55 = st.at(CUES["still"])
    assert s55["state"] == "RETURN_NOTICE" and 0 < s55["notice_remaining_s"] < h["HERO_POLICY"]["notice_s"]
    assert s55["lease"]["id"] == lent["lease"]["id"] and s55["key"]["cooldown_s"] == 0

    # beat 2: the umbrella -> CHECK DESK before she comes back; auto-resolve -> OWNER_READY by 1:40
    dc = st.first(lambda f: f["state"] == "DESK_CHECK")
    assert dc is not None and CUES["left"] < dc < CUES["back"], (dc, trans)
    d = st.at(dc)
    assert d["color"] == "coral" and d["desk"] == {"zone": "window", "status": "changed"}, d
    assert "check_desk_window" in [c for t, c in clips if CUES["left"] < t < CUES["back"]]
    res = st.evts("desk_resolved")
    assert len(res) == 1 and res[0][1]["by"] == "diff" and CUES["back"] < res[0][0] < CUES["staff"], res
    assert "desk_clear" in [c for t, c in clips if t == res[0][0]], "only a clear diff may say 'No change detected'"
    ready = st.at(CUES["staff"])
    assert ready["state"] == "OWNER_READY" and ready["color"] == "red" and ready["claimed"] is True, ready

    # beat 3: x20 at 14:30 -> the desk check first, then early leave by 2:20 -> release -> green
    s110 = st.at(CUES["x20"] + 1)
    assert s110["policy_time"] == "14:30" and s110["clock_scale"] == 20 and s110["state"] == "OWNER_READY"
    el = st.evts("early_leave_suspected")
    assert len(el) == 1 and el[0][1]["booking"] == bid, el                                  # R12: one email
    assert CUES["x20"] < el[0][0] <= CUES["inbox"] + 2, el[0][0]                          # on screen before 2:25
    assert el[0][1]["desk"] != "changed" and el[0][0] > res[0][0]                            # R13: desk check first
    green = st.first(lambda f: f["state"] == "FREE")
    assert green is not None and CUES["release"] <= green < CUES["close"], (green, trans)
    g = st.at(green)
    assert g["color"] == "green" and g["presence"] == "none" and g["booking"] is None and g["desk"]["status"] != "changed"

    # the close: still free (green, then yellow for the 15:00 booking / eco), never red, purple, grey, amber or coral
    assert st.at(CUES["close"])["color"] == "green"
    close = [(t, f) for t, f in st.states() if CUES["close"] <= t <= CUES["end"]]
    assert {f["state"] for _, f in close} <= {"FREE", "ECO"}, close
    assert {f["color"] for _, f in close} <= {"green", "yellow"}, close
    after_sync = [s for t, s, _c in trans if t > load]
    assert "CHECKING" not in after_sync, trans


def test_hero_close_turns_yellow_for_the_next_booking():
    """Documented in PITCH §2 / REHEARSAL §4: at x20 the 15:00 booking is < soon_s away at about 2:35."""
    st = _hero_run(2, 0)
    yellow = next((t for t, f in st.states() if t >= CUES["close"] and f["color"] == "yellow"), None)
    assert yellow is not None and CUES["close"] < yellow < CUES["close"] + 10, yellow
    assert st.at(yellow)["next_booking"]["start"] == st.hero["HERO_NEXT_BOOKING"]["start"]


def test_without_time_sync_the_sound_key_would_be_clock_stale():
    """Why the replay sends time_sync: 7 min after the hero sync, the board refuses keys (§12.2)."""
    st = Stage(2, 0)
    plan = [p for p in _hero_plan(st)]
    st.run_until(PRE["load"] + 1, plan)
    st.next_time_sync_ms = None                     # the backend stops its periodic time_sync
    st.run_until(CUES["verified_by"] + 1, plan)
    bad = st.evts("key_bad")
    assert bad and bad[0][1]["reason"] == "clock_stale", bad


def test_pull_the_plug_on_reference_sim():
    """The Q&A egg (QA Q10, PITCH §3): a power cut during the hand-back -> grey CHECKING, a fresh bind,
    the backend's restore of the last board-acked state within 60 s -> the same hand-back; the old
    chime is still refused; a restore later than 60 s after the bind is refused (busy)."""
    st = Stage(2, 0)
    plan = _hero_plan(st)
    st.run_until(50, plan)
    last = st.states()[-1][1]                       # the last state frame the backend logged
    assert last["state"] == "RETURN_NOTICE", last
    old_boot = last["boot"]
    key_window = st.evts("key_ok")[0][1]["window"]
    notice_until = st.board.clock.policy_s() + last["notice_remaining_s"]
    policy_at_cut = st.board.clock.policy_s()

    st.board = st._new_board()                      # Power Cycle: RAM only, nothing persisted
    assert st.board.state == "CHECKING" and st.board.color() == "grey" and st.board.boot == "unbound"
    st.run_until(53, [])
    st.bind("cd" * 16)
    assert st.board.boot != old_boot
    st.cmd("old boot", "query_state", boot=old_boot)
    assert st.acks["old boot"]["reason"] == "wrong_boot"
    st.run_until(55, [])
    h, hms = st.hero, lambda s: f"{int(s) // 3600:02d}:{int(s) % 3600 // 60:02d}:{int(s) % 60:02d}"
    restore = {"claimed": True, "claimed_by": "sound_key", "local_hold": False,
               "lease": {"id": last["lease"]["id"], "session": last["lease"]["session"], "until": last["lease"]["until"]},
               "notice_until": hms(notice_until), "last_key_window": key_window}
    st.cmd("restore", "sync_policy", booking=dict(h["HERO_BOOKING"]), next_booking=dict(h["HERO_NEXT_BOOKING"]),
           policy=dict(h["HERO_POLICY"]), policy_time=hms(policy_at_cut + 5), clock_scale=1,
           epoch_s=int(st.epoch()), restore=restore)
    st.next_time_sync_ms = st.t_ms + 60_000
    assert st.acks["restore"]["ok"], st.acks["restore"]
    st.run_until(58, [])
    s = st.states(st.board.boot)[-1][1]
    assert s["state"] == "RETURN_NOTICE" and s["color"] == "red" and s["claimed"] is True, s
    assert s["lease"]["id"] == last["lease"]["id"] and 0 < s["notice_remaining_s"] <= last["notice_remaining_s"], s
    assert st.evts("restored")
    st.play("now")                                  # the same chime once more, after the restore
    st.run_until(62, [])
    assert st.evts("key_bad")[-1][1]["reason"] == "replay"
    st.cmd("borrower B", "borrow", "borrower", session="s-guest2", duration_s=600)
    assert st.acks["borrower B"]["reason"] == "already_lent"                                # QA Q6

    st.board = st._new_board()                      # a second cut, restored too late
    st.bind("ef" * 16)
    st.run_until(62 + 61, [])
    st.cmd("late restore", "sync_policy", booking=dict(h["HERO_BOOKING"]), policy=dict(h["HERO_POLICY"]),
           policy_time=hms(policy_at_cut + 70), clock_scale=1, epoch_s=int(st.epoch()), restore=restore)
    assert st.acks["late restore"]["reason"] == "busy", st.acks["late restore"]


# --- linter self-test: the guard must catch known-bad claims ---------------------
BAD_CLAIMS = [
    "The board counts the people in the room.",
    "It detects your umbrella on the desk.",
    "Every event is signed by the secure enclave.",
    "HANDOVER saves 30% energy and cuts CO2.",
    "No video ever leaves the board.",
    "Privacy is guaranteed.",
    "Students can use voice commands at the door.",
    "The unit costs €49 in volume.",
    "The alert fires within 2 seconds.",
    "The Sound Key is an encrypted key.",
    "The chime is proof of identity.",
    "After a power cut there is no lost state.",
    "You forgot your umbrella.",
    "With HANDOVER a campus needs fewer rooms.",
    "It recovers within seconds.",
]
GOOD_CLAIMS = [
    "The board only knows whether a person is in the camera's desk zone.",
    "It doesn't know that's an umbrella.",
    "We don't sign state frames yet; that is a next step.",
    "Our project firmware exports no camera imagery over its message channel.",
    "It is an authenticated acoustic check-in, not encryption.",
    "It recovers to the last confirmed state.",
    "Something changed on the window desk, please check.",
    "The honest promise is better use of existing rooms, not fewer rooms.",
]


@pytest.mark.parametrize("sentence", BAD_CLAIMS)
def test_linter_flags_bad_claims(sentence):
    assert unexcused_hits(sentence), sentence


@pytest.mark.parametrize("sentence", GOOD_CLAIMS)
def test_linter_accepts_approved_claims(sentence):
    assert not unexcused_hits(sentence), sentence


@pytest.mark.parametrize("sentence", ["The board verified the code on the chip in the Live Lab.",
                                      "Sound Key decoding passed on the board.",
                                      "The restore was tested on the E84."])
def test_board_claim_guard_flags_ungated_claims(sentence):
    assert VERIFIED_ON_BOARD_RX.search(sentence) and not (NEGATION_RX.search(sentence) or GATE_MARK_RX.search(sentence))


def test_speaker_regex_matches_script_format():
    lines = spoken('> **CHRISTO:** "Hello."\n> **TEAMMATE:** "Hi."\n> **CHRISTO [KEY]:** "k"\n'
                   '> **ALT [KEY failed, recorded run]:** "x"')
    assert [(s["who"], s["gate"], s["alt"]) for s in lines] == [
        ("CHRISTO", None, False), ("TEAMMATE", None, False), ("CHRISTO", "KEY", False), ("ALT", "KEY", True)]
    assert len(spoken(read("PITCH.md"))) >= 25, "spoken-line parser found too few lines in PITCH.md"
