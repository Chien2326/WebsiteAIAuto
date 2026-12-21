ALTER TABLE websites
    ADD COLUMN admin_unpublished_at TIMESTAMPTZ,
    ADD COLUMN admin_unpublished_by UUID REFERENCES users(id) ON DELETE SET NULL,
    ADD COLUMN admin_unpublish_reason TEXT;

ALTER TABLE websites
    ADD CONSTRAINT websites_admin_unpublish_metadata_complete CHECK (
        (admin_unpublished_at IS NULL AND admin_unpublished_by IS NULL AND admin_unpublish_reason IS NULL)
        OR
        (admin_unpublished_at IS NOT NULL AND admin_unpublish_reason IS NOT NULL)
    );
