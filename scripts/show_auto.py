# -*- coding: utf-8 -*-
"""Что система подобрала бы для указанных видео и ПОЧЕМУ — по замерам самого видео.

Запуск:  .venv\\Scripts\\python.exe scripts\\show_auto.py [файл [файл ...]]
Без аргументов — на наших тестовых роликах. Ключ --fast не размечать лица (быстрее).
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except (AttributeError, OSError):
    pass
if "--cpu" in sys.argv:                  # faces-детектор на CPU (не трогает VRAM)
    os.environ["CUDA_VISIBLE_DEVICES"] = ""

from engine.analyze import measure                       # noqa: E402
from engine.paths import get_tools                       # noqa: E402
from engine.probe import probe                           # noqa: E402
from engine.recommend import (PRESET_BALANCED,           # noqa: E402
                              PRESET_CONSERV, PRESET_MAX, suggest)
from engine.settings import output_size, out_fps         # noqa: E402

DN = ["выключен", "слабый", "средний", "сильный", "максимум"]
DEF = ["test3.mp4", "face_big_v.mp4", "test_clip10.mp4"]


def tool_versions() -> str:
    t = get_tools()
    return f"ffmpeg {t.ffmpeg.name}, realesrgan {t.realesrgan.name}, rife {t.rife.name}"


def show(path: str, want_faces: bool) -> None:
    p = Path(path)
    if not p.exists():
        print(f"нет файла: {path}")
        return
    v = probe(str(p))
    c = measure(str(p), v, want_faces=want_faces)
    s = suggest(v, c)
    bal = s["presets"][PRESET_BALANCED]
    ow, oh = output_size(v, bal)
    print(f"\n=== {p.name} ===")
    print(f"вход: {v.display_w}×{v.display_h} {v.fps:g} к/с {v.duration:.1f} с "
          f"битрейт/пиксель {v.bit_per_pixel:.3f} кодек {v.vcodec} "
          f"развёртка {'межстрочная' if v.is_interlaced else 'прогрессивная'}")
    print(f"замеры: сетка8 {c.block_ratio} · сетка16 {c.block16_ratio} "
          f"(спокойных зон {c.calm}) · зерно {c.noise} · резкость {c.sharp} · "
          f"яркость {c.luma} · почти чёрных {c.dark_share * 100:.0f}% · "
          f"тонов {c.colors} · движ {c.motion} · лиц {c.faces.get('count', '—')} "
          f"(годных {c.faces.get('usable', '—')}, крупней {c.faces.get('max_side', '—')} px)")
    print(f"итог автомата: шумодав={DN[bal.denoise]} · деблок="
          f"{'вкл' if bal.deblock else 'выкл'} · модель={bal.upscaler} · "
          f"лица={'вкл' if bal.faces else 'выкл'} · плавность="
          f"{'×2' if bal.rife else 'нет'} · цель={ow}×{oh} @ {out_fps(v, bal):g}")
    print("почему:")
    for w in s["why"]:
        print("  • " + w)
    for name in (PRESET_CONSERV, PRESET_BALANCED, PRESET_MAX):
        pr = s["presets"][name]
        w, h = output_size(v, pr)
        print(f"  пресет «{name}»: {w}×{h} @ {out_fps(v, pr):g}, шумодав {pr.denoise}, "
              f"деблок {'вкл' if pr.deblock else 'выкл'}, лица {'вкл' if pr.faces else 'выкл'}, "
              f"запись {pr.quality}")


def main() -> int:
    want_faces = "--fast" not in sys.argv
    print("движок:", tool_versions(), "| замеры лиц:", "да" if want_faces else "нет")
    files = [a for a in sys.argv[1:] if not a.startswith("--")] or DEF
    for f in files:
        show(f, want_faces)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
