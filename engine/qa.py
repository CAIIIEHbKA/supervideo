# -*- coding: utf-8 -*-
"""Контроль корректности результата RealESRGAN.

Две известные поломки дают «квадраты/сетку» при коде возврата 0:
1) ncnn-сборка умеет нативный только x4: при -s 1/2/3 склейка тайлов
   ломается (github issues #73, #39) — лечится режимом строго -s 4;
2) при нехватке видеопамяти старая сборка пишет мусор молча.
Этот модуль ловит оба случая, чтобы движок честно падал или менял
режим, а не показывал пользователю мозаику.
"""
from __future__ import annotations

from pathlib import Path


def ai_frame_sane(out_path: str, ref_path: str) -> tuple[bool, str]:
    """(ok, причина). ref — кадр-вход AI (до апскейла)."""
    try:
        import numpy as np
        from PIL import Image
        o = Image.open(out_path).convert("L")
        r = Image.open(ref_path).convert("L")
    except OSError as e:
        return False, f"результат AI не читается: {e}"
    if abs(o.width - r.width * 4) > 4 or abs(o.height - r.height * 4) > 4:
        return False, (f"размер AI-выхода {o.width}x{o.height} не равен x4 "
                       f"от входа {r.width}x{r.height}")
    o = o.resize(r.size, Image.BILINEAR)
    a = np.asarray(o, dtype=np.float32)
    b = np.asarray(r, dtype=np.float32)

    # 1) чёрные полосы/зоны, которых нет на входе (рваные тайлы, мусор VRAM)
    a_rows, b_rows = a.mean(axis=1) < 6, b.mean(axis=1) < 6
    a_cols, b_cols = a.mean(axis=0) < 6, b.mean(axis=0) < 6
    d_rows = float((a_rows & ~b_rows).mean())
    d_cols = float((a_cols & ~b_cols).mean())
    if max(d_rows, d_cols) > 0.03:
        return False, "чёрные полосы/зоны — AI выдал мусор (нехватка видеопамяти)"

    # 2) сдвиг содержимого в тайлах: нормальный апскейл сохраняет картинку
    diff = float(np.abs(a - b).mean())
    if diff > 30.0:
        return False, f"кадр рассогласован со входом (разница {diff:.0f}) — сетка тайлов"

    # 3) однотонная пустышка вместо деталей
    if float(a.std()) < 3.0 and float(b.std()) > 12.0:
        return False, "AI вернул почти однотонный кадр"
    return True, ""


def _read_gray(path: str):
    """Чтение кадра в оттенки серого (пути с кириллицей cv2.imread не любит)."""
    import cv2
    import numpy as np
    data = np.fromfile(path, dtype=np.uint8)
    return cv2.imdecode(data, cv2.IMREAD_GRAYSCALE)


def extract_frame(ffmpeg, video: str, at: float, out_png: str) -> bool:
    """Один кадр из файла в указанный путь."""
    import subprocess
    r = subprocess.run([str(ffmpeg), "-hide_banner", "-loglevel", "error", "-y",
                        "-ss", f"{max(0.0, at):.3f}", "-i", video, "-frames:v", "1",
                        "-an", out_png], capture_output=True,
                       creationflags=0x08000000)
    return r.returncode == 0 and Path(out_png).exists()


def grid_contrast(gray) -> float:
    """Контраст сетки 8/16 px на кадре (0° см. engine/analyze._block_contrast)."""
    from .analyze import _block_contrast
    if gray is None:
        return 1.0
    r8, _ = _block_contrast(gray, 8)
    r16, _ = _block_contrast(gray, 16)
    return max(r8, r16)


def final_grid_sane(ffmpeg, final_path: str, src_path: str, at: float,
                    work_dir) -> tuple[bool, str]:
    """Финальная страховка: нет ли на ГОТОВОМ файле сетки-мозаики, которой нет в оригинале.

    Сравниваем один и тот же момент в результате и в оригинале: периодическая
    сетка в самой съёмке (полосатая рубашка, плитка) не должна пугать — пугает
    только когда она ПОЯВИЛСЯ после обработки. Это ловит и баг склейки тайлов
    ncnn (#73/#39), и тихий мусор при нехватке видеопамяти.
    """
    import tempfile
    from pathlib import Path
    a = Path(work_dir) / "chk_out.png"
    b = Path(work_dir) / "chk_src.png"
    if not (extract_frame(ffmpeg, final_path, at, str(a))
            and extract_frame(ffmpeg, src_path, at, str(b))):
        return True, ""                      # не удалось проверить — не роняем прогон
    try:
        go, gs = grid_contrast(_read_gray(str(a))), grid_contrast(_read_gray(str(b)))
    finally:
        for p in (a, b):
            p.unlink(missing_ok=True)
    if go >= 1.9 and go > gs * 1.5:
        return False, (f"на готовом файле сетка в {go} раза заметнее, чем в оригинале "
                       f"(там {gs})")
    return True, f"сетки нет (готово {go}, оригинал {gs})"
