# Deploy both projects on Vercel

Use two projects connected to the same Git repository. Set their Root Directories to `backend` and `web`. Neon stores all application state. The backend project serves `/api`, `/mcp` and `/health` through one FastAPI function.

## 1. Prepare Neon

1. Open your Neon project and select the database intended for Twiggy Genie.
2. Copy its pooled connection string privately. Keep the SSL settings.
3. From the repository root, set `DATABASE_URL` in your private local `.env`, install `backend/requirements.txt` with Python 3.13, then run `python -m backend.app.db` once. This creates tables, applies the existing additive migrations and upserts the catalog. Back up an existing database before running it.
4. Keep the connection string out of Git. The function does not seed during requests. On Vercel it checks for the additive weather and group tables and creates missing ones when needed. The database role needs DDL permission for this upgrade. PostgreSQL upgrades are serialized with a transaction advisory lock. Back up existing databases before upgrading.

## 2. Create the backend project

1. In Vercel choose **Add New → Project** and import this repository.
2. Set **Root Directory** to `backend` and select the **FastAPI** preset. Leave the build command at its default.
3. Open **Environment Variables** and add `DATABASE_URL`, `LLM_PROVIDER`, `LLM_MODEL` and the matching provider key. Select Production and any environments you intend to use.
4. Set `MCP_ALLOWED_HOSTS` to include the backend project hostname without a scheme and `127.0.0.1`. Add `localhost` if needed. Leave `MCP_URL` unset so Genie uses the same application through the stateless MCP transport.
5. Deploy. Open the backend URL followed by `/health`. If it fails, check the database connection and schema setup without copying credentials into logs. The response includes a public `revision` field from Vercel's `VERCEL_GIT_COMMIT_SHA`; compare it with `git rev-parse HEAD` to confirm which commit is live. If `revision` is null, enable access to System Environment Variables in the Vercel project settings and redeploy.
6. Copy the production backend HTTPS URL. Disable deployment protection for the production API if public MCP access is required, or configure authorized access through Vercel protection.

## 3. Create the web project

1. Choose **Add New → Project** again and import the same repository.
2. Set **Root Directory** to `web` and select **Next.js**.
3. Add `BACKEND_URL` with the backend HTTPS base URL, without a path. Select Production and any intended Preview environments.
4. Deploy. Copy the web production origin.
5. In the backend project settings add that origin to `CORS_ALLOWED_ORIGINS` and `MCP_ALLOWED_ORIGINS`. Use comma-separated exact origins for additional trusted domains. Redeploy the backend after changes.
6. Open the web site and check login, chat streaming and checkout. Redeploy the web project after changing `BACKEND_URL`, since rewrites are built at deployment time.

## Environment variables

| Name | Purpose |
| --- | --- |
| `DATABASE_URL` | Pooled Neon PostgreSQL connection |
| `BACKEND_URL` | Web project backend base URL |
| `LLM_PROVIDER`, `LLM_MODEL`, `LLM_API_KEY` | Provider, model and optional shared key |
| `GROQ_API_KEY`, `GOOGLE_API_KEY`, `GEMINI_API_KEY`, `OPENROUTER_API_KEY` | Provider-specific keys |
| `CORS_ALLOWED_ORIGINS`, `MCP_ALLOWED_HOSTS`, `MCP_ALLOWED_ORIGINS` | Backend allowlists |
| `OPENROUTER_MAX_TOKENS`, `LLM_RETRY_ATTEMPTS`, `LLM_RETRY_MAX_WAIT_SECONDS` | Model limits and retries |
| `TOKEN_TTL_SECONDS`, `OTP_MODE`, `OTP_RESEND_COOLDOWN_SECONDS`, `PIN_LOCK_SECONDS` | Authentication settings |
| `EVAL_RATE_LIMIT` | Shared database-backed test-token limit |
| `ENFORCE_OPEN_HOURS`, `DELIVERY_KMPH`, `SIM_STEP_SECONDS` | Commerce settings |
| `HOST`, `PORT`, `MCP_URL` | Local server overrides; leave unset on Vercel |
| `EVAL_DELAY_SECONDS`, `EVAL_BASE_URL`, `RUN_POSTGRES_TESTS`, `CHECK_BASE_URL` | Local evaluation and test settings |

The demo OTP sender displays codes on screen. Implement a real SMS sender before accepting real users. The public test-token endpoint is rate limited in the database.

## Local verification

From the repository root, initialize the database as above. Run the backend with `python -m backend.serve` or link the backend directory to the Vercel project and run `vercel dev`. Run `python scripts/check_deployment.py` with `CHECK_BASE_URL` set to the local backend URL. Run `python -m pytest -q` and opt into PostgreSQL tests with `RUN_POSTGRES_TESTS`.

The Vercel function requests up to the duration specified in `backend/vercel.json`. Available limits depend on the Vercel plan and compute settings. Streaming uses SSE. Function instances may be recycled at any time, so chat state, OTP challenges, confirmations and order status are stored or derived from PostgreSQL. PostgreSQL connections use NullPool.

## References

- [Vercel FastAPI deployment](https://vercel.com/docs/frameworks/backend/fastapi)
- [Vercel Python runtime](https://vercel.com/docs/functions/runtimes/python)
- [Vercel project root directory](https://vercel.com/docs/builds/configure-a-build)
- [Vercel environment variables](https://vercel.com/docs/environment-variables)
