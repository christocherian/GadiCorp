"""Claims-and-structure linter for the HANDOVER pitch materials.

Heuristic guard, not a proof: it catches banned claims (PLAN §9), timing that
cannot be spoken, missing Q&A topics, invented protocol identifiers and
structural drift from the brief. Run:
    .\\.venv\\Scripts\\python -m pytest pitch\\tests -q -rw
"""
from __future__ import annotations

import re
import warnings
from collections import defaultdict, deque
from pathlib import Path

import pytest

PITCH_DIR = Path(__file__).resolve().parents[1]
ROOT = PITCH_DIR.parent
CONTRACTS = ROOT / "01_plan" / "CONTRACTS.md"
PLAN = ROOT / "01_plan" / "PLAN.md"
DESIGN_SPEC = ROOT / "design" / "door_card_spec.md"
WEB_DIR = ROOT / "web"

MD_FILES = ["PITCH.md", "QA.md", "SLIDES.md", "REHEARSAL.md", "README.md"]
MAX_WORDS_PER_SECOND = 2.6  # ~156 wpm: the ceiling for clear stage speech

# --- banned claims (PLAN §9 + the task brief) -------------------------------
OBJECTS = r"(?:umbrella|keys?|bottle|phone|earbuds?|laptop|bag|wallet|charger|id card)s?"
BANNED = {
    "head/people count": r"head\s*-?\s*counts?|people[- ]counts?|count(?:s|ing)?\s+(?:the\s+)?(?:people|heads|persons|students)|how many (?:people|students|persons)|\b\d+\s+(?:people|persons|students)\s+(?:are\s+)?(?:in|inside|present|detected)\b|rough count|blob",
    "object naming": rf"\b(?:detect\w*|recogni[sz]\w*|identif\w*|classif\w*|spots?|sees?)\s+(?:an?\s+|the\s+|your\s+|her\s+|his\s+|their\s+)?{OBJECTS}\b|object (?:detection|recognition|names?|naming|classification)",
    "signing/attestation": r"\bsign(?:ed|ing|atures?)\b|attest\w*|tamper[- ]?proof",
    "CO2/HVAC": r"\bco2\b|co₂|carbon|\bhvac\b|emissions?",
    "energy savings": r"energy[- ]sav\w*|\bkwh\b|saves?\s+\d|\d+\s?(?:%|percent)\s+(?:less|lower|energy|power|saving)",
    "image export overclaim": r"no (?:raw )?(?:video|image|images|imagery|frames?|pixels?) (?:ever )?(?:leaves?|is sent|are sent)|never leaves the board|only an integer",
    "absolutes": r"100\s?%|guarantee[sd]?|zero fake|proof of privacy|privacy[- ]proof|\bcompliant\b|\binstant(?:ly)?\b|within (?:a |one |\d+ )?(?:few )?seconds?",
    "voice control": r"\bvoice (?:control|commands?|requests?|assistant)",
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
ALWAYS_BANNED = {"image export overclaim", "absolutes"}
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


SPEAKER_RX = re.compile(r"^>\s*\*\*(CHRISTO|TEAMMATE|ALT[^*:]*):?\*\*:?\s*(.*)$")
PLACEHOLDER_RX = re.compile(r"\[\[(MEASURED|RESULT): [^\]]+\]\]")
MEASURED_UNIT_RX = re.compile(r"\b\d+(?:\.\d+)?\s?(?:ms|mW|mA|µA|uA|kWh|fps)\b", re.IGNORECASE)
EMOJI_RX = re.compile("[\U0001F300-\U0001FAFF\U0001F000-\U0001F2FF☀-➿️]")
ABBREV = ["e.g.", "i.e.", "vs.", "etc.", "Art.", "approx.", "No.", "Fig."]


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


def spoken_lines(text: str) -> list[tuple[str, str]]:
    out = []
    for line in text.splitlines():
        m = SPEAKER_RX.match(line.strip())
        if m:
            out.append((m.group(1), m.group(2)))
    return out


def word_count(text: str) -> int:
    return sum(1 for tok in text.split() if re.search(r"[A-Za-z0-9]", tok))


def to_seconds(mmss: str) -> int:
    m, s = mmss.split(":")
    return int(m) * 60 + int(s)


def sections(text: str) -> dict[str, str]:
    """Split on level-2 headings: {'1': body, ...} keyed by the leading number or title."""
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
    for who, text in spoken_lines(read(name)):
        for label, rx in BANNED_RX.items():
            if rx.search(text):
                hits.append(f"{who}: [{label}] {text}")
    assert not hits, "banned terms in spoken lines:\n" + "\n".join(hits)


@pytest.mark.parametrize("name", MD_FILES)
def test_banned_terms_elsewhere_only_negated(name):
    hits = []
    for line in strip_code_blocks(read(name)).splitlines():
        units = [line] if line.lstrip().startswith("|") else split_sentences(line)
        for unit in units:
            for label in unexcused_hits(unit):
                hits.append(f"[{label}] {unit.strip()}")
    assert not hits, "un-negated banned claims:\n" + "\n".join(hits)


def test_approved_wording_present():
    pitch = read("PITCH.md")
    spoken = " ".join(t for _, t in spoken_lines(pitch))
    assert "binary presence" in spoken
    assert "Our application exports no raw camera imagery" in spoken
    assert "it processes frames locally" in spoken
    assert "Please check the window desk" in pitch
    assert re.search(r"no change detected in checked zones", spoken, re.IGNORECASE)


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


def test_placeholders_well_formed_and_reported():
    pending = []
    for name in MD_FILES:
        text = read(name)
        for m in re.finditer(r"\[\[[^\]]*\]\]", text):
            references = ("[[MEASURED: ...]]", "[[RESULT: ...]]", "[[MEASURED]]", "[[RESULT]]")
            assert PLACEHOLDER_RX.fullmatch(m.group(0)) or m.group(0) in references, m.group(0)
            if name in ("QA.md", "SLIDES.md") and m.group(0) not in references:
                pending.append(f"{name}: {m.group(0)}")
    if pending:
        warnings.warn(UserWarning(f"{len(pending)} unfilled placeholders (fill from real logs or delete): " + "; ".join(pending)))


# --- PITCH.md structure + timing ---------------------------------------------
def _pitch_sections():
    s = sections(read("PITCH.md"))
    assert {"1", "2", "3"} <= set(s), f"PITCH.md needs sections 1/2/3, found {list(s)}"
    return s


@pytest.mark.parametrize("key,start,end", [("1", 0, 180), ("2", 180, 240), ("3", 0, 120)])
def test_beats_are_contiguous(key, start, end):
    bs = beats(_pitch_sections()[key])
    assert bs, f"no beats in section {key}"
    assert bs[0]["start"] == start and bs[-1]["end"] == end, (bs[0]["start"], bs[-1]["end"])
    for a, b in zip(bs, bs[1:]):
        assert a["end"] == b["start"], f"gap/overlap between '{a['title']}' and '{b['title']}'"
        assert a["end"] > a["start"]


@pytest.mark.parametrize("key", ["1", "2", "3"])
def test_spoken_words_fit_each_beat(key):
    for b in beats(_pitch_sections()[key]):
        words = sum(word_count(t) for who, t in spoken_lines(b["body"]) if not who.startswith("ALT"))
        limit = (b["end"] - b["start"]) * MAX_WORDS_PER_SECOND
        assert words <= limit, f"'{b['title']}': {words} words > {limit:.0f} allowed"


@pytest.mark.parametrize("key", ["1", "3"])
def test_demo_beats_have_screen_and_speech(key):
    for b in beats(_pitch_sections()[key]):
        assert "**Screen:**" in b["body"], f"'{b['title']}' lacks a Screen cue"
        assert any(not w.startswith("ALT") for w, _ in spoken_lines(b["body"])), f"'{b['title']}' has no spoken line"


def test_full_demo_beats_have_do_and_board_cues():
    for b in beats(_pitch_sections()["1"]):
        assert "**Do:**" in b["body"] and "**Board (real):**" in b["body"], b["title"]


def test_tier_1b_beats_have_alt_lines():
    for key in ("1", "3"):
        for b in beats(_pitch_sections()[key]):
            if "[1B" in b["title"]:
                assert any(w.startswith("ALT") for w, _ in spoken_lines(b["body"])), f"'{b['title']}' needs ALT lines"


def test_demo_uses_real_controls_and_actor_cues():
    full = _pitch_sections()["1"]
    for needle in ("USER BTN1", "Potentiometer", "USER BTN2", "TEAMMATE", "umbrella", "Owner tab", "Borrower B"):
        assert needle in full, needle


def test_criteria_close_has_three_lines_with_evidence():
    close = _pitch_sections()["2"]
    titles = [b["title"] for b in beats(close)]
    for crit in ("Creativity", "User interaction", "Use of the board"):
        b = next((x for x in beats(close) if x["title"] == crit), None)
        assert b, f"missing criterion '{crit}' in {titles}"
        assert "**Line:**" in b["body"] and "**Evidence:**" in b["body"], crit
        assert spoken_lines(b["body"]), crit


CRITERIA_KEYWORDS = {  # PLAN §10: one line per criterion, with these ideas in the spoken line
    "Creativity": [r"\blend\b", r"cancel", r"calls you back|last (?:one|person) out"],
    "User interaction": [r"zero steps", r"one step", r"button", r"speech", r"phone"],
    "Use of the board": [r"camera", r"U55", r"policy", r"GPU", r"BTN1", r"dial", r"speaker", r"UART"],
}


@pytest.mark.parametrize("crit", CRITERIA_KEYWORDS)
def test_criteria_lines_carry_plan_keywords(crit):
    b = next(x for x in beats(_pitch_sections()["2"]) if x["title"] == crit)
    spoken = " ".join(t for w, t in spoken_lines(b["body"]) if not w.startswith("ALT"))
    missing = [rx for rx in CRITERIA_KEYWORDS[crit] if not re.search(rx, spoken, re.IGNORECASE)]
    assert not missing, f"'{crit}' line lacks {missing}"


def test_pitch_timeline_matches_plan_beats():
    """PLAN §2 beat boundaries must be the same in the script."""
    plan_marks = set(re.findall(r"^\| (\d+:\d{2})–(\d+:\d{2}) \|", PLAN.read_text(encoding="utf-8"), re.MULTILINE))
    if not plan_marks:
        pytest.skip("PLAN §2 table not found")
    ours = {(f"{b['start']//60}:{b['start']%60:02d}", f"{b['end']//60}:{b['end']%60:02d}") for b in beats(_pitch_sections()["1"])}
    assert plan_marks == ours, f"PLAN {sorted(plan_marks)} vs PITCH {sorted(ours)}"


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
    "security camera with AI": [r"security camera", r"binary presence", r"exports no raw camera imagery", r"identif"],
    "is this common already (market)": [r"common", r"Logitech", r"Joan", r"Density", r"Butlr", r"auto-release",
                                        r"lends", r"hands it back", r"last person", r"cloud"],
    "RFID/NFC/radar": [r"RFID", r"NFC", r"radar", r"remotely", r"binary presence", r"protocol", r"last-out"],
    "BTN1 hold rule": [r"BTN1", r"every state", r"staff or the director", r"timer", r"checkout"],
    "session binding on reset": [r"reset", r"unbound", r"CHECKING", r"128-bit", r"bind_session", r"board_reset"],
    "camera privacy GDPR/DSG": [r"GDPR", r"DSG"],
    "real vs simulated labels": [r"`source`", r"`scene`", r"recorded hardware run"],
    "quiet student": [r"quiet", r"BTN1"],
    "why not cancel": [r"cancel", r"lend_ok"],
    "owner early / borrower stays": [r"arrives early", r"won't leave", r"HANDOVER_CHECK"],
    "reset during loan": [r"reset", r"wrong_boot", r"board_reset"],
    "UART vs Wi-Fi": [r"UART", r"Wi-Fi"],
    "radar / PIR": [r"radar", r"PIR"],
    "NPU + infer_ms": [r"U55", r"infer_ms"],
    "scale / MRBS": [r"MRBS", r"campus"],
    "costs": [r"cost"],
    "energy (measured only)": [r"energy", r"J25", r"measured"],
    "accessibility": [r"accessib", r"BTN2"],
    "small items": [r"keys", r"earbuds", r"limitation"],
    "EU AI Act": [r"AI Act", r"emotion"],
    "next steps": [r"BLE", r"signed", r"voice", r"next steps"],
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
    assert len(blocks) >= 2
    for blk in blocks:
        first = blk.strip().splitlines()[0]
        assert re.match(r"^(flowchart (LR|TD|TB|RL)|stateDiagram-v2)$", first), first
        opens = len(re.findall(r"^\s*subgraph\b", blk, re.MULTILINE))
        ends = len(re.findall(r"^\s*end\s*$", blk, re.MULTILINE))
        assert opens == ends, "unbalanced subgraph/end"
        for line in blk.splitlines():
            assert line.count("[") == line.count("]"), line
            assert line.count('"') % 2 == 0, line
            for label in re.findall(r'\["(.*?)"\]', line):
                assert not re.search(r'[()<>]', label.replace("<br/>", "")), f"risky char in label: {label}"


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


def test_architecture_chain_board_to_pwa():
    blk = next(b for b in mermaid_blocks() if b.strip().startswith("flowchart"))
    labels, parent, edges = _flowchart_graph(blk)

    def find(word):
        hits = [k for k, v in labels.items() if word.lower() in v.lower()]
        assert hits, f"no node labelled with '{word}'"
        return hits[0]

    cam, u55, pol, uart = find("USB camera"), find("person segmentation"), find("Policy"), find("UART")
    bridge, backend, pwa = find("bridge"), find("FastAPI"), find("PWA")
    chain = [cam, u55, pol, uart, bridge, backend, pwa]
    for a, b in zip(chain, chain[1:]):
        assert _reachable(edges, a, b), f"no path {labels[a]} -> {labels[b]}"
    m55 = find("Cortex-M55")
    for node in (u55, pol, uart):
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
    slide2 = next(body for n, t, body in slides() if "real" in t.lower())
    for value in _contract_enum("source") + _contract_enum("scene"):
        assert f"`{value}`" in slide2, f"provenance table misses `{value}`"


@pytest.mark.skipif(not CONTRACTS.exists(), reason="CONTRACTS.md not present")
def test_state_diagram_uses_only_contract_states():
    states = set(_contract_enum("state"))
    blk = next(b for b in mermaid_blocks() if b.strip().startswith("stateDiagram"))
    used = set(re.findall(r"\b([A-Z][A-Z_]{2,})\b", blk)) - {"BTN1"}
    assert used <= states, f"invented states: {used - states}"
    assert {"OFFERED", "LENT", "RETURN_NOTICE", "HANDOVER_CHECK", "DESK_CHECK", "OWNER_READY"} <= used


# --- consistency with the frozen contract --------------------------------------
def _vocabulary() -> set[str]:
    texts = [p.read_text(encoding="utf-8") for p in (CONTRACTS, PLAN, DESIGN_SPEC) if p.exists()]
    if WEB_DIR.exists():
        texts += [p.read_text(encoding="utf-8", errors="ignore") for p in WEB_DIR.glob("*.js")]
    return set(re.findall(r"\b[a-z][a-z0-9]*(?:_[a-z0-9]+)+\b", "\n".join(texts)))


@pytest.mark.skipif(not CONTRACTS.exists(), reason="CONTRACTS.md not present")
@pytest.mark.parametrize("name", MD_FILES)
def test_no_invented_protocol_identifiers(name):
    vocab = _vocabulary()
    unknown = set()
    for span in re.findall(r"`([^`\n]+)`", strip_code_blocks(read(name))):
        if re.search(r"[/\\]|\.py|\.md|\.txt", span):
            continue
        for ident in re.findall(r"\b[a-z][a-z0-9]*(?:_[a-z0-9]+)+\b", span):
            if ident not in vocab:
                unknown.add(ident)
    assert not unknown, f"identifiers not in CONTRACTS/PLAN/design/web: {sorted(unknown)}"


@pytest.mark.skipif(not CONTRACTS.exists(), reason="CONTRACTS.md not present")
@pytest.mark.parametrize("name", ["PITCH.md", "QA.md", "SLIDES.md", "REHEARSAL.md"])
def test_upper_snake_names_are_contract_states(name):
    states = set(_contract_enum("state"))
    used = set(re.findall(r"\b[A-Z][A-Z0-9]*(?:_[A-Z0-9]+)+\b", read(name)))
    assert used <= states, f"not CONTRACTS §2 states: {sorted(used - states)}"


@pytest.mark.skipif(not PLAN.exists(), reason="PLAN.md not present")
@pytest.mark.parametrize("name", ["PITCH.md", "REHEARSAL.md"])
def test_card_words_exist_in_plan_or_design(name):
    ref = norm_umlaut(PLAN.read_text(encoding="utf-8"))
    if DESIGN_SPEC.exists():
        ref += norm_umlaut(DESIGN_SPEC.read_text(encoding="utf-8"))
    pairs = re.findall(r"\b([A-ZÄÖÜ]{4,}(?: [A-ZÄÖÜ]{4,})?) / ([A-Z]{2,}(?: [A-Z]{2,})*)\b", read(name))
    assert pairs or name == "REHEARSAL.md"
    for de, en in pairs:
        assert norm_umlaut(de) in ref, f"card word '{de}' not in PLAN §4 / design spec"
        assert en in ref, f"card word '{en}' not in PLAN §4 / design spec"


# --- REHEARSAL.md -----------------------------------------------------------------
def test_rehearsal_has_required_items():
    text = read("REHEARSAL.md")
    for needle in ("OBS", "exposure", "white balance", "umbrella", "Lab audio ON", "USER BTN1", "Potentiometer",
                   "RECORDED HARDWARE RUN", "Never say \"live\"", "capture_baseline", "Timing marks", "Fallback lines",
                   "Cut version", "before 10:00"):
        assert needle in text, needle
    for i in range(1, 10):
        assert f"| F{i} |" in text, f"fallback F{i} missing"
    marks = re.findall(r"^\| (?:~)?(\d+:\d{2}) \|", text, re.MULTILINE)
    assert "0:15" in marks and "3:00" in marks, marks


# --- the hero timeline, replayed through the reference policy in sim/ (read-only) ---
# PITCH/REHEARSAL cue times in demo seconds (0 = the first spoken word; reset at T-0:20).
CUES = {"btn1": 35, "staff_clear": 40, "dial": 45, "borrow_a": 55, "borrow_b": 65, "owner": 85, "walkout": 105}
SIT_DOWN, REACT_S, BACK_FOR_S, RESET_AT, END_AT = 70, 5, 4, -20, 240
CLOCK_RX = re.compile(r'policy_time="(\d\d:\d\d)"; clock_scale=(\d+)')


def _fmt(sec: int) -> str:
    return f"{sec // 60}:{sec % 60:02d}"


def _load_sim():
    import sys
    old = sys.dont_write_bytecode
    sys.dont_write_bytecode = True          # never write __pycache__ into sim/ (not our folder)
    if str(ROOT) not in sys.path:
        sys.path.insert(0, str(ROOT))
    try:
        from sim import policy                # noqa: PLC0415
        return policy
    except Exception as e:                    # sim/ missing or mid-edit by its owner
        pytest.skip(f"sim/ not importable: {e}")
    finally:
        sys.dont_write_bytecode = old


def _replay(start: str, scale: int, latency_s: float, period_ms: int = 200):
    sp = _load_sim()
    try:
        clk = sp.ManualClock(0)
        b = sp.BoardPolicy(clk, source="camera_live_optical", scene="live_webcam")
    except (AttributeError, TypeError) as e:
        pytest.skip(f"sim/ API changed: {e}")
    ids, acks, trans = iter(range(1, 100_000)), {}, []
    alert = {"t": None}

    def cmd(tag, action, role, **params):
        i = next(ids)
        c = {"v": 1, "kind": "cmd", "room": b.room, "boot": b.boot, "id": i, "action": action, "role": role}
        c.update({"boot": "unbound", "nonce": "ab" * 16} if action == "bind_session" else {"expect_rev": b.rev})
        c.update(params)
        for o in b.handle_cmd(c):
            if isinstance(o, dict) and o.get("kind") == "ack":
                acks[tag] = o["reason"]

    def webcam(t):                            # (person in frame, umbrella on the window desk)
        person, umbrella = SIT_DOWN <= t < CUES["walkout"], t >= SIT_DOWN
        if alert["t"] is not None:
            back = alert["t"] + REACT_S
            person = person or back <= t < back + BACK_FOR_S
            umbrella = umbrella and t < back + 2
        return person, umbrella

    plan = [
        (-30, lambda: cmd("baseline", "capture_baseline", "director", confirmed_clean=True)),
        (RESET_AT, lambda: cmd("sync", "sync_policy", "director",
                               booking={"start": "14:00", "end": "15:00", "lend_ok": True},
                               policy={"grace_s": 600, "max_loan_s": 1800, "notice_s": 300,
                                       "obs_window_s": 3, "sensor_ttl_ms": 5000},
                               policy_time=start, clock_scale=scale)),
        (CUES["btn1"], b.press_btn1),
        (CUES["staff_clear"], lambda: cmd("staff_clear", "checkout", "staff")),
        (CUES["dial"], lambda: b.set_pot(20)),
        (CUES["borrow_a"], lambda: cmd("borrow_a", "borrow", "borrower", session="s-a")),
        (CUES["borrow_b"], lambda: cmd("borrow_b", "borrow", "borrower", session="s-b")),
        (CUES["owner"], lambda: cmd("owner", "owner_arrived", "owner")),
        (CUES["walkout"], lambda: cmd("left", "borrower_left", "borrower", session="s-a")),
    ]
    cmd("bind", "bind_session", "director")
    t, fid, last, step = -40.0, 0, None, period_ms / 1000
    while t <= END_AT:
        while plan and t >= plan[0][0]:
            plan.pop(0)[1]()
        person, umbrella = webcam(t - latency_s)
        fid += 1
        b.on_observation(sp.Observation(fid, clk.real_ms(), "person" if person else "none",
                                        desk={"window": int(umbrella), "center": 0, "door": 0}))
        b.tick()
        if b.state == "DESK_CHECK" and alert["t"] is None:
            alert["t"] = t
        if b.state != last:
            trans.append((round(t, 1), b.state))
            last = b.state
        clk.advance(period_ms)
        t += step
    return acks, trans


def _rehearsal_clocks():
    return [(s, int(k)) for s, k in CLOCK_RX.findall(read("REHEARSAL.md"))]


def test_rehearsal_names_the_demo_clocks_and_cues():
    assert ("14:05", 10) in _rehearsal_clocks() and ("14:06", 8) in _rehearsal_clocks()
    marks = set(re.findall(r"^\| (?:~)?(\d+:\d{2}) \|", read("REHEARSAL.md"), re.MULTILINE))
    for name, sec in CUES.items():
        assert _fmt(sec) in marks, f"cue {name} at {_fmt(sec)} is not a REHEARSAL timing mark"


@pytest.mark.parametrize("start,scale,latency_s", [("14:05", 10, 2), ("14:05", 10, 5),
                                                   ("14:06", 8, 2), ("14:06", 8, 5), ("14:06", 8, 8)])
def test_hero_timeline_on_reference_sim(start, scale, latency_s):
    acks, trans = _replay(start, scale, latency_s)
    states = [s for _, s in trans]

    def first(state):
        return next((t for t, s in trans if s == state), None)

    def at(sec):
        return [s for t, s in trans if t <= sec][-1]

    assert all(acks.get(k) == "accepted" for k in ("bind", "baseline", "sync", "staff_clear", "borrow_a",
                                                     "owner", "left")), acks
    assert acks.get("borrow_b") == "already_lent", acks
    assert first("OFFERED") is not None and first("OFFERED") <= 15, trans          # amber by 0:15
    assert at(CUES["btn1"] + 2) == "BOOKED_HELD", trans                            # the veto
    assert at(CUES["borrow_a"] - 1) == "OFFERED", trans                            # offer restored
    assert at(CUES["owner"] - 1) == "LENT" and at(CUES["owner"] + 1) == "RETURN_NOTICE", trans
    assert "HANDOVER_CHECK" not in states, f"notice ran out before the walkout: {trans}"
    dc = first("DESK_CHECK")
    assert dc is not None and CUES["walkout"] < dc < 120, trans                     # call-back before 2:00
    assert first("OWNER_READY") is not None and first("OWNER_READY") < 145, trans  # ready by 2:25
    assert at(END_AT) == "OWNER_READY", f"card must stay OWNER READY through the close: {trans}"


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
]
GOOD_CLAIMS = [
    "The board keeps only binary presence.",
    "It doesn't know that's an umbrella.",
    "We don't sign state frames yet; that is a next step.",
    "Our application exports no raw camera imagery; it processes frames locally.",
]


@pytest.mark.parametrize("sentence", BAD_CLAIMS)
def test_linter_flags_bad_claims(sentence):
    assert unexcused_hits(sentence), sentence


@pytest.mark.parametrize("sentence", GOOD_CLAIMS)
def test_linter_accepts_approved_claims(sentence):
    assert not unexcused_hits(sentence), sentence


def test_speaker_regex_matches_script_format():
    lines = spoken_lines('> **CHRISTO:** "Hello."\n> **TEAMMATE:** "Hi."\n> **ALT (speaker reverted):** "x"')
    assert [w for w, _ in lines] == ["CHRISTO", "TEAMMATE", "ALT (speaker reverted)"]
    assert len(spoken_lines(read("PITCH.md"))) >= 25, "spoken-line parser found too few lines in PITCH.md"
