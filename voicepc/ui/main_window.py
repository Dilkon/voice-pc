"""Главное окно: слева картинка окна PS Remote Play с рамкой зоны, справа управление."""
import numpy as np
from PySide6.QtCore import QObject, Qt, QTimer, Signal
from PySide6.QtGui import QFont, QImage, QPixmap, QTextCursor
from PySide6.QtWidgets import (QButtonGroup, QCheckBox, QComboBox, QFrame, QHBoxLayout, QLabel, QMainWindow,
                               QPushButton, QSizePolicy, QSlider, QTextEdit, QVBoxLayout, QWidget)

from .. import AUTHOR, __version__
from ..capture import list_windows
from ..controller import Controller
from ..i18n import lang, set_lang, tr
from ..settings import Settings
from ..tts.engines import available, voices_for
from . import hotkey
from .style import STYLE
from .zone_view import ZoneView



class Bridge(QObject):
    changed = Signal()


def options(items, current, on_pick, parent_layout):
    """Ряд кнопок-переключателей; выбранная залита жёлтым."""
    row = QHBoxLayout()
    row.setSpacing(6)
    group = QButtonGroup(parent_layout.parentWidget() if parent_layout.parentWidget() else None)
    group.setExclusive(True)
    buttons = {}
    for value, text, enabled in items:
        b = QPushButton(text)
        b.setProperty("class", "opt")
        b.setCheckable(True)
        b.setEnabled(enabled)
        b.setChecked(value == current)
        b.clicked.connect(lambda _=False, v=value: on_pick(v))
        group.addButton(b)
        row.addWidget(b)
        buttons[value] = b
    row.addStretch(1)
    return row, buttons, group


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.resize(1400, 820)
        self.setStyleSheet(STYLE)
        self.bridge = Bridge()
        self.bridge.changed.connect(self._schedule_refresh)
        self._refresh_pending = False
        self.s = Settings.load()
        self.c = Controller(self.s, self.bridge.changed.emit)

        root = QWidget()
        lay = QHBoxLayout(root)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        self.view = ZoneView()
        self.view.zone = (self.s.zone_left, self.s.zone_top, self.s.zone_right, self.s.zone_bottom)
        self.view.zoneChanged.connect(self._zone_dragged)
        self.view.zoneCommitted.connect(self._zone_committed)
        lay.addWidget(self.view, 1)

        panel = QWidget(objectName="panel")
        panel.setFixedWidth(420)
        pl = QVBoxLayout(panel)
        pl.setContentsMargins(16, 12, 16, 12)
        pl.setSpacing(10)
        lay.addWidget(panel)

        self.status = QLabel(objectName="status")
        self.status.setWordWrap(True)
        pl.addWidget(self.status)
        self.get_voices = QPushButton()
        self.get_voices.clicked.connect(self._download_voices)
        self.get_voices.hide()
        pl.addWidget(self.get_voices)

        wrow = QHBoxLayout()
        self.windows = QComboBox()
        self.windows.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.windows.activated.connect(self._window_picked)
        self.refresh_btn = refresh = QPushButton("↻")
        refresh.setFixedWidth(40)
        refresh.clicked.connect(self._fill_windows)
        self.window_label = QLabel()
        wrow.addWidget(self.window_label)
        wrow.addWidget(self.windows, 1)
        wrow.addWidget(refresh)
        pl.addLayout(wrow)

        brow = QHBoxLayout()
        self.start = QPushButton(objectName="start")
        self.start.setMinimumHeight(72)
        self.start.clicked.connect(self._toggle)
        self.reset = QPushButton(objectName="reset")
        self.reset.setMinimumHeight(72)
        self.reset.clicked.connect(self.c.reset)
        brow.addWidget(self.start, 2)
        brow.addWidget(self.reset, 1)
        pl.addLayout(brow)
        self._hotkey = hotkey.register(int(self.winId()))

        self.transcript = QTextEdit()
        self.transcript.setReadOnly(True)
        self.transcript.setMinimumHeight(140)
        pl.addWidget(self.transcript, 1)

        self.settings_box = QVBoxLayout()
        self.settings_box.setSpacing(8)
        pl.addLayout(self.settings_box)

        self.debug_img = QLabel()
        self.debug_img.setAlignment(Qt.AlignCenter)
        self.debug_text = QLabel(objectName="debug_text")
        self.debug_text.setWordWrap(True)
        pl.addWidget(self.debug_img)
        pl.addWidget(self.debug_text)

        self.setCentralWidget(root)
        self._set_texts()
        self._fill_windows(auto=True)
        self._timer = QTimer(self, interval=300, timeout=self.refresh)
        self._timer.start()
        self.refresh()

    # ---------- язык ----------

    def _set_texts(self):
        """Все постоянные надписи; остальные обновляет refresh()."""
        self.setWindowTitle(tr("Voice PC — озвучка субтитров"))
        self.view.hint = tr("Запустите PS Remote Play и выберите его окно справа.")
        self.get_voices.setText(tr("⬇ Скачать голоса (≈1,2 ГБ)"))
        self.window_label.setText(tr("Окно"))
        self.refresh_btn.setToolTip(tr("Обновить список окон"))
        self.reset.setText(tr("↺ СБРОС"))
        if self.windows.count():
            self.windows.setItemText(0, tr("— выберите окно —"))
        self._build_settings()
        self.view.update()

    def _pick_lang(self, value):
        self.c.set("ui_lang", value)
        set_lang(value)
        QTimer.singleShot(0, lambda: (self._set_texts(), self.refresh()))

    # ---------- настройки ----------

    def _clear(self, layout):
        while layout.count():
            it = layout.takeAt(0)
            if it.widget():
                it.widget().deleteLater()
            elif it.layout():
                self._clear(it.layout())

    def _row(self, label, inner):
        row = QHBoxLayout()
        cap = QLabel(label)
        cap.setProperty("class", "caption")
        cap.setFixedWidth(118)
        row.addWidget(cap)
        if isinstance(inner, QWidget):
            row.addWidget(inner, 1)
        else:
            row.addLayout(inner, 1)
        self.settings_box.addLayout(row)
        return cap

    def _build_settings(self):
        self._clear(self.settings_box)
        self._groups = []
        s = self.s
        line = QFrame()
        line.setFrameShape(QFrame.HLine)
        line.setStyleSheet("color: #1E1E1E;")
        self.settings_box.addWidget(line)

        def opt_row(label, items, current, key):
            row, _, g = options(items, current, lambda v: self._set(key, v, rebuild=True), self.settings_box)
            self._groups.append(g)
            self._row(label, row)

        # Подпись на двух языках, чтобы нужную кнопку нашёл любой.
        row, _, g = options([("ru", "Рус", True), ("uk", "Укр", True)], lang(), self._pick_lang, self.settings_box)
        self._groups.append(g)
        self._row("Язык / Мова", row)
        opt_row(tr("Текст"), [("ukr", "Укр", True), ("rus", "Ру", True), ("eng", "Eng", True)], s.ocr_lang, "ocr_lang")
        opt_row(tr("Голос"), [("uk", "Укр", True), ("ru", "Ру", True)], s.voice_lang, "voice_lang")
        key = "voice_uk" if s.voice_lang == "uk" else "voice_ru"
        timbre = QComboBox()
        for v in voices_for(s.voice_lang):
            timbre.addItem(tr(v.label) + ("" if available(v.id) else tr(" (не установлен)")), v.id)
        timbre.setCurrentIndex(max(0, timbre.findData(s.voice)))
        timbre.activated.connect(lambda i: self._set(key, timbre.itemData(i)))
        self._row(tr("Тембр"), timbre)

        rate = QSlider(Qt.Horizontal)
        rate.setRange(16, 50)  # 0.8..2.5 с шагом 0.05
        rate.setValue(round(s.speech_rate * 20))
        fmt = lambda x: tr("Скорость") + f" {x:.2f}".rstrip("0").rstrip(".") + "×"
        cap = self._row(fmt(s.speech_rate), rate)

        def on_rate(v):
            cap.setText(fmt(v / 20))
            self._set("speech_rate", v / 20)
        rate.valueChanged.connect(on_rate)

        chars = QCheckBox(tr("у каждого «Имя:» свой голос"))
        chars.setChecked(s.character_voices)
        chars.toggled.connect(lambda v: self._set("character_voices", v))
        self._row(tr("Персонажи"), chars)

        dbg = QCheckBox(tr("что видит OCR"))
        dbg.setChecked(s.debug)
        dbg.toggled.connect(lambda v: self._set("debug", v))
        self._row(tr("Отладка"), dbg)

        keys = tr("{key} — старт/стоп, даже из игры.", key=hotkey.NAME) if self._hotkey else \
            tr("{key} занята другой программой — используйте кнопку СТАРТ.", key=hotkey.NAME)
        hint = QLabel(tr("Рамку тяните мышью за края, внутри — двигать.") + " " + keys)
        hint.setProperty("class", "caption")
        hint.setWordWrap(True)
        self.settings_box.addWidget(hint)
        about = QLabel(f"Voice PC {__version__} · " + tr("автор: {name}", name=AUTHOR))
        about.setStyleSheet("color: #777; font-size: 12px;")
        self.settings_box.addWidget(about)

    def _set(self, key, value, rebuild=False):
        self.c.set(key, value)
        if rebuild:
            QTimer.singleShot(0, self._build_settings)

    # ---------- окна ----------

    def _fill_windows(self, auto=False):
        self.windows.clear()
        wins = list_windows()
        self.windows.addItem(tr("— выберите окно —"), 0)
        for w in wins:
            self.windows.addItem(w.title, w.hwnd)
        if auto and wins:
            saved = self.s.window_title
            pick = next((w for w in wins if saved and w.title == saved), None) or \
                next((w for w in wins if "remote play" in w.title.lower()), None)
            if pick:
                self.windows.setCurrentIndex(wins.index(pick) + 1)
                self.c.select_window(pick.hwnd, pick.title)
        elif self.c.capture.hwnd:
            i = self.windows.findData(self.c.capture.hwnd)
            if i >= 0:
                self.windows.setCurrentIndex(i)

    def _window_picked(self, i):
        hwnd = self.windows.itemData(i)
        if hwnd:
            self.c.select_window(hwnd, self.windows.itemText(i))
        else:
            self.c.capture.stop()
            self.view.set_frame(None)

    # ---------- зона ----------

    def _zone_dragged(self, l, t, r, b):
        self.s.zone_left, self.s.zone_top, self.s.zone_right, self.s.zone_bottom = l, t, r, b

    def _zone_committed(self):
        l, t, r, b = self.view.zone
        for k, v in (("zone_left", l), ("zone_top", t), ("zone_right", r), ("zone_bottom", b)):
            self.c.set(k, v)

    # ---------- старт ----------

    def _toggle(self):
        if self.start.isEnabled():
            self.c.toggle_running()
            self.refresh()

    def nativeEvent(self, event_type, message):
        if hotkey.is_hotkey(event_type, message):
            self._toggle()
            return True, 0
        return super().nativeEvent(event_type, message)

    # ---------- обновление ----------

    def _schedule_refresh(self):
        if not self._refresh_pending:
            self._refresh_pending = True
            QTimer.singleShot(30, self.refresh)

    def refresh(self):
        self._refresh_pending = False
        c = self.c
        text, err = c.status()
        self.get_voices.setVisible(not c.loading and not available(c.s.voice))
        self.status.setText(text)
        if self.status.property("error") != err:
            self.status.setProperty("error", err)
            self.status.style().unpolish(self.status)
            self.status.style().polish(self.status)

        self.start.setEnabled(not c.loading and not c.load_error and bool(c.capture.hwnd))
        self.start.setText(tr("■ СТОП") if c.running else tr("▶ СТАРТ"))
        if self.start.property("running") != c.running:
            self.start.setProperty("running", c.running)
            self.start.style().unpolish(self.start)
            self.start.style().polish(self.start)

        if c.preview is not self._shown_preview:
            self._shown_preview = c.preview
            self.view.set_frame(c.preview)
        self.view.dim = not c.running

        html = (_esc(c.transcript) + (f' <span style="color:rgba(189,189,189,0.6)">{_esc(c.live_text)}</span>' if c.live_text else "")) \
            or f'<span style="color:#777">{tr("Текст субтитров появится здесь")}</span>'
        if html != self._shown_html:
            self._shown_html = html
            self.transcript.setHtml(html)
            self.transcript.moveCursor(QTextCursor.End)

        dbg = c.debug if self.s.debug else None
        self.debug_img.setVisible(dbg is not None)
        self.debug_text.setVisible(dbg is not None)
        if dbg is not None and dbg is not self._shown_debug:
            self._shown_debug = dbg
            band = dbg.band
            h, w = band.shape[:2]
            img = QImage(np.ascontiguousarray(band).data, w, h, band.strides[0], QImage.Format_ARGB32).copy()
            self.debug_img.setPixmap(QPixmap.fromImage(img).scaledToWidth(388, Qt.SmoothTransformation))
            r = dbg.result
            self.debug_text.setText(tr("{ms} мс, уверенность {conf}%", ms=r.time_ms, conf=r.confidence) + "\n" + "\n".join(r.raw))
            self.view.set_boxes(r.boxes, w, h)
        elif dbg is None and self.view.boxes:
            self.view.set_boxes([], 1, 1)

    _shown_preview = None
    _shown_html = None
    _shown_debug = None

    def _download_voices(self):
        from .download_dialog import DownloadDialog
        DownloadDialog(self).exec()
        self._build_settings()  # тембры, которые стали доступны
        self.refresh()

    def closeEvent(self, e):
        self.c.capture.stop()
        hotkey.unregister(int(self.winId()))
        super().closeEvent(e)


def _esc(s: str) -> str:
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
