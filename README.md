# WebAiAuto

The web interface is a React single-page application. FastAPI serves its production build and provides the authentication and admin APIs.
Use Node.js 22 LTS for frontend development and production builds.

## Local development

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

## Database and migrations

The schema lives in numbered SQL files in `migrations/`. FastAPI applies pending
migrations at startup (`AUTO_MIGRATE=true`, the default; an advisory lock keeps
concurrent instances safe). To run them by hand:

```powershell
venv\Scripts\python.exe -m app.migrate
```

A database created earlier from `database.txt` (now `0001_initial.sql`) is
detected and only the newer migrations run. Never edit an applied migration;
add a new numbered file.

Generated files are kept under `storage/` (generation outputs and published
website bundles); PostgreSQL stores the records that reference them. Keep
`storage/` on persistent disk and include it in backups. Contact form messages
are stored in `contact_messages` and handled from the admin area.

## Pollinations image generation

1. Create a secret API key at [Pollinations](https://enter.pollinations.ai/keys).
2. Set `POLLINATIONS_API_KEY` in the server's `.env` file and restart FastAPI. Keep this key on the server; do not put it in frontend environment variables or commit it.
3. Sign in, open **Tạo ảnh**, enter a prompt, choose a style, aspect ratio, and number of images, then select **Tạo hình ảnh**.

The image endpoint uses Pollinations' `tongyi-mai/z-image-turbo` model by default. Override it with `POLLINATIONS_IMAGE_MODEL` if needed. Requests are sent through FastAPI, and generated images are saved with their prompt and settings before being returned to the browser for preview and download. Pollinations API key budgets and model pricing apply; check your key's permissions and Pollen balance in your Pollinations account.

The video studio uses the same server-side `POLLINATIONS_API_KEY` and Pollinations' `google/veo-3.1-fast` model by default. Set `POLLINATIONS_VIDEO_MODEL` to another video model available to your key if needed. Ensure the key permits the selected video model. Video generation can take longer and use more Pollen than image generation; the generated MP4 is saved and then streamed back to the browser for playback and download.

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
Generations still `processing` after 15 minutes, or `queued` after 30 minutes, (for example after a server
restart) are marked `failed` and refunded by a background task that runs every
5 minutes.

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
