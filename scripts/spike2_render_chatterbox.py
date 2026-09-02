"""Storytime spike 2: Chatterbox Nano zero-shot voice-clone render (CPU only).

Renders one text file through Chatterbox Nano, cloning the voice in --ref.

Run with the ISOLATED spike venv, never the project .venv:

    .coqui-venv-chatterbox/Scripts/python.exe scripts/spike2_render_chatterbox.py \
        --ref  data/storytime/reference-synthetic/ref_synthetic_af_heart.wav \
        --text-file data/storytime/spike2/page.txt \
        --out  data/storytime/spike2/renders/out.wav

Reference clip constraints (enforced upstream by chatterbox):
  - duration MUST be strictly > 5.0 s
  - any sample rate / channel count (librosa resamples to 24 kHz mono)
  - only the first 10 s conditions the decoder, first 15 s the encoder

Measurement-validity gates (abort, never fall back):
  - torch must be a +cpu build and CUDA must be unavailable
  - model.model_label must be "Nano" (a plain PyPI install silently yields Turbo)
  - model.sr must be 24000

Prints one JSON object of metrics on the last stdout line.
"""

import argparse
import json
import os
import sys
import time

# Point the HF cache at gitignored data/ BEFORE importing chatterbox.
_DEFAULT_HF_HOME = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
    "data", "storytime", "spike2", "hf-cache",
)
os.environ.setdefault("HF_HOME", _DEFAULT_HF_HOME)
os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")


def peak_rss_mb():
    """Peak working set in MB via Win32 GetProcessMemoryInfo. 0.0 if unavailable."""
    try:
        import ctypes
        from ctypes import wintypes

        class PROCESS_MEMORY_COUNTERS(ctypes.Structure):
            _fields_ = [
                ("cb", wintypes.DWORD),
                ("PageFaultCount", wintypes.DWORD),
                ("PeakWorkingSetSize", ctypes.c_size_t),
                ("WorkingSetSize", ctypes.c_size_t),
                ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
                ("QuotaPagedPoolUsage", ctypes.c_size_t),
                ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
                ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
                ("PagefileUsage", ctypes.c_size_t),
                ("PeakPagefileUsage", ctypes.c_size_t),
            ]

        counters = PROCESS_MEMORY_COUNTERS()
        counters.cb = ctypes.sizeof(counters)
        handle = ctypes.windll.kernel32.GetCurrentProcess()
        # psapi.dll is the classic home; modern Windows forwards it to
        # kernel32.K32GetProcessMemoryInfo. Try both before giving up.
        fn = None
        for dll_name, sym in (("psapi", "GetProcessMemoryInfo"),
                              ("kernel32", "K32GetProcessMemoryInfo")):
            try:
                fn = getattr(getattr(ctypes.windll, dll_name), sym)
                break
            except (AttributeError, OSError):
                continue
        if fn is None:
            return 0.0
        fn.argtypes = [wintypes.HANDLE, ctypes.POINTER(PROCESS_MEMORY_COUNTERS),
                       wintypes.DWORD]
        fn.restype = wintypes.BOOL
        if not fn(handle, ctypes.byref(counters), counters.cb):
            return 0.0
        return counters.PeakWorkingSetSize / (1024.0 * 1024.0)
    except Exception:
        return 0.0


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--ref", required=True, help="reference wav to clone (> 5.0 s)")
    ap.add_argument("--text-file", help="UTF-8 file holding the text to speak")
    ap.add_argument("--text", help="inline text (alternative to --text-file)")
    ap.add_argument("--out", required=True, help="output wav path")
    ap.add_argument("--threads", type=int, default=0, help="torch threads (0 = cpu_count)")
    args = ap.parse_args()

    if not args.text_file and not args.text:
        ap.error("one of --text-file or --text is required")

    if args.text_file:
        with open(args.text_file, encoding="utf-8") as fh:
            text = fh.read().strip()
    else:
        text = args.text.strip()
    if not text:
        raise SystemExit("ABORT: empty text")

    if not os.path.isfile(args.ref):
        raise SystemExit("ABORT: reference wav not found: %s" % args.ref)

    # Stale-output guard (spike defect D1). The driver treats "exit 0 and the
    # file is on disk" as a successful render. If a previous run left a wav at
    # --out and this run dies after the model loads, that stale clip would be
    # ingested as this run's render. Remove it BEFORE any work so the only wav
    # that can exist at --out is one this process wrote.
    out_abs = os.path.abspath(args.out)
    if os.path.exists(out_abs):
        os.remove(out_abs)

    import torch
    import torchaudio as ta

    if not torch.__version__.endswith("+cpu"):
        raise SystemExit("ABORT: torch is not a +cpu build: %s" % torch.__version__)
    if torch.cuda.is_available():
        raise SystemExit("ABORT: CUDA is visible; this spike is CPU-only by contract")

    torch.set_num_threads(args.threads or (os.cpu_count() or 8))

    from chatterbox.tts_turbo import ChatterboxTurboTTS

    t0 = time.perf_counter()
    model = ChatterboxTurboTTS.from_pretrained(device="cpu", nano=True)
    load_sec = time.perf_counter() - t0

    # Measurement-validity gate: never audition the wrong variant.
    if getattr(model, "model_label", None) != "Nano":
        raise SystemExit(
            "ABORT: model_label=%r, expected 'Nano'" % getattr(model, "model_label", None)
        )
    if model.sr != 24000:
        raise SystemExit("ABORT: model.sr=%r, expected 24000" % model.sr)

    t1 = time.perf_counter()
    wav = model.generate(text, audio_prompt_path=args.ref)
    render_sec = time.perf_counter() - t1

    out_dir = os.path.dirname(out_abs)
    if out_dir:
        os.makedirs(out_dir, exist_ok=True)
    ta.save(out_abs, wav, model.sr)
    if not os.path.isfile(out_abs):
        raise SystemExit("ABORT: torchaudio.save wrote no file at %s" % out_abs)

    frames = int(wav.shape[-1])
    audio_sec = frames / float(model.sr)
    metrics = {
        "engine": "chatterbox-nano",
        "variant": model.model_label,
        "device": "cpu",
        "torch": torch.__version__,
        "ref": args.ref,
        "out": args.out,
        "chars": len(text),
        "sr": model.sr,
        "frames": frames,
        "audio_sec": round(audio_sec, 3),
        "load_sec": round(load_sec, 3),
        "render_sec": round(render_sec, 3),
        "rtf": round(render_sec / audio_sec, 4) if audio_sec else None,
        "threads": torch.get_num_threads(),
        "peak_rss_mb": round(peak_rss_mb(), 1),
        "watermarked": True,
    }
    print(json.dumps(metrics))
    return 0


if __name__ == "__main__":
    sys.exit(main())
