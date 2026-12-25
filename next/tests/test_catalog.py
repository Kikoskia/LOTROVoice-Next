import unittest
from dataclasses import replace
from casting_catalog import CATALOG, choose_profile
from qwen_backend import reference_key

class CatalogTest(unittest.TestCase):
    def test_unique(self):
        self.assertGreaterEqual(len(CATALOG), 25)
        self.assertEqual(len(CATALOG), len(set(CATALOG)))

    def test_stable(self):
        self.assertEqual(choose_profile("Road Watcher", "male"), choose_profile("road watcher", "male"))

    def test_race(self):
        self.assertEqual(choose_profile("Orc Guard", "male").lineage, "orc")
        self.assertEqual(choose_profile("Elf Sentinel", "female").lineage, "elf")

    def test_overrides(self):
        self.assertEqual(choose_profile("An NPC", "male", {"an npc":{"profile":"elf.female.grove_keeper"}}).id,
                         "elf.female.grove_keeper")

    def test_unknown(self):
        self.assertEqual(choose_profile("?", "unknown").gender, "unknown")

    def test_invalid_override(self):
        with self.assertRaises(ValueError):
            choose_profile("Example", "male", {"example":{"profile":"not-a-voice"}})

    def test_reference_invalidation(self):
        p = choose_profile("Dwarf guard", "male")
        self.assertNotEqual(reference_key(p), reference_key(replace(p, description="Different voice")))

if __name__ == "__main__":
    unittest.main()
