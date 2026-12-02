# How Chief of Staff Works

> **TL;DR:** `adopt-cos.sh` only writes Markdown. Your AI coding assistant
> reads those files and coordinates work. The script does not dispatch agents,
> open PRs, or touch credentials.

## Two separate things

1. **The installer** (`adopt-cos.sh`) — Copies stamped templates into a
   project. Auditable. No network calls. No side effects beyond the files it
   names.
2. **Your AI coding assistant** — Reads `docs/cos/` when you type `CoS:` and
   runs the orchestration protocol (reconcile, dispatch, QA, closeout).

```text
adopt-cos.sh          docs/cos/*.md           Your AI assistant
Creates text files -> Instructions for AI -> Coordinates workers
Safe, auditable       Plain text              Real session actions
```

## Markers

Portable regions are owned by this repository:

```markdown
<!-- COS:portable:start -->
… refreshed on upgrade …
<!-- COS:portable:end -->
```

Project regions are owned by the consumer:

```markdown
<!-- COS:project:start -->
… preserved on upgrade …
<!-- COS:project:end -->
```

Every installed file also gets a stamp:

```markdown
<!-- COS:stamp version=0.1.0 source=bordenet/chief-of-staff -->
```

## Why embed copies

Agents load project-local files. A central clone at `~/.chief-of-staff` is the
authoring and upgrade source; the embedded `docs/cos/` copy is what a session
on that repo actually reads. That is the same split
[golden-agents](https://github.com/bordenet/golden-agents) uses between
`~/.golden-agents` and per-project modules.

## Public-safe by construction

Templates never name private repositories. Consumer projects that are public
must keep private engagement names out of their `COS:project` sections too.
