import os
import tomllib
from dataclasses import dataclass
from pathlib import Path
from typing import Any


@dataclass(frozen=True)
class LLMSettings:
    name: str
    api_key: str
    base_url: str
    temperature: float
    max_tokens: int


@dataclass(frozen=True)
class LogfireSettings:
    token: str


@dataclass(frozen=True)
class FilePathSettings:
    src_dir: str
    eval_file: str
    results_file: str


@dataclass(frozen=True)
class Settings:
    max_iter: int
    llm_generator: LLMSettings
    logfire: LogfireSettings
    file_paths: FilePathSettings


def _first_set(*values: str | None) -> str:
    return next((value for value in values if value), "")


def _provider_key(model_name: str) -> str:
    provider = model_name.partition(":")[0].lower()
    environment_variables = {
        "anthropic": "ANTHROPIC_API_KEY",
        "openai": "OPENAI_API_KEY",
        "github": "GITHUB_TOKEN",
        "groq": "GROQ_API_KEY",
        "mistral": "MISTRAL_API_KEY",
    }
    return os.getenv(environment_variables.get(provider, ""), "")


def _load_settings() -> Settings:
    config_path = Path(__file__).with_name("config.toml")
    raw: dict[str, Any] = {}
    if config_path.exists():
        config_text = config_path.read_text(encoding="utf-8")
        if config_text.strip():
            raw = tomllib.loads(config_text)

    llm = raw.get("llm_generator", {})
    model_name = os.getenv(
        "GENAI_MODEL", llm.get("name", "openai:gpt-4o-mini")
    )
    file_paths = raw.get("file_paths", {})
    logfire = raw.get("logfire", {})

    max_iter = int(os.getenv("GENAI_MAX_ITER", raw.get("max_iter", 3)))
    if max_iter < 0:
        raise ValueError("GENAI_MAX_ITER must be zero or greater.")

    return Settings(
        max_iter=max_iter,
        llm_generator=LLMSettings(
            name=model_name,
            api_key=_first_set(
                os.getenv("GENAI_API_KEY"),
                _provider_key(model_name),
                llm.get("api_key", ""),
            ),
            base_url=os.getenv("GENAI_BASE_URL", llm.get("base_url", "")),
            temperature=float(os.getenv("GENAI_TEMPERATURE", llm.get("temperature", 0.2))),
            max_tokens=int(os.getenv("GENAI_MAX_TOKENS", llm.get("max_tokens", 4096))),
        ),
        logfire=LogfireSettings(
            token=_first_set(os.getenv("LOGFIRE_TOKEN"), logfire.get("token", ""))
        ),
        file_paths=FilePathSettings(
            src_dir=os.getenv("GENAI_DATA_DIR", file_paths.get("src_dir", "data")),
            eval_file=file_paths.get("eval_file", "smoke_problems.jsonl"),
            results_file=file_paths.get("results_file", "results/evaluation.json"),
        ),
    )


settings = _load_settings()
