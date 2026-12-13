# -*- coding: utf-8 -*-
"""Разбор входного видео через ffprobe: все входные параметры и диагностика."""
from __future__ import annotations

import json
import subprocess
from dataclasses import dataclass, field
from fractions import Fraction
from pathlib import Path

from .paths import get_tools

CREATE_NO_WINDOW = 0x08000000


@dataclass
class VideoInfo:
    path: str
    duration: float = 0.0
    size_bytes: int = 0
    # видеопоток
    vcodec: str = ""
    coded_w: int = 0          # размер в потоке (без учёта поворота)
    coded_h: int = 0
    rotation: int = 0
    pix_fmt: str = ""
    fps: float = 0.0          # средняя частота кадров
    r_fps: float = 0.0        # номинальная частота кадров
    field_order: str = "unknown"
    bit_rate: int = 0         # битрейт видеопотока, бит/с
    nb_frames: int = 0
    color_transfer: str = ""
    color_primaries: str = ""
    color_space: str = ""
    luma: float = 128.0     # средняя яркость кадров (0-255)
    # аудиопоток
    acodec: str = ""
    achannels: int = 0
    notes: list[str] = field(default_factory=list)

    # ---------- производные свойства ----------
    @property
    def display_w(self) -> int:
        if self.rotation % 180:
            return self.coded_h
        return self.coded_w

    @property
    def display_h(self) -> int:
        if self.rotation % 180:
            return self.coded_w
        return self.coded_h

    @property
    def long_side(self) -> int:
        return max(self.display_w, self.display_h)

    @property
    def is_portrait(self) -> bool:
        return self.display_h > self.display_w

    @property
    def is_interlaced(self) -> bool:
        return self.field_order in ("tt", "bb", "tb", "bt")

    @property
    def is_vfr(self) -> bool:
        if self.r_fps <= 0 or self.fps <= 0:
            return False
        return abs(self.r_fps - self.fps) > 0.5

    @property
    def is_hdr(self) -> bool:
        return (self.color_transfer in ("smpte2084", "arib-std-b67")
                or self.color_primaries == "bt2020")

    @property
    def is_dark(self) -> bool:
        return self.luma < 85

    @property
    def frames_est(self) -> int:
        if self.nb_frames > 0:
            return self.nb_frames
        return int(round(self.duration * (self.fps or self.r_fps or 25)))

    @property
    def bit_per_pixel(self) -> float:
        """Бит на пиксель кадра — главный индикатор «зажатости»."""
        px = self.display_w * self.display_h * (self.fps or 25)
        br = self.bit_rate
        if not br and self.size_bytes and self.duration:
            br = int(self.size_bytes * 8 / self.duration)
        if not br or px <= 0:
            return 0.0
        return br / px


def _parse_fps(s: str) -> float:
    try:
        f = Fraction(s)
        return float(f) if f.denominator else 0.0
    except (ValueError, ZeroDivisionError):
        return 0.0


def _mean_luma(path: str, ffmpeg, duration: float) -> float:
    """Средняя яркость по 3 точкам видео (0-255) — распознавание тёмных сцен."""
    vals = []
    for frac in (0.2, 0.5, 0.8):
        cmd = [str(ffmpeg), "-hide_banner", "-loglevel", "error"]
        if duration > 0:
            cmd += ["-ss", f"{duration * frac:.2f}"]
        cmd += ["-i", path, "-frames:v", "1", "-vf", "scale=32:18",
                "-f", "rawvideo", "-pix_fmt", "gray", "-"]
        try:
            out = subprocess.run(cmd, capture_output=True,
                                 creationflags=CREATE_NO_WINDOW)
            if out.stdout:
                vals.append(sum(out.stdout) / len(out.stdout))
        except OSError:
            pass
    return round(sum(vals) / len(vals), 1) if vals else 128.0


def probe(path: str | Path) -> VideoInfo:
    """Полный анализ файла. Бросает ValueError для не-видео/битых файлов."""
    path = Path(path)
    if not path.exists():
        raise ValueError(f"Файл не найден: {path}")
    t = get_tools("ffmpeg")
    cmd = [str(t.ffprobe), "-v", "quiet", "-print_format", "json",
           "-show_format", "-show_streams", str(path)]
    out = subprocess.run(cmd, capture_output=True, text=True,
                         encoding="utf-8", errors="replace",
                         creationflags=CREATE_NO_WINDOW)
    if out.returncode != 0 or not out.stdout.strip():
        raise ValueError(f"Не удалось прочитать файл (повреждён или неизвестный формат): {path.name}")
    data = json.loads(out.stdout)
    streams = data.get("streams", [])
    v = next((s for s in streams if s.get("codec_type") == "video"), None)
    a = next((s for s in streams if s.get("codec_type") == "audio"), None)
    if v is None:
        raise ValueError(f"В файле нет видеопотока: {path.name}")

    fmt = data.get("format", {})
    info = VideoInfo(path=str(path))
    info.duration = float(fmt.get("duration") or v.get("duration") or 0.0)
    info.size_bytes = int(fmt.get("size") or 0)

    info.vcodec = v.get("codec_name", "")
    info.coded_w = int(v.get("width") or 0)
    info.coded_h = int(v.get("height") or 0)
    info.pix_fmt = v.get("pix_fmt", "")
    info.field_order = v.get("field_order", "unknown")
    info.color_transfer = v.get("color_transfer", "") or ""
    info.color_primaries = v.get("color_primaries", "") or ""
    info.color_space = v.get("color_space", "") or ""
    info.fps = _parse_fps(v.get("avg_frame_rate", "0/1"))
    info.r_fps = _parse_fps(v.get("r_frame_rate", "0/1"))
    if info.fps <= 0:
        info.fps = info.r_fps
    try:
        info.nb_frames = int(v.get("nb_frames") or 0)
    except (TypeError, ValueError):
        info.nb_frames = 0
    try:
        info.bit_rate = int(v.get("bit_rate") or fmt.get("bit_rate") or 0)
    except (TypeError, ValueError):
        info.bit_rate = 0

    # поворот из side_data (displaymatrix) или тега rotate
    rot = 0
    for sd in v.get("side_data_list", []):
        if "rotation" in sd:
            rot = int(abs(float(sd["rotation"])))
            break
    if not rot:
        tag = (v.get("tags") or {}).get("rotate") or (v.get("tag") or {}).get("rotate")
        if tag:
            rot = int(float(tag))
    info.rotation = rot % 360

    if a is not None:
        info.acodec = a.get("codec_name", "")
        try:
            info.achannels = int(a.get("channels") or 0)
        except (TypeError, ValueError):
            info.achannels = 0

    info.luma = _mean_luma(str(path), get_tools("ffmpeg").ffmpeg, info.duration)

    # -------- диагностика (человекочитаемые замечания) --------
    bpp = info.bit_per_pixel
    if bpp and bpp < 0.05:
        info.notes.append("Очень низкий битрейт: сильная «пикселизация» и блочность")
    elif bpp and bpp < 0.10:
        info.notes.append("Низкий битрейт: заметны артефакты сжатия")
    if info.is_dark:
        info.notes.append(f"Тёмная сцена (яркость {info.luma:.0f}/255): в тенях много "
                          "цифрового шума — детали вытянет AI-модель")
    if info.is_interlaced:
        info.notes.append("Межстрочная развёртка (чередование полей) — нужен деинтерлейс")
    if info.is_vfr:
        info.notes.append("Переменная частота кадров — будет приведена к постоянной")
    if info.is_hdr:
        info.notes.append("HDR-видео — возможна потеря цвета при конвертации в SDR")
    if info.rotation:
        info.notes.append(f"Видео повёрнуто на {info.rotation}° (учтено)")
    if info.long_side <= 720:
        info.notes.append("Маленькое разрешение — большой потенциал улучшения")
    if not info.acodec:
        info.notes.append("Аудиодорожка отсутствует")
    return info
