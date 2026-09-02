#!/usr/bin/env python3
"""Blind-listen packaging for the storytime spike 2 voice-clone audition.

Takes a directory of rendered audition clips, hides what each one is, and emits
the artifacts the family session needs:

    <out_dir>/            listening dir -- opaque clip files, one PLAYLIST-<listener>.txt
                          and one SHEET-<listener>.md per listener, plus a
                          PLAYLIST.txt index that is deliberately NOT a play order
    <out_dir>/../key/     key dir       -- KEY-<seed>-<roster>.json (Claude holds it)

Contract source: ``documentation/operator/storytime-spike2-audition-protocol.md``
(sections 2, 3, 5, 7). This module is the *mechanical* enforcement of that
protocol: every rule it can check in code it checks in code and refuses, rather
than trusting the operator to have read the prose.

PROVENANCE IS MANIFEST-ONLY, AND THE MANIFEST IS BOUND TO THE BYTES
-------------------------------------------------------------------
``manifest.json`` in the render dir is the ONLY source of provenance. There is
no filename fallback and no ``--allow-unlisted`` escape hatch, because a
filename is attacker-controlled: copying the known-garbage lo-fi anchor in as
``chatterbox_nano_mom_p2.wav`` used to seat that garbage clip into the panel,
labelled as a real candidate, at exit code 0. Every ``.wav`` in the render dir
must have a manifest entry and every manifest entry must have a file on disk;
either mismatch is an abort.

A manifest entry is not evidence on its own, though. Round 3 (K1) showed that
"listed in the manifest" was still satisfied by copying a lo-fi anchor's BYTES
over a listed candidate's FILENAME -- no manifest edit at all, exit 0, garbage
seated as a candidate. So this module now verifies, before it copies anything:

    * every clip's recorded ``sha256`` against the bytes actually on disk, and
    * the manifest's top-level ``seal`` against every attribution in it.

Both definitions have exactly ONE owner: ``scripts/storytime_spike2.py``. This
module IMPORTS ``compute_seal``/``seal_line``/``verify_manifest`` from the
driver rather than re-deriving them (``code-quality.md`` section 2 -- two copies
of a data-shape definition always drift, and a drifted seal check fails OPEN by
"verifying" a different string). If the driver module cannot be imported, this
module refuses to package: a packager that cannot check the seal must not build
a panel.

Refusals (all exit 2, all print the exact reason -- never a silent skip, never a
substitution, per ``.claude/rules/measurement-validity.md``):

    * render dir missing / holds no ``.wav``
    * ``manifest.json`` missing, unreadable, or malformed
    * a ``.wav`` in the render dir with no manifest entry  (B1)
    * a manifest entry whose file is not on disk           (B1)
    * a clip whose bytes do not hash to its recorded ``sha256``          (K1)
    * a manifest whose ``seal`` does not match its attributions          (K1)
    * a clip row without a driver-gated text verdict (``wer_gated``), or a
      gated row whose structural text checks flagged a defect            (K2)
    * an impostor set that is not exactly one female + one male, or whose
      engine is not one the candidates use, or that sits on a page no
      candidate reads                                                    (K3)
    * ``impostor_tier == "C"`` without an explicit ``--accept-tier-c``    (K3)
    * two clips in the roster with byte-identical audio                  (K5)
    * a clip whose digest appears in the self-test stand-in fingerprint
      file, whatever the manifest's ``mode`` says                        (K6)
    * a size ordering that reconstructs the engine or role grouping      (K7)
    * a listening dir whose created/modified/size/name ordering reconstructs
      the engine or role grouping, or whose constant timestamp stamp did not
      take on every file -- measured off the built dir, not asserted      (G1)
    * a clip that is not 24 kHz mono 16-bit PCM (protocol section 2)
    * the four protocol anchor kinds are not all present: HUMAN + KOKORO + LOFI
      engines and the ``anchor_impostor`` role (validity gates 1-4)
    * a self-test stand-in clip in a set not built with ``--self-test``  (B5)
    * a non-empty out dir or key dir without ``--force``
    * a key file that already exists (refused even under ``--force``)  (B4)
    * a play order that cannot satisfy the ordering constraints        (B3)
    * a key dir nested inside the listening dir

ANTI-TELL MEASURES
------------------
* Clip bytes are copied WITHOUT metadata and then every file in the listening
  dir is stamped with one identical constant timestamp -- CREATION time as well
  as modified time -- so sorting the folder by "Date modified" (an iPad default)
  or by "Date created" (a one-click column in Windows Explorer) cannot rebuild
  the engine groups.  (B2/G1)
* Round 3 measured a set this module had just declared blind and rebuilt the
  ENGINE grouping perfectly from NTFS creation order, because ``os.utime`` does
  not touch CreationTime on Windows and the printed reassurance
  ("date-sort reveals nothing") was prose, not a measurement. Creation time is
  now set through ``SetFileTime`` (ctypes), and all four one-click orderings --
  created, modified, size, name -- are READ BACK OFF THE BUILT DIR and graded.
  The blinding claim this module prints is rendered from that measurement; a
  settable stamp that is not uniform, or any sort that rebuilds the engine or
  role grouping, is a refusal.  (G1)
* Sorting by SIZE is checked for the same leak and reported loudly; files are
  never padded (padding would change the audio the panel scores).
* Sorting by SIZE is checked for the same leak and is a REFUSAL, not a warning
  (K7): an operator who sorts by size un-blinds the panel, and a warning printed
  once at build time is not present at the moment they do it. Files are never
  padded -- padding would change the audio the panel scores.
* Play order is rejection-sampled under explicit constraints and every listener
  gets an INDEPENDENT order, so position bias cancels across adults instead of
  compounding. One unscored warm-up clip absorbs the uncalibrated first slot.
  The warm-up is taken from OUTSIDE the scored set when a source is supplied
  (``--warmup-src``, or a ``warmup/`` dir beside the render dir); the in-set
  fallback is disclosed on every sheet and recorded in the key (K8).

Shuffling is seeded from an explicit ``--seed`` (default :data:`DEFAULT_SEED`);
each listener's order is seeded from ``sha256(seed | listener)``. Wall-clock
time is never a seed source, so a second party can reproduce the blinding and
confirm nobody hand-picked the order.

Usage::

    python scripts/storytime_spike2_blind.py
        --render-dir data/storytime/spike2/audition/src
        --out-dir    data/storytime/spike2/audition/clips

Stdlib only (no numpy, no soundfile) so it runs under the project .venv, a spike
venv, or a bare system python. ASCII-only. Windows-safe paths.

Exit codes: 0 built (or --dry-run validated), 2 refused with a printed reason.
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import os
import random
import shutil
import sys
import wave
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

# --------------------------------------------------------------------------
# Protocol constants
# --------------------------------------------------------------------------

#: Fixed default so an unseeded run is impossible. Change it only to re-blind a
#: set deliberately; the seed is recorded in the key filename and in the key.
DEFAULT_SEED = 20260830

#: Protocol section 2: every clip, human recordings included.
REQUIRED_SAMPLE_RATE = 24000
REQUIRED_CHANNELS = 1
REQUIRED_SAMPWIDTH_BYTES = 2  # 16-bit

#: Protocol section 2 pages are 60-110 words, i.e. >= ~20 s of speech. Anything
#: under this is not a page. The specific hazard it catches: toybox's own
#: ``synthesize()`` returns a 0.1 s sine tone when ``TOYBOX_TTS_STUB=1`` is set,
#: and that stub is a valid 24 kHz mono 16-bit WAV -- it would sail through every
#: other format check and silently replace the KOKORO anchor with a beep.
MIN_CLIP_SEC = 5.0

ROLE_CANDIDATE = "candidate"
ROLE_GOOD = "anchor_good"
ROLE_GARBAGE = "anchor_garbage"
#: Protocol validity gate 4 (false-accept control on the identity axis): a clone
#: of a NON-FAMILY voice of the SAME GENDER, same engine, same page, same
#: normalization. If the panel rates it >= 2.5 on identity the panel is VOID --
#: the listeners are scoring gender/engine, not identity.
ROLE_IMPOSTOR = "anchor_impostor"
VALID_ROLES = (ROLE_CANDIDATE, ROLE_GOOD, ROLE_GARBAGE, ROLE_IMPOSTOR)

#: Default anchor_role for a manifest entry that does not state one. An engine
#: outside this map REQUIRES an explicit ``anchor_role``. This map is never used
#: to attribute a file -- only to fill in a role the manifest left blank.
ENGINE_ROLES: Dict[str, str] = {
    "chatterbox_nano": ROLE_CANDIDATE,
    "chatterbox_turbo": ROLE_CANDIDATE,
    "neutts_air": ROLE_CANDIDATE,
    "human": ROLE_GOOD,      # protocol section 3: ceiling of both axes
    "kokoro": ROLE_GOOD,     # protocol section 3: quality known-good
    "lofi": ROLE_GARBAGE,    # protocol section 3: quality known-garbage
}

#: The ceiling-anchor engine. In a real audition these clips are the parents'
#: own recordings; in a ``--self-test`` run the driver renders Kokoro stand-ins
#: in their place. K6 is keyed to exactly that difference, in both directions.
ENGINE_HUMAN = "human"

#: Protocol section 3 validity gates 1-3 each need one of these engines present.
PROTOCOL_ANCHOR_ENGINES = (ENGINE_HUMAN, "kokoro", "lofi")

#: Gate 4 needs one impostor per gender; two clips from one voice control one
#: gender twice and the other not at all.
MIN_IMPOSTOR_CLIPS = 2
MIN_IMPOSTOR_VOICES = 2

#: K3. Read from the manifest's EXPLICIT, SEALED ``gender`` field. Never inferred
#: from a voice string: the round-3 verifier seated two FEMALE impostor clips at
#: exit 0 simply by naming them ``impostor_mom`` and ``impostor_mom2``, because
#: the only "per gender" check in force counted distinct voice STRINGS.
IMPOSTOR_GENDERS: Tuple[str, ...] = ("female", "male")

#: K2. The ONE engine whose clips legitimately carry ``wer_gated: false``. The
#: lo-fi garbage anchor is a deterministic ffmpeg degradation of an
#: already-gated kokoro clip, so an ASR miss on it measures whisper's bitcrush
#: robustness, not render fidelity -- the driver measures its WER and states
#: ``wer_gate: "none (garbage anchor: measured, not gated)"``. Both keys used
#: here (``engine`` and ``anchor_role``) are SEALED, so this exemption cannot be
#: claimed by editing the manifest without breaking the seal.
UNGATED_ENGINE = "lofi"
UNGATED_ROLE = ROLE_GARBAGE

#: K3. Impostor tiers, mirrored from ``scripts/storytime_spike2.py`` for the
#: refusal text. The VALUE this module acts on is always re-derived from the
#: bytes via the driver. ``impostor_tier`` IS sealed under seal-v2 -- the driver
#: owns that contract -- and the re-derivation still earns its place, because a
#: seal proves only that the driver wrote the manifest, and ``compute_seal`` is
#: public API. The floors on disk are what a re-seal cannot rewrite.
TIER_A = "A"
TIER_B = "B"
TIER_C = "C"
UNAVAILABLE_GATE4 = "UNAVAILABLE_GATE4"
TIER_C_MARKER_FILENAME = "GATE-4-UNAVAILABLE-TIER-C.txt"

#: Manifest key the driver stamps on a clip that exists only to exercise the
#: packaging path. Such a clip must never reach a real family panel.
STANDIN_KEY = "selftest_standin"

#: K6. Under seal-v2 ``mode`` IS a sealed field and ``selftest_standin`` is NOT
#: (the driver owns the seal contract; see its ``SEAL_TOPLEVEL_FIELDS``). Sealed
#: is not the same as trustworthy: ``compute_seal`` is public API, so anyone
#: holding the driver can flip ``mode`` to "audition", clear every
#: ``selftest_standin``, re-seal, and pass verification at exit 0. What no
#: re-seal rewrites is the audio. The byte-bound backstop is the driver's own
#: fingerprint file: a ``--self-test`` run records the sha256 of every stand-in
#: clip it produced, and this check compares the bytes on disk against it on
#: EVERY build. It is NEVER skipped by a CLI flag -- a backstop an operator (or
#: an agent) can switch off is not a backstop, and switching it off is exactly
#: how a laundered self-test panel once scored GO on 16 Kokoro clips. Only the
#: DIRECTION changes, and it is read from the sealed ``mode``: audition => no
#: clip may be a known stand-in; self-test => the human clips must BE stand-ins.
#: Absence of the file is REPORTED, never treated as a pass.
STANDIN_HASHES_REL = "data/storytime/spike2/selftest/STANDIN-HASHES.json"

#: The driver owns the seal definition and the manifest verifier. One owner.
DRIVER_FILENAME = "storytime_spike2.py"
DRIVER_MODULE_NAME = "storytime_spike2"
DRIVER_SEAL_API = (
    "compute_seal", "compute_manifest_seal", "seal_line", "verify_manifest",
    "SEAL_FIELDS", "SEAL_TOPLEVEL_FIELDS", "SEAL_VERSION",
)

#: G2 (seal v2). The decision-bearing top-level fields the driver's seal MUST
#: cover before this module will package anything.
#:
#: seal-v1 hashed ONLY the per-clip attribution lines, so every top-level field
#: a verdict rests on sat outside the seal: editing ``impostor_tier`` from "C"
#: to "B", or trimming ``parent_voices`` to hide a parent with no candidate
#: clips, broke no seal and handed back a GO-capable panel at exit 0.
#:
#: This module does not trust the version STRING for that -- a driver rolled
#: back to a rows-only seal could still call itself "seal-v2". It checks the
#: driver's own ``SEAL_TOPLEVEL_FIELDS`` covers each field BY NAME, and refuses
#: to package if any is uncovered. Semantic, not cosmetic, and it survives a
#: future seal-v3.
REQUIRED_SEALED_TOPLEVEL = (
    "mode", "impostor_tier", "gate4_valid", "go_capable", "parent_voices",
    "engines", "seed",
)

#: No l/o/0/1 -- a token read aloud or copied onto paper must be unambiguous.
TOKEN_ALPHABET = "abcdefghijkmnpqrstuvwxyz23456789"
TOKEN_LEN = 4

#: B2: one identical, obviously-synthetic timestamp for every file in the
#: listening dir (2010-01-01T00:00:00Z). Constant, not wall-clock derived, so
#: "sort by Date modified" carries exactly zero bits about engine or role.
CONSTANT_MTIME_EPOCH = 1262304000

#: Human-readable form of :data:`CONSTANT_MTIME_EPOCH`, printed beside the
#: MEASURED channel audit so the operator can recognise the stamp in Explorer.
CONSTANT_TIME_LABEL = "2010-01-01T00:00:00Z"

#: G1. ``os.utime()`` sets modified+accessed and, on Windows, does NOT touch
#: CreationTime -- while "Date created" is a one-click sort column in Explorer
#: and a first-class key for every file API on the box. Round 3 measured the
#: listening dir this module had just built and rebuilt the ENGINE grouping
#: PERFECTLY from creation order (4 runs over 4 engines -- the same
#: ``runs == distinct`` condition K7 refuses for file SIZE), while this module
#: printed "date-sort reveals nothing". The clips are written in roster order
#: and the roster is grouped by engine, so creation order WAS the engine order.
#:
#: Creation time is settable on Windows only through ``SetFileTime``, so it is
#: set through ctypes below -- and then READ BACK OFF THE DISK, because an
#: unmeasured stamp is an assertion, and the assertion is what failed here.
_CREATION_TIME_SETTABLE = os.name == "nt"

#: Seconds between the FILETIME epoch (1601-01-01) and the Unix epoch.
_FILETIME_EPOCH_DELTA = 11644473600

#: B3: independent orders per listener. Adults listen in different orders so
#: position/fatigue bias cancels across them instead of adding.
DEFAULT_LISTENERS: Tuple[str, ...] = ("parent-A", "parent-B", "child-A", "child-B")

WARMUP_LABEL = "warmup"
WARMUP_SECONDS = 6.0
MAX_ORDER_ATTEMPTS = 20000
GARBAGE_MIN_GAP = 3

#: K8. Where an OUTSIDE-THE-SCORED-SET warm-up is looked for when
#: ``--warmup-src`` is not given: a ``warmup/`` dir beside the render dir. The
#: render dir itself cannot hold it -- an unlisted ``.wav`` there is an abort by
#: design (B1), and re-opening that hole to admit a warm-up would re-open it for
#: everything.
WARMUP_DIR_NAME = "warmup"

#: K8. What the in-set fallback actually leaks, recorded in the key and printed
#: on every listener sheet rather than left implicit. The fallback warm-up is a
#: truncation of the lo-fi garbage anchor, which the driver builds by degrading
#: the KOKORO known-good anchor -- so it is pre-exposure to the exact voice
#: Gate 2 measures, and it hands the children the answer key for "the robot" on
#: the female clips.
WARMUP_FALLBACK_CONTAMINATION = (
    "the warm-up is a truncation of the lo-fi garbage anchor, which the driver "
    "builds by degrading the KOKORO known-good anchor. Every listener therefore "
    "gets free pre-exposure to the exact voice validity Gate 2 measures, and the "
    "children hear 'the robot' before the first scored clip. The bias runs "
    "TOWARD familiarity with kokoro, i.e. it can only RAISE identity(KOKORO) and "
    "so SHRINK the Gate 2 gap -- it is conservative with respect to GO, which is "
    "why it is disclosed and recorded rather than made a hard refusal. Supply "
    "--warmup-src (or a warmup/ dir beside the render dir) with speech that is "
    "outside the scored set to remove it."
)
WARMUP_FALLBACK_SHEET_NOTE = (
    "Slot 0 is a DELIBERATELY DEGRADED example. It is not a candidate, not a "
    "reference, and not a hint about any other clip. Score nothing for it."
)

ORDER_CONSTRAINTS: Tuple[str, ...] = (
    "C1 no two adjacent scored clips share an anchor_role",
    "C2 no two adjacent scored clips share an engine",
    "C3 scored slot 1 is a candidate (never an anchor -- the least calibrated "
    "slot is not spent on an anchor)",
    "C4 the garbage anchors are at least %d slots apart" % GARBAGE_MIN_GAP,
    "C5 each half of the order holds at least floor(n_candidates/2) candidates "
    "(candidates are never clustered under end-of-session fatigue)",
    "C6 slot 0 is an unscored warm-up clip, identical for every listener, "
    "excluded from every statistic",
    "C7 every listener gets an independently sampled order satisfying C1-C5",
)

KEY_PREFIX = "KEY"
KEY_LATEST_FILENAME = "KEY-latest.json"
PLAYLIST_INDEX_FILENAME = "PLAYLIST.txt"
SELFTEST_MARKER_FILENAME = "SELF-TEST-NOT-AN-AUDITION.txt"

KEY_SCHEMA = "storytime-spike2-blind-key/2"


class BlindSetError(Exception):
    """A protocol violation that makes the set unscorable. Never recovered from."""


@dataclass(frozen=True)
class ClipSpec:
    """One rendered clip plus the provenance the key will record.

    ``gender``/``sha256``/``wer_gated`` are the SEALED manifest fields the K1-K3
    checks act on. ``row`` is the raw manifest dict, kept so the seal is computed
    over exactly what the driver wrote rather than over a re-serialization.
    """

    path: Path
    engine: str
    voice: str
    page: str
    anchor_role: str
    standin: bool = False
    source: str = "manifest"  # always "manifest"; there is no other source
    gender: Optional[str] = None
    sha256: str = ""
    wer: Optional[float] = None
    wer_gated: bool = False
    clip_source: str = ""  # manifest "source": "render" | "capture"


# --------------------------------------------------------------------------
# Driver seam -- the seal has exactly ONE owner (code-quality.md section 2)
# --------------------------------------------------------------------------


def load_driver_module():
    """``scripts/storytime_spike2.py`` as a module, or a refusal.

    The seal line format, the manifest verifier and the impostor-tier
    derivation live there. Re-implementing any of them here would create a
    second definition of a data shape, and the two would drift on something as
    small as how a null gender is spelled -- at which point every seal check in
    this file would fail OPEN, "verifying" a string the driver never wrote.

    Fail closed: a packager that cannot verify the seal must not build a panel.
    """
    for mod in (sys.modules.get(DRIVER_MODULE_NAME), sys.modules.get("__main__")):
        if mod is None:
            continue
        if Path(getattr(mod, "__file__", "") or "").name != DRIVER_FILENAME:
            continue
        if all(hasattr(mod, attr) for attr in DRIVER_SEAL_API):
            return mod
    path = Path(__file__).resolve().parent / DRIVER_FILENAME
    if not path.is_file():
        raise BlindSetError(
            "cannot find %s next to this script (looked at %s).\n"
            "  It owns the manifest seal definition (SEAL_FIELDS / seal_line / "
            "compute_seal) and the byte-level manifest verifier.\n"
            "  Refusing to package: without them this module cannot tell a "
            "sealed manifest from an edited one, and a panel built from an "
            "unverifiable manifest is not evidence." % (DRIVER_FILENAME, path)
        )
    try:
        spec = importlib.util.spec_from_file_location(DRIVER_MODULE_NAME, path)
        if spec is None or spec.loader is None:
            raise ImportError("no import spec for %s" % path)
        module = importlib.util.module_from_spec(spec)
        sys.modules[DRIVER_MODULE_NAME] = module
        spec.loader.exec_module(module)
    except Exception as exc:  # noqa: BLE001 -- report, never guess
        sys.modules.pop(DRIVER_MODULE_NAME, None)
        raise BlindSetError(
            "cannot import %s (%s: %s).\n"
            "  It owns the manifest seal and the byte-level verifier, and it "
            "needs numpy -- run this packager with the interpreter that ran the "
            "driver:\n    .venv\\Scripts\\python.exe scripts\\%s ...\n"
            "  Refusing to package rather than skipping the seal check."
            % (path, type(exc).__name__, exc, Path(__file__).name)
        ) from exc
    missing = [attr for attr in DRIVER_SEAL_API if not hasattr(module, attr)]
    if missing:
        raise BlindSetError(
            "%s does not expose %s -- the seal definition moved or was renamed. "
            "Refusing to package with a seal check this module cannot perform."
            % (DRIVER_FILENAME, ", ".join(missing))
        )
    _require_sealed_toplevel(module)
    return module


def _require_sealed_toplevel(module) -> None:
    """G2: refuse a driver whose seal does not cover the deciding fields.

    Checked by NAME against the driver's own ``SEAL_TOPLEVEL_FIELDS`` rather
    than by version string, because a driver rolled back to the rows-only
    seal-v1 body could still be labelled "seal-v2". If ``impostor_tier`` is not
    inside the hash, a one-character edit turns a Tier-C panel that CANNOT
    return GO into a Tier-A panel that can, and every seal in the chain still
    verifies.
    """
    covered = set()
    for field in getattr(module, "SEAL_TOPLEVEL_FIELDS", ()) or ():
        covered.add(str(field))
    uncovered = [f for f in REQUIRED_SEALED_TOPLEVEL if f not in covered]
    if not uncovered:
        return
    raise BlindSetError(
        "%s computes seal %r, but that seal does NOT cover %d decision-bearing "
        "top-level field(s): %s.\n"
        "  Its SEAL_TOPLEVEL_FIELDS is: %s\n"
        "  A seal certifies only what it hashed. With those fields outside it, "
        "editing impostor_tier from 'C' to 'B' (or trimming parent_voices to "
        "hide a parent who has no candidate clips) is a text edit that breaks "
        "no seal and yields a GO-capable panel.\n"
        "  Refusing to package: this module cannot verify what the driver does "
        "not seal, and packaging anyway would print a seal-verified banner over "
        "an unverified decision."
        % (
            DRIVER_FILENAME,
            str(getattr(module, "SEAL_VERSION", "<none>")),
            len(uncovered),
            ", ".join(uncovered),
            ", ".join(str(f) for f in
                      (getattr(module, "SEAL_TOPLEVEL_FIELDS", ()) or ()))
            or "(empty)",
        )
    )


# --------------------------------------------------------------------------
# Discovery -- manifest is authoritative, full stop
# --------------------------------------------------------------------------


def _load_manifest(render_dir: Path) -> Tuple[Dict[str, ClipSpec], dict]:
    """Parse ``manifest.json``. Returns ({filename: ClipSpec}, the whole doc)."""
    manifest_path = render_dir / "manifest.json"
    if not manifest_path.is_file():
        raise BlindSetError(
            "no manifest.json in %s -- it is the ONLY source of clip provenance.\n"
            "  There is deliberately no filename fallback: a filename is\n"
            "  attacker-controlled, and the fallback once seated the known-garbage\n"
            "  lo-fi anchor into a panel as a real candidate at exit 0.\n"
            "  Re-run scripts/storytime_spike2.py so it writes the manifest."
            % render_dir
        )
    try:
        raw = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise BlindSetError(
            "manifest.json is present but unreadable: %s" % (exc,)
        ) from exc
    doc = raw if isinstance(raw, dict) else {"clips": raw}
    entries = doc.get("clips")
    if not isinstance(entries, list):
        raise BlindSetError("manifest.json must hold a list under 'clips'")
    if not entries:
        raise BlindSetError("manifest.json lists zero clips")

    out: Dict[str, ClipSpec] = {}
    for i, entry in enumerate(entries):
        if not isinstance(entry, dict):
            raise BlindSetError("manifest.json clips[%d] is not an object" % i)
        try:
            fname = str(entry["file"])
            engine = str(entry["engine"]).strip().lower()
            voice = str(entry["voice"]).strip()
            page = str(entry["page"]).strip()
        except KeyError as exc:
            raise BlindSetError(
                "manifest.json clips[%d] is missing required field %s "
                "(need file, engine, voice, page)" % (i, exc)
            ) from exc
        role = entry.get("anchor_role")
        if role is None:
            if engine not in ENGINE_ROLES:
                raise BlindSetError(
                    "manifest.json clips[%d] (%s) has unknown engine '%s' and no "
                    "explicit anchor_role -- state one of %s"
                    % (i, fname, engine, ", ".join(VALID_ROLES))
                )
            role = ENGINE_ROLES[engine]
        role = str(role).strip().lower()
        if role not in VALID_ROLES:
            raise BlindSetError(
                "manifest.json clips[%d] (%s) has anchor_role '%s'; must be one of %s"
                % (i, fname, role, ", ".join(VALID_ROLES))
            )
        standin = bool(entry.get(STANDIN_KEY, False))
        gender_raw = entry.get("gender")
        gender = None if gender_raw is None else str(gender_raw).strip().lower()
        wer_raw = entry.get("wer")
        try:
            wer = None if wer_raw is None else float(wer_raw)
        except (TypeError, ValueError):
            raise BlindSetError(
                "manifest.json clips[%d] (%s) has a non-numeric wer %r"
                % (i, fname, wer_raw)
            ) from None
        if Path(fname).name != fname:
            raise BlindSetError(
                "manifest.json clips[%d] names '%s' -- 'file' must be a bare "
                "filename inside the render dir, not a path" % (i, fname)
            )
        if not fname.lower().endswith(".wav"):
            raise BlindSetError(
                "manifest.json clips[%d] names '%s' -- clips must be .wav" % (i, fname)
            )
        path = render_dir / fname
        if not path.is_file():
            raise BlindSetError(
                "manifest.json clips[%d] names '%s' but that file is not in %s -- a "
                "manifest entry without a file on disk means the render dir and the "
                "manifest disagree; refusing rather than shrinking the panel"
                % (i, fname, render_dir)
            )
        if path.name in out:
            raise BlindSetError("manifest.json lists '%s' more than once" % path.name)
        out[path.name] = ClipSpec(
            path,
            engine,
            voice,
            page,
            role,
            standin,
            "manifest",
            gender=gender,
            sha256=str(entry.get("sha256") or "").strip().lower(),
            wer=wer,
            wer_gated=entry.get("wer_gated") is True,
            clip_source=str(entry.get("source") or "").strip().lower(),
        )
    return out, doc


def discover_clips(render_dir: Path) -> Tuple[List[ClipSpec], dict]:
    """Every ``.wav`` in ``render_dir``, attributed strictly from manifest.json.

    Raises :class:`BlindSetError` if the render dir holds a ``.wav`` the manifest
    does not list, or the manifest lists a file the render dir does not hold.
    Neither side is ever tolerated: an unlisted wav is how a garbage clip gets
    seated as a candidate, and a missing file is how an anchor silently vanishes.
    """
    if not render_dir.is_dir():
        raise BlindSetError("render dir does not exist: %s" % render_dir)

    wavs = sorted(
        (p for p in render_dir.iterdir() if p.is_file() and p.suffix.lower() == ".wav"),
        key=lambda p: p.name,
    )
    if not wavs:
        raise BlindSetError("render dir holds no .wav files: %s" % render_dir)

    manifest, doc = _load_manifest(render_dir)

    unlisted = [p.name for p in wavs if p.name not in manifest]
    if unlisted:
        raise BlindSetError(
            "%d .wav file(s) in the render dir are NOT listed in manifest.json:\n%s\n"
            "  manifest.json is authoritative. A file it does not vouch for has no\n"
            "  provenance, and guessing provenance from the filename is exactly how\n"
            "  a known-garbage clip gets seated into a panel as a real candidate.\n"
            "  There is no --allow-unlisted flag and there will not be one.\n"
            "  Fix by deleting the stray file, or by re-running the driver so the\n"
            "  manifest covers it. Render dir: %s"
            % (len(unlisted), "\n".join("  - " + n for n in unlisted), render_dir)
        )

    return [manifest[p.name] for p in wavs], doc


# --------------------------------------------------------------------------
# Validation
# --------------------------------------------------------------------------


def describe_wav(path: Path) -> str:
    """Human-readable format string, or an explanation of why it is unreadable."""
    try:
        with wave.open(str(path), "rb") as w:
            rate = w.getframerate()
            return "%d Hz, %d ch, %d-bit, %s, %.2f s" % (
                rate,
                w.getnchannels(),
                w.getsampwidth() * 8,
                w.getcomptype(),
                (w.getnframes() / rate) if rate else 0.0,
            )
    except Exception as exc:  # wave.Error, EOFError, OSError
        return "unreadable as PCM WAV (%s: %s)" % (type(exc).__name__, exc)


def check_wav_format(path: Path) -> Optional[str]:
    """None if the file meets protocol section 2, else the reason it does not."""
    try:
        with wave.open(str(path), "rb") as w:
            rate = w.getframerate()
            chans = w.getnchannels()
            width = w.getsampwidth()
            comp = w.getcomptype()
            frames = w.getnframes()
    except Exception as exc:
        return "not readable as uncompressed PCM WAV (%s: %s)" % (
            type(exc).__name__,
            exc,
        )

    problems = []
    if comp != "NONE":
        problems.append("compression=%s (want NONE)" % comp)
    if rate != REQUIRED_SAMPLE_RATE:
        problems.append("%d Hz (want %d)" % (rate, REQUIRED_SAMPLE_RATE))
    if chans != REQUIRED_CHANNELS:
        problems.append("%d channels (want %d)" % (chans, REQUIRED_CHANNELS))
    if width != REQUIRED_SAMPWIDTH_BYTES:
        problems.append(
            "%d-bit (want %d-bit)" % (width * 8, REQUIRED_SAMPWIDTH_BYTES * 8)
        )
    if frames <= 0:
        problems.append("zero audio frames")
    elif rate and (frames / rate) < MIN_CLIP_SEC:
        problems.append(
            "%.2f s (want >= %.1f s -- a storybook page is 60-110 words; a clip "
            "this short is a stub tone or a truncated render, not a page)"
            % (frames / rate, MIN_CLIP_SEC)
        )
    return "; ".join(problems) if problems else None


_HEX = set("0123456789abcdef")


def _is_sha256(value: str) -> bool:
    return len(value) == 64 and all(ch in _HEX for ch in value)


def verify_integrity(
    render_dir: Path,
    clips: Sequence[ClipSpec],
    doc: dict,
    driver,
    self_test: bool = False,
    notes: Optional[List[str]] = None,
) -> Dict[str, str]:
    """K1/K2/K5/K6. Returns {filename: sha256}; raises with EVERY problem found.

    Nothing in this module may act on a manifest field before this has run. The
    checks are deliberately all-at-once rather than first-failure: an operator
    repairing a tampered render dir needs the whole list, and a single reported
    reason invites a one-field patch and a re-run.

    K1  the driver's own ``verify_manifest`` re-checks per-clip sha256 against
        the bytes, the top-level seal against the attributions, and the impostor
        tier against noise floors re-measured from the audio. Called, not
        re-implemented: one owner for the seal.
    K2  a clip row is refused unless the DRIVER ran its text gate on THESE
        bytes. ``wer_gated`` is a sealed field and the driver only sets it true
        when the digest the gate read still equals the row's ``sha256``, so
        "sealed + sha256 matches the bytes" is what makes the text verdict
        re-verifiable here.
    K5  two roster entries with identical audio would be scored as two
        independent observations of one recording.
    K6  the bytes on disk, compared against the driver's stand-in fingerprint
        file on EVERY build -- never skipped by a CLI flag. ``mode`` is sealed
        under seal-v2 and ``selftest_standin`` is not, but an attacker holding
        the driver can re-seal either shape, so the manifest decides only the
        DIRECTION of the comparison; the audio decides the verdict.

    ``notes`` (optional out-param): a list this function appends operator-facing
    status lines to -- currently K6's one-line "what was compared, and against
    how many fingerprints". Status is not a problem: problems raise, notes print.
    """
    problems: List[str] = []

    # --- K1: bytes <-> attributions, via the ONE owner of the seal -----------
    for line in driver.verify_manifest(render_dir):
        problems.append("K1 %s" % line)
    # G2: the version must be PRESENT and CURRENT. An absent seal_version used
    # to pass this check silently ("if seal_version and ..."), which is exactly
    # the seal-v1 shape: a manifest whose top-level fields were never sealed.
    seal_version = str(doc.get("seal_version") or "")
    if seal_version != driver.SEAL_VERSION:
        problems.append(
            "K1 manifest seal_version is %s but this packager requires %r. A "
            "seal only certifies the fields it hashed: %s did not cover the "
            "decision-bearing top-level fields (%s), so a seal that 'matched' "
            "would say nothing about impostor_tier, gate4_valid, go_capable or "
            "parent_voices -- the fields the GO/VOID decision rests on. "
            "Re-render this set with the current driver; do NOT hand-repair "
            "the manifest."
            % (repr(seal_version) if seal_version else "ABSENT",
               driver.SEAL_VERSION,
               repr(seal_version) if seal_version else "an unversioned seal",
               ", ".join(REQUIRED_SEALED_TOPLEVEL))
        )

    digests = {c.path.name: _sha256(c.path) for c in clips}

    # --- K2: no clip without a driver-gated text verdict bound to its bytes --
    for c in clips:
        exempt = c.engine == UNGATED_ENGINE and c.anchor_role == UNGATED_ROLE
        if not _is_sha256(c.sha256):
            problems.append(
                "K2 %s carries no usable sha256 (%r), so its text verdict is "
                "bound to nothing" % (c.path.name, c.sha256)
            )
        elif c.sha256 != digests[c.path.name]:
            # verify_manifest already says this; repeat it in K2's voice because
            # it is ALSO what invalidates the row's wer_gated claim.
            problems.append(
                "K2 %s: the text gate's verdict belongs to bytes %s..., the file "
                "on disk hashes to %s.... A gated verdict does not transfer to "
                "different audio."
                % (c.path.name, c.sha256[:12], digests[c.path.name][:12])
            )
        if exempt:
            if c.wer is None:
                problems.append(
                    "K2 %s is the lo-fi garbage anchor, which is measured but not "
                    "gated -- yet it carries no measured wer at all, so nothing "
                    "transcribed it" % c.path.name
                )
            continue
        if not c.wer_gated:
            problems.append(
                "K2 %s has wer_gated != true. Only the lo-fi garbage anchor "
                "(engine=%s, anchor_role=%s) may be ungated; every other clip "
                "must have been transcribed by the driver and matched against "
                "the frozen page. A clip that entered by hand and was never "
                "transcribed may not be scored."
                % (c.path.name, UNGATED_ENGINE, UNGATED_ROLE)
            )
        if c.wer is None:
            problems.append(
                "K2 %s claims wer_gated but records no wer -- a gate that "
                "produced no number did not run" % c.path.name
            )
        checks = None
        for row in doc.get("clips") or []:
            if isinstance(row, dict) and str(row.get("file")) == c.path.name:
                checks = row.get("wer_checks")
                break
        if not isinstance(checks, dict):
            problems.append(
                "K2 %s records no wer_checks {repeat_ngram, unmatched_span}; the "
                "structural text checks are what hold when the WER threshold "
                "does not (capture-sourced clips are gated on them alone)"
                % c.path.name
            )
        else:
            flagged = [k for k in ("repeat_ngram", "unmatched_span") if checks.get(k)]
            if flagged:
                problems.append(
                    "K2 %s: structural text check(s) %s flagged a defect "
                    "(a repeated n-gram or a dropped/invented span). Protocol "
                    "section 4 makes that disqualifying; it may not be scored."
                    % (c.path.name, ", ".join(flagged))
                )

    # --- K5: byte-identical clips under two tokens --------------------------
    by_digest: Dict[str, List[ClipSpec]] = {}
    for c in clips:
        by_digest.setdefault(digests[c.path.name], []).append(c)
    for digest, group in sorted(by_digest.items()):
        if len(group) > 1:
            problems.append(
                "K5 %d roster entries hold BYTE-IDENTICAL audio (sha256 %s...): "
                "%s. Two tokens over one recording are not two observations -- "
                "the panel would score the same audio twice, under two roles, "
                "and the scorer would treat the pair as independent."
                % (
                    len(group),
                    digest[:12],
                    "; ".join(
                        "%s (%s/%s)" % (c.path.name, c.anchor_role, c.engine)
                        for c in sorted(group, key=lambda x: x.path.name)
                    ),
                )
            )

    # --- K6: byte-bound stand-in check -- ALWAYS RUNS -----------------------
    # This was once wrapped in "if not self_test:", argued as: the flag is the
    # operator saying "this is the wiring proof", and the NOT-AN-AUDITION stamp
    # is what makes the artifacts unusable. That argument is WRONG, and round 4
    # disproved it by execution. The stamp is a text file the scorer never reads
    # and an attacker deletes. Every other layer keys off a field an editor can
    # rewrite: ``mode`` and ``impostor_tier`` are sealed but re-sealable with the
    # driver's own public ``compute_seal``; ``selftest_standin`` and the KEY's
    # ``self_test``/``go_capable`` are covered by nothing. K6's byte comparison
    # is the one link no edit and no re-seal reaches -- and it was the only link
    # an operator-supplied flag could switch off, so the laundering chain simply
    # passed --self-test: 16 Kokoro stand-ins scored VERDICT: GO at exit 0, as
    # "every parent voice (mom, dad)".
    # Do not re-add the skip. The flag is input; the bytes are evidence. Only the
    # DIRECTION of the check varies, and it is read from the manifest's sealed
    # ``mode``, never from the flag.
    k6_problems, k6_status = _standin_digest_check(digests, clips, doc, self_test)
    problems.extend(k6_problems)
    if notes is not None and k6_status:
        notes.append(k6_status)

    if problems:
        raise BlindSetError(
            "refusing: the manifest does not vouch for the bytes on disk "
            "(%d problem(s)):\n%s\n"
            "  A manifest entry is not evidence; the entry BOUND TO THE BYTES "
            "is. Re-run scripts/storytime_spike2.py to produce a fresh sealed "
            "manifest -- do not hand-edit one." % (len(problems), "\n".join(
                "  - " + p for p in problems
            ))
        )
    return digests


def _standin_fingerprints() -> Tuple[Dict[str, str], Optional[str]]:
    """({sha256: clip name}, note). The note explains an unusable/absent file."""
    path = Path(__file__).resolve().parent.parent / STANDIN_HASHES_REL
    if not path.is_file():
        return {}, (
            "self-test stand-in fingerprint file %s is ABSENT, so the byte-bound "
            "stand-in check did not run. It is written by "
            "`storytime_spike2.py --self-test`; on a machine that has never run "
            "one, this is expected." % path
        )
    try:
        doc = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        return {}, (
            "self-test stand-in fingerprint file %s is UNREADABLE (%s), so the "
            "byte-bound stand-in check did not run" % (path, exc)
        )
    digests = None
    if isinstance(doc, dict):
        for key in ("sha256", "digests"):
            if isinstance(doc.get(key), dict):
                digests = doc[key]
                break
    if not isinstance(digests, dict):
        return {}, (
            "self-test stand-in fingerprint file %s holds no name->sha256 map, "
            "so the byte-bound stand-in check did not run" % path
        )
    out: Dict[str, str] = {}
    for name, digest in digests.items():
        text = str(digest).strip().lower()
        if _is_sha256(text):
            out[text] = str(name)
    return out, None


def manifest_declares_selftest(doc: dict) -> bool:
    """Does the manifest's SEALED ``mode`` field say self-test?

    Read from the manifest, never from the CLI flag. Under seal-v2 ``mode`` is
    inside the seal, so flipping it costs a re-seal; the flag costs a keystroke
    and is covered by nothing at all. Anything not recognisably a self-test mode
    -- absent, empty, misspelled -- reads as AUDITION, the strict direction, so
    a manifest cannot buy the lenient branch by being vague.
    """
    mode = str(doc.get("mode") or "").strip().lower()
    return mode in ("self-test", "selftest")


def _standin_digest_check(
    digests: Dict[str, str],
    clips: Sequence[ClipSpec],
    doc: dict,
    self_test: bool = False,
) -> Tuple[List[str], str]:
    """K6. Compare the clip BYTES against the driver's stand-in fingerprints.

    Returns ``(problems, status)``. This always runs -- see the call site for
    why the ``--self-test`` skip was removed. Only the direction changes, and it
    is read from the manifest's sealed ``mode``, never from the flag:

    * audition  -- NO clip may be a known self-test stand-in. This is what stops
      a laundered self-test set (``mode`` re-sealed to "audition", every
      ``selftest_standin`` cleared) from packaging as a real panel, and it fires
      whether or not ``--self-test`` was passed.
    * self-test -- every ceiling-anchor clip MUST be a known stand-in. A
      self-test whose human anchors are not the driver's Kokoro stand-ins is an
      error in its own right: either real family recordings are being pushed
      down the throwaway path, or the fingerprint record no longer covers the
      bytes in this tree -- and in that second case the audition direction of
      this same check is running against a stale record.

    ``self_test`` (the flag) is used for ONE thing: naming it in the refusal, so
    an operator who reached a refusal by passing it is told the flag did not,
    and no longer can, turn the check off.
    """
    known, note = _standin_fingerprints()
    expect_standins = manifest_declares_selftest(doc)
    declared = str(doc.get("mode") or "ABSENT")
    flag_note = (
        "" if not self_test
        else "  (--self-test was passed; it no longer switches this check off.)"
    )

    if not known:
        note = note or (
            "%s parsed but holds no usable sha256 entries" % STANDIN_HASHES_REL
        )
        if expect_standins:
            # The ONLY exemption, and it is a bootstrap rather than a skip:
            # --self-test IS the generator of the fingerprint file, and the
            # driver writes it AFTER this packaging step, so on a fresh clone
            # there is legitimately nothing to compare against on the first run.
            # The driver's own load_standin_hashes carries the same exemption,
            # in the same direction, for the same reason. Announced on every
            # build; never silent, and never available to mode=audition.
            return [], (
                "K6 stand-in bytes NOT compared: %s. Allowed only because this "
                "manifest declares mode=self-test -- the path that GENERATES "
                "that file. A manifest declaring mode=audition refuses here."
                % note
            )
        return (
            [
                "K6 the byte-bound stand-in check COULD NOT RUN: %s. It is the "
                "only check in this packager that an attacker holding the driver "
                "cannot re-seal past, so a set declaring mode=audition is refused "
                "rather than built without it -- otherwise a panel of self-test "
                "stand-ins packages as a real audition. Fix: restore the file, or "
                "run 'python scripts/storytime_spike2.py --self-test' once to "
                "regenerate it, then re-run." % note
            ],
            "",
        )

    out: List[str] = []

    if expect_standins:
        anchors = [c for c in clips if c.engine == ENGINE_HUMAN or c.standin]
        for c in sorted(anchors, key=lambda x: x.path.name):
            if digests[c.path.name] in known:
                continue
            out.append(
                "K6 %s is a %s-engine ceiling anchor in a set whose manifest "
                "declares mode=self-test, but its bytes are NOT a known "
                "stand-in (sha256 %s... is absent from %s). In self-test mode "
                "this check is INVERTED and still byte-bound: the anchors must "
                "BE the driver's Kokoro stand-ins. Either real recordings are "
                "being packaged down the self-test path (where they are stamped "
                "%s and thrown away), or the fingerprint record no longer covers "
                "this tree -- which would leave the audition direction of this "
                "same check comparing against a stale record. Fix: re-run "
                "'python scripts/storytime_spike2.py --self-test', which "
                "rewrites %s from the stand-ins it renders."
                % (c.path.name, c.engine, digests[c.path.name][:12],
                   STANDIN_HASHES_REL, SELFTEST_MARKER_FILENAME,
                   STANDIN_HASHES_REL)
            )
        status = (
            "K6 bytes compared against %d stand-in fingerprint(s): all %d "
            "ceiling-anchor clip(s) ARE known self-test stand-ins, as "
            "mode=self-test requires." % (len(known), len(anchors))
        )
        return out, ("" if out else status)

    for c in sorted(clips, key=lambda x: x.path.name):
        hit = known.get(digests[c.path.name])
        if hit:
            out.append(
                "K6 %s IS a known self-test stand-in (its bytes match %s in %s), "
                "in a set whose manifest declares mode=%s.%s Under seal-v2 "
                "'mode' IS a sealed field and 'selftest_standin' is not -- but "
                "sealed only means the driver wrote it, and compute_seal is "
                "public API, so one re-seal buys both. This check reads the "
                "audio, which no re-seal rewrites. A stand-in is a synthetic "
                "placeholder for a parent's voice; scoring it produces a "
                "clone-quality verdict about a voice nobody in this family has."
                % (c.path.name, hit, STANDIN_HASHES_REL, declared, flag_note)
            )
    status = (
        "K6 bytes compared against %d stand-in fingerprint(s): no clip in this "
        "set is a known self-test stand-in (mode=%s)." % (len(known), declared)
    )
    return out, ("" if out else status)


def check_impostors(clips: Sequence[ClipSpec]) -> None:
    """K3: the impostor spec this module's own error text already asserted.

    The round-3 verifier built a panel at exit 0 with (a) two FEMALE impostor
    clips named ``impostor_mom`` / ``impostor_mom2`` -- the old check counted
    distinct voice STRINGS, not genders -- and (b) both impostors declared
    ``engine: kokoro``, an engine no candidate uses, so the "same engine" clause
    in the refusal text was prose only.

    Gender is read from the manifest's EXPLICIT, SEALED ``gender`` field and is
    never inferred from a voice id.
    """
    impostors = [c for c in clips if c.anchor_role == ROLE_IMPOSTOR]
    candidates = [c for c in clips if c.anchor_role == ROLE_CANDIDATE]
    if not impostors or not candidates:
        return  # check_anchors owns the "absent entirely" refusals

    reasons: List[str] = []

    # --- one impostor per gender, from the sealed gender field ---------------
    by_gender: Dict[Optional[str], List[ClipSpec]] = {}
    for c in impostors:
        by_gender.setdefault(c.gender, []).append(c)
    unstated = by_gender.pop(None, [])
    if unstated:
        reasons.append(
            "%d impostor clip(s) state no gender: %s. Gate 4 is a per-gender "
            "false-accept control, and gender is read from the manifest's "
            "explicit sealed 'gender' field -- never guessed from a voice id "
            "like 'impostor_mom', which is exactly how two FEMALE impostors "
            "once passed for one of each."
            % (len(unstated), ", ".join(c.path.name for c in unstated))
        )
    bad_gender = {g: v for g, v in by_gender.items() if g not in IMPOSTOR_GENDERS}
    if bad_gender:
        reasons.append(
            "impostor gender(s) %s are not one of %s"
            % (
                ", ".join(repr(g) for g in sorted(bad_gender, key=str)),
                "/".join(IMPOSTOR_GENDERS),
            )
        )
    # EXACTLY ONE impostor IDENTITY per gender. The count is over VOICES, not
    # clips: the driver may render the same impostor voice on several pages, and
    # that is one impostor reading two pages, not two impostors. What must never
    # happen is two different non-family people standing in for one gender (the
    # other gender then has none), or one voice serving both genders.
    voices_by_gender: Dict[str, set] = {}
    for gender, group in by_gender.items():
        voices_by_gender[str(gender)] = {c.voice for c in group}
    for gender in IMPOSTOR_GENDERS:
        got = voices_by_gender.get(gender, set())
        if len(got) != 1:
            reasons.append(
                "%d %s impostor voice(s) (%s); Gate 4 needs EXACTLY one per "
                "gender. Two identities standing in for one gender control that "
                "gender twice and the other not at all, and 'that sounds like a "
                "man' then reads as 'that sounds like Dad'."
                % (
                    len(got),
                    gender,
                    ", ".join(sorted(got)) or "none",
                )
            )
    shared = set()
    for a in IMPOSTOR_GENDERS:
        for b in IMPOSTOR_GENDERS:
            if a < b:
                shared |= voices_by_gender.get(a, set()) & voices_by_gender.get(b, set())
    if shared:
        reasons.append(
            "impostor voice(s) %s are declared under more than one gender"
            % ", ".join(sorted(shared))
        )

    # --- same engine as the candidates it controls --------------------------
    candidate_engines = {c.engine for c in candidates}
    stray = sorted({c.engine for c in impostors} - candidate_engines)
    if stray:
        reasons.append(
            "impostor engine(s) %s are not used by any candidate (candidates "
            "use %s). An impostor rendered by a different engine is rejectable "
            "on engine artifacts alone, with zero identity information, which "
            "is the same free pass Tier C gives on channel."
            % (", ".join(stray), ", ".join(sorted(candidate_engines)))
        )

    # --- pages: the impostor must sit on pages the candidates read -----------
    # Two conjuncts, both enforced:
    #   * no impostor on a page NO candidate reads -- a listener would then
    #     reject it on unfamiliar TEXT rather than on identity;
    #   * no candidate page without an impostor -- those cells would have no
    #     false-accept control at all.
    # A per-(gender, page) impostor is reported, not required: adding one is a
    # change to the driver's render matrix, and its absence wastes a control
    # rather than inflating a score. See impostor_page_coverage().
    candidate_pages = {c.page for c in candidates}
    for c in impostors:
        if c.page not in candidate_pages:
            reasons.append(
                "impostor %s reads page %s, which no candidate reads (%s). A "
                "listener then rejects it on unfamiliar TEXT rather than on "
                "identity."
                % (
                    c.path.name,
                    c.page,
                    ", ".join(sorted(candidate_pages)) or "none",
                )
            )
    uncovered = sorted(candidate_pages - {c.page for c in impostors})
    if uncovered:
        reasons.append(
            "page(s) %s carry candidate clips but no impostor at all, so those "
            "cells have no false-accept control. The impostors must between "
            "them cover every page the candidates read (%s)."
            % (", ".join(uncovered), ", ".join(sorted(candidate_pages)))
        )

    if reasons:
        raise BlindSetError(
            "refusing: the impostor set cannot serve as a false-accept control "
            "(validity Gate 4):\n"
            + "\n".join("  - " + r for r in reasons)
            + "\n  impostors: %s"
            % (
                "; ".join(
                    "%s [gender=%s engine=%s voice=%s page=%s]"
                    % (c.path.name, c.gender, c.engine, c.voice, c.page)
                    for c in sorted(impostors, key=lambda x: x.path.name)
                )
            )
        )


def impostor_page_coverage(clips: Sequence[ClipSpec]) -> Dict[str, object]:
    """Per-(gender, page) cells that have no gender-matched impostor.

    Reported, not refused: an impostor on SOME page the gender reads controls
    identity for that voice, and requiring one per gender per page is a change
    to the driver's render matrix, not to this packager. Recorded in the key so
    the scorer can state the limitation instead of discovering it.
    """
    impostors = [c for c in clips if c.anchor_role == ROLE_IMPOSTOR]
    candidates = [c for c in clips if c.anchor_role == ROLE_CANDIDATE]
    have = {(c.gender, c.page) for c in impostors}
    want = {(c.gender, c.page) for c in candidates}
    missing = sorted(
        "%s/%s" % (g, p) for g, p in (want - have)
    )
    return {
        "impostor_cells": sorted("%s/%s" % (g, p) for g, p in have),
        "candidate_cells": sorted("%s/%s" % (g, p) for g, p in want),
        "cells_without_a_gender_and_page_matched_impostor": missing,
        "note": (
            "every page carrying candidates also carries an impostor (enforced), "
            "and every impostor sits on a page its gender-matched candidates "
            "read (enforced). A per-(gender, page) impostor is NOT enforced -- "
            "adding one is a change to the driver's render matrix."
        ),
    }


def check_standins(clips: Sequence[ClipSpec], declared_mode, self_test: bool) -> None:
    """B5: a self-test stand-in must never reach a real family panel."""
    if self_test:
        return
    marked = [c.path.name for c in clips if c.standin]
    reasons: List[str] = []
    if marked:
        reasons.append(
            "%d clip(s) carry manifest flag '%s': %s"
            % (len(marked), STANDIN_KEY, ", ".join(marked))
        )
    if declared_mode and declared_mode.strip().lower() in ("self-test", "selftest"):
        reasons.append("manifest.json declares mode=%r" % declared_mode)
    if reasons:
        raise BlindSetError(
            "refusing to build a REAL panel from self-test material:\n"
            + "\n".join("  - " + r for r in reasons)
            + "\n  Stand-ins are synthetic placeholders for the parents' own voices."
            "\n  Scoring them would produce a clone-quality verdict about a voice"
            "\n  nobody in the family has. If you meant to exercise the packaging"
            "\n  path, pass --self-test (the listening dir is then stamped %s and"
            "\n  the artifacts are unusable as an audition)." % SELFTEST_MARKER_FILENAME
        )


def check_anchors(clips: Sequence[ClipSpec]) -> None:
    """Refuse any set the protocol cannot score. Raises :class:`BlindSetError`."""
    roles: Dict[str, List[str]] = {}
    for c in clips:
        roles.setdefault(c.anchor_role, []).append(c.path.name)
    engines = {c.engine for c in clips}
    impostors = [c for c in clips if c.anchor_role == ROLE_IMPOSTOR]
    impostor_voices = {c.voice for c in impostors}

    reasons: List[str] = []
    if not roles.get(ROLE_GOOD):
        reasons.append(
            "no known-good anchor (%s) in the set -- protocol section 3 makes it "
            "mandatory; without it validity gates 1 and 3 cannot be computed and "
            "the panel is VOID before it starts" % ROLE_GOOD
        )
    if not roles.get(ROLE_GARBAGE):
        reasons.append(
            "no known-garbage anchor (%s) in the set -- protocol section 3 makes "
            "it mandatory; without it there is no evidence the panel can hear bad "
            "audio (validity gate 1)" % ROLE_GARBAGE
        )
    missing_kinds = [e for e in PROTOCOL_ANCHOR_ENGINES if e not in engines]
    if missing_kinds:
        reasons.append(
            "missing protocol anchor kind(s): %s -- section 3 requires HUMAN + "
            "KOKORO + LOFI in the same blind set (gate 1 needs kokoro-lofi, gate 2 "
            "needs human-kokoro, gate 3 needs human-lofi)" % ", ".join(missing_kinds)
        )
    if not impostors:
        reasons.append(
            "no impostor anchor (%s) in the set -- validity gate 4 is the ONLY "
            "false-accept control on the identity axis. Without it 'that sounds "
            "like Dad' is indistinguishable from 'that sounds like a man' and the "
            "GO criterion is unfalsifiable" % ROLE_IMPOSTOR
        )
    elif len(impostors) < MIN_IMPOSTOR_CLIPS:
        reasons.append(
            "only %d impostor clip(s) (%s); gate 4 needs %d -- one FEMALE impostor "
            "controlling the mom cells and one MALE impostor controlling the dad "
            "cells. An impostor of the wrong gender controls nothing"
            % (
                len(impostors),
                ", ".join(c.path.name for c in impostors),
                MIN_IMPOSTOR_CLIPS,
            )
        )
    elif len(impostor_voices) < MIN_IMPOSTOR_VOICES:
        reasons.append(
            "all %d impostor clips use one voice (%s) -- two impostors from a "
            "single voice control one gender twice and the other not at all. Use "
            "distinct non-family voices, one per gender"
            % (len(impostors), ", ".join(sorted(impostor_voices)))
        )
    if not roles.get(ROLE_CANDIDATE):
        reasons.append("no candidate clips in the set -- nothing would be decided")

    if reasons:
        raise BlindSetError(
            "refusing to build an unscorable blind set:\n"
            + "\n".join("  - " + r for r in reasons)
            + "\n  present roles  : %s\n  present engines: %s"
            % (
                ", ".join("%s=%d" % (k, len(v)) for k, v in sorted(roles.items()))
                or "none",
                ", ".join(sorted(engines)) or "none",
            )
        )


# --------------------------------------------------------------------------
# Ordering (B3)
# --------------------------------------------------------------------------


def order_violations(seq: Sequence[ClipSpec]) -> List[str]:
    """Every ORDER_CONSTRAINTS breach in ``seq`` (scored slots, 1-indexed)."""
    bad: List[str] = []
    n = len(seq)
    for i in range(1, n):
        if seq[i].anchor_role == seq[i - 1].anchor_role:
            bad.append("C1 slots %d-%d both %s" % (i, i + 1, seq[i].anchor_role))
        if seq[i].engine == seq[i - 1].engine:
            bad.append("C2 slots %d-%d both engine %s" % (i, i + 1, seq[i].engine))
    if n and seq[0].anchor_role != ROLE_CANDIDATE:
        bad.append("C3 slot 1 is %s, not a candidate" % seq[0].anchor_role)
    garbage_at = [i for i, c in enumerate(seq) if c.anchor_role == ROLE_GARBAGE]
    for a, b in zip(garbage_at, garbage_at[1:], strict=False):
        if b - a < GARBAGE_MIN_GAP:
            bad.append(
                "C4 garbage anchors at slots %d and %d are %d apart (want >= %d)"
                % (a + 1, b + 1, b - a, GARBAGE_MIN_GAP)
            )
    cand_at = [i for i, c in enumerate(seq) if c.anchor_role == ROLE_CANDIDATE]
    need = len(cand_at) // 2
    half = (n + 1) // 2
    first = sum(1 for i in cand_at if i < half)
    second = len(cand_at) - first
    if first < need or second < need:
        bad.append(
            "C5 candidates split %d/%d across the halves (want >= %d in each)"
            % (first, second, need)
        )
    return bad


def _try_order(
    clips: Sequence[ClipSpec], rng: random.Random
) -> Optional[List[ClipSpec]]:
    """One randomized greedy pass honouring C1/C2/C3; None on a dead end."""
    remaining = list(clips)
    seq: List[ClipSpec] = []
    while remaining:
        if seq:
            prev = seq[-1]
            idxs = [
                i
                for i, c in enumerate(remaining)
                if c.anchor_role != prev.anchor_role and c.engine != prev.engine
            ]
        else:
            idxs = [
                i for i, c in enumerate(remaining) if c.anchor_role == ROLE_CANDIDATE
            ]
        if not idxs:
            return None
        seq.append(remaining.pop(rng.choice(idxs)))
    return seq


def constrained_order(
    clips: Sequence[ClipSpec], rng: random.Random, who: str
) -> List[ClipSpec]:
    """A play order satisfying every constraint, or an abort naming the roster.

    Never relaxes a constraint. An unsatisfiable roster is a real finding about
    the roster (too few engines, too many of one role) and must be fixed by
    rendering more clips, not by quietly shipping a clustered order.
    """
    base = sorted(clips, key=lambda c: c.path.name)
    for _ in range(MAX_ORDER_ATTEMPTS):
        seq = _try_order(base, rng)
        if seq is None:
            continue
        if not order_violations(seq):
            return seq
    roles: Dict[str, int] = {}
    engines: Dict[str, int] = {}
    for c in base:
        roles[c.anchor_role] = roles.get(c.anchor_role, 0) + 1
        engines[c.engine] = engines.get(c.engine, 0) + 1
    raise BlindSetError(
        "no play order for listener '%s' satisfies the ordering constraints after "
        "%d attempts.\n  Constraints (never relaxed):\n%s\n"
        "  roster roles  : %s\n  roster engines: %s\n"
        "  This is a roster problem, not an ordering problem: with these counts a "
        "non-clustered order does not exist. Render more clips (or fewer of the "
        "dominant engine) and re-run. Shipping a clustered order would let the "
        "panel learn the grouping and would put candidates under fatigue."
        % (
            who,
            MAX_ORDER_ATTEMPTS,
            "\n".join("    - " + c for c in ORDER_CONSTRAINTS),
            ", ".join("%s=%d" % kv for kv in sorted(roles.items())),
            ", ".join("%s=%d" % kv for kv in sorted(engines.items())),
        ),
    )


def listener_seed(seed: int, listener: str) -> int:
    """Deterministic per-listener seed. No wall clock, reproducible by anyone."""
    digest = hashlib.sha256(("%d|%s" % (seed, listener)).encode("ascii")).hexdigest()
    return int(digest[:12], 16)


# --------------------------------------------------------------------------
# Labelling / hashing
# --------------------------------------------------------------------------


def _alpha_labels(n: int) -> List[str]:
    labels = []
    for i in range(n):
        s, q = "", i
        while True:
            s = chr(ord("a") + q % 26) + s
            q = q // 26 - 1
            if q < 0:
                break
        labels.append("clip_" + s)
    return labels


def _token_labels(n: int, rng: random.Random) -> List[str]:
    seen: set = set()
    labels: List[str] = []
    while len(labels) < n:
        tok = "".join(rng.choice(TOKEN_ALPHABET) for _ in range(TOKEN_LEN))
        if tok in seen:
            continue
        seen.add(tok)
        labels.append(tok)
    return labels


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def roster_fingerprint(clips: Sequence[ClipSpec], digests: Dict[str, str]) -> str:
    """Content hash of the clip roster -- 8 hex chars, used in the key filename."""
    lines = sorted(
        "%s|%s|%s|%s|%s|%s"
        % (c.path.name, c.engine, c.voice, c.page, c.anchor_role, digests[c.path.name])
        for c in clips
    )
    return hashlib.sha256("\n".join(lines).encode("ascii")).hexdigest()[:8]


# --------------------------------------------------------------------------
# Anti-tell channel audit (B2)
# --------------------------------------------------------------------------


def _grouping(pairs: Sequence[Tuple[int, str]]) -> Dict[str, object]:
    """How well does sorting by the int key group the string label?

    ``runs`` is the number of maximal same-label blocks the sort produces and
    ``distinct`` is the floor (one block per label). ``runs == distinct`` means
    the sort is a PERFECT proxy for the label; ``runs <= distinct + 1`` still
    hands a listener almost the whole grouping, so it is flagged too. A boolean
    alone would have called this fixture clean while size order still ran
    human -> lofi -> kokoro -> chatterbox almost end to end.
    """
    runs = 0
    prev = None
    for _, label in sorted(pairs, key=lambda kv: (kv[0], kv[1])):
        if label != prev:
            runs += 1
            prev = label
    distinct = len({label for _, label in pairs})
    return {
        "runs": runs,
        "distinct": distinct,
        "perfect": distinct > 1 and runs == distinct,
        "near_perfect": distinct > 1 and runs <= distinct + 1,
    }


def derive_tier(render_dir: Path, doc: dict, driver) -> Tuple[str, dict]:
    """K3: the impostor tier, RE-DERIVED here from the audio on disk.

    ``manifest.impostor_tier`` IS covered by the seal under seal-v2 -- the
    driver owns that contract -- so the one-character "C" -> "A" edit that this
    re-derivation was written against now breaks the seal on its own. Do not
    delete the re-derivation on that basis. A seal proves only that the driver
    wrote the manifest, and ``compute_seal`` is public API: the round-4 verifier
    forged ``impostor_tier`` C -> B, RE-SEALED it with the driver's own function,
    and was stopped here and nowhere else -- "the floors on disk re-derive to
    'C'". The seal covers the field; this covers the AUDIO, and the two layers
    fail independently. The floors are re-measured with the driver's own
    ``clip_floor_metrics`` and fed to the driver's own ``derive_impostor_tier``
    -- same owner, same numbers, no flag.
    """
    rows = doc.get("clips") or []
    fresh: List[dict] = []
    for row in rows:
        path = render_dir / str(row.get("file"))
        if not path.is_file():
            continue
        try:
            fresh.append({**row, **driver.clip_floor_metrics(path)})
        except Exception as exc:  # noqa: BLE001 -- report, never guess
            raise BlindSetError(
                "cannot re-measure the noise floor of %s (%s: %s), so the "
                "impostor tier cannot be derived from the bytes. Refusing "
                "rather than falling back on the manifest's own tier field: it "
                "is sealed under seal-v2, but a seal only says the driver wrote "
                "it, and anyone holding the driver can re-seal a forged tier. "
                "The bytes are the layer that caught exactly that."
                % (path.name, type(exc).__name__, exc)
            ) from exc
    human = set(
        (doc.get("impostor_tier_detail") or {}).get("human_impostor_references")
        or []
    )
    tier, detail = driver.derive_impostor_tier(fresh, human)
    return str(tier), dict(detail)


def enforce_size_channel(audit: Dict[str, object]) -> None:
    """K7: a size ordering that rebuilds the grouping is a REFUSAL, not a note.

    Printing a warning at build time does not help the operator who sorts the
    folder by size three days later on an iPad. Files are never padded --
    padding changes the audio the panel scores, trading a blinding leak for a
    validity defect -- so the only honest response is to refuse the roster.
    """
    leaks = [
        (axis, audit["size_sort_%s" % axis])
        for axis in ("engine", "anchor_role")
        if audit["size_sort_reveals_%s" % axis]
    ]
    if not leaks:
        return
    raise BlindSetError(
        "refusing: sorting the listening folder by SIZE reconstructs %s.\n%s\n"
        "  Clip length is inherent to the render (engines differ in pace), and "
        "files are NEVER padded -- padding would alter the audio under test.\n"
        "  So a leak here is a roster problem, not a packaging problem. Fix it "
        "by rendering more clips per engine so the sizes interleave, or by "
        "equalising page length across engines, and re-run.\n"
        "  This used to be a printed WARNING. A warning is not present at the "
        "moment a listener sorts the folder; an exit code is."
        % (
            " and ".join(axis for axis, _ in leaks),
            "\n".join(
                "  - %s: %d run(s) over %d distinct value(s) (floor is %d -- "
                "'runs at or one above the floor' means the sort hands over "
                "almost the whole grouping)"
                % (axis, g["runs"], g["distinct"], g["distinct"])
                for axis, g in leaks
            ),
        )
    )


def size_channel_audit(clips: Sequence[ClipSpec]) -> Dict[str, object]:
    """Does sorting the listening folder by SIZE rebuild engine or role groups?

    Reported, never fixed by padding: padding changes the audio the panel scores,
    which trades a blinding leak for a validity defect.
    """
    sizes = [(c.path.stat().st_size, c) for c in clips]
    eng = _grouping([(s, c.engine) for s, c in sizes])
    role = _grouping([(s, c.anchor_role) for s, c in sizes])
    return {
        "size_sort_engine": eng,
        "size_sort_anchor_role": role,
        "size_sort_reveals_engine": bool(eng["near_perfect"]),
        "size_sort_reveals_anchor_role": bool(role["near_perfect"]),
        "note": (
            "SIZE only. This audit runs on the RENDER dir before anything is "
            "copied, so it says nothing about the timestamps of the listening "
            "dir -- those are stamped, then read back and graded by "
            "ordering_channel_audit(), which is the ONE place any date-sort "
            "claim is allowed to come from (G1: this note used to assert "
            "'date-sort carries no information' while NTFS creation order "
            "rebuilt the engine grouping perfectly). Size is inherent to the "
            "render (engines differ in pace) and is NEVER padded: padding would "
            "alter the audio under test, trading a blinding leak for a validity "
            "defect."
        ),
    }


#: G1. The four orderings a listener can produce from a folder of clips with
#: one click, on Windows Explorer, the Files app or any shell. Every one of them
#: is MEASURED off the built listening dir and enforced; none is asserted.
ORDERING_CHANNELS: Tuple[str, ...] = ("created", "modified", "size", "name")


def ordering_channel_audit(
    directory: Path, clip_labels: Dict[str, Dict[str, str]]
) -> Dict[str, object]:
    """G1: read created/modified/size/name back OFF DISK and grade each channel.

    ``clip_labels`` maps the listening-dir filename of each SCORED clip to its
    ``{"engine", "anchor_role"}``. The warm-up and the paper artifacts are
    counted for the uniformity check (a stamp that missed a file is a failed
    stamp) but not for the grouping check (they have no engine to leak).

    Two different questions, because they have two different right answers:

    * a TIMESTAMP channel is settable, so the honest bar is UNIFORMITY -- one
      value over every file is zero bits, full stop, and no tie-break, sort
      order or clock resolution can recover anything from a constant;
    * SIZE and NAME are not settable (padding changes the audio under test and
      renaming breaks the key), so the bar there is the K7 bar: does sorting on
      the channel rebuild the engine or role grouping?

    The grouping numbers are computed for every channel anyway and printed, but
    a channel with ONE distinct value is reported as carrying zero information
    rather than as a leak: ``_grouping`` breaks ties in the adversary's favour
    (by label), so a perfectly constant channel scores a "perfect" grouping that
    does not exist on disk.
    """
    files = sorted(
        (f for f in Path(directory).iterdir() if f.is_file()), key=lambda f: f.name
    )
    stats = {f.name: f.stat() for f in files}
    name_rank = {name: i for i, name in enumerate(sorted(stats))}
    keys = {
        "created": lambda n: stats[n].st_ctime_ns,
        "modified": lambda n: stats[n].st_mtime_ns,
        "size": lambda n: stats[n].st_size,
        "name": lambda n: name_rank[n],
    }
    settable = {
        "created": _CREATION_TIME_SETTABLE,
        "modified": True,
        "size": False,
        "name": False,
    }
    scored = sorted(n for n in clip_labels if n in stats)
    missing = sorted(n for n in clip_labels if n not in stats)
    channels: Dict[str, object] = {}
    for chan in ORDERING_CHANNELS:
        key = keys[chan]
        values = [key(n) for n in sorted(stats)]
        distinct = sorted(set(values))
        eng = _grouping([(key(n), clip_labels[n]["engine"]) for n in scored])
        role = _grouping([(key(n), clip_labels[n]["anchor_role"]) for n in scored])
        informative = len(distinct) > 1
        channels[chan] = {
            "files": len(values),
            "distinct_values": len(distinct),
            "uniform": len(distinct) <= 1,
            "settable_here": bool(settable[chan]),
            "values_head": [str(v) for v in distinct[:4]],
            "engine": eng,
            "anchor_role": role,
            # A constant channel determines no order at all, so its grouping
            # numbers are an artefact of the tie-break, not a leak.
            "reveals_engine": bool(informative and eng["near_perfect"]),
            "reveals_anchor_role": bool(informative and role["near_perfect"]),
        }
    return {
        "measured": True,
        "measured_on": str(directory),
        "platform": sys.platform,
        "files_measured": len(stats),
        "scored_clips_measured": len(scored),
        "scored_clips_missing": missing,
        "constant_epoch": CONSTANT_MTIME_EPOCH,
        "constant_label": CONSTANT_TIME_LABEL,
        "creation_time_settable_here": _CREATION_TIME_SETTABLE,
        "channels": channels,
        "note": (
            "created/modified/size/name were read back off the built listening "
            "dir and graded here. The blinding claim printed by this module is "
            "rendered FROM these numbers -- round 3 printed 'date-sort reveals "
            "nothing' while NTFS creation order rebuilt the engine grouping "
            "perfectly, because the claim was prose and nothing measured it."
        ),
    }


def enforce_ordering_channels(audit: Dict[str, object]) -> None:
    """G1: refuse a listening dir whose folder order leaks, or whose stamp missed.

    Fail closed on both halves. A settable timestamp that is not uniform means
    the stamp did not take -- that is a broken repair, not a warning -- and a
    non-constant channel whose sort rebuilds the engine or role grouping is the
    K7 refusal applied to the channel K7 never looked at.
    """
    channels = audit["channels"]  # type: ignore[index]
    remedy = {
        "created": (
            "the creation stamp did not take. On Windows this needs "
            "SetFileTime (os.utime does not touch CreationTime); check the "
            "files are not read-only and that the volume is NTFS."
        ),
        "modified": (
            "the mtime stamp did not take -- os.utime reported success or was "
            "skipped, yet the values on disk differ."
        ),
        "size": (
            "clip length is inherent to the render and files are NEVER padded "
            "(padding alters the audio under test), so this is a ROSTER "
            "problem: render more clips per engine so the sizes interleave, or "
            "equalise page length across engines, and re-run."
        ),
        "name": (
            "this is the channel that matters most -- the protocol tells "
            "listeners to sort by NAME. Two causes: (a) --label-style alpha "
            "hands out clip_a, clip_b, ... in RENDER-FILENAME order, and render "
            "filenames start with the engine, so alpha labels ARE the engine "
            "grouping -- use the default --label-style token; (b) with tokens, "
            "the draw is seeded, so re-run with a different --seed and the "
            "tokens re-shuffle."
        ),
    }
    problems: List[str] = []
    for chan in ORDERING_CHANNELS:
        c = channels[chan]
        if c["settable_here"] and not c["uniform"]:
            problems.append(
                "%s: %d distinct values over %d files (%s...). This timestamp "
                "IS settable on this platform and every file was stamped, so "
                "anything but ONE value means the stamp did not take. %s"
                % (chan, c["distinct_values"], c["files"],
                   ", ".join(c["values_head"]), remedy[chan])
            )
        for axis, human in (("engine", "engine"), ("anchor_role", "role")):
            if not c["reveals_" + axis]:
                continue
            g = c[axis]
            problems.append(
                "%s: sorting the listening folder by %s reconstructs the %s "
                "grouping -- %d run(s) over %d distinct value(s), floor %d "
                "('runs at or one above the floor' hands a listener almost the "
                "whole grouping). %s"
                % (chan, chan, human, g["runs"], g["distinct"], g["distinct"],
                   remedy[chan])
            )
    if not problems:
        return
    raise BlindSetError(
        "refusing: the listening dir leaks the answer through folder ordering "
        "(%d problem(s), MEASURED on %s):\n%s\n"
        "  A blind panel is only blind if every one-click ordering of the "
        "folder -- Date created, Date modified, Size, Name -- is independent of "
        "engine and role. This used to be a printed reassurance; a reassurance "
        "is not present at the moment a listener clicks a column header, and an "
        "exit code is."
        % (len(problems), audit["measured_on"],
           "\n".join("  - " + p for p in problems))
    )


def channel_audit_lines(audit: Dict[str, object]) -> List[str]:
    """The MEASURED blinding claim, rendered from the audit and nothing else."""
    channels = audit["channels"]  # type: ignore[index]
    out = [
        "  channels      : MEASURED on the listening dir after it was built "
        "(%d files, %d scored clips) -- not asserted"
        % (audit["files_measured"], audit["scored_clips_measured"])
    ]
    for chan in ORDERING_CHANNELS:
        c = channels[chan]
        if c["uniform"]:
            body = (
                "%d/%d files share ONE value (%s) -- zero bits; no sort on this "
                "column can order them, so engine and role are unrecoverable"
                % (c["files"], c["files"],
                   CONSTANT_TIME_LABEL if chan in ("created", "modified")
                   else c["values_head"][0] if c["values_head"] else "-")
            )
        else:
            body = (
                "%d distinct values; engine %d runs / floor %d (leak=%s), "
                "role %d runs / floor %d (leak=%s)"
                % (c["distinct_values"],
                   c["engine"]["runs"], c["engine"]["distinct"],
                   c["reveals_engine"],
                   c["anchor_role"]["runs"], c["anchor_role"]["distinct"],
                   c["reveals_anchor_role"])
            )
        out.append("      %-9s : %s" % (chan, body))
    if not audit["creation_time_settable_here"]:
        out.append(
            "      NOTE      : creation time is not settable on %s, so it is "
            "graded on the K7 grouping bar rather than on uniformity"
            % audit["platform"]
        )
    return out


# --------------------------------------------------------------------------
# Paper artifacts
# --------------------------------------------------------------------------


def _wrap_note(text: str, indent: str = "  ", width: int = 74) -> List[str]:
    """ASCII word-wrap so a long disclosure stays readable on paper."""
    out: List[str] = []
    line = ""
    for word in str(text).split():
        if line and len(indent) + len(line) + 1 + len(word) > width:
            out.append(indent + line)
            line = word
        else:
            line = (line + " " + word).strip()
    if line:
        out.append(indent + line)
    return out


def _render_playlist(
    listener: str,
    labels: Sequence[str],
    self_test: bool,
    warmup_note: str = "",
    tier_banner: str = "",
) -> str:
    head = [
        "STORYTIME AUDITION -- PLAY ORDER",
        "",
        "  Listener: %s" % listener,
        "",
        "  This order belongs to THIS listener only. Every listener has a",
        "  different order on purpose, so slot position cannot bias the result.",
        "  Do not play from anyone else's sheet.",
        "",
        "  Slot 0 is the WARM-UP. Play it, talk about it, do NOT score it.",
        "  One replay per clip maximum. Sort the folder by NAME, never by date.",
        "",
    ]
    if warmup_note:
        head[-1:] = _wrap_note(warmup_note) + [""]
    if tier_banner:
        head[1:1] = ["  *** %s ***" % UNAVAILABLE_GATE4] + _wrap_note(tier_banner) + [""]
    if self_test:
        head.insert(1, "  *** SELF-TEST MATERIAL -- NOT AN AUDITION ***")
    body = ["   0. %s   (WARM-UP -- not scored)" % WARMUP_LABEL]
    body += ["  %2d. %s" % (i, lab) for i, lab in enumerate(labels, start=1)]
    return "\n".join(head + body) + "\n"


def _render_playlist_index(listeners: Sequence[str], self_test: bool) -> str:
    lines = [
        "DO NOT PLAY FROM THIS FILE. It is an index, not a play order.",
        "",
        "Each listener has an INDEPENDENT order so position and fatigue bias",
        "cancel across listeners instead of adding. Open your own file:",
        "",
    ]
    if self_test:
        lines.insert(0, "*** SELF-TEST MATERIAL -- NOT AN AUDITION ***")
        lines.insert(1, "")
    for name in listeners:
        lines.append(
            "  %-12s ->  PLAYLIST-%s.txt   (score on SHEET-%s.md)"
            % (name, name, name)
        )
    lines += [
        "",
        "Everyone starts with the same unscored warm-up clip: %s.wav" % WARMUP_LABEL,
        "The warm-up exists to calibrate the 1-5 scales. It is excluded from",
        "every statistic. Do not write a score for it.",
        "",
        "Sort the folder by NAME. Sorting by date or size is not informative and",
        "trying to read anything into file order is the fastest way to void the",
        "session.",
    ]
    return "\n".join(lines) + "\n"


def _render_sheet(
    listener: str,
    labels: Sequence[str],
    self_test: bool,
    warmup_note: str = "",
    tier_banner: str = "",
) -> str:
    rows = "\n".join(
        "| %s |              |             |   y / n   |  y / n   | |" % lab
        for lab in labels
    )
    kid_rows = "\n".join(
        "| %s |                                            |  y / n  |" % lab
        for lab in labels
    )
    banner = ""
    if self_test:
        banner += (
            "\n> **SELF-TEST MATERIAL -- NOT AN AUDITION.** These clips are synthetic\n"
            "> stand-ins. Any number written on this sheet is meaningless.\n"
        )
    if tier_banner:
        banner += "\n> **%s.** %s\n" % (UNAVAILABLE_GATE4, tier_banner)
    warm = ""
    if warmup_note:
        warm = "\n**%s**\n" % warmup_note
    return SHEET_TEMPLATE % (listener, banner, WARMUP_LABEL, warm, rows, kid_rows)


SHEET_TEMPLATE = """# Storytime audition -- listening sheet for %s
%s
Fill this in **silently, before any discussion**. Play the clips in the order
printed on YOUR playlist -- every listener has a different order. One replay per
clip maximum.

    Listener: ______________________    Date: ______________

    Role:  parent-A  /  parent-B  /  other adult  /  child

    Device: kiosk iPad, SPEAKER (not headphones), volume ______

    Blind: yes / no      (no  =>  observer only; this sheet is excluded)

## Warm-up

Slot 0 on your playlist is `%s`. Play it first. It exists so the 1-5 scales
mean something by the time a real clip plays. **It has no row on this sheet and
it never enters a statistic.** Do not score it.
%s
## Scales

**Identity 1-5** -- is this the same *person*?

    1 = clearly a different person
    2 = probably not them
    3 = related but not them
    4 = probably them
    5 = I would believe this is them in the next room

**Quality 1-5** -- is this a good *narration*? Judge pacing, warmth, pauses,
pronunciation.

    1 = unpleasant or robotic
    2 = hard to listen to
    3 = fine but flat
    4 = pleasant
    5 = I would happily hear this read a bedtime story every night

Tick **own voice** if you believe the clip is trying to be *your* voice (that
cell becomes advisory and never enters a decision mean). Tick **replayed** if
you used your one replay.

## Adult sheet -- rows are in YOUR play order

| clip | identity 1-5 | quality 1-5 | own voice | replayed | one line: what stood out |
|------|--------------|-------------|-----------|----------|--------------------------|
%s

## Children's sheet -- rows are in YOUR play order

One answer per clip. Ask out loud: **"Who is talking?"**

| clip | Mommy / Daddy / the robot / somebody else | sure? |
|------|------------------------------------------|-------|
%s

## Disqualifying artifacts -- write these down anywhere on the sheet

Any one of these sinks a clip regardless of its numbers:

- a wrong or invented word
- a sentence repeated, or a sentence dropped
- the voice changing part-way through
- a breath, room noise, or laughter that got cloned in
- clicks, pops, or a cut-off ending
"""

SELFTEST_MARKER_TEXT = """SELF-TEST MATERIAL -- NOT AN AUDITION

This listening set was built with --self-test. At least one clip in it is a
synthetic stand-in for a parent's voice, or the manifest declared self-test
mode. Nothing in this folder can support a clone-quality verdict about anyone
in this family.

Do not run a family session from this folder. Delete it and rebuild from a real
render dir once the parent recordings exist.
"""

TIER_C_BANNER = (
    "Validity Gate 4 (the false-accept control on the identity axis) is "
    "UNAVAILABLE for this panel. The impostor was cloned from an unmatched "
    "clean reference, so it can be rejected on audible channel difference "
    "alone, carrying zero identity information. This panel therefore CANNOT "
    "return GO. Gates 1-3 (the quality axis) remain measurable."
)

TIER_C_MARKER_TEXT = """%s -- THIS PANEL CANNOT RETURN GO

Impostor tier: C (derived from the audio in this run, not asserted by a flag).

%s

What Tier C means, concretely: the impostor clip's between-phrase noise floor
sits far from the candidates it is supposed to control. A listener rejects it
because it sounds like a different RECORDING, not because it sounds like a
different PERSON. Gate 4 then passes for free and the GO bar's identity margin
is manufactured.

How to reach a valid tier:

  Tier A  record a REAL non-family human of each gender reading the frozen
          page, on the SAME device, in the SAME room, ideally the same day as
          the parents, and drop them in as
            data\\storytime\\raw-recordings\\impostor_female.m4a
            data\\storytime\\raw-recordings\\impostor_male.m4a

  Tier B  mix room tone MEASURED FROM THE ACCEPTED PARENT REFERENCE into the
          synthetic impostor reference until the rendered impostor's p1 and p10
          frame-RMS floors land within tolerance of the candidate clips it
          controls.

Scores collected from this panel are valid for the QUALITY axis only. Do not
write a GO on the strength of them.
""" % (UNAVAILABLE_GATE4, TIER_C_BANNER)


# --------------------------------------------------------------------------
# Writing helpers
# --------------------------------------------------------------------------


def _copy_bytes(src: Path, dst: Path) -> None:
    """Copy content only.

    NOT ``shutil.copy2``: copy2 preserves mtime, and render mtimes cluster by
    engine (every kokoro render lands in one minute, every chatterbox render in
    another), so "sort by Date modified" would rebuild the engine groups and
    un-blind the panel on an iPad, where date-sort is a default.
    """
    with src.open("rb") as fh_in, dst.open("wb") as fh_out:
        for chunk in iter(lambda: fh_in.read(1 << 20), b""):
            fh_out.write(chunk)


def _head_frames(path: Path, seconds: float) -> Tuple[bytes, int, int, int]:
    """(frames, nchannels, sampwidth, framerate) for the first ``seconds``."""
    with wave.open(str(path), "rb") as w:
        nchannels = w.getnchannels()
        sampwidth = w.getsampwidth()
        framerate = w.getframerate()
        nframes = w.getnframes()
        frames = w.readframes(min(int(framerate * seconds), nframes))
    return frames, nchannels, sampwidth, framerate


def _head_digest(path: Path, seconds: float) -> str:
    frames, _c, _w, _r = _head_frames(path, seconds)
    return hashlib.sha256(frames).hexdigest()


def resolve_warmup(
    render_dir: Path,
    clips: Sequence[ClipSpec],
    digests: Dict[str, str],
    warmup_src=None,
) -> Dict[str, object]:
    """K8: pick the warm-up source and say honestly what it leaks.

    The old warm-up was a 6 s truncation of a LOFI clip, and the driver builds
    the lo-fi anchor by degrading the KOKORO known-good anchor -- so every
    listener got free pre-exposure to the exact voice validity Gate 2 measures,
    and the children got the answer key for "the robot" on the female clips.

    Preferred: audio from OUTSIDE the scored set (``--warmup-src``, or a
    ``warmup/`` dir beside the render dir). It cannot live in the render dir --
    an unlisted ``.wav`` there is an abort by design (B1), and re-opening that
    hole for a warm-up re-opens it for everything.

    Fallback (no source supplied): the old in-set truncation, but the
    contamination is now DISCLOSED on every sheet and playlist and recorded in
    the key. It is not a hard refusal because the bias runs toward familiarity
    with kokoro, which can only raise identity(KOKORO) and shrink the Gate 2
    gap -- conservative with respect to GO, unlike the Tier C channel tell,
    which manufactures margin in GO's favour.
    """
    scored_digests = set(digests.values())
    scored_heads = {_head_digest(c.path, WARMUP_SECONDS): c for c in clips}

    candidates: List[Tuple[Path, str]] = []
    if warmup_src:
        candidates.append((Path(warmup_src).resolve(), "--warmup-src"))
    else:
        warm_dir = render_dir.parent / WARMUP_DIR_NAME
        if warm_dir.is_dir():
            found = sorted(
                p for p in warm_dir.iterdir()
                if p.is_file() and p.suffix.lower() == ".wav"
            )
            if found:
                candidates.append((found[0], str(warm_dir)))

    if candidates:
        path, origin = candidates[0]
        if not path.is_file():
            raise BlindSetError(
                "warm-up source %s (from %s) is not a file" % (path, origin)
            )
        why = check_wav_format(path)
        if why:
            raise BlindSetError(
                "warm-up source %s violates protocol section 2: %s.\n"
                "  The warm-up is what calibrates the 1-5 scales; a clip in a "
                "different format teaches the panel the wrong reference point."
                % (path, why)
            )
        digest = _sha256(path)
        if digest in scored_digests:
            owner = next(n for n, d in digests.items() if d == digest)
            raise BlindSetError(
                "warm-up source %s is byte-identical to the scored clip %s. The "
                "warm-up must come from OUTSIDE the scored set -- pre-exposure "
                "to a clip that is about to be scored contaminates that score."
                % (path, owner)
            )
        chain = _clone_chain_digests(render_dir)
        if digest in chain:
            raise BlindSetError(
                "warm-up source %s is one of this run's CLONE REFERENCES (%s). "
                "Playing a reference as the warm-up pre-exposes the panel to the "
                "very timbre the candidates and the impostor were cloned from, "
                "which contaminates the identity axis and Gate 4 at once. Use "
                "speech from outside the cloning chain." % (path, chain[digest])
            )
        head = _head_digest(path, WARMUP_SECONDS)
        if head in scored_heads:
            owner = scored_heads[head]
            raise BlindSetError(
                "warm-up source %s is a truncation of the scored clip %s "
                "(identical first %.0f s of audio). Truncating a scored clip is "
                "the exact contamination the outside-the-set rule exists to "
                "remove." % (path, owner.path.name, WARMUP_SECONDS)
            )
        declared = _warmup_sidecar(path)
        voices = {c.voice for c in clips}
        pages = {c.page for c in clips}
        clash = []
        if declared.get("voice") in voices:
            clash.append("voice %r is scored in this set" % declared["voice"])
        if declared.get("page") in pages:
            clash.append("page %r is scored in this set" % declared["page"])
        if clash:
            raise BlindSetError(
                "warm-up source %s declares %s. The warm-up must be a DIFFERENT "
                "voice AND a DIFFERENT page from everything scored."
                % (path, " and ".join(clash))
            )
        return {
            "path": path,
            "outside_scored_set": True,
            "origin": origin,
            "derived_from": path.name,
            "declared": declared,
            "declared_provenance": bool(declared),
            "contamination": None,
            "sheet_note": (
                "Slot 0 is a warm-up taken from outside the scored set. It is "
                "not one of the clips you are scoring. Score nothing for it."
            ),
        }

    garbage = sorted(
        (c for c in clips if c.anchor_role == ROLE_GARBAGE), key=lambda c: c.path.name
    )
    if not garbage:
        raise BlindSetError(
            "no warm-up source: none was supplied (--warmup-src / a %s dir beside "
            "the render dir) and the roster holds no garbage anchor to fall back "
            "on" % WARMUP_DIR_NAME
        )
    return {
        "path": garbage[0].path,
        "outside_scored_set": False,
        "origin": "fallback: truncated %s" % garbage[0].path.name,
        "derived_from": garbage[0].path.name,
        "declared": {"voice": garbage[0].voice, "page": garbage[0].page},
        "declared_provenance": True,
        "contamination": WARMUP_FALLBACK_CONTAMINATION,
        "sheet_note": WARMUP_FALLBACK_SHEET_NOTE,
    }


def _clone_chain_digests(render_dir: Path) -> Dict[str, str]:
    """{sha256: label} for every clone reference this run could have used.

    The staged refs of this run (``<render_dir>/../refs``) and the shipped
    synthetic references. A warm-up drawn from either is pre-exposure to the
    timbre the candidates and the impostor were cloned FROM -- worse than
    pre-exposure to a scored clip, because it contaminates the identity axis and
    Gate 4 in the same breath.
    """
    out: Dict[str, str] = {}
    roots = [
        render_dir.parent / "refs",
        Path(__file__).resolve().parent.parent
        / "data" / "storytime" / "reference-synthetic",
    ]
    for root in roots:
        if not root.is_dir():
            continue
        for path in sorted(root.glob("*.wav")):
            try:
                out.setdefault(_sha256(path), str(path))
            except OSError:
                continue
    return out


def _warmup_sidecar(path: Path) -> Dict[str, str]:
    """``<clip>.json`` beside the warm-up, if the operator wrote one."""
    side = path.with_suffix(".json")
    if not side.is_file():
        return {}
    try:
        doc = json.loads(side.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    if not isinstance(doc, dict):
        return {}
    return {
        k: str(doc[k]).strip()
        for k in ("voice", "page")
        if doc.get(k) is not None
    }


def _write_warmup(spec: Dict[str, object], dst: Path) -> Dict[str, object]:
    """Truncated copy of the resolved warm-up source.

    Truncated in both branches: a 6 s clip's byte length matches no scored clip,
    so the warm-up adds no size or hash channel of its own.
    """
    src = spec["path"]
    frames, nchannels, sampwidth, framerate = _head_frames(src, WARMUP_SECONDS)
    with wave.open(str(dst), "wb") as out:
        out.setnchannels(nchannels)
        out.setsampwidth(sampwidth)
        out.setframerate(framerate)
        out.writeframes(frames)
    return {
        "file": dst.name,
        "derived_from": spec["derived_from"],
        "origin": spec["origin"],
        "outside_scored_set": bool(spec["outside_scored_set"]),
        "declared": spec["declared"],
        "seconds": round(len(frames) / float(framerate * sampwidth * nchannels), 3),
        "scored": False,
        "contamination": spec["contamination"],
        "sheet_note": spec["sheet_note"],
        "why": (
            "unscored scale-calibration clip, identical for every listener, "
            "excluded from every statistic."
        ),
    }


def _staging_dir(out_dir: Path) -> Path:
    """A sibling dir to build into, so the swap is a rename, not an overlay."""
    return out_dir.parent / ("%s.__building__%d" % (out_dir.name, os.getpid()))


def swap_into_place(staging: Path, out_dir: Path) -> Optional[Path]:
    """K4: REPLACE ``out_dir`` with ``staging``. Never overlay, never merge.

    ``--force`` used to mean ``mkdir(exist_ok=True)`` and write on top, so a
    rebuild with a different --seed or a different roster left every clip of the
    previous run sitting in the listening dir under tokens no current key
    explains. A listener then scored two rosters as one panel, and the extra
    tokens had no rows on any sheet.

    Build aside, then rename: after this returns, the listening dir holds this
    roster and nothing else. Returns the path of the displaced old dir (already
    deleted) or None.
    """
    displaced = None
    if out_dir.exists():
        displaced = out_dir.parent / ("%s.__replaced__%d" % (out_dir.name, os.getpid()))
        if displaced.exists():
            shutil.rmtree(displaced)
        os.rename(out_dir, displaced)
    try:
        os.rename(staging, out_dir)
    except OSError as exc:
        if displaced is not None and not out_dir.exists():
            os.rename(displaced, out_dir)  # put the old panel back, intact
        raise BlindSetError(
            "could not move the new listening set into place (%s). The previous "
            "listening dir has been restored unchanged; nothing was merged."
            % exc
        ) from exc
    if displaced is not None:
        shutil.rmtree(displaced, ignore_errors=True)
    return displaced


#: kernel32 bindings, bound once on first use. Windows sets CreationTime only
#: through SetFileTime, and pywin32 is not available in this venv, so ctypes it
#: is. Nothing here is optional: if the stamp cannot be applied, the packaging
#: run fails rather than shipping a set whose creation order IS the roster.
_WIN_TIME_API: Dict[str, object] = {}

_FILE_WRITE_ATTRIBUTES = 0x0100
_FILE_SHARE_ALL = 0x0007  # READ | WRITE | DELETE
_OPEN_EXISTING = 3
_FILE_FLAG_BACKUP_SEMANTICS = 0x02000000


def _win_time_api() -> Dict[str, object]:
    if not _WIN_TIME_API:
        import ctypes
        from ctypes import wintypes

        class FILETIME(ctypes.Structure):
            _fields_ = [
                ("dwLowDateTime", wintypes.DWORD),
                ("dwHighDateTime", wintypes.DWORD),
            ]

        k32 = ctypes.WinDLL("kernel32", use_last_error=True)
        k32.CreateFileW.argtypes = [
            wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, wintypes.LPVOID,
            wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE,
        ]
        k32.CreateFileW.restype = wintypes.HANDLE
        k32.SetFileTime.argtypes = [
            wintypes.HANDLE, ctypes.POINTER(FILETIME), ctypes.POINTER(FILETIME),
            ctypes.POINTER(FILETIME),
        ]
        k32.SetFileTime.restype = wintypes.BOOL
        k32.CloseHandle.argtypes = [wintypes.HANDLE]
        k32.CloseHandle.restype = wintypes.BOOL
        _WIN_TIME_API.update(
            ctypes=ctypes,
            filetime=FILETIME,
            k32=k32,
            invalid=ctypes.c_void_p(-1).value,
        )
    return _WIN_TIME_API


def _set_creation_time(path: Path, epoch_seconds: int) -> Optional[str]:
    """Stamp creation+access+write time on Windows. None on success, else why."""
    api = _win_time_api()
    ctypes = api["ctypes"]
    k32 = api["k32"]
    ticks = (int(epoch_seconds) + _FILETIME_EPOCH_DELTA) * 10000000
    stamp = api["filetime"](ticks & 0xFFFFFFFF, (ticks >> 32) & 0xFFFFFFFF)
    handle = k32.CreateFileW(
        str(path), _FILE_WRITE_ATTRIBUTES, _FILE_SHARE_ALL, None,
        _OPEN_EXISTING, _FILE_FLAG_BACKUP_SEMANTICS, None,
    )
    if handle is None or handle == api["invalid"]:
        return "CreateFileW failed (WinError %d)" % ctypes.get_last_error()
    try:
        ref = ctypes.byref(stamp)
        if not k32.SetFileTime(handle, ref, ref, ref):
            return "SetFileTime failed (WinError %d)" % ctypes.get_last_error()
    finally:
        k32.CloseHandle(handle)
    return None


def _stamp_times(directory: Path) -> None:
    """B2/G1: one identical CREATION and MODIFICATION stamp on every file.

    ``os.utime`` alone was the round-3 defect: on Windows it sets modified and
    accessed and leaves CreationTime at the moment the file was written. The
    clips are written in roster order and the roster is grouped by engine, so
    "sort by Date created" -- one click in Explorer -- rebuilt the engine
    grouping perfectly on a set this module had just declared blind.

    Applied in NAME order, which is opaque-token order, so even a channel this
    function fails to flatten follows the random token order rather than the
    roster order. Any failure is raised, never warned: a repair that warns is
    not a repair.
    """
    failures: List[str] = []
    for path in sorted(directory.iterdir()):
        if not path.is_file():
            continue
        try:
            os.utime(path, (CONSTANT_MTIME_EPOCH, CONSTANT_MTIME_EPOCH))
        except OSError as exc:
            failures.append("%s: os.utime failed (%s)" % (path.name, exc))
            continue
        if not _CREATION_TIME_SETTABLE:
            continue
        try:
            reason = _set_creation_time(path, CONSTANT_MTIME_EPOCH)
        except Exception as exc:  # noqa: BLE001 -- report, never guess
            reason = "%s: %s" % (type(exc).__name__, exc)
        if reason:
            failures.append("%s: %s" % (path.name, reason))
    if failures:
        raise BlindSetError(
            "could not stamp a constant timestamp on %d file(s):\n%s\n"
            "  Refusing to build: creation order in this dir IS roster order, "
            "and the roster is grouped by engine, so an unstamped file leaks "
            "the answer to anyone who sorts by 'Date created'."
            % (len(failures), "\n".join("  - " + f for f in failures))
        )


_LISTENER_OK = set(
    "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-_"
)


def _safe_listener(name: str) -> str:
    clean = name.strip()
    if not clean or any(ch not in _LISTENER_OK for ch in clean):
        raise BlindSetError(
            "listener name %r is not filename-safe -- use ASCII letters, digits, "
            "'-' and '_' only (e.g. parent-A)" % name
        )
    return clean


# --------------------------------------------------------------------------
# Public entry point
# --------------------------------------------------------------------------


def build_blind_set(
    render_dir,
    out_dir,
    seed: int = DEFAULT_SEED,
    key_dir=None,
    label_style: str = "token",
    force: bool = False,
    dry_run: bool = False,
    self_test: bool = False,
    listeners: Optional[Sequence[str]] = None,
    accept_tier_c: bool = False,
    warmup_src=None,
) -> Path:
    """Package ``render_dir`` into a blind listening set at ``out_dir``.

    Returns the path to the written key (``<key_dir>/KEY-<seed>-<roster>.json``).
    In ``dry_run`` mode nothing is written and the would-be key path is returned.

    ``self_test=True`` is the ONLY way a set containing clips marked
    ``selftest_standin`` will build, and it stamps the listening dir so the
    artifacts cannot be mistaken for a real audition.

    ``accept_tier_c=True`` opts in to a panel whose impostor tier re-derives to
    C. Such a panel CANNOT return GO; it is built stamped ``UNAVAILABLE_GATE4``
    everywhere and is valid for the quality axis only. Without it a real Tier C
    run is refused (a self-test set, already stamped NOT-AN-AUDITION and already
    ``go_capable: false`` in its own manifest, builds without the flag -- there
    is no verdict for it to corrupt, and the wiring proof must still run).

    Raises :class:`BlindSetError` for every protocol violation; ``main()`` turns
    that into a printed reason plus exit code 2.
    """
    render_dir = Path(render_dir).resolve()
    out_dir = Path(out_dir).resolve()
    key_dir = Path(key_dir).resolve() if key_dir else (out_dir.parent / "key").resolve()
    names = [_safe_listener(n) for n in (listeners or DEFAULT_LISTENERS)]
    if not names:
        raise BlindSetError("at least one listener is required")
    if len(set(names)) != len(names):
        raise BlindSetError("listener names must be unique: %s" % ", ".join(names))

    if label_style not in ("token", "alpha"):
        raise BlindSetError(
            "label-style must be 'token' or 'alpha', got %r" % label_style
        )
    if key_dir == out_dir or out_dir in key_dir.parents:
        raise BlindSetError(
            "key dir %s is inside the listening dir %s -- a listener browsing the "
            "folder would see the key. Put it elsewhere." % (key_dir, out_dir)
        )
    if out_dir == render_dir:
        raise BlindSetError("out dir must differ from render dir (%s)" % render_dir)

    driver = load_driver_module()
    clips, manifest_doc = discover_clips(render_dir)
    declared_mode = manifest_doc.get("mode")
    declared_mode = None if declared_mode is None else str(declared_mode)

    # Protocol section 2 is checked BEFORE anchors so a malformed clip is reported
    # even when the set is otherwise complete. No normalise-and-continue.
    bad = [(c, check_wav_format(c.path)) for c in clips]
    bad = [(c, why) for c, why in bad if why]
    if bad:
        raise BlindSetError(
            "refusing: %d clip(s) violate protocol section 2 (24 kHz mono 16-bit "
            "PCM WAV required for EVERY clip, human recordings included):\n%s\n"
            "  Format and loudness differences are a tell and a quality confound.\n"
            "  Convert or re-render, e.g.\n"
            "    ffmpeg -y -i IN.wav -af loudnorm=I=-16:TP=-1.5:LRA=11 "
            "-ar 24000 -ac 1 -c:a pcm_s16le OUT.wav\n"
            "  then re-run. Do not score a mixed-format set."
            % (
                len(bad),
                "\n".join("  - %s: %s" % (c.path.name, why) for c, why in bad),
            )
        )

    # K1/K2/K5/K6: nothing below may act on a manifest field until the manifest
    # has been proved to describe the bytes on disk. ``integrity_notes`` carries
    # K6's one-line "what was compared against how many fingerprints" out to the
    # summary: a byte check nobody can see the result of is a byte check nobody
    # notices has stopped running.
    integrity_notes: List[str] = []
    digests = verify_integrity(
        render_dir, clips, manifest_doc, driver, self_test, integrity_notes
    )

    check_standins(clips, declared_mode, self_test)
    check_anchors(clips)
    check_impostors(clips)

    # K3: the tier is re-derived from the audio, never read from the manifest
    # field. That field IS sealed under seal-v2; re-deriving is what survives an
    # attacker who holds the driver and can re-seal a forged tier at will.
    # A Tier C panel cannot return GO.
    tier, tier_detail = derive_tier(render_dir, manifest_doc, driver)
    tier_c = tier == TIER_C
    if tier_c and not accept_tier_c and not self_test:
        raise BlindSetError(
            "refusing: impostor tier C -- this panel CANNOT return GO.\n"
            "  %s\n"
            "  Re-derived from the bytes in %s (worst floor delta %s dB, "
            "tolerance %s dB). The manifest's own impostor_tier field is sealed "
            "under seal-v2 and was still not trusted: a seal says the driver "
            "wrote the manifest, not that the manifest is true, and re-sealing "
            "a forged tier takes one call to the driver's own compute_seal.\n"
            "  At Tier C the impostor is rejectable on audible channel "
            "difference carrying ZERO identity information, so Gate 4 passes "
            "for free and the GO bar's identity margin is MANUFACTURED.\n"
            "  Reach Tier A (a real non-family gender-matched recording on the "
            "same device, same room) or Tier B (room tone measured from the "
            "accepted parent reference mixed into the synthetic impostor "
            "reference) -- see %s in the listening dir of any accepted run.\n"
            "  Or, to run a QUALITY-ONLY session knowing Gate 4 is unavailable, "
            "re-run this packager with --accept-tier-c. Every sheet, every "
            "playlist and the key will then be stamped %s and the key records "
            "go_capable: false."
            % (
                tier_detail.get("reason", "impostor channel mismatch"),
                render_dir,
                tier_detail.get("worst_delta_db"),
                tier_detail.get("tolerance_db"),
                TIER_C_MARKER_FILENAME,
                UNAVAILABLE_GATE4,
            )
        )
    tier_banner = TIER_C_BANNER if tier_c else ""

    # K8: the warm-up, and an honest statement of what it leaks.
    warmup_spec = resolve_warmup(render_dir, clips, digests, warmup_src)
    warmup_note = str(warmup_spec["sheet_note"])

    # K7: a size ordering that rebuilds the grouping is a refusal, not a note.
    audit = size_channel_audit(clips)
    enforce_size_channel(audit)

    # ---- overwrite guards (B4): the key is the ONLY way to unblind a session --
    if not dry_run:
        if out_dir.exists() and any(out_dir.iterdir()) and not force:
            raise BlindSetError(
                "listening dir %s is not empty -- refusing to mix two blind runs. "
                "Move it aside or pass --force." % out_dir
            )
        if key_dir.exists() and any(key_dir.iterdir()) and not force:
            raise BlindSetError(
                "key dir %s is not empty -- refusing to run a second blinding into "
                "it. The key is the ONLY way to unblind an already-collected "
                "session; a run that lands next to an older key invites someone to "
                "open the wrong one. Move the old run aside, or pass --force (even "
                "then no existing key FILE is ever overwritten)." % key_dir
            )

    # ---- labels: one token per clip, shared by every listener -----------------
    base = sorted(clips, key=lambda c: c.path.name)
    rng = random.Random(seed)
    labels = (
        _token_labels(len(base), rng)
        if label_style == "token"
        else _alpha_labels(len(base))
    )
    # strict=True: a label/clip count mismatch must explode, never silently drop
    # a clip from the listening set.
    label_of = {c.path.name: lab for c, lab in zip(base, labels, strict=True)}

    # ---- one independent, constraint-satisfying order per listener (B3) -------
    orders: Dict[str, List[ClipSpec]] = {}
    order_seeds: Dict[str, int] = {}
    for name in names:
        lseed = listener_seed(seed, name)
        order_seeds[name] = lseed
        seq = constrained_order(base, random.Random(lseed), name)
        residual = order_violations(seq)
        if residual:  # defense in depth; constrained_order must not return these
            raise BlindSetError(
                "internal: order for %s violates %s" % (name, "; ".join(residual))
            )
        orders[name] = seq
    if len(names) > 1:
        distinct = {tuple(c.path.name for c in seq) for seq in orders.values()}
        if len(distinct) != len(names):
            raise BlindSetError(
                "two listeners were handed the same play order -- position bias "
                "would add instead of cancelling. Change --seed."
            )

    roster = roster_fingerprint(base, digests)
    key_path = key_dir / ("%s-%d-%s.json" % (KEY_PREFIX, seed, roster))

    key_entries: Dict[str, dict] = {}
    order_index = {
        n: {c.path.name: i + 1 for i, c in enumerate(orders[n])} for n in names
    }
    for c in base:
        lab = label_of[c.path.name]
        key_entries[lab] = {
            "voice": c.voice,
            "engine": c.engine,
            "anchor_role": c.anchor_role,
            "page": c.page,
            "gender": c.gender,
            "clip_source": c.clip_source,
            "wer": c.wer,
            "wer_gated": c.wer_gated,
            "selftest_standin": c.standin,
            "source_file": c.path.name,
            "provenance": c.source,
            "sha256": digests[c.path.name],
            "format": describe_wav(c.path),
            "play_order": {n: order_index[n][c.path.name] for n in names},
        }

    if dry_run:
        print("DRY RUN -- nothing written.")
        print("  clips         : %d scored + 1 unscored warm-up" % len(base))
        print("  listeners     : %s" % ", ".join(names))
        print("  listening dir : %s" % out_dir)
        print("  key           : %s" % key_path)
        print("  seed          : %d   roster %s" % (seed, roster))
        print("  integrity     : %d/%d clip sha256 match the bytes; seal OK (%s)"
              % (len(base), len(base), driver.SEAL_VERSION))
        for line in integrity_notes:
            print("  stand-in K6   : %s" % line)
        print("  impostor tier : %s%s -- %s"
              % (tier,
                 "  (%s)" % UNAVAILABLE_GATE4 if tier_c else "",
                 tier_detail.get("reason", "")))
        print(
            "  warm-up       : %s.wav (from %s, first %.1fs, NOT scored; "
            "outside_scored_set=%s)"
            % (
                WARMUP_LABEL,
                warmup_spec["derived_from"],
                WARMUP_SECONDS,
                warmup_spec["outside_scored_set"],
            )
        )
        if warmup_spec["contamination"]:
            print("  warm-up LEAK  : %s" % warmup_spec["contamination"])
        print(
            "  size channel  : engine %d runs / %d distinct (leak=%s); "
            "role %d runs / %d distinct (leak=%s)"
            % (
                audit["size_sort_engine"]["runs"],
                audit["size_sort_engine"]["distinct"],
                audit["size_sort_reveals_engine"],
                audit["size_sort_anchor_role"]["runs"],
                audit["size_sort_anchor_role"]["distinct"],
                audit["size_sort_reveals_anchor_role"],
            )
        )
        print(
            "  channels      : created/modified/name NOT MEASURED -- --dry-run "
            "writes no files, and those three are graded by reading the built "
            "listening dir back off disk (G1). A real build measures and "
            "enforces all four."
        )
        print("  constraints   :")
        for con in ORDER_CONSTRAINTS:
            print("      - %s" % con)
        for name in names:
            print("")
            print("  ORDER for %s (listener seed %d)" % (name, order_seeds[name]))
            print(
                "     0. %-6s %-16s %-16s (WARM-UP, not scored)"
                % (
                    WARMUP_LABEL,
                    "outside-set" if warmup_spec["outside_scored_set"] else ROLE_GARBAGE,
                    warmup_spec["derived_from"],
                )
            )
            for i, c in enumerate(orders[name], start=1):
                print(
                    "    %2d. %-6s %-16s %-16s %s"
                    % (i, label_of[c.path.name], c.anchor_role, c.engine, c.path.name)
                )
            print(
                "    constraint violations: %s"
                % (", ".join(order_violations(orders[name])) or "NONE")
            )
        return key_path

    # G1: what each listening-dir filename actually is, for the channel audit.
    clip_labels = {
        label_of[c.path.name] + ".wav": {
            "engine": c.engine,
            "anchor_role": c.anchor_role,
        }
        for c in base
    }

    if key_path.exists():
        raise BlindSetError(
            "key file already exists: %s\n"
            "  Refusing even under --force. A key is the only record of which clip "
            "was which; overwriting one destroys an already-collected session.\n"
            "  The filename is (seed, roster-content-hash), so an identical name "
            "means an identical roster at an identical seed -- i.e. the same "
            "blinding. Move the old key aside, or pass a different --seed."
            % key_path
        )

    # K4: build ASIDE, then swap. --force used to mkdir(exist_ok=True) and write
    # on top, which MERGED the previous roster into this one: clips of a run
    # nobody holds a key for sat in the listening dir under tokens no sheet had
    # a row for. Nothing is written into out_dir until the whole set is ready.
    staging = _staging_dir(out_dir)
    if staging.exists():
        shutil.rmtree(staging)
    staging.mkdir(parents=True)
    key_dir.mkdir(parents=True, exist_ok=True)
    try:
        for c in base:
            _copy_bytes(c.path, staging / (label_of[c.path.name] + ".wav"))
        warmup_meta = _write_warmup(warmup_spec, staging / (WARMUP_LABEL + ".wav"))

        (staging / PLAYLIST_INDEX_FILENAME).write_text(
            _render_playlist_index(names, self_test), encoding="ascii", newline="\r\n"
        )
        for name in names:
            seq_labels = [label_of[c.path.name] for c in orders[name]]
            (staging / ("PLAYLIST-%s.txt" % name)).write_text(
                _render_playlist(name, seq_labels, self_test, warmup_note, tier_banner),
                encoding="ascii",
                newline="\r\n",
            )
            (staging / ("SHEET-%s.md" % name)).write_text(
                _render_sheet(name, seq_labels, self_test, warmup_note, tier_banner),
                encoding="ascii",
                newline="\r\n",
            )
        if self_test:
            (staging / SELFTEST_MARKER_FILENAME).write_text(
                SELFTEST_MARKER_TEXT, encoding="ascii", newline="\r\n"
            )
        if tier_c:
            (staging / TIER_C_MARKER_FILENAME).write_text(
                TIER_C_MARKER_TEXT, encoding="ascii", newline="\r\n"
            )

        # B2/G1: identical creation AND modification stamp on EVERY file,
        # applied last so nothing re-stamps, then MEASURED before this set is
        # allowed to become the listening dir. Refusing here costs nothing --
        # out_dir has not been touched yet, so a previous panel survives intact.
        _stamp_times(staging)
        enforce_ordering_channels(ordering_channel_audit(staging, clip_labels))
        swap_into_place(staging, out_dir)
    finally:
        if staging.exists():
            shutil.rmtree(staging, ignore_errors=True)

    # G1: the AUTHORITATIVE read is the dir the operator actually hands over,
    # after the rename, not the staging dir. Everything printed below and
    # recorded in the key comes from this measurement.
    chan_audit = ordering_channel_audit(out_dir, clip_labels)
    try:
        enforce_ordering_channels(chan_audit)
    except BlindSetError as exc:
        shutil.rmtree(out_dir, ignore_errors=True)
        raise BlindSetError(
            "%s\n"
            "  This set passed the same audit in staging and failed it after "
            "the move into place, so the move itself re-timestamped the files. "
            "The half-blinded set has been DELETED (%s) and NO key was written: "
            "a panel nobody can un-blind is better than one that looks blind "
            "and is not." % (exc, out_dir)
        ) from exc

    key_doc = {
        "schema": KEY_SCHEMA,
        "protocol": "documentation/operator/storytime-spike2-audition-protocol.md",
        "created_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "seed": seed,
        "roster_sha8": roster,
        "self_test": self_test,
        "manifest_mode": declared_mode,
        "manifest_seal": str(manifest_doc.get("seal") or ""),
        "manifest_seal_version": str(manifest_doc.get("seal_version") or ""),
        "integrity": {
            "clip_sha256_verified_against_bytes": True,
            "manifest_seal_verified": True,
            "verified_by": "scripts/storytime_spike2.py verify_manifest + compute_seal",
            "seal_covers_toplevel_fields": list(driver.SEAL_TOPLEVEL_FIELDS),
            "note": (
                "every clip's bytes were re-hashed and matched to its manifest "
                "row, and the run seal was recomputed over the attributions AND "
                "over the decision-bearing top-level fields (%s), before any "
                "clip was copied into the listening dir"
                % ", ".join(driver.SEAL_TOPLEVEL_FIELDS)
            ),
        },
        "impostor_tier": tier,
        "impostor_tier_source": "re-derived from the audio by this packager",
        "impostor_tier_detail": tier_detail,
        "gate4_valid": not tier_c,
        "go_capable": (not tier_c) and (not self_test),
        "unavailable_gates": [UNAVAILABLE_GATE4] if tier_c else [],
        "accept_tier_c": bool(accept_tier_c),
        "impostor_page_coverage": impostor_page_coverage(base),
        "label_style": label_style,
        "render_dir": str(render_dir),
        "listening_dir": str(out_dir),
        "listeners": names,
        "listener_order_seeds": order_seeds,
        "order_constraints": list(ORDER_CONSTRAINTS),
        "orders": {
            n: [WARMUP_LABEL] + [label_of[c.path.name] for c in orders[n]]
            for n in names
        },
        "warmup": warmup_meta,
        "n_clips_scored": len(base),
        "role_counts": {
            role: sum(1 for c in base if c.anchor_role == role) for role in VALID_ROLES
        },
        "anti_tell": dict(
            audit,
            constant_mtime_epoch=CONSTANT_MTIME_EPOCH,
            # G1: measured off the built listening dir, not asserted.
            listening_dir_channels=chan_audit,
        ),
        "labels": key_entries,
        "reproduce": (
            "python scripts/storytime_spike2_blind.py --render-dir %s --out-dir %s "
            "--seed %d --label-style %s --listener-names %s%s%s%s"
            % (
                render_dir,
                out_dir,
                seed,
                label_style,
                ",".join(names),
                " --self-test" if self_test else "",
                " --accept-tier-c" if accept_tier_c else "",
                (" --warmup-src %s" % warmup_spec["path"])
                if warmup_spec["outside_scored_set"]
                else "",
            )
        ),
        "warning": (
            "DO NOT OPEN DURING THE SESSION. Reveal only after every score is "
            "written down and copied into the report."
        ),
    }
    key_path.write_text(
        json.dumps(key_doc, indent=2, sort_keys=True) + "\n", encoding="ascii"
    )

    latest = key_dir / KEY_LATEST_FILENAME
    if latest.exists():
        latest_note = "LEFT ALONE (already points at an earlier run)"
    else:
        latest_note = "written -> %s" % key_path.name
        latest.write_text(
            json.dumps(
                {
                    "schema": "storytime-spike2-blind-key-pointer/1",
                    "key_file": key_path.name,
                    "seed": seed,
                    "roster_sha8": roster,
                    "note": "pointer only; never overwritten once written",
                },
                indent=2,
                sort_keys=True,
            )
            + "\n",
            encoding="ascii",
        )

    print("Built blind set: %d scored clips + 1 unscored warm-up" % len(base))
    print("  listening dir : %s" % out_dir)
    print("  listeners     : %s (one INDEPENDENT order each)" % ", ".join(names))
    print("  playlists     : PLAYLIST-<listener>.txt  (PLAYLIST.txt is an index)")
    print("  sheets        : SHEET-<listener>.md")
    print(
        "  warm-up       : %s.wav from %s -- unscored, excluded from all "
        "statistics (outside_scored_set=%s)"
        % (WARMUP_LABEL, warmup_spec["derived_from"],
           warmup_spec["outside_scored_set"])
    )
    if warmup_spec["contamination"]:
        print("  warm-up LEAK  : %s" % warmup_spec["contamination"])
        print("                  disclosed verbatim on every SHEET and PLAYLIST.")
    print("  integrity     : %d clip sha256 verified against the bytes; manifest "
          "seal %s... verified (%s)"
          % (len(base), str(manifest_doc.get("seal") or "")[:16],
             driver.SEAL_VERSION))
    for line in integrity_notes:
        print("  stand-in K6   : %s" % line)
    print("  impostor tier : %s -- %s" % (tier, tier_detail.get("reason", "")))
    if tier_c:
        print("  " + "!" * 68)
        print("  !! %s -- THIS PANEL CANNOT RETURN GO." % UNAVAILABLE_GATE4)
        print("  !! Gate 4 is unavailable; gates 1-3 (quality) remain measurable.")
        print("  !! Marker file  : %s" % TIER_C_MARKER_FILENAME)
        print("  !! Every sheet and playlist carries the banner; the key records")
        print("  !! go_capable: false and unavailable_gates: [%s]." % UNAVAILABLE_GATE4)
        print("  " + "!" * 68)
    print("  KEY (hold it) : %s" % key_path)
    print("  KEY-latest    : %s" % latest_note)
    print(
        "  roles         : %s"
        % ", ".join("%s=%d" % (k, v) for k, v in sorted(key_doc["role_counts"].items()))
    )
    print(
        "  seed          : %d  roster %s  (re-runnable; never wall-clock seeded)"
        % (seed, roster)
    )
    for line in channel_audit_lines(chan_audit):
        print(line)
    print(
        "                  every channel above is ENFORCED: a settable stamp "
        "that is not uniform, or any sort that rebuilds the engine or role "
        "grouping, is a refusal (K7/G1), never a warning."
    )
    if self_test:
        print(
            "  SELF-TEST     : listening dir stamped %s -- NOT an audition"
            % SELFTEST_MARKER_FILENAME
        )
    return key_path


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(
        description="Package storytime spike-2 renders into a blind listening set."
    )
    ap.add_argument("--render-dir", required=True, help="dir of rendered audition clips")
    ap.add_argument(
        "--out-dir", required=True, help="listening dir (opaque clips land here)"
    )
    ap.add_argument(
        "--key-dir",
        default=None,
        help="where the KEY goes (default: <out-dir>/../key); "
        "must NOT be inside --out-dir",
    )
    ap.add_argument(
        "--seed",
        type=int,
        default=DEFAULT_SEED,
        help="explicit shuffle seed (default: %d). Never wall-clock." % DEFAULT_SEED,
    )
    ap.add_argument(
        "--label-style",
        choices=("token", "alpha"),
        default="token",
        help="token = 4-char opaque tokens per protocol section 5 (default); "
        "alpha = clip_a, clip_b, ...",
    )
    group = ap.add_mutually_exclusive_group()
    group.add_argument(
        "--listeners",
        type=int,
        default=None,
        help="number of listeners; each gets an independent order "
        "(names listener-1..listener-N)",
    )
    group.add_argument(
        "--listener-names",
        default=None,
        help="comma-separated listener names (default: %s)"
        % ",".join(DEFAULT_LISTENERS),
    )
    ap.add_argument(
        "--self-test",
        action="store_true",
        help="permit clips marked %s. Stamps the listening dir as NOT an audition."
        % STANDIN_KEY,
    )
    ap.add_argument(
        "--accept-tier-c",
        action="store_true",
        help="K3: build a panel whose impostor tier re-derives to C. Such a panel "
        "CANNOT return GO -- Gate 4 is unavailable and every artifact is stamped "
        "%s. Quality gates 1-3 remain measurable. Without this flag a Tier C set "
        "is refused." % UNAVAILABLE_GATE4,
    )
    ap.add_argument(
        "--warmup-src",
        default=None,
        metavar="WAV",
        help="K8: 24 kHz mono 16-bit speech from OUTSIDE the scored set to use as "
        "the unscored warm-up (different voice AND different page). Default: a "
        "%s/ dir beside the render dir if it holds a .wav; otherwise a disclosed, "
        "deliberately-degraded in-set fallback." % WARMUP_DIR_NAME,
    )
    ap.add_argument(
        "--force",
        action="store_true",
        help="REPLACE a non-empty listening dir (built aside, then swapped -- "
        "never merged with the previous roster) and permit a non-empty key dir. "
        "Never overwrites an existing key FILE.",
    )
    ap.add_argument(
        "--dry-run", action="store_true", help="validate and print; write nothing"
    )
    args = ap.parse_args(argv)

    listeners: Optional[Sequence[str]] = None
    if args.listener_names:
        listeners = [n for n in args.listener_names.split(",") if n.strip()]
    elif args.listeners is not None:
        if args.listeners < 1:
            print("BLIND SET REFUSED\n--listeners must be >= 1", file=sys.stderr)
            return 2
        listeners = ["listener-%d" % i for i in range(1, args.listeners + 1)]

    try:
        build_blind_set(
            args.render_dir,
            args.out_dir,
            seed=args.seed,
            key_dir=args.key_dir,
            label_style=args.label_style,
            force=args.force,
            dry_run=args.dry_run,
            self_test=args.self_test,
            listeners=listeners,
            accept_tier_c=args.accept_tier_c,
            warmup_src=args.warmup_src,
        )
    except BlindSetError as exc:
        print("BLIND SET REFUSED\n%s" % exc, file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
