import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


class CLITests(unittest.TestCase):
    def run_cli(self, policy, answer):
        return subprocess.run(
            [sys.executable, "-m", "grounded_or_not", "--policy", str(policy),
             "--answer", str(answer)],
            cwd=ROOT, capture_output=True, encoding="utf-8", check=False, timeout=10,
        )

    def test_cli_module_entry_point_accepts_reference_alias(self):
        command = [sys.executable, "-m", "grounded_or_not.cli"]
        help_result = subprocess.run(
            [*command, "--help"], cwd=ROOT, capture_output=True, encoding="utf-8", timeout=10,
        )
        self.assertEqual(help_result.returncode, 0, help_result.stderr)
        self.assertIn("--reference", help_result.stdout)

        result = subprocess.run(
            [*command, "--reference", "examples/policy.txt", "--answer", "examples/supported.txt"],
            cwd=ROOT, capture_output=True, encoding="utf-8", timeout=10,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stderr, "")
        row, = json.loads(result.stdout)
        self.assertEqual(row["verdict"], "supported")

    def test_documented_example_returns_three_verdicts_and_policy_quotes(self):
        policy = ROOT / "examples" / "refund_policy.txt"
        result = self.run_cli(policy, ROOT / "examples" / "answer.txt")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stderr, "")
        report = json.loads(result.stdout)
        self.assertEqual([row["verdict"] for row in report],
                         ["supported", "unsupported", "partially_supported"])
        self.assertIn("60 days", report[1]["explanation"])
        for row in report:
            self.assertEqual(row["evidence"], [{"line": 1, "text": policy.read_text().strip()}])
        repeat = self.run_cli(policy, ROOT / "examples" / "answer.txt")
        self.assertEqual(repeat.stdout, result.stdout)

    def test_return_examples_with_eligibility_restrictions(self):
        examples = ROOT / "examples"
        policy = examples / "policy.txt"
        for verdict, detail in (
            ("supported", "same qualifiers"),
            ("unsupported", "90 days"),
            ("partially_supported", "only unused products"),
        ):
            with self.subTest(verdict=verdict):
                answer = examples / f"{verdict}.txt"
                result = self.run_cli(policy, answer)
                self.assertEqual(result.returncode, 0, result.stderr)
                row, = json.loads(result.stdout)
                self.assertEqual(set(row), {"claim", "verdict", "evidence", "explanation"})
                self.assertEqual(row["claim"], answer.read_text(encoding="utf-8").strip())
                self.assertEqual(row["verdict"], verdict)
                self.assertIn(detail, row["explanation"])
                self.assertEqual(row["evidence"], [
                    {"line": 1, "text": policy.read_text(encoding="utf-8").splitlines()[0]},
                ])

    def test_numeric_mismatch_and_contradiction_quote_the_policy(self):
        policy = ROOT / "examples" / "policy.txt"
        policy_lines = policy.read_text(encoding="utf-8").splitlines()
        cases = (
            ("Customers may return unused products within 90 days of delivery.",
             1, ("90 days", "30 days")),
            ("Products that have been used are eligible for return.",
             3, ("opposite",)),
        )
        with tempfile.TemporaryDirectory() as directory:
            answer = Path(directory) / "answer.txt"
            for claim, line, details in cases:
                with self.subTest(claim=claim):
                    answer.write_text(claim, encoding="utf-8")
                    result = self.run_cli(policy, answer)
                    self.assertEqual(result.returncode, 0, result.stderr)
                    self.assertEqual(result.stderr, "")
                    row, = json.loads(result.stdout)
                    self.assertEqual(set(row), {"claim", "verdict", "evidence", "explanation"})
                    self.assertEqual(row["claim"], claim)
                    self.assertEqual(row["verdict"], "unsupported")
                    self.assertEqual(row["evidence"], [{"line": line, "text": policy_lines[line - 1]}])
                    for detail in details:
                        self.assertIn(detail, row["explanation"])

    def test_file_errors_have_no_json_or_traceback(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)
            blank = path / "blank.txt"
            blank.write_text("\n  ", encoding="utf-8")
            invalid = path / "invalid.txt"
            invalid.write_bytes(b"\xff\x00")
            policy = ROOT / "examples" / "policy.txt"
            answer = ROOT / "examples" / "answer.txt"
            for policy_path, answer_path, expected in (
                (path / "missing", answer, "Policy file not found"),
                (policy, path / "missing", "Answer file not found"),
                (blank, answer, "Policy text is empty"),
                (policy, blank, "Answer text is empty"),
                (policy, invalid, "Answer file must contain UTF-8 text"),
                (path, answer, "Cannot read policy file"),
            ):
                with self.subTest(expected=expected):
                    result = self.run_cli(policy_path, answer_path)
                    self.assertEqual(result.returncode, 2)
                    self.assertEqual(result.stdout, "")
                    self.assertIn(expected, result.stderr)
                    self.assertNotIn("Traceback", result.stderr)
