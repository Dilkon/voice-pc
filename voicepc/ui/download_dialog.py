"""Окно загрузки голосов. Его открывает установщик (VoicePC.exe --download-models)
и сама программа, если голосов нет."""
import logging
import threading
import time

from PySide6.QtCore import QObject, Qt, Signal
from PySide6.QtWidgets import QDialog, QHBoxLayout, QLabel, QProgressBar, QPushButton, QVBoxLayout

from .. import i18n
from ..download import Cancelled, download_all, missing
from ..errors import explain
from ..i18n import tr
from .style import STYLE

log = logging.getLogger(__name__)


class _Bridge(QObject):
    progress = Signal(str, int, int, int, int)
    finished = Signal(str)  # "" — успех, "cancel" — отмена, иначе текст ошибки


class DownloadDialog(QDialog):
    def __init__(self, parent=None, installer=False):
        super().__init__(parent)
        self.setWindowTitle(tr("Voice PC — загрузка голосов"))
        self.setStyleSheet(STYLE)
        self.setMinimumWidth(520)
        self.setWindowFlag(Qt.WindowContextHelpButtonHint, False)
        if installer:
            self.setWindowFlag(Qt.WindowStaysOnTopHint, True)
        self.installer = installer
        self.ok = False

        lay = QVBoxLayout(self)
        lay.setContentsMargins(20, 18, 20, 18)
        lay.setSpacing(10)
        head = QLabel(tr("Скачиваются голоса для озвучки (≈1,2 ГБ). Это нужно один раз."))
        head.setWordWrap(True)
        lay.addWidget(head)
        self.title = QLabel(tr("Подготовка…"))
        self.title.setStyleSheet("font-weight: bold;")
        lay.addWidget(self.title)
        self.bar = QProgressBar()
        self.bar.setRange(0, 1000)
        self.bar.setTextVisible(False)
        lay.addWidget(self.bar)
        self.info = QLabel("")
        self.info.setWordWrap(True)
        self.info.setProperty("class", "caption")
        lay.addWidget(self.info)

        row = QHBoxLayout()
        row.addStretch(1)
        self.retry = QPushButton(tr("Повторить"))
        self.retry.clicked.connect(self.start)
        self.close_btn = QPushButton(tr("Отмена"))
        self.close_btn.clicked.connect(self._cancel_or_close)
        row.addWidget(self.retry)
        row.addWidget(self.close_btn)
        lay.addLayout(row)

        self._b = _Bridge()
        self._b.progress.connect(self._on_progress)
        self._b.finished.connect(self._on_finished)
        self._cancel = threading.Event()
        self._running = False
        self.start()

    def start(self):
        self.retry.hide()
        self.close_btn.setText(tr("Отмена"))
        self.title.setStyleSheet("font-weight: bold;")
        self._cancel.clear()
        self._running = True
        self._t0, self._done0 = time.monotonic(), None
        threading.Thread(target=self._work, daemon=True).start()

    def _work(self):
        try:
            download_all(self._b.progress.emit, self._cancel)
            self._b.finished.emit("")
        except Cancelled:
            self._b.finished.emit("cancel")
        except Exception as e:  # noqa: BLE001
            log.exception("download")
            self._b.finished.emit(explain(e))

    def _on_progress(self, title, done, total, k, n):
        self.title.setText(tr("{title}  ({k} из {n})", title=title, k=k + 1, n=n))
        if not total:
            self.bar.setRange(0, 0)  # распаковка: бегущая полоса
            self.info.setText(tr("Распаковка…"))
            return
        self.bar.setRange(0, 1000)
        self.bar.setValue(int(done * 1000 / total))
        now = time.monotonic()
        if self._done0 is None or done < self._done0:
            self._t0, self._done0 = now, done
        speed = (done - self._done0) / max(0.5, now - self._t0)
        left = (total - done) / speed if speed > 1e4 else 0
        txt = tr("{done} из {total} МБ", done=f"{done / 1e6:.0f}", total=f"{total / 1e6:.0f}")
        if speed > 1e4:
            txt += "  ·  " + tr("{speed} МБ/с", speed=f"{speed / 1e6:.1f}")
            if left >= 60:
                txt += "  ·  " + tr("осталось ~{t} мин", t=int(left // 60))
            elif left > 1:
                txt += "  ·  " + tr("осталось ~{t} с", t=int(left))
        self.info.setText(txt)

    def _on_finished(self, err):
        self._running = False
        self.bar.setRange(0, 1000)
        if not err:
            self.ok = True
            self.bar.setValue(1000)
            self.accept()
            return
        if err == "cancel":
            self.reject()
            return
        self.title.setText(tr("Не удалось скачать голоса"))
        self.title.setStyleSheet("font-weight: bold; color: #E53935;")
        tail = (tr("Можно повторить сейчас или позже: программа предложит скачать голоса при запуске.")
                if self.installer else tr("Проверьте интернет и повторите."))
        self.info.setText(f"{err}\n\n{tail}")
        self.retry.show()
        self.close_btn.setText(tr("Пропустить") if self.installer else tr("Закрыть"))
        self.adjustSize()

    def _cancel_or_close(self):
        if self._running:
            self._cancel.set()
            self.close_btn.setText(tr("Отмена…"))
        else:
            self.reject()

    def closeEvent(self, e):
        if self._running:
            self._cancel.set()
        super().closeEvent(e)


def run_installer_mode(lang: str = "") -> int:
    """Режим установщика: окно загрузки; программа установки ждёт его закрытия.
    Код возврата всегда 0 — без голосов программа всё равно установится и предложит скачать их позже."""
    from PySide6.QtWidgets import QApplication

    i18n.set_lang(lang or i18n.default_lang())
    if not missing():
        return 0
    from pathlib import Path

    from PySide6.QtGui import QIcon
    app = QApplication.instance() or QApplication([])
    app.setWindowIcon(QIcon(str(Path(__file__).parent / "icon.png")))
    DownloadDialog(installer=True).exec()
    return 0
