# Echo_1_demo
See PLAN.md for the goal, structure and steps.

## Commands
- Build: none (plain Python, run from source)
- Test: `python -m unittest discover -s tests`
- Run: `python launch.py` (Windows only: expects `.venv\Scripts\python.exe`)

## Working with the plan
- PLAN.md is context, not a to-do list. Build only the step the user asks for.
- Small change: an implementation detail that leaves the goal, structure, interfaces, step order and open questions unchanged. Make it, then add one line to the decision log.
- Big change: anything that changes the goal, structure, an interface or the steps, or that answers an open question. Stop. Explain what deviates and why, give your recommended option, and ask the user to update the plan. Never edit Goal, Structure, Steps or Open questions yourself.
- Mark a step [x] only after the user confirms it works.
- When all steps are done, fill in "How to use" and set Status to done.
