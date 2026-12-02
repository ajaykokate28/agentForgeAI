import logging
import time
from uuid import uuid4

from fastapi import FastAPI, Request, Response
from sqlalchemy import text
from starlette.middleware.base import RequestResponseEndpoint
from app.api.routes.support import router as support_router
from app.database.session import get_session_factory
from app.observability import configure_observability
from app.rate_limit import RateLimitMiddleware

logger = logging.getLogger("agentforge.http")
tracer = configure_observability()

app = FastAPI(
    title="AgentForge AI",
    description="Multi-Agent Customer Support System",
    version="1.0.0"
)

configure_observability()
app.add_middleware(RateLimitMiddleware)


@app.middleware("http")
async def log_request_metrics(
    request: Request,
    call_next: RequestResponseEndpoint,
) -> Response:
    request_id = str(uuid4())
    started_at = time.perf_counter()
    with tracer.start_as_current_span("http.request") as span:
        span.set_attribute("http.request.method", request.method)
        span.set_attribute("url.path", request.url.path)
        span.set_attribute("request.id", request_id)
        response = await call_next(request)
        duration_ms = round((time.perf_counter() - started_at) * 1000, 2)
        span.set_attribute("http.response.status_code", response.status_code)
        span.set_attribute("duration_ms", duration_ms)
    response.headers["X-Request-ID"] = request_id
    logger.info(
        "http_request_completed",
        extra={
            "request_id": request_id,
            "method": request.method,
            "path": request.url.path,
            "status_code": response.status_code,
            "duration_ms": duration_ms,
        },
    )
    return response


@app.get("/")
async def home():
    return {
        "application": "AgentForge AI",
        "message": "Welcome to the AgentForge AI API",
        "status": "running"
         }

@app.get("/health")
async def health_check():
    return {
        "status": "healthy"
    }


@app.get("/health/live")
async def liveness_check():
    return {"status": "alive"}


@app.get("/health/ready")
async def readiness_check():
    try:
        with get_session_factory()() as session:
            session.execute(text("SELECT 1"))
        return {"status": "ready"}
    except Exception:
        return Response(
            content='{"status":"not_ready"}',
            status_code=503,
            media_type="application/json",
        )

app.include_router(
    support_router,
    prefix="/api/v1/support",
    tags=["Customer Support"]
)    