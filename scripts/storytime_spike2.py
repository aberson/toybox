r"""Storytime spike 2 -- voice-clone audition render driver (ONE command).

Spike 2 answers ONE question: can a local zero-shot voice-cloning TTS engine
make a narrator that a blind family panel accepts as a parent reading a
storybook?  This script is the render half of that instrument.  It converts
the parent reference recordings, transcribes them, renders the frozen
storybook pages through every installed clone engine plus the Kokoro anchor,
builds the low-fi garbage anchor and the impostor anchor, verifies every clip
actually SPEAKS the frozen page, and hands the whole clip set to the blind
packager.

READ FIRST -- the measurement protocol is the contract this script implements:

    documentation/operator/storytime-spike2-audition-protocol.md

Operator flow (Windows PowerShell; run the PROJECT venv interpreter DIRECTLY):

    # 1. today, no recordings needed -- proves the wiring end to end
    .venv\Scripts\python.exe scripts\storytime_spike2.py --self-test --engines chatterbox

    # 2. once the recordings land in data\storytime\raw-recordings\
    .venv\Scripts\python.exe scripts\storytime_spike2.py --dry-run
    .venv\Scripts\python.exe scripts\storytime_spike2.py

R6 -- NEVER launch this with ``uv run``.  ``uv run`` re-syncs the project env
from pyproject/uv.lock, and a BARE sync STRIPS the optional extras: that
removes kokoro-onnx (the ``tts`` extra) out from under a running spike and
kills every KOKORO anchor -- the exact clip Gate 1 and Gate 2 are measured
against.  If the extras are already gone, restore BOTH in ONE command (a
single-extra sync strips the other):

    uv sync --extra image_gen --extra tts

The clone engines are NEVER imported here: each lives in its own isolated
python 3.11 venv and is driven as a subprocess through its own
``scripts/spike2_render_<engine>.py`` CLI.

MEASUREMENT VALIDITY (.claude/rules/measurement-validity.md).  Every cell of
the matrix is either rendered exactly as specified or reported FAILED.  There
is no substitution anywhere: not a different engine variant, not a different
voice, not a different take, not a shorter text, not a stub Kokoro tone.  A
silently filled cell would make the panel unmeasurable, so a failed cell
prints its exact error and the process exits non-zero.

Five defects found by an adversarial verification pass are closed here; each
guard below names the defect it exists for.

  D1  stale clips.  Every run CLEARS the driver-owned output dirs first, and
      the on-disk wav set is cross-checked against the manifest (both
      directions) before the handoff.  A subset re-run can no longer leave a
      previous engine's clips in the panel.
  D2  the IMPOSTOR anchor.  A same-engine, same-text, same-normalization clone
      of a NON-FAMILY voice of the same gender.  Without it "that sounds like
      Dad" cannot be told apart from "that sounds like a man" and the GO
      criterion is unfalsifiable.
  D3  word verification.  Every clip is transcribed with the SHIPPED
      faster-whisper wrapper and gated on WER against the frozen page plus a
      repeated-n-gram check.  Applies to the HUMAN ceiling anchors too.
  D4  blinding leak.  ffmpeg's default -map_metadata 0 propagated phone tags
      (title/artist) into the human anchors -- the only tagged clips in the
      roster, and a perfect tell.  Every write strips metadata and every clip
      is ffprobe-asserted tag-clean and tag-uniform.
  D5  self-test could never build a blind set.  It now renders clearly-marked
      Kokoro stand-in HUMAN clips, and a NON-self-test run aborts if any
      stand-in-marked artifact is anywhere near the audition tree.

A third adversarial pass (round 3) closed seven more; each guard names its id.

  R1  the manifest's attributions were not bound to the audio bytes.  Copying
      the known-garbage lofi bytes over a candidate filename -- with NO
      manifest edit -- seated garbage as a candidate at exit 0.  Every clip row
      now carries the sha256 of its FINAL bytes, and the manifest carries a
      run SEAL (a digest over the sorted attribution lines).  Swapping bytes
      breaks the per-clip digest; hand-editing an attribution breaks the seal.
      ``--verify-manifest <src-dir>`` re-checks both from the bytes on disk.
  R2  the reference set was unauthenticated.  raw-recordings/ is now refused if
      a file is byte-identical to ANY shipped synthetic reference, if a voice's
      three takes are not three DISTINCT recordings, or if a take TRANSCRIBES
      to one of the frozen pages (the HUMAN ceiling must be held out of the
      clone reference or ceiling and candidate share material).
  R3  a hand-rendered clip could enter the panel having never been transcribed.
      ``wer_gated`` is now true ONLY when this driver ran the text gate on the
      EXACT bytes that are on disk at manifest time -- the gate records the
      clip digest it ran against and it is re-checked before the row is written.
  R4  the HUMAN ceiling anchors received zero capture QC while a comment
      claimed the gate covered every raw-recordings file.  They now go through
      the same capture pre-gate as the takes, on a page-read duration window.
  R5  MAX_CELL_WER was calibrated on clean synthetic TTS and applied unchanged
      to phone-recorded humans.  Capture-sourced clips are now gated on the
      repeat/alignment checks only, with their WER REPORTED and printed as
      UNCALIBRATED, until ``--calibrate-capture-wer`` records a measured
      threshold from a throwaway human read.
  R6  --help told the operator to use ``uv run`` (see above).
  R7  clear_outputs deleted matching files BEFORE aborting on a foreign file.
      It now scans, aborts, and only then deletes.

A fourth adversarial pass (round 4) closed four more; each guard names its id.

  H1  the IMPOSTOR was separable on CHANNEL, not identity. Cloned from a clean
      synthetic reference it arrived 19-26 dB below a candidate cloned from a
      phone recording in its between-phrase floor, so a listener rejected every
      impostor on audible hiss carrying ZERO identity information: Gate 4 passed
      for free and the GO bar's margin was manufactured. Three tiers now exist
      and the tier is DERIVED from the floors measured on the FINAL RENDERED
      clips, never asserted by a flag --
        A  cloned from a REAL non-family gender-matched human recorded in the
           same room (raw-recordings/impostor_female_take1..3, impostor_male_*),
        B  cloned from the synthetic reference with room tone MEASURED FROM THE
           ACCEPTED PARENT REFERENCE mixed in, until the rendered floors land
           within IMPOSTOR_FLOOR_TOL_DB of the page+gender-matched candidates,
        C  neither -- Gate 4 is UNAVAILABLE and the panel CANNOT return GO.
      Every impostor now renders EVERY page, so Gate 4's subtraction is
      page-matched instead of mixing a gender difference with a page difference.

  H2  the text gate missed the artifact class the protocol disqualifies. A
      dropped 7-word clause (WER 0.062), an invented 8-word tail clause (0.099),
      an end-of-generation loop "until morning until morning" (0.049) and a
      "the the the" stutter (0.025) all passed a 0.10 WER budget and a 5-gram
      repeat check. A short-repeat detector (2-4 grams, weighted to adjacency
      and the final 20 words) and a 4-word unmatched-span check in BOTH
      directions now run beside the budget, and a red/green fixture set is
      re-classified on EVERY invocation -- a miss ABORTS the run.

  H3  no retry policy. Chatterbox Nano is non-deterministic and silently drops a
      whole sentence on roughly a third of draws, so the documented happy path
      failed the gate about half of runs with no recovery. A DECLARED, bounded
      per-cell retry now re-renders (MAX_CELL_ATTEMPTS, IMPOSTOR_MAX_ATTEMPTS),
      logs every attempt with its measured WER and the reason it failed, keeps
      the FIRST attempt that passes, never keeps a failing clip, and records the
      attempt count per clip in the manifest.

  H4  candidate coverage was unchecked, and ``parent_voices`` recorded the
      DISCOVERED voices rather than the DECLARED ones -- so a set with
      candidates for one parent described itself as complete. Coverage of every
      declared voice on every page is now enforced at manifest time and
      re-checked by --verify-manifest.

Exit codes: 0 ok | 1 one or more cells FAILED, or candidate coverage failed
| 2 abort (contract violation) | 3 --dry-run found blockers.
"""

from __future__ import annotations

import argparse
import asyncio
import difflib
import hashlib
import importlib.util
import inspect
import json
import math
import os
import re
import shutil
import subprocess
import sys
import time
import wave
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

REPO = Path(__file__).resolve().parents[1]
STORY = REPO / "data" / "storytime"
RAW_DIR = STORY / "raw-recordings"
SYNTH_DIR = STORY / "reference-synthetic"
SPIKE = STORY / "spike2"
PAGES_DIR = SPIKE / "pages"
REPORTS_DIR = SPIKE / "reports"
PROTOCOL_DOC = "documentation/operator/storytime-spike2-audition-protocol.md"

# ---------------------------------------------------------------------------
# Frozen measurement inputs
# ---------------------------------------------------------------------------
# Protocol section 2: the page text is a CONTROL -- identical for every clip,
# 60-110 words, sentence-final picture-book prose.  It is deliberately NOT one
# of the three reference paragraphs from the recording session, so no engine
# can score by echoing prosody it heard in its own reference.
#
# The text is frozen HERE and mirrored to data/storytime/spike2/pages/.  If a
# mirrored file ever differs from this constant the run ABORTS: a page text
# that drifts between runs silently un-controls the experiment.
PAGE_TEXTS: dict[str, str] = {
    "p1": (
        "The little blue boat had never been past the harbor wall. On the "
        "morning of the first warm day, the wind gave her sail a gentle push, "
        "and out she went, bobbing over the wrinkled water. A gull landed on "
        'her mast and asked where she was going. "I do not know yet," said '
        'the boat, "but I would like to find out." So the gull folded his '
        "wings, and together they sailed toward the far white edge of the sea."
    ),
    "p2": (
        "By evening the sky turned the color of peaches, and the little boat "
        'grew tired. "Do not worry," said the gull. "I know a quiet cove '
        'where the water sleeps." He flew ahead, one slow wingbeat at a time, '
        "until the harbor lights blinked on behind the hills. The boat "
        "drifted in, rocked twice, and let her anchor down into the soft gray "
        "sand. Far away, a bell rang once. And the sea, which never sleeps at "
        "all, hummed her a song until morning."
    ),
}
PAGE_IDS = ("p1", "p2")
PAGE_MIN_WORDS = 60
PAGE_MAX_WORDS = 110

# CANONICAL NAMES.  Three-way drift between code, runbook and README was found
# by the verification pass; these tuples are the single source of truth and
# every glob below is built from them.
PAGE_FILENAMES = {pid: "page_%s.txt" % pid for pid in PAGE_IDS}
VOICES = ("mom", "dad")
TAKE_IDS = ("take1", "take2", "take3")
# Clone reference takes the parents record.
CANONICAL_TAKE_STEMS = tuple(
    "%s_%s" % (v, t) for v in VOICES for t in TAKE_IDS
)
# Held-out HUMAN ceiling reads of the frozen pages.
HUMAN_ANCHOR_STEMS = {
    (voice, pid): "%s_page%s" % (voice, pid[1]) for voice in VOICES for pid in PAGE_IDS
}
CANONICAL_HUMAN_STEMS = ("mom_page1", "mom_page2", "dad_page1", "dad_page2")
assert sorted(HUMAN_ANCHOR_STEMS.values()) == sorted(CANONICAL_HUMAN_STEMS)

# Production TTS wire contract (toybox.tts.engine): 24 kHz mono 16-bit PCM.
OUT_SR = 24000
WHISPER_SR = 16000
# Protocol section 2: every clip loudness-normalized, human takes included.
LOUDNORM = "loudnorm=I=-16:TP=-1.5:LRA=11"
# The canonical manifest schema states the loudness target itself (not the whole
# ffmpeg filter string), so the packager and the scorer can compare it across
# runs without parsing ffmpeg syntax. The full filter is in the manifest's
# normalization block.
MANIFEST_LOUDNORM = "I=-16:TP=-1.5"
# D7: production ``synthesize()`` output is served RAW. Every clip in this
# panel is EBU R128 normalized, so a GO verdict is a verdict on NORMALIZED
# audio and normalization becomes a shipping requirement of the storytime
# write path. Recorded in the run summary and in both manifests so the
# protocol owner can state it rather than re-derive it.
NORMALIZATION_NOTE = (
    "every clip (human recordings included) is EBU R128 normalized with "
    "ffmpeg %s before it enters the panel; production toybox.tts.synthesize() "
    "output is served RAW, so a GO makes this normalization a shipping "
    "requirement of the storytime write path" % LOUDNORM
)
# Protocol section 4, verified on ffmpeg 8.0.1.
LOFI_FILTER = (
    "highpass=f=300,lowpass=f=3000,acrusher=bits=5:mode=log:aa=1,"
    "aecho=0.7:0.5:60:0.35,atempo=1.06," + LOUDNORM
)

# D4: ffmpeg's default is -map_metadata 0, which copies a phone's title/artist
# tags straight into the decoded WAV. Only the human anchors come from a phone,
# so those tags marked exactly the clips that gate two validity gates. Every
# ffmpeg write in this file carries these flags, and every written clip is then
# ffprobe-asserted below.
FFMPEG_STRIP_METADATA = ("-map_metadata", "-1", "-fflags", "+bitexact")
# Small allowlist. On ffmpeg 8.0.1 + `-fflags +bitexact` the produced WAVs
# carry NO tags at all; `encoder` is tolerated because some builds still stamp
# it and it is a build constant, identical on every clip. Anything else (an
# artist, a title, a comment, a creation_time) is an identifying tell.
ALLOWED_TAG_KEYS = frozenset({"encoder"})

# Reference gates.  Two tiers, both loud, neither silent.
HARD_MIN_SEC = 8.0        # below this the file is malformed input, not a take
HARD_MAX_SEC = 40.0
# Protocol section 8 CAPTURE pre-gate. Read the scope carefully: this is a gate
# on a MICROPHONE CAPTURE -- take length, capture headroom, room tone.
#
# R4. The previous revision of this comment claimed the gate was "applied to
# every file discovered in raw-recordings/, in every mode". That was FALSE: the
# four HUMAN ceiling anchors (mom_page1/mom_page2/dad_page1/dad_page2) were
# handed straight to the render loop with no QC at all, so the two clips that
# carry the ceiling of the identity axis were the only recordings in the run
# nobody checked for clipping, room tone or level. They now go through the
# IDENTICAL gate on the ANCHOR_* duration window below (a page read is a
# different LENGTH of recording than a clone take; nothing else differs).
#
# The gate is NOT applied to a reference this driver rendered itself through
# production Kokoro,
# because such a file has no microphone and no room; those are held to the
# build-time contract in ensure_impostor_references() (real synthesize(), exact
# expected transcript, mono/16-bit/24 kHz, in-range duration) plus the hard gate
# below, and their capture metrics are printed as ADVISORY so nothing is hidden.
#
# The previous revision applied the capture gate to synthetic references too, to
# avoid a "self-test bypass". That is the right instinct and the wrong mechanism:
# it produced a FALSE REJECT of a known-good artifact (the am_puck impostor
# reference, peak -0.2 dBFS), and a gate that rejects a known-good input is an
# uncalibrated gate (.claude/rules/measurement-validity.md). The instinct is
# honored instead by assert_pregate_calibrated(), which proves on EVERY run that
# the gate passes a clean anchor and rejects a deliberately degraded one -- a
# stronger guarantee than "it was applied to files that happened to pass".
PREGATE_MIN_SEC = 15.0
PREGATE_MAX_SEC = 30.0
PREGATE_PEAK_DBFS = -1.0  # peak must be BELOW this (capture headroom)
PREGATE_NOISE_DBFS = -50.0  # room tone must be at or below this
# Percentile of 20 ms frame RMS used to estimate the ROOM TONE.
#
# This was the 10th percentile and that is not a noise floor -- it is a measure
# of how much of the take is pauses. Measured on the four shipped synthetic
# references (identical text, no room, no mic):
#     voice          p1      p10     duration
#     am_puck      -79.6   -43.9      15.6 s   (dense read)
#     am_michael   -80.3   -61.0      19.5 s
#     af_heart     -92.9   -64.3      17.8 s
#     af_bella     -84.7   -70.6      18.7 s
# All four have a true floor below -79 dBFS; the p10 spread of 27 dB is entirely
# speaking density. On p10 the gate would reject a parent who reads without
# pauses and pass a parent who reads slowly in a noisy room -- exactly backwards.
# The 1st percentile lands in the actual inter-phrase silence. The -50 dBFS
# THRESHOLD is unchanged; only the estimator of the quantity it thresholds is.
PREGATE_NOISE_PCT = 1.0
NEAR_SILENT_DBFS = -45.0

# Z3 -- the FLOOR-floor. A physical-plausibility gate on capture-sourced audio.
#
# The hole it closes: raw-recordings/ was authenticated by BYTE IDENTITY only
# (scan_raw_for_synthetic / guard_raw_is_human_capture). Re-encoding a shipped
# Kokoro render breaks byte identity, so ten synthetic files were accepted as
# "[microphone capture]" and a full, confident, entirely synthetic audition ran
# to completion -- four of them reporting a between-phrase floor of -120.0 dBFS,
# which is this driver's own value for pure digital silence.
#
# A microphone in a room CANNOT produce digital silence between phrases. The
# room, the preamp and the converter all contribute. So the room-tone gate needs
# a lower bound as well as the upper bound PREGATE_NOISE_DBFS already applies:
# "quiet enough" is not the same claim as "a microphone was involved".
#
# THE THRESHOLD, from floors actually measured on this box this session (all p1
# of 20 ms frame RMS, the same estimator the gate reads):
#
#   shipped synthetic references (no mic, no room)
#     am_puck       -79.6      am_michael    -80.3
#     af_bella      -84.7      af_heart      -92.9
#   Kokoro renders re-encoded and planted in raw-recordings/ as "captures"
#     dad_page1     -85.8      dad_take1     -87.4      dad_page2     -87.6
#     dad_take2     -88.0      dad_take3     -89.5      mom_page1     -95.6
#     mom_take1/2/3 -120.0     mom_page2    -120.0
#   Chatterbox clone renders
#     -92.8 to -94.1
#
#   -> the LOUDEST floor any synthetic artifact produced here is -79.6 dBFS.
#      -75.0 dBFS sits 4.6 dB above it and 10.8 dB above the loudest planted
#      "capture" (-85.8). Everything synthetic measured this session is below
#      it; nothing recorded through a microphone has been measured here yet, so
#      the bound is set at the synthetic ceiling plus margin rather than at a
#      guessed room level. It is deliberately far BELOW any plausible real room
#      (a quiet bedroom on a phone lands around -60 to -70 dBFS), so it rejects
#      the physically impossible without opining on the merely quiet.
#      The harness already rests on this same physics elsewhere: Tier B refuses
#      to bed-match an impostor from a reference whose floor is digital silence.
#      Re-calibrate against the first REAL take (documentation/operator/
#      voice-recording-session.md) once one exists.
PREGATE_CAPTURE_FLOOR_MIN_DBFS = -75.0

# R4 -- the HUMAN ceiling anchors are a page READ, not a 15-30 s clone take.
# The frozen pages are 60-110 words; at an unhurried picture-book 100-160 wpm
# that is 23-66 s, and a parent who pauses on the pictures runs longer. The
# LEVEL gates (peak headroom, room tone) are identical to the take gate -- they
# are properties of the microphone and the room, not of the length of the read.
# Only the duration window differs, and it is stated here rather than reused so
# nobody has to guess which window an anchor was held to.
ANCHOR_HARD_MIN_SEC = 12.0
ANCHOR_HARD_MAX_SEC = 150.0
ANCHOR_PREGATE_MIN_SEC = 20.0
ANCHOR_PREGATE_MAX_SEC = 100.0

AUDIO_EXTS = (".wav", ".m4a", ".mp3")

# ---------------------------------------------------------------------------
# D3 -- word verification thresholds
# ---------------------------------------------------------------------------
# Protocol section 4 lists "a wrong or invented word" and "a sentence repeated,
# or a sentence dropped" as DISQUALIFYING artifacts. Dropping/repeating/
# inventing words is the signature failure of zero-shot clone TTS on a 60-110
# word input, and the engines are non-deterministic -- so this is the only gate
# that can see it. Container format and duration cannot: a render that speaks
# half the page twice passes both.
#
# The gate transcribes the rendered clip with the SHIPPED faster-whisper
# wrapper (model "small") and compares to the frozen page. Two calibration
# facts set the number:
#   * whisper-small reproduces clean 24 kHz TTS speech from this corpus almost
#     verbatim -- the shipped synthetic reference transcripts came back at
#     309/310 characters against a 308-character source, i.e. ~0-1% word error
#     that is ASR noise, not render error.
#   * the smallest artifact the protocol cares about is ONE dropped or repeated
#     sentence. The frozen pages are 5-7 sentences over 60-110 words, so one
#     lost sentence is >= 13% WER.
# 0.10 therefore sits above the ASR noise floor and below the smallest real
# defect. It is a floor on EVIDENCE, not a quality score: a clip at 0.09 is not
# "good", it is merely not provably word-broken.
MAX_CELL_WER = 0.10

# H3 -- the per-cell retry budget.
#
# Chatterbox Nano is non-deterministic and exposes NO seed. The round-3
# verifier drew the same p2 cell six times: it silently DROPPED the final
# 13-word sentence on 2 of 3 cells in one draw and 0 of 3 in another. So the
# documented happy path fails the text gate on roughly a third to a half of
# individual cells, and until now a single bad draw failed the whole run with
# no recovery.
#
# 3 attempts, not more: at an observed per-attempt failure rate of ~0.35 the
# residual is 0.35^3 ~= 4%, which is below the rate at which the OTHER failure
# modes (engine crash, transcription failure) dominate, and 3 keeps the worst
# case bounded at ~3x wall clock rather than "until it works" -- an unbounded
# retry is a machine for manufacturing a passing panel out of a broken engine.
# Every attempt is logged with its measured WER and the reason it failed, and
# the attempt COUNT is recorded per clip in the manifest, so a cell that needed
# three tries is visible in the evidence rather than laundered into a clean row.
#
# The budget applies ONLY to clips this driver can re-render. A microphone
# capture gets exactly one attempt -- there is nothing to re-roll, and a HUMAN
# ceiling anchor that fails the gate is a finding about the recording.
MAX_CELL_ATTEMPTS = 3
# One extra for the impostor: an impostor attempt can be spent on the text gate
# OR on the Tier-B channel match, and the two are independent draws.
IMPOSTOR_MAX_ATTEMPTS = 4
# A repeated span is invisible to WER when the engine repeats and then drops
# (insertions and deletions cancel). 5 words is long enough that natural prose
# repetition inside one page is vanishingly unlikely, and the reference's own
# n-gram counts are subtracted so a page that legitimately repeats a phrase is
# not punished for it.
REPEAT_NGRAM = 5

# R5 -- MAX_CELL_WER above is calibrated on CLEAN SYNTHETIC TTS and nothing
# else. Every number behind it (the 309/310-character reference transcripts)
# came from a 24 kHz Kokoro render with no microphone, no room and no human.
# Applying it unchanged to a phone-recorded parent reading aloud is an
# uncalibrated gate pointed at the two clips that set the ceiling of the
# identity axis: whisper WER on room audio with natural disfluency ("uh",
# a re-started sentence, a page turn) is materially higher, and a spurious
# HUMAN failure fails the WHOLE run closed with no diagnosis.
#
# So: capture-sourced clips are NOT held to MAX_CELL_WER. They are gated on the
# source-independent structural checks (a repeated n-gram, a long unmatched
# span) and their WER is REPORTED, loudly labelled UNCALIBRATED, until a real
# measurement exists. The one-command calibration hook is:
#
#   .venv\Scripts\python.exe scripts\storytime_spike2.py \
#       --calibrate-capture-wer <a throwaway human read>.m4a --calibrate-page p1
#
# It runs that read through the EXACT gate path (decode -> loudnorm -> shipped
# faster-whisper -> WER) and prints the observed WER. Re-run it on a few reads,
# then add --write-calibration to record the threshold in
# CAPTURE_WER_CALIBRATION, at which point capture clips are gated on a number
# derived from data. There is no way to set that threshold by guessing: the
# file records the observed samples it was derived from and the driver prints
# them every run.
CAPTURE_WER_CALIBRATION = SPIKE / "capture-wer-calibration.json"
# Headroom applied to the worst observed calibration read when
# --write-calibration proposes a threshold. 1.5x is not a measurement, it is a
# stated margin; the observed samples are recorded beside it so the number can
# always be re-derived or overridden by hand with evidence.
CAPTURE_WER_MARGIN = 1.5

# H2 -- the global WER budget and a 5-gram repeat check both MISS the artifact
# class the protocol calls disqualifying. Measured by the round-3 verifier
# against the 81-word p1 / 84-word p2 frozen pages, all UNDER MAX_CELL_WER and
# all invisible to REPEAT_NGRAM=5:
#     a dropped 7-word clause                       WER 0.062
#     an invented 8-word tail clause                WER 0.099
#     an end-of-generation loop "until morning
#       until morning" (3-4 words, no repeated
#       5-gram at all)                              WER 0.049-0.074
#     a mid-page stutter "the the the"              WER 0.025
# The tail loop is Chatterbox Nano's single most common failure and a global
# word-error BUDGET can never see it: four wrong words out of eighty-four is
# under any budget wide enough to tolerate ASR noise.
#
# Three checks now run, coarsest last:
#   1. SHORT REPEAT (short_repeat_hits) -- any 2-4 gram the clip says more often
#      than the page does, counted only when the extra occurrence is ADJACENT to
#      another (a stutter/loop) or lands in the final TAIL_WINDOW_WORDS words
#      (an end-of-generation loop). That weighting is what keeps it off ordinary
#      ASR variation, which is scattered and mid-page.
#   2. UNMATCHED SPAN (unmatched_spans) -- the longest contiguous run of
#      reference words the alignment could not match, and the same for the
#      hypothesis. A dropped clause is a reference-side run; an invented clause
#      is a hypothesis-side run.
#   3. the global WER budget, MAX_CELL_WER.
#
# The span threshold moves from 10 words to 4. 10 was set to "one sentence" and
# therefore could not see a dropped CLAUSE. Calibration evidence for 4: the
# largest contiguous mismatch any GREEN fixture produces is 2 words (a compound
# split like "wingbeat" -> "wing beat", or a contraction "do not" -> "don't"),
# and every red fixture's real artifact is 4 words or longer. Both directions
# are checked and every fixture is re-classified on EVERY run
# (assert_wer_detectors_calibrated) -- if any of them stops being classified
# correctly the run ABORTS, because a detector that has silently stopped
# detecting is worse than no detector at all.
UNMATCHED_SPAN_WORDS = 4
SHORT_REPEAT_NS = (2, 3, 4)
# Words at the end of the hypothesis where an end-of-generation loop lands. The
# frozen pages are 60-110 words and the observed loops repeat the final 2-4 word
# phrase, so 20 words covers the last sentence and a little before it.
TAIL_WINDOW_WORDS = 20

# R2(c) -- the HUMAN ceiling anchor must be HELD OUT of the clone reference.
# The whole design of the frozen pages (see PAGE_TEXTS) is that they are NOT one
# of the three recorded reference paragraphs, so no engine can score by echoing
# prosody it heard in its own reference. If a parent reads a frozen page into a
# take, that control is gone: the ceiling anchor and the candidate now share
# material and identity(HUMAN) - identity(KOKORO) is measuring memorization.
# A take that transcribes anywhere near a page is refused. 0.35 is deliberately
# loose -- it has to catch a PARTIAL read too, and there is no legitimate reason
# for a reference paragraph to land within 35% word error of a frozen page.
HOLDOUT_MAX_WER = 0.35

VOICE_MOM = "mom"
VOICE_DAD = "dad"

# Clip provenance (manifest ``source``). "capture" is a microphone recording
# from raw-recordings/; "render" is anything this driver or an engine produced.
SOURCE_RENDER = "render"
SOURCE_CAPTURE = "capture"

# Gender of the speaker a clip is meant to sound like. The impostor exists to
# prove the panel scores IDENTITY rather than GENDER, so the roster has to
# state gender explicitly instead of leaving it to be inferred from a voice id.
VOICE_GENDER: dict[str, str] = {
    "mom": "female",
    "dad": "male",
    "impostor_mom": "female",
    "impostor_dad": "male",
}
KOKORO_FEMALE_PREFIXES = ("af_", "bf_")
KOKORO_MALE_PREFIXES = ("am_", "bm_")

# ---------------------------------------------------------------------------
# Synthetic stand-ins (Kokoro renders, NEVER humans)
# ---------------------------------------------------------------------------
# Self-test clone references. In --self-test these ARE the candidate targets.
SELFTEST_REFS = {
    VOICE_MOM: SYNTH_DIR / "ref_synthetic_af_heart.wav",
    VOICE_DAD: SYNTH_DIR / "ref_synthetic_am_michael.wav",
}
# D5: self-test HUMAN ceiling stand-ins. Rendered from voices that appear
# NOWHERE else in the matrix, so a stand-in can never be mistaken for a
# candidate, an impostor, or the Kokoro anchor. Every self-test run stamps
# these in the manifest as ``selftest_standin: true`` and a real run refuses to
# start if any stand-in artifact is in the audition tree.
SELFTEST_HUMAN_VOICES = {VOICE_MOM: "af_nicole", VOICE_DAD: "am_onyx"}
SELFTEST_MARKER = "SELF-TEST-NOT-AN-AUDITION.txt"
STANDIN_HASHES = SPIKE / "selftest" / "STANDIN-HASHES.json"
# Manifest key the blind packager reads to refuse a stand-in in a real panel.
# Both sides pin the same literal; load_blind_module() checks they agree.
STANDIN_MANIFEST_KEY = "selftest_standin"

# D2 -- THE IMPOSTOR ANCHOR (false-accept control on the identity axis).
# Same engine, same frozen page, same normalization as the real candidates.
# The ONLY difference is the clone reference: a NON-FAMILY voice of the SAME
# GENDER as the target it controls for. The voices are deliberately distinct
# from the self-test stand-ins (af_heart / am_michael): in --self-test those
# stand-ins ARE the candidate references, so an impostor built from the same
# voice would be self-identical and would control nothing.
IMPOSTOR_ENGINE = "chatterbox"
# H1(a). EVERY impostor renders EVERY frozen page. Until now the female impostor
# was p1-only and the male p2-only, so Gate 4's subtraction
#     identity(candidate) - identity(impostor)
# mixed a GENDER difference with a PAGE difference and could not be page-matched
# by the scorer. One impostor per gender per page makes that subtraction a
# within-page, within-gender comparison.
IMPOSTOR_SPECS = (
    # (voice id, kokoro voice, synthetic clone reference)
    ("impostor_mom", "af_bella", SYNTH_DIR / "ref_impostor_af_bella.wav"),
    ("impostor_dad", "am_puck", SYNTH_DIR / "ref_impostor_am_puck.wav"),
)
IMPOSTOR_PAGES = PAGE_IDS
# Which parent voice's ACCEPTED clone reference supplies the room tone for the
# Tier-B channel match of each impostor. Gender-matched by construction.
IMPOSTOR_ROOM_TONE_SOURCE = {"impostor_mom": VOICE_MOM, "impostor_dad": VOICE_DAD}
# The impostor reference must say the SAME words as the candidate references
# so content is controlled and only the speaker changes. The text is read from
# the shipped stand-in transcript rather than restated here -- one source of
# truth on disk (code-quality.md section 2).
IMPOSTOR_REF_TEXT_SOURCE = SYNTH_DIR / "ref_synthetic_af_heart.txt"
IMPOSTOR_REF_MIN_SEC = 15.0
IMPOSTOR_REF_MAX_SEC = 25.0

# ---------------------------------------------------------------------------
# IMPOSTOR TIER -- the round-3 blocker, derived from measurement, never asserted
# ---------------------------------------------------------------------------
# The impostor is a FALSE-ACCEPT control: it must be rejected on IDENTITY, on
# the same channel as the clips it controls. Measured this session: an impostor
# cloned from a CLEAN SYNTHETIC reference sits 19-21 dB below a candidate cloned
# from a real phone recording in its between-phrase noise floor, because
# Chatterbox clones the reference's CHANNEL as well as its voice. A listener
# then rejects every impostor on audible hiss, carrying ZERO identity
# information -- Gate 4 passes for free and the GO bar's margin is manufactured.
#
#   Tier A (valid)      impostor cloned from a REAL non-family human of the
#                       matching gender, same device, same room, ideally the
#                       same day. Supply it as raw-recordings/impostor_female.*
#                       and impostor_male.* and it is picked up automatically.
#   Tier B (acceptable) impostor cloned from a synthetic reference with room
#                       tone MEASURED FROM THE ACCEPTED PARENT REFERENCE mixed
#                       in, such that the rendered impostor's p1 and p10
#                       frame-RMS floors land within IMPOSTOR_FLOOR_TOL_DB of
#                       the candidate clips it controls.
#   Tier C (INVALID)    impostor cloned from an unmatched clean reference.
#
# The tier is DERIVED from the p1/p10 floors actually measured on the rendered
# clips (plus whether the impostor reference was a microphone capture), written
# to manifest.impostor_tier, and re-derivable from the sealed bytes by
# --verify-manifest. There is deliberately no flag that sets it.
#
# 6 dB: the Tier-C signature this must exclude is 19-21 dB. Two takes of the
# same room on the same device differ by a couple of dB; 6 dB is roughly triple
# that and still a third of the signature. It is a STATED tolerance, not a
# measured one, and it is recorded in the manifest beside the numbers it judged.
IMPOSTOR_FLOOR_TOL_DB = 6.0
# Z2(a): the ONE frame-RMS percentile the impostor tier is decided on. p10 is
# measured, recorded and printed as a diagnostic but never gated -- see the
# "DO NOT RE-ADD p10" block in derive_impostor_tier() for the measured reason.
TIER_GATING_STATISTIC = "p1"
TIER_A = "A"
TIER_B = "B"
TIER_C = "C"
# Optional REAL human impostor references (Tier A). Non-family, gender-matched,
# same device/room as the parents. Absent -> the synthetic reference is used and
# the tier is decided by the measured floors (B if channel-matched, else C).
IMPOSTOR_HUMAN_STEMS = {
    "impostor_mom": "impostor_female",
    "impostor_dad": "impostor_male",
}
# Canonical Tier-A stems are take-numbered exactly like the parents' own takes
# (impostor_female_take1..3, impostor_male_take1..3) so the impostor is recorded
# in the SAME session shape as the voices it controls for. A bare
# ``impostor_female.wav`` is accepted as a single-take alias.
IMPOSTOR_TAKE_IDS = TAKE_IDS
CANONICAL_IMPOSTOR_STEMS = tuple(
    "%s_%s" % (stem, take)
    for stem in sorted(IMPOSTOR_HUMAN_STEMS.values())
    for take in IMPOSTOR_TAKE_IDS
)

# ---------------------------------------------------------------------------
# H1 -- TIER B: channel-match the impostor to the candidates it controls
# ---------------------------------------------------------------------------
# Tier B mixes room tone MEASURED FROM THE ACCEPTED PARENT REFERENCE into the
# synthetic impostor clone reference, then proves on the FINAL RENDERED CLIPS
# that the impostor's p1/p10 frame-RMS floors land within IMPOSTOR_FLOOR_TOL_DB
# of the page- and gender-matched candidates.
#
# The bed carries the SPECTRUM of the parent's own room, not white noise: white
# noise would match the level and miss the timbre, and a listener separates a
# hiss from a room as easily as a room from silence. It is synthesized as
# spectrum-shaped noise -- the average magnitude spectrum measured across the
# parent take's quietest frames, given random phase -- rather than by looping a
# recorded snippet.
#
# Looping was tried first and measured: a 0.72 s contiguous quiet run out of a
# real reference is not STATIONARY (it is usually a decaying phrase tail), so
# tiling it leaves the tiled bed's own quietest frames far below its RMS, and
# the mixed reference's p1 floor barely moves. Measured on the shipped
# references: +24 dB of looped bed moved the mixed p1 floor by 7 dB. A
# stationary bed moves it dB for dB, which is what makes the closed loop below
# converge at all.
#
# Frames at or below this percentile of the take's 20 ms frame RMS supply the
# SPECTRUM; the bed's LEVEL is set to the take's ROOM_TONE_LEVEL_PCT frame-RMS
# percentile -- deliberately the same p1 estimator the impostor-tier check
# thresholds, so "the room tone measured from the accepted parent reference" is
# measured with the very statistic it has to match.
ROOM_TONE_FRAME_PCT = 10.0
ROOM_TONE_LEVEL_PCT = 1.0
ROOM_TONE_MIN_SEC = 0.30      # least quiet material worth estimating a spectrum from
ROOM_TONE_NFFT = 1024         # ~43 ms at 24 kHz
# Fixed seed: the bed must be byte-identical on a re-run or the run is not
# reproducible. Never wall-clock.
ROOM_TONE_SEED = 20260831
# A reference whose between-phrase floor sits at or below this is DIGITAL
# SILENCE -- there is no room in it to measure. A driver-rendered Kokoro
# reference is exactly that (measured: ref_synthetic_af_heart.wav p1 = -120.0
# dBFS, i.e. literal zero samples), so in --self-test Tier B is genuinely
# unavailable and the run says so instead of mixing an all-zero bed and
# reporting a channel match it did not make.
ROOM_TONE_MIN_LEVEL_DBFS = -100.0
# The mix is a CLOSED LOOP because the reference->render transfer is not unity:
# Chatterbox clones the reference channel, EBU R128 normalization then re-gains
# the result, and the engine is non-deterministic. So the bed goes in at the
# level measured from the parent, the clip is rendered, its floors are measured,
# and the bed level is corrected by the observed dB deficit. Bounded, declared,
# and every attempt is logged with its measured floors.
TIER_B_MAX_ATTEMPTS = 3
# Never push the bed louder than this above the parent's own measured room tone.
# Past this the impostor is no longer "the parents' room", it is a noise clip.
TIER_B_MAX_BOOST_DB = 24.0
# Guard: the mixed reference must still pass the synthetic-reference contract
# (shape, duration, transcript) and must not clip.
TIER_B_REF_PEAK_CEILING_DBFS = -1.0

ROLE_CANDIDATE = "candidate"
ROLE_GOOD = "anchor_good"
ROLE_GARBAGE = "anchor_garbage"
ROLE_IMPOSTOR = "anchor_impostor"
# Roles this driver emits. The blind packager must accept every one of them or
# the handoff is impossible -- checked BEFORE any rendering happens.
EMITTED_ROLES = (ROLE_CANDIDATE, ROLE_GOOD, ROLE_GARBAGE, ROLE_IMPOSTOR)

# ---------------------------------------------------------------------------
# R1 -- the run SEAL: bind every attribution to the bytes it attributes
# ---------------------------------------------------------------------------
# The attack this closes needs no manifest edit at all. Copy the known-garbage
# lofi_p1.wav bytes over chatterbox_nano_mom_p1.wav and the packager exits 0,
# seating garbage as role=candidate while the same digest also plays under the
# garbage-anchor token: the candidate mean is dragged to the floor and Gate 2
# still "passes". A crash mid-write or a half-finished copy reaches the same
# state with no adversary at all.
#
# Three bindings, all computed AFTER every clip is final:
#   * per-clip ``sha256`` -- the digest of the FINAL bytes as they sit in the
#     render dir. Swap a clip's bytes and the row no longer describes the file.
#   * the per-clip attribution lines -- hand-edit ANY attribution field of ANY
#     row and the seal no longer matches.
#   * (Z1, seal-v2) the DECISION-BEARING top-level fields -- see below.
#
# The line format is frozen here and is the ONE definition (code-quality.md
# section 2): the packager MUST import ``compute_seal``/``seal_line`` from this
# module rather than re-deriving them, or the two sides will drift on something
# as small as how a null gender is spelled.
#
# Z1 -- SEAL v2, and why v1 was a spec error. v1 hashed ONLY the per-clip
# attribution lines, which left every top-level field a verdict actually rests
# on OUTSIDE the seal. Executed consequence: edit ``impostor_tier`` from "C" to
# "B" (or trim ``parent_voices`` to hide a parent who has no candidate clips)
# and not one sealed byte changes -- the seal still "verifies" and the scorer
# prints GO at exit 0 on a panel that cannot license one. v2 hashes the same
# clip lines PLUS a canonical serialization of mode / impostor_tier /
# gate4_valid / go_capable / parent_voices / engines / seed. The version string
# is bumped so a v1 manifest is REJECTED BY NAME rather than compared against a
# digest whose input set it never had.
SEAL_VERSION = "seal-v2"
SEAL_FIELDS = (
    "sha256", "file", "engine", "voice", "page", "anchor_role", "gender",
    "wer_gated",
)
SEAL_TOPLEVEL_FIELDS = (
    "mode", "impostor_tier", "gate4_valid", "go_capable", "parent_voices",
    "engines", "seed",
)
# Fields whose value is a SET rather than an ordered sequence: sorted before
# serialization, so a reordering is not a seal break while an addition or a
# removal is.
SEAL_TOPLEVEL_SORTED_FIELDS = frozenset({"parent_voices", "engines"})
SEAL_TOPLEVEL_PREFIX = "!top "
SEAL_CLIPS_MARKER = "!clips"
SEAL_FIELD_SEP = "  "
SEAL_NULL = "null"
SEAL_TRUE = "true"
SEAL_FALSE = "false"
SEAL_NOT_A_LIST = "!not-a-list:"


def _seal_scalar(value) -> str:
    if isinstance(value, bool):
        return SEAL_TRUE if value else SEAL_FALSE
    if value is None:
        return SEAL_NULL
    return str(value)


def _seal_value(row: dict, field_name: str) -> str:
    value = row.get(field_name)
    if field_name == "wer_gated":
        return SEAL_TRUE if value else SEAL_FALSE
    if value is None:
        return SEAL_NULL
    return str(value)


def seal_line(row: dict) -> str:
    """The one attribution line for one clip row. Never re-derive this."""
    return SEAL_FIELD_SEP.join(_seal_value(row, f) for f in SEAL_FIELDS)


def seal_toplevel_line(doc, field_name: str) -> str:
    """The one sealed line for one decision-bearing top-level field."""
    value = doc.get(field_name) if hasattr(doc, "get") else None
    if field_name in SEAL_TOPLEVEL_SORTED_FIELDS:
        if isinstance(value, (list, tuple)):
            text = ",".join(sorted(_seal_scalar(v) for v in value))
        else:
            # The SHAPE is sealed too: swapping the list for a bare string is a
            # forgery, not a formatting difference, so it must move the hash.
            text = SEAL_NOT_A_LIST + _seal_scalar(value)
    else:
        text = _seal_scalar(value)
    return "%s%s=%s" % (SEAL_TOPLEVEL_PREFIX, field_name, text)


def seal_toplevel_lines(doc) -> list[str]:
    return [seal_toplevel_line(doc, f) for f in SEAL_TOPLEVEL_FIELDS]


def seal_body(rows, doc) -> str:
    """The exact bytes the seal hashes. ONE definition -- never re-derive it.

    SEAL_VERSION is inside the hashed body, so a v1 digest can never collide
    with a v2 digest computed over the same rows.
    """
    head = "\n".join(seal_toplevel_lines(doc))
    body = "\n".join(sorted(seal_line(r) for r in rows))
    return "\n".join((SEAL_VERSION, head, SEAL_CLIPS_MARKER, body))


def compute_seal(rows, doc=None) -> str:
    """sha256 over the decision-bearing top-level fields AND the clip rows.

    ``doc`` is the manifest dict (or any mapping carrying
    SEAL_TOPLEVEL_FIELDS) and it is REQUIRED. A v2 seal cannot be computed from
    the clip rows alone, and quietly returning a rows-only digest here is
    exactly the v1 hole -- so a rows-only call fails loudly rather than handing
    back something weaker than the caller believes it is getting.
    """
    if doc is None:
        raise TypeError(
            "compute_seal(rows, doc) needs the manifest document: %s seals the "
            "decision-bearing top-level fields (%s) as well as the clip "
            "attributions. A rows-only call is the seal-v1 shape and would "
            "leave impostor_tier / gate4_valid / go_capable / parent_voices "
            "forgeable with a text editor. Pass the manifest dict, or call "
            "compute_manifest_seal(doc)."
            % (SEAL_VERSION, ", ".join(SEAL_TOPLEVEL_FIELDS))
        )
    return hashlib.sha256(seal_body(rows, doc).encode("utf-8")).hexdigest()


def compute_manifest_seal(doc) -> str:
    """compute_seal over a whole manifest doc (clips read from doc['clips'])."""
    rows = doc.get("clips") if isinstance(doc, dict) else None
    return compute_seal(rows if isinstance(rows, list) else [], doc)


def derive_impostor_tier(
    clip_rows: list[dict], human_impostor_voices: set
) -> tuple[str, dict]:
    """R3-blocker: decide the impostor tier FROM THE MEASURED FLOORS.

    The impostor only controls the identity axis if a listener has to use
    IDENTITY to reject it. Chatterbox clones the reference's CHANNEL, so an
    impostor cloned from a clean synthetic reference arrives 19-21 dB quieter
    between phrases than a candidate cloned from a phone recording -- an
    audible, identity-free tell. This compares each impostor clip's p1 and p10
    frame-RMS floors against the GENDER-MATCHED candidates it controls for.

    There is deliberately no flag. Tier A additionally requires the impostor's
    clone reference to have been a real microphone capture, which is a fact
    about which file was used, established at discovery time.

    Z2(a) -- THE GATING STATISTIC IS p1 ONLY. DO NOT RE-ADD p10.
    The criterion used to be ``max(|dp1|, |dp10|)``, and that made GO-capability
    a per-run coin flip. p10 is the 10th percentile of frame RMS: it is
    dominated by how much of a clip is PAUSES (speaking density), not by the
    channel. Measured on this box across runs with an IDENTICAL reference set,
    identical engine, identical roster and identical pages -- the only thing
    that differed was the stochastic render draw:

        run        worst |dp1|    worst |dp10|   tier under max()
        05-44-59Z      0.3 dB         4.9 dB          B
        06-24-41Z      2.2 dB         5.9 dB          B
        07-15-03Z     13.7 dB        24.7 dB          C
        07-47-26Z      1.2 dB        26.9 dB          C
        (tolerance 6.0 dB)

    p10 swung 4.9 -> 26.9 dB, five times its own tolerance, on identical
    configurations, and the 07-47 run was declared Tier C -- Gate 4 INVALID, GO
    unreachable -- on a run whose CHANNEL matched to 1.2 dB. The tier exists to
    say "a listener cannot reject the impostor on channel alone"; p10 does not
    measure the channel, so gating on it reported the wrong answer in both
    directions and handed an operator a statistic they could re-roll.
    p10 is still MEASURED and still RECORDED per clip (delta_p10_db,
    worst_delta_p10_db) as a diagnostic, and it is printed. It does not gate.
    """
    imp = [r for r in clip_rows if r.get("anchor_role") == ROLE_IMPOSTOR]
    cand = [r for r in clip_rows if r.get("anchor_role") == ROLE_CANDIDATE]
    if not imp:
        return TIER_C, {
            "reason": (
                "no impostor clip in the roster: there is no false-accept control "
                "at all, so Gate 4 is not merely weak, it is absent"
            ),
            "gating_statistic": TIER_GATING_STATISTIC,
            "worst_delta_db": None,
            "worst_delta_p1_db": None,
            "worst_delta_p10_db": None,
            "tolerance_db": IMPOSTOR_FLOOR_TOL_DB,
            "p10_is_diagnostic_only": True,
            "per_clip": [],
        }
    if not cand:
        return TIER_C, {
            "reason": (
                "no candidate clips to compare the impostor's channel against"
            ),
            "gating_statistic": TIER_GATING_STATISTIC,
            "worst_delta_db": None,
            "worst_delta_p1_db": None,
            "worst_delta_p10_db": None,
            "tolerance_db": IMPOSTOR_FLOOR_TOL_DB,
            "p10_is_diagnostic_only": True,
            "per_clip": [],
        }

    per_clip: list[dict] = []
    worst_p1 = 0.0
    worst_p10 = 0.0
    for row in imp:
        # H1: page-matched FIRST. A p1 impostor compared against p2 candidates
        # mixes a page difference into a channel measurement, and Gate 4's
        # subtraction inherits the same confound. Gender-only and all-clips
        # remain as NAMED fallbacks so the basis is never silently widened.
        matched = [
            c
            for c in cand
            if c.get("gender") == row.get("gender")
            and c.get("page") == row.get("page")
        ]
        basis = "page+gender-matched candidates"
        if not matched:
            matched = [c for c in cand if c.get("gender") == row.get("gender")]
            basis = "gender-matched candidates (NO page match available)"
        if not matched:
            matched = cand
            basis = "ALL candidates (no gender match available)"
        ref_p1 = float(np.median([c["noise_floor_p1_dbfs"] for c in matched]))
        ref_p10 = float(np.median([c["noise_floor_p10_dbfs"] for c in matched]))
        d1 = abs(float(row["noise_floor_p1_dbfs"]) - ref_p1)
        d10 = abs(float(row["noise_floor_p10_dbfs"]) - ref_p10)
        # Z2(a): the number the tier is decided on is worst_p1, p1 ONLY.
        # d10 is measured and recorded below, and deliberately not folded in.
        worst_p1 = max(worst_p1, d1)
        worst_p10 = max(worst_p10, d10)
        per_clip.append(
            {
                "file": row["file"],
                "gender": row.get("gender"),
                "page": row.get("page"),
                "basis": basis,
                "n_matched_candidates": len(matched),
                "impostor_p1_dbfs": row["noise_floor_p1_dbfs"],
                "candidate_median_p1_dbfs": round(ref_p1, 1),
                "delta_p1_db": round(d1, 1),
                "impostor_p10_dbfs": row["noise_floor_p10_dbfs"],
                "candidate_median_p10_dbfs": round(ref_p10, 1),
                "delta_p10_db": round(d10, 1),
            }
        )

    detail = {
        # Z2(a): the ONE statistic the tier is decided on. p10 rides along as a
        # diagnostic and must never be folded back into this number.
        "gating_statistic": TIER_GATING_STATISTIC,
        "worst_delta_db": round(worst_p1, 1),
        "worst_delta_p1_db": round(worst_p1, 1),
        "worst_delta_p10_db": round(worst_p10, 1),
        "tolerance_db": IMPOSTOR_FLOOR_TOL_DB,
        "p10_is_diagnostic_only": True,
        "p10_note": (
            "p10 is the 10th percentile of frame RMS and is dominated by "
            "SPEAKING DENSITY, not by the channel. It swung 4.9-26.9 dB across "
            "runs with an identical reference set, so gating on it made the "
            "tier a per-run coin flip. Recorded, printed, never gated."
        ),
        "per_clip": per_clip,
        "human_impostor_references": sorted(human_impostor_voices),
    }
    if worst_p1 > IMPOSTOR_FLOOR_TOL_DB:
        detail["reason"] = (
            "the impostor's between-phrase CHANNEL floor (p1) sits %.1f dB from "
            "the candidates it controls (tolerance %.1f dB; p10 %.1f dB, "
            "diagnostic only). A listener can reject it on channel alone, with "
            "zero identity information, so Gate 4 passes for free and the GO "
            "margin is manufactured."
            % (worst_p1, IMPOSTOR_FLOOR_TOL_DB, worst_p10)
        )
        return TIER_C, detail
    imp_voices = {str(r.get("voice")) for r in imp}
    if imp_voices and imp_voices.issubset(human_impostor_voices):
        detail["reason"] = (
            "every impostor is cloned from a REAL non-family human capture and "
            "its CHANNEL (p1) sits within %.1f dB of the candidates (worst p1 "
            "%.1f dB; p10 %.1f dB, diagnostic only)"
            % (IMPOSTOR_FLOOR_TOL_DB, worst_p1, worst_p10)
        )
        return TIER_A, detail
    detail["reason"] = (
        "the impostor is cloned from a synthetic reference but its CHANNEL (p1) "
        "sits within %.1f dB of the candidates it controls (worst p1 %.1f dB; "
        "p10 %.1f dB, diagnostic only), so it is rejectable only on identity"
        % (IMPOSTOR_FLOOR_TOL_DB, worst_p1, worst_p10)
    )
    return TIER_B, detail


# ---------------------------------------------------------------------------
# Z2(c) -- the audition run LEDGER: make re-rolls legible, never block them
# ---------------------------------------------------------------------------
# The impostor tier is derived from stochastic renders, so an operator who wants
# GO can simply re-run until Tier B appears -- fifteen minutes a draw, and the
# manifest records only the winning draw. That is the per-cell retry-budget
# laundering pattern one level up, and it was unbudgeted and unlogged.
#
# This does NOT block re-runs. Blocking would be wrong: a re-run is a legitimate
# response to a failed render. It makes them VISIBLE. Every run against a given
# reference set gets a number, and the number, the prior draws and their derived
# tiers ride in the manifest and the run report -- so "Tier B on run 1 of 1" and
# "Tier B on run 7 of 7 after six C's" are different artifacts to read.
#
# Keyed by the REFERENCE SET, not by the run: changing which recordings are in
# raw-recordings/ legitimately starts a new series; re-rolling the renders over
# the same recordings does not.
AUDITION_RUN_LEDGER = SPIKE / "audition-run-ledger.json"
LEDGER_HISTORY_MAX = 300


def reference_set_digest(refs) -> str:
    """sha256 over the identity and SOURCE BYTES of every reference in a run."""
    parts = sorted(
        "%s/%s/%s/%s" % (r.voice, r.take, r.kind, r.digest or "no-digest")
        for r in refs
    )
    return hashlib.sha256("\n".join(parts).encode("utf-8")).hexdigest()


def _read_ledger() -> dict:
    if not AUDITION_RUN_LEDGER.is_file():
        return {"sets": {}}
    try:
        doc = json.loads(AUDITION_RUN_LEDGER.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise Abort(
            "%s exists but cannot be read (%s). It is the record of how many "
            "times this reference set has been auditioned; running with it "
            "unreadable would hide exactly the re-rolling it exists to show. "
            "Repair or delete it deliberately." % (AUDITION_RUN_LEDGER, exc)
        ) from exc
    if not isinstance(doc, dict) or not isinstance(doc.get("sets"), dict):
        raise Abort(
            "%s is malformed (no 'sets' object). See reference_set_digest()."
            % AUDITION_RUN_LEDGER
        )
    return doc


def _write_ledger(doc: dict) -> None:
    doc["note"] = (
        "one entry per REFERENCE SET; one history row per audition run against "
        "it. tier=null means the run never reached a tier derivation (it was "
        "abandoned or it failed). Re-runs are allowed and are not laundering "
        "when they are visible -- that is what this file is for."
    )
    try:
        AUDITION_RUN_LEDGER.parent.mkdir(parents=True, exist_ok=True)
        AUDITION_RUN_LEDGER.write_text(
            json.dumps(doc, indent=2), encoding="utf-8"
        )
    except OSError as exc:
        raise Abort(
            "cannot write the audition run ledger %s (%s). Without it a re-roll "
            "leaves no trace, and the whole point of the record is that the "
            "artifact shows how many draws it took."
            % (AUDITION_RUN_LEDGER, exc)
        ) from exc


def ledger_open_run(ref_digest: str, mode: str, seed: int, n_refs: int) -> dict:
    """Reserve this run's number BEFORE it renders. Returns the open record.

    Reserving up front is the point: a run killed the moment its tier comes out
    C still leaves a row (with tier=null), so an operator cannot re-roll by
    aborting the runs they do not like.
    """
    doc = _read_ledger()
    entry = doc["sets"].setdefault(
        ref_digest,
        {"runs": 0, "first_utc": None, "last_utc": None, "n_references": n_refs,
         "history": []},
    )
    stamp = time.strftime("%Y-%m-%dT%H-%M-%SZ", time.gmtime())
    entry["runs"] = int(entry.get("runs") or 0) + 1
    entry["first_utc"] = entry.get("first_utc") or stamp
    entry["last_utc"] = stamp
    entry["n_references"] = n_refs
    prior = [
        dict(row) for row in (entry.get("history") or []) if isinstance(row, dict)
    ]
    entry["history"] = (prior + [{
        "n": entry["runs"],
        "utc": stamp,
        "mode": mode,
        "seed": seed,
        "tier": None,
        "gating_statistic": TIER_GATING_STATISTIC,
        "worst_delta_p1_db": None,
        "worst_delta_p10_db": None,
    }])[-LEDGER_HISTORY_MAX:]
    _write_ledger(doc)
    return {
        "path": str(AUDITION_RUN_LEDGER),
        "reference_set_digest": ref_digest,
        "run_index": entry["runs"],
        "runs_against_this_reference_set": entry["runs"],
        "first_utc": entry["first_utc"],
        "prior_runs": prior,
        "prior_tiers": [row.get("tier") for row in prior],
        "prior_abandoned": len([r for r in prior if r.get("tier") is None]),
    }


def ledger_close_run(opened: dict | None, tier: str, detail: dict) -> None:
    """Record which tier THIS run's draw produced. Never blocks."""
    if not opened:
        return
    doc = _read_ledger()
    entry = doc["sets"].get(opened["reference_set_digest"])
    if not isinstance(entry, dict):
        return
    for row in entry.get("history") or []:
        if isinstance(row, dict) and row.get("n") == opened["run_index"]:
            row["tier"] = tier
            row["worst_delta_p1_db"] = (detail or {}).get("worst_delta_p1_db")
            row["worst_delta_p10_db"] = (detail or {}).get("worst_delta_p10_db")
            break
    _write_ledger(doc)


def ledger_banner_lines(opened: dict | None, tier: str | None = None) -> list[str]:
    """The prominent, always-printed run-count block."""
    if not opened:
        return []
    prior = opened["prior_runs"]
    lines = [
        "AUDITION RUN #%d against THIS reference set (digest %s...)"
        % (opened["run_index"], opened["reference_set_digest"][:16]),
    ]
    if not prior:
        lines.append(
            "This is the FIRST run against these recordings. No prior draws."
        )
    else:
        drawn = ", ".join(
            "#%s %s" % (row.get("n"), row.get("tier") or "abandoned")
            for row in prior
        )
        lines.append("Prior draws, oldest first: %s" % drawn)
        tiers = [row.get("tier") for row in prior if row.get("tier")]
        if tier:
            lines.append("This run: %s." % tier)
        if TIER_B in tiers or TIER_A in tiers or tier in (TIER_A, TIER_B):
            lines.append(
                "READ THIS BEFORE TRUSTING A GO-CAPABLE TIER: the impostor is a "
                "stochastic render, so re-running redraws it. %d prior draw(s) "
                "were made against these same recordings (%d abandoned before a "
                "tier was derived). A tier that appears on run #%d is weaker "
                "evidence than the same tier on run #1."
                % (len(prior), opened["prior_abandoned"], opened["run_index"])
            )
    lines.append("Ledger: %s" % opened["path"])
    return lines


def verify_manifest(src_dir: Path) -> list[str]:
    """R1: re-check a manifest against the BYTES on disk. Returns problems.

    The protocol names this the pre-scoring integrity check, so it verifies
    every claim a downstream consumer is entitled to rely on:
      1. every listed clip's sha256 still matches its bytes (a swapped clip),
      2. the manifest is sealed with THIS driver's seal version (Z1: a v1
         manifest is rejected by name, never compared against a v2 digest),
      3. the recorded seal still matches -- as of seal-v2 that covers the
         decision-bearing top-level fields (impostor_tier, gate4_valid,
         go_capable, parent_voices, engines, mode, seed) as well as the
         per-clip attributions, so a one-character tier edit is a seal break,
      4. the text gate's own fields (wer_gated / wer_checks) are PRESENT on
         every row -- a row that carries no text verdict at all cannot be read
         as carrying a passing one,
      5. the impostor tier re-derives from floors recomputed off the bytes,
      6. candidate coverage holds for every parent voice the protocol declares.
    """
    problems: list[str] = []
    manifest_path = src_dir / "manifest.json"
    if not manifest_path.is_file():
        return ["no manifest.json in %s" % src_dir]
    try:
        doc = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        return ["manifest.json is unreadable: %s" % exc]
    rows = doc.get("clips") if isinstance(doc, dict) else None
    if not isinstance(rows, list) or not rows:
        return ["manifest.json lists no clips"]

    for row in rows:
        name = str(row.get("file"))
        path = src_dir / name
        if not path.is_file():
            problems.append("%s: listed in the manifest but not on disk" % name)
            continue
        recorded = str(row.get("sha256") or "")
        actual = sha256_file(path)
        if not recorded:
            problems.append("%s: no sha256 recorded -- the row is not bound to "
                            "any bytes" % name)
        elif recorded != actual:
            problems.append(
                "%s: BYTES DO NOT MATCH the manifest (recorded %s..., actual "
                "%s...). This row attributes a role, a voice and a text verdict "
                "to a file it no longer describes."
                % (name, recorded[:12], actual[:12])
            )
    for path in sorted(src_dir.glob("*.wav")):
        if not any(str(r.get("file")) == path.name for r in rows):
            problems.append(
                "%s: on disk but NOT in the manifest -- the packager ingests "
                "what the manifest lists, so an unlisted wav is unattributed"
                % path.name
            )

    # Z1: the text gate's own fields must be PRESENT on every row. The gate
    # writes wer_gated and wer_checks on every clip it produces, capture-sourced
    # rows included, so an absent field is a row that was never gated -- and an
    # absent key must never be read as a passing verdict. Checked on EVERY row
    # rather than only on source == render: `source` is not a sealed field, so a
    # render-only check could be dodged by relabelling the row.
    for row in rows:
        name = str(row.get("file"))
        if "wer_gated" not in row:
            problems.append(
                "%s: no 'wer_gated' field -- the row carries no text verdict at "
                "all. An absent gate result is not a passing one; a clip that "
                "was never transcribed may not be seated in a panel." % name
            )
        checks = row.get("wer_checks")
        if "wer_checks" not in row:
            problems.append(
                "%s: no 'wer_checks' field -- the structural text detectors "
                "(short-repeat, unmatched-span) recorded nothing for this clip, "
                "so the WER number alone is not evidence the read is clean."
                % name
            )
        elif not isinstance(checks, dict):
            problems.append(
                "%s: 'wer_checks' is %s, not an object -- the detector results "
                "are unreadable." % (name, type(checks).__name__)
            )
        else:
            for key in ("repeat_ngram", "unmatched_span"):
                if key not in checks:
                    problems.append(
                        "%s: wer_checks has no %r result -- that detector's "
                        "verdict for this clip is missing, not passing."
                        % (name, key)
                    )

    # Z1: reject a manifest sealed by a DIFFERENT seal version by name. The two
    # versions hash different input sets, so comparing their digests would print
    # "an attribution field has been changed" for a manifest whose attributions
    # are fine -- and, worse, a v1 manifest's top-level fields were never sealed
    # at all, so a v1 seal that "matched" would certify nothing about them.
    recorded_version = str(doc.get("seal_version") or "")
    recorded_seal = str(doc.get("seal") or "")
    if recorded_version != SEAL_VERSION:
        problems.append(
            "SEAL VERSION MISMATCH: manifest is sealed %r but this driver "
            "computes %r. %s did not cover the decision-bearing top-level "
            "fields (%s), so its seal certifies nothing about impostor_tier, "
            "gate4_valid, go_capable or parent_voices -- all of which a verdict "
            "rests on. The seal hash was NOT compared. Re-render this set with "
            "the current driver; do NOT hand-repair the manifest."
            % (recorded_version or "<absent>", SEAL_VERSION,
               recorded_version or "an unversioned seal",
               ", ".join(SEAL_TOPLEVEL_FIELDS))
        )
    elif not recorded_seal:
        problems.append("no top-level seal: the attributions are unbound")
    else:
        actual_seal = compute_seal(rows, doc)
        if recorded_seal != actual_seal:
            problems.append(
                "SEAL BROKEN: manifest records %s..., the sealed content hashes "
                "to %s.... Something under the %s seal has changed since the run "
                "wrote it -- either a per-clip attribution (%s) or one of the "
                "decision-bearing top-level fields (%s)."
                % (recorded_seal[:16], actual_seal[:16], SEAL_VERSION,
                   "/".join(SEAL_FIELDS), ", ".join(SEAL_TOPLEVEL_FIELDS))
            )

    fresh: list[dict] = []
    for row in rows:
        path = src_dir / str(row.get("file"))
        if not path.is_file():
            continue
        try:
            metrics = clip_floor_metrics(path)
        except Exception as exc:  # noqa: BLE001 -- report, never guess
            problems.append("%s: cannot re-measure floors: %s" % (path.name, exc))
            continue
        fresh.append({**row, **metrics})
    if fresh:
        human = set(doc.get("impostor_tier_detail", {}).get(
            "human_impostor_references", []
        ) or [])
        tier, detail = derive_impostor_tier(fresh, human)
        # Tier A additionally rests on the recorded provenance of the impostor's
        # clone reference (a microphone capture), which no clip's bytes can
        # prove; the B-vs-C decision is entirely re-derived here.
        if str(doc.get("impostor_tier")) != tier:
            problems.append(
                "impostor_tier says %r but the floors on disk re-derive to %r "
                "(%s)" % (doc.get("impostor_tier"), tier, detail["reason"])
            )
        if tier == TIER_C and doc.get("gate4_valid"):
            problems.append(
                "manifest claims gate4_valid at Tier C -- Gate 4 is INVALID at "
                "Tier C by definition"
            )

    # H4: coverage, re-checked from the rows on disk. The declared set is the
    # UNION of what the manifest says and what this driver declares, so trimming
    # ``parent_voices`` by hand (which the seal does not cover) cannot buy a
    # pass; the trim itself becomes the finding.
    declared = doc.get("parent_voices")
    declared = [str(v) for v in declared] if isinstance(declared, list) else []
    missing_declaration = [v for v in VOICES if v not in declared]
    if missing_declaration:
        problems.append(
            "manifest declares parent_voices=%s but this driver declares %s -- "
            "the missing name(s) %s were dropped from the declaration, not from "
            "the protocol"
            % (declared, list(VOICES), ", ".join(missing_declaration))
        )
    union = list(dict.fromkeys(list(VOICES) + declared))
    problems.extend(candidate_coverage_problems(rows, union, PAGE_IDS))
    return problems


class Abort(Exception):
    """Contract violation. Never caught to continue -- always exits 2."""


@dataclass
class EngineSpec:
    key: str
    label: str
    venv_name: str
    script_name: str
    needs_ref_text: bool
    required_env: tuple[str, ...] = ()
    extra_args: tuple[str, ...] = ()
    note: str = ""

    def venv_python(self) -> Path | None:
        for rel in ("Scripts/python.exe", "bin/python"):
            exe = REPO / self.venv_name / rel
            if exe.is_file():
                return exe
        return None

    def venv_hint(self) -> str:
        return str(REPO / self.venv_name / "Scripts" / "python.exe")

    def script(self) -> Path:
        return REPO / "scripts" / self.script_name


# D6: exactly ONE venv name per engine, and it is the gitignored one
# (.gitignore ".coqui-venv-*/"). The old fallback probes (.chatterbox-venv,
# .neutts-venv) matched no ignore rule, so a venv created under a fallback name
# was one `git add -A` away from committing multi-GB weights. A missing venv is
# now a loud failure naming the exact expected path -- never a second guess.
ENGINES: dict[str, EngineSpec] = {
    "chatterbox": EngineSpec(
        key="chatterbox",
        label="chatterbox_nano",
        venv_name=".coqui-venv-chatterbox",
        script_name="spike2_render_chatterbox.py",
        needs_ref_text=False,
    ),
    "neutts": EngineSpec(
        key="neutts",
        label="neutts_air",
        venv_name=".coqui-venv-neutts",
        script_name="spike2_render_neutts.py",
        needs_ref_text=True,
        required_env=("HF_TOKEN",),
        # NeuTTS has a 2048-token context; its own CLI documents a 3-15 s
        # reference.  13 s is applied identically to every voice and every
        # page, so it is a control, not a per-cell fallback.
        extra_args=("--trim-ref-sec", "13"),
        note="reference trimmed to 13 s (engine context limit, applied uniformly)",
    ),
}


# ---------------------------------------------------------------------------
# Small audio helpers (stdlib wave + numpy; no soundfile dependency)
# ---------------------------------------------------------------------------
def read_wav_i16(path: Path) -> tuple[np.ndarray, int]:
    with wave.open(str(path), "rb") as fh:
        if fh.getnchannels() != 1 or fh.getsampwidth() != 2:
            raise Abort(
                "expected mono 16-bit PCM, got channels=%d width=%d: %s"
                % (fh.getnchannels(), fh.getsampwidth(), path)
            )
        sr = fh.getframerate()
        raw = fh.readframes(fh.getnframes())
    return np.frombuffer(raw, dtype="<i2").astype(np.float32) / 32768.0, sr


def write_wav_i16(path: Path, samples: np.ndarray, sr: int) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    clipped = np.clip(samples, -1.0, 1.0)
    data = (clipped * 32767.0).astype("<i2")
    with wave.open(str(path), "wb") as fh:
        fh.setnchannels(1)
        fh.setsampwidth(2)
        fh.setframerate(sr)
        fh.writeframes(data.tobytes())


def dbfs(value: float) -> float:
    return -120.0 if value <= 1e-12 else 20.0 * math.log10(value)


def frame_rms(samples: np.ndarray, sr: int, frame_ms: int = 20) -> np.ndarray:
    n = max(1, int(sr * frame_ms / 1000))
    usable = (len(samples) // n) * n
    if usable == 0:
        return np.zeros(1, dtype=np.float64)
    blocks = samples[:usable].reshape(-1, n)
    return np.sqrt((blocks.astype(np.float64) ** 2).mean(axis=1))


def trim_silence(samples: np.ndarray, sr: int) -> tuple[np.ndarray, float]:
    """Trim leading/trailing silence, keeping 150 ms of air on each side."""
    rms = frame_rms(samples, sr)
    floor = float(np.percentile(rms, 10))
    thr = max(floor * 4.0, 10.0 ** (NEAR_SILENT_DBFS / 20.0))
    voiced = np.flatnonzero(rms > thr)
    if voiced.size == 0:
        return samples, 0.0
    frame = max(1, int(sr * 0.020))
    pad = int(sr * 0.150)
    start = max(0, int(voiced[0]) * frame - pad)
    stop = min(len(samples), (int(voiced[-1]) + 1) * frame + pad)
    return samples[start:stop], (len(samples) - (stop - start)) / float(sr)


def audio_seconds(path: Path) -> float:
    with wave.open(str(path), "rb") as fh:
        return fh.getnframes() / float(fh.getframerate())


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def clip_floor_metrics(path: Path) -> dict:
    """Duration plus the p1 / p10 frame-RMS floors of a finished clip.

    p1 lands in the actual inter-phrase silence (the CHANNEL); p10 is dominated
    by how much of the clip is pauses (the SPEAKING DENSITY). Both are recorded
    because the impostor tier is derived from how far the impostor's channel
    sits from the candidates' -- see IMPOSTOR_FLOOR_TOL_DB.
    """
    samples, sr = read_wav_i16(path)
    rms = frame_rms(samples, sr)
    return {
        "duration_sec": round(len(samples) / float(sr), 3),
        "noise_floor_p1_dbfs": round(dbfs(float(np.percentile(rms, 1.0))), 1),
        "noise_floor_p10_dbfs": round(dbfs(float(np.percentile(rms, 10.0))), 1),
    }


def room_tone_bed(path: Path, seconds: float) -> tuple[np.ndarray, dict]:
    """A STATIONARY room-tone bed of ``seconds``, measured from ``path``.

    H1 / Tier B. Two things are measured off the ACCEPTED parent reference and
    nothing else is invented:
      * the SPECTRUM -- the average magnitude spectrum of the take's quietest
        frames, i.e. the timbre of the room and the microphone; and
      * the LEVEL -- the take's ROOM_TONE_LEVEL_PCT frame-RMS percentile, the
        same p1 estimator the impostor-tier check thresholds.
    The bed is that spectrum given random phase (deterministic seed) and scaled
    to that level, which makes it stationary: a stationary bed moves a mixed
    file's floor dB for dB, and a looped snippet does not (see the constants
    block for the measurement that settled this).
    """
    samples, sr = read_wav_i16(path)
    rms = frame_rms(samples, sr)
    frame = max(1, int(sr * 0.020))
    if rms.size < 2:
        raise Abort("room-tone source %s is too short to measure" % path.name)
    level = float(np.percentile(rms, ROOM_TONE_LEVEL_PCT))
    if dbfs(level) <= ROOM_TONE_MIN_LEVEL_DBFS:
        raise Abort(
            "%s has a between-phrase floor of %.1f dBFS -- that is digital "
            "silence, not room tone. There is nothing to measure and nothing to "
            "mix, so the impostor cannot be channel-matched from this reference "
            "and Tier B is UNAVAILABLE. (A driver-rendered Kokoro reference has "
            "no microphone and no room; only a real capture can supply a bed.)"
            % (path.name, dbfs(level))
        )
    thr = float(np.percentile(rms, ROOM_TONE_FRAME_PCT))
    idx = np.flatnonzero(rms <= thr)
    quiet = (
        np.concatenate([samples[i * frame:(i + 1) * frame] for i in idx])
        if idx.size
        else np.zeros(0, dtype=np.float32)
    ).astype(np.float32)
    quiet = quiet - float(quiet.mean()) if quiet.size else quiet

    nfft = ROOM_TONE_NFFT
    hop = nfft // 2
    win = np.hanning(nfft).astype(np.float64)
    segs = [
        quiet[i:i + nfft].astype(np.float64) * win
        for i in range(0, max(0, quiet.size - nfft + 1), hop)
    ]
    shaped = bool(segs)
    if shaped:
        power = np.mean(
            [np.abs(np.fft.rfft(s)) ** 2 for s in segs], axis=0
        )
        mag = np.sqrt(power)
    else:
        # Not enough quiet material to estimate a spectrum. Fall back to a FLAT
        # spectrum and SAY SO -- a white bed still channel-matches on level, and
        # the fallback is recorded in the manifest rather than hidden.
        mag = np.ones(nfft // 2 + 1, dtype=np.float64)

    need = max(frame, int(round(seconds * sr)))
    rng = np.random.default_rng(ROOM_TONE_SEED)
    out = np.zeros(need + nfft, dtype=np.float64)
    for start in range(0, need, hop):
        phase = rng.uniform(-np.pi, np.pi, size=mag.size)
        spec = mag * np.exp(1j * phase)
        block = np.fft.irfft(spec, n=nfft) * win
        out[start:start + nfft] += block
    bed = out[:need]
    bed_rms = float(np.sqrt((bed ** 2).mean())) or 1.0
    bed = bed * (level / bed_rms)
    bed = bed.astype(np.float32)
    detail = {
        "source": path.name,
        "spectrum_shaped": shaped,
        "quiet_frames": int(idx.size),
        "quiet_sec": round(quiet.size / float(sr), 3),
        "spectrum_windows": len(segs),
        "bed_rms_dbfs": round(dbfs(level), 1),
        "source_p1_dbfs": round(dbfs(float(np.percentile(rms, 1.0))), 1),
        "source_p10_dbfs": round(dbfs(float(np.percentile(rms, 10.0))), 1),
        "frame_pct": ROOM_TONE_FRAME_PCT,
        "level_pct": ROOM_TONE_LEVEL_PCT,
        "seed": ROOM_TONE_SEED,
    }
    return bed, detail


def mix_room_tone_reference(
    clean_ref: Path, bed_source: Path, gain_db: float, out_path: Path
) -> dict:
    """Write ``clean_ref`` + the parent's room tone at ``gain_db``, as a wav.

    The transcript is copied beside it so the mixed reference still satisfies
    the synthetic-reference contract (content control): the impostor speaks the
    SAME words as the candidate references; only the speaker changes.
    """
    clean, sr = read_wav_i16(clean_ref)
    seconds = clean.size / float(sr)
    bed, detail = room_tone_bed(bed_source, seconds)
    scaled = bed * (10.0 ** (gain_db / 20.0))
    mixed = clean.astype(np.float32) + scaled[: clean.size]
    peak = float(np.abs(mixed).max()) if mixed.size else 0.0
    ceiling = 10.0 ** (TIER_B_REF_PEAK_CEILING_DBFS / 20.0)
    trimmed_db = 0.0
    if peak > ceiling:
        # Scale the WHOLE mix, so speech and room tone keep their ratio.
        factor = ceiling / peak
        mixed = mixed * factor
        trimmed_db = round(dbfs(factor), 2)
    write_wav_i16(out_path, mixed, sr)
    txt_src = clean_ref.with_suffix(".txt")
    if txt_src.is_file():
        out_path.with_suffix(".txt").write_text(
            txt_src.read_text(encoding="utf-8"), encoding="utf-8"
        )
    mixed_metrics = clip_floor_metrics(out_path)
    detail.update(
        {
            "clean_reference": clean_ref.name,
            "mixed_reference": out_path.name,
            "bed_gain_db": round(gain_db, 2),
            "peak_trim_db": trimmed_db,
            "mixed_p1_dbfs": mixed_metrics["noise_floor_p1_dbfs"],
            "mixed_p10_dbfs": mixed_metrics["noise_floor_p10_dbfs"],
        }
    )
    return detail


def kokoro_voice_gender(voice: str) -> str | None:
    lowered = (voice or "").lower()
    if lowered.startswith(KOKORO_FEMALE_PREFIXES):
        return "female"
    if lowered.startswith(KOKORO_MALE_PREFIXES):
        return "male"
    return None


# ---------------------------------------------------------------------------
# ffmpeg / ffprobe
# ---------------------------------------------------------------------------
def ffmpeg_path() -> str | None:
    return shutil.which("ffmpeg")


def ffprobe_path() -> str | None:
    return shutil.which("ffprobe")


def run_ffmpeg(args: list[str], what: str) -> None:
    exe = ffmpeg_path()
    if exe is None:
        raise Abort("ffmpeg is required for %s and is not on PATH" % what)
    proc = subprocess.run(
        [exe, "-hide_banner", "-nostdin", "-loglevel", "error", *args],
        capture_output=True,
        text=True,
    )
    if proc.returncode != 0:
        raise Abort(
            "ffmpeg failed (%s): %s" % (what, (proc.stderr or "").strip()[:400])
        )


def decode_to_pcm16(src: Path, dst: Path, sr: int, af: str | None = None) -> None:
    """Decode to 24 kHz mono 16-bit PCM with ALL source metadata stripped (D4)."""
    dst.parent.mkdir(parents=True, exist_ok=True)
    args = ["-y", "-i", str(src), *FFMPEG_STRIP_METADATA]
    if af:
        args += ["-af", af]
    args += ["-ar", str(sr), "-ac", "1", "-c:a", "pcm_s16le", str(dst)]
    run_ffmpeg(args, "decode %s" % src.name)


def clip_tags(path: Path) -> dict[str, str]:
    """Every container + stream tag ffprobe can see, lower-cased keys."""
    exe = ffprobe_path()
    if exe is None:
        raise Abort(
            "ffprobe is required to prove the blinding is intact (D4) and is not "
            "on PATH. A skipped assert is a gate that has never fired."
        )
    proc = subprocess.run(
        [
            exe, "-hide_banner", "-v", "error",
            "-show_entries", "format_tags:stream_tags",
            "-of", "json", str(path),
        ],
        capture_output=True,
        text=True,
    )
    if proc.returncode != 0:
        raise Abort(
            "ffprobe failed on %s: %s" % (path, (proc.stderr or "").strip()[:300])
        )
    try:
        data = json.loads(proc.stdout or "{}")
    except ValueError as exc:
        raise Abort(
            "ffprobe emitted unparseable JSON for %s: %s" % (path, exc)
        ) from exc
    tags: dict[str, str] = {}
    for key, val in ((data.get("format") or {}).get("tags") or {}).items():
        tags[str(key).lower()] = str(val)
    for stream in data.get("streams") or []:
        for key, val in (stream.get("tags") or {}).items():
            tags[str(key).lower()] = str(val)
    return tags


def assert_tag_clean(path: Path) -> dict[str, str]:
    """D4: refuse any clip carrying a tag outside the allowlist."""
    tags = clip_tags(path)
    leaked = sorted(k for k in tags if k not in ALLOWED_TAG_KEYS)
    if leaked:
        raise Abort(
            "BLINDING LEAK: %s carries identifying metadata %s. Container tags "
            "survive an ffmpeg decode unless -map_metadata -1 is passed, and a "
            "tagged clip in a blind panel is a tell that voids the session."
            % (path.name, ", ".join("%s=%r" % (k, tags[k]) for k in leaked))
        )
    return tags


def assert_tags_uniform(paths: list[Path]) -> dict[str, str]:
    """D4: every clip in the roster must carry the IDENTICAL tag set.

    Cleanliness alone is not enough: if one clip carried ``encoder=X`` and the
    rest carried nothing, the odd one out is still a tell.
    """
    seen: dict[tuple[tuple[str, str], ...], list[str]] = {}
    for path in paths:
        key = tuple(sorted(assert_tag_clean(path).items()))
        seen.setdefault(key, []).append(path.name)
    if len(seen) > 1:
        detail = "; ".join(
            "%s -> %s" % (dict(k) or "no tags", ", ".join(sorted(v)))
            for k, v in seen.items()
        )
        raise Abort(
            "BLINDING LEAK: clips do not carry a uniform tag set (%s). A tag "
            "set that differs between clips identifies them." % detail
        )
    return dict(next(iter(seen))) if seen else {}


def assert_production_shape(path: Path) -> None:
    """Protocol section 2: every clip is 24 kHz mono 16-bit PCM WAV."""
    with wave.open(str(path), "rb") as fh:
        shape = (fh.getnchannels(), fh.getsampwidth(), fh.getframerate())
    if shape != (1, 2, OUT_SR):
        raise Abort(
            "clip violates the production wire contract "
            "(channels,width,rate)=%s expected (1,2,%d): %s" % (shape, OUT_SR, path)
        )


# ---------------------------------------------------------------------------
# D1 -- stale-output clearing
# ---------------------------------------------------------------------------
# Never clear a directory the operator may have put something in. RAW_DIR holds
# the parent recordings; SYNTH_DIR holds the shipped references; PAGES_DIR
# holds the frozen control text; REPORTS_DIR holds prior run evidence.
PROTECTED_DIRS = (RAW_DIR, SYNTH_DIR, PAGES_DIR, REPORTS_DIR, STORY, SPIKE, REPO)


def clear_outputs(directory: Path, patterns: tuple[str, ...], strict: bool) -> list[str]:
    """Remove driver-produced files from ``directory``.

    ``strict`` (used for the handoff dir) additionally REFUSES to continue if
    the directory holds anything the driver did not produce -- an unknown file
    in the handoff dir is exactly the D1 contamination this closes.
    """
    resolved = directory.resolve()
    for guard in PROTECTED_DIRS:
        if resolved == guard.resolve():
            raise Abort(
                "refusing to clear %s -- it is an INPUT directory, not driver "
                "output" % resolved
            )
    if not resolved.is_relative_to(SPIKE.resolve()):
        raise Abort(
            "refusing to clear %s -- outside the driver's own tree %s"
            % (resolved, SPIKE)
        )
    if not resolved.is_dir():
        return []
    # R7: SCAN first, ABORT second, DELETE last. The previous order deleted every
    # matching file and only then raised on the foreign one, so the abort that is
    # supposed to leave the operator's tree untouched had already destroyed the
    # previous run's clips -- and the operator, who now has neither the old set
    # nor a new one, is most likely to reach for the shortcut of moving the
    # foreign file and re-running blind.
    doomed: list[Path] = []
    keep: list[Path] = []
    for entry in sorted(resolved.iterdir()):
        if entry.is_file() and any(entry.match(pat) for pat in patterns):
            doomed.append(entry)
        else:
            keep.append(entry)
    if strict and keep:
        raise Abort(
            "handoff dir %s holds %d entry/entries the driver did not produce: "
            "%s. The blind packager ingests EVERY .wav it finds, so an unknown "
            "file here would land in the panel. NOTHING was deleted; move them "
            "aside and re-run."
            % (resolved, len(keep), ", ".join(p.name for p in keep))
        )
    removed: list[str] = []
    for entry in doomed:
        entry.unlink()
        removed.append(entry.name)
    return removed


def cross_check_handoff(src_dir: Path, manifest_path: Path) -> int:
    """D1: the on-disk wav set must equal the manifest clip list, both ways.

    Re-reads the manifest from disk so this is a real producer -> consumer
    round trip, not an in-memory tautology.
    """
    try:
        doc = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise Abort(
            "cannot re-read the manifest just written (%s): %s" % (manifest_path, exc)
        ) from exc
    listed = {str(c["file"]) for c in doc.get("clips", [])}
    on_disk = {
        p.name for p in src_dir.iterdir() if p.is_file() and p.suffix.lower() == ".wav"
    }
    extra = sorted(on_disk - listed)
    missing = sorted(listed - on_disk)
    if extra or missing:
        raise Abort(
            "handoff set does not match the manifest -- refusing to package a "
            "panel of unknown composition.\n"
            "  on disk but not in manifest (STALE / FOREIGN): %s\n"
            "  in manifest but not on disk (LOST): %s"
            % (", ".join(extra) or "none", ", ".join(missing) or "none")
        )
    return len(listed)


# ---------------------------------------------------------------------------
# D5 -- self-test stand-in containment
# ---------------------------------------------------------------------------
def _read_standin_hashes() -> tuple[dict[str, str], str]:
    """(hashes, problem). ``problem`` is "" only when the file read cleanly."""
    if not STANDIN_HASHES.is_file():
        return {}, "absent"
    try:
        doc = json.loads(STANDIN_HASHES.read_text(encoding="utf-8"))
    except OSError as exc:
        return {}, "unreadable (%s)" % exc
    except ValueError as exc:
        return {}, "not valid JSON (%s)" % exc
    hashes = doc.get("sha256") if isinstance(doc, dict) else None
    if not isinstance(hashes, dict):
        return {}, "malformed: no 'sha256' object"
    if not hashes:
        return {}, "malformed: the 'sha256' object is empty"
    return {str(k): str(v) for k, v in hashes.items()}, ""


def selftest_standin_artifacts() -> dict[str, Path]:
    """Every self-test HUMAN stand-in artifact still on disk, by filename.

    The UNION of three sources, deliberately over-inclusive: the self-test
    manifest's own ``selftest_standin`` rows, every ``human_*`` clip in the
    self-test src dir, and every raw render behind them. Hashing a file that is
    not a stand-in costs nothing (the digest simply never matches a recording);
    MISSING one is the whole failure. In particular the manifest is not trusted
    as the sole index -- editing it must not be able to shrink the guard.
    """
    out: dict[str, Path] = {}
    selftest_root = SPIKE / "selftest"
    src = selftest_root / "src"
    manifest = src / "manifest.json"
    if manifest.is_file():
        try:
            doc = json.loads(manifest.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            doc = {}
        clips = doc.get("clips") if isinstance(doc, dict) else None
        for row in clips or []:
            if not isinstance(row, dict) or not row.get(STANDIN_MANIFEST_KEY):
                continue
            name = str(row.get("file") or "")
            path = src / name
            if name and path.is_file():
                out[name] = path
    if src.is_dir():
        for path in sorted(src.glob("human_*.wav")):
            out[path.name] = path
    renders = selftest_root / "renders"
    if renders.is_dir():
        for path in sorted(renders.glob("human_*.raw.wav")):
            out[path.name] = path
    return out


def regenerate_standin_hashes() -> dict[str, str]:
    """Rebuild STANDIN-HASHES.json from the stand-in bytes still on disk."""
    artifacts = selftest_standin_artifacts()
    if not artifacts:
        return {}
    digests = {name: sha256_file(path) for name, path in sorted(artifacts.items())}
    STANDIN_HASHES.parent.mkdir(parents=True, exist_ok=True)
    STANDIN_HASHES.write_text(
        json.dumps(
            {
                "note": "sha256 of every self-test HUMAN stand-in artifact; "
                        "a real run refuses any recording matching one",
                "regenerated_from": "the self-test tree on disk (see "
                                    "regenerate_standin_hashes)",
                "sha256": digests,
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    return digests


def load_standin_hashes(self_test: bool) -> tuple[dict[str, str], str]:
    """Z4: a missing or unreadable stand-in guard file is an ABORT, not a pass.

    The old shape returned {} for absent, unreadable AND malformed, and the
    caller could not tell which -- so with the file deleted, a real audition ran
    to completion without one line of output mentioning that the guard against
    self-test material had stopped running. A guard whose evidence file can go
    missing in silence is a guard nobody can tell has stopped.

    Regenerate-or-fail, and SAY WHICH. In AUDITION mode a broken guard file
    always stops the run, before anything is rendered:
      * read cleanly -> loaded, with the count, on an always-printed line.
      * broken, self-test artifacts still on disk -> REGENERATED from those
        bytes and written back, then ABORT naming exactly what was rebuilt and
        what a rebuild cannot prove (a stand-in deleted after being copied into
        raw-recordings/ leaves no trace to rebuild from).
      * broken, nothing to regenerate from -> ABORT. The record of what the
        stand-ins were is gone; nothing can prove a file in raw-recordings/ is
        not a copy of one.
      * SELF-TEST mode -> continues either way, and says which. --self-test IS
        the generator: it writes the file when it finishes, its output is
        stamped, a real run refuses to start on it, and it can never reach a
        panel. Aborting here would make the file impossible to create on a
        fresh clone.
    """
    hashes, problem = _read_standin_hashes()
    if not problem:
        return hashes, "loaded %d fingerprint(s) from %s" % (
            len(hashes), STANDIN_HASHES
        )
    regenerated = regenerate_standin_hashes()
    if self_test:
        # --self-test IS the generator: it writes this file when it finishes,
        # its output is stamped SELF-TEST-NOT-AN-AUDITION, a real run refuses to
        # start on it and it can never reach a panel. Aborting here would make
        # the file impossible to create on a fresh clone. Said loudly either way.
        if regenerated:
            return regenerated, (
                "%s was %s -- REGENERATED %d fingerprint(s) from the self-test "
                "artifacts on disk. (self-test mode: continuing; a real "
                "audition STOPS on this condition)"
                % (STANDIN_HASHES.name, problem, len(regenerated))
            )
        return {}, (
            "%s is %s and there is nothing on disk to regenerate it from. "
            "ALLOWED ONLY BECAUSE THIS IS --self-test, which is the generator: "
            "this run will write it when it finishes. A real audition STOPS "
            "here." % (STANDIN_HASHES, problem)
        )
    # AUDITION mode. Both branches stop the run. The guard used to fail OPEN and
    # SILENTLY here: with the file deleted, a real audition ran to completion
    # without one line of output mentioning that the stand-in check had stopped
    # running. Regenerating and continuing would be almost as bad -- the
    # reconstructed file has been checked against nothing but the tree that is
    # in front of it right now, and the operator never sees that it happened.
    if regenerated:
        raise Abort(
            "the self-test stand-in guard file was %s, so this run REGENERATED "
            "it: %d fingerprint(s) rebuilt from the self-test artifacts still "
            "on disk and written to %s.\n"
            "  The run STOPS anyway, and deliberately. That file is the record "
            "of what the synthetic stand-ins were; a rebuilt copy has been "
            "checked against nothing except the tree in front of it, so it "
            "proves only that nothing in %s matches the stand-ins THAT ARE "
            "STILL THERE. If any were deleted after being copied into the "
            "recordings dir, the rebuild cannot see them.\n"
            "  Look at the regenerated file, satisfy yourself that the "
            "self-test tree is intact, then re-run. This run rendered nothing."
            % (problem, len(regenerated), STANDIN_HASHES, RAW_DIR)
        )
    raise Abort(
        "the self-test stand-in guard cannot run: %s is %s, and the self-test "
        "tree holds no stand-in artifacts to regenerate it from.\n"
        "  That file is the ONLY record of what the synthetic stand-ins were. "
        "Without it, nothing can prove a file in %s is not a byte-copy of one, "
        "and the guard would have failed OPEN and SILENTLY -- which is how a "
        "panel built entirely from self-test material can be made to look like "
        "a real audition.\n"
        "  Fix, either one:\n"
        "    * run 'python scripts/storytime_spike2.py --self-test' once to "
        "regenerate it, then re-run this audition; or\n"
        "    * if you deliberately have no self-test tree, restore %s from "
        "version control." % (STANDIN_HASHES, problem, RAW_DIR, STANDIN_HASHES)
    )


def guard_no_standins(root: Path, src_dir: Path) -> None:
    """Refuse to start a real run if a self-test artifact is in the tree."""
    marker = root / SELFTEST_MARKER
    if marker.is_file():
        raise Abort(
            "%s is present in the AUDITION tree. That file is written only by "
            "--self-test, whose clips are Kokoro stand-ins, not people. Delete "
            "the tree deliberately before running a real audition." % marker
        )
    manifest = src_dir / "manifest.json"
    if manifest.is_file():
        try:
            doc = json.loads(manifest.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            doc = {}
        clips = doc.get("clips") if isinstance(doc, dict) else None
        standins = [
            str(c.get("file"))
            for c in (clips or [])
            if isinstance(c, dict) and c.get(STANDIN_MANIFEST_KEY)
        ]
        if doc.get("mode") == "self-test" or standins:
            raise Abort(
                "the audition handoff dir holds a SELF-TEST manifest (mode=%r, "
                "stand-in clips: %s). Self-test clips are synthetic stand-ins "
                "for people and may never reach a real panel."
                % (doc.get("mode"), ", ".join(standins) or "none")
            )


def forbidden_reference_digests(known_standins: dict[str, str]) -> dict[str, str]:
    """R2(a): sha256 -> label for every byte sequence a 'recording' may NOT be.

    Two families, and the second one was the hole. The old guard hashed ONLY the
    self-test stand-in artifacts (a file that exists only after somebody has run
    --self-test, and is absent on a fresh clone), so filling raw-recordings/ with
    byte-copies of the SHIPPED synthetic references -- af_heart over every mom_*,
    am_michael over every dad_* -- sailed through: "every file OK ... renderable
    now: 14/14 ... no blockers", exit 0. That run would have measured "can
    Chatterbox clone Kokoro af_heart" against Kokoro af_heart human anchors and
    reported a clean FALSE NO-GO.
    """
    forbidden: dict[str, str] = {}
    if not SYNTH_DIR.is_dir():
        raise Abort(
            "cannot authenticate the reference recordings: %s does not exist. "
            "Every shipped synthetic reference has to be hashed to prove no "
            "'recording' is a copy of one, and a guard with nothing to compare "
            "against is a guard that has never fired." % SYNTH_DIR
        )
    shipped = sorted(p for p in SYNTH_DIR.rglob("*") if p.is_file())
    if not shipped:
        raise Abort(
            "cannot authenticate the reference recordings: %s holds no files. "
            "See forbidden_reference_digests()." % SYNTH_DIR
        )
    for path in shipped:
        forbidden.setdefault(
            sha256_file(path), "shipped synthetic reference %s" % path.name
        )
    for name, value in (known_standins or {}).items():
        forbidden.setdefault(str(value), "self-test stand-in %s" % name)
    return forbidden


def scan_raw_for_synthetic(forbidden: dict[str, str]) -> None:
    """R2(a): sweep the WHOLE recordings dir before anything reads one file.

    The per-file guard below aborts on the first offender; this reports every
    one of them in a single message, because the failure mode it exists for is
    a bulk fill (ten copies of two shipped references), and telling the operator
    about one file at a time turns one abort into ten runs.
    """
    if not RAW_DIR.is_dir():
        return
    hits: list[str] = []
    for path in sorted(RAW_DIR.rglob("*")):
        if not path.is_file() or path.suffix.lower() not in AUDIO_EXTS:
            continue
        label = forbidden.get(sha256_file(path))
        if label is not None:
            hits.append("%s == %s" % (path.name, label))
    if hits:
        raise Abort(
            "%d file(s) in %s are byte-identical to a synthetic artifact:\n    %s\n"
            "  A synthetic render cannot serve as a HUMAN ceiling anchor or as a "
            "parent clone reference. An audition built on these measures a TTS "
            "engine cloning ANOTHER TTS ENGINE and reports the verdict as if it "
            "were about a parent -- a clean, confident, entirely false NO-GO. "
            "Record real audio per "
            "documentation/operator/voice-recording-session.md."
            % (len(hits), RAW_DIR, "\n    ".join(hits))
        )


def assert_captures_are_recordings(refs) -> None:
    """Z3: refuse a run whose 'microphone captures' are physically impossible.

    The third authentication check on raw-recordings/, independent of the two
    that already run:
      1. byte identity against every shipped synthetic artifact and every
         self-test stand-in (scan_raw_for_synthetic / guard_raw_is_human_capture),
      2. decoded-audio identity across the three takes (assert_takes_distinct),
      3. THIS one -- physical plausibility. A re-encode defeats (1) and three
         different re-encodes defeat (2); neither can manufacture room tone.

    Reported in one abort for the whole set, for the same reason
    scan_raw_for_synthetic does: the failure mode is a BULK fill (an operator
    "just testing the pipeline end to end with generated audio"), and telling
    them about one file per run turns one abort into ten.
    """
    hits = [r for r in refs if r.capture and r.implausible_floor]
    if not hits:
        return
    lines = [
        "%s (%s / %s [%s]): %s"
        % (r.source.name, r.voice, r.take, r.kind, r.implausible_floor)
        for r in sorted(hits, key=lambda r: r.source.name)
    ]
    raise Abort(
        "%d file(s) in %s were presented as microphone captures but could not "
        "have been recorded through one:\n    %s\n"
        "  Byte identity does not catch this -- re-encoding a synthetic render "
        "changes every byte while changing nothing about the physics. An "
        "audition built on these measures one TTS engine cloning another and "
        "reports the verdict as if it were about a parent: a clean, confident, "
        "entirely false answer about this family. Record real audio per "
        "documentation/operator/voice-recording-session.md."
        % (len(hits), RAW_DIR, "\n    ".join(lines))
    )


def guard_raw_is_human_capture(path: Path, forbidden: dict[str, str]) -> None:
    """Refuse a 'recording' that is byte-identical to any synthetic artifact."""
    label = forbidden.get(sha256_file(path))
    if label is not None:
        raise Abort(
            "%s is byte-identical to the %s. A synthetic render cannot serve as "
            "a HUMAN ceiling anchor or as a parent clone reference: an audition "
            "built on it measures a TTS engine cloning another TTS engine and "
            "reports the verdict as if it were about a parent." % (path, label)
        )


# ---------------------------------------------------------------------------
# Reference discovery + QC
# ---------------------------------------------------------------------------
@dataclass
class Reference:
    voice: str
    take: str
    source: Path
    wav: Path | None = None
    transcript: Path | None = None
    duration_s: float = 0.0
    peak_dbfs: float = 0.0
    noise_dbfs: float = 0.0
    rms_dbfs: float = 0.0
    trimmed_s: float = 0.0
    clipped: bool = False
    hard_fail: list[str] = field(default_factory=list)
    pregate_fail: list[str] = field(default_factory=list)
    # Z3: set when the capture floor-floor fired -- the file cannot have been
    # recorded through a microphone. Aborts the run, it does not merely fail QC.
    implausible_floor: str = ""
    pregate_advisory: list[str] = field(default_factory=list)
    # True for a file discovered in raw-recordings/ (a microphone capture).
    # False for a reference this driver rendered through production Kokoro.
    capture: bool = True
    noise_p10_dbfs: float = 0.0
    # R4: what this recording IS, which is the only thing that changes the
    # duration window it is held to. "take" = a 15-30 s clone reference;
    # "ceiling_anchor" = a parent reading a whole frozen page.
    kind: str = "take"
    hard_min_sec: float = HARD_MIN_SEC
    hard_max_sec: float = HARD_MAX_SEC
    pregate_min_sec: float = PREGATE_MIN_SEC
    pregate_max_sec: float = PREGATE_MAX_SEC
    # R2(b): sha256 of the SOURCE file, and of the decoded+trimmed staged wav.
    # Two byte-copies share both; a lossless re-encode of one recording shares
    # the second. Three takes must differ on BOTH or the take-swap discriminator
    # in protocol 9E is measuring nothing.
    digest: str = ""
    pcm_digest: str = ""
    transcript_text: str = ""

    @property
    def ok(self) -> bool:
        return bool(self.wav) and not self.hard_fail and not self.pregate_fail


def discover_references(
    self_test: bool, forbidden: dict[str, str]
) -> tuple[list[Reference], list[str]]:
    problems: list[str] = []
    found: list[Reference] = []
    if self_test:
        for voice in VOICES:
            path = SELFTEST_REFS[voice]
            if not path.is_file():
                problems.append("missing self-test reference %s" % path)
                continue
            found.append(
                Reference(voice=voice, take="syn", source=path, capture=False)
            )
        return found, problems

    if not RAW_DIR.is_dir():
        problems.append("reference directory does not exist: %s" % RAW_DIR)
        return found, problems
    for voice in VOICES:
        for take in TAKE_IDS:
            stem = "%s_%s" % (voice, take)
            assert stem in CANONICAL_TAKE_STEMS
            hits = [
                RAW_DIR / (stem + ext)
                for ext in AUDIO_EXTS
                if (RAW_DIR / (stem + ext)).is_file()
            ]
            if len(hits) > 1:
                problems.append(
                    "ambiguous take %s: %s -- keep exactly one extension"
                    % (stem, ", ".join(h.name for h in hits))
                )
                continue
            if hits:
                guard_raw_is_human_capture(hits[0], forbidden)
                found.append(Reference(voice=voice, take=take, source=hits[0]))
    return found, problems


def discover_ceiling_anchors(forbidden: dict[str, str]) -> dict[tuple[str, str], Reference]:
    """R4: the four HUMAN page reads, as first-class QC'd references.

    They were previously handed straight to the render loop with no QC of any
    kind. They are microphone captures like the takes, held to the same level
    gates on the ANCHOR_* duration window.
    """
    out: dict[tuple[str, str], Reference] = {}
    if not RAW_DIR.is_dir():
        return out
    for voice in VOICES:
        for pid in PAGE_IDS:
            stem = HUMAN_ANCHOR_STEMS[(voice, pid)]
            hits = [
                RAW_DIR / (stem + ext)
                for ext in AUDIO_EXTS
                if (RAW_DIR / (stem + ext)).is_file()
            ]
            if not hits:
                continue
            guard_raw_is_human_capture(hits[0], forbidden)
            out[(voice, pid)] = Reference(
                voice=voice,
                take="page%s" % pid[1],
                source=hits[0],
                kind="ceiling_anchor",
                hard_min_sec=ANCHOR_HARD_MIN_SEC,
                hard_max_sec=ANCHOR_HARD_MAX_SEC,
                pregate_min_sec=ANCHOR_PREGATE_MIN_SEC,
                pregate_max_sec=ANCHOR_PREGATE_MAX_SEC,
            )
    return out


def discover_human_impostors(
    forbidden: dict[str, str],
) -> dict[str, list[Reference]]:
    """Tier-A impostor clone references: a REAL non-family human, per gender.

    Canonical stems are take-numbered exactly like the parents' own takes
    (``impostor_female_take1..3`` / ``impostor_male_take1..3``) so the impostor
    is captured in the SAME session shape -- same device, same room, ideally
    the same day -- as the voices it controls for. A bare
    ``impostor_female.wav`` is accepted as a single-take alias. EVERY
    discovered take is returned; the caller QCs them all alongside the parents'
    takes and uses the first that passes, so one bad impostor take downgrades
    nothing silently.
    """
    out: dict[str, list[Reference]] = {}
    if not RAW_DIR.is_dir():
        return out
    for voice_id, stem in sorted(IMPOSTOR_HUMAN_STEMS.items()):
        found: list[Reference] = []
        wanted = [(take, "%s_%s" % (stem, take)) for take in IMPOSTOR_TAKE_IDS]
        wanted.append(("human", stem))
        for take, full_stem in wanted:
            hits = [
                RAW_DIR / (full_stem + ext)
                for ext in AUDIO_EXTS
                if (RAW_DIR / (full_stem + ext)).is_file()
            ]
            if not hits:
                continue
            guard_raw_is_human_capture(hits[0], forbidden)
            found.append(
                Reference(
                    voice=voice_id,
                    take=take,
                    source=hits[0],
                    kind="take",
                    capture=True,
                )
            )
        if found:
            out[voice_id] = found
    return out


def assert_takes_distinct(refs: list[Reference]) -> list[str]:
    """R2(b): a voice's three takes must be three DISTINCT recordings.

    Protocol 9E's take-swap RETRY discriminator asks "does the verdict survive
    re-cloning from a different take?". If the takes are copies of each other
    the answer is yes by construction and the discriminator measures nothing.
    Both the source bytes AND the decoded PCM are compared, so a re-encode of
    one recording under three names is caught as well as a plain copy.
    """
    notes: list[str] = []
    for voice in VOICES:
        mine = [r for r in refs if r.voice == voice and r.kind == "take"]
        if len(mine) < 2:
            continue
        for field_name, label in (
            ("digest", "byte-identical"),
            ("pcm_digest", "identical decoded audio (a re-encode of one take)"),
        ):
            seen: dict[str, str] = {}
            for ref in mine:
                value = getattr(ref, field_name)
                if not value:
                    continue
                if value in seen:
                    raise Abort(
                        "%s take %s and take %s are %s. Three takes must be three "
                        "DISTINCT recordings: protocol 9E's take-swap retry "
                        "re-clones from a different take to tell a real verdict "
                        "from an artifact of one unlucky reference, and copies "
                        "make that discriminator vacuous."
                        % (voice, seen[value], ref.take, label)
                    )
                seen[value] = ref.take
        notes.append(
            "%s: %d distinct take(s) (source and decoded audio both differ)"
            % (voice, len(mine))
        )
    return notes


def qc_reference(ref: Reference, work_dir: Path) -> None:
    staged = work_dir / ("%s_%s.wav" % (ref.voice, ref.take))
    decode_to_pcm16(ref.source, staged, OUT_SR)
    samples, sr = read_wav_i16(staged)
    trimmed, dropped = trim_silence(samples, sr)
    write_wav_i16(staged, trimmed, sr)
    ref.wav = staged
    ref.trimmed_s = dropped
    ref.duration_s = len(trimmed) / float(sr)
    peak = float(np.abs(trimmed).max()) if trimmed.size else 0.0
    ref.peak_dbfs = dbfs(peak)
    rms_frames = frame_rms(trimmed, sr)
    overall = (
        float(np.sqrt((trimmed.astype(np.float64) ** 2).mean())) if trimmed.size else 0.0
    )
    ref.rms_dbfs = dbfs(overall)
    ref.noise_dbfs = dbfs(float(np.percentile(rms_frames, PREGATE_NOISE_PCT)))
    # Kept and printed only so the estimator change is visible, never gated on.
    ref.noise_p10_dbfs = dbfs(float(np.percentile(rms_frames, 10)))
    ref.clipped = bool(
        np.count_nonzero(np.abs(trimmed) >= 0.999) > 0.001 * max(1, trimmed.size)
    )

    ref.digest = sha256_file(ref.source)
    ref.pcm_digest = sha256_file(staged)

    if ref.duration_s < ref.hard_min_sec:
        ref.hard_fail.append(
            "duration %.1fs < %.0fs" % (ref.duration_s, ref.hard_min_sec)
        )
    if ref.duration_s > ref.hard_max_sec:
        ref.hard_fail.append(
            "duration %.1fs > %.0fs" % (ref.duration_s, ref.hard_max_sec)
        )
    if ref.clipped:
        ref.hard_fail.append("clipped (>0.1% of samples at full scale)")
    if ref.rms_dbfs < NEAR_SILENT_DBFS:
        ref.hard_fail.append("near-silent (rms %.1f dBFS)" % ref.rms_dbfs)

    pregate: list[str] = []
    if not (ref.pregate_min_sec <= ref.duration_s <= ref.pregate_max_sec):
        pregate.append(
            "duration %.1fs outside %.0f-%.0fs (window for a %s)"
            % (ref.duration_s, ref.pregate_min_sec, ref.pregate_max_sec, ref.kind)
        )
    if ref.peak_dbfs >= PREGATE_PEAK_DBFS:
        pregate.append(
            "peak %.1f dBFS not below %.1f" % (ref.peak_dbfs, PREGATE_PEAK_DBFS)
        )
    if ref.noise_dbfs > PREGATE_NOISE_DBFS:
        pregate.append(
            "noise floor %.1f dBFS above %.1f" % (ref.noise_dbfs, PREGATE_NOISE_DBFS)
        )
    # Z3: the FLOOR-floor. Third, independent check -- byte identity and decoded
    # audio identity still run; this one asks whether a microphone was plausibly
    # involved at all. Recorded on the reference so the post-QC sweep can abort
    # on the whole set at once rather than one file per run.
    if ref.noise_dbfs < PREGATE_CAPTURE_FLOOR_MIN_DBFS:
        ref.implausible_floor = (
            "between-phrase floor %.1f dBFS is below %.1f dBFS. THIS FILE LOOKS "
            "SYNTHETIC, NOT RECORDED: a microphone in a real room cannot produce "
            "a floor that quiet -- the room, the preamp and the converter all "
            "contribute, and %s is at or near this driver's value for pure "
            "digital silence (%.1f dBFS)."
            % (ref.noise_dbfs, PREGATE_CAPTURE_FLOOR_MIN_DBFS,
               "%.1f dBFS" % ref.noise_dbfs, -120.0)
        )
        pregate.append(ref.implausible_floor)
    # The capture pre-gate is enforced on every microphone capture in BOTH
    # modes -- there is no self-test bypass for a recording. For a reference
    # this driver rendered itself the same numbers are computed and printed,
    # but as ADVISORY: see the PREGATE_* block for why, and
    # assert_pregate_calibrated() for the red/green proof that runs anyway.
    if ref.capture:
        ref.pregate_fail = pregate
    else:
        ref.pregate_advisory = pregate


# Deterministic seed: the red anchor must be byte-identical on every run, or
# the calibration itself becomes a coin flip.
PREGATE_ANCHOR_SEED = 20260830
PREGATE_ANCHOR_NOISE_DBFS = -40.0   # a room tone 10 dB above the -50 gate
PREGATE_ANCHOR_PEAK_DBFS = -0.2     # no capture headroom
# Z3: the GREEN anchor can no longer be a bare synthetic file. It is held to the
# capture gate, and the capture gate now requires a floor a microphone could
# have produced -- so the known-good anchor is the clean synthetic with a
# PLAUSIBLE ROOM TONE mixed in: quiet enough for PREGATE_NOISE_DBFS (-50) and
# loud enough for PREGATE_CAPTURE_FLOOR_MIN_DBFS (-75). -62 dBFS sits between
# them with 12-13 dB of margin either way and is squarely in the range a phone
# records a quiet room at.
PREGATE_ANCHOR_GREEN_SEED = 20260831
PREGATE_ANCHOR_GREEN_NOISE_DBFS = -62.0


def _mix_noise(samples, level_dbfs: float, seed: int):
    """Deterministic white noise at ``level_dbfs`` RMS, mixed into ``samples``."""
    rng = np.random.default_rng(seed)
    noise = rng.standard_normal(samples.shape).astype(np.float32)
    noise *= 10.0 ** (level_dbfs / 20.0) / max(
        float(np.sqrt((noise.astype(np.float64) ** 2).mean())), 1e-9
    )
    return samples + noise


def assert_pregate_calibrated(work_dir: Path) -> str:
    """Prove the capture pre-gate fires, on every run, before it is trusted.

    measurement-validity.md: calibrate a metric against a known-good AND a
    known-garbage anchor before believing it. Three anchors, all deterministic,
    all built from the shipped clean synthetic reference:

      GREEN  that file with a PLAUSIBLE room tone (-62 dBFS) mixed in -- i.e.
             what a quiet real room sounds like. Must be ACCEPTED.
      RED-1  that file with a -40 dBFS room tone, normalized to -0.2 dBFS peak:
             an audible room and no headroom. Must be REJECTED for both.
      RED-2  (Z3) that file UNTOUCHED, presented as a capture. Its floor is
             below PREGATE_CAPTURE_FLOOR_MIN_DBFS, so it must be REJECTED as
             synthetic. This is the executed 9d attack -- a re-encoded Kokoro
             render accepted as "[microphone capture]" reporting -120.0 dBFS of
             room tone -- pinned as a red anchor on every run.

    Any anchor landing on the wrong side aborts the run: a gate that has never
    been shown to fire is not evidence.
    """
    clean = SELFTEST_REFS[VOICE_MOM]
    if not clean.is_file():
        raise Abort(
            "cannot calibrate the capture pre-gate: %s is missing. The gate would "
            "run unproven." % clean
        )
    samples, sr = read_wav_i16(clean)

    # GREEN -- a plausible real room.
    green_path = work_dir / "pregate_green_anchor.wav"
    write_wav_i16(
        green_path,
        _mix_noise(samples, PREGATE_ANCHOR_GREEN_NOISE_DBFS,
                   PREGATE_ANCHOR_GREEN_SEED),
        sr,
    )
    green = Reference(
        voice="calib_green", take="anchor", source=green_path, capture=True
    )
    qc_reference(green, work_dir)
    if green.hard_fail or green.pregate_fail:
        raise Abort(
            "capture pre-gate REJECTED its known-good anchor (%s with a %.0f dBFS "
            "room tone, i.e. a plausible quiet room): %s. A gate that fails a "
            "known-good input is uncalibrated and its verdicts mean nothing."
            % (clean.name, PREGATE_ANCHOR_GREEN_NOISE_DBFS,
               "; ".join(green.hard_fail + green.pregate_fail))
        )

    # RED-1 -- an audible room and no headroom.
    mixed = _mix_noise(samples, PREGATE_ANCHOR_NOISE_DBFS, PREGATE_ANCHOR_SEED)
    peak = float(np.abs(mixed).max()) or 1.0
    mixed = mixed * (10.0 ** (PREGATE_ANCHOR_PEAK_DBFS / 20.0) / peak)
    red_path = work_dir / "pregate_red_anchor.wav"
    write_wav_i16(red_path, mixed, sr)
    red = Reference(voice="calib_red", take="anchor", source=red_path, capture=True)
    qc_reference(red, work_dir)
    reasons = " | ".join(red.pregate_fail) or "none"
    if not any("noise floor" in r for r in red.pregate_fail):
        raise Abort(
            "capture pre-gate did NOT reject a -%.0f dBFS room tone (reported: %s). "
            "The room-tone gate is not firing; every reference it has ever passed "
            "is unproven." % (abs(PREGATE_ANCHOR_NOISE_DBFS), reasons)
        )
    if not any("peak" in r for r in red.pregate_fail):
        raise Abort(
            "capture pre-gate did NOT reject a %.1f dBFS peak (reported: %s). The "
            "headroom gate is not firing."
            % (PREGATE_ANCHOR_PEAK_DBFS, reasons)
        )

    # RED-2 (Z3) -- the synthetic file itself, presented as a capture.
    synth = Reference(
        voice="calib_red_synth", take="anchor", source=clean, capture=True
    )
    qc_reference(synth, work_dir)
    if not synth.implausible_floor:
        raise Abort(
            "capture floor-floor did NOT reject %s presented as a microphone "
            "capture (its floor measured %.1f dBFS, threshold %.1f dBFS). That "
            "gate is the only thing standing between a re-encoded TTS render and "
            "a full audition reported as a verdict about this family."
            % (clean.name, synth.noise_dbfs, PREGATE_CAPTURE_FLOOR_MIN_DBFS)
        )
    return (
        "GREEN %s + %.0f dBFS room tone: peak %.1f, floor %.1f dBFS -> accepted | "
        "RED-1 (%.0f dBFS tone, %.1f dBFS peak): rejected for %s | "
        "RED-2 (bare synthetic as a capture, floor %.1f dBFS < %.1f): rejected as "
        "not-a-recording"
        % (
            clean.name,
            PREGATE_ANCHOR_GREEN_NOISE_DBFS,
            green.peak_dbfs,
            green.noise_dbfs,
            PREGATE_ANCHOR_NOISE_DBFS,
            PREGATE_ANCHOR_PEAK_DBFS,
            reasons,
            synth.noise_dbfs,
            PREGATE_CAPTURE_FLOOR_MIN_DBFS,
        )
    )


# ---------------------------------------------------------------------------
# Production Kokoro (the SHIPPED path -- never a re-implementation, never a stub)
# ---------------------------------------------------------------------------
def kokoro_synthesize(text: str, voice: str) -> bytes:
    from toybox.tts import is_tts_capable, synthesize
    from toybox.tts.engine import STUB_ENV, _stub_active

    if _stub_active():
        raise Abort(
            "%s is set: the Kokoro stub emits a deterministic TONE, not speech. "
            "A stub clip makes the whole panel unmeasurable." % STUB_ENV
        )
    if not is_tts_capable():
        raise Abort(
            "toybox.tts.is_tts_capable() is False -- install BOTH extras in ONE "
            "command (a single-extra sync strips the other) with "
            "`uv sync --extra image_gen --extra tts`, then fetch the models with "
            "`.venv\\Scripts\\python.exe -m toybox.tts --download` (R6: never "
            "`uv run`, which re-syncs and strips the extras again)"
        )
    payload = synthesize(text, voice)
    if not payload:
        raise Abort("toybox.tts.synthesize(%r) returned no bytes" % voice)
    return payload


def assert_synthetic_reference(wav_path: Path, expect_text=None) -> float:
    """Build-time contract every driver-rendered reference must satisfy.

    This is what stands in place of the microphone-capture pre-gate for a file
    the driver rendered itself: production wire shape, a duration inside the
    protocol's reference window, and (when known) the exact transcript it is
    supposed to speak. A recording cannot be held to any of these; a render can.
    """
    if not wav_path.is_file():
        raise Abort("synthetic reference missing: %s" % wav_path)
    with wave.open(str(wav_path), "rb") as fh:
        shape = (fh.getnchannels(), fh.getsampwidth(), fh.getframerate())
        dur = fh.getnframes() / float(fh.getframerate())
    if shape != (1, 2, OUT_SR):
        raise Abort(
            "synthetic reference %s is not mono 16-bit %d Hz: %s"
            % (wav_path.name, OUT_SR, shape)
        )
    if not (IMPOSTOR_REF_MIN_SEC <= dur <= IMPOSTOR_REF_MAX_SEC):
        raise Abort(
            "synthetic reference %s is %.2f s, outside the %.0f-%.0f s window a "
            "clone reference must sit in"
            % (wav_path.name, dur, IMPOSTOR_REF_MIN_SEC, IMPOSTOR_REF_MAX_SEC)
        )
    txt = wav_path.with_suffix(".txt")
    body = txt.read_text(encoding="utf-8").strip() if txt.is_file() else ""
    if not body:
        raise Abort(
            "synthetic reference %s has no transcript at %s -- an unverified "
            "reference cannot be a control" % (wav_path.name, txt.name)
        )
    if expect_text is not None and body != expect_text:
        raise Abort(
            "%s speaks different words than the candidate references. The "
            "impostor must be content-controlled; delete it to rebuild."
            % wav_path.name
        )
    return dur


def ensure_impostor_references() -> list[str]:
    """D2: build the two impostor clone references with production Kokoro.

    Aborts rather than falling back: an impostor anchor built from anything but
    the same production path as the stand-ins would not be a control.
    """
    notes: list[str] = []
    if not IMPOSTOR_REF_TEXT_SOURCE.is_file():
        raise Abort(
            "impostor reference text source missing: %s -- it is the SAME text "
            "the candidate references speak, which is what makes the impostor a "
            "content-controlled comparison" % IMPOSTOR_REF_TEXT_SOURCE
        )
    text = IMPOSTOR_REF_TEXT_SOURCE.read_text(encoding="utf-8").strip()
    if not text:
        raise Abort("impostor reference text source is empty: %s"
                    % IMPOSTOR_REF_TEXT_SOURCE)
    for voice, path in sorted(SELFTEST_REFS.items()):
        if path.is_file():
            notes.append(
                "%s stand-in reference %s OK (%.2f s)"
                % (voice, path.name, assert_synthetic_reference(path))
            )
    for _voice_id, kokoro_voice, wav_path in IMPOSTOR_SPECS:
        txt_path = wav_path.with_suffix(".txt")
        if wav_path.is_file() and txt_path.is_file():
            dur = assert_synthetic_reference(wav_path, expect_text=text)
            notes.append("%s present (%.2f s)" % (wav_path.name, dur))
            continue
        payload = kokoro_synthesize(text, kokoro_voice)
        wav_path.parent.mkdir(parents=True, exist_ok=True)
        wav_path.write_bytes(payload)
        txt_path.write_text(text + chr(10), encoding="utf-8")
        try:
            dur = assert_synthetic_reference(wav_path, expect_text=text)
        except Abort:
            wav_path.unlink(missing_ok=True)
            txt_path.unlink(missing_ok=True)
            raise
        notes.append("%s BUILT (%s, %.2f s)" % (wav_path.name, kokoro_voice, dur))
    return notes


# ---------------------------------------------------------------------------
# Transcription (reuses the SHIPPED faster-whisper wrapper -- no new dep)
# ---------------------------------------------------------------------------
class Transcriber:
    """One faster-whisper instance and ONE event loop for the whole run.

    The wrapper's internal ``asyncio.Lock`` binds to the first loop that awaits
    it, so a fresh ``asyncio.run`` per clip is a latent RuntimeError. One loop
    for the process removes that whole class of failure.
    """

    def __init__(self, work_dir: Path) -> None:
        self.work_dir = work_dir
        self._loop: asyncio.AbstractEventLoop | None = None
        self._engine = None

    def _ensure(self):
        if self._engine is None:
            from toybox.audio.stt import WhisperTranscriber

            self._loop = asyncio.new_event_loop()
            # device="cpu" is explicit: the 8 GB card is pinned by SD 1.5, and
            # the wrapper's default path PROBES cuda first, which would
            # allocate there.
            self._engine = WhisperTranscriber(device="cpu")
        return self._engine

    def text_of(self, wav_path: Path) -> tuple[str, float]:
        """Transcribe one wav. Raises on any failure -- never returns a guess."""
        engine = self._ensure()
        assert self._loop is not None
        self.work_dir.mkdir(parents=True, exist_ok=True)
        wav16 = self.work_dir / (wav_path.stem + ".16k.wav")
        decode_to_pcm16(wav_path, wav16, WHISPER_SR)
        with wave.open(str(wav16), "rb") as fh:
            pcm = fh.readframes(fh.getnframes())
        audio = np.frombuffer(pcm, dtype=np.int16)
        result = self._loop.run_until_complete(engine.transcribe(audio))
        text = (result.text or "").strip()
        if not text:
            raise RuntimeError("transcription returned no text")
        return text, float(result.confidence)

    def close(self) -> None:
        if self._engine is not None and self._loop is not None:
            try:
                self._loop.run_until_complete(self._engine.close())
            except Exception:  # noqa: BLE001 -- teardown must not mask results
                pass
            try:
                self._loop.close()
            except Exception:  # noqa: BLE001
                pass
        self._engine = None
        self._loop = None


def transcribe_references(
    refs: list[Reference], transcriber: Transcriber
) -> list[str]:
    """Reference transcripts. Returns the list of references it could NOT read.

    NeuTTS needs these, but that is no longer the only reason they are produced:
    R2(c)'s held-out check cannot run without them, so they are produced on
    EVERY run and a failure is returned rather than printed and forgotten.
    """
    failures: list[str] = []
    for ref in refs:
        if ref.wav is None:
            continue
        txt = ref.wav.with_suffix(".txt")
        try:
            text, conf = transcriber.text_of(ref.wav)
        except Exception as exc:  # noqa: BLE001 -- report exactly, never guess
            print("    TRANSCRIBE FAILED: %s: %s: %s"
                  % (ref.wav.name, type(exc).__name__, exc))
            failures.append(
                "%s/%s: %s: %s" % (ref.voice, ref.take, type(exc).__name__, exc)
            )
            continue
        txt.write_text(text + "\n", encoding="utf-8")
        ref.transcript = txt
        ref.transcript_text = text
        print("    transcript: %s (%d chars, conf %.2f)" % (txt.name, len(text), conf))
    return failures


def assert_takes_held_out(refs: list[Reference]) -> list[str]:
    """R2(c): no clone-reference take may speak a frozen page.

    The HUMAN ceiling anchor is the page read; the clone reference is supposed
    to be OTHER material. If a parent reads a frozen page into a take, the
    ceiling anchor and the candidate share material and identity(HUMAN) -
    identity(KOKORO) stops being a measurement of cloning. Every take is
    transcribed and compared against every page.
    """
    notes: list[str] = []
    for ref in refs:
        if ref.kind != "take" or not ref.transcript_text:
            continue
        hyp = norm_words(ref.transcript_text)
        for pid in PAGE_IDS:
            wer = word_error_rate(norm_words(PAGE_TEXTS[pid]), hyp)
            if wer <= HOLDOUT_MAX_WER:
                raise Abort(
                    "clone-reference take %s (%s/%s) TRANSCRIBES to frozen page "
                    "%s at WER %.3f (<= %.2f). The frozen pages must be HELD OUT "
                    "of the clone references: the HUMAN ceiling anchor reads that "
                    "page, so a take that also reads it makes the ceiling and the "
                    "candidate share material and Gate 2 stops measuring cloning. "
                    "Re-record this take with the reference paragraphs from "
                    "documentation/operator/voice-recording-session.md."
                    % (ref.source.name, ref.voice, ref.take, pid, wer, HOLDOUT_MAX_WER)
                )
        best = min(
            word_error_rate(norm_words(PAGE_TEXTS[pid]), hyp) for pid in PAGE_IDS
        )
        notes.append(
            "%s/%s held out (nearest frozen page at WER %.3f, floor %.2f)"
            % (ref.voice, ref.take, best, HOLDOUT_MAX_WER)
        )
    return notes


# ---------------------------------------------------------------------------
# D3 -- word verification
# ---------------------------------------------------------------------------
_WORD_RE = re.compile(r"[a-z0-9']+")


def norm_words(text: str) -> list[str]:
    """Casing/punctuation-insensitive word list (curly quotes folded)."""
    # chr(0x2019)/chr(0x2018) are the curly apostrophes whisper likes to emit;
    # written as escapes to keep this file ASCII-only.
    lowered = text.lower().replace("\u2019", "'").replace("\u2018", "'")
    return _WORD_RE.findall(lowered)


def word_error_rate(ref_words: list[str], hyp_words: list[str]) -> float:
    if not ref_words:
        return 1.0 if hyp_words else 0.0
    prev = list(range(len(hyp_words) + 1))
    for i, r_word in enumerate(ref_words, start=1):
        cur = [i]
        for j, h_word in enumerate(hyp_words, start=1):
            cur.append(
                min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (0 if r_word == h_word else 1))
            )
        prev = cur
    return prev[-1] / float(len(ref_words))


def repeated_ngrams(ref_words: list[str], hyp_words: list[str]) -> list[str]:
    """n-grams the clip says more often than the frozen page does."""
    n = REPEAT_NGRAM

    def counts(words: list[str]) -> Counter:
        return Counter(
            tuple(words[i:i + n]) for i in range(len(words) - n + 1)
        )

    ref_counts = counts(ref_words)
    hyp_counts = counts(hyp_words)
    return [
        " ".join(gram)
        for gram, seen in hyp_counts.items()
        if seen > max(1, ref_counts.get(gram, 0))
    ]


def short_repeat_hits(ref_words: list[str], hyp_words: list[str]) -> list[str]:
    """H2(a): short 2-4 grams the clip says more often than the page does.

    Weighted toward the artifacts that actually occur, so ordinary ASR variation
    does not fire it. An excess n-gram counts ONLY when either
      * one of its hypothesis occurrences is adjacent to (or overlaps) another
        occurrence of the same n-gram -- a stutter ("the the the") or an
        immediately repeated phrase ("until morning until morning"); or
      * it occurs at least twice and at least one occurrence lands in the final
        TAIL_WINDOW_WORDS words -- an end-of-generation loop.
    A single novel insertion in the tail is NOT a repeat; the unmatched-span
    check owns that artifact.
    """
    hits: list[str] = []
    tail_start = max(0, len(hyp_words) - TAIL_WINDOW_WORDS)
    for n in SHORT_REPEAT_NS:
        if len(hyp_words) < n:
            continue
        ref_counts = Counter(
            tuple(ref_words[i:i + n]) for i in range(len(ref_words) - n + 1)
        )
        positions: dict[tuple, list[int]] = {}
        for i in range(len(hyp_words) - n + 1):
            positions.setdefault(tuple(hyp_words[i:i + n]), []).append(i)
        for gram, pos in positions.items():
            excess = len(pos) - int(ref_counts.get(gram, 0))
            if excess <= 0:
                continue
            adjacent = any(b - a <= n for a, b in zip(pos, pos[1:], strict=False))
            looped_tail = len(pos) >= 2 and any(i >= tail_start for i in pos)
            if not (adjacent or looped_tail):
                continue
            hits.append(
                "%d-gram %r spoken %dx, page says it %dx (%s)"
                % (
                    n,
                    " ".join(gram),
                    len(pos),
                    int(ref_counts.get(gram, 0)),
                    "adjacent repeat" if adjacent else "repeated in the final "
                    "%d words" % TAIL_WINDOW_WORDS,
                )
            )
    return sorted(hits)


def unmatched_spans(ref_words: list[str], hyp_words: list[str]) -> tuple[int, int]:
    """H2(b): (longest unmatched REFERENCE run, longest unmatched HYPOTHESIS run).

    WER hides a dropped or invented span when an insertion and a deletion
    cancel, which is exactly the artifact protocol section 4 disqualifies. The
    two directions are reported separately because they are different defects: a
    reference-side run is DROPPED text, a hypothesis-side run is INVENTED text.
    This is source-independent structure, not a quality score, which is why it
    is a check that still gates a capture-sourced clip when MAX_CELL_WER cannot
    (R5).
    """
    matcher = difflib.SequenceMatcher(a=ref_words, b=hyp_words, autojunk=False)
    ref_span = hyp_span = 0
    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        if tag == "equal":
            continue
        ref_span = max(ref_span, i2 - i1)
        hyp_span = max(hyp_span, j2 - j1)
    return ref_span, hyp_span


def longest_unmatched_span(ref_words: list[str], hyp_words: list[str]) -> int:
    """The worse of the two directions. One definition, never re-derived."""
    return max(unmatched_spans(ref_words, hyp_words))


def text_checks(ref_words: list[str], hyp_words: list[str]) -> dict:
    """The three structural checks, as the manifest records them.

    Semantics are stated in the manifest as well: a value of ``true`` means the
    check FIRED, i.e. a defect was detected. ``false`` is clean.
    """
    repeats = repeated_ngrams(ref_words, hyp_words)
    shorts = short_repeat_hits(ref_words, hyp_words)
    ref_span, hyp_span = unmatched_spans(ref_words, hyp_words)
    span = max(ref_span, hyp_span)
    return {
        "repeat_ngram": bool(repeats),
        "short_repeat": bool(shorts),
        "unmatched_span": span >= UNMATCHED_SPAN_WORDS,
        "_repeats": repeats,
        "_short_repeats": shorts,
        "_span_words": span,
        "_ref_span_words": ref_span,
        "_hyp_span_words": hyp_span,
    }


def text_problems(ref_words: list[str], hyp_words: list[str], wer: float,
                  max_wer: float | None) -> tuple[list[str], dict]:
    """Every reason THIS transcript fails the text gate, plus the raw checks.

    ONE definition, used by the render loop and by the calibration fixtures, so
    a fixture can never be classified by a different rule than a real clip.
    """
    checks = text_checks(ref_words, hyp_words)
    problems: list[str] = []
    if max_wer is not None and wer > max_wer:
        problems.append("WER %.3f > %.3f" % (wer, max_wer))
    if checks["short_repeat"]:
        problems.append(
            "short repeat: %s" % "; ".join(checks["_short_repeats"][:3])
        )
    if checks["repeat_ngram"]:
        problems.append(
            "repeated %d-gram(s): %s"
            % (REPEAT_NGRAM, "; ".join(sorted(checks["_repeats"])[:3]))
        )
    if checks["unmatched_span"]:
        problems.append(
            "unmatched span (>= %d words): %d reference word(s) dropped, %d "
            "hypothesis word(s) invented"
            % (
                UNMATCHED_SPAN_WORDS,
                checks["_ref_span_words"],
                checks["_hyp_span_words"],
            )
        )
    return problems, checks


# ---------------------------------------------------------------------------
# H2 -- red / green calibration of the text detectors, on EVERY run
# ---------------------------------------------------------------------------
# measurement-validity.md: a metric is trusted only after it has been shown to
# separate a known-good anchor from a known-garbage one. These fixtures are
# built from the frozen pages themselves, so they cannot drift away from what
# the gate actually measures, and they are re-classified on EVERY invocation
# (including --dry-run). A miss ABORTS the run.
#
# GREEN fixtures are the artifacts a CLEAN render legitimately produces through
# whisper-small: a compound split, a contraction, one substituted word, one
# dropped function word, one filler. Every one of them must come back clean.
# The two "observed" GREEN fixtures are REAL whisper transcripts of clips this
# driver rendered and gated (self-test roster, 2026-08-31) -- a synthetic green
# anchor alone would only prove the detectors agree with my own idea of ASR
# noise.
#
# RED fixtures are the disqualifying artifacts from protocol section 4, INCLUDING
# the four classes that slipped through the previous revision. Every one must be
# caught, and the fixture records WHICH check is expected to catch it, so a
# detector that stops firing cannot be masked by a different one that still does.
OBSERVED_GREEN_TRANSCRIPTS: tuple[tuple[str, str, str], ...] = (
    # (fixture name, page, real whisper-small transcript of a passing clip)
    #
    # Both come from Chatterbox Nano p2 renders that passed the gate in the
    # 2026-08-31 audition run (run-2026-08-31T06-22-58Z.json). They are the
    # NOISIEST passing transcripts that run produced, which is exactly what a
    # green anchor should be: "gull"->"gall", "wingbeat"->"wing beat"/"wing
    # bead", "her a song"->"her masong". Their worst contiguous mismatch is 2
    # words against a 4-word threshold, and that 2x margin is the calibration
    # evidence for UNMATCHED_SPAN_WORDS. Refresh them from a later run's
    # report ("transcript" per cell) if the ASR model ever changes.
    (
        "green_observed_chatterbox_mom_p2", "p2",
        "By evening, the sky turned the color of peaches, and the little boat "
        "grew tired. Do not worry, said the gall. I know a quiet cove where the "
        "water sleeps. He flew ahead, one slow wing beat at a time, until the "
        "harbor lights blinked on behind the hills. The boat drifted in, rocked "
        "twice, and let her anchor down into the soft gray sand. Far away, a "
        "bell rang once, and the sea, which never sleeps at all, hummed her a "
        "song until morning.",
    ),
    (
        "green_observed_chatterbox_dad_p2", "p2",
        "By evening the sky turned the color of peaches and the little boat "
        "grew tired. Do not worry, said the gull. I know a quiet cove where the "
        "water sleeps. He flew ahead, one slow wing bead at a time, until the "
        "harbor lights blinked on behind the hills. The boat drifted in, rocked "
        "twice, and let her anchor down into the soft gray sand. Far away, a "
        "bell rang once, and the sea, which never sleeps at all, hummed her "
        "masong until morning.",
    ),
)


def _fixture_hyp(page_words: list[str], mutate) -> list[str]:
    return mutate(list(page_words))


def wer_fixtures() -> list[dict]:
    """The red/green fixture set, derived from the frozen pages. Deterministic."""
    p1 = norm_words(PAGE_TEXTS["p1"])
    p2 = norm_words(PAGE_TEXTS["p2"])
    fx: list[dict] = []

    def add(name, page, hyp, expect, why, catcher=""):
        fx.append(
            {
                "name": name,
                "page": page,
                "hyp": list(hyp),
                "expect": expect,
                "why": why,
                "catcher": catcher,
            }
        )

    # ---- GREEN: what a clean render legitimately looks like through ASR ----
    add("green_verbatim_p1", "p1", p1, "clean", "the page, word for word")
    add("green_verbatim_p2", "p2", p2, "clean", "the page, word for word")
    # compound split: whisper writes "wingbeat" as two words
    g = list(p2)
    g[g.index("wingbeat"):g.index("wingbeat") + 1] = ["wing", "beat"]
    add("green_compound_split_p2", "p2", g, "clean",
        "whisper splits a compound word (wingbeat -> wing beat)")
    # contraction: "do not" -> "don't"
    g = list(p1)
    i = g.index("do")
    g[i:i + 2] = ["don't"]
    add("green_contraction_p1", "p1", g, "clean",
        "whisper contracts 'do not' to \"don't\"")
    # one substituted content word
    g = list(p1)
    g[g.index("mast")] = "mask"
    add("green_one_substitution_p1", "p1", g, "clean",
        "one misheard content word (mast -> mask)")
    # one dropped function word
    g = list(p2)
    g.pop(g.index("quiet") - 1)
    add("green_dropped_function_word_p2", "p2", g, "clean",
        "one dropped short function word")
    # a filler the reader made, transcribed once, mid page
    g = list(p1)
    g.insert(30, "um")
    add("green_filler_p1", "p1", g, "clean",
        "one novel filler word mid-page (a single insertion, not a repeat)")
    for name, page, text in OBSERVED_GREEN_TRANSCRIPTS:
        add(name, page, norm_words(text), "clean",
            "REAL whisper-small transcript of a clip that passed the gate")

    # ---- RED: the disqualifying artifacts (protocol section 4) ------------
    half = len(p1) // 2
    add("red_half_page_twice_p1", "p1", p1[:half] + p1[:half] + p1[half:],
        "caught", "the first half of the page spoken twice", "repeat_ngram")
    add("red_repeat_then_drop_p1", "p1", p1[:20] + p1[:20] + p1[20:-20],
        "caught", "a span repeated and a span dropped (WER partly cancels)",
        "repeat_ngram")
    # a whole dropped final sentence
    add("red_dropped_sentence_p2", "p2", p2[:-13], "caught",
        "the final 13-word sentence dropped", "unmatched_span")
    add("red_wrong_page_p1", "p1", p2, "caught",
        "the clip speaks the OTHER frozen page", "wer")
    add("red_near_silence_p1", "p1", p1[:3], "caught",
        "the clip says three words and stops", "wer")
    # ---- the four classes that slipped through before -----------------------
    g = list(p1)
    del g[20:27]
    add("red_dropped_clause_7w_p1", "p1", g, "caught",
        "a dropped 7-word clause (previously MISSED: under the WER budget and "
        "shorter than the old 10-word span threshold)", "unmatched_span")
    invented = ["and", "nobody", "in", "the", "town", "ever", "saw", "her"]
    add("red_invented_tail_8w_p2", "p2", p2 + invented, "caught",
        "an invented 8-word tail clause (previously MISSED)", "unmatched_span")
    add("red_tail_loop_p2", "p2", p2 + p2[-2:], "caught",
        "an end-of-generation loop, 'until morning until morning' (previously "
        "MISSED: no repeated 5-gram at all)", "short_repeat")
    add("red_tail_loop_4w_p1", "p1", p1 + p1[-4:], "caught",
        "an end-of-generation loop repeating the final 4 words (previously "
        "MISSED)", "short_repeat")
    g = list(p1)
    g.insert(g.index("harbor"), "the")
    g.insert(g.index("harbor"), "the")
    add("red_stutter_p1", "p1", g, "caught",
        "a mid-page stutter, 'the the the' (previously MISSED)", "short_repeat")
    return fx


def assert_wer_detectors_calibrated() -> tuple[str, list[dict]]:
    """Re-classify every fixture. ABORT on any miss. Returns (summary, rows).

    A detector that silently stops detecting is worse than no detector, so this
    runs on EVERY invocation -- including --dry-run -- before any clip is judged.
    """
    rows: list[dict] = []
    misses: list[str] = []
    for fx in wer_fixtures():
        ref = norm_words(PAGE_TEXTS[fx["page"]])
        wer = word_error_rate(ref, fx["hyp"])
        problems, checks = text_problems(ref, fx["hyp"], wer, MAX_CELL_WER)
        fired = [
            name
            for name in ("short_repeat", "repeat_ngram", "unmatched_span")
            if checks[name]
        ]
        if wer > MAX_CELL_WER:
            fired.append("wer")
        got = "caught" if problems else "clean"
        rows.append(
            {
                "name": fx["name"],
                "page": fx["page"],
                "expect": fx["expect"],
                "got": got,
                "wer": round(wer, 4),
                "ref_span": checks["_ref_span_words"],
                "hyp_span": checks["_hyp_span_words"],
                "fired": fired,
                "why": fx["why"],
                "expected_catcher": fx["catcher"],
            }
        )
        if got != fx["expect"]:
            misses.append(
                "%s: expected %s, got %s (wer %.3f, fired %s) -- %s"
                % (fx["name"], fx["expect"], got, wer,
                   ",".join(fired) or "nothing", fx["why"])
            )
        elif fx["expect"] == "caught" and fx["catcher"] and fx["catcher"] not in fired:
            misses.append(
                "%s: caught, but NOT by the check that is supposed to own it "
                "(%s); fired %s. Another check is masking a detector that has "
                "stopped working -- %s"
                % (fx["name"], fx["catcher"], ",".join(fired) or "nothing",
                   fx["why"])
            )
    if misses:
        raise Abort(
            "TEXT-DETECTOR CALIBRATION FAILED (%d fixture(s)). The gate that "
            "decides whether a clip speaks the frozen page no longer classifies "
            "its own red/green fixtures, so nothing it says about a real clip is "
            "evidence:\n    %s" % (len(misses), "\n    ".join(misses))
        )
    green = [r for r in rows if r["expect"] == "clean"]
    red = [r for r in rows if r["expect"] == "caught"]
    return (
        "%d green fixture(s) pass clean (worst WER %.3f, worst unmatched span "
        "%d words); %d red fixture(s) all caught (best-hidden WER %.3f) -- "
        "thresholds: WER %.2f, span %d words, short-repeat %s-grams over the "
        "final %d words"
        % (
            len(green),
            max(r["wer"] for r in green) if green else 0.0,
            max(max(r["ref_span"], r["hyp_span"]) for r in green) if green else 0,
            len(red),
            min(r["wer"] for r in red) if red else 0.0,
            MAX_CELL_WER,
            UNMATCHED_SPAN_WORDS,
            "-".join(str(n) for n in (SHORT_REPEAT_NS[0], SHORT_REPEAT_NS[-1])),
            TAIL_WINDOW_WORDS,
        ),
        rows,
    )


# ---------------------------------------------------------------------------
# R5 -- the capture-WER calibration record
# ---------------------------------------------------------------------------
def load_capture_wer_calibration() -> tuple[float | None, str]:
    """(threshold, provenance). ``None`` means NO calibration exists.

    Never invents a number. An unreadable or malformed record is reported as
    absent AND named, so "uncalibrated" is never mistaken for "clean run".
    """
    if not CAPTURE_WER_CALIBRATION.is_file():
        return None, (
            "no capture-WER calibration on disk (%s). MAX_CELL_WER was measured "
            "on clean synthetic TTS ONLY and is not applied to recordings."
            % CAPTURE_WER_CALIBRATION.name
        )
    try:
        doc = json.loads(CAPTURE_WER_CALIBRATION.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        return None, (
            "capture-WER calibration %s is unreadable (%s) -- treating capture "
            "clips as UNCALIBRATED rather than guessing a threshold"
            % (CAPTURE_WER_CALIBRATION.name, exc)
        )
    value = doc.get("max_wer") if isinstance(doc, dict) else None
    observed = doc.get("observed") if isinstance(doc, dict) else None
    try:
        threshold = float(value)
    except (TypeError, ValueError):
        return None, (
            "capture-WER calibration %s has no usable max_wer -- treating capture "
            "clips as UNCALIBRATED" % CAPTURE_WER_CALIBRATION.name
        )
    if not (0.0 < threshold < 1.0):
        return None, (
            "capture-WER calibration %s says max_wer=%r, which is not a rate in "
            "(0,1) -- treating capture clips as UNCALIBRATED"
            % (CAPTURE_WER_CALIBRATION.name, value)
        )
    n_obs = len(observed) if isinstance(observed, list) else 0
    if n_obs < 1:
        return None, (
            "capture-WER calibration %s states a threshold with NO observed reads "
            "behind it. A threshold nobody measured is a guess; treating capture "
            "clips as UNCALIBRATED." % CAPTURE_WER_CALIBRATION.name
        )
    return threshold, (
        "capture WER gated at %.3f, derived from %d measured human read(s) "
        "recorded %s in %s"
        % (
            threshold,
            n_obs,
            doc.get("recorded_utc", "at an unrecorded time"),
            CAPTURE_WER_CALIBRATION.name,
        )
    )


# ---------------------------------------------------------------------------
# Render cells
# ---------------------------------------------------------------------------
@dataclass
class Cell:
    kind: str          # candidate | anchor
    # Blind-set engine id: must be a key of ENGINE_ROLES in
    # scripts/storytime_spike2_blind.py, or that module cannot attribute the clip.
    engine: str
    voice: str
    page: str
    label: str         # basename stem inside <root>/src
    role: str = ROLE_CANDIDATE
    status: str = "PLANNED"
    reason: str = ""
    raw_out: Path | None = None
    clip: Path | None = None
    rtf: float | None = None
    audio_s: float | None = None
    render_s: float | None = None
    ref: Reference | None = None
    standin: bool = False
    kokoro_voice: str = ""
    wer: float | None = None
    wer_gated: bool = True
    transcript: str = ""
    # R1/R3. ``source`` is the manifest's provenance field: a microphone
    # recording ("capture") or something this driver / an engine produced
    # ("render"). ``wer_digest`` is the sha256 of the clip AT THE MOMENT the
    # text gate ran on it -- the manifest re-hashes the file and only writes
    # wer_gated=true if the two still agree, so a clip swapped after the gate
    # (or hand-rendered per the runbook and never gated at all) is recorded as
    # UNGATED rather than inheriting a neighbour's verdict.
    source: str = SOURCE_RENDER
    wer_digest: str = ""
    wer_gate: str = ""
    wer_checks: dict = field(default_factory=dict)
    # H3: how many render attempts this clip cost, and what every one of them
    # measured. Recorded per clip in the manifest so a cell that needed three
    # tries is visible rather than laundered into a clean row.
    attempts: int = 0
    attempt_log: list = field(default_factory=list)
    # H1: the Tier-B channel match measured on the clip that was KEPT.
    channel_match: dict | None = None
    tier_b: dict | None = None

    def gender(self) -> str | None:
        if self.voice in VOICE_GENDER:
            return VOICE_GENDER[self.voice]
        return kokoro_voice_gender(self.kokoro_voice)

    def wer_text(self) -> str:
        if self.wer is None:
            return "-"
        return ("%.3f" % self.wer) + ("" if self.wer_gated else "*")

    def row(self) -> tuple[str, ...]:
        return (
            self.voice,
            self.engine,
            self.page,
            self.role.replace("anchor_", "a:"),
            "%.3f" % self.rtf if self.rtf is not None else "-",
            "%.1f" % self.audio_s if self.audio_s is not None else "-",
            self.wer_text(),
            self.status,
            str(self.clip) if self.clip else _ellipsis(self.reason or "-", 62),
        )


def _ellipsis(text: str, width: int) -> str:
    return text if len(text) <= width else text[: width - 3] + "..."


def parse_metrics(stdout: str) -> dict:
    """Read metrics from either CLI shape: a JSON last line, or KEY VALUE lines."""
    lines = [ln.strip() for ln in stdout.splitlines() if ln.strip()]
    for line in reversed(lines):
        if line.startswith("{"):
            try:
                return json.loads(line)
            except ValueError:
                break
    out: dict = {}
    for line in lines:
        for prefix, name in (
            ("RTF ", "rtf"),
            ("RENDER_SEC ", "render_sec"),
            ("AUDIO_SEC ", "audio_sec"),
        ):
            if line.startswith(prefix):
                try:
                    out[name] = float(line[len(prefix):].split()[0])
                except ValueError:
                    pass
    return out


def render_engine_cell(
    cell: Cell, spec: EngineSpec, page_file: Path, renders_dir: Path, timeout: int
) -> None:
    ref = cell.ref
    assert ref is not None and ref.wav is not None
    py = spec.venv_python()
    if py is None:
        cell.status = "FAILED"
        cell.reason = "engine venv missing: expected %s" % spec.venv_hint()
        return
    if not spec.script().is_file():
        cell.status = "FAILED"
        cell.reason = "engine CLI missing: %s" % spec.script()
        return
    if spec.needs_ref_text and (ref.transcript is None or not ref.transcript.is_file()):
        cell.status = "FAILED"
        cell.reason = "%s requires a reference transcript; none was produced" % spec.key
        return
    missing = [name for name in spec.required_env if not os.environ.get(name)]
    if missing:
        cell.status = "FAILED"
        cell.reason = "missing required env: %s" % ", ".join(missing)
        return

    raw_out = renders_dir / (
        "%s_%s_%s_%s.raw.wav" % (spec.key, cell.voice, ref.take, cell.page)
    )
    # D1: a stale raw output from an earlier run must never be mistaken for
    # this run's render.
    raw_out.unlink(missing_ok=True)
    cmd = [
        str(py),
        str(spec.script()),
        "--ref",
        str(ref.wav),
        "--text-file",
        str(page_file),
        "--out",
        str(raw_out),
    ]
    if spec.needs_ref_text:
        cmd += ["--ref-text-file", str(ref.transcript)]
    cmd += list(spec.extra_args)

    started = time.perf_counter()
    try:
        proc = subprocess.run(
            cmd, capture_output=True, text=True, timeout=timeout, cwd=str(REPO)
        )
    except subprocess.TimeoutExpired:
        cell.status = "FAILED"
        cell.reason = "render timed out after %ds" % timeout
        return
    wall = time.perf_counter() - started
    if proc.returncode != 0:
        tail = [
            ln.strip()
            for ln in ((proc.stderr or "") + "\n" + (proc.stdout or "")).splitlines()
            if ln.strip()
        ]
        cell.status = "FAILED"
        cell.reason = "exit %d: %s" % (
            proc.returncode,
            tail[-1][:300] if tail else "no output",
        )
        return
    if not raw_out.is_file():
        cell.status = "FAILED"
        cell.reason = "render exited 0 but wrote no file"
        return

    metrics = parse_metrics(proc.stdout or "")
    cell.raw_out = raw_out
    cell.render_s = float(metrics.get("render_sec", wall))
    cell.audio_s = metrics.get("audio_sec")
    cell.rtf = metrics.get("rtf")
    cell.status = "RENDERED"


def render_kokoro_cell(cell: Cell, page_file: Path, renders_dir: Path) -> None:
    """Kokoro clip rendered through the SHIPPED production path -- not a re-impl."""
    from toybox.tts import DEFAULT_NEURAL_VOICE

    voice = cell.kokoro_voice or DEFAULT_NEURAL_VOICE
    # Record the voice actually used: the manifest's gender field is derived
    # from it, and "whatever the default happened to be" is not provenance.
    cell.kokoro_voice = voice
    text = page_file.read_text(encoding="utf-8").strip()
    started = time.perf_counter()
    payload = kokoro_synthesize(text, voice)
    render_s = time.perf_counter() - started
    raw_out = renders_dir / ("%s_%s.raw.wav" % (cell.label, voice))
    raw_out.parent.mkdir(parents=True, exist_ok=True)
    raw_out.write_bytes(payload)
    cell.raw_out = raw_out
    cell.render_s = render_s
    cell.audio_s = audio_seconds(raw_out)
    cell.rtf = (render_s / cell.audio_s) if cell.audio_s else None
    cell.status = "RENDERED"


def render_and_normalize(
    cell: Cell,
    cells: list[Cell],
    by_label: dict,
    page_files: dict,
    renders_dir: Path,
    src_dir: Path,
    timeout: int,
) -> None:
    """ONE render attempt: produce the clip at src_dir/<label>.wav, normalized.

    Leaves the cell at OK (clip on disk, not yet text-gated) or FAILED. An
    ``Abort`` raised by the render dispatch is a contract violation and
    propagates; an ``Abort`` from the normalization step is a defect in THIS
    clip and fails only this cell.
    """
    cell.status = "PLANNED"
    cell.reason = ""
    cell.wer = None
    cell.wer_digest = ""
    cell.wer_checks = {}
    cell.transcript = ""
    try:
        if cell.engine == "kokoro" or (cell.engine == "human" and cell.standin):
            render_kokoro_cell(cell, page_files[cell.page], renders_dir)
        elif cell.engine == "lofi":
            # The lofi anchor IS the kokoro anchor, degraded. Carry the kokoro
            # voice across so the manifest's gender field is a fact about the
            # audio rather than a blank.
            kok = next(
                (c for c in cells if c.engine == "kokoro" and c.page == cell.page),
                None,
            )
            if kok is not None and kok.kokoro_voice:
                cell.kokoro_voice = kok.kokoro_voice
            source = src_dir / ("kokoro_%s.wav" % cell.page)
            if not source.is_file():
                cell.status = "FAILED"
                cell.reason = (
                    "kokoro_%s.wav absent; protocol section 4 derives LOFI from "
                    "KOKORO and never from a candidate" % cell.page
                )
                return
            clip = src_dir / (cell.label + ".wav")
            decode_to_pcm16(source, clip, OUT_SR, af=LOFI_FILTER)
            assert_production_shape(clip)
            assert_tag_clean(clip)
            cell.clip = clip
            cell.audio_s = audio_seconds(clip)
            cell.status = "OK"
            return
        elif cell.engine == "human":
            cell.status = "RENDERED"  # already on disk as a recording
        else:
            render_engine_cell(
                cell, by_label[cell.engine], page_files[cell.page], renders_dir,
                timeout,
            )
    except Abort:
        raise
    except Exception as exc:  # noqa: BLE001 -- one bad cell is a FAILED cell
        cell.status = "FAILED"
        cell.reason = "%s: %s" % (type(exc).__name__, exc)
        return

    if cell.status == "RENDERED" and cell.raw_out is not None:
        clip = src_dir / (cell.label + ".wav")
        try:
            decode_to_pcm16(cell.raw_out, clip, OUT_SR, af=LOUDNORM)
            assert_production_shape(clip)
            assert_tag_clean(clip)
        except Abort as exc:
            cell.status = "FAILED"
            cell.reason = str(exc)
            clip.unlink(missing_ok=True)
        else:
            cell.clip = clip
            cell.audio_s = audio_seconds(clip)
            cell.status = "OK"


def gate_cell_text(
    cell: Cell, transcriber: Transcriber, capture_wer_max: float | None
) -> tuple[str, list[str], str]:
    """D3/H2: does this clip SPEAK the frozen page? Returns (verdict, problems, note).

    A FAILED verdict DELETES the clip -- an unverified clip may not enter the
    panel, and a failed attempt must never be the one the retry loop keeps.
    """
    assert cell.clip is not None
    if cell.engine == "lofi":
        cell.wer_gate = "none (garbage anchor: measured, not gated)"
        gate_wer, gate_enforced = None, False
    elif cell.source == SOURCE_CAPTURE and capture_wer_max is None:
        cell.wer_gate = "capture: structural checks only (WER UNCALIBRATED)"
        gate_wer, gate_enforced = None, True
    elif cell.source == SOURCE_CAPTURE:
        cell.wer_gate = "capture: WER <= %.3f + structural checks" % capture_wer_max
        gate_wer, gate_enforced = capture_wer_max, True
    else:
        cell.wer_gate = "render: WER <= %.2f + structural checks" % MAX_CELL_WER
        gate_wer, gate_enforced = MAX_CELL_WER, True
    cell.wer_gated = gate_enforced

    ref_words = norm_words(PAGE_TEXTS[cell.page])
    try:
        text, conf = transcriber.text_of(cell.clip)
    except Exception as exc:  # noqa: BLE001
        if gate_enforced:
            cell.status = "FAILED"
            cell.wer_gated = False
            cell.reason = (
                "text verification could not run (%s: %s); an unverified clip "
                "may not enter the panel" % (type(exc).__name__, exc)
            )
            cell.clip.unlink(missing_ok=True)
            cell.clip = None
            return "FAILED", [cell.reason], ""
        return "advisory", [], "transcription failed: %s" % exc

    # R3: bind the verdict to the EXACT bytes the gate just read.
    cell.wer_digest = sha256_file(cell.clip)
    cell.transcript = text
    hyp_words = norm_words(text)
    cell.wer = word_error_rate(ref_words, hyp_words)
    problems, checks = text_problems(ref_words, hyp_words, cell.wer, gate_wer)
    cell.wer_checks = {
        "repeat_ngram": bool(checks["repeat_ngram"]),
        "short_repeat": bool(checks["short_repeat"]),
        "unmatched_span": bool(checks["unmatched_span"]),
    }
    note = "wer %.3f conf %.2f words %d/%d span ref %d hyp %d" % (
        cell.wer, conf, len(hyp_words), len(ref_words),
        checks["_ref_span_words"], checks["_hyp_span_words"],
    )
    if problems and gate_enforced:
        cell.status = "FAILED"
        cell.wer_gated = False
        cell.reason = (
            "spoken text does not match the frozen page (%s). Protocol section 4 "
            "makes a dropped/repeated/invented word a disqualifying artifact."
            % "; ".join(problems)
        )
        cell.clip.unlink(missing_ok=True)
        cell.clip = None
        return "FAILED", problems, note
    if problems:
        return "advisory", problems, note
    return "OK", [], note


def channel_match(cell: Cell, cells: list[Cell]) -> dict | None:
    """H1: how far THIS impostor clip's floors sit from the candidates it controls.

    Page- and gender-matched first, so the number is a CHANNEL difference and
    not a page difference. ``None`` when there is nothing to compare against.
    """
    assert cell.clip is not None
    mine = clip_floor_metrics(cell.clip)

    def peers(page_matched: bool) -> list[Cell]:
        return [
            c
            for c in cells
            if c.role == ROLE_CANDIDATE
            and c.status == "OK"
            and c.clip is not None
            and c.gender() == cell.gender()
            and (c.page == cell.page or not page_matched)
        ]

    basis = "page+gender-matched candidates"
    group = peers(True)
    if not group:
        group = peers(False)
        basis = "gender-matched candidates (no page match available)"
    if not group:
        return None
    metrics = [clip_floor_metrics(c.clip) for c in group if c.clip]
    ref_p1 = float(np.median([m["noise_floor_p1_dbfs"] for m in metrics]))
    ref_p10 = float(np.median([m["noise_floor_p10_dbfs"] for m in metrics]))
    d1 = mine["noise_floor_p1_dbfs"] - ref_p1
    d10 = mine["noise_floor_p10_dbfs"] - ref_p10
    return {
        "basis": basis,
        "n_peers": len(group),
        "impostor_p1_dbfs": mine["noise_floor_p1_dbfs"],
        "impostor_p10_dbfs": mine["noise_floor_p10_dbfs"],
        "candidate_p1_dbfs": round(ref_p1, 1),
        "candidate_p10_dbfs": round(ref_p10, 1),
        "delta_p1_db": round(d1, 1),
        "delta_p10_db": round(d10, 1),
        "worst_delta_db": round(max(abs(d1), abs(d10)), 1),
        # How much to ADD to the room-tone bed gain. Both floors are corrected
        # together because raising the bed moves both; taking the mean is what
        # keeps a clip whose two floors disagree from oscillating.
        "correction_db": round(-(d1 + d10) / 2.0, 2),
        "tolerance_db": IMPOSTOR_FLOOR_TOL_DB,
        "within_tolerance": bool(max(abs(d1), abs(d10)) <= IMPOSTOR_FLOOR_TOL_DB),
    }


def prepare_tier_b_reference(
    cell: Cell,
    clean_ref: Path,
    parent_ref: Reference | None,
    gain_db: float,
    refs_dir: Path,
) -> tuple[dict | None, str]:
    """H1 Tier B: rebuild this impostor's clone reference with the parents' room.

    Returns (detail, problem). The room tone comes from the ACCEPTED parent
    reference of the matching gender; the resulting reference goes through the
    SAME synthetic-reference contract and the SAME QC as every other reference.
    """
    if parent_ref is None or parent_ref.wav is None:
        return None, (
            "no accepted parent reference of matching gender to measure room "
            "tone from"
        )
    if not clean_ref.is_file():
        return None, "synthetic impostor reference missing: %s" % clean_ref.name
    out = refs_dir / ("impostor_tierb_%s_%s.wav" % (cell.voice, cell.page))
    try:
        detail = mix_room_tone_reference(clean_ref, parent_ref.wav, gain_db, out)
        text = IMPOSTOR_REF_TEXT_SOURCE.read_text(encoding="utf-8").strip()
        assert_synthetic_reference(out, expect_text=text)
        ref = Reference(
            voice=cell.voice,
            take="tierb_%s" % cell.page,
            source=out,
            capture=False,
        )
        qc_reference(ref, refs_dir)
    except Abort as exc:
        return None, str(exc)
    if not ref.ok:
        return None, "; ".join(ref.hard_fail + ref.pregate_fail)
    detail["room_tone_from"] = "%s/%s (%s)" % (
        parent_ref.voice, parent_ref.take, parent_ref.source.name,
    )
    detail["reference_duration_sec"] = round(ref.duration_s, 2)
    cell.ref = ref
    return detail, ""


def candidate_coverage_problems(
    clip_rows: list[dict], declared_voices, pages
) -> list[str]:
    """H4: every DECLARED parent voice must have a candidate clip on every page.

    The GO bar is stated per candidate voice and the panel scores identity
    against the parent the listener knows, so a set that carries candidates for
    one parent and not the other cannot answer the question the spike asks --
    yet nothing stopped such a set from being packaged. The check runs against
    the voices the PROTOCOL declares, not against the voices that happened to
    have a usable reference, so a run cannot pass by declaring less.
    """
    problems: list[str] = []
    for voice in declared_voices:
        mine = [
            r
            for r in clip_rows
            if r.get("anchor_role") == ROLE_CANDIDATE and r.get("voice") == voice
        ]
        if not mine:
            problems.append(
                "declared parent voice %r has NO candidate clip in the panel. "
                "The GO bar is stated per candidate voice, so a panel missing "
                "one parent cannot return a verdict about that parent -- and "
                "averaging over the parent who IS present would report a "
                "family-wide result measured on half the family." % voice
            )
            continue
        for pid in pages:
            if not any(r.get("page") == pid for r in mine):
                problems.append(
                    "declared parent voice %r has no candidate clip for frozen "
                    "page %s (has: %s). Gate 4's subtraction is page-matched, so "
                    "a missing page leaves that voice's impostor comparison "
                    "unmatched."
                    % (voice, pid, ", ".join(sorted({str(r.get("page")) for r in mine})))
                )
    return problems


def keep_clip(cell: Cell, work_dir: Path, channel: dict | None) -> dict:
    """Snapshot a clip that PASSED the text gate but missed the channel match.

    A Tier-B retry re-renders, and a re-render is an independent draw that can
    fail the text gate. Without this the loop could trade a text-valid clip for
    nothing and lose the false-accept control entirely, turning an honest
    "Tier C" into a failed run.
    """
    assert cell.clip is not None
    work_dir.mkdir(parents=True, exist_ok=True)
    dst = work_dir / (cell.label + ".keep.wav")
    shutil.copyfile(str(cell.clip), str(dst))
    return {
        "path": dst,
        "attempt": cell.attempts,
        "wer": cell.wer,
        "wer_digest": cell.wer_digest,
        "wer_checks": dict(cell.wer_checks),
        "wer_gate": cell.wer_gate,
        "wer_gated": cell.wer_gated,
        "transcript": cell.transcript,
        "audio_s": cell.audio_s,
        "rtf": cell.rtf,
        "render_s": cell.render_s,
        "channel": channel,
        "tier_b": cell.tier_b,
    }


def restore_clip(cell: Cell, snap: dict, src_dir: Path) -> None:
    """Put a kept clip back, byte for byte, with the verdict it earned.

    The copy is byte-identical, so ``wer_digest`` still matches the file and the
    manifest's R3 re-check still writes wer_gated=true for the RIGHT reason.
    """
    clip = src_dir / (cell.label + ".wav")
    shutil.copyfile(str(snap["path"]), str(clip))
    cell.clip = clip
    cell.attempts = max(cell.attempts, int(snap["attempt"]))
    cell.wer = snap["wer"]
    cell.wer_digest = snap["wer_digest"]
    cell.wer_checks = dict(snap["wer_checks"])
    cell.wer_gate = snap["wer_gate"]
    cell.wer_gated = snap["wer_gated"]
    cell.transcript = snap["transcript"]
    cell.audio_s = snap["audio_s"]
    cell.rtf = snap["rtf"]
    cell.render_s = snap["render_s"]
    cell.channel_match = snap["channel"]
    cell.tier_b = snap["tier_b"]
    cell.status = "OK"


# ---------------------------------------------------------------------------
# Blind packaging seam (owned by scripts/storytime_spike2_blind.py)
# ---------------------------------------------------------------------------
def load_blind_module():
    path = REPO / "scripts" / "storytime_spike2_blind.py"
    if not path.is_file():
        return None, "module not found: %s" % path
    spec = importlib.util.spec_from_file_location("storytime_spike2_blind", path)
    if spec is None or spec.loader is None:
        return None, "cannot load %s" % path
    module = importlib.util.module_from_spec(spec)
    # Register BEFORE exec: dataclasses resolves sys.modules[cls.__module__]
    # while processing a decorated class, and an unregistered module makes
    # @dataclass raise "NoneType object has no attribute __dict__".
    sys.modules.setdefault(spec.name, module)
    try:
        spec.loader.exec_module(module)
    except Exception as exc:  # noqa: BLE001 -- report, never guess
        sys.modules.pop(spec.name, None)
        return None, "import failed: %s: %s" % (type(exc).__name__, exc)
    fn = getattr(module, "build_blind_set", None)
    if not callable(fn):
        return None, "%s exposes no build_blind_set(render_dir, out_dir)" % path.name
    # Producer -> consumer contract check (code-quality.md section 1): this
    # driver emits an anchor_impostor role. If the packager cannot attribute
    # it, EVERY render in this run is wasted -- so find out before rendering,
    # not after.
    valid = getattr(module, "VALID_ROLES", None)
    if valid is not None:
        unsupported = [r for r in EMITTED_ROLES if r not in tuple(valid)]
        if unsupported:
            return None, (
                "blind packager rejects role(s) this driver emits: %s "
                "(its VALID_ROLES = %s). The impostor anchor is a required "
                "false-accept control, so a packager that cannot label it "
                "cannot package this panel."
                % (", ".join(unsupported), ", ".join(tuple(valid)))
            )
    # Same discipline for the stand-in flag: the two sides must agree on the
    # exact key or the packager's refusal silently stops firing.
    standin_key = getattr(module, "STANDIN_KEY", None)
    if standin_key is not None and str(standin_key) != STANDIN_MANIFEST_KEY:
        return None, (
            "blind packager reads the stand-in flag as %r but this driver writes "
            "%r -- the refusal that keeps a stand-in out of a real panel would "
            "never fire" % (standin_key, STANDIN_MANIFEST_KEY)
        )
    return fn, ""


# ---------------------------------------------------------------------------
# Reporting
# ---------------------------------------------------------------------------
def tier_derivation_lines(detail: dict) -> list[str]:
    """Z2(b): the tier derivation as numbers, not as a bare letter.

    Printed on every run and stored in both the manifest and the run report, so
    "Tier C" is always accompanied by which clip missed, by how much, against
    which candidates, on which statistic.
    """
    if not isinstance(detail, dict):
        return []
    per_clip = detail.get("per_clip") or []
    lines = [
        "tier derivation: gating statistic = %s floor (between-phrase CHANNEL); "
        "tolerance %.1f dB; worst p1 %s dB  [p10 worst %s dB -- DIAGNOSTIC "
        "ONLY, never gated]"
        % (
            detail.get("gating_statistic", TIER_GATING_STATISTIC),
            float(detail.get("tolerance_db") or IMPOSTOR_FLOOR_TOL_DB),
            detail.get("worst_delta_p1_db"),
            detail.get("worst_delta_p10_db"),
        )
    ]
    if not per_clip:
        return lines
    lines.append(
        "  %-38s %-8s %-8s %-8s %-8s %s"
        % ("impostor clip", "imp p1", "cand p1", "d p1", "d p10", "basis")
    )
    for row in per_clip:
        lines.append(
            "  %-38s %-8s %-8s %-8s %-8s %s (n=%s)"
            % (
                row.get("file"),
                row.get("impostor_p1_dbfs"),
                row.get("candidate_median_p1_dbfs"),
                row.get("delta_p1_db"),
                row.get("delta_p10_db"),
                row.get("basis"),
                row.get("n_matched_candidates"),
            )
        )
    return lines


def print_table(rows: list[tuple[str, ...]], header: tuple[str, ...]) -> None:
    widths = [len(h) for h in header]
    for row in rows:
        for i, val in enumerate(row):
            widths[i] = max(widths[i], len(val))
    print("  " + "  ".join(h.ljust(widths[i]) for i, h in enumerate(header)))
    print("  " + "  ".join("-" * w for w in widths))
    for row in rows:
        print("  " + "  ".join(val.ljust(widths[i]) for i, val in enumerate(row)))


def banner(text: str) -> None:
    print("")
    print("== " + text)


TABLE_HEADER = (
    "voice", "engine", "page", "role", "rtf", "audio_s", "wer", "status",
    "output / reason",
)


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------
def build_arg_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(
        prog="storytime_spike2.py",
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    ap.add_argument(
        "--dry-run",
        action="store_true",
        help="validate inputs, print the plan matrix, render nothing",
    )
    ap.add_argument(
        "--self-test",
        action="store_true",
        help="run the whole matrix against data/storytime/reference-synthetic/ "
        "(wiring proof only -- output is stamped NOT-AN-AUDITION)",
    )
    ap.add_argument(
        "--engines", default="", help="comma-separated subset of: " + ",".join(ENGINES)
    )
    ap.add_argument(
        "--timeout",
        type=int,
        default=1800,
        help="per-cell render timeout in seconds (default 1800)",
    )
    ap.add_argument(
        "--skip-blind",
        action="store_true",
        help="render only; do not build the blinded listening set",
    )
    ap.add_argument(
        "--seed",
        type=int,
        default=None,
        help="explicit blinding seed, recorded in the manifest and used by the "
        "blind packager (default: the packager's own fixed seed). Never "
        "wall-clock.",
    )
    ap.add_argument(
        "--verify-manifest",
        metavar="SRC_DIR",
        default="",
        help="R1: re-check an already-written manifest against the BYTES on "
        "disk -- per-clip sha256, the run seal, and the impostor tier "
        "re-derived from re-measured noise floors. Exits 2 on any mismatch.",
    )
    ap.add_argument(
        "--calibrate-capture-wer",
        metavar="AUDIO",
        default="",
        help="R5: run ONE throwaway human read of a frozen page through the "
        "EXACT text gate (decode -> loudnorm -> shipped faster-whisper -> WER) "
        "and print the observed WER, so the capture threshold can be set from "
        "data instead of guessed. Repeat on a few reads.",
    )
    ap.add_argument(
        "--calibrate-page",
        choices=list(PAGE_IDS),
        default=PAGE_IDS[0],
        help="which frozen page --calibrate-capture-wer's audio reads "
        "(default %s)" % PAGE_IDS[0],
    )
    ap.add_argument(
        "--write-calibration",
        action="store_true",
        help="with --calibrate-capture-wer, RECORD the observed read in %s and "
        "propose max_wer = worst observed x %.1f. Until this exists, capture "
        "clips are gated on the structural checks only and their WER is printed "
        "as UNCALIBRATED." % (CAPTURE_WER_CALIBRATION.name, CAPTURE_WER_MARGIN),
    )
    ap.epilog = USAGE_EPILOG
    return ap


USAGE_EPILOG = r"""
RUN IT WITH THE PROJECT VENV INTERPRETER DIRECTLY (PowerShell):

  .venv\Scripts\python.exe scripts\storytime_spike2.py --self-test --engines chatterbox
  .venv\Scripts\python.exe scripts\storytime_spike2.py --dry-run
  .venv\Scripts\python.exe scripts\storytime_spike2.py

R6: do NOT use `uv run`. It re-syncs the project env, and a bare sync STRIPS the
optional extras -- that pulls kokoro-onnx out from under a running spike and
kills every KOKORO anchor, which is the clip Gate 1 and Gate 2 are measured
against. If the extras are already gone, restore BOTH in ONE command (a
single-extra sync strips the other):

  uv sync --extra image_gen --extra tts

Integrity checks (both read only the bytes on disk):

  $py = ".venv\Scripts\python.exe"
  & $py scripts\storytime_spike2.py --verify-manifest data\storytime\spike2\audition\src
  & $py scripts\storytime_spike2.py --calibrate-capture-wer <read>.m4a --calibrate-page p1
"""


FALLBACK_SEED = 20260830


def blind_default_seed() -> int:
    """The blind packager's own fixed seed, so both sides record the same one."""
    module = sys.modules.get("storytime_spike2_blind")
    value = getattr(module, "DEFAULT_SEED", None) if module is not None else None
    try:
        return int(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return FALLBACK_SEED


def run_verify_manifest(src_dir: Path) -> int:
    print("toybox storytime spike 2 -- manifest integrity check (R1)")
    print("  dir: %s" % src_dir)
    problems = verify_manifest(src_dir)
    if problems:
        print("")
        print("  FAILED (%d problem(s)):" % len(problems))
        for item in problems:
            print("    - %s" % item)
        print("")
        print("  A manifest that does not match its own bytes cannot attribute a "
              "panel. Re-render; do NOT hand-repair.")
        return 2
    print("  OK: every clip's sha256 matches its bytes; the %s seal matches the "
          "attributions AND the decision-bearing top-level fields (%s); every "
          "row carries the text gate's own wer_gated/wer_checks results; and "
          "the impostor tier re-derives from the audio."
          % (SEAL_VERSION, ", ".join(SEAL_TOPLEVEL_FIELDS)))
    return 0


def run_calibrate_capture_wer(args) -> int:
    """R5: measure the text gate on ONE real human read. Records nothing unless
    --write-calibration is passed, and never invents a threshold."""
    audio = Path(args.calibrate_capture_wer)
    pid = args.calibrate_page
    print("toybox storytime spike 2 -- capture-WER calibration (R5)")
    print("  audio: %s" % audio)
    print("  page : %s (%d words)" % (pid, len(PAGE_TEXTS[pid].split())))
    if not audio.is_file():
        print("ABORT: no such file: %s" % audio, file=sys.stderr)
        return 2
    if ffmpeg_path() is None:
        print("ABORT: ffmpeg is required to run the real gate path.", file=sys.stderr)
        return 2
    work = SPIKE / "calibration"
    work.mkdir(parents=True, exist_ok=True)
    clip = work / ("calib_%s.wav" % audio.stem)
    try:
        # The EXACT production path a HUMAN ceiling anchor takes: decode to the
        # wire shape, EBU R128 normalize, strip metadata. Anything less measures
        # a different signal than the one the gate will see.
        decode_to_pcm16(audio, clip, OUT_SR, af=LOUDNORM)
        assert_production_shape(clip)
    except Abort as exc:
        print("ABORT: %s" % exc, file=sys.stderr)
        return 2
    transcriber = Transcriber(work)
    try:
        text, conf = transcriber.text_of(clip)
    except Exception as exc:  # noqa: BLE001 -- report exactly, never guess
        print("ABORT: transcription failed: %s: %s" % (type(exc).__name__, exc),
              file=sys.stderr)
        return 2
    finally:
        transcriber.close()
    ref_words = norm_words(PAGE_TEXTS[pid])
    hyp_words = norm_words(text)
    wer = word_error_rate(ref_words, hyp_words)
    checks = text_checks(ref_words, hyp_words)
    print("")
    print("  observed WER          : %.4f   (render-clip threshold is %.2f)"
          % (wer, MAX_CELL_WER))
    print("  words                 : %d heard / %d in the page"
          % (len(hyp_words), len(ref_words)))
    print("  asr confidence        : %.2f" % conf)
    print("  repeated %d-gram      : %s"
          % (REPEAT_NGRAM, "YES" if checks["repeat_ngram"] else "no"))
    print("  longest unmatched span: %d words (flags at >= %d)"
          % (checks["_span_words"], UNMATCHED_SPAN_WORDS))
    print("")
    if not args.write_calibration:
        print("  Nothing was recorded. Run this on a few throwaway reads, then")
        print("  re-run the worst one with --write-calibration to set the")
        print("  capture threshold from data. Until a record exists, capture")
        print("  clips are gated on the structural checks ONLY and their WER is")
        print("  printed as UNCALIBRATED on every run.")
        return 0

    doc: dict = {}
    if CAPTURE_WER_CALIBRATION.is_file():
        try:
            loaded = json.loads(CAPTURE_WER_CALIBRATION.read_text(encoding="utf-8"))
            if isinstance(loaded, dict):
                doc = loaded
        except (OSError, ValueError):
            doc = {}
    observed = doc.get("observed")
    if not isinstance(observed, list):
        observed = []
    observed.append(
        {
            "file": audio.name,
            "page": pid,
            "wer": round(wer, 4),
            "asr_confidence": round(conf, 3),
            "longest_unmatched_span_words": checks["_span_words"],
            "utc": time.strftime("%Y-%m-%dT%H-%M-%SZ", time.gmtime()),
        }
    )
    worst = max(float(o.get("wer", 0.0)) for o in observed)
    threshold = min(0.95, round(worst * CAPTURE_WER_MARGIN, 3))
    doc = {
        "note": (
            "Measured WER of REAL human reads of the frozen pages through the "
            "production gate path. max_wer = worst observed x %.1f. This is the "
            "ONLY thing that lets the driver gate a capture-sourced clip on WER; "
            "delete this file to go back to structural checks only."
            % CAPTURE_WER_MARGIN
        ),
        "margin": CAPTURE_WER_MARGIN,
        "worst_observed_wer": round(worst, 4),
        "max_wer": threshold,
        "recorded_utc": time.strftime("%Y-%m-%dT%H-%M-%SZ", time.gmtime()),
        "observed": observed,
    }
    CAPTURE_WER_CALIBRATION.parent.mkdir(parents=True, exist_ok=True)
    CAPTURE_WER_CALIBRATION.write_text(json.dumps(doc, indent=2), encoding="utf-8")
    print("  RECORDED %s" % CAPTURE_WER_CALIBRATION)
    print("  worst observed %.4f over %d read(s) -> capture max_wer %.3f"
          % (worst, len(observed), threshold))
    return 0


def main(argv: list[str] | None = None) -> int:  # noqa: PLR0911,PLR0912,PLR0915
    args = build_arg_parser().parse_args(argv)
    if args.verify_manifest:
        return run_verify_manifest(Path(args.verify_manifest).resolve())
    if args.calibrate_capture_wer:
        return run_calibrate_capture_wer(args)
    self_test = bool(args.self_test)

    root = SPIKE / ("selftest" if self_test else "audition")
    renders_dir = (root / "renders") if self_test else (SPIKE / "renders")
    src_dir = root / "src"
    work_dir = root / "work"
    refs_dir = root / "refs"

    if args.engines.strip():
        wanted = [e.strip() for e in args.engines.split(",") if e.strip()]
        unknown = [e for e in wanted if e not in ENGINES]
        if unknown:
            print("ABORT: unknown engine(s): %s" % ", ".join(unknown), file=sys.stderr)
            return 2
    else:
        wanted = list(ENGINES)

    print("toybox storytime spike 2 -- voice-clone audition render driver")
    print("protocol: %s" % PROTOCOL_DOC)
    print(
        "mode:     %s%s"
        % (
            "SELF-TEST (synthetic references)"
            if self_test
            else "AUDITION (parent recordings)",
            "  [DRY RUN]" if args.dry_run else "",
        )
    )
    print("repo:     %s" % REPO)
    if self_test:
        print("")
        print("  !! SELF-TEST IS NOT AN AUDITION. The references AND the human")
        print("     ceiling clips are Kokoro renders, not people. Every stand-in is")
        print("     stamped selftest_standin in the manifest and a real run refuses")
        print("     to start if one is present.")
        print("     Output lands under %s and is stamped %s." % (root, SELFTEST_MARKER))

    blockers: list[str] = []
    ledger_run: dict | None = None
    ledger_ref_digest = ""
    # Z4: always-on status line. Absent/unreadable is an ABORT in audition mode,
    # never a silent pass.
    try:
        known_standins, standin_note = load_standin_hashes(self_test)
    except Abort as exc:
        print("")
        print("ABORT: %s" % exc, file=sys.stderr)
        return 2
    print("")
    print("  stand-in guard: %s" % standin_note)
    # R2(a): every byte sequence a "recording" may not be. Computed at run time
    # over the whole shipped reference dir -- never a hardcoded list.
    try:
        forbidden = forbidden_reference_digests(known_standins)
        if not self_test:
            scan_raw_for_synthetic(forbidden)
    except Abort as exc:
        print("ABORT: %s" % exc, file=sys.stderr)
        return 2
    # R5: is there a MEASURED WER threshold for microphone captures, or none?
    capture_wer_max, capture_wer_note = load_capture_wer_calibration()

    # D5: a real run refuses to start on a tree carrying self-test artifacts.
    if not self_test:
        try:
            guard_no_standins(root, src_dir)
        except Abort as exc:
            print("ABORT: %s" % exc, file=sys.stderr)
            return 2

    banner("environment")
    ffmpeg = ffmpeg_path()
    if ffmpeg:
        print("  ffmpeg:  %s" % ffmpeg)
    else:
        print("  ffmpeg:  NOT FOUND on PATH")
        blockers.append(
            "ffmpeg missing: reference conversion and the EBU R128 loudness "
            "normalization every clip requires (protocol section 2) have no "
            "in-python equivalent here"
        )
    ffprobe = ffprobe_path()
    if ffprobe:
        print("  ffprobe: %s" % ffprobe)
    else:
        print("  ffprobe: NOT FOUND on PATH")
        blockers.append(
            "ffprobe missing: the blinding assert (no identifying metadata on "
            "any clip) cannot run, and an unproven blinding is not a blinding"
        )
    print("  python:  %s" % sys.version.split()[0])

    engine_specs: list[EngineSpec] = []
    by_label: dict[str, EngineSpec] = {}
    for key in wanted:
        spec = ENGINES[key]
        py = spec.venv_python()
        missing_env = [n for n in spec.required_env if not os.environ.get(n)]
        if py is None:
            state = "NO VENV (expected %s)" % spec.venv_hint()
        elif not spec.script().is_file():
            state = "NO CLI (%s)" % spec.script()
        elif missing_env:
            state = "MISSING ENV %s" % ",".join(missing_env)
        else:
            state = "ready"
        print("  engine %-11s %s" % (spec.key, state))
        if py is not None:
            print("             venv: %s" % py)
        if spec.note:
            print("             note: %s" % spec.note)
        if state != "ready":
            blockers.append("engine %s: %s" % (spec.key, state))
        engine_specs.append(spec)
        by_label[spec.label] = spec
    if len(engine_specs) < len(ENGINES):
        print("  NOTE: running a SUBSET of engines. Protocol section 8 allows GO on")
        print("        one engine, but NO-GO requires BOTH engines to fail. A subset")
        print("        run can never license a NO-GO verdict.")

    # Producer -> consumer contract, checked before a single second of GPU/CPU
    # render time is spent.
    blind_fn, blind_err = load_blind_module()
    print("  blind packager: %s"
          % ("scripts/storytime_spike2_blind.py OK" if blind_fn else blind_err))
    if blind_fn is None and not args.skip_blind:
        blockers.append("blind packager unavailable: %s" % blind_err)
    # ONE seed for the run, recorded in the manifest and handed to the packager
    # so the blinding a key describes is the blinding the manifest declares.
    seed = args.seed if args.seed is not None else blind_default_seed()
    print("  seed: %d (never wall-clock)" % seed)

    print("  normalization: %s" % NORMALIZATION_NOTE)
    print("  capture WER  : %s" % capture_wer_note)
    if capture_wer_max is None:
        print("                 -> HUMAN ceiling clips are gated on the structural")
        print("                    checks only; their WER is REPORTED, not enforced.")
        print("                    Calibrate with --calibrate-capture-wer (see --help).")

    banner("frozen page text (control)")
    try:
        page_files = freeze_pages()
    except Abort as exc:
        print("ABORT: %s" % exc, file=sys.stderr)
        return 2
    for pid in PAGE_IDS:
        print(
            "  %s  %s  sha256:%s  %d words"
            % (pid, page_files[pid], page_sha(pid), len(PAGE_TEXTS[pid].split()))
        )

    banner("text-detector calibration (H2 -- red / green fixtures)")
    try:
        detector_summary, detector_rows = assert_wer_detectors_calibrated()
    except Abort as exc:
        print("ABORT: %s" % exc, file=sys.stderr)
        return 2
    print("  %s" % detector_summary)
    for row in detector_rows:
        if row["expect"] == "caught":
            print(
                "    RED   %-28s wer %.3f  span ref %d / hyp %d  caught by %s"
                % (row["name"], row["wer"], row["ref_span"], row["hyp_span"],
                   ",".join(row["fired"]))
            )
    print("    (%d green fixture(s) classified clean; a single misclassification "
          "ABORTS the run)"
          % sum(1 for r in detector_rows if r["expect"] == "clean"))

    banner("impostor anchor references (D2 -- false-accept control)")
    impostor_refs: dict[str, Reference] = {}
    if args.dry_run:
        for voice_id, kokoro_voice, wav_path in IMPOSTOR_SPECS:
            print(
                "  %-13s %-10s %-26s pages %s  %s"
                % (
                    voice_id,
                    kokoro_voice,
                    wav_path.name,
                    ",".join(IMPOSTOR_PAGES),
                    "present"
                    if wav_path.is_file()
                    else "MISSING (built on the real run)",
                )
            )
        print("  channel match: Tier A uses raw-recordings/%s.* ; otherwise the"
              % "|".join(sorted(IMPOSTOR_HUMAN_STEMS.values())))
        print("    room tone of the ACCEPTED parent reference is mixed into the")
        print("    synthetic reference and the RENDERED floors must land within")
        print("    %.1f dB of the page+gender-matched candidates (Tier B), else"
              % IMPOSTOR_FLOOR_TOL_DB)
        print("    the run declares Tier C and refuses to license a GO.")
    elif ffmpeg:
        try:
            for note in ensure_impostor_references():
                print("  %s" % note)
        except Abort as exc:
            print("ABORT: %s" % exc, file=sys.stderr)
            return 2

    # ---- D1: clear driver-owned outputs before anything is written ---------
    if not args.dry_run:
        banner("clearing previous outputs (D1)")
        try:
            for directory, patterns, strict, label in (
                (src_dir, ("*.wav", "manifest.json"), True, "handoff"),
                # The listening dir is rebuilt every run; a stale opaque clip
                # left here would sit in the panel under a token nobody holds a
                # key for. The KEY dir is NEVER cleared -- a key is the only
                # record of an already-collected session.
                (root / "clips", ("*.wav", "*.txt", "*.md"), False, "listening"),
                (renders_dir, ("*.raw.wav",), False, "raw renders"),
                (work_dir, ("*.wav", "*.txt", "*.json"), False, "work"),
                (refs_dir, ("*.wav", "*.txt"), False, "staged refs"),
            ):
                removed = clear_outputs(directory, patterns, strict)
                print("  %-12s %s: removed %d file(s)"
                      % (label, directory, len(removed)))
        except Abort as exc:
            print("ABORT: %s" % exc, file=sys.stderr)
            return 2

    if not args.dry_run and ffmpeg:
        banner("capture pre-gate calibration (red / green anchors)")
        try:
            print("  %s" % assert_pregate_calibrated(work_dir))
        except Abort as exc:
            print("ABORT: %s" % exc, file=sys.stderr)
            return 2

    banner("reference recordings")
    ceiling_refs: dict[tuple[str, str], Reference] = {}
    human_impostor_voices: set = set()
    impostor_human_takes: dict[str, list[Reference]] = {}
    impostor_synth_refs: dict[str, Reference] = {}
    try:
        refs, problems = discover_references(self_test, forbidden)
        if not self_test:
            # R4: the four HUMAN page reads are references too, and until now
            # they were the only recordings in the run that nothing checked.
            ceiling_refs = discover_ceiling_anchors(forbidden)
            # H1 Tier A: REAL non-family gender-matched impostor takes, if the
            # operator recorded them (impostor_female_take1..3 /
            # impostor_male_take1..3). Every take is QC'd below alongside the
            # parents'; the first that passes becomes the impostor reference.
            # Absent -> the synthetic reference is used and the run must EARN
            # Tier B by channel-matching it. There is no flag either way.
            impostor_human_takes = discover_human_impostors(forbidden)
    except Abort as exc:
        print("ABORT: %s" % exc, file=sys.stderr)
        return 2
    for problem in problems:
        print("  PROBLEM: %s" % problem)
        blockers.append(problem)
    if not refs:
        print("  none found under %s" % (SYNTH_DIR if self_test else RAW_DIR))
        blockers.append("no reference recordings discovered")

    # Impostor references go through the IDENTICAL staging + QC pipeline as the
    # candidate references. Same normalization, same gates -- that is the whole
    # point of a control.
    if ffmpeg:
        for voice_id, _kokoro_voice, wav_path in IMPOSTOR_SPECS:
            takes = impostor_human_takes.get(voice_id) or []
            if takes:
                print(
                    "  %s: %d REAL non-family take(s) found (%s) -- Tier A "
                    "candidate, pending the SAME capture QC the parents' takes "
                    "must pass"
                    % (voice_id, len(takes),
                       ", ".join(t.source.name for t in takes))
                )
            if wav_path.is_file():
                impostor_synth_refs[voice_id] = Reference(
                    voice=voice_id, take="syn", source=wav_path, capture=False
                )
    all_refs = (
        refs
        + list(ceiling_refs.values())
        + [t for takes in impostor_human_takes.values() for t in takes]
        + list(impostor_synth_refs.values())
    )

    if all_refs and ffmpeg:
        for ref in all_refs:
            print("  %s / %s [%s]  <- %s"
                  % (ref.voice, ref.take, ref.kind, ref.source.name))
            try:
                qc_reference(ref, refs_dir)
            except Abort as exc:
                ref.hard_fail.append(str(exc))
            print(
                "    %.1fs (trimmed %.1fs)  peak %.1f dBFS  room tone %.1f dBFS "
                "(p10 %.1f)  rms %.1f dBFS  [%s]"
                % (
                    ref.duration_s,
                    ref.trimmed_s,
                    ref.peak_dbfs,
                    ref.noise_dbfs,
                    ref.noise_p10_dbfs,
                    ref.rms_dbfs,
                    "microphone capture" if ref.capture else "driver-rendered",
                )
            )
            for reason in ref.hard_fail:
                print("    REJECTED (hard): %s" % reason)
            for reason in ref.pregate_fail:
                print("    REJECTED (capture pre-gate, protocol section 8): %s" % reason)
            for reason in ref.pregate_advisory:
                print("    advisory (capture pre-gate does not apply to a "
                      "driver-rendered reference): %s" % reason)
            if ref.ok:
                print("    OK")

    # Z3: physical plausibility of every capture-sourced reference, checked
    # before a single second of render time is spent on it.
    try:
        assert_captures_are_recordings(all_refs)
    except Abort as exc:
        print("")
        print("ABORT: %s" % exc, file=sys.stderr)
        return 2

    # H1: Tier A wins when a REAL gender-matched non-family take passes the same
    # QC the parents' takes must pass. Otherwise the synthetic reference is used
    # and the run has to EARN Tier B below by channel-matching it -- or declare
    # Tier C and refuse to license a GO.
    for voice_id, _kokoro_voice, _wav_path in IMPOSTOR_SPECS:
        usable = [t for t in impostor_human_takes.get(voice_id, []) if t.ok]
        if usable:
            impostor_refs[voice_id] = usable[0]
            human_impostor_voices.add(voice_id)
            print(
                "  %s: TIER A -- cloning from the REAL non-family capture %s"
                % (voice_id, usable[0].source.name)
            )
            continue
        if impostor_human_takes.get(voice_id):
            print(
                "  %s: every Tier-A take failed capture QC; falling back to the "
                "synthetic reference plus Tier-B channel matching" % voice_id
            )
        syn = impostor_synth_refs.get(voice_id)
        if syn is not None:
            impostor_refs[voice_id] = syn

    for voice_id, ref in list(impostor_refs.items()):
        if not ref.ok:
            print("ABORT: impostor reference %s failed the SAME gates the candidate "
                  "references must pass; a control that is not protocol-shaped "
                  "controls nothing." % voice_id, file=sys.stderr)
            return 2

    # R2(b): three takes must be three DISTINCT recordings.
    if ffmpeg:
        try:
            for note in assert_takes_distinct(refs):
                print("  distinct takes: %s" % note)
        except Abort as exc:
            print("ABORT: %s" % exc, file=sys.stderr)
            return 2

    # R4: a ceiling anchor that fails capture QC is a BLOCKER, not a silent pass.
    # The HUMAN clips set the ceiling of the identity axis; a clipped or noisy
    # one silently lowers the very number Gate 2 and Gate 3 are measured against.
    for (voice, pid), ref in sorted(ceiling_refs.items()):
        if not ref.ok:
            reasons = "; ".join(ref.hard_fail + ref.pregate_fail)
            blockers.append(
                "HUMAN ceiling anchor %s failed capture QC: %s"
                % (HUMAN_ANCHOR_STEMS[(voice, pid)], reasons)
            )

    usable = [r for r in refs if r.ok]
    primary: dict[str, Reference] = {}
    for ref in usable:
        primary.setdefault(ref.voice, ref)
    for voice in VOICES:
        if voice not in primary:
            blockers.append("voice %s has no usable reference take" % voice)
        else:
            spares = [
                r.take
                for r in usable
                if r.voice == voice and r.take != primary[voice].take
            ]
            print(
                "  reference for %-3s = %s%s"
                % (
                    voice,
                    primary[voice].take,
                    ("   (take-swap spares: %s)" % ", ".join(spares)) if spares else "",
                )
            )

    transcriber = Transcriber(work_dir)
    try:
        # R2(c): the held-out check needs a transcript of EVERY discovered take,
        # in EVERY mode including --dry-run. This is validation, not rendering,
        # and a dry run that says "clear to proceed" without it is exactly the
        # false green this round is closing. A take that failed the capture
        # pre-gate is transcribed too: it is still evidence about what the
        # parents recorded.
        if refs and ffmpeg:
            banner("transcribing references (shipped faster-whisper, CPU)")
            try:
                fails = transcribe_references(
                    [r for r in refs if r.wav is not None], transcriber
                )
            except Exception as exc:  # noqa: BLE001 -- report exactly, never guess
                print("  TRANSCRIBE FAILED: %s: %s" % (type(exc).__name__, exc))
                fails = ["%s: %s" % (type(exc).__name__, exc)]
            for item in fails:
                blockers.append(
                    "reference transcription failed (%s). Without it the held-out "
                    "check (R2c) cannot prove the clone reference does not read a "
                    "frozen page, and an unproven hold-out is not a hold-out."
                    % item
                )
            if not fails:
                banner("held-out check (R2c -- pages must NOT be in the takes)")
                try:
                    for note in assert_takes_held_out(refs):
                        print("  %s" % note)
                except Abort as exc:
                    print("ABORT: %s" % exc, file=sys.stderr)
                    return 2

        # ---- plan matrix ---------------------------------------------------
        cells: list[Cell] = []
        for voice in VOICES:
            for spec in engine_specs:
                for pid in PAGE_IDS:
                    cell = Cell(
                        kind="candidate",
                        engine=spec.label,
                        voice=voice,
                        page=pid,
                        label="%s_%s_%s" % (spec.label, voice, pid),
                        role=ROLE_CANDIDATE,
                        ref=primary.get(voice),
                    )
                    if cell.ref is None:
                        cell.status = "FAILED"
                        cell.reason = "no usable reference take for %s" % voice
                    cells.append(cell)

        # D2: the impostor anchor. SAME engine, SAME frozen page, SAME
        # normalization as the candidates -- only the clone reference differs,
        # and it is a non-family voice of the same gender as the cells it
        # controls for.
        impostor_spec = by_label.get(ENGINES[IMPOSTOR_ENGINE].label)
        for voice_id, _kokoro_voice, _wav_path in IMPOSTOR_SPECS:
            for page in IMPOSTOR_PAGES:
                cell = Cell(
                    kind="anchor",
                    engine=ENGINES[IMPOSTOR_ENGINE].label,
                    voice=voice_id,
                    page=page,
                    label="%s_%s_%s"
                    % (ENGINES[IMPOSTOR_ENGINE].label, voice_id, page),
                    role=ROLE_IMPOSTOR,
                    ref=impostor_refs.get(voice_id),
                )
                if impostor_spec is None:
                    cell.status = "FAILED"
                    cell.reason = (
                        "the impostor anchor is rendered by %s; this run "
                        "selected engines %s. Without the impostor there is no "
                        "false-accept control and the identity axis is "
                        "unfalsifiable." % (IMPOSTOR_ENGINE, ",".join(wanted))
                    )
                elif cell.ref is None:
                    cell.status = "FAILED"
                    cell.reason = (
                        "impostor reference not staged: %s is absent or did not "
                        "pass the reference gates. A real (non --dry-run) run "
                        "builds it with production Kokoro." % _wav_path.name
                    )
                cells.append(cell)

        for pid in PAGE_IDS:
            cells.append(
                Cell(kind="anchor", engine="kokoro", voice="anchor", page=pid,
                     label="kokoro_%s" % pid, role=ROLE_GOOD)
            )
        for pid in PAGE_IDS:
            cells.append(
                Cell(kind="anchor", engine="lofi", voice="anchor", page=pid,
                     label="lofi_%s" % pid, role=ROLE_GARBAGE)
            )
        for voice in VOICES:
            for pid in PAGE_IDS:
                cell = Cell(
                    kind="anchor", engine="human", voice=voice, page=pid,
                    label="human_%s_%s" % (voice, pid), role=ROLE_GOOD,
                )
                if self_test:
                    # D5: a clearly-stamped Kokoro stand-in so the WHOLE
                    # pipeline (including blind packaging) runs in --self-test.
                    cell.standin = True
                    cell.kokoro_voice = SELFTEST_HUMAN_VOICES[voice]
                else:
                    # R4: this cell now comes from a QC'd Reference, discovered
                    # and gated with the takes, instead of a bare is_file()
                    # probe that checked nothing about the audio.
                    stem = HUMAN_ANCHOR_STEMS[(voice, pid)]
                    anchor_ref = ceiling_refs.get((voice, pid))
                    cell.source = SOURCE_CAPTURE
                    if anchor_ref is None:
                        cell.status = "FAILED"
                        cell.reason = (
                            "missing %s.{wav,m4a,mp3} -- protocol section 3 needs "
                            "each parent to read the frozen page as the held-out "
                            "HUMAN anchor; without it the panel is VOID" % stem
                        )
                    elif not anchor_ref.ok:
                        cell.status = "FAILED"
                        cell.reason = (
                            "%s failed the capture pre-gate: %s. The HUMAN clips "
                            "set the ceiling of the identity axis; a clipped or "
                            "noisy one lowers the number Gate 2 and Gate 3 are "
                            "measured against."
                            % (
                                stem,
                                "; ".join(
                                    anchor_ref.hard_fail + anchor_ref.pregate_fail
                                ),
                            )
                        )
                    else:
                        cell.ref = anchor_ref
                        cell.raw_out = anchor_ref.source
                cells.append(cell)

        banner("plan matrix (%d cells)" % len(cells))
        print_table([c.row() for c in cells], TABLE_HEADER)

        if args.dry_run:
            banner("dry run summary")
            planned = [c for c in cells if c.status == "PLANNED"]
            print("  renderable now: %d / %d cells" % (len(planned), len(cells)))
            for cell in cells:
                if cell.status in ("FAILED", "SKIPPED"):
                    blockers.append("%s: %s" % (cell.label, cell.reason))
            if blockers:
                print("")
                print("  BLOCKERS (%d):" % len(blockers))
                for item in blockers:
                    print("    - %s" % item)
                print("")
                print("  Nothing was rendered. Fix the blockers, then re-run --dry-run.")
                return 3
            print("  no blockers; the audition run is clear to proceed.")
            return 0

        if ffmpeg is None or ffprobe is None:
            print("")
            print("ABORT: ffmpeg AND ffprobe are both required to render an "
                  "audition set.", file=sys.stderr)
            return 2

        # Z2(c): reserve this run's number BEFORE anything is rendered, so a run
        # abandoned the moment its tier comes out C still leaves a row.
        try:
            ledger_ref_digest = reference_set_digest(all_refs)
            ledger_run = ledger_open_run(
                ledger_ref_digest,
                "self-test" if self_test else "audition",
                seed,
                len(all_refs),
            )
        except Abort as exc:
            print("")
            print("ABORT: %s" % exc, file=sys.stderr)
            return 2
        banner("audition run count (Z2 -- re-rolls are legible, not blocked)")
        for line in ledger_banner_lines(ledger_run):
            print("  %s" % line)

        # ---- render --------------------------------------------------------
        renders_dir.mkdir(parents=True, exist_ok=True)
        src_dir.mkdir(parents=True, exist_ok=True)
        if self_test:
            (root / SELFTEST_MARKER).write_text(
                "These clips came from scripts/storytime_spike2.py --self-test.\n"
                "The references AND the human ceiling clips are synthetic Kokoro\n"
                "renders, not parent recordings. This tree proves WIRING ONLY. It\n"
                "is not an audition set and no clone-quality verdict may be drawn\n"
                "from it. Every stand-in clip is stamped selftest_standin:true in\n"
                "src/manifest.json and a non-self-test run aborts if it finds one.\n",
                encoding="utf-8",
            )

        banner("rendering + text gate (H3 -- bounded per-cell retry)")
        print("  retry policy: up to %d attempt(s) for any clip THIS DRIVER can"
              % MAX_CELL_ATTEMPTS)
        print("    re-render, %d for an impostor (whose attempt may be spent on"
              % IMPOSTOR_MAX_ATTEMPTS)
        print("    the text gate OR on the Tier-B channel match), and exactly 1")
        print("    for a microphone capture, which cannot be re-rolled. The")
        print("    FIRST passing attempt is kept, a failing clip is NEVER kept,")
        print("    every attempt is logged with its measured WER, and the")
        print("    attempt count is written per clip in the manifest so a cell")
        print("    that needed three tries is visible rather than laundered.")
        print("  RENDER-sourced clips are gated on: WER <= %.2f, no %d-gram said"
              % (MAX_CELL_WER, REPEAT_NGRAM))
        print("    more often than the page says it, no %d-%d gram short repeat"
              % (SHORT_REPEAT_NS[0], SHORT_REPEAT_NS[-1]))
        print("    (adjacent, or looped in the final %d words), and no unmatched"
              % TAIL_WINDOW_WORDS)
        print("    span >= %d words in either direction." % UNMATCHED_SPAN_WORDS)
        if capture_wer_max is None:
            print("  CAPTURE-sourced clips (the HUMAN ceiling anchors): WER is")
            print("    MEASURED AND REPORTED BUT NOT GATED. %s" % capture_wer_note)
            print("    They are gated on the structural checks only -- those are")
            print("    properties of the alignment, not of the channel, so they")
            print("    hold on a phone recording. R5: a capture WER is not a pass.")
        else:
            print("  CAPTURE-sourced clips: %s" % capture_wer_note)
        print("  the LOFI anchor is measured but NOT gated: it is a deterministic")
        print("  ffmpeg degradation of an already-gated kokoro clip, so an ASR")
        print("  miss there measures whisper's bitcrush robustness, not fidelity.")

        attempt_rows: list[dict] = []
        tier_b_rows: list[dict] = []
        impostor_gain: dict[str, float] = {}
        impostor_clean_ref = {
            voice_id: wav_path for voice_id, _kv, wav_path in IMPOSTOR_SPECS
        }

        for cell in cells:
            if cell.status in ("FAILED", "SKIPPED"):
                print("  %-30s %s: %s" % (cell.label, cell.status, cell.reason))
                continue
            if cell.role == ROLE_IMPOSTOR:
                budget = IMPOSTOR_MAX_ATTEMPTS
            elif cell.source == SOURCE_RENDER and cell.engine != "lofi":
                budget = MAX_CELL_ATTEMPTS
            else:
                budget = 1
            # H1: an impostor cloned from a REAL same-room human (Tier A) is
            # already on the candidates' channel and must not be re-mixed.
            tier_b_wanted = (
                cell.role == ROLE_IMPOSTOR
                and cell.voice not in human_impostor_voices
            )
            print("  %-30s ..." % cell.label, flush=True)
            keeper: dict | None = None
            for attempt in range(1, budget + 1):
                cell.attempts = attempt
                if tier_b_wanted:
                    gain = impostor_gain.get(cell.voice, 0.0)
                    parent = primary.get(
                        IMPOSTOR_ROOM_TONE_SOURCE.get(cell.voice, "")
                    )
                    detail, problem = prepare_tier_b_reference(
                        cell,
                        impostor_clean_ref.get(cell.voice, SYNTH_DIR / "missing.wav"),
                        parent,
                        gain,
                        refs_dir,
                    )
                    if detail is None:
                        print("    attempt %d/%d  Tier-B channel match "
                              "UNAVAILABLE: %s" % (attempt, budget, problem))
                        print("      -> rendering from the CLEAN synthetic "
                              "reference; the tier will be derived from the "
                              "measured floors and will be C unless they happen "
                              "to match.")
                        tier_b_wanted = False
                    else:
                        cell.tier_b = detail
                        row = {"clip": cell.label, "attempt": attempt}
                        row.update(detail)
                        tier_b_rows.append(row)
                        print(
                            "    attempt %d/%d  room tone from %s: %s bed at "
                            "%.1f dBFS %+0.1f dB (%d quiet frame(s), %.2f s) -> "
                            "reference p1 %.1f / p10 %.1f dBFS"
                            % (
                                attempt, budget, detail["room_tone_from"],
                                "spectrum-shaped"
                                if detail["spectrum_shaped"] else "FLAT-SPECTRUM",
                                detail["bed_rms_dbfs"], detail["bed_gain_db"],
                                detail["quiet_frames"], detail["quiet_sec"],
                                detail["mixed_p1_dbfs"], detail["mixed_p10_dbfs"],
                            )
                        )
                try:
                    render_and_normalize(
                        cell, cells, by_label, page_files, renders_dir, src_dir,
                        args.timeout,
                    )
                except Abort as exc:
                    print("")
                    print("ABORT: %s" % exc, file=sys.stderr)
                    return 2
                if cell.status == "OK":
                    verdict, problems_txt, note = gate_cell_text(
                        cell, transcriber, capture_wer_max
                    )
                else:
                    verdict, problems_txt, note = "FAILED", [cell.reason], ""

                chan = None
                retry_reason = ""
                if cell.status == "OK" and cell.role == ROLE_IMPOSTOR:
                    chan = channel_match(cell, cells)
                    cell.channel_match = chan
                    if chan is None:
                        note += "  | channel match: NO candidate clip to compare"
                    else:
                        note += "  | channel p1 %+0.1f p10 %+0.1f (worst %.1f dB " \
                                "vs %s, tol %.1f)" % (
                                    chan["delta_p1_db"], chan["delta_p10_db"],
                                    chan["worst_delta_db"], chan["basis"],
                                    IMPOSTOR_FLOOR_TOL_DB,
                                )
                        if not chan["within_tolerance"] and attempt < budget \
                                and tier_b_wanted:
                            # Keep the CLOSEST text-valid attempt, not the most
                            # recent: a later draw can be worse, and the panel
                            # should get the best channel match this budget
                            # actually found.
                            if keeper is None or not keeper["channel"] or (
                                chan["worst_delta_db"]
                                < keeper["channel"]["worst_delta_db"]
                            ):
                                keeper = keep_clip(cell, work_dir, chan)
                            new_gain = impostor_gain.get(cell.voice, 0.0) + \
                                chan["correction_db"]
                            new_gain = max(-TIER_B_MAX_BOOST_DB,
                                           min(TIER_B_MAX_BOOST_DB, new_gain))
                            impostor_gain[cell.voice] = new_gain
                            retry_reason = (
                                "channel %.1f dB outside the %.1f dB tolerance; "
                                "re-mixing the parents' room tone at %+0.1f dB"
                                % (chan["worst_delta_db"], IMPOSTOR_FLOOR_TOL_DB,
                                   new_gain)
                            )
                            verdict = "channel-miss"
                            cell.status = "RETRY"

                attempt_rows.append(
                    {
                        "clip": cell.label,
                        "attempt": attempt,
                        "budget": budget,
                        "verdict": verdict,
                        "wer": None if cell.wer is None else round(cell.wer, 4),
                        "wer_checks": dict(cell.wer_checks),
                        "problems": list(problems_txt),
                        "channel": chan,
                        "bed_gain_db": (
                            cell.tier_b.get("bed_gain_db") if cell.tier_b else None
                        ),
                        "rtf": cell.rtf,
                        "render_s": cell.render_s,
                    }
                )
                print(
                    "    attempt %d/%d  %-13s %s%s"
                    % (
                        attempt, budget, verdict, note,
                        "" if not problems_txt else "  (%s)"
                        % "; ".join(problems_txt),
                    )
                )
                if cell.status == "OK":
                    break
                if attempt >= budget:
                    break
                print("    retry: %s" % (retry_reason or cell.reason))

            if keeper is not None:
                best = (
                    keeper["channel"]["worst_delta_db"]
                    if keeper["channel"] else None
                )
                current = (
                    cell.channel_match["worst_delta_db"]
                    if cell.status == "OK" and cell.channel_match else None
                )
                if cell.status != "OK" or (
                    best is not None and current is not None and best < current
                ):
                    restore_clip(cell, keeper, src_dir)
                    print(
                        "    restored attempt %d: it PASSED the text gate and is "
                        "the CLOSEST channel match this budget found (%s dB vs "
                        "%s dB for the last draw). The impostor tier is derived "
                        "from these floors and will say what they are."
                        % (
                            keeper["attempt"],
                            "%.1f" % best if best is not None else "?",
                            "%.1f" % current if current is not None else "n/a",
                        )
                    )
            print("    %s  (%d attempt(s))  %s"
                  % (cell.status, cell.attempts,
                     cell.reason if cell.status != "OK" else (cell.clip or "")))

        retried = [c for c in cells if c.attempts > 1]
        print("")
        print("  attempts: %d cell(s) needed a retry%s"
              % (len(retried),
                 "" if not retried else " -- "
                 + ", ".join("%s x%d" % (c.label, c.attempts) for c in retried)))
    finally:
        transcriber.close()

    # ---- D4: the whole roster must be tag-clean AND tag-uniform ------------
    ready = [c for c in cells if c.status == "OK" and c.clip is not None]
    try:
        uniform_tags = assert_tags_uniform([c.clip for c in ready if c.clip])
    except Abort as exc:
        print("")
        print("ABORT: %s" % exc, file=sys.stderr)
        return 2
    print("")
    print("  blinding: %d clip(s) carry the identical tag set %s"
          % (len(ready), uniform_tags or "{} (no tags at all)"))

    # D5 (belt and braces): a stand-in must be unreachable from a real run.
    if not self_test and any(c.standin for c in ready):
        print("ABORT: a self-test stand-in clip reached a real audition run.",
              file=sys.stderr)
        return 2

    # ---- manifest + handoff -----------------------------------------------
    key_path = None
    failed = [c for c in cells if c.status == "FAILED"]
    blind_status = "SKIPPED (--skip-blind)"

    # Authoritative provenance for the packager. Clip filenames stay exactly as
    # protocol section 4 names them (kokoro_p1.wav, lofi_p1.wav); the manifest
    # states what each one IS, so nothing is inferred from a filename.
    manifest_path = src_dir / "manifest.json"
    impostor_tier = TIER_C
    tier_detail: dict = {"reason": "no clips were produced"}
    coverage_problems: list[str] = candidate_coverage_problems(
        [], list(VOICES), PAGE_IDS
    )
    if ready:
        clip_rows = []
        byte_drift: list[str] = []
        for cell in ready:
            assert cell.clip is not None
            # R1: the digest of the FINAL bytes, computed AFTER every clip is
            # final. This is what binds the row to the file.
            final_sha = sha256_file(cell.clip)
            # R3: the text gate's verdict is only valid for the bytes it read.
            gated = bool(
                cell.wer_gated and cell.wer_digest and cell.wer_digest == final_sha
            )
            if cell.wer_gated and cell.wer_digest and cell.wer_digest != final_sha:
                byte_drift.append(cell.clip.name)
            metrics = clip_floor_metrics(cell.clip)
            row = {
                "file": cell.clip.name,
                "engine": cell.engine,
                "voice": cell.voice,
                "page": cell.page,
                "anchor_role": cell.role,
                "gender": cell.gender(),
                "source": cell.source,
                "sha256": final_sha,
                "duration_sec": metrics["duration_sec"],
                "loudnorm": MANIFEST_LOUDNORM,
                "noise_floor_p1_dbfs": metrics["noise_floor_p1_dbfs"],
                "noise_floor_p10_dbfs": metrics["noise_floor_p10_dbfs"],
                "wer": None if cell.wer is None else round(cell.wer, 4),
                "wer_gated": gated,
                "wer_gate": cell.wer_gate,
                "wer_checks": {
                    "repeat_ngram": bool(cell.wer_checks.get("repeat_ngram", False)),
                    "unmatched_span": bool(
                        cell.wer_checks.get("unmatched_span", False)
                    ),
                },
                # H3: how many render attempts this clip cost. A cell that
                # needed three tries is visible here, not laundered.
                "attempts": int(cell.attempts),
                # H1: the channel measurement the impostor tier is derived from.
                "channel_match": cell.channel_match,
                "tier_b_room_tone": cell.tier_b,
                STANDIN_MANIFEST_KEY: bool(cell.standin),
            }
            clip_rows.append(row)

        # The impostor tier is DERIVED here from the floors just measured on the
        # rendered clips -- never asserted by a flag, never taken on trust.
        impostor_tier, tier_detail = derive_impostor_tier(
            clip_rows, human_impostor_voices
        )
        # H4: the panel must cover every parent voice the PROTOCOL declares, on
        # every frozen page -- not merely the voices that happened to have a
        # usable reference.
        coverage_problems = candidate_coverage_problems(
            clip_rows, list(VOICES), PAGE_IDS
        )

        doc = {
            "source": "scripts/storytime_spike2.py",
            "mode": "self-test" if self_test else "audition",
            "seed": seed,
            "impostor_tier": impostor_tier,
            "impostor_tier_detail": tier_detail,
            "gate4_valid": impostor_tier in (TIER_A, TIER_B),
            "go_capable": (not self_test) and impostor_tier in (TIER_A, TIER_B),
            "engines": [s.key for s in engine_specs],
            # H4: the DECLARED set (what the protocol asks the panel to
            # answer for), never the discovered set. Writing the discovered set
            # here let a one-voice run describe itself as complete.
            "parent_voices": list(VOICES),
            "parent_voices_with_usable_reference": sorted(primary),
            "candidate_coverage_problems": coverage_problems,
            "impostor_pages": list(IMPOSTOR_PAGES),
            "impostor_channel_tolerance_db": IMPOSTOR_FLOOR_TOL_DB,
            "retry_policy": {
                "max_attempts_render": MAX_CELL_ATTEMPTS,
                "max_attempts_impostor": IMPOSTOR_MAX_ATTEMPTS,
                "max_attempts_capture": 1,
                "note": (
                    "a failing clip is never kept; the FIRST passing attempt is. "
                    "Per-clip 'attempts' says how many draws it took."
                ),
            },
            "normalization": {
                "ffmpeg_filter": LOUDNORM,
                "applies_to": "every clip, human recordings included",
                "note": NORMALIZATION_NOTE,
            },
            "text_verification": {
                "asr": "toybox.audio.stt.WhisperTranscriber (faster-whisper)",
                "max_wer": MAX_CELL_WER,
                "max_wer_scope": (
                    "source=render ONLY. It was calibrated on clean synthetic TTS "
                    "and has never seen a microphone."
                ),
                "capture_max_wer": capture_wer_max,
                "capture_wer_note": capture_wer_note,
                "repeat_ngram": REPEAT_NGRAM,
                "short_repeat_ngrams": list(SHORT_REPEAT_NS),
                "tail_window_words": TAIL_WINDOW_WORDS,
                "unmatched_span_words": UNMATCHED_SPAN_WORDS,
                "wer_checks_true_means": "defect_detected",
                "detector_calibration": detector_summary,
            },
            "seal_version": SEAL_VERSION,
            "seal_fields": list(SEAL_FIELDS),
            "seal_toplevel_fields": list(SEAL_TOPLEVEL_FIELDS),
            "seal_note": (
                "sha256 over the decision-bearing top-level fields (%s) AND the "
                "newline-joined, lexicographically sorted per-clip attribution "
                "lines '%s'. Per-clip sha256 binds a row to its BYTES; the seal "
                "binds every attribution AND every field a verdict rests on to "
                "the set -- so editing impostor_tier or trimming parent_voices "
                "breaks it. Import compute_seal/seal_line/seal_body from "
                "scripts/storytime_spike2.py rather than re-deriving any of "
                "them."
                % (", ".join(SEAL_TOPLEVEL_FIELDS),
                   SEAL_FIELD_SEP.join(SEAL_FIELDS))
            ),
            # Z2(b): the tier derivation is auditable from the artifact, not a
            # bare letter. impostor_tier_detail above carries the per-clip
            # floors, the basis each comparison used and the gating statistic.
            "impostor_tier_gating_statistic": TIER_GATING_STATISTIC,
            "impostor_tier_note": (
                "DERIVED from the measured p1 (between-phrase channel) floors of "
                "the clips in this manifest, never asserted. p10 is recorded per "
                "clip as a diagnostic and does NOT gate: it measures speaking "
                "density, and gating on it made the tier a per-run coin flip."
            ),
            # Z2(c): how many audition runs have been made against THIS
            # reference set, so a re-roll is visible in the artifact.
            "audition_run_ledger": ledger_run,
            "wer_gated_invariant": (
                "for any row with wer_gated=true, this driver ran the text gate "
                "on the EXACT bytes whose digest is in that row's sha256 -- the "
                "gate records the digest it read and the row is downgraded to "
                "wer_gated=false if the two ever disagree. So verifying sha256 "
                "against the bytes on disk is what re-verifies the text verdict; "
                "a clip that entered by hand and was never transcribed cannot "
                "carry a gated verdict."
            ),
            "clips": clip_rows,
        }
        # Z1: seal-v2 -- computed over doc, so every decision-bearing top-level
        # field above is inside the seal, not merely next to it.
        doc["seal"] = compute_seal(clip_rows, doc)
        manifest_path.write_text(json.dumps(doc, indent=2), encoding="utf-8")
        if byte_drift:
            print("")
            print("ABORT: the bytes of %s changed between the text gate and the "
                  "manifest write. Those rows are recorded UNGATED; a panel may "
                  "not be built from a clip whose verified text belongs to "
                  "different bytes." % ", ".join(byte_drift), file=sys.stderr)
            return 2
        try:
            n_listed = cross_check_handoff(src_dir, manifest_path)
        except Abort as exc:
            print("")
            print("ABORT: %s" % exc, file=sys.stderr)
            return 2
        print("  handoff : %d clip(s), manifest and disk agree exactly" % n_listed)
        if coverage_problems:
            print("")
            print("  " + "!" * 68)
            print("  !! CANDIDATE COVERAGE FAILED -- this is not a panel set.")
            for item in coverage_problems:
                print("  !! - %s" % item)
            print("  !! The manifest is still written (it is the record of what")
            print("  !! was produced), the blind set is NOT built, and the run")
            print("  !! exits non-zero. Render the missing voice/page and re-run.")
            print("  " + "!" * 68)
        print("  seal    : %s (%s over %d attribution line(s))"
              % (doc["seal"][:16] + "...", SEAL_VERSION, len(clip_rows)))
        ungated = [r["file"] for r in clip_rows if not r["wer_gated"]]
        print("  gated   : %d/%d clip(s) carry a text verdict bound to their own "
              "bytes%s"
              % (
                  len(clip_rows) - len(ungated),
                  len(clip_rows),
                  "" if not ungated else "  (UNGATED: %s)" % ", ".join(ungated),
              ))
        print("  impostor tier: %s -- %s" % (impostor_tier, tier_detail["reason"]))
        for line in tier_derivation_lines(tier_detail):
            print("  %s" % line)
        if impostor_tier == TIER_C:
            print("")
            print("  " + "!" * 68)
            print("  !! IMPOSTOR TIER C -- GATE 4 IS INVALID AND THIS PANEL CANNOT")
            print("  !! RETURN GO.")
            delta = tier_detail.get("worst_delta_db")
            if isinstance(delta, float):
                print("  !! The impostor's between-phrase floor sits %.1f dB from "
                      "the" % delta)
                print("  !! page+gender-matched candidates it controls (tolerance "
                      "%.1f dB)," % IMPOSTOR_FLOOR_TOL_DB)
                print("  !! so a listener rejects it on an audible CHANNEL "
                      "difference")
                print("  !! carrying ZERO identity information.")
            else:
                print("  !! %s" % tier_detail.get("reason", "no measurement"))
            print("  !! Gate 4 then passes for free and the GO bar's margin is")
            print("  !! MANUFACTURED. Gates 1-3 remain measurable.")
            print("  !! Fix (either one):")
            print("  !!  Tier A - record a REAL non-family gender-matched voice on")
            print("  !!    the SAME device in the SAME room, ideally the same day,")
            print("  !!    as data\\storytime\\raw-recordings\\<stem>.{wav,m4a,mp3}")
            print("  !!    with <stem> one of: %s"
                  % ", ".join(CANONICAL_IMPOSTOR_STEMS))
            print("  !!  Tier B - supply a parent reference with real room tone in")
            print("  !!    it. This driver mixes that measured room tone into the")
            print("  !!    synthetic impostor reference and re-renders until the")
            print("  !!    floors land within %.1f dB; it cannot do that from a"
                  % IMPOSTOR_FLOOR_TOL_DB)
            print("  !!    digitally silent (driver-rendered) reference.")
            print("  " + "!" * 68)

    # Z2(c): record which tier THIS run's draw produced, now that it is final.
    try:
        ledger_close_run(ledger_run, impostor_tier, tier_detail)
    except Abort as exc:
        print("")
        print("ABORT: %s" % exc, file=sys.stderr)
        return 2

    if not args.skip_blind:
        if coverage_problems:
            blind_status = (
                "FAILED: candidate coverage -- %s" % coverage_problems[0]
            )
        elif blind_fn is None:
            blind_status = "FAILED: %s" % blind_err
        elif failed:
            blind_status = (
                "FAILED: %d cell(s) failed; a partial clip set is not a panel set"
                % len(failed)
            )
        elif not ready:
            blind_status = "FAILED: no clips were produced"
        else:
            banner("blind packaging")
            # Protocol section 5: opaque clips in <root>/clips, KEY.json in the
            # sibling <root>/key that nobody opens during the session.
            try:
                kwargs = {"force": True, "self_test": self_test}
                # Pass the run's seed only if the packager takes one, so a
                # signature change over there is a loud TypeError there rather
                # than a silently different blinding here.
                try:
                    if "seed" in inspect.signature(blind_fn).parameters:
                        kwargs["seed"] = seed
                except (TypeError, ValueError):
                    pass
                key_path = blind_fn(src_dir, root / "clips", **kwargs)
                blind_status = "OK -> %s" % key_path
            except Exception as exc:  # noqa: BLE001
                blind_status = "FAILED: %s: %s" % (type(exc).__name__, exc)
    print("")
    print("  blind set: %s" % blind_status)

    # D5: record the stand-in fingerprints so a later real run can refuse a
    # stand-in that has been copied into the recordings dir.
    if self_test:
        digests = {}
        for cell in ready:
            if cell.standin and cell.clip is not None:
                digests[cell.clip.name] = sha256_file(cell.clip)
                if cell.raw_out is not None and cell.raw_out.is_file():
                    digests[cell.raw_out.name] = sha256_file(cell.raw_out)
        if digests:
            STANDIN_HASHES.parent.mkdir(parents=True, exist_ok=True)
            STANDIN_HASHES.write_text(
                json.dumps(
                    {
                        "note": "sha256 of every self-test HUMAN stand-in artifact; "
                                "a real run refuses any recording matching one",
                        "sha256": digests,
                    },
                    indent=2,
                ),
                encoding="utf-8",
            )
            print("  stand-in fingerprints: %s (%d)" % (STANDIN_HASHES, len(digests)))

    # ---- summary -----------------------------------------------------------
    banner("run summary")
    print_table([c.row() for c in cells], TABLE_HEADER)
    ok = [c for c in cells if c.status == "OK"]
    skipped = [c for c in cells if c.status == "SKIPPED"]
    print("")
    print(
        "  OK %d | FAILED %d | SKIPPED %d | clips in %s"
        % (len(ok), len(failed), len(skipped), src_dir)
    )
    print("  wer column: * = measured but NOT gated at all (the lofi garbage "
          "anchor). A capture-sourced clip IS")
    print("    gated -- on the structural checks only while capture WER is "
          "uncalibrated -- so it carries no *;")
    print("    read its per-row wer_gate in the manifest for exactly what was "
          "enforced.")
    print("  normalization: %s" % NORMALIZATION_NOTE)
    print("  capture WER: %s" % capture_wer_note)
    print("  impostor tier: %s -- %s" % (impostor_tier, tier_detail.get("reason", "")))
    for line in tier_derivation_lines(tier_detail):
        print("  %s" % line)
    for line in ledger_banner_lines(ledger_run, impostor_tier):
        print("  %s" % line)
    retried = [c for c in cells if c.attempts > 1]
    print("  retries: %d cell(s) needed more than one attempt%s"
          % (len(retried),
             "" if not retried else " (" + ", ".join(
                 "%s x%d" % (c.label, c.attempts) for c in retried) + ")"))
    if coverage_problems:
        print("  CANDIDATE COVERAGE FAILED (%d): %s"
              % (len(coverage_problems), coverage_problems[0]))
    if impostor_tier == TIER_C:
        print("  GATE 4 IS INVALID at Tier C: this panel CANNOT return GO. "
              "Gates 1-3 remain measurable.")
    for cell in failed:
        print("  FAILED  %-30s %s" % (cell.label, cell.reason))
    for cell in skipped:
        print("  SKIPPED %-30s %s" % (cell.label, cell.reason))

    stamp = time.strftime("%Y-%m-%dT%H-%M-%SZ", time.gmtime())
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    manifest = REPORTS_DIR / (
        "run-%s%s.json" % ("selftest-" if self_test else "", stamp)
    )
    manifest.write_text(
        json.dumps(
            {
                "mode": "self-test" if self_test else "audition",
                "protocol": PROTOCOL_DOC,
                "utc": stamp,
                "seed": seed,
                "impostor_tier": impostor_tier,
                "impostor_tier_detail": tier_detail,
                "impostor_tier_gating_statistic": TIER_GATING_STATISTIC,
                "impostor_tier_derivation": tier_derivation_lines(tier_detail),
                "audition_run_ledger": ledger_run,
                "reference_set_digest": ledger_ref_digest,
                "gate4_valid": impostor_tier in (TIER_A, TIER_B),
                "go_capable": (not self_test) and impostor_tier in (TIER_A, TIER_B),
                "parent_voices": list(VOICES),
                "candidate_coverage_problems": coverage_problems,
                "retry_policy": {
                    "max_attempts_render": MAX_CELL_ATTEMPTS,
                    "max_attempts_impostor": IMPOSTOR_MAX_ATTEMPTS,
                    "max_attempts_capture": 1,
                },
                "attempt_log": attempt_rows,
                "tier_b_room_tone_log": tier_b_rows,
                "detector_calibration": {
                    "summary": detector_summary,
                    "fixtures": detector_rows,
                },
                "capture_wer": {
                    "max_wer": capture_wer_max,
                    "note": capture_wer_note,
                    "calibration_file": str(CAPTURE_WER_CALIBRATION),
                },
                "normalization": {
                    "ffmpeg_filter": LOUDNORM,
                    "applies_to": "every clip, human recordings included",
                    "note": NORMALIZATION_NOTE,
                },
                "text_verification": {
                    "asr": "toybox.audio.stt.WhisperTranscriber (faster-whisper)",
                    "max_wer": MAX_CELL_WER,
                    "max_wer_scope": "source=render ONLY (R5)",
                    "capture_max_wer": capture_wer_max,
                    "repeat_ngram": REPEAT_NGRAM,
                    "unmatched_span_words": UNMATCHED_SPAN_WORDS,
                    "wer_checks_true_means": "defect_detected",
                    "holdout_max_wer": HOLDOUT_MAX_WER,
                },
                "blinding": {
                    "uniform_tags": uniform_tags,
                    "allowed_tag_keys": sorted(ALLOWED_TAG_KEYS),
                },
                "pages": {
                    pid: {
                        "sha256_16": page_sha(pid),
                        "words": len(PAGE_TEXTS[pid].split()),
                        "file": str(page_files[pid]),
                    }
                    for pid in PAGE_IDS
                },
                "engines": [s.key for s in engine_specs],
                "references": [
                    {
                        "voice": r.voice,
                        "take": r.take,
                        "kind": r.kind,
                        "source": str(r.source),
                        "sha256": r.digest,
                        "pcm_sha256": r.pcm_digest,
                        "wav": str(r.wav) if r.wav else None,
                        "duration_s": round(r.duration_s, 2),
                        "peak_dbfs": round(r.peak_dbfs, 1),
                        "noise_dbfs": round(r.noise_dbfs, 1),
                        "capture": r.capture,
                        "hard_fail": r.hard_fail,
                        "pregate_fail": r.pregate_fail,
                        "pregate_advisory": r.pregate_advisory,
                        "room_tone_pct": PREGATE_NOISE_PCT,
                        "room_tone_p10_dbfs": round(r.noise_p10_dbfs, 1),
                        "transcript": str(r.transcript) if r.transcript else None,
                    }
                    for r in all_refs
                ],
                "cells": [
                    {
                        "label": c.label,
                        "kind": c.kind,
                        "engine": c.engine,
                        "voice": c.voice,
                        "page": c.page,
                        "anchor_role": c.role,
                        "gender": c.gender(),
                        "source": c.source,
                        "selftest_standin": c.standin,
                        "status": c.status,
                        "reason": c.reason,
                        "rtf": c.rtf,
                        "audio_s": c.audio_s,
                        "render_s": c.render_s,
                        "wer": c.wer,
                        "wer_gated": c.wer_gated,
                        "wer_gate": c.wer_gate,
                        "wer_checks": c.wer_checks,
                        "wer_digest": c.wer_digest,
                        "attempts": c.attempts,
                        "transcript": c.transcript,
                        "channel_match": c.channel_match,
                        "tier_b_room_tone": c.tier_b,
                        "clip": str(c.clip) if c.clip else None,
                    }
                    for c in cells
                ],
                "blind": blind_status,
                "key_path": str(key_path) if key_path else None,
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    print("  manifest: %s" % manifest)

    if failed or coverage_problems or blind_status.startswith("FAILED"):
        print("")
        if coverage_problems:
            print("  RESULT: INCOMPLETE -- the panel does not cover every "
                  "declared parent voice on every page.")
        else:
            print("  RESULT: INCOMPLETE. Do not run a panel on a partial clip set.")
        return 1
    print("")
    print("  RESULT: complete.")
    return 0


# ---------------------------------------------------------------------------
# Pages
# ---------------------------------------------------------------------------
def freeze_pages() -> dict[str, Path]:
    PAGES_DIR.mkdir(parents=True, exist_ok=True)
    out: dict[str, Path] = {}
    for pid in PAGE_IDS:
        text = PAGE_TEXTS[pid].strip()
        words = len(text.split())
        if not (PAGE_MIN_WORDS <= words <= PAGE_MAX_WORDS):
            raise Abort(
                "page %s is %d words, protocol section 2 requires %d-%d"
                % (pid, words, PAGE_MIN_WORDS, PAGE_MAX_WORDS)
            )
        path = PAGES_DIR / PAGE_FILENAMES[pid]
        if path.is_file():
            if path.read_text(encoding="utf-8").strip() != text:
                raise Abort(
                    "frozen page text drifted on disk (%s). The page text is a "
                    "CONTROL; every clip in a panel must come from ONE text. "
                    "Delete the file deliberately to re-freeze." % path
                )
        else:
            path.write_text(text + "\n", encoding="utf-8")
            print("  froze page %s -> %s (%d words)" % (pid, path, words))
        out[pid] = path
    return out


def page_sha(pid: str) -> str:
    return hashlib.sha256(PAGE_TEXTS[pid].strip().encode("utf-8")).hexdigest()[:16]


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Abort as exc:  # pragma: no cover -- top-level contract violation
        print("ABORT: %s" % exc, file=sys.stderr)
        raise SystemExit(2) from exc
