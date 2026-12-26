import unittest

from code_engine.code_executor import CodeExecutor, ExecOutcome


class CodeExecutorTests(unittest.TestCase):
    def setUp(self):
        self.executor = CodeExecutor(timeout_seconds=0.25)

    def test_passes_when_outputs_match_ignoring_whitespace(self):
        report = self.executor.evaluate_report(
            "sum",
            [{"input": "1 2\n", "output": ["3\n"]}],
            "a, b = map(int, input().split())\nprint(a + b)",
        )
        self.assertTrue(report.passed)
        self.assertEqual(report.passed_count, 1)

    def test_returns_useful_wrong_answer_feedback(self):
        passed, feedback = self.executor.evaluateWithFeedback(
            "sum",
            [{"input": "1 2\n", "output": "3"}],
            "print(0)",
        )
        self.assertFalse(passed)
        self.assertIn("WRONG_ANSWER", feedback)
        self.assertIn("1 2", feedback)

    def test_classifies_runtime_errors(self):
        report = self.executor.evaluate_report(
            "runtime", [{"input": "", "output": ""}], "raise RuntimeError('boom')"
        )
        self.assertEqual(report.results[0].outcome, ExecOutcome.RUNTIME_ERROR)
        self.assertIn("boom", report.feedback())

    def test_enforces_wall_clock_timeout(self):
        report = self.executor.evaluate_report(
            "timeout",
            [{"input": "", "output": ""}],
            "import time\ntime.sleep(5)",
        )
        self.assertEqual(
            report.results[0].outcome, ExecOutcome.TIME_LIMIT_EXCEEDED
        )

    def test_enforces_output_limit(self):
        executor = CodeExecutor(timeout_seconds=1, output_limit_bytes=128)
        report = executor.evaluate_report(
            "output-limit",
            [{"input": "", "output": ""}],
            "print('x' * 1000)",
        )
        self.assertEqual(
            report.results[0].outcome, ExecOutcome.OUTPUT_LIMIT_EXCEEDED
        )


if __name__ == "__main__":
    unittest.main()
