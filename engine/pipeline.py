# -*- coding: utf-8 -*-
"""Конвейер обработки видео.

Схема (обработка идёт чанками, чтобы кадры огромного разрешения не забивали диск):

    видео --ffmpeg(фильтры предобработки)--> кадры PNG
          --[RIFE: x2 кадров]--> --[RealESRGAN: апскейл]-->
          --ffmpeg(lanczos до точного размера + NVENC/x264)--> сегмент MPEG-TS
    ... все сегменты склеиваются бинарно, плюс аудио из оригинала --> финальный MP4.
"""
from __future__ import annotations

import math
import os
import random
import shutil
import subprocess
import threading
import time
from collections import deque
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Optional

from .faces import FaceEngineError, get_restorer, release_gpu, restore_dir
from .memory import auto_tile, gpu_mem
from .paths import WORK, get_tools
from .probe import VideoInfo, probe
from .qa import ai_frame_sane, final_grid_sane
from .settings import (JobSettings, QUALITY_LEVELS, default_name, model_scale,
                       out_fps, output_size, pre_filters)

CREATE_NO_WINDOW = 0x08000000

S_EXTRACT = "Извлечение кадров"
S_RIFE = "Интерполяция кадров (RIFE)"
S_FACES = "Восстановление лиц (GFPGAN)"
S_UPSCALE = "AI-апскейл (RealESRGAN)"
S_ENCODE = "Кодирование"
S_MERGE = "Сборка финального файла"
S_ANALYZE = "Анализ видео"

ProgressFn = Callable[[str, float, str], None]  # (этап, общий прогресс 0..1, пояснение)

# Папка коротких «пробников» качества (WORK\probniki). Файлы здесь — временные:
# пользователь смотрит 20 секунд во весь экран, а дальше файл удаляется.
CLIP_DIR = WORK / "probniki"
CLIP_PREFIX = "ПРОБНИК"


@dataclass
class ClipWindow:
    """Гонять не всё видео, а только отрезок [start, start+duration] — пробник."""
    start: float = 0.0
    duration: float = 20.0


class EngineError(RuntimeError):
    """Ошибка обработки с человекочитаемым сообщением по-русски."""


class Cancelled(Exception):
    """Пользователь отменил обработку."""


# ---------------------------------------------------------------- прогресс

class Progress:
    """Единый расчёт общего прогресса: анализ 3% → чанки 94% → сборка 3%."""

    def __init__(self, nchunks: int, rife: bool, cb: Optional[ProgressFn],
                 faces: bool = False):
        self.nchunks = max(nchunks, 1)
        self.cb = cb
        if rife and faces:
            self.weights = {S_EXTRACT: 0.08, S_RIFE: 0.28, S_FACES: 0.20,
                            S_UPSCALE: 0.36, S_ENCODE: 0.08}
        elif rife:
            self.weights = {S_EXTRACT: 0.10, S_RIFE: 0.42, S_FACES: 0.0,
                            S_UPSCALE: 0.41, S_ENCODE: 0.07}
        elif faces:
            self.weights = {S_EXTRACT: 0.09, S_RIFE: 0.0, S_FACES: 0.26,
                            S_UPSCALE: 0.58, S_ENCODE: 0.07}
        else:
            self.weights = {S_EXTRACT: 0.11, S_RIFE: 0.0, S_FACES: 0.0,
                            S_UPSCALE: 0.81, S_ENCODE: 0.08}
        self.cur = {s: 0.0 for s in self.weights}  # доли текущего чанка

    def stage(self, stage: str, frac: float, msg: str = "") -> None:
        self.cur[stage] = min(max(frac, 0.0), 1.0)
        self._emit(stage, msg)

    def next_chunk(self, ci: int) -> None:
        self.cur = {s: 0.0 for s in self.weights}

    def _emit(self, stage: str, msg: str) -> None:
        if not self.cb:
            return
        chunk_done = sum(w * self.cur[s] for s, w in self.weights.items())
        frac = 0.03 + 0.94 * ((self.done_chunks + chunk_done) / self.nchunks)
        self.cb(stage, min(frac, 1.0), msg)

    done_chunks = 0


# ---------------------------------------------------------------- subprocess

def _spawn(cmd: list[str]) -> tuple[subprocess.Popen, deque]:
    proc = subprocess.Popen(
        [str(c) for c in cmd],
        stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
        text=True, encoding="utf-8", errors="replace",
        creationflags=CREATE_NO_WINDOW,
    )
    buf: deque[str] = deque(maxlen=40)

    def reader() -> None:
        assert proc.stderr is not None
        for line in proc.stderr:
            buf.append(line.rstrip())

    threading.Thread(target=reader, daemon=True).start()
    return proc, buf


def _wait(proc: subprocess.Popen, buf: deque, cancel: Optional[threading.Event],
          stage: str, monitor: Optional[Callable[[], None]] = None) -> None:
    while proc.poll() is None:
        if cancel is not None and cancel.is_set():
            proc.kill()
            raise Cancelled()
        if monitor is not None:
            monitor()
        time.sleep(0.35)
    if cancel is not None and cancel.is_set():
        raise Cancelled()
    if proc.returncode != 0:
        tail = " | ".join(list(buf)[-6:]) or "нет вывода"
        raise EngineError(f"Сбой на этапе «{stage}» (код {proc.returncode}): {tail}")


def _run(cmd: list[str], stage: str, cancel: Optional[threading.Event]) -> None:
    proc, buf = _spawn(cmd)
    _wait(proc, buf, cancel, stage)


def _count(d: Path) -> int:
    return sum(1 for _ in d.glob("*.png"))


_OOM_HINTS = ("out of memory", "failed to allocate", "vkallocatememory",
              "insufficient", "cannot allocate", "vkcreateimage", "vkcreatebuffer")


def _is_oom(msg: str) -> bool:
    m = msg.lower()
    return any(h in m for h in _OOM_HINTS)


def _check_ai(dir_up: Path, dir_src: Path) -> tuple[bool, str]:
    """Выборочно (первый+последний кадр чанка) ловим «сетку-мусор» от ncnn."""
    names = sorted(p.name for p in dir_up.glob("*.png"))
    if not names:
        return True, ""            # неполноту чанка ловит счётчик ниже
    check = [names[0]] + ([names[-1]] if len(names) > 1 else [])
    for nm in check:
        src = dir_src / nm
        if not src.exists():
            continue
        ok, why = ai_frame_sane(str(dir_up / nm), str(src))
        if not ok:
            return False, why
    return True, ""


OOM_HINT = ("Не хватает видеопамяти. Закройте программы, которые её используют "
            "(локальные нейросети, игры, браузер с аппаратным ускорением), "
            "или уменьшите целевое разрешение / выключите RIFE.")


# ---------------------------------------------------------------- планировщик

def _plan_chunks(v: VideoInfo, st: JobSettings, ow: int, oh: int,
                 scale: int, frames_in: Optional[int] = None) -> tuple[int, int]:
    """(кадров в чанке, число чанков) — PNG промежуточных кадров должны влезать на диск.

    Промежутки считаются по реальному размеру AI-кадров: модель всегда гонит x4,
    а lanczos уменьшает только при кодировании сегмента.
    frames_in — сколько входных кадров гоняем (для пробника меньше, чем всё видео).
    """
    frames_in = max(1, frames_in if frames_in is not None else v.frames_est)
    mult = 2 if st.rife else 1
    uw, uh = v.display_w * scale, v.display_h * scale
    per_frame = max(uw * uh, ow * oh) * 1.3   # ≈10 бит/пиксель для PNG реального видео
    free = shutil.disk_usage(str(WORK.parent)).free
    budget = min(int(free * 0.15), 8 * 1024 ** 3)
    chunk = int(budget / (per_frame * mult))
    chunk = max(24, min(500, chunk))
    chunk = int(os.environ.get("VIDUP_CHUNK", chunk))  # отладка много-чанкового режима
    n = max(1, math.ceil(frames_in / chunk))
    return chunk, n


def _unique(d: Path, base: str, ext: str = ".mp4") -> Path:
    """Свободное имя файла: файл_2.ext, файл_3.ext …"""
    p = d / f"{base}{ext}"
    k = 2
    while p.exists():
        p = d / f"{base}_{k}{ext}"
        k += 1
    return p


def _encode_args(st: JobSettings, encoder: str) -> list[str]:
    cq, crf = QUALITY_LEVELS[st.quality]
    if encoder.endswith("nvenc"):
        preset = {"fast": "p4", "balanced": "p5",
                  "high": "p6", "ultra": "p6"}.get(st.quality, "p5")
        return ["-c:v", encoder, "-preset", preset, "-rc", "vbr", "-cq", str(cq),
                "-b:v", "0", "-spatial-aq", "1", "-temporal-aq", "1"]
    return ["-c:v", "libx264", "-preset", "slow", "-crf", str(crf)]


_NVENC_CACHE: bool | None = None


def pick_encoder(tools, ow: int, oh: int) -> str:
    global _NVENC_CACHE
    if _NVENC_CACHE is None:
        try:
            out = subprocess.run([str(tools.ffmpeg), "-hide_banner", "-encoders"],
                                 capture_output=True, text=True, encoding="utf-8",
                                 errors="replace", creationflags=CREATE_NO_WINDOW)
            _NVENC_CACHE = "nvenc" in (out.stdout or "").lower()
        except OSError:
            _NVENC_CACHE = False
    if not _NVENC_CACHE:
        return "libx264"
    return "hevc_nvenc" if max(ow, oh) >= 2560 else "h264_nvenc"


# ---------------------------------------------------------------- основной проход

def run_job(video: str, st: JobSettings, on_progress: Optional[ProgressFn] = None,
            cancel: Optional[threading.Event] = None,
            clip: Optional[ClipWindow] = None) -> Path:
    """Полная обработка. Возвращает путь готового файла.

    clip — если задан, обрабатывается только короткий отрезок (тот же конвейер,
    те же настройки, только мало секунд): «пробник» качества, чтобы не гнать
    часами зря. Пробник кладётся в WORK\\probniki и удаляется после просмотра.
    """
    required = ["ffmpeg", "realesrgan"]
    if st.rife:
        required.append("rife")
    tools = get_tools(*required)

    def report(stage: str, frac: float, msg: str = "") -> None:
        if on_progress:
            on_progress(stage, min(max(frac, 0.0), 1.0), msg)

    # --- 1. Анализ ---
    report(S_ANALYZE, 0.0)
    v = probe(video)
    if v.duration <= 0:
        raise EngineError("Не удалось определить длительность видео.")
    fps = v.fps or v.r_fps or 25.0
    if clip:
        c_start = min(max(0.0, float(clip.start)), max(0.0, v.duration - 0.2))
        c_dur = max(0.5, min(float(clip.duration), v.duration - c_start))
        frames_total = max(1, int(round(c_dur * fps)))
    else:
        c_start, c_dur = 0.0, 0.0
        frames_total = max(1, v.frames_est)
    if st.faces:
        report(S_ANALYZE, 0.01,
               "загрузка GFPGAN (при первом запуске качаем модели ~500 МБ)…")
        try:
            get_restorer()
        except FaceEngineError as e:
            raise EngineError(str(e)) from e
    ow, oh = output_size(v, st)
    scale = model_scale(v, st)
    fps_out = out_fps(v, st)
    encoder = pick_encoder(tools, ow, oh)
    # --- оценка видеопамяти → авто-тайлы RealESRGAN (экономный режим) ---
    g = gpu_mem()
    free_vram = (g[1] - g[0]) if g else 0
    tile = auto_tile(free_vram, st.tile)
    chunk_in, nchunks = _plan_chunks(v, st, ow, oh, scale, frames_total)
    total_in = chunk_in * (nchunks - 1) + min(chunk_in, max(frames_total - chunk_in * (nchunks - 1), 1))
    report(S_ANALYZE, 0.03,
           (f"пробник {c_dur:.0f} с с {c_start:.1f} с: " if clip else "") +
           f"→ {ow}×{oh} @ {fps_out:g} fps, кодек {encoder}, чанков: {nchunks}")

    pr = Progress(nchunks, st.rife, on_progress, st.faces)

    tmp = WORK / (f"{'clip' if clip else 'job'}_{time.strftime('%Y%m%d_%H%M%S')}"
                  f"_{random.randint(100, 999)}")
    tmp.mkdir(parents=True, exist_ok=True)
    segments: list[Path] = []
    try:
        # --- аудио целиком (быстро, 1 раз); для пробника — только его отрезок ---
        audio_src: Path | None = None
        if v.acodec:
            audio_src = tmp / "audio.mka"
            cmd = [tools.ffmpeg, "-hide_banner", "-loglevel", "error", "-y"]
            if clip:
                cmd += ["-ss", f"{c_start:.6f}", "-t", f"{c_dur:.6f}"]
            cmd += ["-i", video, "-vn", "-c:a", "copy", str(audio_src)]
            _run(cmd, "Извлечение аудио", cancel)

        pf = pre_filters(v, st)
        mult = 2 if st.rife else 1
        if g and free_vram < 3000:
            report(S_ANALYZE, 0.03,
                   f"видеопамяти свободно ~{free_vram / 1024:.1f} ГБ — экономный режим")

        for ci in range(nchunks):
            pr.next_chunk(ci)
            start = ci * chunk_in
            n_in = min(chunk_in, total_in - start)
            if n_in <= 0:
                break
            overlap = 1 if (st.rife and ci < nchunks - 1) else 0
            dir_in = tmp / f"in_{ci:03d}"
            dir_rife = tmp / f"ri_{ci:03d}"
            dir_up = tmp / f"up_{ci:03d}"
            dir_in.mkdir(exist_ok=True)
            dir_up.mkdir(exist_ok=True)
            seg = tmp / f"seg_{ci:03d}.ts"
            t0 = c_start + start / fps

            # --- 2. извлечение кадров ---
            pr.stage(S_EXTRACT, 0.0, f"чанк {ci + 1}/{nchunks}")
            _run([tools.ffmpeg, "-hide_banner", "-loglevel", "error", "-y",
                  "-ss", f"{t0:.6f}", "-i", video,
                  "-vf", pf, "-frames:v", str(n_in + overlap),
                  "-start_number", "1", "-an",
                  str(dir_in / "%08d.png")],
                 S_EXTRACT, cancel)
            pr.stage(S_EXTRACT, 1.0)

            frames_dir = dir_in
            # ffmpeg всегда даёт столько кадров, сколько нашёл: укороченный хвост
            # чанка (или пробник, упирающийся в конец видео) — не ошибка, а норма.
            got_in = _count(dir_in)
            if got_in == 0:
                raise EngineError(
                    f"Не удалось извлечь кадры начиная с {t0:.1f} с — "
                    "проверь, что файл не повреждён и что это место есть в видео.")
            n_frames = min(n_in + overlap, got_in)

            # --- 3. RIFE (с авто-заменой на облегчённую модель при нехватке VRAM) ---
            if st.rife:
                dir_rife.mkdir(exist_ok=True)
                expect = 2 * n_frames - 1

                def mon_rife(d=dir_rife, tot=expect, ci=ci):
                    pr.stage(S_RIFE, _count(d) / tot,
                             f"чанк {ci + 1}/{nchunks}: {min(_count(d), tot)}/{tot}")

                chain = [st.rife_model] + [m for m in
                                           ("rife-v4", "rife-v3.1", "rife-v2.3")
                                           if m != st.rife_model
                                           and (tools.rife_root / m).exists()]
                for k, model in enumerate(chain):
                    try:
                        proc, buf = _spawn([tools.rife, "-i", dir_in, "-o", dir_rife,
                                            "-n", str(expect),
                                            "-m", tools.rife_root / model, "-f", "png"])
                        _wait(proc, buf, cancel, S_RIFE, monitor=mon_rife)
                        break
                    except EngineError as e:
                        shutil.rmtree(dir_rife, ignore_errors=True)
                        dir_rife.mkdir(exist_ok=True)
                        if _is_oom(str(e)) and k + 1 < len(chain):
                            pr.stage(S_RIFE, 0.0,
                                     f"мало видеопамяти — пробую модель {chain[k + 1]}")
                            continue
                        if _is_oom(str(e)):
                            raise EngineError(f"RIFE: {OOM_HINT}") from e
                        raise
                if overlap:
                    last = dir_rife / f"{expect:08d}.png"
                    if last.exists():
                        last.unlink()
                frames_dir = dir_rife
                n_frames = expect - (1 if overlap else 0)
                shutil.rmtree(dir_in, ignore_errors=True)
                pr.stage(S_RIFE, 1.0)

            # --- 3b. Восстановление лиц (GFPGAN) на исходном разрешении ---
            if st.faces:
                dir_faces = tmp / f"fa_{ci:03d}"
                dir_faces.mkdir(exist_ok=True)

                def prog_f(k, tot, ci=ci):
                    pr.stage(S_FACES, k / max(tot, 1),
                             f"чанк {ci + 1}/{nchunks}: кадр {k}/{tot}")
                try:
                    restore_dir(get_restorer(), frames_dir, dir_faces,
                                cancel, prog_f)
                except FaceEngineError as e:
                    raise EngineError(str(e)) from e
                release_gpu()   # отдать VRAM процессу RealESRGAN
                shutil.rmtree(frames_dir, ignore_errors=True)
                frames_dir = dir_faces
                pr.stage(S_FACES, 1.0)

            # --- 4. RealESRGAN: строго нативный x4 (при -s 1/2/3 ncnn рвёт
            #     тайлы — upstream issues #73/#39) + лестница «тайл → лёгкая
            #     модель» и обязательная проверка результата на брак ---
            def mon_up(d=dir_up, tot=n_frames, ci=ci):
                pr.stage(S_UPSCALE, _count(d) / tot,
                         f"чанк {ci + 1}/{nchunks}: {min(_count(d), tot)}/{tot} кадров")

            def _tile_seq(t0: int) -> list[int]:
                # floor 256: тайлы мельче дают видимую сетку — лучше явная ошибка
                seq = [t0]
                for t in (512, 256):
                    if t0 == 0 or t < t0:
                        seq.append(t)
                return seq

            models = [st.upscaler,                       # выбранная
                      "realesr-animevideov3-x4"]         # аварийная: лёгкая, нативный x4
            models = [m for i, m in enumerate(models)
                      if m and (tools.realesrgan_models / f"{m}.param").exists()
                      and m not in models[:i]]
            if not models:
                raise EngineError(
                    "Не установлен компонент RealESRGAN (AI-апскейл). "
                    "Откройте «Компоненты» и установите его.")
            attempts = [(m, t) for m in models for t in _tile_seq(tile)]
            bad_why = ""
            for k, (m, t) in enumerate(attempts):
                try:
                    proc, buf = _spawn([tools.realesrgan, "-i", frames_dir, "-o", dir_up,
                                        "-n", m, "-s", "4",
                                        "-m", tools.realesrgan_models, "-t", str(t),
                                        "-f", "png"])
                    _wait(proc, buf, cancel, S_UPSCALE, monitor=mon_up)
                except EngineError as e:
                    shutil.rmtree(dir_up, ignore_errors=True)
                    dir_up.mkdir(exist_ok=True)
                    if not _is_oom(str(e)):
                        raise
                    bad_why = "нехватка видеопамяти"
                    if k + 1 < len(attempts):
                        pr.stage(S_UPSCALE, 0.0,
                                 f"мало видеопамяти — пробую вариант "
                                 f"{attempts[k + 1][0]}, тайл {attempts[k + 1][1]}")
                        continue
                    raise EngineError(f"RealESRGAN: {OOM_HINT}") from e
                ok, why = _check_ai(dir_up, frames_dir)
                if ok:
                    break
                shutil.rmtree(dir_up, ignore_errors=True)
                dir_up.mkdir(exist_ok=True)
                bad_why = why
                if k + 1 < len(attempts):
                    pr.stage(S_UPSCALE, 0.0, f"AI выдал брак ({why}) — пробую проще…")
                    continue
                raise EngineError(
                    "RealESRGAN выдаёт брак вместо результата: " + bad_why +
                    ". Обычно это из-за занятой видеопамяти. " + OOM_HINT)
            got = _count(dir_up)
            if got < n_frames:
                raise EngineError(
                    f"AI-апскейл завершил чанк неполно ({got}/{n_frames} кадров). "
                    "Попробуйте уменьшить чанк или выключить RIFE."
                )

            # --- 5. кодирование сегмента ---
            pr.stage(S_ENCODE, 0.0, f"чанк {ci + 1}/{nchunks}")
            _run([tools.ffmpeg, "-hide_banner", "-loglevel", "error", "-y",
                  "-framerate", f"{fps_out:.6f}", "-start_number", "1",
                  "-i", str(dir_up / "%08d.png"),
                  "-vf", f"scale={ow}:{oh}:flags=lanczos",
                  "-pix_fmt", "yuv420p", *_encode_args(st, encoder),
                  "-an", "-f", "mpegts", str(seg)],
                 S_ENCODE, cancel)
            segments.append(seg)
            pr.done_chunks = ci + 1
            pr._emit(S_ENCODE, f"чанк {ci + 1}/{nchunks} готов")
            shutil.rmtree(dir_up, ignore_errors=True)
            if dir_rife.exists():
                shutil.rmtree(dir_rife, ignore_errors=True)

        if not segments:
            raise EngineError("Не получено ни одного сегмента — проверьте исходный файл.")

        # --- 6. склейка сегментов + аудио ---
        report(S_MERGE, 0.97, "склейка сегментов")
        merged = tmp / "merged.ts"
        with open(merged, "wb") as out:
            for s in segments:
                shutil.copyfileobj(s.open("rb"), out)
        if clip:
            # пробник — НЕ в папку результата, а во временную папку пробников:
            # его смотрят и удаляют, это не готовое видео
            out_dir = CLIP_DIR
            out_dir.mkdir(parents=True, exist_ok=True)
            base = f"{CLIP_PREFIX}_{Path(v.path).stem}_{ow}x{oh}"
            if st.rife:
                base += f"_{fps_out:.0f}fps"
            base += f"_{c_dur:.0f}сек_с_{c_start:.0f}сек"
            final = _unique(out_dir, base, ".mp4")
        else:
            out_dir = Path(st.output_dir) if st.output_dir else Path(video).parent
            out_dir.mkdir(parents=True, exist_ok=True)
            final = _unique(out_dir, default_name(v, st, ow, oh)[:-4], ".mp4")

        cmd = ([tools.ffmpeg, "-hide_banner", "-loglevel", "error", "-y",
                "-fflags", "+genpts", "-i", merged])
        if audio_src and audio_src.exists():
            cmd += ["-i", audio_src, "-map", "0:v:0", "-map", "1:a:0", "-c:a", "copy"]
        else:
            cmd += ["-map", "0:v:0"]
        cmd += ["-c:v", "copy", "-movflags", "+faststart"]
        if clip:
            cmd += ["-shortest"]        # аудио пробника может быть на долю длиннее видео
        cmd += [final]
        try:
            _run(cmd, S_MERGE, cancel)
        except EngineError:
            if not (audio_src and audio_src.exists()):
                raise
            report(S_MERGE, 0.98, "аудио перекодировано в AAC")
            _run([tools.ffmpeg, "-hide_banner", "-loglevel", "error", "-y",
                  "-fflags", "+genpts", "-i", merged, "-i", audio_src,
                  "-map", "0:v:0", "-map", "1:a:0", "-c:v", "copy",
                  "-c:a", "aac", "-b:a", "256k",
                  "-movflags", "+faststart",
                  *(["-shortest"] if clip else []), final],
                 S_MERGE, cancel)

        # --- 7. контроль готового файла: нет ли сетки-мозаики, которой нет в оригинале
        chk_at = (c_start + c_dur / 2) if clip else v.duration * 0.4
        ok, why = final_grid_sane(tools.ffmpeg, str(final), video, chk_at, tmp)
        if not ok:
            final.unlink(missing_ok=True)
            raise EngineError(
                "Готовый файл проверен и брак отклонён: " + why + ". Обычно так "
                "выглядит сбой AI-апскейла при нехватке видеопамяти. " + OOM_HINT)
        report(S_MERGE, 1.0, str(final) + (f" ({why})" if why else ""))
        return final
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


# ---------------------------------------------------------------- пробник качества

def purge_clips() -> int:
    """Удаляет старые пробники из WORK\\probniki (их только смотрят, не хранят)."""
    n = 0
    if CLIP_DIR.exists():
        for p in CLIP_DIR.iterdir():
            if p.name.startswith(CLIP_PREFIX) and p.is_file():
                try:
                    p.unlink()
                    n += 1
                except OSError:
                    pass
    return n


def cleanup_work() -> int:
    """Порядок в папке work: кадры предпросмотров и осколки прошлых прогонов не хранятся.

    Вызывается при старте окна — в этот момент обработка точно не идёт.
    Папки прогонов (job_*, clip_*) трогаем только если им уже больше 2 часов:
    вдруг где-то ещё жив процесс.
    """
    n = 0
    if not WORK.exists():
        return n
    now = time.time()
    for p in WORK.iterdir():
        try:
            if not p.is_dir() or p.name.startswith("_"):
                continue
            old = now - p.stat().st_mtime > 2 * 3600
            if p.name.startswith("preview_") or (old and p.name.startswith(
                    ("job_", "clip_"))):
                shutil.rmtree(p, ignore_errors=True)
                n += 1
        except OSError:
            pass
    purge_clips()
    return n


def run_clip(video: str, st: JobSettings, start: float, duration: float,
             on_progress: Optional[ProgressFn] = None,
             cancel: Optional[threading.Event] = None) -> Path:
    """Короткое «пробное» видео — те же настройки и тот же конвейер, что и у
    полного прогона, но только `duration` секунд с позиции `start`.

    Смысл: посмотреть качество во весь экран ДО того, как гнать всё видео часами.
    Файл кладётся в WORK\\probniki, старый пробник при этом удаляется.
    """
    purge_clips()
    return run_job(video, st, on_progress, cancel,
                   clip=ClipWindow(float(start), float(duration)))
