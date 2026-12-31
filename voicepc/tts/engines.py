"""Локальные голоса: Vosk TTS (русский) и Piper (украинский). Бесплатно и без интернета."""
import json
import logging
import threading
import warnings
from dataclasses import dataclass

import numpy as np

from ..paths import TTS
from ..pipeline.characters import Voice

log = logging.getLogger(__name__)

VOSK_RU = "vosk-model-tts-ru-0.9-multi"


@dataclass(frozen=True)
class VoiceInfo:
    id: str        # «vosk:male_0», «piper:uk_UA-mykyta-high»
    label: str
    lang: str      # ru / uk
    female: bool


VOICES = [
    VoiceInfo("vosk:male_0", "Мужской 1", "ru", False),
    VoiceInfo("vosk:male_1", "Мужской 2", "ru", False),
    VoiceInfo("vosk:female_0", "Женский 1", "ru", True),
    VoiceInfo("vosk:female_1", "Женский 2", "ru", True),
    VoiceInfo("vosk:female_2", "Женский 3", "ru", True),
    VoiceInfo("piper:uk_UA-mykyta-high", "Микита", "uk", False),
    VoiceInfo("piper:uk_UA-oleksa-high", "Олекса", "uk", False),
    VoiceInfo("piper:uk_UA-tetiana-high", "Тетяна", "uk", True),
]


def voices_for(lang: str) -> list[VoiceInfo]:
    return [v for v in VOICES if v.lang == lang]


def default_voice(lang: str) -> str:
    return voices_for(lang)[0].id


def character_pools(lang: str) -> tuple[list[Voice], list[Voice]]:
    vs = voices_for(lang)
    return [Voice(v.id) for v in vs if not v.female], [Voice(v.id) for v in vs if v.female]


def available(voice_id: str) -> bool:
    kind, name = voice_id.split(":", 1)
    if kind == "vosk":
        return (TTS / VOSK_RU / "model.onnx").exists()
    return (TTS / f"{name}.onnx").exists()


class Engines:
    """Ленивая загрузка моделей; синтез потокобезопасен (один поток синтеза)."""

    def __init__(self):
        self._lock = threading.Lock()
        self._vosk = None
        self._vosk_speakers = {}
        self._piper = {}

    def _get_vosk(self):
        if self._vosk is None:
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                from vosk_tts import Model, Synth
            path = TTS / VOSK_RU
            self._vosk = Synth(Model(model_path=str(path)))
            cfg = json.loads((path / "config.json").read_text(encoding="utf-8"))
            self._vosk_speakers = cfg.get("speaker_id_map", {})
            self._vosk_rate = cfg["audio"]["sample_rate"]
        return self._vosk

    def _get_piper(self, name):
        if name not in self._piper:
            from piper_tts import PiperVoice
            self._piper[name] = PiperVoice.load(str(TTS / f"{name}.onnx"))
        return self._piper[name]

    def preload(self, voice_ids):
        for v in voice_ids:
            if available(v):
                self.synth("Прогрев.", v, 1.0)

    def synth(self, text: str, voice_id: str, rate: float) -> tuple[np.ndarray, int]:
        """→ (int16 моно, частота). rate: 1.0 — обычная скорость."""
        kind, name = voice_id.split(":", 1)
        with self._lock:
            if kind == "vosk":
                s = self._get_vosk()
                audio = s.synth_audio(text, speaker_id=self._vosk_speakers.get(name, 0), speech_rate=rate)
                return np.asarray(audio, np.int16), self._vosk_rate
            from piper_tts.config import SynthesisConfig
            v = self._get_piper(name)
            parts = [c.audio_int16_array for c in v.synthesize(text, syn_config=SynthesisConfig(length_scale=1.0 / rate))]
            audio = np.concatenate(parts) if parts else np.zeros(0, np.int16)
            return audio.astype(np.int16), v.config.sample_rate
