# How Chief of Staff works

`adopt-cos.sh` installs local files. It performs no network requests.
Your coding assistant reads those files to coordinate work using the
tools, permissions, and sessions available to it.

| Installed file | Purpose |
| --- | --- |
| `docs/cos/SKILL.md` | How to invoke Chief of Staff and confirm the project |
| `docs/cos/operating.md` | Workflow and space for the project's queue |
| `docs/cos/packet.py` | Local Git reservation, acceptance verification, and archive checks |
| Optional `.claude/skills/…` and `.agents/skills/…` | Copies of the same skill for discovery |
| Existing `docs/cos/shorthand.md` | A pointer that preserves links from older installations |

Managed files carry the release version. In `operating.md`, the installer
refreshes the `COS:portable` block and preserves the `COS:project` block.
The project block holds the queue and any local project rules.

## What a review checks

The coordinator seals a packet with the agreed scope and the checks the
reviewer should run. The reviewer uses a separate session, checks the
specific commit, and cites the results. The coordinator compares the
acceptance record with the sealed packet and verifies the candidate's
Git history and changed paths. See the [packet guide](PACKETS.md).

The tool validates the record and Git objects locally. Session identity
and the authenticity of cited evidence come from the coding tool's
dispatch records, the operator's handoff, or the project's CI. The kit
leaves merge approval with the operator. A project that wants a required
merge check must configure its own branch protection and source of
trusted evidence.

The Git reservation coordinates linked worktrees and other sessions using
the same Git repository. For separate clones, use a single coordinating
checkout or a project-managed external reservation.

## Worker placement and replies

The coordinator verifies each worker's actual host or cloud environment
before assigning or resuming work, replying with a next action, or handing
off a packet. The next action must fit that session's tools, permissions,
approved data exposure, and isolation.

When a worker has a question about work it owns, the coordinator answers
in the original session, records delivery, and checks the worker's return.
The operator still decides changes to scope or authority and helps when the
coordinator needs access only the operator can provide.

## Costly loops and auth pin

On a costly retry loop or operator "loop / WTF / stop" language, the
coordinator freezes and asks Matt for help (Perplexity.ai / Instinct.ai)
instead of burning tokens. That ask is **one** fenced markdown code block
written for **external** models (no private repos, no AWS account access):
generalize, critical thinking, public-docs procedures, exact blocker,
questions, constraints — never private paths, thrash dumps, or vague lip
service. Interactive login and session-pin work use an attempt budget of
`0/1`. After Matt signals signed-in or passkey, the coordinator runs
pin/assert only — no CDP thrash. Unclear AAM vs Identity Center
permission-set blocks escalate to Matt, not more browser drives.

## Session budget

The coordinator runs the installed `packet.py session-budget` command on
observed context, reconstruction cycles, and packet or approval boundaries.
Every coordinator report includes `Session: CONTINUE` or
`Session: FRESH REQUIRED`. Status reports can reuse the decision while
the observations stay the same. At 85% measured context, a provider warning,
unsafe crowding, or two documented reconstruction cycles without progress,
the coordinator starts the handoff. Routine waits for provider results can
continue below the pressure triggers.

On `FRESH REQUIRED`, the outgoing coordinator records the checkpoint and
pauses new effects. It uses the coding tool's authorized native interface
to start one clean session. When a Git reservation is active,
`packet.py transfer` atomically hands the same packet to the verified
successor after checkpoint readback. The successor remains read-only
until it independently confirms the new claim names it as owner. An
unresolved launch stays fenced while the coordinator checks the provider.
If native creation is unavailable or unapproved, the coordinator provides
a resume prompt for the operator.

An authorized Codex archive follows the first verified action by the
successor. `packet.py archive-ready` matches the saved launch, transfer,
and current observations and produces an expiring decision for the exact
outgoing task and host. `archive-reserve` admits one native archive attempt.
The operator supplies a fresh archived-state readback to `archive-verify` before closing the
rollover. See the [archive record formats](PACKETS.md#rollover-archive-records).

## How the related tools fit

Golden Agents keeps project instructions in manageable files. Chief of
Staff adapts its pattern of installing an upstream template and preserving
local sections. Spindle reviews coding sessions later and proposes memory
or skill changes. Its own repository uses Chief of Staff to manage milestone
work. The tools can be used independently.
