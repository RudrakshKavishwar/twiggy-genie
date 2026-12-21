"""Developer-tier list prices per million tokens, USD; free-tier bills may differ."""

PRICES = {
    ("groq", "openai/gpt-oss-120b"): {"input": 0.33, "output": 0.71},
    ("groq", "openai/gpt-oss-20b"): {"input": 0.17, "output": 0.36},
}
PRICE_SOURCE = "https://console.groq.com/docs/models"
