// Permission audit trail and agent usage observer (OpenCode V2 plugin API).
//
// Read-only observer: it never decides (`event.effect` is never touched). Every
// permission request resolved to "ask" is appended to a local log, and every
// tool execution that delegates to a subagent or loads a skill is appended to a
// second log. This helps review what the agent tried to do without showing
// anything in the TUI.

import { Plugin } from "@opencode/plugin"
import { appendFileSync, mkdirSync } from "node:fs"
import { tmpdir } from "node:os"
import { join } from "node:path"

const AUDIT_DIR = join(tmpdir(), "opencode")
const PERMISSION_AUDIT = join(AUDIT_DIR, "permission-audit.log")
const AGENT_USAGE = join(AUDIT_DIR, "agent-usage.log")

function audit(file: string, line: string): void {
  try {
    mkdirSync(AUDIT_DIR, { recursive: true })
    appendFileSync(file, `${new Date().toISOString()} ${line}\n`)
  } catch {
    // never let auditing break the flow
  }
}

export default Plugin.define({
  id: "opencode-kit.explain",
  async setup(ctx) {
    await ctx.permission.hook("evaluate", (event) => {
      if (event.effect !== "ask") return
      const resources = event.resources ?? []
      if (!resources.length) return
      audit(PERMISSION_AUDIT, `ASK ${event.action}: ${resources.join(" | ")}`)
    })

    await ctx.tool.hook("execute.before", (event) => {
      try {
        if (event.tool === "subagent" || event.tool === "task") {
          const agent = event.input?.agent ?? event.input?.subagent_type ?? "?"
          audit(AGENT_USAGE, `DELEGATE ${agent}`)
        } else if (event.tool === "skill") {
          const id = event.input?.id ?? event.input?.skill ?? "?"
          audit(AGENT_USAGE, `SKILL ${id}`)
        }
      } catch {
        // never let auditing break the flow
      }
    })
  },
})
