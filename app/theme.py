# -*- coding: utf-8 -*-
"""Светлая и тёмная темы для приложения."""
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QPalette

# Палитра светлая
BG_LIGHT_MAIN = "#f8f9fb"         # основной фон
BG_LIGHT_MID = "#ffffff"          # средний фон (карточки)
BG_LIGHT_INPUT = "#ffffff"        # поля ввода
BG_LIGHT_HOVER = "#e8edf5"        # hover-состояния
TEXT_LIGHT = "#1a202c"            # основной текст
TEXT_LIGHT_DIM = "#64748b"        # приглушённый текст
ACCENT_LIGHT = "#2563eb"          # синий акцент
ACCENT_LIGHT_BRIGHT = "#3b82f6"   # светлый синий
SUCCESS_LIGHT = "#059669"         # зелёный
WARNING_LIGHT = "#d97706"         # оранжевый
BORDER_LIGHT = "#cbd5e1"          # границы

# Палитра тёмная
BG_DARK = "#0B0F19"           # самый тёмный фон
BG_MID = "#141b2b"            # средний фон (карточки)
BG_LIGHT = "#1e2636"          # светлый фон (поля ввода)
BG_HOVER = "#252e42"          # hover-состояния
TEXT = "#e8edf5"              # основной текст
TEXT_DIM = "#9aa5b8"          # приглушённый текст
ACCENT = "#3b82f6"            # синий акцент (кнопки)
ACCENT_BRIGHT = "#60a5fa"     # светлый синий (hover)
SUCCESS = "#10b981"           # зелёный (успех)
WARNING = "#f59e0b"           # оранжевый (предупреждение)
BORDER = "#2a3548"            # границы


def light_palette() -> QPalette:
    """Светлая палитра Qt Fusion."""
    p = QPalette()
    p.setColor(QPalette.Window, QColor(BG_LIGHT_MAIN))
    p.setColor(QPalette.WindowText, QColor(TEXT_LIGHT))
    p.setColor(QPalette.Base, QColor(BG_LIGHT_INPUT))
    p.setColor(QPalette.AlternateBase, QColor(BG_LIGHT_MID))
    p.setColor(QPalette.ToolTipBase, QColor(BG_LIGHT_MID))
    p.setColor(QPalette.ToolTipText, QColor(TEXT_LIGHT))
    p.setColor(QPalette.Text, QColor(TEXT_LIGHT))
    p.setColor(QPalette.Button, QColor(BG_LIGHT_MID))
    p.setColor(QPalette.ButtonText, QColor(TEXT_LIGHT))
    p.setColor(QPalette.BrightText, QColor("#dc2626"))
    p.setColor(QPalette.Link, QColor(ACCENT_LIGHT))
    p.setColor(QPalette.Highlight, QColor(ACCENT_LIGHT))
    p.setColor(QPalette.HighlightedText, QColor("white"))
    p.setColor(QPalette.Disabled, QPalette.Text, QColor(TEXT_LIGHT_DIM))
    p.setColor(QPalette.Disabled, QPalette.ButtonText, QColor(TEXT_LIGHT_DIM))
    p.setColor(QPalette.Light, QColor(BG_LIGHT_HOVER))
    p.setColor(QPalette.Dark, QColor(BORDER_LIGHT))
    return p


def dark_palette() -> QPalette:
    """Тёмная палитра Qt Fusion."""
    p = QPalette()
    win = QColor(BG_DARK)
    base = QColor(BG_LIGHT)
    text = QColor(TEXT)
    p.setColor(QPalette.Window, win)
    p.setColor(QPalette.WindowText, text)
    p.setColor(QPalette.Base, base)
    p.setColor(QPalette.AlternateBase, QColor(BG_MID))
    p.setColor(QPalette.Text, text)
    p.setColor(QPalette.Button, QColor(BG_MID))
    p.setColor(QPalette.ButtonText, text)
    p.setColor(QPalette.ToolTipBase, QColor(BG_LIGHT))
    p.setColor(QPalette.ToolTipText, text)
    p.setColor(QPalette.Highlight, QColor(ACCENT))
    p.setColor(QPalette.HighlightedText, Qt.white)
    p.setColor(QPalette.Link, QColor(ACCENT_BRIGHT))
    p.setColor(QPalette.PlaceholderText, QColor(TEXT_DIM))
    for role in (QPalette.WindowText, QPalette.Text, QPalette.ButtonText):
        p.setColor(QPalette.Disabled, role, QColor(TEXT_DIM))
    p.setColor(QPalette.Light, QColor(BG_HOVER))
    p.setColor(QPalette.Dark, QColor(BORDER))
    return p


# Светлая тема QSS
LIGHT_QSS = f"""
QWidget {{ 
    color: {TEXT_LIGHT}; 
    font-size: 13px; 
    background: {BG_LIGHT_MAIN};
}}
QLabel {{ background: transparent; }}

QGroupBox {{
    background: {BG_LIGHT_MID};
    border: 1px solid {BORDER_LIGHT};
    border-radius: 10px;
    margin-top: 20px;
    padding: 10px 12px;
}}
QGroupBox::title {{
    subcontrol-origin: margin;
    subcontrol-position: top left;
    top: -1px;
    left: 12px;
    padding: 2px 8px;
    color: {ACCENT_LIGHT};
    font-weight: 600;
    font-size: 12px;
    background: {BG_LIGHT_MAIN};
    border: 1px solid {BORDER_LIGHT};
    border-radius: 4px;
}}

QPushButton {{
    background: {BG_LIGHT_MID};
    border: 1px solid {BORDER_LIGHT};
    border-radius: 8px;
    padding: 8px 16px;
    color: {TEXT_LIGHT};
    font-weight: 500;
}}
QPushButton:hover {{
    background: {BG_LIGHT_HOVER};
    border-color: {ACCENT_LIGHT};
}}
QPushButton:pressed {{
    background: {BG_LIGHT_INPUT};
    border-color: {ACCENT_LIGHT_BRIGHT};
}}
QPushButton:disabled {{
    background: {BG_LIGHT_MAIN};
    color: {TEXT_LIGHT_DIM};
    border-color: {BORDER_LIGHT};
}}

QPushButton#btn_start {{
    background: {ACCENT_LIGHT};
    color: white;
    font-size: 15px;
    font-weight: bold;
    padding: 12px 24px;
    border: none;
    border-radius: 10px;
}}
QPushButton#btn_start:hover {{
    background: {ACCENT_LIGHT_BRIGHT};
}}
QPushButton#btn_start:pressed {{
    background: {ACCENT_LIGHT};
}}

QComboBox, QLineEdit {{
    background: {BG_LIGHT_INPUT};
    border: 1px solid {BORDER_LIGHT};
    border-radius: 7px;
    padding: 6px 10px;
    color: {TEXT_LIGHT};
    selection-background-color: {ACCENT_LIGHT};
}}
QComboBox:hover, QLineEdit:hover {{
    border-color: {ACCENT_LIGHT};
    background: {BG_LIGHT_HOVER};
}}
QComboBox:focus, QLineEdit:focus {{
    border-color: {ACCENT_LIGHT_BRIGHT};
    background: white;
}}
QComboBox::drop-down {{ border: none; width: 24px; }}
QComboBox QAbstractItemView {{
    background: {BG_LIGHT_MID};
    border: 1px solid {ACCENT_LIGHT};
    selection-background-color: {ACCENT_LIGHT};
    selection-color: white;
    border-radius: 6px;
}}

QProgressBar {{
    background: {BG_LIGHT_HOVER};
    border: 1px solid {BORDER_LIGHT};
    border-radius: 8px;
    text-align: center;
    color: {TEXT_LIGHT};
    height: 18px;
    font-weight: 600;
}}
QProgressBar::chunk {{
    background: {SUCCESS_LIGHT};
    border-radius: 7px;
}}

QSlider::groove:horizontal {{
    height: 6px;
    background: {BG_LIGHT_HOVER};
    border-radius: 3px;
    border: 1px solid {BORDER_LIGHT};
}}
QSlider::sub-page:horizontal {{
    background: {ACCENT_LIGHT};
    border-radius: 3px;
}}
QSlider::handle:horizontal {{
    width: 18px;
    height: 18px;
    margin: -7px 0;
    border-radius: 9px;
    background: {ACCENT_LIGHT_BRIGHT};
    border: 3px solid white;
}}
QSlider::handle:horizontal:hover {{
    background: {ACCENT_LIGHT};
}}
QSlider::handle:horizontal:disabled {{
    background: {TEXT_LIGHT_DIM};
}}

QCheckBox {{
    spacing: 7px;
    color: {TEXT_LIGHT};
}}
QCheckBox::indicator {{
    width: 18px;
    height: 18px;
    border-radius: 3px;
    border: 2px solid {BORDER_LIGHT};
    background: white;
}}
QCheckBox::indicator:hover {{
    border-color: {ACCENT_LIGHT};
}}
QCheckBox::indicator:checked {{
    background: {ACCENT_LIGHT};
    border-color: {ACCENT_LIGHT};
    image: url(data:image/svg+xml;base64,PHN2ZyB3aWR0aD0iMTYiIGhlaWdodD0iMTYiIHZpZXdCb3g9IjAgMCAxNiAxNiIgZmlsbD0ibm9uZSIgeG1sbnM9Imh0dHA6Ly93d3cudzMub3JnLzIwMDAvc3ZnIj48cGF0aCBkPSJNMTMuMzMzMyAzLjMzMzMzTDYgMTAuNjY2N0wyLjY2NjY3IDcuMzMzMzMiIHN0cm9rZT0id2hpdGUiIHN0cm9rZS13aWR0aD0iMiIgc3Ryb2tlLWxpbmVjYXA9InJvdW5kIiBzdHJva2UtbGluZWpvaW49InJvdW5kIi8+PC9zdmc+);
}}

QLabel#help {{
    background: transparent;
    color: {TEXT_LIGHT_DIM};
    border: 2px solid {TEXT_LIGHT_DIM};
    border-radius: 9px;
    font-weight: bold;
    font-size: 11px;
    padding: 0px;
}}

QToolTip {{
    color: {TEXT_LIGHT};
    background: white;
    border: 1px solid {BORDER_LIGHT};
    padding: 6px 10px;
    font-size: 12px;
    border-radius: 5px;
    max-width: 320px;
}}

#header {{
    background: white;
    border-bottom: 2px solid {ACCENT_LIGHT};
}}

QLabel#status {{
    color: {TEXT_LIGHT};
    font-weight: 600;
}}

QLabel#dim_label {{
    color: {TEXT_LIGHT_DIM};
    font-size: 12px;
}}

QLabel#diagnostic {{
    color: {TEXT_LIGHT_DIM};
    font-size: 11.5px;
    line-height: 1.5;
}}

QLabel#warning {{
    color: {WARNING_LIGHT};
    font-weight: 600;
}}

QWidget#comparison {{
    background: {BG_LIGHT_MAIN};
    border: 2px solid {BORDER_LIGHT};
    border-radius: 10px;
}}

QScrollBar:vertical {{
    background: {BG_LIGHT_MAIN};
    width: 10px;
    border: none;
}}
QScrollBar::handle:vertical {{
    background: {BORDER_LIGHT};
    border-radius: 5px;
    min-height: 30px;
}}
QScrollBar::handle:vertical:hover {{
    background: {ACCENT_LIGHT};
}}

QScrollBar:horizontal {{
    background: {BG_LIGHT_MAIN};
    height: 10px;
    border: none;
}}
QScrollBar::handle:horizontal {{
    background: {BORDER_LIGHT};
    border-radius: 5px;
    min-width: 30px;
}}
QScrollBar::handle:horizontal:hover {{
    background: {ACCENT_LIGHT};
}}

QMainWindow, QDialog {{
    background: {BG_LIGHT_MAIN};
}}

QMenuBar {{
    background: white;
    border-bottom: 1px solid {BORDER_LIGHT};
    padding: 2px;
}}
QMenuBar::item {{
    padding: 4px 12px;
    border-radius: 4px;
}}
QMenuBar::item:selected {{
    background: {BG_LIGHT_HOVER};
}}
QMenu {{
    background: white;
    border: 1px solid {BORDER_LIGHT};
    border-radius: 6px;
}}
QMenu::item {{
    padding: 6px 24px;
}}
QMenu::item:selected {{
    background: {ACCENT_LIGHT};
    color: white;
}}

QMessageBox {{
    background: white;
}}
QMessageBox QLabel {{
    color: {TEXT_LIGHT};
}}

QFileDialog {{
    background: white;
}}
QFileDialog QLabel {{
    color: {TEXT_LIGHT};
}}
"""

# Тёмная тема QSS (существующая)
DARK_QSS = f"""
QWidget {{ 
    color: {TEXT}; 
    font-size: 13px; 
    background: {BG_DARK};
}}
QLabel {{ background: transparent; }}

QGroupBox {{
    background: {BG_MID};
    border: 1px solid {BORDER};
    border-radius: 10px;
    margin-top: 20px;
    padding: 10px 12px 10px 12px;
}}
QGroupBox::title {{
    subcontrol-origin: margin;
    subcontrol-position: top left;
    top: -1px;
    left: 12px;
    padding: 2px 8px;
    color: {ACCENT_BRIGHT};
    font-weight: 600;
    font-size: 12px;
    background: {BG_DARK};
    border: 1px solid {BORDER};
    border-radius: 4px;
}}

QPushButton {{
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                               stop:0 {BG_MID}, stop:1 {BG_LIGHT});
    border: 1px solid {BORDER};
    border-radius: 8px;
    padding: 8px 16px;
    color: {TEXT};
    font-weight: 500;
}}
QPushButton:hover {{
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                               stop:0 {BG_HOVER}, stop:1 {BG_MID});
    border-color: {ACCENT};
}}
QPushButton:pressed {{
    background: {BG_LIGHT};
    border-color: {ACCENT_BRIGHT};
}}
QPushButton:disabled {{
    background: {BG_DARK};
    color: {TEXT_DIM};
    border-color: {BORDER};
}}

/* Большая кнопка «УЛУЧШИТЬ ВИДЕО» */
QPushButton#btn_start {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
                               stop:0 {ACCENT}, stop:1 {ACCENT_BRIGHT});
    color: white;
    font-size: 15px;
    font-weight: bold;
    padding: 12px 24px;
    border: none;
    border-radius: 10px;
}}
QPushButton#btn_start:hover {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
                               stop:0 {ACCENT_BRIGHT}, stop:1 #93c5fd);
}}
QPushButton#btn_start:pressed {{
    background: {ACCENT};
}}

QComboBox, QLineEdit {{
    background: {BG_LIGHT};
    border: 1px solid {BORDER};
    border-radius: 7px;
    padding: 6px 10px;
    color: {TEXT};
    selection-background-color: {ACCENT};
}}
QComboBox:hover, QLineEdit:hover {{
    border-color: {ACCENT};
    background: {BG_HOVER};
}}
QComboBox:focus, QLineEdit:focus {{
    border-color: {ACCENT_BRIGHT};
    background: {BG_HOVER};
}}
QComboBox::drop-down {{ border: none; width: 24px; }}
QComboBox QAbstractItemView {{
    background: {BG_MID};
    border: 1px solid {ACCENT};
    selection-background-color: {ACCENT};
    selection-color: white;
    border-radius: 6px;
}}

QProgressBar {{
    background: {BG_LIGHT};
    border: 1px solid {BORDER};
    border-radius: 8px;
    text-align: center;
    color: {TEXT};
    height: 18px;
    font-weight: 600;
}}
QProgressBar::chunk {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
                               stop:0 {SUCCESS}, stop:1 #34d399);
    border-radius: 7px;
}}

QSlider::groove:horizontal {{
    height: 6px;
    background: {BG_LIGHT};
    border-radius: 3px;
    border: 1px solid {BORDER};
}}
QSlider::sub-page:horizontal {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
                               stop:0 {ACCENT}, stop:1 {ACCENT_BRIGHT});
    border-radius: 3px;
}}
QSlider::handle:horizontal {{
    width: 18px;
    height: 18px;
    margin: -7px 0;
    border-radius: 9px;
    background: {ACCENT_BRIGHT};
    border: 3px solid {BG_DARK};
}}
QSlider::handle:horizontal:hover {{
    background: #93c5fd;
}}
QSlider::handle:horizontal:disabled {{
    background: {TEXT_DIM};
}}

QCheckBox {{
    spacing: 7px;
    color: {TEXT};
}}
QCheckBox::indicator {{
    width: 18px;
    height: 18px;
    border-radius: 4px;
    border: 2px solid {BORDER};
    background: {BG_LIGHT};
}}
QCheckBox::indicator:hover {{
    border-color: {ACCENT};
}}
QCheckBox::indicator:checked {{
    background: {ACCENT};
    border-color: {ACCENT_BRIGHT};
}}

QLabel#help {{
    background: {WARNING};
    color: white;
    border-radius: 10px;
    font-weight: bold;
    font-size: 12px;
    padding: 2px;
}}

QToolTip {{
    color: {TEXT};
    background: {BG_MID};
    border: 1px solid {BORDER};
    padding: 6px 10px;
    font-size: 12px;
    border-radius: 5px;
    max-width: 320px;
}}

#header {{
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                               stop:0 {BG_MID}, stop:1 {BG_DARK});
    border-bottom: 2px solid {ACCENT};
}}

/* Статус и диагностика */
QLabel#status {{
    color: {ACCENT_BRIGHT};
    font-weight: 500;
}}

QLabel#dim_label {{
    color: {TEXT_DIM};
    font-size: 12px;
}}

QLabel#diagnostic {{
    color: {TEXT_DIM};
    font-size: 11.5px;
    line-height: 1.5;
}}

QLabel#warning {{
    color: {WARNING};
    font-weight: 600;
}}

/* Сравнение ДО/ПОСЛЕ */
QWidget#comparison {{
    background: {BG_DARK};
    border: 2px solid {BORDER};
    border-radius: 10px;
}}

/* Скроллбары */
QScrollBar:vertical {{
    background: {BG_DARK};
    width: 10px;
    border: none;
}}
QScrollBar::handle:vertical {{
    background: {BORDER};
    border-radius: 5px;
    min-height: 30px;
}}
QScrollBar::handle:vertical:hover {{
    background: {ACCENT};
}}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{
    height: 0px;
}}
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{
    background: {BG_DARK};
}}

QScrollBar:horizontal {{
    background: {BG_DARK};
    height: 10px;
    border: none;
}}
QScrollBar::handle:horizontal {{
    background: {BORDER};
    border-radius: 5px;
    min-width: 30px;
}}
QScrollBar::handle:horizontal:hover {{
    background: {ACCENT};
}}

/* Окно */
QMainWindow, QDialog {{
    background: {BG_DARK};
}}

/* Меню */
QMenuBar {{
    background: {BG_MID};
    border-bottom: 1px solid {BORDER};
    padding: 2px;
}}
QMenuBar::item {{
    padding: 4px 12px;
    border-radius: 4px;
}}
QMenuBar::item:selected {{
    background: {BG_HOVER};
}}
QMenu {{
    background: {BG_MID};
    border: 1px solid {BORDER};
    border-radius: 6px;
}}
QMenu::item {{
    padding: 6px 24px;
}}
QMenu::item:selected {{
    background: {ACCENT};
    color: white;
}}

/* Сообщения */
QMessageBox {{
    background: {BG_MID};
}}
QMessageBox QLabel {{
    color: {TEXT};
}}

/* Диалог выбора файла */
QFileDialog {{
    background: {BG_MID};
}}
QFileDialog QLabel {{
    color: {TEXT};
}}
"""

# По умолчанию используется светлая тема
QSS = LIGHT_QSS
