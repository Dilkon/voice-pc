"""Главное окно: слева картинка окна PS Remote Play с рамкой зоны, справа управление."""
import numpy as np
from PySide6.QtCore import QObject, Qt, QTimer, Signal
from PySide6.QtGui import QFont, QImage, QKeySequence, QPixmap, QShortcut, QTextCursor
from PySide6.QtWidgets import (QButtonGroup, QCheckBox, QComboBox, QFrame, QHBoxLayout, QLabel, QMainWindow,
                               QPushButton, QSizePolicy, QSlider, QTextEdit, QVBoxLayout, QWidget)

from ..capture import list_windows
from ..controller import Controller
from ..settings import Settings
from ..tts.engines import available, voices_for
from .zone_view import ZoneView

STYLE = """
QWidget { background: #0A0A0A; color: #E0E0E0; font-size: 14px; }
QLabel, QCheckBox { background: transparent; }
#panel { background: #141414; }
QLabel#status { font-weight: bold; padding: 4px 0; }
QLabel#status[error="true"] { color: #E53935; }
QLabel[class="caption"] { color: #BDBDBD; }
QPushButton { background: #1E1E1E; border: 0; border-radius: 10px; padding: 8px 12px; }
QPushButton:hover { background: #2A2A2A; }
QPushButton#start { background: #43A047; color: white; font-size: 26px; font-weight: bold; border-radius: 16px; }
QPushButton#start[running="true"] { background: #E53935; }
QPushButton#start:disabled { background: #2E4A2F; color: #8A8A8A; }
QPushButton#reset { font-size: 16px; font-weight: bold; border-radius: 16px; }
QPushButton[class="opt"] { background: transparent; border: 1.5px solid #FFEB3B; color: #FFEB3B; border-radius: 9px; padding: 5px 10px; }
QPushButton[class="opt"]:checked { background: #FFEB3B; color: #000; font-weight: 600; }
QPushButton[class="opt"]:disabled { border-color: #555; color: #555; }
QTextEdit { background: #000; border: 1px solid #1E1E1E; border-radius: 8px; padding: 6px; font-size: 17px; }
QComboBox { background: #1E1E1E; border: 1px solid #333; border-radius: 8px; padding: 6px 8px; }
QComboBox QAbstractItemView { background: #1E1E1E; selection-background-color: #FFEB3B; selection-color: #000; }
QSlider::groove:horizontal { height: 4px; background: rgba(255,255,255,0.3); border-radius: 2px; }
QSlider::sub-page:horizontal { background: #FFEB3B; border-radius: 2px; }
QSlider::handle:horizontal { background: #FFEB3B; width: 18px; height: 18px; margin: -7px 0; border-radius: 9px; }
QCheckBox::indicator { width: 18px; height: 18px; }
QLabel#debug_text { color: #9f9; font-family: Consolas; font-size: 12px; }
"""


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
        self.setWindowTitle("Voice PC — озвучка субтитров")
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
        self.view.hint = "Запустите PS Remote Play и выберите его окно справа."
        self.view.zoneChanged.connect(self._zone_dragged)
        self.view.zoneCommitted.connect(self._zone_committed)
        lay.addWidget(self.view, 1)

        panel = QWidget(objectName="panel")
        panel.setFixedWidth(420)
        pl = QVBoxLayout(panel)
        pl.setContentsMargins(16, 12, 16, 12)
        pl.setSpacing(10)
        lay.addWidget(panel)

        self.status = QLabel("Загрузка моделей…", objectName="status")
        self.status.setWordWrap(True)
        pl.addWidget(self.status)

        wrow = QHBoxLayout()
        self.windows = QComboBox()
        self.windows.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.windows.activated.connect(self._window_picked)
        refresh = QPushButton("↻")
        refresh.setToolTip("Обновить список окон")
        refresh.setFixedWidth(40)
        refresh.clicked.connect(self._fill_windows)
        wrow.addWidget(QLabel("Окно"))
        wrow.addWidget(self.windows, 1)
        wrow.addWidget(refresh)
        pl.addLayout(wrow)

        brow = QHBoxLayout()
        self.start = QPushButton("▶ СТАРТ", objectName="start")
        self.start.setMinimumHeight(72)
        self.start.clicked.connect(self._toggle)
        self.reset = QPushButton("↺ СБРОС", objectName="reset")
        self.reset.setMinimumHeight(72)
        self.reset.clicked.connect(self.c.reset)
        brow.addWidget(self.start, 2)
        brow.addWidget(self.reset, 1)
        pl.addLayout(brow)
        QShortcut(QKeySequence("F9"), self, activated=self._toggle)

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
        self._build_settings()
        self._fill_windows(auto=True)
        self._timer = QTimer(self, interval=300, timeout=self.refresh)
        self._timer.start()
        self.refresh()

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

        opt_row("Текст", [("ukr", "Укр", True), ("rus", "Ру", True), ("eng", "Eng", True)], s.ocr_lang, "ocr_lang")
        opt_row("Голос", [("uk", "Укр", True), ("ru", "Ру", True)], s.voice_lang, "voice_lang")
        key = "voice_uk" if s.voice_lang == "uk" else "voice_ru"
        timbre = QComboBox()
        for v in voices_for(s.voice_lang):
            timbre.addItem(v.label + ("" if available(v.id) else " (не установлен)"), v.id)
        timbre.setCurrentIndex(max(0, timbre.findData(s.voice)))
        timbre.activated.connect(lambda i: self._set(key, timbre.itemData(i)))
        self._row("Тембр", timbre)

        rate = QSlider(Qt.Horizontal)
        rate.setRange(16, 50)  # 0.8..2.5 с шагом 0.05
        rate.setValue(round(s.speech_rate * 20))
        fmt = lambda x: f"Скорость {x:.2f}".rstrip("0").rstrip(".") + "×"
        cap = self._row(fmt(s.speech_rate), rate)

        def on_rate(v):
            cap.setText(fmt(v / 20))
            self._set("speech_rate", v / 20)
        rate.valueChanged.connect(on_rate)

        chars = QCheckBox("у каждого «Имя:» свой голос")
        chars.setChecked(s.character_voices)
        chars.toggled.connect(lambda v: self._set("character_voices", v))
        self._row("Персонажи", chars)

        dbg = QCheckBox("что видит OCR")
        dbg.setChecked(s.debug)
        dbg.toggled.connect(lambda v: self._set("debug", v))
        self._row("Отладка", dbg)

        hint = QLabel("Рамку тяните мышью за края, внутри — двигать. F9 — старт/стоп.")
        hint.setProperty("class", "caption")
        hint.setWordWrap(True)
        self.settings_box.addWidget(hint)

    def _set(self, key, value, rebuild=False):
        self.c.set(key, value)
        if rebuild:
            QTimer.singleShot(0, self._build_settings)

    # ---------- окна ----------

    def _fill_windows(self, auto=False):
        self.windows.clear()
        wins = list_windows()
        self.windows.addItem("— выберите окно —", 0)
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

    # ---------- обновление ----------

    def _schedule_refresh(self):
        if not self._refresh_pending:
            self._refresh_pending = True
            QTimer.singleShot(30, self.refresh)

    def refresh(self):
        self._refresh_pending = False
        c = self.c
        text, err = c.status()
        self.status.setText(text)
        if self.status.property("error") != err:
            self.status.setProperty("error", err)
            self.status.style().unpolish(self.status)
            self.status.style().polish(self.status)

        self.start.setEnabled(not c.loading and not c.load_error and bool(c.capture.hwnd))
        self.start.setText("■ СТОП" if c.running else "▶ СТАРТ")
        if self.start.property("running") != c.running:
            self.start.setProperty("running", c.running)
            self.start.style().unpolish(self.start)
            self.start.style().polish(self.start)

        if c.preview is not self._shown_preview:
            self._shown_preview = c.preview
            self.view.set_frame(c.preview)
        self.view.dim = not c.running

        html = (_esc(c.transcript) + (f' <span style="color:rgba(189,189,189,0.6)">{_esc(c.live_text)}</span>' if c.live_text else "")) \
            or '<span style="color:#777">Текст субтитров появится здесь</span>'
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
            self.debug_text.setText(f"{r.time_ms} мс, уверенность {r.confidence}%\n" + "\n".join(r.raw))
            self.view.set_boxes(r.boxes, w, h)
        elif dbg is None and self.view.boxes:
            self.view.set_boxes([], 1, 1)

    _shown_preview = None
    _shown_html = None
    _shown_debug = None

    def closeEvent(self, e):
        self.c.capture.stop()
        super().closeEvent(e)


def _esc(s: str) -> str:
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
