-- Preserve public URLs when an administrator changes an article slug.
CREATE TABLE post_slug_redirects (
    old_slug VARCHAR(120) PRIMARY KEY,
    post_id UUID NOT NULL REFERENCES posts(id) ON DELETE CASCADE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT post_slug_redirect_old_format CHECK (old_slug ~ '^[a-z0-9]([a-z0-9-]{0,118}[a-z0-9])?$')
);
