"""Server-side credit prices. Never accept a cost supplied by the browser.

Prices are charged by requested output: videos scale with duration, while
images and website copy have fixed per-item costs.
"""

from app.core.ai_models import IMAGE_MODELS

IMAGE_CREDITS_PER_IMAGE = 3
VIDEO_CREDITS = 7
WEBSITE_CREDITS = 10
IMAGE_CREDITS_BY_MODEL = {option.id: IMAGE_CREDITS_PER_IMAGE for option in IMAGE_MODELS}


def image_cost(quantity: int, model_id: str | None = None) -> int:
    per_image = IMAGE_CREDITS_BY_MODEL.get(model_id, IMAGE_CREDITS_PER_IMAGE)
    return per_image * quantity


def video_cost(_duration_seconds: int) -> int:
    return VIDEO_CREDITS


def website_cost(with_hero_image: bool) -> int:
    return WEBSITE_CREDITS + (IMAGE_CREDITS_PER_IMAGE if with_hero_image else 0)


def public_credit_prices() -> dict[str, object]:
    return {
        "image_per_image": IMAGE_CREDITS_PER_IMAGE,
        "image_by_model": dict(IMAGE_CREDITS_BY_MODEL),
        "video_per_video": VIDEO_CREDITS,
        "website": WEBSITE_CREDITS,
    }
