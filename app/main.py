from typing import Literal
import hashlib
import json
import os
from uuid import UUID, uuid4

import psycopg
import requests
from fastapi import FastAPI, Header, HTTPException
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field, ConfigDict
from llm.pipeline import ask as llm_ask
from dotenv import load_dotenv

load_dotenv()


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

from fastapi.staticfiles import StaticFiles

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
    expected_key = os.environ.get("MINI_TRIAGE_API_KEY")
    if not x_api_key or x_api_key != expected_key:
        raise HTTPException(status_code=401, detail="Invalid or missing API key")

    request_hash = hashlib.sha256(
        json.dumps(ticket.model_dump(), sort_keys=True).encode()
    ).hexdigest()

    database_url = os.environ["DATABASE_URL"]

    with psycopg.connect(database_url) as conn:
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


@app.get("/v1/tickets/{ticket_id}")
def get_ticket(
    ticket_id: UUID,
    x_api_key: str | None = Header(None),
) -> TicketRead:
    expected_key = os.environ.get("MINI_TRIAGE_API_KEY")
    if not x_api_key or x_api_key != expected_key:
        raise HTTPException(status_code=401, detail="Invalid or missing API key")

    database_url = os.environ["DATABASE_URL"]

    with psycopg.connect(database_url) as conn:
        row = conn.execute(
            "SELECT id, summary, description FROM tickets WHERE id = %s",
            (ticket_id,),
        ).fetchone()

    if row is None:
        raise HTTPException(status_code=404, detail="Ticket not found")

    return TicketRead(id=row[0], summary=row[1], description=row[2])


class AskRequest(BaseModel):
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
def ask_endpoint(req: AskRequest, x_api_key: str | None = Header(None)) -> AskResponse:
    _check_api_key(x_api_key)
    try:
        result = llm_ask(req.question)
    except requests.RequestException as exc:
        raise HTTPException(503, "Ollama is unavailable") from exc

    if result["status"] == "insufficient_evidence":
        return AskResponse(status="insufficient_evidence", reason=result["reason"])

    return AskResponse(
        status="answered",
        steps=result["steps"],
        citations=[Citation(**c) for c in result["citations"]],
    )
