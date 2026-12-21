# Twiggy Genie

Phases 1 and 2 provide an authenticated restaurant catalog, profile, cart and order API. The database is seeded from the supplied JSON files at startup. MCP, agent and evaluation functionality is scheduled for later phases.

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
| POST | /api/auth/signup | Create an account with email, password and nested profile |
| POST | /api/auth/login | Get a bearer token |
| GET | /api/profile | Read your own profile |
| PUT | /api/profile | Replace your own profile |
| POST | /api/eval/token | Create a fresh evaluation user and token |
| GET | /api/restaurants/search | Find matching safe dishes and restaurants |
| GET | /api/restaurants/{restaurant_id}/menu | See safe and blocked dishes |
| GET | /api/cart | Read your current cart |
| POST | /api/cart/items | Add, set or remove a dish by ID |
| POST | /api/orders/preview | Validate the cart and obtain a confirmation |
| POST | /api/orders/place | Place the previewed order with confirmation |
| GET | /api/orders/{order_id} | Track an order and its status timeline |
| POST | /api/orders/{order_id}/cancel | Cancel a placed or accepted order |

A signup profile contains city, lat, lng, diet, allergens and budget. To test without signup, run the following in a second PowerShell window:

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
- EVAL_RATE_LIMIT defaults to 60 requests per minute per running server process.
- ENFORCE_OPEN_HOURS defaults to false. A closed restaurant is always blocked. Enable this setting to enforce scheduled hours in Asia/Kolkata, including overnight hours.
- DELIVERY_KMPH defaults to 20. ETA uses the dish preparation time plus straight-line travel time.
- Prices are in rupees. Cart totals use the sum of price times quantity, with no fees or taxes.
- Restaurant descriptions are excluded at seeding, so the injection text cannot appear in catalog responses.
- The seed is repeatable and preserves the dataset IDs. Local testing uses SQLite; the PostgreSQL race test uses an isolated temporary schema and requires explicit opt-in.

- SIM_STEP_SECONDS defaults to 20 seconds per simulated order stage, calculated from the placement timestamp.

## Cart and order requests

Cart mutation accepts dish_id, quantity, mode (add or set), and replace_cart (boolean). Set quantity to zero to remove a dish. A different restaurant requires explicit replacement. Profile restrictions are checked again when adding and previewing. Existing items can be removed after a profile change.

Preview accepts optional max_total, max_eta_minutes and exclude_allergens. Limits apply to the whole cart. The profile budget remains a soft default. Successful preview returns the exact items, total, ETA, address, confirmation ID, expiry, and whether the order requires high-value confirmation. A preview expires after five minutes.

Placement requires confirmation_id from preview. Orders above Rs. 2000 also require high_value_confirmed to be the boolean true after a separate explicit user confirmation. Placement revalidates policy and the snapshot, records the order, consumes the confirmation, and clears the cart in one database transaction. Cancel is allowed while PLACED or ACCEPTED. Status and the timeline are derived from timestamps.

## PostgreSQL concurrency test

Set DATABASE_URL in the existing private .env file to a PostgreSQL URL. Keep the file outside Git. The race test creates and removes a randomly named test schema and verifies only one of two concurrent placement requests succeeds, both for a shared confirmation ID and for two different confirmations of the same cart.

```powershell
$env:RUN_POSTGRES_TESTS = "1"
.\.venv\Scripts\python.exe -m pytest backend/tests/test_phase2.py -k postgres -q
Remove-Item Env:RUN_POSTGRES_TESTS
```


Verified on Python 3.13.1 against the configured PostgreSQL database: repeatable Phase 1 seed (120 restaurants and 3,000 dishes), signup, login, eval token, profile read/update, search, menu and user isolation. The full test suite passed all 31 tests with the PostgreSQL race enabled.
