# -*- coding: utf-8 -*-
"""Быстрая диагностика одного видео: probe → рекомендация → предпросмотр.

Запуск:  python scripts/diag_user.py видео.mp4
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except (AttributeError, OSError):
    pass
from engine.preview import generate_preview              # noqa: E402
from engine.probe import probe                           # noqa: E402
from engine.recommend import suggest                     # noqa: E402

if len(sys.argv) < 2:
    raise SystemExit("Укажите видео: python scripts/diag_user.py <файл>")
SRC = sys.argv[1]
v = probe(SRC)
print(f"coded={v.coded_w}x{v.coded_h} display={v.display_w}x{v.display_h} rot={v.rotation}")
print(f"fps={v.fps:g} r_fps={v.r_fps:g} vfr={v.is_vfr} field={v.field_order} "
      f"interlaced={v.is_interlaced}")
print(f"codec={v.vcodec} pix={v.pix_fmt} bitrate={v.bit_rate} bpp={v.bit_per_pixel:.3f} "
      f"luma={v.luma} dur={v.duration:.1f} frames={v.frames_est}")
rec = suggest(v)
bal = rec["presets"]["Сбалансированный"]
print("auto:", f"target={bal.target_long} denoise={bal.denoise} deblock={bal.deblock} "
      f"rife={bal.rife} faces={bal.faces}")
print("notes:", " | ".join(rec["notes"]))
r = generate_preview(SRC, bal, t=v.duration * 0.3)
print("PREVIEW:", r["before"], "->", r["after"], round(r["secs"], 1), "s")
