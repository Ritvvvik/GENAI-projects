import re


def parse_response(response: str | None) -> str:
    if response is None:
        return ""

    if "<think>" in response and "</think>" in response:
        response = response.split("</think>", 1)[1]

    code_blocks = re.findall(
        r"```(?:[a-zA-Z0-9_+-]+)?[ \t]*\n?(.*?)```",
        response,
        flags=re.DOTALL,
    )
    return code_blocks[-1].strip() if code_blocks else response.strip()