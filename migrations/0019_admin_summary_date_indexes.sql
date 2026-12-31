CREATE INDEX idx_ai_generations_created_at
    ON ai_generations (created_at);

CREATE INDEX idx_transactions_success_updated_at
    ON transactions (updated_at)
    WHERE status = 'succeeded' AND gateway <> 'mock';
