# -*- coding: utf-8 -*-
"""Просмотр пробного видео перед полной обработкой.

Смысл: покачать 10–60 секунд результата во весь экран и ЧЕСТНО решить —
«всё устраивает, гони полное видео» или «не устраивает, я меняю настройки».
Пробник всё равно потом удаляется: он нужен только чтобы посмотреть.
"""
from __future__ import annotations

import os

from PySide6.QtCore import Qt, QUrl, QTimer
from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer
from PySide6.QtMultimediaWidgets import QVideoWidget
from PySide6.QtWidgets import (QCheckBox, QDialog, QHBoxLayout, QLabel,
                               QPushButton, QSlider, QVBoxLayout)

MUTED, LOUD = 0.0, 0.8


class ClipReviewDialog(QDialog):
    """Модальное окно просмотра пробника.

    Accepted  — «качество устраивает» (запускаем полное видео)
    Rejected  — «не устраивает» (возвращаемся к настройкам)

    Полное видео НЕ запускается само собой: только по зелёной кнопке.
    """

    def __init__(self, path: str, parent=None, details: str = "",
                 fullscreen: bool = True) -> None:
        super().__init__(parent)
        self.path = str(path)
        self._started = False
        self._video_failed = False

        self.setWindowTitle("Пробное видео — посмотри внимательно")
        self.setModal(True)
        scr = self.screen().availableGeometry()
        self.resize(int(scr.width() * 0.8), int(scr.height() * 0.86))

        root = QVBoxLayout(self)
        root.setContentsMargins(12, 10, 12, 10)
        root.setSpacing(8)

        top = QLabel("<b>ПРОБНОЕ ВИДЕО</b> — это ровно те же настройки, "
                     "что и у полного видео, только короткий кусок.")
        top.setObjectName("clipTitle")
        top.setStyleSheet("font-size:15px; color:#0f2c55;")
        root.addWidget(top)

        self.lbl_info = QLabel(details)
        self.lbl_info.setWordWrap(True)
        self.lbl_info.setStyleSheet("color:#5f7188;")
        root.addWidget(self.lbl_info)

        # --- сам плеер ---
        self.video = QVideoWidget(self)
        self.video.setMinimumSize(int(scr.width() * 0.45), int(scr.height() * 0.35))
        root.addWidget(self.video, 1)

        self.player = QMediaPlayer(self)
        self.audio = QAudioOutput(self)
        self.audio.setVolume(LOUD)
        self.player.setAudioOutput(self.audio)
        self.player.setVideoOutput(self.video)
        self.player.positionChanged.connect(self._on_pos)
        self.player.durationChanged.connect(self._on_dur)
        self.player.mediaStatusChanged.connect(self._on_status)
        self.player.playbackStateChanged.connect(self._on_state)
        self.player.errorChanged.connect(self._on_error)

        # --- строка управления ---
        row = QHBoxLayout()
        self.btn_play = QPushButton("⏸ Пауза")
        self.btn_play.clicked.connect(self._toggle_play)
        self.btn_restart = QPushButton("↻ Сначала")
        self.btn_restart.clicked.connect(self._restart)
        self.sld = QSlider(Qt.Horizontal)
        self.sld.setRange(0, 0)
        self.sld.sliderMoved.connect(lambda ms: self.player.setPosition(ms))
        self.lbl_time = QLabel("0:00 / 0:00")
        row.addWidget(self.btn_play)
        row.addWidget(self.btn_restart)
        row.addWidget(self.sld, 1)
        row.addWidget(self.lbl_time)
        self.btn_mute = QPushButton("🔊 Звук")
        self.btn_mute.setCheckable(True)
        self.btn_mute.toggled.connect(self._toggle_mute)
        row.addWidget(self.btn_mute)
        self.chk_loop = QCheckBox("Повтор")
        self.chk_loop.setToolTip("Гонять пробник по кругу — удобно рассмотреть\n"
                                 "движение, лица, «живопись» и квадраты.")
        row.addWidget(self.chk_loop)
        self.btn_full = QPushButton("🗖 Смотреть во весь экран")
        self.btn_full.clicked.connect(self._toggle_full)
        self.btn_full.setToolTip("Во весь экран — клавиша F. Выйти — Esc.")
        row.addWidget(self.btn_full)
        self.btn_ext = QPushButton("Открыть в проигрывателе Windows")
        self.btn_ext.setToolTip("Если тут не показывает — откроется обычный\n"
                                "проигрыватель Windows (файл всё равно потом удалится).")
        self.btn_ext.clicked.connect(self._open_external)
        row.addWidget(self.btn_ext)
        root.addLayout(row)

        self.lbl_hint = QLabel("Смотри главное: плавность движения, лица, "
                               "текстуры (нет ли «живописи» и квадратиков), цвет. "
                               "F — во весь экран, пробел — пауза, ←/→ — перемотка.")
        self.lbl_hint.setWordWrap(True)
        self.lbl_hint.setStyleSheet("color:#b45309;")
        root.addWidget(self.lbl_hint)

        # --- решение ---
        dec = QHBoxLayout()
        self.btn_yes = QPushButton(
            "✓ Качество устраивает — удалить пробник и обработать ВСЁ видео")
        self.btn_yes.setMinimumHeight(44)
        self.btn_yes.setStyleSheet(
            "QPushButton{background:#16a34a;color:white;font-weight:bold;font-size:15px;"
            "border-radius:8px;border:none;} QPushButton:hover{background:#15803d;}")
        self.btn_yes.clicked.connect(lambda: self.done(QDialog.Accepted))
        self.btn_no = QPushButton(
            "✗ Не устраивает — удалить пробник и назад к настройкам")
        self.btn_no.setMinimumHeight(44)
        self.btn_no.setToolTip("Ничего не сломается: пробник удалится, полное видео\n"
                               "запущено не будет. Вернёшься сюда же и поменяешь настройки.")
        self.btn_no.clicked.connect(lambda: self.done(QDialog.Rejected))
        dec.addWidget(self.btn_yes, 3)
        dec.addWidget(self.btn_no, 2)
        root.addLayout(dec)

        self.lbl_esc = QLabel("Если закрыть это окно (крестик или Esc) — полное видео "
                              "запущено НЕ будет, пробник просто удалится.")
        self.lbl_esc.setStyleSheet("color:#5f7188;")
        root.addWidget(self.lbl_esc)

        # если встроенный плеер молчит — честно говорим про запасной вариант
        QTimer.singleShot(4000, self._check_alive)
        self.player.setSource(QUrl.fromLocalFile(self.path))
        self.player.play()

    # ------------------------------------------------------------ плеер ------
    def _check_alive(self) -> None:
        if not self._started and not self._video_failed:
            self.lbl_hint.setText(
                "⚠ Встроенный просмотр не запустился (кодек/драйвер). Нажми "
                "«Открыть в проигрывателе Windows» — там увидишь тот же файл. "
                "Решение всё равно здесь: «устраивает» / «не устраивает».")
            self.lbl_hint.setStyleSheet("color:#dc2626; font-weight:bold;")

    def _on_status(self, st) -> None:
        if st in (QMediaPlayer.MediaStatus.LoadedMedia,
                  QMediaPlayer.MediaStatus.BufferedMedia):
            self._started = True
            self.player.setPosition(0)
            if self.player.playbackState() != QMediaPlayer.PlaybackState.PlayingState:
                self.player.play()
        elif st == QMediaPlayer.MediaStatus.InvalidMedia:
            self._video_failed = True
            self._check_alive()
        elif st == QMediaPlayer.MediaStatus.EndOfMedia:
            if self.chk_loop.isChecked():
                self.player.setPosition(0)
                self.player.play()

    def _on_error(self, err) -> None:
        if err != QMediaPlayer.MediaError.NoError:
            self._video_failed = True
            self._check_alive()

    def _on_state(self, st) -> None:
        playing = st == QMediaPlayer.PlaybackState.PlayingState
        self.btn_play.setText("⏸ Пауза" if playing else "▶ Смотреть")

    def _on_pos(self, ms: int) -> None:
        if not self.sld.isSliderDown():
            self.sld.setValue(ms)
        self._upd_time()

    def _on_dur(self, ms: int) -> None:
        self.sld.setRange(0, max(0, ms))
        self._upd_time()

    def _upd_time(self) -> None:
        self.lbl_time.setText(f"{_mmss(self.player.position())} / "
                              f"{_mmss(self.player.duration())}")

    def _toggle_play(self) -> None:
        if self.player.playbackState() == QMediaPlayer.PlaybackState.PlayingState:
            self.player.pause()
        else:
            self.player.play()

    def _restart(self) -> None:
        self.player.setPosition(0)
        self.player.play()

    def _toggle_mute(self, muted: bool) -> None:
        self.audio.setVolume(MUTED if muted else LOUD)
        self.btn_mute.setText("🔇 Без звука" if muted else "🔊 Звук")

    def _toggle_full(self) -> None:
        if self.isFullScreen():
            self.showNormal()
            self.btn_full.setText("🗖 Смотреть во весь экран")
        else:
            self.showFullScreen()
            self.btn_full.setText("🗗 Вернуть в окно")

    def _open_external(self) -> None:
        try:
            os.startfile(self.path)          # noqa: S606 — локальный файл пользователя
        except OSError as e:
            self.lbl_info.setText(f"Не удалось открыть файл в Windows: {e}")

    def keyPressEvent(self, ev) -> None:  # noqa: N802
        k = ev.key()
        if k == Qt.Key.Key_Escape:
            if self.isFullScreen():
                self._toggle_full()
            else:
                self.reject()
        elif k in (Qt.Key.Key_Space, Qt.Key.Key_P):
            self._toggle_play()
        elif k in (Qt.Key.Key_F, Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self._toggle_full()
        elif k == Qt.Key.Key_Right:
            self.player.setPosition(min(self.player.position() + 5000,
                                        self.player.duration()))
        elif k == Qt.Key.Key_Left:
            self.player.setPosition(max(self.player.position() - 5000, 0))
        else:
            super().keyPressEvent(ev)

    def closeEvent(self, ev) -> None:  # noqa: N802
        self.player.stop()
        super().closeEvent(ev)

    def done(self, r: int) -> None:      # noqa: D102 (QDialog.done)
        try:
            if self.isFullScreen():
                self.showNormal()
        except RuntimeError:
            pass
        self.player.stop()
        super().done(r)


def _mmss(ms: float) -> str:
    s = max(0, int((ms or 0) / 1000))
    m, s = divmod(s, 60)
    return f"{m:d}:{s:02d}"
