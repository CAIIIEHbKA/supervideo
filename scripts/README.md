# Скрипты

Часть скриптов — служебные утилиты сборки и проверок, часть — внутренние
исследования на конкретных тестовых видео (они ожидают файлы, которых нет в
репозитории). Для запуска нужны установленные компоненты (`tools/`, `weights/`).

## Сборка и проверки

| Скрипт | Назначение |
|---|---|
| `verify_build.py` | проверка исходников, манифеста компонентов, доступности URL, размеров иконок |
| `verify_package.py` | смоук собранного `dist/SuperVideo`: ресурсы PYZ и запуск GUI |
| `pack_runtime.py` | упаковка runtime в ZIP для публикации (не нужен для обычной сборки) |
| `download_ffmpeg.py`, `download_rife_models.py` | загрузка внешних движков для dev-окружения |
| `patch_basicsr_init.py` | минимальный `basicsr/__init__` для inference на Python 3.13 |

## Иконки и оформление

| Скрипт | Назначение |
|---|---|
| `make_icons.py` | генерация `branding/icon.ico` (9 размеров) и PNG |
| `make_wizard_bitmaps.py` | картинки мастера установки (`branding/wizard_*.png`) |
| `make_banner.py` | баннер для README (`docs/screenshots/banner.png`) |
| `make_fanfare.py` | синтез звука завершения обработки |

## Проверки движка

| Скрипт | Назначение |
|---|---|
| `test_recommend.py` | авто-подбор настроек на синтетических видео + юнит-таблица решений |
| `test_clip.py` | корректность пробного видео (отрезок, звук, кадры) |
| `test_presets.py` | согласованность пресетов и ограничений |
| `smoke_gui.py`, `smoke_auto.py`, `smoke_clip.py` | смоук GUI/авто-режима/пробника (offscreen) |
| `calib_measure.py` | замеры метрик по указанным файлам |
| `diag_user.py`, `diag_layout.py`, `diag_win.py` | диагностика одного видео и вёрстки окна |
| `show_auto.py`, `show_suggest.py` | печать решения авто-подбора |

Скрипты `compare_old_new.py`, `face_gate_test.py`, `make_check.py`,
`make_compare.py`, `cmp_faces.py`, `zoom_compare.py`, `check_final.py`,
`test_dark.py`, `test_faces*.py`, `test_preview_big.py`, `test_variants.py` —
внутренние исследования на конкретных роликах; работают только при наличии
этих файлов.
