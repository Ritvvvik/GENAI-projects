import os


def build_model(
    model_name: str,
    api_key: str,
    base_url: str,
    temperature: float,
    max_tokens: int,
):
    from pydantic_ai.settings import ModelSettings

    model_settings = ModelSettings(
        temperature=temperature,
        max_tokens=max_tokens,
    )
    provider_name, separator, model_id = model_name.partition(":")
    if not separator or not model_id:
        raise ValueError("Model names must use the 'provider:model' format.")

    environment_keys = {
        "openai": "OPENAI_API_KEY",
        "anthropic": "ANTHROPIC_API_KEY",
        "github": "GITHUB_TOKEN",
        "groq": "GROQ_API_KEY",
        "mistral": "MISTRAL_API_KEY",
    }
    api_key = api_key or os.getenv(environment_keys.get(provider_name, ""), "")
    if provider_name != "ollama" and not api_key:
        variable = environment_keys.get(provider_name, "GENAI_API_KEY")
        raise RuntimeError(
            f"No API key configured for {provider_name}; set {variable} or GENAI_API_KEY."
        )

    if provider_name == "openai":
        from pydantic_ai.models.openai import OpenAIChatModel
        from pydantic_ai.providers.openai import OpenAIProvider

        return OpenAIChatModel(
            model_id,
            provider=OpenAIProvider(api_key=api_key, base_url=base_url or None),
            settings=model_settings,
        )
    compatible_provider_urls = {
        "github": "https://models.inference.ai.azure.com",
        "groq": "https://api.groq.com/openai/v1",
        "mistral": "https://api.mistral.ai/v1",
    }
    if provider_name in compatible_provider_urls:
        from pydantic_ai.models.openai import OpenAIChatModel
        from pydantic_ai.providers.openai import OpenAIProvider

        return OpenAIChatModel(
            model_id,
            provider=OpenAIProvider(
                api_key=api_key,
                base_url=base_url or compatible_provider_urls[provider_name],
            ),
            settings=model_settings,
        )
    if provider_name == "anthropic":
        from pydantic_ai.models.anthropic import AnthropicModel
        from pydantic_ai.providers.anthropic import AnthropicProvider

        return AnthropicModel(
            model_id,
            provider=AnthropicProvider(api_key=api_key),
            settings=model_settings,
        )
    if provider_name == "ollama":
        from pydantic_ai.models.openai import OpenAIChatModel
        from pydantic_ai.providers.openai import OpenAIProvider

        return OpenAIChatModel(
            model_id,
            provider=OpenAIProvider(
                api_key=api_key or "ollama",
                base_url=base_url or "http://localhost:11434/v1",
            ),
            settings=model_settings,
        )
    raise ValueError(f"Unsupported model provider: {provider_name}")