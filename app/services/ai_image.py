import asyncio
import random
from dataclasses import dataclass

from app.core.config import POLLINATIONS_IMAGE_MODEL
from app.services import cloudflare_ai, gemini, kie_image, pollinations
from app.services.ai_errors import AIProviderError

MODEL = POLLINATIONS_IMAGE_MODEL
MAX_IMAGE_BYTES = 20 * 1024 * 1024
TIMEOUT_SECONDS = 120
STYLE_DESCRIPTIONS = {
    "Điện ảnh": "cinematic composition and lighting",
    "Minh họa": "artistic illustration",
    "Tả thực": "photorealistic",
    "3D": "a detailed 3D render",
}
EXTENSION_BY_TYPE = {
    "image/png": "png",
    "image/jpeg": "jpg",
    "image/webp": "webp",
}


@dataclass(frozen=True)
class GeneratedImage:
    content_type: str
    content: bytes

    @property
    def extension(self) -> str:
        return EXTENSION_BY_TYPE[self.content_type]


async def generate_image(
    prompt: str,
    style: str,
    aspect_ratio: str,
    api_key: str,
    model: str = MODEL,
    provider: str = "pollinations",
) -> GeneratedImage:
    request_prompt = f"{prompt}\n\nStyle: {STYLE_DESCRIPTIONS[style]}. Generate one image."
    if provider == "kie":
        content_type, content = await kie_image.generate(request_prompt, aspect_ratio, api_key)
    elif provider == "cloudflare":
        content_type, content = await cloudflare_ai.generate_image(request_prompt, aspect_ratio, model, api_key)
    elif provider == "gemini":
        content_type, content = await gemini.generate_image_media(
            request_prompt,
            aspect_ratio,
            model,
            api_key,
            timeout_seconds=TIMEOUT_SECONDS,
            max_bytes=MAX_IMAGE_BYTES,
            allowed_types=set(EXTENSION_BY_TYPE),
        )
    else:
        content_type, content = await pollinations.fetch_media(
            pollinations.prompt_path("image", request_prompt),
            {
                "model": model,
                "aspectRatio": aspect_ratio,
                "seed": random.SystemRandom().randint(0, 2**31 - 1),
            },
            api_key,
            action="tạo ảnh",
            timeout_seconds=TIMEOUT_SECONDS,
            max_bytes=MAX_IMAGE_BYTES,
            allowed_types=set(EXTENSION_BY_TYPE),
        )
    return GeneratedImage(content_type, content)


async def generate_images(
    prompt: str,
    style: str,
    aspect_ratio: str,
    quantity: int,
    api_key: str,
    model: str = MODEL,
    provider: str = "pollinations",
) -> tuple[list[GeneratedImage], list[AIProviderError]]:
    """Generate images concurrently. Returns (successful images, provider errors).

    Unexpected exceptions are re-raised; provider failures for individual images
    are returned so the caller can keep partial results and refund the rest.
    """
    results = await asyncio.gather(
        *(
            generate_image(prompt, style, aspect_ratio, api_key, model=model, provider=provider)
            for _ in range(quantity)
        ),
        return_exceptions=True,
    )
    images: list[GeneratedImage] = []
    errors: list[AIProviderError] = []
    for result in results:
        if isinstance(result, AIProviderError):
            errors.append(result)
        elif isinstance(result, BaseException):
            raise result
        else:
            images.append(result)
    return images, errors
