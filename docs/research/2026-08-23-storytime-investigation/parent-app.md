# toybox-storytime — Parent-app frontend investigation

Date: 2026-08-23. Scope: `frontend/src/parent/` (+ shared, child precedents), for scoping a new "Storytime" feature (AI storybooks, paged reader, parent voice cloning, new parent-app tab). All paths absolute under `$env:USERPROFILE/dev/toybox/`.

---

## 0. Ground truth: how the parent app is shaped

- **Routing**: `frontend/src/main.tsx` is a plain `window.location.pathname` switch — `/parent` → `parent/App.tsx`, `/child` → `child/App.tsx`. No react-router. A new parent feature does NOT get a new route; it gets a tab inside `parent/App.tsx`.
- **Tab shell** (Phase H H2, widened by Phase O O1): `parent/App.tsx` (1,639 lines) owns a two-level tab system built from the generic controlled `Tabs` / `SubTabs` / `useTabState` trio in `frontend/src/parent/components/Tabs.tsx`.
  - `TopTab = "play" | "kids-toyboxes" | "settings"` (App.tsx:72), values array `TOP_TAB_VALUES` (App.tsx:86), hook at App.tsx:267-271 (localStorage key `toybox.parent.tabs.top`).
  - Per-section sub-tabs: `PlaySubTab` (5 values — this is the "Phase O 5-tab refresh"; the top level is still 3 tabs), `KidsSubTab` (toys | children | rooms | rewards), `SettingsSubTab` (settings | stats). Each gets its own `useTabState` with its own localStorage key.
  - `useTabState(storageKey, default, validValues)` validates the stored value against `validValues` and silently falls back to the default — so **adding** a new tab key is backward compatible with stale localStorage, no migration needed (the O1 `migratePlaySubTabStorage()` at App.tsx:108 was only needed because O1 *renamed* values).
  - Render: top `<Tabs items=[...]>` at App.tsx:1392-1400; each section is a `{topTab.value === "x" && (...)}` block with its own `<SubTabs>` + `role="tabpanel"` div (Play 1402-1539, Kids 1540-1579, Settings 1580-1628). Panels are mounted only when visible (comment at 1590-1596 states this is deliberate so per-panel fetch/ws work only fires when selected).
- **State**: Zustand store `parent/store.ts` (529 lines) holds only cross-cutting state: auth token, capabilityReason, micState, wsState, toasts, `toyActions`, and the play-queue slots (`proposedList` + `active`). Reducers exported as pure functions for vitest. **Feature panels do NOT use the store** — ToyIngest / RoomIngestBulk / ChildProfileEditor / RewardIngest are all component-local-state components that receive `api: ApiClient` as a prop and fetch on mount. Feature *settings* values (flags, dials) are lifted `useState` in App.tsx, seeded by the bootstrap `Promise.allSettled` batch (App.tsx:416-472).
- **API client**: `parent/api.ts` (2,771 lines), single `ApiClient` class. JSON endpoints go through `request<T>` (adds `X-Toybox-Token` header from `getToken`, JSON-encodes, wraps non-2xx in `ApiError`). Multipart uploads bypass `request<T>` and hand `FormData` to `fetchImpl` directly (uploadToyPhoto:1400, replaceToyImage:~1488, uploadRoomsBulk:1674, replaceRoomImage:1802). Wire-shape interfaces are **hand-mirrored** from the backend Pydantic models with a "Mirror the Pydantic models in src/toybox/api/<x>.py" comment convention (e.g. ChildProfile at api.ts:205).
- **WS**: `parent/ws.ts` — one socket, auth-then-subscribe, `PARENT_TOPICS` list (activity.state, activity, system, listening.mode, triggers.invalidate, transcript, metrics, toy_actions, image_gen.mode). Topic strings are kept in sync by hand with `src/toybox/ws/topics.py` (comment at ws.ts:39). App.tsx fans envelopes out to subscribers via listener-ref sets (`subscribeToTranscripts` App.tsx:328, `subscribeToMetrics` App.tsx:346).
- **Codegen**: `tools/gen_types_ts.py` writes `frontend/src/shared/errors.ts` + `frontend/src/shared/types.ts` by walking Pydantic/StrEnum sources directly (pydantic2ts was never wired — Phase A "case 2" fallback). It currently emits: `Step`/`Choice` (from `toybox.activities.models`), `RoleName` union + `ROLE_DISPLAY_NAMES`, `Animation`, `RewardType`, `TemplateType`, and `VoiceProfile` (from `toybox.personas.models`). Deterministic output, pre-commit `git diff --exit-code` gate. Everything else (ChildProfile, Toy, Room, Activity, settings responses…) is hand-written in `parent/api.ts`. `shared/feature_flags.ts` is explicitly NOT codegen (hand-edited, lock-test-gated).

---

## 1. Q1 — Exact seam for a new "Storytime" top-level tab

The seam is entirely in `parent/App.tsx` plus new component files. Concrete edit list:

1. `frontend/src/parent/App.tsx`
   - `TopTab` union (line 72): add `| "storytime"`.
   - `TOP_TAB_VALUES` (line 86): add `"storytime"`.
   - `<Tabs items=...>` (lines 1392-1397): add `{ key: "storytime", label: "Storytime" }` → renders testid `tab-storytime` automatically.
   - New panel block alongside the three existing `{topTab.value === ... && ...}` blocks (insert after line 1539 or 1628): `{topTab.value === "storytime" && <StorytimePanel api={api} />}`.
   - If sub-tabs are wanted (e.g. Library | New story | Voices): add a `StorytimeSubTab` union + values array + `useTabState` hook with storage key `toybox.parent.tabs.storytime` (mirror `kidsTab`, App.tsx:277-281) and a `<SubTabs>` row inside the panel block.
   - Only if storytime needs bootstrap-seeded settings: extend the `Promise.allSettled` tuple (App.tsx:416-472) — otherwise keep all fetching inside the new component (house pattern: ToyIngest fetches on mount).
2. `frontend/src/parent/components/StorytimePanel.tsx` (+ `.test.tsx`) — new; receives `api: ApiClient` prop, owns its own state, mirrors `ToyIngest.tsx` / `RoomIngestBulk.tsx` structure. Child components (reader-preview, story list, voice manager) live alongside in `components/`.
3. `frontend/src/parent/api.ts` — add `ApiClient` methods + hand-mirrored wire interfaces for the new `/api/stories/...` endpoints (follow the Step-18 children CRUD block at api.ts:1348-1395 as the template; multipart uploads follow uploadToyPhoto at 1400).
4. `frontend/src/parent/components/Tabs.tsx` — **no change** (fully generic).
5. `frontend/src/parent/store.ts` — no change unless storytime gets live WS push (e.g. "story render progress"); then also `parent/ws.ts` `PARENT_TOPICS` + backend `src/toybox/ws/topics.py` + an App.tsx fanout ref mirroring `subscribeToMetrics`.
6. Tests: `App.test.tsx` asserts the three existing tab testids **exist** (lines 340-342) but never asserts "only three" — adding a tab is additive and should not red-fail existing tests. `App.tab-migration.test.tsx` only covers the Play sub-tab key. New `tab-storytime` assertions go in `App.test.tsx` or a new `App.storytime.test.tsx`.

Alternative seam considered: a 6th Play sub-tab. Rejected for scoping — the brief says "separate feature, likely a new parent-app tab", and the Play sub-tabs are category filters over one queue, not feature homes. A new TopTab matches how Kids & Toyboxes hosts independent feature panels.

Kiosk-side note (out of AREA but the seam matters): the child reader would NOT be a new route — `main.tsx` routes `/child` to the kiosk App; a storytime reader on the kiosk would be a new mode inside `child/App.tsx`, gated the same way flags reach it today.

---

## 2. Q2 — Which parts of the parent-feature-flag pattern apply

The project skill `$env:USERPROFILE/dev/toybox/.claude/skills/add-parent-feature-flag/SKILL.md` (395 lines, with eval suite) is the authoritative recipe, verified against the shipped `neural_voice_enabled` flag end-to-end. For a `storytime_enabled` boolean gate, **all 9 steps apply verbatim**:

- Step 0 naming: `storytime_enabled` / `storytime-enabled` / `STORYTIME_ENABLED_DEFAULT` / `StorytimeEnabled`.
- Steps 1-4 backend: core module `src/toybox/core/storytime_enabled.py` (clone `clickable_words_enabled.py`; storage lives once in `_feature_flag.py`), per-flag router `src/toybox/api/storytime_enabled_settings.py` (GET unauthenticated, PUT parent-scoped, **no** If-Match-Version), `app.py` include_router in the alphabetical boolean cohort + comment count bump, migration `00NN_storytime_enabled.sql` seeding string `'true'`/`'false'` via INSERT OR IGNORE (max version is 0031 as of Phase Z — re-derive at build time).
- Step 5: `frontend/src/shared/feature_flags.ts` — union member + defaults entry (flat literals; lock-test regex constraint). Verified current state: 6 flags, `neural_voice_enabled: true` is the newest (lines 36, 50).
- Step 6: `frontend/src/child/api.ts` `KIOSK_FEATURE_FLAG_PATHS` — mandatory even for a "parent-facing" feature; the map is `Record<KioskFeatureFlag, string>` so tsc forces it. This is also exactly how the kiosk reader would learn the gate (kiosk bootstrap fetches every flag — `child/App.tsx:310-374` shows neural_voice_enabled joining the K2 parallel fetch and being threaded App → StepCard as a prop).
- Step 7: two hardcoded test lists (`tests/integration/test_phase_k_feature_flag_lists_agree.py`, `tests/unit/core/test_phase_k_feature_flags.py`). If default is False, `test_all_surviving_flags_default_true` must be reworked, not deleted.
- Step 8 (the CI-invisible one): `parent/api.ts` `getStorytimeEnabled`/`setStorytimeEnabled` pair; `App.tsx` bootstrap — one entry in the `Promise.allSettled` array (~line 453, where `api.getNeuralVoiceEnabled` sits), one name in the destructuring tuple (~line 425), one row in `flagBootstrapResults` (~line 514); toggle in `PlayFeaturesControls.tsx` `FEATURE_TOGGLES` (currently 4 entries; neural_voice at lines 114-120) + its test fixture counts (4→5, `ALL_FLAG_KEYS`, `StubApi` stub). Alternatively the toggle could live inside the Storytime tab itself — the skill notes RewardsSection as the precedent for a flag toggle living with its feature (L8 moved jokes/songs masters there); either way the App.tsx lifted `featureFlags` dict + `onFeatureFlagChanged` callback is the state home.
- Step 9 verification commands as written.

What does NOT fit the pattern: any non-boolean storytime setting (default narrator voice id, max story length). Those belong to the numeric/preset cohort — mirror `spoken_text_limit` (`SpokenTextLimitControl.tsx` + `getSpokenTextLimit`/App.tsx:222 plumbing), and the skill explicitly says stop-and-ask for non-booleans.

Also worth stealing even without a flag: the **bootstrap-seeded lifted state + optimistic default** pattern (every setting in App.tsx matches its backend default locally so a failed fetch never flashes wrong values), and the **PUT-reconcile-via-callback** pattern (`PlayFeaturesControls` holds only transient pendingValue; parent reconciles on success).

---

## 3. Q3 — Recording UI feasibility

**What exists: nothing for mic capture.** `grep MediaRecorder|getUserMedia|mediaDevices` over the entire `frontend/` tree: **zero matches**. No audio-capture UI, no permission-prompt handling, no waveform/level UI anywhere.

**What exists for file upload** (nearest precedents, all in parent app):
- `ToyIngest.tsx` — single-photo `<input type="file">` (lines 760, 1247; input-reset trick at 479) → `api.uploadToyPhoto` (api.ts:1400, multipart `file` part → `POST /api/toys/upload`) → review → `confirmToy` (`POST /api/toys` JSON). The canonical **upload → review → confirm** two-step.
- `RoomIngestBulk.tsx` — bulk `<input type="file">` (≤50 photos) → `uploadRoomsBulk` (api.ts:1674, repeated `files` parts → `POST /api/rooms/upload-bulk`) → `confirmRoomsBulk`.
- `RewardIngest.tsx` — file input at line 737, same family.
- Replace-image variants: `replaceToyImage` (~api.ts:1488), `replaceRoomImage` (api.ts:1802).
- **Paste flow precedent (Phase X)**: `RoomImportPanel.tsx` — paste Redfin HTML/URL text → `parseListing` (`POST /api/rooms/import/parse`, pure server-side parse, no DB write) → operator reviews/edits proposed rooms → `commitRoomImport` (`POST /api/rooms/import/commit`, atomic). Best precedent for any "paste a prompt → review generated pages → commit book" storytime flow.

**What's missing for voice cloning capture**:
1. Any `navigator.mediaDevices.getUserMedia` / `MediaRecorder` code, plus its error/permission UX.
2. A **secure-context story**: getUserMedia requires HTTPS or localhost. The parent app is reached over LAN HTTP on the iPad (TOYBOX_LAN_IP, PIN-gated). On the dev desktop `http://localhost:4000` works, but **on the iPad over LAN HTTP, in-browser mic capture will be hard-blocked by the browser** — this is the single biggest feasibility constraint. Options: (a) record elsewhere (phone Voice Memos) and upload the file — reuses the ToyIngest multipart pattern unchanged, zero new platform risk; (b) add HTTPS (self-signed/mkcert) — new infra, cert-trust friction on iPad; (c) capture only on the desktop at localhost.
3. Audio-file validation/duration UI (the image uploads validate as images server-side; a voice-sample flow needs format/length checks — backend scope).

**Recommendation shape for scoping**: model the voice-sample flow as *file upload first* (multipart `uploadVoiceSample` cloned from `uploadToyPhoto`, accept `audio/*`), with in-browser MediaRecorder as a progressive enhancement guarded by `navigator.mediaDevices && window.isSecureContext` — a recorded Blob feeds the exact same `FormData` path (`form.append("file", new File([blob], "sample.webm"))`), so the upload seam is identical either way.

---

## 4. Q4 — Child profiles in the parent UI, and reuse for story personalization

- **Wire shape** (`parent/api.ts:203-234`, mirrors `src/toybox/api/children.py`): `ChildProfile { id, display_name, birthdate, pronouns, reading_level: "pre-reader"|"early-reader"|"fluent"|null, interests: string|null, comfort: string|null, notes: string|null }`. `interests` is **free text** (comma-ish prose, e.g. "dinos, trains"), not a structured list.
- **CRUD**: `listChildren` (`GET /api/children`), `getChild`, `createChild` (POST), `updateChild` (PATCH, sparse diff body), `deleteChild` (409 `child_in_use` with `referring_activity_count`). api.ts:1351-1395.
- **Sole parent-UI consumer**: `ChildProfileEditor.tsx` under Kids & Toyboxes → Children (App.tsx:1566-1568). It fetches on mount (`listChildren` at line 161), keeps everything component-local, renders a rows list (interests shown at 407-413) + a create/edit form with `field-interests` textarea (574-580). Sparse-diff PATCH via `diffToUpdatePayload` (line 76). **Profiles are not in the Zustand store and not in the bootstrap batch** — any panel that needs them fetches its own copy.
- **Existing personalization consumer**: the Phase Y scene resolver consumes `interests` **server-side** (resolver chain: template scene_id → child interests → default). The frontend never interprets interests; it just edits/sends the string. Same division of labor as the propose path generally: the client sends ids (`persona_id`, `child_id`-ish context), the server joins profile data.
- **Storytime reuse**: the story-create form should call `api.listChildren()` on mount to populate a child-picker (a `<select>` of `display_name`s), then send only `child_id` (plus the prompt) to the new story-generation endpoint; the backend resolves `interests` + `reading_level` + `pronouns` itself, exactly like the Phase Y resolver. `reading_level` is the directly load-bearing field for story text complexity (three-tier union already exists); `interests` seeds themes; `comfort`/`notes` are candidate guardrail inputs. No new frontend profile plumbing is needed — one `listChildren` call and a dropdown. (Privacy note: profiles of real kids — keep personalization resolution on-device/backend per project posture; DB birthdates are placeholders per project memory.)

---

## 5. Q5 — Parent-side audio playback precedent (voice preview)

**None exists in `parent/`.** Grep for `new Audio(` / `<audio` / `.play()` across `frontend/src`: all matches are child-side —
- `child/clip-audio.ts` — Phase Z Z5 singleton `<audio>` element for Kokoro clips (single element because iOS gesture-priming allows src-swaps on a primed element; priming happens at the kiosk PIN gate; single-audio-focus contract vs Web Speech). Clip URLs: `/api/static/tts/<voice>/<sha16>.wav` (served unauthenticated static — the kiosk `<audio>` fetches them with no token header).
- `child/sfx.ts` — preloaded sound-effect pool.
- `child/components/SongPlayer.tsx` — renders an `<audio controls src=...>` element with a load/error state machine (error grace period → Skip affordance). This is the **closest reusable pattern** for a parent-side "preview this voice" card: a plain controls-bearing `<audio>` element pointed at a backend-rendered WAV/MP3 URL, with an onerror fallback message.
- Phase Z's voice **audition** flow (Z7-prep #9, UAT M1 #10) is an offline batch script + manual listening, not UI — there is no in-app audition surface to extend.

Implications for a cloned-voice preview in the Storytime tab: it's net-new UI but low-risk — the parent app runs in a normal click-driven browser session (no kiosk autoplay constraints), so a "▶ Preview" button rendering `SongPlayer`-style `<audio>` (or calling `.play()` on click) against e.g. `/api/static/tts/<cloned-voice>/<sample>.wav` needs none of clip-audio.ts's iOS priming machinery. If preview clips are rendered asynchronously (Phase Z pattern: enqueue → background worker → URL may 404 until rendered), copy SongPlayer's error-grace UX or poll a status endpoint; "TTS clips are best-effort by design" is the established house contract.

---

## 6. Cross-cutting gaps / risks for the scoping doc

1. **getUserMedia secure-context wall** over LAN HTTP on iPad (see §3) — decide file-upload-first vs HTTPS before promising in-browser recording.
2. **App.tsx growth**: 1,639 lines, and every bootstrap-seeded setting adds tuple entries to one `Promise.allSettled`. Keep storytime state inside `StorytimePanel` (ToyIngest precedent); only the `storytime_enabled` flag belongs in the lifted `featureFlags` dict.
3. **Parent UI wiring is not CI-gated** (skill §Step 8 / "NOT covered by any test"): a flag or fetch omission ships green. Treat Step 8 + an integration test through the production caller (code-quality §4) as hard requirements in the plan.
4. **Hand-mirrored wire types** in `parent/api.ts` (not codegen) — new `/api/stories` shapes must follow the "Mirror the Pydantic models" convention and get a producer→consumer test; `gen_types_ts.py` only covers Step/Choice/roles/VoiceProfile enums, so don't plan on codegen for story shapes without extending the tool.
5. **PlayFeaturesControls test fixtures hardcode the toggle count** (currently 4) — budgeted, mechanical, documented in the skill (Step 8c).
6. **WS topic addition** (if story-render progress is pushed): hand-sync between `parent/ws.ts` `PARENT_TOPICS` and `src/toybox/ws/topics.py`; the toy_actions worker → `toyActions` store slice + `subscribeToMetrics` fanout are the two existing patterns to clone.
7. **Voice cloning engine itself** (Chatterbox was the tier-2 candidate in the 2026-07-03 voice survey) is backend scope; the parent-app cost is only: upload/record UI + voices list + preview player + assignment control.
8. **Tab tests are presence-based, not count-based** — adding `tab-storytime` is additive; only new assertions are needed, no fixture surgery in App tests.

## Key files (quick index)

| File | Role |
|---|---|
| `frontend/src/main.tsx` | pathname switch `/parent` vs `/child` |
| `frontend/src/parent/App.tsx` | tab shell (TopTab line 72 / values 86 / Tabs items 1392 / panels 1402-1628), bootstrap allSettled 416-472, flagBootstrapResults 506-515 |
| `frontend/src/parent/components/Tabs.tsx` | generic Tabs/SubTabs/useTabState (no change needed) |
| `frontend/src/parent/api.ts` | ApiClient; children CRUD 1351-1395; multipart uploads 1400/1674/1802; Phase X parse/commit 1726-1753 |
| `frontend/src/parent/store.ts` | Zustand: auth/toasts/queue/toyActions only |
| `frontend/src/parent/ws.ts` | PARENT_TOPICS; sync with `src/toybox/ws/topics.py` |
| `frontend/src/parent/components/PlayFeaturesControls.tsx` | flag toggle home; FEATURE_TOGGLES (4 entries, neural_voice at 114-120) |
| `frontend/src/parent/components/SettingsPanel.tsx` | mounts PlayFeaturesControls (646), SpokenTextLimitControl (614), BannedThemesSettings (653) |
| `frontend/src/parent/components/ChildProfileEditor.tsx` | profiles UI; listChildren on mount (161); interests textarea (574) |
| `frontend/src/parent/components/ToyIngest.tsx` / `RoomIngestBulk.tsx` / `RoomImportPanel.tsx` | upload→review→confirm + paste→parse→commit precedents |
| `frontend/src/shared/feature_flags.ts` | 6-flag union + defaults (hand-edited, lock-tested) |
| `frontend/src/child/api.ts` | KIOSK_FEATURE_FLAG_PATHS (line ~265) |
| `frontend/src/child/components/SongPlayer.tsx` | `<audio>` playback pattern to clone for voice preview |
| `frontend/src/child/clip-audio.ts` | kiosk clip singleton; `/api/static/tts/<voice>/<sha16>.wav` |
| `tools/gen_types_ts.py` | codegen scope: Step/Choice/RoleName/Animation/RewardType/TemplateType/VoiceProfile only |
| `.claude/skills/add-parent-feature-flag/SKILL.md` | full 9-step flag recipe (applies wholesale to `storytime_enabled`) |
