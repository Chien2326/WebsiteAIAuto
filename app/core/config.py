import os
from dotenv import load_dotenv


load_dotenv()

APP_ENV = os.getenv("APP_ENV", "development").strip().lower()
SESSION_SECRET = os.getenv("SESSION_SECRET", "dev-only-change-this-session-secret")
PROVIDER_KEY_ENCRYPTION_SECRET = os.getenv("PROVIDER_KEY_ENCRYPTION_SECRET", "").strip() or SESSION_SECRET
SIGNUP_CREDIT_HMAC_SECRET = os.getenv("SIGNUP_CREDIT_HMAC_SECRET", "").strip() or SESSION_SECRET
DATABASE_URL = os.getenv("DATABASE_URL", "").strip() or None
POLLINATIONS_API_KEY = os.getenv("POLLINATIONS_API_KEY", "").strip() or None
POLLINATIONS_IMAGE_MODEL = os.getenv(
    "POLLINATIONS_IMAGE_MODEL",
    "tongyi-mai/z-image-turbo",
).strip()
POLLINATIONS_TEXT_MODEL = os.getenv(
    "POLLINATIONS_TEXT_MODEL",
    "openai/gpt-5.4-nano",
).strip()
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "").strip() or None
GEMINI_IMAGE_MODEL = os.getenv(
    "GEMINI_IMAGE_MODEL",
    "gemini-2.5-flash-image",
).strip()
GEMINI_TEXT_MODEL = os.getenv(
    "GEMINI_TEXT_MODEL",
    "gemini-2.5-flash",
).strip()
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "").strip() or None
OPENAI_IMAGE_MODEL = os.getenv(
    "OPENAI_IMAGE_MODEL",
    "gpt-image-2.5-flare",
).strip()
OPENAI_TEXT_MODEL = os.getenv(
    "OPENAI_TEXT_MODEL",
    "gpt-4.1-mini",
).strip()
AGNES_API_KEY = os.getenv("AGNES_API_KEY", "").strip() or None
AGNES_API_BASE_URL = os.getenv(
    "AGNES_API_BASE_URL",
    "https://apihub.agnes-ai.com/v1",
).strip().rstrip("/")
KIE_API_KEY = os.getenv("KIE_API_KEY", "").strip() or None
KIE_API_BASE_URL = os.getenv("KIE_API_BASE_URL", "https://api.kie.ai").strip().rstrip("/")
GROQ_API_KEY = os.getenv("GROQ_API_KEY", "").strip() or None
GROQ_API_BASE_URL = os.getenv(
    "GROQ_API_BASE_URL", "https://api.groq.com/openai/v1"
).strip().rstrip("/")
CLOUDFLARE_ACCOUNT_ID = os.getenv(
    "CLOUDFLARE_ACCOUNT_ID", "0dcc3a3b9d4b6ac3a3547a13e4b13f14"
).strip()
CLOUDFLARE_API_TOKEN = os.getenv("CLOUDFLARE_API_TOKEN", "").strip() or None
DEMO_AUTH_ENABLED = (
    os.getenv("DEMO_AUTH_ENABLED", "true" if APP_ENV != "production" else "false")
    .strip()
    .lower()
    == "true"
)
AUTO_MIGRATE = os.getenv("AUTO_MIGRATE", "true").strip().lower() == "true"
SESSION_HTTPS_ONLY = os.getenv(
    "SESSION_HTTPS_ONLY",
    "true" if APP_ENV == "production" else "false",
).strip().lower() == "true"

if APP_ENV == "production" and SESSION_SECRET == "dev-only-change-this-session-secret":
    raise RuntimeError("SESSION_SECRET must be configured when APP_ENV=production")

if APP_ENV == "production" and DEMO_AUTH_ENABLED:
    raise RuntimeError("DEMO_AUTH_ENABLED must be false when APP_ENV=production")

if APP_ENV == "production" and DATABASE_URL is None:
    raise RuntimeError("DATABASE_URL must be configured when APP_ENV=production")
# --- Payments ---------------------------------------------------------------
# Public origin of this app, used to build gateway return/notification URLs.
PUBLIC_BASE_URL = os.getenv("PUBLIC_BASE_URL", "http://localhost:8000").strip().rstrip("/")

VNPAY_TMN_CODE = os.getenv("VNPAY_TMN_CODE", "").strip() or None
VNPAY_HASH_SECRET = os.getenv("VNPAY_HASH_SECRET", "").strip() or None
VNPAY_PAYMENT_URL = os.getenv(
    "VNPAY_PAYMENT_URL", "https://sandbox.vnpayment.vn/paymentv2/vpcpay.html"
).strip()

MOMO_PARTNER_CODE = os.getenv("MOMO_PARTNER_CODE", "").strip() or None
MOMO_ACCESS_KEY = os.getenv("MOMO_ACCESS_KEY", "").strip() or None
MOMO_SECRET_KEY = os.getenv("MOMO_SECRET_KEY", "").strip() or None
MOMO_ENDPOINT = os.getenv(
    "MOMO_ENDPOINT", "https://test-payment.momo.vn/v2/gateway/api/create"
).strip()

PAYOS_CLIENT_ID = os.getenv("PAYOS_CLIENT_ID", "").strip() or None
PAYOS_API_KEY = os.getenv("PAYOS_API_KEY", "").strip() or None
PAYOS_CHECKSUM_KEY = os.getenv("PAYOS_CHECKSUM_KEY", "").strip() or None
PAYOS_API_URL = os.getenv("PAYOS_API_URL", "https://api-merchant.payos.vn").strip().rstrip("/")


# A fake gateway requires an explicit opt-in and is only available in development.
def payment_mock_enabled(app_env: str, configured: str | None) -> bool:
    return app_env.strip().lower() == "development" and (configured or "").strip().lower() == "true"


_payment_mock_setting = os.getenv("PAYMENT_MOCK_ENABLED")
PAYMENT_MOCK_ENABLED = payment_mock_enabled(APP_ENV, _payment_mock_setting)
if (_payment_mock_setting or "").strip().lower() == "true" and APP_ENV != "development":
    raise RuntimeError("PAYMENT_MOCK_ENABLED can only be enabled when APP_ENV=development")

# --- Email (SMTP) -------------------------------------------------------------
# Any SMTP provider works (Resend, Brevo, Amazon SES, Zoho, Google Workspace...).
# Without SMTP_HOST, emails are written to the server log instead (development).
SMTP_HOST = os.getenv("SMTP_HOST", "").strip() or None
SMTP_PORT = int(os.getenv("SMTP_PORT", "587").strip() or 587)
SMTP_USERNAME = os.getenv("SMTP_USERNAME", "").strip() or None
SMTP_PASSWORD = os.getenv("SMTP_PASSWORD", "") or None
# "starttls" (port 587), "ssl" (port 465) or "none" (local testing only).
SMTP_SECURITY = os.getenv("SMTP_SECURITY", "starttls").strip().lower()
EMAIL_FROM = os.getenv("EMAIL_FROM", "C9Studio <no-reply@localhost>").strip()
# New password accounts must confirm their email before generating content,
# buying credits or publishing websites (limits free-credit abuse).
REQUIRE_EMAIL_VERIFICATION = (
    os.getenv("REQUIRE_EMAIL_VERIFICATION", "true").strip().lower() == "true"
)
if SMTP_SECURITY not in {"starttls", "ssl", "none"}:
    raise RuntimeError("SMTP_SECURITY must be starttls, ssl or none")
if APP_ENV == "production" and SMTP_HOST is None:
    raise RuntimeError("SMTP_HOST must be configured when APP_ENV=production")
