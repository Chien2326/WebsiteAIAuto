import random

from app.core.config import POLLINATIONS_VIDEO_MODEL
from app.services import pollinations


MAX_VIDEO_BYTES = 100 * 1024 * 1024
TIMEOUT_SECONDS = 300
VIDEO_STYLE_DESCRIPTIONS = {
    "Điện ảnh": "cinematic composition, camera movement, and lighting",
    "Tả thực": "photorealistic imagery and natural motion",
    "Hoạt hình": "colorful animated style and expressive motion",
    "3D": "detailed 3D rendering and smooth motion",
}


async def generate_video(
    prompt: str,
    style: str,
    aspect_ratio: str,
    duration: int,
    api_key: str,
) -> bytes:
    video_prompt = f"{prompt}\n\nStyle: {VIDEO_STYLE_DESCRIPTIONS[style]}. Generate one video."
    _, video = await pollinations.fetch_media(
        pollinations.prompt_path("video", video_prompt),
        {
            "model": POLLINATIONS_VIDEO_MODEL,
            "aspectRatio": aspect_ratio,
            "duration": duration,
            "seed": random.SystemRandom().randint(0, 2**31 - 1),
        },
        api_key,
        action="tạo video",
        timeout_seconds=TIMEOUT_SECONDS,
        max_bytes=MAX_VIDEO_BYTES,
        allowed_types={"video/mp4"},
    )
    return video
