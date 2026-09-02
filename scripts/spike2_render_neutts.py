"""Spike 2 / NeuTTS Air arm -- zero-shot voice-clone render CLI.

Runs ONLY inside the isolated Python 3.11 spike venv (never the project .venv):

    .coqui-venv-neutts/Scripts/python.exe scripts/spike2_render_neutts.py \
        --ref  data/storytime/reference-synthetic/ref_synthetic_af_heart.wav \
        --text-file data/storytime/spike2/page.txt \
        --out  data/storytime/spike2/renders/out.wav

The reference TRANSCRIPT is mandatory for NeuTTS (infer() takes it as a 3rd
positional arg with no default). It defaults to <ref>.txt; override with
--ref-text-file.

MEASUREMENT VALIDITY: every missing prerequisite ABORTS with a nonzero exit.
Nothing here silently substitutes a different model, voice, or reference --
a fallback would make the A/B audition unmeasurable.

Prerequisite: HF_TOKEN must be set. Every neuphonic/* repo is `gated: auto`,
so an unauthenticated download fails with huggingface_hub.errors.GatedRepoError
(401). Accepting the terms on the two model pages grants access instantly.
"""

from __future__ import annotations

import argparse
import os
import sys
import time
from pathlib import Path

BACKBONE_REPO = "neuphonic/neutts-air-q4-gguf"
CODEC_REPO = "neuphonic/neucodec"
OUT_SR = 24000  # NeuTTS always emits 24 kHz
REF_MIN_SEC = 3.0
REF_MAX_SEC = 15.0


def die(msg: str) -> "None":
    sys.exit("ABORT: " + msg)


def main() -> int:
    ap = argparse.ArgumentParser(description="NeuTTS Air zero-shot clone render.")
    ap.add_argument("--ref", required=True, help="reference speaker wav")
    ap.add_argument("--text-file", required=True, help="UTF-8 file of text to speak")
    ap.add_argument("--out", required=True, help="output wav path")
    ap.add_argument("--ref-text-file", default=None,
                    help="transcript of --ref (default: <ref>.txt)")
    ap.add_argument("--seed", type=int, default=1234)
    ap.add_argument("--trim-ref-sec", type=float, default=None,
                    help="trim the reference to N leading seconds "
                         "(NeuTTS guidance is a 3-15 s reference)")
    args = ap.parse_args()

    if not os.environ.get("HF_TOKEN"):
        die("HF_TOKEN unset; every neuphonic/* repo is gated:auto and will 401.")

    ref = Path(args.ref)
    out = Path(args.out)
    text_file = Path(args.text_file)
    ref_txt = Path(args.ref_text_file) if args.ref_text_file else ref.with_suffix(".txt")

    for p in (ref, text_file, ref_txt):
        if not p.is_file():
            die("missing required input " + str(p))

    text = text_file.read_text(encoding="utf-8").strip()
    ref_text = ref_txt.read_text(encoding="utf-8").strip()
    if not text:
        die("--text-file is empty: " + str(text_file))
    if not ref_text:
        die("reference transcript is empty: " + str(ref_txt))

    import numpy as np
    import soundfile as sf
    import neutts.phonemizers as _ph

    if not _ph._using_bundled_espeak:
        die("neutts fell back to a system espeak-ng; phonemization would differ "
            "from the wheel-bundled, version-matched library and invalidate the A/B.")

    from neutts import NeuTTS

    ref_use = ref
    info = sf.info(str(ref))
    ref_sec = info.frames / float(info.samplerate)
    if args.trim_ref_sec:
        data, sr = sf.read(str(ref), dtype="float32")
        data = np.asarray(data).reshape(len(data), -1)[:, 0]
        data = data[: int(args.trim_ref_sec * sr)]
        ref_use = out.parent / (ref.stem + "_trim.wav")
        ref_use.parent.mkdir(parents=True, exist_ok=True)
        sf.write(str(ref_use), data, sr)
        ref_sec = len(data) / float(sr)
        print("trimmed reference -> %s (%.2fs)" % (ref_use, ref_sec))
    if not (REF_MIN_SEC <= ref_sec <= REF_MAX_SEC):
        print("WARNING: reference is %.2fs, outside the %.0f-%.0f s guidance; "
              "long references eat the 2048-token context. Consider "
              "--trim-ref-sec 13." % (ref_sec, REF_MIN_SEC, REF_MAX_SEC),
              file=sys.stderr)

    t0 = time.perf_counter()
    tts = NeuTTS(
        backbone_repo=BACKBONE_REPO,
        backbone_device="cpu",
        codec_repo=CODEC_REPO,
        codec_device="cpu",
        seed=args.seed,
    )
    load_sec = time.perf_counter() - t0

    t1 = time.perf_counter()
    codes = tts.encode_reference(ref_use)
    wav = np.asarray(tts.infer(text, codes, ref_text)).reshape(-1)
    render_sec = time.perf_counter() - t1

    if wav.size == 0:
        die("render produced 0 samples")
    peak = float(np.abs(wav).max())
    if peak < 1e-4:
        die("render is silent (peak %.2e) -- a file that exists but is silence "
            "is a FAILED render, not a success." % peak)

    out.parent.mkdir(parents=True, exist_ok=True)
    sf.write(str(out), wav, OUT_SR)
    audio_sec = wav.size / float(OUT_SR)

    print("wrote %s" % out)
    print("MODEL_LOAD_SEC %.2f" % load_sec)
    print("RENDER_SEC %.2f" % render_sec)
    print("AUDIO_SEC %.2f" % audio_sec)
    print("RTF %.3f" % (render_sec / audio_sec))
    print("PEAK %.4f  RMS %.4f  SR %d" % (peak, float(np.sqrt((wav ** 2).mean())), OUT_SR))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
