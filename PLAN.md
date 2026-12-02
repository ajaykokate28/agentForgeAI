# AgentForge AI Implementation Plan

## Goal

Build a reliable customer-support application in which a user can ask a question, the workflow routes it to the right specialist, and the answer is based on authorized business data or company policies. Refunds must pause for human approval before any action is taken.

## Current status

- FastAPI endpoints, Pydantic schemas, an OpenAI client, a basic LangGraph workflow, and in-memory sample tools exist.
- The support API now invokes a conditional LangGraph workflow with supervisor routing and a read-only order lookup.
- Customer, order, and payment records now use SQLAlchemy models, migrations, and database-backed tools.
- Policy documents can now be chunked, embedded, stored in pgvector, retrieved by similarity, and cited in graph responses.
- Eligible refund requests now pause in a PostgreSQL-backed LangGraph checkpoint for an authorized decision.
- Support and approval endpoints now verify RS256 bearer tokens and enforce customer/approver roles.
- Customer ownership is derived from the verified token rather than accepted from request data.
- Provider/database calls have bounded timeouts/retries, graph execution has a recursion limit, and HTTP requests emit correlation IDs and latency/status log fields.
- Distributed rate limiting, full tracing/cost evaluation, a real payment-provider refund action, UI, and deployment remain.
- The API contract and tests are aligned; run the suite for the current test count.

## Work plan

### 1. Stabilize the API and test baseline — Complete

- Use authenticated identity plus `message` as the support request contract and return all required response fields.
- Update tests to use the current tool interfaces and verify API validation and success behavior.
- Align deterministic intent classification with the supported intent names.
- Fix payment lookup to find records by their associated order ID.

**Done when:** API success and validation behavior are covered by passing tests, and all tests collect successfully.

### 2. Connect the API to a basic LangGraph workflow — Complete

- Invoke the graph from the support endpoint and pass a typed state.
- Add an optional, validated order ID to the support request.
- Add a supervisor with conditional routing and a read-only order-lookup specialist.
- Return clear responses for found orders, unknown order IDs, and requests that omit the order ID.

**Done when:** An API request reaches the graph, routes to the order specialist, and returns a tested result without requiring live customer data.

### 3. Add persistent business data — Complete

- Add PostgreSQL configuration, SQLAlchemy models, Alembic migrations, and a session factory.
- Move customer, order, and payment lookups out of in-memory dictionaries.
- Scope order and payment queries to the requested customer; hide records belonging to another customer.
- Keep tools narrow and read-only; customer data is now scoped to the verified identity.
- Add an empty-database-only demo seed command and isolated SQLite-backed integration tests.

**Done when:** Integration tests verify database-backed lookups, missing records, and denied cross-customer order/payment access.

For local setup, copy `.env.example` to `.env`, configure `DATABASE_URL`, run `python -m alembic upgrade head`, then optionally run `python -m app.database.seed` against an empty database.

### 4. Add policy retrieval (RAG) — Complete

- Add version-controlled refund and order-status policy documents.
- Load Markdown documents and split them into chunks of up to 1,000 characters with 150-character overlap.
- Generate 1,536-dimensional embeddings, store them in pgvector, and retrieve the top four passages above the relevance threshold.
- Route policy questions through retrieval and generate answers only from retrieved passages, with source references.
- Test chunking, ranked and irrelevant retrieval, empty-context behavior, API routing, and citations.

**Done when:** Policy questions return relevant answers with citations, and unsupported answers do not invent policy details.

Run `python -m app.rag.ingest` after configuring `OPENAI_API_KEY` and applying the migrations. The PostgreSQL server must have pgvector installed; the migration enables the extension.

### 5. Add refund preparation and human approval — Complete

- Keep eligibility checks deterministic and test boundaries such as delivery status and refund windows.
- Add a refund specialist that prepares an eligible request but does not issue a payment.
- Pause eligible requests with a LangGraph interrupt and durable PostgreSQL checkpoint.
- Resume with an explicit approve/reject decision through the approval endpoint.
- Require an authorized human decision; fail closed if authentication or role checks fail.
- Recheck deterministic eligibility after approval before recording the decision.
- Ensure rejected, unapproved, or no-longer-eligible requests do not trigger a refund action.

**Done when:** Tests prove eligible requests pause, authorized decisions resume, rejected/unauthorized decisions do not resume, and eligibility changes invalidate a pending approval.

The shared approval token was an interim Phase 5 control and has been replaced by staff-role JWT authorization. A payment-provider integration is not configured, so approval records consent but does not move money.

### 6. Improve reliability, security, and observability — Complete

- [x] Verify RS256 bearer tokens, issuer, audience, expiry, subject, and role; require customer identity claims for support requests and approver role for refund decisions.
- [x] Bound OpenAI calls to 30 seconds with at most two SDK retries; bound database connection/pool waits and retry transient read connection errors at most three times.
- [x] Limit graph recursion to 12 steps and reject request fields not defined by the support contract.
- [x] Emit request IDs and structured HTTP status/latency fields without logging message bodies or customer data.
- [x] Add Redis-backed rate limiting for shared/multi-worker deployments, with bounded in-memory fallback for local single-process use.
- [x] Add privacy-safe OpenTelemetry traces and counters/histograms for HTTP/workflow/provider outcomes, answer quality, provider tokens, and latency.
- [x] Test role authorization, expired/invalid credentials, database retries, and request-log metadata.

Configure `AUTH_JWT_PUBLIC_KEY`, `AUTH_JWT_ISSUER`, and `AUTH_JWT_AUDIENCE` with values from a trusted identity provider. The service only verifies RS256 tokens; it does not mint tokens. Customer tokens must contain `role: "customer"` and a positive `customer_id` claim. Refund staff tokens must contain `role: "refund_approver"`. Keep the signing private key at the identity provider; configure only its public key here.

**Done when:** Failures are visible and safely handled, and representative workflow runs can be traced and evaluated.

### 7. Add a user interface and deployment — Complete

- [x] Add a Streamlit interface for bearer-authenticated customer questions and refund decisions.
- [x] Containerize the API, UI, PostgreSQL/pgvector database, and migration step with Docker Compose.
- [x] Add liveness/readiness endpoints, environment-based configuration, CI test execution, and setup documentation.
- [x] Document PostgreSQL backup procedure and add a timestamped Docker backup script.
- [x] Keep PostgreSQL and application containers out of direct host exposure except their documented local UI/API ports, and run containers as non-root with read-only filesystems.
- [ ] Provisioning managed cloud backups, ingress, TLS, and live production pgvector ingestion must be performed in the target deployment account.
- [ ] Docker smoke testing is added to CI; it could not run on this host because Docker was unavailable locally.

**Done when:** The application can be started reproducibly, deployed, monitored, and tested through its UI and API.

## Suggested sequence

Complete the phases in order. Keep the first milestone small: stabilize the API, connect one read-only tool through LangGraph, and test it. Add database persistence and policy retrieval next; build the refund approval workflow only after checkpointing and authorization are in place.

## Overall definition of done

- Users can submit questions through the API or UI.
- The graph routes requests to the appropriate specialist.
- Policy answers cite retrieved company content.
- Business-data tools return only records the authenticated user may access.
- Refund actions require explicit human approval and resumable workflow state.
- Tests and traces explain the workflow outcome and cover expected failure paths.
