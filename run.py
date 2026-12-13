# -*- coding: utf-8 -*-
"""
Точка входа для PyInstaller.
Запускается как __main__, поэтому не использует относительные импорты.
"""
import sys
from pathlib import Path

# Добавляем корень проекта в путь, чтобы `app` был найден как пакет
_root = Path(__file__).parent.resolve()
if str(_root) not in sys.path:
    sys.path.insert(0, str(_root))

from app.main import main  # абсолютный импорт — работает и замороженным, и нет

if __name__ == "__main__":
    raise SystemExit(main())
