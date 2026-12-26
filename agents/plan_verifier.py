def create_plan_verifier_agent():
    from pydantic import BaseModel, Field
    from pydantic_ai import Agent

    from config.config_reader import settings
    from llm.llm import build_model

    class PlanVerifierResponse(BaseModel):
        explanation: str = Field(
            description="Explain whether the plan solves the problem and identify gaps."
        )
        confidence_score: int = Field(
            ge=0,
            le=100,
            description="Confidence that this plan is correct, from 0 to 100.",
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
            "Critically assess whether the proposed algorithm solves the stated "
            "problem for all valid inputs. Check edge cases and complexity. Return "
            "an honest confidence score from 0 to 100."
        ),
        output_type=PlanVerifierResponse,
    )
