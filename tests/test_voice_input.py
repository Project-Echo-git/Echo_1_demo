import sys
import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import numpy as np

import classes
import launch
import voice_input


class VoiceInputTests(unittest.TestCase):
    def setUp(self):
        voice_input.load_model.cache_clear()
        self.addCleanup(voice_input.load_model.cache_clear)

    def test_typed_text_is_unchanged_and_loads_nothing(self):
        for text in ("look at me", " /skills ", "", "what does /voice do?"):
            with self.subTest(text=text), patch("builtins.input", return_value=text), \
                    patch("voice_input.load_model") as model, patch("voice_input.record") as record:
                self.assertEqual(voice_input.read_prompt("You > "), text)
                model.assert_not_called()
                record.assert_not_called()

    def test_voice_returns_the_transcript(self):
        for command in ("/voice", " /VOICE "):
            with self.subTest(command=command), patch("builtins.input", return_value=command), \
                    patch("voice_input.load_model"), patch("voice_input.record"), patch("builtins.print"), \
                    patch("voice_input.transcribe", return_value="look at me"):
                self.assertEqual(voice_input.read_prompt("You > "), "look at me")

    def test_silence_returns_an_empty_prompt(self):
        with patch("builtins.input", return_value="/voice"), patch("voice_input.load_model"), \
                patch("voice_input.record", return_value=np.zeros(0)), patch("builtins.print") as output:
            self.assertEqual(voice_input.read_prompt("You > "), "")
        self.assertIn("No speech heard", output.call_args.args[0])

    def test_recording_stops_on_enter_and_keeps_all_audio(self):
        sounddevice = MagicMock(PortAudioError=OSError)

        def speak_then_press_enter(_):
            callback = sounddevice.InputStream.call_args.kwargs["callback"]
            callback(np.full((2, 1), 0.1, dtype="float32"), 2, None, None)
            callback(np.full((3, 1), 0.2, dtype="float32"), 3, None, None)
            return ""

        with patch.dict(sys.modules, sounddevice=sounddevice), \
                patch("builtins.input", side_effect=speak_then_press_enter):
            audio = voice_input.record()
        np.testing.assert_allclose(audio, [0.1, 0.1, 0.2, 0.2, 0.2])
        sounddevice.InputStream.return_value.__exit__.assert_called_once()

    def test_missing_packages_and_microphone_are_explained(self):
        with patch.dict(sys.modules, faster_whisper=None):
            with self.assertRaisesRegex(ValueError, "pip install"):
                voice_input.load_model()
        sounddevice = MagicMock(PortAudioError=OSError)
        sounddevice.query_devices.side_effect = OSError("no device")
        with patch.dict(sys.modules, sounddevice=sounddevice):
            with self.assertRaisesRegex(ValueError, "microphone"):
                voice_input.record()

    def test_segments_are_joined(self):
        with patch("voice_input.load_model") as model:
            model.return_value.transcribe.return_value = (
                [SimpleNamespace(text=" Nod twice"), SimpleNamespace(text=" then shake.")], None)
            self.assertEqual(voice_input.transcribe(np.ones(1)), "Nod twice then shake.")

    def test_chat_runs_the_spoken_prompt(self):
        with patch("launch.parse_args", return_value=SimpleNamespace(skill=None)), \
                patch("launch.sys.executable", "python"), patch("launch.Path") as path, \
                patch("builtins.input", side_effect=["/voice", "/exit"]), patch("builtins.print"), \
                patch.dict(classes.PICOS, neck=MagicMock()), \
                patch("voice_input.load_model"), patch("voice_input.record"), \
                patch("voice_input.transcribe", return_value="look at me"), patch("launch.run") as run:
            path.return_value.resolve.return_value = path.return_value
            project_dir = path.return_value.parent
            project_dir.__truediv__.return_value.__truediv__.return_value.__truediv__.return_value \
                = path.return_value
            self.assertEqual(launch.main(), 0)
        self.assertEqual(run.call_args.args[0], "look at me")


if __name__ == "__main__":
    unittest.main()
