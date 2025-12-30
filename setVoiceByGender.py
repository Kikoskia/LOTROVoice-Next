import os
import sys
import getNPCNameFromPluginOutput
import getVoicesFromFile
import retriveSaveNPCsVoices
import setDefaultVoice
import globalVariables
import hashlib
import random

GOOGLE_MALE_DEFAULT = "en-US-Wavenet-D"
GOOGLE_FEMALE_DEFAULT = "en-US-Wavenet-F"

def resource_path(relative_path):
    try:
        base_path = sys._MEIPASS  # For PyInstaller
    except AttributeError:
        base_path = os.path.abspath(".")
    return os.path.join(base_path, relative_path)

def generate_voice_traits(name: str, gender: str, race: str = "human"):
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
        "volume": volume
    }

def set_voice(engine):
    gender, npc_name = getNPCNameFromPluginOutput.get_npc_gender_by_name()
    print(f"[Voice Assignment] Gender: {gender}, NPC: {npc_name}, Engine: {engine}")

    if not npc_name or not gender:
        print("[Voice Assignment] Missing name or gender, using default voice.")
        return globalVariables.elevenlabs_default_voice if engine == "elevenlabs" else setDefaultVoice.default_voice()

    saved_info = retriveSaveNPCsVoices.get_info_by_name(npc_name)
    if saved_info and "Voices" in saved_info and engine in saved_info["Voices"]:
        voice = saved_info["Voices"][engine]
        globalVariables.character_pitch[npc_name.lower()] = saved_info.get("pitch", "0st")
        globalVariables.character_rate[npc_name.lower()] = saved_info.get("rate", "1.0")
        globalVariables.character_emphasis[npc_name.lower()] = saved_info.get("emphasis", False)
        globalVariables.character_volume[npc_name.lower()] = saved_info.get("volume", "default")
        return voice

    # Choose appropriate voice list
    if engine == "google-tts":
        voice_list_file = "Male Voices - Google.txt" if gender == "male" else "Female Voices - Google.txt"
    elif engine == "edge-tts":
        voice_list_file = "Male Voices - Edge.txt" if gender == "male" else "Female Voices - Edge.txt"
    else:
        return

    voice_list_path = resource_path(os.path.join("Resources", "Voice Models", voice_list_file))
    voice = getVoicesFromFile.get_voice(voice_list_path)
    traits = generate_voice_traits(npc_name, gender)

    # Prepare new info object
    info_to_save = {
        "Name": npc_name,
        "Voices": {engine: voice},
        "pitch": traits["pitch"],
        "rate": traits["rate"],
        "emphasis": traits["emphasis"],
        "volume": traits["volume"]
    }

    # Merge with existing voice data from other engines
    if saved_info and "Voices" in saved_info:
        info_to_save["Voices"].update(saved_info["Voices"])

    retriveSaveNPCsVoices.add_info_to_json(info_to_save)

    print(f"[Voice Assignment] Saving new voice + traits: {info_to_save}")

    globalVariables.character_pitch[npc_name.lower()] = traits["pitch"]
    globalVariables.character_rate[npc_name.lower()] = traits["rate"]
    globalVariables.character_emphasis[npc_name.lower()] = traits["emphasis"]
    globalVariables.character_volume[npc_name.lower()] = traits["volume"]

    return voice
