# -*- coding: utf-8 -*-
"""Виджет сравнения «ДО / ПОСЛЕ» с перетаскиваемой разделительной линией."""
from __future__ import annotations

from PySide6.QtCore import QPoint, QRect, Qt, QSize
from PySide6.QtGui import QColor, QFont, QPainter, QPen, QPixmap
from PySide6.QtWidgets import QSizePolicy, QWidget


class ComparisonWidget(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self._before: QPixmap | None = None
        self._after: QPixmap | None = None
        self._ratio = 0.5
        self._drag = False
        self.setMinimumSize(480, 270)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.setMouseTracking(True)

    def clear(self) -> None:
        self._before = self._after = None
        self.update()

    def load(self, before: str, after: str) -> None:
        self._before = QPixmap(before)
        self._after = QPixmap(after)
        self.update()

    # ---------- geometry helpers ----------
    def _fit(self, pm: QPixmap) -> QRect:
        if pm is None or pm.isNull():
            return QRect()
        w, h = self.width(), self.height()
        s = min(w / pm.width(), h / pm.height())
        dw, dh = int(pm.width() * s), int(pm.height() * s)
        return QRect((w - dw) // 2, (h - dh) // 2, dw, dh)

    # ---------- events ----------
    def paintEvent(self, ev) -> None:  # noqa: N802
        p = QPainter(self)
        w, h = self.width(), self.height()
        # Белый фон
        p.fillRect(self.rect(), QColor("#ffffff"))
        # Тонкая светло-серая сеточка для контраста
        p.setPen(QColor("#e5e7eb"))
        step = 32
        for x in range(step, w, step):
            p.drawLine(x, 0, x, h)
        for y in range(step, h, step):
            p.drawLine(0, y, w, y)
        p.setPen(QColor("#cbd5e1"))
        p.setBrush(Qt.NoBrush)
        p.drawRect(0, 0, w - 1, h - 1)
        if self._after is None and self._before is None:
            p.setPen(QColor("#64748b"))
            f = QFont(self.font())
            f.setPointSize(13)
            f.setWeight(QFont.Medium)
            p.setFont(f)
            p.drawText(self.rect(), Qt.AlignCenter,
                       "Предпросмотр появится автоматически\n"
                       "после открытия видео и подбора настроек")
            p.end()
            return
        rect_a = self._fit(self._after or self._before)
        if self._after:
            p.drawPixmap(rect_a, self._after)
        if self._before:
            rect_b = self._fit(self._before)
            split = int(rect_a.left() + self._ratio * rect_a.width())
            p.save()
            p.setClipRect(QRect(rect_a.left(), rect_a.top(),
                                split - rect_a.left(), rect_a.height()))
            p.drawPixmap(rect_b, self._before)
            p.restore()
            # Разделитель с яркой линией
            p.setPen(QPen(QColor("#3b82f6"), 3))
            p.drawLine(split, rect_a.top(), split, rect_a.bottom())
            p.setBrush(QColor("#60a5fa"))
            p.setPen(Qt.NoPen)
            p.drawEllipse(QPoint(split, rect_a.center().y()), 11, 11)
            # Стрелки влево-вправо
            p.setPen(QPen(QColor("#ffffff"), 2))
            cy = rect_a.center().y()
            p.drawLine(split - 5, cy, split - 2, cy)
            p.drawLine(split + 2, cy, split + 5, cy)
            p.drawLine(split - 4, cy - 2, split - 5, cy)
            p.drawLine(split - 4, cy + 2, split - 5, cy)
            p.drawLine(split + 4, cy - 2, split + 5, cy)
            p.drawLine(split + 4, cy + 2, split + 5, cy)
            # Подписи с тенью
            f = QFont(self.font())
            f.setBold(True)
            f.setPointSize(13)
            p.setFont(f)
            # ДО — оранжевый
            p.setPen(QColor("#18181b"))
            p.drawText(QRect(rect_a.left() + 11, rect_a.top() + 11, 120, 28),
                       Qt.AlignLeft, "ДО")
            p.setPen(QColor("#fb923c"))
            p.drawText(QRect(rect_a.left() + 10, rect_a.top() + 10, 120, 28),
                       Qt.AlignLeft, "ДО")
            # ПОСЛЕ — зелёный
            p.setPen(QColor("#18181b"))
            p.drawText(QRect(rect_a.right() - 130, rect_a.top() + 11, 120, 28),
                       Qt.AlignRight, "ПОСЛЕ")
            p.setPen(QColor("#34d399"))
            p.drawText(QRect(rect_a.right() - 131, rect_a.top() + 10, 120, 28),
                       Qt.AlignRight, "ПОСЛЕ")
        p.end()

    def mousePressEvent(self, ev) -> None:  # noqa: N802
        if self._before and self._after:
            self._drag = True
            self._set_x(ev.position().x())

    def mouseMoveEvent(self, ev) -> None:  # noqa: N802
        if self._drag:
            self._set_x(ev.position().x())

    def mouseReleaseEvent(self, ev) -> None:  # noqa: N802
        self._drag = False

    def _set_x(self, x: int) -> None:
        rect = self._fit(self._after)
        if rect.width() <= 0:
            return
        self._ratio = min(max((x - rect.left()) / rect.width(), 0.0), 1.0)
        self.update()
