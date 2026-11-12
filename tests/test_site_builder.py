import io
import json
import unittest
import zipfile

from pydantic import ValidationError

from app.services.site_builder import (
    AI_SITE_SCHEMA,
    GeneratedSiteCopy,
    SiteSpec,
    Theme,
    build_bundle,
    render_site,
    sample_spec,
    zip_bundle,
)
from app.services.sites import SLUG_PATTERN, SiteError, validate_slug

XSS = '<script>alert(1)</script>"\'><img src=x onerror=alert(2)>'


def spec(**overrides) -> SiteSpec:
    data = sample_spec("coffee", "Tiếng Việt").model_dump(mode="json")
    data.update(overrides)
    return SiteSpec.model_validate(data)


class RendererTests(unittest.TestCase):
    def test_every_sample_renders_in_every_theme(self) -> None:
        for style in ("coffee", "portfolio", "agency", "restaurant"):
            for language in ("Tiếng Việt", "English"):
                for palette in ("sage", "blue", "rose", "amber"):
                    html = render_site(
                        sample_spec(style, language),
                        Theme(palette=palette, style=style, language=language),
                    )
                    self.assertTrue(html.startswith("<!doctype html>"))
                    self.assertIn('lang="vi"' if language == "Tiếng Việt" else 'lang="en"', html)

    def test_user_text_is_escaped_everywhere(self) -> None:
        site = spec(
            brand="Brand<b>",
            tagline=XSS[:100],
            hero={"title": XSS[:120], "subtitle": XSS, "cta": "Go<"},
            about={"title": XSS[:80], "body": XSS},
            faq={"title": "Q", "items": [{"question": XSS, "answer": XSS}]},
            footer=XSS,
        )
        html = render_site(site, Theme())
        self.assertNotIn("<script", html)
        self.assertNotIn("<img src=x", html)
        self.assertNotIn("onerror=alert", html.replace("onerror=alert(2)&gt;", ""))
        self.assertIn("&lt;script&gt;", html)

    def test_output_contains_no_javascript(self) -> None:
        html = render_site(spec(), Theme())
        self.assertNotIn("<script", html.lower())
        self.assertNotIn("javascript:", html.lower())

    def test_sections_follow_order_and_hidden_sections_are_omitted(self) -> None:
        html = render_site(spec(sections=["faq", "about"]), Theme())
        self.assertLess(html.index('id="faq"'), html.index('id="about"'))
        self.assertNotIn('id="services"', html)
        self.assertNotIn('id="contact"', html)
        self.assertNotIn('href="#services"', html)

    def test_duplicate_sections_are_rejected(self) -> None:
        with self.assertRaises(ValidationError):
            spec(sections=["about", "about"])

    def test_contact_details_become_safe_links(self) -> None:
        contact = {
            "title": "Contact", "body": "Hi", "cta": "Email us",
            "email": "hello@example.com", "phone": "+84 (28) 123-456", "address": "1 Street",
        }
        html = render_site(spec(contact=contact), Theme())
        self.assertIn('href="mailto:hello@example.com"', html)
        self.assertIn('href="tel:+8428123456"', html)

        for field, value in [("email", 'a@b.c" onclick="x'), ("phone", "javascript:alert(1)")]:
            with self.subTest(field=field), self.assertRaises(ValidationError):
                spec(contact={**contact, field: value})

    def test_hero_image_source_is_used_when_given(self) -> None:
        html = render_site(spec(), Theme(), "hero.jpg")
        self.assertIn('<img src="hero.jpg"', html)
        self.assertNotIn('class="orb"', html)


class BundleTests(unittest.TestCase):
    def test_bundle_is_standalone(self) -> None:
        files = build_bundle(spec(), Theme(palette="rose"), (b"jpg-bytes", "jpg"))
        self.assertEqual(set(files), {"index.html", "hero.jpg", "site.json"})
        self.assertIn(b'src="hero.jpg"', files["index.html"])
        saved = json.loads(files["site.json"])
        self.assertEqual(saved["theme"]["palette"], "rose")
        SiteSpec.model_validate(saved["spec"])

        archive = zipfile.ZipFile(io.BytesIO(zip_bundle(files)))
        self.assertEqual(sorted(archive.namelist()), ["hero.jpg", "index.html", "site.json"])


class AiSchemaTests(unittest.TestCase):
    def test_strict_schema_matches_the_model(self) -> None:
        model_fields = set(GeneratedSiteCopy.model_fields)
        self.assertEqual(set(AI_SITE_SCHEMA["properties"]), model_fields)
        self.assertEqual(set(AI_SITE_SCHEMA["required"]), model_fields)

        def check(node: dict) -> None:
            if node.get("type") == "object":
                self.assertFalse(node["additionalProperties"])
                self.assertEqual(set(node["required"]), set(node["properties"]))
                for child in node["properties"].values():
                    check(child)
            elif node.get("type") == "array":
                check(node["items"])

        check(AI_SITE_SCHEMA)

    def test_generated_copy_never_carries_contact_details(self) -> None:
        data = sample_spec("agency", "English").model_dump(mode="json")
        data["contact"] = {"title": "Talk", "body": "Write to us", "cta": "Contact"}
        del data["sections"], data["hero_image"]
        data["hero_image_prompt"] = "A bright modern office"
        site = GeneratedSiteCopy.model_validate(data).to_spec()
        self.assertEqual((site.contact.email, site.contact.phone, site.contact.address), ("", "", ""))
        self.assertIsNone(site.hero_image)


class SlugTests(unittest.TestCase):
    def test_slug_rules(self) -> None:
        self.assertEqual(validate_slug("  Moc-Coffee "), "moc-coffee")
        for bad in ["-start", "end-", "cà-phê", "a_b", "x" * 64, ""]:
            with self.subTest(bad=bad), self.assertRaises(SiteError):
                validate_slug(bad)
        self.assertTrue(SLUG_PATTERN.match("a"))


if __name__ == "__main__":
    unittest.main()
