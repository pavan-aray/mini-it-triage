"""One allowlisted access event per request. No raw path, input or exception text."""

import json
import logging
from datetime import datetime, timezone
from time import perf_counter
from uuid import uuid4

import psycopg
import requests
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException

from retrieval.store import IndexUnavailable

logger = logging.getLogger("triage.requests")
logger.setLevel(logging.INFO)
logger.propagate = False
if not logger.handlers:
    logger.addHandler(logging.StreamHandler())

RAG_FIELDS = (
    "retrieved_chunks",
    "top_score",
    "score_lead",
    "answer_method",
    "answer_status",
    "citations_verified",
    "decision",
)


def failure(request, status, detail):
    return JSONResponse(
        status_code=status,
        content={
            "detail": detail,
            "request_id": request.state.request_id,
        },
    )


def install(app: FastAPI):
    @app.exception_handler(HTTPException)
    async def http_error(request: Request, exc: HTTPException):
        return failure(request, exc.status_code, exc.detail)

    @app.exception_handler(RequestValidationError)
    async def bad_input(request: Request, exc: RequestValidationError):
        return failure(request, 422, "Invalid request")

    @app.exception_handler(IndexUnavailable)
    async def index_error(request: Request, exc: IndexUnavailable):
        request.state.failure = "index"
        return failure(request, 503, "Knowledge index unavailable")

    @app.exception_handler(psycopg.Error)
    async def database_error(request: Request, exc: psycopg.Error):
        request.state.failure = "database"
        return failure(request, 503, "Database unavailable")

    @app.exception_handler(requests.RequestException)
    async def model_error(request: Request, exc: requests.RequestException):
        request.state.failure = "ollama"
        return failure(request, 503, "Ollama is unavailable")

    @app.middleware("http")
    async def trace(request: Request, call_next):
        start = perf_counter()
        request.state.request_id = str(uuid4())
        request.state.diagnostics = {}
        try:
            response = await call_next(request)
        except Exception as exc:
            request.state.failure = type(exc).__name__
            response = failure(request, 500, "Internal server error")
        response.headers["X-Request-ID"] = request.state.request_id
        event = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "request_id": request.state.request_id,
            "endpoint": getattr(request.scope.get("route"), "path", "unmatched"),
            "method": request.method,
            "status_code": response.status_code,
            "latency_ms": round((perf_counter() - start) * 1000, 2),
        }
        if hasattr(request.state, "failure"):
            event["failure"] = request.state.failure
        event.update(
            {
                k: request.state.diagnostics[k]
                for k in RAG_FIELDS
                if k in request.state.diagnostics
            }
        )
        logger.log(
            logging.ERROR if response.status_code >= 500 else logging.INFO,
            json.dumps(event),
        )
        return response
