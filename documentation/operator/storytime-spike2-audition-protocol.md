# Storytime spike 2 - blind-listen audition protocol

The go/no-go instrument for local zero-shot voice cloning. Read it before rendering anything: the protocol
is what makes the family's verdict trustworthy rather than a vibe. Applies
`.claude/rules/measurement-validity.md`. Rendering and packaging mechanics live in
`storytime-spike2-run.md`; this file is the measurement.

## 1. Pre-registered claim (register before any clip is rendered)

> Two blind 1-5 scores - **identity-similarity** and **narration-quality** - from a family panel listening
> on the **child kiosk iPad speaker** to 16-20 opaque WAV clips (plus one unscored warm-up) decide whether
> toybox-storytime ships with **cloned parent narrator voices** or with Kokoro stock voices. Every clip is
> one full frozen storybook page (`P1` or `P2`), rendered by `scripts/storytime_spike2.py`; every clip -
> human recordings included - is 24 kHz mono 16-bit PCM WAV, EBU R128 normalized to `I=-16 LUFS, TP=-1.5`,
> and shuffled under a recorded seed into opaque 4-char tokens.

**Not asserted.** Nothing here is cached under `data/tts/`, served from `/api/static/tts/`, or played by the
kiosk's `playClip`; only KOKORO touches production code, and only `synthesize()`. This panel measures
**voice** - nothing else. "Which engine is nicer" is a by-product, not the decision.

**Three consequences ride with a GO, pre-registered so they are not negotiated later:**

1. **R128 normalization becomes a shipping requirement** of the storytime TTS write path - production output
   is served raw today, and every scored clip was normalized.
2. **The verdict is scoped to the engines that actually rendered** (section 9's one-engine caveat binds it).
3. **A GO is CONDITIONAL and never ships alone** - it is a verdict about *voice fidelity*; the runtime half
   is **Gate CR** (section 10). `GO (voice)` + failed Gate CR ships Kokoro.

## 2. What is rendered (production-shaped, not a demo sentence)

- **Text = two frozen pages**, `data/storytime/spike2/pages/page_p1.txt` (81 words) and `page_p2.txt` (84
  words). Identical text for every clip - a control, not a fallback.
- **Clip set - 20 with both engines, 16 with chatterbox only:**

  | Group | Count | What |
  |---|---|---|
  | candidates | 8 / 4 | 2 parent voices x {chatterbox_nano, neutts_air} x 2 pages |
  | `HUMAN` | 4 | each parent reading `P1` and `P2` |
  | `KOKORO` | 2 | `af_heart` through the shipped `synthesize()`, 2 pages |
  | `LOFI` | 2 | ffmpeg degradation of the KOKORO renders (section 5) |
  | `IMPOSTOR` | 4 | 1 female + 1 male, **each on BOTH pages** |

- **Roster check before anyone listens.** The GO bar subtracts a same-gender impostor identity mean from a
  candidate identity mean, so the impostor must exist on **both** pages for each gender or that subtraction
  mixes pages and is not a controlled comparison. A manifest with fewer than 4 `anchor_impostor` rows is an
  **incomplete roster**: report BLOCKED and re-render.
- **Playback:** kiosk iPad, Safari, **speaker not headphones**, fixed volume, same room and distance every
  clip. Headphones or a laptop measure a different product.
- **ABORT** (do not score; report BLOCKED) if any clip deviates from that format, if an engine fell back to
  another model/variant/voice, or if playback happens anywhere but the kiosk. One substituted clip makes the
  whole panel unmeasurable.

## 3. Calibration anchors, and the impostor tier that decides whether GO is reachable

| Anchor | Produced how | Anchors | Expected score | Gated? |
|---|---|---|---|---|
| `HUMAN` (2 voices x 2 pages) | each parent reads `P1`/`P2` in bedtime voice, **held out of the clone reference set** (`mom_take1..3` / `dad_take1..3`) | ceiling of both axes | identity >= 4.5, quality >= 4.5 | **diagnostic only** - see section 9 F |
| `KOKORO` (2 pages) | Kokoro `af_heart` through the shipped `synthesize()` | quality **known-good**, identity **known-garbage** | quality >= 4.0, identity <= 2.0 | diagnostic; the gates read the *deltas* (1 and 2) |
| `LOFI` (2 pages) | ffmpeg degradation of the `KOKORO` render (section 5) - still intelligible, plainly bad TTS | quality **known-garbage** | quality <= 2.0 | diagnostic; the gates read the *deltas* (1 and 3) |
| `IMPOSTOR` (2 voices x 2 pages) | same engine, same frozen text, same normalization as the candidates; only *whose voice it was cloned from* changes | identity **false-accept control** | identity <= 2.5 | **GATED** (Gate 4, at tier A/B only) |

The "Expected score" column is what a healthy panel produces; the "Gated?" column is what the scorer
actually enforces, and the two are not the same. Only Gate 4's `identity(IMPOSTOR) <= 2.5` is an absolute
threshold on an anchor. Gates 1-3 are *differences* between anchors, which is why an anchor scoring oddly
in isolation does not by itself void the panel. Read section 9 C for the four rules that do.

Manifest roles: `anchor_good` (HUMAN, KOKORO), `anchor_garbage` (LOFI), `anchor_impostor`, `candidate`. A
set missing a role is not a panel set. The impostor is the only control where engine, text, normalization
and - at tier A/B - channel are matched by construction, so a listener must use **identity** to reject it.

### The impostor tiers - not every impostor is a control

Measured this session: an impostor cloned from a **clean synthetic** reference sits **19-21 dB** below a
candidate cloned from a real phone recording in its between-phrase noise floor - Chatterbox clones the
reference's **channel** along with its voice. Listeners then reject every impostor on audible hiss, carrying
zero identity information: Gate 4 passes for free and the GO margin is manufactured.

| Tier | Impostor reference | Status |
|---|---|---|
| **A** | a **real non-family adult** of the matching gender, **same device, same room, ideally the same day** as the parents | **VALID** |
| **B** | a synthetic reference with room tone **measured from the accepted parent reference** mixed in, until the rendered impostor's **p1** frame-RMS floor lands within **6.0 dB** of the **page- and gender-matched** candidates | acceptable, weaker |
| **C** | an unmatched clean reference | **INVALID as a false-accept control** |

The tier is **derived from the measured floors**, never set by a flag. Since `seal-v2` the three fields
that carry it - `impostor_tier`, `gate4_valid`, `go_capable` - are **inside the run seal** (section 4), so a
one-character edit from `C` to `B` is a seal break rather than a silent upgrade, and `--verify-manifest`
re-derives all three from the bytes.

**The gating statistic is p1, and p1 only.** p1 is the 1st percentile of 20 ms frame RMS: the between-phrase
**channel**, which is what a listener would reject an impostor on for free. p10 is the 10th percentile,
which is dominated by how much of a clip is *pauses* - speaking density - and not by the channel at all. The
criterion used to be `max(|dp1|, |dp10|)`, and that made GO-capability a per-run coin flip. Measured across
eight self-test runs on this box with an identical reference set, identical engine, identical roster and
identical pages (the only difference being the stochastic render draw):

| | worst \|dp1\| | worst \|dp10\| |
|---|---|---|
| range over 8 runs | **0.3 - 13.7 dB** | **4.9 - 37.1 dB** |
| runs inside the 6.0 dB tolerance | **7 of 8** | 2 of 8 |

One run was declared **Tier C - Gate 4 invalid, GO unreachable - on a draw whose channel matched to 1.2 dB**,
because its p10 read 26.9. p10 is still measured, recorded per clip and printed, as a diagnostic. It does not
gate. Do not re-add it. p1 is *more stable*, not constant: one of the eight runs did produce a genuine 13.7 dB
p1 outlier and correctly derived Tier C.

**Re-rolls are logged, never blocked.** The impostor is a stochastic render, so re-running redraws the tier,
and an operator who wants a GO could simply re-run until Tier B appears. Blocking re-runs would be wrong (a
re-run is the right answer to a failed render), so they are made **visible** instead:
`data/storytime/spike2/audition-run-ledger.json` reserves a run number against the **reference set** *before*
anything renders - so a run abandoned the moment its tier comes out C still leaves a row - and every run
prints `AUDITION RUN #N against THIS reference set` with the prior draws and their tiers. The count and the
prior draws ride in the manifest and the run report. **Tier B on run 1 of 1 and Tier B on run 7 of 7 after
six C's are different artifacts.** Read the run number before you trust the tier, and record it in the
verdict doc.

**Where this stands today: no parent has recorded anything yet.** Every tier ever measured on this box is a
**self-test** tier over synthetic stand-ins - a wiring proof, not evidence about a family. Under the p1
criterion the four most recent self-test runs all derived **Tier B**, at worst \|dp1\| 1.3 / 1.3 / 1.0 / 2.3 dB
(p10 on the same runs 28.6 / 37.1 / 30.4 / 23.5, diagnostic only).

**Read that as plumbing, not as a result, for a specific reason.** In self-test the impostor and the
candidate are both Chatterbox clones of Kokoro references, so their between-phrase channels sit within a
couple of dB of each other *by construction* - both around -93 dBFS. The tier therefore lands on B whether or
not the Tier-B mechanism did anything, and on the run measured here it partly did not: for `mom` the driver
printed `Tier-B channel match UNAVAILABLE: mom_syn.wav has a between-phrase floor of -120.0 dBFS -- that is
digital silence, not room tone`, mixed no bed, and the cell still came out inside tolerance. **The closed-loop
room-tone match has never once run against a real room**, and the first real audition will therefore also be
its first real execution.

**At Tier C, Gate 4 is unavailable and the panel CANNOT return GO** - RETRY, VOID and `NO-GO (engine)` remain
available and gates 1-3 remain measurable. Listening at Tier C is fine; calling the result a GO is not. Plan
to *earn* Tier A rather than to assume Tier B.

**Operator ask to reach Tier A (before the session).** One non-family adult of **each** gender records the
same three reference paragraphs the parents did - same phone, same room, same mic distance, ideally the same
day, 22-28 s each (15-30 s accepted) - saved into `data\storytime\raw-recordings\` as:

```
impostor_female_take1   impostor_female_take2   impostor_female_take3
impostor_male_take1     impostor_male_take2     impostor_male_take3
```

`.wav`, `.m4a` or `.mp3`; a bare `impostor_female.<ext>` / `impostor_male.<ext>` is accepted as a
single-take alias. Nothing needs configuring - the driver finds the stems, puts them through the identical
capture gate, and the tier re-derives. The full ask, written for the helper rather than the operator, is
Part 3 of [`voice-recording-session.md`](voice-recording-session.md). Failing that, the driver mixes room
tone measured from the accepted parent reference into the synthetic impostor reference until the rendered
p1 floors close to within 6.0 dB (Tier B); if that loop cannot converge, the run is Tier C.

### What these gates prove - and what they do not

Gates 1-3 are **instrument sanity checks**, not evidence that the panel separates the two axes. Measured:
Kokoro renders the pages in **22.2 s / 23.8 s** and Chatterbox in **22.0-29.5 s**, while
`voice-recording-session.md` tells parents to expect **35-45 s** at bedtime pace - up to **2.0x** every
synthetic clip, plus room tone, breath and mic colour nothing else in the set has. So Gate 2 does not test
whether listeners separate *who is speaking* from *how good it sounds*; it tests whether they can tell a
recording from TTS, which is trivially true. Gates 1 and 3 are likewise near-trivial.

**The choice made here.** We do **not** gate anchor duration and do **not** ask parents to read at TTS pace:
matching duration would remove one tell out of several while forcing an unnatural read, corrupting the very
ceiling anchor gates 2 and 3 rest on. So gates 1-3 stay as required **VOID floors** - failing one means the
session (volume, distraction, scale confusion) is broken - and the instrument's evidentiary weight moves to
**Gate 4 and the GO bar's impostor margin**, where the confounds are matched by construction and only
identity varies. Per-clip durations are printed beside the score table from `manifest.duration_sec`:
reported, never gated.

## 4. Mechanical pre-panel gates - all run before any human listens

No human hears a clip that has not cleared these; `scripts/storytime_spike2.py` runs them. Every number
below is the constant the code actually enforces, re-verified against source on 2026-08-31.

- **Capture QC** on every microphone recording. Length **15.0-30.0 s** for a clone take, **20.0-100.0 s**
  for a page read (outside **8-40 s** / **12-150 s** the file is refused as malformed rather than as a
  short take). Peak **below -1.0 dBFS**. And a between-phrase floor - the **1st percentile** of 20 ms frame
  RMS - inside a **band, not under a ceiling**:
  - at or **below -50.0 dBFS**: quiet enough. No fan, no HVAC hum, no television next door.
  - at or **above -75.0 dBFS**: loud enough to have come from a microphone *at all*. A room, a preamp and
    a converter all contribute noise, so a floor below -75 dBFS is not a quiet recording, it is not a
    recording. This lower bound exists because ten re-encoded Kokoro renders were once accepted as
    `[microphone capture]` - four of them reporting `-120.0 dBFS`, this driver's own value for pure
    digital silence - and a fully synthetic audition ran to a confident verdict about a family. The
    threshold is set from measured floors (the loudest any synthetic artifact produced on this box is
    -79.6 dBFS); the derivation is in the `PREGATE_CAPTURE_FLOOR_MIN_DBFS` block in the source, and it is
    to be **re-calibrated against the first real take**. Aggressive noise suppression can also flatten a
    genuine recording's gaps into digital silence and trip this - which is why
    `voice-recording-session.md` tells parents to turn it off.

  **Not machine-checked, so it is on you:** *one speaker*. Nothing in the driver detects a second voice on a
  take, and a child in the background becomes part of the cloned voice. Mono 24 kHz is likewise not a gate -
  every input is *converted* to mono 24 kHz on decode (`-ac 1 -ar 24000`), so a stereo phone recording is
  accepted and downmixed rather than refused.

  A failing take is **re-recorded, never rendered from**. A reference this driver rendered itself (the
  self-test stand-ins, the synthetic impostor references) is deliberately **not** held to the capture gate
  - it has no microphone and no room, and holding a known-good artifact to a gate it cannot pass is an
  uncalibrated gate - but its capture metrics are printed as ADVISORY so nothing is hidden.
- **The capture gate proves itself on every real run**, against three deterministic anchors: a GREEN one
  (the clean synthetic plus a -62 dBFS room-tone bed) that must be ACCEPTED, and two REDs that must be
  REJECTED - **RED-1** too loud and clipped (-40 dBFS tone, -0.2 dBFS peak), **RED-2** the bare synthetic
  presented as a capture (floor -92.9 dBFS, under the -75.0 floor-floor). If the calibration does not
  reproduce, the run ABORTS and no reference verdict from it is trustworthy. (`--dry-run` skips this
  block, so it is a real-run observation point, not a dry-run one.)
- **Text fidelity** on every clip: the shipped faster-whisper wrapper (`small`) transcribes it against the
  frozen page. **Three** detectors run, coarsest last, and a clip is refused if **any** fires:
  1. **Short repeat.** Any 2-, 3- or 4-gram the clip says more often than the page does, counted only when
     the extra occurrence is **adjacent** to another (a stutter) or lands in the final **20 words** (an
     end-of-generation loop). This is Chatterbox Nano's single most common failure and no word-error
     budget can ever see it: a measured four-word tail loop scores WER 0.024-0.074.
  2. **Unmatched span.** The longest contiguous run of reference words the alignment could not match, and
     the same for the hypothesis. **>= 4 words in EITHER direction** is a refusal - a reference-side run is
     a dropped clause, a hypothesis-side run is an invented one. This threshold was **10 words** ("one
     sentence") and could therefore not see a dropped clause; 4 is calibrated, not chosen: the worst span
     any green fixture produces is 2 words, and every red fixture's real artifact is 4 words or longer.
  3. **The global budget.** **WER <= 0.10**, and **no repeated 5-gram**.

  *Captured* clips (the HUMAN anchors) are held to detectors 1 and 2 only. Their WER is measured and
  **reported labelled UNCALIBRATED** - the 0.10 threshold was calibrated on clean synthetic TTS and would
  spuriously fail a parent's disfluency; `--calibrate-capture-wer` records a measured one, and until it
  exists a capture WER is a number, not a pass. `LOFI` is degraded on purpose: measured, never gated.

  **Stated limit.** A 4-word span plus a 0.10 budget does not catch everything: two independent 3-word
  drops remove six words of a frozen page and pass clean (measured, WER 0.074). The gate is a floor on
  evidence, not a proof of fidelity - which is why section 8's free-text artifact list is load-bearing.
- **The text detectors prove themselves on every invocation**, dry runs included. Nine green and ten red
  fixtures are re-classified every time, each red naming which detector must catch it, and a single
  misclassification ABORTS the run. A detector that has silently stopped detecting is worse than no
  detector at all.
- **A failing cell is deleted and excluded, never scored**, and the run report names it. **Re-render
  bound: 3 attempts** for any clip the driver can re-render, **4 for an impostor** (whose extra attempt may
  be spent on the Tier-B channel match rather than the text gate), and **exactly 1 for a microphone
  capture** - a recording cannot be re-rolled. The **first passing attempt is kept**, a failing clip is
  never kept, and the per-clip attempt COUNT is written into the manifest, so a cell that needed three
  draws is visible rather than laundered into a clean row. A cell that exhausts its budget stays excluded,
  and an excluded cell cannot reach GO (which needs >= 2 clips). Report the total as a headline number.
- **Byte seal (`seal-v2`).** The manifest carries a per-clip `sha256` over the final bytes, plus a
  top-level run `seal` over **both** the per-clip attribution lines **and** the decision-bearing top-level
  fields: `mode`, `impostor_tier`, `gate4_valid`, `go_capable`, `parent_voices`, `engines`, `seed`.
  `wer_gated` is true only for bytes this driver's own gate read. Swap a clip, hand-edit an attribution, or
  change one character of the impostor tier and the seal breaks.
  **`seal-v1` sealed the clip lines only**, which left every top-level field a verdict rests on *outside*
  the seal: editing `impostor_tier` from `C` to `B`, or trimming `parent_voices` to hide a parent with no
  candidate clips, moved no sealed byte and still verified. A `seal-v1` manifest is now rejected **by
  name**, never compared against a v2 digest.

```powershell
& $py scripts\storytime_spike2.py --verify-manifest data\storytime\spike2\audition\src
```

Run that **twice**: immediately before copying clips to the iPad, and immediately before scoring. A broken
seal voids the panel.

## 5. Garbage anchor recipe (verified on ffmpeg 8.0.1)

Telephone band + bitcrush + slap echo + slight rate lift: still intelligible speech, plainly bad TTS - a
broken-sounding file would measure "is the file broken", not "is the narration good". **Derive `LOFI` from
`KOKORO`, never from a candidate render**: the garbage anchor must not carry a candidate's identity.

```powershell
ffmpeg -y -i data/storytime/spike2/audition/src/kokoro_p1.wav -af "highpass=f=300,lowpass=f=3000,acrusher=bits=5:mode=log:aa=1,aecho=0.7:0.5:60:0.35,atempo=1.06,loudnorm=I=-16:TP=-1.5:LRA=11" -ar 24000 -ac 1 -c:a pcm_s16le data/storytime/spike2/audition/src/lofi_p1.wav
```

The filter chain above is byte-for-byte the `LOFI_FILTER` constant in the driver. The command is here so the
recipe is readable and reproducible; **the driver builds the real clip**, and it additionally passes
`-map_metadata -1 -fflags +bitexact` on every write so no container tag can mark a clip. A hand-run of the
line above would carry metadata and could never enter a panel anyway (section 4's seal, and the packager's
refusal of any unlisted `.wav`).

## 6. Blinding

- Clips carry opaque 4-char filenames (e.g. `q7fk.wav`) in a seeded shuffle. `PLAYLIST.txt` lists tokens in
  play order only - no durations, no per-group counts.
- The **key** goes to a `key/` directory nobody opens during the session. **Claude holds the key** until
  every score is written down and transcribed.
- **Anyone who heard a candidate clip beforehand is not a blind scorer**; their sheet is observer-only and
  excluded. If the operator previews clips, the operator observes.
- Scores are written **before** any discussion. No talking between clips. One replay per clip maximum,
  ticked on the sheet.

## 7. Who scores what - the identity trap

Separate axes on separate lines: a clip can be beautiful and not you, or unmistakably you and unpleasant to
hear.

- **Narration quality:** every adult scores every clip, 1-5.
- **Identity similarity is always scored against a named referent.** The sheet asks first *which family
  member this most sounds like*, then *how strongly*. Without the referent, an unfamiliar voice of a familiar
  gender has nothing to be similar **to**, and listeners silently answer different questions while the GO bar
  subtracts the numbers as if they matched.
- **Owner exclusion:** identity for voice V is decided by family members **other than V's owner** - you hear
  yourself partly through bone conduction and owners under-rate a good clone. The owner still fills the cell;
  ticking "own voice" moves it to an **advisory** column that never enters a mean.
- **Impostor clips have no family owner, so nobody is excluded from scoring them** - every adult's impostor
  identity score counts toward the impostor mean. Stated explicitly because owner exclusion is otherwise
  undefined there, and an undefined rule gets resolved differently by each scorer.
  There is a second, subtler reading - restrict the impostor mean to the same *non-owner* listener set the
  candidate mean uses, so the GO bar's subtraction is over one population. Both are defensible and the
  choice moves the margin, so the scorer computes **both** and uses the **conservative** one (the higher
  impostor mean: harder for Gate 4, smaller GO margin) and prints both numbers. Do not pick the friendlier
  one by hand.
- **Minimum panel:** 2 adults (each is the non-owner for the other's voice; below 2 the identity axis is
  void) + 2 children.
- **Tie-break:** if the two adult means straddle a threshold, add a third adult; if none is available, both
  parents rescore on a different day and the passes are averaged. **Ties never resolve upward.**

### The children's forced choice - reported, never a gate

*"Who is talking? Mommy / Daddy / the robot / somebody else."* One answer per clip. **Ask each child
separately, out of earshot of the other**, and write the answer down before the second child is asked: two
children answering aloud in one room produce one answer, not two.

- **It is reported beside the verdict and is a conjunct of nothing - not GO, not NO-GO, not RETRY.** It has
  no power: chance is about 0.5 (gender collapses four options to roughly two), a cell holds only 4 trials (2
  clips x 2 children), and those two clips share an engine and a reference so the trials are not independent
  - effective n is nearer 2 than 4. A 4-of-4 bar applied to a genuinely good clone at 0.8 per-trial accuracy
  fails **59%** of the time (`1 - 0.8^4`). A statistic that cannot carry a GO must not carry a NO-GO either.
- **Catch trials still run, both directions**, as a data-quality check on the reported number: on `HUMAN`
  clips the child must name the right parent; on `IMPOSTOR` clips the child must **not** name a parent ("the
  robot" and "somebody else" both pass). A child failing either has their trials marked void **for the
  report**; record which and why.
- Report it as `k/n valid trials` with this paragraph attached. Never quote it bare.

## 8. Scoring sheet (one row per clip, per listener)

```
Listener: ____________  Role: parent-A / parent-B / other adult  Date: __________
Device: kiosk iPad, speaker, volume ____   Blind: yes / no  (no => observer only)

token | sounds most like | identity 1-5 | quality 1-5 | own voice | replayed | one line: what stood out
------+------------------+--------------+-------------+-----------+----------+-------------------------
q7fk  |  A / B / neither |              |             |   y / n   |  y / n   |
 ...  |                  |              |             |           |          |
```

- **Sounds most like:** parent-A, parent-B, or neither - this names the referent for the identity score. If
  "neither", still score identity against whichever family member it comes closest to and write
  `closest: ___` in the last column.
- **Identity 1-5:** 1 = clearly a different person; 3 = related but not them; 5 = I would believe this is the
  person named in column 2, in the next room.
- **Quality 1-5:** 1 = unpleasant or robotic; 3 = fine but flat; 5 = I would happily hear this read a bedtime
  story every night. Judge pacing, warmth, pauses, pronunciation.
- **Free text is load-bearing.** Any of these, written anywhere, is a **disqualifying artifact** whatever the
  numbers: wrong or invented words, a sentence repeated or dropped, the voice changing mid-page, breaths /
  room noise / laughter cloned in, clicks.

Children's sheet: `token | answer (Mommy / Daddy / robot / somebody else) | sure? y/n`.

## 9. Decision rule - the scorer computes the verdict

**Nobody computes a gate by hand at the table.** Transcribe every sheet verbatim, then run
`scripts/storytime_spike2_score.py` (see `--help` for the exact invocation). It is the **authority for the
verdict**: it reads the sealed manifest, the run key and the transcribed sheets, re-hashes the listening dir
so a token re-pointed at different bytes is caught, recomputes the gates and the GO bar, reads
`impostor_tier` from the manifest, and prints the verdict. Its exit code is the verdict of record. A number
on a napkin is not a gate result.

**Run `--verify-manifest` immediately before scoring - it is a required step, not a courtesy.** The scorer
decides whether Gate 4 is available by *reading* `impostor_tier`. It defends that read on its own to a
point - it verifies the `seal-v2` seal, refuses a `seal-v1` manifest by name, and cross-checks the tier and
`go_capable` recorded in the run KEY against the manifest's - but it cannot re-derive the tier from the
audio, and it hashes the opaque clips in the listening dir rather than the render dir. `--verify-manifest`
does both. Verifying first is what turns the tier from a field into a measurement. The runbook makes it a
numbered step with its own observation point ([`storytime-spike2-run.md`](storytime-spike2-run.md) section
11a); do not skip it because the render run looked fine, and do not run the scorer against a manifest that
did not just verify clean.

Gates run in order - **A** reference pre-gate (section 4) before any render, **B** mechanical pre-panel gates
(section 4) before any human listens, **B2** the manifest integrity check immediately before scoring.

**C. Validity gates.** Any failure => **VOID**; candidate scores are not read.

1. `quality(KOKORO) - quality(LOFI) >= 1.5` - the panel can hear bad audio.
2. `identity(HUMAN) - identity(KOKORO) >= 2.0` - session floor (section 3: what it does and does not prove).
3. `quality(HUMAN) > quality(LOFI)` - sanity.
4. `mean identity(IMPOSTOR) <= 2.5` - the false-accept control. **Valid only at impostor tier A or B.** At
   Tier C the scorer reports Gate 4 **UNAVAILABLE** and GO is unreachable.

**D. GO bar (voice)** - for **both** parent voices, on at least one engine, every line must hold:

- non-owner adult mean identity >= **4.0** (over >= 2 clips), and
- that mean minus the mean identity of the **same-gender IMPOSTOR** >= **1.5**, page-matched, and
- adult mean quality >= **3.5** with no single clip below 3, and
- quality >= `quality(KOKORO) - 1.0`, and
- the cell cleared the mechanical gates with zero disqualifying artifacts.

The children's forced choice is **reported beside this verdict, not part of it**.

**E. RETRY-WITH-BETTER-RECORDINGS** - the failure is the input, not the engine, if **any** hold: a reference
take failed the pre-gate (fix, re-render; its scores are void); **asymmetry** - one parent's voice clears and
the other fails on the same engine; **take-swap moves it** - re-rendering the failing voice from a different
take of the same session moves any score by >= 1.0. **RETRY budget: 2 rounds**, counted in the report; if the
second still produces no GO the verdict is **NO-GO for the engines that rendered**. A third round is not run
- an unbudgeted retry loop is how a spike quietly becomes a belief.

**F. NO-GO vs VOID vs RETRY is mechanical:**

| Observation | Verdict | Why |
|---|---|---|
| `HUMAN` identity >= 4.5, gates hold, references clean, take-swap moved nothing - candidates miss the GO bar | **NO-GO** (name the engines) | instrument works, input works: the deficit is the engine's |
| any available validity gate (1-4) fails | **VOID** | the panel is broken; candidate scores are not read |
| `HUMAN` identity < 4.5 | **read it, do not automate it** | the ceiling anchor is a printed DIAGNOSTIC; it is not one of the four canonical gates and the scorer does **not** void on it. A HUMAN ceiling under 4.5 means the panel could not identify a parent from a real recording of that parent - so treat it as grounds to call the session broken and re-run, but the call is the operator's and it must be written down as such |
| impostor tier C | **no GO available** | Gate 4 unavailable: RETRY with a Tier-A impostor, or NO-GO if the candidates also miss the bar |
| a reference failed the pre-gate, asymmetry, or a take-swap moves a score >= 1.0 | **RETRY** | the input is suspect |
| RETRY budget exhausted with no GO | **NO-GO** (name the engines) | the loop terminates |
| the run declared `go_capable: false`, or the KEY and the manifest disagree about the tier | **VOID** | the set says in its own artifacts that it cannot license a GO. The scorer enforces this; it is not an operator judgement |
| the material is self-test stand-ins | **VOID** (and an ABORT without `--allow-selftest-material`) | there is no human ceiling, so the identity axis is meaningless |
| fewer than 2 blind adults | **VOID** | at least one voice then has no non-owner scorer |

VOID rounds are not RETRY rounds and do not consume the budget. **Three consecutive VOIDs** => report the
spike **BLOCKED**. Do not synthesize a verdict out of a void panel.

**One-engine caveat, binding.** With NeuTTS HF-gated only chatterbox_nano renders. Such a panel may return
GO, RETRY, VOID or `NO-GO (chatterbox_nano)`. It may **not** conclude that local zero-shot cloning in general
is not good enough. Write the engine roster into the verdict line itself.

Record the verdict, the impostor tier, the validity-gate numbers, the children's `k/n` line, the RETRY round
count, the engine roster, every excluded or re-rendered cell, per-clip durations, and the full score table
under `data/storytime/spike2/reports/`, then reveal the key.

## 10. Gate CR - co-residency feasibility (a GO is conditional on it)

This panel gates a **runtime** decision on a 15.5 GB / 8 GB-VRAM home box that already runs SD 1.5
image-gen and Whisper passive listening. Measured solo this session:
chatterbox_nano warm **RTF 1.13-1.33**, **peak RSS ~4.1-4.2 GB** for one 22-second page - a quarter of system
RAM. Fidelity measured flawlessly while the topology change goes unmeasured is how a first soak becomes a
surprise, so the gate is pre-registered here even though it runs later. Measure a realistic **>= 8-page book
build** with one SD 1.5 job in flight and the passive STT loop live; all four must hold:

- **CR-1 memory:** >= **2.0 GB** free system RAM at the peak, no swap thrash, no OOM kill, whole build.
- **CR-2 throughput:** the book's audio builds in <= **10 min** wall clock, and the last page's RTF is <=
  **1.3x** the first page's (no swap or thermal cliff).
- **CR-3 no collateral:** passive-listening STT latency stays within **1.5x** its solo baseline and the
  image-gen circuit breaker does not open during the build.
- **CR-4 degradation is real:** with the clone engine forced to fail, the book still builds with Kokoro and
  the kiosk plays it - verified, not assumed.

A panel GO is written **`GO (voice) - CONDITIONAL on Gate CR`**. Shipping cloned narrator voices needs both;
`GO (voice)` + failed Gate CR ships Kokoro.
