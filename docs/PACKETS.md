# Packets and review evidence

A packet describes one piece of work. The coordinator agrees on the scope,
records the exact starting commit, and keeps this version of the packet
in a trusted location for the reviewer and final check. Keep evidence
outside the candidate commit it describes, such as in a review attachment
or CI artifact.

## Packet format

Create `packet.json` using your own full base commit from
`git rev-parse HEAD`. Criterion and gate names are stable IDs.
A path ending in `/` claims a directory and its descendants. Other paths
name individual files. All paths are relative to the repository root.
Use an empty `gates` object when the project has no required gate commands.

```json
{
  "id": "setup-guide",
  "base": "1111111111111111111111111111111111111111",
  "paths": ["README.md", "docs/setup/"],
  "criteria": {
    "clean-setup": "The documented setup completes from a clean checkout."
  },
  "gates": {
    "tests": "make test"
  }
}
```

From the project checkout, reserve the queue before assigning a worker.

```bash
python3 docs/cos/packet.py claim packet.json --owner coordinator-session
python3 docs/cos/packet.py status
```

An existing reservation blocks a second claim. Share this Git repository
with linked worktrees, or have one coordinating checkout hold the claim
for other clones. After the queue is updated and workers have stopped,
release the exact claim ID printed by `claim` or shown by `status`.

```bash
python3 docs/cos/packet.py release CLAIM_ID
```

If a session is interrupted, inspect `status`, the worker state, and the
candidate branch before clearing or resuming the reservation. Any person
with write access to that Git repository can release a known claim.

## Acceptance record

Give the reviewer the sealed packet and the candidate's full commit ID.
Gather the two session IDs from the coding tool or operator handoff.
The reviewer independently reruns the agreed gates in a clean worktree
at the candidate commit and links each criterion and gate to an observed
result. Compute the packet
digest with `shasum -a 256 packet.json` or `sha256sum packet.json`.

```json
{
  "packet": "setup-guide",
  "packet_sha256": "replace with the SHA-256 digest of the sealed packet file",
  "commit": "2222222222222222222222222222222222222222",
  "implementer": "build-session",
  "reviewer": "review-session",
  "criteria": {
    "clean-setup": {
      "result": "PASS",
      "evidence": "review log, clean checkout setup output"
    }
  },
  "gates": {
    "tests": {
      "command": "make test",
      "exit_code": 0,
      "evidence": "review log, make test output"
    }
  }
}
```

Use stable evidence references available to the person approving the
change. Record failed or missing proof in the queue, then repeat the
review after any fix. Pass the two observed session IDs to the verifier.

```bash
python3 docs/cos/packet.py verify packet.json acceptance.json \
  --head HEAD --claim CLAIM_ID --implementer build-session --reviewer review-session
```

`--head` defaults to the checked-out commit. For a pull request, use its
current head commit from the hosting service. Run verification again if
the head moves. `--claim` compares the packet to the active reservation.
When verifying from another clone, use a trusted copy of the sealed packet.
The verifier requires the exact packet digest, an
allowed diff from its base, distinct observed session IDs, matching
criterion and gate IDs, a PASS per criterion, and exit code 0 for each
sealed gate. It reads gate commands as data. Actual execution and review
of the cited evidence happen independently.

## Rollover archive records

Use these commands for an authorized native Codex rollover after the
successor verifies transfer and starts the agreed action.

```bash
python3 docs/cos/packet.py archive-ready INTENT.json TRANSFER.json READBACK.json FERRY
python3 docs/cos/packet.py archive-reserve INTENT.json DECISION.json
python3 docs/cos/packet.py archive-verify INTENT.json DECISION.json RESULT.json
```

Keep the saved intent, transfer, evidence, decision, and attempt log in
protected records outside the project checkout. Use one canonical intent
file in the approved owner-only directory throughout the rollover.
Populate live fields from exact native provider and Git queries and
protected ownership. These
commands validate the records and actual ferry bytes locally. The outgoing
coordinator or its designated operator authenticates the source records,
confirms current authority, and performs the native archive.

Each top-level object includes the same `case`, `correlation`, and full
lowercase Git `checkpoint`. The source and replacement are objects with
exact native `taskId` and `hostId` values, even when the tasks share a host.
All timestamps are UTC in `YYYY-MM-DDTHH:MM:SS[.ffffff]Z` format. Give
observations their capture time. Preserve the original event times when
refreshing them. Every live `observedAt` must be under 120 seconds old and
at or before now. Use a synchronized clock on the verifying host.

**`INTENT.json`** adds these fields to the common fields.

| Field | Value |
| --- | --- |
| `provider`, `archiveAuthorized` | `"codex"` and `true` for an authorized archive |
| `source`, `sourceWorktree`, `replacementWorktree` | The exact outgoing task and the two distinct canonical absolute checkout paths |
| `recordDirectory` | Canonical absolute path of the approved owner-only intent directory |
| `ferrySha256`, `nextAction`, `reservedAt` | SHA-256 of the saved ferry, exact approved action, and reservation time |
| `launch` | `correlation`, `status: "created"`, exact `replacement`, and `acceptedAt` from the native launch response |

**`TRANSFER.json`** adds the exact `source` and `replacement`,
`ownershipReceipt`, and `transferredAt`. Use the new active Git claim ID or
the equivalent protected project ownership receipt. Use the confirmed
transfer time.

**`READBACK.json`** adds these six objects to the common fields. Use
fresh direct observations for provider, worktree, ownership, and action.

| Object | Exact fields and their sources |
| --- | --- |
| `provider` | `provider: "codex"`, `correlation`, `observedAt`, and both native targets. `source` adds `archived: false`. `replacement` adds `archived: false`, its corroborated current `worktree` path, and `status` of `"running"`, `"idle"`, or `"completed"` for a verified started task. |
| `pickupWorktree` | `sourcePath`, replacement `path`, `checkpoint`, `clean: true`, `linked: true`, and `observedAt`, saved between native launch and acknowledgment. At pickup, verify canonical checkout roots and the replacement's full HEAD, Git worktree registration and common repository, and clean porcelain status including untracked files. Corroborate the current task's use of that same linked worktree on the replacement host for the live provider record. The first approved action may modify the worktree or advance HEAD. |
| `acknowledgment` | Common fields, replacement `taskId` and `hostId`, replacement `worktree`, `ferrySha256`, `nextAction`, and `acknowledgedAt`. Preserve the successor acknowledgment from read-only pickup before transfer. |
| `ownership` | All transfer fields, `sourceFenced: true`, and `observedAt`. Read the current protected claim or project ownership record and verify the old task remains fenced and the replacement holds the exact transferred claim. |
| `ownershipConfirmation` | Common fields, replacement `taskId` and `hostId`, exact `ownershipReceipt`, `confirmedAt`, and an `evidence` reference to the successor's own protected status read. The confirmation time follows transfer and precedes `firstAction.startedAt`. |
| `firstAction` | Common fields, replacement `taskId` and `hostId`, exact approved `action`, `status` of `"running"` or `"done"`, `observedResult`, `evidence`, `startedAt`, and `observedAt`. Cite direct evidence of execution after transfer, such as the provider turn item that recorded a running command or completed work. |

A readiness hold exits nonzero. A successful readiness check returns
`ARCHIVE READY`, the common fields, hashes of the exact intent bytes and
resolved path as `intentSha256` and `intentPathSha256`, a `checkedAt` time,
the earliest readback expiration as `validUntil`, and one `target` with the
outgoing task and host. Save that output unchanged as `DECISION.json`.

`archive-reserve` checks the decision against the saved intent and its
freshness window. It atomically publishes a private pending receipt in the
approved directory at `.archive-<key>.pending.json`. The key binds the case,
correlation, and outgoing task and host. A different filename for the same
intent evidence uses this same slot. The receipt holds the common fields,
`target`, `state: "pending"`, `decisionSha256`, and `recordedAt`. Only the
caller that receives `ARCHIVE RESERVED` may submit the native action within
`validUntil`. Use a filesystem that supports exclusive same-directory
hard links and, on POSIX, directory synchronization. If admission or
durability fails, hold the native action and keep any written receipt.

Preserve the exact intent, readiness decision, and immutable receipt for
the lifetime of the rollover. Save the native response or definitive
failure proof alongside them. Reconcile the exact existing attempt through
the native archived state. Missing archive proof, interruption, and
definitive failure all stay on hold. This workflow admits one submission
per transfer. Any deliberate recovery requires separate operator authority
and reconciliation of the same transfer.

**`RESULT.json`** adds `provider: "codex"`, the exact outgoing `target`,
`archived: true`, and `observedAt` to the common fields. Use an exact
positive entry from the native archived list on the outgoing host and follow
`nextCursor` as needed. Missing or incomplete results stay on hold.
The verifier reads the canonical pending receipt and checks the saved
intent, the bound decision, and a live result observed after the attempt
was recorded.
`ARCHIVED` means the exact outgoing task's archive state is verified.
A fresh native result can reconcile a lost response after `validUntil`.
