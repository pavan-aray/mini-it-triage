from typing import Literal
import os
from uuid import UUID
from fastapi import FastAPI, HTTPException, Header
from pydantic import BaseModel, Field, ConfigDict


class HealthResponse(BaseModel):
    status: Literal["ok"] = "ok"


class TicketCreate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    summary: str = Field(min_length=1)
    description: str = Field(min_length=1)


app = FastAPI(title="Mini IT Triage")


@app.get("/health")
def health() -> HealthResponse:
    return HealthResponse()


@app.post("/v1/tickets")

def create_ticket(ticket: TicketCreate,
                  x_api_key: str | None = Header(None),
                  idempotency_key: UUID = Header(...),):

    expected_key = os.environ.get("MINI_TRIAGE_API_KEY")

    if not x_api_key or x_api_key != expected_key:
        raise HTTPException(status_code=401, detail="Invalid or missing API key")
    
    raise HTTPException(status_code = 501, detail = "Ticket storage pending")