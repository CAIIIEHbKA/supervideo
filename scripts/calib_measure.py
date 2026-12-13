# -*- coding: utf-8 -*-
"""Калибровка порогов: печатает замеры по видеофайлам.

Запуск:  python scripts/calib_measure.py file1.mp4 file2.mp4 ...
Без аргументов — берёт все *.mp4 из текущей папки.
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except (AttributeError, OSError):
    pass
from engine.analyze import measure                       # noqa: E402
from engine.probe import probe                           # noqa: E402

FILES = [Path(p) for p in sys.argv[1:]] or sorted(Path(".").glob("*.mp4"))
print(f"{'файл':<44} {'bpp':>6} {'luma':>6} {'б8':>5} {'б16':>5} "
      f"{'шум':>6} {'резк':>8} {'flat':>5} {'тон':>4}")
for p in FILES:
    if not p.exists():
        continue
    v = probe(str(p))
    c = measure(str(p), v)
    print(f"{p.name[:43]:<44} {v.bit_per_pixel:6.3f} {c.luma:6.1f} "
          f"{c.block_ratio:5.2f} {c.block16_ratio:5.2f} {c.noise:6.2f} "
          f"{c.sharp:8.1f} {c.flat:5.2f} {c.colors:4d}")
