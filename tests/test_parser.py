import unittest

from utils.parser import parse_response


class ParseResponseTests(unittest.TestCase):
    def test_extracts_python_fence_without_duplicating_lines(self):
        self.assertEqual(
            parse_response("```python\nprint('ok')\n```"),
            "print('ok')",
        )

    def test_uses_last_fenced_code_block(self):
        response = "Example:\n```text\nignore\n```\n```Python3\nprint(2)\n```"
        self.assertEqual(parse_response(response), "print(2)")

    def test_removes_thinking_prefix_and_handles_none(self):
        self.assertEqual(
            parse_response("<think>reasoning</think>\nprint(1)"),
            "print(1)",
        )
        self.assertEqual(parse_response(None), "")


if __name__ == "__main__":
    unittest.main()
