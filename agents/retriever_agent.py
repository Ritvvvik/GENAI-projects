from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from pydantic_ai import Agent as PydanticAgent


@dataclass
class ProblemInfo:
    description: str
    code: str
    plan: str


def create_retriever_agent() -> "PydanticAgent":
    from pydantic import BaseModel, Field
    from pydantic_ai import Agent

    from config.config_reader import settings
    from llm.llm import build_model

    class RetrieverResponse(BaseModel):
        similar_problems: list[ProblemInfo] = Field(
            min_length=1,
            max_length=3,
            description="One to three relevant examples, each with a plan and Python solution.",
        )
        algorithm_technique: str = Field(
            description="The principal algorithmic technique for the given problem."
        )

    model = build_model(
        model_name=settings.llm_generator.name,
        api_key=settings.llm_generator.api_key,
        base_url=settings.llm_generator.base_url,
        temperature=settings.llm_generator.temperature,
        max_tokens=settings.llm_generator.max_tokens,
    )
    return Agent(
        model=model,
        instructions=(
            "Given a competitive programming problem, suggest one to three relevant "
            "problems you know, including their descriptions, solution plans, and "
            "Python 3 code. Identify the algorithmic technique for the input problem. "
            "Do not claim to have searched an external corpus."
        ),
        output_type=RetrieverResponse,
    )