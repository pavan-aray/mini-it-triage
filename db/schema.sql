CREATE TABLE IF NOT EXISTS tickets (
    id UUID PRIMARY KEY,
    idempotency_key UUID NOT NULL UNIQUE,
    request_hash TEXT NOT NULL,
    summary TEXT NOT NULL,
    description TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);
