---
name: code-review
description: Use when reviewing a diff, branch, patch or staged changes, or when asked what is wrong with a piece of code. Fixes the inspection order, the severity scale and the comment format so findings stay comparable between reviews.
metadata:
  opencode/slash: "true"
---
# code-review — a review that a busy human can act on

Who does the review is already decided: `/review` and `@reviewer` produce it, and the
kit keeps reviews out of the author's session. This skill decides **how the result is
written**, so two reviews of similar code produce similar output.

## Order of inspection

1. **Correctness** — wrong result, wrong units, off-by-one, unhandled failure.
2. **Security** — injection, secrets in the diff, untrusted input reaching a shell or
   a query, a permission added that is wider than the task needs.
3. **Tests** — does the change prove itself? Which behaviour is now unverified?
4. **Readability and performance** — only after the three above.

Do not pad. If a category has nothing, say nothing about it.

## Severity

| Severity | Meaning |
|---|---|
| **blocker** | Wrong result, data loss, secret exposure, or a crash on the happy path |
| **high** | Breaks a case that occurs in practice |
| **medium** | Works today, breaks under a plausible next change |
| **low** | Naming, structure, a comment that misleads; only when it hides intent |

Order findings by severity, never by file. Low findings go last and stay to one line.
No "nit:" prefixes, no praise paragraphs, no summary that repeats the list.

## Comment format

One finding per line:

```
path:line — severity — what breaks — smallest fix
```

- "What breaks" is a consequence, not a preference. If you cannot name the failure,
  it is not a finding; drop it.
- "Smallest fix" is a direction, not a patch. Write the patch only when asked.
- Anything you did not verify gets the word **unverified** and what would verify it.
- Style owned by a formatter (this kit formats Python with `ruff format`) is not a
  finding. If the diff is mostly formatting, say so and stop.

## Tests

A review must state what is **not** covered, not just a percentage. If the change has
tests and they look adequate, say that explicitly — silence is indistinguishable from
"I did not check".

## When not to use

- You wrote the change and want it approved: a review from the author is not a review.
- The task is a whole-repo audit (dead code, dependencies, security posture): that is a
  different job from reading one diff.
