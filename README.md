# Chief of Staff

Chief of Staff gives your AI coding assistant a routine for coordinating
a project. It records what you asked for, who is working on it, and what
needs to be checked before you approve the change.

Imagine you ask your assistant to make a setup guide easier to follow.
One session revises the guide. A second session tries the steps from a
clean checkout and reports where it succeeded or got stuck. The project
keeps a short record so you can pick up the work later.

This kit installs instructions and a small command-line tool in a Git
project. Each piece of work gets a short brief called a packet. It lists
the agreed change and how the reviewer will check it.

Your coding assistant needs access to separate sessions for
independent review. You can also arrange those sessions yourself.
You decide when a change is merged.

## Try it in a project

If you already work with an AI coding assistant, open your project and ask it:

> Please set up Chief of Staff in this project. Use the installer from
> https://github.com/bordenet/chief-of-staff. Preview the changes and show
> me which files it would add or update.

If you prefer the terminal, open it in the project you want to set up.
You need Git and Bash for installation. The packet tool also needs
Python 3.9 or newer.

```bash
git clone https://github.com/bordenet/chief-of-staff.git ~/.chief-of-staff
~/.chief-of-staff/adopt-cos.sh --adopt --path . --harness --dry-run
~/.chief-of-staff/adopt-cos.sh --adopt --path . --harness
```

Tell your assistant what you want to accomplish:

```text
CoS: -- Make the setup guide easier for a first-time contributor to follow.
```

If your assistant misses the cue, ask it to read `docs/cos/SKILL.md` and
`docs/cos/operating.md` directly. The operating guide has a queue where
your team can see what is ready, in progress, or waiting for a decision.

## Keep your copy current

Run these commands from your project after updating the installer checkout.
The first compares your installed files to the installer you have. The
second previews the upgrade. The third applies it.

```bash
~/.chief-of-staff/adopt-cos.sh --check --path .
~/.chief-of-staff/adopt-cos.sh --upgrade --path .
~/.chief-of-staff/adopt-cos.sh --upgrade --path . --apply
```

The installer preserves the marked queue in `docs/cos/operating.md`.
It stops if it can no longer tell where the queue starts and ends.
[Installation and troubleshooting](docs/USAGE.md)

## Read more

- See what gets installed and how review works. [How it works](docs/HOW-IT-WORKS.md)
- Define a piece of work and record the review. [Packet guide](docs/PACKETS.md)
- Maintain the guidance your assistant reads when it opens a project. Chief of Staff borrows its install-and-refresh pattern from [Golden Agents](https://github.com/bordenet/golden-agents).
- Review past coding sessions for recurring issues and get proposed improvements to memories or skills. [Spindle](https://github.com/bordenet/spindle) also uses Chief of Staff in its own repository.

[MIT license](LICENSE)
