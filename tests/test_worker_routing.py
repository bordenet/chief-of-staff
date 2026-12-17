"""Check the routing rules delivered to an installed coordinator."""

import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class WorkerRoutingContractTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        temporary = tempfile.TemporaryDirectory()
        cls.addClassCleanup(temporary.cleanup)
        cls.project = Path(temporary.name)
        subprocess.run(
            [str(ROOT / "adopt-cos.sh"), "--adopt", "--path", temporary.name, "--harness"],
            check=True,
            capture_output=True,
            text=True,
        )
        operating = (cls.project / "docs/cos/operating.md").read_text(encoding="utf-8")
        cls.portable = operating.split("<!-- COS:portable:start -->", 1)[1].split(
            "<!-- COS:portable:end -->", 1
        )[0]

    def test_discovery_copies_route_forwarded_worker_replies(self):
        for tool in (".agents", ".claude"):
            with self.subTest(tool=tool):
                skill = self.project / tool / "skills/chief-of-staff/SKILL.md"
                text = skill.read_text(encoding="utf-8")
                self.assertIn("forwarded worker replies", text)
                self.assertIn("Route a worker reply", text)

    def test_reachable_worker_gets_reply_and_keeps_ownership(self):
        direct = "| The owning session is reachable and qualified for the in-scope action |"
        self.assertIn(direct, self.portable)
        decision = self.portable.split(direct, 1)[1].splitlines()[0]
        self.assertIn("Reply directly in the original session", decision)
        self.assertIn("Keep the worker as owner", decision)
        self.assertIn("Record delivery evidence", self.portable)
        self.assertIn("verify the worker's readback", self.portable)

    def test_takeover_requires_the_prior_worker_to_stop(self):
        transfer = "| The operator explicitly transfers ownership |"
        self.assertIn(transfer, self.portable)
        decision = self.portable.split(transfer, 1)[1].splitlines()[0]
        self.assertIn("stop the prior worker", decision)
        self.assertIn("Verify it has stopped", decision)
        self.assertIn("verify the successor before handing off", decision)

    def test_transfer_precedes_approval_for_a_separate_action(self):
        transfer = "| The operator explicitly transfers ownership |"
        approval = "| The next action requires the operator's authority |"
        self.assertIn("use the first matching row", self.portable)
        self.assertLess(self.portable.index(transfer), self.portable.index(approval))
        decision = self.portable.split(transfer, 1)[1].splitlines()[0]
        self.assertIn("record the pending decision for the successor", decision)
        self.assertIn("hold the action until approved", decision)

    def test_unknown_placement_or_missing_capability_blocks_action(self):
        self.assertIn("## Verify the worker session", self.portable)
        placement = self.portable.split("## Verify the worker session", 1)[1].split(
            "\n## ", 1
        )[0]
        self.assertIn("Before every dispatch, resume, action-bearing reply, or handoff", placement)
        self.assertIn("Claude, Cursor, and Codex workers", placement)
        self.assertIn("provider records or a verified host readback", placement)
        self.assertIn("approved data exposure and isolation", placement)
        self.assertIn("Block the action if placement is unknown", placement)
        self.assertIn("capabilities are missing", placement)

    def test_costly_loops_freeze_and_ask_matt(self):
        self.assertIn("## Costly loops", self.portable)
        costly = self.portable.split("## Costly loops", 1)[1].split("\n## ", 1)[0]
        self.assertIn("Ask Matt for help", costly)
        self.assertIn("Perplexity.ai", costly)
        self.assertIn("Instinct.ai", costly)
        self.assertIn('never "we."', costly)
        self.assertIn("fenced markdown code block", costly)
        self.assertIn("external", costly)
        self.assertIn("no private repos", costly)
        self.assertIn("public-docs procedures", costly)
        self.assertIn("exact blocker", costly)
        self.assertIn("constraints", costly)
        for tool in (".agents", ".claude"):
            with self.subTest(tool=tool):
                skill = (self.project / tool / "skills/chief-of-staff/SKILL.md").read_text(
                    encoding="utf-8"
                )
                self.assertIn("Costly loops", skill)

    def test_session_pin_attempt_budget_and_post_signin_pin_only(self):
        self.assertIn("## Interactive auth and session pin", self.portable)
        pin = self.portable.split("## Interactive auth and session pin", 1)[1].split(
            "\n## ", 1
        )[0]
        self.assertIn("0/1", pin)
        self.assertIn("Pin or assert only", pin)
        self.assertIn("AAM vs Identity Center permission set", pin)
        self.assertIn("CoS process defect", pin)


if __name__ == "__main__":
    unittest.main()
