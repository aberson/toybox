# Toybox master plan

## 1. What This Is
Goal: clear outstanding Toybox acceptance and preserve evidence-gated local inference.
Proposal: docs/plan-reconciliation/master-plan-proposal.html

## Source
- [master-plan.md](../archived-plans/master-plan.md) — immutable original `documentation/master-plan.md`.
- [phase-e.md](../archived-plans/phase-e.md) — immutable original `documentation/plan/phase-e.md`.
- [phase-o-plan.md](../archived-plans/phase-o-plan.md) — immutable original `documentation/plan/awaiting-uat/phase-o-plan.md`.
- [phase-p-plan.md](../archived-plans/phase-p-plan.md) — immutable original `documentation/plan/awaiting-uat/phase-p-plan.md`.
- [phase-q-plan.md](../archived-plans/phase-q-plan.md) — immutable original `documentation/plan/awaiting-uat/phase-q-plan.md`.
- [phase-r-plan.md](../archived-plans/phase-r-plan.md) — immutable original `documentation/plan/awaiting-uat/phase-r-plan.md`.
- [phase-s-plan.md](../archived-plans/phase-s-plan.md) — immutable original `documentation/plan/awaiting-uat/phase-s-plan.md`.
- [phase-t-plan.md](../archived-plans/phase-t-plan.md) — immutable original `documentation/plan/awaiting-uat/phase-t-plan.md`.
- [phase-v-plan.md](../archived-plans/phase-v-plan.md) — immutable original `documentation/plan/awaiting-uat/phase-v-plan.md`.
- [phase-w-plan.md](../archived-plans/phase-w-plan.md) — immutable original `documentation/plan/awaiting-uat/phase-w-plan.md`.
- [phase-x-room-import-plan.md](../archived-plans/phase-x-room-import-plan.md) — immutable original `documentation/plan/awaiting-uat/phase-x-room-import-plan.md`.
- [phase-z-persona-voices-plan.md](../archived-plans/phase-z-persona-voices-plan.md) — immutable original `documentation/plan/awaiting-uat/phase-z-persona-voices-plan.md`.

## Vision
Local-first, family-private play assistance: listen, propose to a parent, run approved activities on a child kiosk, and use feedback to improve play. Complete outstanding acceptance and evidence-gated local inference without reopening shipped phases.

## Principles
Single uvicorn worker; SQLite WAL; parent PIN required for LAN binding; activity mutations require `If-Match-Version`; forward-only migrations abort and preserve DB on failure. Validate photo bytes centrally. Never log transcript text at INFO+. Treat model output and external listing content as data. Subscription OAuth via urllib remains the Claude path. Codegen has one owner (`tools/gen_types_ts.py`). Keep offline fallback; OFFLINE background-call semantics remain explicitly held at F245.

## Glossary
UAT: attended user acceptance on the real iPad. SFT: supervised fine tuning. LoRA: small model adapter. GBNF: grammar-constrained decoding. RTF: compute seconds/audio seconds. IPA: image-conditioning adapter. Phase letters and issue numbers retain their source identity; step IDs prefixed `26-prep` etc. split code and operator work without erasing original #38 ownership.

## How to read this plan
Each Step has status, type, problem, files, dependencies, acceptance and effort. PENDING is not permission to skip prerequisites; HELD cannot dispatch until its named decision resolves. Source quotations labeled retained contract are subordinate to current status and reconciliation notes. Original completed implementation and all historic decision inventories remain immutable in the archives. No completed step receives a future estimate.

## Execution mode
Code work uses isolated build-step branches with review before merge. Operator steps run existing tools and record observations. No live hardware tests, model calls, deployments or issue edits are performed by this documentation cleanup. Shared Toolkit scheduling/status remains at workspace `../../../plan.md` wherever it governs a cross-project dependency; this project does not claim its authority.

## Track structure
Acceptance track: T1 bundle, independent P and Q hardware/content gates, Z voice acceptance. Local-inference track: E0 decision through Steps 25–30, held for the documented runtime conflict. Follow-ups: #244 security and #245 OFFLINE policy. Storytime remains a separate planning handoff.

## Decision graph
```text
E0 -> 25a -> 25b-live -> 25c -> 26-prep -> 26 -> 27-prep -> 27
27 -> 28 -> 28-live -> 30-decision -> 30-prep -> 30
P7 -> P7b-followup (if needed) -> P8
Q7 -> Q7b (if findings, bounded re-skim) -> Q7.5; Q7 -> Q8
Z7 -> Z8 -> Z9; T1 independent; F244 -> F244-live; F245 held
```

## Baseline
Repository at reconciliation start: `71584a3fbc32ad3638a9fbe850cfe0f67083407c`. A–D, iPad, F.5, G–N are shipped; Y code and scene renders shipped but physical acceptance remains per the original master and linked run evidence. O/P/Q/R/S/T/V/W/X/Z code is largely shipped; operator gates remain below. Step 25b probe, 25c benchmark code, E3 backend redaction/export carve-out and Claude-only Step 28 shipped. SVD idle rendering was removed as unusable: `frontend/src/child/components/ToyActionSprite.tsx:14-18` and `ToyActionSprite.module.css:62-68` supersede V2; preserve CSS/static acceptance instead. Z7/Z8 desk-side execution passed, but listen/casting and audible voice check did not. No new completion claims are made from old test counts.

### Architecture and contracts needed for remaining work
Python 3.12/FastAPI/SQLite backend owns activity state; React/TypeScript parent and child routes consume REST and WebSocket envelopes. `src/toybox/api/activities.py` is the activity producer; `activities/generator.py` selects templates; `ai/local.py` has the probe; `ai/tools.py` validates tool arguments; `tts/` owns engine/cache/worker.

Activity identity is UUIDv4, with version integer used by mutation concurrency. `activity_steps` uses activity ID and sequence; wire payload includes body, kind, question and metadata. Tool-call telemetry is a JSON array of `{tool, args, result_summary, latency_ms, error, ts}`; arguments validate before dispatch; timestamp is UTC ISO8601. Model-controlled tool arguments never become shell/path instructions. Adapter axes are `TOYBOX_GENERATOR_ADAPTER=claude|local` and `TOYBOX_GENERATOR_MODE=single|loop`; default claude+single. Local capability checks runtime health and loaded model with an independent breaker.

Element IDs are symbol-lower plus atomic number (`ti-22`); reward IDs `element-song-ti-22`/`element-joke-ti-22`. Reward fallback is element -> family -> theme -> unthemed, preserving persona/audio filters. `Song` adds optional element_id/family to id/title/audio_path/duration/theme/age/persona/license/credit/lyrics; `Joke` adds them to id/setup/punchline/theme/age/persona/optional_toy_slot. Audio remains local-only. TTS metadata contains spoken_audio_url, joke setup/punchline URLs and choice-aligned URL list; clips use `/api/static/tts/<voice>/<sha256(text)[:16]>.wav`; 404 deliberately falls back to Web Speech. VoiceProfile contains rate, pitch, optional voice_name and neural_voice.

Room import parses saved HTML/URLs as data, guards photo fetch against SSRF, validates/stages image bytes centrally, matches with local ONNX CLIP and commits reviewed rooms. Rooms have room_type and active; inactive rooms remain visible to parent but cannot be selected for play. Full existing API, model and runtime reference: [API](../plan/api.md), [data model](../plan/data-model.md), [architecture](../plan/architecture.md), [runtime](../plan/runtime.md).

### Quickstart and verification
From project root, install Python deps with `uv sync --extra image_gen --extra tts` (sync both extras together); install frontend with `npm --prefix frontend install`. Run `uv run python -m toybox.db.migrate`, then `uv run python -m toybox.main --check`. Start backend with `uv run python -m toybox.main --host 127.0.0.1 --port 8000` and frontend with `npm --prefix frontend run dev` (port 4000). Use the launcher and parent PIN for attended LAN/iPad checks; stop owned server processes after a run. Secrets load from the existing local OAuth store; never put values in plans. See [setup](../plan/how-to-run.md) and [recovery](../operator/recovery.md).

Build frontend: `npm --prefix frontend run build`. Verify backend: `uv run pytest`, `uv run ruff check .`, `uv run ruff format --check .`, `uv run mypy src`. Verify frontend: `npm --prefix frontend run typecheck`, `npm --prefix frontend run lint`, `npm --prefix frontend test -- --run`. Regenerate `uv run python tools/gen_types_ts.py` and inspect drift. Real inference, GPU and iPad evidence belongs to explicit operator steps. Failed smoke blocks dependent work; use known default/fallback, preserve evidence and DB, and revert only the responsible future change through review.

## Phases


### Step E0: Resolve the existing local-model hardware decision

- **Status:** HELD
- **Type:** operator
- **Issue:** Phase E #34
- **Flags:** n/a (operator)
- **Problem:** Record a decision on the old Qwen2.5 7B/3B runtime envelope versus the 2026-08-18 recommendation for Qwen3-4B Q5_K_M plus image-gen offload. Old 7B acceptance permits 11GB but this host has 8GB. Preserve local-first privacy; cloud burst requires an explicit separate decision. Existing baseline scores are placeholder and judge scores absent; image-gen free VRAM is only checked at boot and animator timeout is unused. These are evidence prerequisites, not a claim that any model is ready.
- **Files:** `docs/plan/phase-e-decision.md`
- **Depends on:** none; shipped prerequisites in Baseline
- **Done when:** Decision states model, runtime, memory scheduling, exact revised thresholds, baseline provenance and required prerequisite fixes; held downstream requirements are revised and reviewed before dispatch.
- **Effort:** worker 1–3 h; operator attention 0.5–1.5 h. Active time only.
- **Gate / kill / rollback:** Do not advance if acceptance fails; retain evidence and current working fallback. No broadened scope or model/privacy change without the held decision.

- **Hold reason:** Phase E model/runtime/VRAM reconciliation required: old Qwen2.5 plan and newer 8GB research disagree; no hardware or hosted execution authorized by this cleanup.




### Step 25A: Install and verify the selected local runtime

- **Status:** HELD
- **Type:** operator
- **Issue:** #35
- **Flags:** n/a (operator)
- **Problem:** Execute the real-runtime or evidence decision portion of the retained contract below; code prerequisites must already exist.
- **Files:** `src/toybox/ai/`, `scripts/`, `tests/`, `docs/operator/local-runtime.md`
- **Depends on:** E0
- **Done when:** The source acceptance measurements and decision are recorded with actual model/runtime identity; failures remain explicit and prevent dependent work.
- **Effort:** worker 0.5–2 h; operator attention 0.5–2 h. Active time only.
- **Gate / kill / rollback:** Do not advance if acceptance fails; retain evidence and current working fallback. No broadened scope or model/privacy change without the held decision.

- **Hold reason:** Phase E model/runtime/VRAM reconciliation required: old Qwen2.5 plan and newer 8GB research disagree; no hardware or hosted execution authorized by this cleanup.

##### Source contract 25a: E1a — Install runtime + GGUFs

- **Source Problem:** Operator-driven install of the chosen local-inference runtime on the home Windows machine: llama.cpp CUDA build OR Ollama OR LM Studio (Windows-native; no WSL required per [phase-e.md "E1"](../archived-plans/phase-e.md)). Runtime choice + rationale documented in `docs/operator/local-runtime.md` (E1a deliverable). Two GGUFs downloaded to `data/models/` (gitignored): Qwen2.5-7B-Instruct Q4_K_M (primary) and Qwen2.5-3B-Instruct Q5_K_M (fallback). Both verified by sha256 against upstream-published checksums; checksums recorded in the operator doc. Runtime-load probe (whatever the runtime's "load this model" command is) confirms both GGUFs load without OOM on the home GPU. RunPod cloud-burst setup procedure (API key sourcing, billing model — pay-per-second on H100/A100; "when to escalate" criterion: 7B fails benchmark + 3B fails benchmark = cloud-burst trigger) included as an appendix in the operator doc.
- **Original type:** operator
- **Source Issue:** #35
- **Source Flags:** n/a (operator step; not invoked through `/build-step`)
- **Original status:** PENDING
- **Source Depends on:** none (kicks off Phase E)
- **Source Done when:** Runtime process responds on `<TOYBOX_LOCAL_RUNTIME_URL>/v1/models` (or runtime-specific equivalent); both GGUFs sha256-verified; both load via runtime's load command without OOM; `docs/operator/local-runtime.md` covers install + sha256s + RunPod escalation procedure.


### Step 25B: Refresh the real runtime probe

- **Status:** HELD
- **Type:** operator
- **Issue:** #36
- **Flags:** n/a (operator)
- **Problem:** Execute the real-runtime or evidence decision portion of the retained contract below; code prerequisites must already exist.
- **Files:** `src/toybox/ai/`, `scripts/`, `tests/`, `docs/operator/local-runtime.md`
- **Depends on:** 25A
- **Done when:** The source acceptance measurements and decision are recorded with actual model/runtime identity; failures remain explicit and prevent dependent work.
- **Effort:** worker 0.25–0.75 h; operator attention 0.15–0.5 h. Active time only.
- **Gate / kill / rollback:** Do not advance if acceptance fails; retain evidence and current working fallback. No broadened scope or model/privacy change without the held decision.

- **Hold reason:** Phase E model/runtime/VRAM reconciliation required: old Qwen2.5 plan and newer 8GB research disagree; no hardware or hosted execution authorized by this cleanup.

##### Source contract 25b: E1b — Smoke probe

- **Source Problem:** New `uv run python -m toybox.ai.local --probe` CLI sends ONE prompt drawn from `tests/fixtures/eval/prompts.jsonl` through the installed runtime end-to-end. Output is parsed against the existing activity schema (5-step shape OK at this stage — loop-mode lands in E4); any exception, schema mismatch, or non-zero exit fails the probe. Wall-clock budget <60 s. The probe is the autonomous-friendly portion of E1 — it's a real smoke gate against real components (runtime + GGUF + activity schema) but doesn't depend on any human judgment. Probe writes a `data/models/.probe-pass-<iso>.json` marker on success that the benchmark CLI in 25c reads to enforce its "passing probe within the last hour" prerequisite. The CLI also serves as the regression-detection seam: re-running the probe after an OS update / driver bump / GGUF re-download surfaces breakage in <60 s before any benchmark or pilot work wastes a session.
- **Original type:** code
- **Source Issue:** #36
- **Source Flags:** --reviewers code
- **Original status:** PENDING
- **Source Depends on:** Step 25a (#35)
- **Source Done when:** Probe CLI shipped at `src/toybox/ai/local.py`; running `uv run python -m toybox.ai.local --probe` against the chosen runtime parses one fixture activity end-to-end with no exceptions; marker file written; CI-friendly fake-runtime fixture in tests so probe-CLI logic is tested without a real GGUF.


### Step 25C: Measure local inference and record decision

- **Status:** HELD
- **Type:** operator
- **Issue:** #37
- **Flags:** n/a (operator)
- **Problem:** Execute the real-runtime or evidence decision portion of the retained contract below; code prerequisites must already exist.
- **Files:** `src/toybox/ai/`, `scripts/`, `tests/`, `docs/operator/local-runtime.md`
- **Depends on:** 25B
- **Done when:** The source acceptance measurements and decision are recorded with actual model/runtime identity; failures remain explicit and prevent dependent work.
- **Effort:** worker 0.5–2 h; operator attention 0.75–2 h. Active time only.
- **Gate / kill / rollback:** Do not advance if acceptance fails; retain evidence and current working fallback. No broadened scope or model/privacy change without the held decision.

- **Hold reason:** Phase E model/runtime/VRAM reconciliation required: old Qwen2.5 plan and newer 8GB research disagree; no hardware or hosted execution authorized by this cleanup.

##### Source contract 25c: E1c — Benchmark + decision doc

- **Source Problem:** Operator runs `uv run python -m toybox.ai.local_benchmark --prompts tests/fixtures/eval/prompts.jsonl` (10-prompt fixed set drawn from the eval fixtures, deterministic subset `f001` … `f010`) for both 7B Q4_K_M and 3B Q5_K_M. Benchmark CLI refuses to run if the most recent `data/models/.probe-pass-<iso>.json` marker is older than 1 hour (forces 25b re-run, catching runtime drift). Per-prompt: cold-start time, warm first-token latency, steady-state TPS, peak VRAM at 4K context, schema-bound JSON validity %. Aggregate stats written to `docs/local-model-decision.md`. Decision recorded per the gate at [phase-e.md "Manual M6"](../archived-plans/phase-e.md#manual-m6--local-model-tps-check-during-e1): 7B if it clears <30 s cold / <2 s warm / ≥30 TPS / <11 GB VRAM / 100% validity; else 3B if it clears <15 s cold / <1 s warm / ≥60 TPS / <7 GB VRAM / 100% validity; else cloud-burst (RunPod) and Phase E scope re-discussion (privacy thesis vs compute reality is a discussion, not a default — see master plan §"Decision gate"). Decision doc also captures: runtime chosen + rationale, known gotchas surfaced during install, post-mortem on any benchmark numbers that surprised the operator. Future-Phase-F reads this doc instead of re-running E1.

  **Note on 8 GB hosts:** the 7B-vs-3B-vs-cloud-burst gate above measures each model in isolation. On the Plan-default RTX 4070 Laptop (8 GB VRAM shared with F.5 image-gen, which peaks at ~6.1 GB per [`2026-05-06-phase-f-8gb-feasibility.md`](../runs/2026-05-06-phase-f-8gb-feasibility.md)), the decision doc must ALSO record the **contention answer** chosen from: (a) sequentialize image-gen and local-model behind the capability gate, (b) default to 3B-only so both can coexist, or (c) cloud-burst 7B. E1b's marker on this host already recorded 7B at 6115 MiB VRAM at idle-plus-loaded — leaving no headroom for image-gen — so the contention question is operative regardless of which model wins the in-isolation benchmark.

- **Original type:** code prerequisite then operator
- **Source Issue:** #37 (operator); code prereq sub-issue TBD via `/repo-sync`, or attached to #37 via `--issue 37` on the build-step
- **Source Flags:** code prereq runs as `/build-step --reviewers code`; the operator step itself is n/a (human-driven measurement + decision write-up)
- **Original status:** PENDING

##### Code prerequisites (must ship before the operator run)

The Step 25b probe CLI shipped at master `2330de7` covers `--probe` only. The `--benchmark` and `--write-decision-doc` CLIs called out in the Problem statement above are code work that needs to land before the operator can run E1c. Suggested split:

- **Module:** new `src/toybox/ai/local_benchmark.py` (separate from `local.py` to avoid the `python -m toybox.ai.local` self-import RuntimeWarning surfaced at E1b ship — see [`docs/operator/local-runtime.md`](../operator/local-runtime.md) "Recorded on this host" §"Notes / deviations").
- **`--benchmark --model <tag>` behaviour:**
  - Reads the most recent `data/models/.probe-pass-*.json` marker. If absent OR `iso_ts` older than 1 hour, exit 1 with `code=probe_stale detail=...`. Forces an E1b re-run, catching runtime drift since the probe last passed.
  - Iterates the 10-prompt subset `f001` … `f010` from `tests/fixtures/eval/prompts.jsonl` in order.
  - Per-prompt metrics: cold-start time (first request after model load — force-unload via `/api/generate` with `keep_alive=0` between models), warm first-token latency (median across the 10 prompts after the cold call), steady-state TPS (response tokens / wall-clock excluding first-token), peak VRAM at 4 K context (sample `nvidia-smi --query-gpu=memory.used --format=csv,noheader,nounits` mid-generation via a background thread), schema-bound JSON validity (`Activity.model_validate` boolean per prompt).
  - Writes per-model results to `data/models/.benchmark-<model-slug>-<iso>.json` (colon-stripped ISO, matching the marker filename convention E1b established).
- **`--write-decision-doc --7b-results <path> --3b-results <path>` behaviour:** reads both per-model result files, applies the threshold gate from the Problem statement above, and writes `docs/local-model-decision.md` with: per-model metrics table, decision (7B / 3B / cloud-burst), contention-answer placeholder for 8 GB hosts (a/b/c above — operator fills in), runtime choice rationale, known gotchas section (operator fills in).
- **HTTP convention:** urllib only, mirroring `src/toybox/ai/local.py`'s `--probe` pattern. No `requests`, no `httpx`.
- **Tests at `tests/unit/ai/test_local_benchmark.py`:** unit-tested with stub measurements + fake-runtime `http.server` fixture matching `tests/unit/ai/test_local_probe.py`'s pattern. Branches to cover:
  - probe-stale (no marker / marker older than 1 hour) → exit 1 `code=probe_stale`
  - schema-validity tally (mix of valid + invalid `Activity` responses → correct % computed)
  - decision gate (each of 7B-pass / 3B-pass / cloud-burst paths exercised with stub metrics)
  - decision-doc write (assert file contents include both models' metrics tables, the verdict, and the contention-answer placeholder)
  - the real-GPU benchmark itself is NOT unit-tested — the operator step that follows is the live run.
- **Reviewer flags:** `--reviewers code`. No UI, no runtime gauntlet.
- **Done when (code):** `local_benchmark.py` + `test_local_benchmark.py` shipped; ruff/mypy/pytest clean; `LocalActivityGenerator` and `local.py` unchanged from `2330de7`.

##### Operator run (after the code prereq lands)

- **Source Depends on:** Step 25a (#35); Step 25b (#36 — probe pass marker); code prereq above
- **Steps:**
  1. Run `uv run python -m toybox.ai.local --probe` to land a fresh marker (must be within the last hour).
  2. `uv run python -m toybox.ai.local_benchmark --model qwen2.5:7b-instruct-q4_K_M`
  3. `uv run python -m toybox.ai.local_benchmark --model qwen2.5:3b-instruct-q5_K_M`
  4. `uv run python -m toybox.ai.local_benchmark --write-decision-doc --7b-results <path> --3b-results <path>`
  5. Operator inspects `docs/local-model-decision.md`, fills in the contention-answer + runtime-choice + gotchas sections, commits the file.
- **Done when (operator):** Benchmark numbers captured for both GGUFs; `docs/local-model-decision.md` landed with measured numbers + decision (7B / 3B / cloud-burst) + contention answer for 8 GB hosts + runtime choice rationale + known gotchas.
- **Manual companion:** Manual M6 — Local model TPS check ([phase-e.md "Manual M6"](../archived-plans/phase-e.md#manual-m6--local-model-tps-check-during-e1)) IS this step; no separate manual run.


### Step 26A: Implement constrained decoding and comparison harness

- **Status:** HELD
- **Type:** code
- **Issue:** #38
- **Flags:** --reviewers deep
- **Problem:** Author code, tests and operational procedure from the retained source contract below. Real model runs and acceptance belong to the following operator step.
- **Files:** `src/toybox/ai/`, `scripts/`, `tests/`, `docs/operator/local-runtime.md`
- **Depends on:** 25C
- **Done when:** The named source code artifacts exist, offline tests pass, and the real-run procedure is ready; no human gate is claimed complete.
- **Effort:** worker 6–16 h; operator attention 0.5–2 h. Active time only.
- **Gate / kill / rollback:** Do not advance if acceptance fails; retain evidence and current working fallback. No broadened scope or model/privacy change without the held decision.

- **Hold reason:** Phase E model/runtime/VRAM reconciliation required: old Qwen2.5 plan and newer 8GB research disagree; no hardware or hosted execution authorized by this cleanup.

##### Source contract 26: E2 — Constrained-decoding pilot vs Claude baseline

- **Source Problem:** New `LocalActivityGenerator` adapter (`src/toybox/ai/local.py`) implements activity generation behind the same single-shot interface as the existing Claude path, using Outlines OR llama.cpp GBNF grammars for schema-bound output (NOT raw JSON-mode prompting — too brittle on 3B-7B scale per [phase-e.md "Open risks"](../archived-plans/phase-e.md#open-risks)). Held-out eval fixtures from step 15 run against both Claude and local model via `uv run python -m toybox.ai.eval_compare`; judge scores stored side-by-side in `labeled_events` (one row per fixture per generator path). The A/B report writes per-dimension mean delta with bootstrap 95% CI to `docs/eval-runs/<YYYY-MM-DD>-<NN>-claude-vs-<adapter>.md` (NN is zero-padded run-of-day counter so multiple runs per day don't collide; first run is `01`). **Decision recorded:** ship local in mode 2 only / mode 2+3 / not ready, based on the measured deltas + safety auto-fail count. Constrained-decoding library choice (Outlines vs GBNF) recorded with rationale; both options stay supported in `local.py` so swapping is a configuration change, not a refactor. **Grammar rejection handling:** when constrained decoding rejects model output mid-stream (parser violation, max-token exhaustion, schema mismatch), the adapter retries once with the same prompt + a stricter grammar (no optional fields); on second failure, falls back to the existing offline template path with a logged WARNING carrying the violation excerpt (capped at 200 chars to avoid log spam). The offline fallback is the breaker-open / model-down floor that already exists in v1 — extending it here means a flaky local model never blocks the kid-facing path. Eval-fixtures baseline must be populated before this step runs — operator gate: `tests/fixtures/eval/baseline_scores.json` has real Claude scores (NOT placeholder).
- **Original type:** code
- **Source Issue:** #38
- **Source Flags:** --reviewers code
- **Original status:** PENDING
- **Source Depends on:** Step 25c (#37 — decision doc landed → runtime + GGUF chosen); Manual eval-fixtures baseline regen (operator runs `uv run python -m toybox.ai.eval_run --judge claude` once with real OAuth before E2 starts — this is the eval-fixtures baseline gate from [memory line 233](../archived-plans/phase-e.md))
- **Source Done when:** `LocalActivityGenerator` ships at `src/toybox/ai/local.py` with `generate_activity(ctx)` interface matching the Claude path; constrained decoding via the chosen library produces 100% schema-valid output on the held-out fixture set; A/B report at `docs/eval-runs/<date>-<NN>-claude-vs-local.md` has per-dimension delta + bootstrap 95% CI + safety-auto-fail count; mode-2-only / mode-2+3 / not-ready decision recorded in the report; grammar-rejection retry+fallback path covered by integration test (force a rejection, assert offline fallback fires).


### Step 26: Run the constrained-decoding pilot and real baseline

- **Status:** HELD
- **Type:** operator
- **Issue:** #38
- **Flags:** n/a (operator)
- **Problem:** Execute the real-runtime or evidence decision portion of the retained contract below; code prerequisites must already exist.
- **Files:** `src/toybox/ai/`, `scripts/`, `tests/`, `docs/operator/local-runtime.md`
- **Depends on:** 26A
- **Done when:** The source acceptance measurements and decision are recorded with actual model/runtime identity; failures remain explicit and prevent dependent work.
- **Effort:** worker 1–4 h; operator attention 1–3 h. Active time only.
- **Gate / kill / rollback:** Do not advance if acceptance fails; retain evidence and current working fallback. No broadened scope or model/privacy change without the held decision.

- **Hold reason:** Phase E model/runtime/VRAM reconciliation required: old Qwen2.5 plan and newer 8GB research disagree; no hardware or hosted execution authorized by this cleanup.

##### Source contract 26: E2 — Constrained-decoding pilot vs Claude baseline

- **Source Problem:** New `LocalActivityGenerator` adapter (`src/toybox/ai/local.py`) implements activity generation behind the same single-shot interface as the existing Claude path, using Outlines OR llama.cpp GBNF grammars for schema-bound output (NOT raw JSON-mode prompting — too brittle on 3B-7B scale per [phase-e.md "Open risks"](../archived-plans/phase-e.md#open-risks)). Held-out eval fixtures from step 15 run against both Claude and local model via `uv run python -m toybox.ai.eval_compare`; judge scores stored side-by-side in `labeled_events` (one row per fixture per generator path). The A/B report writes per-dimension mean delta with bootstrap 95% CI to `docs/eval-runs/<YYYY-MM-DD>-<NN>-claude-vs-<adapter>.md` (NN is zero-padded run-of-day counter so multiple runs per day don't collide; first run is `01`). **Decision recorded:** ship local in mode 2 only / mode 2+3 / not ready, based on the measured deltas + safety auto-fail count. Constrained-decoding library choice (Outlines vs GBNF) recorded with rationale; both options stay supported in `local.py` so swapping is a configuration change, not a refactor. **Grammar rejection handling:** when constrained decoding rejects model output mid-stream (parser violation, max-token exhaustion, schema mismatch), the adapter retries once with the same prompt + a stricter grammar (no optional fields); on second failure, falls back to the existing offline template path with a logged WARNING carrying the violation excerpt (capped at 200 chars to avoid log spam). The offline fallback is the breaker-open / model-down floor that already exists in v1 — extending it here means a flaky local model never blocks the kid-facing path. Eval-fixtures baseline must be populated before this step runs — operator gate: `tests/fixtures/eval/baseline_scores.json` has real Claude scores (NOT placeholder).
- **Original type:** code
- **Source Issue:** #38
- **Source Flags:** --reviewers code
- **Original status:** PENDING
- **Source Depends on:** Step 25c (#37 — decision doc landed → runtime + GGUF chosen); Manual eval-fixtures baseline regen (operator runs `uv run python -m toybox.ai.eval_run --judge claude` once with real OAuth before E2 starts — this is the eval-fixtures baseline gate from [memory line 233](../archived-plans/phase-e.md))
- **Source Done when:** `LocalActivityGenerator` ships at `src/toybox/ai/local.py` with `generate_activity(ctx)` interface matching the Claude path; constrained decoding via the chosen library produces 100% schema-valid output on the held-out fixture set; A/B report at `docs/eval-runs/<date>-<NN>-claude-vs-local.md` has per-dimension delta + bootstrap 95% CI + safety-auto-fail count; mode-2-only / mode-2+3 / not-ready decision recorded in the report; grammar-rejection retry+fallback path covered by integration test (force a rejection, assert offline fallback fires).


### Step 27A: Author the remaining SFT training driver

- **Status:** HELD
- **Type:** code
- **Issue:** #39
- **Flags:** --reviewers deep
- **Problem:** Author code, tests and operational procedure from the retained source contract below. Real model runs and acceptance belong to the following operator step.
- **Files:** `src/toybox/ai/`, `scripts/`, `tests/`, `docs/operator/local-runtime.md`
- **Depends on:** 26
- **Done when:** The named source code artifacts exist, offline tests pass, and the real-run procedure is ready; no human gate is claimed complete.
- **Effort:** worker 5–14 h; operator attention 0.5–2 h. Active time only.
- **Gate / kill / rollback:** Do not advance if acceptance fails; retain evidence and current working fallback. No broadened scope or model/privacy change without the held decision.

- **Hold reason:** Phase E model/runtime/VRAM reconciliation required: old Qwen2.5 plan and newer 8GB research disagree; no hardware or hosted execution authorized by this cleanup.

##### Source contract 27: E3 — First SFT iteration

> Backend substrate carve-out: see [e3-backend-carveout-plan.md](../completed/e3-backend-carveout-plan.md). This Step 27 ships the model-side work (Unsloth training driver, redacted-corpus export, eval comparison); the carve-out shipped the PII-filter + SFT-export plumbing — `redact_for_sft` column (migration 0013) and the `--sft-filter` CLI gate — ahead of model work.

- **Source Problem:** Unsloth-driven LoRA fine-tuning of the chosen base model on real-use data. Ideal sample target is ≥200 `(inputs, activity, parent_signal)` tuples accumulated in `labeled_events`, but no hard phase-gate floor — training driver only refuses to run with 0 rows (defensive empty-corpus guard, not a gate). The ≥1-month calendar gate (dropped 2026-05-10) and the ≥50-row SFT-filter gate (dropped 2026-05-21) were both vibes-not-load-bearing. Install Unsloth on Windows native via `uv pip install unsloth --torch-backend=auto` per upstream docs (Triton-Windows fragility is a known [phase-e.md "Open risks"](../archived-plans/phase-e.md#open-risks); Llama-Factory documented as fallback if the install breaks). **Migration 0013** adds `redact_for_sft INTEGER NOT NULL DEFAULT 0` to `labeled_events` — operator-set opt-out flag for rows known to contain unredactable PII (rare; default 0 means most rows train). **PII redaction pass:** `eval_dump.py --sft-export` mode applies a redaction filter to the *input* side of every ChatML pair before JSONL emission — transcript text strings have child names (from `children.display_name`), addresses, phone numbers, and full-name patterns scrubbed via a deny-list + regex pass. The filter also drops rows where `redact_for_sft=1`. **Filter combined:** `safety_score>=4 ∧ mean_quality>=3.5 ∧ parent_signal!=-1 ∧ redact_for_sft=0` produces the training corpus. Training driver `scripts/train_lora.py` consumes the redacted ChatML JSONL. Trained adapter merged to GGUF via Unsloth's `save_pretrained_gguf` and deployed to local runtime alongside base. Same eval suite re-run via `eval_compare`; per-dimension delta vs base reported. **Judge-vs-parent agreement re-checked** to detect judge drift on the fine-tuned model (the judge-as-target risk per [phase-e.md "Open risks"](../archived-plans/phase-e.md#open-risks) — optimizing toward judge preferences instead of parent preferences is the failure mode; mitigation: parent signal weighted higher in SFT label composition; periodic agreement audit). Trained adapters live under `data/models/lora/<timestamp>/` (gitignored); registry doc `data/models/lora/REGISTRY.md` (tracked) records active version + base + training data window + measured deltas + PII-filter version (so future audits can re-derive the corpus). RunPod documented as cloud burst for any run that won't fit on the home GPU; escalation criterion + API-key sourcing in `docs/operator/local-runtime.md` from Step 25a.
- **Original type:** code (with operator-driven training run)
- **Source Issue:** #39
- **Source Flags:** --reviewers code
- **Original status:** PENDING
- **Source Depends on:** Step 26 (#38 — local adapter shipped + baseline measured); eval-fixtures baseline current. No calendar gate, no row-count gate (both dropped — ≥50-row gate cut 2026-05-21); operator runs `uv run python -m toybox.ai.labeled_events --count --since <ISO> --sft-filter` for situational awareness only.
- **Source Done when:** Migration 0013 lands + tested forward + idempotent; `eval_dump.py --sft-export` produces redacted ChatML JSONL with PII scrubbed (verified by unit test that injects synthetic PII strings and asserts redaction); `scripts/train_lora.py` runs end-to-end on a real corpus, produces a merged GGUF adapter, exits 0; `data/models/lora/REGISTRY.md` updated with the new adapter row including PII-filter version; eval re-run report at `docs/eval-runs/<date>-<NN>-claude-vs-local-sft1.md` shows per-dimension delta vs base + judge-parent agreement audit.


### Step 27: Run real redacted-corpus SFT and agreement audit

- **Status:** HELD
- **Type:** operator
- **Issue:** #39
- **Flags:** n/a (operator)
- **Problem:** Execute the real-runtime or evidence decision portion of the retained contract below; code prerequisites must already exist.
- **Files:** `src/toybox/ai/`, `scripts/`, `tests/`, `docs/operator/local-runtime.md`
- **Depends on:** 27A
- **Done when:** The source acceptance measurements and decision are recorded with actual model/runtime identity; failures remain explicit and prevent dependent work.
- **Effort:** worker 1–4 h; operator attention 1–3 h. Active time only.
- **Gate / kill / rollback:** Do not advance if acceptance fails; retain evidence and current working fallback. No broadened scope or model/privacy change without the held decision.

- **Hold reason:** Phase E model/runtime/VRAM reconciliation required: old Qwen2.5 plan and newer 8GB research disagree; no hardware or hosted execution authorized by this cleanup.

##### Source contract 27: E3 — First SFT iteration

> Backend substrate carve-out: see [e3-backend-carveout-plan.md](../completed/e3-backend-carveout-plan.md). This Step 27 ships the model-side work (Unsloth training driver, redacted-corpus export, eval comparison); the carve-out shipped the PII-filter + SFT-export plumbing — `redact_for_sft` column (migration 0013) and the `--sft-filter` CLI gate — ahead of model work.

- **Source Problem:** Unsloth-driven LoRA fine-tuning of the chosen base model on real-use data. Ideal sample target is ≥200 `(inputs, activity, parent_signal)` tuples accumulated in `labeled_events`, but no hard phase-gate floor — training driver only refuses to run with 0 rows (defensive empty-corpus guard, not a gate). The ≥1-month calendar gate (dropped 2026-05-10) and the ≥50-row SFT-filter gate (dropped 2026-05-21) were both vibes-not-load-bearing. Install Unsloth on Windows native via `uv pip install unsloth --torch-backend=auto` per upstream docs (Triton-Windows fragility is a known [phase-e.md "Open risks"](../archived-plans/phase-e.md#open-risks); Llama-Factory documented as fallback if the install breaks). **Migration 0013** adds `redact_for_sft INTEGER NOT NULL DEFAULT 0` to `labeled_events` — operator-set opt-out flag for rows known to contain unredactable PII (rare; default 0 means most rows train). **PII redaction pass:** `eval_dump.py --sft-export` mode applies a redaction filter to the *input* side of every ChatML pair before JSONL emission — transcript text strings have child names (from `children.display_name`), addresses, phone numbers, and full-name patterns scrubbed via a deny-list + regex pass. The filter also drops rows where `redact_for_sft=1`. **Filter combined:** `safety_score>=4 ∧ mean_quality>=3.5 ∧ parent_signal!=-1 ∧ redact_for_sft=0` produces the training corpus. Training driver `scripts/train_lora.py` consumes the redacted ChatML JSONL. Trained adapter merged to GGUF via Unsloth's `save_pretrained_gguf` and deployed to local runtime alongside base. Same eval suite re-run via `eval_compare`; per-dimension delta vs base reported. **Judge-vs-parent agreement re-checked** to detect judge drift on the fine-tuned model (the judge-as-target risk per [phase-e.md "Open risks"](../archived-plans/phase-e.md#open-risks) — optimizing toward judge preferences instead of parent preferences is the failure mode; mitigation: parent signal weighted higher in SFT label composition; periodic agreement audit). Trained adapters live under `data/models/lora/<timestamp>/` (gitignored); registry doc `data/models/lora/REGISTRY.md` (tracked) records active version + base + training data window + measured deltas + PII-filter version (so future audits can re-derive the corpus). RunPod documented as cloud burst for any run that won't fit on the home GPU; escalation criterion + API-key sourcing in `docs/operator/local-runtime.md` from Step 25a.
- **Original type:** code (with operator-driven training run)
- **Source Issue:** #39
- **Source Flags:** --reviewers code
- **Original status:** PENDING
- **Source Depends on:** Step 26 (#38 — local adapter shipped + baseline measured); eval-fixtures baseline current. No calendar gate, no row-count gate (both dropped — ≥50-row gate cut 2026-05-21); operator runs `uv run python -m toybox.ai.labeled_events --count --since <ISO> --sft-filter` for situational awareness only.
- **Source Done when:** Migration 0013 lands + tested forward + idempotent; `eval_dump.py --sft-export` produces redacted ChatML JSONL with PII scrubbed (verified by unit test that injects synthetic PII strings and asserts redaction); `scripts/train_lora.py` runs end-to-end on a real corpus, produces a merged GGUF adapter, exits 0; `data/models/lora/REGISTRY.md` updated with the new adapter row including PII-filter version; eval re-run report at `docs/eval-runs/<date>-<NN>-claude-vs-local-sft1.md` shows per-dimension delta vs base + judge-parent agreement audit.


### Step 28: Complete the local-adapter tool loop

- **Status:** HELD
- **Type:** code
- **Issue:** #43
- **Flags:** --reviewers deep
- **Problem:** Implement the remaining local-adapter portion only; Claude carve-out is already shipped. Preserve typed tool args, per-adapter capability/breaker, cancellation, cache policy, telemetry and latency budget.
- **Files:** `src/toybox/ai/`, `scripts/`, `tests/`, `docs/operator/local-runtime.md`
- **Depends on:** 27
- **Done when:** Local loop implementation and offline four-cell integration coverage pass; live acceptance remains Step 28-live.
- **Effort:** worker 6–18 h; operator attention 0.5–2 h. Active time only.
- **Gate / kill / rollback:** Do not advance if acceptance fails; retain evidence and current working fallback. No broadened scope or model/privacy change without the held decision.

- **Hold reason:** Phase E model/runtime/VRAM reconciliation required: old Qwen2.5 plan and newer 8GB research disagree; no hardware or hosted execution authorized by this cleanup.

##### Source contract 28: E4 — Tool-loop refactor

- **Source Problem:** Refactor the generator interface to accept a tool registry (`src/toybox/ai/tools.py`) exposing `get_persona(persona_id)`, `get_room(room_id)`, `get_inventory(child_id, recency_window)`, `get_recent_transcript(window_sec)`, `get_prior_steps(activity_id)`, `get_anti_signal(template_id, slot_dict)`. **Tool args validated via Pydantic schemas BEFORE dispatch** (per §"Design decisions"): UUIDs for `room_id`/`persona_id`/`activity_id`/`child_id`, slug regex for library persona ids, bounded ints for window/limit args. Validation failures return a structured recovery error to the model loop (`{error: "invalid_args", tool: "get_room", reason: "room_id must be UUIDv4"}`) so the model re-issues with valid args rather than crashing. Both adapters (`src/toybox/ai/adapters/claude.py`, `src/toybox/ai/adapters/local.py`) implement loop-mode entry points; single-shot path retained behind `TOYBOX_GENERATOR_MODE=single` flag for fallback. **Two orthogonal env axes wired:** `TOYBOX_GENERATOR_ADAPTER=claude|local` and `TOYBOX_GENERATOR_MODE=single|loop`; default `claude+single` (= v1 behavior). All four cells covered by integration tests (see Appendix §"Adapter × mode matrix"). **`is_local_capable()` extension to `src/toybox/ai/capability.py`** — HTTP GET to `<TOYBOX_LOCAL_RUNTIME_URL>/v1/models` (or runtime-specific equivalent), asserts the chosen model id is in the response, breaker per-adapter so Claude breaker tripping doesn't disable local and vice versa. Tool resolution is cancellation-safe and capped via `TOYBOX_TOOL_LOOP_TIMEOUT_SEC` (default 30 s aggregate per generation). **Tool-call telemetry captured per turn into `labeled_events.tool_calls` JSON sub-array** — shape pinned in Appendix §"Tool-call telemetry shape" (`{tool: str, args: dict, result_summary: str, latency_ms: int, error: str | null, ts: ISO}`); no migration needed since `labeled_events` already has free-form JSON columns. Eval suite re-run; regressions flagged. Latency budget documented (loop generation must complete within Nx single-shot, N tunable via `TOYBOX_LOOP_LATENCY_BUDGET_X` default 3); prompt cache strategy documented (which tool results are cacheable, which aren't — `get_persona`/`get_room`/`get_inventory` cacheable per-activity; `get_recent_transcript`/`get_prior_steps`/`get_anti_signal` re-resolve per turn).

  **Carve-out for autonomous build:** the *Claude-only* parts of this step — tool registry interface, args validation in `tools.py`, `ClaudeActivityGenerator` wrapper, `TOYBOX_GENERATOR_ADAPTER` + `TOYBOX_GENERATOR_MODE` flag plumbing, `is_local_capable()` (with stub probe returning `False` until E1c lands), `labeled_events.tool_calls` sub-array — can land *before* E3 since the master plan's "don't stack tool-loop latency on an unproven model" rationale ([phase-e.md "Sequencing rationale"](../archived-plans/phase-e.md)) only applies once the local adapter is the active loop path. The local-adapter loop-mode implementation stays gated on E1c+E2+E3. When pulled in early, this step becomes the natural "long-unattended autonomous build" target while E1-E3 wait on hardware + telemetry availability — the work is pure code refactor, fully unit/integration tested, no UI gate.
- **Original type:** code
- **Source Issue:** #40 (carve-out, closed 2026-05-05) + #43 (full-step follow-up)
- **Source Flags:** --reviewers code
- **Original status:** CARVE-OUT DONE (2026-05-05, commit `33a4b3c`); full-step PENDING (gated on #36/#37/#38/#39)
- **Source Depends on:** Step 27 (#39) for the full step (local adapter loop-mode); the carve-out landed before E1 (Claude wrapper + tool registry + flag plumbing + `is_local_capable()` stub + `labeled_events.tool_calls` + operator CLI all shipped)
- **Parallel-safe with:** Step 25a (#35), 25b (#36), 25c (#37), 26 (#38), 27 (#39) — but ONLY for the Claude-only carve-out scope (tool registry, ClaudeActivityGenerator wrapper, flag plumbing, capability stub, telemetry sub-array). The full-step local-adapter implementation is strictly sequential after Step 27. Operator picking the autonomous-friendly target should bound `/build-step` scope to the carve-out via the issue body's explicit checklist.
- **Done when (carve-out):** `src/toybox/ai/tools.py` + `src/toybox/ai/adapters/{__init__,claude}.py` shipped; tool args validated by Pydantic schemas with structured recovery errors on invalid args (covered by unit tests using crafted bad-args inputs); `TOYBOX_GENERATOR_ADAPTER` + `TOYBOX_GENERATOR_MODE` env vars wired through generator dispatch; `is_local_capable()` stub returns False with cause "local runtime not yet installed" until E1c lands; ClaudeActivityGenerator passthrough test (single-shot output structurally equal to direct `client.py` output for same context) green; `labeled_events.tool_calls` sub-array populated on all loop-mode generations (covered by integration test).
- **Done when (full step, after E3):** local-adapter loop-mode shipped + integration tested against the live local runtime; all four adapter×mode cells covered by integration tests; latency budget enforced + prompt cache strategy documented in code + commit.


### Step 28A: Observe all four adapter-mode cells on real runtime

- **Status:** HELD
- **Type:** operator
- **Issue:** #43
- **Flags:** n/a (operator)
- **Problem:** Execute the real-runtime or evidence decision portion of the retained contract below; code prerequisites must already exist.
- **Files:** `src/toybox/ai/`, `scripts/`, `tests/`, `docs/operator/local-runtime.md`
- **Depends on:** 28
- **Done when:** The source acceptance measurements and decision are recorded with actual model/runtime identity; failures remain explicit and prevent dependent work.
- **Effort:** worker 0.5–2 h; operator attention 0.75–2 h. Active time only.
- **Gate / kill / rollback:** Do not advance if acceptance fails; retain evidence and current working fallback. No broadened scope or model/privacy change without the held decision.

- **Hold reason:** Phase E model/runtime/VRAM reconciliation required: old Qwen2.5 plan and newer 8GB research disagree; no hardware or hosted execution authorized by this cleanup.

##### Source contract 28: E4 — Tool-loop refactor

- **Source Problem:** Refactor the generator interface to accept a tool registry (`src/toybox/ai/tools.py`) exposing `get_persona(persona_id)`, `get_room(room_id)`, `get_inventory(child_id, recency_window)`, `get_recent_transcript(window_sec)`, `get_prior_steps(activity_id)`, `get_anti_signal(template_id, slot_dict)`. **Tool args validated via Pydantic schemas BEFORE dispatch** (per §"Design decisions"): UUIDs for `room_id`/`persona_id`/`activity_id`/`child_id`, slug regex for library persona ids, bounded ints for window/limit args. Validation failures return a structured recovery error to the model loop (`{error: "invalid_args", tool: "get_room", reason: "room_id must be UUIDv4"}`) so the model re-issues with valid args rather than crashing. Both adapters (`src/toybox/ai/adapters/claude.py`, `src/toybox/ai/adapters/local.py`) implement loop-mode entry points; single-shot path retained behind `TOYBOX_GENERATOR_MODE=single` flag for fallback. **Two orthogonal env axes wired:** `TOYBOX_GENERATOR_ADAPTER=claude|local` and `TOYBOX_GENERATOR_MODE=single|loop`; default `claude+single` (= v1 behavior). All four cells covered by integration tests (see Appendix §"Adapter × mode matrix"). **`is_local_capable()` extension to `src/toybox/ai/capability.py`** — HTTP GET to `<TOYBOX_LOCAL_RUNTIME_URL>/v1/models` (or runtime-specific equivalent), asserts the chosen model id is in the response, breaker per-adapter so Claude breaker tripping doesn't disable local and vice versa. Tool resolution is cancellation-safe and capped via `TOYBOX_TOOL_LOOP_TIMEOUT_SEC` (default 30 s aggregate per generation). **Tool-call telemetry captured per turn into `labeled_events.tool_calls` JSON sub-array** — shape pinned in Appendix §"Tool-call telemetry shape" (`{tool: str, args: dict, result_summary: str, latency_ms: int, error: str | null, ts: ISO}`); no migration needed since `labeled_events` already has free-form JSON columns. Eval suite re-run; regressions flagged. Latency budget documented (loop generation must complete within Nx single-shot, N tunable via `TOYBOX_LOOP_LATENCY_BUDGET_X` default 3); prompt cache strategy documented (which tool results are cacheable, which aren't — `get_persona`/`get_room`/`get_inventory` cacheable per-activity; `get_recent_transcript`/`get_prior_steps`/`get_anti_signal` re-resolve per turn).

  **Carve-out for autonomous build:** the *Claude-only* parts of this step — tool registry interface, args validation in `tools.py`, `ClaudeActivityGenerator` wrapper, `TOYBOX_GENERATOR_ADAPTER` + `TOYBOX_GENERATOR_MODE` flag plumbing, `is_local_capable()` (with stub probe returning `False` until E1c lands), `labeled_events.tool_calls` sub-array — can land *before* E3 since the master plan's "don't stack tool-loop latency on an unproven model" rationale ([phase-e.md "Sequencing rationale"](../archived-plans/phase-e.md)) only applies once the local adapter is the active loop path. The local-adapter loop-mode implementation stays gated on E1c+E2+E3. When pulled in early, this step becomes the natural "long-unattended autonomous build" target while E1-E3 wait on hardware + telemetry availability — the work is pure code refactor, fully unit/integration tested, no UI gate.
- **Original type:** code
- **Source Issue:** #40 (carve-out, closed 2026-05-05) + #43 (full-step follow-up)
- **Source Flags:** --reviewers code
- **Original status:** CARVE-OUT DONE (2026-05-05, commit `33a4b3c`); full-step PENDING (gated on #36/#37/#38/#39)
- **Source Depends on:** Step 27 (#39) for the full step (local adapter loop-mode); the carve-out landed before E1 (Claude wrapper + tool registry + flag plumbing + `is_local_capable()` stub + `labeled_events.tool_calls` + operator CLI all shipped)
- **Parallel-safe with:** Step 25a (#35), 25b (#36), 25c (#37), 26 (#38), 27 (#39) — but ONLY for the Claude-only carve-out scope (tool registry, ClaudeActivityGenerator wrapper, flag plumbing, capability stub, telemetry sub-array). The full-step local-adapter implementation is strictly sequential after Step 27. Operator picking the autonomous-friendly target should bound `/build-step` scope to the carve-out via the issue body's explicit checklist.
- **Done when (carve-out):** `src/toybox/ai/tools.py` + `src/toybox/ai/adapters/{__init__,claude}.py` shipped; tool args validated by Pydantic schemas with structured recovery errors on invalid args (covered by unit tests using crafted bad-args inputs); `TOYBOX_GENERATOR_ADAPTER` + `TOYBOX_GENERATOR_MODE` env vars wired through generator dispatch; `is_local_capable()` stub returns False with cause "local runtime not yet installed" until E1c lands; ClaudeActivityGenerator passthrough test (single-shot output structurally equal to direct `client.py` output for same context) green; `labeled_events.tool_calls` sub-array populated on all loop-mode generations (covered by integration test).
- **Done when (full step, after E3):** local-adapter loop-mode shipped + integration tested against the live local runtime; all four adapter×mode cells covered by integration tests; latency budget enforced + prompt cache strategy documented in code + commit.


### Step 30A: Measure the residual gap after two SFT iterations

- **Status:** HELD
- **Type:** operator
- **Issue:** #42
- **Flags:** n/a (operator)
- **Problem:** Execute the real-runtime or evidence decision portion of the retained contract below; code prerequisites must already exist.
- **Files:** `src/toybox/ai/`, `scripts/`, `tests/`, `docs/operator/local-runtime.md`
- **Depends on:** 27, 28A
- **Done when:** The source acceptance measurements and decision are recorded with actual model/runtime identity; failures remain explicit and prevent dependent work.
- **Effort:** worker 0.5–2 h; operator attention 0.5–1.5 h. Active time only.
- **Gate / kill / rollback:** Do not advance if acceptance fails; retain evidence and current working fallback. No broadened scope or model/privacy change without the held decision.

- **Hold reason:** Phase E model/runtime/VRAM reconciliation required: old Qwen2.5 plan and newer 8GB research disagree; no hardware or hosted execution authorized by this cleanup.

##### Source contract 30: E6 — Preference-pair RL (optional / gated)

- **Source Problem:** DPO or GRPO loop over parent-signal preference pairs `(input, preferred_activity, rejected_activity)` extracted from `labeled_events`. **Hard gate:** only proceeds if E3-E5 leave a measurable gap to Claude that SFT alone has not closed. Criterion per [phase-e.md "E6"](../archived-plans/phase-e.md): mean-dimension-score delta >0.5 on the held-out fixture set after **two** SFT iterations (i.e. E3 ran twice with different telemetry windows; both runs report deltas; if both still >0.5 below Claude, RL is on the table). Decision documented in `docs/rl-decision.md` whether to proceed BEFORE any training begins. If skipped, document why (most likely: SFT closed the gap to within tolerance; RL adds risk + complexity that the measured numbers don't justify). Algorithm choice (DPO vs GRPO) recorded with rationale — DPO is simpler and the default; GRPO only if DPO is unstable on the available preference-pair corpus size. Trained adapters again live under `data/models/lora/<timestamp>/`; registry updated. Eval comparison re-run; agreement audit re-checked.
- **Original type:** code (with operator-driven training run)
- **Source Issue:** #42
- **Source Flags:** --reviewers code
- **Original status:** PENDING (hard-gated — may be permanently skipped)
- **Source Depends on:** Step 27 (#39) ran twice with two distinct telemetry windows (data-volume gate per Step 27 — no calendar minimum). Step 29 was superseded by Phase G; the gap measurement uses single-shot 5-step generation as the comparison shape, since the variable-step path now lives in the offline-template lane (Phase G) rather than in the LLM lane.
- **Source Done when:** `docs/rl-decision.md` landed with the gap measurement + decision; if proceeding: DPO/GRPO loop runs end-to-end on the preference-pair corpus; trained adapter merged + deployed + eval re-run; per-dimension delta vs SFT-only adapter reported; `data/models/lora/REGISTRY.md` updated with the new adapter. If skipped: decision doc explains why (most likely "SFT closed the gap to within tolerance") and Phase E formally closes.


### Step 30B: Implement preference learning only after go decision

- **Status:** HELD
- **Type:** code
- **Issue:** #42
- **Flags:** --reviewers deep
- **Problem:** Author code, tests and operational procedure from the retained source contract below. Real model runs and acceptance belong to the following operator step.
- **Files:** `src/toybox/ai/`, `scripts/`, `tests/`, `docs/operator/local-runtime.md`
- **Depends on:** 30A
- **Done when:** The named source code artifacts exist, offline tests pass, and the real-run procedure is ready; no human gate is claimed complete.
- **Effort:** worker 8–24 h; operator attention 1–3 h. Active time only.
- **Gate / kill / rollback:** Do not advance if acceptance fails; retain evidence and current working fallback. No broadened scope or model/privacy change without the held decision.

- **Hold reason:** Phase E model/runtime/VRAM reconciliation required: old Qwen2.5 plan and newer 8GB research disagree; no hardware or hosted execution authorized by this cleanup.

##### Source contract 30: E6 — Preference-pair RL (optional / gated)

- **Source Problem:** DPO or GRPO loop over parent-signal preference pairs `(input, preferred_activity, rejected_activity)` extracted from `labeled_events`. **Hard gate:** only proceeds if E3-E5 leave a measurable gap to Claude that SFT alone has not closed. Criterion per [phase-e.md "E6"](../archived-plans/phase-e.md): mean-dimension-score delta >0.5 on the held-out fixture set after **two** SFT iterations (i.e. E3 ran twice with different telemetry windows; both runs report deltas; if both still >0.5 below Claude, RL is on the table). Decision documented in `docs/rl-decision.md` whether to proceed BEFORE any training begins. If skipped, document why (most likely: SFT closed the gap to within tolerance; RL adds risk + complexity that the measured numbers don't justify). Algorithm choice (DPO vs GRPO) recorded with rationale — DPO is simpler and the default; GRPO only if DPO is unstable on the available preference-pair corpus size. Trained adapters again live under `data/models/lora/<timestamp>/`; registry updated. Eval comparison re-run; agreement audit re-checked.
- **Original type:** code (with operator-driven training run)
- **Source Issue:** #42
- **Source Flags:** --reviewers code
- **Original status:** PENDING (hard-gated — may be permanently skipped)
- **Source Depends on:** Step 27 (#39) ran twice with two distinct telemetry windows (data-volume gate per Step 27 — no calendar minimum). Step 29 was superseded by Phase G; the gap measurement uses single-shot 5-step generation as the comparison shape, since the variable-step path now lives in the offline-template lane (Phase G) rather than in the LLM lane.
- **Source Done when:** `docs/rl-decision.md` landed with the gap measurement + decision; if proceeding: DPO/GRPO loop runs end-to-end on the preference-pair corpus; trained adapter merged + deployed + eval re-run; per-dimension delta vs SFT-only adapter reported; `data/models/lora/REGISTRY.md` updated with the new adapter. If skipped: decision doc explains why (most likely "SFT closed the gap to within tolerance") and Phase E formally closes.


### Step 30: Run approved preference training or record skip

- **Status:** HELD
- **Type:** operator
- **Issue:** #42
- **Flags:** n/a (operator)
- **Problem:** Execute the real-runtime or evidence decision portion of the retained contract below; code prerequisites must already exist.
- **Files:** `src/toybox/ai/`, `scripts/`, `tests/`, `docs/operator/local-runtime.md`
- **Depends on:** 30B
- **Done when:** The source acceptance measurements and decision are recorded with actual model/runtime identity; failures remain explicit and prevent dependent work.
- **Effort:** worker 1–4 h; operator attention 1–3 h. Active time only.
- **Gate / kill / rollback:** Do not advance if acceptance fails; retain evidence and current working fallback. No broadened scope or model/privacy change without the held decision.

- **Hold reason:** Phase E model/runtime/VRAM reconciliation required: old Qwen2.5 plan and newer 8GB research disagree; no hardware or hosted execution authorized by this cleanup.

##### Source contract 30: E6 — Preference-pair RL (optional / gated)

- **Source Problem:** DPO or GRPO loop over parent-signal preference pairs `(input, preferred_activity, rejected_activity)` extracted from `labeled_events`. **Hard gate:** only proceeds if E3-E5 leave a measurable gap to Claude that SFT alone has not closed. Criterion per [phase-e.md "E6"](../archived-plans/phase-e.md): mean-dimension-score delta >0.5 on the held-out fixture set after **two** SFT iterations (i.e. E3 ran twice with different telemetry windows; both runs report deltas; if both still >0.5 below Claude, RL is on the table). Decision documented in `docs/rl-decision.md` whether to proceed BEFORE any training begins. If skipped, document why (most likely: SFT closed the gap to within tolerance; RL adds risk + complexity that the measured numbers don't justify). Algorithm choice (DPO vs GRPO) recorded with rationale — DPO is simpler and the default; GRPO only if DPO is unstable on the available preference-pair corpus size. Trained adapters again live under `data/models/lora/<timestamp>/`; registry updated. Eval comparison re-run; agreement audit re-checked.
- **Original type:** code (with operator-driven training run)
- **Source Issue:** #42
- **Source Flags:** --reviewers code
- **Original status:** PENDING (hard-gated — may be permanently skipped)
- **Source Depends on:** Step 27 (#39) ran twice with two distinct telemetry windows (data-volume gate per Step 27 — no calendar minimum). Step 29 was superseded by Phase G; the gap measurement uses single-shot 5-step generation as the comparison shape, since the variable-step path now lives in the offline-template lane (Phase G) rather than in the LLM lane.
- **Source Done when:** `docs/rl-decision.md` landed with the gap measurement + decision; if proceeding: DPO/GRPO loop runs end-to-end on the preference-pair corpus; trained adapter merged + deployed + eval re-run; per-dimension delta vs SFT-only adapter reported; `data/models/lora/REGISTRY.md` updated with the new adapter. If skipped: decision doc explains why (most likely "SFT closed the gap to within tolerance") and Phase E formally closes.


### Step T1: One iPad acceptance bundle for O/R/S/T/V/W/X

- **Status:** PENDING
- **Type:** operator
- **Issue:** #223
- **Flags:** n/a (operator)
- **Problem:** Run the retained unique checklists below in one attended session with the parent and both children. Existing closed source issues are coverage aliases, not evidence of PASS. First run `uv run python -m toybox.ai.room_classifier --download` for X8. Configure parent PIN before LAN binding.
- **Files:** `docs/runs/`
- **Depends on:** none; shipped prerequisites in Baseline
- **Done when:** Record a verdict for every checklist row, screenshots where relevant, and dispositions for defects. No acceptance is inferred from unit tests.
- **Effort:** worker 0.5–1.5 h; operator attention 2–4 h. Active time only.
- **Gate / kill / rollback:** Do not advance if acceptance fails; retain evidence and current working fallback. No broadened scope or model/privacy change without the held decision.


#### Current remaining acceptance after existing evidence

The [2026-06-23 backlog triage](../runs/2026-06-23-uat-backlog-triage.md) and [desktop vision pass](../runs/2026-06-23-uat-ui-vision-pass.md) already established mechanical coverage and desktop rendering. O1/O2, W1, X1/X2/X4 require no repeated human behavioral test. The original checklist below remains the coverage map; the remaining human gate is: physical touch/Guided Access and arm's-length readability, animation smoothness/no strobe over time, real room-mic/STT grading and spoken adventure words, both children's engagement/fork/boss-to-reward and toy recognition, and low-priority real-CLIP matching on actual listing photos. P/Q/Z remain separate. Re-run proven mechanical checks only after relevant implementation/environment change.

#### Bundle coverage: O3
- **Problem:** Operator on iPad: visit Play, switch through all 5 sub-tabs (All / Adventures / Elements / Feelings & Friends / Transcriptions), verify proposals show in correct buckets, verify empty-state text shows when bucket is empty, verify `localStorage` persists across reload (close tab, reopen, last selection sticks), verify Transcriptions tab still shows raw transcript log unchanged. Test in both kid-empty (no proposals) and kid-busy (proposals across all 3 categories) moments. Spot-check at least one of each: an Adventure proposal under Adventures, an element activity under Elements, a SEL activity under Feelings & Friends.
- **Produces:** `docs/runs/<YYYY-MM-DD>-phase-o-uat.md` (matches Phase M / K format).
- **Done when:** all 5 tabs work; no engagement regression vs Phase M baseline; operator confirms the categorical split feels useful (not redundant — if the All tab is the only one used in practice, file as Phase P scope-down feedback but Phase O still ships).
- **Status:** DEFERRED-TO-UAT as M1 (2026-05-19). Pure-observation operator step; bundled into the phase-end Manual UAT section below per `/build-phase` skill default.
#### Bundle coverage: R5
- **Problem:** Validate all four R-phase features end-to-end on the iPad kiosk + parent UI.
- **Done when:** UAT checklist below passes:
  1. Play tab shows TriggerButton as a prominent, clearly-tappable CTA (not a text link)
  2. Settings panel shows no cadence control; target depth control still present
  3. "Read Me" on a long step body speaks a truncated version (≤ default 150 chars); full text remains on screen
  4. Read Me limit control in Settings adjusts spoken length (try "off" and "50")
  5. An activity with a question-bearing step: child sees question text + "Waiting for parent…"; Next button absent; parent sees question + approve/skip; tapping approve → child Next button appears; tapping skip → same result
  6. Activity search returns past activities and templates; "Play again" triggers a proposal
- **Depends on:** R1, R2, R3, R4
#### Bundle coverage: S3
- **Problem:** Phase S visual changes (persona gradients, avatar animation) must be validated on a real iPad with both children before shipping; R5 #216 is also bundled in this session.
- **Produces:** UAT pass/fail verdict; `docs/runs/2026-06-<date>-phase-s-uat.md`
- **Done when:** Operator confirms on iPad:
  1. Kiosk background changes to persona-appropriate gradient when activity is approved (test with at least 2 different persona activities)
  2. Avatar animates continuously per step (not static)
  3. Animation changes on step advance (new step, new animation)
  4. No flashing, no strobe, no rapid brightness changes observed
  5. Step card body is clearly readable at arm's length
  6. R5 check: all Phase R features (cadence gone, Read Me limit, Q&A gating, search) still functional — no regressions from S1/S2
  7. Both Child A (age 6) and Child B (age 4) — the real children who use this device — confirm no animation triggers sensory concern
- **Depends on:** S2
#### Bundle coverage: T4
- **Problem:** CatalogPanel is new UI that runs on real hardware with real children; vitest
  covers unit paths but not the actual "parent browses, taps Launch, kiosk runs activity" flow.
- **Produces:** UAT run-doc at `docs/runs/2026-06-<date>-phase-t-catalog-uat.md`
- **Done when:** Operator confirms on iPad:
  1. Parent Play tab shows [Queue | Browse catalog] toggle on Adventures sub-tab
  2. Switching to Browse catalog shows template cards with titles, theme badges, step count
  3. Tapping "Launch" on a template proposes it into the queue (visible in All sub-tab)
  4. Approving a proposed catalog-launched template runs on the kiosk normally
  5. Theme chip filters the visible template list (selecting "pirates" hides non-pirate cards)
  6. Switching back to Queue restores the normal suggestion queue
  7. Elements sub-tab browse shows element templates; Feelings & Friends shows SEL templates
  8. No regressions in the existing R+S features (search, Q&A gating, avatar animations, gradients)
- **Depends on:** T3
#### Bundle coverage: V3
- **Problem:** Validate the hybrid animation on real iPad hardware with both children.
- **Produces:** UAT run-doc at `docs/runs/2026-06-<date>-phase-v-uat.md`
- **Done when:** Operator confirms on iPad:
  1. Step loads → intro animation plays once for the active slot (e.g. jumping bounces in)
  2. After intro: idle slot shows current CSS idle bob on static PNG (or opt-in SVG); no retired SVD WebP swap
  3. After intro: non-idle slots show static PNG (no ongoing animation during reading)
  4. Switching steps replays the intro for the new slot
  5. Temporarily make one sprite unavailable → intro plays, then falls back gracefully to static PNG
  6. Both Child A (6) and Child B (4) react positively; no sensory concern from motion
  7. T1 bundled UAT (R5+S3+O1-O3) and T4 catalog UAT cleared in same session if pending
- **Depends on:** shipped CSS/static renderer
V2 SVD rerender is superseded: `frontend/src/child/components/ToyActionSprite.tsx:14-18` says the garbled output was removed; CSS `idleBob` is the present steady state. Restore test assets after the fallback check.

#### Bundle coverage: W7
- **Problem:** Validate all six Phase W features end-to-end on the iPad kiosk + parent UI.
- **Done when:** UAT checklist passes:
  1. Settings shows Parent-Involvement and Game-Complexity dials; both persist across reload (no
     behavior expected — stubs)
  2. Game-Linearity toggle: `linear` → next proposed activity has no choice steps; `nonlinear` →
     branching returns
  3. Q&A grading `off` → parent-tap approval works as before; `lenient`/`strict` → speaking a
     correct answer near the home mic auto-advances a question step without a parent tap; a wrong/
     silent answer leaves it for the parent
  4. Propose an adventure: each advance shows a new beat that reflects the prior choice and
     recently-spoken words; offline (airplane mode) the adventure still advances with template
     beats
  5. A boss fight appears as a distinct climax beat (no flashing), casts a boss-role toy, and
     resolves to the reward; disabling `boss_fights_enabled` removes it
  6. No console errors; kiosk transitions occur without manual reload
- **Depends on:** W1, W2, W3, W4, W5, W6
#### Bundle coverage: X8
- **Problem:** Validate room import end-to-end in the real parent UI — including the **real local
  CLIP model** (the test suite ran model-free; this is the first exercise of the actual classifier).
- **Prereq:** run the model download once: `uv run python -m toybox.ai.room_classifier --download`
  (vendors the CLIP ONNX model into `data/models/clip/`). Confirm `data/models/clip/` populated.
- **Done when:** UAT checklist passes:
  1. Save a Redfin listing page (or copy its photo URLs); paste into the import panel; parse shows
     a sensible room breakdown + photo count
  2. Proposed rooms are named per type (Bedroom #1…, Bathroom #1…); names/types are editable
  3. Photos are best-guess matched; at least one mismatch can be reassigned or set to N/A
  4. A room with no good photo commits as N/A (no broken image)
  5. Commit creates the rooms; they appear in the rooms list with their type
  6. Toggling "stay out" on a room keeps it in the parent list but it no longer appears in proposed
     activities; untoggling restores it
  7. Pasting a page with a non-Redfin/private photo URL does not fetch it (skipped, not an error)
- **Depends on:** X6, X7


### Step P7: Inspect image identity, pose, memory and selected scale

- **Status:** PENDING
- **Type:** operator
- **Issue:** #189
- **Flags:** n/a (operator)
- **Problem:** On the F.5-capable host with P1-P6 deployed (initial `IP_ADAPTER_SCALE = 0.6` from P4): pick one existing ingested toy with a clear reference photo (Plush Unicorn `2e6931e0…` from the existing fixtures is a good candidate per the F.5 smoke history). Generate all 10 action sprites via the existing per-toy endpoint `POST /api/toys/{toy_id}/actions/regenerate`. Operator inspects each sprite at `data/images/toy_actions/<toy_id>/<slot>.png`:
  - Does the sprite visually resemble the toy in the reference photo? (Identity check.)
  - Is the action recognizable as the slot it represents? (Pose-intent check.)
  - Are any sprites obviously broken (smeared, pseudo-text, wrong subject)? (Quality floor.)
  
  Capture per-sprite wall-clock + peak VRAM via `nvidia-smi --query-gpu=memory.used --format=csv` during a single 10-slot run. **If identity is weak or pose collapses across multiple slots, scale-knob tuning is needed.** The tune itself is per-operator-judgment: try 0.4 (loosen identity) and 0.8 (tighten identity), regenerate at each value, eyeball the side-by-side. **Operator does NOT edit code here** — the code change lives in P7b. P7's deliverable is a run-doc that names the chosen value in plain text.
  
  Mechanism for trying alternate scale values without a code change: operator temporarily edits `IP_ADAPTER_SCALE` in their working tree, restarts the backend (`uv run --extra image_gen python -m toybox.main`), regenerates, compares; then **reverts the local edit** so P7's git state is clean. The chosen value is then encoded in the run-doc for P7b to apply formally.
  
  Document chosen value + eyeballed per-slot quality + per-sprite wall-clock + peak VRAM in `docs/runs/2026-MM-DD-phase-p-smoke.md`. State the chosen value verbatim and visibly (e.g. a line reading `"P7b should set IP_ADAPTER_SCALE = 0.7"`) so P7b can ingest it unambiguously.
- **Files:** `scripts/`, `src/toybox/`, `tests/`, `docs/runs/`
- **Depends on:** none; shipped prerequisites in Baseline
- **Done when:** 10/10 sprites generate without crash. Operator judgment: identity AND pose are visibly improved over the pre-P state on at least 7 of 10 sprites. Scale value pinned in the run-doc. Per-sprite wall-clock < 5s warm. Peak VRAM < 7 GB on the 8 GB host. Run-doc committed. **Working tree is clean (no IP_ADAPTER_SCALE edit lingering).**
- **Effort:** worker 0.5–1.5 h; operator attention 1–3 h. Active time only.
- **Gate / kill / rollback:** Do not advance if acceptance fails; retain evidence and current working fallback. No broadened scope or model/privacy change without the held decision.

#### Retained acceptance contract
- **Source Problem:** On the F.5-capable host with P1-P6 deployed (initial `IP_ADAPTER_SCALE = 0.6` from P4): pick one existing ingested toy with a clear reference photo (Plush Unicorn `2e6931e0…` from the existing fixtures is a good candidate per the F.5 smoke history). Generate all 10 action sprites via the existing per-toy endpoint `POST /api/toys/{toy_id}/actions/regenerate`. Operator inspects each sprite at `data/images/toy_actions/<toy_id>/<slot>.png`:
  - Does the sprite visually resemble the toy in the reference photo? (Identity check.)
  - Is the action recognizable as the slot it represents? (Pose-intent check.)
  - Are any sprites obviously broken (smeared, pseudo-text, wrong subject)? (Quality floor.)
  
  Capture per-sprite wall-clock + peak VRAM via `nvidia-smi --query-gpu=memory.used --format=csv` during a single 10-slot run. **If identity is weak or pose collapses across multiple slots, scale-knob tuning is needed.** The tune itself is per-operator-judgment: try 0.4 (loosen identity) and 0.8 (tighten identity), regenerate at each value, eyeball the side-by-side. **Operator does NOT edit code here** — the code change lives in P7b. P7's deliverable is a run-doc that names the chosen value in plain text.
  
  Mechanism for trying alternate scale values without a code change: operator temporarily edits `IP_ADAPTER_SCALE` in their working tree, restarts the backend (`uv run --extra image_gen python -m toybox.main`), regenerates, compares; then **reverts the local edit** so P7's git state is clean. The chosen value is then encoded in the run-doc for P7b to apply formally.
  
  Document chosen value + eyeballed per-slot quality + per-sprite wall-clock + peak VRAM in `docs/runs/2026-MM-DD-phase-p-smoke.md`. State the chosen value verbatim and visibly (e.g. a line reading `"P7b should set IP_ADAPTER_SCALE = 0.7"`) so P7b can ingest it unambiguously.
- **Source Produces:** Run-doc at `docs/runs/2026-MM-DD-phase-p-smoke.md` naming the chosen `IP_ADAPTER_SCALE` value. No code changes — operator's working tree is clean at step end.
- **Source Done when:** 10/10 sprites generate without crash. Operator judgment: identity AND pose are visibly improved over the pre-P state on at least 7 of 10 sprites. Scale value pinned in the run-doc. Per-sprite wall-clock < 5s warm. Peak VRAM < 7 GB on the 8 GB host. Run-doc committed. **Working tree is clean (no IP_ADAPTER_SCALE edit lingering).**
- **Status:** DEFERRED-TO-UAT as M1 (2026-05-19). Per operator choice in build-phase re-resume, P7 deferred to the phase-end Manual UAT bundle rather than halting mid-phase. P7b shipped with `IP_ADAPTER_SCALE = 0.6` (P4 default) + a value-pinning test; if operator's M1 smoke gate picks a different scale, a 2-line follow-up commit updates the constant + the pinning test in the same PR.


### Step PF1: Apply a changed scale only if the smoke selects one

- **Status:** PENDING
- **Type:** code
- **Issue:** #190
- **Flags:** --reviewers code
- **Problem:** The default 0.6 plus pinning test already shipped. If P7 selects another value, change constant and test together; otherwise record no change.
- **Files:** `scripts/`, `src/toybox/`, `tests/`, `docs/runs/`
- **Depends on:** P7
- **Done when:** Selected value and pin agree, targeted tests pass, or documented skip for 0.6.
- **Effort:** worker 0.25–1 h; operator attention 0.1–0.25 h. Active time only.
- **Gate / kill / rollback:** Do not advance if acceptance fails; retain evidence and current working fallback. No broadened scope or model/privacy change without the held decision.

#### Retained acceptance contract
- **Source Problem:** Read the chosen `IP_ADAPTER_SCALE` value from P7's run-doc (`docs/runs/2026-MM-DD-phase-p-smoke.md`). Edit [`src/toybox/image_gen/pipeline.py`](../../src/toybox/image_gen/pipeline.py) to set the `IP_ADAPTER_SCALE: Final[float]` constant to that value. Add or update a unit test that pins the constant value (so a silent future change goes through review): assert `pipeline.IP_ADAPTER_SCALE == <value>` in [`tests/unit/image_gen/test_pipeline_stub.py`](../../tests/unit/image_gen/test_pipeline_stub.py) or a sibling module-level test. If P7 picks 0.6 (matches P4's initial value), still ship P7b — the test is the load-bearing artifact and confirms a deliberate choice rather than a no-op default.
- **Source Produces:** `pipeline.py` patched, unit test pinning the chosen scale value.
- **Source Done when:** Pinned test green. ruff + mypy strict clean. PR description references the P7 run-doc by path.
- **Status:** DONE (2026-05-19). `IP_ADAPTER_SCALE = 0.6` (P4 default, no run-doc value to apply because P7 deferred). New unit test `test_ip_adapter_scale_value_pinned` pins the literal value so a future change to the constant must update the test in the same PR. Per workspace `code-quality.md` § "One source of truth for data-shape constants".


### Step P8: Accept global sprite regeneration on iPad

- **Status:** PENDING
- **Type:** operator
- **Issue:** #191
- **Flags:** n/a (operator)
- **Problem:** On the iPad kiosk + parent app: with both kids' active toys (Child A: LOL dolls, varied plush; Child B: Periodic Table accessories per memory `project_kids_profiles.md`), ingest 2-3 fresh toys or use existing ones. Click the **new GLOBAL "Regenerate sprites for every toy" button** (from P6) at the top of the parent toys-list page. Verify:
  1. Button works → `total_enqueued` count is reported in the response toast.
  2. Per-slot WS-driven status badges in each toy's grid show queued → running → done.
  3. After completion, each toy's sprites visually represent that toy.
  4. Run a real activity from the kiosk that uses one of the toys' action sprites — confirm the kiosk renders the new 512-source sprite at the expected display size without `pixelated` chunkiness.
  5. Take 2-3 representative iPad screenshots for the run-doc.
  6. Both kids weigh in: does Child A recognize her LOL doll in the cheering sprite? Does Child B recognize the toy in the looking sprite?
  Document at `docs/runs/2026-MM-DD-phase-p-uat.md`. Defects: file as follow-up GitHub issues (don't block Phase P close on cosmetic per-toy quality misses; the recourse is per-slot regenerate or operator scale-tune).
- **Files:** `scripts/`, `src/toybox/`, `tests/`, `docs/runs/`
- **Depends on:** P7, PF1
- **Done when:** Identity + pose pass for ≥ 70% of the slots generated. New global regenerate flow works end-to-end on iPad. No crashes. Run-doc committed.
- **Effort:** worker 0.25–0.75 h; operator attention 0.75–2 h. Active time only.
- **Gate / kill / rollback:** Do not advance if acceptance fails; retain evidence and current working fallback. No broadened scope or model/privacy change without the held decision.

#### Retained acceptance contract
- **Source Problem:** On the iPad kiosk + parent app: with both kids' active toys (Child A: LOL dolls, varied plush; Child B: Periodic Table accessories per memory `project_kids_profiles.md`), ingest 2-3 fresh toys or use existing ones. Click the **new GLOBAL "Regenerate sprites for every toy" button** (from P6) at the top of the parent toys-list page. Verify:
  1. Button works → `total_enqueued` count is reported in the response toast.
  2. Per-slot WS-driven status badges in each toy's grid show queued → running → done.
  3. After completion, each toy's sprites visually represent that toy.
  4. Run a real activity from the kiosk that uses one of the toys' action sprites — confirm the kiosk renders the new 512-source sprite at the expected display size without `pixelated` chunkiness.
  5. Take 2-3 representative iPad screenshots for the run-doc.
  6. Both kids weigh in: does Child A recognize her LOL doll in the cheering sprite? Does Child B recognize the toy in the looking sprite?
  Document at `docs/runs/2026-MM-DD-phase-p-uat.md`. Defects: file as follow-up GitHub issues (don't block Phase P close on cosmetic per-toy quality misses; the recourse is per-slot regenerate or operator scale-tune).
- **Source Produces:** Run-doc at `docs/runs/2026-MM-DD-phase-p-uat.md` with operator judgment + kid-feedback + screenshots. Possibly follow-up issues for cosmetic defects.
- **Source Done when:** Identity + pose pass for ≥ 70% of the slots generated. New global regenerate flow works end-to-end on iPad. No crashes. Run-doc committed.
- **Status:** DEFERRED-TO-UAT as M2 (2026-05-19). Pure-observation operator step; deferred to the phase-end Manual UAT bundle per skill default (no downstream code consumer).


### Step Q7: Generate and skim element reward corpus

- **Status:** PENDING
- **Type:** operator
- **Issue:** #202
- **Flags:** n/a (operator)
- **Problem:** Operator runs Q3 and Q4 generator scripts (live LLM calls): `uv run python scripts/generate_element_song_corpus.py --validate` then `uv run python scripts/generate_element_joke_corpus.py --validate`. Inspect both modified files. Skim all new entries (103 songs + 118 jokes). For any individual stinker (unfunny joke, awkward lyric, science inaccuracy, element-as-character personification), **inline-edit the entry's JSON content**. If a systemic quality issue surfaces (e.g. the generator's prompt produces consistently weak lyrics across an entire family), **do NOT edit the generator script as part of this step**; instead file a follow-up issue and the conditional Q7b step will revise the prompt + regenerate. This step is content-only: operator touches JSON in `data/` and writes the run doc. Estimated time: 30-90 min (LLM calls ~10-20 min + skim 30-60 min).
- **Files:** `scripts/`, `src/toybox/`, `tests/`, `docs/runs/`
- **Depends on:** none; shipped prerequisites in Baseline
- **Done when:** `uv run pytest tests/unit/activities/test_song_corpus.py tests/unit/activities/test_joke_corpus.py` passes; operator confirms skim PASS (or files prompt-issues.md) in run doc at `docs/runs/2026-05-19-phase-q-corpus-review.md`.
- **Effort:** worker 0.5–1.5 h; operator attention 1–2 h. Active time only.
- **Gate / kill / rollback:** Do not advance if acceptance fails; retain evidence and current working fallback. No broadened scope or model/privacy change without the held decision.

#### Retained acceptance contract
- **Source Problem:** Operator runs Q3 and Q4 generator scripts (live LLM calls): `uv run python scripts/generate_element_song_corpus.py --validate` then `uv run python scripts/generate_element_joke_corpus.py --validate`. Inspect both modified files. Skim all new entries (103 songs + 118 jokes). For any individual stinker (unfunny joke, awkward lyric, science inaccuracy, element-as-character personification), **inline-edit the entry's JSON content**. If a systemic quality issue surfaces (e.g. the generator's prompt produces consistently weak lyrics across an entire family), **do NOT edit the generator script as part of this step**; instead file a follow-up issue and the conditional Q7b step will revise the prompt + regenerate. This step is content-only: operator touches JSON in `data/` and writes the run doc. Estimated time: 30-90 min (LLM calls ~10-20 min + skim 30-60 min).
- **Source Produces:** content updates to `data/songs/manifest.json` (+103 entries) and `data/jokes/jokes.json` (+118 entries) — content data only, NOT code artifacts; commit with message `feat(phase-q): element-song + element-joke corpora authored + reviewed`. If systemic prompt-quality issues found, additionally write `docs/findings/phase-q-prompt-issues.md` summarizing the pattern — that file's existence is Q7b's predicate.
- **Source Done when:** `uv run pytest tests/unit/activities/test_song_corpus.py tests/unit/activities/test_joke_corpus.py` passes; operator confirms skim PASS (or files prompt-issues.md) in run doc at `docs/runs/2026-05-19-phase-q-corpus-review.md`.

<!-- autofix-applied: 2026-05-19 -->


### Step Q7.1: Repair systemic corpus prompt defects if found

- **Status:** PENDING
- **Type:** conditional
- **Issue:** #203
- **Flags:** --reviewers deep
- **Problem:** Only runs if Q7 surfaced systemic prompt-quality issues (file `docs/findings/phase-q-prompt-issues.md` exists and is non-empty). Read the operator's findings, revise `scripts/generate_element_song_corpus.py` and/or `scripts/generate_element_joke_corpus.py` prompt strings to address the systemic issue, then rerun the affected generator(s) with `--force` so the corpus is re-authored. After regenerate, surfaces back to Q7 (operator re-skim) — loop until skim PASS. The looping happens by the operator restarting the build-phase at Q7 after this step lands.
- **Files:** `scripts/`, `src/toybox/`, `tests/`, `docs/runs/`
- **Depends on:** Q7
- **Done when:** Revised prompt passes tests; regenerated corpus loads. Return to Q7 for operator re-skim and findings disposition; at most two Q7b iterations before operator decision.
- **Effort:** worker 2–6 h; operator attention 0.25–1 h. Active time only.
- **Gate / kill / rollback:** Do not advance if acceptance fails; retain evidence and current working fallback. No broadened scope or model/privacy change without the held decision.

- **Condition:** test -s docs/findings/phase-q-prompt-issues.md

#### Retained acceptance contract
- **Source Condition:** test -s docs/findings/phase-q-prompt-issues.md
- **Source Problem:** Only runs if Q7 surfaced systemic prompt-quality issues (file `docs/findings/phase-q-prompt-issues.md` exists and is non-empty). Read the operator's findings, revise `scripts/generate_element_song_corpus.py` and/or `scripts/generate_element_joke_corpus.py` prompt strings to address the systemic issue, then rerun the affected generator(s) with `--force` so the corpus is re-authored. After regenerate, surfaces back to Q7 (operator re-skim) — loop until skim PASS. The looping happens by the operator restarting the build-phase at Q7 after this step lands.
- **Source Produces:** modified `scripts/generate_element_song_corpus.py` and/or `scripts/generate_element_joke_corpus.py` (prompt-string changes only); regenerated corpus entries in `data/songs/manifest.json` / `data/jokes/jokes.json`
- **Source Done when:** the prompt-issues.md findings are addressed in the revised prompt; regenerated entries load cleanly through `load_songs()` / `load_jokes()`; operator deletes `docs/findings/phase-q-prompt-issues.md` (so the predicate flips false for any future re-run). Re-skim is operator-discretionary — Q7.5 coverage gate is the automated final check.

<!-- autofix-applied: 2026-05-19 -->


### Step Q7.5: Add element reward coverage gate

- **Status:** PENDING
- **Type:** code
- **Issue:** #204
- **Flags:** --reviewers code
- **Problem:** Add `tests/unit/activities/test_element_reward_coverage.py` — lint-style test that walks every element in `data/elements/elements.json` and asserts each has at least one corpus path for a song reward AND at least one path for a joke. Specifically: for each element, EITHER `load_songs()` contains an entry with `element_id == <element.id>` OR `load_songs()` contains an entry with `family is <element.family>`; same shape for jokes. Catches generator-script regressions where the LLM silently skipped an element or wrote a malformed entry that fails to load. Runs at every CI invocation; no LLM cost. Positioned AFTER Q7 (operator corpus generation) so the test runs against a populated corpus — running it earlier would fail trivially on the empty pre-Q7 state.
- **Files:** `scripts/`, `src/toybox/`, `tests/`, `docs/runs/`
- **Depends on:** Q7, Q7.1
- **Done when:** `uv run pytest tests/unit/activities/test_element_reward_coverage.py -v` returns 2 tests passing (one for songs, one for jokes); on a deliberately-broken corpus that's missing element X, the test FAILS with a clear "element X has no song path" message.
- **Effort:** worker 1–3 h; operator attention 0.1–0.5 h. Active time only.
- **Gate / kill / rollback:** Do not advance if acceptance fails; retain evidence and current working fallback. No broadened scope or model/privacy change without the held decision.

#### Retained acceptance contract
- **Source Problem:** Add `tests/unit/activities/test_element_reward_coverage.py` — lint-style test that walks every element in `data/elements/elements.json` and asserts each has at least one corpus path for a song reward AND at least one path for a joke. Specifically: for each element, EITHER `load_songs()` contains an entry with `element_id == <element.id>` OR `load_songs()` contains an entry with `family is <element.family>`; same shape for jokes. Catches generator-script regressions where the LLM silently skipped an element or wrote a malformed entry that fails to load. Runs at every CI invocation; no LLM cost. Positioned AFTER Q7 (operator corpus generation) so the test runs against a populated corpus — running it earlier would fail trivially on the empty pre-Q7 state.
- **Source Produces:** new `tests/unit/activities/test_element_reward_coverage.py`
- **Source Done when:** `uv run pytest tests/unit/activities/test_element_reward_coverage.py -v` returns 2 tests passing (one for songs, one for jokes); on a deliberately-broken corpus that's missing element X, the test FAILS with a clear "element X has no song path" message.
- **Source Depends on:** Q7, Q7b (if Q7b ran, its regenerated corpus is what Q7.5 validates; if Q7b skipped, Q7.5 validates Q7's original corpus)


### Step Q8: Render the 103 new element song files

- **Status:** PENDING
- **Type:** operator
- **Issue:** #205
- **Flags:** n/a (operator)
- **Problem:** Operator activates the K11 Coqui venv (existing from K11/M7b: `.coqui-venv\Scripts\activate`) and runs `python scripts/generate_song_corpus.py` to render audio for all new `element-song-*` entries. The K11 script already skips existing MP3s, so only the 103 new entries render. Estimated time: 30-90 min on CPU. Commits resulting MP3s into `data/songs/audio/` — but per project convention audio files are **not** checked into git (M7a precedent); operator confirms files are present locally + writes a run-doc entry saying "rendered, present locally, not committed per audio-convention".
- **Files:** `scripts/`, `src/toybox/`, `tests/`, `docs/runs/`
- **Depends on:** Q7
- **Done when:** `Get-ChildItem data\songs\audio\element-song-*.mp3 | Measure-Object | Select-Object Count` returns 103 (matches the 103 new song entries from Q7); listen to approximately two MP3s for the residual audio-quality check identified by the June 23 triage.
- **Effort:** worker 0.25–0.75 h; operator attention 0.25–1 h. Active time only.
- **Gate / kill / rollback:** Do not advance if acceptance fails; retain evidence and current working fallback. No broadened scope or model/privacy change without the held decision.

#### Retained acceptance contract
- **Source Problem:** Operator activates the K11 Coqui venv (existing from K11/M7b: `.coqui-venv\Scripts\activate`) and runs `python scripts/generate_song_corpus.py` to render audio for all new `element-song-*` entries. The K11 script already skips existing MP3s, so only the 103 new entries render. Estimated time: 30-90 min on CPU. Commits resulting MP3s into `data/songs/audio/` — but per project convention audio files are **not** checked into git (M7a precedent); operator confirms files are present locally + writes a run-doc entry saying "rendered, present locally, not committed per audio-convention".
- **Source Produces:** 103 new `data/songs/audio/element-song-*.mp3` files (local-only); run-doc note at `docs/runs/2026-05-19-phase-q-audio-render.md` confirming presence + file count
- **Source Done when:** `Get-ChildItem data\songs\audio\element-song-*.mp3 | Measure-Object | Select-Object Count` returns 103 (matches the 103 new song entries from Q7); listen to approximately two MP3s for the residual audio-quality check identified by the June 23 triage.

<!-- Step Q9 (operator iPad UAT) cut 2026-05-21 — de-facto validated via earlier sessions and rolled into the bundled N+O+P+Q iPad UAT. Issue #206 closed. -->


### Step Z7: Listen to audition and sign off voice casting

- **Status:** PENDING
- **Type:** operator
- **Issue:** #10
- **Flags:** n/a (operator)
- **Problem:** Models and 32 audition WAVs are already present per 2026-08-23 desk run. Listen, choose casting, record sign-off; do not claim the listening was done by the rendering run.
- **Files:** `scripts/`, `src/toybox/`, `tests/`, `docs/runs/`
- **Depends on:** none; shipped prerequisites in Baseline
- **Done when:** operator states casting is final; `data/models/tts/` populated
- **Effort:** worker 0.1–0.25 h; operator attention 0.5–1.5 h. Active time only.
- **Gate / kill / rollback:** Do not advance if acceptance fails; retain evidence and current working fallback. No broadened scope or model/privacy change without the held decision.

#### Retained acceptance contract
- **Source Problem:** Operator installs the extra (`uv sync --extra tts`), runs `python -m toybox.tts --download`, then `scripts/batch_tts_audition.py`; listens to samples; either accepts the default casting or edits `voice_profile.neural_voice` in the library JSONs and re-runs `python -m toybox.db.migrate`. Record the final casting in this plan doc.
- **Source Produces:** confirmed per-persona voice casting; real model files on the host. (If the operator remaps, the artifact is a mechanical <50-LOC value edit to `voice_profile.neural_voice` in the library JSONs — within the §22 inline-code-inside-operator-brief exception; the casting *defaults* are authored in Z3, a code step.)
- **Source Done when:** operator states casting is final; `data/models/tts/` populated
- **Source Depends on:** Z7-prep


### Step Z8: Audibly verify the real-engine smoke clip

- **Status:** PENDING
- **Type:** operator
- **Issue:** #11
- **Flags:** n/a (operator)
- **Problem:** The real propose-to-WAV-serve roundtrip passed 2026-08-23. Remaining requirement is the audible voice identity spot-check; rerun mechanical smoke only if artifacts/runtime changed.
- **Files:** `scripts/`, `src/toybox/`, `tests/`, `docs/runs/`
- **Depends on:** Z7
- **Done when:** approve → real clip served round-trip confirmed on the host
- **Effort:** worker 0.1–0.25 h; operator attention 0.1–0.5 h. Active time only.
- **Gate / kill / rollback:** Do not advance if acceptance fails; retain evidence and current working fallback. No broadened scope or model/privacy change without the held decision.

#### Retained acceptance contract
- **Source Problem:** 60-second end-to-end run with REAL components, no stubs (data-pipeline smoke rule): start the backend with the tts extra installed, propose + approve one real activity, verify the worker renders real Kokoro WAVs into `data/tts/`, `curl` the `spoken_audio_url` returns 200 audio/wav, and one clip is audibly the cast persona voice. Deliverable is "one real cycle completes without crashing", not content quality.
- **Source Produces:** smoke evidence (command transcript + one clip spot-check)
- **Source Done when:** approve → real clip served round-trip confirmed on the host
- **Source Depends on:** Z4, Z7


### Step Z9: Accept persona voices on the iPad

- **Status:** PENDING
- **Type:** operator
- **Issue:** #12
- **Flags:** n/a (operator)
- **Problem:** On the kiosk iPad: (1) two different personas sound audibly different on Read Me; (2) spoken audio matches on-screen text verbatim on a long step (the Phase-R cutoff class is gone); (3) joke auto-play uses the persona clip voice; (4) with `neural_voice_enabled` OFF, device voice returns with sentence-boundary truncation; (5) adventure beats speak (clip when ready, fallback otherwise); (6) shared-element gesture unlock works from the PIN gate (no dead first tap); (7) choice-label read-aloud plays clips. File defects as issues; non-blocking cosmetics may fold into the next bundle.
- **Files:** `scripts/`, `src/toybox/`, `tests/`, `docs/runs/`
- **Depends on:** Z8
- **Done when:** all 7 checks PASS or defects filed + dispositioned
- **Effort:** worker 0.25–0.75 h; operator attention 0.75–1.5 h. Active time only.
- **Gate / kill / rollback:** Do not advance if acceptance fails; retain evidence and current working fallback. No broadened scope or model/privacy change without the held decision.

#### Retained acceptance contract
- **Source Problem:** On the kiosk iPad: (1) two different personas sound audibly different on Read Me; (2) spoken audio matches on-screen text verbatim on a long step (the Phase-R cutoff class is gone); (3) joke auto-play uses the persona clip voice; (4) with `neural_voice_enabled` OFF, device voice returns with sentence-boundary truncation; (5) adventure beats speak (clip when ready, fallback otherwise); (6) shared-element gesture unlock works from the PIN gate (no dead first tap); (7) choice-label read-aloud plays clips. File defects as issues; non-blocking cosmetics may fold into the next bundle.
- **Source Produces:** UAT run doc under `docs/runs/`
- **Source Done when:** all 7 checks PASS or defects filed + dispositioned
- **Source Depends on:** Z5, Z6, Z8


### Step F244: Resolve kiosk parent-token follow-up

- **Status:** PENDING
- **Type:** code
- **Issue:** #244
- **Flags:** --reviewers deep
- **Problem:** Preserve the SWR security follow-up: kiosk currently holds a parent token; enforce credential scope independently of UI affordances after verifying the current implementation.
- **Files:** `frontend/src/child/`, `src/toybox/api/`, `tests/`
- **Depends on:** none; shipped prerequisites in Baseline
- **Done when:** A server-side auth boundary rejects parent-only actions from kiosk credentials; regression checks cover normal kiosk operation and denied parent operations.
- **Effort:** worker 4–12 h; operator attention 0.5–2 h. Active time only.
- **Gate / kill / rollback:** Do not advance if acceptance fails; retain evidence and current working fallback. No broadened scope or model/privacy change without the held decision.




### Step F244.1: Observe the kiosk credential boundary

- **Status:** PENDING
- **Type:** operator
- **Issue:** #244
- **Flags:** n/a (operator)
- **Problem:** Exercise normal kiosk play and attempted parent-only actions under real kiosk credentials.
- **Files:** `docs/runs/`
- **Depends on:** F244
- **Done when:** Normal play works and parent-only actions are denied by server evidence.
- **Effort:** worker 0.25–0.5 h; operator attention 0.5–1 h. Active time only.
- **Gate / kill / rollback:** Do not advance if acceptance fails; retain evidence and current working fallback. No broadened scope or model/privacy change without the held decision.




### Step F245: Decide OFFLINE semantics for animator and judge

- **Status:** HELD
- **Type:** operator
- **Issue:** #245
- **Flags:** n/a (operator)
- **Problem:** SWR explicitly reserved the decision whether OFFLINE suppresses background animator/judge Claude calls. Existing capability invariant conflicts with these intentional bypasses.
- **Files:** `docs/plan-reconciliation/`
- **Depends on:** none; shipped prerequisites in Baseline
- **Done when:** Operator decision recorded before implementing any change to OFFLINE semantics.
- **Effort:** worker 0.25–0.75 h; operator attention 0.25–0.75 h. Active time only.
- **Gate / kill / rollback:** Do not advance if acceptance fails; retain evidence and current working fallback. No broadened scope or model/privacy change without the held decision.

- **Hold reason:** Existing OFFLINE semantics decision remains open (#245).




### Step ST0: Preserve storytime scoping handoff

- **Status:** HELD
- **Type:** operator
- **Issue:** No project issue assigned
- **Flags:** n/a (operator)
- **Problem:** Storytime was scoped, not committed as a Toybox build phase: prompt plus child profile to paged SD1.5 book, parent voice cloning and read-along alignment. Preserve voice audition spike input and defer implementation to its own project plan.
- **Files:** `docs/operator/voice-recording-session.md`, `docs/investigations/`
- **Depends on:** none; shipped prerequisites in Baseline
- **Done when:** Confirm destination and acceptance of existing spike evidence before any new implementation; no duplicate scheduling in this project.
- **Effort:** worker 0.5–1.5 h; operator attention 0.5–1 h. Active time only.
- **Gate / kill / rollback:** Do not advance if acceptance fails; retain evidence and current working fallback. No broadened scope or model/privacy change without the held decision.

- **Hold reason:** Separate storytime planning boundary; no build commitment in these sources.




### Step Y9: Observe per-child scene differences on physical iPad

- **Status:** PENDING
- **Type:** operator
- **Issue:** #274 (historically closed; residual evidence gap, do not reopen automatically)
- **Flags:** n/a (operator)
- **Problem:** The original Y plan says complete, but the 2026-06-23 desktop report explicitly did not exercise Child A stage versus Child B lab interests. Confirm interest-driven scene differentiation on the actual iPad, plus age/style acceptability and readable sprites/card over the backdrop. The 10/10 scene render and desktop 200/visible backdrop evidence already passed.
- **Files:** `docs/runs/`, `data/images/scenes/` (existing local assets)
- **Depends on:** shipped Y4 resolver and rendered scene library
- **Done when:** record physical per-child scene outcomes and parent style/safety judgment; log any optional painterly-style regeneration as separate polish, not a new gate invented by this cleanup.
- **Effort:** worker 0.1–0.5 h; operator attention 0.25–0.75 h.
- **Gate / kill / rollback:** retain current library; stop acceptance on broken render or unreadable card and record evidence. No render batches are run during cleanup.

## Compute target
Existing Windows home host, 8GB RTX 4070 Laptop shared with image generation. TTS stays CPU. Local LLM thresholds/models require E0 reconciliation; no 11GB acceptance threshold is silently accepted on an 8GB host. Training/inference elapsed time is separate from worker and attention estimates.

## Time budget
See [build-estimates.md](build-estimates.md) and [build-estimates.json](build-estimates.json). Estimates are prospective model judgments with explicit holds, not measured history, deadlines or permission to run. Shared setup in T1 is counted once; source UAT aliases are not estimated twice.

## What's NOT in this plan
Completed code is not reimplemented. V2 SVD idle batch and Phase U AnimateDiff are superseded by shipped CSS/static behavior. E5/29 gameplay shape is subsumed by Phase G; regenerate-from-here, reaction window and streaming `activity.step_pending` remain optional latency accommodations inside Step 28 only if measured need justifies them. No restored 50-row or one-month SFT gate; empty-corpus guard remains. No new cloud default, multimodal local model, runtime adapter switching, parent voice CRUD, word-by-word neural clips or song-corpus rerender. Storytime implementation belongs to its own project; local-SD investigation topics remain reference ideas, not newly approved builds.

## Tracking
Keep original phase/step/issue identities. T1 #223 covers O3 #180, R5 #216, S3 #220, T4 #226, V3 #237, W7 #253 and X8 #262; aliases were already folded in prior source history. P #189/#191, Q #202–205, and Z #10–12 stay separate. Any future repo-sync must edit existing issues without creating duplicate acceptance gates. This cleanup does not mutate remote issues. [Migration](../plan-reconciliation/migration.json) records every original path and exact SHA256. Archived bytes deliberately retain original relative links; use the migration map to resolve them.

## Plan history
- 2026-10-14: merged master plus E and ten acceptance plans using the master as lifecycle spine. Consolidated existing T1 acceptance overlaps, retained P/Q/Z independent gates and split mixed code/operator E units. Preserved source copies without changing bytes. Reconciled V2 with actual removed renderer. Retained E hardware and F245 policy holds; did not invent operator acceptance.

## Appendix
### Decision Inventory
| ID | P/D | choice | status |
|---|---|---|---|
| REC-P1 | P | One project master in docs/plans; archive originals and consolidate docs | accepted 2026-10-14 |
| REC-P2 | P | Preserve shared Toolkit program status/dependency authority | accepted 2026-10-14 |
| REC-P3 | P | Routine deduplication and sequencing may be resolved by agent | accepted 2026-10-14 |
| REC-D1 | D | Use existing master lifecycle as spine; one T1 bundle with every distinct checklist | adopted; tweak bundle timing, preserve coverage |
| REC-D2 | D | Hold E runtime conflict and F245 policy instead of selecting new architecture | adopted; tweak via explicit decision |
| REC-D3 | D | Estimate remaining active effort only, not elapsed hardware waits | adopted; tweak ranges after actual measurements |

Historic design-decision IDs D1–D8 and phase-local inventories remain unchanged in named immutable sources; REC IDs are append-only and do not renumber them.

