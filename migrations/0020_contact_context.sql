ALTER TABLE contact_messages
    ADD COLUMN user_id UUID REFERENCES users(id) ON DELETE SET NULL,
    ADD COLUMN generation_id UUID REFERENCES ai_generations(id) ON DELETE SET NULL,
    ADD COLUMN transaction_id UUID REFERENCES transactions(id) ON DELETE SET NULL;

CREATE INDEX idx_contact_messages_user_created
    ON contact_messages (user_id, created_at DESC)
    WHERE user_id IS NOT NULL;
