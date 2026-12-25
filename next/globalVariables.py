from pathlib import Path

already_talked = False
enable_disable = False
last_spoken = {}
tts_queue = []
tts_playing = False
recent_lines = []  # Holds dicts like {"text": ..., "time": ...}
paused = False

only_narrate_book_quests = True  # <-- this must be True
is_book_quest = True

use_edge_tts  = True  # Default to Google TTS, change to False for EdgeTTS

start_x = None
start_y = None
end_x = None
end_y = None

text_ocr = ""
title_ocr = ""

tesseract_language = ""

elevenlabs_default_voice = None

from pathlib import Path

BASE_DIR = Path(__file__).parent.resolve()

audio_path_string     = str(BASE_DIR / "LOTROToSpeech" / "Audios")
config_path           = str(BASE_DIR / "LOTROToSpeech" / "Configs")
image_detection_path  = str(BASE_DIR / "LOTROToSpeech" / "Detection")
voices_path           = str(BASE_DIR / "LOTROToSpeech" / "Voices")

character_pitch = {
    "default": "0st",
    "narrator": "-2st",
    "hero": "+2st",
    "villain": "-4st"
}

character_rate = {
    "default": "1.0",
    "narrator": "0.9",
    "hero": "1.2",
    "villain": "0.8"
}

character_emphasis = {
    "default": False,
    "narrator": False,
    "hero": True,
    "villain": True
}

character_breaks = {
    "default": "300ms",
    "narrator": "500ms",
    "hero": "200ms",
    "villain": "600ms"
}

character_volume = {
    "default": "default",
    "whisper": "x-soft",
    "yell": "x-loud"
}


