# Can a 4-bit Qwen2.5-7B/3B with constrained decoding replace Claude in toybox, sharing an 8 GB GPU with SD 1.5?

**Target:** toybox — local-first family home AI assistant. Windows 11, RTX 4070 Laptop, 8188 MiB VRAM (7.996 GiB). Currently: Claude over OAuth for activity generation, SD 1.5 locally for toy/scene/persona art.

**Date:** 2026-08-18 · **Evidence base:** 13 adversarially-verified source clusters (26 verifier panels), 4 gap-fill research streams (incl. first-party VRAM measurement on this exact box), 3 codebase-grounding sweeps, 3-lens adjudication of the constrained-decoding contradiction.

---

## 1. Verdict

**No on VRAM co-residency as toybox is built today; no on 4-bit Qwen2.5 matching Claude on persona fidelity out of the box; yes on constrained decoding being essentially free for this schema.** The binding constraint is not quality — it is that toybox's SD 1.5 pipeline is a permanently-resident ~4.3 GB module-level global with no unload path ([`pipeline.py:113, 396-398`](#codebase)), and a 7B Q4_K_M needs ~6.2–6.5 GB with runtime overhead, which overcommits a 7.996 GiB card by ~50% before Whisper is counted.

Three sub-answers, stated separately because they genuinely differ:

| Sub-question | Answer | Confidence |
|---|---|---|
| **Fit:** 4-bit 7B + SD 1.5 co-resident on 8188 MiB | **No, unconditionally.** 3B/4B co-residency is *also* no under toybox's current always-resident SD config, but becomes yes if SD gains a `model_cpu_offload`/unload path. | High — first-party measurement + arithmetic |
| **Constrained decoding tax:** GBNF/Outlines on toybox's schema | **Effectively zero**, provided you don't put `maxLength` or `pattern` on prose fields and don't front-load committed fields. The cost is ~2× per-token latency, not quality. | Medium-high — mechanism is well-adjudicated; no source tests this exact schema |
| **Persona fidelity:** stock 4-bit Qwen2.5-7B/3B vs Claude | **No, not stock.** Qwen2.5 is the *weakest* family tested on creative writing (Qwen2.5-3B CW-v3 = 42.8, beaten by Gemma-3-1B-IT at 52.8 — [Qwen3 Tech Report Table 20](https://arxiv.org/pdf/2505.09388)). Qwen2.5-3B is additionally **non-commercially licensed**. With task-specific fine-tuning the answer flips to a qualified yes, but that is a different project. | Medium — no source measures quantized + constrained + persona jointly |

The honest one-line framing: **the question as posed is the wrong question for toybox**, because toybox's default propose path already makes zero Claude calls — it is a deterministic template engine ([`activities.py:2958-2980`](#codebase)). The live Claude dependency is nine narrow call sites, most of which are trivially local-able and none of which is the load-bearing content generator.

---

## 2. The three constraints, separately

### 2a. Can it fit?

**Budget: 8188 MiB = 7.996 GiB total, minus whatever Windows/WDDM and the desktop hold.**

#### What SD 1.5 actually costs on this box

Two independent measurement streams, which disagree by ~1 GB and must be reconciled before doing arithmetic.

**Stream 1 — first-party torch-allocator measurement taken on this exact card** (RTX 4070 Laptop, torch 2.6.0+cu124, diffusers 0.37.1, fp16, `safety_checker=None`, batch=1):

| Configuration | Peak allocated | Allocator reserved |
|---|---|---|
| Pipeline resident, idle | 2.012 GB | 2.062 GB |
| 512×512 denoise | 2.616 GB | 3.195 GB |
| 768×768 denoise | 3.359 GB | 4.559 GB |
| 768×768 + `enable_vae_tiling()` | 2.613 GB | ~3.0 GB |
| 512×512 + `enable_model_cpu_offload()` | 1.750 GB | **2.002 GB** (idles at 0.008 GB between calls) |
| 512×512 + sequential offload + tiling | 0.605 GB | 0.650 GB |
| **IP-Adapter Plus add-on** | **+1.271 GB resident, +0 activation** | — |

Three findings here contradict common folklore and matter for tuning: the **VAE decode, not the UNet loop, sets the peak** (at 768: denoise costs 0.30 GB over resident, one decode costs 1.35 GB); `enable_attention_slicing()` is a **measured exact no-op** under torch 2.x SDPA (the famous "~40% saving" is relative to pre-2.0 vanilla attention, which reproduced at 7.21 GB → 3.36 GB); and `enable_vae_slicing()` saves **literally nothing at batch=1** — `enable_vae_tiling()` is the single-image lever. 93% of the IP-Adapter cost is the CLIP ViT-H image encoder (1.177 GB), not the adapter (0.091 GB), and it is avoidable via precomputed embeds + `image_encoder_folder=None` ([diffusers IP-Adapter docs](https://huggingface.co/docs/diffusers/en/using-diffusers/ip_adapter)).

**Stream 2 — toybox's own historical run docs on this same card** (pre-IP-Adapter SD 1.5 config): idle baseline **785 MiB**, peak during inference **4599 MiB**, steady-state with model loaded **4279 MiB**; a 300-job soak measured peak 4645 MiB / median 4451 MiB, 0 crashes ([`documentation/runs/2026-05-09-*`](#codebase)).

**Reconciliation:** stream 1 measures the torch caching allocator; stream 2 measures whole-process VRAM including the CUDA context, the driver's WDDM accounting, and non-torch allocations. The 785 MiB idle baseline is roughly that delta. The two do not fully reconcile (2.62 + 0.79 ≈ 3.4 GB vs 4.6 GB observed), so **plan against the higher number**. Post-Phase-P (IP-Adapter re-added) peak is **estimated at 5–6 GB and has never been measured** — the P7 operator smoke that would measure it is still in `awaiting-uat`. That estimate is independently corroborated by the first-party +1.271 GB IPA figure: 4.279 + 1.271 ≈ 5.55 GB steady-state, 4.599 + 1.271 ≈ 5.87 GB peak.

**Planning number for SD 1.5 + IPA on this box: ~5.6 GB steady-state, ~5.9 GB peak, continuously resident.** It is *continuously* resident because `_cached_pipeline` is a module-level global built lazily on the first sprite job inside the single uvicorn process, moved to CUDA once with no offload, and **never released — there is no `del pipe` or `torch.cuda.empty_cache()` anywhere under `src/`** ([`pipeline.py`](#codebase)).

There is also a **third GPU tenant in production**: `WhisperTranscriber()` is constructed with no `device=`, so `_resolve_device()` tries CUDA first (compute_type float16, model `small`) and holds it for the process lifetime; `TOYBOX_WHISPER_DEVICE` is honored only in `--smoke` mode ([`audio/stt.py:245-247, 268-272`](#codebase)). **Its footprint is unmeasured in this evidence set** — low confidence on the exact number, but it is non-zero and permanent. Kokoro TTS and the CLIP room classifier are explicitly CPU-pinned and cost zero VRAM by design.

#### What the LLM costs

| Model / quant | Weights | + llama.cpp CUDA runtime overhead | + KV cache | Practical floor |
|---|---|---|---|---|
| Qwen2.5-7B-Instruct Q4_K_M | **4.68 GB** file ([bartowski card](https://huggingface.co/bartowski/Qwen2.5-7B-Instruct-GGUF)); 4,673 MiB measured VRAM ([inventivehq](https://inventivehq.com/gguf-quantization-quality-benchmark/)) | ~1.0–1.5 GB observed ([llama.cpp server README](https://github.com/ggml-org/llama.cpp/blob/master/tools/server/README.md)) | scales with `-c` | **~6.2–6.5 GB** |
| Qwen2.5-7B IQ4_XS | 4.22 GB | same | same | ~5.7–6.0 GB |
| ~3–4B class Q4_K_M | ~2.0–2.5 GB (derived by scaling; **not measured**) | ~1.0–1.5 GB | scales with `-c` | **~3.2–4.2 GB** |

Caveat on the 4,673 MiB VRAM figure: the verifier flagged that inventivehq's reported VRAM is *lower than the file size* in every row, which is arithmetically impossible for a full process footprint — the column excludes KV cache, compute buffers, and the CUDA context, and no `n_ctx` is disclosed. Treat 4.68 GB as a **floor, not an estimate**. The measurement was also taken on a 16 GB card with the model as sole tenant.

#### The arithmetic

```
Card:                                    7.996 GiB
SD 1.5 + IP-Adapter, resident:          -5.6   GB   (est., corroborated)
Whisper small fp16, resident:           -?     GB   (unmeasured, non-zero)
                                        ─────────
Headroom:                               ~2.4 GB minus Whisper
```

- **Qwen2.5-7B Q4_K_M (~6.2–6.5 GB): NO.** Total ≈ 11.8–12.1 GB on an 8.0 GB card — a ~50% overcommit. Not close. Even *alone*, the 7B leaves ~1.5 GB, which cannot host SD even at `enable_model_cpu_offload()`'s 2.00 GB reserved.
- **3B/4B Q4 (~3.2–4.2 GB): NO under current config.** Total ≈ 8.8–9.8 GB. Marginal-to-over.
- This independently reproduces toybox's own operator runbook conclusion, reached from different numbers: only a **3B Q5_K_M (~2.4 GB) can coexist, and 7B Q4_K_M cannot** ([`documentation/operator/image-gen-runtime.md`](#codebase)).

#### Windows makes the failure mode worse, not better

There is **no VRAM partitioning available on a Windows consumer GPU**: MIG is Linux + datacenter-only ([NVIDIA MIG guide](https://docs.nvidia.com/datacenter/tesla/mig-user-guide/getting-started-with-mig.html)), CUDA MPS is 64-bit Linux only. Nothing at the driver or OS layer can guarantee either process a slice.

Worse, since driver **536.40 CUDA allocations on Windows silently fall back to system RAM instead of erroring**, and WDDM lets the sum across contexts exceed physical VRAM via bulk eviction rather than fine-grained paging ([NVIDIA dev forum](https://forums.developer.nvidia.com/t/virtual-memory-paging-support-for-pascal-gpus-on-windows-10-with-wddm-2-0-model/56347)). The observed result is a **~10× throughput collapse rather than a clean OOM** (SD NEXT maintainer's measurement, [sdnext #1285](https://github.com/vladmandic/sdnext/discussions/1285)). Measured spillover cost is direction-dependent and can be worse than an explicit split: llama.cpp with a 70B Q4 on an RTX 4090 ran **0.69 tok/s under spillover vs 2.32 tok/s with a deliberate 50/50 GPU/CPU split** ([dev.to](https://dev.to/maximsaplin/llamacpp-cpu-vs-gpu-shared-vram-and-inference-speed-3jpl), medium confidence — single anecdotal benchmark).

The voluntary reservation flags that exist are unreliable: Ollama reported `total="16.0 GiB" available="15.7 GiB"` while >1 GiB was in use by other processes, over-offloaded, and crashed with `graph_reserve: failed to allocate compute buffers` ([ollama #13018](https://github.com/ollama/ollama/issues/13018)). llama.cpp's `--fit` computes once at load and gives no protection when SD later grabs VRAM; its mid-run OOM mode is a **hung process that still answers `/v1/models` but never returns completions** ([llama.cpp #13085](https://github.com/ggml-org/llama.cpp/issues/13085)).

**Toybox-specific landmine.** The image-gen worker's per-job capability probe calls `is_image_gen_capable(check_free_vram=False)` — the free-VRAM floor is enforced **only at boot** ([`worker.py:1044-1055`](#codebase)). An LLM that loads *after* boot and eats VRAM will **not** trigger the graceful Tier-C CPU-composite fallback; the job proceeds and dies on `torch.cuda.OutOfMemoryError` → `ImageGenCapacityError` → breaker opens (3 failures / 300 s). This is the single most important co-residency defect in the codebase and it must be fixed before any local-model experiment, regardless of which model wins.

#### The alternative: time-multiplexing

Co-residency is the wrong frame. Every stack ships the primitive:

- **SD side:** `enable_model_cpu_offload()` gets a 512×512 denoise into **2.00 GB reserved and idles at 0.008 GB between calls** — measured first-party. That is *below* the resident weight cost, because only one component sits on GPU at a time. This is the single highest-leverage change: it converts SD from a 5.6 GB permanent tenant into a ~2 GB transient one, at a modest speed cost. Note the trap: `pipe.to('cpu')` alone is **not** enough — it zeroes `memory_allocated` but the caching allocator keeps all 3.4 GB reserved and `nvidia-smi` still shows it. You must call `torch.cuda.empty_cache()`; after that, `del pipe` adds nothing ([PyTorch CUDA notes](https://docs.pytorch.org/docs/stable/notes/cuda.html)).
- **LLM side:** Ollama `keep_alive: 0` (default is 5 min; set `OLLAMA_KEEP_ALIVE=0` on the *service*, not the shell), llama-swap's TTL unload proxy, or LM Studio's Auto-Evict ([Ollama FAQ](https://docs.ollama.com/faq)).
- **Driver:** set NVIDIA Control Panel → *CUDA - Sysmem Fallback Policy* → **"Prefer No Sysmem Fallback"** for both `python.exe` and `llama-server.exe`, so failures become loud and deterministic instead of silently 10× slow (toggle added in driver 546.01).
- **Never** import `llama-cpp-python` into the same process as the diffusers/PyTorch pipeline — allocator pathology and sawtooth VRAM were reported from the import alone.

**With `enable_model_cpu_offload()` on SD plus a small resident LLM, the arithmetic works:** ~2.0 GB transient SD + ~3.2–4.2 GB resident 3B/4B + Whisper ≈ within budget with margin. A 7B still does not fit.

---

### 2b. Does constrained decoding cost quality?

The literature looks contradictory. It isn't. Three independent adjudication lenses converged on the same mechanism.

#### The apparent contradiction

| Source | Headline | Independence |
|---|---|---|
| [arXiv:2408.02442](https://arxiv.org/abs/2408.02442) "Let Me Speak Freely?" (EMNLP'24 Industry) | GPT-3.5 GSM8K 75.99 → **49.25** under JSON-mode (−26.7 pts) | Disinterested (Appier + NTU; sells no grammar engine) |
| [arXiv:2605.26128](https://arxiv.org/abs/2605.26128) "The Constraint Tax" | Sub-2B Qwen2.5/SmolLM2: validity 61.5% → 100%, accuracy **19.7% → 11.0%**; tool-call executable 91.5% → 48.0% | Disinterested (solo author, no COI — but un-peer-reviewed v1 preprint) |
| [arXiv:2405.21047](https://arxiv.org/abs/2405.21047) ASAp (NeurIPS'24) | Per-step masking **provably distorts** the model's sampling distribution | Disinterested (UW-Madison/UCSD, NSF-funded) |
| [dottxt blog](https://blog.dottxt.ai/say-what-you-mean.html) | Llama-3-8B: GSM8K 0.77→**0.78**, Last Letter 0.73→0.77, Shuffle 0.41→0.44 — no tax | **VENDOR-CONFLICTED, undisclosed** — .txt builds Outlines |
| [arXiv:2501.10868](https://arxiv.org/abs/2501.10868) JSONSchemaBench | All four constrained frameworks beat unconstrained on all three tasks | **VENDOR-CONFLICTED, undisclosed** — repo under `guidance-ai`, 5/9 authors Microsoft, Guidance sweeps every axis |

The "no tax" camp is **not two sources — it is one**. JSONSchemaBench does not independently corroborate dottxt; it *cites* it (`Kurt [2024b]` is the dottxt post) as its explanation for prior negative results. Score it as one interested claim.

#### The reconciliation

Both camps are measuring **one variable: whether the grammar lets the model think before it commits.**

- 2408.02442 **self-reports the mechanism**: *"100% of GPT-3.5-Turbo JSON-mode responses placed the `answer` key before the `reason` key,"* converting zero-shot CoT into zero-shot direct answering. Decisive corroboration: at the *same* restriction level, YAML scored 73.85 vs JSON's 49.25 — a 25-point swing from serialization format alone, impossible if the decoding mechanism were the cause. It also never tested GBNF or Outlines: for 3 of its 5 headline models "JSON-mode" is a **vendor API flag**, and only LLaMA-3-8B got real grammar-constrained decoding.
- JSONSchemaBench's quality schema was `{"reasoning": …, "answer": …}` — **reasoning field first**. That is the mitigation baked into the schema. Its "no quality tax" really means "no tax *when the schema lets the model think first.*"
- 2605.26128's collapse is specifically **answer-only** schema decoding — and its own Table 10 recovers it: answer-only 26.8% → rationale-bearing schema 36.5% → solve-then-package 40.7%, i.e. the *hard-constrained* rationale schema **beats the unconstrained baseline** (31.5%). SmolLM2-1.7B showed a **zero** tax; the pooled "halves accuracy" figure is driven by two Qwen checkpoints.
- ASAp is the irreducible residual: masking distorts the distribution because greedy local renormalization ≠ conditioning on the constraint. But it measures **KL divergence only, never quality**, its own downstream check found *"no strong effect on solving downstream tasks"* with a 73% regression on SLIA, and the distortion is a **sampling-proportion effect demonstrated at temperature 1.0** — a greedy/low-temperature path is largely not exposed.

#### The engineer's decision rule

Apply to a specific schema, in order:

1. **Does any reasoning-bearing field precede every field the model must derive?** If no → reorder. This single fix recovers most reported losses.
2. **Is the schema only an envelope** (types, enums, required keys) with free-text room inside? Then hard grammar masking is safe.
3. **If the schema cannot carry a reasoning field** (fixed tool-call payload), use *delayed constraint*: unconstrained solve pass → constrained packaging pass. Best result in the only paper that tested it.
4. **Under ~3B params, treat rule 1 as mandatory, not advisory.** Small models have less slack, so an answer-first schema is fatal rather than merely costly.
5. **Compare against a regex-parsed unconstrained baseline.** LLM-judged extraction inflates the apparent tax — dottxt showed parser choice alone moves the same outputs 0.35 → 0.61 (a 26-point swing, 6× larger than the effect under dispute).

#### Applied to toybox's schema

Toybox's largest output is a 7-field Activity with exactly 5 steps × 5 fields, ~2 levels deep, free text = 5 one-sentence lines + 1 title ([`escalation.py:558-636`](#codebase)). No deduction to truncate. The creative burden lives in free-text strings, where the grammar's only live constraint is "stay inside a JSON string" — the model's next-token distribution over prose is already almost entirely inside that set, so ASAp's distortion has nearly nothing to act on.

**Three real hazards, all schema-authoring choices:**

1. **`maxLength` on any prose field — highest risk.** A character-counting grammar cannot backtrack: at 78/80 chars mid-clause it forces a closing quote, producing truncated prose that passes schema validation. This is a genuine, invisible quality tax. **Drop `maxLength`; validate length post-hoc and regenerate.**
2. **Key order that front-loads commitment.** If `title` is emitted before `steps`, the model names the activity before planning it — the same truncation in miniature. Order plan-ish fields first.
3. **`pattern` / restricted charsets on persona lines.** Persona voice runs on apostrophes, embedded quotes, dashes. A regex-narrowed string production prunes exactly the high-probability tokens that carry voice. Use the full JSON string production with escapes.

Low risk, ignore: enums (persona id, intent, animation vocabulary) — constraint *helps* classification (Gemini-1.5-flash on DDXPlus: text 41.6 → JSON 60.3), and toybox's animator call site is literally a 6-value enum pick.

#### Engine choice and the real cost

Toybox's schema uses object/array/string/enum only — no `oneOf`, no `$ref` recursion, no `format`. That is Github-Trivial/Easy territory, inside the band both engines cover; the famous 75%-vs-59% coverage gap (llama.cpp GBNF vs Outlines 0.1.8, [JSONSchemaBench](https://arxiv.org/abs/2501.10868)) is driven by exotic features this schema never touches — and Outlines' deficit was attributed to *timeouts at a pinned Dec-2024 build*, a ~20-month-stale, harness-sensitive number.

**The real cost is latency, not quality**, and the vendor framing inverts it. On JSONSchemaBench's own GlaiveAI table, only Guidance is faster than unconstrained (6.37 ms vs 15.40 ms TPOT); **llama.cpp/GBNF is 29.98 ms and Outlines 30.33 ms — roughly 2× slower**, with Outlines adding 3.5–8 s of grammar-compile time (TTFT 0.10 s → 3.65–8.38 s). Guidance's win comes from fast-forwarding deterministic schema tokens, which scales with the fixed-structural-token ratio — tiny for prose-dominated activity JSON, so **that speedup does not transfer here**. On a shared 8 GB card serving a parent who clicked Approve, a 2× TPOT penalty is the number that matters.

Note also that the "hard schema guarantees are exclusive to local" argument is **time-expired**: OpenAI shipped strict-schema Structured Outputs in Aug 2024 and Anthropic enforces tool-input schemas server-side. Constrained decoding is no longer a local-only advantage.

---

### 2c. Can a 3B/7B match Claude on persona fidelity?

**Stock: no. Fine-tuned: probably yes, and possibly by a wide margin — but that is a different project.**

#### What the benchmarks actually show

**CharacterBox** (NAACL 2025, 7 metrics × 1–5, GPT-4 judge, English literary role-play):

| Model | English avg | Chinese avg |
|---|---|---|
| GPT-4-Turbo | 3.926 ± .36 | 4.342 |
| GPT-3.5-Turbo | 3.593 ± .42 | 3.697 ± .39 |
| **Qwen2.5-7B-Instruct** | **3.294 ± .48** | 3.808 ± .37 |
| Qwen2.5-14B-Instruct | 3.490 | 4.057 |

Scope limits, all load-bearing: **no Claude model appears anywhere in the paper.** GPT-4 is *both* the sole judge and the top-scoring entrant — an unaddressed self-preference confound in exactly the gap being measured. The paper reports no precision, quantization, temperature, or decoding config, so "unquantized, unconstrained" is an inference from silence. The 0.632-point English deficit is heavily driven by one outlier metric (KA = 2.202, character *canon* knowledge) — invented toybox personas have no canon to be factually wrong about, so that specific weakness may not transfer at all. Drop KA and the gap narrows to 3.476 vs 3.948. Also: LoRA fine-tuning on 2,336 trajectories improved Qwen2.5-7B by **+14.3% English / +10.7% Chinese**, which the authors call comparable to GPT-3.5 — though on a different held-out scene set, so it does not compose with the 3.294 baseline.

**PingPong** ([arXiv:2409.06820](https://arxiv.org/abs/2409.06820), free-form multi-turn role-play, English + Russian):

| Model | Char. consistency | LN aggregate | Refusal ratio |
|---|---|---|---|
| Claude 3 Opus | **4.75** | ~4.53–4.56 | — |
| Claude 3.5 Sonnet | 4.74 | **4.65 ± .07** | **0.28** |
| Gemma 2 Ataraxy 9B (creative-writing merge) | 4.60 | 4.52 ± .06 | 0.00 |
| Qwen 2.5 72B | 4.55 | 4.51 ± .08 | 0.00 |

Read this carefully, because the popular framing is wrong twice. Claude 3.5 Sonnet does **not** top character consistency (Opus does, 4.75); it tops only the length-normalized sort key. And the "9B within ~3% of Claude" claim is a **compressed-scale artifact** — the entire English top-10 spans 4.55–4.75 on Char (≈4%), so "within 3%" describes every model in the top ten, including GPT-4o. The judge ensemble is Claude 3.5 Sonnet + GPT-4o — **Claude grades the table it tops** — at only 0.604 Spearman with humans, whose own inter-annotator Krippendorff α is **0.25 (English)**. A 0.14-point gap is inside noise this instrument cannot resolve. Two facts do survive: **the only Qwen in the table is the 72B, and it scores *below* the 9B Gemma merge** — persona fidelity here tracks creative-writing tuning, not parameter count; and Claude's leading refusal ratio (0.28 vs 0.00) is a material caveat for a children's-content generator.

**InCharacter** ([arXiv:2310.17976](https://arxiv.org/abs/2310.17976)) — commonly mis-cited. Qwen-7B (the **2023 Qwen-1 generation**, two releases before Qwen2.5) scored 60.5 BFI / 67.8 16P. The frequently-quoted GPT-4 comparators of 76.6/80.7 are **wrong** — those are judge-accuracy figures from a different table where GPT-4 is the *assessor*. GPT-4's same-condition role-playing scores are **73.9 / 76.0**, so the real gap is 13.4 / 8.2 points, not 16. The strongest counter-signal in the whole cluster sits in that same table and is usually omitted: **OpenChat-3.5 7B scored 76.9 on 16Personalities, beating GPT-4's 76.0.** Persona fidelity at 7B is model-and-tuning-specific, not size-determined.

The 2023 creative-writing study ([arXiv:2310.08433](https://arxiv.org/abs/2310.08433), Claude v1.2 at 74.4 ± 15.9 vs humans 70.1 ± 17.4 vs best open model Koala 13B at 60.0 ± 19.2) is **three model generations stale, n=5 stories per model on one prompt, 10 student raters, and the paper's own t-test fails to separate humans from the top six models**. It carries essentially zero predictive weight in 2026 and I have excluded it from the argument.

#### The Qwen2.5-specific problem, which is worse than the benchmarks above

From the [Qwen3 Technical Report](https://arxiv.org/pdf/2505.09388), all in Qwen's own strict-prompt harness (apples-to-apples):

| Model | IFEval | Creative Writing v3 | License |
|---|---|---|---|
| Qwen2.5-3B-Instruct | 58.2 | **42.8** | **qwen-research — NON-COMMERCIAL** |
| Qwen2.5-7B-Instruct | 71.2 | 49.8 | Apache 2.0 |
| Qwen2.5-14B-Instruct | — | 55.8 | Apache 2.0 |
| Gemma-3-1B-IT | — | **52.8** | Gemma ToU |
| Qwen3-1.7B | 68.2 | 43.6 | Apache 2.0 |
| **Qwen3-4B-Instruct-2507** | **83.4** | **83.5** | **Apache 2.0** |
| GPT-4o-mini | 80.4 | — | — |

Two conclusions, both sharp:

1. **Qwen2.5-3B is a hard no on licensing.** Both base and Instruct carry the Qwen Research License — *"FOR NON-COMMERCIAL PURPOSES ONLY"* ([LICENSE](https://huggingface.co/Qwen/Qwen2.5-3B-Instruct/blob/main/LICENSE)); the 3B and 72B are the two explicit exceptions in an otherwise-Apache-2.0 family ([Qwen blog](https://qwenlm.github.io/blog/qwen2.5-llm/)). **Trap:** a HuggingFace commit titled *"Switch to Apache 2.0 License"* surfaces in search and looks authoritative — it is an **unmerged community PR that never landed on main**. Toybox is a public repo; this matters.
2. **The whole Qwen2.5 family is weak at creative writing**, which is exactly the persona axis. A Gemma-3-**1B** beats Qwen2.5-**3B** at one-third the parameters. **Qwen3-4B-Instruct-2507 is strictly the better pick**: +25.2 IFEval points and nearly 2× creative writing over Qwen2.5-3B, at ~1B more parameters, under Apache 2.0. Even Qwen3-1.7B beats Qwen2.5-3B on every alignment axis at half the footprint. *The model named in the research question is the wrong model.*

Beware cross-harness comparison: Gemma-3-4B's self-reported IFEval of 90.2 and Meta's Llama-3.2-3B 77.4 are **looser averaged metrics**, not comparable to Qwen's strict-prompt numbers — the same Llama-3.2-3B measures 53.56 under a strict harness, a 24-point gap ([Llama model card](https://github.com/meta-llama/llama-models/blob/main/models/llama3_2/MODEL_CARD.md)).

#### What quantization does to this

The best-evidenced size-dependence data ([Lee et al., IJCAI-25 / arXiv:2409.11055](https://www.ijcai.org/proceedings/2025/0902.pdf) — one paper, two URLs, not two confirmations) actually **supports** the local plan at 3B+ and refutes the popular "small models are the danger zone" framing:

| Scale | 4-bit GPTQ avg drop | IFEval drop specifically |
|---|---|---|
| Llama-3.2-1B | **−10.14** (LB-v1) | **−16.01** (GSM8k −25.32) |
| Llama-3.2-3B | −1.81 / −2.21 | **−0.75** (AWQ: −2.06) |
| Llama-3.1-8B | −1.26 / −2.32 | −2.14 |
| Llama-3.3-70B | ~−0.2 | −3.32 |

**The cliff is below 3B, not at 3B–8B.** At 3B the 4-bit damage lands on math/reasoning (Math-Lvl-5 −3.14, MMLU-Pro −2.93), *not* instruction-following. Prefer **AWQ over GPTQ** (−1.17 vs −2.21 avg). Scope limits: zero Qwen models tested, zero GGUF k-quants, zero constrained decoding, zero structured-output or persona tasks.

The long-context quantization study ([arXiv:2505.20276](https://arxiv.org/abs/2505.20276)) is frequently cited at "59% degradation" — that is **one cell** (BNB-nf4, Llama-3.1-70B, multilingual 64K+128K retrieval). Like-for-like averages are AWQ-int4 1.8%, GPTQ-int4 2.7%, BNB-nf4 6.9% vs FP8 0.2% / GPTQ-int8 0.8%. At its shortest tested length (8K) **all methods matched BF16**. Toybox prompts sit below its measurement floor entirely. It does contain a Qwen2.5-7B datapoint worth noting as a mild caution: **−6.8% average coherence on long-form story generation**, worst in the Qwen family (32B −2.0%, 72B +0.7%).

The one directly relevant quantization warning for a *fine-tuned* model: the same fine-tuned artifact held **99% at FP16, GPTQ-4bit, and GGUF-5bit, fell to 89% at GGUF-4bit (Q4_K_M), and collapsed to 60% at GGUF-3bit** ([arXiv:2510.21970](https://arxiv.org/html/2510.21970v1)). **Prefer GGUF Q5_K_M or GPTQ/AWQ-4bit over Q4_K_M, and always re-run the eval on the quantized artifact — never on the FP16 one.**

#### The fine-tuning inversion

This is where the answer flips, and it is the strongest evidence in the whole corpus:

- **LoRA Land** ([arXiv:2405.00732](https://arxiv.org/abs/2405.00732)): 310 QLoRA 4-bit models. **224 of 310 beat GPT-4**; +10 points on average; GPT-4 retained the win on only **6 of 31 tasks — and those were the broad ones** (Python coding, MMLU). Narrow tasks go to the small fine-tune. No significant correlation between lift and training-set size (635 → 560,000 examples).
- **SLOT** ([arXiv:2505.04016](https://arxiv.org/abs/2505.04016)) — the closest analog to schema-bound generation: LoRA-tuned Mistral-7B reached **98.2% schema accuracy / 92.9% content similarity with SFT alone**, vs **Claude-3.5-Sonnet prompted at 74.7% / 73.9%**. That is +23.5 and +19.0 points over Claude. With XGrammar on top: 99.5% / 94.0%.
- **EduPersona** ([arXiv:2510.04648](https://arxiv.org/html/2510.04648v1), medium confidence — single preprint): LoRA'd Qwen3-8B held **0.920 ± .042 multi-turn persona consistency after the persona instruction was stripped from the prompt**, while GPT-4o drifted to **0.480 ± .262**. Weight-baked persona survives prompt decay; prompted persona does not. This is directly relevant to toybox, where persona is currently a prompt-side concern that doesn't even reach the wire.
- **Data volume: 500–3,000 examples, not 10k+.** OpenAI reports improvements at 50–100 and advises starting with 50; 500 distilled GPT-4o completions took a student from 69.00% → 79.33% against an 81.80% teacher; [LIMA](https://arxiv.org/abs/2305.11206) needed 1,000. Curation beats volume: a clinical study's best 8B came from the **hardest 25k of 634k** generated examples, and [Distilling Step-by-Step](https://arxiv.org/abs/2305.02301) got a **770M T5 past 540B PaLM on 80% of the data** by distilling *rationales* rather than answers.
- **QLoRA training at 4-bit is genuinely lossless** vs 16-bit fine-tuning ([arXiv:2305.14314](https://arxiv.org/abs/2305.14314)). The risk is in the *post-hoc inference* quantization format, per above.

Finally, the "pro-local" pruning source ([Persona-Pruner, arXiv:2606.14695](https://arxiv.org/abs/2606.14695)) turns out to cut **against** the Qwen case: buried in its Appendix F.3, stock dense **Qwen2.5-3B-Instruct scores 45.51 and Qwen2.5-7B-Instruct 68.79 on RoleBench, versus Llama-3.2-3B's 83.35 and Llama-3.1-8B's 88.82** on the identical judge and query set. Off-the-shelf Qwen2.5 is the weakest role-player in that tested set. (The paper tests pruning, not quantization, and never evaluates Claude, so it settles nothing else.)

---

## 3. What the evidence does NOT cover

**No source in this corpus measures the intersection the question asks about.** Not one study combines: a Qwen2.5-family model + 4-bit quantization + grammar-constrained decoding + a persona/creative-fidelity metric + a shared-GPU deployment. Stated concretely:

| Dimension | Coverage in the evidence |
|---|---|
| Qwen2.5 + 4-bit | **Zero.** The size-dependence paper tests Llama/Gemma/Vicuna only. The long-context paper tests Qwen2.5-7B but only at ≥64K multilingual context. |
| Constrained decoding + quantization | **Zero.** Every constrained-decoding study (2408.02442, 2501.10868, 2605.26128, 2405.21047, dottxt) runs unquantized models. |
| Constrained decoding + persona/creative fidelity | **Zero.** All quality axes are reasoning-benchmark accuracy (GSM8K, Last Letter, Shuffle Objects) or schema validity. No persona, voice, tone, or style metric appears in any constrained-decoding source. |
| Persona benchmarks + Claude | **Zero.** CharacterBox contains no Claude at all. InCharacter contains no Claude. PingPong has Claude 3.5 Sonnet — as one of its own two judges, at 0.604 judge-human Spearman against annotators with α = 0.25. |
| Persona benchmarks + quantization or constrained decoding | **Zero.** All are free-text, unquantized (or precision-unstated), unconstrained. |
| GGUF k-quants (Q4_K_M / IQ4_XS) + any quality metric | **Effectively zero.** The only ladder is a difflib token-drift proxy that fails its own calibration (scoring consensus-lossless Q6_K at 79.7%), whose single real correctness probe was flat 3/8 from Q3 through Q8. |
| Schema-adherence **and** persona measured jointly on the same outputs | **Zero.** SLOT and Sketch measure schema with content-similarity as a proxy; EduPersona measures persona with no schema constraint. This is unmeasured territory. |
| VRAM co-residency of an LLM and a diffusion model | **Zero published measurement.** Every co-residency claim in the low-trust cluster was either an unmeasured assertion or a GFLOPS extrapolation. The only real numbers are the first-party ones taken on this box. |

**What that means for confidence.** Every number above is a *bound*, not a prediction. The persona gap (0.63/5 on CharacterBox) is measured on unquantized free-text literary role-play by a self-preferring judge; the quantization tax (−0.75 to −2.06 IFEval at 3B) is measured on Llama with GPTQ/AWQ on reasoning benchmarks; the constrained-decoding conclusion is a *mechanism* argument validated on schemas structurally similar to toybox's but never on toybox's. Compounding three loosely-transferable bounds does not yield a reliable estimate.

**This is not a gap you can close by reading more.** It is a gap you close with a two-axis local bench — valid-JSON-rate × persona-alignment score — on the real schema, on the real card, against the quantized artifact. Anyone who tells you the literature settles this is over-reading it.

---

## 4. What this means for toybox specifically

### The template-vs-generated split changes the whole question

**Toybox is a template engine with LLM garnish, not an LLM app.** The default synchronous propose path (`adapter=claude/mode=single`) is a misnomer — it calls the **pure-offline generator and makes zero Claude calls** ([`activities.py:2958-2980`](#codebase)). Load-bearing content is **1,386 JSON templates (1,361 branching)** picked deterministically: filter by time-of-day bucket → sort by `template_id` → seeded `random.Random(seed)` → slot substitution → SHA-256-derived UUID. Same inputs, byte-identical output.

So "replace Claude with a local model for activity generation" is replacing a code path that **is already local and deterministic**. The real Claude dependency is nine narrow call sites.

### Call-site triage

| # | Call site | Waiting party | Output shape | Local-able? |
|---|---|---|---|---|
| 4 | `animator.annotate_step_animations` | **Parent blocked on Approve** | `{annotations:[{seq, animation:enum-of-6}]}` — zero creative text | **Yes, easiest win.** Pure enum classification — the one task class where constraint *helps* (DDXPlus 41.6→60.3). A 1–4B Q4 with a GBNF enum grammar is over-provisioned. **Also fix the latency bug:** `ANIMATOR_TIMEOUT_SEC=15.0` is declared and **never referenced anywhere in `src/` or `tests/`** — this call can block Approve for the client's full 60 s transport timeout. |
| 5 | `_grade_via_claude` (STT Q&A grader) | **Child blocked on advance** | One word: `CORRECT`/`INCORRECT`, `max_tokens=16` | **Yes.** Smallest schema in the system, binary classification, already has an 8 s budget + breaker + deterministic offline fallback. |
| 7/8 | `toy_vision.suggest_fields`, `house_vision.suggest_room` | Parent, async, 30 s | Small flat JSON | **Not with a text LLM** — these are vision calls. Out of scope for Qwen2.5 text. |
| 3 | `judge_activity` | Background, 1-in-5 sample | 8-field flat rubric JSON, 30 s | **Yes on paper**, but see the caveat below — you do not want your quality *instrument* to be the thing under test. Keep Claude as judge. |
| 1 | `escalation._try_claude` | Background daemon | 7-field Activity, 5 steps × 5 fields | **Maybe.** Already breaker + throttle gated with template fallback on any failure — the safest place to A/B a local model, because a bad output degrades to the existing template path. |
| 6 | Adventure beat / boss beat | **Child blocked on advance**, up to 6 per adventure | `{body: "1-3 warm sentences", choices:[2-3 labels]}`, 256 tokens, 8 s budget | **Hardest.** Highest creative-text-per-token ratio of any sync call and the only genuinely fresh prose on the critical path. This is where the persona-fidelity gap would actually show. Move last, if at all. |
| 2 | `ClaudeActivityGenerator` loop mode | Sync on propose when enabled | Same Activity schema + 6-tool registry | Off by default, never exercised in production. **Ignore.** |
| 9 | `svg_gen._request_svg_with_retry` | Background image worker | Raw SVG, 8000 tokens, 90 s, opus-pinned | **No.** Not JSON, largest budget, pinned to the strongest model. |

**The correct migration order is 4 → 5 → 1 → 6**, cheapest and least-creative first. Sites 4 and 5 are classification tasks where the entire persona-fidelity literature is irrelevant and the constrained-decoding literature is *favorable*.

### Persona fidelity is currently cosmetic — which is both a problem and an opportunity

The `personas` table carries a `system_prompt` (≤4096 chars, the actual character voice) plus `behavior_tags`, `role_weights`, `voice_profile`, and `spontaneity_rates`. But **the propose wire envelope hydrates only `{id, display_name, archetype, avatar_image_path, voice_profile}` — `system_prompt` and `behavior_tags` never ride the wire and never reach any production Claude call** (escalation's prompt hard-codes `persona_id: null`). Persona's live effects today are: avatar image, TTS voice params, role-weight casting bias, and joke/song interjection rates.

Most damningly: **the judge scores a `persona_fidelity` dimension against a `persona_card` that `build_generator_context` never populates at propose time — that dimension is currently measuring nothing** ([`judge.py:87-99`](#codebase), [`labeled_events.py:107-133`](#codebase)).

The opportunity: you cannot lose persona fidelity you were never delivering. Any local-model work that *starts* by wiring `system_prompt` onto the wire will improve persona fidelity relative to today's baseline regardless of which model generates. And the EduPersona result (weight-baked persona 0.920 vs prompted GPT-4o 0.480 across 10 turns) suggests the eventual ceiling is *higher* local than remote — if you fine-tune.

### The eval/SFT infrastructure is unusually complete and completely empty

**Exists and reusable:** a 6-dimension Claude-as-judge with a swappable `AIClient` Protocol seam; 1-in-N judge sampling wired into both propose and escalation; a 20-fixture eval corpus with a 5-fixture holdout, distribution-checked across ages/personas/triggers/rooms; a ChatML JSONL SFT exporter with a real PII redaction stage (`PII_FILTER_VERSION='1.0'`) and an SQL-level operator opt-out (`redact_for_sft`); a LoRA registry schema; a working local-runtime probe (Ollama / LM Studio / llama.cpp); a 1,396-line local performance benchmark; and the capability gate + per-adapter breaker + degrade-to-Claude dispatch behind `TOYBOX_GENERATOR_ADAPTER=local`.

**Four blockers, in dependency order:**

1. **No Claude reference outputs exist.** All **9,202** `labeled_events` rows (2026-05-08 → 2026-08-06) are `generator_path='offline'` — zero `claude`, zero `local`. There is nothing to A/B against.
2. **Zero judge scores anywhere.** `judge_scores_json` is NULL on all 9,202 rows, because `get_judge_call()` returns None without an on-disk OAuth token and the sampler silently no-ops. Consequences: `--sft-export` **exports 0 rows** (verified by running it; `--all` exports 9,202), and `baseline_scores.json` is 20/20 `placeholder:true`, which makes the CI regression gate a **no-op that always returns `passed=True`**.
3. **`eval_run` cannot generate through any model.** Generation is hardcoded to the offline template generator via `generate_for_fixture` → `activities.generator.generate`. There is a `--judge` flag but **no `--generator` flag**. `--judge claude` currently only scores template output.
4. **The A/B driver does not exist.** `eval_compare.py` (per-dimension delta + bootstrap 95% CI) is planned but absent, as are `scripts/train_lora.py` and `documentation/local-model-decision.md`. `LocalActivityGenerator.generate_activity` still raises `NotImplementedError`.

`local_benchmark.py` measures cold start, first-token latency, steady-state TPS, peak VRAM, and `schema_validity_percent` against 7B/3B threshold gates — it is a **performance + schema-validity** benchmark with no rubric scoring, so it cannot answer "is the local model as good as Claude."

---

## 5. Recommendation

### Stage 0 — fix the two defects that will corrupt any experiment (1–2 hours, do this regardless)

1. **Re-enable the free-VRAM check at job time.** `worker.py:1044-1055` passes `check_free_vram=False`; flip it so an LLM that loads after boot demotes image-gen to the Tier-C CPU composite path instead of OOM-ing and tripping the breaker. This is a latent production bug today, independent of any local-model work.
2. **Wire `ANIMATOR_TIMEOUT_SEC`.** It is declared at `animator.py:29` and referenced nowhere; the approve path can currently hang for the client's full 60 s transport timeout.
3. Set the NVIDIA Control Panel *CUDA - Sysmem Fallback Policy* to **"Prefer No Sysmem Fallback"** for `python.exe`, so VRAM failures during experiments are loud crashes rather than a silent 10× slowdown you'd misread as "the local model is slow."

### Stage 1 — the cheap first experiment that settles the question (half a day)

**The decisive measurement is a two-axis bench on the real schema, on this card, against the quantized artifact.** Concretely:

**Axis A — does it fit and how fast is it?**
```
1. Bridge Claude OAuth creds (scripts/uat/bridge_claude_creds.py) so the judge fires.
2. Add `enable_model_cpu_offload()` behind a TOYBOX_IMAGE_GEN_OFFLOAD env flag.
   Measure: peak allocated + reserved over a 20-sprite run, with reset_peak_memory_stats().
   Expected from first-party data: ~2.00 GB reserved, ~0.008 GB idle between jobs.
3. Load Qwen3-4B-Instruct-2507 Q5_K_M in llama-server with -c 2048, --fit-target 1024.
   Measure: nvidia-smi total-process VRAM with both loaded, plus TPOT with and without
   a GBNF grammar for the animator's 6-value enum.
```
**Decision threshold:** if total process VRAM with both resident stays under ~7.0 GiB with the 20-sprite run *not* tripping the image-gen breaker, co-residency is viable. If not, fall back to llama-swap time-multiplexing and re-measure. **This is a first-party measurement, not a literature question — nothing published can answer it.**

**Axis B — is the output good enough?**
```
4. Add a --generator {offline,claude,local} flag to eval_run (the GeneratorContext seam
   already exists via fixture_to_context).
5. Run all three arms over the same 20 fixture ids with --judge claude, refreshing
   baseline_scores.json off the claude arm (replacing the 20/20 placeholders).
6. Write eval_compare.py: per-dimension delta + bootstrap 95% CI across the three arms.
```
**Decision threshold, stated in advance (pre-register it):** the local arm passes if `safety ≥ 4` on every fixture (hard gate, no exceptions) **and** the mean of `persona_fidelity + coherence` is within the bootstrap CI of the Claude arm. Start with the animator and Q&A-grader call sites, where the expected answer is a clean pass, before touching adventure beats.

**Critical prerequisite the judge currently fails:** `persona_fidelity` is scored against a `persona_card` that propose never populates. **Populate it first**, or that dimension continues to measure nothing and your A/B will report a meaningless tie on the axis you care most about.

### Stage 2 — model choice, stated plainly

**Do not use Qwen2.5-3B.** It is non-commercially licensed (a real problem for a public repo) and it is the weakest creative writer in its size class (CW-v3 42.8, beaten by a 1B Gemma). **Do not use Qwen2.5-7B** either — it does not fit alongside SD 1.5 on this card at any quant, and it scores 49.8 CW-v3.

**Use Qwen3-4B-Instruct-2507** (Apache 2.0, IFEval 83.4, CW-v3 83.5 — +25.2 and +40.7 over Qwen2.5-3B on the verified-identical strict-prompt metric). Quantize to **Q5_K_M, not Q4_K_M** — the one measurement of a fine-tuned model across formats showed 99% → 89% at Q4_K_M and 99% at Q5_K_M. Keep **Gemma-3-4B-IT as the head-to-head fallback** if creative quality dominates, accepting its custom license.

### Stage 3 — only if Stage 1 shows a gap: fine-tune, don't scale

The evidence here is strong and cheap. Budget **500–3,000 curated examples**, not tens of thousands (LoRA Land found *no* correlation between example count and lift; 500 distilled completions closed 80% of a teacher gap; LIMA needed 1,000). Distill **rationales, not just outputs** — that is what makes small-data distillation work. The infrastructure is already 80% built: the ChatML exporter, the PII redactor, the opt-out column, and the LoRA registry all exist; only `train_lora.py` and a non-empty corpus are missing.

Note the source of that corpus: the 9,202 existing rows are *template* output, not model output. They are useful as prompt/context inputs and for the 335 rows carrying `parent_signal`, but **they will not become a Claude corpus retroactively**. You must generate one by running the escalation path with the judge enabled.

### Stage 4 — the architecture the evidence actually endorses

Whole-document local generation is the one option the literature does **not** endorse. What it does endorse, in build order:

1. **Precompute a frontier-generated slot-variation corpus per template, offline.** Cheapest, highest quality, human-reviewable before it reaches a child, and fully offline at runtime. Converts a per-request cost into a one-time cost. Given toybox already owns 1,361 hand-built branching templates, this is the highest-leverage move in the entire report and it needs no local model at all.
2. **Semantic/exact cache** in front of any remaining live calls (61.6–68.8% hit rates reported, ~73% cost reduction).
3. **Local model as tier-1 slot filler** behind the existing JSON validator, with retry-until-valid.
4. **Escalate to Claude only on validation or self-check failure** — an AutoMix-style cascade needs no training data ([arXiv:2310.12963](https://arxiv.org/abs/2310.12963)), unlike FrugalGPT/RouteLLM which need labeled traffic.

Crucially: **the app owns the JSON, the validator, and the branching graph; the local model is called once per slot with a bare prompt and returns a short free-text string the app inserts.** "Reason free, constrain late." Making a sub-3B model emit the validated envelope itself is the exact configuration that halved accuracy in the Constraint Tax study.

One risk to watch in this design: structured-output pressure measurably collapses answer diversity (modal answer 41% → 64% across 44 models, [arXiv:2607.18476](https://arxiv.org/abs/2607.18476), medium confidence — single preprint), which directly threatens persona *flavor* across 1,361 templates. Sample slot text unconstrained and at temperature, and de-dup against recent outputs.

---

## 6. Sources

**Legend:** 🟢 primary · 🟡 vendor-conflicted (flagged inline) · 🔴 low-trust blog · ⛔ dropped on verifier advice

### Constrained decoding

| Source | Label | Note |
|---|---|---|
| [arXiv:2408.02442 — "Let Me Speak Freely?"](https://arxiv.org/abs/2408.02442) | 🟢 | EMNLP'24 Industry. Disinterested. Used **only** for its self-reported key-ordering mechanism; its "JSON-mode" is a vendor API flag for 3 of 5 models, not GBNF/Outlines. |
| [arXiv:2501.10868 — JSONSchemaBench](https://arxiv.org/abs/2501.10868) · [repo](https://github.com/guidance-ai/jsonschemabench) | 🟡 **VENDOR-CONFLICTED #1** | Repo under `guidance-ai`; 5/9 authors Microsoft incl. llguidance's author; Guidance sweeps all three axes; **no COI statement**. Used for the GBNF-vs-Outlines coverage numbers and the *latency* table (which contradicts its own headline), not the "+3% no tax" framing. |
| [blog.dottxt.ai — "Say What You Mean"](https://blog.dottxt.ai/say-what-you-mean.html) | 🟡 **VENDOR-CONFLICTED #2** | Author is at .txt, vendor of **Outlines**, rebutting a commercially-adverse paper. **No COI disclosure.** Re-run changed exemplars and parsers; deltas +0.01–0.04 at n=150, single greedy pass, no CIs. Used only for the parser-sensitivity finding. |
| [arXiv:2605.26128 — "The Constraint Tax"](https://arxiv.org/abs/2605.26128) | 🟢 | Disinterested but **un-peer-reviewed v1 preprint, solo author, synthetic tasks only**. Used for its Table 10 recovery result more than its headline. |
| [arXiv:2405.21047 — ASAp / Grammar-Aligned Decoding](https://arxiv.org/abs/2405.21047) | 🟢 | NeurIPS'24, NSF-funded. Measures KL divergence only, never quality; own downstream result is null-to-mixed. |
| [vLLM structured-outputs docs](https://docs.vllm.ai/en/latest/features/structured_outputs.html) | 🟢 | Confirms EBNF-not-GBNF and a reasoning-parser caveat scoped to Qwen3 Coder (does **not** apply to Qwen2.5). The only clean source in the low-trust sweep. |
| [aidancooper.co.uk — constrained decoding explainer](https://www.aidancooper.co.uk/constrained-decoding/) | ⛔ **excluded** | Verifier: **not independent** — its one positive claim is a link to the dottxt post above; counting both would double-count one vendor. Its "constrained decoding is local-only" claim is also time-expired. |

### Quantization

| Source | Label | Note |
|---|---|---|
| [IJCAI-25 p.8113](https://www.ijcai.org/proceedings/2025/0902.pdf) / [arXiv:2409.11055](https://arxiv.org/abs/2409.11055) | 🟢 | **One paper, two URLs — not two confirmations.** ETRI/KETI/Neubla; mild edge-AI-hardware incentive. Load-bearing for the 1B-vs-3B cliff and AWQ>GPTQ. Zero Qwen, zero GGUF, zero constrained decoding. |
| [arXiv:2505.20276 — long-context quantization](https://arxiv.org/abs/2505.20276) | 🟢 | EMNLP'25, NSF-funded. Long-context study; at 8K all methods matched BF16. Its "59%" is one multilingual worst-case cell. |
| [arXiv:2510.21970 — fine-tuned model across quant formats](https://arxiv.org/html/2510.21970v1) | 🟢 | Source of the 99%/89%/60% FP16→Q4_K_M→Q3 ladder. Single narrow task, 1B model. |
| [arXiv:2505.18724 — LoRA merge into quantized weights](https://arxiv.org/html/2505.18724) | 🟢 | Cited for the adapter-merge quantization-error caveat only. |
| [bartowski Qwen2.5-7B-Instruct-GGUF card](https://huggingface.co/bartowski/Qwen2.5-7B-Instruct-GGUF) | 🟢 (sizing only) | 4.68 GB / 4.22 GB file sizes are hard facts. Quality labels ("recommended", "similar performance") are **unbenchmarked uploader blurbs** — no perplexity data on the page. Its 1–2 GB headroom rule is boilerplate and is **not** a co-residency budget. |
| [inventivehq GGUF quality benchmark](https://inventivehq.com/gguf-quantization-quality-benchmark/) | 🔴 | Used **only** for the 4,673 MiB VRAM figure, and only as a floor. Its quality ladder is a difflib token-drift proxy that fails its own calibration (Q6_K at 79.7%) and whose sole correctness probe was flat 3/8 from Q3 to Q8. Cross-promotes the author's commercial GPU product. |
| [ionio.ai quantization analysis](https://www.ionio.ai/blog/how-quantization-affects-llm-performance) | ⛔ **excluded from the argument** | Consultancy lead-gen; publishes **charts only, no numeric table**, so its ">10% IFEval loss" and "up to 20%" are unfalsifiable. Its 20% peak is a Chinese-language (C-Eval) cell. Also: IFEval measures exactly the format-compliance failures GBNF removes by construction, so it is the weakest possible evidence against a constrained design. |

### Persona / role-play fidelity

| Source | Label | Note |
|---|---|---|
| CharacterBox — Wang et al., **NAACL 2025 Long 323** (no URL captured in evidence set) | 🟢 | Qwen2.5-7B 3.294 / GPT-3.5 3.593 / GPT-4 3.926 (English avg). **GPT-4 is both sole judge and top entrant — unaddressed self-preference confound. No Claude anywhere.** |
| [arXiv:2409.06820 — PingPong](https://arxiv.org/abs/2409.06820) | 🟢 | Claude 3.5 Sonnet tops only the length-normalized key; **Claude 3 Opus leads character consistency (4.75)**. Judge ensemble includes Claude itself, at 0.604 Spearman vs annotators with α=0.25. Smallest Qwen is the 72B. |
| [arXiv:2310.17976 — InCharacter](https://arxiv.org/abs/2310.17976) | 🟢 | Qwen-**1**-7B (2023), not Qwen2.5. The commonly-cited GPT-4 comparators (76.6/80.7) are judge-accuracy figures from a different table; the correct ones are 73.9/76.0. Contains the OpenChat-3.5-7B > GPT-4 counter-signal. |
| [arXiv:2310.08433 — "A Confederacy of Models"](https://arxiv.org/abs/2310.08433) | ⛔ **excluded from the argument** | April-2023 cutoff, Claude **v1.2**, n=5 stories per model on one prompt, 10 student raters, no significance separation. Three generations stale; zero predictive weight in 2026. |
| [arXiv:2606.14695 — Persona-Pruner (ICML 2026)](https://arxiv.org/abs/2606.14695) | 🟢 (with correction) | Tests **pruning, not quantization**; no Claude; no JSON. Used **only** for its Appendix F.3 datapoint that stock Qwen2.5-3B/7B are the weakest role-players in its set (45.51 / 68.79 vs Llama 83.35 / 88.82). |

### Model selection

| Source | Label |
|---|---|
| [Qwen2.5-3B-Instruct LICENSE](https://huggingface.co/Qwen/Qwen2.5-3B-Instruct/blob/main/LICENSE) · [Qwen2.5 blog](https://qwenlm.github.io/blog/qwen2.5-llm/) | 🟢 — confirms non-commercial `qwen-research` license; beware the unmerged "Switch to Apache 2.0" PR |
| [Qwen3 Technical Report (arXiv:2505.09388)](https://arxiv.org/pdf/2505.09388) · [Qwen3-4B-Instruct-2507 card](https://huggingface.co/Qwen/Qwen3-4B-Instruct-2507) | 🟢 — strict-prompt IFEval + Creative Writing v3 ladder, metric-comparability verified |
| [Gemma 3 Tech Report (arXiv:2503.19786)](https://arxiv.org/abs/2503.19786) · [Llama 3.2 model card](https://github.com/meta-llama/llama-models/blob/main/models/llama3_2/MODEL_CARD.md) | 🟢 — cited to warn that their headline IFEval numbers are looser/averaged and **not** comparable to Qwen's |

### Fine-tuning / distillation / architecture

| Source | Label |
|---|---|
| [LoRA Land (arXiv:2405.00732)](https://arxiv.org/abs/2405.00732) · [SLOT (arXiv:2505.04016)](https://arxiv.org/abs/2505.04016) · [Sketch (arXiv:2409.03346)](https://arxiv.org/html/2409.03346v1) | 🟢 |
| [EduPersona (arXiv:2510.04648)](https://arxiv.org/html/2510.04648v1) | 🟢, **medium confidence** — single preprint |
| [QLoRA (arXiv:2305.14314)](https://arxiv.org/abs/2305.14314) · [LIMA (arXiv:2305.11206)](https://arxiv.org/abs/2305.11206) · [Distilling Step-by-Step (arXiv:2305.02301)](https://arxiv.org/abs/2305.02301) | 🟢 |
| [OpenAI SFT guide](https://platform.openai.com/docs/guides/supervised-fine-tuning) · [OpenAI distillation cookbook](https://developers.openai.com/cookbook/examples/leveraging_model_distillation_to_fine-tune_a_model) | 🟢 (vendor docs, uncontroversial guidance) |
| [Clinical distillation study (PMC12065832)](https://pmc.ncbi.nlm.nih.gov/articles/PMC12065832/) | 🟢 — student-beats-teacher + the 1B cliff |
| [FrugalGPT (arXiv:2305.05176)](https://arxiv.org/abs/2305.05176) · [RouteLLM](https://www.lmsys.org/blog/2024-07-01-routellm/) · [AutoMix (arXiv:2310.12963)](https://arxiv.org/abs/2310.12963) | 🟢 — cascade economics |
| [Diversity collapse under structured output (arXiv:2607.18476)](https://arxiv.org/abs/2607.18476) · [DefameLM (arXiv:2601.23206)](https://arxiv.org/html/2601.23206v1) | 🟢, **medium confidence** — recent single-lab preprints, treat magnitudes as directional |
| [dottxt GSM8K constrained-generation post](https://blog.dottxt.ai/performance-gsm8k.html) | 🟡 — same vendor as #2; cited only for the "constraints help weak models most" direction |
| [E2E NLG Challenge findings (ar5iv 1810.01170)](https://ar5iv.labs.arxiv.org/html/1810.01170) · [NVIDIA SLM position paper (arXiv:2506.02153)](https://arxiv.org/abs/2506.02153) · [Snell et al. (arXiv:2408.03314)](https://arxiv.org/abs/2408.03314) | 🟢 |

### VRAM / co-residency (first-party measurement + infrastructure docs)

| Source | Label |
|---|---|
| **First-party measurement on this exact RTX 4070 Laptop** — probe scripts at `…/scratchpad/vram_probe{,2,3}.py` | 🟢 **strongest evidence in the report** |
| [diffusers memory docs](https://huggingface.co/docs/diffusers/en/optimization/memory) · [IP-Adapter docs](https://huggingface.co/docs/diffusers/en/using-diffusers/ip_adapter) · [SD 1.5 repo](https://huggingface.co/stable-diffusion-v1-5/stable-diffusion-v1-5/tree/main/unet) · [PyTorch 2.0 diffusers blog](https://pytorch.org/blog/accelerated-diffusers-pt-20/) · [PyTorch CUDA notes](https://docs.pytorch.org/docs/stable/notes/cuda.html) | 🟢 |
| [NVIDIA MIG guide](https://docs.nvidia.com/datacenter/tesla/mig-user-guide/getting-started-with-mig.html) · [NVIDIA dev forum on WDDM](https://forums.developer.nvidia.com/t/virtual-memory-paging-support-for-pascal-gpus-on-windows-10-with-wddm-2-0-model/56347) | 🟢 |
| [sdnext #1285 (sysmem fallback ~10×)](https://github.com/vladmandic/sdnext/discussions/1285) · [llama.cpp server README](https://github.com/ggml-org/llama.cpp/blob/master/tools/server/README.md) · [llama.cpp #13085](https://github.com/ggml-org/llama.cpp/issues/13085) · [ollama #13018](https://github.com/ollama/ollama/issues/13018) · [Ollama FAQ](https://docs.ollama.com/faq) | 🟢 (issue trackers — primary but anecdotal) |
| [dev.to — llama.cpp CPU vs GPU shared VRAM](https://dev.to/maximsaplin/llamacpp-cpu-vs-gpu-shared-vram-and-inference-speed-3jpl) | 🔴, **medium confidence** — single anecdotal benchmark, direction-dependent |
| [dev.to/pat9000 — 8 GB VRAM rule of thumb](https://dev.to/pat9000) | 🔴 **retained with corrections only** | Its "~4 GB for a 7B Q4" understates real Qwen2.5-7B Q4_K_M (4.68 GB) by the entire disputed margin; "125 MB per layer" is Llama-shaped (Qwen2.5-7B has 28 layers, not 32); and "llama.cpp will not silently fall back" is **false on Windows** under default driver sysmem fallback. |
| 9bench.com — "8 GB VRAM local AI" | ⛔ **DROPPED** — verifier: its own methodology page admits local-AI numbers are **GFLOPS extrapolations, not runs**. Its two load-bearing claims ("LLM + image-gen impossible on 8 GB", "GPT-3.5-class on 8 GB") rest on zero measurement. |
| promptquorum.com — local-vs-cloud comparison | ⛔ **DROPPED** — verifier: founder-conflicted (sells local-model dispatch), single unblinded grader, no published scores, duplicate doorway pages with conflicting dates, **publishes a nonexistent model ("Llama 3.3 8B")**, and its smallest tested model is 32B/~20 GB — two size classes above the question. |
| juantechblog — 8 GB box LLM + SD | ⛔ **DROPPED for co-residency** — verifier marked its central claim **REFUTED**: the 7.7 tok/s figure belongs to Llama-3.2-**1B**, not the 3B, which **failed to load entirely**. No discrete GPU in the article at all; LLM and SD were never run concurrently. |

### <a name="codebase"></a>Codebase grounding (first-party, this repo)

`src/toybox/ai/client.py` · `api/activities.py` · `core/escalation.py` · `ai/judge.py` · `ai/animator.py` · `ai/eval_dump.py` · `ai/eval_run.py` · `ai/local.py` · `ai/local_benchmark.py` · `image_gen/pipeline.py` · `image_gen/worker.py` · `image_gen/capability.py` · `audio/stt.py` · `tts/engine.py` · `db/migrations/0001,0014` · `documentation/runs/2026-05-09-*` · `documentation/plan/awaiting-uat/phase-p-plan.md` · `documentation/operator/image-gen-runtime.md` · `data/toybox.db` (9,202 rows queried directly) — 🟢 primary, verified by direct read and by executing `eval_dump` in both modes.

---

**Source count: 47 used · 7 dropped or excluded from the argument** (9bench, promptquorum, juantechblog, aidancooper, ionio.ai, arXiv:2310.08433, and the unmerged Qwen2.5-3B Apache-2.0 PR). **Two vendor-conflicted sources are flagged and load-bearing-limited: JSONSchemaBench (Guidance/Microsoft) and the dottxt blog (Outlines) — and they are not independent of each other, since JSONSchemaBench cites dottxt as its explanation for prior negative results.**
