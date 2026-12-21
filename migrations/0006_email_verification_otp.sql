-- Limit guesses against short email verification codes.
ALTER TABLE user_tokens
    ADD COLUMN attempts INTEGER NOT NULL DEFAULT 0;

-- Short OTPs can coincide across users, so token hashes must not be globally unique.
ALTER TABLE user_tokens DROP CONSTRAINT user_tokens_hash_unique;
CREATE INDEX idx_user_tokens_hash_purpose ON user_tokens (token_hash, purpose);
