import asyncio
import threading
import globalVariables
import createAllFilesAndDirectories
import lookForTesseract
import OCRDetectionAndCleanup
import edgeTTSEngine
import keyboard
import enableDisableTTS
import pystray
from PIL import Image
import os
import time
import sys
from quest_popup import QuestPopup

from quest_popup import popup

# --------- Resource path helper ---------
def resource_path(relative_path):
    try:
        base_path = sys._MEIPASS  # When bundled by PyInstaller
    except AttributeError:
        base_path = os.path.abspath(".")
    return os.path.join(base_path, relative_path)

# --------- Global Paths ---------
globalVariables.audio_path_string = resource_path("LOTROToSpeech/Audios")
globalVariables.config_path = resource_path("LOTROToSpeech/Configs")
globalVariables.image_detection_path = resource_path("LOTROToSpeech/Detection")
globalVariables.voices_path = resource_path("LOTROToSpeech/Voices")

# --------- Hotkeys ---------
keyboard.add_hotkey("ctrl+alt", enableDisableTTS.enable_disable_tts)
keyboard.add_hotkey("ctrl+tab", edgeTTSEngine.stop_audio)
globalVariables.enable_disable = True

# --------- Setup ---------
def setup():
    createAllFilesAndDirectories.create()
    lookForTesseract.look_for_tesseract()

# --------- OCR Monitor Loop ---------
async def monitor_loop_async():
    while True:
        try:
            if OCRDetectionAndCleanup.ocr_detection_and_cleaup():
                print(f"[DEBUG] Got text: {globalVariables.text_ocr}")
                print(f"[DEBUG] Got title text: {globalVariables.title_ocr}")
                if globalVariables.enable_disable:
                    await edgeTTSEngine.tts_engine(globalVariables.text_ocr)
            if globalVariables.only_narrate_book_quests:
                print("[Narration] Only narrate book quests is on.")
            if not globalVariables.is_book_quest:
                print("[Narration] This is not a book quest.")
            await asyncio.sleep(0.5)

        except Exception as e:
            print(f"[MONITOR ERROR] {e}")
            await asyncio.sleep(1)

# --------- Tray Callbacks ---------
def tray_quit(icon, item):
    print("[Tray] Exit clicked. Shutting down...")
    icon.stop()
    os._exit(0)

def toggle_popup(icon, item):
    try:
        popup.toggle_popup()
    except AttributeError:
        print("[Tray] QuestPopup is missing toggle_popup() method!")

def toggle_book_quest_only(icon, item):
    globalVariables.only_narrate_book_quests = not globalVariables.only_narrate_book_quests
    status = "ON" if globalVariables.only_narrate_book_quests else "OFF"
    print(f"[Tray] Book Quest Only toggled {status}")
    popup.save_settings()


def toggle_tts_engine(icon, item):
    globalVariables.use_edge_tts = not globalVariables.use_edge_tts
    print(f"[Tray] TTS engine toggled. Now using {'Edge TTS' if globalVariables.use_edge_tts else 'Google TTS'}")
    popup.save_settings()
    
def has_google_credentials():
    if getattr(sys, 'frozen', False):
        base_path = os.path.dirname(sys.executable)
    else:
        base_path = os.path.dirname(os.path.abspath(__file__))
    credentials_path = os.path.join(base_path, "lotro_credentials.json")
    return os.path.exists(credentials_path)



# Update menu creation to add this toggle:
def setup_tray():
    icon_path = resource_path("Resources/lotrotospeech.ico")
    image = Image.open(icon_path)

    menu = pystray.Menu(
        pystray.MenuItem(
            "Quest Text Window",
            toggle_popup,
            checked=lambda item: popup.popup_enabled
        ),
        pystray.MenuItem(
            "Book Quests Only",
            toggle_book_quest_only,  # <-- FIXED: now calls the real function
            checked=lambda item: globalVariables.only_narrate_book_quests
        ),
        pystray.MenuItem(
            "Use Edge TTS",
            toggle_tts_engine if has_google_credentials() else None,
            enabled=has_google_credentials(),
            checked=lambda item: globalVariables.use_edge_tts
        ),
        pystray.MenuItem("Exit", tray_quit)
    )


    icon = pystray.Icon("LOTROToSpeech", image, "LOTRO To Speech", menu)
    icon.run()


# --------- Main ---------
if __name__ == "__main__":
    setup()

    # Start tray icon in its own thread
    tray_thread = threading.Thread(target=setup_tray, daemon=True)
    tray_thread.start()

    # Start OCR monitor loop in its own thread
    monitor_thread = threading.Thread(target=lambda: asyncio.run(monitor_loop_async()), daemon=True)
    monitor_thread.start()

    # Keep main thread alive
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        print("Exiting...")
        os._exit(0)
