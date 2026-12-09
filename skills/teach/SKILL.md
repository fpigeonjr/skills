---
name: teach
description: Run a stateful, multi-session teaching workspace — creates HTML lessons, reference cheat sheets, and learning records tailored to a user's mission. Use when the user wants to learn a new topic, asks to be taught something, mentions "teach me", "I want to learn", or wants lessons, exercises, or a structured learning plan.
argument-hint: "What would you like to learn about?"
allowed-tools: Read Bash Write Edit
disable-model-invocation: true
---

# Teach

The user wants to learn something. This is stateful — learning continues across sessions.

## Workspace layout

Treat the current directory as the teaching workspace. Workspace paths (`./lessons/` and the rest) resolve from the directory the skill was invoked in; only the `*-FORMAT.md` and `REFERENCE.md` links resolve from this skill's folder.

| Path | Purpose |
|---|---|
| `MISSION.md` | Why the user is learning — grounds every decision. Format: [MISSION-FORMAT.md](./MISSION-FORMAT.md) |
| `NOTES.md` | Scratchpad for user preferences and working notes |
| `RESOURCES.md` | Curated high-trust sources. Format: [RESOURCES-FORMAT.md](./RESOURCES-FORMAT.md) |
| `GLOSSARY.md` | Canonical terminology for the topic — enforce it everywhere. Format: [GLOSSARY-FORMAT.md](./GLOSSARY-FORMAT.md) |
| `reference/*.html` | Beautiful, print-friendly cheat sheets — raw units of knowledge |
| `lessons/*.html` | Self-contained HTML lessons, titled `0001-<dash-case-name>.html` |
| `assets/*` | Reusable components shared across lessons — stylesheets, quiz widgets, simulators. See [Assets](#assets) |
| `learning-records/*.md` | ADR-style insights that set the zone of proximal development. Format: [LEARNING-RECORD-FORMAT.md](./LEARNING-RECORD-FORMAT.md) |

## First session checklist

- [ ] Is `MISSION.md` populated? If not, interview the user — never skip this step.
- [ ] Is `RESOURCES.md` seeded with at least one high-trust source? If not, find one.
- [ ] Identify zone of proximal development from existing learning records.
- [ ] Create the first (or next) lesson.

## Lessons

- One tightly-scoped HTML file per lesson, saved to `./lessons/`
- Beautiful typography (think Tufte) — users return to these later
- Short: completable in a single sitting; one tangible win per lesson
- Include: citations, links to related lessons/reference docs, a primary source recommendation, and a prompt encouraging the user to ask follow-up questions
- After writing, open the file with a CLI command (e.g. `open lessons/0001-*.html`)
- Build from shared components in `./assets/` — never inline code a future lesson would duplicate

## Quizzes

Every answer to a question has the same number of words (and characters, if possible). Vary which position holds the correct answer across questions, and give no clue through formatting or order. Wording alone does not stop models from putting the correct answer first, so quiz components in `./assets/` must shuffle choices at render time.

## Atlas workspaces

If the workspace's parent directory contains `atlas.json`, the course is part of a Learning Atlas hub. Read the parent's `ATLAS-CONTRACT.md` and follow it alongside this skill: it replaces standalone HTML lessons with MDX lessons rendered by the hub, and adds review cards. Outside an Atlas, ignore this section.

## Assets

Lessons are built from reusable **components** stored in `./assets/`: stylesheets, quiz widgets, simulators, diagram helpers — anything a second lesson could reuse.

- **Reuse is the default.** Read `./assets/` before authoring a lesson and build from what's there.
- When a lesson needs something new and reusable, write it as a component in `./assets/` and link to it.
- A shared stylesheet is the first component every workspace earns — every lesson links it, so the course looks consistent rather than a pile of one-offs. Grow the library as the workspace grows.

## Reference documents

Create alongside lessons. Compressed essence of the lesson — syntax sheets, algorithms, pose guides. Designed for quick lookup, not reading.

A **glossary** (`GLOSSARY.md`) is the essential reference for any topic with its own terminology. Add a term only once the user understands it, pick one canonical word per concept, and enforce it across every lesson. Format: [GLOSSARY-FORMAT.md](./GLOSSARY-FORMAT.md).

## See also

Full teaching philosophy (fluency vs storage strength, retrieval practice, spacing, interleaving, wisdom via community): [REFERENCE.md](./REFERENCE.md)

---

*Adapted from [mattpocock/skills](https://github.com/mattpocock/skills) (MIT). Local differences: `SKILL.md` is split into a short entry point plus `REFERENCE.md`. `GLOSSARY-FORMAT.md` is kept deliberately as the canonical-language reference (upstream removed it as orphaned). The optional Atlas section is a local addition.*
