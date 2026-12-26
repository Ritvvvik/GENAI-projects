import asyncio
import unittest
from types import SimpleNamespace

from agents.retriever_agent import ProblemInfo
from code_contest_solver import CodeContestSolverMapCoder, DirectCodeContestSolver
from code_engine.code_executor import CodeExecutor
from utils.problem import Problem


class FakeAgent:
    def __init__(self, *outputs):
        self.outputs = list(outputs)
        self.prompts = []

    async def run(self, prompt):
        self.prompts.append(prompt)
        output = self.outputs.pop(0)
        return SimpleNamespace(output=output)


class SolverIntegrationTests(unittest.TestCase):
    def test_improves_failed_solution_and_reports_real_test_metrics(self):
        retriever = FakeAgent(
            SimpleNamespace(
                similar_problems=[
                    ProblemInfo(
                        description="Add two integers",
                        code="print(sum(map(int, input().split())))",
                        plan="Parse and add the two values.",
                    )
                ],
                algorithm_technique="Arithmetic",
            )
        )
        planner = FakeAgent("Parse both integers and print their sum.")
        verifier = FakeAgent(SimpleNamespace(confidence_score=90))
        generator = FakeAgent("print(0)")
        improver = FakeAgent(
            SimpleNamespace(
                current_plan="Print a constant.",
                modified_plan="Parse both integers and add them.",
                modified_code="a, b = map(int, input().split())\nprint(a + b)",
            )
        )
        solver = CodeContestSolverMapCoder(
            retriever=retriever,
            planner=planner,
            verifier=verifier,
            generator=generator,
            improver=improver,
            executor=CodeExecutor(timeout_seconds=1),
        )
        problem = Problem(
            src_uid="sum-test",
            description="Read and add two integers.",
            input_spec="One line with two integers.",
            output_spec="Print their sum.",
            sample_inputs=["1 2"],
            sample_outputs=["3"],
            notes="",
            unit_tests=[
                {"input": "1 2\n", "output": "3\n"},
                {"input": "-5 8\n", "output": "3\n"},
            ],
        )

        result = asyncio.run(solver.generate_detailed(problem))

        self.assertTrue(result.solved)
        self.assertEqual(result.code_attempts, 2)
        self.assertEqual(result.improvement_calls, 1)
        self.assertEqual(result.test_cases, 2)
        self.assertEqual(result.passed_test_cases, 2)
        self.assertEqual(result.attempted_test_cases, 4)
        self.assertEqual(result.agent_invocations["retriever"], 1)
        self.assertEqual(result.agent_invocations["improver"], 1)
        self.assertIn("Expected", improver.prompts[0])

    def test_direct_baseline_generates_once_and_runs_the_same_test_executor(self):
        generator = FakeAgent(
            "```python\nprint(sum(map(int, input().split())))\n```"
        )
        solver = DirectCodeContestSolver(
            generator=generator, executor=CodeExecutor(timeout_seconds=1)
        )
        problem = Problem(
            src_uid="sum-baseline",
            description="Add two integers.",
            input_spec="One line with two integers.",
            output_spec="Print their sum.",
            sample_inputs=["1 2"],
            sample_outputs=["3"],
            notes="",
            unit_tests=[{"input": "1 2\n", "output": "3"}],
        )

        result = asyncio.run(solver.generate_detailed(problem))

        self.assertTrue(result.solved)
        self.assertEqual(result.code_attempts, 1)
        self.assertEqual(result.improvement_calls, 0)
        self.assertEqual(result.agent_invocations, {"generator": 1})


if __name__ == "__main__":
    unittest.main()
