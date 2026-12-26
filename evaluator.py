import argparse
import asyncio
import hashlib
import json
import statistics
import sys
from datetime import datetime, timezone
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path
from typing import Any

from code_contest_solver import (
    CodeContestSolverMapCoder,
    DirectCodeContestSolver,
    SolverResult,
)
from code_engine.code_executor import (
    DEFAULT_MEMORY_LIMIT_MB,
    DEFAULT_OUTPUT_LIMIT_BYTES,
    DEFAULT_TIMEOUT_SECONDS,
)
from config.config_reader import settings
from utils.jsonl import read_jsonl
from utils.problem import Problem


def problem_from_record(record: dict[str, Any]) -> Problem:
    unit_tests = record.get("unit_tests", record.get("hidden_unit_tests"))
    if isinstance(unit_tests, str):
        unit_tests = json.loads(unit_tests)
    if not isinstance(unit_tests, list):
        raise ValueError(
            f"Problem {record.get('src_uid', '<unknown>')} needs a unit_tests list."
        )

    return Problem(
        src_uid=str(record.get("src_uid", record.get("id", "unknown"))),
        description=record.get("description", record.get("prob_desc_description", "")),
        input_spec=record.get("input_spec", record.get("prob_desc_input_spec", "")),
        output_spec=record.get("output_spec", record.get("prob_desc_output_spec", "")),
        sample_inputs=record.get(
            "sample_inputs", record.get("prob_desc_sample_inputs", [])
        ),
        sample_outputs=record.get(
            "sample_outputs", record.get("prob_desc_sample_outputs", [])
        ),
        notes=record.get("notes", record.get("prob_desc_notes", "")),
        unit_tests=unit_tests,
    )


def summarize(results: list[dict[str, Any]]) -> dict[str, Any]:
    if not results:
        raise ValueError("No evaluation results were produced.")

    total = len(results)
    solved = sum(result["solved"] for result in results)
    total_tests = sum(result["test_cases"] for result in results)
    passed_tests = sum(result["passed_test_cases"] for result in results)
    durations = [result["duration_seconds"] for result in results]
    invocations = [
        sum(result["agent_invocations"].values()) for result in results
    ]
    return {
        "problems": total,
        "solved": solved,
        "success_rate_pct": round(100 * solved / total, 2),
        "final_tests_passed": passed_tests,
        "final_test_cases": total_tests,
        "final_test_pass_rate_pct": round(
            100 * passed_tests / total_tests, 2
        )
        if total_tests
        else 0.0,
        "mean_duration_seconds": round(statistics.mean(durations), 3),
        "mean_code_attempts": round(
            statistics.mean(result["code_attempts"] for result in results), 2
        ),
        "mean_improvement_calls": round(
            statistics.mean(result["improvement_calls"] for result in results), 2
        ),
        "agent_invocations": sum(invocations),
        "mean_agent_invocations_per_problem": round(
            statistics.mean(invocations), 2
        ),
    }


async def evaluate(args: argparse.Namespace) -> dict[str, Any]:
    input_path = Path(args.input)
    records = read_jsonl(str(input_path))
    if args.limit is not None:
        records = records[: args.limit]
    if not records:
        raise ValueError(f"No problems found in {args.input}.")

    modes = (
        ("multiagent", "direct")
        if args.mode == "compare"
        else (args.mode,)
    )
    solvers = {
        "multiagent": CodeContestSolverMapCoder(),
        "direct": DirectCodeContestSolver(),
    }
    per_mode: dict[str, list[dict[str, Any]]] = {
        mode: [] for mode in modes
    }
    for record in records:
        problem = problem_from_record(record)
        for mode in modes:
            result: SolverResult = await solvers[mode].generate_detailed(problem)
            per_mode[mode].append(
                {
                    "problem_id": problem.src_uid,
                    "solved": result.solved,
                    "plan": result.plan,
                    "code": result.code,
                    "test_cases": result.test_cases,
                    "passed_test_cases": result.passed_test_cases,
                    "attempted_test_cases": result.attempted_test_cases,
                    "code_attempts": result.code_attempts,
                    "improvement_calls": result.improvement_calls,
                    "plans_tried": result.plans_tried,
                    "duration_seconds": round(result.duration_seconds, 3),
                    "agent_invocations": result.agent_invocations,
                    "final_outcomes": result.final_outcomes,
                }
            )

    try:
        pydantic_ai_version = version("pydantic-ai")
    except PackageNotFoundError:
        pydantic_ai_version = None
    report = {
        "created_at": datetime.now(timezone.utc).isoformat(),
        "model": settings.llm_generator.name,
        "temperature": settings.llm_generator.temperature,
        "max_tokens": settings.llm_generator.max_tokens,
        "max_improvement_calls_per_plan": settings.max_iter,
        "python_version": sys.version.split()[0],
        "pydantic_ai_version": pydantic_ai_version,
        "dataset_path": str(input_path),
        "dataset_sha256": hashlib.sha256(input_path.read_bytes()).hexdigest(),
        "executor_limits": {
            "timeout_seconds": DEFAULT_TIMEOUT_SECONDS,
            "memory_limit_mb": DEFAULT_MEMORY_LIMIT_MB,
            "output_limit_bytes": DEFAULT_OUTPUT_LIMIT_BYTES,
        },
        "results": {
            mode: {
                "summary": summarize(results),
                "problems": results,
            }
            for mode, results in per_mode.items()
        },
    }
    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    return report


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Evaluate the solver on a JSONL problem set."
    )
    parser.add_argument(
        "--input",
        default=str(Path(settings.file_paths.src_dir) / settings.file_paths.eval_file),
        help="JSONL dataset path.",
    )
    parser.add_argument(
        "--output",
        default=settings.file_paths.results_file,
        help="Path for the JSON report.",
    )
    parser.add_argument(
        "--mode",
        choices=("multiagent", "direct", "compare"),
        default="multiagent",
        help="Compare the full pipeline with a single-generator baseline.",
    )
    parser.add_argument("--limit", type=int, help="Evaluate at most this many rows.")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    report = asyncio.run(evaluate(args))
    for mode, result in report["results"].items():
        print(f"{mode}: {json.dumps(result['summary'], sort_keys=True)}")
    print(f"Full report: {args.output}")


if __name__ == "__main__":
    main()
