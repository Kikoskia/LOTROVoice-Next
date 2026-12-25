"""Studio tests run without a GPU, model downloads or a Windows audio device."""
import tempfile
from pathlib import Path
import threading
import unittest
from unittest.mock import Mock
import wave

import direction as d
from dialogue import Pipeline
from ensemble import remember
from studio import Studio
from studio_benchmark import SCENES, LINE
from voice import Engine


class Casting(unittest.TestCase):
    def test_same_actor_for_alias(self):
        prefs = {}
        sid,_,_ = remember('Strider',prefs)
        actor = d.profile('Strider',sid,prefs,True)
        self.assertEqual(actor['role'],'Ranger')
        self.assertEqual(d.profile('Aragorn',sid,prefs),actor)
        self.assertFalse(d.enabled('Saved only',actor))
        self.assertTrue(d.enabled('All dialogue',{}))
        self.assertTrue(d.enabled('Saved only',dict(actor,manual=True)))
        self.assertFalse(d.enabled('Standard',dict(actor,manual=True)))

    def test_fair_use(self):
        for sid,pool in ((1,d.HIGH),(26,d.LOW)):
            prefs = {}
            picks = [d.profile('NPC '+str(i),sid,prefs,True)['actor'] for i in range(len(pool))]
            self.assertEqual(set(picks),set(pool))
            self.assertNotIn(d.profile('Another',sid,prefs)['actor'],picks[-3:])

    def test_auditions(self):
        for actor,role,mode,line in SCENES:
            profile = dict(actor=actor,role=role,mode=mode,note='Lean into the final word.')
            job, = list(d.plan(line,profile,1.,'Balanced',1.))
            self.assertEqual(job['text'],line)
            self.assertIn(d.MOODS[mode],job['instruction'])
            self.assertIn(d.REGIONS[role],job['instruction'])
            self.assertIn('Lean into',job['instruction'])
            self.assertIn(actor,d.ACTORS)
            alt, = list(d.plan(line,dict(profile,variation=1),1.,'Balanced',1.))
            self.assertNotEqual(job['seed'],alt['seed'])

    def test_emotional_turn(self):
        self.assertEqual(list(d.beats('Hush! Someone is near. Run!','Follow dialogue')),
                         [('Hush! Someone is near.','Hushed'),('Run!','Urgent')])
        self.assertEqual(d.detect('I run a small shop.'),'Natural')
        self.assertEqual(d.detect('How dare you?'),'Angry')
        self.assertEqual(d.detect('You are safe at last.'),'Relieved')
        self.assertEqual(d.detect('I fear the worst.'),'Afraid')
        self.assertTrue(all(len(t)<=190 for t,_ in d.beats('a'*450,'Natural')))

    def test_worker_cache(self):
        with tempfile.TemporaryDirectory() as tmp:
            s = Studio(Engine(Path(tmp)),self.fail)
            def render(job,cancelled):
                with wave.open(job['output'],'wb') as f:
                    f.setparams((1,2,24000,0,'NONE',''))
                    f.writeframes(bytes(8000))
            s.request = Mock(side_effect=render)
            job = next(d.plan(LINE,d.profile('',26,{}),1.,'Balanced',1.))
            a = s.make(job,lambda:False)
            self.assertEqual(a,s.make(job,lambda:False))
            self.assertTrue(s.last_stats['cached'])
            self.assertNotEqual(a,s.make(dict(job,seed=12),lambda:False))
            a.write_bytes(b'bad')
            s.make(job,lambda:False)
            self.assertEqual(s.request.call_count,3)

    def test_routing_and_stop(self):
        calls,errors = [],[]
        busy,done,finish = threading.Event(),threading.Event(),threading.Event()
        def fake(job,cancelled):
            busy.set()
            finish.wait(3)
            if cancelled():
                raise InterruptedError()
            return job['mood']
        def play(path,actor,*args):
            calls.append((path,actor))
            done.set()
        pipeline = Pipeline(None,play,errors.append,Mock(make=fake))
        profile = d.profile('',26,{})
        pipeline.submit('Hurry!',26,1.,role=profile)
        self.assertTrue(busy.wait(2))
        pipeline.stop()
        finish.set()
        pipeline.submit('Welcome!',26,1.,role=profile)
        self.assertTrue(done.wait(2))
        self.assertEqual(calls,[('Warm','Ryan')])
        self.assertFalse(errors)
