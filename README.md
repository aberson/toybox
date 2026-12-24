# toybox

![Python](https://img.shields.io/badge/python-3.12-blue) ![Local-first](https://img.shields.io/badge/local--first-family%20private-purple) ![License](https://img.shields.io/badge/license-MIT-blue)

A home play assistant for parents of young children: it listens in the room, suggests short structured activities to the parent, and runs the ones the parent approves on a child's iPad, all on one home computer.

<a href="docs/images/kiosk-persona.png"><img src="docs/images/kiosk-persona.png" alt="Child kiosk at iPad landscape: Inspector Pip persona avatar over a scene backdrop with a large readable step card" width="70%"></a>

*The child's screen on an iPad: a persona character, a scene backdrop and one large step card.*

**What it does in practice:** in a hands-on session on a real iPad over home Wi-Fi (2026-05-18), 11 of 12 test activities ran end to end with the children; one was blocked by a layout bug ([session notes](docs/runs/2026-05-18-phase-m-uat.md)). Nothing reaches the child's screen until the parent taps **Approve**, and once the models are downloaded it runs with no internet at all.

## Install and run

Needs Python 3.12 with [uv](https://docs.astral.sh/uv/) and Node.js.

```powershell
uv sync
cd frontend; npm install; cd ..
uv run python -m toybox.db.migrate
uv run python -m toybox.main --host 127.0.0.1 --port 8000
```

In a second terminal:

```powershell
cd frontend; npm run dev
```

Open http://localhost:4000/parent. Claude suggestions are optional; without a Claude login it uses its offline activity catalogue. To use it on an iPad, see the [iPad setup guide](docs/operator/ipad-setup.md).

## Status

**Works today:**

- The full loop on one home computer: the mic listens, phrases like "let's play unicorns" turn into suggestions on the parent's screen, and approved activities run on the child's screen with songs, jokes or element mini-games as rewards.
- The child's screen as an iPad web app over home Wi-Fi, locked to one app with Guided Access.
- 1,361 activity templates, four personas, scene backdrops, toy-action pictures, and offline mode.

**Not finished:**

- Spoken persona voices are built and checked on the computer, but not yet tried on the iPad.
- The play-depth settings (adventure mode, boss fights, answer grading) and importing rooms from a home listing are built but not yet tried on the iPad.
- Training a local model to replace Claude has not started: there is no labelled training data yet.
- Automated checks on GitHub currently fail: the Python lint step trips on experimental scripts in `scripts/`, and one frontend test fails. The badges for them were taken off until they pass.

How the project got here, with dated test counts: [project history](docs/project-history.md).

## How it works

The mic listens passively. A trigger NLP and Claude (when available) propose activity scripts on the parent's tab. Only what the parent taps **Approve** appears on the child's iPad — installed as a PWA, locked to one app via Guided Access, no app store, no cloud account. The activity loop is built on 1,361 branching templates across `request_play`, `request_story`, `request_activity`, and `boredom` slot-fills, with songs, jokes, and 118-element periodic-table microgames as per-activity rewards.

**Two complementary surfaces:**

- **Parent app** (`/parent`): two-level tab shell. Mic-hot indicator, listening transcripts with retention sweep, suggestion queue, persona/toy/room/child management, banned themes, image-gen mode, household settings.
- **Child kiosk** (`/child`): full-bleed PWA. Persona avatar reacts; step cards advance; toy-action sprites overlay on the active toy; branching choice buttons; song/joke reward step.

Both share types, ws envelopes, and the same FastAPI backend — one async process, one SQLite file, one mic.

<table>
<tr>
<td width="25%" valign="top" align="center">
<a href="docs/images/personas-grid.png"><img src="docs/images/personas-grid.png" alt="Four illustrated AI persona avatars — Inspector Pip the detective, Marvelous the Wizard, Princess Lyra, and Professor Iridia" width="100%"></a>
<br/><sub><b>Personas</b><br/>Four AI characters the child picks — each with an illustrated avatar, color, and voice</sub>
</td>
<td width="25%" valign="top" align="center">
<a href="data/images/elements/h-1.png"><img src="data/images/elements/h-1.png" alt="Hydrogen element sprite — Pillow text overlay composited over an SD 1.5 + LCM-LoRA diffusion" width="100%"></a>
<br/><sub><b>Element microgames</b><br/>118-element periodic-table corpus, sprite per element</sub>
</td>
<td width="25%" valign="top" align="center">
<a href="data/sprites/templates/cheering.png"><img src="data/sprites/templates/cheering.png" alt="Cheering toy-action sprite — overlaid on the active toy during the activity loop" width="100%"></a>
<br/><sub><b>Toy action sprites</b><br/>10 action poses overlay on the active toy mid-activity</sub>
</td>
<td width="25%" valign="top" align="center">
<a href="docs/images/kiosk-persona.png"><img src="docs/images/kiosk-persona.png" alt="Child kiosk at iPad landscape — Inspector Pip persona avatar over a scene backdrop with a large readable step card" width="100%"></a>
<br/><sub><b>iPad kiosk</b><br/>Full-bleed PWA over LAN, locked to one app via Guided Access</sub>
</td>
</tr>
</table>

## What makes this different

Most "home AI" devices stream audio off-box, route through a vendor account, or stand in for the parent. This one doesn't:

- **Local-first by default.** Mic capture, silero-VAD, faster-whisper, trigger NLP, persona library, activity generator — all run on one home machine. Internet is only used for Claude calls over the user's subscription OAuth (no API key) and first-run model downloads.
- **Parent approves every activity before the kiosk shows it.** The mic listens passively; the activity generator surfaces suggestions on the parent's tab; nothing appears on the child surface until the parent taps **Approve**. PIN-gated LAN binding refuses non-loopback host until a parent PIN is set.
- **No app store, no cloud account, no installer.** Child kiosk is a PWA installed via Safari → Add to Home Screen → Guided Access. The home machine binds `0.0.0.0` with `TOYBOX_LAN_IP` set and the iPad connects directly over Wi-Fi.
- **Capability-gated.** Every Claude call goes through a capability gate so a network outage degrades to a fully-offline curated activity generator with no behavior change for the child.

The architecture is family-agnostic. It was built for and tested with a real family, which is why both the chemical-elements and the social-emotional templates are in the catalog.

**Deep dives:** [Architecture](docs/plan/architecture.md) · [Data model](docs/plan/data-model.md) · [API](docs/plan/api.md) · [Activity loop](docs/plan/activity-loop.md) · [Runtime](docs/plan/runtime.md) · [Risks](docs/plan/risks.md)

---

## The activity loop

```
        ┌──────────────────────────────────────────────────────────┐
        │                   the activity loop                      │
        │                                                          │
        │   ┌─────────┐    ┌─────────┐    ┌─────────┐    ┌───────┐ │
        │   │         │    │         │    │         │    │       │ │
        │   │  HEAR   │───►│ TRIGGER │───►│ PROPOSE │───►│PARENT │ │
        │   │         │    │         │    │         │    │APPROVE│ │
        │   └─────────┘    └─────────┘    └─────────┘    └───┬───┘ │
        │    silero VAD     NLP registry   1,361-template    │     │
        │    + faster-      + Claude       branching         │     │
        │      whisper      escalation     catalog +         │     │
        │      small        (offline OK)   persona slot      │     │
        │                                                    ▼     │
        │   ┌─────────┐    ┌─────────┐    ┌─────────┐    ┌───────┐ │
        │   │  HOME   │◄───│ REWARD  │◄───│   RUN   │◄───│ KIOSK │ │
        │   │  ROOM   │    │         │    │         │    │  PWA  │ │
        │   └─────────┘    └─────────┘    └─────────┘    └───────┘ │
        │    kids play      song/joke      step cards     persona  │
        │    + chatter      reward step    + sprite       avatar   │
        │    feeds back     advances on    overlay        + iPad   │
        │    into HEAR      kiosk          on active      Guided   │
        │                                  toy            Access   │
        │                                                          │
        └──────────────────────────────────────────────────────────┘
```

The mic loop and the activity loop are deliberately the same loop. Chatter while an activity is running feeds back into the trigger NLP — saying "let's play unicorns" mid-activity surfaces a fresh suggestion on the parent's tab without interrupting what's already on the kiosk. The parent decides whether to queue, advance, or replace.

**Read the full pipeline:** [activity-loop.md](docs/plan/activity-loop.md) · [runtime.md](docs/plan/runtime.md)

---

## How activities are built

```
   plain-text intent ("let's play unicorns")
              │
              ▼
   ┌─────────────────────┐
   │  trigger NLP        │   curated regex registry, deterministic, offline
   │  + Claude escalate  │   Claude only on ambiguous phrases (rate-limited)
   └──────────┬──────────┘
              │  intent + slot hints
              ▼
   ┌─────────────────────┐
   │ branching template  │   1,361 templates × 4 intents
   │ catalog             │   (request_play / request_story / request_activity / boredom)
   └──────────┬──────────┘
              │  template + slot-fill
              ▼
   ┌─────────────────────┐
   │ content resolver    │   real toys, real rooms, real child profile
   │ + persona binding   │   per-toy allowed_roles, per-child banned_themes
   └──────────┬──────────┘
              │  resolved activity (steps + sprites + reward)
              ▼
   ┌─────────────────────┐
   │ parent suggestion   │   optimistic concurrency on activities
   │ queue + approval    │   If-Match-Version on every mutation
   └─────────────────────┘
```

Every activity has a slot for a persona (Wizard / Princess / Detective / Periodic-Table Professor, plus parent-grown ones), a theme (from a 12-theme corpus), and a reward type (song / joke / element microgame). The branching templates encode two binary forks per script and tag each fork with the persona role taxonomy + theme allowlist so the resolver can pick a script that respects per-toy and per-child constraints.

**Read the catalog mechanics:** [data-model.md](docs/plan/data-model.md) · [rewards design](docs/completed/phase-l-plan.md) (rewards as per-activity reward types)

---

## What the child sees

```
                 ┌────────────────────────────────────┐
                 │  child kiosk (PWA, full-bleed)     │
                 │                                    │
                 │   ╔═══════════════════╗            │
                 │   ║                   ║            │
                 │   ║  persona avatar   ║   step 2 of 5
                 │   ║   (Wizard mode)   ║            │
                 │   ║                   ║            │
                 │   ╚═══════════════════╝            │
                 │                                    │
                 │   ┌──────────────────────────┐     │
                 │   │  "Wave at your toy!"     │     │
                 │   │   [waving sprite overlay │     │
                 │   │    on the toy in frame]  │     │
                 │   └──────────────────────────┘     │
                 │                                    │
                 │   ┌─────────────┐ ┌─────────────┐  │
                 │   │ I did it!   │ │ I'm stuck   │  │
                 │   └─────────────┘ └─────────────┘  │
                 │                                    │
                 └────────────────────────────────────┘
                          │
                          ▼
                 ┌────────────────────┐
                 │  reward step       │
                 │  (song or joke)    │
                 │   ♪ TTS-rendered   │
                 │     element song   │
                 └────────────────────┘
```

Persona avatar reacts to advance / branch / reward events via ws. Step cards advance forward only. The reward step renders before the activity transitions to `completed`: the activity stays `running` while the reward is on screen, and dismissing the reward completes it.

**Read the kiosk wiring:** [api.md](docs/plan/api.md) (ws envelopes + topics)

---

## Why not just have a smart speaker do it?

Smart speakers route audio off-device, tie the household to a vendor account, and replace the parent with a voice assistant. None of those are acceptable failure modes for a play device that lives in a family room with young children.

So toybox listens locally (silero-VAD + faster-whisper, no audio leaves the box), keeps Claude in an advisory role (rate-limited, capability-gated, opt-out by killing network), and gates every kiosk-visible action on a parent approval. The result is an assistant that helps a parent come up with structured play, not one that plays alongside the kid in the parent's absence.

---


<details>

<summary><b>Stack</b></summary>

| Layer | Tool | Why |
|---|---|---|
| Backend | Python 3.12 + FastAPI | async-native, ws built-in |
| ASR | faster-whisper (`small`) | local STT; GPU when available, CPU fallback |
| VAD | silero-vad (ONNX) | gates STT on detected speech only |
| AI | Claude (subscription OAuth) | capability-gated; offline mode supported |
| Curated NLP | Python regex + intent registry | fast, deterministic, offline-capable |
| Image-gen | SD 1.5 + LCM-LoRA + Pillow overlay | per-toy action sprites + element sprites, locally |
| TTS | Coqui XTTS-v2 (CPU/GPU) | song + joke reward rendering, locally |
| DB | SQLite (WAL mode) | local, file-based, single-writer |
| Mic capture | sounddevice | callback-based, bridged to asyncio |
| Frontend | React + TypeScript + Vite | one project, two routes (`/parent`, `/child`) |
| Real-time | WebSockets (FastAPI) | parent ↔ backend ↔ child |
| Type sync | pydantic-to-typescript | TS types codegen from Pydantic models |
| Tests | pytest + vitest + Playwright | unit + integration + UI smoke |
| Lint/format | ruff (line-length=100) | dev/ standard |
| Type check | mypy strict | dev/ standard |
| Package mgmt | uv (Python) + npm (frontend) | dev/ standard |

**Process model:** single uvicorn worker. SQLite + multi-worker leads to silent corruption under contention; mic capture, AI calls, image-gen worker, TTS render, and ws all live in one async process.

</details>

<details>

<summary><b>Prerequisites</b></summary>

| Component | Minimum |
|---|---|
| OS | Windows 11 (primary), macOS 13+, Linux (Ubuntu 22.04+) |
| RAM | 8 GB |
| Disk | 5 GB free (incl. ~500 MB whisper-small download + ~2 GB SD 1.5 + LoRAs) |
| CPU | 4 cores ≥3.0 GHz |
| GPU | not required; `auto`-detected. CUDA path needs CUDA Toolkit 11.8/12.x **and** cuDNN 8.x |
| Mic | any 16 kHz mono-capable USB or built-in mic |
| iPad | any iPad on the same Wi-Fi as the home machine (kiosk runs as PWA) |
| Network | required first-run only (model downloads + Claude OAuth) |

</details>

<details>

<summary><b>Setup</b></summary>

```powershell
# Python deps
uv sync

# Frontend deps
cd frontend; npm install
npx playwright install
cd ..

# Initialize DB (applies migrations, copies trigger registry, copies persona avatars)
uv run python -m toybox.db.migrate

# Pre-download whisper + VAD models (optional; lazy on first use otherwise)
uv run python -m toybox.audio.stt --download

# Optional: Claude suggestions read an OAuth token from ~/.toybox/secrets.json
# (Windows: %USERPROFILE%\.toybox\secrets.json); without it the app runs offline

# Verify
uv run python -m toybox.main --check
```

</details>

<details>

<summary><b>Run dev</b></summary>

```powershell
# Terminal 1 — backend (loopback only by default; LAN binding requires parent PIN)
uv run python -m toybox.main --host 127.0.0.1 --port 8000

# Terminal 2 — frontend
cd frontend; npm run dev

# Open http://localhost:4000/parent
```

Vite pins `server.port: 4000, strictPort: true` and proxies `/api` + `/ws` to the backend at `:8000`. The dev port is `:4000`, not the typical `:3000`.

</details>

<details>

<summary><b>Run on iPad (kiosk)</b></summary>

The child kiosk runs on a real iPad over the home Wi-Fi LAN — no proxy, no cloud, no app-store install. Full procedure with troubleshooting is in [docs/operator/ipad-setup.md](docs/operator/ipad-setup.md). Quick path:

**Prereqs (on the home machine):**

- Parent PIN is set (LAN binding is gated on this — confirm via `GET /api/auth/parent/status`).
- Find the home machine's LAN IP (`ipconfig`, IPv4 under the Wi-Fi adapter — not Ethernet, not Hyper-V/Docker/WSL virtual switches).
- **Set `TOYBOX_LAN_IP` and bind backend to `0.0.0.0` in the same shell** — without this env var the backend's WS Origin allow-list is loopback-only and the iPad's WS handshake will be rejected with HTTP 403:

  ```powershell
  $env:TOYBOX_LAN_IP = "192.168.x.x"   # your LAN IP from ipconfig
  uv run python -m toybox.main --host 0.0.0.0 --port 8000
  ```

- Frontend dev server bound to `0.0.0.0`:

  ```powershell
  cd frontend; npm run dev -- --host 0.0.0.0
  ```

- iPad is on the **same Wi-Fi SSID** as the home machine. Guest networks, AP-isolated SSIDs, and corporate networks that block client-to-client traffic do **not** work.

**On the iPad:**

1. Open Safari → navigate to `http://<lan-ip>:4000/child`.
2. Enter the parent PIN once. This confirms LAN reachability and primes iOS audio unlock.
3. Share button → **Add to Home Screen** → name it `toybox` → Add.
4. (Recommended) Lock the kiosk to a single app: Settings → Accessibility → Guided Access → toggle On + set a passcode. Open the home-screen icon, then triple-click the side button to start Guided Access. Triple-click + passcode to exit.

**Dev iteration tip:** desktop Safari → Develop → Enter Responsive Design Mode → pick an iPad preset. Catches viewport / orientation / touch issues without a real iPad in front of you. Audio unlock and Guided Access do require the real device.

</details>

<details>

<summary><b>Quality gates</b></summary>

```powershell
uv run ruff check .
uv run ruff format --check .
uv run mypy src
uv run pytest

cd frontend
npm run typecheck
npm run lint
npm run test
```

Past results at each milestone are recorded in the [project history](docs/project-history.md). The smoke test `tests/integration/test_phase_m_smoke.py` runs the full propose → approve → advance → reward path through real corpora and real DB in 1.65s — no mocks.

</details>

<details>

<summary><b>Key design decisions</b></summary>

- **Local-first, family-private.** All state stays on one home machine. Internet optional after first-run model downloads.
- **Single FastAPI process for everything.** Mic capture, STT, NLP, AI calls, image-gen worker, TTS render, REST, ws — all one async process. Trade-off: a slow Claude call could starve the mic loop. Mitigated with `asyncio.to_thread` + circuit breaker.
- **Claude via OAuth, not API key.** Aligns billing with the user's subscription; capability gate falls back to offline cleanly.
- **Branching templates, not free-form generation, for v1+.** 1,361-template catalog with persona-role + theme + reward-type tagging. Free-form Claude generation is reserved for ambiguous-trigger escalation, never for kiosk-visible activity bodies.
- **Single Vite project, two routes.** Parent and child share types and rendering primitives; child loads the smaller chunk.
- **Single-worker SQLite + WAL.** Multi-worker silently corrupts; one worker is fine for a household device.
- **Optimistic concurrency on activities.** `If-Match-Version` on every mutation; multi-tab races resolve cleanly with 409.
- **Default bind 127.0.0.1.** LAN binding requires a parent PIN; startup guard refuses non-loopback host without one (a startup invariant, not a documented convention).
- **Mic-hot indicator as a first-class UI element.** Constant-on visual signal that mic capture is live, visible from across the room.

Full design rationale, schema, and listening-pipeline data flow live in [docs/plans/master_plan.md](docs/plans/master_plan.md) and the per-topic deep dives under [docs/plan/](docs/plan).

</details>

<details>

<summary><b>Project structure</b></summary>

```
toybox/
├── docs/
│   ├── plans/                        # master plan + effort estimates
│   ├── plan/                         # reference sub-docs (architecture, data model, API, runtime, risks)
│   ├── operator/                     # iPad setup, local runtime and recovery runbooks
│   ├── runs/                         # verification records (iPad test sessions, soak runs)
│   ├── research/                     # design research notes
│   ├── completed/ archived-plans/    # finished and superseded plans
│   └── project-history.md            # build history and dated test counts
├── src/toybox/
│   ├── api/                          # FastAPI routes + ws (activities, auth, transcripts, children, toys, rooms, …)
│   ├── core/                         # state machines, errors, capability gate, escalation, throttle
│   ├── ai/                           # Claude OAuth client + circuit breaker + PII redactor
│   ├── audio/                        # sounddevice capture + silero-VAD + faster-whisper STT
│   ├── activities/                   # generator + content resolver + slot resolver + branching templates
│   ├── activities/templates/branching/   # 1,361-template catalog (~340 per intent)
│   ├── image_gen/                    # SD 1.5 + LCM-LoRA worker + Pillow text overlay
│   ├── personas/library/             # persona library + avatars (Wizard, Princess, Detective, Periodic-Table)
│   ├── triggers/                     # curated NLP registry
│   ├── db/migrations/                # forward-only SQL migrations
│   └── ws/                           # ws server + heartbeat + envelope + topics
├── frontend/
│   ├── src/parent/                   # parent route (App + api + ws + store + components)
│   ├── src/child/                    # child kiosk route (App + api + ws + store + sfx + components)
│   ├── src/shared/                   # types.ts + errors.ts (codegen from Pydantic)
│   ├── public/sfx/                   # SFX assets
│   └── playwright/                   # e2e smoke specs (parent.spec.ts + child.spec.ts)
├── data/                             # runtime: db, models, images, sprites (gitignored except canonical sprites)
├── tests/                            # pytest unit + integration + integration/smoke gates
└── .github/workflows/                # linux-tests.yml + frontend-tests.yml
```

</details>

---

## License

MIT — see [LICENSE](LICENSE). Family-private project; the code is MIT but no warranty, support, or fitness-for-redistribution claim is made.

---

## Acknowledgments

- Built alongside two kids who actually play with it.
- Persona avatars and element sprites are generated locally with Stable Diffusion 1.5 + LCM-LoRA (`scripts/generate_persona_avatars.py`, `scripts/generate_element_sprites.py`); element sprites add a Pillow periodic-table-cell overlay.
- Songs voiced via Coqui XTTS-v2.


Planning records (master plan, estimates, completed work) are linked from the [project history](docs/project-history.md#planning-records).
