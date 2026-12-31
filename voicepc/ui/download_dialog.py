"""Окно загрузки голосов. Его открывает установщик (VoicePC.exe --download-models)
и сама программа, если голосов нет."""
import threading
import time

from PySide6.QtCore import QObject, Qt, Signal
from PySide6.QtWidgets import QDialog, QHBoxLayout, QLabel, QProgressBar, QPushButton, QVBoxLayout

from ..download import Cancelled, download_all, missing
from .style import STYLE


def _explain(e: Exception) -> str:
    import socket
    import urllib.error
    if isinstance(e, urllib.error.HTTPError):
        return f"Сервер ответил ошибкой {e.code}."
    if isinstance(e, (urllib.error.URLError, socket.timeout, ConnectionError, TimeoutError)):
        return "Нет связи с сервером — проверьте подключение к интернету."
    return str(e) or e.__class__.__name__


class _Bridge(QObject):
    progress = Signal(str, int, int, int, int)
    finished = Signal(str)  # "" — успех, "cancel" — отмена, иначе текст ошибки


class DownloadDialog(QDialog):
    def __init__(self, parent=None, installer=False):
        super().__init__(parent)
        self.setWindowTitle("Voice PC — загрузка голосов")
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
        head = QLabel("Скачиваются голоса для озвучки (≈1,2 ГБ). Это нужно один раз.")
        head.setWordWrap(True)
        lay.addWidget(head)
        self.title = QLabel("Подготовка…")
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
        self.retry = QPushButton("Повторить")
        self.retry.clicked.connect(self.start)
        self.close_btn = QPushButton("Отмена")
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
        self.close_btn.setText("Отмена")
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
            self._b.finished.emit(_explain(e))

    def _on_progress(self, title, done, total, k, n):
        self.title.setText(f"{title}  ({k + 1} из {n})")
        if not total:
            self.bar.setRange(0, 0)  # распаковка: бегущая полоса
            self.info.setText("Распаковка…")
            return
        self.bar.setRange(0, 1000)
        self.bar.setValue(int(done * 1000 / total))
        now = time.monotonic()
        if self._done0 is None or done < self._done0:
            self._t0, self._done0 = now, done
        speed = (done - self._done0) / max(0.5, now - self._t0)
        left = (total - done) / speed if speed > 1e4 else 0
        txt = f"{done / 1e6:.0f} из {total / 1e6:.0f} МБ"
        if speed > 1e4:
            txt += f"  ·  {speed / 1e6:.1f} МБ/с"
            if left >= 60:
                txt += f"  ·  осталось ~{int(left // 60)} мин"
            elif left > 1:
                txt += f"  ·  осталось ~{int(left)} с"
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
        self.title.setText("Не удалось скачать голоса")
        self.title.setStyleSheet("font-weight: bold; color: #E53935;")
        tail = ("Можно повторить сейчас или позже: программа предложит скачать голоса при запуске."
                if self.installer else "Проверьте интернет и повторите.")
        self.info.setText(f"{err}\n\n{tail}")
        self.retry.show()
        self.close_btn.setText("Пропустить" if self.installer else "Закрыть")
        self.adjustSize()

    def _cancel_or_close(self):
        if self._running:
            self._cancel.set()
            self.close_btn.setText("Отмена…")
        else:
            self.reject()

    def closeEvent(self, e):
        if self._running:
            self._cancel.set()
        super().closeEvent(e)


def run_installer_mode() -> int:
    """Режим установщика: окно загрузки; программа установки ждёт его закрытия.
    Код возврата всегда 0 — без голосов программа всё равно установится и предложит скачать их позже."""
    from PySide6.QtWidgets import QApplication

    if not missing():
        return 0
    from pathlib import Path

    from PySide6.QtGui import QIcon
    app = QApplication.instance() or QApplication([])
    app.setWindowIcon(QIcon(str(Path(__file__).parent / "icon.png")))
    DownloadDialog(installer=True).exec()
    return 0
