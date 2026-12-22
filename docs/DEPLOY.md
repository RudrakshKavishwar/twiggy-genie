# Deployment

Deploy the backend first, then the web app. The backend serves both `/api` and `/mcp`. The steps below use your existing Neon database. No live deployment has been created by this guide.

## Render

1. Open the Render dashboard, choose **New → Web Service**, and connect the GitHub repository.
2. Choose **Docker** as the runtime. Leave the root directory at the repository root. Set the Dockerfile path to `backend/Dockerfile` and the Docker build context to `.`.
3. Choose an instance plan. Under environment variables, add `DATABASE_URL` using the Neon connection string from your private dashboard. Keep its SSL parameters. Add `LLM_PROVIDER`, `LLM_MODEL` and the matching provider key for Genie chat.
4. Set `CORS_ALLOWED_ORIGINS` to the exact Vercel production origin. Set `MCP_ALLOWED_HOSTS` to a comma-separated list containing the Render hostname without a scheme and the local hosts you need. Set `MCP_ALLOWED_ORIGINS` to the permitted browser origins. Keep these lists narrow.
5. Leave `PORT` to Render and `HOST` at its default. Leave `MCP_URL` unset so Genie calls the local MCP endpoint on the service port.
6. Set the health check path to `/health`, then create the service. Wait for the deploy to become healthy. Copy the service HTTPS URL. If the Vercel domain is not known yet, update the origin settings and redeploy after creating the web project.
7. Visit `/health` on the service URL. It checks the database. Startup creates missing tables and seeds catalog data, so the Neon user needs schema and write permissions. Use a database intended for this application and back it up before deployment.

## Vercel

1. In Vercel choose **Add New → Project**, import the same repository and select **Next.js**.
2. Set **Root Directory** to `web`. Keep the detected install and build settings.
3. Add `BACKEND_URL` to the Production environment using the Render HTTPS service URL. Do not include `/api` or `/mcp`. Add it to Preview too if you use preview deployments.
4. Deploy. Copy the production domain and add its exact origin to the Render CORS and MCP origin settings. Redeploy Render. Preview domains need their own origin entries if used.
5. Open the Vercel site, sign in, and try a chat and cart. Check `/health` directly on Render if requests fail. Redeploy Vercel after changing `BACKEND_URL` because rewrites are built into the deployment.

## Environment variables

Set secrets only in the hosting dashboards. Never commit `.env` files. Optional settings can be omitted to use application defaults.

| Variable | Purpose |
| --- | --- |
| `DATABASE_URL` | Neon PostgreSQL connection string |
| `HOST`, `PORT` | Backend bind address and port; Render supplies the port |
| `CORS_ALLOWED_ORIGINS` | Comma-separated web origins |
| `MCP_ALLOWED_HOSTS`, `MCP_ALLOWED_ORIGINS` | Comma-separated MCP host and browser origin allowlists |
| `MCP_URL` | Optional internal MCP endpoint override |
| `BACKEND_URL` | Vercel backend HTTPS base URL |
| `LLM_PROVIDER`, `LLM_MODEL`, `LLM_API_KEY` | Provider, model and optional shared key setting |
| `GROQ_API_KEY`, `GOOGLE_API_KEY`, `GEMINI_API_KEY`, `OPENROUTER_API_KEY` | Provider-specific key alternatives |
| `OPENROUTER_MAX_TOKENS` | OpenRouter response limit |
| `LLM_RETRY_ATTEMPTS`, `LLM_RETRY_MAX_WAIT_SECONDS` | Provider retry settings |
| `TOKEN_TTL_SECONDS`, `OTP_MODE`, `OTP_RESEND_COOLDOWN_SECONDS`, `PIN_LOCK_SECONDS` | Authentication settings |
| `EVAL_RATE_LIMIT` | Test token request limit |
| `ENFORCE_OPEN_HOURS`, `DELIVERY_KMPH`, `SIM_STEP_SECONDS` | Commerce and simulator settings |
| `EVAL_DELAY_SECONDS`, `EVAL_BASE_URL` | Local evaluation settings |
| `RUN_POSTGRES_TESTS`, `CHECK_BASE_URL` | Optional PostgreSQL tests and deployment smoke check |

The default demo OTP sender displays codes in the response. It is suitable for demonstrations only. A real SMS sender must be implemented and configured before accepting real users. The test-token endpoint is intentionally public and rate limited per process.

## References

- [Render Docker deployments](https://render.com/docs/docker)
- [Render health checks](https://render.com/docs/health-checks)
- [Vercel build and root directory settings](https://vercel.com/docs/builds/configure-a-build)
- [Vercel environment variables](https://vercel.com/docs/environment-variables)
