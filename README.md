# Twiggy Genie

Phase 1 provides an authenticated restaurant catalog and profile API. The database is seeded from the supplied JSON files at startup. The remaining commerce, MCP, agent and evaluation functionality is scheduled for later phases.

## Local setup (Windows PowerShell)

Open PowerShell in this project folder. Python 3.12 is the project target. If it is missing, install it from https://www.python.org/downloads/ or run:

```powershell
winget install --exact --id Python.Python.3.12
```

Restart PowerShell after installation. Then run:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend/requirements.txt
Copy-Item .env.example .env
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m uvicorn backend.app.main:app --reload
```

Open http://127.0.0.1:8000/docs in your browser. Ctrl+C stops the server. If the Python launcher is unavailable, use the full path to the installed Python 3.12 executable for the venv command.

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
- Prices are in rupees. Future cart totals will use the sum of price times quantity, with no fees or taxes.
- Restaurant descriptions are excluded at seeding, so the injection text cannot appear in catalog responses.
- The seed is repeatable and preserves the dataset IDs. Local testing uses SQLite. PostgreSQL and Python 3.12 runtime verification remain pending.
