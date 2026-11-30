---
description: Feature loop - plan, implement, review and verify (max 3 iterations), optional visual checks
agent: orchestrator
---

Deliver: $ARGUMENTS

Load the `orchestration` skill and follow it. The skill owns the loop; this command only
fixes the three settings it leaves to the entry point, and the visual extras.

**State up front (first message):**
- `PROFILE`: `standard` unless the task is one reversible edit (`trivial`) or can lose data
  or move a robot (`careful`).
- `VIS`: `off` (default) | `live` (a separate background window so the USER can glance at the
  run) | `record` (headless, PNG/MP4 under `artifacts/`). Ask only when the task is plausibly
  visual (control loops, simulations, perception, UI); otherwise assume `off`.
- `SCRATCH`: with no project context (a throwaway experiment) the working dir is
  `/tmp/opencode/<name>/` on Linux or `%TEMP%\opencode\<name>\` on native Windows, deleted at
  the end. Inside a real project nothing moves: tests stay in the repo.
- `SKILLS`: the skills this task needs, from the domain map in `AGENTS.md` (`none` is a valid
  answer). Name them in every brief and require each child to report what it loaded.

**Visual extras** (never a gate):

- `VIS=live`: a fire-and-forget viewer (`plt.show()`, `rviz`, `rqt`) attached to a run that
  keeps producing its own output. Start it once, report PID and how to stop it, carry on
  immediately. Never wait for the user, never relaunch it, never treat a closed window as a
  failure.
- `VIS=record`: headless artifacts under `artifacts/`, paths in the final report.
- Something the user reports as visually wrong is a finding like any other: it enters the
  next iteration.

The final report adds, on top of what the skill asks for: the settings used, the artifact
paths, and the phases actually run.
