# -*- coding: utf-8 -*-
"""Память: видеопамять (nvidia-smi) и оперативная память."""
from __future__ import annotations

import ctypes
import shutil
import subprocess

CREATE_NO_WINDOW = 0x08000000


def gpu_mem() -> tuple[int, int, int] | None:
    """(занято_МБ, всего_МБ, загрузка%) для первой NVIDIA GPU или None."""
    exe = shutil.which("nvidia-smi")
    if not exe:
        return None
    try:
        out = subprocess.run(
            [exe, "--query-gpu=memory.used,memory.total,utilization.gpu",
             "--format=csv,noheader,nounits"],
            capture_output=True, text=True, creationflags=CREATE_NO_WINDOW)
        line = (out.stdout or "").strip().splitlines()[0]
        used, total, util = (int(float(x)) for x in line.split(","))
        return used, total, util
    except (OSError, IndexError, ValueError):
        return None


def est_vram_mb(w: int, h: int, faces: bool = False) -> int:
    """Сколько видеопамяти НУЖНО для обработки одного кадра таких размеров.

    Этапы (RIFE / RealESRGAN ×4 / GFPGAN) — отдельные процессы и память
    друг с другом не делят, поэтому считаем пиковый этап + запас 15%.
    Коэффициенты эмпирические: ncnn fp16 полным кадром ×4 ≈ 2.2 ГБ на 1 МП
    входа + служебные ~0.9 ГБ; torch GFPGAN ~2.2 ГБ.
    """
    mp = max(0.06, (w * h) / 1e6)
    ai = 900 + mp * 2200
    rife = 700 + mp * 900
    peak = max(ai, rife)
    if faces:
        peak = max(peak, 2200)
    return int(peak * 1.15)


def auto_tile(free_vram_mb: int, requested: int = 0) -> int:
    """Размер тайла RealESRGAN по свободной видеопамяти (0 = без деления).

    Важно: слишком мелкие тайлы (<256) дают видимую сетку несогласованных
    блоков — лучше упасть ошибкой «не хватает памяти», чем испортить картинку.
    """
    if requested:
        return requested
    if not free_vram_mb:
        return 0
    if free_vram_mb < 2500:
        return 256          # минимум, при котором тайлы ещё склеиваются чисто
    if free_vram_mb < 6000:
        return 256
    if free_vram_mb < 10000:
        return 512
    return 0


def ram_free_gb() -> float:
    class MEMORYSTATUSEX(ctypes.Structure):
        _fields_ = [
            ("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong),
            ("ullTotalPhys", ctypes.c_ulonglong), ("ullAvailPhys", ctypes.c_ulonglong),
            ("ullTotalPageFile", ctypes.c_ulonglong), ("ullAvailPageFile", ctypes.c_ulonglong),
            ("ullTotalVirtual", ctypes.c_ulonglong), ("ullAvailVirtual", ctypes.c_ulonglong),
            ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
        ]
    try:
        st = MEMORYSTATUSEX()
        st.dwLength = ctypes.sizeof(MEMORYSTATUSEX)
        ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(st))
        return st.ullAvailPhys / 1024 ** 3
    except Exception:  # noqa: BLE001
        return -1.0
