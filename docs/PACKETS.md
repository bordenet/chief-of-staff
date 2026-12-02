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
