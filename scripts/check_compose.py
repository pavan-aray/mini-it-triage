"""Check persistence in a disposable Compose project. Run from the repository root."""

import argparse
import json
import os
import secrets
import subprocess
from urllib.request import Request, urlopen
from uuid import uuid4


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--with-template",
        action="store_true",
        help="Exercise the Node.js integration demo",
    )
    args = parser.parse_args()
    project = "triage-check-" + uuid4().hex[:12]
    env = dict(
        os.environ,
        MINI_TRIAGE_API_KEY=secrets.token_hex(24),
        POSTGRES_PASSWORD=secrets.token_hex(24),
        TRIAGE_PORT="0",
    )

    def compose(*args, output=False):
        return subprocess.run(
            [
                "docker",
                "compose",
                "-f",
                "compose.yaml",
                "--project-name",
                project,
                *args,
            ],
            env=env,
            check=True,
            text=True,
            stdout=subprocess.PIPE if output else None,
        ).stdout

    def api_url():
        address = compose("port", "api", "8000", output=True).strip()
        if not address.startswith("127.0.0.1:"):
            raise RuntimeError("Expected a loopback port")
        return "http://" + address

    def ticket(path="", payload=None):
        req = Request(
            api_url() + "/v1/tickets" + path,
            data=json.dumps(payload).encode() if payload is not None else None,
            headers={
                "Content-Type": "application/json",
                "X-API-Key": env["MINI_TRIAGE_API_KEY"],
                "Idempotency-Key": key,
            },
        )
        with urlopen(req, timeout=15) as response:
            return response.status, json.load(response)

    key = str(uuid4())
    body = {"summary": "Persistence check", "description": "Synthetic ticket"}
    try:
        compose("up", "-d", "--build", "--wait", "--wait-timeout", "120")
        status, created = ticket(payload=body)
        assert status == 201
        path = "/" + created["id"]
        _, urgent = ticket(path + "/urgent", {"reason": "Demo meeting"})
        assert urgent["is_urgent"] and urgent["escalated_at"]
        compose(
            "exec",
            "-T",
            "api",
            "python",
            "-c",
            "from pathlib import Path; Path('/var/lib/triage/check').touch()",
        )
        compose("up", "-d", "--force-recreate", "--wait", "--wait-timeout", "120")
        assert ticket(path) == (200, urgent)
        assert ticket(payload=body) == (200, created)
        compose(
            "exec",
            "-T",
            "api",
            "python",
            "-c",
            "from pathlib import Path; from retrieval.store import load_index; assert Path('/var/lib/triage/check').exists() and load_index()",
        )
        print("Ticket, escalation, replay and index volume survived recreation.")
        if args.with_template:
            base = api_url()
            for asset in (
                "slack.html",
                "slack.css",
                "slack.mjs",
                "slack-commands.mjs",
                "triage.mjs",
            ):
                with urlopen(f"{base}/static/{asset}", timeout=5) as response:
                    assert response.status == 200
                    if asset.endswith(".mjs"):
                        assert "javascript" in response.headers["Content-Type"]
            subprocess.run(
                ["node", "integrations/template/demo.mjs"],
                env=dict(env, TRIAGE_BASE_URL=base, TRIAGE_NAMESPACE=project),
                check=True,
                timeout=60,
            )
    finally:
        compose("down", "--volumes", "--remove-orphans", "--rmi", "local")


if __name__ == "__main__":
    main()
