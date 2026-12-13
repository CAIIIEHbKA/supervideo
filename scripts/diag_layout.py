# -*- coding: utf-8 -*-
"""Диагностика вёрстки: печатает геометрию ключевых виджетов окна.

Запуск:  python scripts/diag_layout.py [видео.mp4]
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from PySide6.QtCore import QTimer                      # noqa: E402
from PySide6.QtWidgets import QApplication             # noqa: E402

from app import theme                                  # noqa: E402
from app.main_window import MainWindow                  # noqa: E402

app = QApplication([sys.argv[0]])
app.setStyle("Fusion")
app.setPalette(theme.light_palette())
app.setStyleSheet(theme.LIGHT_QSS)
w = MainWindow()
w.show()
if len(sys.argv) > 1:
    w.open_video(sys.argv[1])


def dump() -> None:
    print("window:", w.size().width(), "x", w.size().height())
    print("window pos:", w.mapToGlobal(w.rect().topLeft()).x(),
          w.mapToGlobal(w.rect().topLeft()).y())
    for name in ("btn_start", "pbar", "lbl_status", "btn_open", "lbl_mem",
                 "lbl_summary", "lbl_rec", "cmp", "btn_prev_retry"):
        obj = getattr(w, name, None)
        if obj is None:
            print(name, "MISSING")
            continue
        tl = obj.mapToGlobal(obj.rect().topLeft())
        print(f"{name}: pos=({tl.x()},{tl.y()}) size="
              f"{obj.width()}x{obj.height()} visible={obj.isVisible()}")
    print("screen avail:", app.primaryScreen().availableGeometry())
    app.quit()


QTimer.singleShot(2500, dump)
app.exec()
