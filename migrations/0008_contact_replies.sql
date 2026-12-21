ALTER TABLE contact_messages
    ADD COLUMN reply_message TEXT,
    ADD COLUMN replied_at TIMESTAMPTZ,
    ADD COLUMN replied_by UUID REFERENCES users(id) ON DELETE SET NULL;
