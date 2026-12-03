"""Exercise session rollover through an installed Chief of Staff kit."""

import json
import subprocess
import sys
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CONTINUE = "CONTINUE"
FRESH = "FRESH REQUIRED"
SIGNALS = {
    "context_percent": 62,
    "context_signal": "none",
    "stalled_reconstruction_cycles": 0,
    "successive_packet_would_start": False,
    "carried_implement_review_publish": False,
    "approvals_consumed": False,
}


class InstalledRolloverTest(unittest.TestCase):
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

    def run_tool(self, *args, cwd=None):
        return subprocess.run(
            [sys.executable, str(self.tool), *args],
            cwd=cwd or self.root,
            capture_output=True,
            text=True,
        )

    def budget(self, signals):
        observations = self.root / "signals.json"
        observations.write_text(signals, encoding="utf-8")
        return self.run_tool("session-budget", str(observations))

    def assert_budget(self, decision, reason, **signals):
        result = self.budget(json.dumps({**SIGNALS, **signals}))
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout), {"decision": decision, "reason": reason})

    def test_context_threshold_is_inclusive(self):
        self.assert_budget(CONTINUE, "within-budget", context_percent=84.99)
        self.assert_budget(FRESH, "context-threshold", context_percent=85)
        self.assert_budget(FRESH, "context-threshold", context_percent=100)

    def test_provider_warning_or_crowding_works_without_a_measurement(self):
        for signal in ("early-warning", "precompact", "crowded"):
            with self.subTest(signal=signal):
                self.assert_budget(FRESH, signal, context_percent=None, context_signal=signal)
        self.assert_budget(FRESH, "precompact", context_percent=90, context_signal="precompact")

    def test_wait_and_progress_continue_but_repeated_reconstruction_stops(self):
        self.assert_budget(CONTINUE, "within-budget", stalled_reconstruction_cycles=1)
        # Waiting on a scheduled provider result leaves the observed count unchanged.
        self.assert_budget(CONTINUE, "within-budget", context_percent=None, stalled_reconstruction_cycles=1)
        self.assert_budget(FRESH, "stalled-reconstruction", stalled_reconstruction_cycles=2)
        # New evidence resets the observed count.
        self.assert_budget(CONTINUE, "within-budget", stalled_reconstruction_cycles=0)

    def test_existing_packet_boundaries_each_trigger_rollover(self):
        for signal, reason in (
            ("successive_packet_would_start", "successive-packet"),
            ("carried_implement_review_publish", "packet-closeout"),
            ("approvals_consumed", "approvals-consumed"),
        ):
            with self.subTest(signal=signal):
                self.assert_budget(FRESH, reason, **{signal: True})

    def test_invalid_observations_cannot_return_continue(self):
        invalid = (
            {},
            [],
            {**SIGNALS, "unknown": False},
            {**SIGNALS, "context_percent": True},
            {**SIGNALS, "context_percent": -1},
            {**SIGNALS, "context_percent": float("nan")},
            {**SIGNALS, "context_percent": 101},
            {**SIGNALS, "context_signal": ["warning"]},
            {**SIGNALS, "stalled_reconstruction_cycles": -1},
            {**SIGNALS, "stalled_reconstruction_cycles": 2.0},
            {**SIGNALS, "approvals_consumed": "false"},
        )
        duplicate = json.dumps(SIGNALS)[:-1] + ', "context_percent": 0}'
        for raw in (*map(json.dumps, invalid), duplicate, "{"):
            with self.subTest(observation=raw):
                result = self.budget(raw)
                self.assertEqual(result.returncode, 1, result.stderr)
                self.assertEqual(result.stdout, "")
                self.assertTrue(result.stderr.startswith("error:"), result.stderr)

    def reserve_fixture(self, checkout):
        def git(*args):
            return subprocess.check_output(["git", *args], cwd=checkout, text=True).strip()

        git("init", "-q")
        git("-c", "user.name=Fixture", "-c", "user.email=fixture@example.test",
            "-c", "commit.gpgSign=false", "commit", "--allow-empty", "-qm", "Base")
        packet = checkout / "packet.json"
        packet.write_text(json.dumps({
            "id": "example",
            "base": git("rev-parse", "HEAD"),
            "paths": ["guide.md"],
            "criteria": {"readable": "Guide is readable."},
            "gates": {},
        }), encoding="utf-8")
        reserved = self.run_tool("claim", str(packet), "--owner", "outgoing", cwd=checkout)
        self.assertEqual(reserved.returncode, 0, reserved.stderr)
        return reserved.stdout.strip()

    def transfer(self, checkout, claim, *, owner="outgoing", successor="incoming"):
        return self.run_tool(
            "transfer", claim, "--owner", owner, "--successor", successor, cwd=checkout
        )

    def test_claim_transfer_preserves_packet_and_rejects_stale_replay(self):
        with tempfile.TemporaryDirectory() as checkout:
            checkout = Path(checkout)
            claim = self.reserve_fixture(checkout)
            before = json.loads(self.run_tool("status", cwd=checkout).stdout)
            self.assertEqual(self.transfer(checkout, claim, owner="other").returncode, 1)
            self.assertEqual(self.transfer(checkout, claim, successor="outgoing").returncode, 1)
            successor = self.transfer(checkout, claim)
            self.assertEqual(successor.returncode, 0, successor.stderr)
            after = json.loads(self.run_tool("status", cwd=checkout).stdout)
            self.assertEqual(after["claim"], successor.stdout.strip())
            self.assertNotEqual(after["claim"], claim)
            self.assertEqual(after["owner"], "incoming")
            for key in ("packet", "base", "packet_sha256"):
                self.assertEqual(before[key], after[key])
            self.assertEqual(self.transfer(checkout, claim).returncode, 1)
            self.assertEqual(self.run_tool("release", claim, cwd=checkout).returncode, 1)

    def test_two_transfers_cannot_both_win(self):
        with tempfile.TemporaryDirectory() as checkout:
            checkout = Path(checkout)
            claim = self.reserve_fixture(checkout)
            with ThreadPoolExecutor(max_workers=2) as executor:
                futures = [
                    executor.submit(self.transfer, checkout, claim, successor=owner)
                    for owner in ("first", "second")
                ]
                attempts = [future.result() for future in futures]
            self.assertEqual(sorted(result.returncode for result in attempts), [0, 1])
            winner = next(result.stdout.strip() for result in attempts if result.returncode == 0)
            self.assertEqual(json.loads(self.run_tool("status", cwd=checkout).stdout)["claim"], winner)

    def test_installed_protocol_requires_the_gate_and_verified_rollover(self):
        operating = (self.root / "docs/cos/operating.md").read_text(encoding="utf-8")
        portable = operating.split("<!-- COS:portable:start -->", 1)[1].split(
            "<!-- COS:portable:end -->", 1
        )[0]
        self.assertIn("python3 docs/cos/packet.py session-budget OBSERVATIONS.json", portable)
        text = " ".join(portable.split()).lower()
        for phrase in (
            "before starting a new packet",
            "for a status report with unchanged observations, reuse the last decision",
            "routine provider waiting",
            "approval for the pending action or scope has already been consumed",
            "fresh history",
            "one launch correlation",
            "include the correlation in the native request",
            "exact checkpoint",
            "packet.py transfer claim_id",
            "approvals do not transfer",
            "native launch is unavailable or unapproved",
        ):
            with self.subTest(phrase=phrase):
                self.assertIn(phrase, text)
        launch = text.split("3. **launch once.**", 1)[1].split("4. **verify and transfer.**", 1)[0]
        self.assertIn("one open rollover intent per project and outgoing coordinator", launch)
        self.assertIn("freeze the checkpoint and correlation inside the intent", launch)
        self.assertIn("on resume, reconcile the existing intent before considering a newer checkpoint", launch)
        transfer = text.split("4. **verify and transfer.**", 1)[1].split("5. **use a bounded fallback.**", 1)[0]
        stages = (
            "the successor stays strictly read-only",
            "packet.py transfer claim_id",
            "the successor independently queries",
            "its own verified session id",
        )
        for stage in stages:
            self.assertIn(stage, transfer)
        offsets = [transfer.index(stage) for stage in stages]
        self.assertEqual(offsets, sorted(offsets))
        self.assertIn("project-managed reservations require equivalent independent readback", transfer)
        self.assertIn("on stale, failed, or ambiguous transfer, both sessions stay fenced", transfer)
        for harness in (".agents", ".claude"):
            skill = self.root / harness / "skills/chief-of-staff/SKILL.md"
            with self.subTest(harness=harness):
                self.assertIn("Session budget", skill.read_text(encoding="utf-8"))
        for name in ("USAGE.md", "HOW-IT-WORKS.md"):
            docs = (ROOT / "docs" / name).read_text(encoding="utf-8")
            self.assertIn("Session: CONTINUE", docs)
            self.assertIn("Session: FRESH REQUIRED", docs)


if __name__ == "__main__":
    unittest.main()
