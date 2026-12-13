# -*- coding: utf-8 -*-
"""Замеры реального содержимого видео — чтобы авто-подбор решал по факту, а не по битрейту.

Смотрим несколько кадров из разных мест видео и меряем то, что реально видно глазами:

  блоки сжатия  — периодические швы каждые 8/16 пикселей (те самые «квадратики»)
  шум           — зерно/«снег», измеренные ТОЛЬКО на плоских участках
  резкость      — дисперсия Лапласиана (мыло или детальное)
  тёмные зоны   — средняя яркость, провал теней, доля почти чёрных пикселей
  плоские зоны  — доля гладких участков (убитый источник / графика)
  цвет          — насыщенность и число цветов (анимация vs живая съёмка)
  движение      — разница между соседними кадрами (нужна ли плавность RIFE)
  мерцание      — скачки средней яркости между кадрами (автоэкспозиция телефона)
  лица          — есть ли они вообще, какие по размеру и насколько смазаны

Кадры берём в исходном размере: при масштабировании сетка 8 px исчезает и
кирпичики перестают видеться.
"""
from __future__ import annotations

import subprocess
import tempfile
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Optional

from .paths import get_tools
from .probe import VideoInfo

CREATE_NO_WINDOW = 0x08000000

# Пороги авто-подбора. Откалиброваны на реальных файлах и синтетике с известными
# болячками — см. scripts/test_recommend.py (он печатает все числа).
BLOCK_MILD = 1.30        # контраст швов: лёгкая сетка по квадратам видна
BLOCK_STRONG = 1.65      # кирпичики видны явно
NOISE_STRONG = 9.0       # sigma на плоских участках: сильное зерно/снег
NOISE_MILD = 2.4         # слабое зерно
DARK_LUMA = 85.0         # тёмная сцена
BLUR_LAP = 40.0          # резкость ниже — уже «мыло»


@dataclass
class Content:
    """Что показали замеры кадров."""
    ok: bool = False
    luma: float = 128.0
    luma_p5: float = 8.0          # провал теней
    clip_hi: float = 0.0          # доля выбитых светлых пикселей
    block_ratio: float = 1.0      # контраст швов 8 px: 1.0 = сетки нет
    block16_ratio: float = 1.0
    noise: float = 0.0            # зерно на плоских участках, 0..255
    sharp: float = 0.0            # дисперсия Лапласиана (мыло < 40)
    flat: float = 0.0             # доля плоских участков, 0..1
    sat: float = 0.0              # средняя насыщенность, 0..255
    colors: int = 0               # число разных тонов (квантованно)
    motion: float = 0.0           # средняя разница соседних кадров
    motion_peak: float = 0.0      # пики движения (95-й перцентиль)
    flicker: float = 0.0          # скачки яркости между кадрами
    dark_share: float = 0.0       # доля почти чёрных пикселей
    calm: float = 0.0             # доля «спокойных» участков (где видно сетку)
    faces: dict = field(default_factory=dict)
    samples: int = 0
    confidence: float = 1.0       # уверенность в замерах (0-1): низкая = качество скачет
    noise_range: tuple[float, float] = (0.0, 0.0)  # (мин, макс) шума по кадрам
    sharp_range: tuple[float, float] = (0.0, 0.0)  # (мин, макс) резкости

    @property
    def blocked(self) -> bool:
        # ту же планку держим и для 16-пиксельной сетки: у живой картинки свои
        # структуры с шагом 16 px, скидка давала ложные «квадратики» на чистом видео
        return self.block_ratio >= BLOCK_MILD or self.block16_ratio >= BLOCK_MILD

    @property
    def blocked_hard(self) -> bool:
        return self.block_ratio >= BLOCK_STRONG or self.block16_ratio >= BLOCK_STRONG

    @property
    def noisy(self) -> bool:
        return self.noise >= NOISE_MILD

    @property
    def dark(self) -> bool:
        return self.luma < DARK_LUMA


def _extract(video: str, times: list[float], out_dir: Path) -> list[Path]:
    """Кадры из видео в исходном размере (сетку 8 px масштабированием не убить)."""
    t = get_tools("ffmpeg")
    frames: list[Path] = []
    for i, ts in enumerate(times):
        p = out_dir / f"s{i}.png"
        r = subprocess.run([str(t.ffmpeg), "-hide_banner", "-loglevel", "error", "-y",
                            "-ss", f"{ts:.3f}", "-i", video, "-frames:v", "1",
                            "-an", str(p)], capture_output=True,
                           creationflags=CREATE_NO_WINDOW)
        if r.returncode == 0 and p.exists():
            frames.append(p)
    return frames


def _noise_flat(gray) -> float:
    """Шум по Иммеркеру, но только на ПЛОСКИХ участках.

    По всему кадру этот оператор считает «шумом» любую деталь: на детальном
    тестовом ролике выходило 15 единиц вместо реальных 1-2. Отрезаем пиксели
    с сильным градиентом (границы объектов, узоры, волосы) — остаётся зерно.
    """
    import numpy as np
    g = gray.astype(np.float32)
    gy = np.abs(np.diff(g, axis=0))          # (H-1, W)
    gx = np.abs(np.diff(g, axis=1))          # (H, W-1)
    flat = ((gy[:-1, 1:-1] < 12) & (gy[1:, 1:-1] < 12)
            & (gx[1:-1, :-1] < 12) & (gx[1:-1, 1:] < 12))
    flat &= (g[1:-1, 1:-1] > 12)          # в мёртвой чёрной зоне шума не измерить
    w = (4 * g[1:-1, 1:-1] - g[:-2, 1:-1] - g[2:, 1:-1]
         - g[1:-1, :-2] - g[1:-1, 2:])
    k = np.sqrt(np.pi / (2.0 * (1.0 - np.pi / 4.0)))
    if int(flat.sum()) < w.size * 0.02:   # плоского почти нет — считаем по всему кадру
        return float(np.abs(w).mean() * k)
    return float(np.abs(w[flat]).mean() * k)


def _block_contrast(gray, period: int = 8, calm: float = 10.0):
    """Насколько перепады яркости НА швах блоков заметнее, чем внутри блоков.

    Считаем только на СПОКОЙНЫХ участках (перепад соседних пикселей < calm px):
    именно там кирпичики видно, а узоры и детали маскируем — иначе периодический
    узор одежды или сетка тестовой таблицы дадут ложную «сетку сжатия».

    Для каждой из `period` фаз сетки сравниваем средний перепад на этой фазе
    со средним по всем фазам и берём самую заметную фазу: если сетки нет, все
    фазы равны и контраст ≈ 1. Сетка не обязана начинаться ровно с нулевого
    пикселя (поворот, кроп) — фазы перебираем все.

    Возвращает (контраст, доля спокойных пикселей). Контраст 1.0 — сетки нет.
    """
    import numpy as np
    g = gray.astype(np.float32)
    best, calm_share = 1.0, 0.0
    for axis in (1, 0):
        d = np.abs(np.diff(g, axis=axis))            # d[k]=|I[k+1]-I[k]|
        n = d.shape[axis]
        if n < period * 16:
            continue
        shape = [1] * d.ndim
        shape[axis] = n
        k = np.arange(n).reshape(shape)
        ok = d < calm                                # спокойные участки, не узор
        ph = k % period
        means = []
        for f in range(period):
            sel = ok & (ph == f)
            if int(sel.sum()) < 800:
                continue
            means.append(float(d[sel].mean()))
        if len(means) < period - 1:
            continue
        avg = float(np.mean(means))
        if avg > 1e-3:
            best = max(best, max(means) / avg)
        calm_share = max(calm_share, float(ok.mean()))
    return round(min(best, 6.0), 2), round(calm_share, 3)


def _detect_scenes(video: str, v: VideoInfo, threshold: float = 0.3) -> list[tuple[float, float]]:
    """Определение сцен через ffmpeg scene detect.
    
    Возвращает список (начало, конец) каждой сцены в секундах.
    Если определение не удалось — одна сцена на всё видео.
    """
    t = get_tools("ffmpeg")
    # ffmpeg scene detect: печатает время каждой смены сцены в лог
    cmd = [
        str(t.ffmpeg), "-hide_banner", "-i", video,
        "-filter:v", f"select='gt(scene,{threshold})',showinfo",
        "-f", "null", "-"
    ]
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=30,
                          creationflags=CREATE_NO_WINDOW)
    except subprocess.TimeoutExpired:
        return [(0.0, v.duration)]
    
    # Ищем строки вида "pts_time:12.345" в stderr
    scene_times = [0.0]
    for line in r.stderr.split("\n"):
        if "pts_time:" in line:
            try:
                ts = float(line.split("pts_time:")[1].split()[0])
                if 0 < ts < v.duration:
                    scene_times.append(ts)
            except (IndexError, ValueError):
                continue
    
    if len(scene_times) <= 1:
        return [(0.0, v.duration)]
    
    scene_times.append(v.duration)
    scene_times = sorted(set(scene_times))
    
    # Собираем интервалы, пропускаем слишком короткие (< 2 сек)
    scenes = []
    for i in range(len(scene_times) - 1):
        start, end = scene_times[i], scene_times[i + 1]
        if end - start >= 2.0:
            scenes.append((start, end))
    
    return scenes if scenes else [(0.0, v.duration)]


def _select_sample_points(video: str, v: VideoInfo, max_samples: int = 8) -> list[float]:
    """Умный выбор кадров для анализа: по сценам, пропуск заставок.
    
    1) Определяем сцены
    2) Пропускаем первые/последние 5% (титры, заставки) если видео > 2 мин
    3) Распределяем кадры пропорционально длине сцен
    4) Берём из середины каждой сцены (не с краёв, где переходы)
    """
    scenes = _detect_scenes(video, v)
    
    # Обрезка начала/конца для длинных видео
    if v.duration > 120:
        skip = v.duration * 0.05
        scenes = [(s, e) for s, e in scenes if e > skip and s < v.duration - skip]
    
    if not scenes:
        scenes = [(0.0, v.duration)]
    
    # Взвешиваем кадры по длине сцены
    total_dur = sum(e - s for s, e in scenes)
    samples = []
    
    for start, end in scenes:
        dur = end - start
        n = max(1, round(max_samples * dur / total_dur))
        # Берём из 25% и 75% каждой сцены (стабильные участки)
        for i in range(n):
            if n == 1:
                t = start + dur * 0.5
            else:
                t = start + dur * (0.25 + 0.5 * i / (n - 1))
            samples.append(t)
    
    # Обрежем до max_samples, если переборщили
    return samples[:max_samples]


def measure(video: str, v: VideoInfo, times: Optional[list[float]] = None,
            want_faces: bool = False) -> Content:
    """Замеры по кадрам из разных мест видео (с определением сцен)."""
    c = Content()
    if times is None:
        if v.duration > 4:
            times = _select_sample_points(video, v, max_samples=8)
        else:
            times = [v.duration * 0.25]
    import cv2
    import numpy as np
    with tempfile.TemporaryDirectory(prefix="superva_") as td:
        frames = _extract(video, times, Path(td))
        if not frames:
            return c
        lumas, b8, b16, noises, sharps, flats, sats, colors, darks, clips, calms = (
            [], [], [], [], [], [], [], [], [], [], [])
        prev_small, motions = None, []
        for p in frames:
            img = cv2.imdecode(np.fromfile(str(p), dtype=np.uint8), cv2.IMREAD_COLOR)
            if img is None:
                continue
            g = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
            hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)
            lumas.append(float(g.mean()))
            darks.append(float((g < 16).mean()))
            clips.append(float((g > 250).mean()))
            r8, calm8 = _block_contrast(g, 8)
            r16, calm16 = _block_contrast(g, 16)
            b8.append(r8)
            b16.append(r16)
            calms.append(max(calm8, calm16))
            noises.append(_noise_flat(g))
            sharps.append(float(cv2.Laplacian(g, cv2.CV_64F).var()))
            gy, gx = cv2.Sobel(g, cv2.CV_32F, 0, 1), cv2.Sobel(g, cv2.CV_32F, 1, 0)
            flats.append(float((np.hypot(gx, gy) < 8).mean()))
            sats.append(float(hsv[:, :, 1].mean()))
            colors.append(int(np.unique(g // 16).size))
            small = cv2.resize(g, (160, 96), interpolation=cv2.INTER_AREA)
            if prev_small is not None:
                motions.append(float(np.abs(small.astype(np.float32)
                                            - prev_small.astype(np.float32)).mean()))
            prev_small = small
        if not lumas:
            return c
        c.samples = len(lumas)
        c.luma = round(float(np.mean(lumas)), 1)
        c.luma_p5 = round(float(np.percentile(lumas, 5)), 1)
        c.clip_hi = round(float(np.mean(clips)), 4)
        c.dark_share = round(float(np.mean(darks)), 4)
        c.calm = round(float(np.median(calms)), 3) if calms else 0.0
        c.block_ratio = round(float(np.median(b8)), 2)
        c.block16_ratio = round(float(np.median(b16)), 2)
        c.noise = round(float(np.median(noises)), 2)
        c.sharp = round(float(np.median(sharps)), 1)
        c.flat = round(float(np.mean(flats)), 3)
        c.sat = round(float(np.mean(sats)), 1)
        c.colors = int(np.mean(colors))
        # Движение: медиана (типичное) + пики (95-й перцентиль)
        if motions:
            c.motion = round(float(np.median(motions)), 2)
            c.motion_peak = round(float(np.percentile(motions, 95)), 2)
        else:
            c.motion = 0.0
            c.motion_peak = 0.0
        c.flicker = round(float(np.std(lumas)), 1)
        
        # Уверенность: насколько стабильны замеры между кадрами
        if len(noises) > 1 and len(sharps) > 1:
            noise_cv = np.std(noises) / max(np.mean(noises), 1.0)
            sharp_cv = np.std(sharps) / max(np.mean(sharps), 1.0)
            c.confidence = round(max(0.0, 1.0 - (noise_cv + sharp_cv) / 2.0), 2)
            c.noise_range = (round(float(np.min(noises)), 2), 
                            round(float(np.max(noises)), 2))
            c.sharp_range = (round(float(np.min(sharps)), 1), 
                            round(float(np.max(sharps)), 1))
        
        c.ok = True
        if want_faces:
            try:
                from .faces import get_restorer, release_gpu, survey_faces
                c.faces = survey_faces(get_restorer(), frames)
                release_gpu()
            except Exception as e:  # noqa: BLE001
                c.faces = {"error": str(e)[:160], "count": 0, "usable": 0}
    return c


def explain(c: Content) -> list[str]:
    """Человеческий перевод цифр в замечания (идёт в графу «Диагностика»)."""
    out: list[str] = []
    if not c.ok:
        return ["Содержимое видео не замерил — ставлю настройки по битрейту"]
    
    # Уверенность в замерах
    if c.confidence < 0.7:
        n_min, n_max = c.noise_range
        s_min, s_max = c.sharp_range
        out.append(f"⚠ Качество сильно скачет между сценами (уверенность {c.confidence:.0%}): "
                  f"шум {n_min}–{n_max}, резкость {s_min:.0f}–{s_max:.0f}. "
                  "ОБЯЗАТЕЛЬНО сделай пробное видео — одни настройки могут не подойти всем сценам")
    
    if c.blocked_hard:
        out.append(f"Квадратики сжатия видны явно (швы в {c.block_ratio} раза заметнее "
                   "обычных пикселей) — включаю деблок и чистку")
    elif c.blocked:
        out.append(f"Лёгкая сетка сжатия заметна ({c.block_ratio}) — деблок включён")
    else:
        out.append(f"Квадратиков сжатия нет (контраст швов {c.block_ratio}) — деблок "
                   "не нужен, он только размывает")
    if c.noise >= NOISE_STRONG:
        out.append(f"Зерна много ({c.noise}) — чистим до нейросети")
    elif c.noise >= NOISE_MILD:
        out.append(f"Зерно слабое ({c.noise}) — лёгкая чистка")
    else:
        out.append(f"Шума почти нет ({c.noise}) — не трогаем: AI сам отличит шум от "
                   "деталей, кожа останется кожей")
    if c.sharp < BLUR_LAP:
        out.append(f"Кадр мыльный (резкость {c.sharp}) — AI будет вытягивать детали, "
                   "сильный шумодав только ухудшит")
    else:
        out.append(f"Кадр резкий ({c.sharp}) — есть что сохранять")
    if c.luma < DARK_LUMA:
        out.append(f"Тёмная сцена (яркость {c.luma:.0f}/255, почти чёрных пикселей "
                   f"{c.dark_share * 100:.0f}%) — в тенях шум, но сильный шумодав "
                   "убьёт детали")
    if c.colors <= 24 and c.flat > 0.55:
        out.append(f"Картинка плоская, тонов мало ({c.colors}) — похоже на графику/"
                   "анимацию: с шумодавом аккуратнее")
    if c.flicker > 6:
        out.append(f"Яркость скачет между кадрами ({c.flicker}) — автоэкспозиция "
                   "телефона, это нормально")
    if c.motion_peak > 25:
        out.append(f"Есть быстрые сцены (движение до {c.motion_peak}, типичное {c.motion}) — "
                  "на экшене RIFE может давать шлейфы, но плавность того стоит")
    elif c.motion > 20:
        out.append(f"Движения много ({c.motion}) — RIFE на быстрых сценах даст артефакты")
    if c.faces:
        f = c.faces
        if f.get("error"):
            out.append(f"Детектор лиц недоступен: {f['error']}")
        elif f.get("count", 0) == 0:
            out.append("Лиц в кадре нет — улучшать лица незачем (это ещё и быстрее)")
        elif f.get("usable", 0) == 0:
            out.append(f"Лица есть ({f['count']}), но "
                       + ("мелкие" if f.get("max_side", 0) < 110 else "смазаны")
                       + f" (размер {f.get('max_side', 0):.0f} px, резкость "
                         f"{f.get('best_lap', 0):.0f}) — GFPGAN приклеил бы «кукло-лицо», "
                         "поэтому лица не трогаем")
        else:
            out.append(f"Лица есть и годные: {f['count']} шт., крупней "
                       f"{f.get('max_side', 0):.0f} px, резкость "
                       f"{f.get('best_lap', 0):.0f} — улучшаем")
    return out


def to_dict(c: Content) -> dict:
    return asdict(c)
