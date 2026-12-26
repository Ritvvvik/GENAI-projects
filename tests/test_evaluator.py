import unittest

from evaluator import problem_from_record, summarize


class EvaluatorTests(unittest.TestCase):
    def test_summary_reports_problem_and_final_test_rates(self):
        summary = summarize(
            [
                {
                    "solved": True,
                    "test_cases": 2,
                    "passed_test_cases": 2,
                    "duration_seconds": 1.0,
                    "code_attempts": 2,
                    "improvement_calls": 1,
                    "agent_invocations": {"generator": 1, "improver": 1},
                },
                {
                    "solved": False,
                    "test_cases": 1,
                    "passed_test_cases": 0,
                    "duration_seconds": 3.0,
                    "code_attempts": 1,
                    "improvement_calls": 0,
                    "agent_invocations": {"generator": 1},
                },
            ]
        )
        self.assertEqual(summary["success_rate_pct"], 50.0)
        self.assertEqual(summary["final_test_pass_rate_pct"], 66.67)
        self.assertEqual(summary["agent_invocations"], 3)

    def test_loads_legacy_json_encoded_hidden_tests(self):
        problem = problem_from_record(
            {
                "src_uid": "legacy",
                "prob_desc_description": "A problem.",
                "hidden_unit_tests": '[{"input":"x","output":"y"}]',
            }
        )
        self.assertEqual(problem.src_uid, "legacy")
        self.assertEqual(problem.unit_tests, [{"input": "x", "output": "y"}])


if __name__ == "__main__":
    unittest.main()
