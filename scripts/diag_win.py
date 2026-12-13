import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
except (AttributeError, OSError):
    pass

from PySide6.QtWidgets import QApplication
app = QApplication([])
print("QApplication OK")
from app.main_window import MainWindow
w = MainWindow()
print("MainWindow created")
w.show()
print("shown")
import PySide6.QtCore as qc
qc.QTimer.singleShot(2500, app.quit)
code = app.exec()
print("exec code:", code)
