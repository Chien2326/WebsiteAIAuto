"""Non-billable preflight checks for selected video providers."""

from urllib.parse import urlsplit

import anyio

from app.core import config


async def provider_reachable(provider: str, connector=None) -> bool:
    base_url = config.KIE_API_BASE_URL if provider == "kie" else config.AGNES_API_BASE_URL if provider == "agnes" else ""
    try:
        parsed = urlsplit(base_url)
        if parsed.scheme != "https" or not parsed.hostname:
            return False
        connect = connector or anyio.connect_tcp
        with anyio.fail_after(4):
            stream = await connect(parsed.hostname, parsed.port or 443)
        await stream.aclose()
        return True
    except (OSError, TimeoutError, ValueError, anyio.BrokenResourceError):
        return False
