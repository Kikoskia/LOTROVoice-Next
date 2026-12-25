import unittest
from neural_voices import cast, cache_id, spoken_text

class CastingTest(unittest.TestCase):
    def test_stable(self):
        self.assertEqual(cast("Example Warden", "male"), cast(" example WARDEN ", "male"))
    def test_variety(self):
        self.assertGreater(len({cast(f"NPC {n}", "male").voice for n in range(50)}), 4)
    def test_gender(self):
        self.assertTrue(cast("Test", "female").voice[1] == "f")
    def test_override(self):
        self.assertEqual(cast("Test","unknown",{"test":{"voice":"bf_emma","speed":.95}}).voice,"bf_emma")
    def test_race(self):
        self.assertEqual(cast("Dwarf guard","male").race,"dwarf")
    def test_cache_changes_with_voice(self):
        a = cast("A", "male", {"a":{"voice":"bm_george"}})
        b = cast("A", "male", {"a":{"voice":"bm_lewis"}})
        self.assertNotEqual(cache_id("Hello.",a),cache_id("Hello.",b))
    def test_text(self):
        self.assertEqual(spoken_text(" Wait!  Stay.\n\n Be careful."),"Wait! Stay.\n\nBe careful.")
    def test_invalid_speed(self):
        with self.assertRaises(ValueError):
            cast("A","male",{"a":{"speed":2}})
if __name__ == "__main__":
    unittest.main()

