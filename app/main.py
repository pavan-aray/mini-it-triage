from typing import Literal

from fastapi import FastAPI, HTTPException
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

def create_ticket(ticket: TicketCreate):
    raise HTTPException(status_code = 501, detail = "Ticket storage pending")