from pathlib import Path
import shutil
import time
from neural_voices import VoiceEngine

# Invented demonstration dialogue; not extracted from the game.
samples = [
    ("Elder Stoneworker","male","dwarf","bm_lewis", "The mountain is quiet tonight. Keep your lantern lit, and mind the stones beneath your feet."),
    ("Woodland Sentinel","female","elf","bf_isabella", "Listen closely. The river carries more than water, and the trees have long memories."),
    ("Village Farmer","female","hobbit","bf_alice","Come in from the rain! There is fresh bread on the table, and we have a little time to spare."),
    ("Road Warden","male","human","bm_george","The road ahead is dangerous. Stay close to the wall until you reach the watchtower."),
    ("Traveling Merchant","male","human","am_puck","Ah, a fellow traveler! What a fortunate meeting. I have just the thing for a long journey."),
]
engine = VoiceEngine(Path("NeuralData") / "preview")
engine.overrides_file.write_text(__import__("json").dumps({n:{"voice":v,"race":r} for n,g,r,v,t in samples}), encoding="utf-8")
out = Path("VoicePreviews")
out.mkdir(exist_ok=True)
for n,g,r,v,t in samples:
    start = time.monotonic()
    path = engine.render(n,g,t)
    dest = out / (v + ".wav")
    shutil.copyfile(path,dest)
    print(f"{dest}: {time.monotonic()-start:.1f}s")
print("Open the VoicePreviews folder to listen.")

