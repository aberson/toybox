# Phase Z Manual UAT — M1 + M2 desk-side run (2026-08-23)

Desk-side (agent-driven) portions of Phase Z M1 (#10) and M2 (#11), run as the
prerequisite gate for toybox-storytime planning. Operator ears-only checks are
marked **PENDING OPERATOR** below; M3 iPad UAT (#12) is deferred into the first
storytime UAT bundle by design.

## Environment

- `uv sync --extra tts --extra image_gen` (both extras together — bare/single-extra
  sync strips the other; known gotcha). Installed `kokoro-onnx==0.5.0` + 17 deps; no
  packages removed.
- Models: `uv run python -m toybox.tts --download` → `kokoro-v1.0.onnx` +
  `voices-v1.0.bin` in `data/models/tts/`, clean exit.
- M2 ran against an isolated DB `data/uat-phasez-m2.db` (31 migrations, 4 personas
  loaded), `TOYBOX_DISABLE_AUDIO=1`, **no TTS stub** — real engine in-process.
  Rendered clips land in the real shared clip cache `data/tts/` (content-addressed;
  harmless). PIN on the isolated DB: 4242.

## M1 — voice audition (#10)

| Check | Result |
|---|---|
| `--download` completes | ✅ both model files in `data/models/tts/` |
| Audition run | ✅ `scripts/batch_tts_audition.py`: **32 rendered, 0 skipped, 0 failed**; manifest printed personas-first |
| Listen | ⏳ **PENDING OPERATOR** — listen to `data/tts/audition/` in manifest order (4 persona castings first: detective=am_puck, periodic_table=bf_emma, princess=af_bella, wizard=am_michael); accept or remap via `voice_profile.neural_voice` in `src/toybox/personas/library/<persona>.json` |
| Sign-off | ⏳ **PENDING OPERATOR** — record final casting in the Phase Z plan doc |

Observed render speed: ~2.5 s per ~7.7 s clip on CPU (RTF ≈ 0.35 — comfortably
better than the RTF ~1.1 planning estimate).

## M2 — real-engine smoke gate (#11)

Driven via API (X-Toybox-Token) instead of the parent UI; same round trip.

| Check | Result |
|---|---|
| Propose | ✅ `POST /api/activities/propose` `{intent: request_story, hour: 19, seed: 42}` → activity `ff5233ab` proposed, 4 steps, persona `wizard` |
| Approve → render | ✅ approve (If-Match-Version) → worker rendered **6 real WAVs** into `data/tts/am_michael/` (~62–274 KB) within ~20 s of approve |
| Serve | ✅ `curl -I /api/static/tts/am_michael/f279e4cb6438aac4.wav` → **200 OK, `audio/wav`**, 257,068 bytes |
| Voice identity | ⏳ **PENDING OPERATOR** — spot-check one clip (e.g. `data/tts/am_michael/f279e4cb6438aac4.wav`) sounds like the cast wizard voice |
| Stability | ✅ full propose→approve→render→serve cycle, no crash; server shut down cleanly after |

## Bonus finding (storytime spike ride-along)

Installed `kokoro-onnx==0.5.0` `create()` returns only `(audio, sample_rate)` and
`sess.run(None, inputs)[0]` discards all ONNX outputs past audio — **no word
timestamps from the shipped wrapper**, and per-batch silence trimming would shift
model timings anyway. Storytime read-along consequence: use engine-agnostic forced
alignment (faster-whisper, already a dep) for word-karaoke on any voice; sentence
highlight is the zero-tech floor.

## Cleanup notes

- Smoke server stopped. Isolated DB `data/uat-phasez-m2.db*` retained as evidence;
  delete freely after operator sign-off.
- `data/tts/audition/` (32 WAVs) retained for the operator listen + future
  storytime narrator auditions.
