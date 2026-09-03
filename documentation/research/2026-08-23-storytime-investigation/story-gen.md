# toybox-storytime — Story generation + AI path investigation

Investigated 2026-08-23 against toybox master (`d0b64ea`). All paths relative to `$env:USERPROFILE/dev/toybox/` unless absolute. Focus: what the request_story pipeline produces today, the exact Claude call path a storybook generator should reuse, existing kid-safety controls, entity-vs-activity, and long-form precedents.

---

## Q1 — What the request_story pipeline produces today, and what is reusable

### What it produces

**The propose path makes ZERO Claude calls.** `request_story` is one of four intents (`SUPPORTED_INTENTS`, `src/toybox/activities/generator.py:105`) served by the **fully deterministic offline template engine**. `_do_propose` (`src/toybox/api/activities.py:2735`) → `generate()` (generator.py) which:

1. Loads `src/toybox/activities/templates/branching/request_story.json` — a single JSON file `{"intent": "request_story", "templates": [...]}` containing ~hundreds of hand/soak-authored templates (the 4 intent files total ~1360 templates). Schema-validated (`_schema.json`, Draft 2020-12) + graph-validated (`_validator.py`) and cached per `(templates_dir, intent)`.
2. Filters by time-of-day `buckets` (`evening`, `wind_down`, `always`…), banned themes, linearity dial; falls back intent→`always`→`boredom`.
3. Sorts by `template_id`, seeded `random.Random(seed)` pick; consults the `feedback` table to re-rank candidates (Phase D `consult_and_select`).
4. Fills `{slot}` placeholders via `SlotRegistry` (`activities/slots.py`): catalog-backed `{toy}`/`{room}` + curated word lists `{action_verb}`, `{adjective}`, `{prop}`, `{body_part}`, `{count}`. Role slots `{friend}`, `{guide_mentor}`, etc. are filled from the toy catalog by the Phase K role engine (`content_resolver.resolve_role_slots`), with `GENERIC_DESCRIPTORS` fallbacks.
5. Emits a frozen Pydantic `Activity` (`activities/models.py:365`) with a **deterministic SHA-256-derived UUID** — 3–20 `ActivityStep`s, step text ≤ 600 chars, optional branching (`choices` 2–4 per fork, `next` edges), per-step `action_slot` (10-key sprite vocab), optional `question`/`expected_answer` Q&A gates.

A `request_story` template *is already a small branching storybook*: e.g. `request_story_soak_dragon_01` — "The dragon and the lantern", 5–7 story-beat steps with a fork ("What does Pim do?" → fly/call). But it is short (≤20 steps), text-only, template-authored (not prompt-generated), and consumed as a kiosk step-card run, not a paged book.

### Reusability verdict per component

| Component | Reusable for multi-page storybooks? | Notes |
|---|---|---|
| Branching template engine (`generator.py`) | **Mostly no** as the generation engine — it *selects*, never *writes*. | Its schema conventions (step `id`/`next`/`choices`, ≤600-char bodies) are a good page-graph vocabulary if you want branching books. Steps cap at 20 (`Activity.steps max_length=20`, models.py:406). |
| Slot filling (`slots.py`, role engine) | **Yes, cheaply** — the child-profile personalization is here: `{room}` from real rooms, roles from real toys, kid-safe word lists. | For prompt-based generation you'd inject these as *prompt context* (like adventure `cast`) rather than post-hoc substitution. |
| Personas (`personas/`) | **Yes.** Library personas (detective, periodic_table, princess, wizard) carry `display_name`, `archetype`, `system_prompt`, `behavior_tags`, `voice_profile` (incl. Phase Z `neural_voice` Kokoro id, `personas/models.py:106`). | Wire envelope built by `_persona_row_to_meta` (api/activities.py:2059) — single source of truth; the Z1 fix means pinned personas hydrate identically to random picks. A storybook "narrator persona" can ride the same envelope; parent-clone voices would extend `voice_profile`. |
| Judge (`ai/judge.py` + `ai/rubric.py`) | **Yes, directly.** 6-dimension rubric (schema, age_appropriateness, doability, persona_fidelity, coherence, safety + hallucinated_props), strict-JSON contract, fence-tolerant parser, 30 s timeout, best-effort/never-blocks. | Takes any `Activity` + `GeneratorContext`; a storybook would need either a Story→Activity shim or a sibling `judge_story` with a book rubric (drop "doability", add "narrative arc"/"page pacing"). Caveat: judge currently silently no-ops without an on-disk OAuth token — all 9,202 labeled_events rows have NULL scores (CLAUDE.md gotcha). Sampling: 1-in-5 deterministic `row_id % rate` (`labeled_events.py:56-57,198`). |
| Feedback/signature system | Partially — `compute_signature` keys on `(template_id, slot_values)`; prompt-generated books have no template_id, so signatures would need a new basis (e.g. prompt hash). |

---

## Q2 — Exact Claude call path a "generate a storybook" call should reuse

### Transport (the ONLY allowed pattern — project rule `.claude/rules/claude-auth.md`)

- **Client:** `AnthropicClient` in `src/toybox/ai/client.py:152`. Raw `urllib.request.Request` POST to `https://api.anthropic.com/v1/messages` with headers `Authorization: Bearer <oauth-access-token>`, `anthropic-version: 2023-06-01`, `Content-Type: application/json` (`_post_messages`, client.py:183). **No `anthropic` SDK, no API key** — the SDK was added once and reverted (`32e96f4` → `5bbdefb`); re-adding is a regression.
- **Auth:** `OAuthToken` from `~/.toybox/secrets.json` (`ai/oauth.py`; env override `TOYBOX_SECRETS_PATH`); bridged from Claude CLI creds via `scripts/uat/bridge_claude_creds.py`; background refresh loop in `ai/refresh.py` calls `client.update_token`. FastAPI deps resolve the token **per-request** (`get_sync_ai_client`, api/activities.py:219 — returns `None` when no token, callers must no-op gracefully).
- **Interfaces:** async `AIClient.complete_text(messages, max_tokens, system)` (wraps sync call in `asyncio.to_thread`) and sync `SyncAIClient.complete_text_sync` for sync FastAPI routes. `StubClient` is the universal test double — tests NEVER hit the network.
- **Models:** env-pinned, never hard-coded at call sites: `TOYBOX_CLAUDE_TEXT_MODEL` (default `claude-sonnet-4-6`), `TOYBOX_CLAUDE_VISION_MODEL`, `TOYBOX_CLAUDE_SVG_MODEL` (default `claude-opus-4-8` for hard generation). A storybook generator should likely add `TOYBOX_CLAUDE_STORY_MODEL` following `svg_model()` precedent (client.py:44,69).
- **Transport timeout:** 60 s (`_REQUEST_TIMEOUT_SEC`, client.py:56). **No retries in the client** — retry/gating is the breaker + capability layer's job.

### Gating + resilience (the mandatory wrapper around every call)

- **Capability gate:** `await is_capable(breaker)` (`ai/capability.py:120`) composes six signals via pure `compose_capability` (`core/capability.py:45`), priority-ordered: `config_missing` (listening_mode==1 OR text-model env cleared) → `token_missing` → `token_expired` → `rate_limited` → `breaker_open` → `network_offline` (2 s TCP probe of api.anthropic.com:443). **Storytime is parent-initiated background generation, NOT the kid-facing propose path** — it may follow the S2/judge convention of bypassing the gate and only fail-degrading, but note open issue **#245** (OFFLINE `listening_mode` bypassed by background calls); a new feature should honor the gate and thereby avoid extending that defect.
- **Circuit breaker:** `CircuitBreaker` (`ai/breaker.py`) — closed/open/half_open, 3 consecutive failures opens, 60 s cooldown (env-tunable), 429 opens immediately honoring `Retry-After`. Convention is **one module-singleton breaker per call site** (`_ADVENTURE_BEAT_BREAKER` api/activities.py:4913, `_QA_JUDGE_BREAKER`:4894 — the throwaway-breaker-per-call bug is documented at 4884-4893). Storytime should mint `_STORYBOOK_BREAKER`.
- **Kid-facing timeout pattern (only if a child waits):** the W3/W4 pattern — `ThreadPoolExecutor(max_workers=1)`, `future.result(timeout=8.0)`, `finally: pool.shutdown(wait=False)`, record breaker failure/success (`_make_adventure_online_call`, api/activities.py:4999-5053). A storybook render is minutes-tolerant background work, so the **judge pattern** fits better: `async with asyncio.timeout(N)` + best-effort None-return (`judge.py:139-197`), run detached via the `schedule_judge_sample` thread/task machinery (`labeled_events.py:504`) or a dedicated worker like `tts/worker.py`.

### Offline behavior

Every existing caller degrades, never errors, when the gate is red: escalation falls back to the offline generator (`escalation.py:540-556`), adventure beats fall back to deterministic assembly (`adventure.py:501-521` — bare `except Exception` around the whole online attempt), judge returns None, S2 animator no-ops. Storytime has **no offline generator equivalent** for a novel book, so its offline behavior must be explicit: queue-and-retry-later, or reject at the parent UI with the `CapabilityReason` string (health endpoint already surfaces it). Recommend: persist a `pending` story row and let a worker retry when capable — matching the TTS worker's best-effort-clip design rather than the propose path's instant-fallback design.

### Output parsing conventions

Strict-JSON system prompts + fence-tolerant parsers everywhere: `parse_activity_from_text` (`ai/adapters/claude.py:296`, Pydantic `model_validate_json`), `parse_judge_response` (judge.py:118), `parse_online_beat` (adventure.py:366 — raises `ValueError` → offline fallback). Malformed output is **never** a breaker failure (transport worked): escalation records success and emits a `claude_output_invalid` system-topic warning (escalation.py:619-633). A storybook should define `parse_storybook(text) -> Storybook` in the same style. For long books, note `max_tokens` at call sites today tops out at 2048 (`DEFAULT_GENERATION_MAX_TOKENS`, adapters/claude.py:56) — a 12-page book either needs a bigger budget in one call or (better) the beat-by-beat pattern below.

### Multi-turn precedent

`ClaudeActivityGenerator.generate_activity_loop` (`adapters/claude.py:138`) is the only multi-turn loop: max 8 turns, whole-loop `asyncio.timeout(tool_loop_timeout_sec())`, text-envelope tool protocol (`{"tool_calls":[...]}`) with 6 registered read-only tools (get_persona, get_room, get_inventory, get_recent_transcript, get_prior_steps, get_anti_signal — `ai/tools.py`). It is stub-friendly but explicitly a stop-gap (native tool_use migration deferred to Step 26, never done); activated only by `TOYBOX_GENERATOR_ADAPTER=claude TOYBOX_GENERATOR_MODE=loop`. Usable as a reference, but a page-per-call sequential loop (adventure style) is simpler and proven.

---

## Q3 — Kid-safety / content controls storytime should route through

1. **Banned themes (household-global).** `settings.banned_themes_global` (`core/banned_themes.py`, migration 0009 collapsed per-child lists). Two enforcement points, BOTH needed:
   - Prompt-side: `build_claude_directive(banned_themes, reading_level)` (`content_resolver.py:726`) renders "Do NOT include any of: …" + a reading-level line; escalation appends it to the system prompt (escalation.py:581-585). Storytime's system prompt must append the same directive.
   - Selection-side: `apply_banned_themes_filter` (content_resolver.py:663) — dual-direction case-insensitive substring filter over template id+title, with `SAFE_DEFAULT_TEMPLATE` fallback. For generated books there is no template to filter, so consider a post-generation lexical screen or lean on the judge.
2. **Reading level.** `ResolvedChildren.reading_level` (from child profiles) → `_READING_LEVEL_DIRECTIVES` line in the same directive. Directly applicable to per-child storybooks (Child A early-reader vs Child B pre-reader).
3. **Judge safety floor.** `build_judge_system_prompt` (judge.py:55): "any sharp objects, climbing, ingestion, scary content, shaming language, or kid-alone-with-risk instruction MUST score 1 on safety" + `hallucinated_props` out-of-inventory detection. Async, sampled, advisory — it does NOT block delivery today. Storytime could upgrade it to a **gate**: judge every generated book before it becomes kid-visible (books are non-latency-critical, so a blocking judge pass is affordable — this would be the first blocking use and needs the OAuth-token-missing no-op fixed or explicitly surfaced).
4. **Parent approval as the primary control.** The activity state machine requires parent approve before anything reaches the kiosk (`proposed → approved`, api/activities.py:144). Storytime's parent-facing flow (generate → parent previews pages → publish to kid library) is the strongest control; keep it.
5. **PII redactor — outbound direction only.** `redact_pii` (`ai/redact.py:38`): child names (title-case word-boundary), emails, phones, NANP addresses → `[REDACTED]`. Today used ONLY in `eval_dump.py` (SFT export). **Nothing redacts prompt content sent TO Claude** — escalation sends raw transcript text, adventure sends the raw 30 s transcript window. Storytime prompts will deliberately include the child's name/profile for personalization; that is consistent with existing practice (family-private, subscription OAuth), but if kid dialogue/transcripts feed the story prompt, reuse the transcript-window convention (`_ADVENTURE_TRANSCRIPT_WINDOW_SECONDS = 30`) rather than dumping history.
6. **Prompt-tone conventions.** The adventure system prompts are the house style for kid content: "gentle storyteller… ages 4-7… warm and never scary", boss defeated "by cleverness, courage, teamwork, or kindness" (adventure.py:323-332, 398-411). Storytime should copy this register.
7. **Spoken-text limit.** `settings.spoken_text_limit` (`core/spoken_text_limit.py`, {0,50,100,150,250}, default 150) truncates Web-Speech fallback reads at word boundaries; Phase Z made truncation sentence-aware. A book page read-aloud will hit this — either respect it or scope pages under it (neural clips are pre-rendered full-text, only the fallback truncates).

---

## Q4 — New entity/table vs. activity in the propose/approve/run model

**Recommendation: new `stories`/`story_pages` tables (own module, own router), NOT rows in `activities`.** Concrete code, not taste:

**Against reusing `activities`:**
1. **Hard shape constraints.** `Activity.steps` is `min_length=3, max_length=20` and `Step.text ≤ 600 chars` (models.py:406, 168). A 15–30-page picture book with a few paragraphs per page violates both; loosening them changes the wire contract for every consumer (kiosk StepCard, judge payload, TTS annotator, codegen'd TS types).
2. **The lifecycle is a *session run*, not a *library artifact*.** `activities.session_id` is `NOT NULL REFERENCES sessions` (migration 0001:68) and the state machine is one-way to terminal (`completed/ended/dismissed/didnt_work` have almost no exits, api/activities.py:144-162). A storybook is read repeatedly across days; there is no "re-run" transition — you'd have to clone rows per reading or corrupt state semantics.
3. **`If-Match-Version` exists to serialize kid-kiosk step mutations** (advance/pause/question-approve race control; module docstring api/activities.py:5). A book being read has no server-mutated cursor worth 409-ing over — page position is client-local (or at most a per-child bookmark row). Adopting the version header buys conflict machinery nothing needs.
4. **Every activity side-system would misfire on books:** reward-step appender (reward_type), judge sampler context (`available_toys`/`doability`), feedback signatures (`template_id`-keyed), play-queue, adventure/boss branches, transcript-retention hooks. The Phase K precedent is instructive: even *jokes/songs*, which are far closer to activities, needed a bespoke `_do_propose_standalone` branch (api/activities.py:2410) to avoid the machinery — a book would need to bypass even more.
5. **Storage precedent for "generated durable content" already exists outside activities:** TTS clips are content-addressed files on disk (`tts/cache.py:81` — sha256(text)[:16] under `<data>/tts/<voice>/`), persona avatars and scene backdrops are files + catalog rows. Book pages/illustrations fit that pattern (files + a small metadata table), not `activity_steps` rows.

**What to copy FROM the activity model rather than reuse:**
- The optimistic-versioning *pattern* only if parents can concurrently edit a draft book (unlikely v1).
- The state-machine *pattern* with different states: `generating → draft → approved → archived` (approval is the safety gate, per Q3.4).
- The lazy/step-insert idea inverts: books should be **fully generated and stored up front** (they're reviewed by a parent before the kid sees them), unlike adventures which are lazily generated because they react to the child.
- The wire discipline: pydantic model in a new module + `tools/gen_types_ts.py` codegen so the parent tab and kiosk reader share types (Phase O/N2 precedent).
- Kiosk delivery: a separate `/api/stories/...` router mirrors the per-feature-flag router convention (`api/*_settings.py` one-module-per-flag; `add-parent-feature-flag` skill exists for the storytime enable flag).

**One counterargument honestly stated:** riding activities gets WS broadcast, kiosk auth, and the approve UI "for free." But `_do_propose_standalone` and `_do_propose_adventure` show the cost of each special case inside the 6,400-line `api/activities.py` — the file is already carrying three propose variants; a fourth with violated invariants is the wrong direction, and the feature brief explicitly wants storytime as a separate tab.

---

## Q5 — Long-form / multi-part generation precedents

1. **Phase W dynamic adventure engine (`activities/adventure.py`) — the best-fit skeleton.** An "adventure" generates content **beat-by-beat as the child advances**: pure prompt-build/parse module + API-layer transport; per-beat Claude call (`{"body", "choices"}` strict JSON, 256 max_tokens, 8 s budget) with prior choices (`story_so_far`), cast (hero/ally from toys), stable theme (seeded from activity id via `stable_index`), and transcript window as context; deterministic offline fallback for every beat; hard termination at `MAX_ADVENTURE_BEATS = 6`; beats persisted as `activity_steps` rows with kind `adventure_beat`. **For storytime, run the same loop parent-side at generation time instead of kid-side at advance time**: page N's prompt = premise + pages 1..N-1 summary (the `history` slot) + child profile; stop at page budget; store all pages. The linear/nonlinear dial (`game_linearity`) maps directly to "linear book vs choose-your-path book."
2. **Boss fights (W5, same file)** — precedent for a *structurally distinguished* final unit: distinct kind (`boss_fight`), distinct system prompt, emitted at a fixed index. Maps to a book's cover page / ending page having their own prompts and kinds.
3. **Claude tool-loop (`ai/adapters/claude.py:138`)** — multi-turn single-conversation generation with tool feedback, whole-loop timeout, telemetry list persisted to `labeled_events.tool_calls`. Precedent for a one-conversation "write the whole book" mode; but it's stub-protocol, never productionized against real Claude.
4. **Songs (Phase M) — precedent for offline media batch generation, not runtime generation.** 75 mp3s + corpora (`song_corpus.py`) generated by offline scripts, served as static assets picked by id. Analogy: book illustrations should be batch-rendered by a worker/script (cf. `scripts/batch_scenes.py`, Phase Y) and referenced by path, not generated inline in the request.
5. **TTS clip worker (`tts/worker.py` + `api/activities.py:1130-1224`)** — the background-render + content-addressed-cache + graceful-404-until-ready pattern (`spoken_audio_url` may 404; kiosk falls back to Web Speech). This is exactly the delivery model for per-page narration audio: enqueue `(page_text, voice)` at book-approve time via `enqueue_clip(text, voice)`; the reader's "?" affordance plays the clip URL or falls back. Clips are keyed sha256(text) per voice, so identical pages dedupe for free — and a future parent-clone voice is just a new voice id directory (voice id regex `[a-z0-9_]{1,64}`, cache.py:62).
6. **Multi-beat context passing convention:** both adventure prompts and the judge send **JSON user payloads** (`json.dumps` of a context dict) rather than prose — keep that for storybook page prompts.

---

## Key numbers / constants cheat-sheet

| Constant | Value | Where |
|---|---|---|
| Transport timeout | 60 s | `ai/client.py:56` |
| Breaker threshold / cooldown | 3 fails / 60 s (env-tunable) | `ai/breaker.py:26-27` |
| Capability probe | TCP api.anthropic.com:443, 2 s | `ai/capability.py:51-53` |
| Kid-facing call budget | 8 s (adventure, QA judge) | `api/activities.py:4881,4906` |
| Judge timeout / tokens / sample | 30 s / 1024 / 1-in-5 | `ai/judge.py:47,52`, `labeled_events.py:57` |
| Adventure beat tokens / max beats | 256 / 6 | `api/activities.py:4907`, `adventure.py:59` |
| Loop-mode turns / tokens | 8 / 2048 | `ai/adapters/claude.py:55-56` |
| Activity steps / step text | 3–20 / ≤600 chars | `activities/models.py:406,168` |
| Spoken text limit | {0,50,100,150,250}, default 150 | `core/spoken_text_limit.py` |
| Text model default | `claude-sonnet-4-6` (env `TOYBOX_CLAUDE_TEXT_MODEL`) | `ai/client.py:37,46` |

## Gaps / risks for the storytime design

- No prompt-side PII policy exists for content sent to Claude (only eval-export redaction); storytime will send child names by design — document the choice.
- Judge is advisory-only and currently inert without an on-disk OAuth token (silent no-op; 9,202 NULL rows). If storytime makes the judge a blocking safety gate, that failure mode must become loud.
- `#245`: background Claude calls bypass the OFFLINE listening_mode; a new background generator should honor `is_capable` rather than extend the defect.
- Loop-mode tool protocol is a stub-era text envelope — don't build the book generator on it; page-per-call is the proven shape.
- `max_tokens` conventions are small (≤2048); a whole-book single call needs a deliberate budget decision and the 60 s transport ceiling may bind — page-per-call sidesteps both.
- Banned-themes enforcement for generated (non-template) text has no selection-side filter — prompt directive + judge + parent preview is the available stack.
- Story illustrations (SD 1.5 side) were out of scope here, but note the CLAUDE.md gotcha: image-gen VRAM floor enforced only at boot; a storytime batch-illustration worker shares that risk.
