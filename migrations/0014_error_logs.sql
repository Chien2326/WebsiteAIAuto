ALTER TABLE ai_generations
    ADD COLUMN error_code VARCHAR(50),
    ADD COLUMN request_id VARCHAR(64);

CREATE TABLE error_logs (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    request_id VARCHAR(64) NOT NULL,
    user_id UUID REFERENCES users(id) ON DELETE SET NULL,
    generation_type VARCHAR(20),
    generation_id UUID REFERENCES ai_generations(id) ON DELETE SET NULL,
    error_code VARCHAR(50) NOT NULL,
    status_code INTEGER,
    real_message TEXT NOT NULL,
    stack_trace TEXT NOT NULL DEFAULT '',
    input_data JSONB NOT NULL DEFAULT '{}'::JSONB,
    CONSTRAINT error_logs_generation_type_valid CHECK (
        generation_type IS NULL OR generation_type IN ('image', 'video', 'website')
    ),
    CONSTRAINT error_logs_input_object CHECK (jsonb_typeof(input_data) = 'object')
);

CREATE INDEX idx_error_logs_created_at
    ON error_logs (created_at DESC);
CREATE INDEX idx_error_logs_generation
    ON error_logs (generation_id, created_at DESC);
