"""Картинка захваченного окна с жёлтой рамкой зоны субтитров: тянуть за края, внутри — двигать,
снаружи — нарисовать новую рамку."""
from typing import Optional

import numpy as np
from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QFont, QImage, QPainter, QPen
from PySide6.QtWidgets import QWidget

YELLOW = QColor("#FFEB3B")
GRAB = 10       # px: захват края мышью
MIN_ZONE = 0.02


class ZoneView(QWidget):
    zoneChanged = Signal(float, float, float, float)   # во время перетаскивания
    zoneCommitted = Signal()                            # отпустили мышь

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMouseTracking(True)
        self.setMinimumSize(320, 200)
        self._img: Optional[QImage] = None
        self._arr = None
        self.zone = (0.05, 0.72, 0.95, 0.95)
        self.hint = ""
        self.dim = True
        self.boxes: list = []          # рамки строк (координаты полосы) для отладки
        self._drag = None

    def set_frame(self, bgra: Optional[np.ndarray]):
        if bgra is None:
            self._img, self._arr = None, None
        else:
            arr = np.ascontiguousarray(bgra)
            h, w = arr.shape[:2]
            self._arr = arr  # QImage не копирует буфер
            self._img = QImage(arr.data, w, h, arr.strides[0], QImage.Format_ARGB32)
        self.update()

    # ---------- геометрия ----------

    def _image_rect(self) -> QRectF:
        if self._img is None:
            return QRectF(self.rect())
        iw, ih = self._img.width(), self._img.height()
        k = min(self.width() / iw, self.height() / ih)
        w, h = iw * k, ih * k
        return QRectF((self.width() - w) / 2, (self.height() - h) / 2, w, h)

    def _zone_rect(self) -> QRectF:
        r = self._image_rect()
        l, t, rr, b = self.zone
        return QRectF(r.left() + l * r.width(), r.top() + t * r.height(), (rr - l) * r.width(), (b - t) * r.height())

    def _hit(self, p: QPointF):
        z = self._zone_rect()
        near = lambda a, b: abs(a - b) <= GRAB
        inside_y = z.top() - GRAB <= p.y() <= z.bottom() + GRAB
        inside_x = z.left() - GRAB <= p.x() <= z.right() + GRAB
        edges = ""
        if inside_x and near(p.y(), z.top()):
            edges += "t"
        elif inside_x and near(p.y(), z.bottom()):
            edges += "b"
        if inside_y and near(p.x(), z.left()):
            edges += "l"
        elif inside_y and near(p.x(), z.right()):
            edges += "r"
        if edges:
            return edges
        return "move" if z.contains(p) else "new"

    def _cursor_for(self, hit):
        return {"t": Qt.SizeVerCursor, "b": Qt.SizeVerCursor, "l": Qt.SizeHorCursor, "r": Qt.SizeHorCursor,
                "tl": Qt.SizeFDiagCursor, "br": Qt.SizeFDiagCursor, "tr": Qt.SizeBDiagCursor, "bl": Qt.SizeBDiagCursor,
                "move": Qt.SizeAllCursor}.get(hit, Qt.CrossCursor)

    def _frac(self, p: QPointF):
        r = self._image_rect()
        return (min(1.0, max(0.0, (p.x() - r.left()) / r.width())), min(1.0, max(0.0, (p.y() - r.top()) / r.height())))

    # ---------- мышь ----------

    def mousePressEvent(self, e):
        if e.button() != Qt.LeftButton or self._img is None:
            return
        hit = self._hit(e.position())
        x, y = self._frac(e.position())
        self._drag = (hit, x, y, self.zone)
        if hit == "new":
            self.zone = (x, y, min(1.0, x + MIN_ZONE), min(1.0, y + MIN_ZONE))
            self._drag = ("br", x, y, self.zone)

    def mouseMoveEvent(self, e):
        if self._drag is None:
            self.setCursor(self._cursor_for(self._hit(e.position())) if self._img is not None else Qt.ArrowCursor)
            return
        hit, x0, y0, (l, t, r, b) = self._drag
        x, y = self._frac(e.position())
        if hit == "move":
            dx = min(max(x - x0, -l), 1 - r)
            dy = min(max(y - y0, -t), 1 - b)
            l, r, t, b = l + dx, r + dx, t + dy, b + dy
        else:
            if "l" in hit:
                l = min(x, r - MIN_ZONE)
            if "r" in hit:
                r = max(x, l + MIN_ZONE)
            if "t" in hit:
                t = min(y, b - MIN_ZONE)
            if "b" in hit:
                b = max(y, t + MIN_ZONE)
        self.zone = (round(l, 4), round(t, 4), round(r, 4), round(b, 4))
        self.zoneChanged.emit(*self.zone)
        self.update()

    def mouseReleaseEvent(self, e):
        if self._drag is not None:
            self._drag = None
            self.zoneChanged.emit(*self.zone)
            self.zoneCommitted.emit()

    # ---------- отрисовка ----------

    def paintEvent(self, _):
        p = QPainter(self)
        p.fillRect(self.rect(), QColor("#000"))
        if self._img is None:
            p.setPen(QColor("#BDBDBD"))
            p.setFont(QFont(self.font().family(), 13))
            p.drawText(self.rect(), Qt.AlignCenter | Qt.TextWordWrap, self.hint)
            return
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        ir = self._image_rect()
        p.drawImage(ir, self._img)
        z = self._zone_rect()
        shade = QColor(0, 0, 0, 170)
        p.fillRect(QRectF(ir.left(), ir.top(), ir.width(), z.top() - ir.top()), shade)
        p.fillRect(QRectF(ir.left(), z.bottom(), ir.width(), ir.bottom() - z.bottom()), shade)
        p.fillRect(QRectF(ir.left(), z.top(), z.left() - ir.left(), z.height()), shade)
        p.fillRect(QRectF(z.right(), z.top(), ir.right() - z.right(), z.height()), shade)
        if self.boxes and self._arr is not None:
            p.setPen(QPen(QColor("#00E676"), 2))
            bw, bh = self._band_px
            for bx in self.boxes:
                p.drawRect(QRectF(z.left() + bx.left / bw * z.width(), z.top() + bx.top / bh * z.height(),
                                  bx.width / bw * z.width(), bx.height / bh * z.height()))
        c = QColor(YELLOW)
        if self.dim:
            c.setAlpha(140)
        p.setPen(QPen(c, 3))
        p.setBrush(Qt.NoBrush)
        p.drawRect(z)
        p.setPen(Qt.NoPen)
        p.setBrush(c)
        for cx, cy, w, h in ((z.center().x(), z.top(), 56, 8), (z.center().x(), z.bottom(), 56, 8),
                             (z.left(), z.center().y(), 8, 40), (z.right(), z.center().y(), 8, 40)):
            p.drawRoundedRect(QRectF(cx - w / 2, cy - h / 2, w, h), 3, 3)

    _band_px = (1, 1)

    def set_boxes(self, boxes, band_w: int, band_h: int):
        self.boxes = boxes
        self._band_px = (max(1, band_w), max(1, band_h))
        self.update()
