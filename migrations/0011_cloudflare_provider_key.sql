ALTER TABLE provider_api_keys
    DROP CONSTRAINT provider_api_keys_provider_valid;

ALTER TABLE provider_api_keys
    ADD CONSTRAINT provider_api_keys_provider_valid
    CHECK (provider IN ('pollinations','gemini','openai','agnes','kie','groq','cloudflare'));
