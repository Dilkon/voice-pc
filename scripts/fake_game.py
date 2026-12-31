"""Окно-имитация PS Remote Play для проверки: движущийся фон и субтитры по расписанию.
Запуск: python scripts/fake_game.py  (заголовок окна «Fake PS Remote Play»)."""
import sys
import time

from PySide6.QtCore import QPointF, Qt, QTimer
from PySide6.QtGui import QColor, QFont, QLinearGradient, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QApplication, QWidget

SUBS = [
    (1.0, 3.5, ["Где ты был вчера?"]),
    (4.0, 7.0, ["Я ходил", "в магазин за хлебом."]),
    (7.5, 10.0, ["Кратос: Останови этот вагон."]),
    (10.5, 13.0, ["Фрейя: Почему мы стоим"]),
    (13.0, 15.0, ["здесь так долго?"]),
]


class Game(QWidget):
    def __init__(self, moving=True):
        super().__init__()
        self.setWindowTitle("Fake PS Remote Play")
        self.resize(1280, 720)
        self.t0 = time.time()
        self.moving = moving
        QTimer(self, interval=33, timeout=self.update).start()

    def paintEvent(self, _):
        t = (time.time() - self.t0) % 16.0  # расписание повторяется
        p = QPainter(self)
        g = QLinearGradient(0, 0, self.width(), self.height())
        g.setColorAt(0, QColor("#355"))
        g.setColorAt(1, QColor("#a86"))
        p.fillRect(self.rect(), g)
        if self.moving:
            for k in range(5):
                p.fillRect(int((t * 120 + k * 280) % 1500) - 150, 80 + k * 110, 120, 170, QColor("#c95" if k % 2 else "#456"))
        p.setRenderHint(QPainter.Antialiasing)
        font = QFont("Arial", 30, QFont.Bold)
        for a, b, lines in SUBS:
            if a <= t < b:
                for i, line in enumerate(lines):
                    path = QPainterPath()
                    path.addText(QPointF(0, 0), font, line)
                    r = path.boundingRect()
                    path.translate((self.width() - r.width()) / 2 - r.left(), self.height() * 0.80 + i * 52)
                    p.strokePath(path, QPen(Qt.black, 7))
                    p.fillPath(path, Qt.white)


if __name__ == "__main__":
    app = QApplication(sys.argv)
    w = Game(moving="--static" not in sys.argv)
    w.show()
    sys.exit(app.exec())
