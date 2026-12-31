"""OCR на синтетической полосе субтитров: белый текст с чёрной обводкой поверх «картинки игры»."""
import os

import numpy as np
import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


def render_band(lines: list[str], w=1920, h=270) -> np.ndarray:
    from PySide6.QtCore import QPointF, Qt
    from PySide6.QtGui import QColor, QFont, QGuiApplication, QImage, QLinearGradient, QPainter, QPainterPath, QPen

    from PySide6.QtGui import QFontDatabase

    QGuiApplication.instance() or QGuiApplication([])
    fid = QFontDatabase.addApplicationFont("C:/Windows/Fonts/arialbd.ttf")
    family = QFontDatabase.applicationFontFamilies(fid)[0]
    img = QImage(w, h, QImage.Format_ARGB32)
    p = QPainter(img)
    g = QLinearGradient(0, 0, w, h)
    g.setColorAt(0, QColor("#355"))
    g.setColorAt(1, QColor("#a86"))
    p.fillRect(0, 0, w, h, g)
    p.setRenderHint(QPainter.Antialiasing)
    font = QFont(family, 40, QFont.Bold)
    for i, line in enumerate(lines):
        path = QPainterPath()
        path.addText(QPointF(0, 0), font, line)
        r = path.boundingRect()
        path.translate((w - r.width()) / 2 - r.left(), 90 + i * 70)
        p.strokePath(path, QPen(Qt.black, 8))
        p.fillPath(path, Qt.white)
    p.end()
    arr = np.frombuffer(img.constBits(), np.uint8).reshape(h, img.bytesPerLine() // 4, 4)[:, :w].copy()
    return arr  # BGRA


@pytest.fixture(scope="module")
def ocr():
    from voicepc.ocr.paddle import PaddleOcr
    return PaddleOcr()


def test_two_lines(ocr):
    r = ocr.recognize(render_band(["Где ты был вчера?", "Кратос: Останови этот вагон."]))
    assert r.text.splitlines() == ["Где ты был вчера?", "Кратос: Останови этот вагон."], r.raw
    assert r.confidence >= 80


def test_ukrainian(ocr):
    r = ocr.recognize(render_band(["Чому ми тут так довго стоїмо?"]))
    assert r.text == "Чому ми тут так довго стоїмо?", r.raw


def test_empty_band(ocr):
    assert ocr.recognize(render_band([])).text == ""
