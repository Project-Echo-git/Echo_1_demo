import base64
import sys
import unittest
from unittest.mock import MagicMock, patch

import numpy as np

import voice_output


def encoded(samples):
    return base64.b64encode(np.array(samples, dtype=np.int16).tobytes()).decode() + "\n"


class VoiceOutputTests(unittest.TestCase):
    def setUp(self):
        self.sounddevice = MagicMock(PortAudioError=type("PortAudioError", (Exception,), {}))
        patches = (patch("voice_output.subprocess.Popen"), patch("voice_output.time.sleep"),
                   patch.dict(sys.modules, sounddevice=self.sounddevice))
        self.process = patches[0].start().return_value
        self.addCleanup(patches[0].stop)
        for patcher in patches[1:]:
            patcher.start()
            self.addCleanup(patcher.stop)

    def voice(self, *answers):
        self.process.stdout.readline.side_effect = ["ready: George\n", *answers]
        return voice_output.Voice()

    def test_text_is_played_while_the_microphone_is_ignored(self):
        voice, during = self.voice(encoded([8192] * 10)), []
        self.sounddevice.wait.side_effect = lambda: during.append(voice.speaking.is_set())
        voice.say("Yes. 'quotes' $x caf\u00e9")
        sent = self.process.stdin.write.call_args.args[0]
        self.assertEqual(base64.b64decode(sent).decode("utf-8"), "Yes. 'quotes' $x caf\u00e9")
        np.testing.assert_allclose(self.sounddevice.play.call_args.args[0], [0.25] * 10)
        self.assertEqual(during, [True])
        self.assertFalse(voice.speaking.is_set())

    def test_silence_at_the_end_is_removed(self):
        audio = self.voice(encoded([8192] * 10 + [0] * 22050)).generate("Yes.")
        self.assertLess(len(audio), 2000)
        self.assertGreaterEqual(len(audio), 10)

    def test_empty_text_is_not_spoken(self):
        self.voice().say("  ")
        self.sounddevice.play.assert_not_called()

    def test_failures_are_reported_and_microphone_returns(self):
        self.process.stdout.readline.side_effect = [""]
        with self.assertRaises(RuntimeError):
            voice_output.Voice()
        self.process.kill.assert_called_once_with()
        with self.assertRaisesRegex(RuntimeError, "speech stopped"):
            self.voice("").say("Hello")
        voice = self.voice(encoded([8192]))
        self.sounddevice.play.side_effect = self.sounddevice.PortAudioError("no speaker")
        with self.assertRaisesRegex(RuntimeError, "speaker"):
            voice.say("Hello")
        self.assertFalse(voice.speaking.is_set())


if __name__ == "__main__":
    unittest.main()
