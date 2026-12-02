# AgentForge AI

AgentForge AI is a FastAPI, LangGraph, PostgreSQL, and Streamlit customer-support application.

## Local setup

1. Copy `.env.example` to `.env`.
2. Configure PostgreSQL, OpenAI, and RS256 JWT issuer settings.
3. Install dependencies:

   ```powershell
   python -m pip install -r requirements.txt
   ```

4. Apply migrations:

   ```powershell
   python -m alembic upgrade head
   ```

5. Optionally seed demo data:

   ```powershell
   python -m app.database.seed
   ```

6. Start the API:

   ```powershell
   uvicorn app.main:app --reload
   ```

7. Start the UI in a second terminal:

   ```powershell
   streamlit run streamlit_app.py
   ```

## Docker Compose

Set `POSTGRES_PASSWORD`, `OPENAI_API_KEY`, `AUTH_JWT_PUBLIC_KEY`, `AUTH_JWT_ISSUER`, and `AUTH_JWT_AUDIENCE`, then run:

```powershell
docker compose up --build
```

- API: `http://localhost:8000`
- API documentation: `http://localhost:8000/docs`
- UI: `http://localhost:8501`
- PostgreSQL is available only to Compose services on the internal network.

Liveness is available at `/health/live`; database readiness is available at `/health/ready`.

## Authentication

Only tokens signed with the configured RS256 public key are accepted. Customer tokens require:

- `role=customer`
- positive `customer_id`
- valid `iss`, `aud`, `sub`, and `exp` claims

Refund staff tokens require `role=refund_approver`. Never place a private signing key in this repository or in `.env`.

## Operations

- Back up PostgreSQL regularly, including workflow checkpoint and policy tables.
- Restrict database ports and administrative credentials to deployment networks.
- Keep the API and UI behind HTTPS and an identity-aware ingress.
- Configure secrets in the deployment platform rather than source control.
- Monitor API status/latency logs, database availability, provider failures, and approval outcomes.
- A refund approval records approval but does not move money until a payment-provider integration is added.

### Rate limiting and tracing

Set `REDIS_URL=redis://redis:6379/0` in Docker or to a managed Redis endpoint in production. `RATE_LIMIT_REQUESTS` and `RATE_LIMIT_WINDOW_SECONDS` control a rolling fixed window. Health endpoints are excluded from limiting.

Set `OTLP_ENDPOINT` to an OpenTelemetry HTTP collector base URL, for example `https://collector.example.test`. HTTP, workflow, provider, answer-quality, latency, and token-counter telemetry is exported without request bodies, bearer tokens, customer IDs, or order data.

Set `OPENAI_INPUT_COST_USD_PER_M` and `OPENAI_OUTPUT_COST_USD_PER_M` to the provider's current per-million token rates if cost estimates are required. Keep these values deployment-specific because provider pricing changes.

### PostgreSQL backup

Create a timestamped SQL backup from the running Compose stack:

```powershell
.\scripts\backup-postgres.ps1
```

Backups are written to `backups/`. Test restoration regularly in a separate database before relying on this process.
