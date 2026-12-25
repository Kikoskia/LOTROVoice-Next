"""Original fictional archetypes, not imitations of any existing performance."""
from dataclasses import dataclass
import hashlib
import re
import unicodedata


@dataclass(frozen=True)
class Profile:
    id: str
    lineage: str
    gender: str
    description: str


def _profiles():
    groups = {
        ("dwarf", "male"): [
            ("stonewarden", "A mature low baritone, sturdy resonance, gently weathered grain, measured pauses, understated northern British vowels."),
            ("forgekeeper", "A resonant bass-baritone, brisk and practical, faint dry rasp, northern English vowels, a warm humorous edge."),
            ("mountain_scout", "A mid-low tenor-baritone, energetic but restrained, rugged clarity, short crisp phrases."),
        ],
        ("dwarf", "female"): [
            ("guild_mistress", "A mature alto with a strong chest resonance, dry warmth, crisp consonants and confident measured delivery."),
            ("forge_apprentice", "A bright mid-alto, grounded, spirited and candid, natural regional British vowels."),
        ],
        ("elf", "male"): [
            ("woodland_guard", "A smooth clear middle-register tenor, composed, elegant articulation, softly resonant and quietly alert."),
            ("elder_scholar", "A refined mature baritone, unhurried, reflective, rich steady resonance, careful diction."),
            ("river_messenger", "A light youthful adult tenor, graceful cadence, soft rounded vowels and expressive restraint."),
        ],
        ("elf", "female"): [
            ("grove_keeper", "A lyrical mature mezzo-soprano, calm confidence, clear warm resonance and spacious phrasing."),
            ("silver_sentinel", "A bright mid-register female voice, poised and alert, expressive but never sing-song."),
            ("archive_keeper", "A low clear alto, thoughtful, gentle, excellent diction with warm nuanced emotion."),
        ],
        ("hobbit", "male"): [
            ("village_farmer", "A warm middle-register adult male voice, rural English vowels, conversational rhythm and genuine friendliness."),
            ("innkeeper", "A lively mature baritone, jovial warmth, lightly rounded vowels and spontaneous natural pauses."),
            ("young_traveler", "A buoyant adult tenor, curious and eager, light rural English accent, natural quick phrasing."),
        ],
        ("hobbit", "female"): [
            ("village_host", "A warm mature mezzo, light rural English vowels, welcoming and unforced, slightly lilting delivery."),
            ("market_keeper", "A bright practical adult female voice, clear natural articulation, friendly conversational pace."),
            ("country_guide", "A soft mid-alto, perceptive and kind, gentle rural cadence."),
        ],
        ("human", "male"): [
            ("road_guard", "A steady middle-low baritone, clear military diction, sober warm authority without shouting."),
            ("traveling_merchant", "A nimble middle-register tenor, animated conversational pacing, subtle humor."),
            ("veteran", "A weathered mature bass-baritone, thoughtful pauses, calm resilience."),
            ("scholar", "A clear educated middle-register male voice, reflective and precise, subtly British."),
            ("farmhand", "A candid warm mid-tenor, rural English accent, gentle unforced timbre."),
        ],
        ("human", "female"): [
            ("town_guard", "A confident clear mid-alto, crisp diction, grounded authority."),
            ("herbalist", "A gentle warm mature mezzo, calm and practical, carefully paced."),
            ("merchant", "A lively clear adult female voice, conversational and persuasive without exaggeration."),
            ("veteran", "A low mature alto, weathered warmth and measured confidence."),
            ("scholar", "A refined middle-register female voice, thoughtful articulation, flexible natural melody."),
        ],
        ("orc", "male"): [
            ("warband_guard", "A low gravel-edged adult male voice, rough texture, terse cadence, intelligible consonants; no screaming or growling."),
            ("scavenger", "A mid-low rough adult male voice, wary and quick, contained intensity, clearly articulated words."),
        ],
        ("orc", "female"): [
            ("warband_captain", "A low gritty alto, blunt and resolute, restrained intensity and clear wording."),
        ],
        ("unknown", "unknown"): [
            ("neutral_narrator", "A clear adult gender-neutral middle-register speaking voice, subtle British vowels, natural conversational cadence."),
        ],
    }
    return tuple(Profile(f"{race}.{gender}.{ident}", race, gender, desc)
                 for (race, gender), items in groups.items() for ident, desc in items)


CATALOG = {p.id: p for p in _profiles()}


def normalized(value):
    return " ".join(unicodedata.normalize("NFKC", str(value)).casefold().split())


def choose_profile(name, gender, rules=None):
    name = normalized(name) or "unknown npc"
    rules = {normalized(k): v for k, v in (rules or {}).items()}
    rule = rules.get(name, {})
    if not isinstance(rule, dict):
        raise ValueError("NPC override must be an object")
    if "profile" in rule:
        if rule["profile"] not in CATALOG:
            raise ValueError("Unknown voice profile: " + str(rule["profile"]))
        return CATALOG[rule["profile"]]
    gender = normalized(rule.get("gender", gender))
    if gender not in {"male", "female"}:
        gender = "unknown"
    lineage = normalized(rule.get("race", "unknown"))
    if lineage == "unknown":
        m = re.search(r"\b(dwarf|elf|hobbit|human|orc)\b", name)
        if m:
            lineage = m.group(1)
    options = [p for p in CATALOG.values() if (p.lineage, p.gender) == (lineage, gender)]
    if not options and gender != "unknown":
        options = [p for p in CATALOG.values() if (p.lineage, p.gender) == ("human", gender)]
    if not options:
        options = [CATALOG["unknown.unknown.neutral_narrator"]]
    digest = hashlib.sha256(name.encode("utf-8")).digest()
    return options[int.from_bytes(digest[:8], "big") % len(options)]
