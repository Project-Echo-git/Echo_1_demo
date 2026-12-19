from functools import lru_cache


VOICE_COMMAND = "/voice"
SPEECH_MODEL = "base.en"
SAMPLE_RATE = 16000  # Whisper expects 16 kHz mono audio.
# Example vocabulary for Whisper. Without it, "nod" is often heard as "not".
SPEECH_HINT = ("Robot commands: nod, nod yes, shake your head, look at me, "
               "track my face, detect objects. Is 2 plus 2 equal to 4?")


@lru_cache(maxsize=1)
def load_model():
    try:
        from faster_whisper import WhisperModel
    except ImportError as exc:
        raise ValueError("Voice input needs: pip install faster-whisper sounddevice") from exc
    print("  Loading the speech model (downloaded on first use)...", flush=True)
    return WhisperModel(SPEECH_MODEL, device="cpu", compute_type="int8")


def record():
    """Record the default microphone until Enter is pressed."""
    try:
        import numpy as np
        import sounddevice as sd
    except ImportError as exc:
        raise ValueError("Voice input needs: pip install faster-whisper sounddevice") from exc

    chunks = []
    try:
        microphone = sd.query_devices(kind="input")["name"]
        stream = sd.InputStream(samplerate=SAMPLE_RATE, channels=1, dtype="float32",
                                callback=lambda data, *_: chunks.append(data[:, 0].copy()))
        with stream:
            input(f"  Recording with {microphone}. Press Enter to stop and send. ")
    except (sd.PortAudioError, ValueError) as exc:
        raise ValueError(f"Cannot use the microphone: {exc}") from exc
    return np.concatenate(chunks) if chunks else np.zeros(0, dtype="float32")


def transcribe(audio):
    if not len(audio):
        return ""
    segments, _ = load_model().transcribe(audio, language="en", vad_filter=True,
                                            initial_prompt=SPEECH_HINT)
    return " ".join(segment.text.strip() for segment in segments)


def clean_transcript(text):
    """Turn raw Whisper text into the prompt that the chat receives."""
    # TODO(human): decide how spoken text should be tidied before it is sent.
    return text.strip()


def read_prompt(label):
    """Like input(), but typing /voice returns spoken text instead."""
    text = input(label)
    if text.strip().lower() != VOICE_COMMAND:
        return text
    load_model()  # Load first, so nobody speaks while the model is still loading.
    prompt = clean_transcript(transcribe(record()))
    print(f"  You (voice) > {prompt}" if prompt else "  No speech heard. Type /voice to try again.",
          flush=True)
    return prompt
