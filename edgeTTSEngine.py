import os
import re
import sys
import pygame
import hashlib
import random
from tkinter import messagebox
from google.cloud import texttospeech

import globalVariables
import setVoiceByGender
import time
import threading
import queue
from difflib import SequenceMatcher

import cv2
import unicodedata
import numpy as np
import pyautogui
import pytesseract
import keyboard
from quest_popup import popup

paused = False
audio_queue = queue.Queue()
playback_thread_started = False
COOLDOWN_SECONDS = 60  # change this if you want a different delay



def is_book_quest_title(img) -> bool:
    try:
        title_text = pytesseract.image_to_string(img).strip()
        print(f"[Title OCR] {title_text}")
        return "book" in title_text.lower() or "chapter" in title_text.lower()
    except Exception as e:
        print(f"[Title OCR] Failed: {e}")
        return False

def play_ping():
    try:
        pygame.mixer.init()
        sound = pygame.mixer.Sound("assets/queue_ping.wav")
        sound.set_volume(0.2)
        sound.play()
    except Exception as e:
        print(f"[Ping Sound] Failed: {e}")

def is_similar(a: str, b: str, threshold: float = 0.5) -> bool:
    return SequenceMatcher(None, a.strip().lower(), b.strip().lower()).ratio() >= threshold

def generate_voice_traits(name: str, gender: str, race: str):
    seed = f"{name.lower()}_{gender.lower()}_{race.lower()}"
    hash_seed = int(hashlib.md5(seed.encode()).hexdigest(), 16)
    rng = random.Random(hash_seed)
    pitch = f"{rng.randint(-6, 6)}st"
    rate = f"{rng.uniform(0.85, 1.15):.2f}"
    emphasis = rng.choice([True, False])
    volume = rng.choice(["default", "loud", "soft", "x-soft", "x-loud"])
    return {
        "pitch": pitch,
        "rate": rate,
        "emphasis": emphasis,
        "volume": volume,
    }

def play_audio(audio_file: str):
    try:
        # If nothing is loaded or finished, load and start it
        if not pygame.mixer.get_init():
            pygame.mixer.init()

        if not pygame.mixer.music.get_busy():
            pygame.mixer.music.load(audio_file)
            pygame.mixer.music.play()
        else:
            # Already playing something; don't reset
            print("[Audio Playback] Already playing or paused — skipping reload.")
    except Exception as e:
        messagebox.showerror("Audio Playback Error", str(e))
        print(f"[Audio Playback] Exception: {e}")


def stop_audio():
    try:
        pygame.mixer.init()
        pygame.mixer.music.stop()
    except Exception as e:
        messagebox.showerror("Audio Stop Error", str(e))
        print(f"[Stop Audio] Exception: {e}")

def escape_ssml(text):
    return (
        text.replace("&", "&amp;")
            .replace("<", "&lt;")
            .replace(">", "&gt;")
            .replace('"', "&quot;")
            .replace("'", "&apos;")
    )

def audio_playback_worker():
    pygame.mixer.init()
    while True:
        try:
            text, audio_file = audio_queue.get()
            print(f"[Audio Playback] Now playing: {audio_file}")

            # Try popup, but don't let it stop audio if broken
            try:
                popup.update_text(text)
                popup.show()
            except Exception as e:
                print(f"[Popup Error] Failed to update/show popup: {e}")

            pygame.mixer.music.load(audio_file)
            pygame.mixer.music.play()

            while pygame.mixer.music.get_busy() or paused:
                if paused:
                    pygame.time.wait(100)
                else:
                    pygame.time.Clock().tick(10)

            if audio_queue.empty():
                try:
                    popup.hide()
                except Exception as e:
                    print(f"[Popup Error] Failed to hide popup: {e}")

        except Exception as e:
            print(f"[Audio Playback] Exception: {e}")
        finally:
            audio_queue.task_done()

def start_audio_playback_thread():
    global playback_thread_started
    if not playback_thread_started:
        threading.Thread(target=audio_playback_worker, daemon=True).start()
        playback_thread_started = True
		

def pause_audio():
    try:
        pygame.mixer.init()
        pygame.mixer.music.pause()
        print("[Audio] Paused")
    except Exception as e:
        print(f"[Pause Audio] Exception: {e}")

def resume_audio():
    try:
        pygame.mixer.init()
        pygame.mixer.music.unpause()
        print("[Audio] Resumed")
    except Exception as e:
        print(f"[Resume Audio] Exception: {e}")

def toggle_audio_pause():
    global paused
    paused = not paused
    if paused:
        pygame.mixer.music.pause()
        print("[Audio] Paused")
    else:
        pygame.mixer.music.unpause()
        print("[Audio] Resumed")

keyboard.add_hotkey('ctrl+alt+space', toggle_audio_pause)
start_audio_playback_thread()

import mss
import numpy as np
import cv2

def get_quest_box_region():
    with mss.mss() as sct:
        monitor = sct.monitors[1]
        sct_img = sct.grab(monitor)
        screen_np = np.array(sct_img)[:, :, :3]

    # Load required templates
    top_template = cv2.imread('quest_topcorner_template.png')
    bottom_template = cv2.imread('quest_bottomcorner_template.png')
    title_left_template = cv2.imread('quest_title_leftcorner.png')
    title_right_template = cv2.imread('quest_title_rightcorner.png')
    tooltip_template = cv2.imread("tooltip_blocker_marker.png")

    if any(t is None for t in [top_template, bottom_template, title_left_template, title_right_template]):
        raise RuntimeError("One or more required template images not found.")

    # Tooltip check
    if tooltip_template is not None:
        res_tooltip = cv2.matchTemplate(screen_np, tooltip_template, cv2.TM_CCOEFF_NORMED)
        _, tooltip_val, _, _ = cv2.minMaxLoc(res_tooltip)
        print(f"[Tooltip Check] Match value: {tooltip_val:.3f}")
        if tooltip_val > 0.9:
            print("[Tooltip Check] Tooltip detected — skipping OCR.")
            return None, None

    # Quest body corners
    res_top = cv2.matchTemplate(screen_np, top_template, cv2.TM_CCOEFF_NORMED)
    _, top_val, _, top_loc = cv2.minMaxLoc(res_top)
    res_bot = cv2.matchTemplate(screen_np, bottom_template, cv2.TM_CCOEFF_NORMED)
    _, bot_val, _, bot_loc = cv2.minMaxLoc(res_bot)

    CONFIDENCE_THRESHOLD = 0.85
    if top_val < CONFIDENCE_THRESHOLD or bot_val < CONFIDENCE_THRESHOLD:
        print("[Quest OCR] Corner templates not found.")
        return None, None

    x1, y1 = top_loc
    x2, y2 = bot_loc
    tw, th = bottom_template.shape[1], bottom_template.shape[0]

    left = x1 + 3
    top = y1 + 3 + 50
    right = x2 + tw - 45
    bottom = y2 + th - 3
    body_crop = screen_np[top:bottom, left:right]

    # Quest title corners (flower decorations)
    res_left = cv2.matchTemplate(screen_np, title_left_template, cv2.TM_CCOEFF_NORMED)
    res_right = cv2.matchTemplate(screen_np, title_right_template, cv2.TM_CCOEFF_NORMED)
    _, left_val, _, left_loc = cv2.minMaxLoc(res_left)
    _, right_val, _, right_loc = cv2.minMaxLoc(res_right)

    if left_val < CONFIDENCE_THRESHOLD or right_val < CONFIDENCE_THRESHOLD:
        print("[Quest Title] One or both title decorations not found.")
        return body_crop, None

    lx, ly = left_loc
    rx, ry = right_loc
    ty = min(ly, ry)  # in case they differ slightly

    title_top = ty - 12
    title_bottom = ty + title_left_template.shape[0] - 15
    title_left = lx + title_left_template.shape[1] + 5
    title_right = rx - 5

    title_crop = screen_np[title_top:title_bottom, title_left:title_right]
    

    if title_crop is not None:
        cv2.imwrite("debug_title_crop.png", title_crop)

    return body_crop, title_crop



# --- SMART QUEST SPEECH BLOCK EXTRACTION ---
def extract_quest_text(ocr_text):
    # Remove quest meta-info, objectives, etc. Heuristic: speech is big block after "level" and "type"
    lines = ocr_text.splitlines()
    speech_lines = []
    copying = False
    for line in lines:
        clean_line = line.strip()
        # Start copying when a line looks like quest speech
        if not copying:
            if clean_line.lower().startswith("quest level") or clean_line.lower().startswith("type"):
                continue
            if re.search(r"[a-z].*[,\.]", clean_line):
                copying = True
                speech_lines.append(clean_line)
        else:
            # Stop if we hit objectives, world, or short nonsense
            if ("objective" in clean_line.lower() or
                "camp" in clean_line.lower() or
                re.match(r"\d+\.\d+,\s*\d+\.\d+", clean_line) or
                clean_line.lower() in ["y", "gy"] or
                clean_line.isupper() or
                len(clean_line) <= 2):
                break
            speech_lines.append(clean_line)
    if speech_lines:
        return "\n".join(speech_lines).strip()
    return ocr_text  # fallback

# --- MAIN TTS ENGINE ---
async def tts_engine(text=None, speaker="default", gender="neutral", race="unknown"):
    if text is None:
        ocr_body_text = globalVariables.text_ocr.strip()
        if not ocr_body_text:
            print("[Quest OCR] No quest body text found in global variables — skipping TTS.")
            return
        text = ocr_body_text

    title_text = globalVariables.title_ocr.strip()
    globalVariables.is_book_quest = "book" in title_text.lower() or "chapter" in title_text.lower()
    print(f"[Narration] Detected title text: '{title_text}' — Is book quest? {globalVariables.is_book_quest}")
    print(f"[Narration] 'only_narrate_book_quests' is set to: {globalVariables.only_narrate_book_quests}")

    if globalVariables.only_narrate_book_quests and not globalVariables.is_book_quest:
        print("[Narration] Skipping non-book quest.")
        return

    now = time.time()
    globalVariables.recent_lines = [
        entry for entry in globalVariables.recent_lines
        if now - entry["time"] <= COOLDOWN_SECONDS
    ]

    for entry in globalVariables.recent_lines:
        if is_similar(text, entry["text"]):
            print(f"[Similar Line] Skipping line from {speaker} due to similarity")
            return

    globalVariables.recent_lines.append({"text": text, "time": now})
    if len(globalVariables.recent_lines) > 10:
        globalVariables.recent_lines = globalVariables.recent_lines[-10:]

    if not os.path.exists(globalVariables.audio_path_string):
        os.makedirs(globalVariables.audio_path_string)

    speaker_safe = re.sub(r'[^a-zA-Z0-9]', '', speaker.lower())
    hash_name = hashlib.md5(text.encode('utf-8')).hexdigest()
    audio_file = os.path.join(globalVariables.audio_path_string, f"{speaker_safe}_{hash_name}.mp3")

    if os.path.exists(audio_file):
        audio_queue.put((text, audio_file))
        play_ping()
        return

    if globalVariables.use_edge_tts:
        await run_edge_tts(text, speaker, gender, race, audio_file)
    else:
        await run_google_tts(text, speaker, gender, race, audio_file)

    globalVariables.already_talked = True
    
async def run_google_tts(text, speaker, gender, race, audio_file):
    try:
        if getattr(sys, 'frozen', False):
            base_path = os.path.dirname(sys.executable)
        else:
            base_path = os.path.dirname(os.path.abspath(__file__))

        credentials_path = os.path.join(base_path, "lotro_credentials.json")
        os.environ["GOOGLE_APPLICATION_CREDENTIALS"] = credentials_path

        client = texttospeech.TextToSpeechClient()
        voice_name = setVoiceByGender.set_voice("google-tts")

        # Try to reuse existing traits from globalVariables (set by set_voice)
        npc_key = speaker.lower()
        pitch = globalVariables.character_pitch.get(npc_key, "0st")
        rate = globalVariables.character_rate.get(npc_key, "1.0")
        emphasis = globalVariables.character_emphasis.get(npc_key, False)
        volume = globalVariables.character_volume.get(npc_key, "default")

        escaped = escape_ssml(text)
        if emphasis:
            escaped = f"<emphasis level='strong'>{escaped}</emphasis>"
        escaped = re.sub(r'([.?!])', r"\1<break time='400ms'/>", escaped)
        escaped = re.sub(r'(,)', r"\1<break time='200ms'/>", escaped)

        ssml = f"""<speak><prosody pitch="{pitch}" rate="{rate}" volume="{volume}">{escaped}</prosody></speak>"""

        input_text = texttospeech.SynthesisInput(ssml=ssml)
        voice_language_code = "-".join(voice_name.split("-")[:2])
        voice_params = texttospeech.VoiceSelectionParams(language_code=voice_language_code, name=voice_name)
        audio_config = texttospeech.AudioConfig(audio_encoding=texttospeech.AudioEncoding.MP3)

        response = client.synthesize_speech(input=input_text, voice=voice_params, audio_config=audio_config)
        with open(audio_file, "wb") as out:
            out.write(response.audio_content)

        audio_queue.put((text, audio_file))
        play_ping()

    except Exception as e:
        messagebox.showerror("Google TTS Error", str(e))
        print(f"[GoogleTTS] Exception: {e}")


async def run_edge_tts(text, speaker, gender, race, audio_file):
    try:
        import edge_tts
        voice = setVoiceByGender.set_voice("edge-tts")

        npc_key = speaker.lower()
        rate_float = float(globalVariables.character_rate.get(npc_key, "1.0"))
        
        # Rate calculation is already correct for Edge TTS
        rate = f"{int((rate_float - 1.0) * 100):+d}%"
        
        pitch_raw = globalVariables.character_pitch.get(npc_key, "0st")
        if "st" in pitch_raw.lower():
            try:
                semitone = int(pitch_raw.replace("st", "").replace("+", "").strip())
                pitch = f"{semitone * 20:+d}Hz"
            except ValueError:
                pitch = "+0Hz"
        elif re.match(r"^[+-]?\d+Hz$", pitch_raw):
            pitch = pitch_raw
        else:
            pitch = "+0Hz"
        
        # Volume retrieval and validation is already correct for Edge TTS
        volume_raw = globalVariables.character_volume.get(npc_key, "+0%")
        if not re.match(r"^[+-]\d+%$", volume_raw):
            print(f"[EdgeTTS] Invalid volume format '{volume_raw}' for speaker '{speaker}' — using '+0%'")
            volume = "+0%"
        else:
            volume = volume_raw

        print(f"[EdgeTTS] Using voice: {voice}, rate: {rate}, pitch: {pitch}, volume: {volume}")

        communicate = edge_tts.Communicate(
            text=text,
            voice=voice,
            rate=rate,
            pitch=pitch,
            volume=volume
        )

        await communicate.save(audio_file)
        audio_queue.put((text, audio_file))
        play_ping()

    except Exception as e:
        messagebox.showerror("Edge TTS Error", str(e))
        print(f"[EdgeTTS] Exception: {e}")


