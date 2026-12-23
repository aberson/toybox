# toybox-storytime scoping — image generation, storage, DB conventions

Investigated 2026-08-23 against `$env:USERPROFILE/dev/toybox` (master, latest migration 0031).

---

## 1. The shipped image-gen stack (what storytime can reuse)

### Pipeline module: `src/toybox/image_gen/pipeline.py`

Three generation entry points exist today, all SD 1.5 fp16 + LCM-LoRA (or full cartoon checkpoint) + LCMScheduler, `num_inference_steps=4, guidance_scale=1.0`, 512×512, `pipe.to("cuda")`, `vae.enable_slicing()`:

| Entry | Shape | IPA | rembg | Output | Cache |
|---|---|---|---|---|---|
| `generate_action(reference_bytes, slot, seed, ctx)` | toy action sprite | YES (IP-Adapter Plus, reference = rembg cutout of toy photo) | double pass (isolate input, clean output) | transparent RGBA PNG | `_cached_pipeline` |
| `generate_scene(scene_id, prompt, seed)` (Phase Y) | opaque backdrop, pure text2img | NO | none | opaque RGB PNG | `_cached_scene_pipeline` (separate, deliberately, to avoid cross-contaminating the IPA sprite path) |
| `scripts/generate_persona_avatars.py` (standalone) | character portrait, text2img | NO | none | PNG 512² | script-local pipe |

Key mechanics:
- Heavy imports (`torch`/`diffusers`/`rembg`) live INSIDE `_run_pipeline_sync` / `_run_scene_sync`; module import stays cheap (pinned by `test_lazy_imports`). A storytime pipeline variant must keep this contract.
- Async wrappers run in `asyncio.to_thread` under `asyncio.wait_for` (default 120 s, `TOYBOX_IMAGE_GEN_TIMEOUT_SEC`). CUDA OOM → `ImageGenCapacityError`; timeout → `ImageGenTimeoutError`.
- Stub injection: `TOYBOX_IMAGE_GEN_STUB=1` routes to `tests/fixtures/image_gen/stub_pipeline.py` (`generate_action_stub`, `generate_scene_stub`); `STUB_MODE=oom` and `STUB_DELAY_SEC` simulate failures. CI never needs a GPU. A `generate_story_page` would want a matching `generate_story_page_stub`.
- Cartoon mode dispatch (`TOYBOX_IMAGE_GEN_CARTOON_MODE`, default `checkpoint`): full cartoon checkpoint replaces SD 1.5 base, or base + cartoon LoRA. Both scene and sprite builders repeat this branch — a third variant would be the third copy (candidate for factoring `_build_base_cartoon_pipe()`).
- Negative prompt (`DEFAULT_NEGATIVE_PROMPT`) bans photorealism AND "text, letters, numbers, writing" — good for storybook pictures too (SD 1.5 can't render glyphs; Phase M solved captions with Pillow text overlay, not diffusion).

### Per-call IPA-scale infra (Phase Y) — built FOR this feature

`GenerationContext` (`image_gen/models.py`) carries `ipa_scale: float | None`; `_resolve_ipa_scale` returns the override or module default `IP_ADAPTER_SCALE = 0.6`. The docstring literally says the infra is "additive infra for future per-scene composited art + **coherent multi-sprite story sets (topic 01)**". Crucially, `_run_pipeline_sync` re-pins the scale **per call** on the cached pipeline so overrides never leak between jobs. Higher scale = tighter identity, weaker pose/prompt adherence.

### Capability gate + breaker: `image_gen/capability.py`

- `is_image_gen_capable(check_free_vram=True)` → `(bool, CapabilityReason, detail)`. Reasons: `capable / env_disabled / no_cuda / low_vram / missing_checkpoints`.
- `DEFAULT_MIN_VRAM_GB = 12`; this 8 GB RTX 4070 Laptop host runs with `TOYBOX_IMAGE_GEN_MIN_VRAM_GB=8` override (documented escape valve since the Phase F feasibility study).
- **Boot-only free-VRAM gotcha (CLAUDE.md, verified 2026-08-18):** the worker probes with `check_free_vram=False` per job (`worker.py:_probe_capability`), so VRAM eaten *after* boot (a local LLM, an SVD batch) does NOT trigger the graceful Tier-C fallback — the job OOMs and opens the breaker. Storytime page-rendering must not assume mid-flight VRAM checks exist.
- Breaker: `ImageGenBreaker` wrapping `ai.breaker.CircuitBreaker`; defaults threshold 3, open 300 s (`TOYBOX_IMAGE_GEN_BREAKER_*`). Tier-B failures trip it; Tier-C/structural failures deliberately do not.

### Worker: `image_gen/worker.py` (the pattern to copy for page rendering)

Single asyncio consumer, FIFO, "so SD never contends with itself for VRAM". Load-bearing patterns storytime should replicate:
1. **Dual supersede dedup** — enqueue-time flips existing queued/running row to `superseded` in one `BEGIN IMMEDIATE` tx; run-time recheck (status OR seed mismatch) discards output post-generation and deletes the file.
2. **Restart recovery** — boot sweep flips orphaned `queued`/`running` rows to `failed("interrupted by restart")` BEFORE the consumer starts. A `story_pages` status table needs the same sweep.
3. **Status lifecycle** — `queued → running → done|failed|superseded` (`ToyActionStatus`), `not_started` is UI-only, never persisted; WS envelope per transition on a dedicated topic (`Topic.toy_actions` — storytime would add `Topic.story_pages` or similar).
4. **Write PNG to disk BEFORE the DB done-commit** (crash between → row stays `running` → recovery flips to failed; orphan file harmless).
5. **Mode probe per dispatch** (fresh DB read of `settings.image_gen_mode`) — modes: `cartoon` (Tier B SD), `composite` (Tier C), `claude_svg` (Claude draws SVG, no GPU, bypasses breaker).
6. Shutdown: `queue.join()` under 30 s grace, then cancel; in-flight cancellation writes `failed("interrupted by shutdown")` under `asyncio.shield`.
7. Path defense-in-depth: `_output_path` re-validates toy_id (UUIDv4) even though enqueue validated — story_id must get the same treatment (it becomes a path + URL segment).
8. Fresh random seed per job: `secrets.randbits(63)` (63 bits — SQLite signed INTEGER cap), persisted on the row.

### Tier-C composite fallback: `image_gen/composite.py`

rembg cutout pasted onto hand-drawn 256² action templates (`data/sprites/templates/<slot>.png` + `manifest.json`). CPU-only, ~0.16–2 s/sprite. **Not reusable for story illustrations** — it is a toy-photo-onto-pose-template compositor. Storytime's degraded mode is "text-only page / stock placeholder art", not composite.

---

## 2. Batch scripts (offline pre-render precedents)

### `scripts/batch_scenes.py` (Phase Y — the closest template for a storybook batch)
- Iterates `toybox.activities.scene_catalog.SCENE_IDS`/`SCENE_PROMPTS` (single source of truth module, stdlib-only), calls `generate_scene` via `asyncio.run`, writes `data/images/scenes/<scene_id>.png` — "served at runtime by the existing `/api/static/images` mount with **zero new wiring**".
- Flags: `--dry-run --scene --force --seed N (default 0) --out-dir`. Skip-if-exists by default; per-scene errors logged, batch continues; exit 1 if any failed.
- **Header warning:** "Server must be stopped before running: the scene pipeline and the live sprite pipeline both load to CUDA and will OOM if both run at once (Phase U U3 lesson)."
- CI exercises it under `TOYBOX_IMAGE_GEN_STUB=1`.

### `scripts/generate_persona_avatars.py`
- Standalone pipe build (cartoon checkpoint preferred, else SD15 base; LCM LoRA; NO IPA). Hand-authored per-persona prompts ("children's book illustration style" — nearly a storybook style spec already), **seed derived from `sha256(persona_id) % 2^31` so re-runs are visually stable** — the established character-stability convention.
- Renders to `data/images/persona_art/` first so the operator eyeballs before installing over committed avatars — a good review-before-publish pattern for storybook art.
- Per-render timing logged; OOM aborts the batch, other errors continue.

---

## 3. Storage + serving conventions

### `src/toybox/storage/images.py` (upload pipeline — partially relevant)
- Upload flow: magic-byte MIME sniff (JPEG/PNG/WebP, HEIC rejected) → SHA-256 dedup vs table → stage under `data/images/.staging/<uuid>.<ext>` → `commit_staging` atomic rename into `data/images/<subdir>/`. Subdir whitelist is `{"toys", "rooms", "rewards"}` — **adding `"stories"` is a one-line whitelist extension** (the Phase L precedent for `rewards` is documented in the docstring as the deliberately-preferred shape).
- DB rows store forward-slash relative paths `data/images/<subdir>/<filename>` (`relative_committed_path`); resolved to disk via `on_disk_image_path` honoring `TOYBOX_DATA_DIR`. Worker-generated files use the same shape via `_stored_image_path` (`data/images/toy_actions/<toy_id>/<slot>.png`).
- Windows gotcha handled here: `commit_staging` retries `os.replace` 3× on `PermissionError` (AV/Search Indexer handles) then raises `StagingLockedError` → 503. Note the image-gen worker's `_write_png` has NO such retry.

### Static mounts (`src/toybox/app.py`, all `check_dir=False` so app boots pre-render)
- `/api/static/images` → `images_root()` = `data/images/` — **already serves any new subdir** (scenes needed zero new wiring; `data/images/stories/<story_id>/page-<n>.png` would too).
- `/api/static/tts` → `data/tts/` (Phase Z clip cache).
- `/api/static/songs/audio`, `/api/static/elements` — same idiom.
- `.webp`/`.svg`/`.wav` MIME types explicitly registered (Windows registry gap).
- No auth on static mounts by design (`<img>` can't carry headers; local-dev/LAN kiosk).

### `data/` layout observed
`data/images/{toys, rooms, rewards, scenes, personas, persona_art?, toy_actions/<uuid>/, elements, compare}` · `data/tts/<voice>/<sha16>.wav` · `data/songs/` · `data/sprites/templates/` · `data/models/{image_gen, silero_vad.onnx, whisper…}` · `data/toybox.db`. All gitignored runtime state. Storytime additions would be `data/images/stories/<story_id>/` (pages, cover) and narration under the existing `data/tts/` cache (or `data/tts/<cloned_voice_id>/` — the cache is voice-agnostic).

### TTS clip cache (`src/toybox/tts/cache.py`) — reuse as-is for narration
- ONE module owns `(voice, text) → data/tts/<voice>/<sha256(text)[:16]>.wav` and `/api/static/tts/<voice>/<key>.wav`; producer and mount both import `TTS_AUDIO_URL_PREFIX` (grep-gate test pins the literal to one file). Content-hash keying = free dedupe across repeated text.
- Voice ids validated `[a-z0-9_]{1,64}` (`is_safe_voice_id`) — a cloned parent voice id (e.g. `mom_cloned_v1`) fits the contract unchanged; only the engine behind `synthesize` changes.
- Contract: **clips are best-effort; persisted URL may 404 until the worker renders; consumer falls back (Web Speech)**. A storybook reader can adopt the identical contract per page.

### `src/toybox/tts/worker.py` — the lighter background-render pattern
Single consumer, bounded queue (256), fire-and-forget `call_soon_threadsafe` enqueue, capability-gated no-op, skip-if-exists at enqueue AND drain, queue-full = drop + WARNING, no DB rows/WS/breaker ("a failed clip just never lands; 404 → fallback covers it"). Kokoro clips render ~5–8 s each on CPU. Storytime narration for cloned voices will be slower per clip (cloning TTS is heavier), but the queue shape holds.

---

## 4. DB migration conventions (`src/toybox/db/migrations/`)

- Latest = `0031_neural_voice_enabled.sql` → **storytime starts at 0032**. Zero-padded 4-digit prefix + snake_case name; discovered by sorted `iterdir`.
- Runner (`migrations/__init__.py`): applies each file > `MAX(version)` in `schema_migrations` in ONE `BEGIN/COMMIT` per file, splitting on `sqlite3.complete_statement`. Therefore: **no BEGIN/COMMIT/ROLLBACK inside the file; every statement ends with `;`** (0031's header states this verbatim).
- Forward-only (invariant 10); new columns nullable so pre-existing rows stay valid (0030 `ALTER TABLE activities ADD COLUMN scene_id TEXT` is the model); settings seeds use `INSERT OR IGNORE INTO settings (key, value) VALUES (...)` mirroring a `*_DEFAULT` constant in `src/toybox/core/<flag>.py`.
- Feature flag: the project-scoped skill `add-parent-feature-flag` does the whole end-to-end (core module + per-flag router + app registration + migration seed + TS codegen + kiosk routing + parent toggle + tests) — use it for `storytime_enabled`.
- Table-shape precedent for a page-render status table: `toy_actions(toy_id, slot, status, image_path, seed, error_msg, updated_at)` with `ToyActionStatus` vocabulary; a `stories` + `story_pages` pair would mirror it (`story_pages(story_id, page_no, status, image_path, seed, error_msg, updated_at)`); `spoken_audio_url`-style metadata (Phase Z wire keys) is the precedent for per-page narration URLs.
- Activity mutations use optimistic concurrency (`If-Match-Version` → 409); a `stories` table with parent edits should follow.

---

## 5. Measured timings + VRAM on this box (RTX 4070 Laptop, 8 GB)

| Source | Config | Time | VRAM |
|---|---|---|---|
| `runs/2026-05-06-phase-f-8gb-feasibility.md` | SDXL+IPA 1024², 25 steps, cpu-offload (NOT shipped) | 30.2 s/image | 6.11 GB peak |
| Same doc, SD 1.5 option analysis | SD 1.5+IPA 768², no offload | est. 8–15 s | ~3.0–3.5 GB |
| `runs/2026-05-09-toy-action-sprites-cartoon-soak.md` (**shipped stack**) | SD 1.5 + LCM-LoRA + cartoon ckpt, 512², 4-step, warm pipe | **~2 s/sprite steady-state** (300-sprite soak, 100% success) | **peak 4645 MiB, median 4451 MiB** |
| `runs/2026-06-23-uat-ui-vision-pass.md` | `batch_scenes.py`, 10 scenes incl. cold pipeline load | **~50 s total** (≈5 s amortized; most of it load) | — |
| Tier C composite soak | CPU compositing | 0.16–2 s/sprite | none |
| TTS worker docstring | Kokoro CPU | ~5–8 s/clip | none (CPU) |

**Realistic storytime estimate:** a 10–12-page book at 512² 4-step LCM ≈ 20–40 s of pure generation warm, plus ~30–45 s cold pipeline load if the cache is cold; add ~1–3 s/page if an IPA reference pass is used (IPA adds the CLIP ViT-L encode). Well inside a background pre-render budget; NOT inside a synchronous page-turn budget for cold starts — pre-render the whole book at creation time (worker pattern), let the reader show text-first with pictures popping in via WS/404-retry, exactly like TTS clips.

---

## 6. Character consistency across pages — what's supported per-call today

Already shipped, per call, no new pipeline code:
1. **Seed control** — every entry takes an explicit `seed`; convention for stability is `sha256(entity_id) % 2^31` (persona avatars) or a persisted per-row random seed (toy_actions). One seed per book (or per character) + same style suffix gives loose palette/composition consistency but does NOT lock a character across differing prompts.
2. **IPA reference image with per-call scale** — `generate_action(reference_bytes, …, ctx(ipa_scale=…))` accepts arbitrary reference bytes (it rembg-cuts them first) and re-pins scale per call. The Phase Y docstring explicitly reserves this for "coherent multi-sprite story sets". The strongest available consistency play: render the hero once (cover/character sheet, persona-avatar style prompt), then feed that render as the IPA reference for every page at scale ~0.6–0.8. Caveats: `generate_action` is sprite-shaped (transparent output, slot-vocabulary prompts) — storytime needs a `generate_story_page` variant = `_run_scene_sync` (opaque, free prompt) + the IPA load from `_build_pipeline`; that's a fourth pipeline-builder copy unless the builder is factored.
3. **Prompt anchoring** — `_build_prompt`'s "`<Name> the <ToyType>`" intro + one shared style suffix (scene_catalog shows the one-source-of-truth suffix discipline). Hand-anchored recurring descriptor strings per character (like `_PERSONA_PROMPTS`) is the proven cheap layer.

NOT in the codebase: ControlNet, per-character LoRA/textual inversion, img2img chaining, reference-only attention. With 4-step LCM + SD 1.5, expect "same character family, recognizable outfit/palette" consistency, not pixel-identical characters — the Phase M/persona experience says lean into picture-book looseness rather than fight it.

**VRAM constraint on pipeline variants:** `_cached_pipeline` (IPA) and `_cached_scene_pipeline` are independent full pipelines; each is ~4.5 GB working set. Phase U U3 lesson (repeated in batch_scenes header): two pipelines active on CUDA at once = OOM on this card. Storytime must route page jobs through the SAME single-consumer worker/process as sprite jobs (FIFO shares the GPU) and should prefer ONE pipeline object (IPA-loaded; a text2img call can pass a neutral reference at `ipa_scale=0.0` or just accept scene-pipeline reuse) rather than adding a third resident cache.

---

## 7. Failure modes storytime must design around (Q5)

- **`src/toybox/metrics/` has no image-gen telemetry** — `/api/metrics` covers the AI (Claude) breaker + listening/audio only. Image-gen health is observable solely via `toy_actions` rows + `Topic.toy_actions` WS envelopes. Storytime pages need their own status rows/WS to be observable at all.
- **Breaker semantics**: 3 Tier-B failures → open 300 s → subsequent jobs fail fast (`"image-gen breaker open"`). A whole-book render (10+ jobs) hitting a transient OOM will cascade-fail remaining pages; design the book renderer to re-enqueue failed pages later rather than treating the book as atomic.
- **Boot-only VRAM check** (CLAUDE.md gotcha, verified 2026-08-18): post-boot VRAM pressure → OOM → breaker, no graceful Tier-C flip. If storytime ever co-runs voice-cloning inference on GPU, this bites; Kokoro is CPU so Phase Z doesn't.
- **Restart recovery is mandatory** for any queued/running status table (crash-orphaned rows otherwise leak forever).
- **Best-effort file contract**: URL persisted first, 404 until rendered, consumer falls back (TTS precedent) — the reader UI must render text-only pages gracefully.
- **Windows file locks**: AV/indexer `PermissionError` on rename (images.py retries; worker `_write_png` doesn't — a storytime writer touching many files per book should adopt the retry).
- **`ANIMATOR_TIMEOUT_SEC` (`ai/animator.py:29`) declared but never referenced** — known dead-timeout gotcha; don't copy that pattern (declare-and-wire, with a test).
- **Server-vs-batch CUDA exclusivity** (Phase U U3): any offline storybook batch script must document "stop the server first", like batch_scenes.
- Historic c10.dll crash class (#61) is fixed by the shipped SD 1.5+LCM 512² config — don't drift to SDXL/offload configs.
- Eval-gate gotcha is unrelated to images but a reminder: don't read green gates as evidence without a real baseline.

## 8. Concrete recommendations

1. **Pages**: new `generate_story_page(prompt, seed, ipa_ref: bytes | None, ipa_scale)` in `pipeline.py` modeled on `_run_scene_sync` (opaque, no rembg-out) + optional IPA; factor the duplicated cartoon-builder first. Route through the existing single worker or a sibling with identical lifecycle.
2. **Storage**: `data/images/stories/<story_id>/page-<n>.png` + `cover.png` — served by the existing `/api/static/images` mount, zero wiring; DB stores `data/images/stories/...` forward-slash paths.
3. **Narration**: reuse `tts/cache.py` unchanged (URL = `/api/static/tts/<voice>/<sha16(text)>.wav`); cloned parent voice = new voice id + new engine branch behind the same `synthesize` seam; keep the 404-falls-back contract.
4. **DB**: migration 0032+; `stories` + `story_pages` (toy_actions-shaped status columns); `storytime_enabled` flag via the `add-parent-feature-flag` skill.
5. **Batch/pre-render**: book creation enqueues all pages (background, TTS-worker enqueue ergonomics + ImageGenWorker persistence); reader is text-first with art popping in.
