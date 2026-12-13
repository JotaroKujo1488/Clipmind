import json
import requests
from typing import Iterator


class OllamaClient:
    """Стриминг-клиент: локальная Ollama + Groq, Gemini, OpenRouter, OpenAI."""

    def __init__(self, base_url: str = "http://localhost:11434", model: str = "qwen2.5:3b", keys: dict | None = None):
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.keys = keys or {}

    def list_models(self) -> list[str]:
        models = []
        if self.keys.get("groq"):
            models.append("⚡ Groq (Llama 3.3 70B)")
        if self.keys.get("gemini"):
            models.append("✨ Gemini (2.5 Flash)")
        if self.keys.get("openrouter"):
            models.append("🌐 OpenRouter (Free)")
        if self.keys.get("openai"):
            models.append("🤖 OpenAI (GPT-4o-mini)")
        try:
            r = requests.get(f"{self.base_url}/api/tags", timeout=2)
            r.raise_for_status()
            models.extend(m["name"] for m in r.json().get("models", []))
        except Exception:
            pass
        return models or ["qwen2.5:3b", "qwen2.5:7b"]

    def _stream_openai_sse(self, url: str, api_key: str, model_name: str, messages: list[dict], extra_headers: dict | None = None) -> Iterator[str]:
        headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}
        if extra_headers:
            headers.update(extra_headers)
        payload = {"model": model_name, "messages": messages, "stream": True, "max_tokens": 350, "temperature": 0.3}
        with requests.post(url, headers=headers, json=payload, stream=True, timeout=35) as r:
            r.raise_for_status()
            for line in r.iter_lines(decode_unicode=True):
                if not line or not line.startswith("data: "):
                    continue
                raw = line[6:].strip()
                if raw == "[DONE]":
                    break
                data = json.loads(raw)
                chunk = data.get("choices", [{}])[0].get("delta", {}).get("content", "")
                if chunk:
                    yield chunk

    def _stream_gemini(self, api_key: str, prompt_text: str) -> Iterator[str]:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash:streamGenerateContent?alt=sse&key={api_key}"
        payload = {
            "contents": [{"parts": [{"text": prompt_text}]}],
            "generationConfig": {"maxOutputTokens": 350, "temperature": 0.3},
        }
        with requests.post(url, json=payload, stream=True, timeout=35) as r:
            r.raise_for_status()
            for line in r.iter_lines(decode_unicode=True):
                if not line or not line.startswith("data: "):
                    continue
                data = json.loads(line[6:].strip())
                for cand in data.get("candidates", []):
                    for part in cand.get("content", {}).get("parts", []):
                        txt = part.get("text", "")
                        if txt:
                            yield txt

    def ask_stream(self, action: str, clip_text: str, custom_prompt: str = "", model: str = "") -> Iterator[str]:
        prompts = {
            "explain": "Кратко и понятно объясни этот текст или ошибку:",
            "translate": "Переведи этот текст (EN<->RU). Верни только перевод:",
            "fix_code": "Исправь ошибки в коде и кратко напиши, что было не так:",
            "summarize": "Сократи до 3-5 главных мыслей:",
            "custom": custom_prompt.strip() or "Помоги с этим текстом:",
        }
        instruction = prompts.get(action, prompts["explain"])
        use_model = model or self.model
        full_user = f"{instruction}\n\n{clip_text[:4000]}"
        messages = [
            {"role": "system", "content": "Ты ClipMind. Отвечай максимально кратко и по делу."},
            {"role": "user", "content": full_user},
        ]

        if use_model.startswith("⚡ Groq") and self.keys.get("groq"):
            yield from self._stream_openai_sse("https://api.groq.com/openai/v1/chat/completions", self.keys["groq"], "llama-3.3-70b-versatile", messages)
            return
        if use_model.startswith("✨ Gemini") and self.keys.get("gemini"):
            yield from self._stream_gemini(self.keys["gemini"], f"Отвечай максимально кратко и по делу.\n{full_user}")
            return
        if use_model.startswith("🌐 OpenRouter") and self.keys.get("openrouter"):
            yield from self._stream_openai_sse("https://openrouter.ai/api/v1/chat/completions", self.keys["openrouter"], "openrouter/free", messages)
            return
        if use_model.startswith("🤖 OpenAI") and self.keys.get("openai"):
            yield from self._stream_openai_sse("https://api.openai.com/v1/chat/completions", self.keys["openai"], "gpt-4o-mini", messages)
            return

        payload = {
            "model": use_model,
            "messages": messages,
            "stream": True,
            "keep_alive": "15m",
            "options": {"num_predict": 220, "temperature": 0.3},
        }
        with requests.post(f"{self.base_url}/api/chat", json=payload, stream=True, timeout=90) as r:
            r.raise_for_status()
            for line in r.iter_lines(decode_unicode=True):
                if not line:
                    continue
                data = json.loads(line)
                chunk = data.get("message", {}).get("content", "")
                if chunk:
                    yield chunk
                if data.get("done"):
                    break
