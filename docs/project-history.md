# toybox: project history

This page holds the build history and dated test counts that used to sit in the README. It is a record of how the project got here, written during development; the README has the current plain-words status.

## The story so far

- **Original motivation** — A passive home device that helps a parent improvise structured play with young children, with all audio + state on one home machine and no cloud account.
- **The closed loop (Phase A, 2026-05-02)** — Mic placeholder + listening state machine + persona library + offline activity generator + parent + child UI wired end-to-end. The skeleton works; v1 ships.
- **Actually hearing the room (Phase B)** — silero-VAD + faster-whisper-small replace the placeholder; mode-aware Claude escalation routes short triggers through the NLP registry and only the ambiguous phrases through Claude.
- **Real content + ingest (Phase C–D)** — Toys, rooms, child profiles editable in the parent app; anti-signal feedback so bad suggestions get downweighted; parent PIN gates LAN binding.
- **iPad kiosk (2026-05-04 → 2026-05-10)** — Child surface as a real PWA on a real iPad over LAN, installed via Safari → Add to Home Screen → Guided Access. No app store.
- **Toy action sprites (Phase F → F.5)** — SD 1.5 + LCM-LoRA + Tier C composite generates per-toy action sprites locally. F shipped with a c10.dll crash class ([#61](https://github.com/aberson/toybox/issues/61)) → archived; F.5 replaced it cleanly.
- **Branching gameplay (Phase G, 2026-05-10)** — Overnight 4-agent soak grew the template catalog **25 → 225** with 0% validation failures.
- **Parent UX revamp (Phase H, 2026-05-10)** — Panel-toggle nav → two-level tab shell; per-child columns promoted to global household settings.
- **Transcript management (Phase I, 2026-05-11)** — Household-scoped retention preset, 10s-cadence sweep, fade-out animation on the display.
- **Autonomous play queue (Phase J, 2026-05-14)** — Parent's Play surface becomes an autonomously-fed scrolling queue; tunable cadence + queue depth.
- **Roles + songs + jokes + voice (Phase K, 2026-05-15 → 2026-05-16)** — 10-role taxonomy, 12-theme corpus, 75-song TTS render, song/joke rewards. Catalog **225 → 1,000** templates.
- **Rewards system (Phase L, 2026-05-17)** — Jokes/songs reframed as per-activity reward TYPES; embedded/ending/spontaneity interjection surfaces deleted in favor of set-intersection tag matching. Two-phase terminal advance pattern shipped.
- **Content depth (Phase M, 2026-05-18)** — Periodic-Table-Professor expansion (118 elements + sprites + microgames + 25 element-themed songs) + SEL templates (feelings-naming + perspective-taking + conflict-resolution + friendship-repair). Catalog **1,000 → 1,243**. iPad UAT 11/12 PASS.
- **UX refinements (Phase R, 2026-06-05)** — Cadence loop removed; TriggerButton promoted to prominent CTA; spoken text character limit (parent-configurable, word-boundary truncation); Q&A gating on activity steps (approve-question endpoint + WS push to child kiosk); activity search (GET /api/search, template pinning via ProposeRequest.template_id). **2,288 pytest + 682 vitest** passing.
- **Kiosk visual refresh (Phase S, 2026-06-05)** — Persona-keyed background gradients (detective/princess/wizard/periodic_table/null each get a distinct CSS gradient); step card more prominent (larger font, stronger shadow, dark border); Claude assigns one avatar animation per step at approve-time (`animator.py`, sync urllib call, `SyncAIClient` Protocol); `PersonaAvatar` plays the matching infinite CSS animation (`float/pulse/wobble/jump/shine/spin`) for the duration of each step. **2,298 pytest + 709 vitest** passing.
- **Offline catalog browse (Phase T, 2026-06-06)** — `GET /api/catalog` + `CatalogPanel` let the parent browse and filter the full template library (category/theme chips) with no backend AI.
- **Toy-action animation (Phase V, 2026-06-07)** — hybrid SVD-idle + CSS slot-entry sprites on the kiosk; `prefers-reduced-motion` respected. Replaced the abandoned Phase U AnimateDiff approach.
- **Play depth (Phase W, 2026-06-20)** — parent-involvement + game-complexity dials, a linear↔non-linear toggle, Whisper/STT Q&A answer-grading (off/lenient/strict), a dynamic hybrid online/offline adventure engine, and interactive boss-fight climaxes. **2,469 pytest + 780 vitest** at close.
- **Room import (Phase X, 2026-06-20)** — paste a real-estate listing's HTML/photo URLs → auto-named rooms with **local-CLIP** (ONNX, no cloud) photo→room matching behind an SSRF-guarded fetcher; per-room type + a "stay out" toggle that excludes a room from play. **2,586 pytest + 787 vitest** at close.
- **Scene backdrops (Phase Y, 2026-06-22)** — a pre-rendered cartoon scene library (`scene_catalog`, offline `batch_scenes.py`, no-IPA `generate_scene`) renders a full-bleed backdrop behind the kiosk step card so the cast stands *in* a place. Which scene is picked chains template `scene_id` → the running child's **interests** (free text → allowlisted tokens → scene) → default; persisted on `activities.scene_id` (migration 0030) + served via the existing `/api/static/images` mount. Plus per-call IP-Adapter-scale infra for future per-scene composited art. **2,670 pytest + 802 vitest** at close. ✅ **Complete** — Manual UAT M1 (render) + M2 (iPad) PASS 2026-06-23.
- **In flight: Phase E** — Local model fine-tune via LoRA. Backend substrate already shipped in two carve-outs ([Step 28](https://github.com/aberson/toybox/issues), Step 27 / E3). Full ship gated on ≥50 SFT-filter rows in `labeled_events` — populated naturally as parents tag activities.

## Quality-gate results at past milestones

Backend `2,288 pytest pass / 6 skipped`, frontend `682 vitest pass`, 0 type errors, 0 lint violations at Phase R close (master `a84de0a`, 2026-06-05). Phase M smoke gate (`tests/integration/test_phase_m_smoke.py`) runs the full propose → approve → advance → reward path through real corpora and real DB in 1.65s — no mocks.

## Development process

`/build-phase --plan docs/<phase>-plan.md` per phase. Steps within a phase use `/build-step` (or `/build-step-tdd` for schema/CRUD work). The full skill pipeline lives in `dev/CLAUDE.md`: `/plan-init` or `/plan-feature` → `/plan-review` → `/plan-wrap` → `/repo-init` or `/repo-sync` → `/build-phase` → `/repo-update`.

Phase plans live at `docs/<name>-plan.md`. Each plan step has an `**Issue:** #N` link to a GitHub issue; build-phase walks the plan in order and dispatches `/build-step` per step. UAT happens via bundled iPad sessions at phase close (operator-step format documented in the workspace rule `plan-and-issue-flow.md` (not part of this repo) §"Operator-type steps must not produce code artifacts").

## Phase status (full audit trail)

**Phase M COMPLETE 2026-05-18 at master `a096e11`.** All 14 step issues closed (#153–#166) + umbrella [#152](https://github.com/aberson/toybox/issues/152) closed. M2b sprite render + M7b TTS render + M14 iPad UAT all shipped in the operator session. **UAT verdict: 11/12 PASS, 1 DEFERRED** (row #4 `shrink_into_helium_balloon_voyage` blocked by defect D2 — re-test scheduled in Phase N N6 [#176](https://github.com/aberson/toybox/issues/176) once N0 [#168](https://github.com/aberson/toybox/issues/168) ships). Exceeds 10/12 quality bar. UAT run-doc: [`docs/runs/2026-05-18-phase-m-uat.md`](runs/2026-05-18-phase-m-uat.md).

**Phase M UAT surfaced 3 defects + 1 feature request — folded into 2 follow-up phases (14 issues minted at /repo-sync):**

- **Phase N** (umbrella [#167](https://github.com/aberson/toybox/issues/167), 9 steps [#168–#176](https://github.com/aberson/toybox/issues/167)) — `element_microgame` template shape, bundled with D1 + D2 fixes.
- **Phase O** (umbrella [#177](https://github.com/aberson/toybox/issues/177), 3 steps [#178–#180](https://github.com/aberson/toybox/issues/177)) — parent UX 5-tab refresh.
- **Phase P** (umbrella [#182](https://github.com/aberson/toybox/issues/182), 9 steps [#183–#191](https://github.com/aberson/toybox/issues/182)) — toy image-gen quality redo via IP-Adapter Plus on SD 1.5.
- **Phase Q** (umbrella [#195](https://github.com/aberson/toybox/issues/195), 11 steps [#196–#206](https://github.com/aberson/toybox/issues/195)) — 1:1 element-id → reward mapping.

Phase N parallel-safe block (N0 + N0b + N1-prep + N3) shipped 2026-05-18 at master `555246b`; pytest 2044 (+60) + vitest 601 (+3). Remaining: N1.5 / N1 / N2 / N4 / N5 / N6.

**Phase R COMPLETE 2026-06-05 at master `a84de0a`.** All 4 code steps shipped (#212–#215); umbrella [#211](https://github.com/aberson/toybox/issues/211). R5 iPad UAT (#216) bundled with Phase S UAT. Key deliverables: cadence loop + proposed_ttl removed (play_cadence.py + 3 modules deleted); TriggerButton full-width CTA; spoken text limit (migration 0022, word-boundary truncation in ReadMeButton); Q&A gating on activity steps (migration 0023, POST /approve-question, WS emit); GET /api/search with LIKE scan + template registry + ProposeRequest.template_id pinning. **2,288 pytest + 682 vitest** passing.

## Planning records

Planning: [master plan](plans/master_plan.md), [effort estimates](plans/build-estimates.md), [reconciliation and exact source map](plan-reconciliation/migration.json). Completed evidence is in `docs/completed/`; merged originals are in `docs/archived-plans/`. Operator acceptance and existing holds remain open.

## README status summary as last written (2026-08-23)

> **25 → 1,361 activity templates** across 14 phases shipped, fully on-device. Catalog grows by parent approvals → labeled events → SFT corpus — which is currently **empty by construction**, not merely under-quota: all labeled events to date are template-path with no judge scores, so `eval_dump --sft-export` yields 0 rows (see the [local-model research](research/2026-08-18-local-model-vs-claude-research.md) before resuming Phase E).
>
> **iPad UAT 11/12 PASS** at Phase M close (2026-05-18) — kiosk runs as a Guided Access app on a real iPad over Wi-Fi LAN. **2,788 pytest + 897 vitest** green on master (2026-07-03); Phase Z (persona voices — server-rendered Kokoro-82M neural TTS clips with Web Speech fallback, issues #3–#9 closed) is **code-shipped** with the M1 audition + M2 real-engine smoke **desk-side PASS 2026-08-23** (32/32 audition WAVs; propose→approve→render→serve round trip on the real engine — [run doc](runs/2026-08-23-phase-z-m1-m2-desk.md)); operator listen/casting sign-off + M3 iPad UAT remain ([#10](https://github.com/aberson/toybox/issues/10)–[#12](https://github.com/aberson/toybox/issues/12)); Phase Y (scene backdrops) is **complete** (Manual UAT M1+M2 PASS 2026-06-23); Phase W (play depth) and Phase X (room import) are code-shipped and awaiting iPad UAT ([#223](https://github.com/aberson/toybox/issues/223)). Fully offline once whisper-small + persona avatars + element sprites are cached locally — and every persona voice clip renders on-CPU at home.
