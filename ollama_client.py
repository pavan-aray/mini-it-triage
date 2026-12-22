"""Shared HTTP policy for the local embedding, chat and readiness requests."""

import os
from time import sleep

import requests
from dotenv import load_dotenv

load_dotenv()
BASE_URL = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434").rstrip("/")
TRANSIENT = {429, 502, 503, 504}


def post(path: str, payload: dict, read_timeout: float) -> dict:
    for attempt in range(2):
        try:
            response = requests.post(
                BASE_URL + path, json=payload, timeout=(3, read_timeout)
            )
            response.raise_for_status()
        except requests.HTTPError as exc:
            if (
                attempt
                or exc.response is None
                or exc.response.status_code not in TRANSIENT
            ):
                raise
        except (requests.ConnectionError, requests.Timeout):
            if attempt:
                raise
        else:
            data = response.json()
            if not isinstance(data, dict) or "error" in data:
                raise requests.RequestException("Invalid Ollama response")
            return data
        sleep(0.15)


def models_ready(required: set[str]) -> bool:
    response = requests.get(BASE_URL + "/api/tags", timeout=(2, 3))
    response.raise_for_status()
    installed = {
        item["name"].removesuffix(":latest") for item in response.json()["models"]
    }
    return required <= installed
