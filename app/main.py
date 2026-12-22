import hashlib
import json
import os
from datetime import datetime
from typing import Literal
from uuid import UUID, uuid4

from fastapi import FastAPI, Header, HTTPException, Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from psycopg.rows import dict_row
from pydantic import BaseModel, ConfigDict, Field

from app.database import connect
from app.observability import install
from llm.config import required_models
from llm.pipeline import ask as llm_ask
from ollama_client import models_ready
from retrieval.config import MODEL
from retrieval.store import load_index


def _check_api_key(x_api_key: str | None) -> None:
    """Raise 401 if the key is missing or wrong."""
    expected = os.environ.get("MINI_TRIAGE_API_KEY")
    if not x_api_key or x_api_key != expected:
        raise HTTPException(status_code=401, detail="Invalid or missing API key")


class HealthResponse(BaseModel):
    status: Literal["ok"] = "ok"


class TicketCreate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    summary: str = Field(min_length=1)
    description: str = Field(min_length=1)


app = FastAPI(title="Mini IT Triage")
install(app)


app.mount("/static", StaticFiles(directory="static"), name="static")


@app.get("/health")
def health() -> HealthResponse:
    return HealthResponse()


@app.post("/v1/tickets")
def create_ticket(
    ticket: TicketCreate,
    x_api_key: str | None = Header(None),
    idempotency_key: UUID = Header(...),
):
    _check_api_key(x_api_key)

    request_hash = hashlib.sha256(
        json.dumps(ticket.model_dump(), sort_keys=True).encode()
    ).hexdigest()

    with connect() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO tickets (id, idempotency_key, request_hash, summary, description)
                VALUES (%s, %s, %s, %s, %s)
                ON CONFLICT (idempotency_key) DO NOTHING
                RETURNING id
                """,
                (
                    uuid4(),
                    idempotency_key,
                    request_hash,
                    ticket.summary,
                    ticket.description,
                ),
            )
            row = cur.fetchone()

            if row:
                return JSONResponse(
                    status_code=201,
                    content={"id": str(row[0])},
                )

            cur.execute(
                "SELECT id, request_hash FROM tickets WHERE idempotency_key = %s",
                (idempotency_key,),
            )
            existing = cur.fetchone()
            if existing is None:
                raise HTTPException(
                    status_code=500, detail="Row vanished mid-transaction"
                )
            existing_id, existing_hash = existing

            if existing_hash != request_hash:
                raise HTTPException(
                    status_code=409,
                    detail="Idempotency key reused with a different payload",
                )

            return JSONResponse(
                status_code=200,
                content={"id": str(existing_id)},
            )


class TicketRead(BaseModel):
    id: UUID
    summary: str
    description: str
    status: Literal["open", "closed"]
    is_urgent: bool
    urgency_reason: str | None
    escalated_at: datetime | None


class Escalation(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    reason: str = Field(min_length=1, max_length=1000)


TICKET_FIELDS = (
    "id, summary, description, status, is_urgent, urgency_reason, escalated_at"
)


@app.get("/v1/tickets/{ticket_id}")
def get_ticket(ticket_id: UUID, x_api_key: str | None = Header(None)) -> TicketRead:
    _check_api_key(x_api_key)
    with connect(row_factory=dict_row) as conn:
        row = conn.execute(
            f"SELECT {TICKET_FIELDS} FROM tickets WHERE id = %s", (ticket_id,)
        ).fetchone()
    if row is None:
        raise HTTPException(404, "Ticket not found")
    return TicketRead(**row)


@app.post("/v1/tickets/{ticket_id}/urgent")
def mark_urgent(
    ticket_id: UUID, body: Escalation, x_api_key: str | None = Header(None)
) -> TicketRead:
    _check_api_key(x_api_key)
    with connect(row_factory=dict_row) as conn:
        # Hold the row lock until commit. Waiters re-check the committed state.
        row = conn.execute(
            f"SELECT {TICKET_FIELDS} FROM tickets WHERE id = %s FOR UPDATE",
            (ticket_id,),
        ).fetchone()
        if row is None:
            raise HTTPException(404, "Ticket not found")
        if row["status"] == "closed":
            raise HTTPException(409, "Closed tickets cannot be escalated")
        if row["is_urgent"]:
            if row["urgency_reason"] != body.reason:
                raise HTTPException(
                    409, "Ticket is already urgent for a different reason"
                )
            return TicketRead(**row)
        updated = conn.execute(
            f"""UPDATE tickets SET is_urgent = true, urgency_reason = %s,
                escalated_at = clock_timestamp() WHERE id = %s RETURNING {TICKET_FIELDS}""",
            (body.reason, ticket_id),
        ).fetchone()
        return TicketRead(**updated)


@app.get("/ready")
def ready(request: Request):
    if not os.getenv("MINI_TRIAGE_API_KEY"):
        request.state.failure = "configuration"
        raise HTTPException(503, "Service not ready")
    with connect() as conn:
        conn.execute(f"SELECT {TICKET_FIELDS} FROM tickets LIMIT 0")
    if not load_index():
        request.state.failure = "index"
        raise HTTPException(503, "Knowledge index unavailable")
    try:
        available = models_ready(set(required_models(MODEL)))
    except (KeyError, ValueError, TypeError, AttributeError):
        available = False
    if not available:
        request.state.failure = "models"
        raise HTTPException(503, "Required models unavailable")
    return {"status": "ready"}


class AskRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    question: str = Field(min_length=1)


class Citation(BaseModel):
    source_id: str
    chunk_index: int
    excerpt: str


class AskResponse(BaseModel):
    status: str
    steps: list[str] | None = None
    citations: list[Citation] | None = None
    reason: str | None = None


@app.post("/v1/ask")
def ask_endpoint(
    req: AskRequest, request: Request, x_api_key: str | None = Header(None)
) -> AskResponse:
    _check_api_key(x_api_key)
    result = llm_ask(req.question, diagnostics=request.state.diagnostics)

    if result["status"] == "insufficient_evidence":
        return AskResponse(status="insufficient_evidence", reason=result["reason"])

    return AskResponse(
        status="answered",
        steps=result["steps"],
        citations=[Citation(**c) for c in result["citations"]],
    )
