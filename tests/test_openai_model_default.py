"""Default OpenAI model must not be a shut-down model ID (issue #102)."""
import os
import sys
import types
import unittest
from unittest.mock import MagicMock, patch

# config.py imports dotenv at module load; stub it so tests need no deps.
sys.modules.setdefault("dotenv", types.SimpleNamespace(load_dotenv=lambda *a, **k: None))
os.environ.pop("OPENAI_MODEL", None)

from shorts_generator import config  # noqa: E402
from shorts_generator.local import llm  # noqa: E402


class TestOpenAIDefaultModel(unittest.TestCase):
    def test_default_model_is_not_shut_down_gpt_4o_mini(self):
        # gpt-4o-mini shuts down 2027-01-14; OpenAI names gpt-6-luna.
        self.assertEqual(config.OPENAI_MODEL, "gpt-6-luna")

    def test_gpt6_params_disable_reasoning_so_temperature_is_accepted(self):
        params = llm._openai_chat_params("gpt-6-luna")
        self.assertEqual(params["reasoning_effort"], "none")
        self.assertEqual(params["temperature"], 0.7)

    def test_older_models_do_not_get_reasoning_effort(self):
        # GPT-4.x rejects reasoning_effort as an unrecognized argument.
        self.assertNotIn("reasoning_effort", llm._openai_chat_params("gpt-4o-mini"))

    def test_call_openai_llm_sends_migrated_params(self):
        fake_openai = types.ModuleType("openai")
        client = MagicMock()
        client.chat.completions.create.return_value.choices[0].message.content = "ok"
        fake_openai.OpenAI = MagicMock(return_value=client)
        with patch.dict(sys.modules, {"openai": fake_openai}), patch.object(
            llm, "require_openai_key", return_value="sk-test"
        ):
            self.assertEqual(llm.call_openai_llm("hi"), "ok")
        kwargs = client.chat.completions.create.call_args.kwargs
        self.assertEqual(kwargs["model"], "gpt-6-luna")
        self.assertEqual(kwargs["reasoning_effort"], "none")
        self.assertEqual(kwargs["temperature"], 0.7)


if __name__ == "__main__":
    unittest.main()
