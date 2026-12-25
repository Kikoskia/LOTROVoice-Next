import unittest
from dialogue_queue import DialogueQueue


class DialogueTests(unittest.TestCase):
    def test_dedupe_pending_and_recent(self):
        q = DialogueQueue()
        self.assertTrue(q.add("Guard", "male", "Hello there."))
        self.assertFalse(q.add(" guard ".strip(), "male", "HELLO THERE."))
        job = q.get()
        q.complete(job, True)
        self.assertFalse(q.add("Guard", "male", "Hello there."))

    def test_same_text_different_speakers(self):
        q = DialogueQueue()
        self.assertTrue(q.add("A", "male", "Hello."))
        self.assertTrue(q.add("B", "female", "Hello."))
        for _ in range(2):
            q.complete(q.get(), True)

    def test_cancellation_discards_waiting_and_inflight(self):
        q = DialogueQueue()
        q.add("A", "male", "One.")
        first = q.get()
        q.add("A", "male", "Two.")
        q.cancel()
        self.assertFalse(q.current(first))
        q.complete(first, False)
        self.assertTrue(q.add("A", "male", "One."))
        new = q.get()
        self.assertTrue(q.current(new))
        q.complete(new, True)

    def test_overflow_keeps_newest(self):
        q = DialogueQueue(capacity=2)
        for text in ["One", "Two", "Three"]:
            q.add("A", "male", text)
        second = q.get()
        third = q.get()
        self.assertEqual([second.text, third.text], ["Two", "Three"])
        q.complete(second, True)
        q.complete(third, True)
