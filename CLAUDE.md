# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this repo is

Personal agent-skill hub for SYM01, distributed publicly at `github.com/SYM01/skills` and installed on any machine via:

```bash
npx skills add SYM01/skills
```

It uses the [vercel-labs/skills](https://github.com/vercel-labs/skills) ecosystem. There is no build step, no package.json, no test suite — the deliverables are markdown files (`SKILL.md`) that get loaded into agent context at runtime.

## Repo layout

```
skills/<name>/SKILL.md   ← every skill is a single file at this path
README.md                ← install instructions + table of skills
```

`npx skills` auto-discovers any directory under `skills/` containing a `SKILL.md`. No manifest, no plugin.json, no marketplace.json. Don't add scaffolding the CLI doesn't need.

## SKILL.md authoring contract

Each skill is one file with YAML frontmatter and a markdown body:

```markdown
---
name: <skill-name>            # must match the directory name
description: <one paragraph>  # see below — this is the trigger surface
---

# Body
...
```

**The `description` field is the trigger surface.** Agents (Claude Code, etc.) decide whether to load a skill by matching this text against the user's intent. Write it to maximize recall on the verbs and nouns a user would naturally say — not just "X skill". `skills/plan-doctor/SKILL.md` is the canonical example: it lists every phrasing that should activate it ("make a plan", "outline an approach", "break this down", entering plan mode). Mirror that density when adding new skills.

The body is plain markdown. No required sections, but `plan-doctor` follows a useful shape: *When this skill applies* → *What to do* → *What not to do*. Reuse that structure unless there's a reason not to.

## Adding a new skill

1. `mkdir -p skills/<name>`
2. Write `skills/<name>/SKILL.md` with the frontmatter above.
3. Append a row to the Skills table in `README.md`.
4. Verify locally (next section).
5. Commit and push.

## Verifying locally before pushing

The cheapest end-to-end check that the CLI parses the repo correctly:

```bash
npx --yes skills@latest add ./ --list
```

Expected: every skill under `skills/` is listed with its `description`. If a skill is missing, the frontmatter is malformed or the directory is in the wrong place — fix before pushing.

### Dogfooding the skills inside this repo

`.claude/skills` is a symlink to `../skills`, so every skill in this repo loads as a **project skill** while working here — edits are live, no reinstall step. It's gitignored (local convenience, not part of what's published). Recreate it with:

```bash
mkdir -p .claude && ln -s ../skills .claude/skills
```

Two things to know:

- **New sessions only.** Skills are discovered at session start. After adding a skill or editing frontmatter, restart the session before testing the trigger.
- **A globally installed copy of the same skill wins over the repo copy — verify which one you're testing.** Observed here (Claude Code 2.1.223): with `plan-doctor` present both at `~/.claude/skills/plan-doctor` (installed earlier via `npx skills add`) and via this repo's symlink, `/reload-skills` kept serving the **global** copy's description; edits to the repo copy did not take effect. `brainstorm`, which exists only in this repo, reloaded correctly. So before testing an edit to a skill that is also installed globally, remove or refresh the global copy:

  ```bash
  ls -la ~/.claude/skills/<name>    # is there a global copy?
  npx --yes skills@latest remove <name>
  ```

  Don't assume the repo copy is the one under test. Check the description text you actually get back.

## GitHub repo metadata

The `github.com/SYM01/skills` repo has its description, homepage (`https://skills.sh/SYM01/skills`), and topics already set via `gh repo edit`. If you change the README's headline phrasing or add categories of skills, update the repo description and topics to match — they're visible on the GitHub project page and on `skills.sh`.
