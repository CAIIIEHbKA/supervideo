# -*- coding: utf-8 -*-
"""Предпросмотр: один кадр через тот же конвейер, что и полный прогон."""
from __future__ import annotations

import subprocess
import time
from typing import Callable, Optional

from .paths import WORK, get_tools
from .memory import auto_tile, gpu_mem
from .pipeline import CREATE_NO_WINDOW, EngineError, OOM_HINT, _is_oom
from .probe import probe
from .qa import ai_frame_sane
from .settings import JobSettings, output_size, pre_filters


def _run_ff(cmd: list) -> subprocess.CompletedProcess:
    return subprocess.run([str(c) for c in cmd], capture_output=True,
                          text=True, encoding="utf-8", errors="replace",
                          creationflags=CREATE_NO_WINDOW)


def generate_preview(video: str, st: JobSettings, t: float | None = None,
                     cancel=None, report: Optional[Callable[[str], None]] = None
                     ) -> dict:
    """Возвращает dict(before, after, info, out_w, out_h, t, dir, secs).

    t — позиция в секундах; по умолчанию 30% длительности.
    RIFE в предпросмотре не участвует (это интерполяция между кадрами),
    фильтры, лица и AI-апскейл — полностью те же, что в реальном прогоне:
    модель всегда гонится нативно x4 (ncnn при -s 1/2/3 рвёт тайлы,
    upstream #73/#39), точный размер — lanczos после.
    """
    def say(msg: str) -> None:
        if report:
            report(msg)

    t0 = time.time()
    tools = get_tools("ffmpeg", "realesrgan")
    say("Анализирую видео…")
    v = probe(video)
    if t is None:
        t = max(0.5, v.duration * 0.3)
    t = min(max(0.0, t), max(0.0, v.duration - 0.05))

    stamp = time.strftime("%Y%m%d_%H%M%S") + f"_{int(time.time() * 1000) % 1000}"
    pdir = WORK / f"preview_{stamp}"
    pdir.mkdir(parents=True, exist_ok=True)
    before = pdir / "before.png"
    after_raw = pdir / "after_x4.png"
    after = pdir / "after.png"

    say("Извлекаю кадр…")
    pf = pre_filters(v, st)
    cmd = [tools.ffmpeg, "-hide_banner", "-loglevel", "error", "-y",
           "-ss", f"{t:.3f}", "-i", video, "-frames:v", "1", "-an",
           str(before)]
    cmd = cmd[:cmd.index("-an")] + ["-vf", pf] + cmd[cmd.index("-an"):]
    _run_ff(cmd)
    if not before.exists():
        raise EngineError("Не удалось извлечь кадр для предпросмотра.")

    # опция «лица»: GFPGAN перед апскейлом (before остаётся оригиналом)
    up_src = before
    if st.faces:
        from .faces import (_imread_u, _imwrite_u, FaceEngineError,
                            enhance_gated, get_restorer, release_gpu)
        try:
            say("Загружаю GFPGAN…")
            r = get_restorer()
            say("Обрабатываю лица…")
            img = _imread_u(str(before))
            if img is not None:
                restored, n = enhance_gated(r, img)
                if restored is not None:
                    facepng = pdir / "face.png"
                    _imwrite_u(str(facepng), restored)
                    up_src = facepng
                else:
                    r.face_helper.clean_all()
                    r.face_helper.read_image(img)
                    r.face_helper.get_face_landmarks_5(only_center_face=False,
                                                       eye_dist_threshold=5)
                    if r.face_helper.all_landmarks_5:
                        say("Лица найдены, но мелкие/смазанные — GFPGAN их не "
                            "трогает (иначе приклеит нарисованное «кукло-лицо»).")
            release_gpu()      # отдать VRAM процессу RealESRGAN
        except FaceEngineError as e:
            raise EngineError(f"GFPGAN в предпросмотре: {e}") from e

    ow, oh = output_size(v, st)
    g = gpu_mem()
    free = (g[1] - g[0]) if g else 0
    if g and free < 2500:
        say(f"Осторожно: свободно всего {free / 1024:.1f} ГБ видеопамяти — "
            "предпросмотр медленный. Совет: закройте программы, грузящие GPU.")
    tile = auto_tile(free, st.tile)
    models = [st.upscaler, "realesr-animevideov3-x4"]   # вторая — аварийная при нехватке VRAM
    models = [m for i, m in enumerate(models)
              if m and (tools.realesrgan_models / f"{m}.param").exists()
              and m not in models[:i]]
    if not models:
        raise EngineError(
            "Не установлен компонент RealESRGAN (AI-апскейл). "
            "Откройте «Компоненты» и установите его.")
    attempts = [(m, t_) for m in models
                for t_ in [tile] + [x for x in (512, 256)
                                    if tile == 0 or x < tile]]
    say("AI-апскейл (модель всегда ×4, затем уменьшение до итога)…")
    err = ""
    for m, t_ in attempts:
        proc = _run_ff([tools.realesrgan, "-i", up_src, "-o", after_raw,
                        "-n", m, "-s", "4", "-m", tools.realesrgan_models,
                        "-t", str(t_), "-f", "png"])
        if proc.returncode == 0 and after_raw.exists():
            ok, why = ai_frame_sane(str(after_raw), str(up_src))
            if ok:
                break
            err = why
        else:
            tail = (proc.stderr or "").strip().splitlines()
            tail = " | ".join(tail[-2:])
            err = "нехватка видеопамяти" if _is_oom(tail) else (tail or "сбой AI")
        if after_raw.exists():
            after_raw.unlink()
        say(f"Вариант {m}, тайл {t_} не вышел ({err}) — пробую проще…")
    else:
        raise EngineError(
            "AI-апскейл в предпросмотре не смог дать чистый кадр: " + err +
            ". " + OOM_HINT +
            (" Сейчас занято ~" + f"{g[0] / 1024:.1f} из {g[1] / 1024:.1f} ГБ."
             if g else ""))

    say("Уменьшаю до итогового размера (lanczos)…")
    rr = _run_ff([tools.ffmpeg, "-hide_banner", "-loglevel", "error", "-y",
                  "-i", after_raw,
                  "-vf", f"scale={ow}:{oh}:flags=lanczos", str(after)])
    if rr.returncode != 0 or not after.exists():
        raise EngineError("Не удалось привести предпросмотр к итоговому размеру.")

    secs = time.time() - t0
    return {"before": str(before), "after": str(after), "info": v,
            "out_w": ow, "out_h": oh, "t": t, "dir": str(pdir), "secs": secs}
