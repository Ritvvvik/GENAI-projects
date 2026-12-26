import time
from dataclasses import dataclass, field
from typing import Any

from code_engine.code_executor import CodeExecutor, EvaluationReport
from config.config_reader import settings
from llm.prompt_engine import (
    get_code_generator_agent_prompt,
    get_code_improver_agent_prompt,
    get_plan_generator_agent_prompt,
    get_plan_verifier_agent_prompt,
    get_retriever_agent_prompt,
)
from utils.parser import parse_response
from utils.problem import Problem

@dataclass(frozen=True)
class SolverResult:
    solved: bool
    plan: str
    code: str
    test_cases: int
    passed_test_cases: int
    attempted_test_cases: int
    code_attempts: int
    improvement_calls: int
    plans_tried: int
    duration_seconds: float
    agent_invocations: dict[str, int] = field(default_factory=dict)
    final_outcomes: dict[str, int] = field(default_factory=dict)


class CodeContestSolverMapCoder:
    """Sequential multi-agent solver; ``generate`` keeps the original tuple API."""

    def __init__(
        self,
        *,
        retriever: Any = None,
        planner: Any = None,
        verifier: Any = None,
        generator: Any = None,
        improver: Any = None,
        executor: CodeExecutor | None = None,
    ):
        self._agent_overrides = {
            "retriever": retriever,
            "planner": planner,
            "verifier": verifier,
            "generator": generator,
            "improver": improver,
        }
        self.code_executor = executor or CodeExecutor()
        self._resolved_agents: dict[str, Any] | None = None
        self._configure_observability()

    @staticmethod
    def _configure_observability() -> None:
        if not settings.logfire.token:
            return
        import logfire

        logfire.configure(token=settings.logfire.token)
        logfire.instrument_pydantic_ai()

    def _agents(self) -> dict[str, Any]:
        if self._resolved_agents is None:
            factories = {}
            if any(agent is None for agent in self._agent_overrides.values()):
                from agents.code_generator import create_code_generator_agent
                from agents.code_improver import create_code_improver_agent
                from agents.plan_generator import create_plan_generator_agent
                from agents.plan_verifier import create_plan_verifier_agent
                from agents.retriever_agent import create_retriever_agent

                factories = {
                    "retriever": create_retriever_agent,
                    "planner": create_plan_generator_agent,
                    "verifier": create_plan_verifier_agent,
                    "generator": create_code_generator_agent,
                    "improver": create_code_improver_agent,
                }
            self._resolved_agents = {
                role: agent
                if agent is not None
                else factories[role]()
                for role, agent in self._agent_overrides.items()
            }
        return self._resolved_agents

    @staticmethod
    async def _invoke(
        role: str, agent: Any, prompt: str, calls: dict[str, int]
    ) -> Any:
        calls[role] = calls.get(role, 0) + 1
        result = await agent.run(prompt)
        return result.output

    async def retrieve_similar_problems(
        self, problem: Problem
    ) -> tuple[list[Any], str]:
        output = await self._invoke(
            "retriever",
            self._agents()["retriever"],
            get_retriever_agent_prompt(problem),
            {},
        )
        return output.similar_problems, output.algorithm_technique

    async def generate_plans_with_verified_scores(
        self,
        problem: Problem,
        similar_problems: list[Any],
        algorithm_technique: str,
    ) -> list[tuple[str, float, Any]]:
        agents = self._agents()
        plans = []
        for similar_problem in similar_problems:
            plan = await self._invoke(
                "planner",
                agents["planner"],
                get_plan_generator_agent_prompt(
                    similar_problem, problem, algorithm_technique
                ),
                {},
            )
            verification = await self._invoke(
                "verifier",
                agents["verifier"],
                get_plan_verifier_agent_prompt(problem, plan),
                {},
            )
            plans.append(
                (plan, verification.confidence_score, similar_problem)
            )
        return sorted(plans, key=lambda candidate: candidate[1], reverse=True)

    async def _solve_plan(
        self,
        problem: Problem,
        plan: str,
        agents: dict[str, Any],
        calls: dict[str, int],
    ) -> tuple[bool, str, str, EvaluationReport, int, int, int]:
        code = parse_response(
            await self._invoke(
                "generator",
                agents["generator"],
                get_code_generator_agent_prompt(problem, plan),
                calls,
            )
        )
        code_attempts = 0
        improvement_calls = 0
        attempted_test_cases = 0

        for attempt in range(settings.max_iter + 1):
            report = self.code_executor.evaluate_report(
                problem.src_uid, problem.unit_tests, code
            )
            code_attempts += 1
            attempted_test_cases += len(report.results)
            if report.passed or attempt == settings.max_iter:
                return (
                    report.passed,
                    plan,
                    code,
                    report,
                    code_attempts,
                    improvement_calls,
                    attempted_test_cases,
                )

            improved = await self._invoke(
                "improver",
                agents["improver"],
                get_code_improver_agent_prompt(
                    problem, code, report.feedback(), plan
                ),
                calls,
            )
            code = parse_response(improved.modified_code)
            plan = improved.modified_plan
            improvement_calls += 1

        raise RuntimeError("The solver exhausted its attempt loop unexpectedly.")

    async def generate_detailed(self, problem: Problem) -> SolverResult:
        started = time.perf_counter()
        agents = self._agents()
        calls: dict[str, int] = {}
        retrieved = await self._invoke(
            "retriever",
            agents["retriever"],
            get_retriever_agent_prompt(problem),
            calls,
        )
        if not retrieved.similar_problems:
            raise ValueError("The retriever returned no candidate problems.")

        plans = []
        for similar_problem in retrieved.similar_problems:
            plan = await self._invoke(
                "planner",
                agents["planner"],
                get_plan_generator_agent_prompt(
                    similar_problem,
                    problem,
                    retrieved.algorithm_technique,
                ),
                calls,
            )
            verification = await self._invoke(
                "verifier",
                agents["verifier"],
                get_plan_verifier_agent_prompt(problem, plan),
                calls,
            )
            plans.append((plan, verification.confidence_score))
        plans.sort(key=lambda candidate: candidate[1], reverse=True)

        final_report: EvaluationReport | None = None
        final_plan = ""
        final_code = ""
        attempts = 0
        improvements = 0
        attempted_tests = 0
        plans_tried = 0
        solved = False
        for plan, _score in plans:
            plans_tried += 1
            (
                solved,
                final_plan,
                final_code,
                final_report,
                plan_attempts,
                plan_improvements,
                plan_test_count,
            ) = await self._solve_plan(problem, plan, agents, calls)
            attempts += plan_attempts
            improvements += plan_improvements
            attempted_tests += plan_test_count
            if solved:
                break

        if final_report is None:
            raise ValueError("No solution plans were generated.")
        outcome_counts: dict[str, int] = {}
        for result in final_report.results:
            outcome_counts[result.outcome.value] = (
                outcome_counts.get(result.outcome.value, 0) + 1
            )
        return SolverResult(
            solved=solved,
            plan=final_plan,
            code=final_code,
            test_cases=len(final_report.results),
            passed_test_cases=final_report.passed_count,
            attempted_test_cases=attempted_tests,
            code_attempts=attempts,
            improvement_calls=improvements,
            plans_tried=plans_tried,
            duration_seconds=time.perf_counter() - started,
            agent_invocations=calls,
            final_outcomes=outcome_counts,
        )

    async def generate(self, problem: Problem) -> tuple[bool, str, str]:
        result = await self.generate_detailed(problem)
        return result.solved, result.plan, result.code


class DirectCodeContestSolver:
    """One-agent baseline: generate once, then evaluate without feedback."""

    def __init__(
        self,
        *,
        generator: Any = None,
        executor: CodeExecutor | None = None,
    ):
        self.generator = generator
        self.code_executor = executor or CodeExecutor()

    async def generate_detailed(self, problem: Problem) -> SolverResult:
        started = time.perf_counter()
        generator = self.generator
        if generator is None:
            from agents.code_generator import create_code_generator_agent

            generator = create_code_generator_agent()
        generated = await generator.run(
            get_code_generator_agent_prompt(
                problem, "Solve the problem directly without a provided plan."
            )
        )
        code = parse_response(generated.output)
        report = self.code_executor.evaluate_report(
            problem.src_uid, problem.unit_tests, code
        )
        outcomes: dict[str, int] = {}
        for result in report.results:
            outcomes[result.outcome.value] = outcomes.get(result.outcome.value, 0) + 1
        return SolverResult(
            solved=report.passed,
            plan="Direct generation (no separate planning agent).",
            code=code,
            test_cases=len(report.results),
            passed_test_cases=report.passed_count,
            attempted_test_cases=len(report.results),
            code_attempts=1,
            improvement_calls=0,
            plans_tried=1,
            duration_seconds=time.perf_counter() - started,
            agent_invocations={"generator": 1},
            final_outcomes=outcomes,
        )

    async def generate(self, problem: Problem) -> tuple[bool, str, str]:
        result = await self.generate_detailed(problem)
        return result.solved, result.plan, result.code
