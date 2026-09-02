# Storytime spike 2 — audition harness staged (2026-08-31)

Staging run for storytime spike 2 (the voice-cloning go/no-go). Built at master
`a4223b3`; **nothing committed** — every artifact below is working-tree only.

The spike itself has NOT run. Its cloning half is gated on parent recordings that
do not exist yet. What this run delivered is the *instrument*: two isolated engine
venvs, a render driver, a blind-listen packager, a scorer, and the operator
protocol — hardened across five adversarial verification rounds.

## Verdict

| | |
|---|---|
| Chatterbox Nano | **INSTALLED, clones on CPU** — `.coqui-venv-chatterbox`, py3.11, torch 2.6.0+cpu |
| NeuTTS Air | **INSTALLED, BLOCKED** — HF-gated weights, no token on this box, zero clips ever rendered |
| Kokoro (production) | anchors only — cannot clone, by design |
| Instrument | `panel_trustworthy = YES_WITH_STATED_LIMITS` (see Limits) |
| Human audio | **none has ever passed through this harness** |

## Engines

**Chatterbox Nano** renders real zero-shot clones on CPU. The clone is genuinely
conditioned on the reference, not generic speech: median f0 tracks each reference
(female 210→200 Hz, male 128→128.5 Hz), 72 Hz separation preserved.

Three recon findings that would each have silently corrupted the audition:

- **Nano is not on PyPI.** The `chatterbox-tts` 0.1.7 wheel hardcodes `REPO_ID` to
  *Turbo* — no `nano` kwarg exists. Nano lives only on GitHub master
  (sha `5de7a54a`), still self-versioned 0.1.7. Install from PyPI without pinning
  that sha and you silently audition the wrong model.
- **`resemble-perth` 1.0.1 imports `pkg_resources`**, absent from modern uv venvs.
  Its `__init__` swallows the ImportError into `PerthImplicitWatermarker = None`,
  surfacing as an opaque TypeError. Fixed with `setuptools<81` — *not* the
  DummyWatermarker shortcut, which would have auditioned audio unlike production.
- **Install order matters:** PyPI first, then overlay git master with `--no-deps`.
  Installing git-with-deps pulls Perth from git master, dragging in `sox`
  (sdist-only, needs the SoX binary on PATH) and tensorboard.

Cost, measured: warm **RTF 1.13–1.33** against Kokoro's **0.256**, peak RSS
**~4.2 GB**, ~6 GB on disk (symlinks fail on this box — WinError 1314 — so the HF
cache duplicates blobs). The "110M params" figure is the T3 backbone only. **Nano
is ~4.6× slower than the production bar and crosses realtime.**

**NeuTTS Air** installs cleanly — both predicted Windows blockers evaporated
(prebuilt llama-cpp CPU wheel, espeak-ng bundled in the wheel and auto-wired at
import). One real defect fixed en route: torchao 0.18.0 moved `NF4Tensor` out of
`torchao.dtypes`, breaking every `torchtune` import and so `import neutts`; pinned
`torchao==0.17.0`.

It is blocked on a credential, not a bug: `neuphonic/neutts-air-q4-gguf` and
`neuphonic/neucodec` are both `gated: auto` and this box has no `HF_TOKEN`. No
mirror, ungated backbone, or decoder-only ONNX codec was substituted. **Until the
gate is cleared, Chatterbox carries the decision alone and the panel cannot return
NO-GO** (that verdict requires both engines to miss).

## The instrument

| Artifact | Lines | Role |
|---|---|---|
| `scripts/storytime_spike2.py` | 5480 | driver — capture QC, render, text-gate, seal |
| `scripts/storytime_spike2_blind.py` | 3040 | blind packager — verify, blind, order, key |
| `scripts/storytime_spike2_score.py` | 4116 | scorer — gates, GO bar, verdict |
| `scripts/spike2_render_{chatterbox,neutts}.py` | 315 | per-engine CLIs behind isolated venvs |
| `documentation/operator/storytime-spike2-audition-protocol.md` | 437 | the measurement protocol |
| `documentation/operator/storytime-spike2-run.md` | 1277 | operator runbook |
| `documentation/operator/voice-recording-session.md` | 310 | parent recording script (updated) |

Mechanical gates that run before any human listens: capture QC (clipping, room
tone, duration, level) → reference authentication → whisper text gate (WER +
short-repeat + unmatched-span detectors, calibrated against a 19-fixture red/green
set that aborts the run if it stops classifying correctly) → bounded per-cell
re-render → byte-sealed manifest → packager verification → blinding.

## Verification: five adversarial rounds

Each round executed exploits rather than reading code. Every round found real,
reproducible defects.

**Round 1 — 4 blockers.** The headline: the packager fell back to parsing
engine/voice from *filenames* when a clip was missing from the manifest. A
verifier copied the known-garbage lo-fi anchor in under a candidate-looking name
and got **exit 0**, with that garbage seated at play position 4 and keyed as a
genuine Chatterbox render. Paired with a driver that never cleared its render
directory, any partial re-run leaked clips into a panel. Plus two confirmed
blinding leaks — phone `TAG:artist` surviving into the human anchors via ffmpeg's
default `-map_metadata 0`, and `shutil.copy2` mtimes rebuilding the engine groups
on date-sort.

**Round 2 — 4 blockers.** Manifest authority was fixed but nothing bound an
attribution to the *bytes* it attributed: copying garbage over a manifest-listed
name still built a panel at exit 0. And the impostor anchor — the false-accept
control on the identity axis — was measured to be **separable on channel, not
identity**. Impostors cloned from clean synthetic references sat 19–21 dB below
candidates cloned from phone recordings in their between-phrase noise floor.
Chatterbox clones the reference's channel, so listeners reject every impostor on
audible hiss with zero identity information: gate 4 passed for free, and all four
validity gates could pass on a panel scoring *recording vs TTS* rather than *is
this Dad*.

**Round 3 — 3 blockers.** Root cause: the run seal covered per-clip attribution
lines but not the top-level decision fields, so forging `impostor_tier` from C to
B, or `parent_voices` to hide a missing family voice, returned **GO at exit 0**.
Also: the derived impostor tier was not reproducible (two identical draws gave
Tier B and Tier C), making GO-capability a re-rollable coin flip.

**Round 4 — 1 blocker.** Seal v2 now covers the decision fields. Remaining: a
laundering path through the packager's `--self-test` flag, which switched off the
one byte-bound backstop.

**Round 5 — closed the fixture and drift gaps.** Scorer constant-mutation coverage
went **7/13 → 13/13** (six GO-bar constants could previously be loosened with no
fixture noticing). One producer/consumer key drift fixed by hand: the scorer read
`run_number`, the driver writes `run_index` — so the re-roll counter rendered as
`run #?` on every real panel. That is exactly the failure class
`.claude/rules/code-quality.md` § *Grep all downstream consumers* describes.

## Stated limits — read before trusting a verdict

1. **No human audio has ever entered this harness.** Every clip that has passed
   through — reference, candidate, impostor, anchor, and both human ceiling
   anchors — is a Kokoro render or a Chatterbox clone of one. Untested in
   consequence: the capture pre-gate on real audio (the −75.0 dBFS floor-floor is
   calibrated against synthetic anchors plus one planted room-tone fixture);
   whisper's behaviour on real speech; and **whether a 20-second phone take is
   even enough reference for Chatterbox to clone a voice a spouse would accept**
   — which is the actual question the spike exists to answer.
2. **No capture-WER budget exists.** Every run prints `no capture-WER calibration
   on disk`. The human ceiling anchors are gated on structural detectors only, and
   `MAX_CELL_WER = 0.10` was measured on clean synthetic TTS. Calibrate against one
   throwaway human read (`--calibrate-capture-wer`) before the first real panel.
3. **One known forgery path remains, by choice.** An operator with full tooling
   access can package honestly under `--self-test`, then launder the render-dir
   manifest and hand-edit five unsealed `KEY.json` fields to print GO. The lever
   — `go_capable` — is read from the *unsealed* KEY. The named fix is to seal the
   KEY the way the manifest is sealed (~30 lines in the packager). It was left
   undone deliberately: the threat model here is *accident*, and every accident
   path is closed. Someone determined to fool themselves about their own family's
   audition can simply write a different number on the sheet.
4. **K6 is an exact-digest membership test.** It stops byte-identical stand-ins,
   not stand-ins with one PCM sample changed. Do not read it as authenticating
   audio.
5. **A GO is conditional.** Chatterbox Nano was measured at RTF 1.13–1.33 and
   ~4.2 GB peak RSS for a single 22-second page, on a box that also runs SD 1.5
   and Whisper. The protocol pre-registers GO as conditional on a separate
   co-residency feasibility gate; that gate has not run.
6. **The impostor is Tier B, not Tier A.** Room-tone matching brought the
   channel gap from 18.4–25.3 dB down to 0.3–5.4 dB, which is good enough to gate
   on, but a real same-gender non-family human recorded on the same device is the
   valid control. Tier derivation is now reproducible (8/8 Tier B on one reference
   set) and every re-run is logged so a re-rolled tier is visible.

## Operator prerequisites

1. **Phase Z casting sign-off** — three ⏳ PENDING OPERATOR rows in
   `runs/2026-08-23-phase-z-m1-m2-desk.md`; closes #10/#11.
2. **Parent recordings** — `mom_take1..3`, `dad_take1..3` (clone references) **and
   `mom_page1/2`, `dad_page1/2`** (human ceiling anchors, reading the frozen pages
   at `data/storytime/spike2/pages/`). The page reads are new this run;
   `voice-recording-session.md` now asks for them.
3. **Impostor recordings (Tier A, optional but recommended)** — one non-family
   adult of each gender, same device, same room:
   `impostor_female_take1..3`, `impostor_male_take1..3`.
4. **HF token (optional)** — accept terms on `neuphonic/neutts-air-q4-gguf` and
   `neuphonic/neucodec`, mint a read token, `$env:HF_TOKEN`. Without it the panel
   cannot return NO-GO. First run pulls ~3.05 GB.

Everything lands in `data/storytime/raw-recordings/` (gitignored).

## Artifacts

- Agent reports: `data/storytime/spike2/reports/` (~20 files — recon, install,
  repair and verification detail per round)
- Renders + references: `data/storytime/spike2/`,
  `data/storytime/reference-synthetic/`
- Engine venvs: `.coqui-venv-chatterbox`, `.coqui-venv-neutts` (both gitignored
  under the pre-existing `.coqui-venv-*/` rule; `.gitignore` gained
  `.chatterbox-venv/` + `.neutts-venv/` because the driver once probed those
  fallback names and neither matched a rule)
