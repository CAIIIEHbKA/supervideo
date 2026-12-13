# -*- coding: utf-8 -*-
"""Анализ входного видео → рекомендации и готовые пресеты.

Решаем НЕ по одному только битрейту, а по реальным замерам содержимого кадров
(engine/analyze.py): есть ли квадратики сжатия, сколько зерна, мыло или деталь,
тёмная сцена, есть ли лица и какие. Отсюда — почему включено то или иное,
это же показываем человеку в графе «Почему так подобрано».

Если замеров нет (быстрый старт, видео ещё анализируется) — опираемся на bpp
и диагностику probe, чтобы окно работало сразу.
"""
from __future__ import annotations

from typing import Optional

from .analyze import (BLUR_LAP, BLOCK_MILD, BLOCK_STRONG, DARK_LUMA, NOISE_MILD,
                      NOISE_STRONG, Content, explain)
from .probe import VideoInfo
from .settings import TARGETS, JobSettings

PRESET_CONSERV = "Аккуратный"
PRESET_BALANCED = "Сбалансированный"
PRESET_MAX = "Максимум"

MODEL_NATURAL = "4x-UltraSharp"          # натуральная детальность (дефолт)
MODEL_SOFT = "realesrgan-x4plus"         # мягкая реставрация: грязные источники


def suggest_targets(v: VideoInfo) -> list[int]:
    """Разумные целевые длинны стороны (не больше 4x от исходника)."""
    base = v.long_side
    cap = min(3840, base * 4)
    return [t for t, _ in TARGETS if base * 1.15 < t <= cap]


def _bpp_rules(v: VideoInfo) -> tuple[int, bool, list[str]]:
    """Запасной вариант, когда кадров ещё нет: шумодав/деблок по битрейту."""
    bpp = v.bit_per_pixel
    if bpp and bpp < 0.10:
        dn, db = 2, True
    elif bpp and bpp < 0.25:
        dn, db = 1, False
    else:
        dn, db = (0 if v.long_side > 720 else 1), False
    why = [f"битрейт на пиксель {bpp:.3f}" if bpp else "битрейт неизвестен"]
    return dn, db, why


def _pick_models(available: Optional[list[str]]) -> tuple[str, str]:
    """Какие модели реально есть в поставке: (натуральная, мягкая).

    По умолчанию (в тестах и CLI) считаем, что доступны обе. В GUI список
    моделей строится по факту, и рекомендовать отсутствующую нельзя — иначе
    программа честно ругается «изменено вручную» и не сохраняет выбор.
    """
    if not available:
        return MODEL_NATURAL, MODEL_SOFT
    natural = MODEL_NATURAL if MODEL_NATURAL in available else available[0]
    soft = MODEL_SOFT if MODEL_SOFT in available else natural
    return natural, soft


def _from_content(v: VideoInfo, c: Content,
                  models: tuple[str, str] = (MODEL_NATURAL, MODEL_SOFT)
                  ) -> tuple[int, bool, str, list[str]]:
    """Шумодав, деблок, AI-модель — по замерам кадра. Возвращает и объяснения."""
    natural, soft = models
    why: list[str] = []
    dn = 0
    deblock = False
    # 1) квадратики сжатия (главный источник «лесенки» по рёбрам объектов)
    if c.blocked_hard:
        deblock = True
        dn = max(dn, 2)
        why.append(f"квадратики сжатия (×{c.block_ratio}) → деблок + чистка")
    elif c.blocked:
        deblock = True
        dn = max(dn, 1)
        why.append(f"слабая сетка сжатия ({c.block_ratio}) → деблок")
    else:
        why.append(f"квадратиков нет (швы {c.block_ratio}) → деблок выключен")
    # 2) зерно/снег
    if c.noise >= NOISE_STRONG:
        dn = max(dn, 2)
        why.append(f"зерно сильное ({c.noise}) → чистим")
    elif c.noise >= NOISE_MILD:
        dn = max(dn, 1)
        why.append(f"зерно слабое ({c.noise}) → лёгкая чистка")
    else:
        if dn > 0:
            why.append(f"шума почти нет ({c.noise}) → чистка только из-за квадратиков")
        else:
            why.append(f"шума почти нет ({c.noise}) → не трогаем")
    # 4) тёмная ночная съёмка телефона: шум в тенях + убитый битрейт
    if c.dark and c.noise >= NOISE_STRONG and (v.bit_per_pixel or 1) < 0.10:
        dn = max(dn, 3)
        why.append(f"ночная съёмка (яркость {c.luma:.0f}, зерно {c.noise}) → чистка посильнее")
    # 5) МЫЛЬНЫЙ источник чистить нельзя: сглаживание поверх мыла = «живопись».
    #    Это правило последнее, чтобы никакие другие соображения его не перебили.
    if c.sharp < BLUR_LAP and dn > 1:
        dn = 1
        why.append(f"мыльный источник (резкость {c.sharp}) → шумодав убран до 1")
    # потолок авторежима — 3: уровень 4 (nlmeans) медленно и превращает кожу в воск
    dn = min(dn, 3)
    
    # 6) выбор AI-модели: учитываем блоки, тип контента, шум
    if c.blocked_hard:
        model = soft
        why.append("сетка сжатия явная → модель «Мягкая реставрация»")
    elif c.flat > 0.6 and c.colors < 30:
        model = natural
        why.append(f"графика/анимация ({c.flat * 100:.0f}% плоских, {c.colors} тонов) → «Натуральная детальность»")
    elif c.noise >= NOISE_STRONG and c.dark and c.sharp < 50:
        model = soft
        why.append(f"тёмная зернистая съёмка → «Мягкая реставрация»")
    else:
        model = natural
        why.append("сетки сжатия нет → модель «Натуральная детальность»")
    return dn, deblock, model, why


def _faces_decision(c: Optional[Content]) -> tuple[bool, str]:
    """Улучшать ли лица — по фактическому присутствию и качеству лиц в кадре."""
    if not c or not c.faces:
        return True, "лица не размечены → включаю на всякий случай"
    f = c.faces
    if f.get("error"):
        # Замер не удался (нет GFPGAN/PyTorch, нет GPU и т.п.). Включать лица
        # вслепую нельзя: обработка упадёт на первом же кадре.
        return False, f"лица проверить не удалось ({f['error']}) → выключено"
    if f.get("count", 0) == 0:
        return False, "лиц в кадре нет"
    if f.get("usable", 0) == 0:
        side = f.get("max_side", 0) or 0
        kind = "мелкие" if side < 110 else "смазаны"
        return False, f"лица {kind} (размер {side:.0f} px)"
    side = f.get("max_side", 0) or 0
    return True, f"лица годные: {f['count']} шт., до {side:.0f} px"


def _rife_decision(v: VideoInfo, c: Optional[Content]) -> tuple[bool, str]:
    fps = v.fps or 25.0
    if fps > 32:
        return False, f"частота {fps:g} к/с и так плавная"
    if v.duration > 3 * 3600:
        return False, "видео слишком длинное"
    
    # Смотрим на пики движения, а не только на медиану
    if c and c.motion_peak > 30:
        if c.motion > 15:  # Большинство кадров быстрое
            return False, f"движения много (типичное {c.motion}, пики {c.motion_peak})"
        else:  # Есть быстрые сцены, но в целом спокойно
            return True, f"есть быстрые сцены (пики {c.motion_peak}), но в основном спокойно ({c.motion})"
    
    if c and c.motion > 20:
        return True, f"движения много ({c.motion}), но частота низкая ({fps:g} к/с)"
    
    return True, f"частота {fps:g} к/с → плавность ×2"


def suggest(v: VideoInfo, c: Optional[Content] = None,
            available_models: Optional[list[str]] = None) -> dict:
    """dict: notes, why, targets, denoise, deblock, model, deint, rife, faces,
    presets {имя: JobSettings}, recommended."""
    models = _pick_models(available_models)
    notes = list(v.notes)
    if c and c.ok:
        denoise, deblock, model, why = _from_content(v, c, models)
        notes += explain(c)
    else:
        denoise, deblock, why = _bpp_rules(v)
        model = models[0]
        why = ["видео ещё разбирается — первичный подбор по битрейту"]
    if available_models and MODEL_NATURAL not in available_models:
        why.append(f"модели «Натуральная детальность» нет в поставке → "
                   f"беру {models[0]}")
    deint = v.is_interlaced
    if deint:
        why.append("развёртка межстрочная → деинтерлейс включён")
    rife, why_rife = _rife_decision(v, c)
    why.append(why_rife)
    faces, why_faces = _faces_decision(c)
    why.append(why_faces)

    targets = suggest_targets(v)
    rec = targets[-1] if targets else 0
    if not targets:
        why.append("разрешение уже большое — оставляем как есть, только реставрация")
    why.append(f"разумный максимум по AI = ×4 от {v.long_side} px → цель {rec or '—'}")

    base = JobSettings(denoise=denoise, deblock=deblock, upscaler=model,
                       deinterlace="auto", rife=rife, faces=faces)

    cons = JobSettings(**dict(base.__dict__))
    cons.target_long = targets[0] if targets else 0
    cons.denoise = min(denoise, 1)
    cons.rife = False
    cons.quality = "fast"

    bal = JobSettings(**dict(base.__dict__))
    bal.target_long = rec
    bal.quality = "ultra"                # рекомендация = максимум качества записи

    mx = JobSettings(**dict(base.__dict__))
    mx.target_long = targets[-1] if targets else min(3840, v.long_side * 4)
    mx.rife = True                       # «Максимум» = плавность всегда
    mx.faces = faces                     # но не туда, где будут куклы
    if c and c.ok and c.noise >= NOISE_STRONG and not c.blocked_hard:
        mx.denoise = max(denoise, 2)
    mx.quality = "ultra"

    # Умный выбор рекомендованного пресета
    recommended = PRESET_BALANCED  # дефолт
    if c and c.ok:
        # Убитый источник → нужен максимум
        if c.blocked_hard or (c.noise >= NOISE_STRONG and c.dark):
            recommended = PRESET_MAX
            why.append("источник повреждён → рекомендую «Максимум»")
        # Короткое чистое видео → можно без компромиссов
        elif v.duration < 300 and not c.blocked and c.noise < NOISE_MILD:
            recommended = PRESET_MAX
            why.append("видео короткое и чистое → «Максимум»")
        # Длинное или среднее — баланс
        else:
            why.append("баланс скорости и качества → «Сбалансированный»")
    
    presets = {PRESET_CONSERV: cons, PRESET_BALANCED: bal, PRESET_MAX: mx}
    return {
        "notes": notes,
        "why": why,
        "targets": targets,
        "denoise": denoise,
        "deblock": deblock,
        "model": model,
        "deint": deint,
        "rife": rife,
        "faces": faces,
        "presets": presets,
        "recommended": recommended,
        "analysis": c,
    }
