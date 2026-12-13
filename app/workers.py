# -*- coding: utf-8 -*-
"""Фоновые потоки: предпросмотр и полная обработка."""
from __future__ import annotations

import threading

from PySide6.QtCore import QThread, Signal

from engine.analyze import Content, measure
from engine.pipeline import (Cancelled, ClipWindow, EngineError, run_job)
from engine.preview import generate_preview


class AnalyzeWorker(QThread):
    """Замеры содержимого видео (шум, квадратики, лица) — чтобы окно не зависело.

    Именно эти замеры дальше решают, что чинить: без них авто-подбор опирается
    только на битрейт и может испортить хорошее видео лишней чисткой.
    """
    done = Signal(object)        # engine.analyze.Content

    def __init__(self, video: str, info, want_faces: bool = True, parent=None):
        super().__init__(parent)
        self.video, self.info, self.want_faces = video, info, want_faces

    def run(self) -> None:
        try:
            self.done.emit(measure(self.video, self.info,
                                   want_faces=self.want_faces))
        except Exception:            # замеры — не повод ронять приложение
            self.done.emit(Content())


class PreviewWorker(QThread):
    done = Signal(dict)
    fail = Signal(str)
    stage = Signal(str)

    def __init__(self, video: str, settings, t: float, parent=None):
        super().__init__(parent)
        self.video, self.st, self.t = video, settings, t

    def run(self) -> None:
        try:
            self.done.emit(generate_preview(self.video, self.st, self.t,
                                            report=self.stage.emit))
        except EngineError as e:
            self.fail.emit(str(e))
        except Exception as e:  # noqa: BLE001
            self.fail.emit(f"Непредвиденная ошибка предпросмотра: {e}")


class ProcessWorker(QThread):
    """Прогон конвейера: либо всё видео, либо короткий пробник (clip) —
    и то, и другое одним и тем же кодом, чтобы пробник показывал правду."""
    progress = Signal(str, float, str)
    done = Signal(str)
    fail = Signal(str)
    cancelled = Signal()

    def __init__(self, video: str, settings, parent=None,
                 clip: ClipWindow | None = None):
        super().__init__(parent)
        self.video, self.st, self.clip = video, settings, clip
        self.cancel_event = threading.Event()

    def cancel(self) -> None:
        self.cancel_event.set()

    def run(self) -> None:
        try:
            out = run_job(self.video, self.st,
                          on_progress=lambda s, f, m: self.progress.emit(s, f, m),
                          cancel=self.cancel_event, clip=self.clip)
            self.done.emit(str(out))
        except Cancelled:
            self.cancelled.emit()
        except EngineError as e:
            self.fail.emit(str(e))
        except Exception as e:  # noqa: BLE001
            self.fail.emit(f"Непредвиденная ошибка: {e}")
