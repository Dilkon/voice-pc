"""Скриншоты для инструкции: python docs/shots.py  →  docs/img/*.png

Игру заменяет нарисованное окно-пример (docs/shots.py --game), голос отключён,
настройки берутся из временной папки. Нужны голоса в models/tts.
Мастер установки снимается из dist/VoicePC-<версия>.msi: шаги листаются до «Установить» и отменяются."""
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
IMG = ROOT / "docs" / "img"
DIRS = {"ru": IMG, "uk": IMG / "uk"}
TITLES = {"ru": "PS Remote Play (пример)", "uk": "PS Remote Play (приклад)"}
SUBTITLES = {"ru": [["Кратос: Останови этот вагон.", "Дальше пойдём пешком."],
                    ["Фрейя: Почему мы стоим здесь так долго?"]],
             "uk": [["Кратос: Зупини цей вагон.", "Далі підемо пішки."],
                    ["Фрейя: Чому ми стоїмо тут так довго?"]]}


def game(lang):
    from PySide6.QtCore import QPointF, Qt, QTimer
    from PySide6.QtGui import QColor, QFont, QLinearGradient, QPainter, QPainterPath, QPen, QPolygonF
    from PySide6.QtWidgets import QApplication, QWidget

    class Game(QWidget):
        def paintEvent(self, _):
            t = time.time() - t0
            w, h = self.width(), self.height()
            p = QPainter(self)
            p.setRenderHint(QPainter.Antialiasing)
            g = QLinearGradient(0, 0, 0, h)
            for at, c in ((0, "#1b2a49"), (0.45, "#b5654a"), (0.6, "#f0b56a"), (1, "#3a2a2a")):
                g.setColorAt(at, QColor(c))
            p.fillRect(self.rect(), g)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor("#ffe3a3"))
            p.drawEllipse(QPointF(w * 0.68, h * 0.44), 46, 46)
            for color, base, hs in (("#5a4358", 0.62, (.30, .42, .26, .40, .33, .45, .36)),
                                    ("#33283c", 0.76, (.60, .50, .62, .48, .58, .52, .60))):
                pts = [QPointF(0, h)] + [QPointF(w * i / 6, h * y) for i, y in enumerate(hs)] + [QPointF(w, h)]
                p.setBrush(QColor(color))
                p.drawPolygon(QPolygonF(pts))
            p.setBrush(QColor("#15111a"))
            p.drawRect(0, int(h * 0.74), w, h)
            font = QFont("Arial", 28, QFont.Bold)
            for i, line in enumerate(SUBTITLES[lang][int(t / 5) % 2]):
                path = QPainterPath()
                path.addText(QPointF(0, 0), font, line)
                r = path.boundingRect()
                path.translate((w - r.width()) / 2 - r.left(), h * 0.85 + i * 50)
                p.strokePath(path, QPen(Qt.black, 6))
                p.fillPath(path, Qt.white)

    t0 = time.time()
    app = QApplication([])
    w = Game()
    w.setAttribute(Qt.WA_ShowWithoutActivating)
    w.setWindowTitle(TITLES[lang])
    w.resize(1280, 720)
    timer = QTimer(w, interval=50, timeout=w.update)
    timer.start()
    w.show()
    app.exec()


def app_shots(img=IMG, lang="ru"):
    title = TITLES[lang]
    os.environ["APPDATA"] = tempfile.mkdtemp()  # до импорта voicepc: свои настройки не трогаем
    sys.path.insert(0, str(ROOT))
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QApplication

    from voicepc import i18n
    from voicepc.capture import list_windows
    from voicepc.settings import Settings
    from voicepc.tts.player import Player
    from voicepc.ui import download_dialog
    from voicepc.ui.main_window import MainWindow

    Player.speak = lambda *a: None  # снимаем без звука
    proc = subprocess.Popen([sys.executable, __file__, "--game", lang])
    app = QApplication([])

    def wait(cond, sec=60.0):
        end = time.time() + sec
        while not cond():
            assert time.time() < end, "не дождались"
            app.processEvents()
            time.sleep(0.02)

    def pause(sec):
        end = time.time() + sec
        wait(lambda: time.time() >= end, sec + 5)

    try:
        wait(lambda: any(x.title == title for x in list_windows()))
        s = Settings(ui_lang=lang, window_title=title, ocr_lang={"ru": "rus", "uk": "ukr"}[lang], voice_lang=lang,
                     zone_left=0.08, zone_top=0.77, zone_right=0.92, zone_bottom=0.96)
        s.save()
        i18n.set_lang(lang)
        w = MainWindow()
        w.setAttribute(Qt.WA_ShowWithoutActivating)
        w.show()
        wait(lambda: not w.c.loading and w.c.preview is not None)
        assert w.c.window_title == title  # чужое окно в инструкцию попасть не должно
        pause(1)
        w.refresh()
        w.grab().save(str(img / "main.png"))
        w._toggle()
        wait(lambda: "Кратос" in w.c.transcript and "Фрейя" in w.c.transcript)
        pause(0.5)
        w.grab().save(str(img / "running.png"))
        w.c.toggle_running()
        w.close()

        # Окно загрузки голосов: настоящее окно, но без скачивания — цифры для примера.
        def fake(progress, cancel):
            progress(i18n.tr("Русские голоса (Vosk)"), 0, 783_000_000, 0, 7)
            time.sleep(1)
            progress(i18n.tr("Русские голоса (Vosk)"), 312_000_000, 783_000_000, 0, 7)
            cancel.wait()
            raise download_dialog.Cancelled()

        download_dialog.download_all = fake
        d = download_dialog.DownloadDialog(installer=True)
        d.setAttribute(Qt.WA_ShowWithoutActivating)
        d.show()
        wait(lambda: "312" in d.info.text())
        d.info.setText("  ·  ".join((i18n.tr("{done} из {total} МБ", done=312, total=783),
                                      i18n.tr("{speed} МБ/с", speed=12.4), i18n.tr("осталось ~{t} с", t=37))))
        d.grab().save(str(img / "voices.png"))
        d._cancel.set()
        pause(0.3)
    finally:
        proc.kill()


def installer_shots(img=IMG, lang="ru", msi=None, check=False):
    """check — снять и шаги, которых нет в инструкции: на одном из них видны диски этого компьютера."""
    import ctypes

    import win32con
    import win32gui
    import win32ui
    from PIL import Image
    sys.path.insert(0, str(ROOT))
    from voicepc import __version__

    ctypes.windll.user32.SetProcessDPIAware()
    msi = msi or ROOT / "dist" / f"VoicePC-{__version__}.msi"
    proc = subprocess.Popen(["msiexec", "/i", str(msi)])

    def dialog(text=None, sec=60):
        """Окно мастера, на котором есть надпись text."""
        end = time.time() + sec
        while time.time() < end:
            found = []
            win32gui.EnumWindows(lambda h, _: found.append(h) or True, None)
            for h in found:
                if win32gui.GetClassName(h).startswith("MsiDialog") and "Voice PC" in win32gui.GetWindowText(h) \
                        and win32gui.IsWindowVisible(h):
                    if text is None or any(text in t for t, _ in children(h)):
                        return h
            time.sleep(0.2)
        raise RuntimeError(f"нет окна установщика: {text}")

    def children(h):
        out = []
        try:
            win32gui.EnumChildWindows(h, lambda c, _: out.append((win32gui.GetWindowText(c).replace("&", ""), c)) or True, None)
        except win32gui.error:
            pass
        return out

    def click(h, name):
        c = next(c for t, c in children(h) if t.startswith(name) and win32gui.IsWindowVisible(c))
        win32gui.PostMessage(c, win32con.BM_CLICK, 0, 0)

    def shot(h, name):
        time.sleep(0.8)
        l, t, r, b = win32gui.GetWindowRect(h)
        dc = win32gui.GetWindowDC(h)
        src = win32ui.CreateDCFromHandle(dc)
        mem = src.CreateCompatibleDC()
        bmp = win32ui.CreateBitmap()
        bmp.CreateCompatibleBitmap(src, r - l, b - t)
        mem.SelectObject(bmp)
        ctypes.windll.user32.PrintWindow(h, mem.GetSafeHdc(), 2)
        im = Image.frombuffer("RGB", (r - l, b - t), bmp.GetBitmapBits(True), "raw", "BGRX", 0, 1)
        # Чёрные края — невидимая рамка окна Windows 11.
        x0, x1, y1 = 0, im.width, im.height
        mid = im.height // 2
        while x0 < 12 and max(im.getpixel((x0, mid))) < 40:
            x0 += 1
        while max(im.getpixel((x1 - 1, mid))) < 40:
            x1 -= 1
        while max(im.getpixel((im.width // 2, y1 - 1))) < 40:
            y1 -= 1
        im.crop((x0, 0, x1, y1)).save(img / name)

    def step(button, then):
        """Нажимать button, пока не откроется шаг с надписью then (сразу после запуска мастер не отвечает)."""
        for _ in range(20):
            click(dialog(button), button)
            try:
                return dialog(then, sec=2)
            except RuntimeError:
                pass
        raise RuntimeError(f"не открылся шаг: {then}")

    nxt, change, space, install, cancel, yes, finish = {
        "ru": ("Далее", "Изменить", "Проверка свободного места", "Установить", "Отмена", "Да", "Готово"),
        "uk": ("Далі", "Змінити", "Перевірка вільного місця", "Інсталювати", "Скасувати", "Так", "Готово"),
    }[lang]
    try:
        h = dialog("Українська")
        time.sleep(2)
        click(h, {"ru": "Русский", "uk": "Українська"}[lang])
        shot(h, "setup-language.png")
        h = step("Далее / Далі", {"ru": "Вас приветствует", "uk": "Вас вітає"}[lang])
        if check:
            shot(h, "setup-welcome.png")
        shot(step(nxt, change), "setup-folder.png")
        h = step(nxt, space)
        if check:
            shot(h, "setup-space.png")
        shot(step(nxt, install), "setup-ready.png")
        click(dialog(install), cancel)  # до установки не доходим
        h = dialog(yes)
        if check:
            shot(h, "setup-cancel.png")
        click(h, yes)
        h = dialog(finish)
        if check:
            shot(h, "setup-exit.png")
        click(h, finish)
        proc.wait(20)
    finally:
        if proc.poll() is None:
            proc.kill()


if __name__ == "__main__":
    if "--game" in sys.argv:
        game(sys.argv[-1])
    elif "--one" in sys.argv:  # программа и мастер снимаются в разных процессах
        what, code = sys.argv[-2:]
        DIRS[code].mkdir(parents=True, exist_ok=True)
        {"app": app_shots, "installer": installer_shots}[what](DIRS[code], code)
    else:
        for code in DIRS:
            for what in ("installer",) if "--installer" in sys.argv else ("app", "installer"):
                subprocess.run([sys.executable, __file__, "--one", what, code], check=True)
        print("Скриншоты:", IMG)
