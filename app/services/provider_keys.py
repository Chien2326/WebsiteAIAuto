"""Encrypted provider API key storage and ordered key resolution."""

import base64
import hashlib
import os

from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from psycopg_pool import ConnectionPool

from app.core import config


PROVIDERS = {
    "pollinations": ("Pollinations", "POLLINATIONS_API_KEY"),
    "gemini": ("Gemini", "GEMINI_API_KEY"),
    "openai": ("OpenAI", "OPENAI_API_KEY"),
    "agnes": ("Agnes AI", "AGNES_API_KEY"),
    "kie": ("Kie AI", "KIE_API_KEY"),
    "groq": ("Groq", "GROQ_API_KEY"),
    "cloudflare": ("Cloudflare Workers AI", "CLOUDFLARE_API_TOKEN"),
}
SLOTS = ("primary", "backup1", "backup2")
SLOT_LABELS = {"primary": "Key chính", "backup1": "Key dự phòng 1", "backup2": "Key dự phòng 2"}
_AAD = b"webai-auto-provider-key-v1"


def _cipher() -> AESGCM:
    key = hashlib.sha256(("provider-api-keys:" + config.PROVIDER_KEY_ENCRYPTION_SECRET).encode("utf-8")).digest()
    return AESGCM(key)


def _encrypt(value: str) -> str:
    nonce = os.urandom(12)
    encrypted = _cipher().encrypt(nonce, value.encode("utf-8"), _AAD)
    return base64.urlsafe_b64encode(nonce + encrypted).decode("ascii")


def _decrypt(value: str) -> str:
    raw = base64.urlsafe_b64decode(value.encode("ascii"))
    return _cipher().decrypt(raw[:12], raw[12:], _AAD).decode("utf-8")


def _environment_key(provider: str) -> str | None:
    return getattr(config, PROVIDERS[provider][1], None)


def _rows(pool: ConnectionPool, provider: str) -> dict[str, str]:
    with pool.connection() as connection:
        rows = connection.execute(
            "SELECT slot, encrypted_key FROM provider_api_keys WHERE provider = %s",
            (provider,),
        ).fetchall()
    return dict(rows)


def list_provider_keys(pool: ConnectionPool, provider: str) -> list[dict[str, object]]:
    stored = _rows(pool, provider)
    result = []
    for slot in SLOTS:
        secret = _decrypt(stored[slot]) if slot in stored else (
            _environment_key(provider) if slot == "primary" else None
        )
        result.append({
            "slot": slot,
            "label": SLOT_LABELS[slot],
            "configured": bool(secret),
            "source": "database" if slot in stored else ("environment" if secret else None),
            "masked": "••••••••" if secret else None,
        })
    return result


def resolve_provider_keys(pool: ConnectionPool, provider: str) -> list[str]:
    stored = _rows(pool, provider)
    if "primary" in stored:
        ordered = [_decrypt(stored[slot]) for slot in SLOTS if slot in stored]
    else:
        env_key = _environment_key(provider)
        ordered = ([env_key] if env_key else []) + [
            _decrypt(stored[slot]) for slot in SLOTS[1:] if slot in stored
        ]
    return list(dict.fromkeys(key for key in ordered if key))


def resolve_provider_key(pool: ConnectionPool, provider: str, slot: str) -> str | None:
    """Resolve one configured slot without returning it from an API route."""
    if provider not in PROVIDERS or slot not in SLOTS:
        return None
    stored = _rows(pool, provider)
    if slot in stored:
        return _decrypt(stored[slot])
    if slot == "primary":
        return _environment_key(provider)
    return None


def save_provider_key(pool: ConnectionPool, provider: str, slot: str, value: str) -> None:
    with pool.connection() as connection:
        connection.execute(
            """INSERT INTO provider_api_keys(provider,slot,encrypted_key)
               VALUES (%s,%s,%s)
               ON CONFLICT (provider,slot) DO UPDATE
               SET encrypted_key=EXCLUDED.encrypted_key, updated_at=CURRENT_TIMESTAMP""",
            (provider, slot, _encrypt(value)),
        )


def delete_provider_key(pool: ConnectionPool, provider: str, slot: str) -> None:
    with pool.connection() as connection:
        connection.execute(
            "DELETE FROM provider_api_keys WHERE provider=%s AND slot=%s",
            (provider, slot),
        )
