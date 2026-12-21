"""Persistent model toggles and recent, non-billable provider health data."""

from datetime import datetime, timezone

from psycopg_pool import ConnectionPool

from app.core.ai_models import MODELS_BY_TYPE


def _setting_key(generation_type: str, model_id: str) -> str:
    return f"model.{generation_type}.{model_id.replace('/', '-')}.enabled"


def model_states(pool: ConnectionPool, generation_type: str) -> dict[str, bool]:
    options = MODELS_BY_TYPE.get(generation_type, ())
    keys = {_setting_key(generation_type, model.id): model.id for model in options}
    if not keys:
        return {}
    with pool.connection() as connection:
        rows = connection.execute(
            "SELECT key, value FROM system_settings WHERE key = ANY(%s)", (list(keys),)
        ).fetchall()
    stored = {keys[row[0]]: row[1].strip().lower() == "true" for row in rows}
    return {model.id: stored.get(model.id, True) for model in options}


def all_model_states(pool: ConnectionPool) -> dict[str, dict[str, bool]]:
    return {generation_type: model_states(pool, generation_type) for generation_type in MODELS_BY_TYPE}


def model_enabled(pool: ConnectionPool, generation_type: str, model_id: str) -> bool:
    return model_states(pool, generation_type).get(model_id, False)


def set_model_enabled(pool: ConnectionPool, generation_type: str, model_id: str, enabled: bool) -> None:
    if model_id not in {model.id for model in MODELS_BY_TYPE.get(generation_type, ())}:
        raise ValueError("Unknown model")
    from app.services.admin import save_setting

    save_setting(
        pool,
        _setting_key(generation_type, model_id),
        "true" if enabled else "false",
        f"Model {generation_type}/{model_id}: {'enabled' if enabled else 'disabled'}.",
    )


def video_model_states(pool: ConnectionPool) -> dict[str, bool]:
    return model_states(pool, "video")


def video_model_enabled(pool: ConnectionPool, model_id: str) -> bool:
    return model_enabled(pool, "video", model_id)


def set_video_model_enabled(pool: ConnectionPool, model_id: str, enabled: bool) -> None:
    set_model_enabled(pool, "video", model_id, enabled)


def model_usage_7d(pool: ConnectionPool) -> dict[str, dict[str, object]]:
    from app.services.generations import public_generation_error

    with pool.connection() as connection:
        rows = connection.execute(
            """SELECT g.type, COALESCE(NULLIF(g.settings->>'model', ''), m.model_key),
                      count(*) FILTER (WHERE g.status='completed'), count(*),
                      latest.created_at, latest.error_code, latest.error_message
               FROM ai_generations g
               LEFT JOIN ai_models m ON m.id=g.model_id
               LEFT JOIN LATERAL (
                   SELECT g2.created_at, g2.error_code, g2.error_message
                   FROM ai_generations g2
                   LEFT JOIN ai_models m2 ON m2.id=g2.model_id
                   WHERE g2.type=g.type
                     AND COALESCE(NULLIF(g2.settings->>'model', ''), m2.model_key)
                         = COALESCE(NULLIF(g.settings->>'model', ''), m.model_key)
                     AND g2.status='failed' AND g2.created_at >= CURRENT_TIMESTAMP - interval '7 days'
                   ORDER BY g2.created_at DESC LIMIT 1
               ) latest ON true
               WHERE g.created_at >= CURRENT_TIMESTAMP - interval '7 days'
               GROUP BY g.type, COALESCE(NULLIF(g.settings->>'model', ''), m.model_key),
                        latest.created_at, latest.error_code, latest.error_message"""
        ).fetchall()
    return {
        f"{row[0]}:{row[1]}": {
            "completed": row[2], "total": row[3],
            "latest_error_at": row[4].isoformat() if row[4] else None,
            "latest_error": public_generation_error(row[5], row[6]) if row[4] else None,
        }
        for row in rows if row[1]
    }


def provider_statuses(pool: ConnectionPool) -> dict[str, dict[str, object]]:
    from app.services import provider_keys
    from app.services.generations import public_generation_error

    with pool.connection() as connection:
        rows = connection.execute(
            """SELECT DISTINCT ON (provider) provider, status, error_code, error_message, created_at
               FROM (
                   SELECT COALESCE(NULLIF(g.settings->>'provider', ''), NULLIF(g.settings->>'renderer', ''), m.provider) AS provider,
                          g.status, g.error_code, g.error_message, g.created_at
                   FROM ai_generations g LEFT JOIN ai_models m ON m.id=g.model_id
                   WHERE g.status IN ('completed', 'failed')
                     AND g.created_at >= CURRENT_TIMESTAMP - interval '7 days'
               ) recent
               ORDER BY provider, created_at DESC"""
        ).fetchall()
        checked_rows = connection.execute(
            "SELECT key, value FROM system_settings WHERE key LIKE 'provider.health.%'"
        ).fetchall()
    recent = {row[0]: row for row in rows if row[0]}
    health_values = {key: value for key, value in checked_rows}
    result: dict[str, dict[str, object]] = {}
    for provider, (name, _) in provider_keys.PROVIDERS.items():
        configured = bool(provider_keys.resolve_provider_keys(pool, provider))
        latest = recent.get(provider)
        if not configured:
            state = "missing"
        elif health_values.get(f"provider.health.{provider}.state"):
            state = health_values[f"provider.health.{provider}.state"]
        elif latest is None:
            state = "unchecked"
        else:
            state = "healthy" if latest[1] == "completed" else "error"
        result[provider] = {
            "name": name,
            "configured": configured,
            "state": state,
            "checked_at": health_values.get(f"provider.health.{provider}.checked_at") or (latest[4].isoformat() if latest else None),
            "latest_error": public_generation_error(latest[2], latest[3]) if latest and latest[1] == "failed" else None,
        }
    return result


def provider_key_check_statuses(pool: ConnectionPool, provider: str) -> dict[str, dict[str, object]]:
    prefix = f"provider.health.{provider}."
    with pool.connection() as connection:
        rows = connection.execute(
            "SELECT key, value FROM system_settings WHERE key LIKE %s", (prefix + "%",)
        ).fetchall()
    values = {key[len(prefix):]: value for key, value in rows}
    return {
        slot: {
            "state": values.get(f"{slot}.state"),
            "message": values.get(f"{slot}.message"),
            "checked_at": values.get(f"{slot}.checked_at"),
        }
        for slot in ("primary", "backup1", "backup2")
    }


def record_provider_check(pool: ConnectionPool, provider: str) -> dict[str, object]:
    from app.services import provider_keys
    if provider not in provider_keys.PROVIDERS:
        raise ValueError("Unknown provider")
    from app.services.admin import save_setting
    save_setting(pool, f"provider.health.{provider}.checked_at", datetime.now(timezone.utc).isoformat(),
                 "Thời điểm admin xem trạng thái gần nhất của nhà cung cấp; không gọi API nhà cung cấp.")
    return provider_statuses(pool)[provider]


def video_provider_stats(pool: ConnectionPool) -> list[dict[str, object]]:
    from app.services.generations import public_generation_error

    with pool.connection() as connection:
        rows = connection.execute(
            """SELECT providers.provider,
                      count(g.id) FILTER (WHERE g.status='completed'),
                      count(g.id), latest.created_at, latest.error_code, latest.error_message
               FROM (VALUES ('agnes'), ('kie')) AS providers(provider)
               LEFT JOIN ai_generations g
                 ON g.type='video' AND COALESCE(g.settings->>'provider', g.settings->>'renderer')=providers.provider
                AND g.created_at >= CURRENT_TIMESTAMP - interval '7 days'
               LEFT JOIN LATERAL (
                   SELECT g2.created_at, g2.error_code, g2.error_message FROM ai_generations g2
                   WHERE g2.type='video' AND COALESCE(g2.settings->>'provider', g2.settings->>'renderer')=providers.provider
                     AND g2.status='failed' AND g2.created_at >= CURRENT_TIMESTAMP - interval '7 days'
                   ORDER BY g2.created_at DESC LIMIT 1
               ) latest ON true
               GROUP BY providers.provider, latest.created_at, latest.error_code, latest.error_message
               ORDER BY providers.provider"""
        ).fetchall()
    return [
        {
            "provider": row[0], "completed": row[1], "total": row[2],
            "last_error_at": row[3].isoformat() if row[3] else None,
            "last_error_code": row[4],
            "last_error": public_generation_error(row[4], row[5]) if row[3] else None,
        }
        for row in rows
    ]
