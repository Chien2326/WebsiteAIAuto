-- Lets users remove items from their library. Generations are referenced by
-- the credit ledger, so they are hidden rather than deleted; their files are
-- removed from storage.
ALTER TABLE ai_generations ADD COLUMN hidden_at TIMESTAMPTZ;

CREATE INDEX idx_ai_generations_user_visible
    ON ai_generations (user_id, created_at DESC)
    WHERE hidden_at IS NULL;

-- Payment lookups: pending payments to expire, and a user's payment history.
CREATE INDEX idx_transactions_pending_created
    ON transactions (created_at)
    WHERE status = 'pending';

-- Admin follow-up on contact messages.
ALTER TABLE contact_messages ADD COLUMN handled_at TIMESTAMPTZ;
