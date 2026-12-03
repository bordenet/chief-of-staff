# How Chief of Staff works

`adopt-cos.sh` installs local files. It performs no network requests.
Your coding assistant reads those files to coordinate work using the
tools, permissions, and sessions available to it.

| Installed file | Purpose |
| --- | --- |
| `docs/cos/SKILL.md` | How to invoke Chief of Staff and confirm the project |
| `docs/cos/operating.md` | Workflow and space for the project's queue |
| `docs/cos/packet.py` | Local Git reservation and acceptance verification |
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

## Session budget

The portable operating note requires every coordinator status report to
include `Session: CONTINUE` or `Session: FRESH REQUIRED`. Fresh is
required after a successive-packet closeout, after the thread already
carried implement + review + publish, after push/merge approvals were
consumed, or when context is too crowded for a safe next packet. On
`FRESH REQUIRED`, the coordinator stops starting the next packet and
prints a pasteable resume prompt. Prefer `CONTINUE` only for short
reconcile, status, or single-packet closeout with headroom.

## How the related tools fit

Golden Agents keeps project instructions in manageable files. Chief of
Staff adapts its pattern of installing an upstream template and preserving
local sections. Spindle reviews coding sessions later and proposes memory
or skill changes. Its own repository uses Chief of Staff to manage milestone
work. The tools can be used independently.
