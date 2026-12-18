# SYM01/skills

Personal skill hub for daily tasks across Claude Code, Codex, Cursor, and any other agent that supports the [open agent skills](https://github.com/vercel-labs/skills) spec.

## Install

Install all skills from this hub:

```bash
npx skills add SYM01/skills
```

Other useful variants:

```bash
# List available skills without installing
npx skills add SYM01/skills --list

# Install a single skill
npx skills add SYM01/skills --skill plan-doctor

# Install into a specific agent (e.g. Claude Code)
npx skills add SYM01/skills -a claude-code

# Non-interactive (CI / scripting)
npx skills add SYM01/skills --skill plan-doctor -a claude-code -y
```

## Skills

| Skill | Description |
| --- | --- |
| [brainstorm](skills/brainstorm/SKILL.md) | **Explicit invocation only** (`/brainstorm`). Competitive multi-agent brainstorm: 3 teammates each solve the *whole* task independently, cross-review with blocking verdicts (`MUST_REJECT` / `MUST_REVISE` / `PASS`), iterate until all pass or the team converges, and the lead consolidates a rated final report. |
| [incident-report](skills/incident-report/SKILL.md) | Bilingual (EN / 中文) self-contained HTML incident / intrusion report template (briefing deck, detailed report, timeline and kill-chain figures, PDF export), plus redaction guidance and a password-locked, watermarked per-recipient packer. |
| [plan-doctor](skills/plan-doctor/SKILL.md) | Reviews and hardens engineering plans against a standard checklist (dependency currency, parallel execution, formatter/linter/type-check completion gate, API contracts for multi-module APIs, design tokens for UI work, task files for long plans). |

## Adding a new skill

Drop a directory under `skills/<name>/` containing a `SKILL.md` with YAML frontmatter (`name`, `description`). That's the whole contract — `npx skills` auto-discovers it.
