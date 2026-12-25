from pathlib import Path
import re

def return_npc_gender(name):
    wanted = " ".join(name.casefold().split())
    try:
        with Path("Resources/NPCs/npcs.txt").open(encoding="utf-8-sig", errors="replace") as f:
            for line in f:
                match = re.fullmatch(r"(.*?)\[([mf])\]", line.strip(), re.I)
                if match and " ".join(match[1].casefold().split()) == wanted:
                    return "male" if match[2].lower() == "m" else "female"
    except OSError:
        pass
    return "unknown"
