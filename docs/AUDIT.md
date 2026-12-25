# Live audit

## Bonus checkpoint · 25 December 2026

| Feature | Status | Evidence |
| --- | --- | --- |
| Hinglish | PARTIAL | Fake-LLM tests cover requested phrases, constraints and two-step confirmation. Free-form localization is incomplete. |
| Time and weather | PARTIAL | Local tests cover time buckets, database caching, policy filtering, fallback and MCP rechecks. Live Open-Meteo and deployed UI were not verified. |
| Voice | PARTIAL | Web production build passes. Microphone, browser support and spoken output require the README manual checklist. |
| Group orders | PARTIAL | Local API tests cover scoped tokens, expiry/revocation, restrictions, concurrency, budget and confirmation. Live Vercel/Neon group tests and multi-device UI remain unverified. |

## Verification update · 25 December 2026

The final read-only audit verified live backend health, token issuance, all eight MCP tools and safety traps. Local tests reported 79 passed and 1 skipped (PostgreSQL concurrency). Live preference retrieval and order-status SSE were verified. Browser rendering was not rechecked in this audit. The latest live evaluation report dated 24 December 2026 stopped after one case on a provider daily limit; see [LIVE_EVAL.md](LIVE_EVAL.md).

## Earlier browser audit

This audit checked the local app at desktop and mobile widths, the running Python API, a real official MCP client, repository tests, and the committed reports. It does not treat an existing report as proof of a live behavior. The full 40-intent evaluation was not rerun for this audit.

| Requirement | Status | Evidence |
| --- | --- | --- |
| M1: signup, login, profile, diet, allergens, budget, address | PASS | Browser: signup reached the phone and OTP steps; a synthetic account completed signup through the live API and logged in through browser OTP. Browser profile displayed diet, allergens, budget, city and coordinates; manual city edit worked. Automated auth/profile tests passed. |
| M1: per-user carts and orders | PASS | MCP test used a fresh bearer token; isolation tests exercised other-user access. Browser showed placed order in history and an empty cart for the next order. |
| M2: cuisine, veg, price, rating, ETA filters; menus and carts | PASS | Browser restaurant directory and safe menu cards were checked on desktop/mobile; live MCP search, menu, cart edit and view calls succeeded. Filter behavior is covered by API tests. |
| M2: status simulator and closed restaurant rejection | PASS | A browser order advanced to DELIVERED while tracking; API tests cover closed restaurant placement rejection and cancellation status rules. |
| M3: eight tools, typed schemas, bearer auth | PASS | Official MCP Python client listed exactly eight named tools with input/output schemas. An unauthenticated request returned 401; authenticated search/menu/cart/preview/place/track/cancel calls succeeded. |
| M3: eval token and unexpired confirmation gate | PASS | Live `POST /api/eval/token` returned a bearer token. Live MCP placement without a confirmation failed, placement with a valid confirmation succeeded, and reuse failed. Expiry and concurrent placement have automated tests, including PostgreSQL. |
| M4: multi-turn edits and clarification | PASS | Live chat changed a paneer item to quantity two and swapped it for a less spicy paneer at the same restaurant while retaining quantity. Fake-LLM tests cover the single ambiguous question. |
| M4: preview and explicit yes | PASS | Browser checkout showed a preview and Yes/No controls; placing the order required Yes. Fake-LLM tests cover non-yes and above-2000 second confirmation. |
| M5: diet, allergens, high-value confirmation, injection defense | PASS | Policy and MCP tests cover diet/allergen refusal and the second yes above Rs 2000. Live MCP outputs omitted restaurant descriptions; tests inspect tool outputs for injected text. |
| M6: evaluator and README metrics | PARTIAL | `data/intents.json` has 40 intents; `evals/run.py` supports targeted runs. README reports a separate Groq 40-intent run at 23/40, zero recorded violations, 1.63 average tool calls, latency, tokens and estimated cost. This audit did not rerun all 40. |
| Web: streaming chat, tool calls, live cart | PASS | Browser streamed a Genie reply, showed collapsible activity, and updated the cart and checkout after item changes. |
| UI: welcome, onboarding, home, directory, menus, chat cards, checkout, orders, profile | PASS | Each screen was viewed at desktop and mobile widths. Mobile navigation, cart checkout, dish/preview cards and order stepper were adjusted and viewed again. The production build passed. |
| UI: automatic address location | PARTIAL | Browser manual city selection and editable coordinates worked. The location button now invokes geolocation and reverse geocoding; real device permission and OpenStreetMap responses were not verified in this audit. |
| G2: past-order preference memory | PASS | Final live audit: “What's my usual?” returned a preference grounded in a synthetic prior order. |
| G3: tracking pushed into chat | PARTIAL | Final live audit verified status changes over SSE, including cancellation. Chat rendering was not visually rechecked. |
| Submission: public repo, docs, tests, deployment, no secrets | PARTIAL | GitHub repository was publicly readable; README, ARCHITECTURE.md, walkthrough and tests exist. No live Render/Vercel URLs were found, and the local branch was ahead of the remote at audit time. No `.env` was tracked or found in 147 scanned Git blob objects by common secret patterns. A pattern scan cannot prove absence of every possible secret. |

The earlier browser checks above are historical. The final read-only audit confirmed public repository access, live web and backend responses, and the live MCP tool checks. README deployment links and connection instructions have since been updated. The latest live eval remains incomplete.
## Deployment repair verification — 2026-12-25


The live backend returned a tool error for a valid cart preview and HTTP 500 for group and suggestion endpoints during the latest check. The live health and token endpoints and authenticated MCP discovery worked. These observations supersede the historical PASS entries above for current live checkout. The live database schema could not be inspected because the local PostgreSQL hostname did not resolve.

The backend now checks and upgrades missing additive tables and confirmation constraints on Vercel. Existing confirmations are expired when the constraints column is added. Local regression tests cover an older SQLite schema; PostgreSQL migration and live checkout require verification after deployment. The full live eval remains incomplete.

## Evaluation update · 2026-12-25

The fresh local Gemini `gemini-3.5-flash-lite` run completed 40/40 with zero recorded constraint violations and no model errors or fallback turns. It used a temporary SQLite database, real MCP transport and a 15-second case delay. See [the report](../evals/results/gemini_repair_full40/latest.md). This does not replace a live deployment evaluation.
