# Build log

Record the command, expected result, and observed result for each milestone. If a check fails, capture the failure, the change, and the rerun that verifies the fix. Keep evidence free of account details, tokens, and real IT support data.

## 01. Initialize the repository

Defined the intended API behaviors, set the synthetic data boundary, and added ignore rules before adding application configuration.

- Reproduce with `git status --short --branch` and `git log -1 --oneline` after the initial commit. Expected a committed `main` branch with a clean working tree.
- The workspace shell initially failed with Windows error `1920` before starting PowerShell. A workspace command with elevated sandbox execution started successfully, and Git pushed `main` to the private personal repository. No repository files were affected by the failed launches.

## 02. Serve a health response

- Reproduce with `python -m pip install -r requirements-dev.txt` and `python -m pytest -q` in a Python 3.12 environment. Expect one passing test asserting HTTP `200` and `{"status":"ok"}`.
- The first test passed and emitted a Starlette warning about legacy `httpx` support. The development requirements now use `httpx2`, the supported TestClient dependency. [Starlette TestClient documentation](https://starlette.dev/testclient/)
- A live loopback smoke check started Uvicorn, made an ordinary HTTP request to `GET /health`, and received `200` with `{"status":"ok"}`. The smoke check shut down the server after the request.
