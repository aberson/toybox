# Storytime spike 2 -- operator runbook

End-to-end for the voice-clone audition. The *instrument* is
[`storytime-spike2-audition-protocol.md`](storytime-spike2-audition-protocol.md) -- read it
first; this file is the sequence of commands and observation points.

> ## STOP -- one run at a time. There is no lock.
>
> **Never run `scripts\storytime_spike2.py` while a panel is being listened to or scored.**
> Not from a second window, not "just a quick self-test", not to try for a better impostor
> tier while the family listens. The driver has **no lock**: it cannot tell that a session is
> in progress, it will not ask, and it destroys the set without a warning or a non-zero exit.
> The only commands that are safe during a listening or scoring window are `--dry-run`,
> `--verify-manifest`, and the scorer.
>
> Every non-dry-run invocation of `scripts\storytime_spike2.py` **deletes the current
> listening set before it renders anything**. Its first act is `clearing previous outputs
> (D1)`, which removes every `*.wav` / `*.txt` / `*.md` from `audition\clips\` and
> everything from `audition\src\`, `work\`, `refs\` and the raw renders. Nothing checks
> whether another run, or a family listening session, is using them.
>
> A second run started while the family is mid-listen destroys the set they are listening
> to, silently and instantly. Only the `key\` directory survives -- and a key on its own
> cannot rebuild a clip.
>
> Measured on 2026-08-31 against a finished 16-clip set: a second driver invocation printed
> `listening ...\clips: removed 28 file(s)` (plus `src` 17, raw renders 14, work 22, staged
> refs 12) **before rendering anything**, and no prompt, warning or exit code marked the
> loss. The set had to be restored from a copy taken beforehand.
>
> **Rules until a lock exists (see "What is still missing", below):**
>
> - One terminal window drives the spike. Do not start the driver from a second window.
> - Once section 8 has built a set, run **nothing** but `--dry-run`, `--verify-manifest`
>   and the scorer until the verdict is written. Those three write nothing to `clips\`.
> - This covers the whole window from "the set is built" to "the verdict doc is written" --
>   the listening session, the gap between the two children's turns, the transcription pass,
>   and every re-score after fixing a typo. A destroyed set cannot be re-created: the render
>   is stochastic, so a re-run produces *different clips*, and the scores on paper no longer
>   describe anything.
> - Copy the listening dir to the iPad and play from the **copy** (section 9 requires this
>   anyway). That protects the *listening*, not the *scoring*: the scorer reads the sealed
>   `manifest.json` out of `src\` **and** re-hashes the opaque clips in the listening dir
>   against the KEY, so losing either directory still ends the round with no verdict.
> - A concurrent run is not merely destructive, it can also crash the *first* run: an
>   observed collision on the fixed render dir killed a live run with a raw
>   `FileNotFoundError` traceback out of `channel_match` and left a half-populated `src\`.

## 1. What this decides

**One question:** do we ship toybox-storytime with **cloned parent narrator voices**, or
with Kokoro's stock voices?

The answer comes from a blind family listen, not a spec sheet. GO needs *both* parent
voices to clear, on at least one engine, on identity **and** quality, against a
gender-matched impostor control. Everything below exists to keep that listen honest.

## 2. Which engines can actually render today

| Engine | Role | State | Notes |
|---|---|---|---|
| **Kokoro-82M** (`tts` extra, project `.venv`) | anchors only -- **cannot clone** | INSTALLED, renders | Produces the `KOKORO` known-good/known-garbage anchor and (degraded through ffmpeg) the `LOFI` anchor. Warm RTF **0.256** -- the production bar. |
| **Chatterbox Nano** (CPU, `.coqui-venv-chatterbox`) | candidate | **INSTALLED, renders** | The engine this spike actually measures. Warm RTF **1.13-1.33** -- about 4.6x Kokoro, and it crosses realtime. Peak RSS ~4.2 GB. Emits `pcm_f32le`; the driver normalizes it. Non-deterministic (no seed exposed). |
| **NeuTTS Air** (CPU, `.coqui-venv-neutts`) | candidate | **BLOCKED -- has never rendered a single clip** | Install is fully proven on Windows; rendering is not. Its weights are Hugging Face `gated:auto` and this box has no `HF_TOKEN`, so every render attempt is a `GatedRepoError` 401 on `neuphonic/neutts-air-q4-gguf` and `neuphonic/neucodec`. Treat it as unavailable until section 13 is done. |

**So the real default path is one engine: Chatterbox Nano.** Every command below carries
`--engines chatterbox` for that reason. The two-engine run is an *upgrade*, and it is gated
on the optional step in section 13 -- do it before you start, or not at all.

Leaving `--engines chatterbox` off does **not** quietly fall back to one engine: NeuTTS
becomes a hard blocker and the run stops. Observed with no token set: `engine neutts
MISSING ENV HF_TOKEN`, a `BLOCKERS` list, `Nothing was rendered.`, exit code **3**, no
blind set. That is correct fail-closed behaviour, and it is why the flag is in every
command below.

**What one engine costs you.** The matrix is **16 cells, not 24**: 4 candidates
(2 voices x 2 pages), 4 impostors (2 impostor voices x 2 pages), 2 KOKORO, 2 LOFI, 4 HUMAN.
Adding NeuTTS adds 4 candidates and 4 impostors, for 24. A one-engine panel is still a
panel -- protocol section 9's *One-engine caveat* binds only the wording of the verdict: it
may return GO, RETRY, VOID or **`NO-GO (chatterbox_nano)`**, and may **not** conclude that
local zero-shot cloning in general is not good enough. Write the engine roster into the
verdict line itself.

> **Do not believe the driver's own subset banner on this point.** It prints
> `Protocol section 8 allows GO on one engine, but NO-GO requires BOTH engines to fail. A
> subset run can never license a NO-GO verdict.` Both halves are wrong: the rule lives in
> protocol **section 9** (section 8 is the scoring sheet), and section 9 explicitly permits
> `NO-GO (chatterbox_nano)`. The protocol wins; see "Console text that is stale" in
> section 10.

## 3. How to invoke the driver

Run the driver with the project venv's interpreter **directly**:

Run in: this window @ toybox - Model: Opus (default)

```powershell
cd $env:USERPROFILE\dev\toybox
.venv\Scripts\python.exe scripts\storytime_spike2.py --help
```

Do **not** use `uv run` here. `uv run` re-syncs the project environment first, and a bare
sync **strips** this project's optional extras -- which removes the `tts` extra and takes
Kokoro out of the venv mid-spike, killing the anchors the whole panel is calibrated on.

If that has already happened (`is_tts_capable() is False`, or `toybox.tts` import errors),
recover with **both extras in one command** -- a single-extra sync strips the other:

Run in: this window @ toybox - Model: Opus (default)

```powershell
uv sync --extra image_gen --extra tts
```

```powershell
.venv\Scripts\python.exe -m toybox.tts --download
```

## 4. Prerequisite -- the recording session

Parents record per [`voice-recording-session.md`](voice-recording-session.md). That is
**ten parent files**, plus **up to six impostor files**, all in
`data\storytime\raw-recordings\` as `.wav`, `.m4a`, or `.mp3` (exactly one extension per
stem).

| What | Files | Used as | Accepted length |
|---|---|---|---|
| 3 reference takes per parent | `mom_take1..3`, `dad_take1..3` | the cloning reference | 15-30 s |
| each parent reads both frozen pages aloud | `mom_page1`, `mom_page2`, `dad_page1`, `dad_page2` | the **HUMAN** ceiling anchor | 20-100 s |
| 3 takes per gender from a non-family adult | `impostor_female_take1..3`, `impostor_male_take1..3` | the **IMPOSTOR** false-accept control (Tier A) | 15-30 s |

The page reads are **held out of the cloning reference set** -- never fed to an engine as a
reference. That separation is what makes HUMAN a ceiling instead of a mirror. Takes and
page reads must be recorded in the **same sitting, same room, same mic**; a ceiling anchor
captured under different conditions is not a ceiling. Page text: appendix A.

If the four page reads are missing, their cells fail with
`missing <stem>.{wav,m4a,mp3}`, nothing gets packaged, and the panel would have been VOID
anyway -- validity gates 2 and 3 are both computed against HUMAN.

**The impostor files decide whether a GO is reachable at all**, so chase them before the
session, not after. With no non-family recordings the driver falls back to channel-matching
a synthetic impostor (Tier B, weaker but still GO-capable); if that match cannot be reached
it declares **Tier C**, and at Tier C Gate 4 is unavailable, the packager refuses to build
the set, and the run exits 1. Full tier table, and the run-count ledger that makes a re-drawn
tier visible: section 8.

## 5. Layout

```text
data\storytime\raw-recordings\      the parent + impostor files as delivered
data\storytime\reference-synthetic\ Kokoro stand-ins + the two impostor references
data\storytime\spike2\
    pages\          page_p1.txt, page_p2.txt   the FROZEN page text (mirrored from code)
    renders\        engine output as emitted
    audition\
        refs\       pre-gated 24 kHz mono references (mom_take1.wav, ...)
        work\       transcripts + QC intermediates
        src\        normalized clips + manifest.json   <- the packager reads this
        clips\      LISTENING DIR (opaque)             <- the family sees only this
        key\        KEY-<seed>-<roster>.json           <- nobody opens this during the session
    selftest\       everything above, for --self-test  (stamped NOT-AN-AUDITION)
    reports\        run-<stamp>.json, score-<stamp>.txt/.json, the verdict doc
```

---

## 6. Step 1 -- self-test the wiring (no recordings needed)

Do this **today**, before anyone records anything. It runs the whole 16-cell matrix against
the synthetic Kokoro references, so it proves the plumbing without spending a family
evening.

Run in: this window @ toybox - Model: Opus (default)

```powershell
cd $env:USERPROFILE\dev\toybox
.venv\Scripts\python.exe scripts\storytime_spike2.py --self-test --engines chatterbox
```

Observed on 2026-08-31 on this box: exit code **0**, wall clock **14.2 minutes** (eight
Chatterbox cells at slower-than-realtime, two of which spent their whole budget, then a
whisper pass over all sixteen). An immediately preceding run of the same command took
**15.3 minutes** and exited **1** -- see the INCOMPLETE note below. Expect the figure to
move: retries are draws, not constants. Abridged, but every line below is copied from the
real run -- not from what the code is supposed to print. It was invoked with
`--seed 20260903` because earlier runs' keys already sat in the key dir; see the
key-collision note below.

```text
== blind packaging
Built blind set: 16 scored clips + 1 unscored warm-up
  listening dir : ...\data\storytime\spike2\selftest\clips
  listeners     : parent-A, parent-B, child-A, child-B (one INDEPENDENT order each)
  playlists     : PLAYLIST-<listener>.txt  (PLAYLIST.txt is an index)
  sheets        : SHEET-<listener>.md
  warm-up       : warmup.wav from lofi_p1.wav -- unscored, excluded from all statistics
                  (outside_scored_set=False)
  warm-up LEAK  : the warm-up is a truncation of the lo-fi garbage anchor ... [disclosed
                  verbatim on every SHEET and PLAYLIST]
  integrity     : 16 clip sha256 verified against the bytes; manifest seal
                  70a6e7dd57ef6bfe... verified (seal-v2)
  impostor tier : B -- the impostor is cloned from a synthetic reference but its CHANNEL
                  (p1) sits within 6.0 dB of the candidates it controls (worst p1 1.7 dB;
                  p10 14.2 dB, diagnostic only), so it is rejectable only on identity
  KEY (hold it) : ...\selftest\key\KEY-20260903-f6086583.json
  KEY-latest    : LEFT ALONE (already points at an earlier run)
  roles         : anchor_garbage=2, anchor_good=6, anchor_impostor=4, candidate=4
  seed          : 20260903  roster f6086583  (re-runnable; never wall-clock seeded)
  channels      : MEASURED on the listening dir after it was built (27 files, 16 scored
                  clips) -- not asserted
      created   : 27/27 files share ONE value (2010-01-01T00:00:00Z) -- zero bits
      modified  : 27/27 files share ONE value (2010-01-01T00:00:00Z) -- zero bits
      size      : 23 distinct values; engine 8 runs / floor 4 (leak=False),
                  role 12 runs / floor 4 (leak=False)
      name      : 27 distinct values; engine 12 runs / floor 4 (leak=False),
                  role 12 runs / floor 4 (leak=False)
  SELF-TEST     : listening dir stamped SELF-TEST-NOT-AN-AUDITION.txt -- NOT an audition

== run summary
  voice         engine           page  role        rtf    audio_s  wer     status
  mom           chatterbox_nano  p1    candidate   1.201  23.4     0.000   OK
  dad           chatterbox_nano  p2    candidate   1.091  29.3     0.060   OK
  anchor        kokoro           p1    a:good      0.368  22.2     0.000   OK
  anchor        lofi             p1    a:garbage   -      21.0     0.000*  OK
  mom           human            p1    a:good      0.266  34.4     0.012   OK
  ... (16 rows)

  OK 16 | FAILED 0 | SKIPPED 0 | clips in ...\selftest\src
  impostor tier: B ...
  tier derivation: gating statistic = p1 floor (between-phrase CHANNEL); tolerance 6.0 dB;
    worst p1 1.7 dB  [p10 worst 14.2 dB -- DIAGNOSTIC ONLY, never gated]
  AUDITION RUN #5 against THIS reference set (digest 1a728a1cfc5d9419...)
  Prior draws, oldest first: #1 B, #2 B, #3 B, #4 B
  This run: B.
  retries: 2 cell(s) needed more than one attempt
           (chatterbox_nano_impostor_dad_p1 x4, chatterbox_nano_impostor_dad_p2 x4)
  manifest: ...\reports\run-selftest-2026-08-31T19-29-07Z.json

  RESULT: complete.
```

Three things in that output are worth pausing on, because they are the self-test behaving
correctly rather than failing:

- **`impostor tier : B` in a self-test is not evidence.** Both the impostor and the
  candidate are Chatterbox clones of Kokoro references, so their between-phrase channels
  match at about -93 dBFS *by construction*; on a neighbouring run the driver printed
  `Tier-B channel match UNAVAILABLE: mom_syn.wav has a between-phrase floor of -120.0 dBFS
  -- that is digital silence, not room tone`, mixed no bed at all, and the cell still came
  out inside tolerance. A self-test Tier B says the arithmetic runs. It does not say the
  room-tone loop works; that has never met a real room. Protocol section 3 says the same
  at more length.
- **`AUDITION RUN #5 ... Prior draws #1 B, #2 B, #3 B, #4 B`.** The run ledger, doing its
  job. See section 8, caveat 2.
- **Two cells spent all four attempts.** That is the declared retry budget doing its job,
  not a fault -- see section 10.

What to check, in this order:

- **exit code 0** and `OK 16 | FAILED 0 | SKIPPED 0`. Run `echo $LASTEXITCODE` if you are
  not sure -- a failing run that still prints a mostly-green table is exactly what this
  check exists for.
- a listening dir really exists at `data\storytime\spike2\selftest\clips\`, holding opaque
  `.wav` files plus one `PLAYLIST-<listener>.txt` and one `SHEET-<listener>.md` per
  listener.
- the dir is stamped `SELF-TEST-NOT-AN-AUDITION.txt`.

**A self-test is a wiring proof and never a quality verdict.** Its "references" *and* its
"human" clips are Kokoro renders, so there is no human ceiling and the identity axis is
meaningless. Every clip it makes is stamped `selftest_standin: true` in the manifest, and a
real run aborts if one is found in the audition tree. Never score it.

**A second self-test run collides with the first run's key.** The key filename is
`KEY-<seed>-<roster-content-hash>.json` and a key file is never overwritten, even under
`--force`. Re-running with the same seed and the same clip roster therefore ends in
`key file already exists`. Pass a fresh `--seed`, or move the old key aside.

Two harmless things you will also see in the console: a `NOTE: running a SUBSET of engines`
banner (its NO-GO sentence is wrong -- see section 2), and one `UnicodeDecodeError`
traceback from a `_readerthread` per Chatterbox cell. The traceback is the driver decoding
the engine subprocess's log output under the Windows cp1252 code page; the cell still
reports `OK` and the clip is still written. **It is noise on a passing cell only** -- if a
cell reports `FAILED`, read the reason it prints and do not attribute it to this.

**A self-test can legitimately come back INCOMPLETE, and it is not a wiring fault.**
Chatterbox Nano is non-deterministic with no seed, and drops a closing sentence on roughly a
third of draws; the per-cell budget is 3 attempts, so a single cell exhausts it about 4% of
the time and a 16-cell matrix hits that somewhere around a quarter of the time. Observed on
2026-08-31, exit **1**:

```text
  mom  chatterbox_nano  p2  candidate  1.009  22.9  0.202*  FAILED  spoken text does not match
    the frozen page (WER 0.202 > 0.100; unmatched span (>= 4 words): 14 reference word(s)
    dropped, 2 hypothesis word(s) invented)
  OK 15 | FAILED 1 | SKIPPED 0
  CANDIDATE COVERAGE FAILED (1): declared parent voice 'mom' has no candidate clip for frozen
    page p2 (has: p1).
  RESULT: INCOMPLETE -- the panel does not cover every declared parent voice on every page.
```

No blind set was built and no clips were left in `clips\`. That is the text gate and the
coverage check doing exactly their job. **For a self-test, just run it again** -- it is a
wiring proof, the clips are stand-ins, and a re-draw costs nothing but wall clock.

**On a real audition the same failure costs more, and you should know that before it
happens.** There is no single-cell re-render (section 10), so recovering one failed candidate
means re-running the whole matrix -- which redraws every other cell **and the impostor tier**.
That is precisely why the run ledger numbers every draw (section 8): a re-run forced by a
text-gate failure is legitimate, and it still has to be visible. Write down why you re-ran.

If a cell FAILS for any other reason, fix it now -- see section 10.

## 7. Step 2 -- dry-run against the real recordings

Once the recordings have landed. This renders nothing and -- unlike a real run -- it
**clears nothing**, so it is safe to run at any time, including mid-listen (verified
2026-08-31: a listening dir of 27 files was still 27 files afterwards).

It is not quite read-*only*, though: it still builds the two **synthetic impostor
references** into `audition\refs\` (`impostor_mom_syn.wav`, `impostor_dad_syn.wav`) because
their build-time contract is part of what the dry run checks. Those two files are derived,
deterministic, and cleared by the next real run's D1 sweep. Nothing else in the tree is
touched.

Run in: this window @ toybox - Model: Opus (default)

```powershell
.venv\Scripts\python.exe scripts\storytime_spike2.py --dry-run --engines chatterbox
```

Observe, and do not proceed past any of these:

- **every reference take passes the pre-gate** -- 15-30 s for a take (20-100 s for a page
  read), peak below -1 dBFS (no clipping), room tone at or below -50 dBFS, one speaker. A
  failing take is **re-recorded, never rendered from**; rendering from a bad reference
  produces a NO-GO that blames the engine for a microphone. Swap in `_take2` / `_take3` and
  re-run this block.
- **all four HUMAN cells are PLANNED, not FAILED.** A `missing mom_page1.{wav,m4a,mp3}`
  line means the ceiling anchor was never recorded -- go back to section 4.
- **the impostor line.** `impostor_mom: N REAL non-family take(s) found` means Tier A is in
  play. Its absence means the run will have to earn Tier B by channel-matching, and may
  land on Tier C.
- **both pages present and 60-110 words**, matching the frozen text in code, with their
  sha256 printed.
- **the text-detector calibration line** -- `N green fixture(s) pass clean ... M red
  fixture(s) all caught`. This red/green set is re-classified on **every** invocation and a
  single misclassification aborts the run; it is the proof that the text gate can still
  fail.
- **the engine roster** -- `engine chatterbox  ready`.
- **`ffmpeg` and `ffprobe` found on PATH.** Without ffmpeg there is no EBU R128 loudness
  normalization, and loudness is a tell and a quality confound; without ffprobe the
  no-identifying-metadata assert cannot run, and an unproven blinding is not a blinding.

Exit code **3** means the dry run found blockers and lists them under `BLOCKERS (n):`, with
`Nothing was rendered.` Fix them; do not render around them. Exit code **0** prints
`no blockers; the audition run is clear to proceed.`

Observed on 2026-08-31 with an **empty** `raw-recordings\` (exit **3**), which is what a
correct fail-closed looks like before anyone has recorded:

```text
  engine chatterbox  ready
  seed: 20260830 (never wall-clock)

== text-detector calibration (H2 -- red / green fixtures)
  9 green fixture(s) pass clean (worst WER 0.048, worst unmatched span 2 words);
  10 red fixture(s) all caught (best-hidden WER 0.024) -- thresholds: WER 0.10,
  span 4 words, short-repeat 2-4-grams over the final 20 words

== reference recordings
  none found under ...\data\storytime\raw-recordings

== plan matrix (16 cells)
  mom           chatterbox_nano  p1    candidate   FAILED  no usable reference take for mom
  impostor_mom  chatterbox_nano  p1    a:impostor  PLANNED -
  anchor        kokoro           p1    a:good      PLANNED -
  mom           human            p1    a:good      FAILED  missing mom_page1.{wav,m4a,mp3} ...

== dry run summary
  renderable now: 8 / 16 cells
  BLOCKERS (11):
    - no reference recordings discovered
    - voice mom has no usable reference take
    ...
  Nothing was rendered. Fix the blockers, then re-run --dry-run.
```

**Two things the dry run does not do:** it skips the capture pre-gate red/green calibration
(that block is guarded by `if not args.dry_run`), and it never measures a rendered clip, so
it cannot tell you the impostor tier. You get both only on the real run, in section 8.

## 8. Step 3 -- render for real

Only after section 7 exits 0. Budget a few minutes per Chatterbox cell -- it runs slower
than realtime, and a cell that needs a retry costs that again.

**Re-read the STOP box at the top of this file before you press enter.** This command
deletes the previous listening set.

Run in: this window @ toybox - Model: Opus (default)

```powershell
.venv\Scripts\python.exe scripts\storytime_spike2.py --engines chatterbox
```

Observe:

- **the capture pre-gate calibration banner**, which only runs here and not in a dry run.
  **Three** anchors, one green and two red, all deterministic. Observed 2026-08-31:

  ```text
  == capture pre-gate calibration (red / green anchors)
    GREEN ref_synthetic_af_heart.wav + -62 dBFS room tone: peak -3.7, floor -62.3 dBFS ->
      accepted | RED-1 (-40 dBFS tone, -0.2 dBFS peak): rejected for peak -0.2 dBFS not below
      -1.0 | noise floor -37.0 dBFS above -50.0 | RED-2 (bare synthetic as a capture, floor
      -92.9 dBFS < -75.0): rejected as not-a-recording
  ```

  Read it as the gate's own band: **RED-1** is too loud and clipped, **RED-2** is too *quiet*
  to have come from a microphone, and **GREEN** is the clean synthetic with a plausible
  -62 dBFS room-tone bed mixed in, sitting between them. RED-2 is the newer of the two and it
  is the one that stops a re-encoded TTS render being accepted as a parent's recording; a
  green anchor that is a bare synthetic could not co-exist with it, which is why the green
  anchor now carries a bed. If the calibration aborts, no reference verdict from this run is
  trustworthy.
- **the advisory lines under each driver-rendered reference.** In `--self-test` every
  reference is a Kokoro render, so each one prints
  `advisory (capture pre-gate does not apply to a driver-rendered reference): between-phrase
  floor -92.9 dBFS is below -75.0 dBFS. THIS FILE LOOKS SYNTHETIC, NOT RECORDED`. That is
  correct and expected there. **On a real run those lines must not appear against a parent's
  file** -- if one does, the recording is not a recording, and the run aborts naming every
  such file at once.
- `OK 16 | FAILED 0 | SKIPPED 0`. **Any FAILED cell aborts the blind packaging** -- a
  partial clip set is not a panel set, and the run exits 1 with `RESULT: INCOMPLETE`. The
  driver prints the exact error per cell; it never substitutes a different engine variant,
  voice, take, or a shorter text.
- **the retry line** -- `retries: N cell(s) needed more than one attempt (<label> xK ...)`.
  N is a headline number for the verdict doc; see "the retry policy" in section 10.
- the **mechanical text-fidelity gate** (protocol section 4) passed every candidate: WER
  <= 0.10 against the frozen page, no repeated 5-gram, no 2-4-gram short repeat, no
  unmatched span of 4+ words in either direction. `LOFI` is exempt (its row carries a `*`)
  and its WER is reported rather than gated. The HUMAN **capture** clips carry no `*` but
  are gated on the structural checks alone: the run prints a `capture WER:` banner saying
  `no capture-WER calibration on disk ... MAX_CELL_WER was measured on clean synthetic TTS
  ONLY and is not applied to recordings`. Read a row's `wer_gate` in the manifest for
  exactly what was enforced on it.
- **the impostor tier line** -- `impostor tier : <A|B|C> -- <reason>`. This is the single
  field that decides whether a GO is reachable at all, so read it carefully. It is **derived
  from noise floors measured on the final rendered clips**, never from a flag, and since
  `seal-v2` it rides **inside the manifest seal** along with `gate4_valid` and `go_capable` --
  a one-character edit from `C` to `B` is a seal break that section 11a catches, not a silent
  upgrade.

  | Tier | What it means | What it means for you |
  |---|---|---|
  | **A** | the impostor was cloned from a **real non-family adult**, recorded on the same phone in the same room as the parents | Gate 4 valid; **GO reachable**, and the tier does not depend on a lucky render draw. This is the one to aim for |
  | **B** | no such recording existed, so the driver mixed room tone **measured from the accepted parent reference** into a synthetic stranger and re-rendered until the impostor's floor landed within **6.0 dB** of the page+gender-matched candidates | Gate 4 valid; **GO reachable**, but weaker -- see the two caveats below |
  | **C** | neither -- the impostor is a clean synthetic that a listener can reject on hiss alone, carrying zero identity information | **Gate 4 UNAVAILABLE, GO unreachable.** The driver prints `GATE 4 IS INVALID at Tier C`, the packager **refuses** to build the set, and the run exits 1 |

  **What Tier C actually costs.** RETRY, VOID and `NO-GO (chatterbox_nano)` all remain
  available and gates 1-3 remain measurable, so a Tier C set is a legitimate *quality-only*
  listen. What it cannot do is come back yes. A Tier C run is therefore not a set you listen
  to now and hope to score as a GO later. Fix the input -- record the impostor takes
  (section 4) -- and render again.

  **Caveat 1: the gating statistic is p1, and only p1.** p1 is the 1st percentile of 20 ms
  frame RMS -- the between-phrase channel, which is the thing a listener could reject an
  impostor on for free. p10 is the 10th percentile, which mostly measures how much of a clip
  is *pauses*. The tier used to be `max(|dp1|, |dp10|)` and that made GO-capability a coin
  flip: over eight self-test runs on this box with an identical reference set, worst `|dp10|`
  ranged 4.9-37.1 dB against a 6.0 dB tolerance while worst `|dp1|` ranged 0.3-13.7 dB, and
  one run was declared Tier C on a draw whose channel matched to 1.2 dB. p10 is still printed
  beside p1 as a diagnostic. **A large p10 next to a small p1 is not a problem** -- it is the
  reason the criterion changed.

  **Caveat 1b: the per-attempt `channel p1 ... p10 ... (worst NN dB ... tol 6.0)` lines are
  NOT the tier.** The Tier-B convergence loop still scores each attempt on `max(|dp1|,|dp10|)`
  and picks the attempt that minimises it, while the **tier** is decided on `|dp1|` alone. So
  an impostor cell routinely burns its whole 4-attempt budget printing lines like
  `channel p1 +2.0 p10 +20.3 (worst 20.3 dB ... tol 6.0)` and the run still, correctly, derives
  **Tier B** -- because 2.0 dB is inside the 6.0 dB tolerance on the statistic that gates.
  Observed verbatim on 2026-08-31. **Read the `impostor tier :` line, not the attempt lines.**
  (This mismatch is a code defect: the loop should optimise the statistic the gate reads. It is
  listed under "What is still missing" -- it wastes attempts and can pick an attempt with a
  worse p1 than one it discarded. It does not make the tier wrong; the tier is re-derived from
  the final clips.)

  **Caveat 2: read the run number before you trust the tier.** The impostor is a stochastic
  render, so re-running redraws it, and nothing stops an operator from re-running until a B
  appears. Re-runs are therefore not blocked, they are **logged**. Every run prints, before it
  renders anything:

  ```text
  == audition run count (Z2 -- re-rolls are legible, not blocked)
    AUDITION RUN #4 against THIS reference set (digest 1a728a1cfc5d9419...)
    Prior draws, oldest first: #1 B, #2 B, #3 B
    READ THIS BEFORE TRUSTING A GO-CAPABLE TIER: the impostor is a stochastic render, so
    re-running redraws it. 3 prior draw(s) were made against these same recordings (0
    abandoned before a tier was derived). A tier that appears on run #4 is weaker evidence
    than the same tier on run #1.
    Ledger: $env:USERPROFILE\dev\toybox\data\storytime\spike2\audition-run-ledger.json
  ```

  The number is reserved **before** rendering starts, keyed to the **reference set** (its
  digest, not the run), so a run you kill the moment its tier comes out C still leaves a row
  with `tier: null`. Changing which recordings are in `raw-recordings\` legitimately starts a
  new series; re-rolling the renders over the same recordings does not. The run count, the
  prior draws and their tiers ride in `manifest.json` (`audition_run_ledger`) and in
  `reports\run-<stamp>.json`.

  **Copy `AUDITION RUN #N` and the prior-draw list into the verdict doc.** "Tier B on run 1 of
  1" and "Tier B on run 7 of 7 after six C's" are different artifacts, and only the artifact
  shows which one you have. If you find yourself re-running for a better tier, the honest move
  is to stop and go get the Tier-A recordings -- Part 3 of `voice-recording-session.md` --
  because that is the one path to a tier that does not depend on a draw at all.
- `Built blind set: 16 scored clips + 1 unscored warm-up` and the key path.
- **the `channels :` block** -- four rows, `created` / `modified` / `size` / `name`, each
  **measured on the listening dir after it was built**, never asserted. `created` and
  `modified` must read `27/27 files share ONE value ... -- zero bits`: both stamps are set
  explicitly, so no date sort can order the folder. (Creation time is the one that used to
  leak: `os.utime` does not touch it on NTFS, and the clips are written in roster order,
  which is grouped by engine.) `size` and `name` cannot be stamped, so they are measured
  instead and must show `leak=False` -- `runs` well above the `floor`. **Any settable stamp
  that is not uniform, or any sort that rebuilds the engine or role grouping, is a refusal
  (exit 2), never a warning.** Section 9's "sort by NAME" rule still stands anyway: the
  check protects against a recoverable ordering, not against a lucky guess.
- the printed **seed**. Write it into the report -- the same `src\` plus the same seed
  reproduces the exact blinding, which is how a second party confirms nobody hand-picked
  the order.
- the **run json**, `data\storytime\spike2\reports\run-<stamp>.json`. It carries the
  impostor tier and its measured detail, `gate4_valid`, `go_capable`, the full attempt log
  with every attempt's WER, the detector calibration, and the per-clip manifest rows. It is
  the machine-readable half of the verdict doc.

The packager **refuses, exit 2, rather than warning**: a clip the manifest does not
attribute, an on-disk `.wav` the manifest does not list, a clip whose bytes do not match
its manifest `sha256`, a broken manifest seal, a scored row with no driver-run text-gate
verdict bound to its own digest, a clip that is not 24 kHz mono 16-bit PCM, a clip under
5 s, two byte-identical clips, a missing known-good / known-garbage / **impostor** anchor,
a set missing any of HUMAN / KOKORO / LOFI, a size ordering that rebuilds the grouping, a
stand-in clip in a real run, a Tier C set, or a key file that already exists. Each refusal
names what is wrong and what to do.

**If you look at the run output in detail, you are an observer, not a blind scorer**
(protocol section 6). Ideally the person who runs this step does not score.

### 8a. Integrity check -- run this before the clips leave the box

Protocol section 4 requires the manifest integrity check **twice**: here, immediately before
you copy anything to the iPad, and again immediately before scoring (section 11a). This is
the first of the two. It writes nothing and touches no clip, so it is safe to run at any
time -- including while a set is being listened to.

Run in: this window @ toybox - Model: Opus (default)

```powershell
.venv\Scripts\python.exe scripts\storytime_spike2.py --verify-manifest data\storytime\spike2\audition\src
```

```powershell
echo $LASTEXITCODE
```

**What a clean result looks like** -- exit code **0**, one `OK:` line, nothing else.
Observed on 2026-08-31 against a real sealed render dir:

```text
toybox storytime spike 2 -- manifest integrity check (R1)
  dir: $env:USERPROFILE\dev\toybox\data\storytime\spike2\selftest\src
  OK: every clip's sha256 matches its bytes; the seal-v2 seal matches the attributions AND
  the decision-bearing top-level fields (mode, impostor_tier, gate4_valid, go_capable,
  parent_voices, engines, seed); every row carries the text gate's own wer_gated/wer_checks
  results; and the impostor tier re-derives from the audio.
```

Read that line as separate claims, because it is **six** separate checks:

| The claim | What its failure would mean |
|---|---|
| every clip's sha256 matches its bytes | a clip was swapped, re-rendered by hand, or truncated by a half-finished copy |
| the manifest is sealed with **this** driver's seal version | a `seal-v1` manifest, which sealed the clip rows only. Rejected by name, never compared against a v2 digest |
| the `seal-v2` seal matches | **something under the seal changed** -- either a per-clip attribution, or one of the seven decision-bearing top-level fields |
| every row carries `wer_gated` / `wer_checks` | a row was added that the driver's own text gate never read; it cannot be scored |
| the impostor tier re-derives from the audio | the recorded tier disagrees with the floors actually on disk |
| candidate coverage holds for every parent voice | a voice is missing a page, so Gate 4's page-matched subtraction has nothing to subtract for it |

The last one fires on its own, without any tampering, whenever a render was incomplete.
Observed on 2026-08-31 against a run whose `chatterbox_nano_mom_p2` cell exhausted its retry
budget -- exit **2**:

```text
  FAILED (1 problem(s)):
    - declared parent voice 'mom' has no candidate clip for frozen page p2 (has: p1). Gate 4's
      subtraction is page-matched, so a missing page leaves that voice's impostor comparison
      unmatched.
```

**What a seal break looks like** -- exit code **2**, a `FAILED (n problem(s)):` block, and one
line per problem naming the file or the field. Executed on 2026-08-31 on a **copy** of a real
sealed manifest by flipping exactly one boolean, `go_capable` from `false` to `true`: no clip
byte changed, and the recorded `seal` string was left exactly as the run wrote it. Under
`seal-v1` that edit was invisible. Under `seal-v2`:

```text
  FAILED (1 problem(s)):
    - SEAL BROKEN: manifest records 2ae9290e8eccbbcf..., the sealed content hashes to
      0a2935aaf2a89135.... Something under the seal-v2 seal has changed since the run wrote
      it -- either a per-clip attribution (sha256/file/engine/voice/page/anchor_role/gender/
      wer_gated) or one of the decision-bearing top-level fields (mode, impostor_tier,
      gate4_valid, go_capable, parent_voices, engines, seed).

  A manifest that does not match its own bytes cannot attribute a panel. Re-render; do NOT
  hand-repair.
```

A broken seal **voids the panel**. It is not a warning and there is no repair path: hand-editing
a manifest back into agreement produces a manifest that agrees with itself and with nothing
else. Re-render (section 8). Record the failure in the verdict doc either way.

Two things this step is specifically for, both of which have been executed against this
harness and both of which move a verdict:

- `impostor_tier` and `gate4_valid` decide whether Gate 4 -- and therefore GO -- exists at all.
  Under `seal-v1` they sat **outside** the seal, so editing `C` to `B` in a text editor moved
  no sealed byte and the scorer returned `GO`, exit 0, on a panel that could not license one.
  `seal-v2` covers them; **this command is what checks the seal.**
- `parent_voices` decides which voices the GO bar has to clear. Trimming it to one parent
  turned a RETRY into a `GO`, exit 0, whose own reason line read "every parent voice (mom)".

Then prepare the paper for the listen -- see section 9.

## 9. Step 4 -- run the family listen

### Before anyone sits down: two different sheets

The packager writes **one `SHEET-<listener>.md` per listener from a single template**, and
that template is an **adults-only** document: it prints the two 1-5 scales, the "own voice"
tick, the disqualifying-artifact list, *and* a children's table. Handing it to a child
shows them the whole instrument and coaches the one answer we want uncoached.

| Who | What they get | Where it comes from |
|---|---|---|
| each adult | `SHEET-<adult>.md`, printed. **Write ADULTS ONLY across the top.** Ignore its "Children's sheet" table -- it is not for this listener. | the packager, in the listening dir |
| each child | a child answer card -- **one question, nothing else**. The child never reads it; the adult asking writes on it. | generate it, below |

**Add the missing referent column by hand.** Protocol section 8 requires each adult row to
name *which family member this most sounds like* before the identity number, because an
unfamiliar voice of a familiar gender has nothing to be similar **to** and two listeners
will otherwise silently answer different questions. The packager's template does not print
that column. Rule a `sounds most like: A / B / neither` column onto each adult sheet before
you print it, and transcribe it into the `note` field in section 11c.

Generate one child card per child from the run's own KEY, so the rows are in that child's
play order and nobody transcribes from the wrong sheet:

Run in: this window @ toybox - Model: Opus (default)

```powershell
.venv\Scripts\python.exe scripts\storytime_spike2_score.py --key data\storytime\spike2\audition\key\KEY-<seed>-<roster>.json --emit-templates data\storytime\spike2\audition\scores
```

That writes `SCORES-<listener>.txt` for every listener. The **child** ones already contain
only the forced-choice columns (`token | mommy/daddy/robot/somebody-else | sure y/n |
note`) with one row per clip in that child's order -- print those as the child cards. Keep
the adult `SCORES-*.txt` files closed until section 11; they are the transcription target,
not a listening sheet.

Write this at the top of each child card, and say exactly this and nothing more:

> **"I'm going to play some voices. After each one, tell me: who is talking?
> Mommy, Daddy, the robot, or somebody else?"**

Do not offer the 1-5 scales to a child, do not read the artifact list to them, and do not
say how many of each kind there are.

### The session

- **Kiosk iPad, Safari, SPEAKER not headphones.** Fixed volume, same room, same distance,
  every clip. Headphones or a desktop monitor measure a different product.
- **Copy the listening dir to the iPad and play it from there.** Don't let anyone browse
  the folder listing. This also keeps the family's copy alive if a later command clears
  the source dir (see the STOP box).
- **Sort by NAME.** Never by date or size. Every file carries the same fixed **created**
  *and* **modified** stamp -- both are set explicitly and both are measured on the built
  folder, so a date sort has literally zero bits to order on (section 8's `channels :`
  block). Size and name are measured too and must show `leak=False`. The checks guard
  against a *recoverable* ordering, not against someone reading tea leaves, so sort by name
  regardless.
- **Each listener runs their own pass, in their own order.** The packager writes an
  independent permutation per listener, so `PLAYLIST-parent-A.txt` and
  `PLAYLIST-parent-B.txt` are different orders on purpose. Play strictly the order on that
  listener's own playlist. `PLAYLIST.txt` is an **index of the per-listener files** and is
  marked `DO NOT PLAY FROM THIS FILE` -- it is not a play order.
- **Slot 0 is an unscored warm-up.** Play it, talk about it, calibrate the 1-5 scales on
  it, and **do not score it** -- it has no row on any sheet and is excluded from every
  statistic. The sheet discloses where the warm-up came from; if it says the warm-up is an
  in-set fallback rather than outside material, that disclosure goes in the verdict doc.
- **One replay per clip maximum**, ticked on the sheet.
- Scores go on paper **before** any discussion. No talking between clips.
- Minimum panel: **2 adults** (both parents -- each is the non-owner for the other's voice)
  **+ 2 children**. Below 2 blind adults at least one voice has no non-owner scorer, so the
  scorer returns **VOID** by construction -- an evening spent, no verdict.
- Anyone who has already heard a candidate clip marks **Blind: no** -- observer-only,
  excluded.
- The children's forced choice is *"Who is talking? Mommy / Daddy / the robot / somebody
  else."* One answer per clip. **Ask each child separately, out of earshot of the other,
  and write the first child's answer down before the second is asked** -- two children
  answering in one room produce one answer, not two.
- Catch trials run both ways. `HUMAN` clips: the child must name the right parent.
  `IMPOSTOR` clips: the child must **not** name a parent. A child who fails either has
  their trials marked void **for the report**; record which and why.
- **The children's answer is reported beside the verdict and gates nothing** -- not GO, not
  NO-GO, not RETRY (protocol section 7). Do not let the table talk itself into treating it
  as the result.

## 10. If a cell FAILS

| Symptom | Do this |
|---|---|
| `engine neutts  MISSING ENV HF_TOKEN` | you are on the default one-engine path -- pass `--engines chatterbox` so the roster is explicit, or do section 13 first |
| `TOYBOX_TTS_STUB is set` abort | clear the env var. The stub emits a 0.1 s **tone**; a stub anchor makes the whole panel unmeasurable |
| `is_tts_capable() is False` | section 3's recovery pair: `uv sync --extra image_gen --extra tts`, then `-m toybox.tts --download` |
| `ffmpeg: NOT FOUND` / `ffprobe: NOT FOUND` | install it; there is no in-python equivalent for R128 here, and without ffprobe the blinding assert cannot run |
| reference pre-gate failure | re-record or swap takes. Never render from a failing reference |
| `missing mom_page1.{wav,m4a,mp3}` (or any `*_page*`) | the HUMAN ceiling read was never recorded. Section 4 |
| `no usable reference take for <voice>` | all three takes failed QC. Re-record; check the length window first (15-30 s) |
| text-fidelity gate failure that survives the driver's own retries | the cell FAILS and the run exits 1. Re-run the whole driver, or fix the input first. Do not hand-render -- see below |
| `GATE 4 IS INVALID at Tier C` | the impostor is not a control. Record the impostor takes (section 4) and render again. Do not listen to a Tier C set expecting a GO |
| `key file already exists ... Refusing even under --force` | you re-blinded the same roster under the same seed. Move the old key aside or pass a different `--seed` |
| `handoff dir ... holds N entry/entries the driver did not produce` | something wrote into `audition\src\` by hand. **Nothing was deleted.** Move the foreign files aside and re-run |

### The retry policy -- the driver already does this for you

Chatterbox Nano is non-deterministic and has been observed to silently drop a whole closing
sentence on roughly a third of draws. The driver therefore retries **inside the run**, on a
declared and bounded budget:

- **3 attempts** for any clip the driver can re-render, **4** for an impostor (whose extra
  attempt may be spent on the Tier-B channel match instead of the text gate), and
  **exactly 1** for a microphone capture -- a recording cannot be re-rolled.
- The **first passing attempt is kept**. A failing clip is **never** kept.
- Every attempt is logged with its measured WER and the reason it failed, and the attempt
  count lands per clip in the manifest and in `reports\run-<stamp>.json`.

Two consequences for you:

- **Do not re-run the driver to "try for a better draw".** The bounded retry is the
  measurement; re-rolling the whole matrix until the numbers look nicer is best-of-N
  selection on the metric being reported. If a cell exhausts its budget, that is the
  result: fix the input or accept the FAILED run.
- **Put the retry count in the verdict as a headline number.** A set that needed six
  retries is a different result from a set that needed none, even if every clip ends up
  passing. It is a separate number from the RETRY *rounds* in section 11 -- that budget of
  2 counts whole re-run panels. Do not spend one against the other.

### There is no hand-render path into the panel

Earlier revisions of this runbook told you to render one cell by hand, normalize it, and
add a `manifest.json` entry. **That is deleted: it is unsafe and it no longer works.**
Verified against the code:

- the driver has **no single-cell flag** -- `--help` offers `--dry-run`, `--self-test`,
  `--engines`, `--timeout`, `--skip-blind`, `--seed`, `--verify-manifest`,
  `--calibrate-capture-wer`, `--calibrate-page`, `--write-calibration`, and nothing that
  re-renders one named cell;
- a clip's `wer_gated` flag is true **only** when this driver ran the text gate on the
  exact bytes on disk, and the gate records the digest it ran against;
- the packager **refuses** any scored row without such a verdict, so a hand-made entry is
  rejected outright;
- the manifest carries a per-clip `sha256` plus a run **seal** over every attribution, so
  hand-editing a field or swapping a clip's bytes is caught by `--verify-manifest` and by
  the packager.

The supported recovery for a bad cell is: **fix the input, re-run the driver.** A whole
re-render is cheaper than an unmeasurable panel.

The per-engine CLI still exists, and is still useful -- but only **outside** the audition
tree, as a smoke test that the engine itself works. Its output can never enter a panel, so
write it somewhere the driver does not own:

Run in: this window @ toybox - Model: Opus (default)

```powershell
.coqui-venv-chatterbox\Scripts\python.exe scripts\spike2_render_chatterbox.py --ref data\storytime\reference-synthetic\ref_synthetic_af_heart.wav --text-file data\storytime\spike2\pages\page_p1.txt --out $env:TEMP\chatterbox-smoke.wav
```

It prints the engine's own progress bars (`S3 Token -> Mel Inference...`, a `0/1000` bar)
and then **one JSON metrics line**, and exits 0. Executed 2026-08-31: `"variant": "Nano",
"device": "cpu", "torch": "2.6.0+cpu", "sr": 24000, "audio_sec": 22.28, "rtf": 1.1705,
"peak_rss_mb": 4246.4`, exit **0**. Any of `variant != "Nano"`, a CUDA torch, or
`sr != 24000` is an abort rather than a fallback. The
shipped synthetic reference is used here because it always exists; once a real run has
staged the parents' references you can point `--ref` at
`data\storytime\spike2\audition\refs\<stem>.wav` instead.

Never write a hand render into `audition\src\` or `audition\clips\`. The driver treats a
foreign file in `src\` as an abort (nothing is deleted, but the run stops), and the
packager treats an unlisted `.wav` as grounds to refuse the whole set.

### Console text that is stale

Two strings the driver prints are wrong, and the protocol wins in both cases. Read past
them:

| Printed | Wrong how | Actually |
|---|---|---|
| `Protocol section 8 allows GO on one engine, but NO-GO requires BOTH engines to fail. A subset run can never license a NO-GO verdict.` | wrong section **and** wrong rule | protocol **section 9**, *One-engine caveat*: a one-engine panel may return GO, RETRY, VOID or `NO-GO (chatterbox_nano)`. Section 8 is the scoring sheet |
| `REJECTED (capture pre-gate, protocol section 8): ...` | wrong section | the capture QC is protocol **section 4** |

(The same wrong "section 8" appears a third time in a source comment above the pre-gate
constants. It is listed in "What is still missing" for the driver's owner.)

## 11. Step 5 -- score it with the scorer, not by hand

**Nobody computes a gate at the kitchen table.** The two adults whose scores are the input
are also the people the GO benefits; hand arithmetic there is the one place in this chain
where the motivated reader and the instrument are the same person.
`scripts\storytime_spike2_score.py` is the authority for the verdict, and **its exit code
is the verdict of record**: `0` GO, `3` NO-GO, `4` RETRY, `5` VOID, `2` ABORT (no verdict
exists).

Four steps, in this order, none skippable:

| | Step | What it gives you |
|---|---|---|
| **11a** | verify the manifest seal | the numbers you are about to score belong to the clips the family heard |
| **11b** | prove the scorer against its own fixtures | the tool that prints the verdict is calibrated |
| **11c** | transcribe every sheet | the paper becomes machine-readable, with no defaults filled in for you |
| **11d** | run the scorer and read the verdict | the verdict, its exit code, and the report files |

Then section 12 un-blinds and writes the verdict doc.

### 11a. Verify the seal -- immediately before scoring, every time

**Do this first, before the scorer, every scoring round -- including a re-score after fixing
one transcription typo.** It is the same command as section 8a and it is required twice for a
reason: section 8a proves the set was intact when it left the box; this run proves nothing has
moved in the hours since, across an iPad copy, a listening session and a transcription pass.

The scorer decides whether Gate 4 exists by **reading** `impostor_tier` out of the manifest.
The scorer does verify the `seal-v2` seal itself, and refuses a `seal-v1` manifest by name, so a
hand-edited tier is caught there too -- but this command adds the two checks the scorer cannot
make from the listening dir alone:

- it re-hashes **every clip in `src\`** against its manifest row (the scorer re-hashes the
  opaque clips in `clips\` against the KEY -- a different set of bytes), and
- it **re-derives the impostor tier from the audio** and compares it to the recorded one, which
  is the only check that can see a tier that is internally consistent and still wrong.

Running it is cheap and it is what makes the tier a measurement rather than a field.

Run in: this window @ toybox - Model: Opus (default)

```powershell
.venv\Scripts\python.exe scripts\storytime_spike2.py --verify-manifest data\storytime\spike2\audition\src
```

```powershell
echo $LASTEXITCODE
```

- **exit 0** and a single `OK:` line -> proceed to 11b. Paste that line into the verdict doc;
  it is the evidence that the numbers you are about to score belong to the clips the family
  heard.
- **exit 2** and a `FAILED (n problem(s)):` block -> **STOP. There is no verdict.** Do not run
  the scorer "just to see". The full clean-versus-broken output, and what each of the four
  claims means, is in section 8a. Record the break, re-render, re-listen.

### 11b. Prove the scorer first

Required before trusting any verdict it produces. It runs its verdict fixtures and its
must-abort fixtures against known answers, and it is the check that catches a scorer that has
drifted away from the driver -- which has actually happened: on 2026-08-31, between the driver
bumping the seal to `seal-v2` and the scorer being updated to match, this command exited **1**
with a `TypeError` out of `compute_seal`. Nothing else in the chain would have told you.

Run in: this window @ toybox - Model: Opus (default)

```powershell
.venv\Scripts\python.exe scripts\storytime_spike2_score.py --self-test
```

```powershell
echo $LASTEXITCODE
```

Observed on 2026-08-31 after the fix, exit code **0** (abridged; the counts are what to check):

```text
  fixture                want     got      detail
  go                     GO       GO       gates failing: none
  tier_c_blocks_go       VOID     VOID     gates failing: none
  go_capable_false_void  VOID     VOID     gates failing: none
  ... (14 rows)

  malformed input must ABORT (exit 2), never score:
  fixture                      result   message must contain
  unfilled_identity            ABORT    has no identity score
  seal_v1_manifest             ABORT    SEAL VERSION MISMATCH
  key_tier_disagrees           ABORT    IMPOSTOR TIER DISAGREEMENT
  sealed_half_family           ABORT    the protocol's parent
  go_capable_absent            ABORT    go_capable
  ... (24 rows)

SELF-TEST PASSED: 14 verdict fixture(s) + 24 abort fixture(s). Every fixture produced its
expected verdict.
```

If this exits anything but 0, the scorer is not calibrated and no verdict it prints is
evidence. Stop and fix it before the family sits down. The fixture **counts** grow as the
scorer's rules are pinned -- do not treat a changed count as a failure; treat a non-zero exit,
or a `want`/`got` mismatch, as one.

### 11c. Transcribe every sheet

Transcribe the paper into the `SCORES-<listener>.txt` files that section 9 generated -- one
file per listener, rows in that listener's play order. If you skipped that step, generate
them now with `--emit-templates` against the run's key.

The blanks are unparseable on purpose: every underscore must be replaced, and a `y / n`
left as printed is refused rather than read as a zero. Three headers have no default and
must be filled per listener:

- `role:` -- `adult` or `child`. The two roles have different columns.
- `blind:` -- `no` makes that listener observer-only and excludes their sheet from every
  mean.
- `owns:` -- the voice ids that listener owns (`mom`, `dad`), or the word `none`. **This is
  load-bearing.** Owner exclusion is decided by *declared ownership*, not by the "own
  voice" tick: a defaulted or misspelt `owns` silently re-admits an owner's own under-rating
  into the identity mean that decides the verdict, and a misspelt header is an ABORT rather
  than an ignore.

### 11d. Run it

Run in: this window @ toybox - Model: Opus (default)

```powershell
.venv\Scripts\python.exe scripts\storytime_spike2_score.py --key data\storytime\spike2\audition\key\KEY-<seed>-<roster>.json --sheets data\storytime\spike2\audition\scores
```

```powershell
echo $LASTEXITCODE
```

It reads the KEY, the **sealed** manifest and the transcribed sheets, re-hashes the
listening dir so a token re-pointed at different bytes is caught, recomputes the four
validity gates and the GO bar, honours `impostor_tier`, and writes
`reports\score-<stamp>.txt` plus `reports\score-<stamp>.json`.

Useful flags: `--absent <listener>` to score without a sheet (panel composition is
re-checked), `--artifact <token>` for each clip somebody wrote a disqualifying artifact
against, `--no-write` to preview. Two you should not reach for on a real audition:
`--no-verify-clips` skips the token -> bytes re-hash (the report then says so, twice, in its
own header), and `--allow-selftest-material` scores a self-test set and forces the verdict to
VOID. Neither belongs in a run whose result you intend to act on.

### Reading the verdict

**The exit code is the verdict.** Read it explicitly -- the banner is prose, the exit code is
the record:

| Exit | Verdict | What it means | What happens next |
|---|---|---|---|
| **0** | GO | both parent voices cleared the full bar on at least one engine | write it as **`GO (voice) - CONDITIONAL on Gate CR`** -- see below. Not a ship decision on its own |
| **3** | NO-GO | instrument worked, input worked, the candidates missed the bar | name the engines: `NO-GO (chatterbox_nano)`. It is never a claim about local cloning in general |
| **4** | RETRY | the input is suspect (a bad reference, one-parent asymmetry, or a take-swap that moves a score) | fix the input and re-run. **Budget 2 rounds**, counted in the verdict doc; a third is not run |
| **5** | VOID | the panel is broken -- a validity gate failed, the panel was too small, or the material was self-test | re-run, never patch. VOID rounds do not consume the RETRY budget; **three consecutive VOIDs** means report the spike BLOCKED |
| **2** | ABORT | **no verdict exists** -- an input was malformed, a seal broke, a token pointed at the wrong bytes, a sheet was half-filled | fix the named row and run again. An ABORT is not a result and must never be written up as one |
| **1** | internal error | the scorer itself failed | not a verdict either. Section 11b exists to catch this before the family sits down |

**A GO is CONDITIONAL, and it must be written that way.** Protocol section 10's **Gate CR**
(co-residency feasibility: an 8-page book built with an SD 1.5 job in flight and the passive
STT loop live, against CR-1 memory / CR-2 throughput / CR-3 no-collateral / CR-4 degradation)
runs later and is **not measured by this panel**. As of 2026-08-31 the scorer carries the
condition itself -- it renders the verdict as `GO (voice) -- CONDITIONAL on Gate CR` and
records `conditional` plus the gate's definition in the results JSON. Copy that wording into
the verdict doc verbatim; never shorten it to a bare "GO". `GO (voice)` plus a failed Gate CR
ships Kokoro, so a GO here authorises **running Gate CR**, not shipping cloned voices.

**Half-transcribed is refused, not averaged.** Executed 2026-08-31 against the untouched
blank templates from a fresh run: exit **2**, `ABORT -- NO VERDICT EXISTS`, and the exact
row named -- `SCORES-child-A.txt line 15: token 8yr6 has child answer '______'; the forced
choice is exactly one of mommy, daddy, robot, somebody-else` (the token is whatever that
row holds in your run). Fix the row and run again; an ABORT is not a verdict and must never
be reported as one.

**Self-test material is refused too, and that is worth knowing before the family sits
down.** Executed on a fully filled set of sheets against a `--self-test` listening dir:
exit **2**, `this listening set is SELF-TEST material (KEY.self_test=True,
manifest.mode='self-test', 4 stand-in clip(s))`. Adding `--allow-selftest-material` scores
it and forces **VOID, exit 5** -- gates 1-4 all reported PASS, `go_capable : NO (declared by
the sealed manifest and the KEY (packager))`, and the verdict stamped as self-test. That is
the full 11a-11d chain rehearsable today, with no recordings and no family.

### What it is checking (the short form; protocol section 9 is the authority)

**Validity gates** -- any failure means **VOID** and candidate scores are not read:

1. `quality(KOKORO) - quality(LOFI) >= 1.5` -- the panel can hear bad audio
2. `identity(HUMAN) - identity(KOKORO) >= 2.0` -- session floor
3. `quality(HUMAN) > quality(LOFI)` -- sanity
4. `mean identity(IMPOSTOR) <= 2.5` -- the false-accept control. **Valid only at impostor
   tier A or B.** At Tier C the scorer reports Gate 4 **UNAVAILABLE** and no GO can be
   returned

Gates 1-3 are instrument sanity checks, not proof the panel separates the two axes -- the
protocol says so explicitly, and the evidentiary weight sits on Gate 4 and the impostor
margin. A void panel is **re-run, never patched**. Do not adjust a score after seeing the
key.

**GO bar** -- for **both** parent voices, on at least one engine: non-owner adult mean
identity >= 4.0 over >= 2 clips; that mean minus the same-gender, page-matched IMPOSTOR
identity mean >= 1.5; adult mean quality >= 3.5 with no single clip below 3; quality >=
`quality(KOKORO) - 1.0`; mechanical gates clear with zero disqualifying artifacts. The
children's forced choice is **reported beside the verdict and is a conjunct of nothing**.

**RETRY** if a reference failed the pre-gate, or one parent clears while the other fails on
the same engine, or re-rendering the failing voice from a different take moves any score by
>= 1.0. **Budget 2 rounds**, counted in the report; a third is not run. VOID rounds do not
consume the budget; **three consecutive VOIDs** means report the spike BLOCKED.

**NO-GO** requires HUMAN identity >= 4.5, gates holding, references clean, and the
take-swap moving nothing -- instrument works, input works, so the deficit is the engine's.
With only Chatterbox rendering it is written `NO-GO (chatterbox_nano)`, never as a general
claim about local zero-shot cloning.

**A GO is conditional** on protocol section 10's **Gate CR**, which this panel does not
measure and the scorer does not mention -- see "Reading the verdict" above for the exact
wording to use.

Ties never resolve upward. An unresolved straddle is not a GO.

## 12. Step 6 -- un-blind and record

Reveal the key **only after every score is transcribed and the scorer has run**.

**Un-blind against the exact key file the render run printed on its `KEY (hold it)` line**
-- not against `KEY-latest.json`. `KEY-latest.json` is a pointer that is written once and
then **never overwritten**, so the moment there is a second run in the same key dir it names
an older key. Un-blinding from the pointer would attach the family's scores to a different
shuffle -- silently, and in the direction of a plausible wrong answer.

List what is actually there, and confirm the file you are about to open is the one the run
named:

Run in: this window @ toybox - Model: Opus (default)

```powershell
Get-ChildItem data\storytime\spike2\audition\key\ | Sort-Object LastWriteTime
```

Then open that file by name, and check its `seed` and `roster_sha8` against the run summary
before you read a single label:

```powershell
Get-Content data\storytime\spike2\audition\key\KEY-<seed>-<roster>.json
```

If the key's `seed` / `roster_sha8` do not match what the render run printed, **stop**: you
are holding the key to a different set.

You have already verified the seal twice -- section 8a before the clips left the box, and
section 11a immediately before scoring. A third run here is optional, and worth it only if
anything touched the tree between scoring and un-blinding:

```powershell
.venv\Scripts\python.exe scripts\storytime_spike2.py --verify-manifest data\storytime\spike2\audition\src
```

If **this** one fails after 11a passed, something wrote to the render dir during the scoring
window -- which the STOP box at the top of this file exists to prevent. The verdict already
computed still stands (it was scored against a verified manifest); say so explicitly in the
verdict doc rather than leaving a bare failing exit code in the record.

Record in `data\storytime\spike2\reports\<date>-audition-verdict.md`:

1. the verdict **and the scorer's exit code** -- GO / RETRY / `NO-GO (<engines>)` / VOID /
   BLOCKED, with `GO (voice) - CONDITIONAL on Gate CR` if it passed
2. the **impostor tier**, the measured p1 floor numbers behind it (p10 beside them, marked
   diagnostic), **and the `AUDITION RUN #N` line with the prior draws** -- a tier is only as
   good as the number of times it was drawn (section 8)
3. the four validity-gate numbers, marking Gate 4 UNAVAILABLE if the tier was C
4. the full score table, per listener, per clip, un-blinded
5. the children's `k/n valid trials` line, with the protocol's caveat attached -- never
   quoted bare
6. the seed, the key filename, the engine roster, and which engines were BLOCKED at run
   time
7. every disqualifying artifact anyone wrote down
8. every cell excluded, plus **two separate counts as headline numbers**: per-cell render
   retries (section 10) and RETRY rounds consumed (section 11)
9. the paths of `reports\run-<stamp>.json` and `reports\score-<stamp>.json`
10. the **`--verify-manifest` results**: the `OK:` line from section 8a and the one from
    section 11a, each with its exit code. They are the evidence that the scores describe the
    clips that were heard

Run in: fresh window @ toybox - Model: Opus (default)

Hand that verdict doc to the storytime plan as the spike-2 result. It is the input that
decides whether the plan carries a cloning engine or ships Kokoro-only.

## What is still missing (for the owners of the code)

Documented here because this runbook cannot fix them:

1. **No run lock.** See the STOP box. `scripts\storytime_spike2.py` should take an
   exclusive lock on `data\storytime\spike2\audition\` (or refuse when `clips\` is
   non-empty without an explicit flag) so a concurrent run cannot destroy a live listening
   set.
2. **The child sheet is not a separate artifact.** `scripts\storytime_spike2_blind.py`
   renders one `SHEET_TEMPLATE` for every listener, so a child's printed sheet carries the
   adult 1-5 scales, the "own voice" tick and the disqualifying-artifact list. It should
   emit a `CHILD-SHEET-<listener>.md` with the forced-choice question only, and stamp
   `SHEET-<listener>.md` **ADULTS ONLY**. Section 9's workaround uses the scorer's
   `--emit-templates` child files instead.
3. **Stale `protocol section` citations in the code.** Three `protocol section 8` in
   `scripts\storytime_spike2.py` (the subset banner near the engine roster, the capture
   pre-gate rejection message, and the comment above the `PREGATE_*` constants -- the capture
   QC is protocol section 4), plus the subset banner's claim that a subset run can never
   license a NO-GO, contradicted by protocol section 9's one-engine caveat. One more in
   `scripts\storytime_spike2_blind.py`: `--label-style`'s help says opaque tokens are
   "protocol section 5" -- section 5 is the LOFI recipe, blinding is section 6.
4. **The adult sheet is missing the referent column.** Protocol section 8's row is
   `token | sounds most like | identity | quality | own voice | replayed | note`; the
   packager's `SHEET_TEMPLATE` and the scorer's adult `--emit-templates` row both omit
   `sounds most like`. Section 9's workaround rules it on by hand.
5. **The Tier-B convergence loop optimises a statistic the tier does not read.**
   `channel_match()` in `scripts\storytime_spike2.py` computes
   `worst_delta_db = max(|dp1|, |dp10|)` and sets `within_tolerance` from it, and the
   attempt-selection message picks the "CLOSEST channel match" on that same max. But
   `derive_impostor_tier()` gates on **p1 only** (Z2), deliberately, because p10 measures
   speaking density. Consequence, observed 2026-08-31: an impostor cell spends all four
   attempts and reports `worst 20.3 dB ... tol 6.0` on every one, while the run derives Tier B
   from a p1 delta of 2.0 dB. Two costs: the retry budget is wasted on a target that cannot be
   hit, and the loop can discard an attempt with a **better p1** in favour of one with a better
   max. Fix: make the loop's objective and `within_tolerance` read `TIER_GATING_STATISTIC`.

---

## 13. OPTIONAL -- unblock NeuTTS Air (adds the second engine)

Skip this and the spike still runs; you just carry the one-engine caveat in the verdict
line (section 2). Do it **before** section 8, not partway through -- adding an engine
mid-run changes the clip set.

1. Log in at <https://huggingface.co>.
2. On **both** model pages, click *Agree and access repository*. Both gates are
   `gated:auto`, so access is granted instantly:
   - <https://huggingface.co/neuphonic/neutts-air-q4-gguf>
   - <https://huggingface.co/neuphonic/neucodec>
3. Mint a **read** token at <https://huggingface.co/settings/tokens>.
4. Set it in the **session environment only** -- in the same window you will run the driver
   from. `HF_TOKEN` is a credential: do not paste it into a tracked file, a script, a
   `.env` that gets committed, or a commit message. It lives in this shell and dies with
   it.

Run in: this window @ toybox - Model: Opus (default)

```powershell
$env:HF_TOKEN = "<paste your read token>"
```

```powershell
.venv\Scripts\python.exe scripts\storytime_spike2.py --dry-run
```

Expect `engine neutts  ready` in the roster. Drop `--engines chatterbox` from sections 6-8
to run both engines; the matrix becomes 24 cells instead of 16. The **first** NeuTTS render
pulls about **3.05 GB** of weights, so allow for that on the first cell.

---

## Appendix A -- the frozen pages

The two pages are **frozen in code** at `PAGE_TEXTS` in `scripts\storytime_spike2.py` and
mirrored to `data\storytime\spike2\pages\page_p1.txt` and `page_p2.txt`. If a mirrored file
ever differs from the constant, the driver **aborts** -- a page text that drifts between
runs silently un-controls the experiment. Their sha256 prefixes are printed on every run.

Read them from the mirror when the parents record the HUMAN ceiling anchors:

Run in: this window @ toybox - Model: Opus (default)

```powershell
Get-Content data\storytime\spike2\pages\page_p1.txt, data\storytime\spike2\pages\page_p2.txt
```

The same text is reproduced in
[`voice-recording-session.md`](voice-recording-session.md) so a parent can read it off the
doc; the files on disk are the authority.

Neither page overlaps the three reference paragraphs in `voice-recording-session.md`. That
is deliberate: rendering the words an engine was conditioned on would flatter every clone,
and the driver refuses a take that transcribes to one of the pages.

## Appendix B -- packager reference

`scripts\storytime_spike2_blind.py` -- stdlib only, ASCII, runs under the project `.venv`, a
spike venv, or bare system python. The driver calls `build_blind_set(...)` from it; you only
invoke it directly when re-blinding an existing `src\`.

**Provenance is the sealed `manifest.json` in the render dir, and nothing else.** There is
no filename grammar and no inference from a clip's name -- a render dir containing a `.wav`
the manifest does not list is refused outright, in both directions, and a manifest row
whose bytes do not hash to its recorded `sha256` is refused as well. The driver writes that
manifest and seals it; **there is no supported way to add a row by hand** (section 10).

Roles: `candidate`, `anchor_good` (HUMAN, KOKORO), `anchor_garbage` (LOFI),
`anchor_impostor` (the false-accept control -- one impostor identity per gender, on every
page that carries candidates, or no set is built).

**The packager's `--dry-run` prints the whole token -> clip mapping in plaintext** -- every
`waib  anchor_garbage  lofi  lofi_p1.wav` line is the key. Whoever runs it has un-blinded
themselves and is an observer from that moment (protocol section 6). Do not run it in front
of a scorer, and do not paste its output anywhere the family can read.

**Verify the manifest before you package.** The packager delegates its per-clip digest, seal
and tier checks to the driver's `verify_manifest`, so a render dir that fails the check below
will be refused at exit 2 anyway -- running it first tells you *why* in one line instead of
inside a refusal block, and it is the same command as sections 8a and 11a:

Run in: this window @ toybox - Model: Opus (default)

```powershell
.venv\Scripts\python.exe scripts\storytime_spike2.py --verify-manifest data\storytime\spike2\audition\src
```

Only after that exits 0, and remembering that the dry run below **un-blinds whoever reads it**:

```powershell
.venv\Scripts\python.exe scripts\storytime_spike2_blind.py --render-dir data\storytime\spike2\audition\src --out-dir data\storytime\spike2\audition\clips --dry-run
```

Only after the dry run validates:

```powershell
.venv\Scripts\python.exe scripts\storytime_spike2_blind.py --render-dir data\storytime\spike2\audition\src --out-dir data\storytime\spike2\audition\clips --force
```

Refusals worth knowing before you meet them, all verified on 2026-08-31:

- Pointing it at self-test material without `--self-test` exits **2** with
  `BLIND SET REFUSED / refusing: the manifest does not vouch for the bytes on disk`, and
  names each flagged clip: `K6 human_mom_p1.wav IS a known self-test stand-in (its bytes
  match ... STANDIN-HASHES.json)`. The check reads the **audio**, not the manifest, because
  neither `mode` nor `selftest_standin` is a sealed field. Add `--self-test` (against
  `...\selftest\src` / `...\selftest\clips`) and the same command exits **0**.
- Re-blinding when the key file already exists exits **2**:
  `key file already exists ... Refusing even under --force.` The filename is
  `(seed, roster-content-hash)`, so an identical name means an identical blinding. Move the
  old key aside or pass a different `--seed`. **`--force` cannot destroy a key.**
- A set whose impostor tier re-derives to **C** is refused unless you pass
  `--accept-tier-c`, which stamps every artifact `UNAVAILABLE_GATE4` and makes GO
  unreachable. The driver never passes that flag, so a Tier C audition run simply fails.

| Flag | Default | Why you'd change it |
|---|---|---|
| `--key-dir` | `<out-dir>\..\key` | must not resolve inside the listening dir (refused) |
| `--seed` | `20260830` | re-blind deliberately; record whichever you used |
| `--label-style` | `token` (4-char, e.g. `q7fk`) | `alpha` gives `clip_a`, `clip_b`, ... |
| `--listener-names` | `parent-A,parent-B,child-A,child-B` | your actual panel; each name gets its own order and sheet |
| `--listeners` | -- | integer alternative: names them `listener-1..N` |
| `--warmup-src` | a `warmup\` dir beside the render dir, else a disclosed in-set fallback | supply outside-the-set speech so the warm-up is not a truncation of a scored clip |
| `--self-test` | off | the only way stand-in-marked material is accepted; stamps the dir NOT-AN-AUDITION |
| `--accept-tier-c` | off | build a panel that cannot return GO. Only for a deliberate quality-only listen |
| `--force` | off | replace a non-empty listening dir (built aside, then swapped). It will **still** refuse to overwrite an existing key file |
| `--dry-run` | off | validate + print, write nothing |

The key is written run-scoped as `KEY-<seed>-<roster>.json`. A `KEY-latest.json` pointer is
written **only if one does not already exist** and is **never overwritten**, so after a
second run in the same key dir it points at the older key -- see section 12. Trust the
`KEY (hold it)` line from the run, record that exact filename in the verdict, and treat
`KEY-latest.json` as a hint to be checked, never as the answer.

Self-test evidence for the packager's code paths, including the producer -> consumer round
trip with the driver's real manifest shape:
`data\storytime\spike2\reports\harness-blind.md`.
