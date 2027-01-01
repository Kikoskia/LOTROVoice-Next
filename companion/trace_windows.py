"""Temporary: one recognition, step by step."""
import statistics, sys, time
import smoke, core, watcher, quest_panel, screen
T = time.perf_counter; marks = []
def wrap(o, n, label):
    f = getattr(o, n)
    def g(*a, **k):
        t = T(); r = f(*a, **k); marks.append((t, T(), label)); return r
    setattr(o, n, g)
p = smoke.Play(); c = p.core
for o, n, l in ((screen.Camera, 'grab', 'grab'), (quest_panel, 'capped', 'capped'), (quest_panel, 'locate', 'locate'), (quest_panel, 'prepare', 'prepare'), (screen.Reader, 'words', 'OCR'),
                (quest_panel, 'extract', 'extract with library'), (c.library, 'match', '   library'), (c, 'request', 'request'), (c.narrator, 'say', 'say'), (c.player, 'add', 'player.add')): wrap(o, n, l)
ev = c.event
def event(k, v=None): marks.append((T(), T(), 'EVENT '+k)); return ev(k, v)
c.watcher.notify = event
c.start(); p.pump(lambda: c.voices_ready and c.library.ready and c.step is None, 400, 'x'); p.start(smoke.Window()); p.pump(lambda: c.status()[0] == 'listening', 9, 'l'); p.rest(1)
total = []
for seed in range(5, 13):
    c.watcher.heard.items.clear()
    for i, (text, npc) in enumerate(smoke.chain(c.library, seed=seed)):
        marks.clear(); o = p.game.quest(text); w = p.hear(o, text); m = sorted(x for x in marks if x[1] > o-.02 and x[0] < o+w)
        done = next(a for a, _, l in m if l == 'EVENT dialogue'); first = max([a for a, _, l in m if l == 'grab' and a < done and False] or [o])
        p.pump(lambda: not c.narrator.later and not c.narrator.guessing, 90, 'ahead')
        if i: total.append((round(1000*(done-o)), round(1000*w)))
        if i == 1: print(f'--- {len(text)} characters, heard at {1000*w:.0f}'); [print(f'{1000*(a-o):7.1f} {1000*(b-a):6.1f}  {l}') for a, b, l in m if a < done+.03]
        c.stop(); p.rest(.4); p.game.clear(); p.rest(.4)
print('recognised / heard after, ms', total, 'median', statistics.median(a for a, _ in total), statistics.median(b for _, b in total)); c.stop(); p.close()
