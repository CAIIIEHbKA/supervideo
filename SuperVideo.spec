# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller spec для SuperVideo - AI улучшение видео."""

import sys
from pathlib import Path

ROOT = Path('.').resolve()
APP = ROOT / 'app'
TOOLS = ROOT / 'tools'
BRANDING = ROOT / 'branding'
SOUNDS = ROOT / 'sounds'
MANIFEST = ROOT / 'runtime_manifest.json'

block_cipher = None

# Собираем все файлы данных
datas = [
    (str(BRANDING), 'branding'),
    (str(MANIFEST), '.'),
]

if SOUNDS.exists():
    datas.append((str(SOUNDS), 'sounds'))

# Бинарники и модели намеренно не входят в shell: они устанавливаются
# менеджером компонентов в LocalAppData после установки приложения.
binaries = []

# Скрытые импорты для shell и PySide6. Face runtime импортируется только
# после установки компонента и добавления его каталога в sys.path.
hiddenimports = [
    'PySide6.QtCore',
    'PySide6.QtGui',
    'PySide6.QtWidgets',
    'PySide6.QtMultimedia',
    'PySide6.QtMultimediaWidgets',
    'timeit',
    'ctypes.wintypes',
    'pickletools',
    'unittest.mock',
    'unittest.util',
    'numpy',
    'cv2',
    'PIL',
]

# PyTorch, torchvision и GFPGAN живут в отдельном runtime и подтягивают модули
# стандартной библиотеки динамически (uuid, modulefinder, html.parser, urllib…),
# а статический анализ PyInstaller их не видит: программа падала при запуске.
# Надёжнее включить стандартную библиотеку целиком, чем ловить по одному
# модулю на каждой машине.
_STDLIB_SKIP = {
    'antigravity', 'this', 'pydoc_data', '__main__', '__phello__',
    'tkinter', '_tkinter', 'turtle', 'turtledemo', 'idlelib', 'curses',
    'test', 'tests', 'ensurepip', 'venv', 'lib2to3', 'distutils',
    'pip', 'site', 'sitecustomize', 'usercustomize',
}
hiddenimports += [name for name in sorted(sys.stdlib_module_names)
                  if name not in _STDLIB_SKIP]
# Подмодули стандартной библиотеки, которые torchvision/basicsr тянут напрямую
# (собраны сканированием их исходников). Без них .exe падал на импорте.
hiddenimports += [
    'html.parser',
    'collections.abc',
    'importlib.machinery',
    'importlib.metadata',
    'importlib.resources',
    'os.path',
    'urllib.error',
    'urllib.parse',
    'urllib.request',
    'xml.etree',
    'xml.etree.ElementTree',
]

# Пакеты stdlib с подмодулями, которые тянут requests/urllib3/cv2 из face
# runtime. Собираем их целиком, чтобы не ловить по одному (http.cookies и т.п.).
from PyInstaller.utils.hooks import collect_submodules  # noqa: E402
for _package in ('http', 'urllib', 'email', 'xml', 'html', 'importlib',
                 'ctypes', 'concurrent', 'multiprocessing', 'unittest',
                 'logging', 'json'):
    hiddenimports += collect_submodules(_package)

a = Analysis(
    ['run.py'],
    pathex=[str(ROOT)],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=['matplotlib', 'scipy', 'pytest', 'IPython', 'torch', 'torchvision',
              'basicsr', 'facexlib', 'gfpgan'],
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    cipher=block_cipher,
    noarchive=False,
)

pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='SuperVideo',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=False,  # GUI приложение, без консоли
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=str(BRANDING / 'icon.ico'),
    version='version_info.txt',
)

coll = COLLECT(
    exe,
    a.binaries,
    a.zipfiles,
    a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name='SuperVideo',
)
