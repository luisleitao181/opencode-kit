---
name: orchestration
description: Use when a task needs more than one specialist (implement, then test, then review) or when /devloop is invoked. Fixes the loop, the frozen test list, the completion receipt and the profiles, so the outcome does not depend on the orchestrator's mood.
metadata:
  opencode/slash: "true"
---
# orchestration — one loop, the same every time

Who does what is already fixed by the agents: the orchestrator routes, `developer`
edits, `tester` writes and runs tests, `reviewer` reads the diff, `debugger` is a last
resort. This skill fixes the **order** and the **evidence** every hand-off must carry.

## 0. INTAKE — name the profile before touching anything

First message states: the deliverable, the risk, and one profile.

| Profile | When | Who runs |
|---|---|---|
| `trivial` | one file, reversible, no new behaviour | you, or `@developer` once; no tester, no reviewer |
| `standard` (default) | behaviour changes, tests exist or must | developer + tester + reviewer |
| `careful` | migrations, permissions, anything that can lose data or move a robot | the above, plus a plan checkpoint with the user **before** code |

A profile may go up at any time, never down after the fact. If the task turned out to be
`trivial`, say so and say why; do not quietly skip the tester.

When `/devloop` is the entry point, also state `VIS`, `SCRATCH` and `SKILLS`.

## 1. PLAN — you own the test list, nobody else

Turn the request into numbered, verifiable checks. Each one must be runnable or checkable
by the tester, and come from: the existing suite, the modules the task touches, and the
project invariants in `AGENTS.md` (pytest / `colcon test`, SI units, control logic
decoupled from the simulator).

Then **freeze it**. A later addition is a new numbered entry marked `[added]` with the
reason. The tester never invents scope, and neither do you after this point.

Resolve ambiguity here, in writing: boundary conditions, exact semantics, units,
what "done" looks like for an item that is not a test. A decision you do not write down
is a decision the developer will make differently.

## 2. BUILD

Launch `developer` with: the task, the acceptance criteria, the skills you named, and the
instruction that it may consult `@robotics` directly but must not touch `tests/`, `test/`
or `test_*.py`.

In the same turn, launch `tester` to **write** the suite from the frozen list. The
implementation may not exist yet, so the tester must not try to run it. The two never talk
to each other: every message goes through you.

Keep both `sessionID`s. A fresh child loses everything you explained once.

## 3. VERIFY

- `tester` continues its session and runs the frozen list against the current revision:
  per item, the command, the exit code, the result, and a note on what is **not** covered.
- `reviewer` reads `git diff`: findings as `blocker` / `major` / `minor`, plus a verdict.
  Ask for a "deep pass" only when you want an audit of the whole change, not one diff.

## 4. LOOP — three iterations, then stop

Feed the findings **verbatim** into the same developer session, together with the tester's
failures from iteration 2 on, and ask it to state per finding whether it is addressed and
how. Re-run the affected checks. Stop as soon as no `blocker` or `major` is open.

At iteration 3 with a blocker open: stop and report. Never start a fourth.

## 5. CLOSE — the report is the deliverable

- the frozen list, item by item: pass / fail / not run
- files changed, commands run, artifacts written
- findings still open, by severity
- skills actually used, by id (or `none`)
- verdict: merge, or the single decision a human must make

"All tests pass" without the list is not a report. Neither is a summary that repeats the
diff.

## Receipts — the only completion signal

A child going idle is not completion. Its **last message must contain**:

1. files changed, as paths
2. commands run, with exit codes
3. verdict — tester: per numbered item; reviewer: severity list plus verdict
4. skills loaded, by id or `none`

A missing field sends you back to **the same child** with the field named. Do not infer
it and do not fill it in yourself: you only ever see a child's last message, so an
inferred receipt is a guess wearing a table.

## Hard rules

- Only you launch agents. No child may launch another child, except `developer` ->
  `robotics`.
- You do not implement. A fix you write yourself is a fix nobody reviewed, and it turns
  the loop into theatre.
- `debugger` only when the same failure survives two fix attempts, the cause is not visible
  in the log or trace, or the failure is intermittent.
- Verification runs in the same directory the developer worked in.
- A window closing is not a failure; check the exit code before treating it as one.
- `SCRATCH` applies: delete the scratch directory at the end.

## When not to use

- `trivial`, per the profile table: say so in one line and skip the ceremony.
- A question to answer, not a change to deliver.
- The user named a specific agent: let that agent do its job.
