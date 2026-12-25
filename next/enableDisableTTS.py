import os
import sys
from plyer import notification
import globalVariables

def resource_path(relative_path):
    try:
        base_path = sys._MEIPASS  # PyInstaller temp folder
    except AttributeError:
        base_path = os.path.abspath(".")
    return os.path.join(base_path, relative_path)

def enable_disable_tts():
    globalVariables.enable_disable = not globalVariables.enable_disable
    status = "Enabled" if globalVariables.enable_disable else "Disabled"

    icon_path = resource_path("Resources/lotrotospeech.ico")
    if not os.path.exists(icon_path):
        icon_path = None  # Fallback if icon missing

    try:
        notification.notify(
            title="LOTRO To Speech",
            message=f"TTS is now {status}",
            app_icon=icon_path,
            app_name="LOTRO To Speech",
            timeout=3
        )
    except Exception as e:
        print(f"[Notification Error] {e}")

