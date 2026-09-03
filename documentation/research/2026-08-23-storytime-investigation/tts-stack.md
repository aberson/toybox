# toybox-storytime scoping — TTS + read-aloud stack investigation

Investigated 2026-08-23 at master (post-Phase-Z, `d0b64ea`). All paths absolute under `$env:USERPROFILE/dev/toybox`.

## Module map

| File | Role |
|---|---|
| `src/toybox/tts/engine.py` | Kokoro-82M engine wrapper: `synthesize(text, voice) -> WAV bytes`, `is_tts_capable()`, stub mode, provider seam |
| `src/toybox/tts/cache.py` | THE (voice, text) → clip mapping: `clip_path`, `clip_url`, `clip_key`, `TTS_AUDIO_URL_PREFIX`, voice-id validation |
| `src/toybox/tts/worker.py` | Background single-consumer asyncio synth queue: `TtsWorker`, singleton `enqueue_clip(text, voice)` |
| `src/toybox/tts/__main__.py` | `python -m toybox.tts --download [--dry-run]` — fetches Kokoro ONNX model + voices bin |
| `src/toybox/app.py` | StaticFiles mount at `TTS_AUDIO_URL_PREFIX` (`name="tts_clips"`), WAV MIME registration, `tts_worker_lifespan` |
| `src/toybox/api/activities.py` | All producers: `_tts_clip_annotations` (single source of the wire shape), voice resolvers, 5 enqueue sites |
| `src/toybox/core/neural_voice_enabled.py` | Household flag core (default True) |
| `src/toybox/api/neural_voice_enabled_settings.py` | GET/PUT `/api/settings/neural-voice-enabled` (PUT parent-scoped) |
| `src/toybox/db/migrations/0031_neural_voice_enabled.sql` | `INSERT OR IGNORE INTO settings ('neural_voice_enabled','true')` |
| `src/toybox/personas/models.py` | `VoiceProfile` pydantic: `rate`, `pitch`, `voice_name?`, `neural_voice?` (Z3, additive-safe) |
| `frontend/src/child/clip-audio.ts` | Shared-audio-element clip player + wire-key readers + `effectiveClipUrl` gate |
| `frontend/src/child/tts.ts` | Web Speech substrate: `speak(text, VoiceProfile)`, `cancel()` (#207 guard) |
| `frontend/src/child/persona-voice.ts` | `getVoiceProfile(activity.metadata.persona)` → `VoiceProfile` |
| `frontend/src/child/components/ReadMeButton.tsx` | "?" bubble + `truncateSpokenText` (sentence-boundary truncation) |
| `frontend/src/child/components/ChoiceReadButton.tsx` | Per-choice "?" bubble |
| `frontend/src/child/components/StepCard.tsx` | Threads metadata clip URLs + voice profile + flag into the buttons (lines ~432–466, ~883–978) |
| `scripts/batch_tts_audition.py` | Offline batch synth precedent (per-item isolation, `--dry-run`, `--force`) |

## Q1 — Engine pluggability: seams for a second (voice-cloning) engine

The engine is **function-based, not interface-based** — there is no `Engine` class or registry. The seams that exist:

1. **`synthesize(text, voice) -> bytes` is the entire engine contract** (`engine.py:225`). The worker (`worker.py:261`) and the audition batch are its only callers. Output contract: complete WAV container, 24 kHz mono 16-bit PCM (`SAMPLE_RATE=24000`). Contract details that a second engine must honor: `ValueError` on blank inputs only, everything else propagates raw; callers gate on `is_tts_capable()` and catch-and-degrade.
2. **The voice id is already the routing key everywhere.** It is the cache path segment (`data/tts/<voice>/<sha16>.wav`), the URL segment, and what rides in `voice_profile.neural_voice`. Validation is `[a-z0-9_]{1,64}` fullmatch (`cache.py:62`) — cloned-voice ids like `mom`, `dad`, `cloned_mom_v1` pass unchanged, so **cache, worker, static mount, and wire shape need zero changes** for a new voice namespace.
3. **`is_tts_capable()`** (`engine.py:138`) — deps-importable + model-files-on-disk probe, stub-aware. A second engine needs its own probe; the worker's enqueue gate calls the one function, so either a per-voice capability dispatch or an OR-composite is needed there (`worker.py:156`).
4. **Module-level `_cached_engine`** (`engine.py:88`) — one slot. The worker's single-consumer design is *load-bearing for the no-lock lazy init* (worker docstring: "exactly one consumer means... no double-load race"). A second engine gets its own cache slot; keep single-consumer or add a lock.
5. **`__main__.py --download`** — per-engine model fetch would extend here (pinned-release urllib pattern already robust: `.part` temp, truncation checks, HTML-body rejection).
6. **`ONNX_PROVIDERS`** (`engine.py:80`) — CPU/GPU flip seam for Kokoro only.

**What "add engine #2 selectable per narrator voice" takes:** a small dispatch layer — e.g. a voice registry (static dict or a `voices` table) mapping `voice_id -> {engine: "kokoro"|"clone", engine_ref: <speaker-embedding/reference-audio path>}` — consulted inside `synthesize()` (or a new `synthesize_dispatch()` the worker calls). Kokoro voices resolve as today; unknown-to-registry ids default to Kokoro (preserving current behavior). Everything downstream (worker, cache, static serving, wire keys, kiosk player) is already engine-agnostic. Stub mode (`TOYBOX_TTS_STUB=1`) covers both engines for free since the stub short-circuits before any engine touch. VRAM caution: the 8 GB card is budgeted for SD 1.5 and the image-gen free-VRAM floor is boot-only (known gotcha) — a cloning engine should be CPU-only or run offline/batch, not co-resident.

## Q2 — Clip keying / caching / enqueueing / serving; length limits & chunking

- **Key:** `sha256(text_utf8)[:16]` hex (`clip_key`, `cache.py:81`). **Text-only** — voice is the directory, so the full identity is (voice, text). NOT in the key: engine, engine version, speed (fixed 1.0), lang (fixed en-us). Consequence for cloning: re-cloning Mom's voice does NOT invalidate old clips — you must delete `data/tts/<voice_id>/` or mint a new voice id (`mom_v2`).
- **Disk:** `<TOYBOX_DATA_DIR|data>/tts/<voice>/<key>.wav`. **Wire:** `/api/static/tts/<voice>/<key>.wav`; both derived from the same key by `clip_path`/`clip_url` so producer and mount can never disagree. `TTS_AUDIO_URL_PREFIX` is the one URL constant (grep-gate test enforces it lives only in cache.py).
- **Serving:** read-only `StaticFiles` mount in `app.py` (~line 213), `check_dir=False`; `.wav` MIME registered explicitly for Windows. No auth on static clips (same posture as images/songs).
- **Enqueue:** `enqueue_clip(text, voice)` → `TtsWorker.enqueue` — fire-and-forget, never blocks; no-ops when: worker stopped, blank inputs, not capable, **clip already exists (dedupe check at enqueue AND at drain)**, unsafe voice id, queue full (drop + WARNING, maxsize 256).
- **Dedupe = content-hash cache-hit.** Same sentence + same voice renders once ever. No eviction/GC anywhere — cache grows monotonically; the phase plan's growth mitigation is dedupe only.
- **Atomicity:** worker writes `<name>.tmp` then `os.replace` so the mount never serves a half-written WAV.
- **Length limits / chunking: NONE in toybox code.** `synthesize` passes the full text to one `engine.create(text, voice, speed=1.0, lang="en-us")` call. Long-text splitting is whatever the installed `kokoro-onnx` (pinned only `>=0.4`) does internally (it segments around its ~510-phoneme limit and concatenates); toybox neither controls nor tests it. Today's texts are step bodies/labels — a few sentences each, ~5–8 s CPU render (RTF ≈ 1.1 per worker comments). **For multi-minute stories:** a whole-book or whole-multi-paragraph-page clip means (a) minutes of CPU render per clip, (b) WAV is uncompressed PCM (~2.9 MB/min at 24 kHz 16-bit mono), (c) an all-or-nothing 404 until the entire clip lands. Page-sized (or paragraph-sized) texts as separate clips is the natural fit for the existing key model and keeps the 404→fallback granular.

## Q3 — Kiosk "?"/read end-to-end; what a paged book reader can reuse

End-to-end today (plain step): approve/insert-time producer writes `spoken_audio_url` (+ `spoken_choice_audio_urls` index-aligned with choices, `spoken_question_audio_url` for R3 questions — that last one is **produced but never consumed**; question text is never spoken today) into `activity_steps.metadata_json` via `_tts_clip_annotations`, and enqueues the synth. Kiosk `StepCard` reads them via `clip-audio.ts` readers (`readSpokenAudioUrl` etc. — the ONE frontend home of the key strings), resolves the persona `VoiceProfile` via `getVoiceProfile(activity.metadata.persona)`, and passes `text + profile + clipUrl + neuralVoiceEnabled + enabled(read_me_button_enabled flag) + limit(spoken_text_limit)` into `ReadMeButton` / `ChoiceReadButton`.

Tap behavior (`ReadMeButton.handleClick`): `effectiveClipUrl(flag, url)` → if non-null, `playClip(url)`; on any rejection EXCEPT interruption (`isClipInterrupted`) → `speakFallback()` = `stopClip(); cancel(); speak(truncateSpokenText(text, limit), profile)`. A 404 (clip not yet rendered) is designed degrade. The clip path always speaks the FULL text; the sentence-boundary truncation (`truncateSpokenText`, exported from ReadMeButton.tsx — cut at last `.`/`!`/`?` at-or-below limit, word-boundary fallback, `…` appended) applies only to the Web Speech fallback.

`clip-audio.ts` mechanics: ONE shared `HTMLAudioElement` (iOS gesture unlock is per-element — the sfx.ts lesson); `primeClipAudio()` is called inside the kiosk PIN-gate submit gesture with an inline silent-WAV data URI; `playClip` takes single audio focus (cancels Web Speech, interrupts prior clip), resolves on `ended`, rejects on error/autoplay-block/interrupt; `stopClip()`; graceful non-DOM degradation.

**Directly reusable for a paged book reader:**
- `clip-audio.ts` wholesale — `playClip`/`stopClip`/`primeClipAudio`/`isClipInterrupted`/`effectiveClipUrl` are feature-agnostic. Add storytime's own URL-key readers next to the existing ones (or reuse `readSpokenAudioUrl` if the book wire uses the same key name).
- `tts.ts` (`speak`/`cancel`) and `truncateSpokenText` for the fallback path.
- `ReadMeButton` itself is ~drop-in for a page's read affordance: its props (`text`, `profile`, `clipUrl`, `neuralVoiceEnabled`, `enabled`, `limit`) are already exactly "read this page aloud, clip-first". Only its `position: fixed` bottom-left styling is kiosk-specific.
- Backend verbatim: `clip_url`/`clip_path`/`enqueue_clip`, the static mount, stub mode for tests.
- **Watch-outs:** (1) the gesture prime lives in the kiosk PIN prompt — a storytime surface (new parent tab or a kiosk book route) needs its own `primeClipAudio()` call inside its first user gesture; (2) the "producer publishes, consumer reads" rule — the storybook generator must persist per-page clip URLs (derived server-side via `clip_url`) into book-page rows at generation time, never compute hashes client-side; (3) auto-advance page-turn on clip end is easy (`playClip` resolves on `ended`) — the JokeStep autoplay pattern is the precedent for autoplay + unmount `stopClip()`.

## Q4 — Where persona voice selection lives; where "narrator = Mom/Dad" slots in

Today's chain (Phase Z wire-through):
1. **Authoring:** `personas/library/*.json` → `voice_profile: {rate, pitch, neural_voice}` (e.g. wizard = `am_michael`; princess/detective/periodic_table similar). Pydantic `VoiceProfile` (`personas/models.py:106`) validates; `neural_voice` optional/additive (None → `DEFAULT_NEURAL_VOICE` = `af_heart`, resolved by the consumer, one home).
2. **Wire:** `_persona_row_to_meta` (activities.py ~2059, single source of the `metadata["persona"]` envelope shape; used by random pick, pinned-id, and listening-trigger paths) splices a DECODED `voice_profile` object via `_decode_voice_profile_for_wire` into the activity summary envelope.
3. **Backend resolution:** `_neural_voice_from_summary(summary_raw)` (activities.py:1011) digs `metadata.persona.voice_profile.neural_voice` out of the persisted `activities.summary` JSON; every malformed shape degrades to default. `_activity_neural_voice(conn, id)` re-derives it for later-lifecycle sites.
4. **Frontend:** `getVoiceProfile` maps the same envelope to the Web-Speech `VoiceProfile` (rate/pitch/voiceName — `neural_voice` is backend-only).
5. Operator casting loop: `scripts/batch_tts_audition.py` renders per-voice samples; casting is edited in the library JSONs.

**Clean slot for Mom/Dad narrator:** storytime books are a new table — give the book row a `narrator_voice` (TEXT, a voice id) column, the exact analog of the persona envelope's `neural_voice`, resolved at page-annotation time by a storytime sibling of `_neural_voice_from_summary` (with the same safe-id + default fallback). Nothing in the persona chain needs touching — persona voice selection stays activity-scoped; narrator selection is book-scoped. A `voices` registry (see Q1) is where `mom`/`dad` map to engine #2 + reference audio; the parent-app voice-setup flow (record/upload Mom's sample) writes that registry. Voice-id namespace, cache dirs, URLs, kiosk player all work unchanged for `mom`/`dad` ids. The voice survey (2026-07-03) already named Chatterbox cloning as tier 2.

## Q5 — Worker throughput/latency/queue model; multi-page story fit

Model (worker.py): **one** asyncio consumer task; bounded `asyncio.Queue` of `(text, voice)` tuples, maxsize 256; enqueue is thread-safe fire-and-forget (`call_soon_threadsafe`), drops on full; synth runs in `asyncio.to_thread` — **concurrency = 1, strictly FIFO, sequential**. **No retries** (a failed job logs WARNING and is abandoned; the 404→Web Speech fallback is the designed cover; a later identical enqueue re-renders). **No job state/persistence** — restart loses the queue (approve-time re-enqueue heals activities; storytime would need its own re-enqueue-on-open). Skip-if-exists at enqueue and drain. `stop()` drains within a 10 s grace then cancels. Started/stopped by `tts_worker_lifespan` (composable, always started; capability gates enqueue not the worker). Throughput: RTF ≈ 1.1 on CPU ⇒ ~5–8 s per step-sized clip; ~1.1× audio duration generally.

**Would a multi-page story render fit?** Mechanically yes — enqueue N page texts under the narrator voice; 256-slot queue holds even a long book. But four mismatches argue for its own lane:
1. **Head-of-line blocking:** a book render (10 pages × ~30 s audio ≈ 5–6 min CPU) serializes ahead of live activity clips — kids' Read Me taps degrade to the robot fallback voice meanwhile. No priorities exist.
2. **No completion/progress signal:** activities tolerate 404-until-ready; a "your book is ready" parent UX wants a status. Options: HEAD-poll the page clip URLs (zero backend change), or persist per-page render state on the book rows.
3. **No retries** — one flaky page leaves a permanent hole until something re-enqueues.
4. **Shutdown grace 10 s** vs page-length clips; also engine #2 (cloning) latency will be higher than Kokoro's.

Two good shapes: (a) **a second `TtsWorker` instance** dedicated to storytime — the class is instantiable (the singleton is just module wiring), keeping activity clips latency-isolated; note the no-lock lazy engine init assumes one consumer per engine, so either give the clone engine its own cache slot + single consumer, or pre-warm. (b) **Render at generation time, batch-style** — storybooks are authored ahead of reading, so the `batch_tts_audition.py` / `batch_scenes.py` offline-batch pattern (per-item isolation, `--force`, dry-run) fits even better than the on-demand queue: generate book → synth all pages (blocking a background book-generation job, not a request) → mark book ready. The clip cache + static mount serve either way.

## Other findings / risks for the scoping conversation

- **WAV size:** 24 kHz mono 16-bit PCM ≈ 2.9 MB/min. A 20-book library at 5 min narration each ≈ 290 MB in `data/tts/`. No GC exists. Consider OPUS/MP3 encoding for storytime (soundfile writes other formats; `<audio>` plays them) — but that forks the "always .wav" filename contract in `cache.py`.
- **Cache key excludes engine/version/speed** — voice-id versioning (`mom_v1`) is the invalidation lever.
- **`spoken_question_audio_url` is dead wire today** (produced, never consumed) — precedent that adding keys is cheap and non-breaking.
- **`tts` extra is not installed in the base env** (bare `uv sync` strips extras — CLAUDE.md gotcha); stub tests + lazy-import tests assume base env. Storytime backend tests should run under `TOYBOX_TTS_STUB=1` like the Z4 suite.
- **Flag minting:** the project-scoped `add-parent-feature-flag` skill builds a new household flag end-to-end (core module + router + migration seed + TS + parent toggle) — use it for `storytime_enabled`.
- **Parent flag UI precedent:** `frontend/src/parent/components/PlayFeaturesControls` + `parent/api.ts` carry the `neural-voice-enabled` toggle.
- **Voice-cloning privacy fits the house rules** (local-first, on-device) as long as engine #2 is local; anything cloud-based contradicts the project's premise and the OAuth-only Claude auth posture.
