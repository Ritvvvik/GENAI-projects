import math
import os
import signal
import subprocess
import sys
import tempfile
import time
from dataclasses import dataclass
from enum import Enum
from pathlib import Path

_RESOURCE_LIMITED_RUNNER = """
import os
import sys
try:
    import resource
    cpu = int(sys.argv[2])
    memory = int(sys.argv[3])
    output = int(sys.argv[4])
    resource.setrlimit(resource.RLIMIT_CPU, (cpu, cpu + 1))
    resource.setrlimit(resource.RLIMIT_AS, (memory, memory))
    resource.setrlimit(resource.RLIMIT_FSIZE, (output, output))
except ImportError:
    pass
os.execv(sys.executable, [sys.executable, "-I", "-S", "-c", sys.argv[1]])
"""

DEFAULT_TIMEOUT_SECONDS = 2.0
DEFAULT_MEMORY_LIMIT_MB = 512
DEFAULT_OUTPUT_LIMIT_BYTES = 1_000_000


class ExecOutcome(str, Enum):
    PASSED = "PASSED"
    WRONG_ANSWER = "WRONG_ANSWER"
    TIME_LIMIT_EXCEEDED = "TIME_LIMIT_EXCEEDED"
    RUNTIME_ERROR = "RUNTIME_ERROR"
    OUTPUT_LIMIT_EXCEEDED = "OUTPUT_LIMIT_EXCEEDED"


@dataclass(frozen=True)
class TestCaseResult:
    index: int
    outcome: ExecOutcome
    expected: str
    actual: str
    input_data: str
    duration_seconds: float
    detail: str = ""


@dataclass(frozen=True)
class EvaluationReport:
    results: list[TestCaseResult]

    @property
    def passed(self) -> bool:
        return bool(self.results) and all(
            result.outcome is ExecOutcome.PASSED for result in self.results
        )

    @property
    def passed_count(self) -> int:
        return sum(result.outcome is ExecOutcome.PASSED for result in self.results)

    def feedback(self) -> str:
        failures = []
        for result in self.results:
            if result.outcome is ExecOutcome.PASSED:
                continue
            failures.append(
                f"Test {result.index}: {result.outcome.value}\n"
                f"Input:\n{result.input_data}\n"
                f"Expected: {result.expected!r}\n"
                f"Received: {result.actual.strip()!r}\n"
                f"Details: {result.detail}"
            )
        return "\n\n".join(failures) if failures else "All tests passed."


class CodeExecutor:
    def __init__(
        self,
        timeout_seconds: float = DEFAULT_TIMEOUT_SECONDS,
        memory_limit_mb: int = DEFAULT_MEMORY_LIMIT_MB,
        output_limit_bytes: int = DEFAULT_OUTPUT_LIMIT_BYTES,
    ):
        if timeout_seconds <= 0:
            raise ValueError("timeout_seconds must be positive")
        if memory_limit_mb <= 0 or output_limit_bytes <= 0:
            raise ValueError("resource limits must be positive")
        self.timeout_seconds = timeout_seconds
        self.memory_limit_bytes = memory_limit_mb * 1024 * 1024
        self.output_limit_bytes = output_limit_bytes

    def _run_case(
        self, program: str, input_data: str, expected_output: str, index: int
    ) -> TestCaseResult:
        started = time.perf_counter()
        with tempfile.TemporaryDirectory(prefix="genai-case-") as working_dir:
            stdout_path = Path(working_dir) / "stdout"
            stderr_path = Path(working_dir) / "stderr"
            timed_out = False
            try:
                with stdout_path.open("w+b") as stdout_file, stderr_path.open(
                    "w+b"
                ) as stderr_file:
                    process = subprocess.Popen(
                        [
                            sys.executable,
                            "-I",
                            "-S",
                            "-c",
                            _RESOURCE_LIMITED_RUNNER,
                            program,
                            str(max(1, math.ceil(self.timeout_seconds))),
                            str(self.memory_limit_bytes),
                            str(self.output_limit_bytes),
                        ],
                        stdin=subprocess.PIPE,
                        stdout=stdout_file,
                        stderr=stderr_file,
                        cwd=working_dir,
                        text=True,
                        start_new_session=(os.name == "posix"),
                    )
                    try:
                        process.communicate(
                            input=input_data, timeout=self.timeout_seconds
                        )
                    except subprocess.TimeoutExpired:
                        timed_out = True
                        if os.name == "posix":
                            try:
                                os.killpg(process.pid, signal.SIGKILL)
                            except ProcessLookupError:
                                pass
                        else:
                            process.kill()
                        process.communicate()

                    stdout_file.seek(0)
                    stdout_bytes = stdout_file.read(self.output_limit_bytes + 1)
                    stderr_file.seek(0)
                    stderr_bytes = stderr_file.read(self.output_limit_bytes + 1)
            except OSError as error:
                return TestCaseResult(
                    index=index,
                    outcome=ExecOutcome.RUNTIME_ERROR,
                    expected=expected_output,
                    actual="",
                    input_data=input_data,
                    duration_seconds=time.perf_counter() - started,
                    detail=f"Could not start the Python process: {error}",
                )

        duration = time.perf_counter() - started
        actual = stdout_bytes[: self.output_limit_bytes].decode(
            "utf-8", errors="replace"
        )
        stderr = stderr_bytes[: self.output_limit_bytes].decode(
            "utf-8", errors="replace"
        )
        if timed_out:
            outcome = ExecOutcome.TIME_LIMIT_EXCEEDED
            detail = f"Execution exceeded {self.timeout_seconds:g} seconds."
        elif (
            len(stdout_bytes) > self.output_limit_bytes
            or len(stderr_bytes) > self.output_limit_bytes
            or (
                hasattr(signal, "SIGXFSZ")
                and process.returncode == -signal.SIGXFSZ
            )
            or b"File too large" in stderr_bytes
        ):
            outcome = ExecOutcome.OUTPUT_LIMIT_EXCEEDED
            detail = f"Output exceeded {self.output_limit_bytes} bytes."
        elif process.returncode != 0:
            outcome = ExecOutcome.RUNTIME_ERROR
            detail = stderr.strip() or f"Process exited with status {process.returncode}."
        elif actual.split() == expected_output.split():
            outcome = ExecOutcome.PASSED
            detail = ""
        else:
            outcome = ExecOutcome.WRONG_ANSWER
            detail = f"Expected {expected_output!r}, received {actual.strip()!r}."

        return TestCaseResult(
            index=index,
            outcome=outcome,
            expected=expected_output,
            actual=actual,
            input_data=input_data,
            duration_seconds=duration,
            detail=detail,
        )

    @staticmethod
    def _expected_output(test_case: dict) -> str:
        output = test_case.get("output")
        if isinstance(output, list):
            if not output:
                raise ValueError("A test case output list cannot be empty.")
            output = output[0]
        if output is None:
            raise ValueError("Every test case must include an 'output'.")
        return str(output)

    def evaluate_report(
        self, src_uid: str, unit_tests: list[dict], code: str
    ) -> EvaluationReport:
        del src_uid  # Kept in the API for result correlation by callers.
        if not unit_tests:
            raise ValueError("At least one unit test is required.")
        results = []
        for index, test_case in enumerate(unit_tests, start=1):
            if "input" not in test_case:
                raise ValueError(f"Test case {index} is missing 'input'.")
            results.append(
                self._run_case(
                    code,
                    str(test_case["input"]),
                    self._expected_output(test_case),
                    index,
                )
            )
        return EvaluationReport(results=results)

    def evaluateWithFeedback(
        self, src_uid: str, unittests: list[dict], code: str
    ) -> tuple[bool, str]:
        report = self.evaluate_report(src_uid, unittests, code)
        return report.passed, report.feedback()

    def evaluate(self, src_uid: str, unittests: list[dict], code: str) -> bool:
        return self.evaluate_report(src_uid, unittests, code).passed
