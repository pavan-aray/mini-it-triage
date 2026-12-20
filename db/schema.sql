CREATE TABLE IF NOT EXISTS tickets (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    idempotency_key UUID UNIQUE NOT NULL,
    request_hash TEXT NOT NULL,
    summary TEXT NOT NULL,
    description TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    status TEXT NOT NULL DEFAULT 'open' CHECK (status IN ('open', 'closed')),
    is_urgent BOOLEAN NOT NULL DEFAULT false,
    escalated_at TIMESTAMPTZ,
    urgency_reason TEXT,
    CONSTRAINT valid_escalation CHECK (
        (NOT is_urgent AND urgency_reason IS NULL AND escalated_at IS NULL)
        OR (is_urgent AND urgency_reason IS NOT NULL AND btrim(urgency_reason) <> ''
            AND escalated_at IS NOT NULL)
    )
);
