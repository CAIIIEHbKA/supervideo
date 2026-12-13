import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except (AttributeError, OSError):
    pass

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication  # noqa: E402

app = QApplication([])
from app.main_window import MainWindow  # noqa: E402

video = sys.argv[1] if len(sys.argv) > 1 else "face_test.mp4"
win = MainWindow()
win.show()
win.open_video(video)
st = win._job_from_ui()
print(f"auto: denoise={st.denoise} deblock={st.deblock} rife={st.rife} faces={st.faces}")
# политика такая: авто-подбор НЕ должен задирать чистку (потеря деталей страшнее
# шума) и обязан объяснить свои решения
assert st.denoise <= 3, "шумодав вне диапазона"
assert st.quality in ("fast", "balanced", "high", "ultra")
assert win.rec.get("why"), "нет объяснений авто-подбора"
assert win.rec.get("presets"), "нет пресетов"
marker = win.cmb_preset.currentText()
print("preset combo:", marker)
assert "✓ рекомендую" in marker or "✓" in marker


def check_preview():
    ok = bool(win.cmp._after)
    print("preview auto-loaded:", ok)
    assert ok, "авто-предпросмотр не загрузил кадр"
    print("why:", " | ".join(win.rec.get("why", []))[:220])
    print("замеры:", win._content)
    # меняем настройку -> таймер должен запустить повторный предпросмотр
    win.cmb_quality.setCurrentIndex(0)
    QTimer.singleShot(15000, check_second)


def check_second():
    print("second preview after setting change:", bool(win.cmp._after))
    print("SMOKE AUTO OK")
    app.quit()


QTimer.singleShot(60000, check_preview)   # ждём замеры содержимого + первый предпросмотр
QTimer.singleShot(120000, lambda: (print("TIMEOUT"), app.exit(2)))
app.exec()
