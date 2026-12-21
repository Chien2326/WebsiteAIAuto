"""Website specs and the static HTML renderer.

A site is a validated JSON spec (content + section order) plus a theme. The same
renderer produces the editor preview, the downloadable ZIP and the published
page, so all three always match. Every user or AI supplied string is HTML
escaped and the output contains no JavaScript.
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
PaletteKey = Literal["sage", "blue", "rose", "amber", "terracotta", "night"]
StyleKey = Literal["general", "culture", "coffee", "portfolio", "agency", "restaurant"]
LanguageKey = Literal["Tiếng Việt", "English"]
PHONE_PATTERN = re.compile(r"^[0-9+().\-\s]*$")
EMAIL_PATTERN = re.compile(r"^[^@\s<>\"']+@[^@\s<>\"']+\.[^@\s<>\"']+$")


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


class SiteSpec(SiteContent):
    contact: Contact
    # Visible sections in display order; the hero is always first.
    sections: list[SectionKey] = Field(default_factory=lambda: list(SECTION_KEYS))
    hero_image: HeroImage | None = None

    @model_validator(mode="after")
    def unique_sections(self) -> "SiteSpec":
        if len(set(self.sections)) != len(self.sections):
            raise ValueError("Mỗi section chỉ được xuất hiện một lần.")
        return self


class GeneratedSiteCopy(SiteContent):
    """What the text model returns: site copy plus a prompt for the hero image."""

    contact: ContactCopy
    hero_image_prompt: str = Field(min_length=1, max_length=400)

    def to_spec(self) -> SiteSpec:
        data = self.model_dump(exclude={"hero_image_prompt"})
        return SiteSpec.model_validate(data)


class Theme(_Strict):
    palette: PaletteKey = "sage"
    style: StyleKey = "general"
    language: LanguageKey = "Tiếng Việt"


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
STYLES: dict[str, dict[str, str]] = {
    "general": {"heading": _SANS, "radius": "12px", "weight": "650", "tracking": "-0.5px"},
    "culture": {"heading": 'Georgia, "Times New Roman", serif', "radius": "12px",
                "weight": "600", "tracking": "-0.3px"},
    "coffee": {"heading": 'Georgia, "Times New Roman", serif', "radius": "18px",
               "weight": "600", "tracking": "-0.5px"},
    "restaurant": {"heading": '"Palatino Linotype", Palatino, Georgia, serif', "radius": "12px",
                   "weight": "700", "tracking": "-0.3px"},
    "portfolio": {"heading": _SANS, "radius": "4px", "weight": "500", "tracking": "-1.5px"},
    "agency": {"heading": _SANS, "radius": "10px", "weight": "800", "tracking": "-1px"},
}
NAV_LABELS = {
    "Tiếng Việt": {"about": "Giới thiệu", "services": "Dịch vụ", "process": "Quy trình",
                   "faq": "Hỏi đáp", "contact": "Liên hệ"},
    "English": {"about": "About", "services": "Services", "process": "Process",
                "faq": "FAQ", "contact": "Contact"},
}


def _css(theme: Theme) -> str:
    p = PALETTES[theme.palette]
    s = STYLES[theme.style]
    return f"""
:root{{--bg:{p['bg']};--surface:{p['surface']};--text:{p['text']};--muted:{p['muted']};
--accent:{p['accent']};--on-accent:{p['on_accent']};--art1:{p['art1']};--art2:{p['art2']};
--radius:{s['radius']};--heading:{s['heading']};--body:{_SANS}}}
*{{box-sizing:border-box;margin:0;padding:0}}
html{{scroll-behavior:smooth}}
body{{background:var(--bg);color:var(--text);font-family:var(--body);line-height:1.65;font-size:17px}}
h1,h2,h3{{font-family:var(--heading);font-weight:{s['weight']};letter-spacing:{s['tracking']};line-height:1.15}}
a{{color:inherit}}
.wrap{{width:min(1120px,100% - 40px);margin:0 auto}}
.nav{{position:sticky;top:0;z-index:5;background:color-mix(in srgb,var(--bg) 92%,transparent);
backdrop-filter:blur(8px);border-bottom:1px solid color-mix(in srgb,var(--text) 10%,transparent)}}
.nav-inner{{display:flex;align-items:center;gap:24px;min-height:68px}}
.brand{{font-family:var(--heading);font-size:20px;font-weight:700;text-decoration:none;margin-right:auto}}
.nav nav{{display:flex;gap:22px;font-size:15px}}
.nav nav a{{text-decoration:none;color:var(--muted)}}
.nav nav a:hover{{color:var(--text)}}
.btn{{display:inline-block;padding:13px 24px;border-radius:var(--radius);background:var(--accent);
color:var(--on-accent);font-weight:600;text-decoration:none;font-size:15px}}
.btn-small{{padding:9px 16px;font-size:14px}}
.hero{{padding:84px 0 72px}}
.hero-grid{{display:grid;grid-template-columns:1.1fr .9fr;gap:56px;align-items:center}}
.kicker{{color:var(--accent);font-size:13px;font-weight:700;letter-spacing:2px;text-transform:uppercase;margin-bottom:16px}}
.hero h1{{font-size:clamp(36px,5.4vw,62px);margin-bottom:20px}}
.lead{{color:var(--muted);font-size:19px;max-width:560px;margin-bottom:30px}}
.hero-art{{aspect-ratio:4/3.4;border-radius:calc(var(--radius) * 1.6);overflow:hidden;position:relative;
background:linear-gradient(160deg,var(--art1),var(--art2))}}
.hero-art img{{width:100%;height:100%;object-fit:cover;display:block}}
.hero-art .orb{{position:absolute;width:46%;aspect-ratio:1;border-radius:50%;background:var(--surface);
opacity:.75;top:14%;right:12%}}
.hero-art .hill{{position:absolute;inset:auto -10% -30% -10%;height:62%;border-radius:50% 50% 0 0;background:var(--accent);opacity:.85}}
.theme-culture .hero{{padding-top:64px}}
.theme-culture .hero-grid{{grid-template-columns:1fr;gap:34px}}
.theme-culture .hero h1{{max-width:16ch;font-size:clamp(40px,7vw,82px)}}
.theme-culture .hero-art{{aspect-ratio:2.15/1;border-radius:4px}}
.theme-culture .hero-art .orb{{width:26%;right:10%;top:12%}}
.theme-culture .hero-art .hill{{height:42%}}
.theme-portfolio .hero-grid{{grid-template-columns:.9fr 1.1fr}}
.theme-portfolio .hero-art{{aspect-ratio:1/1;border-radius:4px}}
.theme-agency .hero-art{{border-radius:24px 4px 24px 4px}}
.theme-night .card{{background:var(--surface)}}
section.block{{padding:76px 0}}
section.alt{{background:var(--surface)}}
.block h2{{font-size:clamp(28px,3.6vw,40px);margin-bottom:18px}}
.prose{{max-width:760px;color:var(--muted);font-size:18px}}
.prose p+p{{margin-top:14px}}
.cards{{display:grid;grid-template-columns:repeat(auto-fit,minmax(240px,1fr));gap:20px;margin-top:34px}}
.card{{background:var(--bg);border:1px solid color-mix(in srgb,var(--text) 10%,transparent);
border-radius:var(--radius);padding:26px}}
section.alt .card{{background:color-mix(in srgb,var(--bg) 70%,var(--surface))}}
.card h3{{font-size:21px;margin-bottom:8px}}
.card p{{color:var(--muted);font-size:16px}}
.step-no{{display:inline-grid;place-items:center;width:36px;height:36px;border-radius:50%;
background:var(--accent);color:var(--on-accent);font-weight:700;font-size:15px;margin-bottom:14px}}
.faq{{margin-top:28px;max-width:820px}}
.faq details{{border-bottom:1px solid color-mix(in srgb,var(--text) 14%,transparent);padding:18px 0}}
.faq summary{{cursor:pointer;font-weight:600;font-size:18px}}
.faq details p{{color:var(--muted);margin-top:10px}}
.contact-box{{background:var(--accent);color:var(--on-accent);border-radius:calc(var(--radius) * 1.6);
padding:56px clamp(24px,5vw,64px);display:grid;grid-template-columns:1.3fr 1fr;gap:36px;align-items:center}}
.contact-box h2{{color:var(--on-accent)}}
.contact-box p{{opacity:.88}}
.contact-box .btn{{background:var(--on-accent);color:var(--accent)}}
.contact-lines{{list-style:none;display:grid;gap:10px;font-size:16px}}
.contact-lines a{{text-decoration:none;border-bottom:1px solid currentColor}}
footer{{padding:34px 0;color:var(--muted);font-size:14px;text-align:center}}
@media (max-width:820px){{
.nav nav{{display:none}}
.hero{{padding:48px 0}}
.hero-grid,.contact-box{{grid-template-columns:1fr}}
section.block{{padding:56px 0}}
body{{font-size:16px}}
}}
"""


def _text(value: str) -> str:
    """Escape text and keep the author's line breaks."""
    return escape(value).replace("\n", "<br>")


def _paragraphs(value: str) -> str:
    parts = [part.strip() for part in re.split(r"\n\s*\n", value) if part.strip()]
    return "".join(f"<p>{_text(part)}</p>" for part in parts)


def _items(section: ItemsSection, numbered: bool) -> str:
    cards = []
    for index, item in enumerate(section.items, start=1):
        number = f'<span class="step-no">{index}</span>' if numbered else ""
        cards.append(
            f'<article class="card">{number}<h3>{_text(item.title)}</h3>'
            f"<p>{_text(item.description)}</p></article>"
        )
    return f'<div class="cards">{"".join(cards)}</div>'


def _contact_section(contact: Contact) -> str:
    lines = []
    if contact.email:
        lines.append(
            f'<li>✉ <a href="mailto:{escape(quote(contact.email, safe="@.+-_"))}">'
            f"{escape(contact.email)}</a></li>"
        )
    if contact.phone:
        tel = re.sub(r"[^0-9+]", "", contact.phone)
        lines.append(f'<li>☎ <a href="tel:{escape(tel)}">{escape(contact.phone)}</a></li>')
    if contact.address:
        lines.append(f"<li>⌂ {_text(contact.address)}</li>")
    if contact.email:
        action = (
            f'<a class="btn" href="mailto:{escape(quote(contact.email, safe="@.+-_"))}">'
            f"{escape(contact.cta)}</a>"
        )
    elif contact.phone:
        action = f'<a class="btn" href="tel:{escape(re.sub(r"[^0-9+]", "", contact.phone))}">{escape(contact.cta)}</a>'
    else:
        action = ""
    details = f'<ul class="contact-lines">{"".join(lines)}</ul>' if lines else ""
    return (
        '<section class="block" id="contact"><div class="wrap"><div class="contact-box">'
        f"<div><h2>{_text(contact.title)}</h2>{_paragraphs(contact.body)}"
        f'<div style="margin-top:24px">{action}</div></div>{details}</div></div></section>'
    )


def render_site(spec: SiteSpec, theme: Theme, hero_image_src: str | None = None) -> str:
    """Render a complete, standalone HTML page."""
    labels = NAV_LABELS[theme.language]
    lang = "vi" if theme.language == "Tiếng Việt" else "en"
    nav_links = "".join(
        f'<a href="#{key}">{escape(labels[key])}</a>' for key in spec.sections
    )
    first_target = f"#{spec.sections[0]}" if spec.sections else "#top"
    cta_target = "#contact" if "contact" in spec.sections else first_target
    art = (
        f'<img src="{escape(hero_image_src)}" alt="{escape(spec.hero.title)}">'
        if hero_image_src
        else '<span class="orb"></span><span class="hill"></span>'
    )

    blocks: list[str] = []
    alternate = False
    for key in spec.sections:
        if key == "contact":
            blocks.append(_contact_section(spec.contact))
            continue
        css_class = "block alt" if alternate else "block"
        alternate = not alternate
        if key == "about":
            inner = f"<h2>{_text(spec.about.title)}</h2><div class=\"prose\">{_paragraphs(spec.about.body)}</div>"
        elif key == "services":
            inner = f"<h2>{_text(spec.services.title)}</h2>{_items(spec.services, numbered=False)}"
        elif key == "process":
            inner = f"<h2>{_text(spec.process.title)}</h2>{_items(spec.process, numbered=True)}"
        else:
            questions = "".join(
                f"<details><summary>{_text(item.question)}</summary><p>{_text(item.answer)}</p></details>"
                for item in spec.faq.items
            )
            inner = f'<h2>{_text(spec.faq.title)}</h2><div class="faq">{questions}</div>'
        blocks.append(f'<section class="{css_class}" id="{key}"><div class="wrap">{inner}</div></section>')

    title = spec.brand + (f" – {spec.tagline}" if spec.tagline else "")
    footer = f"© {datetime.now().year} {escape(spec.brand)}"
    if spec.footer:
        footer += f" · {_text(spec.footer)}"
    nav_cta = (
        f'<a class="btn btn-small" href="{cta_target}">{escape(spec.contact.cta)}</a>'
        if "contact" in spec.sections
        else ""
    )
    return (
        f'<!doctype html><html lang="{lang}"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width, initial-scale=1">'
        f"<title>{escape(title)}</title>"
        f'<meta name="description" content="{escape(spec.hero.subtitle)}">'
        f"<style>{_css(theme)}</style></head><body class=\"theme-{theme.style}\">"
        f'<header class="nav"><div class="wrap nav-inner"><a class="brand" href="#top">{escape(spec.brand)}</a>'
        f"<nav>{nav_links}</nav>{nav_cta}</div></header>"
        f'<main id="top"><section class="hero"><div class="wrap hero-grid"><div>'
        + (f'<p class="kicker">{escape(spec.tagline)}</p>' if spec.tagline else "")
        + f"<h1>{_text(spec.hero.title)}</h1><p class=\"lead\">{_text(spec.hero.subtitle)}</p>"
        f'<a class="btn" href="{cta_target}">{escape(spec.hero.cta)}</a></div>'
        f'<div class="hero-art">{art}</div></div></section>'
        f"{''.join(blocks)}</main><footer><div class=\"wrap\">{footer}</div></footer></body></html>"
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
