#!/usr/bin/env python3
r"""Storytime spike 2 -- audition SCORER (the link that decides the verdict).

Every other link in this instrument is machine-checked and fails closed: the
driver seals the manifest to the clip bytes, the packager refuses an unscorable
roster, the text gate refuses a clip whose words drifted.  The link that
actually decides GO / NO-GO was, until this file existed, hand arithmetic
performed by the same two adults whose scores are the input and whose GO it
gates.  That is the one place in the chain where a motivated reader and the
instrument are the same person.  This script removes the arithmetic from the
kitchen table.

    storytime-spike2-run.md: "Gate 4 is enforced here, in scoring -- the
    packager only guarantees the two labelled impostor clips are in the set."

WHAT IT DOES

  1. Ingests the filled listening sheets (plain text, one file per listener)
     plus KEY-<seed>-<roster>.json and the SEALED manifest.json, and un-blinds
     by token.
  2. Verifies the input FOUR ways before a single mean is taken:
       a. the manifest's own run seal, INDEPENDENTLY RECOMPUTED here with the
          driver's seal definition.  As of seal-v2 that digest covers the
          decision-bearing top-level fields (mode, impostor_tier, gate4_valid,
          go_capable, parent_voices, engines, seed) as well as the per-clip
          attributions, and a manifest sealed by any other version is refused
          BY NAME rather than compared;
       b. KEY <-> manifest: per-label sha256 equality, exact set equality, and
          the manifest seal + re-derived impostor tier the PACKAGER recorded --
          so a KEY packaged from a different run of the same roster aborts;
       c. KEY <-> sheets (every scored token exists, every clip scored by every
          listener, warm-up never scored);
       d. token -> bytes, by re-hashing the listening dir the panel played from.
     Any mismatch is an ABORT naming the row.  Never a VOID: a VOID is a
     statement about a panel, and unverifiable input describes no panel.
  3. Computes the four validity gates with their real numbers, applying the
     owner-exclusion rule from protocol section 7.
  4. Derives Gate 4's availability FROM impostor_tier (at Tier C it is
     UNAVAILABLE), and honours go_capable=false as an absolute bar on GO.  A
     GO-shaped result that cannot be banked is a VOID naming why.
  5. Computes the GO bar per (voice, engine) cell and reports the children's
     forced choice BESIDE the verdict -- never as a GO conjunct.
  6. Prints ONE verdict -- VOID / GO / RETRY / NO-GO -- with every intermediate
     number shown, so the verdict exists before anyone argues about it.  A GO
     is printed in the form protocol section 10 pre-registered:
     "GO (voice) -- CONDITIONAL on Gate CR", naming the co-residency
     feasibility gate this panel does not measure.
  7. Writes a machine-readable results JSON beside the human report, carrying
     the conditionality, the impostor tier MARGIN and the per-clip render
     attempt counts -- the provenance that says how far a verdict cleared and
     how many draws it took to get there.
  8. Calibrates itself: --self-test runs frozen score fixtures whose verdicts
     are known (GO, NO-GO, VOID by each of the four gates, RETRY, and two
     Tier-C panels) plus malformed-input fixtures that must ABORT, and fails
     loudly if any fixture stops producing its expected verdict.

EXIT CODES -- the verdict IS the exit code, so no script can mistake a VOID
panel for a passing one:

    0   GO
    2   ABORT   (input refused; NO verdict exists)
    3   NO-GO
    4   RETRY
    5   VOID
    1   unexpected internal error

--self-test uses 0 for "every fixture produced its expected verdict" and 2 for
any drift.

SHEET FORMAT (documented here; --emit-templates writes it for you)

The sheets are filled at a kitchen table.  The format is therefore line
oriented plain text with '|' columns, mirroring the printed sheet, and it is
validated STRICTLY: a blank cell, a "y / n" left unticked, a missing row, a
duplicated row or a scored warm-up is an ABORT naming the file and line.  There
is no silent skip and no implicit zero -- a zero would be a score nobody wrote.

    # comments and blank lines are ignored
    listener: parent-A
    role: adult
    blind: yes
    owns: mom
    date: 2026-09-01
    device: kiosk iPad speaker, volume 7
    # token | identity | quality | own | replayed | note
    q7fk | 4 | 4 | n | n | warm, tiny click at the end
    dmr2 | 2 | 4 | n | y |

    listener: child-A
    role: child
    blind: yes
    owns: none
    # token | answer | sure
    q7fk | mommy | y

  * Header lines are "key: value" and must all come BEFORE the first row.
  * role is adult or child; blind is yes or no (no => observer, parsed and
    roster-checked but excluded from every mean, protocol section 6).
  * owns is a comma-separated list of the voice ids this listener OWNS as they
    appear in the manifest (mom, dad), or the word none.  It drives the
    owner-exclusion rule and is REQUIRED -- there is no default, because a
    defaulted owner map silently re-admits the owner's own under-rating.
  * identity / quality are integers 1-5.  own / replayed are y or n.
  * child answers: mommy, daddy, robot, somebody-else (aliases accepted);
    sure is y or n.
  * Rows may carry 5 or 6 fields (note optional); child rows 3 or 4.  Any other
    field count is an ABORT -- a dropped '|' shifts every column after it.

Usage (PowerShell; run the PROJECT venv interpreter directly).  One command per
line: never paste a preview and a real run as one block.

    .venv\Scripts\python.exe scripts\storytime_spike2_score.py --self-test

    .venv\Scripts\python.exe scripts\storytime_spike2_score.py
        --key KEY.json --emit-templates data\storytime\spike2\audition\scores

    .venv\Scripts\python.exe scripts\storytime_spike2_score.py
        --key KEY.json --sheets data\storytime\spike2\audition\scores

Stdlib only.  The ONE exception is the run-seal definition, which is IMPORTED
from scripts/storytime_spike2.py rather than re-derived here: two independent
implementations of a hash over an attribution line drift on something as small
as how a null gender is spelled (code-quality.md, "one source of truth for
data-shape constants").  That import pulls numpy in with it, so the scorer runs
under the project venv like the driver does.  If the import fails the scorer
ABORTS -- it never falls back to a local copy of the seal, because a local copy
that disagreed would report a broken seal as intact.

ASCII-only.  Windows-safe paths.
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import shutil
import sys
import tempfile
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

# ---------------------------------------------------------------------------
# Canonical validity gates and the GO bar.  ONE definition each.
# ---------------------------------------------------------------------------
# Gate 1  quality(KOKORO) - quality(LOFI) >= 1.5      the panel can hear bad audio
# Gate 2  identity(HUMAN) - identity(KOKORO) >= 2.0   the two axes are separate
# Gate 3  quality(HUMAN) > quality(LOFI)              the session is not broken
# Gate 4  mean identity(IMPOSTOR) <= 2.5              false-accept control
#         -- VALID ONLY at impostor_tier A or B.
GATE1_MIN_DELTA = 1.5
GATE2_MIN_DELTA = 2.0
GATE4_MAX_IDENTITY = 2.5

# GO bar (protocol section 9 D, canonical wording of round 3).
GO_MIN_IDENTITY = 4.0
GO_MIN_IMPOSTOR_MARGIN = 1.5
GO_MIN_QUALITY = 3.5
GO_MIN_CLIP_QUALITY = 3.0
GO_MAX_BELOW_KOKORO_QUALITY = 1.0
GO_MIN_CLIPS_PER_CELL = 2

# Protocol section 7: below 2 blind adults the identity axis has no non-owner
# scorer for at least one voice and the axis is void.
MIN_BLIND_ADULTS = 2
MIN_CHILDREN = 2

# Protocol section 7: 4 trials per (voice, engine) cell, honest bar 4/4 against
# p_chance = 0.5.  REPORTED beside the verdict, never a GO conjunct.
KID_CELL_TRIALS = 4

# Protocol section 10.  Pre-registered BEFORE the panel runs: a voice GO is
# conditional on a feasibility gate this panel does not measure, and the
# protocol fixes the verdict wording -- "GO (voice) - CONDITIONAL on Gate CR".
# The panel measures FIDELITY on an idle box; Gate CR measures whether the same
# engine survives co-residency with SD 1.5 image-gen and the passive Whisper
# loop on a 15.5 GB / 8 GB-VRAM machine.  A bare "GO" silently drops half the
# pre-registration, which is how a clean bake-off becomes a surprise at first
# soak, so the conditionality is carried in the printed verdict AND in the
# results JSON rather than living in a document nobody re-reads.
CONDITIONAL_GATES = (
    {
        "id": "CR",
        "name": "co-residency feasibility",
        "owner": "protocol section 10 -- measured separately, NOT by this panel",
        "measured_by_this_panel": False,
        "criteria": (
            "CR-1 memory: >= 2.0 GB free system RAM at peak, no swap thrash, "
            "no OOM kill, for a whole >= 8-page book build",
            "CR-2 throughput: book audio builds in <= 10 min wall clock and the "
            "last page's RTF is <= 1.3x the first page's",
            "CR-3 no collateral: passive-listening STT latency stays within "
            "1.5x its solo baseline and the image-gen breaker does not open",
            "CR-4 degradation is real: with the clone engine forced to fail the "
            "book still builds with Kokoro and the kiosk plays it",
        ),
        "if_failed": (
            "ship Kokoro. A voice GO plus a failed Gate CR is not a shipping "
            "decision."
        ),
    },
)

# Protocol section 3 "must score" column.  DIAGNOSTIC ONLY -- see
# PROTOCOL_DIVERGENCES.
HUMAN_CEILING_IDENTITY = 4.5
HUMAN_CEILING_QUALITY = 4.5

SCORE_MIN = 1
SCORE_MAX = 5

ENGINE_KOKORO = "kokoro"
ENGINE_LOFI = "lofi"
ENGINE_HUMAN = "human"
ANCHOR_ENGINES = (ENGINE_HUMAN, ENGINE_KOKORO, ENGINE_LOFI)

EXIT_GO = 0
EXIT_INTERNAL = 1
EXIT_ABORT = 2
EXIT_NO_GO = 3
EXIT_RETRY = 4
EXIT_VOID = 5

VERDICT_GO = "GO"
VERDICT_NO_GO = "NO-GO"
VERDICT_RETRY = "RETRY"
VERDICT_VOID = "VOID"
VERDICT_EXIT = {
    VERDICT_GO: EXIT_GO,
    VERDICT_NO_GO: EXIT_NO_GO,
    VERDICT_RETRY: EXIT_RETRY,
    VERDICT_VOID: EXIT_VOID,
}

KEY_SCHEMA = "storytime-spike2-blind-key/2"
RESULTS_SCHEMA = "storytime-spike2-score/1"

WARMUP_LABEL = "warmup"

ROLE_ADULT = "adult"
ROLE_CHILD = "child"

ANSWER_MOMMY = "mommy"
ANSWER_DADDY = "daddy"
ANSWER_ROBOT = "robot"
ANSWER_OTHER = "somebody-else"
KID_ANSWERS = (ANSWER_MOMMY, ANSWER_DADDY, ANSWER_ROBOT, ANSWER_OTHER)
KID_PARENT_ANSWERS = (ANSWER_MOMMY, ANSWER_DADDY)
ANSWER_ALIASES = {
    "mommy": ANSWER_MOMMY, "mom": ANSWER_MOMMY, "mama": ANSWER_MOMMY,
    "mummy": ANSWER_MOMMY, "mum": ANSWER_MOMMY,
    "daddy": ANSWER_DADDY, "dad": ANSWER_DADDY, "papa": ANSWER_DADDY,
    "robot": ANSWER_ROBOT, "the robot": ANSWER_ROBOT, "therobot": ANSWER_ROBOT,
    "somebody-else": ANSWER_OTHER, "somebody else": ANSWER_OTHER,
    "somebodyelse": ANSWER_OTHER, "someone else": ANSWER_OTHER,
    "other": ANSWER_OTHER, "somebody": ANSWER_OTHER, "else": ANSWER_OTHER,
}

YES_TOKENS = ("y", "yes")
NO_TOKENS = ("n", "no")

# Protocol section 8: free text is load-bearing.  These keywords are scanned in
# the note column and REPORTED as candidate disqualifying artifacts.  They are
# advisory only and never auto-disqualify a cell: free text is fuzzy, and a
# scorer that silently disqualified a clip on a substring would be inventing
# evidence.  To actually disqualify a clip, pass --artifact <token>.
ARTIFACT_KEYWORDS = (
    "wrong word", "invented", "made up", "repeated", "dropped",
    "missing sentence", "voice chang", "different voice",
    "breath", "room noise", "laugh", "click", "pop", "cut off", "cut-off",
    "truncat", "stutter", "glitch", "buzz",
)

# Divergences between the round-3 CANONICAL gate set (implemented here) and
# documentation/operator/storytime-spike2-audition-protocol.md as it reads
# today.  Printed in every report so nobody has to diff two documents.
PROTOCOL_DIVERGENCES = (
    "protocol s9 D lists the children's forced choice ('kid forced choice 4/4 "
    "... and not INCONCLUSIVE') as a GO conjunct; the canonical round-3 rule "
    "says it is REPORTED beside the verdict and is NEVER a GO conjunct. This "
    "scorer implements the canonical rule: kid results appear in their own "
    "section and cannot change the verdict in either direction.",
    "protocol s9 E makes an INCONCLUSIVE kid cell a RETRY trigger. Following "
    "the canonical rule above, it is not one here -- it is reported.",
    "protocol s9 F makes 'HUMAN identity < 4.5' a VOID condition; the canonical "
    "gate list is gates 1-4 only. The HUMAN ceiling is computed and printed as "
    "a DIAGNOSTIC and does not change the verdict. If the protocol owner keeps "
    "it as a VOID condition it must be added to the canonical gate list, not "
    "left in prose only.",
    "protocol s7 defines owner-exclusion for a voice's OWNER but is SILENT on "
    "whether the impostor mean should be restricted to the same non-owner "
    "listener set. Nobody owns a stranger's voice, so both readings are "
    "defensible. This scorer computes BOTH and uses the CONSERVATIVE one (the "
    "higher impostor mean -- harder for Gate 4, smaller GO margin) rather than "
    "inventing a rule, and prints both numbers.",
)


class ScoreError(Exception):
    """Refused input. Never recovered from -- always ABORT, exit 2."""


# ---------------------------------------------------------------------------
# The run seal: imported, never re-derived (code-quality.md one-owner rule)
# ---------------------------------------------------------------------------

DRIVER_PATH = Path(__file__).resolve().parent / "storytime_spike2.py"
_DRIVER_MODULE = None


def driver_module():
    """Import scripts/storytime_spike2.py for compute_seal / tier constants.

    A local re-implementation of the seal is deliberately absent: a second copy
    that disagreed with the driver's would report a BROKEN seal as intact,
    which is the exact failure this whole chain exists to prevent.
    """
    global _DRIVER_MODULE
    if _DRIVER_MODULE is not None:
        return _DRIVER_MODULE
    if not DRIVER_PATH.is_file():
        raise ScoreError(
            "cannot find the render driver at %s.\n"
            "  The run seal is defined THERE and is imported, never re-derived: "
            "a second copy of the seal that drifted would certify a tampered "
            "manifest as intact. Restore the file and re-run." % DRIVER_PATH
        )
    spec = importlib.util.spec_from_file_location("storytime_spike2", DRIVER_PATH)
    if spec is None or spec.loader is None:
        raise ScoreError("cannot load a module spec for %s" % DRIVER_PATH)
    module = importlib.util.module_from_spec(spec)
    sys.modules["storytime_spike2"] = module
    try:
        spec.loader.exec_module(module)
    except Exception as exc:  # noqa: BLE001 -- report the real reason
        raise ScoreError(
            "importing the run-seal definition from %s failed: %s: %s\n"
            "  The driver imports numpy, so run this scorer with the PROJECT "
            "venv interpreter:\n"
            "    .venv\\Scripts\\python.exe scripts\\storytime_spike2_score.py ...\n"
            "  The scorer will NOT fall back to a local copy of the seal."
            % (DRIVER_PATH, type(exc).__name__, exc)
        ) from exc
    for needed in (
        "compute_seal", "seal_line", "seal_body",
        "SEAL_VERSION", "SEAL_FIELDS", "SEAL_TOPLEVEL_FIELDS",
        "TIER_A", "TIER_B", "TIER_C", "VOICES",
    ):
        if not hasattr(module, needed):
            raise ScoreError(
                "%s does not define %r -- the scorer and the driver have drifted.\n"
                "  The scorer recomputes the run seal with the DRIVER's own "
                "definition (seal version, per-clip attribution fields AND the "
                "decision-bearing top-level fields). If that definition moved, "
                "the scorer must be updated deliberately, never allowed to "
                "verify with a stale one." % (DRIVER_PATH, needed)
            )
    _DRIVER_MODULE = module
    return module


# ---------------------------------------------------------------------------
# Sheet parsing -- strict, and every refusal names the file and the line
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class AdultRow:
    token: str
    identity: int
    quality: int
    own_voice: bool
    replayed: bool
    note: str
    line: int


@dataclass(frozen=True)
class ChildRow:
    token: str
    answer: str
    sure: bool
    note: str
    line: int


@dataclass
class Sheet:
    listener: str
    role: str
    blind: bool
    owns: Tuple[str, ...]
    path: Path
    headers: Dict[str, str] = field(default_factory=dict)
    adult_rows: Tuple[AdultRow, ...] = ()
    child_rows: Tuple[ChildRow, ...] = ()

    @property
    def tokens(self) -> List[str]:
        if self.role == ROLE_ADULT:
            return [r.token for r in self.adult_rows]
        return [r.token for r in self.child_rows]


HEADER_REQUIRED = ("listener", "role", "blind", "owns")
HEADER_OPTIONAL = ("date", "device", "volume", "note", "notes", "observer_reason")
HEADER_ALLOWED = HEADER_REQUIRED + HEADER_OPTIONAL

BLANK_MARKERS = ("", "_", "__", "___", "-", "?", "n/a", "na", "tbd", "x")


def _where(path: Path, line_no: int) -> str:
    return "%s line %d" % (path.name, line_no)


def _parse_score(raw: str, path: Path, line_no: int, token: str, axis: str) -> int:
    text = raw.strip()
    if text.lower() in BLANK_MARKERS:
        raise ScoreError(
            "%s: token %s has no %s score (found %r).\n"
            "  A partially filled sheet is refused, never skipped and never read "
            "as a zero: a zero is a score nobody wrote, and a skipped row "
            "silently shrinks the mean that decides the verdict.\n"
            "  Write the integer the listener actually put on the paper, or "
            "re-run the session for that clip."
            % (_where(path, line_no), token, axis, raw.strip())
        )
    try:
        value = int(text)
    except ValueError:
        raise ScoreError(
            "%s: token %s has a non-integer %s score %r. The scales are integers "
            "%d-%d; there is no half point and no free text in this column."
            % (_where(path, line_no), token, axis, raw.strip(), SCORE_MIN, SCORE_MAX)
        ) from None
    if not (SCORE_MIN <= value <= SCORE_MAX):
        raise ScoreError(
            "%s: token %s has %s score %d, outside the %d-%d scale."
            % (_where(path, line_no), token, axis, value, SCORE_MIN, SCORE_MAX)
        )
    return value


def _parse_tick(raw: str, path: Path, line_no: int, token: str, column: str) -> bool:
    text = raw.strip().lower()
    if text in YES_TOKENS:
        return True
    if text in NO_TOKENS:
        return False
    if "/" in text or text in BLANK_MARKERS:
        raise ScoreError(
            "%s: token %s has the %s column left unticked (found %r).\n"
            "  That is the printed choice, not an answer. Every tick is "
            "load-bearing: own-voice decides whether the cell is advisory, and "
            "replayed is the protocol one-replay budget."
            % (_where(path, line_no), token, column, raw.strip())
        )
    raise ScoreError(
        "%s: token %s has %s=%r; write y or n."
        % (_where(path, line_no), token, column, raw.strip())
    )


def _parse_answer(raw: str, path: Path, line_no: int, token: str) -> str:
    text = " ".join(raw.strip().lower().split())
    if text in BLANK_MARKERS:
        raise ScoreError(
            "%s: token %s has no child answer. One answer per clip; an unasked "
            "clip is a missing trial, not a wrong one -- re-run that trial or "
            "record the child as voided."
            % (_where(path, line_no), token)
        )
    if text in ANSWER_ALIASES:
        return ANSWER_ALIASES[text]
    raise ScoreError(
        "%s: token %s has child answer %r; the forced choice is exactly one of "
        "%s (aliases: %s). A free-text answer is not a forced choice."
        % (
            _where(path, line_no),
            token,
            raw.strip(),
            ", ".join(KID_ANSWERS),
            ", ".join(sorted(ANSWER_ALIASES)),
        )
    )


def parse_sheet(path: Path) -> Sheet:
    """One filled listening sheet. Every malformation is an ABORT naming a line."""
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as exc:
        raise ScoreError("cannot read sheet %s: %s" % (path, exc)) from exc

    headers: Dict[str, str] = {}
    rows: List[Tuple[int, List[str]]] = []
    seen_row = False
    for line_no, raw in enumerate(text.splitlines(), start=1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if "|" in line:
            seen_row = True
            fields = [f.strip() for f in line.split("|")]
            rows.append((line_no, fields))
            continue
        if ":" in line:
            key, _, value = line.partition(":")
            key = key.strip().lower()
            if seen_row:
                raise ScoreError(
                    "%s: header %r appears AFTER the score rows. Every header "
                    "must precede the first row, so the listener a row belongs "
                    "to is never ambiguous."
                    % (_where(path, line_no), key)
                )
            if key not in HEADER_ALLOWED:
                raise ScoreError(
                    "%s: unknown header %r. Allowed: %s. An unrecognised header "
                    "is refused rather than ignored -- a misspelt owns header, "
                    "silently ignored, would re-admit an owner into their own "
                    "identity mean."
                    % (_where(path, line_no), key, ", ".join(HEADER_ALLOWED))
                )
            if key in headers:
                raise ScoreError(
                    "%s: header %r given twice (%r then %r)."
                    % (_where(path, line_no), key, headers[key], value.strip())
                )
            headers[key] = value.strip()
            continue
        raise ScoreError(
            "%s: cannot parse %r. A line is either a key: value header or a "
            "pipe-separated score row; anything else is a transcription slip "
            "and is refused rather than guessed at."
            % (_where(path, line_no), line)
        )

    missing = [h for h in HEADER_REQUIRED if h not in headers]
    if missing:
        raise ScoreError(
            "%s: missing required header(s): %s.\n"
            "  owns has NO default on purpose: a defaulted owner map silently "
            "re-admits an owner own under-rating into the identity mean that "
            "decides the verdict. Write owns: none for a listener who owns no "
            "voice in the set."
            % (path.name, ", ".join(missing))
        )

    listener = headers["listener"].strip()
    if not listener:
        raise ScoreError("%s: listener header is empty." % path.name)
    role = headers["role"].strip().lower()
    if role not in (ROLE_ADULT, ROLE_CHILD):
        raise ScoreError(
            "%s: role=%r; must be %r or %r. The two roles fill different sheets "
            "(adults score two 1-5 axes, children answer one forced choice)."
            % (path.name, headers["role"], ROLE_ADULT, ROLE_CHILD)
        )
    blind_raw = headers["blind"].strip().lower()
    if blind_raw in YES_TOKENS:
        blind = True
    elif blind_raw in NO_TOKENS:
        blind = False
    else:
        raise ScoreError(
            "%s: blind=%r; must be yes or no. A no means observer-only and the "
            "sheet is excluded from every mean (protocol section 6)."
            % (path.name, headers["blind"])
        )
    owns_raw = headers["owns"].strip()
    if owns_raw.lower() in ("none", "-", "nobody"):
        owns: Tuple[str, ...] = ()
    else:
        owns = tuple(v.strip() for v in owns_raw.split(",") if v.strip())
        if not owns:
            raise ScoreError(
                "%s: owns=%r parses to nothing. Write voice ids (e.g. mom) or "
                "the word none." % (path.name, headers["owns"])
            )

    if not rows:
        raise ScoreError(
            "%s: the sheet has headers but not a single score row. An empty "
            "sheet is refused; it is indistinguishable from a listener who "
            "never listened." % path.name
        )

    adult_rows: List[AdultRow] = []
    child_rows: List[ChildRow] = []
    for line_no, fields in rows:
        token = fields[0].strip()
        if not token:
            raise ScoreError(
                "%s: row has an empty token column." % _where(path, line_no)
            )
        if role == ROLE_ADULT:
            if len(fields) not in (5, 6):
                raise ScoreError(
                    "%s: adult row for token %s has %d pipe-separated field(s); "
                    "expected 5 or 6 "
                    "(token | identity | quality | own | replayed [| note]).\n"
                    "  A dropped pipe shifts every column after it, so the field "
                    "count is checked rather than repaired."
                    % (_where(path, line_no), token, len(fields))
                )
            adult_rows.append(
                AdultRow(
                    token=token,
                    identity=_parse_score(fields[1], path, line_no, token, "identity"),
                    quality=_parse_score(fields[2], path, line_no, token, "quality"),
                    own_voice=_parse_tick(fields[3], path, line_no, token, "own voice"),
                    replayed=_parse_tick(fields[4], path, line_no, token, "replayed"),
                    note=(fields[5] if len(fields) == 6 else "").strip(),
                    line=line_no,
                )
            )
        else:
            if len(fields) not in (3, 4):
                raise ScoreError(
                    "%s: child row for token %s has %d pipe-separated field(s); "
                    "expected 3 or 4 (token | answer | sure [| note])."
                    % (_where(path, line_no), token, len(fields))
                )
            child_rows.append(
                ChildRow(
                    token=token,
                    answer=_parse_answer(fields[1], path, line_no, token),
                    sure=_parse_tick(fields[2], path, line_no, token, "sure"),
                    note=(fields[3] if len(fields) == 4 else "").strip(),
                    line=line_no,
                )
            )

    return Sheet(
        listener=listener,
        role=role,
        blind=blind,
        owns=owns,
        path=path,
        headers=headers,
        adult_rows=tuple(adult_rows),
        child_rows=tuple(child_rows),
    )


def load_sheets(sheets_dir: Path) -> List[Sheet]:
    """Every SCORES-* file in the directory, parsed strictly."""
    if not sheets_dir.is_dir():
        raise ScoreError("sheets dir does not exist: %s" % sheets_dir)
    paths = sorted(
        p
        for p in sheets_dir.iterdir()
        if p.is_file() and p.name.upper().startswith("SCORES-")
    )
    if not paths:
        blanks = sorted(
            p.name for p in sheets_dir.iterdir() if p.name.upper().startswith("SHEET-")
        )
        hint = ""
        if blanks:
            hint = (
                "\n  The dir holds the packager BLANK sheets (%s). Those are the "
                "paper templates; transcribe them into SCORES-<listener>.txt "
                "files, or run --emit-templates to get pre-tokenised ones."
                % ", ".join(blanks)
            )
        raise ScoreError(
            "no SCORES-* files in %s. The scorer reads one file per listener, "
            "named SCORES-<listener>.txt.%s" % (sheets_dir, hint)
        )
    sheets = [parse_sheet(p) for p in paths]
    seen: Dict[str, Path] = {}
    for sheet in sheets:
        if sheet.listener in seen:
            raise ScoreError(
                "two sheets both claim listener %r: %s and %s. One sheet per "
                "listener; a duplicate would double that listener weight in "
                "every mean."
                % (sheet.listener, seen[sheet.listener].name, sheet.path.name)
            )
        seen[sheet.listener] = sheet.path
    return sheets


# ---------------------------------------------------------------------------
# KEY + sealed manifest -- the chain sheets -> key -> manifest -> bytes
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class Clip:
    token: str
    source_file: str
    engine: str
    voice: str
    page: str
    anchor_role: str
    gender: Optional[str]
    sha256: str
    wer: Optional[float]
    wer_gated: bool
    wer_checks: Dict[str, bool]
    standin: bool
    # C5: how many render draws this cell spent before one passed the text
    # gate. A cell that needed three attempts is not the same evidence as one
    # that passed first try, and until round 4 the number existed only in the
    # driver's stdout -- never at the point of decision. NOT a sealed field
    # (see SEAL_FIELDS), so it is reported as provenance, never acted on.
    attempts: Optional[int]


def _opt_int(value) -> Optional[int]:
    """An int, or None when the field is absent/unusable -- never a guessed 1."""
    if isinstance(value, bool) or value is None:
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _load_json(path: Path, what: str) -> dict:
    if not path.is_file():
        raise ScoreError("%s not found: %s" % (what, path))
    try:
        doc = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise ScoreError("%s is unreadable (%s): %s" % (what, path, exc)) from exc
    if not isinstance(doc, dict):
        raise ScoreError("%s is not a JSON object: %s" % (what, path))
    return doc


def load_key(key_path: Path) -> dict:
    doc = _load_json(key_path, "KEY")
    schema = str(doc.get("schema") or "")
    if schema != KEY_SCHEMA:
        raise ScoreError(
            "KEY %s declares schema %r; this scorer reads %r. A key written by a "
            "different packager version may label its clips differently, and "
            "un-blinding with the wrong reader is how a garbage anchor becomes a "
            "candidate. Re-package, or update the scorer deliberately."
            % (key_path.name, schema or "<missing>", KEY_SCHEMA)
        )
    for required in ("labels", "listeners", "orders", "seed", "roster_sha8"):
        if required not in doc:
            raise ScoreError(
                "KEY %s is missing %r." % (key_path.name, required)
            )
    if not isinstance(doc["labels"], dict) or not doc["labels"]:
        raise ScoreError("KEY %s lists no labels." % key_path.name)
    listeners = doc["listeners"]
    if not isinstance(listeners, list) or not listeners:
        raise ScoreError("KEY %s lists no listeners." % key_path.name)
    return doc


def resolve_manifest_path(key_doc: dict, key_path: Path, override) -> Path:
    if override:
        return Path(override).resolve()
    render_dir = key_doc.get("render_dir")
    if not render_dir:
        raise ScoreError(
            "KEY %s records no render_dir, so the sealed manifest cannot be "
            "located. Pass --manifest explicitly. The scorer will not proceed "
            "without it: gender and impostor_tier live ONLY in the manifest, and "
            "guessing a tier is exactly the fabrication this instrument forbids."
            % key_path.name
        )
    return (Path(render_dir) / "manifest.json").resolve()


def load_manifest(manifest_path: Path) -> dict:
    """Refuse anything the scorer is not entitled to believe.

    C1 (round-4 blocker). This used to verify a seal-v1 digest, which covered
    the PER-CLIP attribution lines and nothing else. Every field a verdict
    actually rests on -- impostor_tier, gate4_valid, go_capable, parent_voices,
    mode -- sat OUTSIDE that digest, so a text editor turned a VOID panel into
    an exit-0 GO three ways, with the seal still "verifying":

        impostor_tier "C" -> "B"   (+ gate4_valid false -> true)  => GO, exit 0
        parent_voices ["mom","dad"] -> ["mom"]                    => GO, exit 0
        go_capable true, honoured by nobody                       => GO, exit 0

    The driver's seal is now v2: the same clip lines PLUS a canonical
    serialization of mode / impostor_tier / gate4_valid / go_capable /
    parent_voices / engines / seed. This function recomputes THAT seal with the
    driver's own definition (imported, never re-derived) and refuses a manifest
    sealed by any other version BY NAME -- a v1 digest must never be compared
    against a v2 one, because a "match" would certify nothing about the fields
    that decide the verdict.

    Everything here is an ABORT (exit 2, no verdict), never a VOID: a VOID is a
    statement about a panel, and a manifest the scorer cannot verify does not
    describe a panel it can make statements about.
    """
    doc = _load_json(manifest_path, "manifest.json")
    rows = doc.get("clips")
    if not isinstance(rows, list) or not rows:
        raise ScoreError("manifest %s lists no clips." % manifest_path)
    drv = driver_module()

    # --- the seal, version first -------------------------------------------
    recorded_version = str(doc.get("seal_version") or "")
    if recorded_version != drv.SEAL_VERSION:
        raise ScoreError(
            "manifest %s SEAL VERSION MISMATCH: it is sealed %r, this scorer "
            "verifies %r.\n"
            "  The two versions hash DIFFERENT input sets, so their digests are "
            "not comparable -- and %s did not cover the decision-bearing "
            "top-level fields (%s) at all, which means a matching v1 digest "
            "would certify nothing about impostor_tier, gate4_valid, "
            "go_capable or parent_voices. Those are the fields that decide "
            "whether GO is even reachable.\n"
            "  The seal hash was NOT compared. Re-render this set with the "
            "current driver; do NOT hand-repair the manifest."
            % (
                manifest_path,
                recorded_version or "<absent>",
                drv.SEAL_VERSION,
                recorded_version or "an unversioned seal",
                ", ".join(drv.SEAL_TOPLEVEL_FIELDS),
            )
        )
    recorded = str(doc.get("seal") or "")
    if not recorded:
        raise ScoreError(
            "manifest %s carries NO run seal. Without it every attribution in "
            "it -- which clip is the impostor, which is the garbage anchor -- "
            "and every decision-bearing top-level field (%s) is unbound and "
            "hand-editable. Re-run the driver so it seals the run."
            % (manifest_path, ", ".join(drv.SEAL_TOPLEVEL_FIELDS))
        )
    actual = drv.compute_seal(rows, doc)
    if recorded != actual:
        raise ScoreError(
            "manifest %s SEAL BROKEN: it records %s..., its sealed content "
            "hashes to %s....\n"
            "  Something under the %s seal changed since the run wrote it -- "
            "either a per-clip attribution (%s) or one of the decision-bearing "
            "top-level fields (%s).\n"
            "  Scoring from it would produce a confident verdict about audio "
            "the labels no longer describe, or under a tier/roster nobody "
            "measured. Re-run the driver, or run its --verify-manifest to see "
            "which row or field moved."
            % (
                manifest_path, recorded[:16], actual[:16], drv.SEAL_VERSION,
                "/".join(drv.SEAL_FIELDS), ", ".join(drv.SEAL_TOPLEVEL_FIELDS),
            )
        )

    # --- the sealed fields must still be well formed ------------------------
    # A sealed nonsense value is still nonsense: the seal proves nobody edited
    # the manifest after the run, not that the run wrote something scorable.
    mode = doc.get("mode")
    if not isinstance(mode, str) or not mode.strip():
        raise ScoreError(
            "manifest %s records mode=%r. The mode is what separates an "
            "AUDITION from SELF-TEST material, it is inside the seal, and it is "
            "never assumed." % (manifest_path, mode)
        )
    tier = str(doc.get("impostor_tier") or "")
    if tier not in (drv.TIER_A, drv.TIER_B, drv.TIER_C):
        raise ScoreError(
            "manifest %s records impostor_tier=%r; expected one of %s/%s/%s. The "
            "tier decides whether Gate 4 exists at all and is never assumed."
            % (manifest_path, doc.get("impostor_tier"), drv.TIER_A, drv.TIER_B, drv.TIER_C)
        )
    if not isinstance(doc.get("gate4_valid"), bool):
        raise ScoreError(
            "manifest %s records gate4_valid=%r, which is not a boolean. An "
            "absent or fuzzy gate-4 validity is not a passing one."
            % (manifest_path, doc.get("gate4_valid"))
        )
    gate4_valid = bool(doc.get("gate4_valid"))
    # Gate 4's availability is DERIVED from the tier downstream (score_panel);
    # gate4_valid is only ever a self-consistency cross-check, so that a
    # manifest which disagrees with itself is refused rather than half-read.
    if (tier == drv.TIER_C) and gate4_valid:
        raise ScoreError(
            "manifest %s claims gate4_valid=true at impostor Tier C. Gate 4 is "
            "INVALID at Tier C by definition -- the impostor is cloned from an "
            "unmatched clean reference and is rejectable on channel hiss alone, "
            "carrying zero identity information. This manifest disagrees with "
            "itself; do not score from it." % manifest_path
        )
    if (tier in (drv.TIER_A, drv.TIER_B)) and not gate4_valid:
        raise ScoreError(
            "manifest %s records impostor Tier %s but gate4_valid=false. The two "
            "fields disagree; do not score from it." % (manifest_path, tier)
        )

    if not isinstance(doc.get("go_capable"), bool):
        raise ScoreError(
            "manifest %s records go_capable=%r, which is not a boolean.\n"
            "  go_capable is the run's own statement about whether this set can "
            "license a GO at all. An absent field must never be read as true: "
            "that is precisely how a self-test set, or a set the driver already "
            "declared un-bankable, would be scored as an audition."
            % (manifest_path, doc.get("go_capable"))
        )
    if bool(doc.get("go_capable")) and tier == drv.TIER_C:
        raise ScoreError(
            "manifest %s declares go_capable=true at impostor Tier C. Gate 4 is "
            "unavailable at Tier C, so no GO is reachable and the manifest "
            "contradicts itself. Do not score from it." % manifest_path
        )

    # --- the roster the verdict will be stated over -------------------------
    # Round-3 finding 2: a half-family panel returned "cleared the full GO bar
    # for every parent voice (mom)" -- a family-wide decision measured on half
    # the family. parent_voices is now sealed, so trimming it breaks the seal;
    # this ALSO refuses a manifest that legitimately sealed a short roster,
    # because the protocol's declared voice set is the driver's VOICES, not
    # whatever a run happened to render.
    parent_voices = doc.get("parent_voices")
    if not isinstance(parent_voices, list) or not parent_voices:
        raise ScoreError(
            "manifest %s records parent_voices=%r. The GO bar is stated PER "
            "PARENT VOICE, so the scorer refuses to infer the roster from "
            "whichever candidate clips happen to exist -- inferring it is how a "
            "set missing one parent reports a family-wide GO."
            % (manifest_path, parent_voices)
        )
    declared = [str(v) for v in parent_voices]
    missing_voices = [v for v in drv.VOICES if v not in declared]
    if missing_voices:
        raise ScoreError(
            "manifest %s declares parent_voices=%s but the protocol's parent "
            "voice set is %s -- missing: %s.\n"
            "  A GO is a statement about this family's voices. Averaging over "
            "the parent who IS present and reporting it as 'every parent voice' "
            "is a family-wide decision measured on half the family. Render the "
            "missing voice and re-run; do not score this set."
            % (
                manifest_path, ", ".join(declared), ", ".join(drv.VOICES),
                ", ".join(missing_voices),
            )
        )
    return doc


def verify_key_binds_manifest(key_doc: dict, key_path: Path, manifest_doc: dict,
                              manifest_path: Path) -> None:
    """C1: the KEY must be the key TO THIS MANIFEST, not to a different one.

    ``build_clips`` already proves the KEY's label set and the manifest's clip
    set are the same clips with the same bytes. What it cannot see is a KEY
    packaged from a DIFFERENT manifest that happens to describe the same files
    -- e.g. an earlier run of the same roster whose tier came out B. The
    packager records the manifest seal it verified, plus the tier it RE-DERIVED
    from the audio itself; both are compared here. Absence is refused, not
    excused: a KEY that records no manifest seal is a KEY bound to no manifest.
    """
    recorded_seal = str(manifest_doc.get("seal") or "")
    key_seal = key_doc.get("manifest_seal")
    if not isinstance(key_seal, str) or not key_seal.strip():
        raise ScoreError(
            "KEY %s records no manifest_seal, so it is bound to no particular "
            "manifest. The packager writes the seal of the manifest it verified "
            "for exactly this reason: without it, the KEY could be the key to a "
            "different run of the same roster. Re-package this listening set."
            % key_path.name
        )
    if key_seal != recorded_seal:
        raise ScoreError(
            "KEY/MANIFEST MISMATCH: KEY %s was packaged from a manifest sealed "
            "%s..., but %s is sealed %s....\n"
            "  These are different runs. Scoring one run's sheets against "
            "another run's attributions re-attributes every score in the set. "
            "Re-package from the render dir you actually auditioned."
            % (key_path.name, key_seal[:16], manifest_path.name, recorded_seal[:16])
        )
    key_seal_version = str(key_doc.get("manifest_seal_version") or "")
    if key_seal_version != str(manifest_doc.get("seal_version") or ""):
        raise ScoreError(
            "KEY %s records manifest_seal_version %r; the manifest says %r."
            % (key_path.name, key_seal_version, manifest_doc.get("seal_version"))
        )

    key_tier = key_doc.get("impostor_tier")
    if not isinstance(key_tier, str) or not key_tier.strip():
        raise ScoreError(
            "KEY %s records no impostor_tier. The packager RE-DERIVES the tier "
            "from the audio rather than reading the manifest's field, and that "
            "independent derivation is the cross-check the scorer needs. A KEY "
            "without it cannot be scored." % key_path.name
        )
    if str(key_tier) != str(manifest_doc.get("impostor_tier")):
        raise ScoreError(
            "IMPOSTOR TIER DISAGREEMENT: the packager re-derived Tier %s from "
            "the clip bytes, the manifest records Tier %s.\n"
            "  The tier decides whether Gate 4 -- the false-accept control -- "
            "exists at all, so two owners disagreeing about it is not a "
            "rounding difference. Re-run the driver's --verify-manifest on the "
            "render dir and re-package."
            % (key_tier, manifest_doc.get("impostor_tier"))
        )
    key_mode = key_doc.get("manifest_mode")
    if key_mode is not None and str(key_mode) != str(manifest_doc.get("mode")):
        raise ScoreError(
            "KEY %s was packaged from a manifest in mode %r; this manifest "
            "declares mode %r. The mode separates an AUDITION from SELF-TEST "
            "material." % (key_path.name, key_mode, manifest_doc.get("mode"))
        )


def build_clips(key_doc: dict, key_path: Path, manifest_doc: dict, manifest_path: Path):
    """Join KEY labels to sealed manifest rows. Any disagreement is an ABORT."""
    by_file: Dict[str, dict] = {}
    for row in manifest_doc["clips"]:
        if not isinstance(row, dict) or "file" not in row:
            raise ScoreError("manifest %s has a clip row without a file." % manifest_path)
        name = str(row["file"])
        if name in by_file:
            raise ScoreError("manifest %s lists %s twice." % (manifest_path, name))
        by_file[name] = row

    clips: Dict[str, Clip] = {}
    used: set = set()
    for token, entry in sorted(key_doc["labels"].items()):
        if not isinstance(entry, dict):
            raise ScoreError("KEY %s label %s is not an object." % (key_path.name, token))
        source_file = str(entry.get("source_file") or "")
        if source_file not in by_file:
            raise ScoreError(
                "KEY %s maps token %s to %r, which the sealed manifest %s does "
                "not list. The key and the manifest describe different clip sets; "
                "un-blinding across them would attach one clip scores to another "
                "clip provenance."
                % (key_path.name, token, source_file, manifest_path.name)
            )
        row = by_file[source_file]
        key_sha = str(entry.get("sha256") or "")
        man_sha = str(row.get("sha256") or "")
        if not key_sha or not man_sha:
            raise ScoreError(
                "token %s (%s): sha256 missing from %s. Without it the token is "
                "not bound to any bytes and the un-blinding is unverifiable."
                % (token, source_file, "the KEY" if not key_sha else "the manifest")
            )
        if key_sha != man_sha:
            raise ScoreError(
                "token %s (%s): the KEY records sha256 %s... but the sealed "
                "manifest records %s.... The listening set was built from "
                "different bytes than the manifest attributes. Re-package from "
                "the current render dir."
                % (token, source_file, key_sha[:12], man_sha[:12])
            )
        checks = row.get("wer_checks") or {}
        clips[token] = Clip(
            token=token,
            source_file=source_file,
            engine=str(row.get("engine") or entry.get("engine") or ""),
            voice=str(row.get("voice") or entry.get("voice") or ""),
            page=str(row.get("page") or entry.get("page") or ""),
            anchor_role=str(row.get("anchor_role") or entry.get("anchor_role") or ""),
            gender=(None if row.get("gender") is None else str(row.get("gender"))),
            sha256=man_sha,
            wer=(None if row.get("wer") is None else float(row.get("wer"))),
            wer_gated=bool(row.get("wer_gated")),
            wer_checks={
                "repeat_ngram": bool(checks.get("repeat_ngram")),
                "unmatched_span": bool(checks.get("unmatched_span")),
            },
            standin=bool(row.get("selftest_standin")),
            attempts=_opt_int(row.get("attempts")),
        )
        used.add(source_file)

    unlabelled = sorted(set(by_file) - used)
    if unlabelled:
        raise ScoreError(
            "the sealed manifest lists %d clip(s) the KEY never labelled: %s.\n"
            "  A clip in the render set that never reached the listening set "
            "means the panel scored a smaller roster than the manifest describes; "
            "an anchor could be the missing one."
            % (len(unlabelled), ", ".join(unlabelled))
        )
    return clips


# ---------------------------------------------------------------------------
# Token -> BYTES: close the last hole in the chain
# ---------------------------------------------------------------------------
# The KEY/manifest sha256 cross-check proves each token points at a manifest
# row that describes real bytes.  It does NOT prove the token points at the
# clip the panel actually heard: tokens are arbitrary labels, so swapping which
# token maps to which source_file leaves both digests internally consistent and
# silently re-attributes every score in the set.  The one artifact that can
# settle it is the listening dir itself -- <token>.wav is a byte copy of the
# render, so hashing it re-derives the binding the panel listened to.
#
# All-or-nothing on purpose: a listening dir holding SOME of the tokens is
# worse than none at all, because a partially rebuilt folder is exactly what a
# mid-session re-copy leaves behind.


def verify_listening_clips(key_doc: dict, clips: Dict[str, Clip], enabled: bool) -> dict:
    """Re-derive token -> bytes from the listening dir the panel played from."""
    listening_dir = key_doc.get("listening_dir")
    if not enabled:
        return {
            "status": "SKIPPED",
            "listening_dir": listening_dir,
            "note": (
                "--no-verify-clips was passed. The token -> bytes binding was NOT "
                "re-derived, so this report rests on the KEY being an honest "
                "record of which token was which clip."
            ),
        }
    if not listening_dir:
        return {
            "status": "UNVERIFIED",
            "listening_dir": None,
            "note": "the KEY records no listening_dir, so nothing could be hashed.",
        }
    path = Path(listening_dir)
    if not path.is_dir():
        return {
            "status": "UNVERIFIED",
            "listening_dir": str(path),
            "note": (
                "the listening dir is gone (%s). The KEY/manifest digests still "
                "agree, but the token -> bytes binding the panel actually heard "
                "could not be re-derived. Keep the listening dir until the report "
                "is written." % path
            ),
        }
    present = {t: path / ("%s.wav" % t) for t in clips}
    found = {t: p for t, p in present.items() if p.is_file()}
    if not found:
        return {
            "status": "UNVERIFIED",
            "listening_dir": str(path),
            "note": (
                "the listening dir holds none of the %d token clips, so the "
                "token -> bytes binding could not be re-derived." % len(clips)
            ),
        }
    missing = sorted(t for t in present if t not in found)
    if missing:
        raise ScoreError(
            "listening dir %s holds %d of %d token clips; missing: %s.\n"
            "  A PARTIAL listening dir is refused. It is what a mid-session "
            "re-copy leaves behind, and hashing only the survivors would certify "
            "a binding for the clips that happen to remain while the re-copied "
            "ones -- the interesting ones -- go unchecked.\n"
            "  Restore the full dir, or pass --no-verify-clips and accept that "
            "the report rests on the KEY alone."
            % (path, len(found), len(present), ", ".join(missing))
        )
    mismatches = []
    for token in sorted(found):
        digest = hashlib.sha256(found[token].read_bytes()).hexdigest()
        if digest != clips[token].sha256:
            mismatches.append(
                "%s.wav hashes to %s... but the KEY says that token is %s "
                "(sha256 %s...)"
                % (token, digest[:12], clips[token].source_file, clips[token].sha256[:12])
            )
    if mismatches:
        raise ScoreError(
            "TOKEN -> BYTES MISMATCH in listening dir %s:\n%s\n"
            "  The clips the panel played are not the clips the KEY attributes "
            "those tokens to. Every score in this set belongs to a different clip "
            "than the report would say. Re-package from the sealed render dir; do "
            "not score this session."
            % (path, "\n".join("  - " + m for m in mismatches))
        )
    return {
        "status": "VERIFIED",
        "listening_dir": str(path),
        "clips_hashed": len(found),
        "note": (
            "every <token>.wav in the listening dir hashes to the sha256 the KEY "
            "records for that token, and that digest equals the sealed manifest "
            "row. The chain sheets -> token -> bytes -> attribution is closed."
        ),
    }


# ---------------------------------------------------------------------------
# Roster verification -- KEY <-> sheets. Any mismatch is an ABORT.
# ---------------------------------------------------------------------------


def verify_roster(
    key_doc: dict,
    key_path: Path,
    clips: Dict[str, Clip],
    sheets: Sequence[Sheet],
    absent: Sequence[str],
) -> None:
    """Every scored token exists, every clip is scored by every listener, the
    warm-up is never scored. A shortfall is refused, never averaged around."""
    key_listeners = [str(n) for n in key_doc["listeners"]]
    absent_set = {a.strip() for a in absent if a.strip()}
    unknown_absent = sorted(absent_set - set(key_listeners))
    if unknown_absent:
        raise ScoreError(
            "--absent names listener(s) the KEY never had: %s. KEY listeners: %s."
            % (", ".join(unknown_absent), ", ".join(key_listeners))
        )

    have = {s.listener for s in sheets}
    stray = sorted(have - set(key_listeners))
    if stray:
        raise ScoreError(
            "sheet(s) name listener(s) that are not in KEY %s: %s.\n"
            "  KEY listeners: %s.\n"
            "  A sheet from someone the blinding never ordered clips for has no "
            "play order, so its rows cannot be checked against anything."
            % (key_path.name, ", ".join(stray), ", ".join(key_listeners))
        )
    missing = sorted(set(key_listeners) - have - absent_set)
    if missing:
        raise ScoreError(
            "no sheet for KEY listener(s): %s.\n"
            "  Every listener the set was blinded for must hand in a sheet, or "
            "be declared absent EXPLICITLY with --absent %s. Silently dropping a "
            "listener changes the panel composition that the minimum-panel rule "
            "checks, which is how a one-adult identity axis passes for two."
            % (", ".join(missing), " --absent ".join(missing))
        )
    double = sorted(have & absent_set)
    if double:
        raise ScoreError(
            "listener(s) declared --absent but a sheet was handed in for them: %s."
            % ", ".join(double)
        )

    expected = set(clips)
    for sheet in sheets:
        tokens = sheet.tokens
        seen: Dict[str, int] = {}
        dupes: List[str] = []
        for row_token, line_no in zip(
            tokens,
            [r.line for r in (sheet.adult_rows if sheet.role == ROLE_ADULT else sheet.child_rows)],
            strict=True,
        ):
            if row_token in seen:
                dupes.append(
                    "%s (lines %d and %d)" % (row_token, seen[row_token], line_no)
                )
            else:
                seen[row_token] = line_no
        if dupes:
            raise ScoreError(
                "%s: token(s) scored more than once: %s. A duplicated row double "
                "weights one clip inside a mean."
                % (sheet.path.name, "; ".join(dupes))
            )
        scored = set(seen)
        if WARMUP_LABEL in scored:
            raise ScoreError(
                "%s line %d: the warm-up clip %r was SCORED.\n"
                "  The warm-up is the unscored scale-calibration clip -- it is a "
                "truncated copy of a known-garbage anchor that every listener "
                "hears first and is TOLD is a bad example. Its number is not a "
                "judgement of anything, and letting it into the garbage-anchor "
                "mean would move Gate 1 and Gate 3. Delete that row."
                % (sheet.path.name, seen[WARMUP_LABEL], WARMUP_LABEL)
            )
        unknown = sorted(scored - expected)
        if unknown:
            raise ScoreError(
                "%s: token(s) not in KEY %s: %s.\n"
                "  Every scored token must exist in the key, or the score belongs "
                "to no clip. Check the transcription against the listener "
                "PLAYLIST file."
                % (sheet.path.name, key_path.name, ", ".join(unknown))
            )
        unscored = sorted(expected - scored)
        if unscored:
            raise ScoreError(
                "%s: %d clip(s) not scored: %s.\n"
                "  Every non-warm-up clip must be scored by EVERY listener. A "
                "missing row is refused rather than skipped: an unbalanced roster "
                "silently reweights the anchors against the candidates, and the "
                "gates are differences between those means."
                % (sheet.path.name, len(unscored), ", ".join(unscored))
            )

    voices = {c.voice for c in clips.values()}
    for sheet in sheets:
        bad = [v for v in sheet.owns if v not in voices]
        if bad:
            raise ScoreError(
                "%s: owns names voice(s) that appear in no clip: %s.\n"
                "  Voices in this set: %s.\n"
                "  A mistyped owner id silently disables owner-exclusion for that "
                "listener and re-admits their own under-rating."
                % (sheet.path.name, ", ".join(bad), ", ".join(sorted(voices)))
            )


# ---------------------------------------------------------------------------
# Means, gates, cells
# ---------------------------------------------------------------------------


def _mean(values: Sequence[float]) -> Optional[float]:
    if not values:
        return None
    return sum(values) / float(len(values))


def _r(value: Optional[float], places: int = 3) -> Optional[float]:
    return None if value is None else round(float(value), places)


def _fmt(value: Optional[float]) -> str:
    return "n/a" if value is None else "%.2f" % value


@dataclass
class GateResult:
    number: int
    name: str
    rule: str
    status: str  # PASS | FAIL | UNCOMPUTABLE | UNAVAILABLE
    lhs: Optional[float] = None
    rhs: Optional[float] = None
    delta: Optional[float] = None
    threshold: Optional[float] = None
    n_lhs: int = 0
    n_rhs: int = 0
    detail: str = ""

    def as_json(self) -> dict:
        return {
            "gate": self.number,
            "name": self.name,
            "rule": self.rule,
            "status": self.status,
            "lhs": _r(self.lhs),
            "rhs": _r(self.rhs),
            "delta": _r(self.delta),
            "threshold": self.threshold,
            "n_lhs": self.n_lhs,
            "n_rhs": self.n_rhs,
            "detail": self.detail,
        }


@dataclass
class CellCheck:
    name: str
    ok: bool
    kind: str  # score | input
    detail: str

    def as_json(self) -> dict:
        return {"check": self.name, "ok": self.ok, "kind": self.kind, "detail": self.detail}


@dataclass
class Cell:
    voice: str
    engine: str
    gender: Optional[str]
    tokens: Tuple[str, ...]
    identity_mean: Optional[float]
    identity_n: int
    identity_excluded: Tuple[str, ...]
    quality_mean: Optional[float]
    per_clip_quality: Dict[str, float]
    impostor_mean_all: Optional[float]
    impostor_mean_restricted: Optional[float]
    impostor_used: Optional[float]
    impostor_basis: str
    margin: Optional[float]
    margin_meaningful: bool
    checks: Tuple[CellCheck, ...]

    @property
    def clears(self) -> bool:
        return bool(self.checks) and all(c.ok for c in self.checks)

    @property
    def input_failures(self) -> List[CellCheck]:
        return [c for c in self.checks if not c.ok and c.kind == "input"]

    def as_json(self) -> dict:
        return {
            "voice": self.voice,
            "engine": self.engine,
            "gender": self.gender,
            "tokens": list(self.tokens),
            "identity_mean_non_owner": _r(self.identity_mean),
            "identity_scores_used": self.identity_n,
            "identity_excluded_owner_cells": list(self.identity_excluded),
            "quality_mean": _r(self.quality_mean),
            "per_clip_quality_mean": {k: _r(v) for k, v in sorted(self.per_clip_quality.items())},
            "impostor_identity_mean_all_adults": _r(self.impostor_mean_all),
            "impostor_identity_mean_same_listeners": _r(self.impostor_mean_restricted),
            "impostor_identity_used": _r(self.impostor_used),
            "impostor_basis": self.impostor_basis,
            "identity_margin_over_impostor": _r(self.margin),
            "margin_meaningful": self.margin_meaningful,
            "checks": [c.as_json() for c in self.checks],
            "clears_go_bar": self.clears,
        }


def _expected_answer(gender: Optional[str]) -> Optional[str]:
    if gender == "female":
        return ANSWER_MOMMY
    if gender == "male":
        return ANSWER_DADDY
    return None


def score_panel(
    key_doc: dict,
    key_path: Path,
    manifest_doc: dict,
    manifest_path: Path,
    clips: Dict[str, Clip],
    sheets: Sequence[Sheet],
    absent: Sequence[str],
    artifacts: Sequence[str],
    allow_selftest: bool,
) -> dict:
    """Everything downstream of a verified roster. Returns the results document."""
    drv = driver_module()
    tier = str(manifest_doc.get("impostor_tier"))
    # C1: Gate 4's availability is RE-DERIVED from the tier here. The manifest
    # also carries a gate4_valid boolean, but a boolean is a claim and the tier
    # is the measurement it must follow from; load_manifest has already refused
    # a manifest where the two disagree, so this derivation and that flag can
    # never diverge without an ABORT. Both are inside the seal as of seal-v2.
    gate4_available = tier in (drv.TIER_A, drv.TIER_B)
    # C1: the run's own statement that this set cannot license a GO. It is
    # inside the seal; the KEY carries the packager's independent copy. Either
    # saying false is honoured -- a restriction is always safe to obey, and
    # ignoring it was one of the three exit-0 GO forgeries of round 3.
    go_capable_manifest = bool(manifest_doc.get("go_capable"))
    key_go_capable = key_doc.get("go_capable")
    go_capable_key = True if not isinstance(key_go_capable, bool) else key_go_capable
    go_capable = go_capable_manifest and go_capable_key
    go_capable_source = []
    if not go_capable_manifest:
        go_capable_source.append("the sealed manifest")
    if not go_capable_key:
        go_capable_source.append("the KEY (packager)")

    artifact_tokens = sorted({a.strip() for a in artifacts if a.strip()})
    unknown_artifacts = [t for t in artifact_tokens if t not in clips]
    if unknown_artifacts:
        raise ScoreError(
            "--artifact names token(s) not in the KEY: %s."
            % ", ".join(unknown_artifacts)
        )

    adults = [s for s in sheets if s.role == ROLE_ADULT and s.blind]
    observers = [s for s in sheets if s.role == ROLE_ADULT and not s.blind]
    children = [s for s in sheets if s.role == ROLE_CHILD and s.blind]
    child_observers = [s for s in sheets if s.role == ROLE_CHILD and not s.blind]

    adult_score: Dict[Tuple[str, str], AdultRow] = {}
    for sheet in sheets:
        for row in sheet.adult_rows:
            adult_score[(sheet.listener, row.token)] = row
    child_answer: Dict[Tuple[str, str], ChildRow] = {}
    for sheet in sheets:
        for row in sheet.child_rows:
            child_answer[(sheet.listener, row.token)] = row

    owns_of = {s.listener: set(s.owns) for s in sheets}

    def quality_values(tokens: Sequence[str], listeners=None) -> List[int]:
        pool = adults if listeners is None else [a for a in adults if a.listener in listeners]
        return [adult_score[(a.listener, t)].quality for a in pool for t in tokens]

    def identity_values(tokens: Sequence[str], listeners=None):
        pool = adults if listeners is None else [a for a in adults if a.listener in listeners]
        used: List[int] = []
        excluded: List[str] = []
        for a in pool:
            for t in tokens:
                if clips[t].voice in owns_of[a.listener]:
                    excluded.append("%s/%s (owner of voice %s)" % (a.listener, t, clips[t].voice))
                    continue
                used.append(adult_score[(a.listener, t)].identity)
        return used, excluded

    tokens_by_engine: Dict[str, List[str]] = {}
    for token, clip in sorted(clips.items()):
        tokens_by_engine.setdefault(clip.engine, []).append(token)
    human_tokens = tuple(tokens_by_engine.get(ENGINE_HUMAN, ()))
    kokoro_tokens = tuple(tokens_by_engine.get(ENGINE_KOKORO, ()))
    lofi_tokens = tuple(tokens_by_engine.get(ENGINE_LOFI, ()))
    impostor_tokens = tuple(
        t for t, c in sorted(clips.items()) if c.anchor_role == "anchor_impostor"
    )

    # ---- own-voice tick cross-check (reported, never silently acted on) -----
    tick_mismatches: List[dict] = []
    for sheet in adults + observers:
        for row in sheet.adult_rows:
            clip = clips[row.token]
            owned = clip.voice in owns_of[sheet.listener]
            if row.own_voice and not owned:
                tick_mismatches.append(
                    {
                        "listener": sheet.listener,
                        "token": row.token,
                        "kind": "ticked own-voice on a voice they do not own",
                        "voice": clip.voice,
                        "engine": clip.engine,
                        "anchor_role": clip.anchor_role,
                        "identity": row.identity,
                        "kept_in_mean": True,
                        "why": (
                            "exclusion is by DECLARED OWNERSHIP, not by the tick: a "
                            "tick-driven exclusion would let a listener void any "
                            "cell they disliked, and on an IMPOSTOR clip it would "
                            "delete the exact false-accept evidence Gate 4 exists "
                            "to measure"
                        ),
                    }
                )
            elif owned and not row.own_voice:
                tick_mismatches.append(
                    {
                        "listener": sheet.listener,
                        "token": row.token,
                        "kind": "did NOT tick own-voice on a voice they DO own",
                        "voice": clip.voice,
                        "engine": clip.engine,
                        "anchor_role": clip.anchor_role,
                        "identity": row.identity,
                        "kept_in_mean": False,
                        "why": (
                            "structurally excluded anyway; the missing tick means "
                            "the listener did not recognise their own voice, which "
                            "is itself worth reading"
                        ),
                    }
                )
    impostor_false_accepts = [
        m
        for m in tick_mismatches
        if m["anchor_role"] == "anchor_impostor" and m["kind"].startswith("ticked")
    ]

    # ---- validity gates ----------------------------------------------------
    gates: List[GateResult] = []

    kokoro_q = _mean(quality_values(kokoro_tokens))
    lofi_q = _mean(quality_values(lofi_tokens))
    human_q = _mean(quality_values(human_tokens))
    human_id_vals, human_id_excl = identity_values(human_tokens)
    kokoro_id_vals, kokoro_id_excl = identity_values(kokoro_tokens)
    human_id = _mean(human_id_vals)
    kokoro_id = _mean(kokoro_id_vals)

    if kokoro_q is None or lofi_q is None:
        gates.append(
            GateResult(
                1, "panel can hear bad audio",
                "quality(KOKORO) - quality(LOFI) >= %.1f" % GATE1_MIN_DELTA,
                "UNCOMPUTABLE", kokoro_q, lofi_q, None, GATE1_MIN_DELTA,
                len(kokoro_tokens), len(lofi_tokens),
                "missing anchor group: %s"
                % ", ".join(
                    n for n, t in (("KOKORO", kokoro_tokens), ("LOFI", lofi_tokens)) if not t
                ),
            )
        )
    else:
        delta = kokoro_q - lofi_q
        gates.append(
            GateResult(
                1, "panel can hear bad audio",
                "quality(KOKORO) - quality(LOFI) >= %.1f" % GATE1_MIN_DELTA,
                "PASS" if delta >= GATE1_MIN_DELTA else "FAIL",
                kokoro_q, lofi_q, delta, GATE1_MIN_DELTA,
                len(kokoro_tokens) * len(adults), len(lofi_tokens) * len(adults),
                "if this fails the panel cannot tell good audio from bad, so no "
                "quality number in the set means anything",
            )
        )

    if human_id is None or kokoro_id is None:
        gates.append(
            GateResult(
                2, "identity and quality are separate axes",
                "identity(HUMAN) - identity(KOKORO) >= %.1f" % GATE2_MIN_DELTA,
                "UNCOMPUTABLE", human_id, kokoro_id, None, GATE2_MIN_DELTA,
                len(human_id_vals), len(kokoro_id_vals),
                "no non-owner identity scores for %s"
                % ("HUMAN" if human_id is None else "KOKORO"),
            )
        )
    else:
        delta = human_id - kokoro_id
        gates.append(
            GateResult(
                2, "identity and quality are separate axes",
                "identity(HUMAN) - identity(KOKORO) >= %.1f" % GATE2_MIN_DELTA,
                "PASS" if delta >= GATE2_MIN_DELTA else "FAIL",
                human_id, kokoro_id, delta, GATE2_MIN_DELTA,
                len(human_id_vals), len(kokoro_id_vals),
                "owner-excluded on the HUMAN side (%d cell(s) dropped)"
                % len(human_id_excl),
            )
        )

    if human_q is None or lofi_q is None:
        gates.append(
            GateResult(
                3, "the session itself is not broken",
                "quality(HUMAN) > quality(LOFI)", "UNCOMPUTABLE",
                human_q, lofi_q, None, None,
                len(human_tokens), len(lofi_tokens),
                "missing anchor group",
            )
        )
    else:
        gates.append(
            GateResult(
                3, "the session itself is not broken",
                "quality(HUMAN) > quality(LOFI)",
                "PASS" if human_q > lofi_q else "FAIL",
                human_q, lofi_q, human_q - lofi_q, None,
                len(human_tokens) * len(adults), len(lofi_tokens) * len(adults),
                "failing this means volume, distraction or scale confusion broke "
                "the session -- not the engines",
            )
        )

    impostor_id_vals, impostor_id_excl = identity_values(impostor_tokens)
    impostor_id = _mean(impostor_id_vals)
    if not gate4_available:
        gates.append(
            GateResult(
                4, "false-accept control on the identity axis",
                "identity(IMPOSTOR) <= %.1f" % GATE4_MAX_IDENTITY,
                "UNAVAILABLE", impostor_id, None, None, GATE4_MAX_IDENTITY,
                len(impostor_id_vals), 0,
                "impostor_tier=%s. Gate 4 is VALID ONLY at Tier A or B. At Tier C "
                "the impostor is cloned from an unmatched clean reference, sits "
                "far below the candidates in its between-phrase noise floor, and "
                "is rejected on audible hiss carrying ZERO identity information -- "
                "so a passing number here is manufactured, not measured. The "
                "observed mean is printed for information and is NOT read as a "
                "gate result." % tier,
            )
        )
    elif impostor_id is None:
        gates.append(
            GateResult(
                4, "false-accept control on the identity axis",
                "identity(IMPOSTOR) <= %.1f" % GATE4_MAX_IDENTITY,
                "UNCOMPUTABLE", None, None, None, GATE4_MAX_IDENTITY, 0, 0,
                "no impostor identity scores; the identity axis has no "
                "false-accept control at all",
            )
        )
    else:
        gates.append(
            GateResult(
                4, "false-accept control on the identity axis",
                "identity(IMPOSTOR) <= %.1f" % GATE4_MAX_IDENTITY,
                "PASS" if impostor_id <= GATE4_MAX_IDENTITY else "FAIL",
                impostor_id, None, None, GATE4_MAX_IDENTITY,
                len(impostor_id_vals), 0,
                "impostor_tier=%s (valid). If the panel hears a stranger clone as "
                "the parent it is measuring gender, not identity." % tier,
            )
        )

    # ---- candidate cells ---------------------------------------------------
    # C1: NO fallback. load_manifest has already proven parent_voices is a
    # non-empty list covering every voice the protocol declares. The old
    # "derive it from whichever candidate clips exist" fallback is what let a
    # half-family panel report "every parent voice (mom)".
    parent_voices = [str(v) for v in manifest_doc["parent_voices"]]

    cand_groups: Dict[Tuple[str, str], List[str]] = {}
    for token, clip in sorted(clips.items()):
        if clip.anchor_role == "candidate":
            cand_groups.setdefault((clip.voice, clip.engine), []).append(token)

    impostor_by_gender: Dict[Optional[str], List[str]] = {}
    for token in impostor_tokens:
        impostor_by_gender.setdefault(clips[token].gender, []).append(token)

    cells: List[Cell] = []
    for (voice, engine), tokens in sorted(cand_groups.items()):
        gender = clips[tokens[0]].gender
        id_vals, id_excl = identity_values(tokens)
        id_mean = _mean(id_vals)
        q_mean = _mean(quality_values(tokens))
        per_clip_q = {t: float(_mean(quality_values([t]))) for t in tokens if adults}

        imp_tokens = impostor_by_gender.get(gender) or []
        imp_basis = "same-gender impostor (%s)" % (gender or "unknown")
        if not imp_tokens:
            imp_tokens = list(impostor_tokens)
            imp_basis = "ALL impostors (no gender-matched impostor in the set)"
        imp_all = _mean(identity_values(imp_tokens)[0]) if imp_tokens else None
        non_owner_listeners = {a.listener for a in adults if voice not in owns_of[a.listener]}
        imp_restricted = (
            _mean(identity_values(imp_tokens, listeners=non_owner_listeners)[0])
            if imp_tokens
            else None
        )
        candidates_for_use = [v for v in (imp_all, imp_restricted) if v is not None]
        imp_used = max(candidates_for_use) if candidates_for_use else None
        margin = None if (id_mean is None or imp_used is None) else id_mean - imp_used

        checks: List[CellCheck] = []
        checks.append(
            CellCheck(
                "at least %d clips in the cell" % GO_MIN_CLIPS_PER_CELL,
                len(tokens) >= GO_MIN_CLIPS_PER_CELL,
                "input",
                "%d clip(s): %s" % (len(tokens), ", ".join(tokens)),
            )
        )
        checks.append(
            CellCheck(
                "at least one non-owner identity score",
                len(id_vals) >= 1,
                "input",
                "%d non-owner score(s); %d owner cell(s) excluded"
                % (len(id_vals), len(id_excl)),
            )
        )
        checks.append(
            CellCheck(
                "non-owner mean identity >= %.1f" % GO_MIN_IDENTITY,
                id_mean is not None and id_mean >= GO_MIN_IDENTITY,
                "score",
                "identity %s (n=%d)" % (_fmt(id_mean), len(id_vals)),
            )
        )
        checks.append(
            CellCheck(
                "identity - same-gender impostor identity >= %.1f"
                % GO_MIN_IMPOSTOR_MARGIN,
                margin is not None and margin >= GO_MIN_IMPOSTOR_MARGIN,
                "score",
                "%s - %s = %s (%s)%s"
                % (
                    _fmt(id_mean), _fmt(imp_used), _fmt(margin), imp_basis,
                    "" if gate4_available else "  [NOT MEANINGFUL at Tier %s]" % tier,
                ),
            )
        )
        checks.append(
            CellCheck(
                "adult mean quality >= %.1f" % GO_MIN_QUALITY,
                q_mean is not None and q_mean >= GO_MIN_QUALITY,
                "score",
                "quality %s" % _fmt(q_mean),
            )
        )
        worst_clip = min(per_clip_q.items(), key=lambda kv: kv[1]) if per_clip_q else None
        checks.append(
            CellCheck(
                "no single clip below %.1f quality" % GO_MIN_CLIP_QUALITY,
                worst_clip is not None and worst_clip[1] >= GO_MIN_CLIP_QUALITY,
                "score",
                "worst clip %s at %s"
                % (worst_clip[0], _fmt(worst_clip[1])) if worst_clip else "no clips",
            )
        )
        kokoro_floor = None if kokoro_q is None else kokoro_q - GO_MAX_BELOW_KOKORO_QUALITY
        checks.append(
            CellCheck(
                "quality >= quality(KOKORO) - %.1f" % GO_MAX_BELOW_KOKORO_QUALITY,
                q_mean is not None and kokoro_floor is not None and q_mean >= kokoro_floor,
                "score",
                "quality %s vs floor %s (KOKORO %s)"
                % (_fmt(q_mean), _fmt(kokoro_floor), _fmt(kokoro_q)),
            )
        )
        ungated = [t for t in tokens if not clips[t].wer_gated]
        defects = [
            t for t in tokens if any(clips[t].wer_checks.values())
        ]
        checks.append(
            CellCheck(
                "every clip cleared the mechanical text-fidelity gate",
                not ungated and not defects,
                "input",
                "ungated: %s; defect flags: %s"
                % (", ".join(ungated) or "none", ", ".join(defects) or "none"),
            )
        )
        cell_artifacts = [t for t in tokens if t in artifact_tokens]
        checks.append(
            CellCheck(
                "zero operator-declared disqualifying artifacts",
                not cell_artifacts,
                "input",
                "declared via --artifact: %s" % (", ".join(cell_artifacts) or "none"),
            )
        )

        cells.append(
            Cell(
                voice=voice,
                engine=engine,
                gender=gender,
                tokens=tuple(tokens),
                identity_mean=id_mean,
                identity_n=len(id_vals),
                identity_excluded=tuple(id_excl),
                quality_mean=q_mean,
                per_clip_quality=per_clip_q,
                impostor_mean_all=imp_all,
                impostor_mean_restricted=imp_restricted,
                impostor_used=imp_used,
                impostor_basis=imp_basis,
                margin=margin,
                margin_meaningful=gate4_available,
                checks=tuple(checks),
            )
        )

    engines = sorted({c.engine for c in cells})
    engine_status: Dict[str, dict] = {}
    for engine in engines:
        per_voice = {}
        for voice in parent_voices:
            match = [c for c in cells if c.engine == engine and c.voice == voice]
            per_voice[voice] = bool(match) and all(c.clears for c in match)
        cleared = [v for v, ok in per_voice.items() if ok]
        failed = [v for v, ok in per_voice.items() if not ok]
        engine_status[engine] = {
            "per_voice_clears": per_voice,
            "all_parent_voices_clear": bool(per_voice) and all(per_voice.values()),
            "asymmetric": bool(cleared) and bool(failed),
            "cleared_voices": cleared,
            "failed_voices": failed,
        }

    # ---- children's forced choice (REPORTED, never a GO conjunct) ----------
    kid = children_result(clips, children, child_answer, cand_groups, parent_voices)

    # ---- diagnostics -------------------------------------------------------
    note_hits = []
    for sheet in adults + observers:
        for row in sheet.adult_rows:
            low = row.note.lower()
            hits = sorted({k for k in ARTIFACT_KEYWORDS if k in low})
            if hits:
                note_hits.append(
                    {
                        "listener": sheet.listener,
                        "token": row.token,
                        "voice": clips[row.token].voice,
                        "engine": clips[row.token].engine,
                        "keywords": hits,
                        "note": row.note,
                        "advisory_only": True,
                    }
                )

    material_selftest = bool(
        key_doc.get("self_test")
        or str(manifest_doc.get("mode", "")).strip().lower() in ("self-test", "selftest")
        or any(c.standin for c in clips.values())
    )

    replays = sum(1 for s in adults for r in s.adult_rows if r.replayed)

    # C5(a): the impostor tier MARGIN. "tier B" with no number cannot tell a
    # channel that matched by 0.1 dB from one that matched by 4 dB, and the
    # round-3 read showed the gating statistic swinging across identical runs.
    # These fields are recorded by the driver but are NOT inside the seal
    # (only impostor_tier itself is), so they are reported as provenance.
    raw_detail = manifest_doc.get("impostor_tier_detail")
    raw_detail = raw_detail if isinstance(raw_detail, dict) else {}
    tier_margin = {
        "tier": tier,
        "gating_statistic": raw_detail.get("gating_statistic"),
        "worst_delta_db": raw_detail.get("worst_delta_db"),
        "worst_delta_p1_db": raw_detail.get("worst_delta_p1_db"),
        "worst_delta_p10_db": raw_detail.get("worst_delta_p10_db"),
        "tolerance_db": raw_detail.get("tolerance_db"),
        "reason": raw_detail.get("reason"),
        "sealed": False,
        "note": (
            "the tier LETTER is inside the run seal; these numbers are not. "
            "They say how far the impostor's channel sat from the candidates "
            "it controls for -- a tier that cleared by a tenth of a dB is not "
            "the same evidence as one that cleared by four."
        ),
    }
    ledger = manifest_doc.get("audition_run_ledger")
    tier_margin["audition_run_ledger"] = ledger if isinstance(ledger, dict) else None

    # C5(b): per-clip render attempts. Retried cells are visible at the point of
    # decision, not only in the driver's stdout.
    attempts_by_token = {t: c.attempts for t, c in sorted(clips.items())}
    retried = {t: n for t, n in attempts_by_token.items() if n is not None and n > 1}
    unknown_attempts = sorted(t for t, n in attempts_by_token.items() if n is None)
    retry_summary = {
        "per_token": attempts_by_token,
        "retried_tokens": retried,
        "max_attempts": max([n for n in attempts_by_token.values() if n is not None]
                            or [0]) or None,
        "tokens_without_attempt_record": unknown_attempts,
        "sealed": False,
        "note": (
            "attempts is the number of render draws a cell spent before one "
            "passed the mechanical text gate; the FIRST passing draw is kept. "
            "A cell that needed three draws is weaker evidence than one that "
            "passed first try. The field is recorded per clip by the driver "
            "and is NOT covered by the run seal."
        ),
    }

    diagnostics = {
        "human_ceiling_identity": {
            "value": _r(human_id),
            "protocol_expectation": HUMAN_CEILING_IDENTITY,
            "meets": None if human_id is None else human_id >= HUMAN_CEILING_IDENTITY,
            "verdict_bearing": False,
            "note": (
                "protocol s3/s9F expects HUMAN identity >= %.1f and calls a miss "
                "VOID; the canonical round-3 gate list is gates 1-4 only, so this "
                "is printed as a DIAGNOSTIC and does not change the verdict."
                % HUMAN_CEILING_IDENTITY
            ),
        },
        "human_ceiling_quality": {
            "value": _r(human_q),
            "protocol_expectation": HUMAN_CEILING_QUALITY,
            "meets": None if human_q is None else human_q >= HUMAN_CEILING_QUALITY,
            "verdict_bearing": False,
        },
        "own_voice_tick_mismatches": tick_mismatches,
        "impostor_false_accept_ticks": impostor_false_accepts,
        "free_text_artifact_keyword_hits": note_hits,
        "replays_used_by_adults": replays,
        "observers_excluded": [s.listener for s in observers + child_observers],
        "absent_listeners": sorted({a for a in absent if a.strip()}),
    }

    return {
        "tier": tier,
        "tier_margin": tier_margin,
        "render_attempts": retry_summary,
        "gate4_available": gate4_available,
        "go_capable": go_capable,
        "go_capable_denied_by": go_capable_source,
        "gates": gates,
        "cells": cells,
        "engines": engines,
        "engine_status": engine_status,
        "parent_voices": parent_voices,
        "adults": adults,
        "observers": observers,
        "children": children,
        "kid": kid,
        "group_means": {
            "kokoro_quality": kokoro_q,
            "lofi_quality": lofi_q,
            "human_quality": human_q,
            "human_identity_non_owner": human_id,
            "kokoro_identity": kokoro_id,
            "impostor_identity": impostor_id,
        },
        "group_tokens": {
            "human": list(human_tokens),
            "kokoro": list(kokoro_tokens),
            "lofi": list(lofi_tokens),
            "impostor": list(impostor_tokens),
        },
        "diagnostics": diagnostics,
        "material_selftest": material_selftest,
        "allow_selftest": allow_selftest,
        "artifact_tokens": artifact_tokens,
    }


def children_result(
    clips: Dict[str, Clip],
    children: Sequence[Sheet],
    child_answer: Dict[Tuple[str, str], ChildRow],
    cand_groups: Dict[Tuple[str, str], List[str]],
    parent_voices: Sequence[str],
) -> dict:
    """Forced-choice result plus catch trials. REPORTED, never a GO conjunct."""
    human_tokens = [t for t, c in sorted(clips.items()) if c.engine == ENGINE_HUMAN]
    impostor_tokens = [
        t for t, c in sorted(clips.items()) if c.anchor_role == "anchor_impostor"
    ]

    per_child: List[dict] = []
    valid: List[str] = []
    for sheet in children:
        failures: List[str] = []
        for token in human_tokens:
            want = _expected_answer(clips[token].gender)
            got = child_answer[(sheet.listener, token)].answer
            if want is None:
                continue
            if got != want:
                failures.append(
                    "positive catch trial %s (HUMAN %s): answered %s, wanted %s"
                    % (token, clips[token].voice, got, want)
                )
        for token in impostor_tokens:
            got = child_answer[(sheet.listener, token)].answer
            if got in KID_PARENT_ANSWERS:
                failures.append(
                    "negative catch trial %s (IMPOSTOR): answered %s, which is a "
                    "FALSE ACCEPT" % (token, got)
                )
        ok = not failures
        if ok:
            valid.append(sheet.listener)
        per_child.append(
            {"child": sheet.listener, "valid": ok, "catch_trial_failures": failures}
        )

    cells: List[dict] = []
    for (voice, engine), tokens in sorted(cand_groups.items()):
        want = _expected_answer(clips[tokens[0]].gender)
        trials = 0
        correct = 0
        answers: List[str] = []
        for name in valid:
            for token in tokens:
                row = child_answer[(name, token)]
                trials += 1
                answers.append("%s/%s=%s%s" % (name, token, row.answer, "" if row.sure else "?"))
                if want is not None and row.answer == want:
                    correct += 1
        inconclusive = trials < KID_CELL_TRIALS or want is None
        cells.append(
            {
                "voice": voice,
                "engine": engine,
                "expected_answer": want,
                "valid_trials": trials,
                "correct": correct,
                "result": "INCONCLUSIVE" if inconclusive else ("%d/%d" % (correct, trials)),
                "meets_4_of_4": (
                    (not inconclusive)
                    and correct == trials
                    and trials >= KID_CELL_TRIALS
                ),
                "answers": answers,
            }
        )

    return {
        "children_present": [s.listener for s in children],
        "children_valid": valid,
        "per_child": per_child,
        "cells": cells,
        "enough_children": len(children) >= MIN_CHILDREN,
        "status_note": (
            "REPORTED BESIDE THE VERDICT, NEVER A GO CONJUNCT. Chance is about "
            "0.5 (gender collapses four options to two live ones), the two clips "
            "in a cell share an engine and a reference so the trials are not "
            "independent, and the effective n is nearer 2 than 4. This "
            "corroborates the adult identity mean; it cannot carry, block or "
            "soften a verdict."
        ),
    }


# ---------------------------------------------------------------------------
# The verdict. VOID dominates: a panel whose instrument failed calibration
# cannot yield GO, RETRY or NO-GO.
# ---------------------------------------------------------------------------


def decide(res: dict) -> dict:
    gates: List[GateResult] = res["gates"]
    cells: List[Cell] = res["cells"]
    engine_status: Dict[str, dict] = res["engine_status"]
    tier = res["tier"]
    gate4_available = res["gate4_available"]

    void_reasons: List[str] = []

    n_adults = len(res["adults"])
    if n_adults < MIN_BLIND_ADULTS:
        void_reasons.append(
            "panel composition: %d blind adult(s), minimum %d. Below two adults "
            "at least one voice has no non-owner scorer and the identity axis is "
            "void by construction (protocol section 7)." % (n_adults, MIN_BLIND_ADULTS)
        )
    if res["material_selftest"]:
        void_reasons.append(
            "the material is SELF-TEST: at least one clip is a synthetic stand-in "
            "for a parent voice, or the manifest declares self-test mode. No "
            "clone-quality verdict about anyone in this family can rest on it."
        )
    for gate in gates:
        if gate.number == 4 and not gate4_available:
            continue
        if gate.status == "FAIL":
            void_reasons.append(
                "validity gate %d FAILED (%s): %s = %s vs threshold %s."
                % (
                    gate.number,
                    gate.name,
                    gate.rule,
                    _fmt(gate.delta if gate.delta is not None else gate.lhs),
                    "n/a" if gate.threshold is None else "%.1f" % gate.threshold,
                )
            )
        elif gate.status == "UNCOMPUTABLE":
            void_reasons.append(
                "validity gate %d is UNCOMPUTABLE (%s): %s"
                % (gate.number, gate.name, gate.detail)
            )
    if not cells:
        void_reasons.append(
            "there are no candidate cells in the set: nothing would be decided."
        )

    # C1: every reason GO is unreachable REGARDLESS of the numbers, collected
    # in one place. Tier C was already here; go_capable=false was not, and a
    # panel whose own manifest says it cannot license a GO returned GO at
    # exit 0 for the whole of round 3.
    go_blockers: List[str] = []
    if not gate4_available:
        go_blockers.append(
            "impostor_tier=%s -- Gate 4, the false-accept control, is "
            "UNAVAILABLE" % tier
        )
    if not res["go_capable"]:
        go_blockers.append(
            "go_capable=false, declared by %s -- this set states in its own "
            "sealed record that it cannot license a GO"
            % (" and ".join(res["go_capable_denied_by"]) or "the run")
        )

    go_available = (not go_blockers) and not void_reasons
    clearing = [e for e, st in sorted(engine_status.items()) if st["all_parent_voices_clear"]]
    asymmetric = [e for e, st in sorted(engine_status.items()) if st["asymmetric"]]
    input_failures = [
        "%s/%s: %s" % (c.voice, c.engine, chk.detail)
        for c in cells
        for chk in c.input_failures
    ]

    blocker_note = ""
    if go_blockers:
        blocker_note = (
            "GO was UNREACHABLE for this set whatever the numbers said (%s), so "
            "read the verdict below as the best available NON-GO outcome, not "
            "as a measurement of the engines." % "; ".join(go_blockers)
        )

    if clearing and go_blockers and not void_reasons:
        detail = ""
        if not gate4_available:
            detail = (
                " At Tier %s the impostor is cloned from an unmatched clean "
                "reference, sits far below the candidates in its between-phrase "
                "noise floor, and is rejected on audible hiss with zero identity "
                "information, so the margin that clears the GO bar is "
                "manufactured, not measured. Re-run with a Tier A impostor (a "
                "real non-family human of the matching gender, same device, same "
                "room) or a Tier B one (room tone measured from the accepted "
                "parent reference mixed into the synthetic reference)." % tier
            )
        void_reasons.append(
            "GO-SHAPED RESULT THE INSTRUMENT CANNOT BANK. Engine(s) %s meet "
            "every AVAILABLE GO conjunct, but GO is unreachable for this set: "
            "%s. Banking it as GO would ship a decision the instrument did not "
            "make.%s"
            % (", ".join(clearing), "; ".join(go_blockers), detail)
        )

    reasons: List[str] = []
    if void_reasons:
        verdict = VERDICT_VOID
        reasons = list(void_reasons)
    elif clearing:
        verdict = VERDICT_GO
        reasons = [
            "engine(s) %s cleared the full GO bar for every parent voice (%s)."
            % (", ".join(clearing), ", ".join(res["parent_voices"]))
        ]
    elif asymmetric:
        verdict = VERDICT_RETRY
        reasons = [
            "asymmetry on engine(s) %s: %s. The engine is demonstrably capable "
            "for one parent and not the other, so the suspect is that parent's "
            "recording, not the engine (protocol section 9 E)."
            % (
                ", ".join(asymmetric),
                "; ".join(
                    "%s clears %s, fails %s"
                    % (e, ",".join(engine_status[e]["cleared_voices"]) or "-",
                       ",".join(engine_status[e]["failed_voices"]) or "-")
                    for e in asymmetric
                ),
            )
        ]
    elif input_failures:
        verdict = VERDICT_RETRY
        reasons = [
            "no cell cleared, and every failure has an INPUT cause rather than a "
            "score cause: %s. The failure is the input, not the engine."
            % "; ".join(input_failures)
        ]
    else:
        verdict = VERDICT_NO_GO
        reasons = [
            "validity gates hold, the instrument works, and no candidate cell "
            "reached the GO bar on any engine that rendered (%s)."
            % (", ".join(res["engines"]) or "none")
        ]

    if blocker_note and verdict != VERDICT_VOID:
        reasons.append(blocker_note)

    # C4: a GO is pre-registered as CONDITIONAL. Protocol section 10 registers
    # Gate CR (co-residency feasibility) BEFORE the panel runs, and states the
    # verdict form verbatim: "GO (voice) - CONDITIONAL on Gate CR". Printing a
    # bare "GO" drops the half of the pre-registration that has not been
    # measured -- fidelity measured flawlessly while the topology change goes
    # unmeasured is how a first soak becomes a surprise.
    conditional_on: List[dict] = []
    verdict_display = verdict
    if verdict == VERDICT_GO:
        conditional_on = [dict(gate) for gate in CONDITIONAL_GATES]
        verdict_display = "GO (voice) -- CONDITIONAL on %s" % ", ".join(
            "Gate %s" % gate["id"] for gate in CONDITIONAL_GATES
        )
        reasons.append(
            "This GO is CONDITIONAL and is written '%s'. %s is pre-registered in "
            "protocol section 10 and has NOT been measured by this panel: %s. "
            "Shipping cloned narrator voices needs BOTH; a voice GO with a "
            "failed Gate CR ships Kokoro."
            % (
                verdict_display,
                ", ".join("Gate %s" % g["id"] for g in CONDITIONAL_GATES),
                "; ".join(
                    "%s (%s) requires %s"
                    % (g["id"], g["name"], "; ".join(g["criteria"]))
                    for g in CONDITIONAL_GATES
                ),
            )
        )

    return {
        "verdict": verdict,
        "verdict_display": verdict_display,
        "conditional": bool(conditional_on),
        "conditional_on": conditional_on,
        "exit_code": VERDICT_EXIT[verdict],
        "reasons": reasons,
        "void_reasons": void_reasons,
        "go_blockers": go_blockers,
        "clearing_engines": clearing,
        "asymmetric_engines": asymmetric,
        "input_failures": input_failures,
        "go_available": go_available,
        "engine_roster_caveat": (
            "Verdict is scoped to the engines that actually rendered: %s. A "
            "one-engine panel may return GO, RETRY, VOID or NO-GO(<engine>) -- it "
            "may NOT conclude that local zero-shot cloning in general is not good "
            "enough." % (", ".join(res["engines"]) or "none")
        ),
    }


# ---------------------------------------------------------------------------
# Rendering
# ---------------------------------------------------------------------------


def _rule(char: str = "=") -> str:
    return char * 78


def _db(value) -> str:
    return "n/a" if value is None else "%.1f dB" % float(value)


def _margin_phrase(tier_margin: dict) -> str:
    """C5: a tier letter with no margin cannot be read. One line, always."""
    worst = tier_margin.get("worst_delta_db")
    tol = tier_margin.get("tolerance_db")
    if worst is None or tol is None:
        return "margin NOT RECORDED in the manifest (cannot tell a 0.1 dB pass from a 4 dB one)"
    try:
        head = float(tol) - float(worst)
    except (TypeError, ValueError):
        return "margin unreadable (%r vs tolerance %r)" % (worst, tol)
    return "worst %s delta %s vs tolerance %s (headroom %s)" % (
        str(tier_margin.get("gating_statistic") or "?"),
        _db(worst), _db(tol), _db(head),
    )


def render_report(bundle: dict) -> str:
    res = bundle["res"]
    dec = bundle["decision"]
    clips: Dict[str, Clip] = bundle["clips"]
    sheets: Sequence[Sheet] = bundle["sheets"]
    out: List[str] = []
    add = out.append

    add(_rule())
    add("STORYTIME SPIKE 2 -- AUDITION SCORE REPORT")
    add(_rule())
    add("generated  : %s" % bundle["generated_utc"])
    add("key        : %s" % bundle["key_path"])
    add("             seed %s, roster %s, schema %s"
        % (bundle["key_seed"], bundle["key_roster"], KEY_SCHEMA))
    add("manifest   : %s" % bundle["manifest_path"])
    add("             run seal VERIFIED (%s); every KEY label sha256 matches its "
        "manifest row" % bundle["seal_version"])
    cb = bundle["clip_bytes"]
    add("token bytes: %s -- %s" % (cb["status"], cb["note"]))
    if cb["status"] != "VERIFIED":
        add("             ^ the token -> bytes binding rests on the KEY alone; the")
        add("               clips the panel heard were not re-hashed.")
    add("material   : %s"
        % ("SELF-TEST (NOT AN AUDITION)" if res["material_selftest"] else "AUDITION"))
    add("engines    : %s" % (", ".join(res["engines"]) or "none"))
    tm = res["tier_margin"]
    add("impostor   : tier %s -- Gate 4 %s -- %s"
        % (res["tier"], "VALID" if res["gate4_available"] else "UNAVAILABLE",
           _margin_phrase(tm)))
    add("go_capable : %s%s"
        % ("yes" if res["go_capable"] else "NO",
           "" if res["go_capable"]
           else "  (declared by %s -- GO is unreachable for this set)"
                % (" and ".join(res["go_capable_denied_by"]) or "the run")))
    add("panel      : %d blind adult(s) [%s], %d child(ren) [%s]"
        % (len(res["adults"]), ", ".join(s.listener for s in res["adults"]) or "-",
           len(res["children"]), ", ".join(s.listener for s in res["children"]) or "-"))
    if res["observers"]:
        add("observers  : %s (excluded from every mean, protocol section 6)"
            % ", ".join(s.listener for s in res["observers"]))
    if res["diagnostics"]["absent_listeners"]:
        add("absent     : %s (declared with --absent)"
            % ", ".join(res["diagnostics"]["absent_listeners"]))
    add("clips      : %d scored" % len(clips))
    add("")

    add(_rule())
    add("1. VERDICT")
    add(_rule())
    add("")
    add("        VERDICT: %s      (exit code %d)"
        % (dec["verdict_display"], dec["exit_code"]))
    add("")
    for reason in dec["reasons"]:
        for i, line in enumerate(_wrap(reason, 72)):
            add(("  - " if i == 0 else "    ") + line)
    add("")
    for line in _wrap(dec["engine_roster_caveat"], 74):
        add("  " + line)
    add("")

    add(_rule())
    add("2. VALIDITY GATES (canonical round-3 set)")
    add(_rule())
    add("")
    add("  #  status       rule                                        numbers")
    add("  -  -----------  ------------------------------------------  ---------------")
    for gate in res["gates"]:
        numbers = ""
        if gate.delta is not None:
            numbers = "%s - %s = %s" % (_fmt(gate.lhs), _fmt(gate.rhs), _fmt(gate.delta))
        elif gate.lhs is not None:
            numbers = "%s" % _fmt(gate.lhs)
        add("  %d  %-11s  %-42s  %s" % (gate.number, gate.status, gate.rule, numbers))
    add("")
    for gate in res["gates"]:
        add("  Gate %d (%s) -- %s" % (gate.number, gate.name, gate.status))
        add("    rule      : %s" % gate.rule)
        add("    lhs       : %s (n=%d)" % (_fmt(gate.lhs), gate.n_lhs))
        if gate.rhs is not None or gate.n_rhs:
            add("    rhs       : %s (n=%d)" % (_fmt(gate.rhs), gate.n_rhs))
        if gate.delta is not None:
            add("    delta     : %s   threshold %s"
                % (_fmt(gate.delta),
                   "n/a" if gate.threshold is None else "%.1f" % gate.threshold))
        for line in _wrap(gate.detail, 68):
            add("      %s" % line)
        add("")
    gm = res["group_means"]
    add("  group means (blind adults only; identity is owner-excluded)")
    add("    quality  KOKORO %s   LOFI %s   HUMAN %s"
        % (_fmt(gm["kokoro_quality"]), _fmt(gm["lofi_quality"]), _fmt(gm["human_quality"])))
    add("    identity HUMAN  %s   KOKORO %s   IMPOSTOR %s"
        % (_fmt(gm["human_identity_non_owner"]), _fmt(gm["kokoro_identity"]),
           _fmt(gm["impostor_identity"])))
    add("    tokens   HUMAN[%s] KOKORO[%s] LOFI[%s] IMPOSTOR[%s]"
        % (",".join(res["group_tokens"]["human"]), ",".join(res["group_tokens"]["kokoro"]),
           ",".join(res["group_tokens"]["lofi"]), ",".join(res["group_tokens"]["impostor"])))
    add("")

    # C5(a): the tier margin, beside the gate whose availability it decides.
    add("  impostor tier MARGIN (how far Gate 4's precondition actually cleared)")
    add("    tier            : %s   (Gate 4 %s)"
        % (tm["tier"], "VALID" if res["gate4_available"] else "UNAVAILABLE"))
    add("    gating statistic: %s" % (tm["gating_statistic"] or "not recorded"))
    add("    worst delta     : %s   tolerance %s   -> %s"
        % (_db(tm["worst_delta_db"]), _db(tm["tolerance_db"]), _margin_phrase(tm)))
    add("    p1 / p10        : %s / %s   (p10 is DIAGNOSTIC, it does not gate)"
        % (_db(tm["worst_delta_p1_db"]), _db(tm["worst_delta_p10_db"])))
    if tm.get("audition_run_ledger"):
        led = tm["audition_run_ledger"]
        # The driver writes run_index / runs_against_this_reference_set /
        # prior_runs (storytime_spike2.py open_audition_run_ledger). Reading a
        # "run_number" key it never wrote rendered this line as "run #?" on
        # every real panel, and interpolated prior_runs -- a list of dicts --
        # as a raw Python repr. Both are producer/consumer drift: grep the
        # producer before changing a key read here.
        _n = led.get("run_index", led.get("runs_against_this_reference_set"))
        _total = led.get("runs_against_this_reference_set", _n)
        _prior = led.get("prior_runs") or []
        _draws = ", ".join(
            "#%s %s" % (r.get("n", "?"), r.get("tier") or "abandoned")
            for r in _prior if isinstance(r, dict)
        )
        add("    run ledger      : run #%s of %s against this reference set%s"
            % ("?" if _n is None else _n,
               "?" if _total is None else _total,
               "" if not _draws else "  (prior draws: %s)" % _draws))
        if len(_prior) >= 1:
            add("      NOTE: this reference set has been auditioned before. A"
                " tier that improved across re-runs is a re-roll, not a"
                " property of the recordings -- read the prior draws above.")
    for line in _wrap(str(tm["note"]), 70):
        add("      %s" % line)
    if tm.get("reason"):
        for line in _wrap("derivation: %s" % tm["reason"], 70):
            add("      %s" % line)
    add("")

    add(_rule())
    add("3. CANDIDATE CELLS vs THE GO BAR")
    add(_rule())
    add("")
    if not res["cells"]:
        add("  no candidate cells in this set.")
    for cell in res["cells"]:
        add("  cell %s / %s  (%s)  clips: %s"
            % (cell.voice, cell.engine, cell.gender or "gender unknown", ", ".join(cell.tokens)))
        add("    identity (non-owner) : %s over %d score(s)"
            % (_fmt(cell.identity_mean), cell.identity_n))
        if cell.identity_excluded:
            add("    owner cells excluded : %s" % ", ".join(cell.identity_excluded))
        add("    quality              : %s   per-clip %s"
            % (_fmt(cell.quality_mean),
               ", ".join("%s=%s" % (k, _fmt(v)) for k, v in sorted(cell.per_clip_quality.items()))))
        add("    impostor identity    : all-adults %s | same-listeners %s | USED %s (%s)"
            % (_fmt(cell.impostor_mean_all), _fmt(cell.impostor_mean_restricted),
               _fmt(cell.impostor_used),
               "conservative = the higher of the two; protocol is silent here"))
        add("    margin over impostor : %s%s"
            % (_fmt(cell.margin),
               "" if cell.margin_meaningful else "   [NOT MEANINGFUL at Tier %s]" % res["tier"]))
        # C5(b): retried cells, at the point of decision.
        att = res["render_attempts"]["per_token"]
        add("    render attempts      : %s%s"
            % (", ".join("%s=%s" % (t, "?" if att.get(t) is None else att[t])
                         for t in cell.tokens),
               "" if not any((att.get(t) or 1) > 1 for t in cell.tokens)
               else "   <- a re-rendered cell is a weaker draw than a first-try one"))
        for chk in cell.checks:
            add("      [%s] %-52s %s" % ("ok" if chk.ok else "XX", chk.name, chk.detail))
        add("    CELL %s" % ("CLEARS the GO bar" if cell.clears else "does NOT clear"))
        add("")
    add("  per-engine roll-up (GO needs EVERY parent voice clear on ONE engine)")
    for engine in res["engines"]:
        st = res["engine_status"][engine]
        add("    %-16s %s   per-voice: %s"
            % (engine,
               "ALL CLEAR" if st["all_parent_voices_clear"]
               else ("ASYMMETRIC" if st["asymmetric"] else "no"),
               ", ".join("%s=%s" % (v, "clear" if ok else "no")
                         for v, ok in sorted(st["per_voice_clears"].items()))))
    add("")

    kid = res["kid"]
    add(_rule())
    add("4. CHILDREN'S FORCED CHOICE -- REPORTED BESIDE THE VERDICT, NEVER A GO CONJUNCT")
    add(_rule())
    add("")
    for line in _wrap(kid["status_note"], 74):
        add("  " + line)
    add("")
    add("  children present : %s" % (", ".join(kid["children_present"]) or "none"))
    add("  children valid   : %s" % (", ".join(kid["children_valid"]) or "none"))
    if not kid["enough_children"]:
        add("  NOTE: fewer than %d children. Reported only -- the kid criterion "
            "cannot change this verdict." % MIN_CHILDREN)
    for row in kid["per_child"]:
        add("    %-10s %s" % (row["child"], "VALID" if row["valid"] else "VOIDED"))
        for failure in row["catch_trial_failures"]:
            add("        %s" % failure)
    add("")
    for row in kid["cells"]:
        add("    %-6s / %-16s expected %-12s result %-12s (%s)"
            % (row["voice"], row["engine"], row["expected_answer"] or "n/a",
               row["result"], ", ".join(row["answers"]) or "no valid trials"))
    add("")

    add(_rule())
    add("5. DIAGNOSTICS (none of these change the verdict)")
    add(_rule())
    add("")
    diag = res["diagnostics"]
    hci = diag["human_ceiling_identity"]
    add("  HUMAN ceiling identity : %s (protocol expects >= %.1f) -> %s"
        % (_fmt(hci["value"]), hci["protocol_expectation"],
           "meets" if hci["meets"] else "BELOW the protocol ceiling"))
    for line in _wrap(hci["note"], 72):
        add("      %s" % line)
    hcq = diag["human_ceiling_quality"]
    add("  HUMAN ceiling quality  : %s (protocol expects >= %.1f) -> %s"
        % (_fmt(hcq["value"]), hcq["protocol_expectation"],
           "meets" if hcq["meets"] else "BELOW the protocol ceiling"))
    add("  adult replays used     : %d" % diag["replays_used_by_adults"])
    ra = res["render_attempts"]
    add("  render attempts        : max %s over %d clip(s); re-rendered: %s"
        % (ra["max_attempts"] if ra["max_attempts"] else "?",
           len(ra["per_token"]),
           ", ".join("%s=%d" % (t, n) for t, n in sorted(ra["retried_tokens"].items()))
           or "none (every clip passed the text gate on its first draw)"))
    if ra["tokens_without_attempt_record"]:
        add("      NO attempt count recorded for: %s -- the manifest row carries"
            % ", ".join(ra["tokens_without_attempt_record"]))
        add("      no 'attempts' field, so how many draws it took is unknown.")
    for line in _wrap(str(ra["note"]), 70):
        add("      %s" % line)
    add("")
    if diag["impostor_false_accept_ticks"]:
        add("  !! OWN-VOICE TICKED ON AN IMPOSTOR CLIP -- a direct false accept:")
        for row in diag["impostor_false_accept_ticks"]:
            add("       %s ticked own-voice on %s (impostor voice %s, identity %d)"
                % (row["listener"], row["token"], row["voice"], row["identity"]))
        add("")
    if diag["own_voice_tick_mismatches"]:
        add("  own-voice tick vs declared ownership (%d disagreement(s)):"
            % len(diag["own_voice_tick_mismatches"]))
        for row in diag["own_voice_tick_mismatches"]:
            add("       %-10s %-6s %-40s kept_in_mean=%s"
                % (row["listener"], row["token"], row["kind"], row["kept_in_mean"]))
        add("      Exclusion is by DECLARED OWNERSHIP, not by the tick: a")
        add("      tick-driven exclusion would let a listener void any cell they")
        add("      disliked, and on an IMPOSTOR clip it would delete the exact")
        add("      false-accept evidence Gate 4 exists to measure.")
        add("")
    if diag["free_text_artifact_keyword_hits"]:
        add("  free-text artifact keyword hits (ADVISORY ONLY -- to actually")
        add("  disqualify a clip, re-run with --artifact <token>):")
        for row in diag["free_text_artifact_keyword_hits"]:
            add("       %-10s %-6s %-18s %s"
                % (row["listener"], row["token"], ",".join(row["keywords"]), row["note"]))
        add("")
    if res["artifact_tokens"]:
        add("  operator-declared disqualifying artifacts: %s"
            % ", ".join(res["artifact_tokens"]))
        add("")

    add(_rule())
    add("6. PROTOCOL DIVERGENCES (canonical round-3 rules implemented here)")
    add(_rule())
    add("")
    for i, item in enumerate(PROTOCOL_DIVERGENCES, start=1):
        lines = _wrap(item, 72)
        add("  %d. %s" % (i, lines[0]))
        for line in lines[1:]:
            add("     %s" % line)
        add("")

    add(_rule())
    add("7. FULL SCORE TABLE (un-blinded)")
    add(_rule())
    add("")
    adults = [s for s in sheets if s.role == ROLE_ADULT]
    header = "  %-6s %-16s %-13s %-16s %-6s %-4s" % (
        "token", "engine", "voice", "role", "wer", "att")
    for sheet in adults:
        header += " %-11s" % sheet.listener[:11]
    add(header)
    add("  " + "-" * (len(header) - 2))
    for token in sorted(clips, key=lambda t: (clips[t].engine, clips[t].voice, clips[t].page)):
        clip = clips[token]
        line = "  %-6s %-16s %-13s %-16s %-6s %-4s" % (
            token, clip.engine, clip.voice, clip.anchor_role,
            "-" if clip.wer is None else ("%.3f" % clip.wer) + ("" if clip.wer_gated else "*"),
            "?" if clip.attempts is None else clip.attempts,
        )
        for sheet in adults:
            row = next(r for r in sheet.adult_rows if r.token == token)
            owned = clip.voice in set(sheet.owns)
            line += " %-11s" % (
                "i%d q%d%s%s" % (row.identity, row.quality,
                                 "*" if owned else "", "R" if row.replayed else "")
            )
        add(line)
    add("")
    add("  i = identity, q = quality, * = owner cell (identity excluded from the")
    add("  mean), R = replayed, wer suffix * = not bound to these bytes,")
    add("  att = render draws spent before a clip passed the text gate.")
    add("")
    add(_rule())
    add("        VERDICT: %s      (exit code %d)"
        % (dec["verdict_display"], dec["exit_code"]))
    if dec["conditional"]:
        for gate in dec["conditional_on"]:
            add("        ^ OUTSTANDING: Gate %s (%s) -- %s"
                % (gate["id"], gate["name"], gate["owner"]))
    add(_rule())
    return "\n".join(out) + "\n"


def _wrap(text: str, width: int) -> List[str]:
    words = text.split()
    lines: List[str] = []
    current = ""
    for word in words:
        if current and len(current) + 1 + len(word) > width:
            lines.append(current)
            current = word
        else:
            current = word if not current else current + " " + word
    if current:
        lines.append(current)
    return lines or [""]


def render_results_json(bundle: dict) -> dict:
    res = bundle["res"]
    dec = bundle["decision"]
    clips: Dict[str, Clip] = bundle["clips"]
    sheets: Sequence[Sheet] = bundle["sheets"]
    return {
        "schema": RESULTS_SCHEMA,
        "generated_utc": bundle["generated_utc"],
        "verdict": dec["verdict"],
        # C4: the conditionality travels WITH the verdict. A consumer that
        # reads only "verdict" still sees GO; one that reads verdict_display or
        # conditional_on sees the gate protocol section 10 pre-registered and
        # this panel did not measure.
        "verdict_display": dec["verdict_display"],
        "conditional": dec["conditional"],
        "conditional_on": dec["conditional_on"],
        "exit_code": dec["exit_code"],
        "verdict_reasons": dec["reasons"],
        "void_reasons": dec["void_reasons"],
        "go_blockers": dec["go_blockers"],
        "engine_roster": res["engines"],
        "engine_roster_caveat": dec["engine_roster_caveat"],
        "inputs": {
            "key": bundle["key_path"],
            "key_seed": bundle["key_seed"],
            "key_roster_sha8": bundle["key_roster"],
            "manifest": bundle["manifest_path"],
            "seal_version": bundle["seal_version"],
            "seal_verified": True,
            "listening_clip_bytes": bundle["clip_bytes"],
            "sheets": [str(s.path) for s in sheets],
            "material": "self-test" if res["material_selftest"] else "audition",
        },
        "impostor_tier": res["tier"],
        # C5(a) + C5(b): both numbers the round-3 read found missing.
        "impostor_tier_margin": res["tier_margin"],
        "render_attempts": res["render_attempts"],
        "gate4_available": res["gate4_available"],
        "go_capable": res["go_capable"],
        "go_capable_denied_by": res["go_capable_denied_by"],
        "go_available": dec["go_available"],
        "panel": {
            "blind_adults": [s.listener for s in res["adults"]],
            "children": [s.listener for s in res["children"]],
            "observers_excluded": [s.listener for s in res["observers"]],
            "absent": res["diagnostics"]["absent_listeners"],
            "owner_map": {s.listener: list(s.owns) for s in sheets},
        },
        "gates": [g.as_json() for g in res["gates"]],
        "group_means": {k: _r(v) for k, v in res["group_means"].items()},
        "group_tokens": res["group_tokens"],
        "cells": [c.as_json() for c in res["cells"]],
        "engine_status": res["engine_status"],
        "children_forced_choice": dict(res["kid"], is_go_conjunct=False),
        "diagnostics": res["diagnostics"],
        "protocol_divergences": list(PROTOCOL_DIVERGENCES),
        "clips": {
            token: {
                "source_file": clip.source_file,
                "engine": clip.engine,
                "voice": clip.voice,
                "page": clip.page,
                "anchor_role": clip.anchor_role,
                "gender": clip.gender,
                "sha256": clip.sha256,
                "wer": clip.wer,
                "wer_gated": clip.wer_gated,
                "wer_checks": clip.wer_checks,
                "selftest_standin": clip.standin,
                "render_attempts": clip.attempts,
            }
            for token, clip in sorted(clips.items())
        },
        "raw_scores": {
            s.listener: {
                "role": s.role,
                "blind": s.blind,
                "owns": list(s.owns),
                "rows": (
                    [
                        {
                            "token": r.token, "identity": r.identity, "quality": r.quality,
                            "own_voice": r.own_voice, "replayed": r.replayed, "note": r.note,
                        }
                        for r in s.adult_rows
                    ]
                    if s.role == ROLE_ADULT
                    else [
                        {"token": r.token, "answer": r.answer, "sure": r.sure, "note": r.note}
                        for r in s.child_rows
                    ]
                ),
            }
            for s in sheets
        },
    }


# ---------------------------------------------------------------------------
# Templates -- a blank sheet that ABORTS if it is handed in unfilled
# ---------------------------------------------------------------------------

TEMPLATE_HEAD = """# Storytime spike 2 -- SCORE SHEET for %(listener)s
# Transcribe the paper sheet into this file, then run the scorer.
# Rows are in THIS listener's play order. The warm-up is deliberately absent:
# it is never scored and a row for it is an ABORT.
#
# Every underscore below MUST be replaced. A blank cell, or a "y / n" left as
# printed, is refused -- never skipped and never read as a zero.
listener: %(listener)s
role: %(role)s
blind: yes
owns: %(owns)s
date: ____-__-__
device: kiosk iPad, SPEAKER, volume __
"""

TEMPLATE_ADULT_COLS = "# token | identity 1-5 | quality 1-5 | own y/n | replayed y/n | note\n"
TEMPLATE_CHILD_COLS = "# token | mommy/daddy/robot/somebody-else | sure y/n | note\n"


def emit_templates(key_doc: dict, key_path: Path, out_dir: Path, force: bool) -> List[Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    written: List[Path] = []
    for listener in [str(n) for n in key_doc["listeners"]]:
        order = [t for t in key_doc["orders"][listener] if t != WARMUP_LABEL]
        is_child = listener.lower().startswith("child")
        path = out_dir / ("SCORES-%s.txt" % listener)
        if path.exists() and not force:
            raise ScoreError(
                "refusing to overwrite %s. A filled sheet is irreplaceable -- it "
                "is the only record of what a listener wrote. Move it aside or "
                "pass --force." % path
            )
        body = TEMPLATE_HEAD % {
            "listener": listener,
            "role": ROLE_CHILD if is_child else ROLE_ADULT,
            "owns": "none" if is_child else "FILL-IN-VOICE-IDS-OR-none",
        }
        if is_child:
            body += TEMPLATE_CHILD_COLS
            body += "".join("%s | ______ | _ |\n" % t for t in order)
        else:
            body += TEMPLATE_ADULT_COLS
            body += "".join("%s | _ | _ | _ | _ |\n" % t for t in order)
        path.write_text(body, encoding="ascii", newline="\r\n")
        written.append(path)
    return written


# ---------------------------------------------------------------------------
# Top-level scoring run
# ---------------------------------------------------------------------------


def now_utc() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def run_scoring(
    key_path: Path,
    sheets_dir: Path,
    manifest_override,
    absent: Sequence[str],
    artifacts: Sequence[str],
    allow_selftest: bool,
    verify_clips: bool = True,
) -> dict:
    """Parse, verify, score, decide. Raises ScoreError for any refused input."""
    drv = driver_module()
    key_path = Path(key_path).resolve()
    key_doc = load_key(key_path)
    manifest_path = resolve_manifest_path(key_doc, key_path, manifest_override)
    manifest_doc = load_manifest(manifest_path)
    verify_key_binds_manifest(key_doc, key_path, manifest_doc, manifest_path)
    clips = build_clips(key_doc, key_path, manifest_doc, manifest_path)
    clip_bytes = verify_listening_clips(key_doc, clips, verify_clips)
    sheets = load_sheets(Path(sheets_dir).resolve())
    verify_roster(key_doc, key_path, clips, sheets, absent)

    material_selftest = bool(
        key_doc.get("self_test")
        or str(manifest_doc.get("mode", "")).strip().lower() in ("self-test", "selftest")
        or any(c.standin for c in clips.values())
    )
    if material_selftest and not allow_selftest:
        raise ScoreError(
            "this listening set is SELF-TEST material (KEY.self_test=%r, "
            "manifest.mode=%r, %d stand-in clip(s)).\n"
            "  Its 'parent' clips are synthetic stand-ins, so any verdict about "
            "them is a verdict about a voice nobody in this family has.\n"
            "  Pass --allow-selftest-material to exercise the scorer against it; "
            "the verdict is then forced to VOID and stamped as self-test."
            % (
                key_doc.get("self_test"),
                manifest_doc.get("mode"),
                sum(1 for c in clips.values() if c.standin),
            )
        )

    res = score_panel(
        key_doc, key_path, manifest_doc, manifest_path, clips, sheets,
        absent, artifacts, allow_selftest,
    )
    decision = decide(res)
    return {
        "res": res,
        "decision": decision,
        "clips": clips,
        "sheets": sheets,
        "generated_utc": now_utc(),
        "key_path": str(key_path),
        "key_seed": key_doc.get("seed"),
        "key_roster": key_doc.get("roster_sha8"),
        "manifest_path": str(manifest_path),
        "seal_version": str(manifest_doc.get("seal_version") or drv.SEAL_VERSION),
        "clip_bytes": clip_bytes,
    }


# ---------------------------------------------------------------------------
# CALIBRATION -- fixtures whose verdicts are known, per measurement-validity
# ---------------------------------------------------------------------------
# A scorer nobody has calibrated is exactly the instrument this whole harness
# refuses to trust elsewhere.  These fixtures are the known-good and
# known-garbage anchors for the scorer ITSELF: one score set that must yield
# GO, one that must yield NO-GO, one that must yield VOID for each of the four
# validity gates, one that must yield RETRY, and two Tier-C panels proving that
# an uncalibrated identity axis cannot bank a GO.  The malformed-input fixtures
# prove the refusals are real and not aspirational prose, and the N3 boundary
# fixtures prove each decision constant is a THRESHOLD and not merely a
# direction.  Counts are printed by --self-test rather than asserted here, so
# this comment cannot drift as fixtures are added.

FIXTURE_ROSTER = (
    # file, engine, voice, page, anchor_role, gender
    ("chatterbox_nano_mom_p1.wav", "chatterbox_nano", "mom", "p1", "candidate", "female"),
    ("chatterbox_nano_mom_p2.wav", "chatterbox_nano", "mom", "p2", "candidate", "female"),
    ("chatterbox_nano_dad_p1.wav", "chatterbox_nano", "dad", "p1", "candidate", "male"),
    ("chatterbox_nano_dad_p2.wav", "chatterbox_nano", "dad", "p2", "candidate", "male"),
    ("chatterbox_nano_impostor_mom_p1.wav", "chatterbox_nano", "impostor_mom", "p1",
     "anchor_impostor", "female"),
    ("chatterbox_nano_impostor_dad_p2.wav", "chatterbox_nano", "impostor_dad", "p2",
     "anchor_impostor", "male"),
    ("kokoro_p1.wav", "kokoro", "af_heart", "p1", "anchor_good", "female"),
    ("kokoro_p2.wav", "kokoro", "af_heart", "p2", "anchor_good", "female"),
    ("lofi_p1.wav", "lofi", "af_heart", "p1", "anchor_garbage", "female"),
    ("lofi_p2.wav", "lofi", "af_heart", "p2", "anchor_garbage", "female"),
    ("human_mom_p1.wav", "human", "mom", "p1", "anchor_good", "female"),
    ("human_mom_p2.wav", "human", "mom", "p2", "anchor_good", "female"),
    ("human_dad_p1.wav", "human", "dad", "p1", "anchor_good", "male"),
    ("human_dad_p2.wav", "human", "dad", "p2", "anchor_good", "male"),
)
FIXTURE_LISTENERS = ("parent-A", "parent-B", "child-A", "child-B")
FIXTURE_OWNS = {"parent-A": "mom", "parent-B": "dad", "child-A": "none", "child-B": "none"}
FIXTURE_SEED = 20260901


def _fixture_token(index: int) -> str:
    return "t%03d" % index


def _fixture_bytes(name: str) -> bytes:
    """Deterministic stand-in clip content. The fixtures never decode audio --
    they exercise the token -> bytes binding, which is a hash comparison."""
    return ("FIXTURE-CLIP:" + name + "\n").encode("ascii") * 64


def _fixture_digest(name: str) -> str:
    return hashlib.sha256(_fixture_bytes(name)).hexdigest()


def _group_of(engine: str, anchor_role: str, voice: str) -> str:
    if anchor_role == "anchor_impostor":
        return "impostor"
    if engine == ENGINE_KOKORO:
        return "kokoro"
    if engine == ENGINE_LOFI:
        return "lofi"
    if engine == ENGINE_HUMAN:
        return "human"
    return "cand:%s" % voice


def _profile_score(profile: dict, axis: str, name: str, group: str, voice: str,
                   listener: str) -> int:
    """One listener's score for one clip.

    Three levels of override, narrowest first:

    * ``by_file_listener`` -- axis -> ROSTER FILE NAME -> listener -> score.
      The finest grain there is, and the only one that can move a SINGLE clip
      inside a cell or a single anchor inside a group.  Round-4 finding 2
      needed exactly this: a group-wide table cannot put a cell's worst clip
      below GO_MIN_CLIP_QUALITY while its mean stays above GO_MIN_QUALITY,
      and it cannot move lofi_p2 without also moving kokoro (both are voice
      ``af_heart``), so no fixture could sit just under GATE1_MIN_DELTA.
    * ``by_voice_listener`` -- axis -> voice -> listener -> score.
    * the group table (``i`` / ``q``).

    All three exist so a fixture can pin ONE constant at a time: with only
    group-wide scores, the round-3 no_go fixture failed the identity conjunct
    AND the impostor-margin conjunct simultaneously, so loosening either
    constant alone left the self-test green (finding 4d).
    """
    by_file = ((profile.get("by_file_listener") or {}).get(axis) or {}).get(name)
    if isinstance(by_file, dict) and listener in by_file:
        return int(by_file[listener])
    override = ((profile.get("by_voice_listener") or {}).get(axis) or {}).get(voice)
    if isinstance(override, dict) and listener in override:
        return int(override[listener])
    table = profile[axis]
    if group.startswith("cand:"):
        return int(table["cand"][group.split(":", 1)[1]])
    return int(table[group])


def build_fixture(root: Path, profile: dict) -> Tuple[Path, Path, Path]:
    """Write a complete fixture panel. Returns (key_path, manifest_path, sheets)."""
    drv = driver_module()
    render_dir = root / "src"
    key_dir = root / "key"
    sheets_dir = root / "scores"
    listening_dir = root / "clips"
    for path in (render_dir, key_dir, sheets_dir, listening_dir):
        path.mkdir(parents=True, exist_ok=True)

    tier = profile.get("tier", drv.TIER_B)
    self_test_material = bool(profile.get("selftest_material"))
    mode = profile.get("mode", "self-test" if self_test_material else "audition")
    attempts_map = profile.get("attempts") or {}
    # ``drop_clips`` renders a SHORT roster. GO_MIN_CLIPS_PER_CELL cannot be
    # pinned any other way: it counts the clips in a cell, and every other
    # fixture ships the full two-clips-per-cell roster, so loosening it from 2
    # to 1 changed no fixture's verdict (round-4 finding 2).
    drop = {str(x) for x in (profile.get("drop_clips") or ())}
    unknown_drop = sorted(drop - {r[0] for r in FIXTURE_ROSTER})
    if unknown_drop:
        raise ScoreError(
            "fixture drop_clips names file(s) not in FIXTURE_ROSTER: %s. A "
            "mistyped drop silently restores the full roster, and the fixture "
            "would then pin nothing." % ", ".join(unknown_drop)
        )
    roster = tuple(r for r in FIXTURE_ROSTER if r[0] not in drop)
    rows = []
    tokens: Dict[str, str] = {}
    for i, (name, engine, voice, page, role, gender) in enumerate(roster):
        tokens[name] = _fixture_token(i)
        rows.append(
            {
                "file": name,
                "engine": engine,
                "voice": voice,
                "page": page,
                "anchor_role": role,
                "gender": gender,
                "source": "render",
                "sha256": _fixture_digest(name),
                "duration_sec": 30.0,
                "loudnorm": "I=-16:TP=-1.5",
                "noise_floor_p1_dbfs": -62.0,
                "noise_floor_p10_dbfs": -55.0,
                "wer": 0.0,
                "wer_gated": True,
                "wer_gate": "render",
                "wer_checks": {"repeat_ngram": False, "unmatched_span": False},
                "selftest_standin": self_test_material and role == "candidate",
                "attempts": int(attempts_map.get(name, 1)),
            }
        )
    default_go_capable = tier in (drv.TIER_A, drv.TIER_B)
    manifest = {
        "source": "scripts/storytime_spike2_score.py --self-test FIXTURE",
        "mode": mode,
        "seed": FIXTURE_SEED,
        "impostor_tier": tier,
        "impostor_tier_detail": {
            "reason": "FIXTURE: tier asserted by the calibration harness, not measured",
            "gating_statistic": "p1",
            "worst_delta_db": 2.0 if tier != drv.TIER_C else 25.8,
            "worst_delta_p1_db": 2.0 if tier != drv.TIER_C else 25.8,
            "worst_delta_p10_db": 18.4,
            "tolerance_db": 6.0,
            "per_clip": [],
        },
        "gate4_valid": tier in (drv.TIER_A, drv.TIER_B),
        "go_capable": bool(profile.get("go_capable", default_go_capable)),
        "engines": ["chatterbox_nano"],
        "parent_voices": list(profile.get("parent_voices", ["dad", "mom"])),
        "seal_version": drv.SEAL_VERSION,
        "seal_fields": list(drv.SEAL_FIELDS),
        "seal_toplevel_fields": list(drv.SEAL_TOPLEVEL_FIELDS),
        "clips": rows,
    }
    # seal-v2: computed over the DOC, so the fixture's own impostor_tier,
    # gate4_valid, go_capable, parent_voices, mode, engines and seed are inside
    # the digest exactly as a real run's are. The forgery fixtures below rely
    # on that: editing any of them must break this seal.
    manifest["seal"] = drv.compute_seal(rows, manifest)
    manifest_path = render_dir / "manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")

    order = [tokens[r[0]] for r in roster]
    orders = {}
    for i, listener in enumerate(FIXTURE_LISTENERS):
        rotated = order[i:] + order[:i]
        orders[listener] = [WARMUP_LABEL] + rotated
    key = {
        "schema": KEY_SCHEMA,
        "created_utc": "2026-09-01T00:00:00Z",
        "seed": FIXTURE_SEED,
        "roster_sha8": "f1x7ur3",
        "self_test": self_test_material,
        "manifest_mode": mode,
        # C1: the packager records the seal of the manifest it verified and the
        # tier it RE-DERIVED from the audio. Both are cross-checked by the
        # scorer, so a KEY packaged from a different run of the same roster is
        # an ABORT rather than a silent re-attribution.
        "manifest_seal": manifest["seal"],
        "manifest_seal_version": drv.SEAL_VERSION,
        "impostor_tier": tier,
        "gate4_valid": manifest["gate4_valid"],
        "go_capable": manifest["go_capable"],
        "label_style": "token",
        "render_dir": str(render_dir),
        "listening_dir": str(root / "clips"),
        "listeners": list(FIXTURE_LISTENERS),
        "orders": orders,
        "warmup": {"file": "warmup.wav", "scored": False},
        "n_clips_scored": len(roster),
        "labels": {
            tokens[name]: {
                "voice": voice,
                "engine": engine,
                "anchor_role": role,
                "page": page,
                "selftest_standin": self_test_material and role == "candidate",
                "source_file": name,
                "provenance": "manifest",
                "sha256": _fixture_digest(name),
                "format": "24000 Hz, 1 ch, 16-bit, NONE, 30.00 s",
                "play_order": {
                    listener: orders[listener].index(tokens[name])
                    for listener in FIXTURE_LISTENERS
                },
            }
            for (name, engine, voice, page, role, gender) in roster
        },
    }
    key_path = key_dir / ("KEY-%d-f1x7ur3.json" % FIXTURE_SEED)
    key_path.write_text(json.dumps(key, indent=2, sort_keys=True), encoding="ascii")

    # The listening dir the panel would have played from. Writing it means every
    # fixture also exercises the token -> bytes re-derivation, not just the
    # KEY/manifest digest cross-check.
    for name, _e, _v, _p, _r, _g in roster:
        (listening_dir / ("%s.wav" % tokens[name])).write_bytes(_fixture_bytes(name))

    kids_correct = bool(profile.get("kids_correct", True))
    omit = set(profile.get("omit_sheets") or ())
    for listener in FIXTURE_LISTENERS:
        if listener in omit:
            continue  # declared --absent by the fixture's own run args
        is_child = listener.startswith("child")
        lines = [
            "listener: %s" % listener,
            "role: %s" % (ROLE_CHILD if is_child else ROLE_ADULT),
            "blind: yes",
            "owns: %s" % FIXTURE_OWNS[listener],
        ]
        owns = () if FIXTURE_OWNS[listener] == "none" else (FIXTURE_OWNS[listener],)
        for name, engine, voice, _page, role, gender in roster:
            token = tokens[name]
            group = _group_of(engine, role, voice)
            if is_child:
                if role == "anchor_impostor":
                    answer = ANSWER_ROBOT
                elif engine == ENGINE_HUMAN:
                    answer = ANSWER_MOMMY if gender == "female" else ANSWER_DADDY
                elif role == "candidate":
                    answer = (
                        (ANSWER_MOMMY if gender == "female" else ANSWER_DADDY)
                        if kids_correct
                        else ANSWER_ROBOT
                    )
                else:
                    answer = ANSWER_ROBOT
                lines.append("%s | %s | y |" % (token, answer))
            else:
                lines.append(
                    "%s | %d | %d | %s | n |"
                    % (
                        token,
                        _profile_score(profile, "i", name, group, voice, listener),
                        _profile_score(profile, "q", name, group, voice, listener),
                        "y" if voice in owns else "n",
                    )
                )
        (sheets_dir / ("SCORES-%s.txt" % listener)).write_text(
            "\n".join(lines) + "\n", encoding="ascii", newline="\r\n"
        )
    return key_path, manifest_path, sheets_dir


# Each profile is a complete panel. i = identity 1-5, q = quality 1-5.
FIXTURE_PROFILES: Dict[str, dict] = {
    "go": {
        "tier": "B",
        "i": {"human": 5, "kokoro": 1, "lofi": 1, "impostor": 2, "cand": {"mom": 4, "dad": 4}},
        "q": {"human": 5, "kokoro": 4, "lofi": 2, "impostor": 4, "cand": {"mom": 4, "dad": 4}},
        "kids_correct": True,
    },
    "no_go": {
        "tier": "B",
        "i": {"human": 5, "kokoro": 1, "lofi": 1, "impostor": 2, "cand": {"mom": 2, "dad": 2}},
        "q": {"human": 5, "kokoro": 4, "lofi": 2, "impostor": 4, "cand": {"mom": 4, "dad": 4}},
        "kids_correct": False,
    },
    "void_gate1": {
        "tier": "B",
        "i": {"human": 5, "kokoro": 1, "lofi": 1, "impostor": 2, "cand": {"mom": 4, "dad": 4}},
        "q": {"human": 5, "kokoro": 3, "lofi": 3, "impostor": 3, "cand": {"mom": 4, "dad": 4}},
        "kids_correct": True,
    },
    "void_gate2": {
        "tier": "B",
        "i": {"human": 3, "kokoro": 2, "lofi": 2, "impostor": 2, "cand": {"mom": 4, "dad": 4}},
        "q": {"human": 5, "kokoro": 4, "lofi": 2, "impostor": 4, "cand": {"mom": 4, "dad": 4}},
        "kids_correct": True,
    },
    "void_gate3": {
        "tier": "B",
        "i": {"human": 5, "kokoro": 1, "lofi": 1, "impostor": 2, "cand": {"mom": 4, "dad": 4}},
        "q": {"human": 2, "kokoro": 5, "lofi": 3, "impostor": 4, "cand": {"mom": 4, "dad": 4}},
        "kids_correct": True,
    },
    "void_gate4": {
        "tier": "B",
        "i": {"human": 5, "kokoro": 1, "lofi": 1, "impostor": 4, "cand": {"mom": 4, "dad": 4}},
        "q": {"human": 5, "kokoro": 4, "lofi": 2, "impostor": 4, "cand": {"mom": 4, "dad": 4}},
        "kids_correct": True,
    },
    "retry_asymmetry": {
        "tier": "B",
        "i": {"human": 5, "kokoro": 1, "lofi": 1, "impostor": 2, "cand": {"mom": 4, "dad": 2}},
        "q": {"human": 5, "kokoro": 4, "lofi": 2, "impostor": 4, "cand": {"mom": 4, "dad": 4}},
        "kids_correct": True,
    },
    "tier_c_blocks_go": {
        "tier": "C",
        "i": {"human": 5, "kokoro": 1, "lofi": 1, "impostor": 1, "cand": {"mom": 4, "dad": 4}},
        "q": {"human": 5, "kokoro": 4, "lofi": 2, "impostor": 4, "cand": {"mom": 4, "dad": 4}},
        "kids_correct": True,
    },
    "tier_c_no_go": {
        "tier": "C",
        "i": {"human": 5, "kokoro": 1, "lofi": 1, "impostor": 1, "cand": {"mom": 2, "dad": 2}},
        "q": {"human": 5, "kokoro": 4, "lofi": 2, "impostor": 4, "cand": {"mom": 4, "dad": 4}},
        "kids_correct": True,
    },
    # --- C3: one fixture per GO-bar constant, each failing exactly ONE --------
    # Round-3 finding 4d: `no_go` above fails the identity conjunct AND the
    # impostor-margin conjunct at once, so GO_MIN_IDENTITY 4.0 -> 1.0 and
    # GO_MIN_IMPOSTOR_MARGIN 1.5 -> 0.0 both left the self-test GREEN. A
    # constant nothing pins is a constant anyone can loosen. These two isolate
    # them: each clears every other conjunct.
    "no_go_identity_only": {
        # candidate identity 3.0 < 4.0 FAILS; margin 3.0 - 1.0 = 2.0 >= 1.5 passes.
        # Loosening GO_MIN_IDENTITY below 3.0 turns this fixture GO.
        "tier": "B",
        "i": {"human": 5, "kokoro": 1, "lofi": 1, "impostor": 1, "cand": {"mom": 3, "dad": 3}},
        "q": {"human": 5, "kokoro": 4, "lofi": 2, "impostor": 4, "cand": {"mom": 4, "dad": 4}},
        "kids_correct": True,
    },
    "no_go_margin_only": {
        # candidate identity 4.0 >= 4.0 passes; the impostor is rated 4 by the
        # very listener whose scores that cell uses (owner-excluded), so the
        # margin is 0.0 < 1.5 and FAILS. Gate 4's mean over ALL adults and both
        # impostor clips is (1+4+4+1)/4 = 2.5 <= 2.5, so Gate 4 still PASSES and
        # the panel is not VOID -- the only failing thing is the margin.
        # Loosening GO_MIN_IMPOSTOR_MARGIN to 0.0 turns this fixture GO.
        "tier": "B",
        "i": {"human": 5, "kokoro": 1, "lofi": 1, "impostor": 1, "cand": {"mom": 4, "dad": 4}},
        "q": {"human": 5, "kokoro": 4, "lofi": 2, "impostor": 4, "cand": {"mom": 4, "dad": 4}},
        "by_voice_listener": {
            "i": {
                "impostor_mom": {"parent-A": 1, "parent-B": 4},
                "impostor_dad": {"parent-A": 4, "parent-B": 1},
            }
        },
        "kids_correct": True,
    },
    "one_adult_void": {
        # GO-shaped scores, but parent-B never hands in a sheet and is declared
        # --absent. One blind adult means at least one voice has no non-owner
        # scorer at all. Raising MIN_BLIND_ADULTS' floor away from 2 turns this
        # fixture into a RETRY (mom has no non-owner identity score, dad clears).
        "tier": "B",
        "i": {"human": 5, "kokoro": 1, "lofi": 1, "impostor": 2, "cand": {"mom": 4, "dad": 4}},
        "q": {"human": 5, "kokoro": 4, "lofi": 2, "impostor": 4, "cand": {"mom": 4, "dad": 4}},
        "kids_correct": True,
        "omit_sheets": ("parent-B",),
        "absent": ("parent-B",),
    },
    "selftest_material_void": {
        # GO-shaped scores on SELF-TEST material. go_capable is left TRUE on
        # purpose so the ONLY thing forcing VOID is the self-test-material rule
        # -- otherwise deleting that rule would still VOID via go_capable and
        # the fixture would pin nothing (round-3 finding 4d, last row).
        "tier": "B",
        "selftest_material": True,
        "go_capable": True,
        "allow_selftest": True,
        "i": {"human": 5, "kokoro": 1, "lofi": 1, "impostor": 2, "cand": {"mom": 4, "dad": 4}},
        "q": {"human": 5, "kokoro": 4, "lofi": 2, "impostor": 4, "cand": {"mom": 4, "dad": 4}},
        "kids_correct": True,
    },
    "go_capable_false_void": {
        # GO-shaped scores, Tier B, audition material -- and a manifest that
        # says in its own SEALED record that this set cannot license a GO.
        # Round-3: the scorer read that field and ignored it, returning GO at
        # exit 0. Honouring a restriction is always safe; ignoring one is not.
        "tier": "B",
        "go_capable": False,
        "i": {"human": 5, "kokoro": 1, "lofi": 1, "impostor": 2, "cand": {"mom": 4, "dad": 4}},
        "q": {"human": 5, "kokoro": 4, "lofi": 2, "impostor": 4, "cand": {"mom": 4, "dad": 4}},
        "kids_correct": True,
    },
    # --- N3: one BOUNDARY fixture per still-unpinned decision constant ------
    # Round-4 finding 2: thirteen decision constants were mutated one at a
    # time and SIX survived the self-test at exit 0, every one of them in the
    # LOOSENING direction -- GATE1_MIN_DELTA 1.5 -> 0.1, GO_MIN_QUALITY
    # 3.5 -> 1.0, GO_MIN_CLIP_QUALITY 3.0 -> 0.5, GO_MAX_BELOW_KOKORO_QUALITY
    # 1.0 -> 9.0, GO_MIN_CLIPS_PER_CELL 2 -> 1, MIN_CHILDREN 2 -> 1.
    #
    # The verifier localised the cause exactly: GATE1_MIN_DELTA and
    # GO_MIN_QUALITY ARE caught when TIGHTENED (to 10.0 / 4.9), which proves
    # every fixture sat far on the PASSING side and none sat just below a
    # threshold. Direction was exercised; STRICTNESS was not. A constant
    # nothing pins is a constant anyone can loosen, and every one of these
    # loosenings makes a GO cheaper.
    #
    # Each fixture below sits a fraction on the FAILING side of exactly ONE
    # constant and clears every other conjunct, so loosening that constant to
    # the value named above flips the fixture to GO and turns the self-test
    # red. Each is named after the constant it pins, and
    # FIXTURE_EXPECT_FAILING_CHECK enforces the "exactly one" half: a fixture
    # that fails two conjuncts stays red when either is loosened and therefore
    # pins neither (that is round-3 finding 4d, re-learned).
    "gate1_delta_boundary": {
        # GATE1_MIN_DELTA (1.5). quality(KOKORO) 4.0 - quality(LOFI) 2.75 =
        # 1.25 -- a quarter point under the threshold -- so Gate 1 FAILS and
        # the panel is VOID with every candidate cell otherwise clearing.
        # void_gate1 above sits at delta 0.0, which still fails a loosened 0.1
        # threshold; that is exactly why it caught nothing. Loosening
        # GATE1_MIN_DELTA to anything <= 1.25 turns this VOID into a GO.
        # The per-FILE override is required, not stylistic: kokoro and lofi
        # share the voice id af_heart, so a by_voice override would move both
        # sides of the gate at once.
        "tier": "B",
        "i": {"human": 5, "kokoro": 1, "lofi": 1, "impostor": 2, "cand": {"mom": 4, "dad": 4}},
        "q": {"human": 5, "kokoro": 4, "lofi": 3, "impostor": 4, "cand": {"mom": 4, "dad": 4}},
        "by_file_listener": {"q": {"lofi_p2.wav": {"parent-A": 3, "parent-B": 2}}},
        "kids_correct": True,
    },
    "go_quality_boundary": {
        # GO_MIN_QUALITY (3.5). Each candidate cell means 3.25 -- a quarter
        # point under the bar -- while its worst clip is exactly 3.0 (clears
        # GO_MIN_CLIP_QUALITY) and the KOKORO floor is exactly 3.0 (clears
        # GO_MAX_BELOW_KOKORO_QUALITY). Identity 4.0 and margin 2.0 clear too,
        # so the ONLY failing conjunct is the mean. Loosening GO_MIN_QUALITY
        # to 1.0 turns this NO-GO into a GO.
        "tier": "B",
        "i": {"human": 5, "kokoro": 1, "lofi": 1, "impostor": 2, "cand": {"mom": 4, "dad": 4}},
        "q": {"human": 5, "kokoro": 4, "lofi": 2, "impostor": 4, "cand": {"mom": 3, "dad": 3}},
        "by_file_listener": {
            "q": {
                "chatterbox_nano_mom_p1.wav": {"parent-A": 3, "parent-B": 4},
                "chatterbox_nano_dad_p1.wav": {"parent-A": 3, "parent-B": 4},
            }
        },
        "kids_correct": True,
    },
    "go_clip_quality_boundary": {
        # GO_MIN_CLIP_QUALITY (3.0). One clip per cell means 2.5, the other
        # 4.5, so the cell mean lands exactly on GO_MIN_QUALITY (3.5) and
        # exactly on the KOKORO floor -- both clear -- while the worst clip
        # sits half a point under the per-clip floor. This is the conjunct
        # that exists to stop a cell averaging over one unusable render.
        # Loosening GO_MIN_CLIP_QUALITY to 0.5 turns this NO-GO into a GO.
        "tier": "B",
        "i": {"human": 5, "kokoro": 1, "lofi": 1, "impostor": 2, "cand": {"mom": 4, "dad": 4}},
        "q": {"human": 5, "kokoro": 4, "lofi": 2, "impostor": 4, "cand": {"mom": 4, "dad": 4}},
        "by_file_listener": {
            "q": {
                "chatterbox_nano_mom_p1.wav": {"parent-A": 2, "parent-B": 3},
                "chatterbox_nano_mom_p2.wav": {"parent-A": 4, "parent-B": 5},
                "chatterbox_nano_dad_p1.wav": {"parent-A": 2, "parent-B": 3},
                "chatterbox_nano_dad_p2.wav": {"parent-A": 4, "parent-B": 5},
            }
        },
        "kids_correct": True,
    },
    "go_kokoro_gap_boundary": {
        # GO_MAX_BELOW_KOKORO_QUALITY (1.0). KOKORO means 5.0, so the floor is
        # 4.0; each candidate cell means 3.75 -- a quarter point under it --
        # while clearing GO_MIN_QUALITY (3.75 >= 3.5) and GO_MIN_CLIP_QUALITY
        # (worst clip 3.5). This is the conjunct that stops a GO being banked
        # on a clone the panel rated well below the off-the-shelf engine it
        # would replace. Loosening it to 9.0 turns this NO-GO into a GO.
        "tier": "B",
        "i": {"human": 5, "kokoro": 1, "lofi": 1, "impostor": 2, "cand": {"mom": 4, "dad": 4}},
        "q": {"human": 5, "kokoro": 5, "lofi": 2, "impostor": 4, "cand": {"mom": 4, "dad": 4}},
        "by_file_listener": {
            "q": {
                "chatterbox_nano_mom_p1.wav": {"parent-A": 3, "parent-B": 4},
                "chatterbox_nano_dad_p1.wav": {"parent-A": 3, "parent-B": 4},
            }
        },
        "kids_correct": True,
    },
    "go_clips_per_cell_boundary": {
        # GO_MIN_CLIPS_PER_CELL (2). GO-shaped scores on a roster where each
        # candidate cell holds ONE clip instead of two, so every cell fails
        # the clip-count conjunct and nothing else. The failure is INPUT-class,
        # so the verdict is RETRY ("the failure is the input, not the engine"),
        # which is the correct reading: a one-clip cell is a page the panel
        # never heard, not evidence about the engine. Loosening
        # GO_MIN_CLIPS_PER_CELL to 1 turns this RETRY into a GO -- a GO stated
        # over a single page per voice.
        "tier": "B",
        "drop_clips": ("chatterbox_nano_mom_p2.wav", "chatterbox_nano_dad_p1.wav"),
        "i": {"human": 5, "kokoro": 1, "lofi": 1, "impostor": 2, "cand": {"mom": 4, "dad": 4}},
        "q": {"human": 5, "kokoro": 4, "lofi": 2, "impostor": 4, "cand": {"mom": 4, "dad": 4}},
        "kids_correct": True,
    },
    "min_children_boundary": {
        # MIN_CHILDREN (2). One child hands in a sheet; the other is declared
        # --absent. MIN_CHILDREN is the ONE constant here that is not
        # verdict-bearing by design -- the kid forced choice is reported beside
        # the verdict and never inside it -- so the only thing it can move is
        # the under-strength-panel disclosure, and the only honest pin is the
        # printed NOTE itself (FIXTURE_EXPECT_REPORT_NEEDLE). Loosening
        # MIN_CHILDREN to 1 silently deletes that line from the report of a
        # one-child panel; tightening it to 3 changes its wording. Both are
        # caught. The verdict stays GO either way, and that is stated rather
        # than hidden: this fixture pins a DISCLOSURE, not a decision.
        "tier": "B",
        "omit_sheets": ("child-B",),
        "absent": ("child-B",),
        "i": {"human": 5, "kokoro": 1, "lofi": 1, "impostor": 2, "cand": {"mom": 4, "dad": 4}},
        "q": {"human": 5, "kokoro": 4, "lofi": 2, "impostor": 4, "cand": {"mom": 4, "dad": 4}},
        "kids_correct": True,
    },
}
# The GO fixture spends a re-render so the C5 attempt reporting is exercised by
# a fixture rather than only by prose.
FIXTURE_PROFILES["go"]["attempts"] = {"chatterbox_nano_mom_p2.wav": 3}

# fixture -> (expected verdict, expected FAILED/UNAVAILABLE gate numbers)
FIXTURE_EXPECT: Dict[str, Tuple[str, Tuple[int, ...]]] = {
    "go": (VERDICT_GO, ()),
    "no_go": (VERDICT_NO_GO, ()),
    "void_gate1": (VERDICT_VOID, (1,)),
    "void_gate2": (VERDICT_VOID, (2,)),
    "void_gate3": (VERDICT_VOID, (3,)),
    "void_gate4": (VERDICT_VOID, (4,)),
    "retry_asymmetry": (VERDICT_RETRY, ()),
    "tier_c_blocks_go": (VERDICT_VOID, ()),
    "tier_c_no_go": (VERDICT_NO_GO, ()),
    "no_go_identity_only": (VERDICT_NO_GO, ()),
    "no_go_margin_only": (VERDICT_NO_GO, ()),
    "one_adult_void": (VERDICT_VOID, ()),
    "selftest_material_void": (VERDICT_VOID, ()),
    "go_capable_false_void": (VERDICT_VOID, ()),
    # N3 boundary fixtures -- see the block comment in FIXTURE_PROFILES.
    "gate1_delta_boundary": (VERDICT_VOID, (1,)),
    "go_quality_boundary": (VERDICT_NO_GO, ()),
    "go_clip_quality_boundary": (VERDICT_NO_GO, ()),
    "go_kokoro_gap_boundary": (VERDICT_NO_GO, ()),
    "go_clips_per_cell_boundary": (VERDICT_RETRY, ()),
    "min_children_boundary": (VERDICT_GO, ()),
}

# A fixture's VOID must come from the rule it was built to pin, not from some
# other rule that happens to also fire. Each entry is a substring that MUST
# appear in that fixture's void_reasons; without this, deleting the pinned rule
# could leave the fixture green because a different rule caught it.
FIXTURE_VOID_REASON_NEEDLE: Dict[str, str] = {
    "one_adult_void": "blind adult(s), minimum",
    "selftest_material_void": "the material is SELF-TEST",
    "go_capable_false_void": "go_capable=false",
    "tier_c_blocks_go": "GO-SHAPED RESULT",
    "gate1_delta_boundary": "validity gate 1 FAILED",
}


# N3: which GO conjunct each fixture is allowed to fail, as a substring of the
# check name. The empty string means "no candidate cell may fail ANY conjunct".
#
# This is the half of a boundary fixture that makes it a pin. A fixture sitting
# under GO_MIN_QUALITY *and* under GO_MIN_CLIP_QUALITY stays NO-GO when either
# constant is loosened, so it pins neither -- which is exactly how
# GO_MIN_IDENTITY and GO_MIN_IMPOSTOR_MARGIN both survived round 3 behind a
# single `no_go` fixture that failed them together.
FIXTURE_EXPECT_FAILING_CHECK: Dict[str, str] = {
    "go": "",
    "gate1_delta_boundary": "",
    "min_children_boundary": "",
    "go_quality_boundary": "adult mean quality >=",
    "go_clip_quality_boundary": "no single clip below",
    "go_kokoro_gap_boundary": "quality >= quality(KOKORO)",
    "go_clips_per_cell_boundary": "clips in the cell",
}

# N3: a line the rendered report MUST carry. Used for a constant that governs a
# printed DISCLOSURE rather than a verdict, where no score set can pin it.
FIXTURE_EXPECT_REPORT_NEEDLE: Dict[str, str] = {
    "min_children_boundary": "fewer than 2 children",
}


def _mutate_unfilled(root: Path) -> None:
    path = root / "scores" / "SCORES-parent-A.txt"
    text = path.read_text(encoding="ascii")
    lines = text.splitlines()
    for i, line in enumerate(lines):
        if "|" in line:
            parts = line.split("|")
            parts[1] = " _ "
            lines[i] = "|".join(parts)
            break
    path.write_text("\n".join(lines) + "\n", encoding="ascii")


def _mutate_untick(root: Path) -> None:
    path = root / "scores" / "SCORES-parent-B.txt"
    lines = path.read_text(encoding="ascii").splitlines()
    for i, line in enumerate(lines):
        if "|" in line:
            parts = line.split("|")
            parts[3] = " y / n "
            lines[i] = "|".join(parts)
            break
    path.write_text("\n".join(lines) + "\n", encoding="ascii")


def _mutate_missing_row(root: Path) -> None:
    path = root / "scores" / "SCORES-parent-A.txt"
    lines = path.read_text(encoding="ascii").splitlines()
    for i, line in enumerate(lines):
        if "|" in line:
            del lines[i]
            break
    path.write_text("\n".join(lines) + "\n", encoding="ascii")


def _mutate_duplicate_row(root: Path) -> None:
    path = root / "scores" / "SCORES-parent-A.txt"
    lines = path.read_text(encoding="ascii").splitlines()
    for i, line in enumerate(lines):
        if "|" in line:
            lines.insert(i + 1, line)
            break
    path.write_text("\n".join(lines) + "\n", encoding="ascii")


def _mutate_unknown_token(root: Path) -> None:
    path = root / "scores" / "SCORES-parent-A.txt"
    text = path.read_text(encoding="ascii")
    path.write_text(text + "zzzz | 4 | 4 | n | n |\n", encoding="ascii")


def _mutate_warmup_scored(root: Path) -> None:
    path = root / "scores" / "SCORES-parent-A.txt"
    text = path.read_text(encoding="ascii")
    path.write_text(text + "%s | 1 | 1 | n | n |\n" % WARMUP_LABEL, encoding="ascii")


def _mutate_missing_sheet(root: Path) -> None:
    (root / "scores" / "SCORES-parent-B.txt").unlink()


def _mutate_broken_seal(root: Path) -> None:
    path = root / "src" / "manifest.json"
    doc = json.loads(path.read_text(encoding="utf-8"))
    for row in doc["clips"]:
        if row["anchor_role"] == "anchor_garbage":
            row["anchor_role"] = "candidate"
            break
    path.write_text(json.dumps(doc, indent=2), encoding="utf-8")


def _mutate_key_digest(root: Path) -> None:
    key_path = next((root / "key").glob("KEY-*.json"))
    doc = json.loads(key_path.read_text(encoding="ascii"))
    token = sorted(doc["labels"])[0]
    doc["labels"][token]["sha256"] = "0" * 64
    key_path.write_text(json.dumps(doc, indent=2, sort_keys=True), encoding="ascii")


def _mutate_bad_owner(root: Path) -> None:
    path = root / "scores" / "SCORES-parent-A.txt"
    text = path.read_text(encoding="ascii").replace("owns: mom", "owns: mum")
    path.write_text(text, encoding="ascii")


def _mutate_token_bytes_swap(root: Path) -> None:
    """Re-point two tokens at each other clips. Both KEY digests still match
    their manifest rows, so ONLY the listening dir can catch this."""
    clips_dir = root / "clips"
    wavs = sorted(clips_dir.glob("*.wav"))
    first, second = wavs[0], wavs[-1]
    a, b = first.read_bytes(), second.read_bytes()
    first.write_bytes(b)
    second.write_bytes(a)


def _mutate_partial_listening_dir(root: Path) -> None:
    sorted((root / "clips").glob("*.wav"))[0].unlink()


# --- C1/C2 forgery mutators ------------------------------------------------
# Every one of these was an exit-0 GO in round 3. They are pinned here so a
# future edit that re-opens any of them turns the self-test red instead of
# turning a VOID panel into a shipping decision.


class _Delete:
    """Sentinel: remove the field entirely rather than setting it."""


_DELETE = _Delete()


def _manifest_path_of(root: Path) -> Path:
    return root / "src" / "manifest.json"


def _key_path_of(root: Path) -> Path:
    return next((root / "key").glob("KEY-*.json"))


def _edit_manifest(root: Path, **fields) -> dict:
    """Edit top-level manifest fields WITHOUT re-sealing -- i.e. a forgery."""
    path = _manifest_path_of(root)
    doc = json.loads(path.read_text(encoding="utf-8"))
    for key, value in fields.items():
        if value is _DELETE:
            doc.pop(key, None)
        else:
            doc[key] = value
    path.write_text(json.dumps(doc, indent=2), encoding="utf-8")
    return doc


def _reseal(root: Path) -> None:
    """Re-seal the manifest and re-point the KEY at it.

    Used by the fixtures that must be REFUSED ON THEIR CONTENT rather than on a
    broken digest -- a properly sealed half-family roster, a properly sealed
    manifest with no go_capable field. Without this they would abort on the
    seal and prove nothing about the content rule.
    """
    drv = driver_module()
    path = _manifest_path_of(root)
    doc = json.loads(path.read_text(encoding="utf-8"))
    doc["seal"] = drv.compute_seal(doc["clips"], doc)
    path.write_text(json.dumps(doc, indent=2), encoding="utf-8")
    key_path = _key_path_of(root)
    key = json.loads(key_path.read_text(encoding="ascii"))
    key["manifest_seal"] = doc["seal"]
    key["manifest_mode"] = doc.get("mode")
    key["impostor_tier"] = doc.get("impostor_tier")
    key_path.write_text(json.dumps(key, indent=2, sort_keys=True), encoding="ascii")


def _mutate_forged_tier(root: Path) -> None:
    """Tier C -> B, with gate4_valid and go_capable dragged along to keep the
    manifest self-consistent. This exact three-field edit returned GO, exit 0."""
    _edit_manifest(root, impostor_tier="B", gate4_valid=True, go_capable=True)


def _mutate_forged_parent_voices(root: Path) -> None:
    """Trim the roster to hide the parent this engine demonstrably failed. In
    round 3 this turned a RETRY into 'cleared the full GO bar for every parent
    voice (mom)' -- a family-wide decision measured on half the family."""
    _edit_manifest(root, parent_voices=["mom"])


def _mutate_forged_go_capable(root: Path) -> None:
    _edit_manifest(root, go_capable=True)


def _mutate_selftest_stamps_erased(root: Path) -> None:
    """C2: erase all THREE self-test stamps and see whether the material can be
    laundered into an audition. Two of them (KEY.self_test, per-clip
    selftest_standin) are unsealed and erase cleanly; manifest.mode is inside
    seal-v2, so the third edit is what must break the digest."""
    path = _manifest_path_of(root)
    doc = json.loads(path.read_text(encoding="utf-8"))
    doc["mode"] = "audition"
    for row in doc["clips"]:
        row["selftest_standin"] = False
    path.write_text(json.dumps(doc, indent=2), encoding="utf-8")
    key_path = _key_path_of(root)
    key = json.loads(key_path.read_text(encoding="ascii"))
    key["self_test"] = False
    key["manifest_mode"] = "audition"
    for entry in key["labels"].values():
        entry["selftest_standin"] = False
    key_path.write_text(json.dumps(key, indent=2, sort_keys=True), encoding="ascii")


def _mutate_seal_v1(root: Path) -> None:
    """Re-seal the manifest the OLD way: version string v1, digest over the
    sorted per-clip attribution lines only. It must be refused BY VERSION, not
    compared: a v1 digest certifies nothing about the top-level fields."""
    drv = driver_module()
    path = _manifest_path_of(root)
    doc = json.loads(path.read_text(encoding="utf-8"))
    body = "\n".join(sorted(drv.seal_line(r) for r in doc["clips"]))
    doc["seal_version"] = "seal-v1"
    doc["seal"] = hashlib.sha256(body.encode("utf-8")).hexdigest()
    path.write_text(json.dumps(doc, indent=2), encoding="utf-8")
    key_path = _key_path_of(root)
    key = json.loads(key_path.read_text(encoding="ascii"))
    key["manifest_seal"] = doc["seal"]
    key["manifest_seal_version"] = "seal-v1"
    key_path.write_text(json.dumps(key, indent=2, sort_keys=True), encoding="ascii")


def _mutate_key_manifest_seal(root: Path) -> None:
    """A KEY packaged from a DIFFERENT run of the same roster."""
    key_path = _key_path_of(root)
    key = json.loads(key_path.read_text(encoding="ascii"))
    key["manifest_seal"] = "0" * 64
    key_path.write_text(json.dumps(key, indent=2, sort_keys=True), encoding="ascii")


def _mutate_key_tier(root: Path) -> None:
    """The packager re-derived the tier from the bytes; make it disagree."""
    key_path = _key_path_of(root)
    key = json.loads(key_path.read_text(encoding="ascii"))
    key["impostor_tier"] = "A"
    key_path.write_text(json.dumps(key, indent=2, sort_keys=True), encoding="ascii")


def _mutate_sealed_half_family(root: Path) -> None:
    """A half-family roster that is PROPERLY SEALED. The seal cannot catch this
    one -- only the protocol's declared voice set can."""
    _edit_manifest(root, parent_voices=["mom"])
    _reseal(root)


def _mutate_go_capable_absent(root: Path) -> None:
    """Drop go_capable entirely and re-seal. An absent field must never be read
    as 'yes, this set can license a GO'."""
    _edit_manifest(root, go_capable=_DELETE)
    _reseal(root)


# The next three seal a manifest that DISAGREES WITH ITSELF. The seal cannot
# catch these -- a run that wrote the contradiction would seal it faithfully --
# so only load_manifest's cross-checks can, and without these fixtures nothing
# pinned them: a mutant that read Gate 4's availability off the gate4_valid
# flag AND dropped the cross-check survived the whole self-test.


def _mutate_gate4_valid_at_tier_c(root: Path) -> None:
    """Tier C with gate4_valid=true. Gate 4 is invalid at Tier C BY DEFINITION;
    a manifest asserting otherwise must never have its assertion believed."""
    _edit_manifest(root, gate4_valid=True)
    _reseal(root)


def _mutate_gate4_invalid_at_tier_b(root: Path) -> None:
    """Tier B with gate4_valid=false -- the same contradiction, other way up."""
    _edit_manifest(root, gate4_valid=False)
    _reseal(root)


def _mutate_go_capable_at_tier_c(root: Path) -> None:
    """Tier C claiming it can license a GO."""
    _edit_manifest(root, go_capable=True)
    _reseal(root)


# (name, base fixture profile, mutator, substring the ABORT must name)
ABORT_FIXTURES = (
    ("unfilled_identity", "go", _mutate_unfilled, "has no identity score"),
    ("unticked_own_voice", "go", _mutate_untick, "left unticked"),
    ("missing_row", "go", _mutate_missing_row, "not scored"),
    ("duplicate_row", "go", _mutate_duplicate_row, "scored more than once"),
    ("unknown_token", "go", _mutate_unknown_token, "not in KEY"),
    ("warmup_scored", "go", _mutate_warmup_scored, "was SCORED"),
    ("missing_sheet", "go", _mutate_missing_sheet, "no sheet for KEY listener"),
    ("broken_manifest_seal", "go", _mutate_broken_seal, "SEAL BROKEN"),
    ("key_manifest_digest_drift", "go", _mutate_key_digest, "the KEY records sha256"),
    ("owner_voice_typo", "go", _mutate_bad_owner, "appear in no clip"),
    ("token_bytes_swapped", "go", _mutate_token_bytes_swap, "TOKEN -> BYTES MISMATCH"),
    ("partial_listening_dir", "go", _mutate_partial_listening_dir, "PARTIAL listening dir"),
    # C1: the three round-3 exit-0 GO forgeries.
    ("forged_impostor_tier", "tier_c_blocks_go", _mutate_forged_tier, "SEAL BROKEN"),
    ("forged_parent_voices", "retry_asymmetry", _mutate_forged_parent_voices, "SEAL BROKEN"),
    ("forged_go_capable", "go_capable_false_void", _mutate_forged_go_capable, "SEAL BROKEN"),
    # C2: laundering self-test material into an audition.
    ("selftest_stamps_erased", "selftest_material_void", _mutate_selftest_stamps_erased,
     "SEAL BROKEN"),
    # C1: seal versions are refused by NAME, never compared.
    ("seal_v1_manifest", "go", _mutate_seal_v1, "SEAL VERSION MISMATCH"),
    # C1: the KEY must be the key to THIS manifest.
    ("key_from_another_run", "go", _mutate_key_manifest_seal, "KEY/MANIFEST MISMATCH"),
    ("key_tier_disagrees", "go", _mutate_key_tier, "IMPOSTOR TIER DISAGREEMENT"),
    # C1: content rules that survive a perfectly intact seal.
    ("sealed_half_family", "go", _mutate_sealed_half_family, "the protocol's parent"),
    ("go_capable_absent", "go", _mutate_go_capable_absent, "go_capable"),
    # C1: sealed self-contradictions. Gate 4's availability is DERIVED from the
    # tier; these pin the cross-checks that make that derivation and the
    # gate4_valid flag provably inseparable.
    ("gate4_valid_at_tier_c", "tier_c_blocks_go", _mutate_gate4_valid_at_tier_c,
     "gate4_valid=true at impostor Tier C"),
    ("gate4_invalid_at_tier_b", "go", _mutate_gate4_invalid_at_tier_b,
     "gate4_valid=false"),
    ("go_capable_at_tier_c", "tier_c_blocks_go", _mutate_go_capable_at_tier_c,
     "go_capable=true at impostor Tier C"),
)


def self_test(verbose: bool = True) -> int:
    """Run every fixture and refuse to be trusted if any verdict drifted."""
    failures: List[str] = []
    root = Path(tempfile.mkdtemp(prefix="spike2-score-selftest-"))
    try:
        if verbose:
            print(_rule())
            print("SCORER SELF-TEST -- calibration against fixtures with known verdicts")
            print(_rule())
            print("")
            print("  %-22s %-8s %-8s %s" % ("fixture", "want", "got", "detail"))
            print("  %s" % ("-" * 74))
        for name, profile in FIXTURE_PROFILES.items():
            want_verdict, want_gates = FIXTURE_EXPECT[name]
            case_root = root / name
            case_root.mkdir(parents=True, exist_ok=True)
            key_path, _manifest_path, sheets_dir = build_fixture(case_root, profile)
            absent = tuple(profile.get("absent") or ())
            allow_selftest = bool(profile.get("allow_selftest"))
            # Self-test MATERIAL must be refused outright without the explicit
            # flag, whatever its scores say. Checked here rather than in the
            # abort loop because the refusal is a property of the fixture's
            # material, not of a mutation applied to it.
            if allow_selftest:
                try:
                    run_scoring(key_path, sheets_dir, None, absent, (), False)
                except ScoreError as exc:
                    if "SELF-TEST material" not in str(exc):
                        failures.append(
                            "%s: aborted without --allow-selftest-material but the "
                            "message did not name the material: %s" % (name, str(exc)[:160])
                        )
                else:
                    failures.append(
                        "%s: SCORED self-test material without "
                        "--allow-selftest-material. Its 'parent' clips are "
                        "synthetic stand-ins; any verdict about them is a verdict "
                        "about a voice nobody in this family has." % name
                    )
            try:
                bundle = run_scoring(
                    key_path, sheets_dir, None, absent, (), allow_selftest
                )
            except ScoreError as exc:
                failures.append("%s: unexpected ABORT: %s" % (name, exc))
                if verbose:
                    print("  %-22s %-8s %-8s %s" % (name, want_verdict, "ABORT", str(exc)[:40]))
                continue
            got = bundle["decision"]["verdict"]
            needle = FIXTURE_VOID_REASON_NEEDLE.get(name)
            if needle:
                reasons = " ".join(bundle["decision"]["void_reasons"])
                if needle not in reasons:
                    failures.append(
                        "%s: the void reasons do not include the rule this "
                        "fixture exists to pin (%r is absent). A fixture that "
                        "VOIDs for some OTHER rule pins nothing: deleting the "
                        "rule under test would leave the self-test green. "
                        "Verdict was %s; void reasons: %s"
                        % (name, needle, got, reasons[:200] or "<none>")
                    )
            if bundle["clip_bytes"]["status"] != "VERIFIED":
                failures.append(
                    "%s: the token -> bytes binding was %s, not VERIFIED. The "
                    "fixtures must exercise that check, or it is untested."
                    % (name, bundle["clip_bytes"]["status"])
                )
            bad_gates = tuple(
                g.number for g in bundle["res"]["gates"] if g.status in ("FAIL", "UNCOMPUTABLE")
            )
            detail = "gates failing: %s" % (",".join(str(g) for g in bad_gates) or "none")
            ok = got == want_verdict and (not want_gates or bad_gates == want_gates)
            if not ok:
                failures.append(
                    "%s: expected %s (failing gates %s), got %s (failing gates %s)"
                    % (name, want_verdict, want_gates or "none", got, bad_gates or "none")
                )
            # N3: a boundary fixture must fail EXACTLY the conjunct it was
            # built to sit under. Checked here rather than trusted, because a
            # fixture that trips a second conjunct stays red when its own
            # constant is loosened and therefore pins nothing.
            if name in FIXTURE_EXPECT_FAILING_CHECK:
                want_check = FIXTURE_EXPECT_FAILING_CHECK[name]
                failing_checks = sorted(
                    {c.name
                     for cell in bundle["res"]["cells"]
                     for c in cell.checks if not c.ok}
                )
                if not want_check:
                    if failing_checks:
                        failures.append(
                            "%s: every candidate cell was expected to clear every "
                            "GO conjunct, but these failed: %s."
                            % (name, "; ".join(failing_checks))
                        )
                elif not failing_checks:
                    failures.append(
                        "%s: no GO conjunct failed, so the fixture pins nothing. "
                        "It exists to sit just under %r -- if a constant was "
                        "loosened, this is the fixture that was meant to say so."
                        % (name, want_check)
                    )
                else:
                    stray = [c for c in failing_checks if want_check not in c]
                    if stray:
                        failures.append(
                            "%s: the fixture must fail ONLY %r, but it also fails: "
                            "%s. A fixture failing two conjuncts stays red when "
                            "either constant is loosened, so it pins neither."
                            % (name, want_check, "; ".join(stray))
                        )
            # The report and the results JSON must render for every fixture, or
            # the verdict is real but unreadable.
            try:
                report_text = render_report(bundle)
                json.dumps(render_results_json(bundle), indent=2)
            except Exception as exc:  # noqa: BLE001
                failures.append("%s: rendering failed: %s: %s" % (name, type(exc).__name__, exc))
            else:
                report_needle = FIXTURE_EXPECT_REPORT_NEEDLE.get(name)
                if report_needle and report_needle not in report_text:
                    failures.append(
                        "%s: the report does not contain %r. That printed line is "
                        "the only pin this constant has -- it gates a disclosure, "
                        "not a verdict, so no score set can catch it."
                        % (name, report_needle)
                    )
            if verbose:
                print("  %-22s %-8s %-8s %s" % (name, want_verdict, got, detail))

        if verbose:
            print("")
            print("  malformed input must ABORT (exit 2), never score:")
            print("  %-28s %-8s %s" % ("fixture", "result", "message must contain"))
            print("  %s" % ("-" * 74))
        for name, base, mutate, needle in ABORT_FIXTURES:
            case_root = root / ("abort_" + name)
            case_root.mkdir(parents=True, exist_ok=True)
            base_profile = FIXTURE_PROFILES[base]
            key_path, _manifest_path, sheets_dir = build_fixture(case_root, base_profile)
            mutate(case_root)
            try:
                # allow_selftest=True so a forgery fixture built on self-test
                # material is refused by the FORGERY check, not by the material
                # check that would fire first and prove nothing.
                run_scoring(
                    key_path, sheets_dir, None,
                    tuple(base_profile.get("absent") or ()), (),
                    bool(base_profile.get("allow_selftest")),
                )
            except ScoreError as exc:
                got = "ABORT"
                if needle not in str(exc):
                    failures.append(
                        "%s: aborted but the message did not mention %r; got: %s"
                        % (name, needle, str(exc)[:200])
                    )
                    got = "ABORT?"
            else:
                got = "SCORED"
                failures.append(
                    "%s: SCORED a malformed panel instead of aborting. This is the "
                    "silent-skip failure the scorer exists to prevent." % name
                )
            if verbose:
                print("  %-28s %-8s %s" % (name, got, needle))
    finally:
        shutil.rmtree(root, ignore_errors=True)

    if verbose:
        print("")
    if failures:
        print("SELF-TEST FAILED -- the scorer is NOT calibrated:", file=sys.stderr)
        for failure in failures:
            print("  - %s" % failure, file=sys.stderr)
        print(
            "\nA scorer whose fixtures drifted cannot be trusted with a real "
            "panel: it would print a confident verdict computed by rules nobody "
            "has checked. Fix the scorer, or fix the fixture and say why in the "
            "report.",
            file=sys.stderr,
        )
        return EXIT_ABORT
    if verbose:
        print(
            "SELF-TEST PASSED: %d verdict fixture(s) + %d abort fixture(s). Every "
            "fixture produced its expected verdict."
            % (len(FIXTURE_PROFILES), len(ABORT_FIXTURES))
        )
    return 0


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(
        description=(
            "Score a storytime spike-2 blind audition. The verdict is the exit "
            "code: 0 GO, 3 NO-GO, 4 RETRY, 5 VOID, 2 ABORT (no verdict)."
        )
    )
    ap.add_argument("--key", help="KEY-<seed>-<roster>.json written by the packager")
    ap.add_argument("--sheets", help="dir holding SCORES-<listener>.txt files")
    ap.add_argument(
        "--manifest",
        default=None,
        help="sealed manifest.json (default: <KEY.render_dir>/manifest.json)",
    )
    ap.add_argument(
        "--absent",
        action="append",
        default=[],
        help="declare a KEY listener absent. Required to score without their "
        "sheet; panel composition is then re-checked.",
    )
    ap.add_argument(
        "--artifact",
        action="append",
        default=[],
        help="token of a clip with a DISQUALIFYING artifact (protocol section 8). "
        "Its cell cannot clear the GO bar. Repeatable.",
    )
    ap.add_argument(
        "--allow-selftest-material",
        action="store_true",
        help="score a self-test listening set. The verdict is forced to VOID and "
        "stamped -- the clips are synthetic stand-ins for parent voices.",
    )
    ap.add_argument(
        "--emit-templates",
        default=None,
        help="write blank SCORES-<listener>.txt files into this dir and exit. The "
        "blanks are unparseable on purpose, so a half-filled sheet aborts.",
    )
    ap.add_argument(
        "--force", action="store_true", help="allow --emit-templates to overwrite"
    )
    ap.add_argument(
        "--report-dir",
        default="data/storytime/spike2/reports",
        help="where the human report and results JSON are written "
        "(default: %(default)s)",
    )
    ap.add_argument(
        "--no-verify-clips",
        action="store_true",
        help="skip re-hashing the listening dir. Only do this when the dir is "
        "genuinely gone; without it the token -> bytes binding rests on the KEY.",
    )
    ap.add_argument(
        "--no-write", action="store_true", help="print the report; write no files"
    )
    ap.add_argument(
        "--self-test",
        action="store_true",
        help="run the calibration fixtures and exit. Required before trusting a "
        "verdict from this scorer.",
    )
    args = ap.parse_args(argv)

    if args.self_test:
        try:
            return self_test()
        except ScoreError as exc:
            print("ABORT\n%s" % exc, file=sys.stderr)
            return EXIT_ABORT

    if not args.key:
        print(
            "ABORT\n--key is required (or use --self-test). The KEY is the only "
            "record of which token was which clip.",
            file=sys.stderr,
        )
        return EXIT_ABORT

    try:
        if args.emit_templates:
            key_doc = load_key(Path(args.key).resolve())
            written = emit_templates(
                key_doc, Path(args.key).resolve(), Path(args.emit_templates).resolve(),
                args.force,
            )
            print("Wrote %d blank score sheet(s):" % len(written))
            for path in written:
                print("  %s" % path)
            print("")
            print("Every underscore must be replaced before scoring. A blank cell, "
                  "or a y / n left as printed, is an ABORT naming the row -- never "
                  "a silent skip and never a zero.")
            return 0

        if not args.sheets:
            print(
                "ABORT\n--sheets is required. Point it at the dir holding the "
                "filled SCORES-<listener>.txt files (--emit-templates writes "
                "blanks).",
                file=sys.stderr,
            )
            return EXIT_ABORT

        bundle = run_scoring(
            Path(args.key).resolve(),
            Path(args.sheets).resolve(),
            args.manifest,
            args.absent,
            args.artifact,
            args.allow_selftest_material,
            not args.no_verify_clips,
        )
    except ScoreError as exc:
        print("ABORT -- NO VERDICT EXISTS\n%s" % exc, file=sys.stderr)
        return EXIT_ABORT

    report = render_report(bundle)
    print(report)

    if not args.no_write:
        report_dir = Path(args.report_dir).resolve()
        report_dir.mkdir(parents=True, exist_ok=True)
        stamp = bundle["generated_utc"].replace(":", "-")
        txt_path = report_dir / ("score-%s.txt" % stamp)
        json_path = report_dir / ("score-%s.json" % stamp)
        txt_path.write_text(report, encoding="ascii", newline="\r\n")
        json_path.write_text(
            json.dumps(render_results_json(bundle), indent=2, sort_keys=True) + "\n",
            encoding="ascii",
        )
        print("report : %s" % txt_path)
        print("results: %s" % json_path)

    return bundle["decision"]["exit_code"]


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except ScoreError as exc:  # pragma: no cover -- top-level contract violation
        print("ABORT\n%s" % exc, file=sys.stderr)
        raise SystemExit(EXIT_ABORT) from exc
