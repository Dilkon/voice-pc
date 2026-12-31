"""Настройки в %APPDATA%\\VoicePC\\settings.json."""
import json
import logging
from dataclasses import asdict, dataclass, fields

from . import i18n
from .paths import CONFIG_DIR

log = logging.getLogger(__name__)
FILE = CONFIG_DIR / "settings.json"


@dataclass
class Settings:
    zone_left: float = 0.05
    zone_top: float = 0.72
    zone_right: float = 0.95
    zone_bottom: float = 0.95
    speech_rate: float = 1.15
    ocr_lang: str = "rus"      # rus / ukr / eng
    voice_lang: str = "ru"     # ru / uk
    voice_ru: str = "vosk:male_0"
    voice_uk: str = "piper:uk_UA-mykyta-high"
    character_voices: bool = True
    window_title: str = ""     # последнее выбранное окно
    debug: bool = False
    ui_lang: str = ""          # ru / uk; пусто — как выбрано в установщике

    @property
    def voice(self) -> str:
        return self.voice_uk if self.voice_lang == "uk" else self.voice_ru

    @staticmethod
    def load() -> "Settings":
        s = Settings()
        try:
            data = json.loads(FILE.read_text(encoding="utf-8"))
            names = {f.name for f in fields(Settings)}
            for k, v in data.items():
                if k in names:
                    setattr(s, k, v)
        except FileNotFoundError:
            if i18n.default_lang() == "uk":  # первый запуск: субтитры и голос на языке программы
                s.ocr_lang, s.voice_lang = "ukr", "uk"
        except Exception as e:  # noqa: BLE001
            log.warning("settings: %s", e)
        i18n.set_lang(s.ui_lang or i18n.default_lang())
        return s

    def save(self):
        try:
            CONFIG_DIR.mkdir(parents=True, exist_ok=True)
            FILE.write_text(json.dumps(asdict(self), ensure_ascii=False, indent=2), encoding="utf-8")
        except Exception as e:  # noqa: BLE001
            log.warning("settings save: %s", e)
