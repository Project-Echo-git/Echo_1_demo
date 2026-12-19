import json
import queue
import sys
import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock, Mock, patch

import numpy as np

import launch
import talk


def waiting(*items):
    commands = queue.Queue()
    for item in items:
        commands.put(item)
    return commands


class TalkTests(unittest.TestCase):
    def setUp(self):
        # No Pico, no sound and no Llama.
        for target in ("builtins.print", "serial.Serial", "talk.Voice", "talk.urlopen", "talk.launch.start_model"):
            patcher = patch(target)
            patcher.start()
            self.addCleanup(patcher.stop)

    def test_actions_are_found_in_normal_sentences(self):
        for text, expected in (
            ("Hello, can you nod yes please?", ["nod_yes"]),
            ("Not yes if you understand me.", ["nod_yes"]),
            ("Do you understand? Nod, yes, if you do.", ["nod_yes"]),
            ("Hi Echo, look at me.", ["track_person"]),
            ("Could you keep looking at my face?", ["track_face"]),
            ("Nod twice and then shake your head.", ["nod_yes", "nod_yes", "shake_no"]),
            ("Echo, what do you see?", ["detect_objects"]), ("What is this?", ["detect_objects"]),
            ("Can you please look at me for five seconds and then look away.",
             [("track_person", 5), "look_straight"]),
            ("Look at my face for 12 seconds.", [("track_face", 12)]),
            ("Very good. I'll look straight please.", ["look_straight"]),
            ("Can you look straight, like in a base position?", ["look_straight"]),
            ("Okay, now you're looking at me.", []),
            ("Hello.", []), ("High echo.", []), ("Why are you looking at me?", []), ("Don't nod.", []),
            ("What is this all about?", []), ("Are you not yes man?", []),
        ):
            with self.subTest(text=text):
                self.assertEqual(talk.find_actions(text), expected)

    def test_stop_and_exit_are_understood_in_normal_sentences(self):
        for text in ("Stop.", "I said stop!", "Can you stop looking at me?", "Creepy, man. Stop looking at me.",
                     "Don't look at me.", "Echo, stop."):
            self.assertTrue(talk.wants_stop(text), text)
        for text in ("Don't stop looking at me", "don\u2019t stop", "Is a stop sign red?", "the next bus stop",
                     "Keep on looking at me.", "stopwatch"):
            self.assertFalse(talk.wants_stop(text), text)
        for text in ("Exit.", "Echo, exit.", "Goodbye, Echo.", "Stop listening."):
            self.assertTrue(talk.wants_exit(text), text)
        for text in ("Can you exit the building?", "He said goodbye to me"):
            self.assertFalse(talk.wants_exit(text), text)

    def test_actions_start_at_once_and_stop_clears_everything(self):
        conversation = talk.Conversation([], Mock())
        with patch("talk.chat") as chat:
            conversation.hear("Please look at me.")
            self.assertEqual(list(conversation.commands.queue), [["track_person"]])
            conversation.hear("Who are you?")
            conversation.hear("Stop!")
            chat.assert_not_called()
        self.assertEqual(list(conversation.commands.queue), ["stop"])
        self.assertEqual(list(conversation.thoughts.queue), [("Stop!", "Okay, I stopped.")])

    def test_stop_looking_also_looks_away(self):
        conversation = talk.Conversation([], Mock())
        conversation.hear("Stop looking at me please.")
        self.assertEqual(list(conversation.commands.queue), ["stop", ["look_straight"]])

    def test_he_waits_until_the_person_has_finished(self):
        conversation = talk.Conversation([], Mock())
        conversation.thoughts.put(("I was thinking", None))
        waits = []

        def person_goes_on():
            waits.append(1)
            if len(waits) == 1:
                conversation.thoughts.put(("about dinner.", None))
            else:
                conversation.thoughts.put(None)

        with patch("talk.chat", side_effect=["Too early.", "Pizza."]) as chat, \
                patch.object(conversation, "wait_for_quiet", side_effect=person_goes_on), \
                patch.object(conversation.thoughts, "empty", side_effect=[False, True]):
            conversation.think()
        self.assertEqual(chat.call_args.args[0], "I was thinking about dinner.")
        conversation.speaker.reply.assert_called_once_with("Pizza.")

    def test_quiet_means_nobody_has_talked_for_a_moment(self):
        conversation, clock = talk.Conversation([], Mock()), [100.0]
        conversation.talking.set()

        def sleep(seconds):
            clock[0] += seconds
            if clock[0] >= 103:
                conversation.talking.clear()

        with patch("talk.time.monotonic", side_effect=lambda: clock[0]), patch("talk.time.sleep", side_effect=sleep):
            conversation.wait_for_quiet()
            self.assertTrue(103.3 <= clock[0] <= 103.6, clock[0])
            conversation.talking.set()
            with patch("talk.time.sleep", side_effect=lambda seconds: clock.__setitem__(0, clock[0] + seconds)):
                conversation.wait_for_quiet()
            self.assertLess(clock[0], 124)

    def test_he_does_not_repeat_himself(self):
        history = [{"role": "assistant", "content": "I'm still looking up."}]
        for second, expected in (("Fair enough.", "Fair enough."), ("I'm still looking up.", "Hmm, okay.")):
            with self.subTest(second=second), patch("talk.chat", side_effect=["I'm still looking up.", second]):
                self.assertEqual(talk.Conversation(history, Mock()).get_reply("Yeah."), expected)

    def test_chat_is_spoken_and_only_yes_or_no_moves_the_head(self):
        for reply, commands in (("I'm Echo.", []), ("Yes, it is.", [["nod_yes"]]), ("No.", [["shake_no"]]),
                                ("Nobody knows.", [])):
            conversation = talk.Conversation([], Mock())
            with self.subTest(reply=reply), patch("talk.chat", return_value=reply):
                conversation.answer("Question?", None)
                self.assertEqual(list(conversation.commands.queue), commands)
                conversation.speaker.reply.assert_called_once_with(reply)
                self.assertEqual(len(conversation.history), 2)

    def test_stop_cancels_an_answer_that_is_being_made(self):
        conversation = talk.Conversation([], Mock())

        def slow_chat(*_):
            conversation.hear("Stop!")
            return "Yes."

        with patch("talk.chat", side_effect=slow_chat):
            conversation.answer("Question?", None)
        self.assertEqual(list(conversation.commands.queue), ["stop"])
        conversation.speaker.reply.assert_not_called()

    def test_failed_answer_is_spoken_and_the_conversation_continues(self):
        conversation = talk.Conversation([], Mock())
        for thought in (("One", None), ("Two", "Sure."), None):
            conversation.thoughts.put(thought)
        with patch("talk.chat", side_effect=OSError("Llama is off")):
            conversation.think()
        conversation.speaker.speak.assert_called_once_with("Sorry, I lost my train of thought.")
        conversation.speaker.reply.assert_called_once_with("Sure.")

    def test_llama_reply_is_short_and_has_no_stage_directions(self):
        for raw, expected in (("*nods* Hi. I'm Echo. More. And more.", "Hi. I'm Echo."),
                              ("*looks at you*", "I don't know what to say to that.")):
            with self.subTest(raw=raw), patch("talk.urlopen") as urlopen:
                urlopen.return_value.__enter__.return_value.read.return_value = json.dumps(
                    {"message": {"content": raw}})
                self.assertEqual(talk.chat("Hello", []), expected)

    def test_listener_skips_hums_and_reports_failure(self):
        conversation = Mock()
        with patch("talk.sentences", return_value=["", "Um.", "Mm-hmm.", "Hello."]), \
                patch("talk.transcribe", side_effect=lambda text: text):
            talk.listen(None, conversation)
        conversation.hear.assert_called_once_with("Hello.")
        conversation = talk.Conversation([], Mock())
        with patch("talk.sentences", side_effect=RuntimeError("broken")):
            talk.listen(None, conversation)
        with patch("talk.TalkRobot"), self.assertRaisesRegex(ValueError, "broken"):
            talk.handle_commands(conversation.commands, Mock())

    def run_commands(self, commands, robot):
        speaker = Mock()
        with patch("talk.TalkRobot", return_value=robot):
            talk.handle_commands(commands, speaker)
        return speaker

    def test_tracking_stops_for_a_nod_and_then_resumes(self):
        commands, robot, order = waiting(["track_person"]), Mock(), []

        def track():
            order.append("track")
            commands.put(["nod_yes"] if order.count("track") == 1 else "exit")
            raise talk.CommandHeard

        robot.track_person.side_effect = track
        robot.nod_yes.side_effect = lambda: order.append("nod")
        self.run_commands(commands, robot)
        self.assertEqual(order, ["track", "nod", "track"])

    def test_stop_and_q_do_not_resume_tracking(self):
        for interrupted in (True, False):
            with self.subTest(interrupted=interrupted):
                commands, robot = waiting(["track_person"]), Mock()

                def track():
                    for command in (("stop",) if interrupted else ()) + (["nod_yes"], "exit"):
                        commands.put(command)
                    if interrupted:
                        raise talk.CommandHeard

                robot.track_person.side_effect = track
                self.run_commands(commands, robot)
                robot.track_person.assert_called_once_with()
                robot.nod_yes.assert_called_once_with()

    def test_robot_error_is_spoken_and_talk_mode_stays_open(self):
        robot = Mock()
        robot.nod_yes.side_effect = RuntimeError("Set the Pico port")
        speaker = self.run_commands(waiting(["nod_yes"], ["shake_no"], "exit"), robot)
        speaker.speak.assert_called_once_with("Sorry, that did not work.")
        robot.shake_no.assert_called_once_with()

    def test_looking_straight_ends_tracking(self):
        commands, robot = waiting(["track_person"]), Mock()

        def track():
            commands.put(["look_straight"])
            commands.put("exit")
            raise talk.CommandHeard

        robot.track_person.side_effect = track
        self.run_commands(commands, robot)
        robot.track_person.assert_called_once_with()
        robot.look_straight.assert_called_once_with()

    def test_timed_tracking_ends_and_the_next_action_runs(self):
        robot = talk.TalkRobot(lambda: False, lambda: False)
        pico = MagicMock()
        pico.__enter__.return_value = pico
        robot.picos = {"neck": pico}
        frames = []

        def run(source, camera_index, on_target):
            while True:
                frames.append(1)
                on_target(None, None)

        with patch("person_tracker.PersonTracker", return_value=Mock(run=run)), \
                patch("talk.time.monotonic", side_effect=range(10, 100)):
            self.assertIsNone(talk.run_skills(robot, [("track_person", 5), "look_straight"], Mock()))
        self.assertLess(len(frames), 8)
        self.assertEqual(pico.send_angles.call_args.args, (90, 90))

    def test_stop_ends_object_detection(self):
        robot = talk.TalkRobot(lambda: True, Mock(side_effect=[False, True]))
        camera = Mock()
        camera.read.return_value = (True, object())
        with patch("object_detection.ObjectDetector.__init__", return_value=None), \
                patch("object_detection.ObjectDetector.detect", return_value=[]) as detect, \
                patch("object_detection.ObjectDetector.result", Mock(), create=True), \
                patch("object_detection.open_camera", return_value=camera), patch("object_detection.cv2.imshow"), \
                patch("object_detection.cv2.waitKey", return_value=-1), \
                patch("object_detection.cv2.getWindowProperty", return_value=1), \
                patch("object_detection.cv2.destroyAllWindows"):
            self.assertIsNone(talk.run_skills(robot, ["detect_objects", "nod_yes"], Mock()))
        detect.assert_called_once()
        camera.release.assert_called_once_with()

    def test_detected_objects_are_spoken(self):
        for value, spoken in (("cup", "I see: cup."), (None, "I don't recognise anything.")):
            robot = Mock()
            robot.detect_objects.return_value = value
            self.run_commands(waiting(["detect_objects"], "exit"), robot).speak.assert_called_once_with(spoken)

    def test_a_new_command_ends_the_real_tracking_loop_and_cleans_up(self):
        import face_tracker

        camera = Mock()
        camera.read.return_value = (True, np.zeros((360, 640, 3), dtype=np.uint8))
        tracker = Mock(target_point=(0.5, 0.5), boxes=[], point=None)
        tracker.name = "face"
        tracker.update.return_value = (None, None)
        tracker.run.side_effect = lambda source, camera_index, on_target: face_tracker.run_tracking(
            tracker, source, camera_index, on_target)
        robot = talk.TalkRobot(Mock(side_effect=[False, False, True]), Mock())
        pico = MagicMock()
        robot.picos = {"neck": pico}
        with patch("face_tracker.open_camera", return_value=camera), patch("face_tracker.cv2.imshow"), \
                patch("face_tracker.cv2.waitKey", return_value=-1), \
                patch("face_tracker.cv2.getWindowProperty", return_value=1), \
                patch("face_tracker.cv2.destroyAllWindows") as cleanup:
            with self.assertRaises(talk.CommandHeard):
                robot._track(tracker)
        self.assertEqual(camera.read.call_count, 3)
        camera.release.assert_called_once_with()
        cleanup.assert_called_once_with()
        pico.__exit__.assert_called_once()

    def microphone(self, on_start=None):
        sounddevice = MagicMock(PortAudioError=OSError)
        sounddevice.InputStream.return_value.__exit__.return_value = False
        sounddevice.InputStream.return_value.__enter__.side_effect = on_start
        for patcher in (patch.dict(sys.modules, sounddevice=sounddevice), patch("talk.load_model"), patch("talk.chat")):
            patcher.start()
            self.addCleanup(patcher.stop)
        return sounddevice

    def test_microphone_closes_when_talk_mode_ends(self):
        for ending in (None, KeyboardInterrupt):
            sounddevice = self.microphone()
            with self.subTest(ending=ending), patch("talk.handle_commands", side_effect=ending):
                talk.talk([])
                sounddevice.InputStream.return_value.__exit__.assert_called_once()

    def test_microphone_audio_reaches_the_robot(self):
        def speak():
            callback = sounddevice.InputStream.call_args.kwargs["callback"]
            for _ in range(2):
                callback(np.full((4, 1), 0.1, dtype="float32"), 4, None, None)

        sounddevice, robot = self.microphone(speak), Mock()
        talk.Voice.return_value.speaking.is_set.return_value = False
        with patch("talk.TalkRobot", return_value=robot), patch("talk.sentences", side_effect=lambda blocks, talking: blocks), \
                patch("talk.transcribe", side_effect=["Look at me.", "Goodbye."]):
            robot.track_person.side_effect = talk.CommandHeard
            talk.talk([])
        sounddevice.InputStream.return_value.__exit__.assert_called_once()

    def test_robot_does_not_hear_its_own_voice(self):
        sounddevice = self.microphone()
        block = np.full((2, 1), 0.5, dtype="float32")

        def speak_while_recording(commands, speaker):
            for speaking in (True, False):
                speaker.voice.speaking.is_set.return_value = speaking
                sounddevice.InputStream.call_args.kwargs["callback"](block, 2, None, None)

        with patch("talk.threading.Thread"), patch("talk.queue.Queue") as queues, \
                patch("talk.handle_commands", side_effect=speak_while_recording):
            talk.talk([])
            heard = [call.args[0] for call in queues.return_value.put.call_args_list[:2]]
        np.testing.assert_array_equal(heard[0], [0, 0])
        np.testing.assert_array_equal(heard[1], [0.5, 0.5])

    def test_broken_speech_leaves_text_replies(self):
        with patch("talk.Voice", side_effect=RuntimeError("no voice")):
            talk.Speaker().reply("Hello")
        with patch("talk.Voice") as voice:
            voice.return_value.say.side_effect = OSError("pipe closed")
            speaker = talk.Speaker()
            speaker.reply("Hello")
            speaker.reply("Still here")
            voice.return_value.say.assert_called_once_with("Hello")
            voice.return_value.close.assert_called_once_with()

    def test_chat_command_opens_talk_mode(self):
        with patch("launch.parse_args", return_value=SimpleNamespace(skill="/talk")), \
                patch("launch.sys.executable", "python"), patch("launch.Path") as path, \
                patch.dict("classes.PICOS", neck=MagicMock()), patch("talk.talk") as talk_mode:
            path.return_value.resolve.return_value = path.return_value
            path.return_value.parent.__truediv__.return_value.__truediv__.return_value \
                .__truediv__.return_value = path.return_value
            self.assertEqual(launch.main(), 0)
        talk_mode.assert_called_once_with([])


if __name__ == "__main__":
    unittest.main()
