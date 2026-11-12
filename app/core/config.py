import os
from dotenv import load_dotenv


load_dotenv()

APP_ENV = os.getenv("APP_ENV", "development").strip().lower()
SESSION_SECRET = os.getenv("SESSION_SECRET", "dev-only-change-this-session-secret")
DATABASE_URL = os.getenv("DATABASE_URL", "").strip() or None
POLLINATIONS_API_KEY = os.getenv("POLLINATIONS_API_KEY", "").strip() or None
POLLINATIONS_IMAGE_MODEL = os.getenv(
    "POLLINATIONS_IMAGE_MODEL",
    "tongyi-mai/z-image-turbo",
).strip()
POLLINATIONS_VIDEO_MODEL = os.getenv(
    "POLLINATIONS_VIDEO_MODEL",
    "google/veo-3.1-fast",
).strip()
POLLINATIONS_TEXT_MODEL = os.getenv(
    "POLLINATIONS_TEXT_MODEL",
    "openai/gpt-5.4-nano",
).strip()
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

# A fake gateway for development and demos: no money moves.
PAYMENT_MOCK_ENABLED = (
    os.getenv("PAYMENT_MOCK_ENABLED", "true" if APP_ENV != "production" else "false")
    .strip()
    .lower()
    == "true"
)
if APP_ENV == "production" and PAYMENT_MOCK_ENABLED:
    raise RuntimeError("PAYMENT_MOCK_ENABLED must be false when APP_ENV=production")
