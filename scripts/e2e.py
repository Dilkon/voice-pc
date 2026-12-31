"""Сквозная проверка без интерфейса: окно-имитация → захват → OCR → фразы → (перехваченный) голос."""
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from voicepc.capture import list_windows  # noqa: E402
from voicepc.controller import Controller  # noqa: E402
from voicepc.settings import Settings  # noqa: E402

args = sys.argv[1:]
game = subprocess.Popen([sys.executable, str(Path(__file__).parent / "fake_game.py"), *args])
try:
    hwnd = 0
    for _ in range(50):
        time.sleep(0.2)
        hwnd = next((w.hwnd for w in list_windows() if w.title == "Fake PS Remote Play"), 0)
        if hwnd:
            break
    assert hwnd, "окно-имитация не найдено"
    s = Settings(zone_left=0.05, zone_top=0.70, zone_right=0.95, zone_bottom=0.97, debug=True)
    s.save = lambda: None
    c = Controller(s, lambda: None)
    while c.loading:
        time.sleep(0.2)
    spoken = []
    t0 = time.time()
    real_speak = c._player.speak
    c._player.speak = lambda text, voice, first: (spoken.append(f"{(time.time() - t0) * 1000:5.0f} мс [{voice}] {text}"), real_speak(text, voice, first))
    c.select_window(hwnd, "Fake PS Remote Play")
    c.running = True
    c.reset()
    time.sleep(18)
    print("Озвучено:\n  " + "\n  ".join(spoken))
    print("Статус:", c.status()[0])
    print("Стенограмма:", c.transcript)
    c.capture.stop()
finally:
    game.kill()
