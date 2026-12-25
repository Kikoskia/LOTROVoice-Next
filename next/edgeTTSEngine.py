"""Local neural speech backend for LOTRO Voice (prototype).
Original OCR region detector retained from moveit124's public source.
"""
import asyncio
import os
import re
import threading
import queue
import time
import ctypes
from pathlib import Path

import cv2
import mss
import numpy as np
import pygame

import globalVariables
from quest_popup import popup
from neural_voices import VoiceEngine
from getNPCNameFromPluginOutput import get_npc_gender_by_name

engine = VoiceEngine(Path("NeuralData"))
audio_queue = queue.Queue()
stop_event = threading.Event()
paused = False
recent = {}
worker = None
generation_epoch = 0

def lotro_focused():
    hwnd = ctypes.windll.user32.GetForegroundWindow()
    buf = ctypes.create_unicode_buffer(512)
    ctypes.windll.user32.GetWindowTextW(hwnd, buf, len(buf))
    title = buf.value.casefold()
    return "lord of the rings online" in title and "voice" not in title

def start_audio_playback_thread():
    global worker
    if worker is not None:
        return
    worker = threading.Thread(target=playback, daemon=True)
    worker.start()

def playback():
    pygame.mixer.init()
    while True:
        text, path = audio_queue.get()
        try:
            stop_event.clear()
            popup.update_text(text)
            popup.show()
            pygame.mixer.music.load(str(path))
            pygame.mixer.music.play()
            while (pygame.mixer.music.get_busy() or paused) and not stop_event.is_set():
                time.sleep(.05)
            pygame.mixer.music.stop()
        except Exception as exc:
            print("Playback error:", exc)
        finally:
            audio_queue.task_done()
            if audio_queue.empty():
                popup.hide()

def stop_audio():
    global paused, generation_epoch
    generation_epoch += 1
    paused = False
    stop_event.set()
    while True:
        try:
            audio_queue.get_nowait()
            audio_queue.task_done()
        except queue.Empty:
            break
    if pygame.mixer.get_init():
        pygame.mixer.music.stop()

def toggle_audio_pause():
    global paused
    if not pygame.mixer.get_init():
        return
    paused = not paused
    if paused:
        pygame.mixer.music.pause()
    else:
        pygame.mixer.music.unpause()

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
            print("[Tooltip Check] Tooltip detected - skipping OCR.")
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
    if not (0 <= left < right <= screen_np.shape[1] and 0 <= top < bottom <= screen_np.shape[0]):
        return None, None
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
    

    if title_crop is not None and title_crop.size > 0:
        pass  # no persistent screenshot files

    return body_crop, title_crop





async def tts_engine(text=None):
    text = (text or globalVariables.text_ocr).strip()
    if not text or not lotro_focused():
        return
    if globalVariables.only_narrate_book_quests:
        title = globalVariables.title_ocr.casefold()
        if not ("book" in title or "chapter" in title):
            return
    gender, speaker = get_npc_gender_by_name()
    speaker = speaker.strip() or "Unknown NPC"
    key = (speaker.casefold(), " ".join(text.casefold().split()))
    now = time.monotonic()
    for k in list(recent):
        if now - recent[k] > 60:
            del recent[k]
    if key in recent:
        return
    epoch = generation_epoch
    try:
        path = await asyncio.to_thread(engine.render, speaker, gender, text)
        if globalVariables.enable_disable and lotro_focused() and epoch == generation_epoch:
            audio_queue.put((text, path))
        recent[key] = now
        globalVariables.already_talked = True
    except Exception as exc:
        print("Voice generation failed:", repr(exc))



