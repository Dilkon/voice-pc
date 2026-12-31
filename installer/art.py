"""Рисует значок программы и картинки установщика (Qt + Pillow): python installer/art.py <папка>"""
import io
import sys
from pathlib import Path

from PIL import Image
from PySide6.QtCore import QBuffer, QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QGuiApplication, QImage, QPainter, QPainterPath, QPen

YELLOW = QColor("#FFEB3B")
DARK = QColor("#141414")


def icon_image(size: int) -> QImage:
    """Тёмный квадрат, жёлтая рамка-«субтитр» и звуковые волны."""
    img = QImage(size, size, QImage.Format_ARGB32)
    img.fill(Qt.transparent)
    p = QPainter(img)
    p.setRenderHint(QPainter.Antialiasing)
    s = size / 256
    p.setBrush(DARK)
    p.setPen(Qt.NoPen)
    p.drawRoundedRect(QRectF(8 * s, 8 * s, 240 * s, 240 * s), 48 * s, 48 * s)
    # динамик
    path = QPainterPath()
    path.moveTo(52 * s, 100 * s)
    path.lineTo(84 * s, 100 * s)
    path.lineTo(124 * s, 64 * s)
    path.lineTo(124 * s, 192 * s)
    path.lineTo(84 * s, 156 * s)
    path.lineTo(52 * s, 156 * s)
    path.closeSubpath()
    p.setBrush(YELLOW)
    p.drawPath(path)
    # волны
    pen = QPen(YELLOW, 16 * s, Qt.SolidLine, Qt.RoundCap)
    p.setPen(pen)
    p.setBrush(Qt.NoBrush)
    for r in (36, 72):
        p.drawArc(QRectF((128 - r) * s, (128 - r) * s, 2 * r * s, 2 * r * s), -50 * 16, 100 * 16)
    p.end()
    return img


def to_pil(img: QImage) -> Image.Image:
    buf = QBuffer()
    buf.open(QBuffer.ReadWrite)
    img.save(buf, "PNG")
    return Image.open(io.BytesIO(bytes(buf.data()))).convert("RGBA")


def banner(w=493, h=58) -> Image.Image:
    """Верхняя полоса диалогов установщика: светлая (на ней чёрный текст), значок справа."""
    im = Image.new("RGB", (w, h), "white")
    ic = to_pil(icon_image(256)).resize((46, 46), Image.LANCZOS)
    im.paste(ic, (w - 56, 6), ic)
    return im


def dialog(w=493, h=312) -> Image.Image:
    """Фон приветствия и последнего шага: тёмная полоса слева со значком, справа белое поле для текста."""
    im = Image.new("RGB", (w, h), "white")
    left = Image.new("RGB", (164, h), (20, 20, 20))
    im.paste(left, (0, 0))
    ic = to_pil(icon_image(256)).resize((112, 112), Image.LANCZOS)
    im.paste(ic, (26, 60), ic)
    return im


if __name__ == "__main__":
    out = Path(sys.argv[1])
    out.mkdir(parents=True, exist_ok=True)
    app = QGuiApplication.instance() or QGuiApplication(["art", "-platform", "offscreen"])
    big = to_pil(icon_image(256))
    big.save(out / "voicepc.ico", sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
    big.save(out / "voicepc.png")
    banner().save(out / "banner.bmp")
    dialog().save(out / "dialog.bmp")
    print("art ->", out)
