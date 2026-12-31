"""Voice PC: озвучка субтитров из окна PS Remote Play. Запуск: python -m voicepc"""
import logging
import sys

from .paths import CONFIG_DIR


def main():
    if "--download-models" in sys.argv:  # вызывает установщик
        from .ui.download_dialog import run_installer_mode  # noqa: I001
        lang = sys.argv[sys.argv.index("--lang") + 1] if "--lang" in sys.argv[:-1] else ""
        sys.exit(run_installer_mode(lang))
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        handlers=[logging.FileHandler(CONFIG_DIR / "log.txt", encoding="utf-8", mode="w"), logging.StreamHandler()],
    )
    logging.getLogger("root").setLevel(logging.WARNING)  # vosk_tts пишет RTF каждой фразы
    from PySide6.QtWidgets import QApplication

    from .ui.main_window import MainWindow

    app = QApplication(sys.argv)
    app.setApplicationName("Voice PC")
    from pathlib import Path
    from PySide6.QtGui import QIcon
    app.setWindowIcon(QIcon(str(Path(__file__).parent / "ui" / "icon.png")))
    w = MainWindow()
    w.show()
    # Для проверок: VOICEPC_SHOT=путь.png [VOICEPC_SHOT_SEC=N] — снимок своего окна и выход.
    import os
    shot = os.environ.get("VOICEPC_SHOT")
    if shot:
        from PySide6.QtCore import QTimer
        sec = float(os.environ.get("VOICEPC_SHOT_SEC", "20"))
        if os.environ.get("VOICEPC_AUTOSTART"):
            QTimer.singleShot(int(sec * 500), lambda: w.c.loading or w._toggle())
        QTimer.singleShot(int(sec * 1000), lambda: (w.grab().save(shot), app.quit()))
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
