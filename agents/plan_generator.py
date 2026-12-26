def create_plan_generator_agent():
    from pydantic_ai import Agent

    from config.config_reader import settings
    from llm.llm import build_model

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
            "Create a precise, step-by-step algorithmic plan for the target problem. "
            "Use the supplied related example and algorithm hint where relevant. "
            "State important invariants and complexity. Return only the plan."
        ),
        output_type=str,
    )