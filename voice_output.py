"""Speaks text aloud with the voices built into Windows."""
import base64
import subprocess
import threading
import time


VOICE_NAME = "George"  # Part of an installed voice's name. Otherwise the default voice is used.
VOLUME = 1.0  # From 0 (silent) to 1.
SPEECH_RATE = 22050  # Samples per second of SAPI audio format 22.
ECHO_SECONDS = 0.3  # The microphone still hears the room just after speech ends.

# Reads one base64 line of text at a time and answers with a base64 line of 16-bit audio.
SCRIPT = r"""
$ErrorActionPreference = 'Stop'
$voice = New-Object -ComObject SAPI.SpVoice
foreach ($root in 'Speech_OneCore', 'Speech') {
    try {
        $category = New-Object -ComObject SAPI.SpObjectTokenCategory
        $category.SetId("HKEY_LOCAL_MACHINE\SOFTWARE\Microsoft\$root\Voices", $false)
        $match = @($category.EnumerateTokens() | Where-Object { $_.GetDescription() -like '*VOICE_VALUE*' })
        if ($match.Count) { $voice.Voice = $match[0]; break }
    } catch { }
}
[Console]::Out.WriteLine('ready: ' + $voice.Voice.GetDescription())
while ($null -ne ($line = [Console]::In.ReadLine())) {
    $text = [Text.Encoding]::UTF8.GetString([Convert]::FromBase64String($line))
    $memory = New-Object -ComObject SAPI.SpMemoryStream
    $memory.Format.Type = 22
    $voice.AudioOutputStream = $memory
    [void]$voice.Speak($text, 16)
    [Console]::Out.WriteLine([Convert]::ToBase64String([byte[]]$memory.GetData()))
}
"""


class Voice:
    """One Windows speech process. say() waits until the text has been spoken."""

    def __init__(self):
        self.speaking = threading.Event()  # Set while the microphone should be ignored.
        script = SCRIPT.replace("VOICE_VALUE", VOICE_NAME)
        self.process = subprocess.Popen(
            ["powershell.exe", "-NoProfile", "-NonInteractive", "-EncodedCommand",
             base64.b64encode(script.encode("utf-16-le")).decode()],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True,
            creationflags=subprocess.CREATE_NO_WINDOW)
        ready = self.process.stdout.readline()
        if not ready.startswith("ready: "):
            self.close()
            raise RuntimeError("Windows speech did not start.")
        self.name = ready.removeprefix("ready: ").strip()

    def generate(self, text):
        """Return the spoken text as audio, without the long silence Windows adds at the end."""
        import numpy as np

        self.process.stdin.write(base64.b64encode(text.encode("utf-8")).decode() + "\n")
        self.process.stdin.flush()
        answer = self.process.stdout.readline().strip()
        if not answer:
            raise RuntimeError("Windows speech stopped.")
        audio = np.frombuffer(base64.b64decode(answer), dtype=np.int16).astype("float32") / 32768
        loud = np.flatnonzero(abs(audio) > 0.005)
        return audio[:loud[-1] + SPEECH_RATE // 20] * VOLUME if len(loud) else audio[:0]

    def say(self, text):
        if not text.strip():
            return
        import sounddevice as sd

        audio = self.generate(text)
        self.speaking.set()
        try:
            sd.play(audio, SPEECH_RATE)
            sd.wait()
            time.sleep(ECHO_SECONDS)
        except sd.PortAudioError as exc:
            raise RuntimeError(f"Cannot use the speaker: {exc}") from exc
        finally:
            self.speaking.clear()

    def close(self):
        self.process.kill()
        self.process.wait()
        self.process.stdout.close()
        try:
            self.process.stdin.close()
        except OSError:  # Unsent text cannot be delivered any more.
            pass
