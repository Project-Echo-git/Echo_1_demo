# ECHO 1

ECHO 1 is a robot with a camera in its head, a moving neck and two arms. You talk to it from the terminal, by typing, with `/voice`, or hands-free with `/talk`, and it can follow your face, recognise objects, and nod or shake its head to answer.

![ECHO 1 on a table, with a white camera head, a red left hand and a white right hand](docs/images/echo-1.jpg)

The chat runs on your own computer with Llama 3.2 1B through Ollama, so there is no API key to set up. The arms are built but can't be controlled from this code yet.

[Run the chat](#run-the-robot-chat) · [Use your voice](#speak-a-prompt) · [Have a conversation](#have-a-conversation) · [First-time setup](#local-model-setup) · [Add a skill](#build-a-new-skill)

## What the robot can do

| Skill | Call | What it does |
| --- | --- | --- |
| Follow a face | `robot.track_face()` | Uses face position to steer the neck. |
| Follow a person | `robot.track_person()` | Uses person position to steer the neck. |
| Recognise objects | `robot.detect_objects()` | Reports a consistent object, waiting up to 20 seconds when nothing is confirmed. |
| Nod yes | `robot.nod_yes()` | Moves the neck's pitch servo through a nod. |
| Shake no | `robot.shake_no()` | Moves the neck's yaw servo from side to side. |

## Run the robot chat

![Two people standing beside ECHO 1 during a demo at RoboHouse](docs/images/echo-1-demo.jpg)

Run this from the project folder:

```powershell
python launch.py
```

Type a prompt at `You >`, or type `/voice` to speak it. The robot replies, displays the selected skills, and runs them in order. Conversation stays in memory until you exit or use `/clear`.

| Prompt | Behaviour |
| --- | --- |
| `look at me` | Starts person tracking. |
| `look at my face` | Starts face tracking. |
| `nod twice then shake your head` | Runs two nods followed by one head shake. |
| `is 2 + 2 = 4?` | Answers yes and nods. |
| `is 7 * 8 = 54?` | Answers no and shakes its head. |
| `is the sun a star?` | Uses the model's yes/no answer to choose the gesture. |
| `what is 2 plus 2?` | Gives a text answer without a yes/no gesture. |
| `what is this object?` | Starts object detection and reports the detected name. |

Simple numeric comparisons are calculated directly. Other questions use Llama, so answers can be wrong. Keep prompts short and clear. Replies are shown as text. Only `/talk` also speaks them.

| Chat command | What it does |
| --- | --- |
| `/voice` | Records your voice and sends it as the prompt. See [Speak a prompt](#speak-a-prompt). |
| `/talk` | Keeps the microphone open for a spoken conversation. See [Have a conversation](#have-a-conversation). |
| `/skills` | Lists the available skill names. |
| `/clear` | Clears the conversation history. |
| `/exit` | Closes the chat. `exit` and `quit` also work. |

In the typed chat, skills run sequentially. While tracking is active, press Q or Escape in the camera window, or close that window, to return to the chat or continue the next skill. The chat does not accept another prompt while a skill is running. Timed tracking, simultaneous skills, and decisions based on future sensor results are not supported.

## Speak a prompt

Install the two voice packages once in the project's environment:

```powershell
.venv\Scripts\python.exe -m pip install faster-whisper sounddevice
```

Then start the chat with `python launch.py` and:

1. Type `/voice` and press Enter.
2. Wait for `Recording with <microphone name>`, then speak in English.
3. Press Enter to stop. The text is shown and **sent straight away**, as if you had typed it.

```text
  You > /voice
  Recording with Microphone Array. Press Enter to stop and send.
  You (voice) > Look at me.
```

- The text is not shown for approval first, so a misheard command can move the robot.
- If no speech is heard, nothing is sent. Pressing Ctrl+C while recording closes the chat.
- The system's default microphone is used. To use another one, change the default input in your sound settings.
- Speech is converted on your computer with the Whisper `base.en` model and is not uploaded. The model (about 145 MB) downloads on first use, which needs an internet connection.
- Typed chat works without the voice packages.

Change `SPEECH_MODEL` in `voice_input.py` to use another English Whisper model, such as `small.en`, which is slower but more accurate. Add words that are often misheard to `SPEECH_HINT`.

## Have a conversation

`/talk` keeps the microphone open, so you can talk to the robot without typing, and it answers out loud. It needs the two voice packages from [Speak a prompt](#speak-a-prompt) and Llama from [Local model setup](#local-model-setup).

Start the chat with `python launch.py`, type `/talk`, and wait for "Hi, I'm listening". Then speak English in normal sentences:

| Say something like | What it does |
| --- | --- |
| "Can you look at me?" or "Look at my face" | Tracks you until you stop it. |
| "Look at me for five seconds and then look away" | Tracks for that long, then looks straight ahead. |
| "Nod twice and then shake your head" | Runs the gestures in that order. |
| "What do you see?" | Detects an object and says its name. |
| "Look straight" | Moves the neck back to 90 degrees. |
| "Stop" | Ends tracking or object detection and cancels what is waiting. |
| "Stop looking at me" | Also looks straight ahead. |
| "Goodbye" or "exit" | Returns to the typed chat. Ctrl+C also works. |

Anything else is answered by Llama, also while the robot is tracking you.

- **It reacts to everyone it hears.** Requests start straight away, so keep the area around the neck clear.
- **It cannot hear you while it is speaking**, not even "stop". Pressing Q in the camera window always ends tracking.
- A nod or shake cannot be stopped halfway.
- Fixed rules recognise the requests, so unusual wording can be missed. Add phrases to `ACTIONS` in `talk.py`.
- The voice comes from Windows. Change `VOICE_NAME` in `voice_output.py` to use another installed voice.

## Local model setup

The Windows launcher expects the project's Python environment at `.venv/Scripts/python.exe`, with the robot's camera, vision, and serial dependencies installed. It switches to that environment automatically. Ollama is a separate program; the launcher calls its local HTTP API using Python's standard library.

For a fresh clone:

1. Install [Ollama for Windows](https://ollama.com/download/windows) and start it.
2. Download the model once:

   ```powershell
   ollama pull llama3.2:1b
   ```

3. Run `python launch.py` from the project folder.

The model download is about 1.3 GB. Once downloaded, chat runs locally without API credits. Ollama must listen on `127.0.0.1:11434` and have `llama3.2:1b` available.

This project also supports a portable setup. If no server is running, the launcher starts `deps/ollama/ollama.exe`, uses `models/ollama/` for model weights, and keeps Ollama's local configuration under `deps/ollama/.ollama/`. The portable model must already be downloaded; the launcher does not download it automatically. If an Ollama server is already running, its own model storage is used instead.

The first reply can take longer while the model loads. Ollama keeps the model loaded for five minutes after a request. Exiting the chat does not shut down the Ollama server.

### Files kept out of Git

These folders are local dependencies and are ignored:

```text
deps/ollama/
models/ollama/
```

Do not commit the Ollama executable, libraries, model weights, or its private key (`deps/ollama/.ollama/id_ed25519`). Anyone cloning the repository installs Ollama and downloads Llama separately. The object detector uses the separate `models/yolo26s.pt` file, which remains tracked in Git.

## Build a new skill

A skill is a method on `Robot` in `classes.py`. It combines existing modules into a capability that `launch.py` or another skill can call.

1. Decide what the robot should do and what output the skill should provide.
2. Choose its inputs and models. Add a controller and Pico connection when it needs movement.
3. Add a method to `Robot` that connects those modules. Keep detection and tracking calculations in the model files; keep angle calculations in the controller.
4. Call the method directly, or add its method name to `SKILLS` in `launch.py`. Update the model instructions and examples in `get_response()` so prompts can select it. The direct command uses the same method name.

For example, a new skill can recognise objects from one RGB frame and return their names. Add this method inside `Robot`:

```python
def read_objects(self):
    from object_detection import ObjectDetector, open_camera

    detector = ObjectDetector()
    camera = open_camera(self.source, self.camera_index)
    try:
        ok, frame = camera.read()
        if not ok:
            raise RuntimeError("Cannot read camera.")
        return detector.detect(frame)
    finally:
        camera.release()
```

Then call it with `names = robot.read_objects()`. A later skill can use those names to decide what to do next.

For a movement skill, follow the same pattern as face tracking: connect the tracker's `(error_x, error_y)` output to the pixel PID, then send the resulting angles to the selected Pico. Other controllers can use different inputs while producing the same raw-angle output.

## Structure

| Layer | File | Responsibility |
| --- | --- | --- |
| Input | `percipio_rgb.py` | Supplies RGB frames from the Percipio camera. |
| Input, planned | `percipio_depth.py` | Future depth input. This module is not implemented yet. |
| Input | `voice_input.py` | Records the microphone for `/voice` and returns the speech as prompt text. |
| Input | `talk.py` | Runs the `/talk` conversation: listens, recognises requests and answers. |
| Output | `voice_output.py` | Speaks text aloud for `/talk` with the voices built into Windows. |
| Vision | `object_detection.py` | Detects COCO objects and returns a list of unique object names. |
| Vision | `face_tracker.py` | Detects faces and calculates its own X/Y pixel error. |
| Vision | `person_tracker.py` | Detects people and calculates its own X/Y pixel error. |
| Controller | `center_pixel_PID.py` | Converts X/Y pixel error into two neck servo angles. |
| Motion | `neck_gestures.py` | Runs the neck nod and shake sequences used by robot skills. |
| Controller | `inverse_kinematics.py` | Placeholder for converting a 3D target into joint angles. |
| Output | `send_to_pico.py` | Opens a Pico connection and sends raw servo angles. |
| Robot and skills | `classes.py` | Stores robot information, Pico configuration, and combinations of modules that form skills. |
| Entry point | `launch.py` | Runs local Llama chat, checks simple math comparisons, and executes selected robot skills. |

Face and person tracking each own their detection, target selection, smoothing, and error calculation. There is no separate `tracking.py`. Each tracker contains its complete camera, detection, calculation, and display loop. `classes.py` connects these modules to controllers and Picos as robot skills.

## How modules connect

For tracking:

```text
RGB frame → face or person tracker → X/Y pixel error → pixel PID → servo angles → Pico
```

For object recognition:

```text
RGB frame → object detector → object names → another skill or application
```

- Cameras provide frames through `read()` and close through `release()`.
- `FaceTracker.update(frame)` and `PersonTracker.update(frame)` return `(error_x, error_y)`. When no target is confirmed, they return `(None, None)` so the controller holds position.
- Positive X means right of the frame centre; positive Y means above it. Each tracker has its own configurable `target_point` inside the detected box. The existing face and person aim points are preserved.
- `TargetController.update(error_x, error_y)` returns `(angle_x, angle_y)` and sends them when a Pico is attached. Tracking is limited to 0–270 degrees.
- `ObjectDetector.detect(frame)` returns names such as `["bottle", "cup"]`. The existing exclusions for person, chair, and backpack remain configurable through `excluded_names`.
- `send_angles(part, *angles)` sends one angle per configured pin, in pin order.

## Pico setup

Picos are configured in the `PICOS` dictionary in `classes.py`. Currently, `neck` uses the Pico named `left_pico`, with GP28 first and GP19 second. Set its port explicitly when connecting multiple Picos; automatic detection requires exactly one connected Pico.

Copy `pico/pico_receiver.py` to the Pico as its single `code.py` file. It needs CircuitPython and the `adafruit_motor` library. The current receiver starts both servos at 90 degrees and accepts 0–270 degrees. Servos 3–5 are commented out for manual configuration.

```python
from classes import PICOS
from send_to_pico import send_angles

with PICOS["neck"]:
    send_angles("neck", 90, 90)
```

To add another Pico, add its part name, Pico name, port, and ordered pins in `classes.py`. Adjust that Pico's standalone receiver to use the same pins and servo count. The sender already supports different numbers of angles.


