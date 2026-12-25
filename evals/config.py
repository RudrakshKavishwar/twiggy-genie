"""Developer-tier list prices per million tokens, USD; free-tier bills may differ."""

PRICES = {
    ("groq", "openai/gpt-oss-120b"): {"input": 0.33, "output": 0.71},
    ("groq", "openai/gpt-oss-20b"): {"input": 0.17, "output": 0.36},
}
PRICE_SOURCE = "https://console.groq.com/docs/models"
PRICES[("openrouter", "nvidia/nemotron-3.5-lightning:free")] = {"input": 0.0, "output": 0.0}
PRICES[("gemini", "gemini-3.5-flash-lite")] = {"input": 0.30, "output": 2.50}
PRICES[("google", "gemini-3.5-flash-lite")] = {"input": 0.30, "output": 2.50}
PRICE_SOURCES = {
    ("openrouter", "nvidia/nemotron-3.5-lightning:free"):
        "https://openrouter.ai/nvidia/nemotron-3.5-lightning:free",
    ("gemini", "gemini-3.5-flash-lite"): "https://aistudio.google.com/docs/models/gemini-3.5-flash-lite",
    ("google", "gemini-3.5-flash-lite"): "https://aistudio.google.com/docs/models/gemini-3.5-flash-lite",
}
