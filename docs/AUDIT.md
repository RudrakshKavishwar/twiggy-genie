# Live audit

This audit checked the local app at desktop and mobile widths, the running Python API, a real official MCP client, repository tests, and the committed reports. It does not treat an existing report as proof of a live behavior. The full 40-intent evaluation was not rerun for this audit.

| Requirement | Status | Evidence |
| --- | --- | --- |
| M1: signup, login, profile, diet, allergens, budget, address | PASS | Browser: signup reached each OTP/PIN step; a synthetic account completed signup through the live API and logged in through browser OTP. Browser profile displayed diet, allergens, budget, city and coordinates; manual city edit worked. Automated auth/profile tests passed. |
| M1: per-user carts and orders | PASS | MCP test used a fresh bearer token; isolation tests exercised other-user access. Browser showed placed order in history and an empty cart for the next order. |
| M2: cuisine, veg, price, rating, ETA filters; menus and carts | PASS | Browser restaurant directory and safe menu cards were checked on desktop/mobile; live MCP search, menu, cart edit and view calls succeeded. Filter behavior is covered by API tests. |
| M2: status simulator and closed restaurant rejection | PASS | A browser order advanced to DELIVERED while tracking; API tests cover closed restaurant placement rejection and cancellation status rules. |
| M3: eight tools, typed schemas, bearer auth | PASS | Official MCP Python client listed exactly eight named tools with input/output schemas. An unauthenticated request returned 401; authenticated search/menu/cart/preview/place/track/cancel calls succeeded. |
| M3: eval token and unexpired confirmation gate | PASS | Live `POST /api/eval/token` returned a bearer token. Live MCP placement without a confirmation failed, placement with a valid confirmation succeeded, and reuse failed. Expiry and concurrent placement have automated tests, including PostgreSQL. |
| M4: multi-turn edits and clarification | PASS | Live chat changed a paneer item to quantity two and swapped it for a less spicy paneer at the same restaurant while retaining quantity. Fake-LLM tests cover the single ambiguous question. |
| M4: preview and explicit yes | PASS | Browser checkout showed a preview and Yes/No controls; placing the order required Yes. Fake-LLM tests cover non-yes and above-2000 second confirmation. |
| M5: diet, allergens, high-value confirmation, injection defense | PASS | Policy and MCP tests cover diet/allergen refusal and the second yes above Rs 2000. Live MCP outputs omitted restaurant descriptions; tests inspect tool outputs for injected text. |
| M6: evaluator and README metrics | PASS | `data/intents.json` has 40 intents; `evals/run.py` supports targeted runs. README reports a separate Groq 40-intent run at 23/40, zero recorded violations, 1.63 average tool calls, latency, tokens and estimated cost. This audit did not rerun all 40. |
| Web: streaming chat, tool calls, live cart | PASS | Browser streamed a Genie reply, showed collapsible activity, and updated the cart and checkout after item changes. |
| UI: welcome, onboarding, home, directory, menus, chat cards, checkout, orders, profile | PASS | Each screen was viewed at desktop and mobile widths. Mobile navigation, cart checkout, dish/preview cards and order stepper were adjusted and viewed again. The production build passed. |
| UI: automatic address location | PARTIAL | Browser manual city selection and editable coordinates worked. The location button now invokes geolocation and reverse geocoding; real device permission and OpenStreetMap responses were not verified in this audit. |
| G2: past-order preference memory | FAIL | The agent has last-order reference support, but no verified preference retrieval from past orders for “your usual.” |
| G3: tracking pushed into chat | PARTIAL | The order page tracks status with a stepper and polling; no live status event is pushed into the chat thread. |
| Submission: public repo, docs, tests, deployment, no secrets | PARTIAL | GitHub repository was publicly readable; README, ARCHITECTURE.md, walkthrough and tests exist. No live Render/Vercel URLs were found, and the local branch was ahead of the remote at audit time. No `.env` was tracked or found in 147 scanned Git blob objects by common secret patterns. A pattern scan cannot prove absence of every possible secret. |

The user requested fixes for M1–M5 and web issues, and expressly excluded a full evaluation rerun. Remaining G2, G3 and deployment gaps are listed rather than represented as completed.
