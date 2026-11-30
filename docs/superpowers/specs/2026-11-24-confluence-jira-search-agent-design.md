# Confluence/Jira search agent — design (short)

Date: 2026-11-24
Status: implemented, blocked on org policy — Atlassian MCP domain allowlist rejects the
loopback callback (`http://127.0.0.1:19876/callback`). Server is enabled locally but cannot
complete OAuth until an org admin adds the entry to
Atlassian Administration → Connectors → Atlassian MCP server → Domains.

## Intent and why

The company's Jira/Confluence is complete but unnavigable. The user wants an agent that
answers "where is this documented / has anyone hit this before" with citations, on demand,
inside the working session — not a chat window away from the code.

The user runs this rarely, and prefers spending tokens over getting a mediocre answer.
Success is one cited answer that stands up to inspection, not throughput.

**The agent is a reporter, not an analyst.** It says what each source contains and where to
read it. It does not reconcile sources, draw conclusions, recommend a course of action or
summarise a decision. The user does the thinking afterwards.

## Goals

- Search **Confluence and Jira independently in the same pass**, and report each separately:
  a Confluence section if Confluence has something, a Jira section if Jira has something, both
  if both do.
- Answer with **per-claim citations** (page or issue URL + section heading + verbatim excerpt).
- Report only: no comparison between the two sources, no verdict, no recommendation.
- Read whole pages when the question needs it; never present a summary as if it were the page.
- Zero Atlassian spend (no Rovo credits) and no write capability of any kind.
- Personal projects unaffected by default: the server is disabled and its tools denied, so
  nothing connects and nothing answers in a session where the user did not enable it.

## Non-goals

- No curated "important pages" list in v1 (the user already knows them; a second copy would
  only go stale).
- No local mirror/index of Confluence (see Approaches, C).
- No semantic search tool in v1 (`search` costs up to 10 Rovo credits/call).
- No correlation of Confluence pages with Jira issues. In this company the two are rarely
  linked, and when they are the link is usually irrelevant.
- No write, no comments, no attachments, no exports.
- No automatic keyword routing that silently changes mode.

## Anti-goals

- An answer that cites a page the user cannot open.
- An agent that reads 40 pages and answers from the first one.
- An agent that interprets. Comparing the two sources, evaluating which one is right, or
  recommending what to do is out of scope by design.
- Anything that makes IT's audit log the first place the user learns their own tool exists.

## Constraints (verified 2026-11)

- Atlassian **Cloud**, Rovo MCP **v2** (`https://mcp.atlassian.com/v2/mcp`), OAuth 2.1.
- Read-only is enforced by scope (`read:*`/`search:*`) and by org permission groups — not by
  prompt discipline.
- Attribution: the org audit log records each tool call with **tool name, action and user**
  (`Atlassian MCP User Actions`). Not avoidable, not configurable. Content is not logged.
  Colleagues see nothing (no presence, no feed).
- `getConfluenceContent` defaults to `detail: "summary"` (title + short excerpt, no body).
- `searchConfluence` is **CQL/keyword**, index-backed, ~1 min eventual consistency. There is
  no semantic mode on the Confluence-only tool.
- Markdown conversion is lossy: `lossyConversion`/`lostFeatures` include `ac:structured-macro`
  — i.e. **embedded Jira macros and their issue keys disappear**.
- `search` (semantic, cross-product) costs up to 10 Rovo credits/call; Standard allowance is
  25/user/month. Out of scope for v1.
- No published MCP rate-limit numbers; 429s reported around ~20 concurrent calls. Sequential
  use is fine.
- Local persistence is the real exposure: session transcripts live unencrypted in
  `~/.local/share/opencode/opencode.db`. Every page read lands there.

## Approaches considered

**A. Official Rovo MCP, read-only, CQL-only, run as a subagent from a slash command.**
Precise, free (no credits), permissions always re-evaluated, works today. Weak at vague
discovery; mitigated by two-pass triage and by reading whole pages once candidates are chosen.
→ **Chosen.**

**B. Microsoft 365 Copilot Confluence connector.**
Semantic index, better at vague discovery, but outside the working session, up to 24 h lag on
permission changes, needs an M365 AI admin plus a Confluence admin, and the user has already
found the answers mediocre. Kept as the fallback if A's triage proves insufficient.

**C. Local index (fetch + chunk + embed).**
The only route that beats Copilot on vague retrieval across a messy space. Rejected for now:
it flattens the permission model (a copy outlives a restriction), goes stale silently, puts the
whole corpus in the unencrypted local DB, and duplicates what MR 4018 is trying to make official.
Revisit only if A fails for retrieval quality, and then scoped, refreshed, and with the guild's
knowledge.

## Decisions

1. **Entry point is a slash command, not a keyword.** `/confluence <question>` in
   `.opencode/commands/confluence.md`, frontmatter `agent: docs-finder`, `subagent: true`.
   Running it starts the agent in a child session: all page reading happens there, only the
   cited answer returns to the main session. The command is visible in the transcript, so the
   mode is never ambiguous.
2. **Shipped in the kit, inert by default.** The agent, the command and the MCP entry live in
   the kit's `config/` (symlinked to `~/.config/opencode`), so any developer using the kit can
   enable it against their own Atlassian account. The server entry ships with `disabled: true`
   and its tools are denied globally, so nothing connects and the agent has no tools until the
   user enables the server and completes OAuth. Separation from personal projects therefore
   rests on three things — opt-in, an explicit command, and the user's own grant — not on the
   tooling being physically absent. The kit stores no credentials; every user authenticates
   separately and is attributed separately in the audit log.
3. **Two-pass reading.** Triage on titles and `detail: "summary"`, then read the shortlist with
   `detail: "full"`. Budget: up to 10 pages read in full per question; going deeper is an
   explicit follow-up, never automatic. An `outline` detail level was assumed during design but
   its existence as a parameter is unconfirmed, so v1 does not use it.
4. **Citation or "not found".** Every claim carries page/issue URL, section heading and a
   verbatim excerpt. A claim that cannot be quoted is reported as not found. This — not
   "I read the whole page" — is the guarantee.
5. **Markdown is the default page format.** Macro-bearing content can be lost in conversion
   (`lostFeatures` includes `ac:structured-macro`). Re-read in `html` only when the body
   visibly references an issue or macro, so nothing disappears silently; no attempt is made to
   follow the referenced issues unless the question is about them.
6. **The two sources are searched independently and reported independently.** Two headings,
   Confluence and Jira; a heading with no hits says so explicitly rather than disappearing. No
   "where they disagree", no ranking of one against the other, no synthesis. If the answer is
   only in Jira, only Jira is reported.
7. **Tool surface is an allowlist, not a deny list**: `searchConfluence`,
   `searchJiraIssuesUsingJql`, `getConfluenceContent`, `getJiraIssue`,
   `listJiraIssueComments`. Everything else from the server is denied — especially
   `downloadConfluenceAttachment`, `exportConfluenceContent`,
   `getConfluencePublicLinkStatus` and any write tool. Confluence comments are out of v1:
   `listConfluenceComments` is a deferred tool reachable only through `discover` +
   `executeRead`, and allowing those would also expose the attachment, export and public-link
   tools.
8. **No subagents, no shell, no edit, no webfetch.** `subagent: deny`; the agent returns text
   only. Aligns with SW-110508 (subagent tool restrictions) rather than fighting it.
9. **Restricted content is invisible, not negotiable.** If a page or issue cannot be opened, it
   is dropped silently: not mentioned, not speculated about, not reached by another route, and
   nobody is asked to grant access. The agent has no business generating permission requests to
   colleagues or admins.

## Left to the builder

- Exact MCP tool IDs and permission action shapes in V2 (`<server>_<tool>` form) — verify
  against the live registry before writing the allowlist.
- Whether `getConfluenceContentDescendants` is stable enough to use, or whether CQL
  `ancestor = <id>` should be the only enumeration path.
- Whether `detail: "outline"` exists at all. If it does, it is worth reintroducing for long
  pages; until then triage relies on `summary`.
- Which spaces the CQL sweep starts from when the user names no space; default is all visible
  spaces, ordered by title/body match then recency.
- The triage prompt itself: how many candidates to list, and the rule for cutting to 10.
- Token budget guardrails inside the child (steps limit) so a runaway question cannot loop.

## Security note to carry forward

Read-only, zero-credit, project-scoped and attributable. The residual exposures are: content in
the local session DB, content in the model provider's context, and the audit log's existence.
None of them is removable by configuration, and none should be described as such.
