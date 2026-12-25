"""LOTRO Voice Neural - separate test build. Start from its own folder."""
import asyncio
import os
import ctypes
# Request per-monitor DPI awareness before any popup UI is created.
try:
    ctypes.windll.user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
except (AttributeError, OSError):
    pass
from pathlib import Path
import threading
import time
import keyboard
import pystray
from PIL import Image
import globalVariables
import lookForTesseract
import OCRDetectionAndCleanup
import edgeTTSEngine as speech
import enableDisableTTS
from quest_popup import popup

def setup():
    for p in (globalVariables.config_path, globalVariables.voices_path, globalVariables.image_detection_path):
        Path(p).mkdir(parents=True, exist_ok=True)
    import pytesseract
    candidates = [Path(os.environ.get("ProgramFiles", "C:/Program Files")) / "Tesseract-OCR/tesseract.exe",
                  Path(os.environ.get("LOCALAPPDATA", ".")) / "Programs/Tesseract-OCR/tesseract.exe"]
    for p in candidates:
        if p.is_file():
            pytesseract.pytesseract.tesseract_cmd = str(p)
            break
    else:
        lookForTesseract.look_for_tesseract()
    speech.start_audio_playback_thread()
    keyboard.add_hotkey("ctrl+alt+space", speech.toggle_audio_pause)
    keyboard.add_hotkey("ctrl+tab", speech.stop_audio)

async def monitor():
    while True:
        try:
            if globalVariables.enable_disable and speech.lotro_focused():
                if OCRDetectionAndCleanup.ocr_detection_and_cleaup():
                    speech.submit_dialogue(globalVariables.text_ocr)
            else:
                globalVariables.text_ocr = ""
        except Exception as exc:
            print("Monitor error:", repr(exc))
        await asyncio.sleep(.5)

def quit_app(icon, item):
    speech.stop_audio()
    icon.stop()
    os._exit(0)

def toggle_enabled(icon, item):
    enableDisableTTS.enable_disable_tts()
    if not globalVariables.enable_disable:
        speech.stop_audio()

def toggle_book(icon, item):
    globalVariables.only_narrate_book_quests = not globalVariables.only_narrate_book_quests
    popup.save_settings()

def toggle_popup(icon, item):
    popup.popup_enabled = not popup.popup_enabled
    popup.save_settings()
    if popup.popup_enabled:
        popup.show()
    else:
        popup.hide()

if __name__ == "__main__":
    globalVariables.enable_disable = True
    setup()
    threading.Thread(target=lambda: asyncio.run(monitor()), daemon=True).start()
    image = Image.open("Resources/lotrotospeech.ico")
    pystray.Icon("LOTROVoiceNeural", image, "LOTRO Voice Neural", pystray.Menu(
        pystray.MenuItem("Narration enabled", toggle_enabled, checked=lambda item: globalVariables.enable_disable),
        pystray.MenuItem("Book quests only", toggle_book, checked=lambda item: globalVariables.only_narrate_book_quests),
        pystray.MenuItem("Quest text window", toggle_popup, checked=lambda item: popup.popup_enabled),
        pystray.MenuItem("Stop narration", lambda icon, item: speech.stop_audio()),
        pystray.MenuItem("Exit", quit_app),
    )).run()
