# -*- coding: utf-8 -*-
"""Поиск внешних исполняемых файлов и пользовательского runtime."""
from __future__ import annotations

import glob
import os
import shutil
import sys
from dataclasses import dataclass
from pathlib import Path

IS_FROZEN = bool(getattr(sys, "frozen", False))
APP_ROOT = (Path(sys.executable).parent if IS_FROZEN
            else Path(__file__).resolve().parents[1])
SOURCE_ROOT = Path(__file__).resolve().parents[1]
BUNDLE_ROOT = APP_ROOT / "_internal"


def _local_appdata() -> Path:
    return Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData" / "Local"))


def runtime_root() -> Path:
    """Каталог, которым владеет менеджер компонентов."""
    override = os.environ.get("SUPERVIDEO_RUNTIME")
    if override:
        return Path(override).expanduser()
    if IS_FROZEN:
        return _local_appdata() / "SuperVideo" / "runtime"
    # В dev-режиме уже скачанные project-local tools остаются рабочими.
    return SOURCE_ROOT


ROOT = BUNDLE_ROOT if IS_FROZEN else SOURCE_ROOT
TOOLS = runtime_root() / "tools"
WORK = ((_local_appdata() / "SuperVideo" / "work")
        if IS_FROZEN else SOURCE_ROOT / "work")
FACE_RUNTIME = runtime_root() / "face"
GFPGAN_WEIGHT = "GFPGANv1.4.pth"
DETECTOR_WEIGHT = "detection_Resnet50_Final.pth"


def _first_with(name: str, candidates: tuple[Path, ...], fallback: Path) -> Path:
    for directory in candidates:
        if (directory / name).exists():
            return directory
    return fallback


# В dev-режиме лицо-модель исторически лежит в weights\, а детектор и парсер
# facexlib скачивались в gfpgan\weights рядом с рабочей папкой. В
# установленной программе всё лежит в runtime\face\weights.
_WEIGHT_DIRS = (FACE_RUNTIME / "weights", SOURCE_ROOT / "weights",
                SOURCE_ROOT / "gfpgan" / "weights")
# Модель GFPGAN
WEIGHTS = _first_with(GFPGAN_WEIGHT, _WEIGHT_DIRS, FACE_RUNTIME / "weights")
# Каталог для моделей facexlib (детектор лиц + парсер): GFPGANer получает его
# явно, иначе facexlib пишет их в gfpgan\weights относительно ТЕКУЩЕЙ папки,
# а у установленной программы текущая папка может быть вообще не записываемой.
FACE_MODELS = _first_with(DETECTOR_WEIGHT, _WEIGHT_DIRS, WEIGHTS)

VIDEO_EXTS = {".mp4", ".mkv", ".mov", ".avi", ".webm", ".m4v", ".wmv", ".ts", ".mts", ".flv", ".mpg", ".mpeg", ".mp2ts", ".3gp"}


class ToolNotFound(RuntimeError):
    """Не найден необходимый внешний исполнительный файл."""


def _tool_roots() -> list[Path]:
    roots = [runtime_root()]
    for root in (BUNDLE_ROOT, SOURCE_ROOT):
        if root not in roots:
            roots.append(root)
    return roots


def _find_ffmpeg_pair() -> tuple[Path, Path]:
    # Сначала внешний runtime, затем старый bundled/dev fallback.
    for root in _tool_roots():
        ffmpeg = root / "tools" / "ffmpeg" / "bin" / "ffmpeg.exe"
        ffprobe = root / "tools" / "ffmpeg" / "bin" / "ffprobe.exe"
        if ffmpeg.exists() and ffprobe.exists():
            return ffmpeg, ffprobe
    
    # Затем в системе
    exe = shutil.which("ffmpeg")
    ffp = shutil.which("ffprobe")
    if exe and ffp:
        return Path(exe), Path(ffp)
    
    # Затем в локальных папках
    patterns = [
        os.path.expandvars(
            r"%LOCALAPPDATA%\Microsoft\WinGet\Packages\Gyan.FFmpeg*\**\bin\ffmpeg.exe"
        ),
        r"C:\ffmpeg\bin\ffmpeg.exe",
        str(runtime_root() / "tools" / "ffmpeg" / "bin" / "ffmpeg.exe"),
    ]
    for pat in patterns:
        hits = sorted(glob.glob(pat))
        if hits:
            d = Path(hits[0]).parent
            ffprobe = d / "ffprobe.exe"
            if ffprobe.exists():
                return Path(hits[0]), ffprobe
    raise ToolNotFound(
        "Не найден FFmpeg. Установите его командой: winget install Gyan.FFmpeg"
    )


@dataclass(frozen=True)
class ToolPaths:
    ffmpeg: Path
    ffprobe: Path
    realesrgan: Path
    realesrgan_models: Path
    rife: Path
    rife_root: Path


_cache: ToolPaths | None = None


def clear_tools_cache() -> None:
    """Забыть пути после установки runtime без перезапуска оболочки."""
    global _cache
    _cache = None


def _find_ai_tool(name: str) -> tuple[Path, Path]:
    for root in _tool_roots():
        directory = root / "tools" / name
        executable = directory / f"{name}-ncnn-vulkan.exe"
        if executable.exists():
            if name == "realesrgan":
                return executable, directory / "models"
            return executable, directory
    raise ToolNotFound(
        f"Не найден компонент {name}. Откройте «Компоненты» и установите его.")


def _has_tool(tools: ToolPaths, name: str) -> bool:
    value = {"ffmpeg": tools.ffmpeg, "realesrgan": tools.realesrgan,
             "rife": tools.rife}.get(name)
    return value is not None and Path(value).exists()


def get_tools(*required: str) -> ToolPaths:
    """Возвращает пути к запрошенным инструментам.

    Без аргументов сохраняется старое поведение и требуются все инструменты.
    Модули UI и probe могут запросить только FFmpeg.
    """
    global _cache
    required = tuple(required) or ("ffmpeg", "realesrgan", "rife")
    if _cache is not None and all(_has_tool(_cache, item) for item in required):
        return _cache
    ffmpeg, ffprobe = _find_ffmpeg_pair()
    realesrgan = realesrgan_models = rife = rife_root = None
    if "realesrgan" in required:
        realesrgan, realesrgan_models = _find_ai_tool("realesrgan")
    else:
        try:
            realesrgan, realesrgan_models = _find_ai_tool("realesrgan")
        except ToolNotFound:
            pass
    if "rife" in required:
        rife, rife_root = _find_ai_tool("rife")
    else:
        try:
            rife, rife_root = _find_ai_tool("rife")
        except ToolNotFound:
            pass
    _cache = ToolPaths(
        ffmpeg=ffmpeg,
        ffprobe=ffprobe,
        realesrgan=realesrgan,
        realesrgan_models=realesrgan_models,
        rife=rife,
        rife_root=rife_root,
    )
    return _cache


def available_components() -> dict[str, bool]:
    """Быстрая проверка без исключений, пригодная для UI."""
    result = {"ffmpeg": False, "realesrgan": False, "rife": False,
              "pytorch": False, "gfpgan": False}
    try:
        t = get_tools("ffmpeg")
        result["ffmpeg"] = bool(t.ffmpeg and t.ffprobe)
    except ToolNotFound:
        pass
    for name in ("realesrgan", "rife"):
        try:
            _find_ai_tool(name)
            result[name] = True
        except ToolNotFound:
            pass
    try:
        import importlib.util
        result["pytorch"] = (importlib.util.find_spec("torch") is not None
                              and importlib.util.find_spec("torchvision") is not None)
        result["gfpgan"] = (result["pytorch"]
                            and importlib.util.find_spec("gfpgan") is not None)
    except (ImportError, ValueError):
        pass
    return result


_RIFE_MODELS: list[str] = ["rife-v4.6", "rife-v4", "rife", "rife-v3.1", "rife-v3.0",
                           "rife-v2.4", "rife-v2.3", "rife-v2", "rife-anime",
                           "rife-HD", "rife-UHD"]


def rife_models() -> list[str]:
    """Доступные модели RIFE (отключённые фильтруются по факту наличия)."""
    try:
        _, root = _find_ai_tool("rife")
    except ToolNotFound:
        return []
    return [m for m in _RIFE_MODELS if (root / m).exists()]


def realesrgan_models() -> list[str]:
    """Модели RealESRGAN, доступные в дистрибутиве (порядок = приоритет в UI)."""
    try:
        _, models = _find_ai_tool("realesrgan")
    except ToolNotFound:
        return []
    res: list[str] = []
    if (models / "4x-UltraSharp.param").exists():
        res.append("4x-UltraSharp")          # натуральная детальность, дефолт
    if (models / "realesrgan-x4plus.param").exists():
        res.append("realesrgan-x4plus")      # мягкая реставрация
    if (models / "realesrnet-x4plus.param").exists():
        res.append("realesrnet-x4plus")      # быстрая сетевая (есть не везде)
    return res


def is_video_file(path: str | Path) -> bool:
    return Path(path).suffix.lower() in VIDEO_EXTS
