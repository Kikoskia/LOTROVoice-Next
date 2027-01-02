"""The director: what a take sounds like, which one follows on best, and how long a speaker rests.

The voices make a passage afresh every time, like an actor asked for another take. They are
so fast that several takes can be made while the passage before is still being heard. The one
that carries on from there is kept. So a feeling lasts from one passage to the next, and
nothing has to be bent into shape afterwards.
"""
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


def rests(x, longest):
    """Shorten what is longer than a speaker would rest. Long rests stay a little longer than the others.

    Cuts lie in the middle of silence and are faded over, so they cannot be heard.
    """
    out, at, n = [], 0, 120
    for a, b in runs(quiet(x)) if len(x) > 2*HOP else ():
        ms = (b-a)*10
        if ms <= longest or a == 0:
            continue
        cut = int((ms-longest)*.8/10)*HOP
        middle = (a+b)//2*HOP
        left, right = middle-cut//2, middle+cut-cut//2
        part, after = x[at:left].copy(), x[right-n:right]
        if len(part) < n or len(after) < n:
            continue
        fade = np.linspace(0, 1, n, dtype=np.float32)
        part[-n:] = part[-n:]*(1-fade)+after*fade
        out.append(part)
        at = right
    return np.concatenate([*out, x[at:]]) if out else x


class Flow:
    """The same for sound that is heard while it is made: no silence before it or after it, and no long rest within."""
    def __init__(self, longest, loudness):
        self.longest = longest//10
        self.floor = max(.0025, .03*10**(loudness/20))
        self.rest = None            # Silent moments in a row. None before the first sound.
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
                if self.rest is None:
                    self.held = self.held[-SOFT:]
                continue
            if len(self.held):
                out.append(self.settle())
            self.rest = 0
            out.append(moment)
        return np.concatenate(out) if out else x[:0]

    def finish(self):
        """The soft end of the last word."""
        return self.held[:SOFT].ravel() if self.rest is not None else self.held[:0].ravel()

    def settle(self):
        """The rest that was held back, no longer than a speaker would take."""
        held, self.held = self.held, self.held[:0]
        extra = int((len(held)-self.longest)*.8) if self.rest is not None else 0
        if extra <= 0 or len(held)-extra < 2:
            return held.ravel()
        left = (len(held)-extra)//2
        part, after = held[:left+1].copy(), held[left+extra+1:]
        fade = np.linspace(0, 1, HOP, dtype=np.float32)
        part[-1] = part[-1]*(1-fade)+held[left+extra]*fade
        return np.concatenate((part, after)).ravel()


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
    drift = None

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


def strain(take, home, before=None, energy=0., seconds=None):
    """How badly a take follows.

    home: the usual pitch of this voice. before: the Sound of the passage it follows.
    energy: from -1, tired, to 1, roused. seconds: how long it should be.
    """
    cost = .5*abs(take.middle-home-1.2*energy)+.12*abs(take.span-8-3*energy)
    if before:
        # A new sentence starts a little above the end of the last one. More than that is a jump.
        cost += max(0., abs(take.start-before.end-1.5)-2.)+.3*abs(take.middle-before.middle)
        if before.drift is not None:    # Otherwise its level is that of the finished sound.
            cost += .15*max(0., abs(take.level-before.level)-1.5)
    if seconds:
        cost += 3*abs(np.log(max(.1, take.seconds)/seconds))
    return cost
