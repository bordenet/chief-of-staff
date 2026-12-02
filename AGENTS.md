# AI Agent Guidelines — chief-of-staff

This repository is the **source of truth** for the portable Chief-of-Staff
protocol. Consumer projects embed stamped copies via `adopt-cos.sh`.

## When the human asks you to install or refresh CoS

1. Prefer a clone at `~/.chief-of-staff` (or this checkout).
2. Preview upgrades: `./adopt-cos.sh --upgrade --path <project>`
3. Adopt new: `./adopt-cos.sh --adopt --path <project> --harness`
4. Apply upgrades: `./adopt-cos.sh --upgrade --path <project> --apply --harness`
5. Run `./adopt-cos.sh --self-test` after changing the installer or templates.
6. Fill or preserve the `<!-- COS:project:… -->` block in the consumer's
   `docs/cos/operating.md` with that project's queue. Do not delete it.
7. Never add private repository names or URLs to templates or public consumers.

## Quality gates (this repo)

1. `./adopt-cos.sh --self-test`
2. `python3 -m unittest discover -s tests`
3. Keep `AGENTS.md` and docs under 250 lines each.
4. Keep private repository references out of templates.

## Layout

| Path | Role |
| --- | --- |
| `adopt-cos.sh` | Installer |
| `templates/docs/cos/` | Files embedded into consumers |
| `docs/USAGE.md` | Human + agent usage |
| `docs/HOW-IT-WORKS.md` | Safety model and markers |
| `docs/PACKETS.md` | Packet and acceptance record formats |
| `VERSION` | Stamp version written into consumers |
