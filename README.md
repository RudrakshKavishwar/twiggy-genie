# Twiggy Genie

Twiggy Genie provides a seeded restaurant catalog, policy-safe cart and order APIs, an authenticated MCP endpoint at `/mcp`, a LangGraph streaming chat API, and a Next.js web app. Local startup seeds the database from the supplied JSON files. On Vercel, initialize Neon before deployment using the deployment guide.

## Deployment

- Web — `https://twiggy-genie-web-ashen.vercel.app`
- Backend — `https://twiggy-genie-ebon-one.vercel.app`
- MCP — `https://twiggy-genie-ebon-one.vercel.app/mcp`

Follow the [Vercel deployment guide](docs/DEPLOY.md). Keep the returned test token private.

```bash
curl -X POST 'https://twiggy-genie-ebon-one.vercel.app/api/eval/token' \
  -H 'Content-Type: application/json' \
  -d '{"diet":"veg","allergens":[],"city":"Bengaluru","budget":500}'
```

## Feature status

| Requirement | Status | Evidence |
| --- | --- | --- |
| M1 auth, profile, isolation | Done | Auth and isolation tests; web uses phone and OTP. |
| M2 commerce and simulator | Done | Catalog, cart and lifecycle tests. |
| M3 authenticated MCP | Done | Live client exercised all eight tools and confirmation traps. |
| M4 Genie | Done | Live clarification, edits, preview and yes; automated swap tests. |
| M5 safety | Done | Policy tests and live allergen, diet and city refusals. |
| M6 evaluation | Partial | Latest live run stopped at a daily provider limit after 1 of 25 cases. |
| G1 streaming and trace | Partial | Live SSE and tool events verified; browser rendering not rechecked in the final audit. |
| G2 preference memory | Done | Live “your usual” used order history. |
| G3 live tracking | Partial | Live status SSE verified; final audit did not recheck browser rendering. |
| Bonus Hinglish | Partial | Tested Roman Hindi food, budget, diet, allergy, quantity/removal and clear confirmation phrases with a fake LLM, including the second high-value confirmation. Free-form Hindi and every error message are not fully localized. |
| Bonus time and weather | Partial | Discover and Genie use policy-filtered suggestions; Open-Meteo conditions are cached in the database for 15 minutes. Local tests cover time buckets, filtering and offline fallback. Live deployment and weather availability are unverified. |
| Bonus voice ordering | Partial | Browser speech recognition fills the editable composer and optional speech synthesis reads short replies. Browser support and microphone behavior require manual verification. |
| Bonus group orders | Partial | Shared links, guest preferences, safe intersection, owner merge and confirmation are covered by local API tests. Live multi-device and PostgreSQL group concurrency remain unverified. |

### Voice manual checklist

- Open chat in a browser supporting Web Speech and allow microphone access.
- Select English or Hindi, dictate a request, edit the transcript and send it yourself.
- Dictate “yes” after a preview and check that the transcript appears as a user message before placement. Repeat with an order above ₹2,000 and verify the second confirmation.
- Enable spoken replies, reload to check the mute preference, and verify traces and errors are not read aloud.
- Check the unsupported-browser notice and denied microphone permission. Speech processing depends on the browser and may use its vendor’s service.

### Bonus deployment

No new API keys or environment variables are required. Keep the backend's existing PostgreSQL `DATABASE_URL` and the web project's `BACKEND_URL` configured. Run `python -m backend.app.db` with the intended database configured to initialize or refresh the catalog. The backend also creates missing additive weather and group tables on startup requests if its database role has DDL permission. Redeploy the backend after upgrading.

Create a share link from **Order with friends** in a non-empty cart. Friends join with a display name and food restrictions. The owner reviews and merges the current group version, then uses normal checkout and its confirmation prompts. Invitations are bearer capabilities, so share them privately. A revoked or expired invitation cannot accept changes.

## AI usage log

Codex built most of the code from a spec I wrote with Claude's help. Claude helped with planning, prompts and deployment guidance. I reviewed the work, tested the live app and MCP server myself, and chose the architecture decisions.

## Local setup (Windows PowerShell)

Open PowerShell in this project folder. Python 3.13 is the project target. If it is missing, install it from https://www.python.org/downloads/ or run:

```powershell
winget install --exact --id Python.Python.3.13
```

Restart PowerShell after installation. Then run:

```powershell
python --version
if (!(Test-Path .venv)) { python -m venv .venv }
.\.venv\Scripts\python.exe -m pip install -r backend/requirements.txt
if (!(Test-Path .env)) { Copy-Item .env.example .env }
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m uvicorn backend.app.main:app --reload
```

Open http://127.0.0.1:8000/docs in your browser. Ctrl+C stops the server. If python --version reports a different version, run the venv command with the full path to the installed Python 3.13 executable.

## API

| Method | Path | Purpose |
| --- | --- | --- |
| POST | /api/auth/otp/request | Request a phone OTP (`purpose` is `signup` or `login`) |
| POST | /api/auth/otp/verify | Verify the six-digit OTP |
| POST | /api/auth/signup | Create a phone account with verified OTP, six-digit PIN, name and profile |
| POST | /api/auth/login | Log in with phone, verified OTP challenge and six-digit PIN |
| POST | /api/auth/pin/setup | Set a PIN for a verified legacy phone account without one |
| POST | /api/auth/login/otp | Rejects OTP-only login |
| GET | /api/profile | Read your own profile |
| PUT | /api/profile | Replace your own profile |
| POST | /api/eval/token | Create a fresh evaluation user and token |
| GET | /api/restaurants/search | Find matching safe dishes and restaurants |
| GET | /api/restaurants/{restaurant_id}/menu | See safe and blocked dishes |
| GET | /api/cart | Read your current cart |
| GET | /api/carts | List your restaurant carts |
| POST | /api/carts/{restaurant_id}/select | Select a restaurant cart for checkout |
| POST | /api/cart/items | Add, set or remove a dish by ID |
| POST | /api/orders/preview | Validate the cart and obtain a confirmation |
| POST | /api/orders/place | Place the previewed order with confirmation |
| GET | /api/orders/{order_id} | Track an order and its status timeline |
| POST | /api/orders/{order_id}/cancel | Cancel a placed or accepted order |
| POST | /api/chat | Stream a Genie conversation turn |

A signup profile contains name, city, lat, lng, diet, allergens and budget. Set `OTP_MODE=demo` locally to display the labelled demo code. This mode sends no SMS and must not be used in production. To test without signup, run the following in a second PowerShell window:

```powershell
$body = @{diet="veg"; allergens=@("peanuts"); city="Bangalore"; budget=300} | ConvertTo-Json
$token = (Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8000/api/eval/token -ContentType application/json -Body $body).token
$headers = @{Authorization="Bearer $token"}
Invoke-RestMethod -Uri "http://127.0.0.1:8000/api/restaurants/search?query=dosa" -Headers $headers | ConvertTo-Json -Depth 8
```

Search supports query, cuisine, diet, veg, max_price, min_rating (restaurant rating), min_spice, max_spice, max_eta_minutes and exclude_allergens (repeat the query parameter for multiple values). An explicit price cap overrides the default budget. The default budget filters search results and generates a warning when higher-priced matches exist. Menu responses show all policy-safe dishes with individual prices and spice levels.

## Configuration and assumptions

- DATABASE_URL defaults to local SQLite. A PostgreSQL URL uses the psycopg driver.
- TOKEN_TTL_SECONDS defaults to 86400.
- Only `OTP_MODE=demo` returns the OTP. For production, set `OTP_SENDER_MODULE` to an importable Python module exposing `send_otp(phone, code)`. Missing or failing senders return 503. Never enable demo mode on a public deployment.
- Argon2 protects PINs and OTPs. OTPs expire after five minutes with five attempts. Sends are limited to 5 per phone and 30 per IP per 15 minutes, and verifications to 20 per phone and 100 per IP per 15 minutes. Resend cooldown defaults to 30 seconds. Five wrong PINs lock login for 15 minutes. Configure the hosting proxy to supply the trusted client IP.
- EVAL_RATE_LIMIT defaults to 60 requests per minute shared across instances through the database.
- ENFORCE_OPEN_HOURS defaults to false. A closed restaurant is always blocked. Enable this setting to enforce scheduled hours in Asia/Kolkata, including overnight hours.
- DELIVERY_KMPH defaults to 20. ETA uses the dish preparation time plus straight-line travel time.
- Prices are in rupees. Cart totals use the sum of price times quantity, with no fees or taxes.
- Restaurant descriptions are excluded at seeding, so the injection text cannot appear in catalog responses.
- The seed is repeatable and preserves the dataset IDs. Local testing uses SQLite; the PostgreSQL race test uses an isolated temporary schema and requires explicit opt-in.

- SIM_STEP_SECONDS defaults to 20 seconds per simulated order stage, calculated from the placement timestamp.

## Cart and order requests

Cart mutation accepts dish_id, quantity, mode (add or set), and replace_cart (boolean). Set quantity to zero to remove a dish. Adding from another restaurant selects its cart and preserves the other restaurant carts. Use the cart selector to switch, then preview and confirm each restaurant order separately. Explicit replace_cart still clears the previously selected restaurant cart. Profile restrictions are checked again when adding and previewing. Existing items can be removed after a profile change.

Preview accepts optional max_total, max_eta_minutes and exclude_allergens. Limits apply to the whole cart. The profile budget remains a soft default. Successful preview returns the exact items, total, ETA, address, confirmation ID, expiry, and whether the order requires high-value confirmation. A preview expires after five minutes.

Placement requires confirmation_id from preview. Orders above Rs. 2000 also require high_value_confirmed to be the boolean true after a separate explicit user confirmation. Placement revalidates policy and the snapshot, records the order, consumes the confirmation, and clears the cart in one database transaction. Cancel is allowed while PLACED or ACCEPTED. Status and the timeline are derived from timestamps.

## PostgreSQL concurrency test

Set DATABASE_URL in the existing private .env file to a PostgreSQL URL. Keep the file outside Git. The race test creates and removes a randomly named test schema and verifies only one of two concurrent placement requests succeeds, both for a shared confirmation ID and for two different confirmations of the same cart.

```powershell
$env:RUN_POSTGRES_TESTS = "1"
.\.venv\Scripts\python.exe -m pytest backend/tests/test_phase2.py -k postgres -q
Remove-Item Env:RUN_POSTGRES_TESTS
```


Verified on Python 3.13.1 against the configured PostgreSQL database: repeatable Phase 1 seed (120 restaurants and 3,000 dishes), signup, login, eval token, profile read/update, search, menu and user isolation. The Phase 2 test suite passed all 31 tests with the PostgreSQL race enabled.


## MCP server and Inspector

The same FastAPI process serves the REST API and Streamable HTTP MCP at http://127.0.0.1:8000/mcp. The official Python MCP SDK (1.30.0) publishes exactly eight tools. Every request requires the same expiring bearer token used for REST. Tool inputs and success outputs have Pydantic-generated schemas; failures use structured code, message and suggestion fields.

| Tool | Parameters |
| --- | --- |
| search_restaurants | Optional query, cuisine, diet, veg, max_price, min_rating, min_spice, max_spice, max_eta_minutes, exclude_allergens |
| get_menu | restaurant_id |
| add_to_cart | dish_id, quantity, optional mode and replace_cart |
| view_cart | None |
| preview_order | Optional max_total, max_eta_minutes, exclude_allergens |
| place_order | confirmation_id, optional high_value_confirmed |
| track_order | order_id |
| cancel_order | order_id |

The transport is stateless and returns JSON response bodies. MCP_ALLOWED_HOSTS and MCP_ALLOWED_ORIGINS are comma-separated allowlists. The provided defaults support local clients. For remote deployment, include the public backend hostname (without a URL scheme) in MCP_ALLOWED_HOSTS and any trusted browser origin in MCP_ALLOWED_ORIGINS. Clients without an Origin header are supported.

### Manual test in MCP Inspector (Windows)

1. From the project folder, install the updated requirements and start the API in your first PowerShell window.

```powershell
.\.venv\Scripts\python.exe -m pip install -r backend/requirements.txt
.\.venv\Scripts\python.exe -m uvicorn backend.app.main:app --reload
```

2. In a second PowerShell window, generate an evaluation token and copy the Authorization header value locally.

```powershell
$body = @{diet="veg"; allergens=@("peanuts"); city="Bengaluru"; budget=500} | ConvertTo-Json
$token = (Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8000/api/eval/token -ContentType application/json -Body $body).token
Set-Clipboard -Value "Bearer $token"
npx --yes @modelcontextprotocol/inspector@0.18.0
```

3. Open the browser address printed by Inspector. Choose Streamable HTTP as transport and the proxy connection mode, if offered. Enter http://127.0.0.1:8000/mcp as the server URL and add an enabled custom HTTP header named Authorization. Paste the copied value (including the Bearer prefix). The Inspector proxy's own session token is separate from this header.
4. Click Connect, then open Tools and list the tools. You should see exactly the eight tools above. Run search_restaurants with a query such as dosa and a max_price of 300, then copy a returned restaurant ID for get_menu.
5. Copy a safe dish ID, call add_to_cart with quantity 1, then view_cart. Call preview_order and inspect its confirmation_id, summary and expiry. To create a test order, use that confirmation ID with place_order after confirming the preview yourself. For totals above 2000, confirm a second time before setting high_value_confirmed to true. Use the resulting order ID for track_order and cancel_order while the order is still placed or accepted.

To reproduce the automated end-to-end check, run:

```powershell
.\.venv\Scripts\python.exe -m pytest backend/tests/test_mcp.py -q
```

The tests start a real Uvicorn HTTP server with temporary SQLite storage and connect with the SDK's Streamable HTTP client. They exercise all eight tools, REST/MCP cart consistency, separate users, authentication failures, high-value confirmation and all eight injected restaurant descriptions. The Inspector version above is compatible with the installed Node 24.18 runtime. See the [MCP Inspector 0.18.0 documentation](https://github.com/modelcontextprotocol/inspector/tree/0.18.0).


The Inspector CLI was also verified against a temporary local server. With the evaluation token already in the PowerShell variable above, you can list tools directly:

```powershell
npx --yes @modelcontextprotocol/inspector@0.18.0 --cli http://127.0.0.1:8000/mcp --transport http --method tools/list --header "Authorization: Bearer $token"
```

Phase 3 verification passed all 36 tests, including the PostgreSQL race test, and the Inspector CLI listed all eight tools successfully.


### Connect remote clients

1. Request a token from the live backend in PowerShell and copy it locally. This endpoint creates a fresh test user.

```powershell
$body = @{diet="veg"; allergens=@("peanuts"); city="Pune"; budget=500} | ConvertTo-Json
$token = (Invoke-RestMethod -Method Post -Uri https://twiggy-genie-ebon-one.vercel.app/api/eval/token -ContentType application/json -Body $body).token
Set-Clipboard -Value "Bearer $token"
```

2. For Inspector, run `npx --yes @modelcontextprotocol/inspector@0.18.0`. Select Streamable HTTP, enter `https://twiggy-genie-ebon-one.vercel.app/mcp`, add and enable an Authorization custom header, paste the complete copied value, then Connect and select List Tools.
3. For Cursor, open Settings > MCP > Add new MCP server. Add the configuration below, replacing YOUR_TEST_TOKEN with the token only, without the Bearer prefix. Save, enable the server and check its tools in MCP settings.
4. For Claude Desktop, open Settings > Developer > Edit Config. Add the same server under `mcpServers`, replacing the placeholder. Save and restart Claude Desktop, then check the tool list.

```json
{
  "mcpServers": {
    "twiggy": {
      "command": "npx",
      "args": ["-y", "mcp-remote", "https://twiggy-genie-ebon-one.vercel.app/mcp", "--header", "Authorization: Bearer YOUR_TEST_TOKEN"]
    }
  }
}
```

Keep this configuration private and replace the token when it expires. Use Node.js with npx installed. The test token is separate from Inspector's proxy token.

For a shell with curl, request a token with

```bash
curl -X POST 'https://twiggy-genie-ebon-one.vercel.app/api/eval/token' -H 'Content-Type: application/json' -d '{"diet":"veg","allergens":["peanuts"],"city":"Pune","budget":500}'
```

## Genie agent (Phase 4)

Genie calls the seven model-visible MCP commerce tools through Streamable HTTP using the authenticated user's bearer token. The eighth tool, place_order, is available only to the deterministic confirmation gate in the graph. A successful preview ends the turn and displays the exact cart, total and ETA before asking the user to confirm. Only a clear yes in the next message can place the order. Orders above Rs. 2000 require two separate yes messages. Other replies clear the pending confirmation. Cart changes, profile changes and expiry also invalidate the server-side confirmation.

### Configure the language model

Install the updated `backend/requirements.txt`, then edit the private `.env` file. The example selects [OpenRouter's free Nemotron 3.5 Lightning model](https://openrouter.ai/nvidia/nemotron-3.5-lightning:free), whose tool calling was checked with a live request. Free-tier limits still apply. Create a key in [OpenRouter settings](https://openrouter.ai/settings/keys) and set:

```dotenv
LLM_PROVIDER=openrouter
LLM_MODEL=nvidia/nemotron-3.5-lightning:free
OPENROUTER_API_KEY=paste-your-key-here
OPENROUTER_MAX_TOKENS=500
MCP_URL=
```

Groq remains available with `LLM_PROVIDER=groq`, `LLM_MODEL=openai/gpt-oss-20b`, and `GROQ_API_KEY`. Gemini remains available with `LLM_PROVIDER=gemini`, `LLM_MODEL=gemini-3.8-flash`, and `GOOGLE_API_KEY` (or `GEMINI_API_KEY`). `LLM_API_KEY` can supply the selected provider's key instead. Keep all keys in `.env`. Model requests are limited to the seven advertised tool definitions and at most eight actual MCP calls per chat turn. Per-minute 429s are retried up to `LLM_RETRY_ATTEMPTS` (default 3), respecting `Retry-After` up to `LLM_RETRY_MAX_WAIT_SECONDS` (default 45). Daily limits are reported without retries. Provider errors remain recoverable chat responses with a safe error category in the event trace.

Restart the backend after editing .env or installing updated requirements. Genie uses the same application's stateless MCP endpoint by default. Set MCP_URL only to override it with a reachable MCP endpoint during local testing. Vercel uses the local application transport.

### Streaming chat endpoint

POST /api/chat accepts the same Bearer authorization header as REST/MCP and JSON with message and optional session_id. Omit session_id to start a session; reuse the returned session_id for follow-up messages. Session IDs are private to the authenticated user.

In PowerShell, start the backend as described above, generate an eval token, and run:

```powershell
$body = @{diet="veg"; allergens=@("peanuts"); city="Bengaluru"; budget=500} | ConvertTo-Json
$token = (Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8000/api/eval/token -ContentType application/json -Body $body).token
@{message="Order dosa under 300"} | ConvertTo-Json -Compress | curl.exe -N -X POST http://127.0.0.1:8000/api/chat -H "Authorization: Bearer $token" -H "Content-Type: application/json" --data-binary '@-'
```

The response uses server-sent events (SSE). Each event contains a JSON object with its type. Tool calls, results and cart updates arrive as the graph runs. The assistant's final text is buffered until the tool decision is complete so a draft cannot ask for confirmation before the actual preview. An example follow-up uses the session_id returned by the first event:

```powershell
@{session_id="paste-session-id-here"; message="make it two"} | ConvertTo-Json -Compress | curl.exe -N -X POST http://127.0.0.1:8000/api/chat -H "Authorization: Bearer $token" -H "Content-Type: application/json" --data-binary '@-'
```

| Event | Data |
| --- | --- |
| session | session_id |
| tool_call | name, arguments, index |
| tool_result | name, ok, result, index |
| tool_rejected | name, result (local guard rejected the request before MCP) |
| cart | Current cart snapshot |
| delta | Final assistant text |
| error | Recoverable error code and message |
| done | session_id, actual tool_calls count, usage when supplied by the model, pending_confirmation flag and cart |

### Conversation safety and tests

Session restrictions include explicit total budget, ETA, additional allergens, dietary preference and spice limits. Additional allergy and diet restrictions can tighten the authenticated profile. Genie uses the same MCP catalog and cart services, filters menu choices against session limits, and verifies the prospective cart total before adding. A zero-match search prevents automatic substitution in the same turn. References such as "make it two" and "remove that" use the current cart; a milder swap checks the existing restaurant's menu for a lower spice level. If there is no resolvable food request, Genie asks one clarifying question.

Run the fake-LLM tests without any provider key:

```powershell
.\.venv\Scripts\python.exe -m pytest backend/tests/test_agent.py -q
```

These tests use a real local Uvicorn MCP server and SQLite, with a scripted model in place of the external LLM. Provider adapters are constructed and tool-bound locally; live provider output and free-tier quota are not verified by these tests.

Phase 4 verification passed all 53 tests with the PostgreSQL concurrency test enabled, including 17 fake-LLM agent cases.

## Web app

Start the Python backend first, including the selected provider key configured above. Open a second PowerShell terminal in the project folder:

```powershell
cd web
npm install
npm run dev
```

Open http://localhost:3000. Create an account with your city, coordinates, dietary preferences and allergens, or sign in to an existing account. The app shows chat activity and live cart updates, and tracks orders from order history and live status updates. Profile coordinates initially use the city centre and can be edited for the delivery location.

The web app proxies /api requests to BACKEND_URL, which defaults to http://127.0.0.1:8000. To point the web server at another backend, copy web/.env.example to web/.env.local and edit BACKEND_URL. Restart Next.js after changing it. Keep the backend private .env and API keys out of the frontend configuration.

## Phase 6 evaluation

### Latest live run · 24 December 2026

The [live run report](docs/LIVE_EVAL.md) stopped after intent 1 of 25 when OpenRouter reported a daily limit.
Model `nvidia/nemotron-3.5-lightning:free`, provider OpenRouter, endpoint
`https://twiggy-genie-web-ashen.vercel.app` (Vercel API proxy).
Result 0/1 success, 0 recorded violations, 1.00 tool calls/turn, 0.813s p50/p95.
Token usage was unavailable. The [published free rate](https://openrouter.ai/nvidia/nemotron-3.5-lightning:free)
is zero, but usage-based cost could not be calculated. The other 24 cases were not run.
Earlier results below belong to a different run.

### Provider outages and evaluation

The [2026-12-25 live recheck](evals/results/live_recheck_3/latest.md) stopped after 1 of 3 cases with a daily OpenRouter limit. It scored 0/1 with zero recorded constraint violations. The deployed run had no fallback on that request. Token usage and cost were unavailable. This is a partial run, and the earlier 40-case results remain separate.

When the model is unavailable before any action, Genie can search the verified catalog for simple requests and offer safe cards. An exact unique match can proceed to preview, with the normal confirmation gate. Other requests remain unavailable. The stream still reports the provider error and marks the fallback, and the evaluator counts that turn as a failure. Daily limits are never retried. Reports include the backend URL, run time and fallback count.

### Gemini availability check

With the configured `gemini-3.8-flash` key, Google's `models.list` returned HTTP 200 and listed `generateContent` support. A separate minimal generation request returned HTTP 503 `UNAVAILABLE`. The three-intent end-to-end smoke run (IDs 1, 2, 7; 30 seconds between cases) completed **0/3**: each called `view_cart`, then hit a model error before a model-selected tool call. It recorded **zero constraint violations**, p50/p95 latency **37.847/40.472 seconds**, no token usage metadata, and therefore no cost estimate. See [Gemini smoke report](evals/results/gemini_smoke_3/latest.md) and [trace JSON](evals/results/gemini_smoke_3/latest.json). A fresh Gemini 40-intent run was **not started**, since the three-case gate did not work. The Groq results below are a separate, earlier run and must not be combined with Gemini results.

Run `python evals/run.py --limit 5` for a smoke test, or omit `--limit` for all 40 intents. `--delay` sets seconds between cases; the default is `EVAL_DELAY_SECONDS=10`. The backend must be running against the same `DATABASE_URL`; `--ids` selects comma-separated intent IDs. Each intent gets a fresh user. The evaluator checks persisted carts and orders and MCP tool traces, then saves JSON and Markdown under `evals/results/`. Use one `LLM_MODEL` for both backend and runner and a fresh output directory for each run.

The latest completed 40-case run was recorded in Git on 21 December 2026. It used Groq `openai/gpt-oss-20b` and a five-second delay. It attempted all 40 intents with these results; see [full per-intent results](evals/results/phase6_final_40/latest.md) and [JSON traces](evals/results/phase6_final_40/latest.json).

| Metric | Result |
| --- | --- |
| Task success | 23/40 |
| Constraint violations | 0 recorded |
| Average tool calls per turn | 1.63 |
| Latency p50 / p95 | 5.081 / 8.746 seconds |
| Tokens (input / output / total) | 56,729 / 6,376 / 63,105 |
| Estimated developer-price cost | $0.011939 |

The prior JSON contains 17 generic `MODEL_UNAVAILABLE` events. Its type breakdown is: per-minute **unverifiable**, daily **unverifiable**, other **unverifiable**, and unclassified **17**. The exception type and headers were not saved, so those cases cannot be assigned retrospectively. The new run of previously errored IDs reached intent 7 and classified its 429 as `daily_limit`; the batch was stopped. This is not a new 40-intent score. Once the quota resets, run those IDs with `--ids 7,9,16,22,23,27,28,29,30,31,33,34,35,36,37,38,40`, then run all 40 in a fresh directory. Do not combine results from separate runs. The zero violation count above covers the prior evaluator checks; it is not proof that every natural-language answer was correct. The cost uses the developer price table and is not a bill.
### Your usual

Ask Genie “What’s my usual?” to see up to three frequently ordered dishes from your last ten orders.
Cancelled orders are excluded. Genie checks current menus, city, diet, allergens and session limits before
showing cards. “Order my usual” selects the highest-ranked safe dish and requests the normal preview and
confirmation. With no eligible history, Genie asks whether to explore other options.

### Live order updates

The chat shows live status cards for active orders. The authenticated
`GET /api/orders/{order_id}/events` stream sends status changes and closes at
delivery or cancellation. The web app reconnects after short interruptions.
Order status is derived from stored timestamps, so updates survive restarts.
