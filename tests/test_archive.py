"""Exercise verified archive decisions through the installed packet command."""

import hashlib
import json
import os
import subprocess
import sys
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE = {"taskId": "outgoing-task", "hostId": "local-host"}
REPLACEMENT = {"taskId": "replacement-task", "hostId": "local-host"}
CHECKPOINT = "1" * 40
FERRY = b"Synthetic rollover handoff."
BINDING = {"case": "example-case", "correlation": "example-launch", "checkpoint": CHECKPOINT}
ACTION = "Read the queue and resume the approved packet."


def timestamp(value):
    return value.isoformat(timespec="microseconds").replace("+00:00", "Z")


class InstalledArchiveTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        directory = tempfile.TemporaryDirectory()
        cls.addClassCleanup(directory.cleanup)
        cls.root = Path(directory.name)
        subprocess.run(
            [str(ROOT / "adopt-cos.sh"), "--adopt", "--path", directory.name, "--harness"],
            check=True,
            capture_output=True,
            text=True,
        )
        cls.tool = cls.root / "docs/cos/packet.py"

    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.files = Path(directory.name)
        self.ferry = self.files / "ferry.md"
        self.ferry.write_bytes(FERRY)
        self.now = datetime.now(timezone.utc)
        self.intent = {
            **BINDING, "provider": "codex", "archiveAuthorized": True,
            "source": dict(SOURCE), "sourceWorktree": "/example/source",
            "recordDirectory": str(self.files.resolve()),
            "replacementWorktree": "/example/replacement",
            "ferrySha256": hashlib.sha256(FERRY).hexdigest(), "nextAction": ACTION,
            "reservedAt": self.at(-8),
            "launch": {
                "correlation": BINDING["correlation"], "status": "created",
                "replacement": dict(REPLACEMENT), "acceptedAt": self.at(-7),
            },
        }
        self.transfer = {
            **BINDING, "source": dict(SOURCE), "replacement": dict(REPLACEMENT),
            "ownershipReceipt": "example-transfer-receipt", "transferredAt": self.at(-5),
        }
        self.readback = {
            **BINDING,
            "provider": {
                "provider": "codex", "correlation": BINDING["correlation"],
                "observedAt": self.at(-1), "source": {**SOURCE, "archived": False},
                "replacement": {
                    **REPLACEMENT, "archived": False, "status": "running",
                    "worktree": self.intent["replacementWorktree"],
                },
            },
            "pickupWorktree": {
                "sourcePath": self.intent["sourceWorktree"],
                "path": self.intent["replacementWorktree"],
                "checkpoint": CHECKPOINT, "clean": True, "linked": True,
                "observedAt": self.at(-6.5),
            },
            "acknowledgment": {
                **BINDING, **REPLACEMENT, "worktree": self.intent["replacementWorktree"],
                "ferrySha256": self.intent["ferrySha256"], "nextAction": ACTION,
                "acknowledgedAt": self.at(-6),
            },
            "ownership": {**self.transfer, "sourceFenced": True, "observedAt": self.at(-2)},
            "ownershipConfirmation": {
                **BINDING, **REPLACEMENT, "ownershipReceipt": self.transfer["ownershipReceipt"],
                "evidence": "example-successor-ownership-read", "confirmedAt": self.at(-4),
            },
            "firstAction": {
                **BINDING, **REPLACEMENT, "action": ACTION, "status": "running",
                "observedResult": "Queue read command is running.",
                "evidence": "example-provider-item", "startedAt": self.at(-3),
                "observedAt": self.at(-1),
            },
        }

    def at(self, seconds):
        return timestamp(self.now + timedelta(seconds=seconds))

    def record(self, name, data):
        path = self.files / f"{name}.json"
        path.write_text(json.dumps(data), encoding="utf-8")
        return path

    def command(self, *args, env=None):
        return subprocess.run(
            [sys.executable, str(self.tool), *map(str, args)],
            cwd=self.root, text=True, capture_output=True, env=env,
        )

    def ready(self, *, intent=None):
        return self.command(
            "archive-ready", intent or self.record("intent", self.intent),
            self.record("transfer", self.transfer), self.record("readback", self.readback),
            self.ferry,
        )

    def save_readiness(self, readiness, *, name="decision"):
        self.assertEqual(readiness.returncode, 0, readiness.stderr)
        path = self.files / f"{name}.json"
        path.write_text(readiness.stdout, encoding="utf-8")
        return path

    @property
    def slot(self):
        key = b'["example-case","example-launch","outgoing-task","local-host"]'
        return self.files / f".archive-{hashlib.sha256(key).hexdigest()}.pending.json"

    def reserve(self, decision, *, intent=None):
        return self.command("archive-reserve", intent or self.files / "intent.json", decision)

    def verify(self, decision, **overrides):
        result = {
            **BINDING, "provider": "codex", "target": dict(SOURCE), "archived": True,
            "observedAt": timestamp(datetime.now(timezone.utc)),
            **overrides,
        }
        return self.command(
            "archive-verify", self.files / "intent.json", decision, self.record("result", result),
        )

    def assert_hold(self, result, reason):
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertEqual(result.stdout, "")
        self.assertIn(reason, result.stderr)

    def test_exact_acknowledged_executing_replacement_names_only_outgoing_target(self):
        result = self.ready()
        self.assertEqual(result.returncode, 0, result.stderr)
        decision = json.loads(result.stdout)
        self.assertEqual(decision["decision"], "ARCHIVE READY")
        self.assertEqual(decision["target"], SOURCE)
        self.assertNotIn(REPLACEMENT["taskId"], result.stdout)
        self.assertNotIn("example-provider-item", result.stdout)
        self.assertGreater(decision["validUntil"], decision["checkedAt"])

    def test_exact_done_action_and_distinct_hosts(self):
        self.intent["launch"]["replacement"]["hostId"] = "replacement-host"
        for record in (
            self.transfer["replacement"], self.readback["provider"]["replacement"],
            self.readback["acknowledgment"], self.readback["ownershipConfirmation"],
            self.readback["firstAction"],
        ):
            record["hostId"] = "replacement-host"
        self.readback["ownership"]["replacement"]["hostId"] = "replacement-host"
        self.readback["provider"]["replacement"]["status"] = "completed"
        self.readback["firstAction"]["status"] = "done"
        self.assertEqual(self.ready().returncode, 0)

    def test_authorized_first_action_can_modify_the_verified_linked_worktree(self):
        source = self.files / "source"
        replacement = self.files / "replacement"
        source.mkdir()

        def git(checkout, *args):
            return subprocess.check_output(["git", "-C", str(checkout), *map(str, args)], text=True).strip()

        git(source, "init", "-q")
        git(source, "-c", "user.name=Fixture", "-c", "user.email=fixture@example.test",
            "-c", "commit.gpgSign=false", "commit", "--allow-empty", "-qm", "Sealed checkout")
        checkpoint = git(source, "rev-parse", "HEAD")
        git(source, "worktree", "add", "--detach", "-q", replacement)
        source, replacement = source.resolve(), replacement.resolve()
        self.assertEqual(git(replacement, "rev-parse", "HEAD"), checkpoint)
        self.assertEqual(git(replacement, "status", "--porcelain", "--untracked-files=all"), "")
        self.assertIn(f"worktree {replacement}", git(source, "worktree", "list", "--porcelain"))

        for record in (
            self.intent, self.transfer, self.readback, self.readback["acknowledgment"],
            self.readback["pickupWorktree"], self.readback["ownership"],
            self.readback["ownershipConfirmation"], self.readback["firstAction"],
        ):
            record["checkpoint"] = checkpoint
        self.intent.update(sourceWorktree=str(source), replacementWorktree=str(replacement))
        self.readback["provider"]["replacement"]["worktree"] = str(replacement)
        self.readback["acknowledgment"]["worktree"] = str(replacement)
        pickup = self.readback["pickupWorktree"]
        pickup.update(sourcePath=str(source), path=str(replacement),
                      observedAt=timestamp(datetime.now(timezone.utc)))
        self.readback["acknowledgment"]["acknowledgedAt"] = timestamp(datetime.now(timezone.utc))
        self.transfer["transferredAt"] = timestamp(datetime.now(timezone.utc))
        owner = self.readback["ownership"]
        owner["transferredAt"] = self.transfer["transferredAt"]
        owner["observedAt"] = timestamp(datetime.now(timezone.utc))
        self.readback["ownershipConfirmation"]["confirmedAt"] = timestamp(datetime.now(timezone.utc))

        action = self.readback["firstAction"]
        next_action = "Write guide.md in the approved worktree."
        self.intent["nextAction"] = next_action
        self.readback["acknowledgment"]["nextAction"] = next_action
        action.update(action=next_action, startedAt=timestamp(datetime.now(timezone.utc)))
        (replacement / "guide.md").write_text("Synthetic approved change.\n", encoding="utf-8")
        action.update(status="done", observedResult="Wrote guide.md.",
                      observedAt=timestamp(datetime.now(timezone.utc)))
        self.readback["provider"]["observedAt"] = timestamp(datetime.now(timezone.utc))
        self.assertEqual(git(replacement, "status", "--porcelain"), "?? guide.md")
        readiness = self.ready()
        self.assertEqual(readiness.returncode, 0, readiness.stderr)
        self.assertEqual(json.loads(readiness.stdout)["target"], SOURCE)

    def test_incomplete_stale_future_mismatched_or_failed_readbacks_hold(self):
        for path, field, value, reason in (
            (("intent",), "archiveAuthorized", False, "archive authority"),
            (("intent", "launch"), "status", "queued", "launch"),
            (("intent", "launch"), "correlation", "other-launch", "launch"),
            (("transfer", "replacement"), "taskId", "another-task", "transfer"),
            (("readback", "provider", "source"), "archived", True, "source"),
            (("readback", "provider", "source"), "hostId", "different-host", "source"),
            (("readback", "provider", "replacement"), "taskId", SOURCE["taskId"], "replacement"),
            (("readback", "provider", "replacement"), "status", "queued", "replacement"),
            (("readback", "provider", "replacement"), "status", "failed", "replacement"),
            (("readback", "provider", "replacement"), "worktree", "/example/other", "replacement"),
            (("readback", "provider", "replacement"), "status", "completed", "first action"),
            (("readback", "provider"), "observedAt", self.at(-121), "provider"),
            (("readback", "provider"), "observedAt", self.at(10), "provider"),
            (("readback", "pickupWorktree"), "clean", 1, "worktree"),
            (("readback", "pickupWorktree"), "linked", False, "worktree"),
            (("readback", "pickupWorktree"), "path", "/example/source", "worktree"),
            (("readback", "pickupWorktree"), "checkpoint", "2" * 40, "worktree"),
            (("readback", "pickupWorktree"), "observedAt", self.at(-121), "worktree"),
            (("readback", "pickupWorktree"), "observedAt", self.at(-4), "worktree"),
            (("readback", "acknowledgment"), "ferrySha256", "c" * 64, "acknowledgment"),
            (("readback", "acknowledgment"), "nextAction", "unapproved action", "acknowledgment"),
            (("readback", "acknowledgment"), "acknowledgedAt", self.at(-4), "acknowledgment"),
            (("readback", "ownership"), "ownershipReceipt", "a-stale-receipt", "ownership"),
            (("readback", "ownership"), "sourceFenced", False, "ownership"),
            (("readback", "ownership"), "observedAt", self.at(-121), "ownership"),
            (("readback",), "ownershipConfirmation", None, "ownership confirmation"),
            (("readback", "ownershipConfirmation"), "ownershipReceipt", "previous-claim", "ownership confirmation"),
            (("readback", "ownershipConfirmation"), "hostId", "other-host", "ownership confirmation"),
            (("readback", "ownershipConfirmation"), "confirmedAt", self.at(-6), "ownership confirmation"),
            (("readback", "ownershipConfirmation"), "confirmedAt", self.at(-3), "ownership confirmation"),
            (("readback", "ownershipConfirmation"), "confirmedAt", self.at(-2), "ownership confirmation"),
            (("readback", "ownershipConfirmation"), "evidence", "", "ownership confirmation"),
            (("readback", "firstAction"), "action", "unapproved action", "first action"),
            (("readback", "firstAction"), "status", "failed", "first action"),
            (("readback", "firstAction"), "startedAt", self.at(-5), "first action"),
            (("readback", "firstAction"), "observedAt", self.at(60), "first action"),
            (("readback", "firstAction"), "observedAt", self.at(-121), "first action"),
            (("readback", "firstAction"), "observedResult", "", "first action"),
            (("readback",), "acknowledgment", None, "acknowledgment"),
        ):
            with self.subTest(path=path, field=field, value=value):
                record = getattr(self, path[0])
                for key in path[1:]:
                    record = record[key]
                original = record[field]
                try:
                    record[field] = value
                    self.assert_hold(self.ready(), reason)
                finally:
                    record[field] = original

    def test_missing_successor_ownership_confirmation_holds(self):
        del self.readback["ownershipConfirmation"]
        self.assert_hold(self.ready(), "readback")

    def test_intent_requires_distinct_native_tasks_and_paths(self):
        self.intent["launch"]["replacement"] = dict(SOURCE)
        self.assert_hold(self.ready(), "distinct")
        self.intent["launch"]["replacement"] = dict(REPLACEMENT)
        self.intent["replacementWorktree"] = "/example/nested/../source"
        self.assert_hold(self.ready(), "worktree")

    def test_ferry_bytes_and_unique_input_are_required(self):
        self.ferry.write_bytes(b"Changed ferry.")
        self.assert_hold(self.ready(), "ferry")
        self.ferry.write_bytes(FERRY)
        intent = self.record("intent", self.intent)
        intent.write_text(intent.read_text(encoding="utf-8")[:-1] + ', "case":"duplicate"}')
        result = self.command(
            "archive-ready", intent, self.record("transfer", self.transfer),
            self.record("readback", self.readback), self.ferry,
        )
        self.assert_hold(result, "duplicate JSON key")

    def test_exact_reservation_has_one_winner_even_through_intent_alias(self):
        decision = self.save_readiness(self.ready())
        alias = self.files / "intent-alias.json"
        alias.symlink_to(self.files / "intent.json")
        with ThreadPoolExecutor(max_workers=6) as executor:
            attempts = [
                executor.submit(self.reserve, decision, intent=path)
                for path in [self.files / "intent.json", alias] * 3
            ]
        results = [attempt.result() for attempt in attempts]
        winners = [json.loads(result.stdout) for result in results if result.returncode == 0]
        self.assertEqual(len(winners), 1, results)
        self.assertEqual(winners[0]["decision"], "ARCHIVE RESERVED")
        self.assertEqual(winners[0]["target"], SOURCE)
        self.assertTrue(all(result.stdout == "" for result in results if result.returncode != 0))
        self.assert_hold(self.reserve(decision), "already pending")
        self.assertEqual(self.slot.stat().st_mode & 0o777, 0o600)
        receipt = json.loads(self.slot.read_bytes())
        self.assertEqual(receipt["target"], SOURCE)
        self.assertEqual(receipt["state"], "pending")
        self.assertEqual(receipt["decisionSha256"], hashlib.sha256(decision.read_bytes()).hexdigest())

    def test_hard_link_and_copy_cannot_reserve_same_case_again(self):
        original = self.files / "intent.json"
        decision = self.save_readiness(self.ready())
        admitted = self.reserve(decision)
        self.assertEqual(admitted.returncode, 0, admitted.stderr)
        original_attempt = self.slot.read_bytes()
        hard_link = self.files / "intent-hard-link.json"
        os.link(original, hard_link)
        copied = self.files / "intent-copy.json"
        copied.write_bytes(original.read_bytes())
        for alias in (hard_link, copied):
            with self.subTest(alias=alias.name):
                self.assert_hold(self.reserve(decision, intent=alias), "intentPathSha256")
                refreshed = self.save_readiness(self.ready(intent=alias), name=f"decision-{alias.stem}")
                self.assert_hold(self.reserve(refreshed, intent=alias), "already pending")
        self.assertEqual(self.slot.read_bytes(), original_attempt)
        self.assertEqual(list(self.files.glob(".archive-*.pending.json")), [self.slot])

    def test_copy_in_another_directory_cannot_rebind_the_saved_intent(self):
        self.save_readiness(self.ready())
        other = self.files / "another-directory"
        other.mkdir()
        copied = other / "intent.json"
        copied.write_bytes((self.files / "intent.json").read_bytes())
        self.assert_hold(self.ready(intent=copied), "recordDirectory")

    @unittest.skipUnless(os.name == "posix", "POSIX directory synchronization")
    def test_directory_sync_failure_holds_and_preserves_the_exclusive_receipt(self):
        decision = self.save_readiness(self.ready())
        self.files.joinpath("sitecustomize.py").write_text(
            "import errno, os, stat\n"
            "sync = os.fsync\n"
            "def fail_directory_sync(fd):\n"
            "    if stat.S_ISDIR(os.fstat(fd).st_mode):\n"
            "        raise OSError(errno.EIO, 'synthetic directory sync failure')\n"
            "    return sync(fd)\n"
            "os.fsync = fail_directory_sync\n",
            encoding="utf-8",
        )
        failed = self.command(
            "archive-reserve", self.files / "intent.json", decision,
            env={**os.environ, "PYTHONPATH": str(self.files)},
        )
        self.assert_hold(failed, "durability is unverified")
        self.assertEqual(json.loads(self.slot.read_bytes())["target"], SOURCE)
        self.assert_hold(self.reserve(decision), "already pending")

    def test_reservation_requires_exact_unexpired_readiness(self):
        decision = self.save_readiness(self.ready())
        record = json.loads(decision.read_bytes())
        for updates, reason in (
            ({"target": REPLACEMENT}, "target"),
            ({"correlation": "another-launch"}, "correlation"),
            ({"checkedAt": self.at(-3), "validUntil": self.at(-2)}, "expired"),
        ):
            with self.subTest(updates=updates):
                invalid = self.record("invalid-decision", {**record, **updates})
                self.assert_hold(self.reserve(invalid), reason)
                self.assertFalse(self.slot.exists())
        admitted = self.reserve(decision)
        self.assertEqual(admitted.returncode, 0, admitted.stderr)

    def test_archived_result_requires_canonical_pending_attempt_and_exact_live_target(self):
        decision = self.save_readiness(self.ready())
        self.assert_hold(self.verify(decision), "pending archive attempt")
        admitted = self.reserve(decision)
        self.assertEqual(admitted.returncode, 0, admitted.stderr)
        for overrides, reason in (
            ({"target": REPLACEMENT}, "target"),
            ({"target": {**SOURCE, "hostId": "different-host"}}, "target"),
            ({"provider": "chatgpt"}, "provider"),
            ({"archived": 1}, "archived"),
            ({"archived": False}, "archived"),
            ({"observedAt": self.at(-121)}, "archive result"),
            ({"observedAt": self.at(-1)}, "archive result"),
            ({"observedAt": self.at(60)}, "archive result"),
            ({"correlation": "other-launch"}, "archive result"),
        ):
            with self.subTest(overrides=overrides):
                self.assert_hold(self.verify(decision, **overrides), reason)
        record = json.loads(decision.read_bytes())
        alternate = self.record("invalid-decision", {**record, "target": REPLACEMENT})
        self.assert_hold(self.verify(alternate), "target")
        original_attempt = self.slot.read_bytes()
        attempt = json.loads(original_attempt)
        for changes in (
            {"target": REPLACEMENT}, {"decisionSha256": "c" * 64},
            {"recordedAt": record["validUntil"]},
        ):
            try:
                self.slot.write_text(json.dumps({**attempt, **changes}), encoding="utf-8")
                self.assert_hold(self.verify(decision), "attempt")
            finally:
                self.slot.write_bytes(original_attempt)
        self.assert_hold(self.verify(decision, observedAt=attempt["recordedAt"]), "archive attempt")
        self.record("intent", {**self.intent, "nextAction": "Changed after readiness."})
        self.assert_hold(self.verify(decision), "intent")
        self.record("intent", self.intent)
        verified = self.verify(decision)
        self.assertEqual(verified.returncode, 0, verified.stderr)
        evidence = json.loads(verified.stdout)
        self.assertEqual(evidence["decision"], "ARCHIVED")
        self.assertEqual(evidence["target"], SOURCE)
        self.assert_hold(self.reserve(decision), "already pending")

    def test_operator_reconciles_exact_effect_across_lost_response(self):
        effects = []
        decision = None

        def run_operator_cycle(*, native_route_available, archived=False):
            nonlocal decision
            if not native_route_available:
                return "hold"
            if decision is not None:
                outcome = self.verify(decision, archived=archived)
                if outcome.returncode == 0:
                    return "archived"
            else:
                readiness = self.ready()
                if readiness.returncode:
                    return "hold"
                decision = self.save_readiness(readiness)
            admission = self.reserve(decision)
            if admission.returncode:
                return "hold"
            effects.append(json.loads(admission.stdout)["target"])
            return "response lost"

        self.assertEqual(run_operator_cycle(native_route_available=False), "hold")
        self.assertEqual(effects, [])
        self.readback["firstAction"]["status"] = "queued"
        self.assertEqual(run_operator_cycle(native_route_available=True), "hold")
        self.assertEqual(effects, [])
        self.readback["firstAction"]["status"] = "running"
        self.assertEqual(run_operator_cycle(native_route_available=True), "response lost")
        self.assertEqual(run_operator_cycle(native_route_available=True), "hold")
        self.assertEqual(effects, [SOURCE])
        self.assertEqual(run_operator_cycle(native_route_available=True, archived=True), "archived")
        self.assertEqual(effects, [SOURCE])

    def test_installed_runbook_orders_readiness_effect_and_reconciliation(self):
        operating = (self.root / "docs/cos/operating.md").read_text(encoding="utf-8")
        archive = " ".join(operating.split("**Verify the source archive.**", 1)[1].split())
        order = ["packet.py archive-ready", "packet.py archive-reserve",
                 "set_thread_archived", "list_archived_threads", "packet.py archive-verify"]
        offsets = [archive.index(step) for step in order]
        self.assertEqual(offsets, sorted(offsets))
        self.assertIn("threadId", archive)
        self.assertIn("hostId", archive)
        self.assertIn("one submission per transfer", archive)
        self.assertIn("Keep the original attempt", archive)
        self.assertIn("120 seconds", archive)
        self.assertIn("nextCursor", archive)
