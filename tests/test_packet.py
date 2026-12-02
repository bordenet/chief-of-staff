import hashlib
import json
import subprocess
import sys
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

TOOL = Path(__file__).resolve().parents[1] / "templates" / "docs" / "cos" / "packet.py"


class PacketTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        root = Path(directory.name)
        self.repo = root / "checkout"
        self.repo.mkdir()
        self.git("init", "-q")
        self.git("config", "user.name", "Packet Test")
        self.git("config", "user.email", "packets@example.test")
        self.git("config", "commit.gpgsign", "false")
        self.commit_file("guide.md", "Base text")
        self.packet_path = root / "packet.json"
        self.packet = {
            "id": "guide-update",
            "base": self.git("rev-parse", "HEAD"),
            "paths": ["guide.md", "docs/examples/"],
            "criteria": {"guide-works": "Walk through the guide from a clean checkout."},
            "gates": {"tests": "make test"},
        }
        self.packet_path.write_text(json.dumps(self.packet), encoding="utf-8")
        self.commit_file("guide.md", "New text")
        self.commit_file("docs/examples/subdirectory/demo.md", "Example text")
        self.evidence_path = root / "acceptance.json"
        self.evidence = {
            "packet": self.packet["id"],
            "packet_sha256": hashlib.sha256(self.packet_path.read_bytes()).hexdigest(),
            "commit": self.git("rev-parse", "HEAD"),
            "implementer": "build-session",
            "reviewer": "review-session",
            "criteria": {"guide-works": {"result": "PASS", "evidence": "QA guide log"}},
            "gates": {"tests": {"command": "make test", "exit_code": 0, "evidence": "CI run 42"}},
        }

    def git(self, *args):
        return subprocess.check_output(["git", *args], cwd=self.repo, text=True).strip()

    def commit_file(self, path, text):
        dest = self.repo / path
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(text, encoding="utf-8")
        self.git("add", "--", path)
        self.git("commit", "-qm", f"Update {path}")

    def run_tool(self, *args, cwd=None):
        return subprocess.run(
            [sys.executable, str(TOOL), *args],
            cwd=cwd or self.repo,
            capture_output=True,
            text=True,
        )

    def verify_record(self, *options, reviewer="review-session", cwd=None):
        self.evidence_path.write_text(json.dumps(self.evidence), encoding="utf-8")
        return self.run_tool(
            "verify",
            self.packet_path,
            self.evidence_path,
            "--implementer",
            "build-session",
            "--reviewer",
            reviewer,
            *options,
            cwd=cwd,
        )

    def assert_rejected(self, result, message):
        self.assertNotEqual(result.returncode, 0, result.stdout)
        self.assertIn(message, result.stderr)

    def test_valid_record_and_path_prefix(self):
        result = self.verify_record()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.commit_file("docs/examples-old/demo.md", "Outside the allowed directory")
        self.evidence["commit"] = self.git("rev-parse", "HEAD")
        self.assert_rejected(self.verify_record(), "path outside")

    def test_verify_checks_paths_outside_the_current_subdirectory(self):
        self.git("config", "diff.relative", "true")
        subdirectory = self.repo / "docs"
        valid = self.verify_record(cwd=subdirectory)
        self.assertEqual(valid.returncode, 0, valid.stderr)
        self.commit_file("outside.md", "Outside the allowed paths")
        self.evidence["commit"] = self.git("rev-parse", "HEAD")
        result = self.verify_record(cwd=subdirectory)
        self.assert_rejected(result, "path outside the sealed packet: outside.md")

    def test_verify_checks_submodule_paths_when_git_ignores_them(self):
        self.git("config", "diff.ignoreSubmodules", "all")
        head = self.git("rev-parse", "HEAD")
        self.git("update-index", "--add", "--cacheinfo", f"160000,{head},vendor/library")
        self.git("commit", "-qm", "Add an out-of-scope submodule reference")
        self.evidence["commit"] = self.git("rev-parse", "HEAD")
        self.assert_rejected(self.verify_record(), "path outside the sealed packet: vendor/library")

    def test_verify_rejects_stale_head_and_unsealed_packet(self):
        self.commit_file("guide.md", "Another edit")
        self.assert_rejected(self.verify_record(), "full candidate commit")
        self.evidence["commit"] = self.git("rev-parse", "HEAD")
        self.packet_path.write_text(json.dumps(self.packet, indent=2), encoding="utf-8")
        self.assert_rejected(self.verify_record(), "packet digest differs")

    def test_verify_rejects_self_review_and_wrong_review_identity(self):
        self.assert_rejected(self.verify_record(reviewer="build-session"), "distinct sessions")
        self.assert_rejected(self.verify_record(reviewer="other-session"), "reviewer differs")

    def test_verify_rejects_failed_or_missing_checks(self):
        self.evidence["criteria"]["guide-works"]["result"] = "FAIL"
        self.assert_rejected(self.verify_record(), "needs PASS")
        self.evidence["criteria"]["guide-works"]["result"] = "PASS"
        self.evidence["gates"]["tests"]["exit_code"] = False
        self.assert_rejected(self.verify_record(), "exit code 0")
        self.evidence["gates"].clear()
        self.assert_rejected(self.verify_record(), "must match the sealed packet IDs")

    def test_verify_rejects_a_candidate_outside_sealed_history(self):
        self.git("switch", "-q", "-c", "separate-history", self.packet["base"])
        self.commit_file("guide.md", "First history")
        self.packet["base"] = self.git("rev-parse", "HEAD")
        self.packet_path.write_text(json.dumps(self.packet), encoding="utf-8")
        self.evidence["packet_sha256"] = hashlib.sha256(self.packet_path.read_bytes()).hexdigest()
        self.git("switch", "-q", "--detach", self.evidence["commit"])
        self.assert_rejected(self.verify_record(), "does not descend")

    def test_queue_claim_is_shared_and_release_is_compare_and_swap(self):
        worktree = self.repo.parent / "second worktree"
        self.git("worktree", "add", "-q", "--detach", str(worktree))
        with ThreadPoolExecutor(max_workers=2) as threads:
            attempts = [
                threads.submit(
                    self.run_tool,
                    "claim",
                    self.packet_path,
                    "--owner",
                    "coordinator",
                    cwd=checkout,
                )
                for checkout in [self.repo, worktree]
            ]
        winner, loser = sorted(
            (attempt.result() for attempt in attempts), key=lambda result: result.returncode
        )
        self.assertEqual(winner.returncode, 0, winner.stderr)
        self.assert_rejected(loser, "claim")
        oid = winner.stdout.strip()
        status = self.run_tool("status", cwd=worktree)
        self.assertEqual(json.loads(status.stdout)["claim"], oid)
        self.assertEqual(self.run_tool("release", oid).returncode, 0)
        new_claim = self.run_tool("claim", self.packet_path, "--owner", "coordinator", cwd=worktree)
        self.assertEqual(new_claim.returncode, 0, new_claim.stderr)
        self.assertNotEqual(new_claim.stdout.strip(), oid)
        self.assert_rejected(self.run_tool("release", oid), "claim changed")
        self.assertEqual(
            self.run_tool("release", new_claim.stdout.strip(), cwd=worktree).returncode, 0
        )
        self.assertEqual(self.run_tool("status").stdout.strip(), "No active claim.")

    def test_live_claim_binds_the_packet_before_evidence_verification(self):
        claim = self.run_tool("claim", self.packet_path, "--owner", "coordinator")
        self.assertEqual(claim.returncode, 0, claim.stderr)
        oid = claim.stdout.strip()
        verified = self.verify_record("--claim", oid)
        self.assertEqual(verified.returncode, 0, verified.stderr)
        self.packet_path.write_text(json.dumps(self.packet, indent=2), encoding="utf-8")
        self.evidence["packet_sha256"] = hashlib.sha256(self.packet_path.read_bytes()).hexdigest()
        self.assert_rejected(self.verify_record("--claim", oid), "differs from the active claim")

    def test_packet_rejects_duplicate_json_keys(self):
        self.packet_path.write_text('{"id":"one","id":"two"}', encoding="utf-8")
        claim = self.run_tool("claim", self.packet_path, "--owner", "coordinator")
        self.assert_rejected(claim, "duplicate JSON key")


if __name__ == "__main__":
    unittest.main()
