def create_code_improver_agent():
    from pydantic import BaseModel, Field
    from pydantic_ai import Agent

    from config.config_reader import settings
    from llm.llm import build_model

    class ImproverResponse(BaseModel):
        current_plan: str = Field(description="The plan being revised.")
        modified_plan: str = Field(description="The corrected plan.")
        modified_code: str = Field(description="Complete corrected Python 3 program.")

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
            "Use the test report to diagnose the failure. Correct the plan if needed "
            "and return a complete revised Python 3 program. Do not merely describe "
            "the changes."
        ),
        output_type=ImproverResponse,
    )