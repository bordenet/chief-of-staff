"""Session-budget / context-pressure gate for the portable CoS kit.

The durable control lives in stamped protocol text. These tests lock the
required contract language and prove both status outcomes the coordinator
must emit.
"""

from __future__ import annotations

import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OPERATING = ROOT / "templates" / "docs" / "cos" / "operating.md"
SKILL = ROOT / "templates" / "docs" / "cos" / "SKILL.md"
USAGE = ROOT / "docs" / "USAGE.md"
HOW_IT_WORKS = ROOT / "docs" / "HOW-IT-WORKS.md"

SESSION_CONTINUE = "Session: CONTINUE"
SESSION_FRESH = "Session: FRESH REQUIRED"
RESUME_PROMPT_RE = re.compile(
    r"CoS:\s*<project>\s+Resume from origin/<default>\s+@\s*<sha>\.\s*"
    r"<done milestones>\.\s*Next packet:\s*<name>\."
)


def decide_session_budget(
    *,
    successive_packet_would_start: bool = False,
    carried_implement_review_publish: bool = False,
    approvals_consumed: bool = False,
    context_crowded: bool = False,
    short_reconcile_or_status_with_headroom: bool = False,
) -> str:
    """Apply the portable session-budget fire rules."""
    if any(
        (
            successive_packet_would_start,
            carried_implement_review_publish,
            approvals_consumed,
            context_crowded,
        )
    ):
        return SESSION_FRESH
    if short_reconcile_or_status_with_headroom:
        return SESSION_CONTINUE
    return SESSION_FRESH


def resume_prompt(
    *,
    project: str,
    default_branch: str,
    sha: str,
    done_milestones: str,
    next_packet: str,
    note: str = "",
) -> str:
    """Build the pasteable resume prompt required on FRESH REQUIRED."""
    body = (
        f"CoS: {project} Resume from origin/{default_branch} @ {sha}. "
        f"{done_milestones}. Next packet: {next_packet}."
    )
    if note:
        body = f"{body} {note}"
    return body


def status_report(body: str, session: str) -> str:
    return f"{body.rstrip()}\n{session}\n"


class SessionBudgetContractTest(unittest.TestCase):
    def test_operating_portable_section_requires_session_line(self):
        text = OPERATING.read_text(encoding="utf-8")
        portable = text.split("<!-- COS:portable:start -->", 1)[1].split(
            "<!-- COS:portable:end -->", 1
        )[0]
        self.assertIn("## Session budget", portable)
        self.assertIn(SESSION_CONTINUE, portable)
        self.assertIn(SESSION_FRESH, portable)
        self.assertIn("successive packet", portable.lower())
        self.assertIn("implement + review + publish", portable)
        self.assertIn("approvals do not transfer", portable)
        self.assertIn("context is crowded", portable.lower())
        self.assertTrue(RESUME_PROMPT_RE.search(portable), portable)
        self.assertIn("do not start the next packet", portable.lower())
        self.assertIn("Prefer", portable)
        self.assertIn("CONTINUE", portable)

    def test_skill_requires_session_status_on_every_report(self):
        text = SKILL.read_text(encoding="utf-8")
        self.assertIn(SESSION_CONTINUE, text)
        self.assertIn(SESSION_FRESH, text)
        self.assertRegex(
            text,
            re.compile(r"every status|status report", re.IGNORECASE),
        )

    def test_docs_describe_the_gate(self):
        usage = USAGE.read_text(encoding="utf-8")
        how = HOW_IT_WORKS.read_text(encoding="utf-8")
        combined = usage + "\n" + how
        self.assertIn(SESSION_CONTINUE, combined)
        self.assertIn(SESSION_FRESH, combined)
        self.assertIn("session budget", combined.lower())


class SessionBudgetDecisionTest(unittest.TestCase):
    def test_post_closeout_successive_packet_requires_fresh_and_prompt(self):
        """Path (a): closed packet, next packet would start → FRESH REQUIRED."""
        session = decide_session_budget(
            successive_packet_would_start=True,
            carried_implement_review_publish=True,
            approvals_consumed=True,
        )
        self.assertEqual(session, SESSION_FRESH)
        prompt = resume_prompt(
            project="demo",
            default_branch="main",
            sha="4ed690f",
            done_milestones="M9 closed",
            next_packet="M10",
            note="Do not continue in this thread.",
        )
        report = status_report(
            "Packet M9 accepted and merged.\nNext work is M10.",
            session,
        )
        self.assertIn(SESSION_FRESH, report)
        self.assertNotIn(SESSION_CONTINUE, report)
        self.assertEqual(
            prompt,
            "CoS: demo Resume from origin/main @ 4ed690f. "
            "M9 closed. Next packet: M10. Do not continue in this thread.",
        )
        # Coordinator must stop in-thread succession when FRESH REQUIRED.
        self.assertTrue(session == SESSION_FRESH)

    def test_mid_packet_status_with_headroom_continues(self):
        """Path (b): mid-packet status with headroom → CONTINUE."""
        session = decide_session_budget(
            short_reconcile_or_status_with_headroom=True,
        )
        self.assertEqual(session, SESSION_CONTINUE)
        report = status_report(
            "Bound demo / packet M10.\nReviewer still running gates.",
            session,
        )
        self.assertIn(SESSION_CONTINUE, report)
        self.assertNotIn("FRESH REQUIRED", report)

    def test_any_fire_condition_alone_requires_fresh(self):
        for kwargs in (
            {"successive_packet_would_start": True},
            {"carried_implement_review_publish": True},
            {"approvals_consumed": True},
            {"context_crowded": True},
        ):
            with self.subTest(**kwargs):
                self.assertEqual(decide_session_budget(**kwargs), SESSION_FRESH)


if __name__ == "__main__":
    unittest.main()
