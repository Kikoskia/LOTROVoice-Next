"""The director: what a take sounds like, which one follows on best, and how long a speaker rests.

The voices make a passage afresh every time, like an actor asked for another take. They are
so fast that several takes can be made while the passage before is still being heard. The one
that carries on from there is kept. So a feeling lasts from one passage to the next, and
nothing has to be bent into shape afterwards.
"""
import re

import numpy as np

RATE, HOP = 24000, 240      # 10 ms
SOFT = 7                    # Moments around the sound that are kept, because words begin and end softly.
LOUD = -20.                 # Decibels at which everybody speaks when calm.


def levels(x):
    return np.sqrt((x[:len(x)//HOP*HOP].reshape(-1, HOP)**2).mean(1)+1e-12)


def quiet(x):
    e = levels(x)
    return e < max(.0025, .03*np.percentile(e, 95))


def runs(flags):
    ends = np.flatnonzero(np.diff(np.r_[False, flags, False]))
    return list(zip(ends[::2], ends[1::2]))


def trim(x):
    """Without the silence around it."""
    if len(x) < 2*HOP:
        return x
    sound = np.flatnonzero(~quiet(x))
    return x[max(0, sound[0]-SOFT)*HOP:(sound[-1]+SOFT)*HOP] if len(sound) else x


# How long a reader rests at a mark, as a share of the rest between two sentences.
SHARES = (('...', 1.2), ('.', 1.), ('!', 1.), ('?', 1.), (';', .7), (':', .7), ('—', .65), ('-', .65), (',', .42))
SPEED = 15.         # Letters per second of sound. Everybody's own is learned from what they have said.


class Phrasing:
    """Where a text wants rests, and which rest of a take belongs to which mark.

    The voices rest nearly as long at a comma as between sentences, and now and then where no mark is.
    """
    def __init__(self, text, rest):
        self.marks, self.letters, self.rest = [], 0, rest       # A mark: the letters before it, and how long to rest there.
        words = re.sub(r'(—|(?<=\s)-(?=\s))', r' \1 ', text).split()
        for n, word in enumerate(words):
            self.letters += sum(4 if c.isdigit() else c.isalnum() for c in word)
            end = word.rstrip('\'")]’”')
            share = next((share for mark, share in SHARES if end.endswith(mark)), 0)
            if share and n < len(words)-1 and end not in ('Mr.', 'Mrs.', 'Dr.', 'St.'):
                if self.marks and self.marks[-1][0] == self.letters:
                    share = max(share, self.marks.pop()[1]/rest)
                self.marks.append((self.letters, share*rest))

    def match(self, found):
        """found: (letters before it, milliseconds) of each rest. Returns the wanted length or None for each, and how wrong it all is."""
        marks, none = self.marks, 1e9
        # The best way to pair them in order. What is left over costs something.
        best = [[(none, None)]*(len(marks)+1) for _ in range(len(found)+1)]
        best[0][0] = 0., None
        for i in range(len(found)+1):
            for j in range(len(marks)+1):
                cost = best[i][j][0]
                if i < len(found):
                    step = cost+min(2., max(0., found[i][1]-80)/150)
                    if step < best[i+1][j][0]:
                        best[i+1][j] = step, 'rest'
                if j < len(marks):
                    step = cost+(1.5 if marks[j][1] >= .9*self.rest else .3)
                    if step < best[i][j+1][0]:
                        best[i][j+1] = step, 'mark'
                if i < len(found) and j < len(marks):
                    step = cost+abs(found[i][0]-marks[j][0])/9
                    if step < best[i+1][j+1][0]:
                        best[i+1][j+1] = step, 'both'
        goals, i, j = [None]*len(found), len(found), len(marks)
        while i or j:
            way = best[i][j][1]
            i, j = i-(way != 'mark'), j-(way != 'rest')
            if way == 'both':
                goals[i] = marks[j][1]
        return goals, best[-1][-1][0]

    def length(self, ms, goal):
        """How long a rest becomes. None as a goal means that nobody would rest there."""
        if goal is None:
            return min(ms, 110)
        if ms > goal:
            return goal+.2*(ms-goal)
        return max(ms, .75*goal) if goal >= .9*self.rest else ms


def resized(rest, ms):
    """A silence of another length. It is changed in its middle and faded over, so that cannot be heard."""
    have, want = len(rest), round(ms*RATE/1000)
    n = min(120, have//4, want//4)
    if abs(have-want) < HOP or n < 8:
        return rest
    keep = want-want//2
    left, right = rest[:min(keep, have//2)].copy(), rest[max(have-want//2, have-have//2):].copy()
    fade = np.linspace(0, 1, n, dtype=np.float32)
    left[-n:] *= 1-fade
    right[:n] *= fade
    return np.concatenate((left, np.zeros(max(0, want-len(left)-len(right)), np.float32), right))


def phrased(x, phrasing):
    """A finished take with rests as long as its marks ask for, how wrong they were, and its letters per second of sound."""
    still = quiet(x) if len(x) > 2*HOP else np.zeros(0, bool)
    sound = max(1, int((~still).sum()))
    spoken = np.cumsum(~still)/sound*phrasing.letters
    found = [(a, b) for a, b in runs(still) if b-a >= 9 and a and b < len(still)]
    goals, wrong = phrasing.match([(spoken[a], (b-a)*10) for a, b in found])
    out, at = [], 0
    for (a, b), goal in zip(found, goals):
        out += [x[at:a*HOP], resized(x[a*HOP:b*HOP], phrasing.length((b-a)*10, goal))]
        at = b*HOP
    return np.concatenate([*out, x[at:]]), wrong, phrasing.letters/sound*100


class Flow:
    """The same for sound that is heard while it is made. Nor is there silence before it or after it."""
    def __init__(self, phrasing, loudness, speed=SPEED):
        self.phrasing, self.speed = phrasing, speed
        self.marks = list(phrasing.marks)
        self.floor = max(.0025, .03*10**(loudness/20))
        self.begun, self.sound = False, 0       # Moments with sound so far.
        self.held = np.zeros((0, HOP), np.float32)
        self.odd = np.zeros(0, np.float32)

    def push(self, x):
        x = np.concatenate((self.odd, x))
        whole = len(x)//HOP*HOP
        self.odd, out = x[whole:], []
        for moment in x[:whole].reshape(-1, HOP):
            if np.sqrt((moment**2).mean()) < self.floor:
                # Keep it until we know whether anything follows.
                self.held = np.concatenate((self.held, moment[None]))
                if not self.begun:
                    self.held = self.held[-SOFT:]
                continue
            if len(self.held):
                out.append(self.settle())
            self.begun, self.sound = True, self.sound+1
            out.append(moment)
        return np.concatenate(out) if out else x[:0]

    def finish(self):
        """The soft end of the last word."""
        return self.held[:SOFT].ravel() if self.begun else self.held[:0].ravel()

    def settle(self):
        """The rest that was held back, as long as a reader would take."""
        held, self.held = self.held.ravel(), self.held[:0]
        ms = len(held)//HOP*10
        if not self.begun or ms < 90:
            return held
        # How far the text has come is a guess here, so look for the mark that fits best around that place.
        at = self.sound/100*self.speed
        # A mark is rarely passed over, and the length of the rest hardly tells: the voices rest nearly as long at a comma.
        near = [(abs(letters-at)+3*n, n) for n, (letters, _) in enumerate(self.marks) if abs(letters-at) < 10+.25*at]
        if not near:
            return resized(held, self.phrasing.length(ms, None if ms < 250 else .42*self.phrasing.rest))
        n = min(near)[1]
        letters, goal = self.marks[n]
        self.marks = self.marks[n+1:]
        self.speed += .5*(letters/self.sound*100-self.speed)      # Now it is known how fast this one speaks.
        return resized(held, self.phrasing.length(ms, goal))


class Fader:
    """Brings sound that is heard while it is made to the wanted loudness.

    Some voices are 3 dB louder in one take than in the next, which shows only as they speak. So it
    begins with what is usual and follows what it hears, too slowly to be noticed.
    """
    SLEW = 2.5      # Decibels per second at most.

    def __init__(self, usual, level=0.):
        self.usual, self.level = usual, level
        self.moments = np.zeros(0)
        self.gain = None            # In decibels.

    def push(self, x):
        self.moments = np.concatenate((self.moments, levels(x)))
        loud = self.moments[self.moments > max(.0025, .05*self.moments.max(initial=0))]
        trust = min(.95, .4+len(loud)/250)      # After a second and a half of sound.
        heard = 20*np.log10(np.sqrt((loud**2).mean())) if len(loud) > 20 else self.usual
        goal = LOUD+self.level-self.usual-trust*max(-7., min(7., heard-self.usual))
        last = goal if self.gain is None else self.gain
        step = self.SLEW*len(x)/RATE
        self.gain = max(last-step, min(last+step, goal))
        return x*10**(np.linspace(last, self.gain, len(x), dtype=np.float32)/20)


def melody(x, home=None):
    """Pitch of the voiced moments in semitones above 100 Hz. Good enough to compare takes of one voice.

    home: the usual pitch of the voice. Nobody strays an octave from it, but a guess at a deep voice does.
    """
    y, rate = x[::3], RATE//3
    size, hop = int(.04*rate), int(.02*rate)
    count = (len(y)-size)//hop
    if count < 3:
        return np.zeros(0)
    frames = np.lib.stride_tricks.sliding_window_view(y, size)[::hop][:count]*np.hanning(size)
    likeness = np.fft.irfft(np.abs(np.fft.rfft(frames, 2*size))**2)[:, :size]
    likeness /= likeness[:, :1]+1e-9
    low, high = (rate//400, rate//60) if home is None else (round(rate/100/2**((home+away)/12)) for away in (11, -10))
    part = likeness[:, low:high]
    loud = np.sqrt((frames**2).mean(1))
    voiced = (part.max(1) > .45) & (loud > .15*loud.max())
    return 12*np.log2(rate/(part.argmax(1)[voiced]+low)/100)


class Sound:
    """What a listener carries over from one passage to the next."""
    drift = speed = None

    def __init__(self, x, home=None):
        p = melody(x, home)
        n = max(8, len(p)//4)
        self.start, self.end, self.middle = ((float(np.median(q)) for q in (p[:n], p[-n:], p)) if len(p) else (0., 0., 0.))
        self.span = float(np.percentile(p, 90)-np.percentile(p, 10)) if len(p) else 0.
        e = levels(x)
        loud = e[e > .05*e.max()]
        self.level = float(20*np.log10(np.sqrt((loud**2).mean()))) if len(loud) else -60.
        self.seconds = len(x)/RATE


def stray(opening, home, before=None, energy=0.):
    """How far the first second of a take is from where this voice should begin, in semitones, or None when it does not tell."""
    p = melody(opening, home)
    if len(p) < 12:
        return None
    away = abs(float(np.median(p))-home-1-1.2*energy)
    return away+.5*max(0., abs(float(np.median(p[:12]))-before.end-1.5)-2.) if before else away


def strain(take, home, before=None, energy=0., wrong=0.):
    """How badly a take follows.

    home: the usual pitch of this voice. before: the Sound of the passage it follows.
    energy: from -1, tired, to 1, roused. wrong: how badly its rests fit the marks, see Phrasing.match.
    """
    cost = .5*abs(take.middle-home-1.2*energy)+.12*abs(take.span-8-3*energy)
    if before:
        # A new sentence starts a little above the end of the last one. More than that is a jump.
        cost += max(0., abs(take.start-before.end-1.5)-2.)+.3*abs(take.middle-before.middle)
        if before.drift is not None:    # Otherwise its level is that of the finished sound.
            cost += .15*max(0., abs(take.level-before.level)-1.5)
        if take.speed and before.speed:     # Nobody suddenly speaks much faster or slower.
            cost += 5*max(0., abs(np.log(take.speed/before.speed))-.1)
    return cost+.8*wrong
