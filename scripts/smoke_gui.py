# -*- coding: utf-8 -*-
"""Смоук-тест GUI без показа окна: сборка окна, загрузка видео, предпросмотр, настройки."""
import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except (AttributeError, OSError):
    pass

from PySide6.QtWidgets import QApplication  # noqa: E402

app = QApplication([])

from app.main_window import MainWindow  # noqa: E402
from engine.preview import generate_preview  # noqa: E402

win = MainWindow()
video = sys.argv[1] if len(sys.argv) > 1 else "test_clip10.mp4"
win.open_video(video)
assert win.info is not None, "видео не загрузилось"
print("props:", win.prop_labels["size"].text(), "|", win.prop_labels["fps"].text())
print("notes:", win.lbl_notes.text().replace("\n", " / "))
print("targets:", [win.cmb_target.itemData(i) for i in range(win.cmb_target.count())])

st = win._job_from_ui()
print("job:", st)
assert st.output_dir, "output_dir пуст"

res = generate_preview(video, st, t=win.sld_pos.value() / 1000.0)
assert Path(res["before"]).exists() and Path(res["after"]).exists()
print("preview OK:", res["before"], "->", res["after"])
win.cmp.load(res["before"], res["after"])

# смена пресетов не ломает UI
for name in ("Аккуратный", "Максимум", "Сбалансированный"):
    win.cmb_preset.setCurrentText(name)
    s = win._job_from_ui()
    print(f"preset {name}: target={s.target_long} denoise={s.denoise} rife={s.rife} q={s.quality}")
print("SMOKE OK")
