"""Makes finished speech deeper or lighter without changing its pace.

The expressive voice cannot be told how deep to speak. So its sound is stretched
first and then played back faster or slower by the same amount. Both steps work on
a stream, piece by piece, while the rest is still being generated.
"""
import numpy as np

HOP = 360           # 15 ms at 24 kHz. Pieces are twice as long and overlap by half.
REACH = 240         # How far to look for a seamless continuation. More than one cycle of a deep voice.
TAPS = 12           # Neighbours on each side that shape one new sample.
PHASES = 256        # Positions between two samples that are told apart.
ZERO = np.zeros(1)
FADE = np.hanning(2*HOP+1)[:2*HOP].astype(np.float32)


class Depth:
    """One continuous take. push() returns what is ready, finish() the rest."""
    def __init__(self, semitones):
        self.ratio = 2**(semitones/12)
        self.idle = abs(semitones) < .05
        self.odd = b''
        self.x = np.zeros(REACH, np.float32)        # Input not used up yet, and where it begins.
        self.start = -REACH
        self.place, self.last = 0., None            # Next piece to take, and the one taken before.
        self.tail = np.zeros(HOP, np.float32)
        self.s = np.zeros(TAPS, np.float32)         # Stretched sound, waiting to be resampled.
        self.at = float(TAPS)
        self.taken = self.given = 0
        # The weights of the neighbours, for every position between two samples.
        cut = min(1., 1/self.ratio)
        away = np.arange(1-TAPS, TAPS+1)-np.arange(PHASES+1)[:, None]/PHASES
        self.kernel = (cut*np.sinc(cut*away)*(.5+.5*np.cos(np.pi*np.clip(away/TAPS, -1, 1)))).astype(np.float32)

    def push(self, pcm, final=False):
        if self.idle:
            return pcm
        pcm = self.odd+pcm
        self.odd = pcm[len(pcm)//2*2:]
        new = np.frombuffer(pcm[:len(pcm)//2*2], '<i2').astype(np.float32)
        self.taken += len(new)
        self.x = np.concatenate((self.x, new, np.zeros(3*HOP+2*REACH, np.float32) if final else new[:0]))
        self.stretch()
        y = self.resample(final)
        if final:       # Exactly as long as it came in.
            y = y[:max(0, self.taken-self.given)]
        self.given += len(y)
        return np.clip(y, -32767, 32767).astype('<i2').tobytes()

    def finish(self):
        return self.push(b'', True)

    def stretch(self):
        x, out = self.x, [self.s]
        while True:
            at = round(self.place)-self.start
            if at+REACH+2*HOP > len(x):
                break
            if self.last is not None:
                natural = x[self.last+HOP-self.start:][:HOP]
                near = x[at-REACH:at+REACH+HOP]
                match = np.correlate(near, natural, 'valid')
                power = np.cumsum(np.concatenate((ZERO, near.astype(np.float64)**2)))
                at += int((match/np.sqrt(power[HOP:]-power[:-HOP]+1e3)).argmax())-REACH
            piece = x[at:at+2*HOP]*FADE
            out.append(self.tail+piece[:HOP])
            self.tail = piece[HOP:]
            self.last = at+self.start
            self.place += HOP/self.ratio
        self.s = np.concatenate(out)
        # Keep what the next piece may still look at.
        keep = min(round(self.place)-REACH, self.last if self.last is not None else 0)-self.start
        if keep > 0:
            self.x, self.start = x[keep:], self.start+keep

    def resample(self, final):
        s = np.concatenate((self.s, np.zeros(2*TAPS, np.float32))) if final else self.s
        count = int((len(s)-TAPS-1-self.at)/self.ratio)
        if count <= 0:
            return s[:0]
        where = self.at+self.ratio*np.arange(count)
        base = where.astype(np.int64)
        around = np.lib.stride_tricks.sliding_window_view(s, 2*TAPS)[base+1-TAPS]
        y = np.einsum('ij,ij->i', around, self.kernel[np.rint((where-base)*PHASES).astype(np.int64)])
        self.at += self.ratio*count
        used = int(self.at)-TAPS
        self.s, self.at = s[used:], self.at-used
        return y


def shifted(pcm, semitones):
    """A whole take at once."""
    shape = Depth(semitones)
    return shape.push(pcm)+shape.finish()
