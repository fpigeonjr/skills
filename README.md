# skills

My personal collection of agent skills for [Pi](https://github.com/badlogic/pi-mono), [OpenCode](https://github.com/sst/opencode), and Antigravity CLI (`agy`). These are skills I use daily for GitHub workflow automation and software engineering.

## Installation

### Pi

Add to `~/.config/pi/agent/settings.json`:

```json
{
  "skills": ["~/Code/skills/skills"]
}
```

Then clone this repo:

```bash
git clone https://github.com/fpigeonjr/skills ~/Code/skills
```

Skills are auto-discovered at startup. Use `/skill:name` to invoke any skill explicitly.

### OpenCode

Add to `~/.config/opencode/opencode.json`:

```json
{
  "skills": {
    "paths": ["~/Code/skills/skills"]
  }
}
```

### Antigravity CLI (`agy`)

Add to `~/.gemini/config/skills.json`:

```json
{
  "entries": [
    {
      "path": "~/Code/skills/skills"
    }
  ]
}
```

You can add an `"exclude"` array inside the entry to skip harness-specific skills (e.g. `copilot-models`) or avoid name overlap with built-in slash commands such as `/goal` and `/grill-me`.

## Skills

Organization-specific journal, sprint, ticket, provider, and fleet workflows are maintained separately in the GFE collection. This repository contains the reusable skills; moving a skill does not erase its prior Git history.

| Skill | Description |
|---|---|
| [`address-review-comments`](skills/address-review-comments/SKILL.md) | Collect all open PR review threads, investigate each one, apply valid changes, push, and reply to every thread with a summary. |
| [`monitor-ci`](skills/monitor-ci/SKILL.md) | Check or poll GitHub Actions CI — instant snapshot, run polling, or E2E-specific monitoring. |
| [`submit-draft-pr`](skills/submit-draft-pr/SKILL.md) | Create a draft PR using the repo template, with a visual summary, before/after evidence, merge danger, labels, and assignment. |
| [`release-pr`](skills/release-pr/SKILL.md) | Poll CI on a draft PR until all checks pass, then convert it to ready-for-review. |
| [`code-review`](skills/code-review/SKILL.md) | Review any diff independently for correctness, repository standards, and fidelity to its originating spec. |
| [`submit-pr-review`](skills/submit-pr-review/SKILL.md) | Turn a code review into an approved GitHub PR review, require exact human approval, then submit it. |
| [`tdd`](skills/tdd/SKILL.md) | Test-driven development with red-green-refactor loop, vertical slices, and behavior-focused tests. |
| [`grill-me`](skills/grill-me/SKILL.md) | Interview-style session that stress-tests a plan, resolving each branch of the decision tree one question at a time. |
| [`grill-with-docs`](skills/grill-with-docs/SKILL.md) | Like `grill-me`, but challenges your plan against the existing domain model and updates `GLOSSARY.md` and ADRs inline. |
| [`write-adr`](skills/write-adr/SKILL.md) | Draft a consequential architecture decision using the target repository's ADR conventions, or a minimal fallback when none exist. |
| [`zoom-out`](skills/zoom-out/SKILL.md) | Map all relevant modules and callers for an unfamiliar area of code, using the project's domain vocabulary. |
| [`handoff`](skills/handoff/SKILL.md) | Compact the current conversation into a handoff document for a fresh agent session to pick up. |
| [`to-prd`](skills/to-prd/SKILL.md) | Synthesize the current conversation context into a PRD and publish it to the project issue tracker. |
| [`to-issues`](skills/to-issues/SKILL.md) | Break a plan or PRD into independently-grabbable GitHub issues using tracer-bullet vertical slices. |
| [`write-a-skill`](skills/write-a-skill/SKILL.md) | Create new agent skills with proper structure, progressive disclosure, and bundled reference files. |
| [`goal`](skills/goal/SKILL.md) | Drive a GitHub issue to completion through a human-checkpointed red-green loop — confirms the test plan upfront, runs TDD cycles until all AC are met and checks are green, then hands back for review before any PR is opened. |
| [`implement-spec`](skills/implement-spec/SKILL.md) | Coordinate a GitHub spec's dependency graph on an isolated spec branch, with human gates and sequential execution by default. |
| [`init`](skills/init/SKILL.md) | Create or update `AGENTS.md` for a repository by exploring the codebase and extracting high-signal guidance for future agent sessions. |
| [`cleanup-machine`](skills/cleanup-machine/SKILL.md) | Weekly, report-first sweep of stale worktrees, branches, caches, session logs, and containers across the machine; removes only exactly approved targets. Ships a read-only stdlib inventory script with offline tests. Machine specifics live in an uncommitted local profile. |
| [`cleanup-session`](skills/cleanup-session/SKILL.md) | Inventory and safely remove disposable leftovers from a single coding session (worktrees, branches, caches, temporary artifacts, and local services) after explicit approval. |
| [`retro`](skills/retro/SKILL.md) | Review a session or today's repo sessions and propose evidence-backed environment improvements; apply only the changes you select. |
| [`copilot-models`](skills/copilot-models/SKILL.md) | Poll GitHub Copilot's live model catalog, diff it against Pi, audit Copilot tiers and task-model routing, and generate Copilot limit overrides for `models.json`. Ships a stdlib Python script with offline tests. |
| [`herdr`](skills/herdr/SKILL.md) | Control Herdr TUI workspaces, tabs, panes, commands, and coding agents through the `herdr` CLI when running inside a Herdr-managed pane (`HERDR_ENV=1`). |
| [`herdr-core`](skills/herdr-core/SKILL.md) | Delegate to sub-agents and run long commands through `hc` when running inside the Herdr desktop app (`HC_TERMINAL_ID` set). |
| [`promote-flux-image`](skills/promote-flux-image/SKILL.md) | Safely copy a confirmed container image tag from one Flux `HelmRelease` environment (e.g. staging) to another (e.g. production) with repo-equality, diff, and YAML guards. |
| [`teach`](skills/teach/SKILL.md) | Run a stateful, multi-session teaching workspace — creates HTML lessons, reference cheat sheets, and learning records tailored to a user's mission. |

## Whole-spec implementation

Invoke `/skill:implement-spec <spec-path-or-URL>` in Pi (or `/implement-spec <spec-path-or-URL>` in Antigravity CLI, or load `implement-spec` in OpenCode) with the associated GitHub issues. The skill first proposes the dependency graph, a pinned base, a dedicated `spec/<slug>` branch, test plans, and dispatch/merge permissions for approval. It does not start implementation merely because it was loaded.

Execution is sequential by default. Optional parallel workers require explicit approval and approved per-issue test plans; HITL checkpoints remain human decisions. This complements `/goal` rather than replacing it. The first version supports GitHub issues through the project's tracker configuration; it stops for unsupported trackers instead of treating Jira tickets as GitHub issues.

The result is a verified local spec branch and review handback, not automatic publication. Pushes, PRs, issue closure, and worktree cleanup require separate instructions.

## Daily retrospective

Run `/skill:retro daily` in Pi or `/retro daily` in Antigravity CLI at the end of the day (omit `daily` for the current session, or pass `<session-path>` for a specific one). In OpenCode, explicitly load the `retro` skill and provide the same scope.

Daily mode samples up to five accessible sessions with activity today for the current repository, reports coverage gaps, and presents at most five prioritized improvements. It does not schedule itself or change files until you select proposals. Global changes require separate explicit approval.

## Domain documents and skill dependencies

`GLOSSARY.md` is the canonical domain glossary; multi-context projects use `GLOSSARY-MAP.md`. If a target project still uses `CONTEXT.md` or `CONTEXT-MAP.md`, agree a coordinated rename and update consumers together rather than creating duplicate glossaries.

Skills that depend on another skill explicitly load its instructions through the harness's loader or by reading its discovered `SKILL.md` and needed sibling references. A literal `Skill` tool is not required. User-invoked-only dependencies remain human invocation boundaries.

## Credits

`code-review`, `tdd`, `grill-me`, `grill-with-docs`, `zoom-out`, `handoff`, `to-issues`, `to-prd`, `retro`, `implement-spec`, and `write-a-skill` are adapted from [mattpocock/skills](https://github.com/mattpocock/skills) and used under the MIT License.

The review-at-a-glance PR-body guidance is adapted from Matt Pocock's `pr`, whose visual-summary guidance credits [Dex Horthy's show-me](https://github.com/humanlayer/skills/blob/main/plugins/show-me/skills/show-me/SKILL.md).

Skills conform to the [Agent Skills standard](https://agentskills.io/specification).
