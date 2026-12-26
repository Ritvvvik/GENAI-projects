def create_code_generator_agent():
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
            "Solve the programming problem using the supplied plan. Return only "
            "runnable Python 3 code. Follow the exact input/output format, read from "
            "standard input, and write the answer to standard output."
        ),
        output_type=str,
    )