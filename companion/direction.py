"""Direction for the instruction-conditioned model. Only original dialogue goes into text."""
import hashlib
import re
from collections import Counter

from ensemble import FEMALE, key_for, suggest
from performance import infer, phrases, DELIVERY

ACTORS = ('Ryan','Aiden','Serena','Vivian','Uncle_Fu','Sohee','Eric','Dylan','Ono_Anna')
LOW = ('Ryan','Aiden','Uncle_Fu','Eric','Dylan')
HIGH = ('Serena','Vivian','Sohee','Ono_Anna')
REGIONS = {
    'Any':'Speak conversational English with relaxed, clear diction.',
    'British':'Use understated British English with natural conversational rhythm.',
    'Hobbit':'A neighbour in a rural English village. Light West Country lilt, intimate and practical.',
    'Dwarf':'A mountain craftsperson. Grounded chest resonance, precise consonants, a slight Scottish lilt.',
    'Elf':'An ageless traveller. Clear lyrical vowels and unhurried, lightly musical English.',
    'Human':'A market town resident. Plain spoken English with a subtle northern English cadence.',
    'Ranger':'A watchful wilderness guide. A quiet, weathered voice, economical phrasing and soft edges.',
    'Rider':'A rider of the plains. Strong forward resonance, open vowels, measured Anglo-Saxon cadence.',
    'Wizard':'An elderly scholar. Quiet authority, deliberate phrasing, a hint of dry humour.',
    'Orc':'A battle-worn raider. Coarse, clipped English with rough edges and intelligible words.',
    'Ent':'An ancient keeper of the woods. Low, slow and resonant with thoughtful rests.',
    'Narrator':'An intimate storyteller. Measured British English with restrained dramatic colour.',
}
MOODS = {
    'Natural':'Relaxed conversation with subtle changes of pitch.',
    'Warm':'Greet someone you know well. Let a gentle smile soften the ends of phrases.',
    'Urgent':'You have seconds to warn them. Project sharply and speak quickly with controlled alarm.',
    'Hushed':'Someone nearby must not hear. Use a close, quiet, breathy stage whisper.',
    'Sorrowful':'Hold back grief. Begin softly and let the last words fall away with a slight catch.',
    'Resolute':'You have made your choice. Measured, firm and decisive, stress the promise.',
    'Joyful':'Delighted relief. Brighten the pitch and let the excitement rise naturally.',
    'Curious':'Genuine puzzlement. Explore the question and lift the key word gently.',
    'Ominous':'A private warning. Low and restrained, with an uneasy pause before the danger.',
    'Angry':'Controlled anger. Tighten your voice and bite down on the important words.',
    'Afraid':'You are trying to hide your fear. Let the breath and pitch waver very slightly.',
    'Relieved':'The danger has passed. Release the tension and ease into a soft smile.',
}
MODES = ['Follow dialogue',*MOODS]
TRIGGERS = [
    ('Relieved', r'\b(?:we made it|the danger has passed|safe and sound|still alive|you.re safe|you came back|out of danger)\b'),
    ('Urgent', r'\b(?:on your feet|get to the bridge|before it.s too late|no time to lose|sound the alarm|we must hurry|take shelter)\b'),
    ('Hushed', r'\b(?:they are listening|stay out of sight|not a sound|don.t make a sound|keep it down)\b'),
    ('Sorrowful', r'\b(?:passed away|could not save|funeral|fell in battle|will never see|didn.t make it|we lost|my condolences)\b'),
    ('Afraid', r'\b(?:feared the worst|i.m scared|they.ve found us|we.re trapped|what if|it.s coming)\b'),
    ('Relieved', r'\b(?:thank goodness|safe at last|you are safe|you survived|what a relief)\b'),
    ('Angry', r'\b(?:how dare|traitor|betrayed|curse you|coward|you lied|never forgive)\b'),
    ('Afraid', r"\b(?:terrified|i am afraid|i'm afraid|i fear|please don.t|what was that)\b"),
    ('Sorrowful', r'\b(?:dead|buried|lost him|lost her|did not return|never came back|is gone)\b'),
    ('Urgent', r'\b(?:quick|get down|to arms|to the walls|make for the gate)\b'),
]


# Direct vocal placement and habits separately from the emotion of a line.
COLOURS = {
    'Original':'',
    'Worn':'Older, husky and low. Short phrases with a slight rasp.',
    'Silver':'Clear high resonance, long vowels and delicate consonants.',
    'Brass':'Strong chest voice, clean attacks, clipped final syllables.',
    'Sunny':'Bright forward sound with a springy, quick rhythm.',
    'Velvet':'Low and mellow with a smooth, flowing legato.',
    'Clear':'Pure mid-range voice. Crisp consonants, even breath.',
    'Dry':'A dry reedy voice with precise, wry inflections.',
    'Gravel':'Deep and coarse with weight on stressed words.',
    'Airy':'Light, soft-edged vowels with audible breath.',
    'Steady':'An older, rounded speaking voice with patient pauses.',
    'Lively':'Young adult voice, quick changes of pitch and buoyant vowels.',
    'Flint':'Narrow focused tone, economical and slightly nasal.',
    'Rich':'Broad, resonant vowels and a calm rolling rhythm.',
    'Soft':'Gentle close voice with a subtle tremor and soft consonants.',
    'Sharp':'High, incisive syllables with a brisk staccato rhythm.',
    'Dark':'Deep, still and understated. Let the pitch fall at phrase ends.',
}
FAVOUR = {
    'Weathered':('Worn','Gravel','Steady','Dry'),
    'Gentle':('Velvet','Soft','Airy','Silver'),
    'Commanding':('Brass','Rich','Flint','Sharp'),
    'Grave':('Dark','Steady','Rich','Worn'),
    'Bright':('Sunny','Clear','Lively','Dry'),
}


def choose_colour(key, actor, register, prefs):
    if not key:
        return 'Original'
    pool = list(COLOURS)[1:]
    uses = Counter(s.get('colour') for s in prefs.get('studio_cast',{}).values()
                   if s.get('actor')==actor)
    offset = int.from_bytes(hashlib.sha256(key.encode()).digest()[4:8],'big') % len(pool)
    return min(pool[offset:]+pool[:offset],key=lambda c:(uses[c],c not in FAVOUR.get(register,())))


def choose_actor(name, sid, prefs):
    key = key_for(name,prefs)
    saved = prefs.get('studio_cast',{}).get(key,{})
    if saved.get('actor') in ACTORS:
        return saved['actor']
    if not key:
        return 'Ryan'
    pool = HIGH if sid in FEMALE else LOW
    counts = Counter(s.get('actor') for s in prefs.get('studio_cast',{}).values())
    offset = int.from_bytes(hashlib.sha256(key.encode()).digest()[:4],'big') % len(pool)
    recent = prefs.get('recent_actors',[])[-3:]
    return min(pool[offset:]+pool[:offset], key=lambda a:(counts[a],recent.index(a)+1 if a in recent else 0))


def profile(name, sid, prefs, save=False):
    key = key_for(name,prefs)
    note = prefs.get('cast_notes',{}).get(key,{})
    role = note.get('group',suggest(name,prefs)[0]) if key else 'Narrator'
    record = dict(actor=choose_actor(name,sid,prefs), role=role, mode='Follow dialogue', note='')
    saved = prefs.get('studio_cast',{}).get(key,{})
    record.update(saved)
    register = note.get('register',suggest(name,prefs)[2])
    record.setdefault('colour','Original' if saved else choose_colour(key,record['actor'],register,prefs))
    if save:
        prefs.setdefault('studio_cast',{})[key] = record.copy()
        others = [a for a in prefs.get('recent_actors',[]) if a != record['actor']]
        prefs['recent_actors'] = (others+[record['actor']])[-3:]
    return record


def enabled(route, record):
    return route == 'All dialogue' or (route == 'Saved only' and bool(record.get('manual')))


def detect(text):
    text = re.sub(r'\b(?:dead end|dead of night|dead centre|dead center|dead ahead|not dead|no need to hurry|do not hurry|do not run|don.t run|not afraid|afraid not|i fear not|hold the door open)\b',' ',text,flags=re.I)
    for mood, pattern in TRIGGERS:
        if re.search(pattern,text,re.I):
            return mood
    if re.search(r'\b(?:long run|run a|run the|run out of|running a)\b',text,re.I):
        text = re.sub(r'\brun\b','',text,flags=re.I)
    return infer(text)


FIRST, LATER = 155, 320     # Characters in one take. Each is acted anew, and a voice never comes back quite the same.


def beats(text, mode):
    """Allow a short line's emotional cue to carry into its next sentence.

    The first take is short, because it is waited for and prepared ahead.
    """
    from dialogue import segments
    current = ''
    mood = 'Natural'
    limit = FIRST
    for phrase in phrases(text):
        cue = detect(phrase) if mode=='Follow dialogue' else mode
        if mode=='Follow dialogue' and current:
            # A frightened or grieving question can continue the same thought.
            if cue=='Curious' and mood in ('Hushed','Sorrowful','Afraid','Angry') and len(phrase)<65:
                cue = mood
            if cue=='Warm' and mood=='Sorrowful' and re.search(r'\b(?:friend|thank you)\b',phrase,re.I):
                cue = mood
            if cue=='Joyful' and mood in ('Afraid','Urgent') and 'at last' in phrase.lower():
                cue = 'Relieved'
        if current and len(current)+len(phrase)<limit and (cue == mood or cue=='Natural'):
            current += ' '+phrase
            continue
        if current:
            for chunk in segments(current,limit+15,limit+35):
                yield chunk,mood
            limit = LATER
        current,mood = phrase,cue
    if current:
        for chunk in segments(current,limit+15,limit+35):
            yield chunk,mood


def plan(text, role, speed, register, strength):
    intensity = 'restrained' if strength<.45 else 'clearly felt' if strength<.9 else 'intense but believable'
    pace = 'slow' if speed<.94 else 'brisk' if speed>1.06 else 'conversational'
    background = REGIONS.get(role['role'],REGIONS['Any'])
    colour = COLOURS.get(role.get('colour','Original'),'')
    if colour:
        background += ' '+colour
    note = ' '.join(role.get('note','').split())[:200]
    # One start for everything this character says keeps the voice together from take to take.
    seed = int.from_bytes(hashlib.sha256((role['actor']+background).encode()).digest()[:4],'big')
    seed = (seed + role.get('variation',0)) % 2**32
    for line,mood in beats(text,role['mode']):
        if not any(ch.isalnum() for ch in line):
            continue
        mood = mood if strength and mood in MOODS else 'Natural'
        direction = (f'{background} {register} character, {pace} pace. {note} '
                     f'{MOODS[mood]} Play it with {intensity} emotion. Speak only the supplied words.')
        _,_,level,pause = DELIVERY[mood]
        yield dict(text=line,actor=role['actor'],instruction=direction,seed=seed,
                   gap=0,pause=pause,level=round(10**(strength*level/40),3),mood=mood)
