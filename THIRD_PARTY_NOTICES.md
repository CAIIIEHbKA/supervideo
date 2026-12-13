# Сторонние компоненты и лицензии

SuperVideo (код проекта) распространяется по лицензии MIT. Ниже — компоненты,
которые программа использует или устанавливает отдельно.

## Движки и модели

| Компонент | Что делает | Лицензия | Источник |
|---|---|---|---|
| **FFmpeg** (сборка Gyan «essentials») | чтение/запись видео, фильтры, кодеки | GPL v3 (используемая сборка) | https://ffmpeg.org / https://www.gyan.dev/ffmpeg/builds/ |
| **Real-ESRGAN** (ncnn-vulkan) | AI-апскейл кадров | BSD-3-Clause | https://github.com/xinntao/Real-ESRGAN |
| **RIFE** (rife-ncnn-vulkan) | интерполяция кадров | MIT | https://github.com/nihui/rife-ncnn-vulkan |
| **GFPGAN** 1.3.8 | восстановление лиц | Apache-2.0 (код); по весам и отдельным частям (StyleGAN2) — см. примечания в репозитории | https://github.com/TencentARC/GFPGAN |
| **4x-UltraSharp** (fp16 ncnn) | модель апскейла по умолчанию | **CC BY-NC-SA 4.0 — некоммерческая** | https://huggingface.co/Kim2091/UltraSharp |
| **realesrgan-x4plus** | «мягкая» модель реставрации | BSD-3-Clause (в составе Real-ESRGAN) | https://github.com/xinntao/Real-ESRGAN |

> ⚠️ **Важно.** Модель `4x-UltraSharp` запрещает коммерческое использование и
> требует указания автора и распространения производных работ на тех же условиях.
> В текущем виде проект и его сборки **не предназначены для продажи**. Для
> коммерческого продукта замените модель на разрешительную (например,
> `realesrgan-x4plus`) и удалите `4x-UltraSharp` из `runtime_manifest.json`.

## Python-зависимости (входят в компонент PyTorch/GFPGAN)

| Пакет | Лицензия |
|---|---|
| PyTorch, torchvision | BSD-3-Clause |
| NumPy | BSD-3-Clause |
| OpenCV | Apache-2.0 |
| Pillow | HPND (Pillow License) |
| SciPy | BSD-3-Clause |
| numba, llvmlite | BSD-2-Clause |
| facexlib, basicsr | Apache-2.0 |
| requests, urllib3, certifi, idna, charset-normalizer | Apache-2.0 / MIT / MPL-2.0 / BSD |
| sympy, networkx, jinja2, filelock, fsspec, yapf, tqdm, addict, future | BSD / MIT / Apache-2.0 |

Полные тексты лицензий поставляются вместе с пакетами в
`%LOCALAPPDATA%\SuperVideo\runtime\face\*.dist-info\LICENSE*`.

## Приложение

| Компонент | Лицензия |
|---|---|
| PySide6 / Qt 6 | LGPL v3 (динамическая линковка, библиотеки лежат отдельными файлами в `_internal`) |
| Python 3.13 | PSF License |
| Inno Setup (установщик) | Inno Setup License |

## Демонстрационные материалы

- Скриншоты содержат кадры из *Big Buck Bunny* © Blender Foundation,
  лицензия CC BY 3.0 — https://peach.blender.org/
