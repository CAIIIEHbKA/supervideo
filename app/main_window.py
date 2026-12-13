# -*- coding: utf-8 -*-
"""Главное окно «Видеоулучшателя»."""
from __future__ import annotations

import time
from pathlib import Path

from PySide6.QtCore import QSettings, Qt, QTimer, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QFileDialog, QFormLayout,
                               QGridLayout, QGroupBox, QHBoxLayout, QLabel,
                               QLineEdit, QMessageBox, QPushButton, QSlider,
                               QProgressBar, QVBoxLayout, QWidget)

from engine.paths import (ToolNotFound, VIDEO_EXTS, get_tools, realesrgan_models,
                          rife_models)
from engine.memory import est_vram_mb, gpu_mem
from engine.pipeline import (ClipWindow, _plan_chunks, cleanup_work,
                             purge_clips)
from engine.probe import VideoInfo, probe
from engine.recommend import suggest
from engine.settings import (DENOISE_LEVELS, TARGETS, JobSettings, model_scale,
                             out_fps, output_size, pre_filters)
from app.player import ClipReviewDialog
from app.components_dialog import ComponentsDialog
from app.widgets import ComparisonWidget
from app.workers import AnalyzeWorker, PreviewWorker, ProcessWorker

TARGET_LABELS = dict(TARGETS)
MODEL_LABELS = {
    "4x-UltraSharp": "Натуральная детальность ✓",
    "realesrgan-x4plus": "Мягкая реставрация",
    "realesrnet-x4plus": "Быстрая (сетевая)",
    "realesr-animevideov3": "Для аниме-видео",
    "realesrgan-x4plus-anime": "Для аниме-кадров",
}
DEINT_ITEMS = [("Авто (если обнаружено)", "auto"), ("Включить принудительно", "on"),
               ("Выключить", "off")]
QUALITY_ITEMS = [("Быстро (черновик)", "fast"),
                 ("Сбалансированно", "balanced"),
                 ("Высокое (медленно)", "high"),
                 ("УЛЬТРА — максимум качества", "ultra")]

# Пробное видео: сколько секунд гонять до полной обработки.
CLIP_CHOICES = (10, 20, 30, 60)
CLIP_DEFAULT = 20

# Человеческие объяснения к каждому пункту (в кружке "!").
HELP = {
    "preset":
        "Готовый набор всех настроек разом.\n\n"
        "• Аккуратный — быстрый черновик: скромный размер, без\n"
        "  замедлителей. Для прикидки «а стоит ли вообще».\n"
        "• Сбалансированный ✓ — так подобрала система под твой\n"
        "  файл. Рекомендуется не трогать.\n"
        "• Максимум — всё на полную: максимальный размер,\n"
        "  лица, плавность, ULTRA-сжатие. Самый долгий прогон.",
    "target":
        "Насколько БОЛЬШОЙ будет картинка на выходе.\n\n"
        "AI из этого файла реально вытягивает ~4 раза — поэтому\n"
        "галочкой ✓ отмечен разумный максимум (для 480p это 2K).\n"
        "Ставишь больше — детали не появятся, просто растянется\n"
        "мыло. Меньше — быстрее, но менее детально.",
    "model":
        "Какая нейросеть рисует детали и убирает мыло.\n\n"
        "• Натуральная детальность (рекомендуем) — актуальная\n"
        "  модель: оставляет зерно, ткань, волосы живыми, без\n"
        "  эффекта «масляной картины».\n"
        "• Мягкая реставрация — старая модель: сильнее гладит,\n"
        "  лицо может стать пластиковым. Оставь только если\n"
        "  исходник совсем грязный.",
    "denoise":
        "Убирает цифровой «снег» ДО нейросети.\n\n"
        "0 — не трогать: AI сам отличит шум от деталей (система\n"
        "обычно ставит именно 0 — так кожа остаётся кожей).\n"
        "1 — слабая чистка: файл заметно зернистый.\n"
        "2 — средняя: файл убитый, квадраты и мусор.\n"
        "3–4 — тяжёлая артиллерия: медленно и может превратить\n"
        "лицо в воск. Без веской причины не включай.",
    "deblock":
        "«Деблок» = убирает кирпичики-квадратиками от злого сжатия\n"
        "(копии из мессенджеров, YouTube-выжимки).\n\n"
        "Видны квадратики в тенях — включай.\n"
        "Файл чистый — не включай: фильтр чуть размывает картинку.",
    "faces":
        "GFPGAN — нейросеть-реставратор лиц: возвращает лицам\n"
        "резкость, брови, губы, кожу.\n\n"
        "Программа сама пропускает слишком мелкие или совсем\n"
        "размытые лица, чтобы вместо человека не нарисовать\n"
        "куклу с фарфоровой кожей (так было в старых версиях).\n"
        "Минус один: обработка дольше. При первом включении\n"
        "докачается модель (~500 МБ).",
    "deint":
        "Старые камеры писали кадр двумя полосами (черезстрочная\n"
        "развёртка) — на движущихся объектах видны «гребёнки»\n"
        "по краям. Деинтерлейс это распускает.\n\n"
        "Авто — программа сама смотрит файл и решает. Ломать\n"
        "его вручную смысла нет: лишняя обработка сушает кадр.",
    "rife":
        "Плавность: вставляет дополнительные кадры между настоящими\n"
        "(было 20 к/с → станет 40 к/с). Движение перестаёт быть\n"
        "дёрганым, «эффект живого глаза».\n\n"
        "Нужно для старых 19–25 к/с. Не нужно, если там и так 50+.\n"
        "Обработка из-за этого длится примерно вдвое дольше.",
    "quality":
        "Насколько «жирно» сжать итоговый файл.\n\n"
        "• Быстро — черновик, для прикидки.\n"
        "• Сбалансированно — отправить в мессенджер.\n"
        "• Высокое — для архива.\n"
        "• УЛЬТРА ✓ — почти без потерь при записи: самый большой\n"
        "  файл и самая долгая запись. Для памяти это +~30% места.",
    "clip":
        "Главная страховка от «2 часа впустую».\n\n"
        "Прежде чем гнать ВСЁ видео, программа делает ПРОБНИК: короткий\n"
        "кусочек (по умолчанию 20 секунд) из того места, которое ты\n"
        "выбрал ползунком, ПРОГОНЯЯ ТОЧНО ТЕ ЖЕ настройки, что и всё\n"
        "видео — те же фильтры, те же лица, та же AI-модель, та же\n"
        "плавность, то же качество записи.\n\n"
        "Пробник показывается прямо здесь, можно открыть во весь экран\n"
        "и рассмотреть движение, лица и текстуры.\n"
        "• «Всё устраивает» — пробник удаляется и сразу стартует полное\n"
        "  видео с теми же настройками.\n"
        "• «Не устраивает» — пробник удаляется, полное видео НЕ запускается,\n"
        "  ты возвращаешься и меняешь настройки.\n\n"
        "Цена пробника — те же проценты, что и его длительность от\n"
        "всего видео: 20 с из 5 минут это ~7% времени полной обработки.",
    "outdir":
        "Папка, куда ляжет готовый файл. Имя соберётся само:\n"
        "исходник_РАЗМЕР_ФПС_upsc.mp4. Можно выбрать любую —\n"
        "хоть на рабочий стол.",
    "gpu":
        "Честный счёт: сколько видеопамяти ТРЕБУЕТ выбранный режим\n"
        "(больше размер + лица = больше) и сколько реально\n"
        "свободно прямо сейчас.\n\n"
        "Не хватает — программа режет кадр на мелкие куски и\n"
        "гонит в несколько раз медленнее либо падает с ошибкой.\n"
        "Освободить: закрыть игры, браузеры, нейросети, стримы.",
}


def fmt_hms(ms: float) -> str:
    s = ms / 1000.0
    m, s = divmod(int(s), 60)
    h, m = divmod(m, 60)
    return f"{h:d}:{m:02d}:{s:02d}" if h else f"{m:d}:{s:02d}"


class MainWindow(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("SuperVideo — AI-улучшение качества видео")
        self.resize(1420, 858)
        self.setMinimumSize(1180, 700)
        self.setAcceptDrops(True)
        self.video: str = ""
        self.info: VideoInfo | None = None
        self.rec: dict = {}
        self._preview_job: PreviewWorker | None = None
        self._proc: ProcessWorker | None = None
        self._start_ts = 0.0
        self._mode = ""                 # "" | "clip" (пробник) | "full" (всё видео)
        self._clip_path = ""            # файл пробника (удаляется после решения)
        self._clip_st: JobSettings | None = None   # настройки, на которых смотрели пробник
        self._clip_dur = 0.0            # секунд в текущем пробнике (для оценки «осталось»)
        self._an: AnalyzeWorker | None = None   # фоновые замеры содержимого видео
        self._an_video = ""
        self._content = None            # последние замеры (engine.analyze.Content)
        self._settings = QSettings("VideoUpscaler", "VideoUpscaler")
        try:            # чистим мусор от прошлых запусков: work\preview_*, пробники
            cleanup_work()
        except Exception:  # noqa: BLE001
            pass
        self._build_ui()

    def _open_components(self) -> None:
        """Открыть проверку runtime, не блокируя запуск оболочки."""
        dlg = ComponentsDialog(self)
        dlg.exec()
        # После установки списки моделей могут измениться.
        self._reload_runtime_models()

    def _reload_runtime_models(self) -> None:
        models = realesrgan_models()
        current = self.cmb_model.currentData() if hasattr(self, "cmb_model") else None
        self.cmb_model.clear()
        for model in models:
            if model in MODEL_LABELS:
                self.cmb_model.addItem(MODEL_LABELS[model], model)
        index = self.cmb_model.findData(current) if current else -1
        self.cmb_model.setCurrentIndex(index if index >= 0 else 0)
        rife = [m for m in rife_models() if "anime" not in m]
        current_rife = (self.cmb_rife_model.currentData()
                        if hasattr(self, "cmb_rife_model") else None)
        self.cmb_rife_model.clear()
        self.cmb_rife_model.addItems(rife)
        index = self.cmb_rife_model.findData(current_rife) if current_rife else -1
        self.cmb_rife_model.setCurrentIndex(index if index >= 0 else 0)

    # ------------------------------------------------------------- UI ----------
    def _badge(self, help_text: str) -> QLabel:
        """Кружок «!» с человеческим объяснением (наводи мышку — читай)."""
        b = QLabel("!")
        b.setObjectName("help")
        b.setToolTip(help_text)
        b.setToolTipDuration(30000)
        b.setFixedSize(18, 18)
        b.setAlignment(Qt.AlignCenter)
        return b

    def _mrow(self, fl: QFormLayout, title: str, field, help_text: str) -> None:
        """Строка формы: название слева, поле по центру, кружок «!» строго
        СПРАВА в один выравниванный ряд; подсказка и на названии, и на поле."""
        cap = QWidget()
        cl = QHBoxLayout(cap)
        cl.setContentsMargins(0, 0, 0, 0)
        cl.setSpacing(6)
        lb = QLabel(title)
        lb.setToolTip(help_text)
        lb.setToolTipDuration(30000)
        cl.addWidget(lb, 1)
        if hasattr(field, "setToolTip"):
            field.setToolTip(help_text)
            field.setToolTipDuration(30000)
        fl.addRow(cap, self._field_box(field, help_text))

    def _field_box(self, field, help_text: str) -> QHBoxLayout:
        box = QHBoxLayout()
        box.setContentsMargins(0, 0, 0, 0)
        box.setSpacing(8)
        if isinstance(field, QWidget):
            box.addWidget(field, 1)
        else:
            box.addLayout(field, 1)
        box.addWidget(self._badge(help_text), 0, Qt.AlignVCenter)
        return box

    def _crow(self, fl: QFormLayout, chk: QCheckBox, help_text: str) -> None:
        """Строка с чекбоксом: чекбокс слева, кружок «!» справа — в тот же
        выравниваемый ряд, что и у остальных полей."""
        chk.setToolTip(help_text)
        chk.setToolTipDuration(30000)
        box = QHBoxLayout()
        box.setContentsMargins(0, 0, 0, 0)
        box.setSpacing(8)
        box.addWidget(chk, 1)
        box.addWidget(self._badge(help_text), 0, Qt.AlignVCenter)
        fl.addRow("", box)

    def showEvent(self, ev) -> None:  # noqa: N802
        super().showEvent(ev)
        if not getattr(self, "_placed", False):
            self._placed = True
            scr = self.screen().availableGeometry()
            self.move(scr.left() + 12, scr.top() + 4)
            self.resize(self.width(), min(self.height(), scr.height() - 8))

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)

        head = QWidget()
        head.setObjectName("header")
        hl = QHBoxLayout(head)
        hl.setContentsMargins(14, 10, 14, 10)
        hl.setSpacing(14)
        brand = QLabel('<span style="color:#60a5fa;font-size:20px;">▶</span>'
                       '&nbsp;<span style="font-size:20px;font-weight:bold;'
                       'color:#e8edf5;">Super</span><span style="font-size:20px;'
                       'font-weight:bold;color:#60a5fa;">Video</span>'
                       '&nbsp;<span style="color:#9aa5b8;font-size:12px;">AI-улучшение видео</span>')
        self.btn_open = QPushButton("Открыть видео…")
        self.btn_open.setMinimumHeight(38)
        self.btn_open.clicked.connect(self._choose_video)
        self.btn_components = QPushButton("Компоненты")
        self.btn_components.setToolTip("Проверить и установить FFmpeg, AI-модели и runtime")
        self.btn_components.clicked.connect(self._open_components)
        self.lbl_file = QLabel("Можно просто перетащить видео-файл в окно")
        self.lbl_file.setObjectName("dim_label")
        self.lbl_file.setMinimumWidth(140)
        hl.addWidget(brand)
        hl.addWidget(self.btn_open)
        hl.addWidget(self.btn_components)
        hl.addWidget(self.lbl_file)
        hl.addSpacing(14)
        self.lbl_mem = QLabel("")   # сводка «есть/нужно» прямо у имени файла
        self.lbl_mem.setMinimumWidth(400)
        self.lbl_mem.setAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        self.lbl_mem.setToolTip(HELP["gpu"])
        hl.addWidget(self.lbl_mem)
        self.gpu_bar = QProgressBar()   # та же сводка визуально: сколько свободно
        self.gpu_bar.setTextVisible(False)
        self.gpu_bar.setRange(0, 100)
        self.gpu_bar.setFixedSize(220, 12)
        self.gpu_bar.setToolTip(HELP["gpu"])
        hl.addWidget(self.gpu_bar)
        hl.addStretch(1)
        root.addWidget(head)
        self._refresh_gpu()

        grid = QGridLayout()
        grid.setColumnStretch(2, 1)
        grid.setRowStretch(0, 1)
        root.addLayout(grid, 1)

        # --- свойства видео ---
        gb_props = QGroupBox("Свойства входного видео")
        form = QFormLayout(gb_props)
        form.setLabelAlignment(Qt.AlignRight)
        self.prop_labels: dict[str, QLabel] = {}
        for key, title in [
            ("codec", "Кодек"), ("size", "Разрешение"), ("fps", "Частота кадров"),
            ("duration", "Длительность"), ("bitrate", "Битрейт"),
            ("bpp", "Бит/пиксель"), ("audio", "Аудио"), ("interlace", "Развёртка"),
            ("hdr", "HDR"), ("size_mb", "Размер файла"),
        ]:
            lbl = QLabel("—")
            lbl.setTextInteractionFlags(Qt.TextSelectableByMouse)
            self.prop_labels[key] = lbl
            form.addRow(title + ":", lbl)
        self.lbl_notes = QLabel("—")
        self.lbl_notes.setWordWrap(True)
        self.lbl_notes.setObjectName("diagnostic")
        self.lbl_notes.setTextInteractionFlags(Qt.TextSelectableByMouse)
        form.addRow("Диагностика:", self.lbl_notes)
        gb_props.setMaximumWidth(330)
        grid.addWidget(gb_props, 0, 0)

        # --- настройки улучшения ---
        gb_set = QGroupBox("Варианты улучшения")
        v = QVBoxLayout(gb_set)
        fl = QFormLayout()
        fl.setLabelAlignment(Qt.AlignRight)
        fl.setVerticalSpacing(7)

        self.cmb_preset = QComboBox()
        self.cmb_preset.addItems(["Аккуратный", "Сбалансированный", "Максимум"])
        self.cmb_preset.currentTextChanged.connect(self._apply_preset)
        self._mrow(fl, "Пресет:", self.cmb_preset, HELP["preset"])

        self.lbl_rec = QLabel("")
        self.lbl_rec.setWordWrap(True)
        self.btn_rec_reset = QPushButton("↺ Вернуть как подобрала система")
        self.btn_rec_reset.setVisible(False)
        self.btn_rec_reset.clicked.connect(self._reset_to_rec)
        rrow = QHBoxLayout()
        rrow.addWidget(self.lbl_rec, 1)
        rrow.addWidget(self.btn_rec_reset)
        fl.addRow("", rrow)

        self.cmb_target = QComboBox()
        self._mrow(fl, "Целевое разрешение:", self.cmb_target, HELP["target"])

        self.cmb_model = QComboBox()
        for m in realesrgan_models():
            if m in MODEL_LABELS:
                self.cmb_model.addItem(MODEL_LABELS.get(m, m), m)
        self._mrow(fl, "AI-модель:", self.cmb_model, HELP["model"])

        self.cmb_denoise = QComboBox()
        for i in sorted(DENOISE_LEVELS):
            self.cmb_denoise.addItem(DENOISE_LEVELS[i][0], i)
        self._mrow(fl, "Шумоподавление:", self.cmb_denoise, HELP["denoise"])

        self.chk_deblock = QCheckBox("Убрать квадратики сжатия")
        self.chk_deblock.setChecked(True)
        self._crow(fl, self.chk_deblock, HELP["deblock"])

        self.chk_faces = QCheckBox("Улучшать лица (GFPGAN)")
        self._crow(fl, self.chk_faces, HELP["faces"])

        self.cmb_deint = QComboBox()
        for lbl, data in DEINT_ITEMS:
            self.cmb_deint.addItem(lbl, data)
        self._mrow(fl, "Деинтерлейс:", self.cmb_deint, HELP["deint"])

        h = QHBoxLayout()
        self.chk_rife = QCheckBox("Плавность ×2 (RIFE)")
        self.cmb_rife_model = QComboBox()
        for m in rife_models():
            if "anime" not in m:
                self.cmb_rife_model.addItem(m, m)
        self.cmb_rife_model.setToolTip(
            "rife-v4.6 — самая свежая и бережная к деталям модель\n"
            "плавности. Старые — быстрее, но больше артефактов\n"
            "(дрожание, лишние кадры-миражи).")
        h.addWidget(self.chk_rife)
        h.addWidget(self.cmb_rife_model, 1)
        self._mrow(fl, "Интерполяция:", h, HELP["rife"])

        self.cmb_quality = QComboBox()
        for lbl, data in QUALITY_ITEMS:
            self.cmb_quality.addItem(lbl, data)
        self._mrow(fl, "Качество кодирования:", self.cmb_quality, HELP["quality"])

        # страховка от «2 часа впустую»: сначала короткий пробник
        self.chk_clip = QCheckBox("Сначала сделать пробное видео")
        self.cmb_clip_secs = QComboBox()
        for s in CLIP_CHOICES:
            self.cmb_clip_secs.addItem(f"{s} сек", s)
        idx = self.cmb_clip_secs.findData(CLIP_DEFAULT)
        self.cmb_clip_secs.setCurrentIndex(idx if idx >= 0 else 0)
        self.cmb_clip_secs.setToolTip(
            "Сколько секунд взять в пробник.\n\n"
            "Больше секунд — больше видно (сцены с движением, лица),\n"
            "но дольше ждать. 20 секунд обычно достаточно.")
        self.cmb_clip_secs.setToolTipDuration(30000)
        cliprow = QHBoxLayout()
        cliprow.setContentsMargins(0, 0, 0, 0)
        cliprow.setSpacing(8)
        cliprow.addWidget(self.chk_clip)
        cliprow.addWidget(self.cmb_clip_secs, 1)
        self._mrow(fl, "Пробное видео:", cliprow, HELP["clip"])

        self.ed_outdir = QLineEdit()
        self.ed_outdir.setPlaceholderText("Папка для результата")
        self.ed_outdir.setToolTip(HELP["outdir"])
        self.ed_outdir.setToolTipDuration(30000)
        btn_dir = QPushButton("Обзор…")
        btn_dir.clicked.connect(self._choose_outdir)
        ob = QHBoxLayout()
        ob.setContentsMargins(0, 0, 0, 0)
        ob.setSpacing(8)
        ob.addWidget(self.ed_outdir, 1)
        ob.addWidget(btn_dir)
        self._mrow(fl, "Куда сохранить:", ob, HELP["outdir"])
        v.addLayout(fl)

        self.lbl_summary = QLabel("")
        self.lbl_summary.setWordWrap(True)
        self.lbl_summary.setObjectName("status")
        v.addWidget(self.lbl_summary)
        # «почему так подобрано» — система объясняет свои решения по замерам
        self.lbl_why = QLabel("")
        self.lbl_why.setWordWrap(True)
        self.lbl_why.setObjectName("dim_label")
        self.lbl_why.setVisible(False)
        v.addWidget(self.lbl_why)
        gb_set.setMaximumWidth(480)
        grid.addWidget(gb_set, 0, 1)

        # --- предпросмотр ---
        gb_prev = QGroupBox("Предпросмотр результата (обновляется автоматически)")
        pv = QVBoxLayout(gb_prev)
        self.cmp = ComparisonWidget()
        self.cmp.setMinimumHeight(300)
        pv.addWidget(self.cmp, 1)
        self.pv_bar = QProgressBar()
        self.pv_bar.setTextVisible(False)
        self.pv_bar.setRange(0, 0)          # безмерный — идёт предпросмотр
        self.pv_bar.setMaximumHeight(8)
        self.pv_bar.setVisible(False)
        pv.addWidget(self.pv_bar)
        row = QHBoxLayout()
        self.sld_pos = QSlider(Qt.Horizontal)
        self.sld_pos.setEnabled(False)
        self.lbl_pos = QLabel("0:00")
        self.btn_prev_retry = QPushButton("↻ Повторить предпросмотр")
        self.btn_prev_retry.setVisible(False)
        self.btn_prev_retry.clicked.connect(lambda: self._on_preview(auto=False))
        row.addWidget(self.sld_pos, 1)
        row.addWidget(self.lbl_pos)
        row.addWidget(self.btn_prev_retry)
        pv.addLayout(row)
        self.lbl_prev_status = QLabel("Предпросмотр появится автоматически после "
                                      "выбора видео и изменении настроек.")
        self.lbl_prev_status.setObjectName("dim_label")
        self.lbl_prev_status.setAlignment(Qt.AlignCenter)
        pv.addWidget(self.lbl_prev_status)
        grid.addWidget(gb_prev, 0, 2)

        # --- нижняя панель запуска ---
        bottom = QVBoxLayout()
        hb2 = QHBoxLayout()
        self.btn_start = QPushButton("УЛУЧШИТЬ ВИДЕО")
        self.btn_start.setObjectName("btn_start")
        self.btn_start.setMinimumHeight(48)
        self.btn_start.setEnabled(False)
        self.btn_start.clicked.connect(self._on_start)
        self.btn_clip = QPushButton("▶ Сделать пробное видео 20 сек")
        self.btn_clip.setMinimumHeight(40)
        self.btn_clip.setEnabled(False)
        self.btn_clip.clicked.connect(self._on_clip_button)
        self.btn_clip.setToolTip(HELP["clip"])
        self.btn_clip.setToolTipDuration(30000)
        self.btn_cancel = QPushButton("Отменить")
        self.btn_cancel.setEnabled(False)
        self.btn_cancel.clicked.connect(self._on_cancel)
        self.btn_openfolder = QPushButton("Открыть папку с результатом")
        self.btn_openfolder.setVisible(False)
        self.btn_openfolder.clicked.connect(self._open_out_folder)
        hb2.addWidget(self.btn_start, 2)
        hb2.addWidget(self.btn_clip, 2)
        hb2.addWidget(self.btn_cancel)
        hb2.addWidget(self.btn_openfolder)
        bottom.addLayout(hb2)
        self.pbar = QProgressBar()
        self.pbar.setRange(0, 1000)
        self.pbar.setValue(0)
        bottom.addWidget(self.pbar)
        self.lbl_status = QLabel("Готов к работе.")
        self.lbl_status.setObjectName("dim_label")
        bottom.addWidget(self.lbl_status)
        root.addLayout(bottom)

        for w in (self.cmb_target, self.cmb_model, self.cmb_denoise,
                  self.cmb_quality, self.cmb_rife_model, self.cmb_deint):
            w.currentIndexChanged.connect(self._on_settings_changed)
        self.chk_rife.toggled.connect(self._on_settings_changed)
        self.chk_deblock.toggled.connect(self._on_settings_changed)
        self.chk_faces.toggled.connect(self._on_settings_changed)
        # пробник: на предпросмотр кадра не влияем, только подпись и кнопку
        self.chk_clip.toggled.connect(self._on_clip_toggle)
        self.cmb_clip_secs.currentIndexChanged.connect(self._on_clip_toggle)
        try:    # запоминаем: включать ли пробник и сколько в нём секунд
            self.chk_clip.setChecked(
                self._settings.value("clip_on", True, type=bool))
            secs = self._settings.value("clip_secs", CLIP_DEFAULT, type=int)
            j = self.cmb_clip_secs.findData(int(secs))
            if j >= 0:
                self.cmb_clip_secs.setCurrentIndex(j)
        except Exception:  # noqa: BLE001
            pass
        self._sync_clip_caption()
        self.sld_pos.valueChanged.connect(self._on_pos_changed)
        # авто-обновление предпросмотра: с задержкой после последнего изменения
        self._preview_timer = QTimer(self)
        self._preview_timer.setSingleShot(True)
        self._preview_timer.setInterval(700)
        self._preview_timer.timeout.connect(self._auto_preview)
        # GPU-метр обновляется сам, чтобы «нужно/свободно» было актуальным
        self._gpu_timer = QTimer(self)
        self._gpu_timer.setInterval(8000)
        self._gpu_timer.timeout.connect(self._tick_gpu)
        self._gpu_timer.start()

    def _tick_gpu(self) -> None:
        if not (self._proc and self._proc.isRunning()):
            self._refresh_gpu()

    def _on_pos_changed(self, v: int) -> None:
        self.lbl_pos.setText(fmt_hms(v))
        if self.info and not (self._proc and self._proc.isRunning()):
            self._preview_timer.start()

    def _on_settings_changed(self) -> None:
        self._update_summary()
        if self.info and not (self._proc and self._proc.isRunning()):
            self._preview_timer.start()

    def _auto_preview(self) -> None:
        if not (self.info and not (self._proc and self._proc.isRunning())):
            return
        if self._preview_job and self._preview_job.isRunning():
            self._pending_preview = True   # настройки менялись во время рендера превью
            return
        self._pending_preview = False
        self._on_preview(auto=True)

    # ----------------------------------------------------------- пробник ----
    def _clip_seconds(self) -> int:
        return int(self.cmb_clip_secs.currentData() or CLIP_DEFAULT)

    def _clip_window(self) -> ClipWindow | None:
        """Отрезок для пробника (берём место под ползунком); None — пробник не нужен."""
        if not (self.info and self.chk_clip.isChecked()):
            return None
        total = self.info.duration
        secs = float(self._clip_seconds())
        if total <= secs + 0.5:
            return None           # видео короче пробника — сразу гоним всё
        t = self.sld_pos.value() / 1000.0
        return ClipWindow(max(0.0, min(t, total - secs)), secs)

    def _clip_note(self) -> str:
        """Сколько стоит пробник по времени — человек должен это видеть ДО запуска."""
        cw = self._clip_window()
        if not cw or not self.info:
            return ""
        frac = cw.duration / max(self.info.duration, 0.001)
        return (f"Сначала будет пробное видео {cw.duration:.0f} с с "
                f"{cw.start:.0f} с места — это ~{frac * 100:.0f}% времени полной "
                f"обработки, зато сразу увидишь качество во весь экран.")

    def _sync_clip_caption(self) -> None:
        self.btn_clip.setText(f"▶ Сделать пробное видео {self._clip_seconds()} сек")
        self.btn_clip.setEnabled(bool(self.info) and not self._clip_disabled_reason())

    def _clip_disabled_reason(self) -> str:
        """Почему кнопка пробника недоступна (пусто — доступна)."""
        if self._proc and self._proc.isRunning():
            return "Сейчас идёт обработка — дождись её окончания."
        if not self.info:
            return "Сначала открой видео."
        if self.info.duration <= self._clip_seconds() + 0.5:
            return (f"Видео всего {self.info.duration:.0f} с — пробник был бы "
                    "длиннее самого видео.")
        return ""

    def _on_clip_toggle(self) -> None:
        self._sync_clip_caption()
        self._update_summary()
        try:
            self._settings.setValue("clip_on", self.chk_clip.isChecked())
            self._settings.setValue("clip_secs", self._clip_seconds())
        except Exception:  # noqa: BLE001
            pass

    def _on_clip_button(self) -> None:
        reason = self._clip_disabled_reason()
        if reason:
            self.lbl_status.setText(reason)
            return
        st = self._job_from_ui()
        if not st.output_dir:
            st.output_dir = str(Path(self.video).parent)
            self.ed_outdir.setText(st.output_dir)
        cw = self._clip_window()
        if cw is None:      # галочка снята или видео короткое — берём кусок сами
            total = self.info.duration
            secs = min(float(self._clip_seconds()), total)
            cw = ClipWindow(max(0.0, min(total * 0.3, max(0.0, total - secs))), secs)
        self._start_clip(st, cw)

    # ------------------------------------------------------------ GPU -------
    def _needed_vram_mb(self) -> int:
        if not self.info:
            return 0
        try:
            st = self._job_from_ui()
            return est_vram_mb(self.info.display_w, self.info.display_h, st.faces)
        except Exception:  # noqa: BLE001
            return 0

    def _refresh_gpu(self) -> int:
        g = gpu_mem()
        if not g:
            self.lbl_mem.setText("Видеопамять не видна (nvidia-smi не найден)")
            self.lbl_mem.setObjectName("warning")
            self.lbl_mem.style().unpolish(self.lbl_mem)
            self.lbl_mem.style().polish(self.lbl_mem)
            self.gpu_bar.setVisible(False)
            return 999999
        self.gpu_bar.setVisible(True)
        used, total, util = g
        free = total - used
        need = self._needed_vram_mb()
        if need:
            if free >= need:
                color, sign, verdict = "#10b981", "✓", "хватит"
            elif free >= 1400:
                color, sign = "#f59e0b", "⚠"
                verdict = "впритык — будет медленнее"
            else:
                color, sign = "#ef4444", "✖"
                verdict = "НЕ ХВАТАЕТ, закрой GPU-программы"
            self.lbl_mem.setText(
                f"{sign} Памяти: {free / 1024:.1f} из {total / 1024:.1f} ГБ, "
                f"нужно ~{need / 1024:.1f} — {verdict}")
        else:
            color = ("#10b981" if free >= 6000
                     else ("#f59e0b" if free >= 1400 else "#ef4444"))
            self.lbl_mem.setText(f"Памяти: свободно {free / 1024:.1f} из "
                                 f"{total / 1024:.1f} ГБ. Открой видео — "
                                 f"скажу, сколько нужно.")
        self.lbl_mem.setStyleSheet(f"color:{color}; font-weight:bold;")
        # полоса = сколько памяти СВОБОДНО (цвет по вердикту)
        self.gpu_bar.setValue(int(max(0, free) * 100 // max(1, total)))
        self.gpu_bar.setStyleSheet(
            f"QProgressBar::chunk {{ background:{color}; border-radius:7px; }}")
        return free

    # ------------------------------------------------------------ open -------
    def _choose_video(self) -> None:
        exts = " ".join("*" + e for e in sorted(VIDEO_EXTS))
        path, _ = QFileDialog.getOpenFileName(
            self, "Выберите видео", "", f"Видео ({exts});;Все файлы (*)")
        if path:
            self.open_video(path)

    def dragEnterEvent(self, ev) -> None:  # noqa: N802
        if ev.mimeData().hasUrls():
            for u in ev.mimeData().urls():
                if Path(u.toLocalFile()).suffix.lower() in VIDEO_EXTS:
                    ev.acceptProposedAction()
                    return

    def dropEvent(self, ev) -> None:  # noqa: N802
        for u in ev.mimeData().urls():
            p = Path(u.toLocalFile())
            if p.suffix.lower() in VIDEO_EXTS:
                self.open_video(str(p))
                break

    def open_video(self, path: str) -> None:
        if self._proc and self._proc.isRunning():
            QMessageBox.warning(self, "Занято", "Дождитесь окончания обработки или отмените её.")
            return
        try:
            info = probe(path)
        except ToolNotFound as e:
            answer = QMessageBox.question(
                self, "Нужен компонент",
                f"{e}\n\nОткрыть менеджер компонентов?",
                QMessageBox.Yes | QMessageBox.No, QMessageBox.Yes)
            if answer == QMessageBox.Yes:
                self._open_components()
            return
        except ValueError as e:
            QMessageBox.critical(self, "Ошибка", str(e))
            return
        except Exception as e:  # noqa: BLE001
            QMessageBox.critical(self, "Ошибка движка", str(e))
            return
        self.video, self.info = path, info
        self.rec = suggest(info, available_models=realesrgan_models())
        self.lbl_file.setText(Path(path).name)   # в шапке — только имя, путь в подсказке
        self.lbl_file.setToolTip(path)
        self.lbl_file.setStyleSheet("color:#60a5fa; font-weight:600;")
        self._fill_props()
        self._fill_rec()
        self.cmp.clear()
        self.lbl_prev_status.setText("Готовлю первый предпросмотр…")
        dur = max(1, int(info.duration * 1000))
        self.sld_pos.setEnabled(True)
        self.sld_pos.setRange(0, dur)
        self.sld_pos.setValue(int(dur * 0.3))
        self.btn_start.setEnabled(True)
        self.btn_openfolder.setVisible(False)
        self.pbar.setValue(0)
        self._mode = ""
        self._clip_path = ""
        self._clip_st = None
        purge_clips()          # подчищаем пробники, оставшиеся от прошлых запусков
        self._sync_clip_caption()
        self.lbl_status.setText("Видео проанализировано — настройки подобраны автоматически.")
        # default out dir
        last_parent = self._settings.value("out_parent", "", type=str)
        base = Path(last_parent) if last_parent else Path(path).parent
        self.ed_outdir.setText(str(base / (Path(path).stem + "_улучш")))
        self._update_summary()
        # если после заполнения окно стало выше экрана — прижимаем к верху
        scr = self.screen().availableGeometry()
        if self.y() + self.height() > scr.bottom() + 2:
            self.move(self.x(), max(scr.top(), scr.bottom() - self.height() + 2))
        self._start_analysis()

    # ------------------------------------------------ авто-подбор по замерам --
    def _start_analysis(self) -> None:
        """Фоново смотрим САМО содержимое видео: зерно, квадратики сжатия, лица.

        До этих замеров подбор опирается только на битрейт — он может испортить
        хорошее видео лишней чисткой. Предпросмотр рендерим уже по замерам.
        """
        if not (self.video and self.info):
            return
        self._an_video = self.video
        self.lbl_why.setVisible(True)
        self.lbl_why.setText("Смотрю содержимое видео: зерно, квадратики сжатия, "
                             "лица… (обычно 5–20 с)")
        self._an = AnalyzeWorker(self.video, self.info, True, self)
        self._an.done.connect(self._analysis_done)
        self._an.start()

    def _analysis_done(self, c) -> None:
        if not self.info or self._an_video != self.video:
            return                       # пока считали, открыли другое видео
        self._content = c
        old = (self.rec.get("presets") or {}).get(self.rec.get("recommended", ""))
        self.rec = suggest(self.info, c, available_models=realesrgan_models())
        self._fill_props()               # диагностика теперь с объяснениями замеров
        touched = old is not None and not self._ui_matches(old)
        if not touched:
            self._fill_rec()             # автомат сам выставил подобранные настройки
        self._show_why(touched)
        self._update_rec_status()
        QTimer.singleShot(250, self._auto_preview)

    def _ui_matches(self, st: JobSettings) -> bool:
        """Не трогал ли человек настройки руками, пока шли замеры."""
        cur = self._job_from_ui()
        return all(getattr(cur, f) == getattr(st, f) for f in (
            "target_long", "upscaler", "denoise", "deblock", "deinterlace",
            "rife", "rife_model", "faces", "quality"))

    def _show_why(self, touched: bool) -> None:
        why = list(self.rec.get("why") or [])
        full = "Почему система подобрала так:\n• " + "\n• ".join(why)
        if touched:
            full += ("\n\n⚠ Ты уже менял настройки руками — автомат свои новые "
                     "догадки не навязывает. Кнопка «Вернуть как подобрала система» "
                     "всё вернёт.")
        self.lbl_why.setToolTip(full)
        self.lbl_why.setToolTipDuration(60000)
        short = why[:2] if why else []
        self.lbl_why.setText("Подобрано по замерам: " + "; ".join(short) +
                             (f" … ещё {len(why) - len(short)}"
                              if len(why) > len(short) else ""))

    def _fill_props(self) -> None:
        v = self.info
        pl = self.prop_labels
        pl["codec"].setText(f"{v.vcodec} ({v.pix_fmt})")
        rot = f", поворот {v.rotation}°" if v.rotation else ""
        orient = "вертикальное" if v.is_portrait else "горизонтальное"
        pl["size"].setText(f"{v.display_w}×{v.display_h} ({orient}{rot})")
        pl["fps"].setText(f"{v.fps:g}" + (" (VFR!)" if v.is_vfr else ""))
        pl["duration"].setText(fmt_hms(v.duration * 1000))
        pl["bitrate"].setText(f"{v.bit_rate / 1_000_000:.2f} Мбит/с" if v.bit_rate else "—")
        pl["bpp"].setText(f"{v.bit_per_pixel:.3f}" if v.bit_per_pixel else "—")
        pl["audio"].setText(f"{v.acodec}, {v.achannels} кан." if v.acodec else "нет")
        pl["interlace"].setText("межстрочная ⚠" if v.is_interlaced else "прогрессивная")
        pl["hdr"].setText("да ⚠" if v.is_hdr else "нет")
        pl["size_mb"].setText(f"{v.size_bytes / 1e6:.1f} МБ")
        notes = self.rec.get("notes", [])
        if notes:
            html = "<ul style='margin:0; padding-left:14px;'>"
            for n in notes:
                html += f"<li style='margin-bottom:2px;'>{n}</li>"
            html += "</ul>"
            self.lbl_notes.setText(html)
        else:
            self.lbl_notes.setText("✓ Замечаний нет")

    def _fill_rec(self) -> None:
        self.cmb_target.blockSignals(True)
        self.cmb_target.clear()
        rec_name = self.rec["recommended"]
        rec_t = (self.rec.get("presets") or {}).get(
            rec_name, JobSettings()).target_long
        self.cmb_target.addItem("Без увеличения (только AI-реставрация)", 0)
        for t in self.rec["targets"]:
            lbl = TARGET_LABELS.get(t, str(t))
            mark = " ✓" if t == rec_t else ""
            self.cmb_target.addItem(f"{lbl}{mark}", t)
        idx = self.cmb_target.findData(rec_t)
        self.cmb_target.setCurrentIndex(
            idx if idx >= 0 else min(1, self.cmb_target.count() - 1))
        self.cmb_target.blockSignals(False)
        self.cmb_denoise.setCurrentIndex(
            self.cmb_denoise.findData(self.rec["denoise"]))
        self.chk_deblock.setChecked(self.rec["deblock"])
        self.chk_rife.setChecked(self.rec["rife"])
        rec_name = self.rec["recommended"]
        for i in range(self.cmb_preset.count()):
            base = self.cmb_preset.itemText(i).split("✓")[0].strip()
            mark = " ✓" if base == rec_name else ""
            self.cmb_preset.setItemText(i, base + mark)
        self.cmb_preset.setCurrentText(rec_name + " ✓")
        self._apply_preset(rec_name)

    def _apply_preset(self, name: str) -> None:
        name = name.split("✓")[0].strip()
        st: JobSettings | None = (self.rec.get("presets") or {}).get(name)
        if not st:
            return
        i = self.cmb_target.findData(st.target_long)
        self.cmb_target.setCurrentIndex(i if i >= 0 else 0)
        self.cmb_denoise.setCurrentIndex(self.cmb_denoise.findData(st.denoise))
        self.chk_deblock.setChecked(st.deblock)
        self.chk_faces.setChecked(st.faces)
        self.cmb_deint.setCurrentIndex(self.cmb_deint.findData(st.deinterlace))
        self.chk_rife.setChecked(st.rife)
        j = self.cmb_rife_model.findData(st.rife_model)
        if j >= 0:
            self.cmb_rife_model.setCurrentIndex(j)
        self.cmb_quality.setCurrentIndex(self.cmb_quality.findData(st.quality))
        k = self.cmb_model.findData(st.upscaler)
        if k >= 0:
            self.cmb_model.setCurrentIndex(k)
        self._update_summary()

    # ------------------------------------------------------------ settings --
    def _job_from_ui(self) -> JobSettings:
        st = JobSettings(
            target_long=self.cmb_target.currentData() or 0,
            upscaler=self.cmb_model.currentData(),
            denoise=self.cmb_denoise.currentData(),
            deblock=self.chk_deblock.isChecked(),
            deinterlace=self.cmb_deint.currentData(),
            rife=self.chk_rife.isChecked(),
            rife_model=self.cmb_rife_model.currentData(),
            faces=self.chk_faces.isChecked(),
            quality=self.cmb_quality.currentData(),
            output_dir=self.ed_outdir.text().strip(),
        )
        return st

    def _update_summary(self) -> None:
        if not self.info:
            return
        st = self._job_from_ui()
        ow, oh = output_size(self.info, st)
        scale = model_scale(self.info, st)
        fps_out = out_fps(self.info, st)
        chunk, nch = _plan_chunks(self.info, st, ow, oh, scale)
        txt = (f"Результат: {ow}×{oh} @ {fps_out:g} fps, AI всегда ×4 → точный размер, "
               f"{self.info.frames_est * (2 if st.rife else 1)} кадров, чанков: {nch}"
               f"{', лица: GFPGAN' if st.faces else ''}.")
        if self.info.is_hdr:
            txt += "\n⚠ HDR: цвет может быть искажён — сначала сделайте предпросмотр."
        note = self._clip_note()
        if note:
            txt += "\n" + note
        elif self.info and self.chk_clip.isChecked():
            txt += ("\nПробного видео не будет: оно вышло бы длиннее самого "
                    "видео — гоню сразу всё.")
        self.lbl_summary.setText(txt)
        self._update_rec_status()
        self._refresh_gpu()

    # ------------------------------------------------- рекомендации UI ------
    def _update_rec_status(self) -> None:
        """Честно показываем: всё как подобрала система или пользователь
        отклонился — и даём кнопку возврата к рекомендации."""
        name = self.rec.get("recommended", "")
        rs = (self.rec.get("presets") or {}).get(name)
        if not rs:
            self.lbl_rec.setText("")
            self.btn_rec_reset.setVisible(False)
            return
        st = self._job_from_ui()
        fields = [
            ("разрешение", st.target_long, rs.target_long),
            ("AI-модель", st.upscaler, rs.upscaler),
            ("шумодав", st.denoise, rs.denoise),
            ("деблок", st.deblock, rs.deblock),
            ("лица", st.faces, rs.faces),
            ("деинтерлейс", st.deinterlace, rs.deinterlace),
            ("плавность RIFE", st.rife, rs.rife),
            ("качество кодирования", st.quality, rs.quality),
        ]
        diff = [n for n, a, b in fields if a != b]
        if not diff:
            self.lbl_rec.setText(
                f"✓ Всё как подобрала система — пресет «{name}».")
            self.lbl_rec.setStyleSheet("color:#10b981; font-weight:600;")
            self.btn_rec_reset.setVisible(False)
        else:
            self.lbl_rec.setText(
                "⚠ Изменено вручную: " + ", ".join(diff) +
                f". Рекомендует система: «{name}».")
            self.lbl_rec.setStyleSheet("color:#f59e0b; font-weight:600;")
            self.btn_rec_reset.setVisible(True)

    def _reset_to_rec(self) -> None:
        name = self.rec.get("recommended", "")
        if not name:
            return
        if self.cmb_preset.currentText().split("✓")[0].strip() != name:
            self.cmb_preset.setCurrentText(name)  # вызовет _apply_preset
        else:
            self._apply_preset(name)

    def _choose_outdir(self) -> None:
        d = QFileDialog.getExistingDirectory(self, "Куда сохранить результат",
                                             self.ed_outdir.text() or str(Path(self.video).parent if self.video else "."))
        if d:
            self.ed_outdir.setText(d)
            self._settings.setValue("out_parent", str(Path(d).parent))

    # ------------------------------------------------------------ preview ---
    def _on_preview(self, auto: bool = False) -> None:
        if not self.video or not self.info:
            return
        if self._preview_job and self._preview_job.isRunning():
            return
        self._preview_auto = auto
        st = self._job_from_ui()
        t = self.sld_pos.value() / 1000.0
        self.pv_bar.setVisible(True)
        self.btn_prev_retry.setVisible(False)
        self.lbl_prev_status.setText("Подготовка предпросмотра…")
        self._preview_job = PreviewWorker(self.video, st, t, self)
        self._preview_job.stage.connect(self.lbl_prev_status.setText)
        self._preview_job.done.connect(self._preview_done)
        self._preview_job.fail.connect(self._preview_fail)
        self._preview_job.start()

    def _preview_done(self, res: dict) -> None:
        self.pv_bar.setVisible(False)
        self.btn_prev_retry.setVisible(False)
        self.cmp.load(res["before"], res["after"])
        self.lbl_prev_status.setText(
            f"Готово за {res.get('secs', 0):.0f} с. Кадр на {res['t']:.1f} с: "
            f"{self.info.display_w}×{self.info.display_h} → "
            f"{res['out_w']}×{res['out_h']} (итоговый размер). Тяните синюю линию — сравнение.")
        if getattr(self, "_pending_preview", False):
            QTimer.singleShot(200, self._auto_preview)

    def _preview_fail(self, msg: str) -> None:
        self.pv_bar.setVisible(False)
        self.btn_prev_retry.setVisible(True)
        self.lbl_prev_status.setText("Ошибка предпросмотра: " + msg)
        if not getattr(self, "_preview_auto", False):
            QMessageBox.critical(self, "Предпросмотр не удался", msg)
        if getattr(self, "_pending_preview", False):
            QTimer.singleShot(200, self._auto_preview)

    # ------------------------------------------------------------ process ---
    def _on_start(self) -> None:
        """Запуск обработки: сначала пробное видео (если включено), потом всё."""
        if not self.video or self.info is None:
            return
        if self._proc and self._proc.isRunning():
            self.lbl_status.setText(
                "Уже идёт обработка — дождись окончания или нажми «Отменить».")
            return
        st = self._job_from_ui()
        if not st.output_dir:
            st.output_dir = str(Path(self.video).parent)
            self.ed_outdir.setText(st.output_dir)
        required = ["ffmpeg", "realesrgan"]
        if st.rife:
            required.append("rife")
        if st.faces:
            try:
                # Только проверяем наличие импортируемого runtime; модель не
                # загружаем заранее и не держим CUDA занятой до обработки.
                from engine.faces import runtime_status
                ready, detail = runtime_status()
                if not ready:
                    raise ToolNotFound(detail)
            except (ImportError, ValueError, ToolNotFound) as e:
                QMessageBox.warning(
                    self, "Нужен компонент GFPGAN",
                    f"{e}\n\nОткройте «Компоненты» и установите runtime для улучшения лиц.")
                return
        try:
            get_tools(*required)
        except ToolNotFound as e:
            answer = QMessageBox.question(
                self, "Нужны компоненты",
                f"{e}\n\nОткрыть менеджер компонентов?",
                QMessageBox.Yes | QMessageBox.No, QMessageBox.Yes)
            if answer == QMessageBox.Yes:
                self._open_components()
            return
        free = self._refresh_gpu()
        need = self._needed_vram_mb()
        if free < max(need, 1400):
            hard = free < 1400
            extra = ("Меньше 1.4 ГБ — почти наверняка не хватит даже на мелкие "
                     "тайлы, обработка упадёт с ошибкой.\n\n" if hard else
                     "Хватит, но кадры будут резаться на тайлы — обработка пойдёт "
                     "в разы медленнее.\n\n")
            res = QMessageBox.question(
                self, "Мало видеопамяти",
                f"Свободно {free / 1024:.1f} ГБ видеопамяти, а этому режиму нужно "
                f"~{need / 1024:.1f} ГБ.\n\n{extra}"
                "Сильнее всего ускорит закрытие программ, которые грузят GPU "
                "(ассистент, игры, нейросети).\n\nПродолжить?",
                QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
            if res != QMessageBox.Yes:
                return
        cw = self._clip_window()
        if cw is None:
            if self.chk_clip.isChecked():
                self.lbl_status.setText(
                    f"Видео всего {self.info.duration:.0f} с: пробник вышел бы "
                    "длиннее него — гоню сразу всё видео.")
            self._start_full(st)
        else:
            self._start_clip(st, cw)

    def _start_clip(self, st: JobSettings, cw: ClipWindow) -> None:
        """Сначала пробник: тот же конвейер и те же настройки, только мало секунд."""
        self._mode = "clip"
        self._clip_st = st
        self._clip_dur = float(cw.duration)
        self._delete_clip()
        purge_clips()               # старые пробники в work\probniki больше не нужны
        self._set_busy(True)
        self._start_ts = time.time()
        self.pbar.setValue(0)
        frac = cw.duration / max(self.info.duration, 0.001)
        self.lbl_status.setText(
            f"Пробное видео: {cw.duration:.0f} с с {cw.start:.0f} с · "
            f"это ~{frac * 100:.0f}% времени полной обработки · "
            f"результат будет {self._size_text(st)}")
        self._proc = ProcessWorker(self.video, st, self, clip=cw)
        self._wire_proc()

    def _start_full(self, st: JobSettings) -> None:
        self._mode = "full"
        self._clip_dur = 0.0
        self._set_busy(True)
        self._start_ts = time.time()
        self.pbar.setValue(0)
        self.lbl_status.setText("Начинаю обработку всего видео…")
        self._proc = ProcessWorker(self.video, st, self)
        self._wire_proc()

    def _wire_proc(self) -> None:
        self._proc.progress.connect(self._on_progress)
        self._proc.done.connect(self._on_done)
        self._proc.fail.connect(self._on_fail)
        self._proc.cancelled.connect(self._on_cancelled)
        self._proc.start()

    def _size_text(self, st: JobSettings) -> str:
        ow, oh = output_size(self.info, st)
        return f"{ow}×{oh} @ {out_fps(self.info, st):g} fps"

    def _set_busy(self, busy: bool) -> None:
        for w in (self.btn_open, self.btn_components, self.btn_start, self.btn_rec_reset,
                  self.cmb_preset, self.cmb_target, self.cmb_model, self.cmb_denoise,
                  self.cmb_deint, self.cmb_rife_model, self.cmb_quality,
                  self.chk_rife, self.chk_deblock, self.chk_faces, self.sld_pos,
                  self.chk_clip, self.cmb_clip_secs, self.btn_clip):
            w.setEnabled(not busy)
        if not busy and self.info:
            self.btn_start.setEnabled(True)
            self._sync_clip_caption()
        self.btn_cancel.setEnabled(busy)

    def _on_progress(self, stage: str, frac: float, msg: str) -> None:
        self.pbar.setValue(int(frac * 1000))
        eta = ""
        if frac > 0.02:
            elapsed = time.time() - self._start_ts
            left = elapsed / frac - elapsed
            if self._mode == "clip" and self.info:
                k = max(self.info.duration, 0.001) / max(self._clip_dur, 0.001)
                eta = (f"  ·  пробнику осталось ~{fmt_hms(left * 1000)}"
                       f"  ·  всё видео потом ~{fmt_hms(left * k * 1000)}")
            else:
                eta = f"  ·  осталось ~{fmt_hms(left * 1000)}"
        tag = "ПРОБНОЕ ВИДЕО · " if self._mode == "clip" else ""
        self.lbl_status.setText(f"{tag}{stage}: {msg}{eta}")

    def _on_done(self, path: str) -> None:
        dt = time.time() - self._start_ts
        if self._mode == "clip":
            self._ask_about_clip(path, dt)
            return
        self._set_busy(False)
        self._refresh_gpu()
        self.pbar.setValue(1000)
        self.lbl_status.setText(f"Готово за {fmt_hms(dt * 1000)}: {path}")
        self.btn_openfolder.setVisible(True)
        self._fanfare()
        try:
            if self.ed_outdir.text():
                self._settings.setValue("out_parent", str(Path(self.ed_outdir.text())))
        except Exception:
            pass

    # ------------------------------------------------- пробник: решение ------
    def _ask_about_clip(self, path: str, dt: float) -> None:
        """Пробник готов: показываем его (можно во весь экран) и СПРАШИВАЕМ —
        идём ли дальше. Полное видео стартует только по зелёной кнопке."""
        self.pbar.setValue(1000)
        self._clip_path = path
        self._fanfare()
        st = self._clip_st or self._job_from_ui()
        cw = self._clip_window() or ClipWindow(0.0, float(self._clip_dur))
        k = max(self.info.duration, 0.001) / max(self._clip_dur, 0.001)
        details = (
            f"Пробник: {self._clip_dur:.0f} с с {cw.start:.0f} с · "
            f"{self._size_text(st)} · рендерился {fmt_hms(dt * 1000)}\n"
            f"Всё видео: {fmt_hms(self.info.duration * 1000)} — при том же темпе "
            f"это примерно {fmt_hms(dt * 1000 * k)}.\n"
            f"Файл пробника: {Path(path).name} (он временный — удалится после решения).")
        self.lbl_status.setText(
            f"Пробное видео готово за {fmt_hms(dt * 1000)} — смотри во весь экран. "
            "Полная обработка ещё НЕ начиналась.")
        dlg = ClipReviewDialog(path, self, details=details)
        accepted = dlg.exec() == QDialog.Accepted
        dlg.deleteLater()
        self._delete_clip()
        if accepted:
            self.lbl_status.setText(
                "Качество подтвердил — пробник удалён, запускаю полное видео…")
            self._start_full(st)
        else:
            self._mode = ""
            self._set_busy(False)
            self._refresh_gpu()
            self.pbar.setValue(0)
            self.lbl_status.setText(
                "Пробник удалён, полное видео НЕ запускалось. Поменяй настройки "
                "(или сними галочку «Сначала сделать пробное видео») и нажми "
                "«УЛУЧШИТЬ ВИДЕО» заново.")

    def _delete_clip(self) -> None:
        """Пробник — расходный материал: посмотрели и удалили."""
        p = self._clip_path
        self._clip_path = ""
        if not p:
            return
        try:
            Path(p).unlink(missing_ok=True)
        except OSError:
            pass

    def _on_fail(self, msg: str) -> None:
        was_clip = self._mode == "clip"
        self._mode = ""
        self._delete_clip()
        self._set_busy(False)
        self.pbar.setValue(0)
        self.lbl_status.setText(
            "Пробное видео не вышло — полное видео НЕ запускалось." if was_clip
            else "Ошибка обработки.")
        self._sad_tone()
        if was_clip:
            QMessageBox.critical(
                self, "Пробное видео не удалось",
                msg + "\n\nПолная обработка не начиналась: пробник нужен был, "
                      "чтобы проверить настройки до большого прогона.\n"
                      "Поменяй настройки и попробуй ещё раз.")
        else:
            QMessageBox.critical(self, "Обработка не удалась", msg)

    # ---------------------------------------------------------------- звук ---
    def _fanfare(self) -> None:
        """Фанфары в конце успешной обработки (те же, что в OpenCode)."""
        wav = Path(__file__).resolve().parents[1] / "sounds" / "fanfare.wav"
        try:
            import winsound
            if wav.exists():
                winsound.PlaySound(str(wav), winsound.SND_FILENAME | winsound.SND_ASYNC)
            else:
                winsound.PlaySound("SystemExclamation", winsound.SND_ALIAS)
        except Exception:  # noqa: BLE001
            pass

    def _sad_tone(self) -> None:
        try:
            import winsound
            winsound.PlaySound("SystemHand", winsound.SND_ALIAS)
        except Exception:  # noqa: BLE001
            pass

    def _on_cancel(self) -> None:
        if self._proc:
            self._proc.cancel()
        self.btn_cancel.setEnabled(False)
        self.lbl_status.setText("Отменяю пробное видео…" if self._mode == "clip"
                                else "Отменяю…")

    def _on_cancelled(self) -> None:
        was_clip = self._mode == "clip"
        self._mode = ""
        self._delete_clip()
        self._set_busy(False)
        self.pbar.setValue(0)
        self.lbl_status.setText(
            "Пробное видео отменено, пробник удалён. Полное видео не запускалось."
            if was_clip else "Обработка отменена.")

    def closeEvent(self, ev) -> None:  # noqa: N802
        """Уходя, не оставляем пробники на диске."""
        self._delete_clip()
        purge_clips()
        super().closeEvent(ev)

    def _open_out_folder(self) -> None:
        d = self.ed_outdir.text()
        if d:
            QDesktopServices.openUrl(QUrl.fromLocalFile(d))
