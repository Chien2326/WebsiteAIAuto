-- Store a keyed digest only; never retain a readable email for signup-credit claims.
CREATE TABLE signup_credit_claims (
    email_digest BYTEA PRIMARY KEY,
    claimed_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT signup_credit_claims_digest_length CHECK (octet_length(email_digest) = 32)
);
