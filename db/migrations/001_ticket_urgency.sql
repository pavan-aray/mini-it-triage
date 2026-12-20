-- Safe for pre-escalation databases and repeat application on the current schema.
BEGIN;
ALTER TABLE tickets
    ADD COLUMN IF NOT EXISTS status TEXT NOT NULL DEFAULT 'open' CHECK (status IN ('open', 'closed')),
    ADD COLUMN IF NOT EXISTS is_urgent BOOLEAN NOT NULL DEFAULT false,
    ADD COLUMN IF NOT EXISTS escalated_at TIMESTAMPTZ,
    ADD COLUMN IF NOT EXISTS urgency_reason TEXT;

DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint
        WHERE conrelid = 'tickets'::regclass AND conname = 'valid_escalation'
    ) THEN
        ALTER TABLE tickets ADD CONSTRAINT valid_escalation CHECK (
            (NOT is_urgent AND urgency_reason IS NULL AND escalated_at IS NULL)
            OR (is_urgent AND urgency_reason IS NOT NULL AND btrim(urgency_reason) <> ''
                AND escalated_at IS NOT NULL)
        );
    END IF;
END $$;
COMMIT;
