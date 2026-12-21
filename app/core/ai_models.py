"""Selectable AI models per studio (image, video, website).

Edit this catalog to change which models appear in the model picker UI and
which model IDs the generation endpoints accept.
"""

from dataclasses import dataclass
from typing import Literal

from app.core.config import (
    POLLINATIONS_IMAGE_MODEL,
    POLLINATIONS_TEXT_MODEL,
)

AIProvider = Literal["pollinations", "gemini", "openai", "agnes", "kie", "groq", "cloudflare"]

PROVIDER_LABELS: dict[AIProvider, str] = {
    "pollinations": "Pollinations",
    "gemini": "Gemini API",
    "openai": "ChatGPT API",
    "agnes": "Agnes AI API",
    "kie": "Kie AI",
    "groq": "Groq",
    "cloudflare": "Cloudflare Workers AI",
}


@dataclass(frozen=True)
class AIModelOption:
    id: str
    name: str
    provider: AIProvider = "pollinations"
    tier: str = ""
    description: str = ""
    badge: str = ""
    icon: str = "sparkle"
    locked: bool = False
    level: str = ""
    resolution: str = ""

    def public(self) -> dict[str, object]:
        return {
            "id": self.id,
            "name": self.name,
            "provider": self.provider,
            "provider_label": PROVIDER_LABELS[self.provider],
            "tier": self.tier,
            "description": self.description,
            "badge": self.badge,
            "icon": self.icon,
            "locked": self.locked,
            "level": self.level or self.tier,
            "resolution": self.resolution,
        }


IMAGE_MODELS: tuple[AIModelOption, ...] = (
    AIModelOption(id=POLLINATIONS_IMAGE_MODEL, name="Z-Image Turbo", provider="pollinations",
                  tier="Fast", description="Image generation through Pollinations.", icon="sparkle"),
    AIModelOption(id="flux", name="Flux Schnell", provider="pollinations",
                  tier="High", description="Fast image generation through Pollinations.", icon="prism"),
    AIModelOption(id="gptimage", name="GPT Image", provider="pollinations",
                  tier="Studio", description="Prompt-based image generation through Pollinations.", icon="orbit"),
    AIModelOption(id="qwen3/text-to-image", name="Qwen3 Image", provider="kie",
                  tier="Kie AI / 1K", description="Image generation through Kie AI with aspect-ratio support.", icon="prism",
                  level="Kie AI", resolution="1K"),
    AIModelOption(id="@cf/black-forest-labs/flux-1-schnell", name="FLUX.1 Schnell", provider="cloudflare",
                  tier="Cloudflare Workers AI", description="Text-to-image generation with FLUX.1 Schnell.", icon="prism"),
)
VIDEO_MODELS: tuple[AIModelOption, ...] = (
    AIModelOption(
        id="pixverse-v7/text-to-video",
        name="PixVerse V7",
        provider="kie",
        tier="Kie AI · 720p",
        description="Tạo video từ văn bản qua Kie AI. Thời lượng 4–12 giây; mức sử dụng Kie được tính riêng theo tài khoản Kie.",
        icon="prism",
        level="Kie AI",
        resolution="720p",
    ),
    AIModelOption(
        id="agnes-video-2.5-flash",
        name="Agnes Video 2.5 Flash",
        provider="agnes",
        tier="720p · 4–12 giây",
        description="Tạo video từ prompt qua Agnes AI API.",
        icon="gemini",
        level="Flash",
        resolution="720p",
    ),
)

WEBSITE_MODELS: tuple[AIModelOption, ...] = (
    AIModelOption(id=POLLINATIONS_TEXT_MODEL, name="GPT-5.4 Nano", provider="pollinations",
                  tier="Fast", description="Website copy generation through Pollinations.", icon="sparkle"),
    AIModelOption(id="openai", name="GPT-4.1 Mini (Proxy)", provider="pollinations",
                  tier="Balanced", description="Website copy generation through Pollinations.", icon="orbit"),
    AIModelOption(id="gpt-5-2", name="GPT 5.2", provider="kie",
                  tier="Kie AI", description="Website copy generation through Kie AI GPT 5.2.", icon="prism"),
    AIModelOption(id="openai/gpt-oss-20b", name="GPT OSS 20B", provider="groq",
                  tier="Groq", description="Website copy generation through Groq.", icon="orbit"),
    AIModelOption(id="@cf/meta/llama-3.3-70b-instruct-fp8-fast", name="Llama 3.3 70B", provider="cloudflare",
                  tier="Cloudflare Workers AI", description="Website content generation through Workers AI.", icon="sparkle"),
)
MODELS_BY_TYPE: dict[str, tuple[AIModelOption, ...]] = {
    "image": IMAGE_MODELS,
    "video": VIDEO_MODELS,
    "website": WEBSITE_MODELS,
}

DEFAULT_MODEL_BY_TYPE: dict[str, str] = {
    "image": POLLINATIONS_IMAGE_MODEL,
    "video": "agnes-video-2.5-flash",
    "website": POLLINATIONS_TEXT_MODEL,
}


def resolve_model_option(generation_type: str, requested_model: str | None) -> AIModelOption | None:
    """Return the validated selectable AIModelOption, or None if invalid/locked."""
    options = MODELS_BY_TYPE.get(generation_type, ())
    target_id = DEFAULT_MODEL_BY_TYPE[generation_type] if requested_model is None else requested_model.strip()
    for option in options:
        if option.id == target_id and not option.locked:
            return option
    return None


def resolve_model(generation_type: str, requested_model: str | None) -> str | None:
    """Return the validated selectable model id, or None if invalid/locked."""
    option = resolve_model_option(generation_type, requested_model)
    return option.id if option is not None else None


def public_ai_models(enabled_models: dict[str, dict[str, bool]] | dict[str, bool] | None = None) -> dict[str, list[dict[str, object]]]:
    return {
        generation_type: [
            option.public()
            for option in options
            if enabled_models is None
            or (
                enabled_models.get(generation_type, {}).get(option.id, True)
                if isinstance(enabled_models.get(generation_type), dict)
                else (enabled_models.get(option.id, True) if generation_type == "video" else True)
            )
        ]
        for generation_type, options in MODELS_BY_TYPE.items()
    }
