from typing import Literal

from fastapi import FastAPI
from pydantic import BaseModel


class HealthResponse(BaseModel):
    status: Literal["ok"] = "ok"


app = FastAPI(title="Mini IT Triage")


@app.get("/health")
def health() -> HealthResponse:
    return HealthResponse()
