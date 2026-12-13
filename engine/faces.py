# -*- coding: utf-8 -*-
"""Восстановление лиц (GFPGAN) как дополнительный этап конвейера.

Модуль тяжёлый (torch), поэтому импорты выполняются лениво — только когда
пользователь реально включил улучшение лиц.
"""
from __future__ import annotations

import sys
import threading
import os
import shutil
from pathlib import Path

from .paths import FACE_MODELS, FACE_RUNTIME, WEIGHTS

WEIGHTS_DIR = WEIGHTS
GFPGAN_URL = ("https://github.com/TencentARC/GFPGAN/releases/download/"
              "v1.3.4/GFPGANv1.4.pth")
GFPGAN_FILE = "GFPGANv1.4.pth"
DETECTOR_FILE = "detection_Resnet50_Final.pth"
PARSER_FILE = "parsing_parsenet.pth"

_restorer = None
_lock = threading.Lock()
_dll_handles = []
_distutils_ready = False


def _add_runtime_packages() -> None:
    """Позволяет frozen shell импортировать face runtime из LocalAppData."""
    for path in (FACE_RUNTIME, FACE_RUNTIME / "site-packages"):
        if path.exists() and str(path) not in sys.path:
            sys.path.insert(0, str(path))
    if hasattr(os, "add_dll_directory"):
        for path in (FACE_RUNTIME / "torch" / "lib",
                     FACE_RUNTIME / "torch" / "bin"):
            if path.is_dir() and not any(str(path) == str(item.path)
                                         for item in _dll_handles):
                try:
                    _dll_handles.append(os.add_dll_directory(str(path)))
                except OSError:
                    pass
    _enable_distutils_shim()


def _enable_distutils_shim() -> None:
    """Вернуть ``distutils`` на Python 3.12+ (его убрали из стандартной библиотеки).

    basicsr 1.4.2 делает ``from distutils.version import LooseVersion``. В
    обычной установке этот модуль подставляет setuptools через .pth-файл, но
    каталог runtime добавляется в sys.path уже после старта, и .pth никто не
    читает — поэтому шим включаем вручную.
    """
    global _distutils_ready
    if _distutils_ready:
        return
    try:
        import _distutils_hack
        if not getattr(_distutils_hack, "_supervideo_shim", False):
            _distutils_hack.add_shim()
            _distutils_hack._supervideo_shim = True
        _distutils_ready = True
    except Exception:  # noqa: BLE001
        # setuptools ещё не установлен — basicsr упадёт с понятной ошибкой
        # компонента, а не с загадочным «No module named distutils».
        pass


class FaceEngineError(RuntimeError):
    pass


def _pin_face_model_dir() -> None:
    """Заставить facexlib искать детектор/парсер в нашем каталоге моделей.

    GFPGANer создаёт FaceRestoreHelper с model_rootpath='gfpgan/weights' —
    это путь ОТНОСИТЕЛЬНО текущей папки процесса. У установленной программы
    текущая папка может быть, например, C:\\Windows\\System32: facexlib молча
    пытается скачать туда ~190 МБ моделей и падает. Подменяем каталог явно.
    """
    try:
        import gfpgan.utils as gfpgan_utils
    except Exception:  # noqa: BLE001
        return
    if getattr(gfpgan_utils, "_supervideo_model_dir", None) is not None:
        return
    original = gfpgan_utils.FaceRestoreHelper

    class _Helper(original):  # type: ignore[misc, valid-type]
        def __init__(self, *args, **kwargs):
            kwargs.setdefault("model_rootpath", str(FACE_MODELS))
            super().__init__(*args, **kwargs)

    gfpgan_utils.FaceRestoreHelper = _Helper
    gfpgan_utils._supervideo_model_dir = str(FACE_MODELS)


def pytorch_status() -> tuple[bool, str]:
    """Проверить базовый PyTorch runtime без импорта GFPGAN."""
    try:
        _add_runtime_packages()
        import torch
        import torchvision
        import numpy
        if not torch.__file__ or not torchvision.__file__ or not numpy.__file__:
            return False, "PyTorch runtime установлен неполностью"
    except Exception as exc:  # noqa: BLE001
        return False, f"Ошибка импорта PyTorch: {exc}"
    if torch.cuda.is_available():
        return True, "Установлен и готов (GPU)"
    return True, "Установлен, но без GPU: лица будут обрабатываться медленно"


def runtime_status() -> tuple[bool, str]:
    """Проверить импорт face-runtime без загрузки модели GFPGAN."""
    try:
        _add_runtime_packages()
        ready, detail = pytorch_status()
        if not ready:
            return False, detail
        import cv2  # noqa: F401
        import gfpgan  # noqa: F401
        import basicsr  # noqa: F401
        import facexlib  # noqa: F401
        weight = WEIGHTS_DIR / GFPGAN_FILE
        if not weight.is_file() or weight.stat().st_size < 10_000_000:
            return False, f"Не найдена модель {GFPGAN_FILE}"
    except Exception as exc:  # noqa: BLE001
        return False, f"Ошибка импорта face-runtime: {exc}"
    return True, "Установлен и готов"


def _ensure_weight() -> str:
    target = WEIGHTS_DIR / GFPGAN_FILE
    if not target.exists() or target.stat().st_size < 10_000_000:
        raise FaceEngineError(
            f"Не найдена модель {GFPGAN_FILE}. Откройте «Компоненты» "
            "и установите компоненты «PyTorch» и «GFPGAN».")
    return str(target)


def _verify_face_models() -> None:
    """Проверить все три файла моделей до создания GFPGANer.

    Иначе facexlib сам попытается скачать недостающий детектор: в оконной
    сборке (sys.stdout = None) ``print('Downloading…')`` падает с
    ``'NoneType' object has no attribute 'write'``, и пользователь видит
    загадочную ошибку вместо «установите модели».
    """
    files = (
        (WEIGHTS_DIR / GFPGAN_FILE, 10_000_000),
        (FACE_MODELS / DETECTOR_FILE, 1_000_000),
        (FACE_MODELS / PARSER_FILE, 1_000_000),
    )
    missing = [path.name for path, minimum in files
               if not path.is_file() or path.stat().st_size < minimum]
    if missing:
        raise FaceEngineError(
            "Не установлены модели лиц: " + ", ".join(missing) +
            ". Откройте «Компоненты» и установите (или переустановите) GFPGAN.")


def get_restorer():
    """Ленивая загрузка GFPGANer (один раз на процесс)."""
    global _restorer
    with _lock:
        if _restorer is not None:
            return _restorer
        try:
            _add_runtime_packages()
            import torch  # noqa: F401
            from gfpgan import GFPGANer
        except Exception as e:  # noqa: BLE001
            raise FaceEngineError(
                "Не удалось загрузить компонент «GFPGAN» или «PyTorch»: "
                f"{e}. Откройте «Компоненты» и переустановите его."
            ) from e
        _pin_face_model_dir()
        _verify_face_models()
        weight = str(WEIGHTS_DIR / GFPGAN_FILE)
        use_half = False
        device = None
        try:
            import torch
            if torch.cuda.is_available():
                device = torch.device("cuda")
                use_half = True
            else:
                device = torch.device("cpu")
        except Exception:  # noqa: BLE001
            pass
        _restorer = GFPGANer(
            model_path=weight, upscale=1, arch="clean",
            bg_upsampler=None, device=device,
        )
        return _restorer


def release_gpu() -> None:
    """Отдать видеопамять после этапа лиц.

    GFPGAN живёт в этом процессе и держит кэш CUDA, а сразу за лицами
    стартует отдельный процесс RealESRGAN — ему память нужнее, иначе
    ncnn при нехватке молча пишет «сетку-мусор».
    """
    try:
        import torch
        if torch.cuda.is_available():
            torch.cuda.empty_cache()
    except Exception:  # noqa: BLE001
        pass


def _imread_u(path: str):
    """Чтение изображений с кириллическими путями."""
    import cv2
    import numpy as np
    data = np.fromfile(path, dtype=np.uint8)
    return cv2.imdecode(data, cv2.IMREAD_COLOR)


def _imwrite_u(path: str, img) -> None:
    import cv2
    import numpy as np
    ok, buf = cv2.imencode(".png", img)
    if not ok:
        raise FaceEngineError(f"Не удалось закодировать кадр {path}")
    buf.tofile(path)


MIN_FACE_SIDE = 110.0    # меньше — GFPGAN рисует «куклу» вместо лица
MIN_FACE_LAP = 25.0      # резкость Лапласиана ниже — лицо смазано движением


def survey_faces(restorer, frame_paths, max_frames: int = 4,
                 max_w: int = 960) -> dict:
    """Сколько лиц в кадрах и потянет ли их GFPGAN — по тем же порогам, что и gate.

    Нужен ДО запуска обработки, чтобы автомат не включал «улучшать лица» там,
    где лиц нет (лишняя работа) или где они мелкие/смазанные (будут куклы).
    """
    import cv2
    import numpy as np

    counts: list[int] = []
    sides: list[float] = []
    laps: list[float] = []
    for p in list(frame_paths)[:max_frames]:
        img = _imread_u(str(p))
        if img is None:
            continue
        h, w = img.shape[:2]
        scale = 1.0
        if w > max_w:
            scale = max_w / w
            img = cv2.resize(img, (max_w, int(h * scale)),
                             interpolation=cv2.INTER_AREA)
        fh = restorer.face_helper
        fh.clean_all()
        fh.read_image(img)
        fh.get_face_landmarks_5(only_center_face=False, eye_dist_threshold=5)
        lms = fh.all_landmarks_5
        counts.append(len(lms))
        if not lms:
            continue
        fh.align_warp_face()
        for i, crop in enumerate(fh.cropped_faces):
            if i >= len(lms):
                break
            pts = np.asarray(lms[i][:5], dtype=np.float64)
            span = max(pts[:, 0].max() - pts[:, 0].min(),
                       pts[:, 1].max() - pts[:, 1].min()) * 1.7 / scale
            g = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY)
            sides.append(float(span))
            laps.append(float(cv2.Laplacian(g, cv2.CV_64F).var()))
        fh.clean_all()
    usable = sum(1 for s, l in zip(sides, laps)
                 if s >= MIN_FACE_SIDE and l >= MIN_FACE_LAP)
    return {"count": max(counts) if counts else 0, "frames": len(counts),
            "max_side": round(max(sides), 1) if sides else 0.0,
            "best_lap": round(max(laps), 1) if laps else 0.0,
            "usable": usable,
            "sides": [round(s) for s in sides], "laps": [round(l, 1) for l in laps]}


def enhance_gated(restorer, img, min_side: float = MIN_FACE_SIDE,
                  min_lap: float = MIN_FACE_LAP, weight: float = 0.5):
    """GFPGAN с фильтром качества лиц: (restored_img, лиц_улучшено).

    GFPGAN обучен на чётких лицах ~512px и на маленьком (меньше min_side)
    или смазанном движении (резкость Лапласа < min_lap) вместо улучшения
    приклеивает нарисованное «кукло-лицо». Такие лица пропускаем: кадр
    остаётся нетронутым. Пороги измерены на реальном видео: смазанное
    лицо 55-62 px имеет lap≈2-3, резкое лицо >=100 px — lap 30+.
    """
    import cv2
    import numpy as np
    from basicsr.utils import img2tensor, tensor2img
    from torchvision.transforms.functional import normalize

    fh = restorer.face_helper
    fh.clean_all()
    fh.read_image(img)
    fh.get_face_landmarks_5(only_center_face=False, eye_dist_threshold=5)
    if not fh.all_landmarks_5:
        return None, 0
    fh.align_warp_face()
    touched = 0
    for i, crop in enumerate(fh.cropped_faces):
        lms = np.asarray(fh.all_landmarks_5[i][:5], dtype=np.float64)
        span = max(lms[:, 0].max() - lms[:, 0].min(),
                   lms[:, 1].max() - lms[:, 1].min()) * 1.7   # лицо в px источника
        g = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY)
        lap = float(cv2.Laplacian(g, cv2.CV_64F).var())
        if span < min_side or lap < min_lap:
            fh.add_restored_face(crop)          # не трогать
            continue
        ct = img2tensor(crop / 255., bgr2rgb=True, float32=True)
        normalize(ct, (0.5, 0.5, 0.5), (0.5, 0.5, 0.5), inplace=True)
        try:
            out = restorer.gfpgan(ct.unsqueeze(0).to(restorer.device),
                                  return_rgb=False, weight=weight)[0]
            rst = tensor2img(out.squeeze(0), rgb2bgr=True,
                             min_max=(-1, 1)).astype(np.uint8)
        except RuntimeError:
            fh.add_restored_face(crop)
            continue
        touched += 1
        fh.add_restored_face(rst)
    if not touched:
        return None, 0
    fh.get_inverse_affine(None)
    return fh.paste_faces_to_input_image(upsample_img=None), touched


def restore_dir(restorer, in_dir: Path, out_dir: Path,
                cancel: threading.Event | None = None,
                progress=None) -> int:
    """Обрабатывает все PNG из in_dir → out_dir. Кадры без (качественных) лиц копируются как есть.

    Возвращает число кадров, где лицо было улучшено.
    progress(k, total) — вызывается на каждом кадре.
    """
    total_files = sorted(p for p in in_dir.glob("*.png"))
    total = len(total_files)
    improved = 0
    for k, p in enumerate(total_files, 1):
        if cancel is not None and cancel.is_set():
            from .pipeline import Cancelled
            raise Cancelled()
        img = _imread_u(str(p))
        if img is None:
            shutil.copyfile(p, out_dir / p.name)
            continue
        try:
            restored, n = enhance_gated(restorer, img)
        except Exception as e:  # noqa: BLE001
            # единичный сбой — не роняем весь прогон
            shutil.copyfile(p, out_dir / p.name)
            if k == 1:
                raise FaceEngineError(f"GFPGAN не работает: {e}") from e
            continue
        if restored is not None and n:
            _imwrite_u(str(out_dir / p.name), restored)
            improved += 1
        else:
            shutil.copyfile(p, out_dir / p.name)
        if progress:
            progress(k, total)
    return improved
