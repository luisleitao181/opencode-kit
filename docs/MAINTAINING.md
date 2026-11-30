# Maintaining the kit

Notes for changing agents, permissions, plugins and MCPs. This file is not loaded into agent
sessions; it exists for humans editing the repository.

## Configuration format

The kit targets **OpenCode V2** (`@opencode/cli`), not the legacy `opencode-ai` package.

- Agent files use native V2 fields: `permissions` (ordered array),
  `model: provider/model#variant`, `steps`, `mode`, `hidden`, `disabled`.
- Keep each agent file in one format. Mixing legacy fields with V2 fields is unsafe: in V2.0.x a
  legacy `temperature` beside `permissions:` caused the entire permission list to be discarded,
  and a legacy `permission:` map beside `request:` nested it incorrectly. If you must keep a
  legacy file, convert it completely.
- Per-agent `request.body` values are preserved but were not sent by the V2.0.x runner. Use model
  variants (`provider/model#variant`) or provider/model settings for active sampling settings.
- `experimental.subagent_depth` must stay inside `experimental`; at the top level it is ignored.
  Default is `1`. The kit uses `2` so `developer` can launch `robotics`.
- Only `mode: subagent` or `mode: all` agents can be launched as children.
- The background service does not always notice edits to global agent files. Restart it with
  `opencode service restart` when a change appears ignored.

## V2 request settings

`request.body.*` in agent frontmatter is preserved by the V2 runner but not sent with model
requests, so per-agent sampling (temperature, top_p, etc.) is not possible today. Raw sampling
params go in provider/model/variant `body`; typed controls (such as `reasoningEffort`) go in
`settings`. Combine `model: provider/model#variant` with `providers.<id>.settings/body`,
`models.<id>.settings/body` and `variants[].settings/body`, applied in that order. If per-agent
values become necessary again, a plugin can use `session.hook("context")` to inject them.

## Configuration shape

- V2 groups MCP servers under `mcp.servers` and uses `disabled: true`, not `enabled`.
- Updates use `update` (`notify`, `auto`, `disable`); `small_model` is replaced by
  `agents.title.model`.
- `external_directory` is allowed by default in V2. Keep the explicit `ask` rule before the
  scratch-directory exceptions so access outside the project prompts.
- Command frontmatter uses `subagent: true`; `subtask` is legacy.
- Shell rules are case-sensitive on Linux and case-insensitive on Windows. Keep OS-specific
  rules separate enough that they cannot accidentally match the other platform.

## Plugins

- V2 discovers global plugins under `~/.config/opencode/plugins/` and resolves
  `@opencode/plugin` at runtime, so local plugins need no `package.json`.
- A plugin directory can provide `index.ts` (server) and `tui.ts`/`tui.tsx` (terminal client); a
  TUI-only plugin may provide the client file alone. Packaging a plugin for reuse requires a
  `package.json` with a `./tui` export.
- Media assets never live in the repository. `flair` reads its cue and frames from
  `~/.config/opencode/flair` (or `FLAIR_DIR`), built by `scripts/flair.py`, and stays a no-op
  when they are absent, so the repo holds code only.
- The audit log belongs under the OS temporary directory (`os.tmpdir()`), never a hardcoded
  `/tmp`.
- After changing a plugin, restart the service and check `opencode plugin list` plus the server
  log. The TUI half requires reopening the TUI.

## Superpowers plugin

The kit pins `superpowers@git+https://github.com/obra/superpowers.git#2ce8aa15d05bd57213e6f746f953aafb7ded7a8b`
(v7.0.1) in the top-level `plugins` array. The SHA is immutable; tags are not. The plugin
requires OpenCode V2 >= 2.0.4 and registers its skills on first start (network required).
Besides registering skills, it installs a `session.hook("context")` meant to inject a bootstrap
block into the first user message of every top-level session, telling the model to follow the
superpowers workflow. **On the OpenCode build this kit currently targets, that injection does not
happen**: the hook returns early because the message shape it expects does not match, and the
failure is swallowed. Measured, not assumed — a fresh top-level session answers "no" when asked
whether the literal tag `EXTREMELY_IMPORTANT` is in its context, while all its skills load
normally. That is why the four conflicting skills are removed anyway: if a future OpenCode or
plugin release makes the bootstrap work, the text will compete with this kit's routing. Re-run the
same question after upgrading either side.

To bump the pin, look up the tag's commit:

```bash
git ls-remote https://github.com/obra/superpowers refs/tags/vX.Y.Z
```

Then replace the SHA in `plugins`. To disable the plugin entirely, remove the line (or add an
`integration.use` policy deny for `plugin:superpowers`).

The plugin ships 15 skills. Four are removed via `policies` because they duplicate or contradict
this kit's routing:

- `subagent-driven-development`
- `dispatching-parallel-agents`
- `test-driven-development`
- `requesting-code-review`

Only the orchestrator launches `@reviewer` and `@tester`; the tester owns the official tests.
The remaining skills stay available because they do not compete with the kit's routing:
verification-before-completion, systematic-debugging, brainstorming, writing-plans,
executing-plans, using-git-worktrees, finishing-a-development-branch, receiving-code-review,
etc.

Set `SUPERPOWERS_DISABLE_TELEMETRY=1` to disable the plugin's telemetry.

## Validation before release

```bash
opencode debug config >/dev/null
opencode debug agents >/dev/null
opencode plugin list
opencode mcp list
```

The kit's own skill and catalog checks run without OpenCode:

```bash
python3 scripts/skills.py check            # add --strict once skills leave the repo
python3 scripts/skills.py catalog --check  # docs/SKILLS.md matches the frontmatter
```

Then start the TUI and check that **Tab** cycles agents, a subagent responds, a permission prompt
appears, and a fake secret in a scratch file is redacted.

Check configuration warnings in `~/.local/share/opencode/log/opencode.log`; invalid policy
statements are dropped with only a log warning.

## Repository layout

- One branch supports Windows and Linux. `opencode.jsonc` contains both rule sets; rules that do
  not apply to the current OS never match.
- Machine-specific facts live in `config/instructions/<os>.example.md` (committed) and
  `<os>.local.md` (gitignored). Installers copy the local file when present, otherwise the
  template.
- `scripts/install.sh` uses symlinks; `scripts/install.ps1` uses directory junctions and file
  hardlinks. Windows hardlinks require the repository and config directory on one NTFS volume.
- `scripts/skills.py` is the only thing that reads skill frontmatter in bulk: `check` validates
  id, name and description (the fields OpenCode depends on), `catalog` regenerates
  `docs/SKILLS.md` from it. Fix the skill, not the table.
- Skills that leave this repository need `license` and `metadata.maintainers`; `check --strict`
  enforces both. Nothing is copied from elsewhere: a skill here is written for this kit.
- Never commit credentials, `.env` files, `auth.json`, or machine session data.

## Publishing

Publishing is intentionally left to the user: the kit's policies deny `git push`, remote
rewrites and `gh` for agents. The user runs `git remote add` and `git push` explicitly.
