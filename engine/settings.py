# -*- coding: utf-8 -*-
"""Настройки задания на обработку и вычисление целевых параметров."""
from __future__ import annotations

import math
from dataclasses import dataclass, replace

from .probe import VideoInfo

# Целевые разрешения по длинной стороне
TARGETS = [
    (1440, "HD+ (1440)"),
    (1920, "Full HD (1920)"),
    (2560, "2K (2560)"),
    (3840, "4K (3840)"),
]

# Цепочки предобработки (до AI). Порядок важен: сначала деблокинг квадратов,
# затем шумоподавление. Для «убитых» низкобитрейтных источников нужен
# именно многопроходный деблок + atadenoise, одного hqdn3d мало.
DENOISE_LEVELS = {
    0: ("Выключен", ""),
    1: ("Слабый (чистые источники)", "hqdn3d=3:2:3:3"),
    2: ("Средний", "atadenoise,hqdn3d=6:3:6:4.5"),
    3: ("Сильный (квадраты/компрессия)",
        "deblock=filter=1,atadenoise,atadenoise,hqdn3d=10:5:15:12,deblock=filter=1"),
    4: ("Максимум (очень медленно)",
        "deblock=filter=1,atadenoise,atadenoise,hqdn3d=12:6:18:15,"
        "deblock=filter=1,nlmeans=s=1:p=3"),
}

QUALITY_LEVELS = {  # (nvenc cq, libx264 crf)
    "fast": (26, 22),
    "balanced": (22, 19),
    "high": (19, 17),
    "ultra": (17, 15),
}


@dataclass
class JobSettings:
    """Полный набор настроек одного прогона."""
    # цель: длинная сторона кадра (0 = не увеличивать, только реставрация)
    target_long: int = 1920
    upscaler: str = "4x-UltraSharp"   # натуральная детальность; есть и x4plus
    denoise: int = 2                # 0..3
    deblock: bool = True
    deinterlace: str = "auto"       # auto | on | off
    rife: bool = True
    rife_model: str = "rife-v4.6"
    faces: bool = False             # GFPGAN восстановление лиц
    tile: int = 0                 # тайлы RealESRGAN (0 = авто по свободной VRAM)
    quality: str = "balanced"       # fast | balanced | high | ultra
    output_dir: str = ""            # папка результата

    def presets_copy(self) -> "JobSettings":
        return replace(self)


def pre_filters(v: VideoInfo, st: JobSettings) -> str:
    """Фильтры ffmpeg перед извлечением кадров (деинтерлейс → деблок → шумодав)."""
    chain: list[str] = []
    want_deint = st.deinterlace == "on" or (st.deinterlace == "auto" and v.is_interlaced)
    if want_deint:
        chain.append("yadif=0:-1:0")
    if st.deblock:
        chain.append("deblock=filter=1")
    _, dn = DENOISE_LEVELS[st.denoise]
    if dn:
        chain.append(dn)
    # fps-фильтр нормализует VFR в CFR, чтобы изменение кадров было предсказуемым
    fps = v.fps or 25
    chain.append(f"fps={fps}")
    return ",".join(chain)


def output_size(v: VideoInfo, st: JobSettings) -> tuple[int, int]:
    """Целевые (w, h) с сохранением пропорций; обе стороны чётные."""
    dw, dh = v.display_w, v.display_h
    if st.target_long <= 0 or st.target_long <= v.long_side:
        # без увеличения — оставляем исходный дисплейный размер
        w, h = dw, dh
    else:
        k = st.target_long / v.long_side
        w, h = int(round(dw * k)), int(round(dh * k))
    # rounding to even
    w -= w % 2
    h -= h % 2
    return max(2, w), max(2, h)


def model_scale(v: VideoInfo, st: JobSettings) -> int:
    """Множитель realesrgan-ncnn-vulkan. ВСЕГДА 4 — нативный режим модели.

    Upstream-баги #73/#39: при -s 1/2/3 ncnn-сборка ломает склейку тайлов
    и выдаёт «сетку из увеличенных кусков» вместо картинки. Поэтому модель
    гоним строго x4, а нужный размер доводим lanczos при кодировании.
    """
    return 4


def out_fps(v: VideoInfo, st: JobSettings) -> float:
    fps = v.fps or v.r_fps or 25.0
    return fps * (2 if st.rife else 1)


def guess_encoder(tools, out_w: int, out_h: int, ffprobe_has_nvenc: bool) -> str:
    """auto → hevc_nvenc для больших кадров, h264_nvenc для остальных, иначе libx264."""
    if not ffprobe_has_nvenc:
        return "libx264"
    if max(out_w, out_h) >= 2560:
        return "hevc_nvenc"
    return "h264_nvenc"


def default_name(v: VideoInfo, st: JobSettings, ow: int, oh: int) -> str:
    from pathlib import Path
    stem = Path(v.path).stem
    parts = [stem, f"{ow}x{oh}"]
    if st.rife:
        parts.append(f"{out_fps(v, st):.0f}fps")
    parts.append("upsc")
    return "_".join(parts) + ".mp4"
