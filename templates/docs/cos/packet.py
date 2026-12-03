"""Coordinate packet reservations, acceptance, and session rollover."""

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path
from uuid import uuid4

ACTIVE_REF = "refs/cos/active"
IDENTIFIER = re.compile(r"[a-zA-Z0-9][a-zA-Z0-9._-]{0,79}")
ARCHIVE_BINDING = ("case", "correlation", "checkpoint")
ARCHIVE_FRESHNESS = timedelta(seconds=120)
UTC_TIMESTAMP = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(?:\.[0-9]{1,6})?Z")


def git(*args, data=None, check=True, text=True):
    result = subprocess.run(
        ["git", "--no-replace-objects", *args],
        input=data,
        text=text,
        capture_output=True,
    )
    if check and result.returncode:
        raise ValueError(os.fsdecode(result.stderr).strip() or f"git {args[0]} failed")
    return result


def object_id(ref):
    return git("rev-parse", "--verify", "--end-of-options", ref).stdout.strip()


def commit_id(ref):
    return object_id(f"{ref}^{{commit}}")


def unique_keys(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate JSON key: {key}")
        result[key] = value
    return result


def load_json(data):
    result = json.loads(data, object_pairs_hook=unique_keys)
    require(isinstance(result, dict), "expected a JSON object")
    return result


def require(condition, message):
    if not condition:
        raise ValueError(message)


def nonempty(value):
    return isinstance(value, str) and bool(value.strip())


def identifier(value):
    return isinstance(value, str) and IDENTIFIER.fullmatch(value) is not None


def named_entries(values, kind):
    require(isinstance(values, dict), f"packet {kind} must be an object")
    for key, description in values.items():
        require(identifier(key) and nonempty(description), f"invalid packet {kind} entry: {key}")


def read_packet(path):
    data = path.read_bytes()
    packet = load_json(data)
    require(
        identifier(packet.get("id")),
        "packet id must use letters, digits, dots, underscores, or hyphens",
    )
    base = packet.get("base")
    require(nonempty(base) and commit_id(base) == base, "packet base must be a full commit ID")
    named_entries(packet.get("criteria"), "criteria")
    require(packet["criteria"], "packet needs at least one criterion")
    named_entries(packet.get("gates"), "gates")
    paths = packet.get("paths")
    require(isinstance(paths, list) and paths, "packet paths must be a nonempty array")
    for path_claim in paths:
        require(
            nonempty(path_claim)
            and "\0" not in path_claim
            and all(
                part not in {"", ".", "..", ".git"}
                for part in path_claim.removesuffix("/").split("/")
            ),
            f"invalid packet path: {path_claim}",
        )
    return packet, hashlib.sha256(data).hexdigest()


def active_oid():
    result = git("rev-parse", "--verify", "--quiet", ACTIVE_REF, check=False)
    if result.returncode == 1:
        return None
    require(result.returncode == 0, result.stderr.strip() or "cannot read the active claim")
    return result.stdout.strip()


def claim(args):
    packet, digest = read_packet(args.packet)
    require(nonempty(args.owner), "claim owner must identify the coordinator session")
    claim_record = json.dumps(
        {
            "packet": packet["id"],
            "packet_sha256": digest,
            "base": packet["base"],
            "owner": args.owner,
            "nonce": uuid4().hex,
        }
    )
    oid = git("hash-object", "-w", "--stdin", data=claim_record).stdout.strip()
    result = git("update-ref", "--no-deref", ACTIVE_REF, oid, "0" * len(oid), check=False)
    if result.returncode:
        current = active_oid()
        if current:
            raise ValueError(f"another packet already holds the claim {current}; run status")
        raise ValueError(f"cannot create claim; run status ({result.stderr.strip()})")
    print(oid)


def claim_record(oid):
    return load_json(git("cat-file", "blob", oid).stdout)


def status(_args):
    oid = active_oid()
    if oid is None:
        print("No active claim.")
        return
    print(json.dumps({"claim": oid, **claim_record(oid)}, indent=2))


def release(args):
    oid = active_oid()
    require(oid is not None and oid == args.claim, "active claim changed or is missing; run status")
    git("update-ref", "--no-deref", "-d", ACTIVE_REF, args.claim)
    print(f"Released {args.claim}.")


def transfer(args):
    require(active_oid() == args.claim, "active claim changed or is missing; run status")
    record = claim_record(args.claim)
    require(
        nonempty(args.owner) and record.get("owner") == args.owner,
        "outgoing owner differs from the active claim",
    )
    require(
        nonempty(args.successor) and args.successor.strip() != args.owner.strip(),
        "successor must identify a different session",
    )
    record.update(owner=args.successor, nonce=uuid4().hex)
    oid = git("hash-object", "-w", "--stdin", data=json.dumps(record)).stdout.strip()
    git("update-ref", "--no-deref", ACTIVE_REF, oid, args.claim)
    print(oid)


def session_budget(args):
    observed = load_json(args.observations.read_bytes())
    boundaries = {
        "successive_packet_would_start": "successive-packet",
        "carried_implement_review_publish": "packet-closeout",
        "approvals_consumed": "approvals-consumed",
    }
    fields = boundaries.keys() | {
        "context_percent", "context_signal", "stalled_reconstruction_cycles"
    }
    require(observed.keys() == fields, "observations must contain exactly the six documented fields")
    percent = observed["context_percent"]
    signal = observed["context_signal"]
    cycles = observed["stalled_reconstruction_cycles"]
    require(
        percent is None or type(percent) in (int, float) and 0 <= percent <= 100,
        "context_percent must be a number from 0 to 100 or null",
    )
    require(
        signal in ("none", "early-warning", "precompact", "crowded"),
        "invalid context_signal",
    )
    require(
        type(cycles) is int and cycles >= 0,
        "stalled_reconstruction_cycles must be a nonnegative integer",
    )
    for boundary in boundaries:
        require(type(observed[boundary]) is bool, f"{boundary} must be a Boolean")

    if signal != "none":
        reason = signal
    elif percent is not None and percent >= 85:
        reason = "context-threshold"
    elif cycles >= 2:
        reason = "stalled-reconstruction"
    else:
        reason = next((reason for key, reason in boundaries.items() if observed[key]), None)
    decision = "FRESH REQUIRED" if reason else "CONTINUE"
    print(json.dumps({"decision": decision, "reason": reason or "within-budget"}))


def archive_fields(record, label, expected, *other_fields):
    fields = expected.keys() | set(other_fields)
    require(
        isinstance(record, dict) and record.keys() == fields,
        f"{label} must contain exactly the documented fields",
    )
    for key, value in expected.items():
        require(
            type(record[key]) is type(value) and record[key] == value,
            f"{label} differs at {key}",
        )
    return record


def archive_time(record, key, label):
    value = record[key]
    message = f"{label} {key} must be a UTC timestamp"
    require(isinstance(value, str) and UTC_TIMESTAMP.fullmatch(value), message)
    try:
        return datetime.fromisoformat(value[:-1] + "+00:00")
    except ValueError as error:
        raise ValueError(message) from error


def fresh_archive_time(record, label, now):
    observed = archive_time(record, "observedAt", label)
    require(now - ARCHIVE_FRESHNESS < observed <= now, f"{label} is stale or in the future")
    return observed


def archive_target(record, label):
    archive_fields(record, label, {}, "taskId", "hostId")
    require(
        all(nonempty(value) and re.fullmatch(r"[^\s\x00-\x1f\x7f]+", value)
            for value in record.values()),
        f"{label} must name an exact native task and host",
    )
    return record


def archive_intent(path, now):
    data = path.read_bytes()
    intent = archive_fields(
        load_json(data), "archive intent", {"provider": "codex", "recordDirectory": str(path.parent)},
        *ARCHIVE_BINDING, "archiveAuthorized", "source", "sourceWorktree",
        "replacementWorktree", "ferrySha256", "nextAction", "reservedAt", "launch",
    )
    require(intent["archiveAuthorized"] is True, "archive authority was not recorded")
    binding = {key: intent[key] for key in ARCHIVE_BINDING}
    require(
        nonempty(binding["case"]) and nonempty(binding["correlation"]),
        "archive intent must bind a case and correlation",
    )
    checkpoint = binding["checkpoint"]
    require(
        isinstance(checkpoint, str) and re.fullmatch(r"[a-f0-9]{40}(?:[a-f0-9]{24})?", checkpoint),
        "archive intent checkpoint must be a full Git object ID",
    )
    require(nonempty(intent["nextAction"]), "archive intent must bind the approved next action")
    ferry = intent["ferrySha256"]
    require(
        isinstance(ferry, str) and re.fullmatch(r"[a-f0-9]{64}", ferry),
        "archive intent must bind a SHA-256 ferry digest",
    )
    source_path = intent["sourceWorktree"]
    replacement_path = intent["replacementWorktree"]
    for worktree in (source_path, replacement_path):
        require(
            nonempty(worktree) and "\0" not in worktree and os.path.isabs(worktree)
            and os.path.normpath(worktree) == worktree,
            "archive intent worktree paths must be canonical and absolute",
        )
    require(source_path != replacement_path, "archive intent worktree paths must be distinct")
    source = archive_target(intent["source"], "saved source")
    launch = archive_fields(
        intent["launch"], "saved launch",
        {"correlation": binding["correlation"], "status": "created"}, "replacement", "acceptedAt",
    )
    replacement = archive_target(launch["replacement"], "saved replacement")
    require(source["taskId"] != replacement["taskId"], "source and replacement tasks must be distinct")
    reserved = archive_time(intent, "reservedAt", "archive intent")
    accepted = archive_time(launch, "acceptedAt", "saved launch")
    require(reserved <= accepted <= now, "saved launch is out of order or in the future")
    return intent, binding, hashlib.sha256(data).hexdigest(), accepted


def archive_ready(args):
    now = datetime.now(timezone.utc)
    intent_path = args.intent.resolve(strict=True)
    intent, binding, digest, accepted = archive_intent(intent_path, now)
    source = intent["source"]
    replacement = intent["launch"]["replacement"]
    worktree_path = intent["replacementWorktree"]
    transfer = archive_fields(
        load_json(args.transfer.read_bytes()), "saved transfer",
        {**binding, "source": source, "replacement": replacement},
        "ownershipReceipt", "transferredAt",
    )
    require(nonempty(transfer["ownershipReceipt"]), "saved transfer needs a protected ownership receipt")
    transferred = archive_time(transfer, "transferredAt", "saved transfer")
    require(
        hashlib.sha256(args.ferry.read_bytes()).hexdigest() == intent["ferrySha256"],
        "ferry digest differs from the saved intent",
    )

    readback = archive_fields(
        load_json(args.readback.read_bytes()), "readback", binding,
        "provider", "pickupWorktree", "acknowledgment", "ownership", "ownershipConfirmation", "firstAction",
    )
    provider = archive_fields(
        readback["provider"], "provider readback",
        {"provider": intent["provider"], "correlation": binding["correlation"]},
        "observedAt", "source", "replacement",
    )
    archive_fields(provider["source"], "provider source", {**source, "archived": False})
    running_session = archive_fields(
        provider["replacement"], "provider replacement",
        {**replacement, "archived": False, "worktree": worktree_path}, "status",
    )["status"]
    require(
        running_session in ("running", "completed", "idle"),
        "provider replacement must be a verified, started session",
    )
    provider_at = fresh_archive_time(provider, "provider readback", now)

    worktree = archive_fields(
        readback["pickupWorktree"], "pickup worktree",
        {
            "sourcePath": intent["sourceWorktree"], "path": worktree_path,
            "checkpoint": binding["checkpoint"], "clean": True, "linked": True,
        },
        "observedAt",
    )
    pickup = archive_time(worktree, "observedAt", "pickup worktree")

    acknowledgment = archive_fields(
        readback["acknowledgment"], "replacement acknowledgment",
        {
            **binding, **replacement, "worktree": worktree_path,
            "ferrySha256": intent["ferrySha256"], "nextAction": intent["nextAction"],
        },
        "acknowledgedAt",
    )
    acknowledged = archive_time(acknowledgment, "acknowledgedAt", "replacement acknowledgment")
    require(accepted <= pickup <= acknowledged, "pickup worktree must precede acknowledgment")
    require(acknowledged < transferred <= now, "acknowledgment and transfer are out of order or in the future")

    owner = archive_fields(
        readback["ownership"], "ownership readback", {**transfer, "sourceFenced": True}, "observedAt",
    )
    owner_at = fresh_archive_time(owner, "ownership readback", now)
    require(transferred <= owner_at, "ownership readback precedes the transfer")
    confirmation = archive_fields(
        readback["ownershipConfirmation"], "replacement ownership confirmation",
        {**binding, **replacement, "ownershipReceipt": transfer["ownershipReceipt"]},
        "evidence", "confirmedAt",
    )
    require(nonempty(confirmation["evidence"]), "replacement ownership confirmation needs evidence")
    confirmed = archive_time(confirmation, "confirmedAt", "replacement ownership confirmation")

    action = archive_fields(
        readback["firstAction"], "first action readback",
        {**binding, **replacement, "action": intent["nextAction"]},
        "status", "observedResult", "evidence", "startedAt", "observedAt",
    )
    started = archive_time(action, "startedAt", "first action")
    action_at = fresh_archive_time(action, "first action readback", now)
    require(transferred < started, "first action must start after transfer")
    require(
        transferred < confirmed < started,
        "replacement ownership confirmation must follow transfer and precede the first action",
    )
    require(started <= min(action_at, provider_at), "first action must be covered by the live readbacks")
    require(
        (action["status"] == "done" or (action["status"] == "running" and running_session == "running"))
        and nonempty(action["observedResult"]) and nonempty(action["evidence"]),
        "first action needs verified running or done evidence",
    )

    expires = min(provider_at, owner_at, action_at) + ARCHIVE_FRESHNESS
    print(json.dumps({
        "decision": "ARCHIVE READY", **binding, "intentSha256": digest,
        "intentPathSha256": hashlib.sha256(os.fsencode(intent_path)).hexdigest(),
        "target": source, "checkedAt": now.isoformat().replace("+00:00", "Z"),
        "validUntil": expires.isoformat().replace("+00:00", "Z"),
    }))


def read_archive_decision(path, intent_path, binding, source, digest, accepted, now):
    data = path.read_bytes()
    decision = archive_fields(
        load_json(data), "saved readiness",
        {
            "decision": "ARCHIVE READY", **binding, "intentSha256": digest,
            "intentPathSha256": hashlib.sha256(os.fsencode(intent_path)).hexdigest(), "target": source,
        },
        "checkedAt", "validUntil",
    )
    checked = archive_time(decision, "checkedAt", "saved readiness")
    expires = archive_time(decision, "validUntil", "saved readiness")
    require(
        accepted <= checked <= now and checked < expires <= checked + ARCHIVE_FRESHNESS,
        "saved readiness has an invalid time window",
    )
    return hashlib.sha256(data).hexdigest(), checked, expires


def archive_attempt_path(intent_path, binding, source):
    key = [binding["case"], binding["correlation"], source["taskId"], source["hostId"]]
    digest = hashlib.sha256(json.dumps(key, separators=(",", ":")).encode("utf-8")).hexdigest()
    return intent_path.parent / f".archive-{digest}.pending.json"


def sync_archive_directory(path):
    if os.name != "posix":
        return
    try:
        descriptor = os.open(path, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(descriptor)
        finally:
            os.close(descriptor)
    except OSError as error:
        raise ValueError("archive attempt durability is unverified; the receipt stays reserved") from error


def archive_reserve(args):
    now = datetime.now(timezone.utc)
    intent_path = args.intent.resolve(strict=True)
    intent, binding, digest, accepted = archive_intent(intent_path, now)
    source = intent["source"]
    decision_digest, _, expires = read_archive_decision(
        args.decision, intent_path, binding, source, digest, accepted, now,
    )
    recorded = datetime.now(timezone.utc)
    require(recorded < expires, "archive readiness expired; collect fresh readbacks")

    slot = archive_attempt_path(intent_path, binding, source)
    receipt = {
        **binding, "target": source, "state": "pending", "decisionSha256": decision_digest,
        "recordedAt": recorded.isoformat().replace("+00:00", "Z"),
    }
    descriptor, temporary = tempfile.mkstemp(dir=slot.parent, prefix=".archive-pending-")
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as stream:
            json.dump(receipt, stream)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        require(datetime.now(timezone.utc) < expires, "archive readiness expired before reservation")
        try:
            os.link(temporary, slot)
        except FileExistsError as error:
            raise ValueError("archive attempt already pending; preserve the existing receipt") from error
    finally:
        Path(temporary).unlink(missing_ok=True)
    sync_archive_directory(slot.parent)
    require(
        datetime.now(timezone.utc) < expires, "archive readiness expired after reservation; preserve the receipt",
    )
    print(json.dumps({
        "decision": "ARCHIVE RESERVED", **binding, "target": source,
        "validUntil": expires.isoformat().replace("+00:00", "Z"),
    }))


def archive_verify(args):
    now = datetime.now(timezone.utc)
    intent_path = args.intent.resolve(strict=True)
    intent, binding, digest, accepted = archive_intent(intent_path, now)
    source = intent["source"]
    decision_digest, checked, expires = read_archive_decision(
        args.decision, intent_path, binding, source, digest, accepted, now,
    )
    try:
        attempt_data = archive_attempt_path(intent_path, binding, source).read_bytes()
    except FileNotFoundError as error:
        raise ValueError("pending archive attempt is missing") from error
    attempt = archive_fields(
        load_json(attempt_data), "saved archive attempt",
        {
            **binding, "target": source, "state": "pending",
            "decisionSha256": decision_digest,
        },
        "recordedAt",
    )
    recorded = archive_time(attempt, "recordedAt", "saved archive attempt")
    require(checked <= recorded < expires and recorded <= now, "archive attempt needs valid readiness")
    result = archive_fields(
        load_json(args.result.read_bytes()), "archive result",
        {**binding, "provider": intent["provider"], "target": source, "archived": True},
        "observedAt",
    )
    observed = fresh_archive_time(result, "archive result", now)
    require(recorded < observed, "archive result must be read after the saved archive attempt")
    print(json.dumps({
        "decision": "ARCHIVED", **binding, "target": source, "observedAt": result["observedAt"],
    }))


def exact_entries(record, key, expected):
    entries = record.get(key)
    require(isinstance(entries, dict), f"evidence {key} must be an object")
    require(entries.keys() == expected.keys(), f"evidence {key} must match the sealed packet IDs")
    return entries


def verify(args):
    packet, digest = read_packet(args.packet)
    if args.claim:
        require(active_oid() == args.claim, "active claim changed or is missing; run status")
        require(
            claim_record(args.claim).get("packet_sha256") == digest,
            "sealed packet differs from the active claim",
        )
    record = load_json(args.evidence.read_bytes())
    head = commit_id(args.head)
    require(record.get("packet") == packet["id"], "evidence packet ID differs")
    require(record.get("packet_sha256") == digest, "evidence packet digest differs")
    require(record.get("commit") == head, f"evidence must name the full candidate commit {head}")
    require(
        identifier(args.implementer)
        and identifier(args.reviewer)
        and args.implementer != args.reviewer,
        "implementer and reviewer must be distinct sessions",
    )
    require(record.get("implementer") == args.implementer, "implementer differs from dispatch")
    require(record.get("reviewer") == args.reviewer, "reviewer differs from dispatch")
    base = packet["base"]
    ancestor = git("merge-base", "--is-ancestor", base, head, check=False)
    require(
        ancestor.returncode == 0,
        ancestor.stderr.strip() or "candidate does not descend from the sealed base",
    )
    changed = git(
        "diff",
        "--no-ext-diff",
        "--name-only",
        "--no-renames",
        "--no-relative",
        "--ignore-submodules=none",
        "-z",
        base,
        head,
        "--",
        text=False,
    ).stdout
    for raw_path in changed.split(b"\0")[:-1]:
        path = os.fsdecode(raw_path)
        require(
            any(
                path.startswith(claim) if claim.endswith("/") else path == claim
                for claim in packet["paths"]
            ),
            f"path outside the sealed packet: {path}",
        )

    for key, result in exact_entries(record, "criteria", packet["criteria"]).items():
        require(
            isinstance(result, dict)
            and result.get("result") == "PASS"
            and nonempty(result.get("evidence")),
            f"criterion {key} needs PASS and an evidence reference",
        )
    for key, result in exact_entries(record, "gates", packet["gates"]).items():
        require(
            isinstance(result, dict)
            and result.get("command") == packet["gates"][key]
            and type(result.get("exit_code")) is int
            and result["exit_code"] == 0
            and nonempty(result.get("evidence")),
            f"gate {key} needs the sealed command, exit code 0, and an evidence reference",
        )
    print(f"Acceptance record verified for {packet['id']} at {head}.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    reserve = commands.add_parser("claim", help="reserve the queue in this Git repository")
    reserve.add_argument("packet", type=Path)
    reserve.add_argument("--owner", required=True)
    reserve.set_defaults(run=claim)
    commands.add_parser("status", help="show the active claim").set_defaults(run=status)
    unlock = commands.add_parser("release", help="release a specific active claim")
    unlock.add_argument("claim")
    unlock.set_defaults(run=release)
    handoff = commands.add_parser("transfer", help="transfer an exact active claim to a successor")
    handoff.add_argument("claim")
    handoff.add_argument("--owner", required=True, help="observed outgoing session")
    handoff.add_argument("--successor", required=True, help="verified successor session")
    handoff.set_defaults(run=transfer)
    budget = commands.add_parser("session-budget", help="decide from observed session signals")
    budget.add_argument("observations", type=Path)
    budget.set_defaults(run=session_budget)
    ready = commands.add_parser("archive-ready", help="check verified rollover before source archive")
    for path in ("intent", "transfer", "readback", "ferry"):
        ready.add_argument(path, type=Path)
    ready.set_defaults(run=archive_ready)
    admission = commands.add_parser("archive-reserve", help="reserve one exact verified native archive")
    for path in ("intent", "decision"):
        admission.add_argument(path, type=Path)
    admission.set_defaults(run=archive_reserve)
    archived = commands.add_parser("archive-verify", help="verify exact native source archive readback")
    for path in ("intent", "decision", "result"):
        archived.add_argument(path, type=Path)
    archived.set_defaults(run=archive_verify)
    check = commands.add_parser("verify", help="check a QA record against a sealed packet")
    check.add_argument("packet", type=Path)
    check.add_argument("evidence", type=Path)
    check.add_argument("--head", default="HEAD")
    check.add_argument("--claim", help="match the packet to a specific active claim")
    check.add_argument("--implementer", required=True)
    check.add_argument("--reviewer", required=True)
    check.set_defaults(run=verify)
    args = parser.parse_args()
    try:
        args.run(args)
    except (OSError, ValueError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
