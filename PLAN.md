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

## How to use
Filled in at the end: how to run, test and extend the result.
