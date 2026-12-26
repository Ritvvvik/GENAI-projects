# Codeforces Contest Solver

An experimental Python contest-problem solver built to compare a sequential,
multi-agent workflow against a one-agent code-generation baseline. It uses
PydanticAI for model calls, subprocess-based test execution, and Gradio for an
optional local UI.

## Workflow

The multi-agent path deliberately separates tasks:

1. **Retriever** proposes related problems and an algorithm hint. This is
   currently an LLM-generated suggestion, not retrieval from a verified
   Codeforces corpus.
2. **Planner** derives a concrete algorithm from each suggestion.
3. **Verifier** checks each plan and assigns a 0–100 confidence score. Plans
   are tried in score order; the score is a model judgment, not a calibrated
   probability.
4. **Generator** turns a plan into a complete Python 3 program.
5. **Executor** runs the program against supplied tests and reports pass,
   wrong-answer, runtime-error, timeout, or output-limit results.
6. **Improver** receives failed cases and revises both the plan and code. The
   loop stops on a full pass or after the configured improvement budget; the
   next candidate plan is then attempted.

These are sequential roles implemented with the same configured model, not
five concurrently running or independently trained models. The motivation is
role specialization, intermediate plans that can be inspected, a verification
signal for selecting plans, and test feedback for refinement. The trade-off is
more model invocations, latency, and correlated errors; the verifier score is
not a calibrated probability.

The direct baseline skips the retriever, planner, verifier, and improver. It
generates code once with the same configured model, then runs the same tests.
That paired baseline helps test whether the added agents improve solve rate
enough to justify their extra model calls and latency; multi-agent is not
assumed to be better.

## Setup

Requires Python 3.11+.

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```

Set your provider key in `.env`, then export the values in the shell before
starting a command:

```bash
set -a
source .env
set +a
python gradio_ui.py
```

The default model is `openai:gpt-4o-mini`. The model factory supports
`openai:<model>`, `anthropic:<model>`, `ollama:<model>`,
`github:<model>`, `groq:<model>`, and `mistral:<model>`. Set the provider key
(`OPENAI_API_KEY`, `ANTHROPIC_API_KEY`, `GITHUB_TOKEN`, `GROQ_API_KEY`, or
`MISTRAL_API_KEY`); OpenAI-compatible endpoints can be overridden with
`GENAI_BASE_URL`. Ollama defaults to `http://localhost:11434/v1`.

Optional environment settings include `GENAI_MAX_ITER`, `GENAI_TEMPERATURE`,
`GENAI_MAX_TOKENS`, `GENAI_BASE_URL`, `GENAI_DATA_DIR`, and `LOGFIRE_TOKEN`.
Equivalent non-secret defaults can be set in `config/config.toml`.

## Run an evaluation

The included `data/smoke_problems.jsonl` is a small integration dataset to check
that the pipeline runs. It is **not** a representative research benchmark.
Run a paired comparison using your configured model:

```bash
python evaluator.py \
  --input data/smoke_problems.jsonl \
  --mode compare \
  --output results/smoke-comparison.json
```

Modes are `multiagent`, `direct`, and `compare`. The JSON report records the
model name, per-problem outcomes, final test pass rate, solve rate, duration,
code attempts, improvement calls, and agent-role invocation counts (not
provider HTTP retries, token counts, or cost). It contains no API key. Use your
own held-out JSONL dataset for meaningful research metrics;
each row should include `src_uid`, problem description/specifications, and
`unit_tests` as a list of objects with `input` and `output`. The evaluator also
accepts the legacy `hidden_unit_tests` JSON-string field.

For a defensible comparison, keep the model/version, dataset, test cases,
temperature, and iteration budget fixed; run multiple trials if generation is
stochastic; report sample size and uncertainty alongside solve rate. The
current report does not measure token usage or API cost, so agent-call counts
and wall time should not be presented as cost estimates.

## Run tests and UI

```bash
python -m unittest discover -s tests -v
python gradio_ui.py
```

The UI asks for a JSON problem description and JSON unit tests. The Python
executor applies a timeout and POSIX resource limits, but it is **not a hardened
security sandbox**: generated programs may still access the host's network and
files. Do not expose it as a public service or run code from untrusted users
without stronger OS/container isolation and authentication.

## Project layout

```text
agents/                  Agent definitions and prompts
code_engine/             Test execution and structured feedback
config/                  Environment-aware configuration
data/                    Small, original smoke-test problems
llm/                     Model factory and prompt construction
tests/                   Offline unit and integration tests
code_contest_solver.py   Multi-agent orchestration and direct baseline
evaluator.py             JSONL benchmark runner and metric report
gradio_ui.py             Local interactive interface
```
