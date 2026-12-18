"""Unit tests for local LLM provider configuration, headers, and dispatch."""
import importlib
import os
import sys
import types
import unittest
from unittest.mock import MagicMock, patch


def _reload_modules(env_overrides=None):
    """Reload config, local.llm, and pipeline with controlled environment variables."""
    keys_to_clear = [
        "LLM_PROVIDER",
        "OPENAI_API_KEY",
        "OPENAI_MODEL",
        "GEMINI_API_KEY",
        "GEMINI_MODEL",
        "OPENROUTER_API_KEY",
        "OPENROUTER_MODEL",
        "OPENROUTER_HTTP_REFERER",
        "OPENROUTER_APP_TITLE",
    ]
    clean_env = {k: v for k, v in os.environ.items() if k not in keys_to_clear}
    if env_overrides:
        clean_env.update(env_overrides)

    with patch.dict(os.environ, clean_env, clear=True):
        with patch("dotenv.load_dotenv"):
            import shorts_generator.config as config
            import shorts_generator.local.llm as local_llm
            import shorts_generator.pipeline as pipeline

            config = importlib.reload(config)
            local_llm = importlib.reload(local_llm)
            pipeline = importlib.reload(pipeline)
            return config, local_llm, pipeline


def _fake_openai_module(response_content="{\"highlights\": []}"):
    """Create a fake `openai` module capturing OpenAI(...) init and completion calls."""
    mock_client = MagicMock()
    mock_message = MagicMock()
    mock_message.content = response_content
    mock_choice = MagicMock()
    mock_choice.message = mock_message
    mock_response = MagicMock()
    mock_response.choices = [mock_choice]
    mock_client.chat.completions.create.return_value = mock_response

    mock_openai_cls = MagicMock(return_value=mock_client)
    fake_mod = types.ModuleType("openai")
    fake_mod.OpenAI = mock_openai_cls
    return fake_mod, mock_openai_cls, mock_client


class TestOpenRouterConfig(unittest.TestCase):
    def test_defaults_preserve_openai_and_set_openrouter_defaults(self):
        config, _, _ = _reload_modules()
        self.assertEqual(config.LLM_PROVIDER, "openai")
        self.assertEqual(config.OPENAI_MODEL, "gpt-4o-mini")
        self.assertEqual(config.OPENROUTER_MODEL, "openai/gpt-4o-mini")
        self.assertEqual(config.OPENROUTER_BASE_URL, "https://openrouter.ai/api/v1")
        self.assertEqual(
            config.OPENROUTER_HTTP_REFERER,
            "https://github.com/Anil-matcha/AI-Youtube-Shorts-Generator",
        )
        self.assertEqual(config.OPENROUTER_APP_TITLE, "AI YouTube Shorts Generator")

    def test_custom_openrouter_env_values_and_blank_header_fallback(self):
        config, _, _ = _reload_modules(
            {
                "LLM_PROVIDER": " OpenRouter ",
                "OPENROUTER_MODEL": "anthropic/claude-3.5-sonnet",
                "OPENROUTER_HTTP_REFERER": "   ",
                "OPENROUTER_APP_TITLE": "Custom Shorts App",
            }
        )
        self.assertEqual(config.LLM_PROVIDER, "openrouter")
        self.assertEqual(config.OPENROUTER_MODEL, "anthropic/claude-3.5-sonnet")
        self.assertEqual(
            config.OPENROUTER_HTTP_REFERER,
            "https://github.com/Anil-matcha/AI-Youtube-Shorts-Generator",
        )
        self.assertEqual(config.OPENROUTER_APP_TITLE, "Custom Shorts App")

    def test_require_openrouter_key_valid(self):
        valid_key = "sk-or-v1-0123456789abcdef0123456789abcdef"
        config, _, _ = _reload_modules({"OPENROUTER_API_KEY": valid_key})
        self.assertEqual(config.require_openrouter_key(), valid_key)

    def test_require_openrouter_key_rejects_invalid_values(self):
        for bad_value in [
            "",
            "your_openrouter_key_here",
            "sk-or-short",
            "sk-proj-0123456789abcdef0123456789",
        ]:
            with self.subTest(bad_value=bad_value):
                config, _, _ = _reload_modules({"OPENROUTER_API_KEY": bad_value})
                with self.assertRaises(RuntimeError):
                    config.require_openrouter_key()


class TestLocalLLMClient(unittest.TestCase):
    def test_call_openrouter_llm_configures_base_url_and_attribution_headers(self):
        valid_key = "sk-or-v1-0123456789abcdef0123456789abcdef"
        _, local_llm, _ = _reload_modules(
            {
                "LLM_PROVIDER": "openrouter",
                "OPENROUTER_API_KEY": valid_key,
                "OPENROUTER_MODEL": "google/gemini-2.5-flash",
                "OPENROUTER_HTTP_REFERER": "https://example.com/shorts",
                "OPENROUTER_APP_TITLE": "My Shorts Generator",
            }
        )
        fake_openai, mock_openai_cls, mock_client = _fake_openai_module('{"ok": true}')

        with patch.dict(sys.modules, {"openai": fake_openai}):
            result = local_llm.call_openrouter_llm("Rank these highlights")

        self.assertEqual(result, '{"ok": true}')
        mock_openai_cls.assert_called_once_with(
            api_key=valid_key,
            base_url="https://openrouter.ai/api/v1",
            default_headers={
                "HTTP-Referer": "https://example.com/shorts",
                "X-OpenRouter-Title": "My Shorts Generator",
            },
        )
        mock_client.chat.completions.create.assert_called_once_with(
            model="google/gemini-2.5-flash",
            temperature=0.7,
            messages=[{"role": "user", "content": "Rank these highlights"}],
        )

    def test_call_openrouter_llm_handles_none_content(self):
        valid_key = "sk-or-v1-0123456789abcdef0123456789abcdef"
        _, local_llm, _ = _reload_modules({"OPENROUTER_API_KEY": valid_key})
        fake_openai, _, _ = _fake_openai_module(response_content=None)

        with patch.dict(sys.modules, {"openai": fake_openai}):
            result = local_llm.call_openrouter_llm("Rank these highlights")

        self.assertEqual(result, "")

    def test_call_openai_llm_behavior_unchanged(self):
        openai_key = "sk-test-0123456789abcdef0123456789"
        _, local_llm, _ = _reload_modules({"OPENAI_API_KEY": openai_key})
        fake_openai, mock_openai_cls, mock_client = _fake_openai_module('{"highlights": []}')

        with patch.dict(sys.modules, {"openai": fake_openai}):
            result = local_llm.call_local_llm("Rank these highlights")

        self.assertEqual(result, '{"highlights": []}')
        mock_openai_cls.assert_called_once_with(api_key=openai_key)
        mock_client.chat.completions.create.assert_called_once_with(
            model="gpt-4o-mini",
            temperature=0.7,
            messages=[{"role": "user", "content": "Rank these highlights"}],
        )

    def test_call_local_llm_dispatch_and_unknown_provider(self):
        _, local_llm, _ = _reload_modules({"LLM_PROVIDER": "openrouter"})
        with patch.object(local_llm, "call_openrouter_llm", return_value="or-out") as mock_or:
            self.assertEqual(local_llm.call_local_llm("hi"), "or-out")
            mock_or.assert_called_once_with("hi")

        _, local_llm, _ = _reload_modules({"LLM_PROVIDER": "gemini"})
        with patch.object(local_llm, "call_gemini_llm", return_value="gem-out") as mock_gem:
            self.assertEqual(local_llm.call_local_llm("hi"), "gem-out")
            mock_gem.assert_called_once_with("hi")

        _, local_llm, _ = _reload_modules({"LLM_PROVIDER": ""})
        with patch.object(local_llm, "call_openai_llm", return_value="oa-out") as mock_oa:
            self.assertEqual(local_llm.call_local_llm("hi"), "oa-out")
            mock_oa.assert_called_once_with("hi")

        _, local_llm, _ = _reload_modules({"LLM_PROVIDER": "unknown"})
        with self.assertRaises(RuntimeError) as ctx:
            local_llm.call_local_llm("hi")
        self.assertIn("openrouter", str(ctx.exception))


class TestPipelineLocalProviderSelection(unittest.TestCase):
    def test_generate_shorts_local_validates_openrouter_key(self):
        valid_key = "sk-or-v1-0123456789abcdef0123456789abcdef"
        _, _, pipeline = _reload_modules(
            {"LLM_PROVIDER": "openrouter", "OPENROUTER_API_KEY": valid_key}
        )
        with patch.object(pipeline, "_run_local", return_value={"mode": "local"}) as mock_run:
            result = pipeline.generate_shorts("https://www.youtube.com/watch?v=abc", mode="local")
        self.assertEqual(result, {"mode": "local"})
        mock_run.assert_called_once()

    def test_generate_shorts_local_rejects_missing_openrouter_key(self):
        _, _, pipeline = _reload_modules({"LLM_PROVIDER": "openrouter"})
        with patch.object(pipeline, "_run_local") as mock_run:
            with self.assertRaises(RuntimeError):
                pipeline.generate_shorts("https://www.youtube.com/watch?v=abc", mode="local")
        mock_run.assert_not_called()

    def test_generate_shorts_local_defaults_to_openai_validation(self):
        _, _, pipeline = _reload_modules({})
        with patch.object(pipeline, "_run_local") as mock_run:
            with self.assertRaises(RuntimeError) as ctx:
                pipeline.generate_shorts("https://www.youtube.com/watch?v=abc", mode="local")
        self.assertIn("OPENAI_API_KEY", str(ctx.exception))
        mock_run.assert_not_called()

    def test_generate_shorts_local_rejects_unknown_provider(self):
        _, _, pipeline = _reload_modules({"LLM_PROVIDER": "invalid"})
        with patch.object(pipeline, "_run_local") as mock_run:
            with self.assertRaises(RuntimeError) as ctx:
                pipeline.generate_shorts("https://www.youtube.com/watch?v=abc", mode="local")
        self.assertIn("openrouter", str(ctx.exception))
        mock_run.assert_not_called()


if __name__ == "__main__":
    unittest.main()
