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
from ctypes import wintypes
from pathlib import Path

import cv2
import mss
import numpy as np
import pygame

import globalVariables
from quest_popup import popup
from neural_voices import VoiceEngine
from getNPCNameFromPluginOutput import get_npc_gender_by_name
from dialogue_queue import DialogueQueue
from display_geometry import choose_monitor

user32 = ctypes.windll.user32
user32.GetForegroundWindow.restype = wintypes.HWND
user32.GetWindowTextW.argtypes = (wintypes.HWND, wintypes.LPWSTR, ctypes.c_int)
user32.GetWindowRect.argtypes = (wintypes.HWND, ctypes.POINTER(wintypes.RECT))

engine = VoiceEngine(Path("NeuralData"))
audio_queue = queue.Queue(maxsize=8)
dialogues = DialogueQueue(capacity=8)
stop_event = threading.Event()
paused = False
worker = None
generation_worker = None

def lotro_focused():
    hwnd = user32.GetForegroundWindow()
    buf = ctypes.create_unicode_buffer(512)
    user32.GetWindowTextW(hwnd, buf, len(buf))
    title = buf.value.casefold()
    return "lord of the rings online" in title and "voice" not in title

def start_audio_playback_thread():
    global worker, generation_worker
    if worker is not None:
        return
    worker = threading.Thread(target=playback, daemon=True)
    worker.start()
    generation_worker = threading.Thread(target=generate_dialogues, daemon=True)
    generation_worker.start()

def playback():
    pygame.mixer.init()
    while True:
        job, path = audio_queue.get()
        try:
            if not dialogues.current(job):
                continue
            stop_event.clear()
            if not dialogues.current(job):
                continue
            popup.update_text(job.text)
            popup.show()
            pygame.mixer.music.load(str(path))
            pygame.mixer.music.play()
            while (pygame.mixer.music.get_busy() or paused) and not stop_event.is_set() and dialogues.current(job):
                time.sleep(.05)
            pygame.mixer.music.stop()
        except Exception as exc:
            print("Playback error:", exc)
        finally:
            audio_queue.task_done()
            if audio_queue.empty():
                popup.hide()

def stop_audio():
    global paused
    dialogues.cancel()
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

def generate_dialogues():
    while True:
        job = dialogues.get()
        delivered = False
        try:
            if not dialogues.current(job):
                continue
            path = engine.render(job.name, job.gender, job.text)
            if globalVariables.enable_disable and dialogues.current(job) and lotro_focused():
                while dialogues.current(job):
                    try:
                        audio_queue.put((job, path), timeout=.15)
                        delivered = True
                        break
                    except queue.Full:
                        continue
        except Exception as exc:
            print("Voice generation failed:", repr(exc))
        finally:
            dialogues.complete(job, delivered)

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
        rect = wintypes.RECT()
        hwnd = user32.GetForegroundWindow()
        if user32.GetWindowRect(hwnd, ctypes.byref(rect)):
            monitor = choose_monitor(sct.monitors[1:], (rect.left, rect.top, rect.right, rect.bottom))
        else:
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





def submit_dialogue(text=None):
    text = (text or globalVariables.text_ocr).strip()
    if not text or not lotro_focused():
        return
    if globalVariables.only_narrate_book_quests:
        title = globalVariables.title_ocr.casefold()
        if not ("book" in title or "chapter" in title):
            return
    gender, speaker = get_npc_gender_by_name()
    speaker = speaker.strip() or "Unknown NPC"
    return dialogues.add(speaker, gender, text, globalVariables.title_ocr)



