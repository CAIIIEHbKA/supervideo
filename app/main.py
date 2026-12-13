# -*- coding: utf-8 -*-
"""Точка входа: python -m app.main [видеофайл]"""
from __future__ import annotations

import json
import os
import sys
import tempfile
from pathlib import Path

from engine.applog import ensure_streams

ensure_streams()

from PySide6.QtCore import QLockFile, QTimer
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication, QMessageBox

from app import theme
from app.components_dialog import ComponentsDialog
from app.main_window import MainWindow
from engine.components import ComponentError, cleanup_stale, statuses
from engine.paths import ROOT as APP_ROOT


def selfcheck(target: str, video: str | None = None) -> int:
    """Записать состояние runtime в JSON и выйти без окна.

    Нужно, чтобы диагностировать установленную программу без консоли:
    ``SuperVideo.exe --selfcheck D:\\diag.json``.
    """
    path = Path(target)
    path.parent.mkdir(parents=True, exist_ok=True)

    def note(stage: str) -> None:
        # Пишем после каждого шага: если программа упадёт на конкретном
        # импорте, в файле останется последний пройденный этап.
        path.write_text(json.dumps({"stage": stage}, ensure_ascii=False),
                        encoding="utf-8")

    note("start")
    data: dict = {"frozen": bool(getattr(sys, "frozen", False)),
                  "executable": sys.executable, "python": sys.version}
    if os.environ.get("SUPERVIDEO_DEBUG_IMPORT"):
        import traceback
        from engine.faces import _add_runtime_packages
        _add_runtime_packages()
        try:
            note("direct torch import")
            import torch
            data["torch_direct"] = torch.__version__
            data["cuda"] = torch.cuda.is_available()
            import torchvision
            data["torchvision_direct"] = torchvision.__version__
            import numpy
            data["numpy_direct"] = numpy.__version__
        except BaseException:  # noqa: BLE001
            data["torch_traceback"] = traceback.format_exc()
    if os.environ.get("SUPERVIDEO_DEBUG_FACE"):
        import time as _time
        import traceback
        from engine.faces import get_restorer
        try:
            note("gfpgan load")
            started = _time.time()
            restorer = get_restorer()
            data["face_engine"] = type(restorer).__name__
            data["face_load_secs"] = round(_time.time() - started, 1)
        except BaseException:  # noqa: BLE001
            data["face_traceback"] = traceback.format_exc()
    try:
        from engine.faces import pytorch_status
        note("faces module imported")
        ready, detail = pytorch_status()
        note(f"pytorch_status: {ready} {detail}")
    except BaseException as exc:  # noqa: BLE001
        note(f"pytorch_status failed: {exc}")
    try:
        data["components"] = [
            {"id": item.spec.id, "ready": item.ready, "detail": item.detail}
            for item in statuses()
        ]
        note("statuses done")
    except BaseException as exc:  # noqa: BLE001
        data["components_error"] = str(exc)
    try:
        from engine.paths import FACE_MODELS, WEIGHTS
        data["weights"] = str(WEIGHTS)
        data["face_models"] = str(FACE_MODELS)
    except Exception as exc:  # noqa: BLE001
        data["paths_error"] = str(exc)
    if video:
        try:
            from engine.probe import probe
            info = probe(video)
            data["video"] = {"path": video, "w": info.display_w,
                             "h": info.display_h, "fps": info.fps,
                             "duration": info.duration}
        except Exception as exc:  # noqa: BLE001
            data["video_error"] = str(exc)
    try:
        from engine.memory import gpu_mem
        data["gpu_mem"] = gpu_mem()
    except Exception as exc:  # noqa: BLE001
        data["gpu_error"] = str(exc)
    path = Path(target)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2),
                    encoding="utf-8")
    return 0


def main() -> int:
    if len(sys.argv) > 1 and sys.argv[1] == "--selfcheck":
        target = (sys.argv[2] if len(sys.argv) > 2 else
                  str(Path(tempfile.gettempdir()) / "supervideo_selfcheck.json"))
        video = sys.argv[3] if len(sys.argv) > 3 else None
        return selfcheck(target, video)
    app = QApplication(sys.argv)
    app.setApplicationName("SuperVideo")
    icon_path = APP_ROOT / "branding" / "icon.ico"
    window_icon = QIcon(str(icon_path)) if icon_path.exists() else QIcon()
    if not window_icon.isNull():
        app.setWindowIcon(window_icon)
    # одна копия приложения: иначе старые окна путают с новыми
    lock = QLockFile(str(Path(tempfile.gettempdir()) / "supervideo_single.lock"))
    lock.setStaleLockTime(10000)
    if not lock.tryLock(100):
        QMessageBox.warning(
            None, "SuperVideo",
            "Такое окно уже открыто на этом компьютере.\n\n"
            "Закрой старое окно и запусти заново — иначе непонятно,"
            " в каком из окон ты работаешь.")
        return 0
    app._supervideo_lock = lock
    app.setStyle("Fusion")
    app.setPalette(theme.light_palette())
    app.setStyleSheet(theme.LIGHT_QSS)
    win = MainWindow()
    if not window_icon.isNull():
        win.setWindowIcon(window_icon)
    win.show()
    try:
        cleanup_stale()
    except OSError:
        pass
    try:
        needs_runtime = any(not item.ready for item in statuses())
    except ComponentError as exc:
        QMessageBox.critical(win, "Не удалось проверить runtime", str(exc))
        needs_runtime = True

    def open_requested_video() -> None:
        if len(sys.argv) <= 1:
            return
        try:
            ready = all(item.ready for item in statuses())
        except ComponentError:
            ready = False
        if ready:
            win.open_video(sys.argv[1])

    if needs_runtime:
        def install_runtime() -> None:
            ComponentsDialog(win).exec()
            open_requested_video()
        QTimer.singleShot(0, install_runtime)
    else:
        open_requested_video()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
