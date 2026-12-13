# -*- coding: utf-8 -*-
"""Потоки вывода и лог-файл для оконной (без консоли) сборки.

В замороженном ``SuperVideo.exe`` (и при запуске через pythonw.exe) ``sys.stdout``
и ``sys.stderr`` равны ``None``. Любая библиотека, которая делает ``print(...)``
или пишет в stderr (facexlib при скачивании модели, tqdm, logging), падает с
``'NoneType' object has no attribute 'write'``. Поэтому подставляем файл-лог.
"""
from __future__ import annotations

import os
import sys
import tempfile
import traceback
from pathlib import Path

_MAX_LOG_BYTES = 5 * 1024 * 1024


def log_path() -> Path:
    base = os.environ.get("LOCALAPPDATA")
    root = (Path(base) / "SuperVideo" / "logs" if base
            else Path(tempfile.gettempdir()) / "SuperVideo" / "logs")
    root.mkdir(parents=True, exist_ok=True)
    return root / "app.log"


def ensure_streams() -> Path | None:
    """Дать stdout/stderr хоть какой-то приёмник и настроить лог исключений."""
    if sys.stdout is not None and sys.stderr is not None:
        return None
    stream = None
    path = None
    try:
        path = log_path()
        if path.exists() and path.stat().st_size > _MAX_LOG_BYTES:
            backup = path.with_name("app.1.log")
            backup.unlink(missing_ok=True)
            path.replace(backup)
        stream = open(path, "a", encoding="utf-8", errors="replace",
                      buffering=1)
    except OSError:
        try:
            stream = open(os.devnull, "w", encoding="utf-8")
        except OSError:
            return None
    if sys.stdout is None:
        sys.stdout = stream
    if sys.stderr is None:
        sys.stderr = stream

    def unhandled(exc_type, exc, tb):
        try:
            traceback.print_exception(exc_type, exc, tb)
        except Exception:  # noqa: BLE001
            pass

    sys.excepthook = unhandled
    return path
