-- Dedicated one-time password reset tokens. Existing reset tokens are migrated
-- from user_tokens without exposing their raw values.
CREATE TABLE password_reset_tokens (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    token_hash CHAR(64) NOT NULL UNIQUE,
    email VARCHAR(255) NOT NULL,
    expires_at TIMESTAMPTZ NOT NULL,
    used_at TIMESTAMPTZ,
    attempts INTEGER NOT NULL DEFAULT 0,
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT password_reset_tokens_hash_not_blank CHECK (btrim(token_hash) <> ''),
    CONSTRAINT password_reset_tokens_expiry_valid CHECK (expires_at > created_at),
    CONSTRAINT password_reset_tokens_attempts_nonnegative CHECK (attempts >= 0)
);

INSERT INTO password_reset_tokens (
    user_id, token_hash, email, expires_at, used_at, attempts, created_at
)
SELECT user_id, token_hash, email, expires_at, used_at, attempts, created_at
FROM user_tokens
WHERE purpose = 'reset_password';

CREATE INDEX idx_password_reset_tokens_user_active
    ON password_reset_tokens (user_id, created_at DESC)
    WHERE used_at IS NULL;
