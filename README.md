# ⚡ ClipMind

![Python](https://img.shields.io/badge/Python-3.10+-blue?logo=python&logoColor=white)
![PySide6](https://img.shields.io/badge/UI-PySide6-41cd52?logo=qt&logoColor=white)
![License](https://img.shields.io/badge/License-MIT-yellow.svg)

**ClipMind** is a lightweight, fast, and customizable AI clipboard assistant for Windows.  
Select any text anywhere, press a hotkey, and get instant streaming explanations, translations, code fixes, or summaries — **100% locally via Ollama** or via **Groq / Gemini / OpenRouter / OpenAI**.

---

## ✨ Features

- **Auto-grab selection:** Just highlight text in any app and press `Ctrl+Alt+V` (or `Ctrl+Alt+X`) — no manual `Ctrl+C` needed.
- **GhostBar Mini-Mode (`Ctrl+Alt+X`):** Minimalist translucent bar. Press `1` (Explain), `2` (Translate), `3` (Fix Code), `4` (Summarize), or `Enter` (Custom prompt) to stream the answer right inside the bar.
- **Streaming responses:** Real-time token streaming with no waiting.
- **Multi-provider support:** Local **Ollama** + **Groq**, **Google Gemini**, **OpenRouter**, and **OpenAI**.
- **Full UI customization (`⚙️`):** Background-only opacity (keeps text sharp), text contrast slider, 4 themes, rebindable hotkeys, and `EN / RU` interface.
- **Clipboard history (`🕘`):** Stores the last 20 copied items.

---

## 🚀 Quick Start

```bash
git clone https://github.com/JotaroKujo1488/ClipMind.git
cd ClipMind
pip install -r requirements.txt
python main.py
```

> **Tip:** For local AI, install [Ollama](https://ollama.com/) and pull a fast model like `ollama pull qwen2.5:3b`. For ultra-fast cloud responses (~0.4s), paste a free **Groq** or **Gemini** API key in `⚙️ Settings`.

---

## ⌨️ Default Hotkeys

| Hotkey | Action |
| :--- | :--- |
| `Ctrl + Alt + V` | Open / hide main ClipMind window (with auto-grab) |
| `Ctrl + Alt + X` | Open / hide minimalist **GhostBar** |
| `1` / `2` / `3` / `4` | In GhostBar: Explain / Translate / Fix Code / Summarize |
| `Enter` | Run custom prompt |
| `Esc` | Hide window |

---

## 🧪 Tests

```bash
python -m unittest discover -s tests -v
```
