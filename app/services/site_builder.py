"""Website specs and the static HTML renderer.

A site is a validated JSON spec (content + ordered dynamic blocks) plus a theme
(palette, style, language and design system tokens). The same renderer produces
the editor preview, the downloadable ZIP and the published page, so all three
always match. Every user or AI supplied string is HTML escaped and the output
contains no JavaScript.
"""

import io
import re
import zipfile
from datetime import datetime
from html import escape
from typing import Literal
from urllib.parse import quote
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


SectionKey = Literal["about", "services", "process", "faq", "contact"]
SECTION_KEYS: tuple[str, ...] = ("about", "services", "process", "faq", "contact")
BlockType = Literal[
    "about",
    "services",
    "process",
    "stats",
    "pricing",
    "quote",
    "cta",
    "faq",
    "contact",
]
PaletteKey = Literal["sage", "blue", "rose", "amber", "terracotta", "night"]
StyleKey = Literal["general", "culture", "coffee", "portfolio", "agency", "restaurant"]
LanguageKey = Literal["Tiếng Việt", "English"]
HeroLayoutKey = Literal["split", "centered", "full_bleed", "editorial"]
FontPairKey = Literal["auto", "sans", "serif", "editorial", "mono"]
SurfaceKey = Literal["soft", "bordered", "elevated", "brutal", "glass"]
RadiusKey = Literal["sharp", "soft", "rounded", "pill"]

PHONE_PATTERN = re.compile(r"^[0-9+().\-\s]*$")
EMAIL_PATTERN = re.compile(r"^[^@\s<>\"']+@[^@\s<>\"']+\.[^@\s<>\"']+$")

BLOCK_VARIANTS: dict[str, tuple[str, ...]] = {
    "about": ("prose", "split", "card"),
    "services": ("cards", "bento", "list"),
    "process": ("cards", "timeline", "steps"),
    "stats": ("grid", "banner"),
    "pricing": ("cards", "menu"),
    "quote": ("centered", "accent"),
    "cta": ("banner", "minimal"),
    "faq": ("accordion", "two_col"),
    "contact": ("box", "split"),
}


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class Hero(_Strict):
    title: str = Field(min_length=1, max_length=120)
    subtitle: str = Field(min_length=1, max_length=280)
    cta: str = Field(min_length=1, max_length=40)


class TextSection(_Strict):
    title: str = Field(min_length=1, max_length=80)
    body: str = Field(min_length=1, max_length=1200)


class Item(_Strict):
    title: str = Field(min_length=1, max_length=70)
    description: str = Field(min_length=1, max_length=280)


class ItemsSection(_Strict):
    title: str = Field(min_length=1, max_length=80)
    items: list[Item] = Field(min_length=1, max_length=6)


class FaqItem(_Strict):
    question: str = Field(min_length=1, max_length=160)
    answer: str = Field(min_length=1, max_length=500)


class FaqSection(_Strict):
    title: str = Field(min_length=1, max_length=80)
    items: list[FaqItem] = Field(min_length=1, max_length=8)


class ContactCopy(_Strict):
    title: str = Field(min_length=1, max_length=80)
    body: str = Field(min_length=1, max_length=400)
    cta: str = Field(min_length=1, max_length=40)


class Contact(ContactCopy):
    # Filled in by the site owner; the AI never invents contact details.
    email: str = Field(default="", max_length=254)
    phone: str = Field(default="", max_length=30)
    address: str = Field(default="", max_length=200)

    @field_validator("email")
    @classmethod
    def valid_email(cls, value: str) -> str:
        if value and not EMAIL_PATTERN.match(value):
            raise ValueError("Email liên hệ không hợp lệ.")
        return value

    @field_validator("phone")
    @classmethod
    def valid_phone(cls, value: str) -> str:
        if not PHONE_PATTERN.match(value):
            raise ValueError("Số điện thoại chỉ được chứa số và các ký tự + ( ) - .")
        return value


class HeroImage(_Strict):
    generation_id: UUID
    asset_id: UUID


class BlockItem(_Strict):
    title: str = Field(default="", max_length=160)
    description: str = Field(default="", max_length=500)
    value: str = Field(default="", max_length=40)
    badge: str = Field(default="", max_length=40)


class SiteBlock(_Strict):
    id: str = Field(min_length=1, max_length=40)
    type: BlockType
    variant: str = Field(default="", max_length=30)
    title: str = Field(default="", max_length=120)
    subtitle: str = Field(default="", max_length=320)
    body: str = Field(default="", max_length=1200)
    cta: str = Field(default="", max_length=60)
    author: str = Field(default="", max_length=100)
    role: str = Field(default="", max_length=100)
    email: str = Field(default="", max_length=254)
    phone: str = Field(default="", max_length=30)
    address: str = Field(default="", max_length=200)
    items: list[BlockItem] = Field(default_factory=list, max_length=8)

    @field_validator("email")
    @classmethod
    def valid_email(cls, value: str) -> str:
        if value and not EMAIL_PATTERN.match(value):
            raise ValueError("Email liên hệ không hợp lệ.")
        return value

    @field_validator("phone")
    @classmethod
    def valid_phone(cls, value: str) -> str:
        if not PHONE_PATTERN.match(value):
            raise ValueError("Số điện thoại chỉ được chứa số và các ký tự + ( ) - .")
        return value

    @model_validator(mode="after")
    def normalize_variant(self) -> "SiteBlock":
        allowed = BLOCK_VARIANTS[self.type]
        if self.variant not in allowed:
            self.variant = allowed[0]
        return self


class DesignSuggestion(_Strict):
    hero_layout: HeroLayoutKey = "split"
    font_pair: FontPairKey = "auto"
    surface: SurfaceKey = "soft"
    radius: RadiusKey = "soft"
    about_variant: Literal["prose", "split", "card"] = "prose"
    services_variant: Literal["cards", "bento", "list"] = "cards"
    process_variant: Literal["cards", "timeline", "steps"] = "cards"
    faq_variant: Literal["accordion", "two_col"] = "accordion"
    contact_variant: Literal["box", "split"] = "box"


class SiteContent(_Strict):
    """The parts of a site the AI writes."""

    brand: str = Field(min_length=1, max_length=50)
    tagline: str = Field(default="", max_length=100)
    hero: Hero
    about: TextSection
    services: ItemsSection
    process: ItemsSection
    faq: FaqSection
    footer: str = Field(default="", max_length=200)


def _legacy_blocks_from_spec(
    spec: "SiteSpec",
    design: DesignSuggestion | None = None,
) -> list[SiteBlock]:
    blocks: list[SiteBlock] = []
    for key in spec.sections:
        if key == "about":
            blocks.append(
                SiteBlock(
                    id="about-1",
                    type="about",
                    variant=design.about_variant if design else "prose",
                    title=spec.about.title,
                    body=spec.about.body,
                )
            )
        elif key == "services":
            blocks.append(
                SiteBlock(
                    id="services-1",
                    type="services",
                    variant=design.services_variant if design else "cards",
                    title=spec.services.title,
                    items=[
                        BlockItem(title=item.title, description=item.description)
                        for item in spec.services.items
                    ],
                )
            )
        elif key == "process":
            blocks.append(
                SiteBlock(
                    id="process-1",
                    type="process",
                    variant=design.process_variant if design else "cards",
                    title=spec.process.title,
                    items=[
                        BlockItem(title=item.title, description=item.description)
                        for item in spec.process.items
                    ],
                )
            )
        elif key == "faq":
            blocks.append(
                SiteBlock(
                    id="faq-1",
                    type="faq",
                    variant=design.faq_variant if design else "accordion",
                    title=spec.faq.title,
                    items=[
                        BlockItem(title=item.question, description=item.answer)
                        for item in spec.faq.items
                    ],
                )
            )
        elif key == "contact":
            blocks.append(
                SiteBlock(
                    id="contact-1",
                    type="contact",
                    variant=design.contact_variant if design else "box",
                    title=spec.contact.title,
                    body=spec.contact.body,
                    cta=spec.contact.cta,
                    email=spec.contact.email,
                    phone=spec.contact.phone,
                    address=spec.contact.address,
                )
            )
    return blocks


class SiteSpec(SiteContent):
    contact: Contact
    # Legacy visible sections in display order; kept for backwards compatibility.
    sections: list[SectionKey] = Field(default_factory=lambda: list(SECTION_KEYS))
    hero_image: HeroImage | None = None
    blocks: list[SiteBlock] | None = Field(default=None, max_length=24)

    @model_validator(mode="after")
    def unique_sections(self) -> "SiteSpec":
        if len(set(self.sections)) != len(self.sections):
            raise ValueError("Mỗi section chỉ được xuất hiện một lần.")
        if self.blocks is not None:
            ids = [block.id for block in self.blocks]
            if len(set(ids)) != len(ids):
                raise ValueError("Mỗi block phải có mã định danh duy nhất.")
        return self

    def resolved_blocks(self) -> list[SiteBlock]:
        if self.blocks is not None:
            return list(self.blocks)
        return _legacy_blocks_from_spec(self)


class GeneratedSiteCopy(SiteContent):
    """What the text model returns: site copy plus a prompt for the hero image."""

    contact: ContactCopy
    hero_image_prompt: str = Field(min_length=1, max_length=400)
    design: DesignSuggestion | None = None

    @model_validator(mode="before")
    @classmethod
    def _strip_empty_blocks(cls, data: object) -> object:
        if isinstance(data, dict) and data.get("blocks") is None and "blocks" in data:
            return {k: v for k, v in data.items() if k != "blocks"}
        return data

    def to_spec(self) -> SiteSpec:
        data = self.model_dump(exclude={"hero_image_prompt", "design"})
        spec = SiteSpec.model_validate(data)
        if spec.blocks is None:
            spec.blocks = _legacy_blocks_from_spec(spec, self.design)
        return spec


class Theme(_Strict):
    palette: PaletteKey = "sage"
    style: StyleKey = "general"
    language: LanguageKey = "Tiếng Việt"
    hero_layout: HeroLayoutKey = "split"
    font_pair: FontPairKey = "auto"
    surface: SurfaceKey = "soft"
    radius: RadiusKey = "soft"


def default_design_for_style(style: str) -> dict[str, str]:
    presets: dict[str, dict[str, str]] = {
        "general": {"hero_layout": "split", "font_pair": "auto", "surface": "soft", "radius": "soft"},
        "culture": {"hero_layout": "editorial", "font_pair": "editorial", "surface": "bordered", "radius": "sharp"},
        "coffee": {"hero_layout": "centered", "font_pair": "serif", "surface": "soft", "radius": "rounded"},
        "restaurant": {"hero_layout": "full_bleed", "font_pair": "serif", "surface": "elevated", "radius": "soft"},
        "portfolio": {"hero_layout": "editorial", "font_pair": "mono", "surface": "bordered", "radius": "sharp"},
        "agency": {"hero_layout": "split", "font_pair": "sans", "surface": "brutal", "radius": "soft"},
    }
    return presets.get(style, presets["general"])


def _object(properties: dict[str, object]) -> dict[str, object]:
    return {
        "type": "object",
        "properties": properties,
        "required": list(properties),
        "additionalProperties": False,
    }


_TEXT = {"type": "string"}
_ITEMS = _object(
    {
        "title": _TEXT,
        "items": {"type": "array", "items": _object({"title": _TEXT, "description": _TEXT})},
    }
)
# Strict JSON schema for the text model (every property required, no extras).
AI_SITE_SCHEMA = _object(
    {
        "brand": _TEXT,
        "tagline": _TEXT,
        "hero": _object({"title": _TEXT, "subtitle": _TEXT, "cta": _TEXT}),
        "about": _object({"title": _TEXT, "body": _TEXT}),
        "services": _ITEMS,
        "process": _ITEMS,
        "faq": _object(
            {
                "title": _TEXT,
                "items": {"type": "array", "items": _object({"question": _TEXT, "answer": _TEXT})},
            }
        ),
        "contact": _object({"title": _TEXT, "body": _TEXT, "cta": _TEXT}),
        "footer": _TEXT,
        "hero_image_prompt": _TEXT,
        "design": _object(
            {
                "hero_layout": {"type": "string", "enum": ["split", "centered", "full_bleed", "editorial"]},
                "font_pair": {"type": "string", "enum": ["auto", "sans", "serif", "editorial", "mono"]},
                "surface": {"type": "string", "enum": ["soft", "bordered", "elevated", "brutal", "glass"]},
                "radius": {"type": "string", "enum": ["sharp", "soft", "rounded", "pill"]},
                "about_variant": {"type": "string", "enum": ["prose", "split", "card"]},
                "services_variant": {"type": "string", "enum": ["cards", "bento", "list"]},
                "process_variant": {"type": "string", "enum": ["cards", "timeline", "steps"]},
                "faq_variant": {"type": "string", "enum": ["accordion", "two_col"]},
                "contact_variant": {"type": "string", "enum": ["box", "split"]},
            }
        ),
    }
)


# --- Themes ------------------------------------------------------------------

PALETTES: dict[str, dict[str, str]] = {
    "sage": {"bg": "#f5f1e8", "surface": "#ebe5d6", "text": "#263c33", "muted": "#5f6f65",
             "accent": "#465e4c", "on_accent": "#fffdf4", "art1": "#c1a584", "art2": "#889477"},
    "blue": {"bg": "#f3f6fa", "surface": "#e3eaf3", "text": "#22324a", "muted": "#5d6e84",
             "accent": "#3e5f8d", "on_accent": "#f8faff", "art1": "#a9bdd0", "art2": "#758ba8"},
    "rose": {"bg": "#f9f2f0", "surface": "#f0e2de", "text": "#4a3539", "muted": "#7f646a",
             "accent": "#8e565e", "on_accent": "#fff9f4", "art1": "#d6aaa0", "art2": "#b27b7e"},
    "amber": {"bg": "#f9f3e7", "surface": "#f0e3cb", "text": "#45321f", "muted": "#7f6a53",
              "accent": "#986431", "on_accent": "#fffaf1", "art1": "#d9b473", "art2": "#a87949"},
    "terracotta": {"bg": "#fff5ed", "surface": "#f3dfd1", "text": "#38251d", "muted": "#765e51",
                    "accent": "#a54f34", "on_accent": "#fff9f4", "art1": "#e8b28e", "art2": "#b96747"},
    "night": {"bg": "#15191f", "surface": "#222831", "text": "#f3eee3", "muted": "#b3b0aa",
              "accent": "#d69a53", "on_accent": "#1d1c1a", "art1": "#534438", "art2": "#252c35"},
}
_SANS = '"Segoe UI", system-ui, -apple-system, Roboto, "Helvetica Neue", Arial, sans-serif'
_SERIF = 'Georgia, "Times New Roman", serif'
_MONO = 'ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace'

STYLES: dict[str, dict[str, str]] = {
    "general": {"heading": _SANS, "radius": "12px", "weight": "650", "tracking": "-0.5px"},
    "culture": {"heading": _SERIF, "radius": "12px", "weight": "600", "tracking": "-0.3px"},
    "coffee": {"heading": _SERIF, "radius": "18px", "weight": "600", "tracking": "-0.5px"},
    "restaurant": {"heading": '"Palatino Linotype", Palatino, Georgia, serif', "radius": "12px",
                   "weight": "700", "tracking": "-0.3px"},
    "portfolio": {"heading": _SANS, "radius": "4px", "weight": "500", "tracking": "-1.5px"},
    "agency": {"heading": _SANS, "radius": "10px", "weight": "800", "tracking": "-1px"},
}
FONT_PAIRS: dict[str, dict[str, str]] = {
    "sans": {"heading": _SANS, "body": _SANS, "kicker": _SANS},
    "serif": {"heading": _SERIF, "body": _SERIF, "kicker": _SANS},
    "editorial": {"heading": '"Palatino Linotype", Palatino, Georgia, serif', "body": _SANS, "kicker": _SANS},
    "mono": {"heading": _SANS, "body": _SANS, "kicker": _MONO},
}
RADII: dict[str, tuple[str, str]] = {
    "sharp": ("3px", "3px"),
    "soft": ("12px", "12px"),
    "rounded": ("22px", "18px"),
    "pill": ("26px", "999px"),
}
NAV_LABELS = {
    "Tiếng Việt": {
        "about": "Giới thiệu",
        "services": "Dịch vụ",
        "process": "Quy trình",
        "stats": "Điểm nhấn",
        "pricing": "Bảng giá",
        "quote": "Tuyên ngôn",
        "cta": "Bắt đầu",
        "faq": "Hỏi đáp",
        "contact": "Liên hệ",
    },
    "English": {
        "about": "About",
        "services": "Services",
        "process": "Process",
        "stats": "Highlights",
        "pricing": "Pricing",
        "quote": "Statement",
        "cta": "Start",
        "faq": "FAQ",
        "contact": "Contact",
    },
}


def _css(theme: Theme) -> str:
    p = PALETTES[theme.palette]
    s = STYLES[theme.style]
    if theme.font_pair == "auto":
        heading_font = s["heading"]
        body_font = _SANS
        kicker_font = _SANS
    else:
        pair = FONT_PAIRS[theme.font_pair]
        heading_font = pair["heading"]
        body_font = pair["body"]
        kicker_font = pair["kicker"]
    radius, btn_radius = RADII.get(theme.radius, (s["radius"], s["radius"]))

    return f"""
:root{{--bg:{p['bg']};--surface:{p['surface']};--text:{p['text']};--muted:{p['muted']};
--accent:{p['accent']};--on-accent:{p['on_accent']};--art1:{p['art1']};--art2:{p['art2']};
--radius:{radius};--btn-radius:{btn_radius};--heading:{heading_font};--body:{body_font};--kicker:{kicker_font}}}
*{{box-sizing:border-box;margin:0;padding:0}}
html{{scroll-behavior:smooth}}
body{{background:var(--bg);color:var(--text);font-family:var(--body);line-height:1.65;font-size:17px}}
h1,h2,h3{{font-family:var(--heading);font-weight:{s['weight']};letter-spacing:{s['tracking']};line-height:1.15}}
a{{color:inherit}}
.wrap{{width:min(1120px,100% - 40px);margin:0 auto}}
.nav{{position:sticky;top:0;z-index:5;background:color-mix(in srgb,var(--bg) 90%,transparent);
backdrop-filter:blur(10px);border-bottom:1px solid color-mix(in srgb,var(--text) 10%,transparent)}}
.nav-inner{{display:flex;align-items:center;gap:24px;min-height:68px}}
.brand{{font-family:var(--heading);font-size:20px;font-weight:700;text-decoration:none;margin-right:auto}}
.nav nav{{display:flex;gap:22px;font-size:15px;flex-wrap:wrap}}
.nav nav a{{text-decoration:none;color:var(--muted)}}
.nav nav a:hover{{color:var(--text)}}
.btn{{display:inline-block;padding:13px 24px;border-radius:var(--btn-radius);background:var(--accent);
color:var(--on-accent);font-weight:600;text-decoration:none;font-size:15px;border:1px solid transparent}}
.btn-small{{padding:9px 16px;font-size:14px}}
.kicker{{color:var(--accent);font-family:var(--kicker);font-size:13px;font-weight:700;letter-spacing:2px;text-transform:uppercase;margin-bottom:16px}}
.hero{{padding:84px 0 72px}}
.hero-grid{{display:grid;grid-template-columns:1.1fr .9fr;gap:56px;align-items:center}}
.hero h1{{font-size:clamp(36px,5.4vw,64px);margin-bottom:20px}}
.lead{{color:var(--muted);font-size:19px;max-width:560px;margin-bottom:30px}}
.hero-art{{aspect-ratio:4/3.4;border-radius:calc(var(--radius) * 1.4);overflow:hidden;position:relative;
background:linear-gradient(160deg,var(--art1),var(--art2))}}
.hero-art img{{width:100%;height:100%;object-fit:cover;display:block}}
.hero-art .orb{{position:absolute;width:46%;aspect-ratio:1;border-radius:50%;background:var(--surface);
opacity:.75;top:14%;right:12%}}
.hero-art .hill{{position:absolute;inset:auto -10% -30% -10%;height:62%;border-radius:50% 50% 0 0;background:var(--accent);opacity:.85}}

/* Hero layout variants */
.hero-centered .hero-grid{{grid-template-columns:1fr;text-align:center;gap:36px}}
.hero-centered .hero-copy{{max-width:760px;margin:0 auto}}
.hero-centered .lead{{margin:0 auto 30px}}
.hero-centered .hero-art{{aspect-ratio:2.1/1;max-width:980px;margin:0 auto;width:100%}}
.hero-editorial .hero-grid{{grid-template-columns:1fr;gap:32px}}
.hero-editorial .hero h1{{font-size:clamp(42px,7vw,84px);max-width:16ch}}
.hero-editorial .hero-art{{aspect-ratio:2.2/1}}
.hero-full_bleed .hero{{padding:28px 0 40px}}
.hero-full_bleed .hero-banner{{position:relative;border-radius:calc(var(--radius) * 1.4);overflow:hidden;
min-height:480px;display:grid;align-items:end;padding:clamp(32px,6vw,72px);
background:linear-gradient(150deg,var(--art1),var(--art2))}}
.hero-full_bleed .hero-banner img{{position:absolute;inset:0;width:100%;height:100%;object-fit:cover}}
.hero-full_bleed .hero-banner::after{{content:"";position:absolute;inset:0;
background:linear-gradient(180deg,rgba(10,12,16,.2) 0%,rgba(10,12,16,.78) 100%)}}
.hero-full_bleed .hero-copy{{position:relative;z-index:2;max-width:680px;color:#fff}}
.hero-full_bleed .hero-copy .kicker{{color:#f5d59c}}
.hero-full_bleed .hero-copy .lead{{color:rgba(255,255,255,.86)}}

/* Surface styles */
.surface-bordered .card,.surface-bordered .price-card,.surface-bordered .about-card{{
background:transparent;border:1.5px solid color-mix(in srgb,var(--text) 24%,transparent)}}
.surface-elevated .card,.surface-elevated .price-card,.surface-elevated .about-card{{
background:var(--bg);border:1px solid color-mix(in srgb,var(--text) 7%,transparent);
box-shadow:0 14px 34px -18px color-mix(in srgb,var(--text) 28%,transparent)}}
.surface-brutal .card,.surface-brutal .price-card,.surface-brutal .about-card,.surface-brutal .btn,.surface-brutal .contact-box{{
border:2px solid var(--text);box-shadow:5px 5px 0 var(--text)}}
.surface-glass .card,.surface-glass .price-card,.surface-glass .about-card{{
background:color-mix(in srgb,var(--surface) 62%,transparent);backdrop-filter:blur(12px);
border:1px solid color-mix(in srgb,var(--text) 14%,transparent)}}

/* Blocks */
section.block{{padding:74px 0}}
section.alt{{background:var(--surface)}}
.block h2{{font-size:clamp(28px,3.6vw,42px);margin-bottom:18px}}
.prose{{max-width:760px;color:var(--muted);font-size:18px}}
.prose p+p{{margin-top:14px}}
.about-split{{display:grid;grid-template-columns:.85fr 1.15fr;gap:40px;align-items:start}}
.about-card{{background:var(--bg);border:1px solid color-mix(in srgb,var(--text) 10%,transparent);
border-radius:calc(var(--radius) * 1.4);padding:clamp(28px,4vw,48px)}}

.cards{{display:grid;grid-template-columns:repeat(auto-fit,minmax(240px,1fr));gap:20px;margin-top:32px}}
.cards.is-bento{{grid-template-columns:repeat(6,1fr)}}
.cards.is-bento .card{{grid-column:span 3}}
.cards.is-bento .card:first-child{{grid-column:span 4;background:color-mix(in srgb,var(--accent) 12%,var(--bg))}}
.cards.is-bento .card:nth-child(2){{grid-column:span 2}}
.cards.is-list{{grid-template-columns:1fr;gap:0;border-top:1px solid color-mix(in srgb,var(--text) 14%,transparent)}}
.cards.is-list .card{{border:0;border-radius:0;box-shadow:none;background:transparent;
border-bottom:1px solid color-mix(in srgb,var(--text) 14%,transparent);
padding:22px 4px;display:grid;grid-template-columns:minmax(180px,.9fr) 1.4fr;gap:24px;align-items:baseline}}
.card{{background:var(--bg);border:1px solid color-mix(in srgb,var(--text) 10%,transparent);
border-radius:var(--radius);padding:26px}}
section.alt .card{{background:color-mix(in srgb,var(--bg) 70%,var(--surface))}}
.card h3{{font-size:21px;margin-bottom:8px}}
.card p{{color:var(--muted);font-size:16px}}
.step-no{{display:inline-grid;place-items:center;width:36px;height:36px;border-radius:50%;
background:var(--accent);color:var(--on-accent);font-weight:700;font-size:15px;margin-bottom:14px}}

.timeline{{margin-top:32px;display:grid;gap:22px;border-left:2px solid color-mix(in srgb,var(--accent) 45%,transparent);padding-left:28px}}
.timeline-item{{position:relative}}
.timeline-item::before{{content:"";position:absolute;left:-35px;top:6px;width:12px;height:12px;border-radius:50%;background:var(--accent)}}
.timeline-item h3{{font-size:20px;margin-bottom:6px}}
.timeline-item p{{color:var(--muted)}}
.steps-row{{display:grid;grid-template-columns:repeat(auto-fit,minmax(220px,1fr));gap:26px;margin-top:32px}}
.step-big{{font-family:var(--heading);font-size:44px;font-weight:800;color:var(--accent);opacity:.38;line-height:1;margin-bottom:10px}}
.steps-row h3{{font-size:20px;margin-bottom:6px}}
.steps-row p{{color:var(--muted)}}

.stats-grid{{display:grid;grid-template-columns:repeat(auto-fit,minmax(180px,1fr));gap:20px;margin-top:28px}}
.stat-card{{padding:26px;border-radius:var(--radius);border:1px solid color-mix(in srgb,var(--text) 10%,transparent);background:var(--bg)}}
.stat-val{{font-family:var(--heading);font-size:clamp(32px,4vw,48px);font-weight:800;color:var(--accent);line-height:1.05}}
.stat-label{{font-weight:600;margin-top:8px}}
.stat-note{{color:var(--muted);font-size:14px;margin-top:4px}}
.stats-banner{{background:var(--accent);color:var(--on-accent);border-radius:calc(var(--radius) * 1.4);padding:38px clamp(24px,4vw,48px)}}
.stats-banner .stat-card{{background:transparent;border:0;padding:8px}}
.stats-banner .stat-val,.stats-banner h2{{color:var(--on-accent)}}
.stats-banner .stat-note{{color:color-mix(in srgb,var(--on-accent) 80%,transparent)}}

.price-grid{{display:grid;grid-template-columns:repeat(auto-fit,minmax(240px,1fr));gap:20px;margin-top:32px}}
.price-card{{background:var(--bg);border:1px solid color-mix(in srgb,var(--text) 12%,transparent);border-radius:var(--radius);padding:28px;display:grid;gap:10px;align-content:start}}
.price-badge{{display:inline-block;width:fit-content;padding:4px 10px;border-radius:999px;font-size:12px;font-weight:700;background:color-mix(in srgb,var(--accent) 16%,transparent);color:var(--accent)}}
.price-amount{{font-family:var(--heading);font-size:32px;font-weight:800;color:var(--accent)}}
.price-menu{{margin-top:28px;display:grid;gap:16px;max-width:860px}}
.price-menu-row{{display:grid;grid-template-columns:1fr auto;gap:6px 18px;padding-bottom:14px;border-bottom:1px dashed color-mix(in srgb,var(--text) 20%,transparent)}}
.price-menu-row strong{{font-size:19px}}
.price-menu-row .price-amount{{font-size:20px}}
.price-menu-row p{{grid-column:1 / -1;color:var(--muted);font-size:15px}}

.quote-box{{max-width:840px;margin:0 auto;text-align:center}}
.quote-box blockquote{{font-family:var(--heading);font-size:clamp(24px,3.4vw,38px);line-height:1.3;margin-bottom:18px}}
.quote-meta{{color:var(--muted);font-size:15px}}
.quote-accent{{background:var(--accent);color:var(--on-accent);border-radius:calc(var(--radius) * 1.4);padding:clamp(32px,5vw,60px)}}
.quote-accent .quote-meta{{color:color-mix(in srgb,var(--on-accent) 82%,transparent)}}

.cta-box{{border-radius:calc(var(--radius) * 1.4);padding:clamp(32px,5vw,56px);display:flex;flex-wrap:wrap;gap:24px;align-items:center;justify-content:space-between}}
.cta-box.is-banner{{background:var(--accent);color:var(--on-accent)}}
.cta-box.is-banner p{{opacity:.88;max-width:600px}}
.cta-box.is-banner .btn{{background:var(--on-accent);color:var(--accent)}}
.cta-box.is-minimal{{border:1.5px solid color-mix(in srgb,var(--text) 18%,transparent);background:var(--bg)}}
.cta-box.is-minimal p{{color:var(--muted);max-width:600px}}

.faq{{margin-top:28px;max-width:820px}}
.faq details{{border-bottom:1px solid color-mix(in srgb,var(--text) 14%,transparent);padding:18px 0}}
.faq summary{{cursor:pointer;font-weight:600;font-size:18px}}
.faq details p{{color:var(--muted);margin-top:10px}}
.faq-grid{{margin-top:28px;display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:24px}}
.faq-grid article{{padding:22px;border-radius:var(--radius);border:1px solid color-mix(in srgb,var(--text) 10%,transparent);background:var(--bg)}}
.faq-grid h3{{font-size:18px;margin-bottom:8px}}
.faq-grid p{{color:var(--muted);font-size:15px}}

.contact-box{{background:var(--accent);color:var(--on-accent);border-radius:calc(var(--radius) * 1.4);
padding:56px clamp(24px,5vw,64px);display:grid;grid-template-columns:1.3fr 1fr;gap:36px;align-items:center}}
.contact-box h2{{color:var(--on-accent)}}
.contact-box p{{opacity:.88}}
.contact-box .btn{{background:var(--on-accent);color:var(--accent)}}
.contact-split{{display:grid;grid-template-columns:1.2fr 1fr;gap:36px;align-items:start}}
.contact-split .contact-lines{{padding:28px;border-radius:var(--radius);background:var(--surface)}}
.contact-lines{{list-style:none;display:grid;gap:10px;font-size:16px}}
.contact-lines a{{text-decoration:none;border-bottom:1px solid currentColor}}
footer{{padding:34px 0;color:var(--muted);font-size:14px;text-align:center}}

@media (max-width:820px){{
.nav nav{{display:none}}
.hero{{padding:48px 0}}
.hero-grid,.contact-box,.contact-split,.about-split,.faq-grid{{grid-template-columns:1fr}}
.cards.is-bento,.cards.is-list .card{{grid-template-columns:1fr}}
.cards.is-bento .card,.cards.is-bento .card:first-child,.cards.is-bento .card:nth-child(2){{grid-column:span 1}}
section.block{{padding:54px 0}}
body{{font-size:16px}}
}}
"""


def _text(value: str) -> str:
    """Escape text and keep the author's line breaks."""
    return escape(value).replace("\n", "<br>")


def _paragraphs(value: str) -> str:
    parts = [part.strip() for part in re.split(r"\n\s*\n", value) if part.strip()]
    return "".join(f"<p>{_text(part)}</p>" for part in parts)


def _render_about(block: SiteBlock) -> str:
    heading = f"<h2>{_text(block.title)}</h2>" if block.title else ""
    body = f'<div class="prose">{_paragraphs(block.body)}</div>'
    if block.variant == "split":
        return f'<div class="about-split"><div>{heading}</div>{body}</div>'
    if block.variant == "card":
        return f'<div class="about-card">{heading}{body}</div>'
    return f"{heading}{body}"


def _render_services(block: SiteBlock) -> str:
    heading = f"<h2>{_text(block.title)}</h2>" if block.title else ""
    cards = "".join(
        f'<article class="card"><h3>{_text(item.title)}</h3><p>{_text(item.description)}</p></article>'
        for item in block.items
    )
    variant_cls = " is-bento" if block.variant == "bento" else (" is-list" if block.variant == "list" else "")
    return f'{heading}<div class="cards{variant_cls}">{cards}</div>'


def _render_process(block: SiteBlock) -> str:
    heading = f"<h2>{_text(block.title)}</h2>" if block.title else ""
    if block.variant == "timeline":
        items = "".join(
            f'<div class="timeline-item"><h3>{index:02d}. {_text(item.title)}</h3>'
            f"<p>{_text(item.description)}</p></div>"
            for index, item in enumerate(block.items, start=1)
        )
        return f'{heading}<div class="timeline">{items}</div>'
    if block.variant == "steps":
        items = "".join(
            f'<div><div class="step-big">{index:02d}</div><h3>{_text(item.title)}</h3>'
            f"<p>{_text(item.description)}</p></div>"
            for index, item in enumerate(block.items, start=1)
        )
        return f'{heading}<div class="steps-row">{items}</div>'
    cards = "".join(
        f'<article class="card"><span class="step-no">{index}</span>'
        f"<h3>{_text(item.title)}</h3><p>{_text(item.description)}</p></article>"
        for index, item in enumerate(block.items, start=1)
    )
    return f'{heading}<div class="cards">{cards}</div>'


def _render_stats(block: SiteBlock) -> str:
    heading = f"<h2>{_text(block.title)}</h2>" if block.title else ""
    cards = "".join(
        '<article class="stat-card">'
        f'<div class="stat-val">{_text(item.value or item.title)}</div>'
        f'<div class="stat-label">{_text(item.title)}</div>'
        + (f'<p class="stat-note">{_text(item.description)}</p>' if item.description else "")
        + "</article>"
        for item in block.items
    )
    inner = f'{heading}<div class="stats-grid">{cards}</div>'
    return f'<div class="stats-banner">{inner}</div>' if block.variant == "banner" else inner


def _render_pricing(block: SiteBlock) -> str:
    heading = f"<h2>{_text(block.title)}</h2>" if block.title else ""
    if block.variant == "menu":
        rows = "".join(
            '<div class="price-menu-row">'
            f"<strong>{_text(item.title)}</strong>"
            f'<span class="price-amount">{_text(item.value)}</span>'
            + (f"<p>{_text(item.description)}</p>" if item.description else "")
            + "</div>"
            for item in block.items
        )
        return f'{heading}<div class="price-menu">{rows}</div>'
    cards = "".join(
        '<article class="price-card">'
        + (f'<span class="price-badge">{_text(item.badge)}</span>' if item.badge else "")
        + f"<h3>{_text(item.title)}</h3>"
        + (f'<div class="price-amount">{_text(item.value)}</div>' if item.value else "")
        + (f"<p>{_text(item.description)}</p>" if item.description else "")
        + "</article>"
        for item in block.items
    )
    return f'{heading}<div class="price-grid">{cards}</div>'


def _render_quote(block: SiteBlock) -> str:
    meta_parts = [part for part in (block.author, block.role) if part]
    meta = f'<div class="quote-meta">{" · ".join(escape(p) for p in meta_parts)}</div>' if meta_parts else ""
    content = f'<div class="quote-box"><blockquote>“{_text(block.body or block.title)}”</blockquote>{meta}</div>'
    return f'<div class="quote-accent">{content}</div>' if block.variant == "accent" else content


def _render_cta(block: SiteBlock, cta_target: str) -> str:
    cls = "is-minimal" if block.variant == "minimal" else "is-banner"
    sub = f"<p>{_text(block.subtitle or block.body)}</p>" if (block.subtitle or block.body) else ""
    btn = f'<a class="btn" href="{cta_target}">{escape(block.cta)}</a>' if block.cta else ""
    return f'<div class="cta-box {cls}"><div><h2>{_text(block.title)}</h2>{sub}</div>{btn}</div>'


def _render_faq(block: SiteBlock) -> str:
    heading = f"<h2>{_text(block.title)}</h2>" if block.title else ""
    if block.variant == "two_col":
        items = "".join(
            f"<article><h3>{_text(item.title)}</h3><p>{_text(item.description)}</p></article>"
            for item in block.items
        )
        return f'{heading}<div class="faq-grid">{items}</div>'
    questions = "".join(
        f"<details><summary>{_text(item.title)}</summary><p>{_text(item.description)}</p></details>"
        for item in block.items
    )
    return f'{heading}<div class="faq">{questions}</div>'


def _render_contact(block: SiteBlock) -> str:
    lines = []
    if block.email:
        lines.append(
            f'<li>✉ <a href="mailto:{escape(quote(block.email, safe="@.+-_"))}">'
            f"{escape(block.email)}</a></li>"
        )
    if block.phone:
        tel = re.sub(r"[^0-9+]", "", block.phone)
        lines.append(f'<li>☎ <a href="tel:{escape(tel)}">{escape(block.phone)}</a></li>')
    if block.address:
        lines.append(f"<li>⌂ {_text(block.address)}</li>")
    if block.email:
        action = (
            f'<a class="btn" href="mailto:{escape(quote(block.email, safe="@.+-_"))}">'
            f"{escape(block.cta or 'Liên hệ')}</a>"
        )
    elif block.phone:
        action = (
            f'<a class="btn" href="tel:{escape(re.sub(r"[^0-9+]", "", block.phone))}">'
            f"{escape(block.cta or 'Liên hệ')}</a>"
        )
    else:
        action = ""
    details = f'<ul class="contact-lines">{"".join(lines)}</ul>' if lines else ""
    action_html = f'<div style="margin-top:24px">{action}</div>' if action else ""
    if block.variant == "split":
        return (
            '<div class="contact-split">'
            f"<div><h2>{_text(block.title)}</h2><div class=\"prose\">{_paragraphs(block.body)}</div>{action_html}</div>"
            f"{details}</div>"
        )
    return (
        '<div class="contact-box">'
        f"<div><h2>{_text(block.title)}</h2>{_paragraphs(block.body)}{action_html}</div>{details}</div>"
    )


def _render_hero(spec: SiteSpec, theme: Theme, hero_image_src: str | None, cta_target: str) -> str:
    kicker = f'<p class="kicker">{escape(spec.tagline)}</p>' if spec.tagline else ""
    copy_html = (
        '<div class="hero-copy">'
        f"{kicker}<h1>{_text(spec.hero.title)}</h1>"
        f'<p class="lead">{_text(spec.hero.subtitle)}</p>'
        f'<a class="btn" href="{cta_target}">{escape(spec.hero.cta)}</a></div>'
    )
    if theme.hero_layout == "full_bleed":
        bg = f'<img src="{escape(hero_image_src)}" alt="{escape(spec.hero.title)}">' if hero_image_src else ""
        return f'<section class="hero"><div class="wrap"><div class="hero-banner">{bg}{copy_html}</div></div></section>'
    art = (
        f'<img src="{escape(hero_image_src)}" alt="{escape(spec.hero.title)}">'
        if hero_image_src
        else '<span class="orb"></span><span class="hill"></span>'
    )
    return f'<section class="hero"><div class="wrap hero-grid">{copy_html}<div class="hero-art">{art}</div></div></section>'


def render_site(spec: SiteSpec, theme: Theme, hero_image_src: str | None = None) -> str:
    """Render a complete, standalone HTML page."""
    labels = NAV_LABELS[theme.language]
    lang = "vi" if theme.language == "Tiếng Việt" else "en"
    active_blocks = spec.resolved_blocks()

    # Assign stable section anchor IDs (first occurrence of a type keeps its clean name).
    seen_types: set[str] = set()
    block_ids: list[str] = []
    for block in active_blocks:
        if block.type not in seen_types:
            seen_types.add(block.type)
            block_ids.append(block.type)
        else:
            block_ids.append(f"block-{re.sub(r'[^a-zA-Z0-9_-]', '', block.id)}")

    nav_items: list[str] = []
    for block, anchor in zip(active_blocks, block_ids):
        if block.type in {"quote", "cta"}:
            continue
        label = labels.get(block.type, block.title or block.type)
        if len(nav_items) < 6:
            nav_items.append(f'<a href="#{anchor}">{escape(label)}</a>')
    nav_links = "".join(nav_items)

    contact_anchor = next((anchor for b, anchor in zip(active_blocks, block_ids) if b.type == "contact"), None)
    first_target = f"#{block_ids[0]}" if block_ids else "#top"
    cta_target = f"#{contact_anchor}" if contact_anchor else first_target

    rendered_blocks: list[str] = []
    alternate = False
    for block, anchor in zip(active_blocks, block_ids):
        if block.type == "contact" and block.variant == "box":
            rendered_blocks.append(
                f'<section class="block" id="{anchor}"><div class="wrap">{_render_contact(block)}</div></section>'
            )
            continue
        css_class = "block alt" if alternate else "block"
        alternate = not alternate
        if block.type == "about":
            inner = _render_about(block)
        elif block.type == "services":
            inner = _render_services(block)
        elif block.type == "process":
            inner = _render_process(block)
        elif block.type == "stats":
            inner = _render_stats(block)
        elif block.type == "pricing":
            inner = _render_pricing(block)
        elif block.type == "quote":
            inner = _render_quote(block)
        elif block.type == "cta":
            inner = _render_cta(block, cta_target)
        elif block.type == "faq":
            inner = _render_faq(block)
        else:
            inner = _render_contact(block)
        rendered_blocks.append(f'<section class="{css_class}" id="{anchor}"><div class="wrap">{inner}</div></section>')

    title = spec.brand + (f" – {spec.tagline}" if spec.tagline else "")
    footer = f"© {datetime.now().year} {escape(spec.brand)}"
    if spec.footer:
        footer += f" · {_text(spec.footer)}"
    contact_block = next((b for b in active_blocks if b.type == "contact"), None)
    nav_cta = (
        f'<a class="btn btn-small" href="{cta_target}">{escape((contact_block.cta if contact_block else "") or spec.contact.cta)}</a>'
        if contact_anchor
        else ""
    )
    body_classes = f"theme-{theme.style} hero-{theme.hero_layout} surface-{theme.surface}"
    hero_html = _render_hero(spec, theme, hero_image_src, cta_target)
    return (
        f'<!doctype html><html lang="{lang}"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width, initial-scale=1">'
        f"<title>{escape(title)}</title>"
        f'<meta name="description" content="{escape(spec.hero.subtitle)}">'
        f"<style>{_css(theme)}</style></head><body class=\"{body_classes}\">"
        f'<header class="nav"><div class="wrap nav-inner"><a class="brand" href="#top">{escape(spec.brand)}</a>'
        f"<nav>{nav_links}</nav>{nav_cta}</div></header>"
        f'<main id="top">{hero_html}'
        f"{''.join(rendered_blocks)}</main><footer><div class=\"wrap\">{footer}</div></footer></body></html>"
    )


def build_bundle(
    spec: SiteSpec,
    theme: Theme,
    hero_image: tuple[bytes, str] | None,
) -> dict[str, bytes]:
    """Files of a standalone site: index.html, site.json and the hero image."""
    files: dict[str, bytes] = {}
    image_name = None
    if hero_image is not None:
        content, extension = hero_image
        image_name = f"hero.{extension}"
        files[image_name] = content
    files["index.html"] = render_site(spec, theme, image_name).encode("utf-8")
    files["site.json"] = (
        '{"spec":' + spec.model_dump_json() + ',"theme":' + theme.model_dump_json() + "}"
    ).encode("utf-8")
    return files


def zip_bundle(files: dict[str, bytes]) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, content in files.items():
            archive.writestr(name, content)
    return buffer.getvalue()


# --- Starting content shown before the first generation ----------------------

_SAMPLES = {
    "Tiếng Việt": {
        'general': ('WEBSITE CỦA BẠN', 'Câu chuyện - Con người - Trải nghiệm', 'Câu chuyện của bạn, bắt đầu từ đây.', 'Mô tả nội dung website bạn muốn tạo.', 'Khám phá thêm'),
        'culture': ('VĂN HÓA XỨ NGHỆ', 'Di sản - Bản sắc - Con người', 'Khám phá nét đẹp văn hóa Nghệ An.', 'Những câu chuyện, phong tục và giá trị văn hóa được lưu truyền qua nhiều thế hệ.', 'Khám phá di sản'),
        "coffee": ("MỘC STUDIO", "Cà phê · Từ vườn đến tách", "Một chút bình yên,\ntrong từng ngụm cà phê.",
                   "Hạt cà phê tuyển chọn, rang thủ công mỗi ngày.", "Khám phá thực đơn"),
        "portfolio": ("LINH NGUYỄN", "Thiết kế · Nghệ thuật · Kể chuyện", "Tạo nên những điều\nđáng để nhớ.",
                      "Nhà thiết kế độc lập, biến ý tưởng táo bạo thành trải nghiệm thương hiệu.", "Xem dự án"),
        "agency": ("NORTH DIGITAL", "Chiến lược · Sáng tạo · Tăng trưởng", "Đưa thương hiệu\ntiến xa hơn.",
                   "Đồng hành cùng doanh nghiệp tạo nên trải nghiệm số khác biệt.", "Khám phá dịch vụ"),
        "restaurant": ("BẾP NHÀ", "Món ngon · Nguyên liệu tươi", "Hương vị thân quen,\ncho ngày thêm vui.",
                       "Món ăn nấu từ nguyên liệu địa phương, ấm áp như ở nhà.", "Xem thực đơn"),
    },
    "English": {
        'general': ('YOUR WEBSITE', 'Stories - People - Experiences', 'Your story starts here.', 'Describe the website you want to create.', 'Explore'),
        'culture': ('NGHE AN CULTURE', 'Heritage - Identity - People', 'Discover the culture of Nghe An.', 'Stories, traditions and local heritage passed down through generations.', 'Explore the heritage'),
        "coffee": ("MOC STUDIO", "Coffee · From farm to cup", "A little moment of calm,\nin every cup.",
                   "Carefully sourced beans, roasted by hand every day.", "See the menu"),
        "portfolio": ("LINH NGUYEN", "Design · Art · Storytelling", "Making things\nworth remembering.",
                      "An independent designer turning bold ideas into brand experiences.", "View projects"),
        "agency": ("NORTH DIGITAL", "Strategy · Creative · Growth", "Move your brand\nforward.",
                   "We help businesses build distinctive digital experiences.", "Explore services"),
        "restaurant": ("HOME KITCHEN", "Fresh food · Local ingredients", "A familiar flavor,\nfor brighter days.",
                       "Made fresh each day with local ingredients.", "View the menu"),
    },
}
_SAMPLE_SECTIONS = {
    "Tiếng Việt": {
        "about": ("Câu chuyện của chúng tôi", "Đây là nội dung mẫu. Mô tả website bạn muốn rồi bấm Tạo website, AI sẽ viết nội dung phù hợp cho bạn."),
        "services": ("Dịch vụ", [("Chất lượng", "Mô tả ngắn về dịch vụ."), ("Tận tâm", "Mô tả ngắn về dịch vụ."), ("Nhanh chóng", "Mô tả ngắn về dịch vụ.")]),
        "process": ("Cách chúng tôi làm việc", [("Lắng nghe", "Tìm hiểu nhu cầu."), ("Thực hiện", "Bắt tay vào làm."), ("Bàn giao", "Hoàn thiện và theo dõi.")]),
        "faq": ("Câu hỏi thường gặp", [("Tôi bắt đầu như thế nào?", "Hãy liên hệ với chúng tôi."), ("Chi phí ra sao?", "Tùy theo nhu cầu của bạn.")]),
        "contact": ("Hãy trò chuyện cùng chúng tôi", "Để lại lời nhắn, chúng tôi sẽ phản hồi sớm.", "Liên hệ"),
    },
    "English": {
        "about": ("Our story", "This is sample content. Describe the website you want and press Generate; the AI will write content for you."),
        "services": ("Services", [("Quality", "A short service description."), ("Care", "A short service description."), ("Speed", "A short service description.")]),
        "process": ("How we work", [("Listen", "Understand your needs."), ("Build", "Get to work."), ("Deliver", "Finish and follow up.")]),
        "faq": ("Frequently asked questions", [("How do I start?", "Get in touch with us."), ("What does it cost?", "It depends on your needs.")]),
        "contact": ("Let's talk", "Leave us a message and we will reply soon.", "Contact us"),
    },
}


def sample_spec(style: str, language: str) -> SiteSpec:
    brand, tagline, title, subtitle, cta = _SAMPLES[language][style]
    sections = _SAMPLE_SECTIONS[language]
    return SiteSpec.model_validate(
        {
            "brand": brand,
            "tagline": tagline,
            "hero": {"title": title, "subtitle": subtitle, "cta": cta},
            "about": {"title": sections["about"][0], "body": sections["about"][1]},
            "services": {
                "title": sections["services"][0],
                "items": [{"title": t, "description": d} for t, d in sections["services"][1]],
            },
            "process": {
                "title": sections["process"][0],
                "items": [{"title": t, "description": d} for t, d in sections["process"][1]],
            },
            "faq": {
                "title": sections["faq"][0],
                "items": [{"question": q, "answer": a} for q, a in sections["faq"][1]],
            },
            "contact": dict(zip(("title", "body", "cta"), sections["contact"], strict=True)),
            "footer": "",
        }
    )
