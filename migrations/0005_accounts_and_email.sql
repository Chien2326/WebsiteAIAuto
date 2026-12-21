-- Account security: revocable sessions and one-time email tokens.

-- Sessions remember the version they were created with; bumping it (password
-- change/reset, "sign out everywhere", account takeover protection) signs out
-- every existing session at once.
ALTER TABLE users ADD COLUMN session_version INTEGER NOT NULL DEFAULT 0;

-- One-time links sent by email. Only a SHA-256 hash of the token is stored,
-- so a database leak does not reveal usable links.
CREATE TABLE user_tokens (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    purpose VARCHAR(20) NOT NULL,
    token_hash CHAR(64) NOT NULL,
    -- The address the link was sent to; a verification link only counts
    -- while the account still has this email.
    email VARCHAR(255) NOT NULL,
    expires_at TIMESTAMPTZ NOT NULL,
    used_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT user_tokens_hash_unique UNIQUE (token_hash),
    CONSTRAINT user_tokens_purpose_valid CHECK (purpose IN ('verify_email', 'reset_password'))
);

CREATE INDEX idx_user_tokens_user_purpose
    ON user_tokens (user_id, purpose)
    WHERE used_at IS NULL;
