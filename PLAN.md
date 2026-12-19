# Echo_1_demo
Started: 2026-12-19 · Status: planning

## Goal
What this must achieve, and how we know it works.

## Structure
Main components, how they connect, key interfaces and data flow.

## Steps
1. [ ]
2. [ ]

## Open questions
Decisions not made yet. Claude asks before resolving any of these.

## Decision log
Every change made during building, newest last.
- <date> · <what changed> · <why> · <small: Claude / big: user>
- 2026-12-19 · `/voice` lives in `voice_input.py`, with a small hook in `launch.py`, based on the `LLM` branch · keep the rest unchanged · big: user
- 2026-12-19 · Added `faster-whisper` and `sounddevice` · local speech-to-text and microphone recording · big: user
- 2026-12-19 · English only, default microphone, Enter stops and sends directly · simplest to use · big: user
- 2026-12-19 · Model `base.en` with a hint listing robot commands · without the hint "nod" was heard as "not" · small: Claude
- 2026-12-19 · Mocked the neck Pico in the `/voice` chat test · startup centring could move the real neck during tests · small: Claude
- 2026-12-19 · `/talk`: a pause after "Echo" is allowed, "stop looking at me" stops without Llama (and without "Echo" while tracking), errors are spoken · commands were ignored in a live test · small: Claude
- 2026-12-19 · `/talk`: "Echo" is not needed for 10 seconds after a reply · needing the name every time made conversation awkward · big: user
- 2026-12-19 · `/talk` is a conversation without a name: rules pick out actions and "stop", Llama only talks, and he can talk while tracking. Replaces the "Echo" rules above · needing the name felt unnatural · big: user
- 2026-12-19 · `/talk`: waits until you finish, does not repeat himself, can look straight, track for a number of seconds, and stop object detection · problems seen in a live test · small: Claude

## How to use
Filled in at the end: how to run, test and extend the result.
