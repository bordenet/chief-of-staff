# Chief of Staff

**Portable orchestration protocol for AI coding agents.** One intake door
(`CoS:`), a frontier orchestrator, lesser-model workers, and independent QA —
installed into any project the same way
[golden-agents](https://github.com/bordenet/golden-agents) installs guidance
files.

[![Self-test](https://github.com/bordenet/chief-of-staff/actions/workflows/self-test.yml/badge.svg)](https://github.com/bordenet/chief-of-staff/actions/workflows/self-test.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)

---

## The Problem

Every multi-agent project invents its own coordinator rules. Copies drift.
Private engagement playbooks leak into public trees. Implementer and QA end up
in the same chat. The operator re-explains the intake door on every harness.

## The Fix

This repository is the **source of truth** for a public-safe Chief-of-Staff
kit. Projects embed a stamped copy under `docs/cos/`. Refreshing the kit is an
installer command, not a manual paste.

```text
CoS: <project> <directive>
```

---

## Quick Start

```bash
git clone https://github.com/bordenet/chief-of-staff.git ~/.chief-of-staff
```

Then tell your AI assistant:

> Read `~/.chief-of-staff/AGENTS.md` and run
> `adopt-cos.sh --adopt --path <this-project> --harness`

Or run the installer yourself:

```bash
~/.chief-of-staff/adopt-cos.sh --adopt --path ~/my-project --harness
```

**[→ Full Usage Guide](docs/USAGE.md)** | **[→ How It Works](docs/HOW-IT-WORKS.md)**

---

## What Gets Created

```text
my-project/
├── docs/cos/
│   ├── SKILL.md       # CoS: intake skill (portable)
│   ├── shorthand.md   # Invocation, roles, public/private boundary
│   └── operating.md   # Portable rules + project queue section
├── .claude/skills/chief-of-staff/SKILL.md   # with --harness
└── .agents/skills/chief-of-staff/SKILL.md   # with --harness
```

Stamped files carry:

```markdown
<!-- COS:stamp version=0.1.0 source=bordenet/chief-of-staff -->
```

`operating.md` keeps two regions:

| Marker | Owner | On `--upgrade --apply` |
| --- | --- | --- |
| `<!-- COS:portable:… -->` | this repo | Replaced |
| `<!-- COS:project:… -->` | the consumer project | Preserved |

---

## Upgrade (drift fix)

```bash
~/.chief-of-staff/adopt-cos.sh --upgrade --path ~/my-project
~/.chief-of-staff/adopt-cos.sh --upgrade --path ~/my-project --apply --harness
```

`--upgrade` is dry-run until you pass `--apply`. Project queue text inside the
`COS:project` markers survives the refresh.

---

## Self-test

```bash
./adopt-cos.sh --self-test
```

---

## Public / private boundary

This kit is public. **Never reference a private repository from a public
tree.** Project-local placement that names a private codebase belongs only
inside that private repository — not in these templates.

---

## Related

| Project | Role |
| --- | --- |
| [golden-agents](https://github.com/bordenet/golden-agents) | Self-maintaining `AGENTS.md` / module guidance |
| [spindle](https://github.com/bordenet/spindle) | Offline dreaming over coding-agent sessions |

Chief of Staff coordinates the *work*. Spindle proposes what memories and
skills should learn from failed work. Golden Agents keeps instruction files
small enough to follow.
