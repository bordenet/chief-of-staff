# Usage Guide

## TL;DR: Tell your AI agent

### One-time setup

```bash
git clone https://github.com/bordenet/chief-of-staff.git ~/.chief-of-staff
```

### Adopt into a project

Open the target project and ask:

> Read `~/.chief-of-staff/AGENTS.md` and adopt Chief of Staff into this
> project with harness skills. Use `--dry-run` first if you want a preview.

Or run:

```bash
~/.chief-of-staff/adopt-cos.sh --adopt --path . --harness
```

### Refresh after upstream changes

```bash
~/.chief-of-staff/adopt-cos.sh --upgrade --path .
~/.chief-of-staff/adopt-cos.sh --upgrade --path . --apply --harness
```

---

## Modes

| Situation | Command | Writes? |
| --- | --- | --- |
| No `docs/cos/` yet | `--adopt --path DIR [--harness]` | Yes (unless `--dry-run`) |
| Stamped kit, outdated | `--upgrade --path DIR` | No (preview) |
| Apply the upgrade | `--upgrade --path DIR --apply [--harness]` | Yes |
| Verify installer | `--self-test` | Temp dir only |

## Safety

| Mode | Backup | Default |
| --- | --- | --- |
| `--adopt` | `operating.md.original` if a file already existed | Writes |
| `--upgrade` | none until `--apply` | Dry-run |
| `--upgrade --apply` | `operating.md.backup` | Writes |
| `--dry-run` | none | Never writes |

`--upgrade` **preserves** the `<!-- COS:project:… -->` block in
`operating.md`. Fill that block with the project's milestone queue and
stricter placement rules.

## What "CoS-ready" means

| Artifact | Purpose |
| --- | --- |
| `docs/cos/shorthand.md` | `CoS:` intake contract |
| `docs/cos/operating.md` | Roles, dispatch, closeout + project queue |
| `docs/cos/SKILL.md` | Skill body for harnesses that load files from docs |
| Optional harness copies | `.claude/skills/…`, `.agents/skills/…` |
| Project packets | Binary acceptance criteria (paths you choose) |

## Invocation after install

```text
CoS: <project> <directive>
CoS: continue the ready milestone
```

See [shorthand template](../templates/docs/cos/shorthand.md).
