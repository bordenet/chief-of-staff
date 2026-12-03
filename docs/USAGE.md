# Install and update Chief of Staff

Run these commands in the Git project you want to set up. The installer
requires Bash 3.2 or newer and standard Unix utilities. Git and Python 3.9
or newer are required for the [packet tool](PACKETS.md).

```bash
git clone https://github.com/bordenet/chief-of-staff.git ~/.chief-of-staff
~/.chief-of-staff/adopt-cos.sh --adopt --path . --harness --dry-run
~/.chief-of-staff/adopt-cos.sh --adopt --path . --harness
```

- `--path` accepts any existing target directory.
- `--harness` adds copies in `.claude/skills/chief-of-staff/` and
  `.agents/skills/chief-of-staff/`. Skill discovery and dispatch depend on
  the coding tool and its configuration.
- If discovery misses a request, ask your assistant to read
  `docs/cos/SKILL.md` and `docs/cos/operating.md` explicitly.

## Choose a project when you ask

Use `CoS: -- <directive>` for the current repo. When you have more than one
checkout open, use `CoS: <confirmed project name> -- <directive>`. The
assistant should ask for a directory or project name if the target is unclear.

## Forward a worker reply

Include the packet and originating session when you forward a worker's
question or handoff. The coordinator checks the worker's placement and
replies in that session when it can continue within scope. It asks for a
specific decision or access when it needs your authority.

## Session budget in status reports

Every CoS status report includes `Session: CONTINUE` or
`Session: FRESH REQUIRED`. On `FRESH REQUIRED`, the coordinator saves a
short handoff, pauses new actions, and uses authorized native session
creation when available. The new coordinator verifies the exact checkpoint
and confirms its ownership before it resumes work. If native creation is
unavailable or unapproved, the outgoing coordinator gives you the saved
handoff location and a prompt for a fresh session.

The installed `docs/cos/operating.md` lists the observations accepted by
`packet.py session-budget`. The command reports a decision and reason.
The coordinator carries out the launch and verifies the provider's result.

## Update a consumer

Update your installer checkout first, then run:

```bash
~/.chief-of-staff/adopt-cos.sh --check --path .
~/.chief-of-staff/adopt-cos.sh --upgrade --path .
~/.chief-of-staff/adopt-cos.sh --upgrade --path . --apply
```

`--check` returns 0 for a current installation and 1 for drift or an error.
It checks managed file contents as well as the version stamp. Use
`--check --harness` to check for both optional skill copies. Previews and
checks write nothing. Upgrades refresh existing skill copies automatically.

The installer saves uniquely named backups of replaced files beside their
originals. It prepares all new contents before replacing any managed file.
Review your working tree before committing and keep those copies local.
An interrupted upgrade can be rerun. If an interrupted installer
leaves `.cos-install.lock`, remove the empty directory only after confirming
the installer has stopped. Run upgrades when the queue editor is idle.

If `operating.md` has broken markers or extra text outside its two marked
sections, restore the boundaries using your file history and put
project-specific notes inside the project section. Then preview again.
For an unmanaged file, review and save its contents separately before
moving it aside. The installer will then offer to create the managed copy.
In particular, Golden Agents has shipped its own unstamped CoS notes.
Keep any project-specific rules from those notes when migrating them.

## Run the repository checks

```bash
./adopt-cos.sh --self-test
python3 -m unittest discover -s tests
```
