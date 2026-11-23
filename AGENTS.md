# AGENTS.md

## What this repo is

A collection of plain-Markdown agent skills for OpenCode, Pi, and Antigravity CLI. No build system or external dependencies; editing `.md` files IS the workflow. The exceptions are bundled stdlib Python scripts in `copilot-models` and `cleanup-machine` plus a stdlib repo validator in `scripts/check_repo.py` (see below).

## Repo structure

```
skills/
├── scripts/check_repo.py            # stdlib validator for frontmatter, links, README, and tests
└── skills/
    ├── <skill-name>/SKILL.md        # required entry point for every skill
    ├── <skill-name>/                # optional reference files alongside SKILL.md
    ├── <skill-name>/scripts/        # optional executable helpers (rare; stdlib only)
    └── <skill-name>/tests/          # optional offline unittest suite for bundled scripts
```

No `package.json`, no manifests, no lockfiles, no dependencies. Bundled scripts must run with the system interpreter alone.

## Developer commands

- Full repo validation (frontmatter, relative links, README table, Python syntax, and all skill unit tests):
  `PYTHONDONTWRITEBYTECODE=1 python3 scripts/check_repo.py`
- Fast check without running unit tests:
  `PYTHONDONTWRITEBYTECODE=1 python3 scripts/check_repo.py --skip-tests`
- Individual skill unit tests:
  `PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s skills/<skill>/tests -v`

## Skill file format

Every skill directory must contain a `SKILL.md` with YAML frontmatter:

```yaml
---
name: skill-name
description: What it does. Use when <specific triggers>.
argument-hint: "[optional]"
allowed-tools: Read Grep Glob Bash Edit Write
---
```

- **Description** is the only field an agent reads when selecting a skill — max 1024 chars, third person, triggers must be explicit.
- **`allowed-tools`** is required and must be non-empty; scope it to the tools the skill actually needs.
- **Keep `SKILL.md` as short as the skill allows.** Favour progressive disclosure: split large or rarely-needed content into sibling reference files (e.g., `REFERENCE.md`, `EXAMPLES.md`). There is no hard line limit — brevity is a goal, not a gate.
- Reference `.md` files must be **direct siblings of `SKILL.md`** (one level deep in the skill folder, no nested reference subdirectories).
- No time-sensitive content in skill files.
- `disable-model-invocation: true` marks a skill as user-invoked only (e.g. `zoom-out`, `retro`); it does not change whether the body is a workflow.
- When one skill depends on another, explicitly load its instructions before following them: use the harness's skill loader, or discover and read its `SKILL.md` plus needed sibling references. Do not rely on prose naming the skill or assume every harness has a `Skill` tool. If a dependency is user-invoked only, tell the user to invoke it and stop at that boundary.

## Installing skills

**OpenCode** — `~/.config/opencode/opencode.json`:
```json
{ "skills": { "paths": ["~/Code/skills/skills"] } }
```

**Pi** — `~/.config/pi/agent/settings.json`:
```json
{ "skills": ["~/Code/skills/skills"] }
```

**Antigravity CLI** — `~/.gemini/config/skills.json`:
```json
{ "entries": [{ "path": "~/Code/skills/skills" }] }
```

## Key non-obvious conventions

**GLOSSARY.md** (repo root): defines the domain vocabulary for this collection — canonical terms, `_Avoid_` synonyms, relationships, and flagged ambiguities. Read it before editing skills or adding new ones to stay consistent with established language.

**TDD skill** (`skills/tdd/`): tests use public interfaces only — never test internals, never query the DB directly to verify state, mock only at system boundaries (external APIs, DB, time/randomness). Vertical slices: one test → one implementation → repeat. Never refactor while RED.

**grill-with-docs skill** (`skills/grill-with-docs/`): `GLOSSARY.md` is a glossary only — no specs, no implementation notes. ADRs live in `docs/adr/` with sequential numbering (`0001-slug.md`), created lazily on first use. Create an ADR only when the decision is hard-to-reverse, surprising without context, and the result of a real trade-off.

**submit-draft-pr skill**: Preserve the repo template while adding a compact visual summary, observed before/after evidence, and merge danger (reversibility and blast radius). Never invent evidence. After creating the PR, always print a manual action note — Copilot reviews cannot be requested via the API.

**code-review / submit-pr-review split**: `code-review` is side-effect-free analysis along independent Correctness, Standards, and Spec axes; it never posts or collapses the axes into one verdict. `submit-pr-review` is the GitHub submission wrapper that converts those findings into Approve or Request Changes, requires exact human approval, and only then posts the PR review. The axis lives in `code-review` output only — the posted PR review drops it and organizes findings by actionability (Must fix / Should verify / Suggestions). See `skills/submit-pr-review/REVIEW-FORMAT.md` for the emoji-prefixed prose finding format.

**to-prd skill**: Requires `docs/agents/issue-tracker.md` to exist in the target project before publishing.

**to-issues skill**: Persist HITL (human-in-the-loop) or AFK (fully automated) in each published issue. Only AFK issues get automation-ready labels; HITL issues require the stated human checkpoint. Publish in dependency order so real issue IDs can be referenced in "Blocked by" fields.

**copilot-models skill**: The first skill with an executable script (`scripts/copilot_models.py`, Python stdlib only), because polling the live Copilot `/models` API and diffing it against Pi's catalog is deterministic and touches a credential. The script reads Pi's stored Copilot token and must never print it. It must also never echo `models.json`, which can hold API-key resolvers: its `--overrides --write` mode merges only `providers.github-copilot.modelOverrides`, atomically, with no backup copy (a `.bak` would escape the dotfiles gitignore). The skill is read-only by default; it edits tiers, task-model preferences, or limit overrides only with explicit approval. Offline tests: `PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s skills/copilot-models/tests -v`.

**retro skill**: User-invoked, session-evidence-based environment review. Daily mode samples today's accessible sessions for the current repo. Propose first; apply only selected changes, with separate explicit approval for global scope. No automatic commits or publication.

**cleanup-machine skill**: User-invoked, cross-session counterpart to `cleanup-session`. Report first, then remove only targets approved by exact row. Machine- or employer-specific roots, private repository patterns, and protected paths belong in the local profile `${XDG_CONFIG_HOME:-~/.config}/cleanup-machine/profile.md`, never in this repo. Snapshots record sizes and counts only. Its `scripts/cleanup_inventory.py` (stdlib, read-only) inventories worktrees into a private, digest-pinned run manifest; `recheck` re-validates only approved manifest IDs against the report's identity and settings. Offline tests: `PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s skills/cleanup-machine/tests -v`.

**implement-spec skill**: User-invoked whole-spec coordination for GitHub issues. Use a dedicated `spec/<slug>` aggregation branch from an approved pinned base, not the shared integration branch. Sequential by default; parallel workers need explicit approval and pre-approved issue test plans. Release dependencies only after verification (integration, green checks, AC evidence, and required human/manual checkpoints). Preserve HITL gates, serialize merges, retain worktrees, and hand back without automatic push, PR creation, issue closure, or cleanup.

## Credits

`code-review`, `tdd`, `grill-me`, `grill-with-docs`, `zoom-out`, `handoff`, `to-issues`, `to-prd`, `retro`, `implement-spec`, and `write-a-skill` are adapted from [mattpocock/skills](https://github.com/mattpocock/skills) (MIT). Skills conform to the [Agent Skills standard](https://agentskills.io/specification).
