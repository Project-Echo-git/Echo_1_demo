"""Hands-free conversation: the microphone stays open and no name is needed.

Three things run side by side, so the robot can talk while it tracks:
- listen() turns speech into text and passes on stops and actions at once;
- Conversation.think() answers everything else with Llama and speaks;
- handle_commands() moves the robot, on the main thread because of the camera window.
"""
import json
import queue
import re
import threading
import time
from urllib.request import Request, urlopen

import launch
from center_pixel_PID import START_ANGLE_X, START_ANGLE_Y
from classes import Robot
from voice_input import SAMPLE_RATE, load_model
from voice_output import Voice


PAUSE_MS = 700  # Silence that ends a sentence.
MAX_SECONDS = 15  # Longest sentence before it is cut off.
BLOCK_SECONDS = 0.25
QUIET_SECONDS = 0.4  # He only speaks when nobody has talked for this long.
TALK_HINT = ("Hi Echo, who are you? Can you nod yes please? Nod twice. Shake your head. "
             "Look at me. Track my face. What do you see? Stop looking at me. Stop.")
CHAT_PROMPT = ("You are Echo, a friendly and slightly sarcastic robot who is talking with people out loud. "
               "You have a camera in your head and a neck that moves. Your two arms do not work yet. "
               "People can ask you to look at them, say what you see, nod, shake your head, or stop. "
               "Always answer with one or two short spoken sentences. Never describe actions or gestures. "
               "If you do not know something, say so.")
CHAT_EXAMPLES = (
    ("Hi there.", "Hey! Good to see you."),
    ("Who are you?", "I'm Echo, a robot with a camera in my head and a neck that moves."),
    ("What can you do?", "I can look at you, tell you what I see, nod and shake my head. Just ask me."),
    ("How do I make this work?", "Just talk to me. Try asking me to look at you, or say stop."),
    ("Can you wave?", "No, my arms don't work yet."),
    ("Can you hear me?", "Yes, loud and clear."),
    ("That was cool.", "Thanks, I do my best."),
)
TRACKING = ("track_face", "track_person")

# "stop" anywhere, but not "don't stop", "a stop sign" or "a bus stop".
STOP = re.compile(r"(?<!don't )(?<!not )(?<!never )(?<!bus )\bstop\b(?! signs?\b)"
                  r"|\b(?:don't|do not|quit) (?:look|track|follow|watch)")
EXIT = re.compile(r"(?:exit|quit|goodbye|good bye|bye|bye bye|stop listening|exit talk mode)(?: echo)?")
GREETING = re.compile(r"^(?:(?:hi|hey|hello|high|ok|okay)\W+)?(?:echo|ecco|eco)\b\W*")
NOT_A_REQUEST = re.compile(r"\b(?:why|did you|don't|do not|never)\b")
ACTIONS = {
    "nod_yes": r"\bnod\b|^not yes\b",  # Whisper sometimes hears "nod yes" as "not yes".
    "shake_no": r"\bshake (?:your head|no)\b",
    "track_face": r"\b(?:look|looking) at my face\b|\b(?:track|follow|watch) my face\b",
    "track_person": r"\blook (?:back )?at me\b|\bkeep (?:on )?looking at me\b"
                    r"|\b(?:track|follow|watch) me\b|\bkeep an eye on me\b",
    "look_straight": r"\blook (?:straight|forward|ahead|away)\b|\b(?:base|start|starting|neutral) position\b",
    "detect_objects": r"\bwhat(?:'s| is| are) (?:this|that|these|those)(?: objects?| things?)?\W*$"
                      r"|\bwhat (?:do|can) you see\b|\bwhat am i holding\b|\bdetect (?:the |an? )?objects?\b",
}
REPLIES = {"nod_yes": "Sure.", "shake_no": "Sure.", "track_face": "I'll look at your face.",
           "track_person": "I'll look at you.", "look_straight": "Okay.", "detect_objects": "Let me have a look."}
NUMBERS = {word: number for number, word in enumerate(
    "one two three four five six seven eight nine ten".split(), start=1)}
DURATION = re.compile(r"\bfor (\d+|" + "|".join(NUMBERS) + r") seconds?\b")


class CommandHeard(Exception):
    """Ends tracking because a new command is waiting."""


class TimeUp(Exception):
    """Ends tracking that was asked for a number of seconds."""


class StoppableTracker:
    """Runs a tracker, but ends it when interrupted() becomes true or the time is up."""

    def __init__(self, tracker, interrupted, seconds=None):
        self.tracker = tracker
        self.interrupted = interrupted
        self.seconds = seconds

    def run(self, source, camera_index, on_target):
        started = None

        def check_then_move(*error):
            nonlocal started
            if self.interrupted():
                raise CommandHeard
            started = started or time.monotonic()  # Opening the camera does not count.
            if self.seconds is not None and time.monotonic() - started >= self.seconds:
                raise TimeUp
            on_target(*error)

        return self.tracker.run(source=source, camera_index=camera_index, on_target=check_then_move)


class TalkRobot(Robot):
    """The normal robot, except that commands can end tracking and "stop" can end detection."""

    def __init__(self, interrupted, stopped):
        super().__init__()
        self.interrupted = interrupted
        self.stopped = stopped
        self.seconds = None  # How long the next tracking lasts. None means until a command.

    def _track(self, tracker):
        try:
            return super()._track(StoppableTracker(tracker, self.interrupted, self.seconds))
        except TimeUp:
            return None

    def detect_objects(self):
        from object_detection import ObjectDetector

        stopped = self.stopped

        class StoppableDetector(ObjectDetector):
            def detect(self, frame):
                if stopped():
                    raise CommandHeard
                return super().detect(frame)

        return StoppableDetector().run(source=self.source, camera_index=self.camera_index)

    def look_straight(self):
        with self.picos["neck"] as pico:
            pico.send_angles(START_ANGLE_X, START_ANGLE_Y)


def read_blocks(blocks):
    """Yield microphone blocks until None arrives."""
    while (block := blocks.get()) is not None:
        yield block


def sentences(blocks, talking):
    """Collect microphone blocks and yield the audio of each finished sentence.

    talking is set as soon as someone speaks. The caller clears it after handling the sentence.
    """
    import numpy as np
    from faster_whisper.vad import VadOptions, get_speech_timestamps

    options = VadOptions(min_silence_duration_ms=PAUSE_MS, speech_pad_ms=0)
    audio = np.zeros(0, dtype="float32")
    for block in blocks:
        audio = np.concatenate((audio, block))
        speech = get_speech_timestamps(audio, options)
        if not speech:
            talking.clear()
            audio = audio[-SAMPLE_RATE // 2:]  # Keep the start of a word that is just beginning.
            continue
        talking.set()
        if speech[-1]["end"] < len(audio) or len(audio) >= MAX_SECONDS * SAMPLE_RATE:
            start = max(0, speech[0]["start"] - SAMPLE_RATE // 4)
            yield audio[start:speech[-1]["end"] + SAMPLE_RATE // 4]
            audio = audio[:0]


def transcribe(audio):
    segments, _ = load_model().transcribe(audio, language="en", initial_prompt=TALK_HINT)
    return " ".join(segment.text.strip() for segment in segments if segment.no_speech_prob < 0.6)


def simplify(text):
    return re.sub(r"\s+", " ", text.lower().replace("\u2019", "'")).strip()


def wants_stop(text):
    return STOP.search(simplify(text)) is not None


def wants_exit(text):
    words = re.sub(r"[^a-z ]", "", GREETING.sub("", simplify(text))).strip()
    return EXIT.fullmatch(words) is not None


def find_actions(text):
    """Return the skills that are asked for anywhere in the text, in spoken order.

    Tracking for a number of seconds is returned as (skill, seconds).
    """
    found = []
    for part in re.split(r"[.,!?;]|\b(?:and|then)\b", GREETING.sub("", simplify(text))):
        part = part.strip()
        if NOT_A_REQUEST.search(part):
            continue
        for skill, pattern in ACTIONS.items():
            match = re.search(pattern, part)
            if match:
                times, duration = 1, DURATION.search(part)
                if skill in TRACKING and duration:
                    skill = (skill, NUMBERS.get(duration[1]) or int(duration[1]))
                elif skill in ("nod_yes", "shake_no"):
                    times = 2 if re.search(r"\b(?:twice|(?:two|2) times)\b", part) else \
                        3 if re.search(r"\b(?:three|3) times\b", part) else 1
                if skill in ("nod_yes", "shake_no") or skill not in found[-1:]:  # The same request in other words.
                    found.extend([skill] * times)
                break
    return found


def chat(text, history, temperature=0.3):
    """Return Llama's spoken answer. Llama only talks; find_actions() decides on movement."""
    examples = [{"role": role, "content": content} for pair in CHAT_EXAMPLES
                for role, content in zip(("user", "assistant"), pair)]
    data = {"model": "llama3.2:1b", "stream": False, "keep_alive": "30m",
            "messages": [{"role": "system", "content": CHAT_PROMPT}, *examples, *history[-10:],
                         {"role": "user", "content": text}],
            "options": {"temperature": temperature, "num_ctx": 4096, "num_predict": 80}}
    request = Request("http://127.0.0.1:11434/api/chat", data=json.dumps(data).encode(),
                      headers={"Content-Type": "application/json"})
    with urlopen(request, timeout=60) as response:
        reply = json.load(response)["message"]["content"]
    reply = re.sub(r"\*[^*]*\*|\([^)]*\)", "", reply)  # No stage directions such as *nods*.
    # Keep it short, because he cannot hear anything while he is speaking.
    return " ".join(re.split(r"(?<=[.!?])\s+", reply.strip())[:2]) or "I don't know what to say to that."


class Conversation:
    """Decides what to do with each sentence and answers it."""

    def __init__(self, history, speaker):
        self.history = history
        self.speaker = speaker
        self.commands = queue.Queue()  # For the robot: lists of skills, "stop", "exit" or an error.
        self.thoughts = queue.Queue()  # To answer: (what was said, fixed reply or None).
        self.stops = 0
        self.talking = threading.Event()  # Set while someone speaks or is being transcribed.

    def hear(self, text):
        print(f"\n  You (talk) > {text}", flush=True)
        if wants_exit(text):
            self.drop_waiting()
            self.commands.put("exit")
        elif wants_stop(text):
            self.drop_waiting()
            self.commands.put("stop")
            if re.search(r"\b(?:look|track|follow|watch)", simplify(text)):
                self.commands.put(["look_straight"])  # "Stop looking at me" means look away.
            self.thoughts.put((text, "Okay, I stopped."))
        elif skills := find_actions(text):
            self.commands.put(skills)
            self.thoughts.put((text, REPLIES[name_of(skills[0])]))
        else:
            self.thoughts.put((text, None))

    def drop_waiting(self):
        self.stops += 1  # Also cancels an answer that Llama is still working on.
        for waiting in (self.commands, self.thoughts):
            while True:
                try:
                    waiting.get_nowait()
                except queue.Empty:
                    break

    def think(self):
        """Answer sentences until None arrives."""
        unfinished = ""  # Said before someone went on talking. It is answered together with the rest.
        while (thought := self.thoughts.get()) is not None:
            text, reply = thought
            if reply is None:
                text = f"{unfinished} {text}".strip()[-400:]
            unfinished = ""
            try:
                if not self.answer(text, reply):
                    unfinished = text
            except Exception as exc:
                launch.say("Error", str(exc))
                self.speaker.speak("Sorry, I lost my train of thought.")

    def wait_for_quiet(self):
        """Wait until nobody talks, but at most 20 seconds in a noisy room."""
        end = time.monotonic() + 20
        quiet_since = time.monotonic()
        while time.monotonic() < end and time.monotonic() - quiet_since < QUIET_SECONDS:
            if self.talking.is_set():
                quiet_since = time.monotonic()
            time.sleep(0.05)

    def get_reply(self, text):
        calculation = launch.get_math(text)
        if calculation:
            return calculation["response"]
        recent = [turn["content"] for turn in self.history[-8:] if turn["role"] == "assistant"]
        reply = chat(text, self.history)
        if reply in recent:  # Llama copies itself. Try once more without the conversation.
            reply = chat(text, [], temperature=0.9)
        return "Hmm, okay." if reply in recent else reply

    def answer(self, text, reply):
        """Speak the reply. Return False if someone went on talking, so it must be answered later."""
        stops, is_chat = self.stops, reply is None
        if is_chat:
            reply = self.get_reply(text)
        self.wait_for_quiet()
        if self.stops != stops:
            return True
        if is_chat:
            if not self.thoughts.empty():
                return False
            answer = re.match(r"(yes|no)\b", reply, re.IGNORECASE)
            if answer:  # A yes or no comes with a nod or a shake.
                self.commands.put(["nod_yes" if answer[1].lower() == "yes" else "shake_no"])
        self.history.extend([{"role": "user", "content": text}, {"role": "assistant", "content": reply}])
        self.speaker.reply(reply)
        return True


def listen(blocks, conversation):
    """Turn microphone blocks into sentences for the conversation."""
    try:
        for audio in sentences(blocks, conversation.talking):
            text = transcribe(audio)
            if re.sub(r"\b(?:u+[hm]+|h+m+|m+|mm-?hmm?)\b|\W", "", text.lower()):  # Not just "um" or "hmm".
                conversation.hear(text)
            conversation.talking.clear()
    except Exception as exc:
        conversation.commands.put(exc)


class Speaker:
    """Prints the robot's replies and speaks them. If speech fails, only the text remains."""

    def __init__(self):
        self.lock = threading.RLock()  # Answers and detected objects come from different threads.
        self.closed = False
        self.voice = None
        try:
            self.voice = Voice()
        except (OSError, RuntimeError) as exc:
            launch.say("Error", f"No spoken replies: {exc}")

    def speaking(self):
        voice = self.voice
        return voice is not None and voice.speaking.is_set()

    def reply(self, text, spoken=None):
        with self.lock:
            if not self.closed:
                launch.say("Robot", text)
                self.speak(text if spoken is None else spoken)

    def speak(self, text):
        with self.lock:
            if self.voice is None:
                return
            try:
                self.voice.say(text)
            except (OSError, RuntimeError) as exc:
                self.stop_voice()
                launch.say("Error", f"No more spoken replies: {exc}")

    def stop_voice(self):
        if self.voice is not None:
            self.voice.close()
            self.voice = None

    def close(self):
        with self.lock:
            self.closed = True
            self.stop_voice()


def name_of(skill):
    return skill[0] if isinstance(skill, tuple) else skill


def run_skills(robot, skills, speaker):
    """Run skills in order. Return the tracking skill to resume if a new command ended it."""
    for item in skills:
        skill = name_of(item)
        robot.seconds = item[1] if isinstance(item, tuple) else None
        try:
            value = getattr(robot, skill)()
        except CommandHeard:
            return skill if skill in TRACKING and robot.seconds is None else None
        launch.say("Done", f"{skill}: {value}" if value is not None else skill)
        if skill == "detect_objects":
            speaker.speak(f"I see: {value}." if value else "I don't recognise anything.")
    return None


def handle_commands(commands, speaker):
    """Move the robot until "exit". Tracking that a gesture interrupted resumes afterwards."""
    robot = TalkRobot(interrupted=lambda: not commands.empty(),
                      stopped=lambda: any(not isinstance(command, list) for command in list(commands.queue)))
    tracking = None  # The tracking skill to resume when no command is waiting.
    while True:
        skills = None
        if not tracking or not commands.empty():
            try:
                skills = commands.get(timeout=0.2)  # A short wait keeps Ctrl+C working.
            except queue.Empty:
                continue
        if isinstance(skills, Exception):
            raise ValueError(f"Listening stopped: {skills}") from skills
        if skills == "exit":
            return
        if skills == "stop":
            tracking = None
            continue
        try:
            interrupted = run_skills(robot, skills or [tracking], speaker)
            if skills is None or any(name_of(skill) in (*TRACKING, "look_straight") for skill in skills):
                tracking = interrupted
        except Exception as exc:
            tracking = None
            launch.say("Error", str(exc))
            speaker.speak("Sorry, that did not work.")


def talk(history):
    """Keep the default microphone open until "exit", "goodbye" or Ctrl+C."""
    try:
        import sounddevice as sd
    except ImportError as exc:
        raise ValueError("Talk mode needs: pip install faster-whisper sounddevice") from exc

    load_model()
    launch.start_model()
    chat("Hello", [])  # Loads Llama now, so the first answer is not slow.
    blocks, speaker = queue.Queue(), Speaker()
    conversation = Conversation(history, speaker)

    def hear(data, *_):
        # Silence replaces the robot's own voice, so it does not listen to itself.
        blocks.put(data[:, 0] * 0 if speaker.speaking() else data[:, 0].copy())

    try:
        stream = sd.InputStream(samplerate=SAMPLE_RATE, channels=1, dtype="float32",
                                blocksize=int(SAMPLE_RATE * BLOCK_SECONDS),
                                callback=hear)
        with stream:
            threading.Thread(target=listen, args=(read_blocks(blocks), conversation), daemon=True).start()
            threading.Thread(target=conversation.think, daemon=True).start()
            try:
                speaker.reply("I'm listening. Just talk to me. Say \"stop\" to stop me, or \"exit\" to leave.",
                              spoken="Hi, I'm listening.")
                handle_commands(conversation.commands, speaker)
            except KeyboardInterrupt:
                pass
    except sd.PortAudioError as exc:
        raise ValueError(f"Cannot use the microphone: {exc}") from exc
    finally:
        blocks.put(None)  # Ends the listener.
        conversation.thoughts.put(None)  # Ends the answers.
        speaker.close()
    launch.say("Robot", "Talk mode is off. You can type again.")
