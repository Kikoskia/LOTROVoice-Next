from google.cloud import texttospeech

client = texttospeech.TextToSpeechClient()
response = client.list_voices()

standard_male = []
standard_female = []
wavenet_male = []
wavenet_female = []
neural2_male = []
neural2_female = []
polyglot_male = []
polyglot_female = []

for voice in response.voices:
    lang_codes = voice.language_codes
    gender = texttospeech.SsmlVoiceGender(voice.ssml_gender).name

    if not any(lang.startswith("en-") for lang in lang_codes):
        continue

    name = voice.name
    display = f"{name} ({lang_codes[0]})"

    if "Standard" in name:
        if gender == "MALE":
            standard_male.append(display)
        elif gender == "FEMALE":
            standard_female.append(display)
    elif "WaveNet" in name:
        if gender == "MALE":
            wavenet_male.append(display)
        elif gender == "FEMALE":
            wavenet_female.append(display)
    elif "Neural2" in name:
        if gender == "MALE":
            neural2_male.append(display)
        elif gender == "FEMALE":
            neural2_female.append(display)
    elif "Polyglot" in name:
        if gender == "MALE":
            polyglot_male.append(display)
        elif gender == "FEMALE":
            polyglot_female.append(display)

def print_list(title, voices):
    print(f"\n{title} ({len(voices)}):")
    for v in sorted(set(voices)):
        print("-", v)

print_list("Standard Male Voices", standard_male)
print_list("Standard Female Voices", standard_female)
print_list("WaveNet Male Voices", wavenet_male)
print_list("WaveNet Female Voices", wavenet_female)
print_list("Neural2 Male Voices", neural2_male)
print_list("Neural2 Female Voices", neural2_female)
print_list("Polyglot Male Voices", polyglot_male)
print_list("Polyglot Female Voices", polyglot_female)
