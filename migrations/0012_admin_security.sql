-- Admin security: explicit account status, credit audit fields, and immutable
-- administration audit logs. Existing columns are retained for compatibility.

ALTER TABLE users
    ADD COLUMN status VARCHAR(10) NOT NULL DEFAULT 'ACTIVE',
    ADD COLUMN banned_reason VARCHAR(300),
    ADD COLUMN banned_at TIMESTAMPTZ;

ALTER TABLE users
    ADD CONSTRAINT users_status_valid CHECK (status IN ('ACTIVE', 'BANNED')),
    ADD CONSTRAINT users_banned_reason_required
        CHECK ((status = 'BANNED' AND banned_reason IS NOT NULL)
            OR (status = 'ACTIVE' AND banned_reason IS NULL)),
    ADD CONSTRAINT users_banned_at_matches_status
        CHECK ((status = 'BANNED' AND banned_at IS NOT NULL)
            OR (status = 'ACTIVE' AND banned_at IS NULL));

UPDATE users
SET status = 'BANNED',
    banned_reason = 'Được chuyển từ trạng thái khóa hiện có',
    banned_at = CURRENT_TIMESTAMP
WHERE is_active = FALSE AND deleted_at IS NULL;

CREATE INDEX idx_users_status ON users (status);

ALTER TABLE credit_transactions
    ADD COLUMN admin_id UUID REFERENCES users(id) ON DELETE SET NULL,
    ADD COLUMN balance_before INTEGER,
    ADD COLUMN balance_after INTEGER,
    ADD COLUMN reason TEXT;

ALTER TABLE credit_transactions
    ADD CONSTRAINT credit_transactions_balance_before_nonnegative
        CHECK (balance_before IS NULL OR balance_before >= 0),
    ADD CONSTRAINT credit_transactions_balance_after_nonnegative
        CHECK (balance_after IS NULL OR balance_after >= 0);

CREATE INDEX idx_credit_transactions_admin_created
    ON credit_transactions (admin_id, created_at DESC);

CREATE TABLE audit_logs (
    id BIGSERIAL PRIMARY KEY,
    actor_id UUID REFERENCES users(id) ON DELETE SET NULL,
    action VARCHAR(100) NOT NULL,
    target_user_id UUID REFERENCES users(id) ON DELETE SET NULL,
    metadata JSONB NOT NULL DEFAULT '{}'::JSONB,
    ip INET,
    user_agent TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT audit_logs_metadata_object CHECK (jsonb_typeof(metadata) = 'object')
);

CREATE INDEX idx_audit_logs_target_created
    ON audit_logs (target_user_id, created_at DESC);
CREATE INDEX idx_audit_logs_actor_created
    ON audit_logs (actor_id, created_at DESC);
