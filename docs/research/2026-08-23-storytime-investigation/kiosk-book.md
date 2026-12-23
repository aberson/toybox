# toybox-storytime — Child kiosk investigation (frontend/src/child/)

Date: 2026-08-23. Repo: $env:USERPROFILE/dev/toybox @ master (d0b64ea). All paths absolute.

## 1. Kiosk architecture snapshot

- **Routing**: NO react-router. `frontend/src/main.tsx` does a plain `window.location.pathname` switch: `/child*` → `child/App.tsx`, `/parent*` → parent app. Comment explicitly says react-router "may be swapped in once nested routing is needed". A storytime kiosk mode is either (a) a sub-path check inside this switch (`/child/story`), or (b) a state-driven mode inside `child/App.tsx` (see §3).
- **PWA**: `frontend/public/manifest.webmanifest` — `display: standalone`, `orientation: landscape`, `start_url: "/child"`, 192/512 icons. `frontend/index.html` carries `viewport-fit=cover`, `apple-mobile-web-app-capable`, `black-translucent` status bar, apple-touch-icon 180. **No service worker anywhere** (grep confirms) — the "PWA" is manifest-only; offline caching does not exist, so a book's page images/audio are fetched live.
- **Bootstrap** (`child/App.tsx` `boot()`): read dev-shim PIN (`window.__TOYBOX_KIOSK_PIN__` → `localStorage["toybox.kiosk.pin"]`) → `POST /api/auth/parent` (PIN-gated) → store token in zustand → parallel-fetch 6 feature flags + spoken-text-limit + image-gen-mode (`Promise.allSettled`, fail-soft to optimistic defaults) → construct `ChildWsClient` and subscribe.
- **Auth / #244 gap**: the kiosk holds a **full parent-scope token** (`child/api.ts` header comment: "kiosk pairing flow arrives in Phase D Step 20"). SWR follow-up #244: the R3 "waiting for parent" Q&A gate is only UI-enforced — the kiosk token could hit parent endpoints. Storytime consequence: any "kid-safe" restriction (e.g. which books the child may open, cloned-voice availability) is **UI-enforced only** until Step 20 pairing lands; don't design a storytime API that assumes a scoped kiosk token exists.
- **Store** (`child/store.ts`): zustand singleton, holds exactly ONE `activity` + token + wsState + toast queue. Version-guarded reducers (`applyEnvelope` drops lower-version updates for same id, only adopts `isRenderable` states: approved/running/completed/ended). Toast cap 20.

## 2. Content delivery seam (Q2)

- **WS is the push channel**: `child/ws.ts` (`ChildWsClient`) subscribes to exactly one topic — `CHILD_TOPICS = ["activity.state"]`. Comment: "adding more topics here is cheap". Backend topic enum: `src/toybox/ws/topics.py` (activity.state, transcript, metrics, image_gen.mode, triggers.invalidate, toy_actions, …). Auth is in-band (`{type:"auth", token}` first frame, never in URL), reconnect with 1-30s backoff ±25% jitter, `onReconnect` does a version-guarded REST refetch (`applyReconnectResync`).
- **How the kiosk "decides what to show today"**: it doesn't decide — the whole kiosk is a **state projection of the single pushed activity**. Render branch in `App.tsx`: `pinPromptVisible` → PIN prompt; `activity === null` → idle "Waiting for play to start..."; `isActiveKioskActivity` (approved/running) → PersonaAvatar + StepCard; terminal → "All done!". The parent approves an activity on the parent app; the WS envelope carries the FULL serialized activity (steps, metadata, clip URLs, scene_url); the kiosk auto-fires one `/advance` on first `approved` sighting.
- **REST client** (`child/api.ts`, ApiClient): `issueParentToken`, `getActivity`, `advance(id, version, {choiceIndex})` with `If-Match-Version` optimistic concurrency (409 → `withConflictHandler` refetch+toast), `getFeatureFlag` (per-flag `/api/settings/<kebab>` routes), `getSpokenTextLimit`, `getImageGenMode`. `retryWithBackoff` for the boot token call.
- **Storytime seam options**:
  1. **Cheapest**: model an opened book as a new step-kind-bearing activity (`kind: "book_page"` steps) — reuses the entire WS/store/version pipeline, StepCard dispatch, advance = page turn. But couples books to the activity lifecycle (states, judge, transcripts) and to parent-push-only opening.
  2. **Separate storytime channel**: new WS topic (e.g. `storytime.state`) added to `CHILD_TOPICS` + a small parallel store slice, or plain REST polling of `GET /api/storybooks`. The ws client is deliberately generic (topics array + `onEnvelope(topic,…)` callbacks), so a second topic is a few lines; the store is the bigger addition (it is single-activity by design).
  3. **Mode switch**: whichever channel, the kiosk needs a "mode" discriminator — today the implicit mode is `activity == null | active | terminal`. A `storytime` mode would slot in as a fourth render branch (or a `/child/story` path in main.tsx's switch). There is NO existing multi-mode machinery.
- **Per-flag settings pattern**: `neural_voice_enabled` (migration 0031) etc. each have a dedicated module + router + kiosk fetch; the project skill `add-parent-feature-flag` automates adding `storytime_enabled` end-to-end.

## 3. Directly reusable components (Q1)

Page = picture + text + read button maps almost 1:1 onto existing pieces:

- **`components/StepCard.tsx`** — the whole "card over backdrop" visual system: `rgba(255,255,255,0.82)` card, borderRadius 20, clamp()-based padding/gaps, "Step N" progress label (a "Page N" clone), step-kind dispatch switch (the place a `book_page` kind would plug in if books ride activities). Reusable as a pattern more than as-is (it's activity-typed).
- **`components/ReadMeButton.tsx`** — the "?" read-aloud affordance, exactly the requested per-page read button: flag-gated, fixed bottom-left 48px circle (≥44pt HIG, #137 viewport-fixed lesson), **clip-first with Web Speech fallback** (`effectiveClipUrl` → `playClip().catch(→ speakFallback)`), `truncateSpokenText` sentence-boundary truncation applies only to the fallback path. Directly reusable if the page's narration clip URL is threaded as `clipUrl` — for parent-cloned narration the SAME component works unchanged as long as the server renders a clip URL per page.
- **`clip-audio.ts`** — the audio backbone for narration. ONE shared HTMLAudioElement (iOS unlock is per-element), `playClip(url)` resolves on `ended` / rejects on 404/decode/autoplay-block/interrupt, `isClipInterrupted` distinguishes deliberate focus-steals, `stopClip`, `primeClipAudio` (silent 50ms WAV data-URI played inside the PIN-gate gesture). `playClip`'s resolve-on-ended is exactly what read-along page auto-advance or highlight timing would hook. Wire-shape accessors (`readSpokenAudioUrl` etc.) are the one-source-of-truth for metadata clip keys — a book page's `spoken_audio_url` should go through the same file.
- **`tts.ts` + `persona-voice.ts`** — Web Speech fallback substrate (gesture unlock, voiceschanged cache, `speak(text, profile)`, `cancel()` with #207 guard) + persona→VoiceProfile resolver. Fallback when a cloned-voice clip 404s (worker hasn't rendered) — this degrade is a DESIGNED contract everywhere in the kiosk.
- **`components/SongPlayer.tsx`** — the long-audio precedent: state machine idle/playing/paused/blocked/error/done, autoplay attempt with policy-rejection → visible Play button, 2s error grace then Next enables (no deadlock on 404). A "narrate whole page/book" surface should copy the blocked/error grace patterns rather than the component itself.
- **`components/ChoiceButton.tsx`** — big kid-proof tap targets with a synchronous double-tap latch (busyRef before await) + external sibling-disable. The exact pattern for bookshelf tiles / page-turn buttons that trigger a POST.
- **`components/ClickableText.tsx`** — word-tap-to-speak wrapper (flag `clickable_words_enabled`). Reusable on book page text verbatim; also the nearest existing thing to read-along (per-word interactivity already exists, per-word highlight does not).
- **Scene backdrop + scrim** (Phase Y, in `App.tsx`): `SCENE_BACKDROP_STYLE` fixed full-viewport `<img objectFit:cover zIndex:0 pointerEvents:none>` + `SCENE_SCRIM_STYLE` rgba(255,255,255,0.18) wash, content layer at zIndex 1. Ready-made treatment for a book page's full-bleed illustration behind the text card — an alternative to in-card pictures.
- **`components/RewardStep.tsx`** picture branch — the "large image + caption + tap/timer advance" precedent (240px image, caption, 6s auto-advance OR tap), plus defensive metadata readers (`readString`/`readStringOrNull`).
- **`components/PersonaAvatar.tsx`** — image-with-letter-fallback avatar (`/api/static/images/personas/<id>.png`, onError → letter circle); the img-with-graceful-fallback idiom for book cover thumbnails.
- **`wakeLock.ts`** — screen wake lock acquire/release/visibility-reacquire; a storytime session must call the same helpers (predicate is currently activity-based, `isActiveKioskActivity`, so a storytime mode needs its own wantLock predicate ORed in).
- **`sfx.ts`** — page-turn sound would be one more entry in `SFX_URLS` (preload/dead-slot/unlock machinery already handles it).
- **Backend static-mount pattern** (`src/toybox/app.py`): four mounts — `/api/static/images`, `/api/static/songs/audio`, `/api/static/tts` (`check_dir=False`, 404-until-rendered contract), `/api/static/elements`. A `/api/static/storybooks` mount for page images + narration clips is a copy-paste, including the Windows mimetypes registration for .webp/.svg.

## 4. iPad/Safari constraints the book reader must respect (Q3)

1. **Audio unlock is per-HTMLAudioElement** (clip-audio.ts header, "the sfx.ts lesson"). The gesture prime happens in `KioskPinPrompt.submit()` — `unlockAudio()` (both sfx elements) + `primeClipAudio()` (the shared clip element). A book reader that adds ANY new Audio element (e.g. its own narration element, or Howler-style pools) must prime it in a gesture; the safe move is to reuse the existing shared clip element via `playClip`. Note: on a cached-PIN reload the PIN prompt never shows, so the first unlock gesture is the kid's first tap (unlockAudio is idempotent-by-design for exactly this case) — page-1 narration must therefore be tap-triggered, not autoplayed.
2. **Web Speech gesture unlock is separate** (tts.ts contract 1): `speechSynthesis.speak` no-ops outside a gesture until first in-gesture call. Fallback narration should always start from the tap handler.
3. **Autoplay may reject even after priming** — SongPlayer's `blocked` state + visible Play button is the required degrade for any auto-narrating page; clip-audio's Z9 UAT note says autoplay-after-prime is only provable on real hardware.
4. **404-until-rendered is designed behavior** for anything the TTS worker produces (`/api/static/tts/<voice>/<sha16>.wav`; CLAUDE.md gotcha "TTS clips are best-effort"). Cloned-voice page narration will inherit this: reader must fall back (Web Speech) per page, never block the page turn. SongPlayer's 2s error-grace-then-skip is the anti-deadlock pattern.
5. **Safe areas + full bleed**: `viewport-fit=cover` + `env(safe-area-inset-*)` padding with 32px fallback (App.tsx `FULL_BLEED_CONTENT_STYLE`, duplicated in KioskPinPrompt). Backdrop layers are `position:fixed inset:0`; content zIndex 1.
6. **Manifest is landscape / standalone**, start_url `/child` — a storytime route reachable from `/child` stays inside the installed PWA; a separate start_url would need a second install.
7. **Hit targets ≥44pt** (Apple HIG) enforced everywhere (48px ReadMe, minHeight 44/56 buttons). Page-turn/swipe affordances must match; no swipe/gesture handling exists anywhere today (all interaction is onClick).
8. **Wake lock** (wakeLock.ts): feature-detected, visibility-reacquire watcher; older iPadOS lacks the API → silent no-op, meaning long read-aloud sessions can sleep the screen on old devices.
9. **Viewport-height discipline**: font sizes and gaps use `clamp(..., min(vw, vh), ...)` so iPad portrait keeps buttons on screen (Phase M D2 lesson: stacked avatar+card+button overflowed and blocked the Next button's hit zone). A page layout must budget vertically the same way.
10. **No prefers-reduced-motion hazards by construction**: Phase S/W a11y convention is "static by structure" (boss banner, backdrop). Page-turn animation should be either static-swap or reduced-motion-gated.
11. **LAN reach**: vite dev binds `host: true` for iPad-over-LAN UAT; Windows IPv6 loopback gotcha (`localhost` not `127.0.0.1` for probes). LAN binding of the backend requires parent PIN (startup guard).
12. **Single audio focus** is a kiosk-wide invariant: playClip cancels speech, speech paths call `stopClip()` first. Read-along must route through the same two modules or it will talk over itself.

## 5. New components a book reader needs (Q4 sketch)

None of these exist in any form:

- **`BookReader` shell** (new mode/route): owns current book + page index, renders page image (full-bleed backdrop reuse or in-card), text block (wrap in ClickableText), ReadMeButton-style narration affordance wired to the page's clip URL, page indicator ("Page 3 of 12" — note StepCard deliberately dropped "of N" for branching activities; books are linear so the denominator is honest again).
- **Pagination / page-turn**: prev/next buttons in the ChoiceButton idiom (large, latched, sibling-disabled). **Swipe would be net-new** — zero touch/gesture/pointer-tracking code exists in the kiosk (no touchstart handlers anywhere); simplest v1 is buttons only, swipe later via pointer events with a horizontal-threshold. Page state is client-local (unlike activities there is no server version to advance) unless "resume where we left off" is wanted → then either localStorage (per-device) or a tiny `PATCH /api/storybooks/<id>/progress`.
- **Read-along highlight**: nothing exists. Two tiers: (a) sentence-level — split page text at the same terminators `truncateSpokenText` uses, render per-sentence spans, advance highlight on each `playClip` resolve if narration is rendered per-sentence (N clips per page — fits the existing worker's clip-per-text model and its sha16 cache keys); (b) word-level karaoke needs timestamps — Kokoro doesn't emit them through the current pipeline, so that's a backend feature (forced alignment) before any frontend work. Web Speech path could use `utterance.onboundary` (works on iOS Safari inconsistently) — treat as enhancement, not contract.
- **`Bookshelf` picker**: a grid of cover tiles (PersonaAvatar's img-onError-fallback idiom + ChoiceButton latching). This is the kiosk's FIRST child-driven content browser (see §6) — needs a `GET /api/storybooks` list endpoint, a parent-flag gate (`storytime_enabled` via the add-parent-feature-flag skill), and a way in/out of the mode (e.g. an idle-screen entry tile, since the idle screen is currently a dead end that only WS pushes can leave).
- **Narration orchestrator**: per-page auto-play-on-turn policy (tap-to-start on page 1 per the unlock constraint, then auto-continue is allowed once the shared element is unlocked), stop on page-turn (`stopClip()` — note the ReadMe surfaces deliberately DON'T stop on advance today; a book should), and "read whole book" continuous mode = SongPlayer's state machine generalized.
- **Store slice / second store**: `child/store.ts` is single-activity by design. Storytime needs its own zustand slice (currentBook, pageIndex, bookshelf list, narrationState) — cleaner as a separate `storytime-store.ts` than widening ChildState.

## 6. Precedent for kiosk-side browsing/selection by the child (Q5)

**Effectively none — this is the biggest novelty of storytime on the kiosk.**

- Every piece of content today is **parent-pushed**: parent approves on the parent app → WS `activity.state` envelope → kiosk renders. The kiosk's only child-driven inputs are: within-activity choice buttons (G4 branching), word taps (K9), song play/pause (K12), reward tap-to-advance (L10), the auto-fired first advance — all navigation *within* pushed content, never *selection of* content.
- `play_standalone_enabled` is NOT kiosk browsing: it gates backend standalone song/joke yield surfaces in `src/toybox/api/activities.py` (mic-intent driven — kid *says* "sing a song" to the listening device; content_master AND play_standalone).
- The idle screen ("Waiting for play to start...") is a passive dead end — no interactive affordance at all. A bookshelf tile there would be the first.
- Consequences: (a) no existing UI grammar for "child picks from a catalog" — the parent app has catalog browsing but it's PIN-side; (b) no server notion of "child-initiated session" — activities are created by triggers/parent propose; a child-opened book either needs a childless open (pure GET + client state) or a new lightweight session object; (c) the #244 token situation means any child-side selection API is authenticated with the parent token anyway — keep the storybook read surface GET-only/harmless.

## 7. Wire-shape notes for the scoping doc

- Clip URL keys already standardized in `clip-audio.ts` accessors: `spoken_audio_url`, `spoken_audio_setup_url`/`spoken_audio_punchline_url`, `spoken_choice_audio_urls` (index-aligned), `spoken_question_audio_url` (declared, UNCONSUMED — no surface speaks question text today; noted in CLAUDE.md pointers). A book page should reuse `spoken_audio_url` semantics per page (and per sentence if read-along is per-sentence).
- `effectiveClipUrl(neuralVoiceEnabled, url)` is the single gate implementation — a `storytime` voice (cloned parent) gate should thread through the same helper (possibly a second flag, `parent_voice_enabled`, parented under `neural_voice_enabled` the way Z6 structured the parent flag).
- Serializer denormalizes everything the kiosk needs into `step.metadata` (elements M3, songs K12, clips Z4) so the kiosk never joins/fetches — the book list/page payload should follow the same "fat envelope, defensive readers, render-on-malformed" contract (K12 rule quoted throughout StepCard).
- Optimistic concurrency (`If-Match-Version`, 409 → refetch) exists only on activity mutations; a client-paged book has no equivalent need unless progress-sync lands.

## 8. Key files

| Path | Role |
|---|---|
| frontend/src/main.tsx | pathname switch — route seam for /child/story |
| frontend/src/child/App.tsx | bootstrap, WS wiring, mode render branches, Phase Y backdrop+scrim, wake lock |
| frontend/src/child/store.ts | single-activity zustand store, version-guarded reducers |
| frontend/src/child/ws.ts | ChildWsClient, CHILD_TOPICS=["activity.state"], in-band auth, backoff |
| frontend/src/child/api.ts | ApiClient endpoints, ActivityStep wire shape incl. clip URL docs, #244 comment |
| frontend/src/child/clip-audio.ts | shared clip element, playClip/stopClip/prime, wire-key accessors, effectiveClipUrl |
| frontend/src/child/tts.ts | Web Speech substrate (gesture unlock, voices cache) |
| frontend/src/child/components/ReadMeButton.tsx | the "?" read affordance + truncateSpokenText |
| frontend/src/child/components/StepCard.tsx | card visual system + step-kind dispatch |
| frontend/src/child/components/SongPlayer.tsx | long-audio state machine (blocked/error-grace) |
| frontend/src/child/components/KioskPinPrompt.tsx | the ONE guaranteed gesture → audio prime site |
| frontend/public/manifest.webmanifest + frontend/index.html | PWA/standalone/viewport-fit config (no service worker) |
| src/toybox/app.py | static mount pattern for /api/static/storybooks |
| src/toybox/ws/topics.py | topic enum (where storytime.state would register) |
