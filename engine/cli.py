# -*- coding: utf-8 -*-
"""CLI-интерфейс движка для отладки: python -m engine.cli видео.mp4 [опции]"""
from __future__ import annotations

import argparse
import sys
import threading

for _s in (sys.stdout, sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, OSError):
        pass

from .pipeline import CLIP_DIR, Cancelled, EngineError, run_clip, run_job
from .paths import rife_models
from .probe import probe
from .recommend import PRESET_BALANCED, suggest
from .settings import JobSettings


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Видеоулучшатель — движок")
    ap.add_argument("video")
    ap.add_argument("--preset", choices=["conserv", "balanced", "max"], default="balanced")
    ap.add_argument("--target", type=int, default=None, help="целевая длинная сторона")
    ap.add_argument("--denoise", type=int, choices=[0, 1, 2, 3], default=None)
    ap.add_argument("--no-deblock", action="store_true")
    ap.add_argument("--no-rife", action="store_true")
    ap.add_argument("--faces", action="store_true", help="GFPGAN улучшение лиц")
    ap.add_argument("--rife-model", default="rife-v4.6", choices=rife_models() or ["rife-v4.6"])
    ap.add_argument("--quality", choices=["fast", "balanced", "high", "ultra"],
                    default="balanced")
    ap.add_argument("--model", default=None, help="upscaler model name")
    ap.add_argument("--out", default="", help="папка результата")
    ap.add_argument("--clip", type=float, default=0.0, metavar="SECS",
                    help="сделать только пробное видео такой длины (не всё видео)")
    ap.add_argument("--clip-start", type=float, default=0.0, metavar="SEC",
                    help="с какой секунды брать пробное видео")
    args = ap.parse_args(argv)

    v = probe(args.video)
    print(f"=== {v.path}")
    print(f"разрешение: {v.display_w}x{v.display_h} (поток {v.coded_w}x{v.coded_h}, rot {v.rotation})")
    print(f"fps: {v.fps:g}, длительность: {v.duration:.1f} с, кадров: {v.frames_est}")
    print(f"кодек: {v.vcodec}, битрейт: {v.bit_rate // 1000} кбит/с, bpp={v.bit_per_pixel:.3f}")
    print(f"аудио: {v.acodec}; interlaced: {v.is_interlaced}; HDR: {v.is_hdr}")
    rec = suggest(v)
    print("диагноз:", "; ".join(rec["notes"]) or "—")
    key = {"conserv": "Аккуратный", "balanced": PRESET_BALANCED, "max": "Максимум"}[args.preset]
    st: JobSettings = rec["presets"][key]
    if args.target is not None:
        st.target_long = args.target
    if args.denoise is not None:
        st.denoise = args.denoise
    if args.no_deblock:
        st.deblock = False
    if args.no_rife:
        st.rife = False
    if args.faces:
        st.faces = True
    if args.model:
        st.upscaler = args.model
    st.rife_model = args.rife_model
    st.quality = args.quality
    st.output_dir = args.out
    print(f"настройки: target={st.target_long} denoise={st.denoise} deblock={st.deblock} "
          f"rife={st.rife}({st.rife_model}) faces={st.faces} quality={st.quality} "
          f"model={st.upscaler}")

    stop = threading.Event()

    def cb(stage, frac, msg):
        sys.stdout.write(f"\r[{frac * 100:6.1f}%] {stage:<28} {msg[:60]:<60}")
        sys.stdout.flush()

    print()
    try:
        if args.clip > 0:
            start = args.clip_start if args.clip_start > 0 else max(0.0, v.duration * 0.3)
            start = min(start, max(0.0, v.duration - args.clip))
            print(f"пробное видео: {args.clip:g} с с {start:.1f} с "
                  f"(папка {CLIP_DIR})")
            out = run_clip(args.video, st, start, args.clip, on_progress=cb,
                           cancel=stop)
        else:
            out = run_job(args.video, st, on_progress=cb, cancel=stop)
        print(f"\nготово: {out}")
        return 0
    except Cancelled:
        print("\nотменено")
        return 1
    except (EngineError, ValueError) as e:
        print(f"\nОШИБКА: {e}")
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
