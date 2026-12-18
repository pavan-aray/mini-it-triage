from typing import Literal
import hashlib
import json
import os
from uuid import UUID

import psycopg
from fastapi import FastAPI, Header, HTTPException
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field, ConfigDict


class HealthResponse(BaseModel):
    status: Literal["ok"] = "ok"


class TicketCreate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    summary: str = Field(min_length=1)
    description: str = Field(min_length=1)


app = FastAPI(title="Mini IT Triage")
DATABASE_URL = os.environ["DATABASE_URL"]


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

    payload_hash = hashlib.sha256(
        json.dumps(ticket.model_dump(), sort_keys=True).encode()
    ).hexdigest()

    with psycopg.connect(DATABASE_URL) as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO tickets (idempotency_key, summary, description, payload_hash)
                VALUES (%s, %s, %s, %s)
                ON CONFLICT (idempotency_key) DO NOTHING
                RETURNING id
                """,
                (idempotency_key, ticket.summary, ticket.description, payload_hash),
            )
            row = cur.fetchone()

            if row:
                return JSONResponse(
                    status_code=201,
                    content={"id": str(row[0])},
                )

            # Row already exists — compare hashes
            cur.execute(
                "SELECT id, payload_hash FROM tickets WHERE idempotency_key = %s",
                (idempotency_key,),
            )
            existing = cur.fetchone()
            if existing is None:
                raise HTTPException(status_code=500, detail="Row vanished mid-transaction")
            existing_id, existing_hash = existing

            if existing_hash != payload_hash:
                raise HTTPException(
                    status_code=409,
                    detail="Idempotency key reused with a different payload",
                )

            return JSONResponse(
                status_code=200,
                content={"id": str(existing_id)},
            )   