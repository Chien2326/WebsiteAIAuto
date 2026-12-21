CREATE TABLE provider_api_keys (
    provider VARCHAR(30) NOT NULL,
    slot VARCHAR(20) NOT NULL,
    encrypted_key TEXT NOT NULL,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (provider, slot),
    CONSTRAINT provider_api_keys_provider_valid
        CHECK (provider IN ('pollinations','gemini','openai','agnes','kie','groq')),
    CONSTRAINT provider_api_keys_slot_valid
        CHECK (slot IN ('primary','backup1','backup2'))
);
