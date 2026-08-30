# Local voice-cloning TTS engines for toybox-storytime — web research (2026-08-23)

Goal: pick a local voice-cloning TTS engine to sit BESIDE Kokoro-82M ONNX so two parents can each
create a voice that narrates AI-generated children's storybooks.

Hard constraints recap:
- Fully local/private (no cloud voice APIs — parent voice data never leaves the house)
- Windows 11, Python 3.12 + uv
- 8 GB VRAM RTX-class GPU **already pinned by SD 1.5 that never unloads** → CPU-only or ≤2–3 GB VRAM strongly preferred
- Rendering is a background/batch job (Phase Z clip-render-worker pattern) — NOT real-time; minutes-per-story is fine
- Kokoro-82M cannot clone: it ships fixed voicepack style vectors (StyleTTS2 lineage), which is exactly why a second engine is needed. The 2026-07-03 voice survey already flagged "Chatterbox cloning as tier 2" — this research confirms and sharpens that call.

**Extra toybox-specific hazard (from CLAUDE.md gotchas):** image-gen's free-VRAM floor is enforced
only at boot, so any GPU-resident TTS co-tenant can OOM SD jobs mid-flight and trip the breaker.
That pushes hard toward CPU inference (or ≤1 GB VRAM models loaded transiently) until that gotcha is fixed.

---

## Tier 1 — strong fits

### 1. Chatterbox family (Resemble AI) — FRONT-RUNNER

- **License:** MIT for the whole family (repo + weights). No restrictions on private home use; even commercial is fine. ([GitHub](https://github.com/resemble-ai/chatterbox), [resemble.ai/chatterbox](https://www.resemble.ai/chatterbox/))
- **Variants (per official repo, Aug 2026):**
  - **Turbo** — 350M, English, released Dec 2025; paralinguistic tags (`[laugh]`, `[sigh]`, `[cough]`…), single-step decoder; **~1 GB VRAM at FP16**, ~6× realtime on GPU ([codersera](https://codersera.com/blog/chatterbox-turbo-run-and-install-locally-free-elevenlabs-alternative-2026/), [runthisllm](https://runthisllm.com/model/chatterbox-turbo/))
  - **Nano** — 110M, English, 2026; same training data/tags as Turbo; **CPU-capable: ~3× realtime on 8 CPU cores** — the explicit on-device variant ([resemble.ai/learn/models/chatterbox-nano](https://www.resemble.ai/learn/models/chatterbox-nano))
  - **Original** — 500M English (May 2025), emotion-**exaggeration** dial (unique among open models — useful for storybook energy); community-measured ~5–6.5 GB VRAM, marketing pages say 8–16 GB to be comfortable
  - **Multilingual V3** — 500M, 23+ languages, improved speaker similarity / reduced hallucinations
- **Cloning:** zero-shot from ~5–10 s of reference audio; no transcript needed. In Resemble's own blind study, 65.3% preferred Chatterbox over ElevenLabs (self-reported; treat as directional).
- **Long-form:** needs sentence/paragraph chunking like every AR model; occasional repeats/artifacts on very long chunks (issue #110 asks for long-context mode). The ecosystem is the differentiator: **devnen/Chatterbox-TTS-Server** (Web UI + OpenAI-compatible API + "large audiobook-scale text processing", runs on CUDA/ROCm/**CPU**) and **psdwizzard/chatterbox-Audiobook** exist specifically for audiobook workloads ([devnen server](https://github.com/devnen/Chatterbox-TTS-Server)).
- **Windows/py3.12:** pip-installable; officially "developed and tested on Python 3.11". Practical answer for toybox: give it its own `uv venv --python 3.11` + subprocess/localhost API seam (the devnen server is literally that seam prebuilt). Torch CPU wheels fine on Windows.
- **Watermarking:** PerTh neural watermark baked into outputs (survives MP3). Harmless for home use; worth knowing it's there.
- **Fit verdict:** Turbo (1 GB VRAM, if a guarded GPU slice is acceptable) or Nano (pure CPU, 3× realtime — a 5-min story renders in ~2 min) both clear the co-residency constraint. MIT + zero-shot + audiobook tooling + emotion control = best overall package for warm storybook narration.

### 2. NeuTTS Air (Neuphonic, Oct 2025) — CPU-FIRST SAFE PICK

- **License:** Apache-2.0 (weights + code). ([HF neuphonic/neutts-air](https://huggingface.co/neuphonic/neutts-air), [MarkTechPost](https://www.marktechpost.com/2025/10/02/neuphonic-open-sources-neutts-air-a-748m-parameter-on-device-speech-language-model-with-instant-voice-cloning/))
- **Architecture:** 748M speech LM (0.5B-class Qwen2 backbone + NeuCodec); ships **GGUF Q4/Q8** for llama.cpp/llama-cpp-python — designed from day one for on-device CPU.
- **CPU feasibility:** real-time+ on modern desktop CPUs — Ryzen 9 measured ~119 tok/s vs the 50 tok/s codec rate ≈ **2.4× realtime on CPU**. Zero VRAM footprint → zero interaction with the SD 1.5 pipeline.
- **Cloning:** instant zero-shot from **~3 s** of reference audio (longer refs improve similarity; a 3-s clone is thinner identity than Chatterbox's 10 s).
- **Long-form:** no audiobook-scale tooling yet; you chunk per page/paragraph yourself (which storytime's page model does naturally). English-focused.
- **Windows friction:** llama-cpp-python wheel + espeak-ng phonemizer dependency (the classic Windows espeak DLL dance — set `PHONEMIZER_ESPEAK_LIBRARY`); moderate, well-documented.
- **Fit verdict:** the "it just cannot fight the GPU" option. Slightly less expressive/warm than Chatterbox for storytelling in community listening impressions, and less battle-tested for narration, but the cleanest privacy/footprint story.

### 3. F5-TTS (SWivid) — QUALITY LEADER, LICENSE + COMPUTE CAVEATS

- **License:** code MIT, **weights CC-BY-NC-4.0** (trained on Emilia). Non-commercial is a non-issue for private home use; note `mrfakename/OpenF5-TTS-Base` is an Apache-2.0 retrain if that ever matters ([HF discussion](https://github.com/SWivid/F5-TTS/discussions/997), [OpenF5](https://huggingface.co/mrfakename/OpenF5-TTS-Base)).
- **Quality:** flow-matching, widely called the naturalness/prosody leader among open models through Q1 2026 — inter-sentence pauses and narration cadence noticeably better than XTTS-class AR models.
- **Cloning:** zero-shot from a 5–15 s reference clip **plus its exact transcript** (extra UX step for the parent recording flow — or auto-transcribe with the already-shipped faster-whisper).
- **Compute:** ~**3 GB VRAM** for inference, RTF ~0.15 on GPU. **CPU-only works but is slow** — several× slower than realtime; a 5-minute story could take 30–60+ min on CPU. On this box that means either a guarded 3 GB GPU slice (risky beside never-unloading SD until the boot-only VRAM-floor gotcha is fixed) or slow-but-tolerable overnight batches.
- **Long-form:** known drift over paragraph-length inputs (speed/timbre/identity) — must generate per-chunk and re-anchor with the reference each chunk; the official infer CLI/Gradio already chunk. Page-level rendering sidesteps this.
- **Fine-tune path:** 10–60 min of speaker data discussed on 12 GB VRAM; 16 GB+ comfortable — **not viable on the occupied 8 GB card** without pausing image-gen; renting a GPU would leak parent voice audio off-box, contrary to the privacy constraint.
- **Windows/py3.12:** `pip install f5-tts`, torch; no espeak; low friction.

---

## Tier 2 — usable but beaten on some axis

### 4. XTTS-v2 (Coqui, 2023)
- CPML **non-commercial** weights; Coqui shut down Jan 2024 → no commercial license exists, but private home use is squarely permitted. Maintained via the idiap/coqui-tts fork.
- 6-s zero-shot clone, 17 languages, ~4 GB VRAM; CPU inference workable but slow; built-in sentence splitting; occasional hallucinations/artifacts. Fine-tuning supported (minutes of data, needs a free GPU).
- Verdict: 2023-era quality; Chatterbox/F5 beat it on naturalness and Chatterbox beats it on license + CPU story. No reason to pick it for a new build in 2026. ([license guide](https://localaimaster.com/blog/xtts-coqui-commercial-license))

### 5. Fish Speech / OpenAudio S1-mini
- S1-mini = 0.5B open sibling of Fish Audio's flagship; weights **CC-BY-NC-SA-4.0**, code Apache-2.0; ~4 GB VRAM; zero-shot from 10–30 s across 13 languages; emotion/tone markers. Strong arena scores. ([fishaudio/fish-speech](https://github.com/fishaudio/fish-speech))
- GPU-oriented; CPU path weak; Windows supported but heavier setup. Verdict: quality is real, but 4 GB VRAM on a contested card + NC-SA weights + weaker CPU story lose to Tier 1.

### 6. Zonos v0.1 / ZONOS2 (Zyphra)
- v0.1 (Feb 2025): Apache-2.0, 1.6B transformer + hybrid; 5–30 s cloning; fine-grained pitch/rate/emotion conditioning; **6 GB+ VRAM min**; espeak dependency; officially Linux-only — Windows via community forks (`sdbds/Zonos-for-windows`); community reports flaky stability/artifacts. ([Zyphra/Zonos](https://github.com/Zyphra/Zonos))
- ZONOS2 (June 12, 2026): open-weight Apache-2.0 **MoE, 8B total / 900M active**, real-time cloning, SGLang inference — weights alone blow past an 8 GB card that's already occupied; CPU MoE inference on Windows unproven. ([Zyphra/ZONOS2](https://github.com/Zyphra/ZONOS2))
- Verdict: v0.1 is the fiddliest Windows install of the bunch; ZONOS2 is too heavy for this box.

### 7. Orpheus 3B (Canopy Labs)
- Apache-2.0, Llama-3B backbone, emotive tags, zero-shot cloning from 5–30 s; **GGUF Q8 ≈ 4 GB** via LM Studio/llama.cpp so a CPU path exists, but a 3B AR model on CPU is well below realtime — long batch times — and GPU comfortable only ≥8 GB free. ([canopyai/Orpheus-TTS](https://github.com/canopyai/Orpheus-TTS))
- Verdict: nice voice quality but 4–27× more parameters than Chatterbox Turbo/Nano for no decisive storytelling gain on this hardware.

### 8. StyleTTS2 / Piper fine-tuning (the fine-tune-only school)
- **StyleTTS2:** MIT code, human-level English on LJSpeech; but best identity match needs **fine-tuning** whose official scripts are "WSL2/Linux; Windows might not be worth the effort"; espeak/phonemizer (GPL dep) friction; zero-shot style cloning is weaker than modern LM-based cloners. Kokoro is its descendant — same family as the engine toybox already has. ([yl4579/StyleTTS2](https://github.com/yl4579/StyleTTS2), [StyleTTS2FineTune](https://github.com/IIEleven11/StyleTTS2FineTune))
- **Piper:** original rhasspy/piper archived Oct 2025; successor **piper1-gpl is GPL** (was MIT). No zero-shot at all — per-parent fine-tune: LJSpeech-format dataset (hundreds of utterances ≈ 30–60 min speech), ~2–3 h GPU training (or Colab = voice data leaves the house), then ONNX runs faster-than-realtime on a Raspberry Pi. TextyMcSpeechy eases the pipeline. Similarity ceiling is the lowest of the candidates ("recognizably you, clearly synthetic"). ([Hackaday](https://hackaday.com/2025/07/09/how-to-train-a-new-voice-for-piper-with-only-a-single-phrase/), [TextyMcSpeechy](https://github.com/domesticatedviking/TextyMcSpeechy))
- Verdict: both demand a training session per parent on a GPU this box can't free up, for equal-or-worse similarity than 10 s of zero-shot Chatterbox. Skip unless zero-shot similarity disappoints AND the operator will pause image-gen overnight.

### 9. Dia 1.6B (Nari Labs)
- Apache-2.0; built for **two-speaker dialogue** (`[S1]`/`[S2]`), non-verbals; ~8–10 GB VRAM bf16, CPU support "planned"; identity consistency requires seed/audio-prompt pinning; not designed for single-narrator long-form. Poor fit. ([narilabs](https://narilabs.org/), [Analytics Vidhya](https://www.analyticsvidhya.com/blog/2025/05/dia-1-6b/))

### 10. VibeVoice (Microsoft, Aug 2025) + heavyweights
- **VibeVoice:** MIT; the one model *architected* for long-form (up to 90 min, 4 speakers, 7.5 Hz tokenizers) — conceptually perfect for storybooks — but Microsoft pulled the repo Sept 4 2025 (restored without code; community fork `vibevoice-community/VibeVoice` carries it); 1.5B wants ~7–8 GB VRAM, 7B ~18 GB+; no practical CPU path. Governance + VRAM kill it here. ([community fork](https://github.com/vibevoice-community/VibeVoice), [HF discussion](https://huggingface.co/microsoft/VibeVoice-1.5B/discussions/30))
- **Higgs Audio V2** (Boson, Apache-2.0, 3B+, ~16–24 GB class), **IndexTTS-2** (superb emotion control but custom non-commercial weights license requiring bilibili written authorization for commercial use, ~6 GB VRAM, py3.10–3.11 only): both GPU-heavy for this box; IndexTTS-2 also adds license paperwork ambiguity. ([IndexTTS-2 license issue #228](https://github.com/index-tts/index-tts/issues/228))
- **Not open / not applicable:** Qwen3-TTS & MiniMax (API-only), Kitten TTS/Kokoro (no cloning), OpenVoice V2 (MIT but dated quality), Maya1 (voice *design* from text description, not cloning of a specific parent).

---

## Parent recording session — what good looks like

### Zero-shot path (Chatterbox / NeuTTS Air / F5-TTS) — the storytime default
- **Duration:** 10–30 s is the sweet spot per engine docs (Fish: 10–30 s; Resemble: ~10 s; ElevenLabs-style guidance: 2–3 clips of 15–20 s forming a complete paragraph). Record ~3 takes of ~20 s; keep the best. F5 wants each ref ≤ ~15 s **with an exact transcript** (auto-fill via the already-shipped faster-whisper).
- **Room:** quiet, soft-furnished (closet full of clothes = poor-man's booth); kill HVAC/TV/fridge hum; no other voices; avoid echoey kitchens/bathrooms. Ambient noise and reverb get *cloned into the voice*.
- **Mic:** any decent mic or even a phone/iPad works if 6–8 inches from the mouth, slightly off-axis (plosives); disable OS noise suppression/AGC if possible; check playback for clipping and dropouts.
- **Performance — the most under-appreciated lever:** zero-shot models clone *cadence, energy, and pause style*, not just timbre. Have the parent **read an actual picture-book paragraph in their bedtime-story voice** — warm, animated, unhurried — not flat conversational speech. A monotone reference yields a monotone narrator forever.
- **Script content:** one flowing paragraph (not word lists), phonetically varied, with a question and an exclamation in it; end at a sentence boundary; natural pauses left in.
- **Toybox UX sketch:** parent-tab "Create voice" → shows a 3-sentence storybook script → records 3 takes → app trims silence, normalizes mono 24 kHz WAV, renders the same test sentence through each take → parent picks the winner → stored as `data/voices/<parent>.wav` (+ transcript), referenced by the storytime render worker. Consent is inherent (parent records themself), but store voices parent-scoped and PIN-gated like everything else.

### Fine-tune path (only if zero-shot similarity disappoints)
- **Data:** 10–60 min of clean speech (F5 community fine-tunes) up to 1–3 h (classic adaptation); Piper wants LJSpeech format — hundreds of 3–15 s utterance clips + transcript CSV. Same mic, same room, same distance for the entire dataset; include storybook prosody, questions, exclamations, some character-voice lines.
- **Compute:** F5 fine-tune ≈ 12–16 GB VRAM; Piper ≈ 2–3 h on a modest GPU; StyleTTS2 scripts are Linux/WSL2. All conflict with the never-unloading SD 1.5 unless image-gen is paused overnight. **Do not rent cloud GPUs for this** — it ships the parent's voice dataset off-box, violating the privacy constraint.
- **Honest guidance:** with 2025-26 zero-shot quality, fine-tuning is a contingency, not the plan.

---

## Integration notes for toybox

1. **Isolation seam:** run the cloning engine in its own `uv venv --python 3.11` + subprocess or localhost HTTP (devnen Chatterbox server is this prebuilt, incl. OpenAI-compatible API + audiobook chunking + CPU mode). Keeps torch/transformers pins away from faster-whisper/onnx/kokoro deps and away from the py3.12 main venv.
2. **Reuse the Phase Z pattern:** storytime renders per-page clips in a background worker exactly like the existing TTS clip-render worker; `spoken_audio_url`-style keys per page; Web Speech (or Kokoro) fallback while clips render. Page-level chunks (2–5 sentences) neutralize every engine's long-form drift problem.
3. **GPU discipline:** default the engine to CPU (Nano/NeuTTS) or cap at Turbo's ~1 GB with an explicit free-VRAM check before load — remember the image-gen VRAM floor is boot-only (open gotcha), so a TTS co-tenant OOMs SD jobs, not itself.
4. **Two-parent model:** one reference WAV per parent, engine-agnostic storage (keep raw WAV + transcript so switching engines later re-uses recordings; also lets you A/B Chatterbox vs NeuTTS with the same session's takes).

## Ranked recommendation

1. **Chatterbox (Turbo, with Nano as the CPU-only fallback)** — MIT, ~10 s zero-shot clone, emotion control built for storytelling, 1 GB VRAM (Turbo) / 3× realtime on 8 CPU cores (Nano), and the best audiobook-scale serving ecosystem (devnen server). Confirms the earlier voice-survey tier-2 pick.
2. **NeuTTS Air** — Apache-2.0, GGUF, 2×+ realtime *on CPU*, 3-s instant cloning; the zero-GPU-risk insurance option and a cheap A/B against Chatterbox using the same recordings.
3. **F5-TTS** — best raw narration naturalness; CC-BY-NC weights are fine for a family device; costs a ref transcript, per-chunk re-anchoring, and either a risky 3 GB GPU slice or slow CPU batches — worth an audition, not the default.

**Recording session:** 3 takes × ~20 s of the parent reading a picture-book paragraph in their actual bedtime-story voice, quiet soft room, mic/phone 6–8 in away, no noise suppression; store WAV + transcript engine-agnostically; fine-tuning (30–60 min dataset, GPU required) only as a contingency.

## Sources (primary)

- https://github.com/resemble-ai/chatterbox (variants, MIT, PerTh, py3.11)
- https://www.resemble.ai/learn/models/chatterbox-nano (Nano CPU 3× realtime)
- https://codersera.com/blog/chatterbox-turbo-run-and-install-locally-free-elevenlabs-alternative-2026/ + https://runthisllm.com/model/chatterbox-turbo/ (Turbo Dec 2025, ~1 GB FP16)
- https://github.com/devnen/Chatterbox-TTS-Server (audiobook-scale serving, CPU/CUDA/ROCm)
- https://huggingface.co/neuphonic/neutts-air + https://www.marktechpost.com/2025/10/02/neuphonic-open-sources-neutts-air-a-748m-parameter-on-device-speech-language-model-with-instant-voice-cloning/ (Apache-2.0, GGUF, 3-s clone, CPU realtime)
- https://github.com/swivid/f5-tts + https://github.com/SWivid/F5-TTS/discussions/997 (MIT code / CC-BY-NC weights, Emilia) + https://github.com/SWivid/F5-TTS/discussions/769 (fine-tune 10–60 min, 12 GB)
- https://localaimaster.com/blog/xtts-coqui-commercial-license (CPML non-commercial, Coqui defunct)
- https://github.com/fishaudio/fish-speech (S1-mini, CC-BY-NC-SA weights, 4 GB)
- https://github.com/Zyphra/Zonos + https://github.com/Zyphra/ZONOS2 (Apache-2.0; v0.1 6 GB+/espeak/Linux-first; ZONOS2 8B MoE, June 2026)
- https://github.com/canopyai/Orpheus-TTS (Apache-2.0, 3B, GGUF path)
- https://github.com/index-tts/index-tts/issues/228 (IndexTTS-2 weights: commercial requires bilibili authorization)
- https://github.com/vibevoice-community/VibeVoice + https://huggingface.co/microsoft/VibeVoice-1.5B/discussions/30 (MS pull/restore, community fork)
- https://hackaday.com/2025/07/09/how-to-train-a-new-voice-for-piper-with-only-a-single-phrase/ (piper archived → piper1-gpl, GPL)
- https://docs.fish.audio/developer-guide/best-practices/voice-cloning + https://elevenlabs.io/blog/7-tips-for-creating-a-professional-grade-voice-clone-in-elevenlabs + https://knowledge.resemble.ai/how-do-i-make-sure-my-voice-clone-actually-sounds-good (recording best practices)
