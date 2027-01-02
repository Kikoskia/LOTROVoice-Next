"""How a passage wants to be spoken: what belongs in one breath, and what is felt.

groups()  cuts quest text into pieces of whole sentences.
temper()  gives every character a lasting personality.
arc()     gives every piece a Feeling that builds up, lingers and fades.
The words themselves are never changed.
"""
import hashlib
import math
import re
import unicodedata
from collections import namedtuple

# energy   -1 tired or solemn .. 1 urgent or excited    tension  0 .. 1 fear, danger, suspense
# warmth   -1 cold, hostile .. 1 tender, friendly       hush     0 .. 1 whispering, secrecy
Feeling = namedtuple('Feeling', 'energy warmth tension hush', defaults=(0., 0., 0., 0.))
# What a person is like at rest, how openly they show feelings (0.5 to 1.5), how fast they
# speak (0.9 to 1.1) and how long they rest between sentences (0.8 to 1.3).
Temper = namedtuple('Temper', 'base show speed rest', defaults=(Feeling(), 1., 1., 1.))

LONGEST = 330    # a longer sentence is cut at a clause, or it would be out of breath
ENOUGH = 80      # a piece this long does not run on into the next paragraph
QUOTES = "'\"‘’“”`´"
END = re.compile(r'(?:[.?!…]+[\'"’”)\]]*|[—–-][\'"’”]+)\s+')
ABBREVIATED = re.compile(r'\b(?:Mr|Mrs|Ms|Dr|St|Prof|Capt|Sgt|Lt|[A-HJ-Z])\.$')
ELIDED = re.compile(r'(?:tis|twas|twere|twill|twould)\b', re.I)
# Where a speaker would breathe, best places first.
JOINTS = [(0., re.compile(r'(?:[;:—–]|\s--?)\s+|-{2,}\s*')),
          (.12, re.compile(r',[\'"’”]?\s+(?=(?:and|but|for|so|yet|or|which|who|when|while|if|though|as|then)\b)')),
          (.25, re.compile(r',[\'"’”]?\s+')),
          (.6, re.compile(r'\s+(?=(?:and|but|for|so|or|which|who|that|when|while|if|because)\b)')),
          (1.5, re.compile(r'\s+'))]


def sentences(text):
    """Every sentence, and whether a paragraph ends after it. Quest pages lose their line
    breaks, but each spoken paragraph opens with a quotation mark of its own."""
    outer = '"“' if text[:1] in ('"', '“') else "'‘’`´"
    start = 0
    for m in END.finditer(text):
        chunk, mark, after = text[start:m.end()].strip(), m[0].strip(), text[m.end():m.end()+12]
        if not after or not any(c.isalnum() for c in chunk) or ABBREVIATED.search(chunk):
            continue
        small = after.lstrip(QUOTES+'.…')[:1].islower()
        # "Well... perhaps" and "'Bah!' he said" go on. A page misread as ". the" does not.
        if small and mark != '.':
            continue
        opens = after[0] in outer and not small and not ELIDED.match(after[1:])
        closes = mark[-1] in outer and after[0] not in QUOTES     # the storyteller takes over
        yield chunk, opens or closes
        start = m.end()
    if text[start:].strip():
        yield text[start:].strip(), False


def closing(block):
    """The sentences of a block of text. The last one always ends a paragraph."""
    found = list(sentences(block))
    return [(s, p, n == len(found)) for n, (s, p) in enumerate(found, 1)]


def halves(sentence):
    """Cut an endless sentence where a speaker would breathe, as evenly as possible."""
    size = len(sentence)
    cuts = size > LONGEST and [(cost+abs(m.end()/size-.5)*1.6, m.end()) for cost, joint in JOINTS
                               for m in joint.finditer(sentence) if 40 < m.end() < size-40]
    if not cuts:
        return [sentence]
    cut = min(cuts)[1]
    return halves(sentence[:cut].strip())+halves(sentence[cut:].strip())


def groups(text, first=70, usual=140):
    """[(piece, break after it)]. The break is 'sentence', 'paragraph', 'end', or 'clause'
    inside a sentence that was too long. Joined by spaces, the pieces are the text."""
    units = []
    blocks = [' '.join(block.split()) for block in re.split(r'\n\s*\n', text.strip())]
    for sentence, paragraph in ((s, p or last) for block in blocks for s, p, last in closing(block)):
        *parts, last = halves(sentence)
        units += [(part, 'clause') for part in parts]+[(last, 'paragraph' if paragraph else 'sentence')]
    # Weigh every way of grouping, so that no lonely scrap is left at the end.
    count = len(units)
    best = [(0., 0)]+[(1e9, 0)]*count
    for i in range(count):
        size, cost = -1, best[i][0]
        for j in range(i, count):
            if j > i and units[j-1][1] == 'paragraph':
                if size >= (ENOUGH if i else 30):
                    break
                cost += .15
            size += len(units[j][0])+1
            if j > i and size > usual*1.25:
                break
            # The first piece is waited for, so it is short. Only one lone word would be garbled.
            total = ((size-usual)/usual)**2 if i else abs(size-first)/first*(.5 if 30 <= size <= first*1.3 else 1.1)
            total += cost+.8*(size < 30)
            if total < best[j+1][0]:
                best[j+1] = total, i
    pieces, end = [], count
    while end:
        start = best[end][1]
        pieces.append((' '.join(u[0] for u in units[start:end]), units[end-1][1] if end < count else 'end'))
        end = start
    return pieces[::-1]


# What the words mean: energy, warmth, tension, hush, then words and phrases.
# ~ stands for the endings -s, -ed and -ing. ! means only at the start of a very short sentence.
# The longest phrase wins, so the first row takes the sting out of some.
MEANING = [
    ((0, 0, 0, 0), """dead end|dead of night|in no time|do not tell me|dead marshes|dead city|i fear i must|i fear i cannot|i fear i have|i fear you must|i am afraid i|
        i am afraid you|for fear of|dark lord|dark tower|dark delvings|the rest|rest of|rest assured|good deal|great deal|no doubt|no wonder|i wonder|
        wonder if|wonder what|peace and quiet|been quiet|trouble you|for your trouble|love to|at a loss|lost track|good day|good luck|death to|
        friend or foe|well known|dear me|dearly|take care of|taken care of|poor quality|poor opinion|so long as|as long as|long gone"""),
    ((-.55, .15, .1, .1), """mourn~|grief|grieve~|weep~|wept|tears|alas|funeral|never returned|never came back|will not come home|did not return|
        will never see|never again|gone forever|passed away|broken heart|heart is heavy|sorrow~|sorrowful|lament~|your loss|their loss|great loss|
        is dead|are dead|was dead|were dead|lies dead|he is gone|she is gone|they are gone|is no more|are no more|could not save|too late|all is lost|
        was lost to|lost so many|lost many|lost too many|has died|he died|had died|died in|died for|died at|perished|gave his life|last words|
        last breath|honour the fallen|our fallen|fallen friends|fallen comrades|despair|despaired|hopeless|all hope|without hope"""),
    ((-.14, .08, .08, 0), """wounded|injured|wounds|injuries|sick|illness|hungry|starving|homeless|pain|painful|suffer~|sacrifice~|sigh~|bitter"""),
    ((-.3, .1, .08, .05), """sadly|sad|sadness|saddens|saddened|sorely missed|lost my|lost our|lost his|lost her|lost him|have lost|we lost|i lost|
        buried|bury|grave of|graves|lonely|loneliness|regret~|misfortune|tragedy|tragic|woe|ashes|in ruins|grave news|ill news|grave tidings|grim|
        miss him|miss her|miss them|i miss|forsaken|widow|poor man|poor fellow|poor soul|poor souls|poor thing|poor girl|my poor|farewell|
        remember them|remember him|remember her|in memory|memory of|if only|i failed|i have failed|we have failed|we failed|my fault"""),
    ((-.2, .2, .08, 0), """sorry|forgive me|i beg your pardon|apologize|apologies|ashamed|a shame|i feel terrible|pity|unfortunately|i regret"""),
    ((-.4, 0, 0, .05), """weary|weariness|weighs heavily|weighs on|gloom|tired|exhausted|exhaustion|so weak|too weak|i am old|too old|so old|
        these old bones|long years|ages past|yawn~|faded|fading"""),
    ((.06, .5, -.05, 0), """thanks|thankful|gratitude|grateful|thank|bless you|in your debt|owe you|cannot thank you enough|never thank you enough|
        not thank you enough|could not have done|you are very kind|your kindness|so kind|i am honoured"""),
    ((.1, .35, -.05, 0), """well met|greetings|welcome|!hail|hullo|hello|glad|pleased|pleasure|well done|done well|excellent|friend~|dear|very kind|
        too kind|a kind|kind words|kindness|you have returned|at last|good to see|nice to see|safe travels|i am proud of you|good work|fine work|
        you have my|we are honoured|well earned|you have earned|you deserve|impressed|hospitality|congratulations|fond of|at your service|good news|
        good tidings|be safe|stay safe|take care|i trust you"""),
    ((-.12, .5, 0, .15), """beloved|my love|i love|loved him|loved her|loves him|my heart|my child|my children|my son|my daughter|my wife|my husband|
        my little|little one|dearest|sweet|gentle|gently|embrace~|comfort~|sleep now|rest now|rest here|tender|smiles sadly"""),
    ((-.1, .4, -.35, 0), """do not fear|fear not|have no fear|no need to fear|nothing to fear|do not be afraid|do not worry|worry not|need not worry|
        no need to worry|not to worry|be at ease|at peace|in peace|be calm|calm yourself|take heart|you are safe|all will be well|all is well|
        no harm will come|find peace|peace at last|no longer in danger|do not you worry"""),
    ((.2, .4, -.3, 0), """relief|relieved|thank goodness|safe at last|safe and sound|still alive|you are alive|you survived|you made it|we made it|
        danger has passed|out of danger|you came back|back safely|returned safely|unharmed|i feared the worst|new hope|renewed hope"""),
    ((.5, .4, 0, 0), """hooray|splendid|wonderful|marvellous|magnificent|delighted|delightful|delight|rejoice~|celebrate~|celebration|joy|joyous|
        joyful|merriment|happy|happiness|happily|fantastic|glorious|we did it|you did it|have done it|cannot wait|excited|incredible|amazing|
        i knew it|miracle~|brilliant|!perfect|!excellent|victorious|triumph|we have won|we won|ho ho"""),
    ((.4, .35, 0, 0), """ha ha|haha|ah ha|aha|heh|laugh~|laughter|chuckle~|grins|jest~|joke~|funny|silly|ridiculous|prank~|mischief|tickle~|giggle~|
        what a sight"""),
    ((.28, .1, 0, 0), """victory|proud|proudly|pride|glory|valour|valiant|brave|bravery|bravely|courage|courageous|hero|heroes|heroic|champion~|
        renown|great deeds|mighty|worthy|honour|legend|legendary|songs of"""),
    ((.35, 0, .1, 0), """swear|oath~|stand fast|stand firm|stand together|stand with|hold the line|will not yield|never yield|never surrender|
        will not fail|must not fail|cannot fail|do not fail|by my honour|by my beard|we shall prevail|we will prevail|we will win|fight on|for rohan|
        for gondor|we will fight|i will fight|we shall fight|to victory|will not rest|we must act|must be stopped|put an end|once and for all|
        to the last|never give up"""),
    ((.14, 0, .1, 0), """battle~|war|siege|assault|onslaught|foes|army~|attack~|invasion|fight~"""),
    ((.42, -.05, .2, 0), """to battle|slaughter|let us fight|we must fight|to war|prepare yourself|ready yourself|ready your|crush~|drive them|
        strike them|under attack|be ready to fight|battle is upon us|war is upon us|they will pay"""),
    ((.25, 0, .12, 0), """at once|immediately|right away|go now|quickly|as soon as you can|as soon as possible|sooner"""),
    ((.55, 0, .3, 0), """hurry|haste|!quick|!quickly|be quick|quickly now|no time|little time|time is short|running out|out of time|
        before it is too late|not a moment|without delay|do not delay|do not tarry|urgent|urgently|urgency|as fast as you can"""),
    ((.85, 0, .7, 0), """to arms|run for your life|run for it|!run|!flee|we must run|must flee|!careful|!beware|!stop|!hold|look out|watch out|
        take cover|behind you|!help|save me|save yourself|save us|sound the alarm|they are here|they are coming|it is coming|get down|!get back|
        we are trapped|on your feet|please hurry|we must hurry|you must hurry|i beg you"""),
    ((0, 0, .5, .08), """afraid|scared|terrified|terror~|terrifying|frightened|frightening|fright|horror~|horrible|horrifying|dread~|dreadful|panic|
        nightmare~|trembl~|tremble~|shudder~|shiver~|fearful|fear~|haunt~|frightens me|scream~|shaking|who goes there|what was that|monstrous"""),
    ((0, 0, .22, 0), """i fear|worry~|worrisome|concerned|concern|uneasy|unease|anxious|nervous|desperate|desperately|doom|doomed|threat~|threaten~|
        danger~|dangerous|deadly|treacherous|perilous|peril|beware|careful|wary|warn~|risk|suspicious|suspicion|something is wrong|something wrong|
        i do not like this|i do not like the|a bad sign|bad feeling|what if|missing|have not returned|has not returned|not yet returned|lurk~|trap~|
        something is not right|worse|worst|terrible|terribly|awful|trapped|overrun|surrounded|outnumbered|dire|deadliest|poison~|captured|prisoner~|
        trouble~"""),
    ((-.15, -.1, .33, .15), """evils|great evil|darkness|dark shadow|curse~|accursed|foul|vile|wicked|corruption|corrupt~|sinister|unnatural|malice|
        sorcery|ominous|ill omen|bodes ill|bode ill|dark days|dark times|dark place|something stirs|blight|blighted|wraith~|nazgûl|ghost~|ghostly|
        restless dead|torment~|torture~|massacre|bloodshed|walk the earth|fell beast"""),
    ((-.06, -.05, .17, .05), """dark|shadow~|evil~|the dead|death|deaths|die|dying|the enemy|blood|bloody"""),
    ((.3, -.6, .25, 0), """how dare|dare you|you dare|threaten me|kill you|you will die|you shall die|will regret|curse you|pay for|will pay|
        shall pay|suffer for|vengeance|revenge|avenge~|hate~|hatred|despise~|loathe~|wrath|fury|furious|rage|anger|angry|angers|enraged|outrage|
        outrageous|traitor~|traitorous|treachery|betray~|betrayal|murder~|murderer~|coward~|cowardly|wretch|wretched|maggot~|worm|snaga|
        scum|filth|filthy|kill them all|slaughter them|get out|be gone|begone|out of my sight|no mercy|cruel|cruelty|merciless|!silence|!enough"""),
    ((.15, -.35, 0, 0), """fool~|foolish|foolishness|folly|idiot|nonsense|bah|pah|pathetic|useless|worthless|lazy|disgusting|disgrace|disappointed|
        disappointment|you failed|you have failed|insult~|annoying|bother me|waste my time|enough of this|that is enough|what do you want|stop it|
        stop this|leave me|go away|nasty|villain~|liar|you lie|all lies|no love for|sick of|drives me mad|good riddance|not trust|scoff~|scowl~|
        sneer~|glare~"""),
    ((-.2, 0, .3, .75), """keep your voice down|lower your voice|speak softly|not so loud|hush|whisper~|hushed|not a sound|they can hear|
        might hear us|will hear us|could hear us|can hear us|be silent|be quiet|stay quiet|stay hidden|stay out of sight|do not wake|psst|shh|shhh|
        are listening|unfriendly ears|under his breath|lowers his voice|lowers her voice|tell no one|do not tell"""),
    ((-.05, 0, .2, .38), """secretly|secrecy|in secret|quietly|silently|stealth|stealthily|unseen|unnoticed|undetected|without being seen|
        do not be seen|discreet|discretion|between us|between you and me|our secret|in private|trust no one|must not know|must not learn|
        being watched|eyes upon us|we are hunted|we are not alone"""),
    ((-.04, 0, .14, .14), """secret~|spy~|sneak~|creep|creeping|disguise|disguised|silent|hiding|conspir~|conspiracy|mysterious|mystery"""),
    ((.12, .2, .05, .12), """wonder|wonders|wondrous|marvel~|astonishing|astonished|astounding|beautiful|beauty|magic|magical|never seen such|
        never seen anything|stars|strange and|curious|fascinating|remarkable|extraordinary|dream~|behold|amazement"""),
    ((.03, .15, .06, 0), """please|could you help|can you help|would you help"""),
    ((.12, .05, .35, 0), """beg~|help me|help us|plead~|need your help|need help|last hope|only hope|must find|must save|lives depend|i implore"""),
]
# What the game says to the player, not the character to us.
ASIDE = re.compile(r'\W*(?:note|tip|warning|hint)\s*:|.*\b(?:legendary servers|solo instance|quest log|skill bar|'
                   r'your inventory|epic quest|crafting panel|right-click|click on)\b', re.I)
NEGATED = {'not', 'no', 'never', 'without', 'nor', 'neither', 'cannot', 'hardly', 'nothing', 'none'}
# Commas count as words, so that no phrase and no "not" reaches across one.
WORD = re.compile(r"[^\W\d_]+(?:['-][^\W\d_]+)*|[,;:—]")
SHORT = [('’', "'"), ("an't", 'annot'), ("won't", 'will not'), ("Won't", 'Will not'), ("n't", ' not'),
         ("'m ", ' am '), ("'re ", ' are '), ("'ve ", ' have '), ("'ll ", ' will ')]
STEP = .3        # the most a feeling moves between neighbouring pieces
LINGER = .45     # what is left of a feeling one piece later
DRASTIC = .55    # a cry this forceful may break the calm at once, by twice the step


def lexicon():
    """First word -> [(the words after it, what they weigh)], longest phrases first."""
    book = {}
    for weights, phrases in MEANING:
        for phrase in phrases.split('|'):
            *start, last = phrase.split()
            forms = [last]
            if last[-1] == '~':
                last = last[:-1]
                stem = last[:-1] if last[-1] in 'ey' else last
                forms = [last, last+'s', last+'ing', last+'ed', stem+'ing', stem+'ed', stem+'ied', stem+'ies']
            for form in forms:
                words = (*start, form)
                book.setdefault(words[0], {}).setdefault(words[1:], weights)
    return {word: sorted(rest.items(), key=lambda r: -len(r[0])) for word, rest in book.items()}


BOOK = lexicon()


def cues(sentence):
    """Every meaningful phrase as (phrase, weights, force)."""
    for short, full in SHORT:      # "don't" and "do not" are one phrase
        sentence = sentence.replace(short, full)
    words = [m[0] for m in WORD.finditer(sentence)]
    low, i = [w.lower() for w in words], 0
    while i < len(low):
        entries = BOOK.get(low[i], [])
        if i == 0 and len(low) < 5:
            entries = BOOK.get('!'+low[0], [])+entries
        rest, weights = next((e for e in entries if tuple(low[i+1:i+1+len(e[0])]) == e[0]), ((), None))
        if weights and any(weights):
            # "Run!" is a shout, "she may run away" is not.
            force = 1. if '!' in sentence or weights[0] < .5 else .55
            before = low[max(0, i-3):i]
            before = before[max((n+1 for n, w in enumerate(before) if not w[0].isalpha()), default=0):]
            # "The Dead City" and "Shadow" are names, and names carry less.
            if i and not rest and words[i][0].isupper() and not words[i].isupper():
                force *= .3
            elif NEGATED & set(before) and not ('never' in before and {'so', 'such'} & set(before)):
                force *= -.35
            yield ' '.join(words[i:i+1+len(rest)]), weights, force
        i += 1+len(rest)


def read(piece):
    """What the words alone say, and how forceful the loudest cry is."""
    total, cry, count = [0., 0., 0., 0.], 0., 0
    for sentence, _ in sentences(piece):
        if ASIDE.match(sentence):
            continue
        felt, size = [0., 0., 0., 0.], sentence.count(' ')+1
        for _, weights, force in cues(sentence):
            felt = [f+force*w for f, w in zip(felt, weights)]
            cry = max(cry, force*weights[0]*(weights[2] > .5))
        if '!' in sentence:
            felt = [f*1.2 for f in felt]
            felt[0] += .22*(felt[0] > -.2)      # "Alas!" is not cheerful
        elif '?' in sentence:
            felt[0] += .06
        if '..' in sentence or '…' in sentence:
            felt[0] -= .08
            felt[2] += .06
        # Short sentences are blurted out in danger, long ones are laid out calmly.
        felt[0] += .12*(size < 6 and felt[2] > .2)-.05*(size > 30)
        total = [t+f for t, f in zip(total, felt)]
        count += size
    thin = (18/max(18, count))**.5      # one word does not colour a whole speech
    return [t*thin/(1+(t*thin)**2)**.5 for t in total], cry


def arc(pieces, temper=Temper(), before=None):
    """One Feeling per piece, for strings or for what groups() gives. `before` is the last
    Feeling of what the same person said just before, so that the next page goes on from there."""
    texts = [p if isinstance(p, str) else p[0] for p in pieces]
    felt = [read(t) for t in texts]
    own = [[temper.show*x for x in values] for values, _ in felt]
    # Where the whole speech is heading. A speaker knows that from the first word.
    whole = sum(map(len, texts)) or 1
    heading = [sum(len(t)*o[n] for t, o in zip(texts, own))/whole for n in range(4)]
    mood = None if before is None else [b-c for b, c in zip(before, temper.base)]
    result = []
    for i, now in enumerate(own):
        want = [.62*a+.17*b+.21*c for a, b, c in zip(now, own[min(i+1, len(own)-1)], heading)]
        if mood is not None:
            step = STEP*(2 if felt[i][1] > DRASTIC else 1)
            want = [m+max(-step, min(step, w+LINGER*m-m)) for w, m in zip(want, mood)]
        mood = [max(low-b, min(1-b, w)) for low, b, w in zip((-1, -1, 0, 0), temper.base, want)]
        result.append(Feeling(*(round(b+m, 3) for b, m in zip(temper.base, mood))))
    return result


# energy, warmth, tension, hush at rest, then how openly feelings show, speed, rests
PLAIN = (0, 0, 0, 0, 1., 1., 1.)
PEOPLES = {
    'Dwarf': (.12, .05, 0, 0, 1.12, .985, .9),       # blunt and hearty
    'Elf': (-.12, .08, 0, .03, .8, .95, 1.14),       # calm and measured
    'Hobbit': (.14, .2, 0, 0, 1.18, 1.05, .88),      # cheerful and quick
    'Ranger': (-.06, -.03, .05, .06, .72, .985, 1.06),
    'Rider': (.1, 0, 0, 0, .98, .985, 1.),
    'Orc': (.18, -.35, .05, 0, 1.15, 1.04, .84),
    'Ent': (-.28, .1, 0, 0, .7, .85, 1.45),
    'Wizard': (-.05, .05, 0, .03, 1.2, .95, 1.15),   # deliberate, then suddenly roused
    'Narrator': (-.02, .05, 0, .02, .7, .98, 1.06),
}
ROLES = [(re.compile(r'\b(?:'+names+r')\b'), traits) for names, traits in [
    ('captain|commander|chief|chieftain|marshal|sergeant|lieutenant|thane|reeve|warlord|king|prince', (.07, -.05, 0, 0, .95, 1., .95)),
    ('lord|lady|queen|princess|steward|master|councillor|ambassador', (-.03, 0, 0, 0, .9, .98, 1.06)),
    ('healer|herbalist|nurse|midwife|mother|grandmother', (-.07, .15, 0, .04, 1., .97, 1.05)),
    ('innkeeper|barkeep|brewer|baker|cook|minstrel|singer|bard|merchant|trader|vendor|peddler|farmer', (.08, .1, 0, 0, 1.1, 1.02, .94)),
    ('elder|old|ancient|grandfather|gaffer|gammer|loremaster|lore-master|scholar|sage', (-.1, .03, 0, 0, .95, .95, 1.12)),
    ('guard|guardsman|watchman|sentry|sentinel|warden|scout|soldier|hunter|bounder|shirriff|keeper', (-.02, -.06, .04, 0, .85, 1., .97)),
    ('child|boy|girl|lad|lass|young|little|apprentice|squire', (.16, .1, 0, 0, 1.2, 1.05, .9)),
    ('wounded|injured|dying|sick|weary|lost|prisoner|captive|slave|thrall|ghost|shade|spirit|wraith', (-.2, 0, .1, .1, .95, .95, 1.15))]]
REGISTERS = {
    'Bright': (.1, .08, 0, 0, 1.1, 1.025, .93), 'Gentle': (-.08, .14, 0, .05, .95, .98, 1.05),
    'Grave': (-.1, -.04, .03, 0, .85, .965, 1.1), 'Commanding': (.1, -.06, 0, 0, 1., 1., .94),
    'Weathered': (-.08, 0, 0, 0, .95, .97, 1.08),
}


def bend(x, low, high):
    """Near the limits people draw together, but two slow speakers still differ."""
    edge = high if x > 0 else -low
    return round(edge*math.tanh(x/edge), 3)


def temper(name, people='Any', register='Balanced', gender='Any'):
    """A lasting personality. Only the name, people and trade shape it. `gender` is accepted
    because every caller knows it, but women and men are not acted differently."""
    key = ' '.join(unicodedata.normalize('NFKC', name or '').replace('’', "'").casefold().split())
    traits = [PEOPLES.get(people if key else 'Narrator', PLAIN), REGISTERS.get(register, PLAIN)]
    traits += [role for names, role in ROLES if names.search(key)][:2]
    energy, warmth, tension, hush = (sum(t[n] for t in traits) for n in range(4))
    show, speed, rest = (math.prod(t[n] for t in traits) for n in (4, 5, 6))
    # Two bakers are not the same baker: from -1 to 1 in five respects, and wider among Men.
    raw = hashlib.sha256((key+'/temper').encode()).digest()
    wide = 0. if not key else 1. if people in PEOPLES else 1.35
    own = [wide*(int.from_bytes(raw[n:n+4], 'big')/2**31-1) for n in range(0, 20, 4)]
    return Temper(Feeling(bend(energy+.1*own[0], -.45, .45), bend(warmth+.03+.1*own[1], -.5, .45),
                          bend(tension, -1, .25), bend(hush, -1, .25)),
                  1+bend(show*(1+.16*own[2])-1, -.5, .5), 1+bend(speed*(1+.03*own[3])-1, -.1, .1),
                  1+bend(rest*(1+.09*own[4])-1, -.2, .3))
