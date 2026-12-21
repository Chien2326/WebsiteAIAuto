# 1) Build the React app.
FROM node:22-alpine AS frontend
WORKDIR /build/frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
# main.jsx imports ../../static/css/style.css
COPY static/ /build/static/
RUN npm run build

# 2) Python runtime serving the API and the built frontend.
FROM python:3.13-slim
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    APP_ENV=production
WORKDIR /app
RUN useradd --create-home --uid 10001 webai
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt
COPY app/ app/
COPY migrations/ migrations/
COPY --from=frontend /build/frontend/dist/ frontend/dist/
RUN mkdir -p storage && chown webai:webai storage
USER webai
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=40s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/health', timeout=4)"
# Migrations run at startup (AUTO_MIGRATE, default true); --proxy-headers makes
# rate limits see real client IPs behind a reverse proxy.
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers", "--forwarded-allow-ips", "*"]
