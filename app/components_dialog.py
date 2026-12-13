# -*- coding: utf-8 -*-
"""GUI for checking and installing optional runtime components."""
from __future__ import annotations

from PySide6.QtCore import QThread, Signal
from PySide6.QtWidgets import (QCheckBox, QDialog, QDialogButtonBox, QLabel,
                               QMessageBox, QProgressBar, QVBoxLayout)

from engine.components import (ComponentError, cleanup_stale, component_specs,
                               install_many, statuses)


class _InstallWorker(QThread):
    progress = Signal(str, int, int)
    done = Signal()
    failed = Signal(str)

    def __init__(self, ids: list[str], parent=None):
        super().__init__(parent)
        self.ids = ids

    def run(self) -> None:
        try:
            install_many(self.ids, self.progress.emit)
        except ComponentError as exc:
            self.failed.emit(str(exc))
            return
        except Exception as exc:  # noqa: BLE001
            self.failed.emit(f"Непредвиденная ошибка установки: {exc}")
            return
        self.done.emit()


class ComponentsDialog(QDialog):
    """Проверка путей и выборочная установка runtime."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Компоненты SuperVideo")
        self.setMinimumWidth(620)
        self._worker: _InstallWorker | None = None
        self._checks: dict[str, QCheckBox] = {}
        self._labels: dict[str, QLabel] = {}
        self._build()
        self._refresh()

    def _build(self) -> None:
        root = QVBoxLayout(self)
        intro = QLabel("Runtime хранится отдельно от приложения: "
                       "%LOCALAPPDATA%\\SuperVideo\\runtime")
        intro.setWordWrap(True)
        root.addWidget(intro)
        try:
            cleanup_stale()
        except OSError:
            pass
        for spec in component_specs():
            check = QCheckBox(spec.title)
            check.setToolTip(spec.description)
            label = QLabel()
            label.setWordWrap(True)
            self._checks[spec.id] = check
            self._labels[spec.id] = label
            root.addWidget(check)
            root.addWidget(label)
        self._progress = QProgressBar()
        self._progress.setRange(0, 100)
        self._progress.setValue(0)
        root.addWidget(self._progress)
        self._status = QLabel()
        self._status.setWordWrap(True)
        root.addWidget(self._status)
        buttons = QDialogButtonBox(QDialogButtonBox.Close)
        self._install = buttons.addButton("Установить выбранное", QDialogButtonBox.AcceptRole)
        self._check = buttons.addButton("Проверить пути", QDialogButtonBox.ActionRole)
        buttons.rejected.connect(self.reject)
        self._install.clicked.connect(self._install_selected)
        self._check.clicked.connect(self._refresh)
        root.addWidget(buttons)

    def _refresh(self) -> None:
        try:
            current = {item.spec.id: item for item in statuses()}
        except ComponentError as exc:
            self._status.setText(str(exc))
            return
        for component_id, label in self._labels.items():
            item = current[component_id]
            label.setText(item.detail)
            label.setStyleSheet("color: #16a34a;" if item.ready else "color: #b45309;")
            self._checks[component_id].setChecked(not item.ready)
            self._checks[component_id].setEnabled(
                not item.ready and bool(item.spec.artifacts))
        self._status.setText("Пути проверены.")

    def _install_selected(self) -> None:
        ids = [cid for cid, check in self._checks.items()
               if check.isEnabled() and check.isChecked()]
        if not ids:
            self._status.setText("Выберите хотя бы один отсутствующий компонент.")
            return
        self._requested = list(ids)
        self._install.setEnabled(False)
        self._check.setEnabled(False)
        for check in self._checks.values():
            check.setEnabled(False)
        self._status.setText("Скачивание и проверка архива…")
        self._worker = _InstallWorker(ids, self)
        self._worker.progress.connect(self._on_progress)
        self._worker.done.connect(self._install_done)
        self._worker.failed.connect(self._install_failed)
        self._worker.start()

    def _on_progress(self, component_id: str, done: int, total: int) -> None:
        percent = int(done * 100 / total) if total else 0
        if total and done >= total:
            self._status.setText(
                f"Распаковка и установка: {component_id}… "
                "на большом компоненте это занимает несколько минут")
        else:
            self._status.setText(
                f"Скачивание: {component_id} ({done / 1024 ** 2:.1f} МБ)")
        self._progress.setValue(percent)

    def _install_done(self) -> None:
        self._worker = None
        self._install.setEnabled(True)
        self._check.setEnabled(True)
        self._progress.setValue(100)
        self._refresh()
        if all(item.ready for item in statuses()):
            self._status.setText("Все компоненты установлены. Можно обрабатывать видео.")
        need_restart = any(cid in ("pytorch", "gfpgan")
                           for cid in getattr(self, "_requested", ()))
        if need_restart:
            self._status.setText(
                self._status.text() + "\n\nПерезапустите SuperVideo: новый "
                "PyTorch загружается только при следующем запуске.")

    def _install_failed(self, message: str) -> None:
        self._worker = None
        self._install.setEnabled(True)
        self._check.setEnabled(True)
        self._refresh()
        QMessageBox.critical(self, "Компонент не установлен", message)

    def closeEvent(self, event) -> None:  # noqa: N802
        if self._worker and self._worker.isRunning():
            QMessageBox.information(self, "Идёт установка",
                                    "Дождитесь окончания текущей загрузки.")
            event.ignore()
            return
        super().closeEvent(event)
