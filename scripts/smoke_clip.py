# -*- coding: utf-8 -*-
"""Смоук GUI-потока «пробное видео → решение пользователя».

Проверяет ровно то, о чём просил заказчик:
  1) галочка «Сначала сделать пробное видео» + выбор длительности (20 с по умолчанию);
  2) по кнопке «УЛУЧШИТЬ ВИДЕО» сначала гонится КОРОТКИЙ пробник, а не всё видео;
  3) ответ «НЕ устраивает» → пробник удалён, полное видео НЕ запущено, окно вернулось
     к настройкам и честно об этом сказало;
  4) ответ «устраивает» → пробник удалён, сразу стартует полное видео С ТЕМИ ЖЕ
     настройками, результат в выбранной папке, пробников в ней нет;
  5) вторую обработку поверх идущей запустить нельзя.

Рендер здесь имитируется (FakeWorker) — быстро и без GPU; настоящий рендер и
правильность отрезка проверяет scripts/test_clip.py. Диалог просмотра — заглушка,
потому что видео смотрит человек.
Запуск: .venv\\Scripts\\python.exe scripts\\smoke_clip.py [видео]
"""
from __future__ import annotations

import os
import sys
import threading
import time
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))
try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
except (AttributeError, OSError):
    pass

from PySide6.QtCore import QTimer, QThread, Signal            # noqa: E402
from PySide6.QtWidgets import QApplication, QDialog, QMessageBox  # noqa: E402

app = QApplication([])                                    # noqa: E402
import app.main_window as mw                              # noqa: E402
from engine.pipeline import CLIP_DIR                      # noqa: E402
from engine.settings import JobSettings                   # noqa: E402

OUT = ROOT / "work" / "_clip_check" / "gui_out"
FIELDS = ("target_long", "upscaler", "denoise", "deblock", "deinterlace",
          "rife", "rife_model", "faces", "quality")
fails: list[str] = []
msgs: list[str] = []


def check(name: str, ok: bool, extra: str = "") -> None:
    print(("  ✓ " if ok else "  ✗ ") + name + (f"  [{extra}]" if extra else ""))
    if not ok:
        fails.append(name)


# --- заглушки: окно просмотра смотрит человек, рендер тут не нужен ---------
class StubDialog:
    answer = QDialog.Rejected
    seen: dict = {}

    def __init__(self, path, parent=None, details=""):
        StubDialog.seen = {"path": str(path), "details": details}

    def exec(self):
        return StubDialog.answer

    def deleteLater(self):
        pass


class FakeWorker(QThread):
    """Имитация прогона: тот же интерфейс, что у ProcessWorker, но без GPU."""
    progress = Signal(str, float, str)
    done = Signal(str)
    fail = Signal(str)
    cancelled = Signal()
    clip_st: JobSettings | None = None       # настройки, на которых смотрели пробник

    def __init__(self, video, settings, parent=None, clip=None):
        super().__init__(parent)
        self.video, self.st, self.clip = video, settings, clip
        self.cancel_event = threading.Event()

    def cancel(self) -> None:
        self.cancel_event.set()

    def run(self) -> None:
        if self.clip:
            FakeWorker.clip_st = self.st
            CLIP_DIR.mkdir(parents=True, exist_ok=True)
            p = CLIP_DIR / (f"ПРОБНИК_fake_{self.clip.duration:.0f}сек_"
                            f"с_{self.clip.start:.0f}сек.mp4")
        else:
            OUT.mkdir(parents=True, exist_ok=True)
            p = OUT / "fake_full_640x360_25fps_upsc.mp4"
        p.write_bytes(b"fake-video-bytes")
        time.sleep(0.5)
        self.progress.emit("AI-апскейл (RealESRGAN)", 0.5, "имитация")
        time.sleep(0.3)
        self.done.emit(str(p))


mw.ClipReviewDialog = StubDialog
mw.ProcessWorker = FakeWorker


def _q(*a, **k):
    msgs.append(f"question: {a[2] if len(a) > 2 else ''}")
    return QMessageBox.Yes


def _c(*a, **k):
    msgs.append(f"critical: {a[2] if len(a) > 2 else ''}")
    return QMessageBox.Ok


def _w(*a, **k):
    msgs.append(f"warning: {a[2] if len(a) > 2 else ''}")
    return QMessageBox.Yes


QMessageBox.question = staticmethod(_q)
QMessageBox.critical = staticmethod(_c)
QMessageBox.warning = staticmethod(_w)


def source_video() -> Path:
    arg = next((a for a in sys.argv[1:] if not a.startswith("-")), "")
    if arg:
        return Path(arg)
    p = ROOT / "work" / "_clip_check" / "src30.mp4"
    if not p.exists():
        from test_clip import make_source
        p = make_source()
    return p


def main() -> int:
    vid = source_video()
    OUT.mkdir(parents=True, exist_ok=True)
    for f in list(OUT.glob("*.mp4")) + list(CLIP_DIR.glob("ПРОБНИК*")):
        f.unlink(missing_ok=True)

    win = mw.MainWindow()
    win.show()
    win._preview_timer.stop()
    win._auto_preview = lambda: None          # кадровые превью тут не проверяем
    win.open_video(str(vid))
    win.ed_outdir.setText(str(OUT))

    win.cmb_target.setCurrentIndex(win.cmb_target.findData(0))   # без увеличения
    win.cmb_quality.setCurrentIndex(win.cmb_quality.findData("fast"))
    win.chk_rife.setChecked(False)
    win.chk_faces.setChecked(False)
    win.chk_deblock.setChecked(False)
    win.chk_clip.setChecked(True)
    i = win.cmb_clip_secs.findData(10)
    win.cmb_clip_secs.setCurrentIndex(i if i >= 0 else 0)
    win.sld_pos.setValue(9000)                                   # старт с 9 с

    print(f"видео: {vid.name} · {win.info.duration:.1f} с")
    check("есть галочка «Сначала сделать пробное видео»",
          getattr(win, "chk_clip", None) is not None and win.chk_clip.isChecked())
    check("по умолчанию 20 сек", mw.CLIP_DEFAULT == 20, str(mw.CLIP_DEFAULT))
    check("выбор длительности: 10/20/30/60 сек",
          [win.cmb_clip_secs.itemData(k) for k in range(win.cmb_clip_secs.count())]
          == [10, 20, 30, 60])
    win._sync_clip_caption()
    check("кнопка называется по-человечески",
          "пробное видео 10 сек" in win.btn_clip.text().lower(), win.btn_clip.text())
    cw = win._clip_window()
    check("пробник = 10 с с 9 с (куда поставлен ползунок)",
          cw is not None and abs(cw.start - 9.0) < 0.01
          and abs(cw.duration - 10.0) < 0.01, str(cw))
    check("в сводке видно, сколько стоит пробник",
          "%" in win.lbl_summary.text(),
          win.lbl_summary.text().replace("\n", " ")[:90])

    # ---------- фаза 1: ответ «НЕ устраивает» ----------
    StubDialog.answer = QDialog.Rejected
    win._on_start()
    ph = {"p": 1, "t0": time.time(), "idle": 0, "saw_probe": False,
          "guarded": False}

    def poll() -> None:
        busy = bool(win._proc and win._proc.isRunning())
        txt = win.lbl_status.text()
        if "ПРОБНОЕ ВИДЕО" in txt or FakeWorker.clip_st is not None:
            ph["saw_probe"] = True
        if busy:
            if ph["p"] == 1 and not ph["guarded"]:      # вторая попытка запуска
                win._on_start()
                ph["guarded"] = "Уже идёт обработка" in win.lbl_status.text()
            ph["idle"] = 0
            if time.time() - ph["t0"] > 240:
                fails.append(f"таймаут фазы {ph['p']}")
                app.exit(2)
            return
        ph["idle"] += 1
        if ph["idle"] < 2:            # ждём, пока отработает слот «готово»
            return
        if ph["p"] == 1:
            p = StubDialog.seen.get("path", "")
            check("сначала показали пробник, а не всё видео", ph["saw_probe"] and bool(p),
                  txt[:70])
            check("нельзя запустить вторую обработку поверх идущей", ph["guarded"])
            check("в окне просмотра есть оценка «сколько займёт всё видео»",
                  "Всё видео:" in StubDialog.seen.get("details", ""),
                  StubDialog.seen.get("details", "").replace("\n", " ")[:110])
            check("по ответу «не устраивает» пробник удалён",
                  bool(p) and not Path(p).exists(), p)
            check("в work\\probniki пусто", not list(CLIP_DIR.glob("ПРОБНИК*")),
                  str([q.name for q in CLIP_DIR.glob("ПРОБНИК*")]))
            check("полное видео НЕ запускалось", not list(OUT.glob("*.mp4")),
                  str([q.name for q in OUT.glob("*.mp4")]))
            check("окно вернулось к настройкам",
                  win.btn_start.isEnabled() and win.chk_clip.isEnabled()
                  and win.cmb_target.isEnabled())
            check("сказано честно, что ничего не запускалось",
                  "НЕ запускалось" in win.lbl_status.text(),
                  win.lbl_status.text()[:110])
            if fails:
                app.exit(1)
            ph["p"], ph["t0"], ph["idle"] = 2, time.time(), 0
            StubDialog.answer = QDialog.Accepted
            win._on_start()
            return
        outs = list(OUT.glob("*.mp4"))
        p = StubDialog.seen.get("path", "")
        st = FakeWorker.clip_st
        check("по ответу «устраивает» стартовало полное видео",
              len(outs) == 1, str([q.name for q in outs]))
        check("пробник удалён и после согласия", bool(p) and not Path(p).exists())
        check("пробника нет в папке результата",
              all(not q.name.startswith("ПРОБНИК") for q in outs))
        check("полное видео идёт на ТЕХ ЖЕ настройках, что показывали в пробнике",
              st is not None and all(getattr(win._job_from_ui(), f) == getattr(st, f)
                                     for f in FIELDS),
              str({f: getattr(st, f) for f in ("target_long", "quality", "rife")}))
        check("в статусе — «Готово»", "Готово" in win.lbl_status.text(),
              win.lbl_status.text()[:80])
        check("ошибок и предупреждений не было", not msgs, " | ".join(msgs)[:200])
        app.exit(0 if not fails else 1)

    t = QTimer()
    t.setInterval(150)
    t.timeout.connect(poll)
    t.start()
    app.exec()
    print("\n" + ("SMOKE CLIP OK" if not fails
                  else "SMOKE CLIP ПРОВАЛ: " + ", ".join(fails)))
    sys.stdout.flush()
    # выходим жёстко: в этом тесте подменены QMessageBox и класс прогона, и их
    # «разрушение» на ровном месте роняет интерпретатор уже ПОСЛЕ всех проверок
    os._exit(0 if not fails else 1)


if __name__ == "__main__":
    raise SystemExit(main())
