# toybox-storytime scoping investigation (2026-08-23)

Raw per-agent reports from the 9-agent scoping workflow (6 codebase readers, 2 web
researchers, 1 completeness critic) behind the storytime feature decisions recorded in
posterity issue #15 and the `storytime-scoped-2026-08-23` project memory. Decision-input
material for the future storytime plan draft — reuse seams with file:line evidence,
engine research, and UX research. Not adversarially re-verified beyond each agent's own
citations; re-verify file:line claims against current code before building on them.

| Report | Covers |
|---|---|
| `tts-stack.md` | TTS engine/cache/worker seams, spoken_* wire keys, kiosk read-aloud reuse |
| `story-gen.md` | Claude call path, capability gate, adventure-engine precedent, stories-vs-activities verdict |
| `parent-app.md` | Storytime tab seam, feature-flag recipe, upload/recording UI precedent |
| `kiosk-book.md` | BookReader/Bookshelf component reuse, iPad audio-unlock constraints, #244 |
| `imagegen-storage.md` | generate_scene reuse, IPA hero-reference consistency, VRAM/breaker design musts, storage/migration conventions |
| `backend-api.md` | Router/worker/auth templates, audio-upload gap, WS topic pattern |
| `research-voice-clone.md` | Engine survey (Chatterbox > NeuTTS Air > F5-TTS), licensing, recording-session guidance |
| `research-storybook-ux.md` | Length norms by age, read-along sync, Oceanhouse triad, AI-storybook pitfalls |

Key contradiction resolved post-investigation: installed kokoro-onnx 0.5.0 exposes NO
word timestamps (wrapper discards non-audio ONNX outputs) — word-karaoke routes through
engine-agnostic forced alignment (faster-whisper), sentence highlight is the v1 floor.
