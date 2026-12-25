from dataclasses import replace
import json
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch

from dialogue import Pipeline
from health import Monitor
from test_learning import panel
from vision import Stable, Memory, detect, continuation


class HealthTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name)
        self.clock = 100
        self.monitor = Monitor(self.folder,lambda:self.clock)
        self.scene = detect(panel(),(1600,900))
        self.path = self.folder/'layouts-v1.json'

    def test_no_heartbeat_until_opt_in(self):
        self.monitor.flush(True)
        self.assertFalse(self.monitor.path.exists())

    def test_stall_and_recovery(self):
        m = self.monitor
        m.start(0)
        self.clock += 80
        self.assertFalse(m.warning())
        m.set_state('scanning')
        self.clock += 14
        m.flush()
        self.assertIn('stalled',m.warning())
        m.observed('controls',.141,140)
        self.assertFalse(m.warning())
        for _ in range(3):
            m.observed('error',.2,0)
        self.assertIn('errors',m.warning())
        m.set_state('paused')
        self.clock += 90
        self.assertFalse(m.warning())
        m.finish()
        report = json.loads(m.path.read_text())
        self.assertEqual(report['state'],'ended')
        self.assertEqual(report['scan_median_ms'],141)
        self.assertEqual(report['counts']['error'],3)
        self.assertNotIn('lantern',str(report))

    def test_unchanged_frames(self):
        m = self.monitor
        m.start(0)
        m.set_state('scanning')
        for _ in range(12):
            m.observed('empty',.12,0)
        self.assertIn('No text',m.warning())
        m.observed('reference',.12,46)
        m.observed('unchanged',.01,0)
        self.assertEqual(m.counts['ocr'],13)
        self.assertEqual(m.counts['scans'],14)
        self.assertFalse(m.warning())

    def test_failed_write_keeps_last_good_sample(self):
        memory = Memory(self.path)
        self.assertTrue(memory.add(self.scene))
        with patch('health.os.replace',side_effect=OSError):
            with self.assertRaises(OSError):
                memory.add(self.scene,'ignore',0)
        self.assertEqual(memory.items,Memory(self.path).items)
        self.assertEqual(memory.items[0]['label'],'quest')
        self.assertEqual(len(list(self.folder.iterdir())),1)

    def test_invalid_data_stays_untouched(self):
        for bad in ['{}','[null]','[{"layout":{}}]','[1]','[']:
            self.path.write_text(bad)
            with self.assertRaises(ValueError):
                Memory(self.path)
            self.assertEqual(self.path.read_text(),bad)

    def test_rounding_noise_and_real_layout_changes(self):
        memory = Memory(self.path)
        self.assertTrue(memory.add(self.scene))
        self.assertFalse(memory.add(detect(panel(217),(1600,900))))
        self.assertTrue(memory.add(detect(panel(595),(1600,900))))
        self.assertEqual(len(Memory(self.path).items),2)

    def test_scroll(self):
        shared = 'Walk with me down the path to the shore.'
        a = replace(self.scene,text='Be quick! '+shared)
        b = replace(a,text=shared+' We can wait there.')
        self.assertEqual(continuation(a,b),'We can wait there.')
        self.assertEqual(continuation(a,replace(b,npc='Ruth')),b.text)
        self.assertEqual(continuation(a,replace(b,npc='')),b.text)

    def test_repeat_after_flicker(self):
        t = Stable()
        t.accepted(self.scene,10)
        t.update(None)
        t.update(None)
        self.assertFalse(t.update(self.scene,now=13)[1])
        self.assertTrue(t.update(self.scene,manual=True,now=13)[1])
        self.assertTrue(t.update(self.scene,now=20)[1])

    def test_job_is_observed_once_even_with_multiple_segments(self):
        done = threading.Event()
        callbacks = []
        pieces = []
        class Voice:
            def make(self,text,*_):
                return text
        def play(path,*args,on_play=None):
            if on_play:
                on_play()
            pieces.append(path)
            if len(pieces)>1:
                done.set()
        pipe = Pipeline(Voice(),play,print)
        self.assertTrue(pipe.submit('Keep walking down the lane. '*10,2,1.,
                                    on_play=lambda:callbacks.append(True)))
        self.assertTrue(done.wait(2))
        self.assertEqual(callbacks,[True])

    def test_visible_name_overrides_stale_target(self):
        self.assertEqual(detect(panel(),(1600,900),target='Previous Target').npc,'Mirabel')
