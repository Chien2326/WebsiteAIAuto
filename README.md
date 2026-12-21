# C9Studio

The web interface is a React single-page application. FastAPI serves its production build and provides the authentication and admin APIs.
Use Node.js 22 LTS for frontend development and production builds.

## Local development

After changing Python dependencies, install them with
`venv\Scripts\python.exe -m pip install -r requirements.txt` before starting FastAPI.

1. In one PowerShell window, start FastAPI from the project root:

   ```powershell
   venv\Scripts\python.exe -m uvicorn app.main:app --reload
   ```

2. In another PowerShell window, start Vite:

   ```powershell
   cd frontend
   npm install
   npm run dev
   ```

3. Open the Vite URL shown in the terminal (normally `http://localhost:5173`). Vite proxies `/api` requests to FastAPI on port 8000.

Video generation uses Agnes AI's asynchronous `agnes-video-2.5-flash` API.
Configure the API key only on the backend, in the project-root `.env`:

```dotenv
AGNES_API_KEY=<your-Agnes-API-key>
AGNES_API_BASE_URL=https://apihub.agnes-ai.com/v1
```

Restart the backend after saving the environment variables. The app creates an
Agnes video task, polls it until completion, downloads the MP4 to
`storage/generations/`, and exposes it in the generation library. The UI
supports 720p, 4–12 seconds, and the model's supported aspect ratios.
Explicit Agnes queue-full responses are retried with bounded backoff for up to
about 15 minutes; other temporary provider errors are reported without
resubmitting a task whose creation may have succeeded.
Agnes' published trial pricing and promotions depend on the account and may
change; check the current billing details in the Agnes console before use.

See the [Agnes Video 2.5 Flash API documentation](https://wiki.agnes-ai.com/en/docs/agnes-video-25-flash.md)
for request parameters, model limits, and billing.

Kie AI is also available as the PixVerse V7 text-to-video provider. Set
`KIE_API_KEY` in the project-root `.env` (and optionally `KIE_API_BASE_URL`,
which defaults to `https://api.kie.ai`), then restart FastAPI or recreate the
Docker app. The model appears in the video model selector when the key is set.
Kie bills its API usage to the Kie account separately from C9Studio credits.
The app polls Kie's asynchronous task, downloads the completed MP4, and saves
it to the generation library so it does not depend on Kie's expiring result URL.
PixVerse V7 audio can be enabled or disabled, with prompt guidance for music,
ambience, and voiceover. Voice language, voice character, and narration are
sent as generation instructions; Kie's endpoint does not expose a fixed voice ID.
Image and website model pickers expose only providers wired to their
generation flows. Image generation supports Pollinations and Kie AI; website
copy supports Pollinations, Kie AI and Groq. Kie image generation uses Qwen3
Text to Image; Kie website copy uses GPT 5.2 chat completions. For Groq sites,
the optional hero image uses Pollinations when configured.
For Groq website copy, set `GROQ_API_KEY` in the project-root `.env`; the
website model picker then sends the structured site-copy request to Groq's
OpenAI-compatible chat completions API. Groq uses its GPT OSS 20B model for
schema-constrained JSON output.

See Kie's [PixVerse V7 text-to-video API](https://docs.kie.ai/market/pixverse/v7-text-to-video),
[task creation guide](https://docs.kie.ai/), and [task status API](https://docs.kie.ai/market/common/get-task-detail)
for parameters and account billing details.

## Production / single-server mode

Build React, then start FastAPI:

```powershell
cd frontend
npm install
npm run build
cd ..
venv\Scripts\python.exe -m uvicorn app.main:app
```

FastAPI serves the React app and hashed assets from `frontend/dist`. Configure PostgreSQL and the application secrets in `.env` before enabling registration or deploying.

## Data organization and database connection

The browser never connects directly to PostgreSQL. The data flow is:

1. The React app in `frontend/src` sends same-origin requests to `/api/...`.
   During development, Vite proxies these requests to FastAPI on port 8000.
2. FastAPI routes in `app/api` validate requests and call business logic in
   `app/services`; page routes and admin pages are wired in `app/routers` and
   `frontend/src/App.jsx`.
3. Services use the PostgreSQL connection pool from
   `app/database/connection.py`. The pool is created during app startup from
   `DATABASE_URL`; credentials and database secrets stay on the server.

PostgreSQL stores structured records in these main groups:

| Data | Main tables | What is stored |
|---|---|---|
| Accounts and access | `users`, `roles`, `user_tokens` | User profiles, roles, and hashed one-time email/password tokens |
| AI generations and credits | `ai_generations`, `generation_assets`, `ai_models`, `credit_transactions` | Generation requests/status, asset metadata, model information, and the credit ledger |
| Websites | `websites`, `website_versions` | Website ownership, published slug, current version, and version metadata |
| Payments | `plans`, `subscriptions`, `transactions`, `payment_events` | Packages, payment status, and gateway events used to prevent duplicate processing |
| Site content and support | `posts`, `contact_messages` | News/guides and contact form submissions |

Authentication uses a signed session cookie. The cookie identifies the user;
the account and current role are checked against PostgreSQL by the backend.
Generated image/video files are stored under `storage/generations/`; saved
website bundles are stored under `storage/sites/<website-id>/v<n>/`. The
database keeps their metadata and relative storage paths, not the file bytes.
Back up PostgreSQL and `storage/` together so records do not point to missing
files.

Set `DATABASE_URL` in the project-root `.env` to a PostgreSQL connection string,
for example:

```dotenv
DATABASE_URL=postgresql://<user>:<password>@localhost:5432/<database>
```

Create the database and user in PostgreSQL first, or use `docker compose up
--build` to start the included PostgreSQL service and app with persistent
`db-data` and `storage` volumes. If `DATABASE_URL` is unset, the app has no
database pool: local demo authentication may be available, but database-backed
accounts and application data are not persisted.

## Database and migrations

The schema lives in numbered SQL files in `migrations/`. FastAPI applies pending
migrations at startup when `DATABASE_URL` is configured
(`AUTO_MIGRATE=true`, the default). Migrations run in order, each in its own
transaction, and applied versions are recorded in `schema_migrations`; an
advisory lock prevents concurrent app instances from applying the same
migration simultaneously. To run them by hand:

```powershell
venv\Scripts\python.exe -m app.migrate
```

A database created earlier from `database.txt` (now `0001_initial.sql`) is
detected and only the newer migrations run. Never edit an applied migration;
add a new numbered SQL file.

Generated files are kept under `storage/` (generation outputs and published
website bundles); PostgreSQL stores the records that reference them. Keep
`storage/` on persistent disk and include it in backups. Contact form messages
are stored in `contact_messages` and handled from the admin area.

## Public pages and news

Visitors see a home page, `/about`, `/faq`, `/terms`, `/privacy` and the
news/guides section `/news`. Posts live in the `posts` table (migration 0004
adds five starter guides) and are written, published or deleted by admins
under `/admin/posts`. Post bodies are plain text (`## ` headings, `- ` lists)
rendered as text, never as HTML. Review the terms and privacy pages with
someone qualified before launch; they describe the app's actual data handling
but are not legal advice.

## Accounts and email

Transactional emails (verify email, reset password, password-changed alert,
payment receipt) are sent over SMTP, so any provider works: Resend, Brevo,
Amazon SES, Zoho Mail, Google Workspace... Set `SMTP_HOST`, `SMTP_PORT`,
`SMTP_USERNAME`, `SMTP_PASSWORD`, `SMTP_SECURITY` and `EMAIL_FROM` in `.env`
(see `.env.example`); SMTP is required when `APP_ENV=production`. For good
deliverability, send from your own domain and add the SPF/DKIM DNS records your
provider gives you. In development, without `SMTP_HOST`, each email (with its
link) is written to the server log instead.

- New password accounts must verify their email before generating content,
  buying credits or publishing websites (`REQUIRE_EMAIL_VERIFICATION=true`).
- Email verification codes contain 6 digits, last 10 minutes, and allow at
  most 8 guesses per code. Reset links last 1 hour. Both are single-use and
  only their SHA-256 hash is stored (`user_tokens`).
- "Forgot password" answers the same way whether or not the email exists.
- Changing or resetting the password, or "sign out everywhere", bumps
  `users.session_version`, which signs out every other session.
- `/account` lets users edit their name, change or create a password, sign
  out other devices, download their data as JSON and delete their account.
  Deletion anonymizes the user row, deletes generated files and websites, and
  keeps payments and the credit ledger for accounting.

## Pollinations image generation

1. Create a secret API key at [Pollinations](https://enter.pollinations.ai/keys).
2. Set `POLLINATIONS_API_KEY` in the server's `.env` file and restart FastAPI. Keep this key on the server; do not put it in frontend environment variables or commit it.
3. Sign in, open **Tạo ảnh**, enter a prompt, choose a style, aspect ratio, and number of images, then select **Tạo hình ảnh**.

The image endpoint uses Pollinations' `tongyi-mai/z-image-turbo` model by default. Override it with `POLLINATIONS_IMAGE_MODEL` if needed. Requests are sent through FastAPI, and generated images are saved with their prompt and settings before being returned to the browser for preview and download. Pollinations API key budgets and model pricing apply; check your key's permissions and Pollen balance in your Pollinations account.

The video studio accepts up to 10 uploaded images and uses FFmpeg locally to
render them as a silent MP4 slideshow. Images are processed by the application
server and are not sent to an AI video provider.

The website studio writes a one-page site with the Pollinations chat-completions
API (`openai/gpt-5.4-nano` by default; override with `POLLINATIONS_TEXT_MODEL`).
The model returns a structured spec (hero, about, services, process, FAQ,
contact, footer) that FastAPI validates; it is told not to invent reviews,
prices, statistics or contact details. Optionally the same job generates a
hero photo (+1 credit; refunded if that image fails). Users edit every field,
reorder or hide sections, and can pick any image from their library as the
hero.

All previews, ZIP downloads and published pages come from one server-side
renderer (`app/services/site_builder.py`). It escapes every string and emits
static HTML/CSS with no JavaScript. The editor preview runs in a sandboxed
iframe that cannot execute scripts.

Saving a website stores an immutable version under `storage/sites/` and in
`website_versions`. Publishing serves the current version at `/s/<slug>/` with a
restrictive Content-Security-Policy; only `index.html` and the hero image are
public. Each account can keep up to 10 websites; deleting one frees its slug.

## Payments (VNPay, MoMo, payOS)

Users buy one-off credit packages (defined in `app/core/billing.py`) on
`/pricing`. Every gateway whose keys are set in `.env` is offered; see
`.env.example`. The flow:

1. `POST /api/payments` creates a `pending` row in `transactions` and returns
   the gateway checkout URL.
2. The gateway notifies the server, which verifies the signature, records the
   event in `payment_events` (duplicates are ignored), checks the amount and
   credits the user once, with a `topup` row in the credit ledger.
   - VNPay IPN: `GET {PUBLIC_BASE_URL}/api/payments/ipn/vnpay` (configure it in
     the VNPay merchant portal). Replies use VNPay's `RspCode` codes.
   - MoMo IPN: `POST /api/payments/ipn/momo` (sent automatically as `ipnUrl`).
   - payOS webhook: `POST /api/payments/webhook/payos` (set it in the payOS
     dashboard). payOS return URLs are unsigned, so the result page also
     confirms the status through the payOS API.
3. The user returns to `/payments/<id>`, which updates when the payment is
   confirmed. Return URLs never credit anything by themselves.

Gateways must reach `PUBLIC_BASE_URL` to send notifications. For local testing
with the VNPay or MoMo sandbox, expose port 8000 with a tunnel (for example
ngrok) and set `PUBLIC_BASE_URL` to the tunnel URL. payOS has no sandbox; test
with a small real amount. Before going live, run one sandbox payment per
gateway: the MoMo IPN signature field list was taken from MoMo's official
sample code because its documentation site could not be checked automatically.

With `PAYMENT_MOCK_ENABLED=true` (development only; refused in production) a
"Thanh toán thử" method completes the whole flow without moving money.

Users see their balance, payments and credit history on `/billing`. Admins see
statistics, users (search, lock, role, credit adjustments recorded in the
ledger), payments and contact messages under `/admin`.

## Docker

```powershell
docker compose up --build
```

starts PostgreSQL and the app on http://localhost:8000. Put `SESSION_SECRET`
and any AI/payment keys in `.env`. Data is kept in the `db-data` and `storage`
volumes. `GET /api/health` reports app and database status. CI
(`.github/workflows/ci.yml`) runs the tests, applies migrations to a fresh
PostgreSQL twice, builds the frontend, and builds the Docker image.

## Credits

Every generation is charged in credits, priced on the server in `app/core/credits.py`:

| Generation | Cost |
|---|---|
| Image | 1 credit per image (1–4 per request) |
| Video | 2 credits per second (5 s = 10, 10 s = 20) |
| Website | 2 credits |

New accounts start with 10 credits (the `users.credits_balance` default, recorded
in the ledger by the signup trigger). A request is charged before the provider is
called and refunded automatically if the provider fails or the result cannot be
saved. When only some images in a request succeed, the unused credits are
refunded. Each charge and refund is a row in `credit_transactions`, so
`SELECT * FROM v_credit_balance_mismatch` must stay empty.

A user can have at most 3 generations in progress, and at most 1 video.
Generations still `processing` after 15 minutes (45 minutes for Colab video
jobs), or `queued` after 30 minutes, for example after a server restart, are
marked `failed` and refunded by a background task that runs every 5 minutes.

## Generation jobs and library

`POST /api/image/generate`, `/api/video/generate` and `/api/website/generate`
charge credits and return `202 Accepted` immediately with the new generation
(`status: "queued"`). The provider call runs in the background; the generation
moves to `processing` and then `completed` (with `assets`) or `failed` (with
`error_message`; its credits are refunded). Poll `GET /api/generations/{id}`
until the status is final; the response also carries the user's current
`credits_balance`. The React studios do this automatically and resume a running
job when the user returns to the page.

`GET /api/generations?type=image|video|website&limit=24&before=<id>` lists the
user's generations, newest first; pass the returned `next_before` as `before`
to load the next page. The **Thư viện** page (`/library`) uses it to view,
download and regenerate past work.

Jobs run inside the web process, at most 4 image, 2 video and 4 website
provider calls at a time per process; additional jobs wait as `queued`. Stopping
the server marks running jobs as failed and refunds them. Jobs lost in a crash
are refunded by the recovery task described above.

## Rate limits

Login, registration, the contact form, and generation requests are rate-limited
per IP address or per user. The counters are kept in memory per process; use a
shared store such as Redis before running several workers. Behind a reverse
proxy, start uvicorn with `--proxy-headers --forwarded-allow-ips=<proxy IP>` so
limits apply to visitors' real addresses rather than to the proxy.

## Tests

```powershell
venv\Scripts\python.exe -m unittest discover -s tests
```
# WebsiteAIAuto
