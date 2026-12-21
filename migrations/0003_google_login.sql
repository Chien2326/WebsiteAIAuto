-- Generic linked-account storage used by account export and deletion.
CREATE TABLE user_identities (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    provider VARCHAR(30) NOT NULL,
    provider_user_id VARCHAR(255) NOT NULL,
    email VARCHAR(255),
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    last_login_at TIMESTAMPTZ,
    CONSTRAINT user_identities_provider_subject_unique UNIQUE (provider, provider_user_id),
    CONSTRAINT user_identities_one_per_provider UNIQUE (user_id, provider),
    CONSTRAINT user_identities_provider_not_blank CHECK (btrim(provider) <> '')
);
