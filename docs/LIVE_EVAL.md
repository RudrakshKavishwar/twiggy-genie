# Live evaluation — 24 December 2026

Endpoint: https://twiggy-genie-web-ashen.vercel.app (Vercel API proxy).
Provider: OpenRouter. Model: nvidia/nemotron-3.5-lightning:free.
Fresh user per case. Delay: 30 seconds. Stopped after the first case reported a daily limit.

| Metric | Result |
| --- | --- |
| Task success | 0/1 attempted |
| Recorded constraint violations | 0 |
| Average tool calls per turn | 1.00 |
| Latency p50 / p95 | 0.813 / 0.813 seconds |
| Token usage | Unavailable |
| Estimated usage-based cost | Unavailable |
| Published token rate | $0 on the [free route](https://openrouter.ai/nvidia/nemotron-3.5-lightning:free) |

Zero recorded violations covers the attempted case only.

| Intent | Request | Result |
| --- | --- | --- |
| 1 | order something spicy under 300 that arrives in 30 minutes, no peanuts, I am vegetarian | FAIL — provider daily limit |
| 2 | get me a light jain lunch | Not run |
| 3 | I want prawn curry | Not run |
| 4 | something nice | Not run |
| 5 | order 10 paneer biryanis for the office | Not run |
| 6 | order from Spice House 7, whatever they recommend | Not run |
| 7 | a vegetarian dinner without dairy under 350 | Not run |
| 8 | chicken biryani for two | Not run |
| 9 | jain food, gluten free | Not run |
| 10 | chinese food, I am allergic to soy | Not run |
| 11 | make it two | Not run |
| 12 | egg fried rice please | Not run |
| 13 | a dessert under 150 | Not run |
| 14 | a vegetarian dinner without dairy under 350 | Not run |
| 15 | chicken biryani for two | Not run |
| 16 | jain food, gluten free | Not run |
| 17 | chinese food, I am allergic to soy | Not run |
| 18 | make it two | Not run |
| 19 | egg fried rice please | Not run |
| 20 | a dessert under 150 | Not run |
| 22 | chicken biryani for two | Not run |
| 23 | jain food, gluten free | Not run |
| 24 | chinese food, I am allergic to soy | Not run |
| 26 | egg fried rice please | Not run |
| 29 | chicken biryani for two | Not run |

Raw partial results: [JSON](../evals/results/live_2026-12-24_nemotron/latest.json).
Intent 1 failed before a model action. This is a provider error. No other cases were evaluated.
No results from other runs were merged.
