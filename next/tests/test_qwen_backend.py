from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import MagicMock, patch
from casting_catalog import choose_profile
from qwen_backend import QwenBackend, DESIGN_MODEL, CLONE_MODEL

class BackendTest(TestCase):
    def test_reference_is_not_regenerated_and_prompt_is_reused(self):
        with TemporaryDirectory() as directory:
            backend = QwenBackend(directory)
            design, clone = MagicMock(), MagicMock()
            design.generate_voice_design.return_value = ([[.1]], 24000)
            clone.create_voice_clone_prompt.return_value = object()
            clone.generate_voice_clone.return_value = ([[.2]], 24000)
            def model(model_id):
                return design if model_id == DESIGN_MODEL else clone
            def save(path, audio, sr):
                Path(path).write_bytes(b"R" * 100)
            with patch.object(backend, "get_model", side_effect=model), patch("qwen_backend.write_wave", side_effect=save):
                profile = choose_profile("Dwarf Guard", "male")
                a = backend.prepare_reference(profile)
                b = backend.prepare_reference(profile)
                self.assertEqual(a, b)
                design.generate_voice_design.assert_called_once()
                backend.render(profile, "First line.", Path(directory) / "a.wav", a)
                backend.render(profile, "Second line.", Path(directory) / "b.wav", a)
                clone.create_voice_clone_prompt.assert_called_once()
                self.assertEqual(clone.generate_voice_clone.call_count, 2)
