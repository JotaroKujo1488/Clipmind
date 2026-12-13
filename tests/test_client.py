import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from ai_client import OllamaClient


class TestOllamaClient(unittest.TestCase):
    def test_list_models_includes_configured_cloud_keys(self):
        client = OllamaClient(keys={"groq": "g_key", "gemini": "gem_key", "openrouter": "or_key", "openai": "oa_key"})
        models = client.list_models()
        self.assertTrue(any("Groq" in m for m in models))
        self.assertTrue(any("Gemini" in m for m in models))
        self.assertTrue(any("OpenRouter" in m for m in models))
        self.assertTrue(any("OpenAI" in m for m in models))

    def test_list_models_fallback_without_keys(self):
        client = OllamaClient(base_url="http://127.0.0.1:59999", keys={})
        models = client.list_models()
        self.assertIn("qwen2.5:3b", models)


if __name__ == "__main__":
    unittest.main()
