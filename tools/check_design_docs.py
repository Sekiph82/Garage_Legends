#!/usr/bin/env python3
"""Offline checks for Garage Legends pre-gate design drafts (design/*.md) and their TASKS.md note.

Standard library only. No network, no Unity. These checks are documentation hygiene for
drafts written before the ENG-M24 / LFX-M14 / VUF-M11 gates. They are NOT a legal/IP clearance,
NOT Unity/device evidence and NOT an independent audit.

Usage:
    python tools/check_design_docs.py                        # check design/ and TASKS.md
    python tools/check_design_docs.py --base-ref 197af95     # TASKS.md base for the diff rule
    python tools/check_design_docs.py --reference-dir DIR    # also compare the reference table
                                                             # with upstream Level0N.unity files
                                                             # the caller supplies in DIR
    python tools/check_design_docs.py --self-test            # prove each rule rejects bad input

Reference modes:
- Default mode checks CONSISTENCY ONLY: the doc's reference table must match REFERENCE_FACTS
  below, but those constants were transcribed from the same review that produced the doc, so
  this mode does NOT independently verify the upstream values.
- `--reference-dir DIR` mode parses the caller-supplied upstream scene files (for example
  Level01.unity .. Level03.unity fetched read-only at daltonbr/Match3 026af1f) and compares the
  doc table directly with the values parsed from those files, and also the constants. This
  tool never downloads anything; provenance of the supplied files (commit, integrity) is the
  caller's responsibility and is reported as such.

Exit code 0 = all checks passed, 1 = at least one violation, 2 = usage/setup error.
"""
from __future__ import annotations

import argparse
import re
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
DESIGN_DIR = REPO_ROOT / "design"
TASKS_PATH = REPO_ROOT / "TASKS.md"
DEFAULT_BASE_REF = "197af95"

REQUIRED_HEADER_FIELDS = ("Task ID:", "Status:", "Owner approval:", "Gate:")
ALLOWED_STATUS = ("DRAFT_PENDING_INDEPENDENT_QA", "IMPLEMENTED_PARTIAL")

# Reference facts for daltonbr/Match3 @ 026af1f, Level01-03 (see design/GAR-G03-001_*.md).
# Each tuple: kind, board, budget, 1/2/3-star score, pre-placed blockers.
REFERENCE_FACTS = {
    "Level01": ("Moves", "6x7", "14 moves", "15000/18000/21000", "0"),
    "Level02": ("Obstacle", "9x9", "15 moves", "10000/20000/30000", "9"),
    "Level03": ("Timer", "8x8", "90 seconds", "50000/60000/75000", "0"),
}
REFERENCE_TARGETS = {"Level01": 15000, "Level03": 50000}

# Garage Legends creative names from the TASKS.md product thesis. Any block that uses one
# must say "proposal pending owner approval" (singular or plural).
CREATIVE_TERMS = (
    "wrench", "golden wrench", "piston", "alloy wheel", "battery", "headlight", "turbo",
    "rust", "oil spill", "locked toolbox", "metal panel", "metal panels", "heavy tire",
    "heavy tires", "nitro", "welding flash", "car panel", "Old Workshop", "American Classics",
    "Retro European", "Japanese Legends", "Vintage Racing", "Dream Garage",
)
PENDING_PHRASE = re.compile(r"proposals?\s+pending\s+owner\s+approval", re.IGNORECASE)

APPROVAL_CLAIM = re.compile(
    r"owner[\s-]+approved"
    r"|approved\s+by\s+(?:the\s+)?owner"
    r"|owner\s+(?:has\s+)?(?:signed\s+off|accepted)"
    r"|signed\s+off\s+by\s+(?:the\s+)?owner"
    r"|owner\s+approval:\s*`?(?:granted|given|received|obtained|done|yes|approved|not\s+required)",
    re.IGNORECASE)

# Licence: the reference stays inspiration only; the draft must not rely on the MIT grant.
LICENCE_DISCLAIMER = re.compile(r"does\s+not\s+rely\s+on\s+the\s+MIT\s+licen[cs]e", re.IGNORECASE)
LICENCE_RELIANCE = (
    re.compile(r"(?<!not\s)\brel(?:y|ies|ying)\s+on\s+the\s+MIT", re.IGNORECASE),
    re.compile(r"MIT\s+licen[cs]e\s+(?:permits|allows|lets)\s+(?:us|Garage)", re.IGNORECASE),
    re.compile(r"\b(?:we|Garage\s+Legends)\s+(?:may|can)\s+(?:reuse|copy|import)", re.IGNORECASE),
    re.compile(r"\breuse\s+(?:is\s+)?(?:now\s+)?(?:permitted|allowed|cleared)", re.IGNORECASE),
)

# Engine type names: any block naming one must say NOT_VERIFIED. ProgressAction is the
# TASKS.md abstract name and is not treated as an Engine type mapping.
ENGINE_TYPE = re.compile(
    r"\b(?:GoalKind\.\w+|ConvertLeftoverMoves|PostWinPolicy|LevelTerminalOutcome|"
    r"GoalDefinition|PluginKind\.\w+)\b")

# Copied Unity/C# source or scene YAML.
COPY_MARKERS = (
    re.compile(r"```\s*(csharp|cs|c#)\b", re.IGNORECASE),
    re.compile(r"\bMonoBehaviour\b"),
    re.compile(r"^--- !u!", re.MULTILINE),
    re.compile(r"\bnamespace\s+Match3\b"),
    re.compile(r"\bm_ObjectHideFlags\b"),
    re.compile(r"\busing\s+UnityEngine\b"),
    re.compile(r"\bpublic\s+(?:(?:sealed|static|abstract|partial|override|virtual)\s+)*"
               r"(?:class|enum|void|int)\s+\w"),
    re.compile(r"\bguid:\s*[0-9a-fA-F]{8,}"),
    re.compile(r"\bfileID:\s*-?\d+"),
    # Bare Unity asset GUID (exactly 32 hex digits; a 40-hex git SHA does not match).
    re.compile(r"(?<![0-9A-Fa-f])[0-9A-Fa-f]{32}(?![0-9A-Fa-f])"),
)
# Markdown indented code block: a line with 4+ leading spaces or a tab right after a blank line
# (list continuations follow a non-blank line). Any indented line that looks like C# also fails.
INDENTED_CODE_START = re.compile(r"(?:\A|\n[ \t]*\n)((?: {4,}|\t)\S[^\n]*)")
INDENTED_LINE = re.compile(r"^(?: {4,}|\t)(\S.*)$", re.MULTILINE)
# ASCII board grids: 3+ consecutive lines of single-character cells, e.g. "X . B ." or
# "XX.B", or table rows whose cells are all single characters.
GRID_LINE = re.compile(r"^\s*(?:[.#*+@xXoObB0-9_-](?:\s+|$)){4,}$|^\s*[.#*+@xXoObB_-]{4,}\s*$")
GRID_TABLE_ROW = re.compile(r"^\s*\|(?:\s*\S\s*\|){4,}\s*$")
MIN_GRID_LINES = 3

# Monetization / tracking: any block naming one of these must also negate it.
MONETIZATION_TERM = re.compile(
    r"\bads\b|\badvert\w*|\brewarded\s+ad\b|\bad\s+(?:placement|network|unit)s?\b|\bIAP\b"
    r"|\bin-app\s+purchas\w*|\btracking\b|\banalytics\b|\btelemetry\b|\bmonetization\b"
    r"|\battribution\b", re.IGNORECASE)
# Timed play: blocks about our levels must negate it; other blocks must be reference-only
# (name a reference level) or negate it.
TIMED_TERM = re.compile(
    r"\btim(?:er|ed)\b|\bcountdown\b|\bclock\b|\btime\s+(?:limit|pressure|budget)\b"
    r"|\b\d+[- ]seconds?\b", re.IGNORECASE)
# "OFF" counts only in capitals (so "drop-off" is not a negation); "stays off" in any case.
NEGATION = re.compile(r"(?i:\b(?:no|not|never|without|disabled|excluded)\b|\bstays?\s+off\b)"
                      r"|\bOFF\b")
OUR_LEVEL = re.compile(r"\bL[1-9]\b|\bGAR-G03-00[2-9]\b|Garage\s+Legends|\bour\s+levels?\b")
REFERENCE_LEVEL = re.compile(r"\bLevel0[1-3]\b")

# Completion claims in a TASKS.md note or a draft. No exceptions are stripped (fail closed).
NOTE_CLAIM = re.compile(r"\b(?:PASS(?:ED)?|DONE|ACCEPTED|CLOSED|COMPLETE[D]?)\b", re.IGNORECASE)
DOC_CLAIM = re.compile(
    r"\b(?:(?:Claude\s+|independent\s+)?QA|audit(?:ed)?)\s+(?:PASS(?:ED)?|DONE|ACCEPTED)\b"
    r"|\b(?:marked|is|now)\s+(?:PASS(?:ED)?|DONE|ACCEPTED)\b"
    r"|\bGAR-G\d\d-\d{3}\s*(?::|is|=)?\s*(?:PASS(?:ED)?|DONE|ACCEPTED)\b")
CODE_FENCE = re.compile(r"^```[^\n]*\n(.*?)^```", re.MULTILINE | re.DOTALL)
CSHARP_KEYWORD = re.compile(
    r"\b(using|namespace|class|struct|enum|void|public|private|protected|static|override)\b")
CSHARP_PUNCT = re.compile(r"[;{}]\s*$", re.MULTILINE)

# Exact layouts: coordinate lists or scene-style x/y lines.
COORD_TUPLE = re.compile(r"\(\s*\d+\s*,\s*\d+\s*\)")
SCENE_XY = re.compile(r"^\s*-?\s*(?:x|y):\s*\d+\s*$", re.MULTILINE)
MAX_COORD_TUPLES = 1

TASK_ID = "GAR-G03-001"


def _term_pattern(term: str) -> re.Pattern:
    escaped = r"[\s-]+".join(re.escape(p) for p in term.split())
    return re.compile(r"(?<![A-Za-z])" + escaped + r"(?![A-Za-z])", re.IGNORECASE)


CREATIVE_PATTERNS = tuple((t, _term_pattern(t)) for t in CREATIVE_TERMS)


def blocks(text: str):
    """Yield (start_line, block_text). A block is a table row, a heading, or a paragraph /
    list item including its indented continuation lines."""
    current, start = [], 0
    for number, line in enumerate(text.splitlines(), 1):
        stripped = line.strip()
        new_item = (not stripped or stripped.startswith(("|", "#", "- ", "* "))
                    or re.match(r"^\d+\.\s", stripped))
        if new_item and current:
            yield start, "\n".join(current)
            current = []
        if not stripped:
            continue
        if stripped.startswith(("|", "#")):
            yield number, line
            continue
        if not current:
            start = number
        current.append(line)
    if current:
        yield start, "\n".join(current)


def _line(text: str, pos: int) -> int:
    return text.count("\n", 0, pos) + 1


def check_headers(name: str, text: str) -> list[str]:
    errors = []
    head = "\n".join(text.splitlines()[:25])
    for field in REQUIRED_HEADER_FIELDS:
        if not re.search(r"^" + re.escape(field), head, re.MULTILINE):
            errors.append(f"{name}: missing header field '{field}' in first 25 lines")
    status = re.search(r"^Status:\s*`?([A-Z_]+)", head, re.MULTILINE)
    if status and status.group(1) not in ALLOWED_STATUS:
        errors.append(f"{name}: status '{status.group(1)}' not in {ALLOWED_STATUS}")
    if not re.search(r"^Owner approval:\s*required\b", head, re.MULTILINE):
        errors.append(f"{name}: header must say 'Owner approval: required'")
    for match in APPROVAL_CLAIM.finditer(text):
        errors.append(f"{name}:{_line(text, match.start())}: claims owner approval "
                      f"('{match.group(0)}')")
    return errors


def check_creative_proposals(name: str, text: str) -> list[str]:
    errors = []
    for start, block in blocks(text):
        if block.lstrip().startswith("#"):
            continue
        used = [t for t, p in CREATIVE_PATTERNS if p.search(block)]
        if used and not PENDING_PHRASE.search(block):
            errors.append(f"{name}:{start}: creative term(s) {used} without "
                          "'proposal pending owner approval' in the same block")
    return errors


def check_licence(name: str, text: str) -> list[str]:
    errors = []
    if re.search(r"\bdaltonbr\b|Daltonbr", text) and not LICENCE_DISCLAIMER.search(text):
        errors.append(f"{name}: reference note must state it does not rely on the MIT licence")
    for pattern in LICENCE_RELIANCE:
        for match in pattern.finditer(text):
            errors.append(f"{name}:{_line(text, match.start())}: licence reliance "
                          f"('{match.group(0)}')")
    return errors


def check_engine_mapping(name: str, text: str) -> list[str]:
    errors = []
    found_any = False
    for start, block in blocks(text):
        if ENGINE_TYPE.search(block):
            found_any = True
            if "NOT_VERIFIED" not in block:
                errors.append(f"{name}:{start}: Engine type mapping without NOT_VERIFIED")
    if found_any and not re.search(r"not\s+frozen", text, re.IGNORECASE):
        errors.append(f"{name}: Engine mapping present but the note never says 'not frozen'")
    return errors


def check_copy_and_layout(name: str, text: str) -> list[str]:
    errors = []
    for pattern in COPY_MARKERS:
        match = pattern.search(text)
        if match:
            errors.append(f"{name}:{_line(text, match.start())}: looks like copied Unity/C# "
                          f"({pattern.pattern})")
    for block in CODE_FENCE.finditer(text):
        body = block.group(1)
        if CSHARP_KEYWORD.search(body) and CSHARP_PUNCT.search(body):
            errors.append(f"{name}:{_line(text, block.start())}: code fence looks like C#")
    tuples = COORD_TUPLE.findall(text)
    if len(tuples) > MAX_COORD_TUPLES:
        errors.append(f"{name}: {len(tuples)} coordinate tuples; exact layouts must not be copied")
    match = SCENE_XY.search(text)
    if match:
        errors.append(f"{name}:{_line(text, match.start())}: scene-style x/y layout line")
    match = INDENTED_CODE_START.search(text)
    if match:
        errors.append(f"{name}:{_line(text, match.start(1))}: indented code block")
    for match in INDENTED_LINE.finditer(text):
        body = match.group(1)
        if CSHARP_KEYWORD.search(body) and re.search(r"[;{}]\s*$", body):
            errors.append(f"{name}:{_line(text, match.start())}: indented line looks like C#")
    run_start, run_len = 0, 0
    lines = text.splitlines()
    for number, line in enumerate(lines + [""], 1):
        if GRID_LINE.match(line) or GRID_TABLE_ROW.match(line):
            run_start = run_start if run_len else number
            run_len += 1
            continue
        if run_len >= MIN_GRID_LINES:
            errors.append(f"{name}:{run_start}: ASCII board grid ({run_len} lines); "
                          "exact layouts must not be copied")
        run_len = 0
    return errors


def check_policy_scope(name: str, text: str) -> list[str]:
    """Ads/IAP/tracking must only appear negated; timed play must not be adopted."""
    errors = []
    for start, block in blocks(text):
        if block.lstrip().startswith("#"):
            continue
        if MONETIZATION_TERM.search(block) and not NEGATION.search(block):
            errors.append(f"{name}:{start}: ads/IAP/tracking mentioned without a negation "
                          "(they stay OFF pending owner decision)")
        if TIMED_TERM.search(block):
            ours = OUR_LEVEL.search(block)
            reference = REFERENCE_LEVEL.search(block)
            if (ours or not reference) and not NEGATION.search(block):
                errors.append(f"{name}:{start}: timed play adopted for our levels "
                              "(Timed mode stays OFF, GAR-G12-011)")
    claim = DOC_CLAIM.search(text)
    if claim:
        errors.append(f"{name}:{_line(text, claim.start())}: completion claim "
                      f"('{claim.group(0)}')")
    return errors


def parse_reference_table(text: str) -> dict:
    section = re.search(r"<!-- REFERENCE-TABLE:BEGIN -->(.*?)<!-- REFERENCE-TABLE:END -->",
                        text, re.DOTALL)
    if not section:
        return {}
    rows = {}
    for line in section.group(1).splitlines():
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) == 7 and re.fullmatch(r"Level0\d", cells[0]):
            rows[cells[0]] = cells
    return rows


def check_reference_table(name: str, text: str) -> list[str]:
    rows = parse_reference_table(text)
    if not rows:
        return [f"{name}: missing REFERENCE-TABLE block"]
    errors = []
    if set(rows) != set(REFERENCE_FACTS):
        errors.append(f"{name}: reference rows {sorted(rows)} != {sorted(REFERENCE_FACTS)}")
    for level, (kind, board, budget, stars, blockers) in REFERENCE_FACTS.items():
        cells = rows.get(level)
        if not cells:
            continue
        got = (cells[1], cells[2], cells[3], cells[5], cells[6])
        if got != (kind, board, budget, stars, blockers):
            errors.append(f"{name}: {level} row {got} != reference {(kind, board, budget, stars, blockers)}")
        target = REFERENCE_TARGETS.get(level)
        if target is not None and f">= {target}" not in cells[4]:
            errors.append(f"{name}: {level} win condition must state score >= {target}")
    return errors


def facts_from_scene(scene: str) -> dict:
    def num(key):
        m = re.search(r"^\s+" + key + r":\s*(\d+)\s*$", scene, re.MULTILINE)
        return int(m.group(1)) if m else None
    pieces = re.search(r"^  initialPieces:(.*?)(?=^--- |\Z)", scene, re.MULTILINE | re.DOTALL)
    blockers = len(re.findall(r"^\s+- type: 2\s*$", pieces.group(1), re.MULTILINE)) if pieces else 0
    return {"x": num("xDim"), "y": num("yDim"), "moves": num("numMoves"),
            "seconds": num("timeInSeconds"), "target": num("targetScore"),
            "stars": (num("score1Star"), num("score2Star"), num("score3Star")),
            "blockers": blockers}


def scene_kind(facts: dict) -> str | None:
    if facts["seconds"] is not None:
        return "Timer"
    if facts["moves"] is not None and facts["target"] is not None:
        return "Moves"
    if facts["moves"] is not None:
        return "Obstacle"
    return None


def check_doc_against_scenes(name: str, text: str, reference_dir: Path) -> list[str]:
    """Compare the doc's reference table directly with caller-supplied upstream scenes,
    without going through REFERENCE_FACTS (breaks the doc -> constants circularity)."""
    rows = parse_reference_table(text)
    if not rows:
        return [f"{name}: missing REFERENCE-TABLE block"]
    errors = []
    for level, cells in sorted(rows.items()):
        candidates = [p for p in reference_dir.iterdir() if p.name.endswith(f"{level}.unity")]
        if len(candidates) != 1:
            errors.append(f"{name}: upstream scene for {level} not supplied in {reference_dir}")
            continue
        facts = facts_from_scene(candidates[0].read_text(encoding="utf-8-sig"))
        budget = (f"{facts['seconds']} seconds" if facts["seconds"] is not None
                  else f"{facts['moves']} moves")
        expected = {
            "kind": scene_kind(facts), "board": f"{facts['x']}x{facts['y']}", "budget": budget,
            "stars": "/".join(str(s) for s in facts["stars"]), "blockers": str(facts["blockers"]),
        }
        got = {"kind": cells[1], "board": cells[2], "budget": cells[3], "stars": cells[5],
               "blockers": cells[6]}
        for key in expected:
            if got[key] != expected[key]:
                errors.append(f"{name}: {level} {key} '{got[key]}' != upstream '{expected[key]}'")
        if facts["target"] is not None and f">= {facts['target']}" not in cells[4]:
            errors.append(f"{name}: {level} win condition lacks upstream target >= {facts['target']}")
    return errors


def check_against_upstream(reference_dir: Path) -> list[str]:
    """Compare REFERENCE_FACTS with Level0N.unity files the caller supplied (read-only)."""
    errors = []
    for level, (kind, board, budget, stars, blockers) in REFERENCE_FACTS.items():
        candidates = [p for p in reference_dir.iterdir() if p.name.endswith(f"{level}.unity")]
        if len(candidates) != 1:
            errors.append(f"upstream: expected one *{level}.unity in {reference_dir}")
            continue
        facts = facts_from_scene(candidates[0].read_text(encoding="utf-8-sig"))
        if f"{facts['x']}x{facts['y']}" != board:
            errors.append(f"upstream {level}: board {facts['x']}x{facts['y']} != {board}")
        amount, unit = budget.split()
        got_budget = facts["moves"] if unit == "moves" else facts["seconds"]
        if got_budget != int(amount):
            errors.append(f"upstream {level}: budget {got_budget} != {budget}")
        if "/".join(str(s) for s in facts["stars"]) != stars:
            errors.append(f"upstream {level}: stars {facts['stars']} != {stars}")
        if facts["blockers"] != int(blockers):
            errors.append(f"upstream {level}: blockers {facts['blockers']} != {blockers}")
        if facts["target"] != REFERENCE_TARGETS.get(level):
            errors.append(f"upstream {level}: target {facts['target']} != {REFERENCE_TARGETS.get(level)}")
    return errors


def check_tasks_diff(base: str, new: str, task_id: str = TASK_ID) -> list[str]:
    """Only the task row may change, only by appending a note, and it must stay unchecked."""
    errors = []
    base_lines, new_lines = base.splitlines(), new.splitlines()
    if len(base_lines) != len(new_lines):
        return [f"TASKS.md: line count changed {len(base_lines)} -> {len(new_lines)}"]
    changed = [i for i, (a, b) in enumerate(zip(base_lines, new_lines)) if a != b]
    if not changed:
        return [f"TASKS.md: {task_id} row has no status note"]
    for i in changed:
        if f"**{task_id} " not in base_lines[i]:
            errors.append(f"TASKS.md:{i + 1}: line other than {task_id} changed")
            continue
        old, row = base_lines[i], new_lines[i]
        if not row.startswith(old):
            errors.append(f"TASKS.md:{i + 1}: {task_id} row edited, not appended to")
        if not row.startswith("- [ ] "):
            errors.append(f"TASKS.md:{i + 1}: {task_id} checkbox must stay [ ]")
        note = row[len(old):] if row.startswith(old) else row
        if "IMPLEMENTED_PARTIAL" not in note:
            errors.append(f"TASKS.md:{i + 1}: appended note must say IMPLEMENTED_PARTIAL")
        claim = NOTE_CLAIM.search(note)
        if claim:
            errors.append(f"TASKS.md:{i + 1}: appended note must not contain completion word "
                          f"'{claim.group(0)}' (no exceptions; say BLOCKED/pending instead)")
    return errors


def check_text(name: str, text: str) -> list[str]:
    errors = []
    errors += check_headers(name, text)
    errors += check_creative_proposals(name, text)
    errors += check_licence(name, text)
    errors += check_engine_mapping(name, text)
    errors += check_copy_and_layout(name, text)
    errors += check_policy_scope(name, text)
    if name.startswith(TASK_ID):
        errors += check_reference_table(name, text)
    return errors


def git_show(ref: str, path: str) -> str | None:
    try:
        out = subprocess.run(["git", "-C", str(REPO_ROOT), "show", f"{ref}:{path}"],
                             capture_output=True, check=True)
    except (OSError, subprocess.CalledProcessError):
        return None
    return out.stdout.decode("utf-8")


def run(base_ref: str, reference_dir: Path | None) -> int:
    files = sorted(DESIGN_DIR.glob("*.md")) if DESIGN_DIR.is_dir() else []
    if not files:
        print(f"ERROR: no design/*.md files in {DESIGN_DIR}", file=sys.stderr)
        return 2
    errors = []
    for path in files:
        errors += check_text(path.name, path.read_text(encoding="utf-8"))
    base = git_show(base_ref, "TASKS.md")
    if base is None:
        print(f"ERROR: cannot read TASKS.md at base ref {base_ref}", file=sys.stderr)
        return 2
    errors += check_tasks_diff(base, TASKS_PATH.read_text(encoding="utf-8"))
    checked_upstream = False
    if reference_dir is not None:
        if not reference_dir.is_dir():
            print(f"ERROR: reference dir not found: {reference_dir}", file=sys.stderr)
            return 2
        errors += check_against_upstream(reference_dir)
        for path in files:
            if path.name.startswith(TASK_ID):
                errors += check_doc_against_scenes(path.name, path.read_text(encoding="utf-8"),
                                                   reference_dir)
        checked_upstream = True
    for err in errors:
        print("FAIL", err)
    mode = ("reference table compared with caller-supplied upstream scenes "
            "(file provenance is the caller's responsibility)" if checked_upstream else
            "reference table checked for CONSISTENCY ONLY (upstream values NOT verified; "
            "use --reference-dir)")
    print(f"checked {len(files)} design file(s), TASKS.md vs {base_ref}; {mode}; "
          f"{len(errors)} violation(s)")
    return 1 if errors else 0


def self_test() -> int:
    good = (DESIGN_DIR / f"{TASK_ID}_reference_objectives.md").read_text(encoding="utf-8")
    name = f"{TASK_ID}_reference_objectives.md"
    base_row = f"- [ ] **{TASK_ID} Document first 3 reference objectives** `PLANNED/GATED`."
    base_tasks = f"# T\n{base_row}\n- [ ] **GAR-G03-002 Level 1** `PLANNED/GATED`.\n"
    note = " **Status note:** `IMPLEMENTED_PARTIAL`; checkbox intentionally left open."
    good_tasks = base_tasks.replace(base_row, base_row + note)
    scene_ok = ("  xDim: 6\n  yDim: 7\n  initialPieces: []\n--- !u!1 &1\n"
                "  score1Star: 15000\n  score2Star: 18000\n  score3Star: 21000\n"
                "  numMoves: 14\n  targetScore: 15000\n")
    doc_cases = [
        ("good document passes", good, False),
        ("status PASS rejected", good.replace("Status: `IMPLEMENTED_PARTIAL`", "Status: `PASS`"), True),
        ("owner approval not required rejected",
         good.replace("Owner approval: required", "Owner approval: not required"), True),
        ("owner-approved claim rejected", good + "\nThe wrench piece was owner-approved.\n", True),
        ("creative term without pending marker", good + "\nL1 collects turbo pieces.\n", True),
        ("creative term with pending marker",
         good + "\nL1 collects turbo pieces (proposal pending owner approval).\n", False),
        ("world name without marker", good + "\nL1 is set in the Old Workshop.\n", True),
        ("missing licence disclaimer",
         good.replace("does not rely on the MIT licence", "notes the MIT licence"), True),
        ("licence reliance rejected", good + "\nThe MIT licence permits us to reuse it.\n", True),
        ("we may reuse rejected", good + "\nWe may reuse the reference scenes.\n", True),
        ("engine mapping without NOT_VERIFIED",
         good + "\n| x | `GoalKind.RescueDrop` for L5 | adopted |\n", True),
        ("engine mapping with NOT_VERIFIED",
         good + "\n| x | `GoalKind.RescueDrop` for L5 | NOT_VERIFIED |\n", False),
        ("not frozen statement required",
         good.replace("not frozen", "stable"), True),
        ("copied C# fence", good + "\n```csharp\nint a;\n```\n", True),
        ("unlabelled C# fence", good + "\n```\nprivate int moves;\n```\n", True),
        ("copied scene YAML", good + "\n--- !u!114 &1\n", True),
        ("public class in prose", good + "\nsee public class LevelMoves here\n", True),
        ("exact layout coordinates", good + "\nBlockers at (1,4) (3,4) (5,4).\n", True),
        ("scene x/y lines", good + "\n    x: 1\n    y: 4\n", True),
        ("reference value wrong", good.replace("| 14 moves |", "| 15 moves |", 1), True),
        ("reference target wrong", good.replace("score >= 50000", "score >= 40000"), True),
        ("reference table missing", good.replace("<!-- REFERENCE-TABLE:BEGIN -->", ""), True),
        # Hardening (2026-12-14 QA follow-up): completion claims in the draft
        ("doc claims Claude QA PASS", good + "\nThis draft got a Claude QA PASS.\n", True),
        ("doc claims task DONE", good + "\nGAR-G03-001 is DONE.\n", True),
        ("doc claims ACCEPTED", good + "\nThe note is now ACCEPTED.\n", True),
        # ads / IAP / tracking
        ("ads adopted", good + "\nShow rewarded ads after L2.\n", True),
        ("IAP adopted", good + "\nOffer an IAP starter pack after the FTUE.\n", True),
        ("tracking adopted", good + "\nEnable analytics tracking of tutorial drop-off.\n", True),
        ("ads negated is fine", good + "\nThe FTUE shows no ads and no IAP offers.\n", False),
        ("lowercase 'off' is not a negation", good + "\nTurn analytics on, then drop-off reports.\n", True),
        # timed play
        ("timer adopted for L3", good + "\nL3 uses a 60-second timer.\n", True),
        ("countdown adopted for our levels",
         good + "\nGarage Legends L4 adds a countdown clock.\n", True),
        ("unattributed timed rule", good + "\nAdd a time limit to the first chapter.\n", True),
        ("reference timer description is fine",
         good + "\nLevel03 runs a clock as reference context.\n", False),
        ("timed play negated is fine", good + "\nL3 has no timer; Timed stays OFF.\n", False),
        # indented code, bare GUIDs, ASCII grids
        ("indented code block", good + "\n\n    int moves = 14;\n", True),
        ("indented C# line in list", good + "\n- note\n    private int moves;\n", True),
        ("tab-indented block", good + "\n\n\tvar x = 1\n", True),
        ("list continuation is fine", good + "\n- item one\n  continues here.\n", False),
        ("bare 32-hex GUID", good + "\nAsset b7a68c654b9c3a44c9d3df16fa71210c here.\n", True),
        ("40-hex git SHA is fine",
         good + "\nSee 026af1f6663e8656e8d12616d4d5873c8a308aa0.\n", False),
        ("ASCII grid spaced", good + "\nX . . B . .\n. X . . B .\nB . X . . .\n", True),
        ("ASCII grid dense", good + "\nXX.B..\n.XB...\nB..X..\n", True),
        ("ASCII grid table", good + "\n| X | . | B | . |\n| . | X | . | B |\n| B | . | X | . |\n", True),
        ("two grid-like lines are fine", good + "\nX . . B\n. X . .\n", False),
    ]
    tasks_cases = [
        ("tasks: append-only note passes", good_tasks, False),
        ("tasks: no note", base_tasks, True),
        ("tasks: checkbox ticked", good_tasks.replace("- [ ] **GAR-G03-001", "- [x] **GAR-G03-001"), True),
        ("tasks: other row changed", good_tasks.replace("Level 1**", "Level One**"), True),
        ("tasks: row rewritten", good_tasks.replace("`PLANNED/GATED`. **Status", "`DONE`. **Status"), True),
        ("tasks: note claims PASS", good_tasks.replace("IMPLEMENTED_PARTIAL", "IMPLEMENTED_PARTIAL, PASS"), True),
        ("tasks: note without IMPLEMENTED_PARTIAL", good_tasks.replace("IMPLEMENTED_PARTIAL", "DRAFT"), True),
        ("tasks: line added", good_tasks + "- [ ] extra\n", True),
        ("tasks: note claims Claude QA PASS",
         good_tasks.replace("checkbox intentionally", "Claude QA PASS; checkbox intentionally"), True),
        ("tasks: note claims independent PASS",
         good_tasks.replace("checkbox intentionally", "independent PASS; checkbox intentionally"), True),
        ("tasks: note claims DONE", good_tasks.replace("checkbox intentionally", "DONE; checkbox intentionally"), True),
        ("tasks: note claims accepted",
         good_tasks.replace("checkbox intentionally", "accepted; checkbox intentionally"), True),
    ]
    failures = 0
    total = 0
    for label, text, expect in doc_cases:
        got = check_text(name, text)
        ok = bool(got) == expect
        total += 1
        failures += 0 if ok else 1
        print(f"{'PASS' if ok else 'FAIL'} self-test: {label} -> {len(got)} violation(s)")
    for label, text, expect in tasks_cases:
        got = check_tasks_diff(base_tasks, text)
        ok = bool(got) == expect
        total += 1
        failures += 0 if ok else 1
        print(f"{'PASS' if ok else 'FAIL'} self-test: {label} -> {len(got)} violation(s)")
    # Upstream scene parser: a correct and a tampered Level01 scene.
    facts = facts_from_scene(scene_ok)
    ok = facts["x"] == 6 and facts["y"] == 7 and facts["moves"] == 14 and facts["blockers"] == 0
    bad = facts_from_scene(scene_ok.replace("numMoves: 14", "numMoves: 20"))
    ok = ok and bad["moves"] == 20
    total += 1
    failures += 0 if ok else 1
    print(f"{'PASS' if ok else 'FAIL'} self-test: scene parser reads and detects tampering")
    # --reference-dir mode: synthetic caller-supplied scenes in a temp dir (no download).
    import tempfile
    def scene(x, y, stars, moves=None, seconds=None, target=None, blockers=0):
        pieces = "".join("  - type: 2\n    x: 0\n    y: 0\n" for _ in range(blockers))
        body = f"  xDim: {x}\n  yDim: {y}\n  initialPieces:{' []' if not blockers else ''}\n{pieces}"
        body += "--- !u!114 &2\n"
        body += "".join(f"  score{i + 1}Star: {v}\n" for i, v in enumerate(stars))
        if moves is not None:
            body += f"  numMoves: {moves}\n"
        if seconds is not None:
            body += f"  timeInSeconds: {seconds}\n"
        if target is not None:
            body += f"  targetScore: {target}\n"
        return body
    true_scenes = {
        "Level01": scene(6, 7, (15000, 18000, 21000), moves=14, target=15000),
        "Level02": scene(9, 9, (10000, 20000, 30000), moves=15, blockers=9),
        "Level03": scene(8, 8, (50000, 60000, 75000), seconds=90, target=50000),
    }
    dir_cases = [
        ("reference-dir: matching scenes pass", true_scenes, good, False),
        ("reference-dir: tampered upstream moves",
         dict(true_scenes, Level01=true_scenes["Level01"].replace("numMoves: 14", "numMoves: 20")),
         good, True),
        ("reference-dir: tampered upstream blockers",
         dict(true_scenes, Level02=scene(9, 9, (10000, 20000, 30000), moves=15, blockers=8)),
         good, True),
        ("reference-dir: doc and constants agree but upstream differs (circularity broken)",
         dict(true_scenes, Level03=true_scenes["Level03"].replace("timeInSeconds: 90",
                                                                 "timeInSeconds: 120")),
         good, True),
        ("reference-dir: missing scene file",
         {k: v for k, v in true_scenes.items() if k != "Level02"}, good, True),
    ]
    for label, scenes, text, expect in dir_cases:
        with tempfile.TemporaryDirectory() as tmp:
            for level, body in scenes.items():
                (Path(tmp) / f"Assets_Scenes_{level}.unity").write_text(body, encoding="utf-8")
            got = check_doc_against_scenes(name, text, Path(tmp))
            got += check_against_upstream(Path(tmp))
        ok = bool(got) == expect
        total += 1
        failures += 0 if ok else 1
        print(f"{'PASS' if ok else 'FAIL'} self-test: {label} -> {len(got)} violation(s)")
    print(f"self-test: {total - failures}/{total} cases behaved as expected")
    return 1 if failures else 0


def main() -> int:
    parser = argparse.ArgumentParser(add_help=True)
    parser.add_argument("--self-test", action="store_true")
    parser.add_argument("--base-ref", default=DEFAULT_BASE_REF)
    parser.add_argument("--reference-dir", type=Path)
    args = parser.parse_args()
    if args.self_test:
        return self_test()
    return run(args.base_ref, args.reference_dir)


if __name__ == "__main__":
    sys.exit(main())
