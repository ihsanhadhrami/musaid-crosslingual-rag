# API + built web UI in one image. The embedding model (2.3 GB) is downloaded on first start
# into the /models volume, not baked in.
FROM node:22-slim AS web
WORKDIR /web
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
RUN npm test && npm run build

FROM python:3.12-slim
COPY --from=ghcr.io/astral-sh/uv:0.12 /uv /usr/local/bin/uv
WORKDIR /app
ENV UV_LINK_MODE=copy UV_COMPILE_BYTECODE=1 HF_HOME=/models MUSAID_ROOT=/app PATH="/app/.venv/bin:$PATH"
COPY pyproject.toml uv.lock README.md ./
RUN uv sync --locked --no-default-groups --group dense --no-install-project
COPY src ./src
COPY data/kb/chunks.jsonl ./data/kb/chunks.jsonl
COPY data/glossary/glossary.jsonl ./data/glossary/glossary.jsonl
RUN uv sync --locked --no-default-groups --group dense
COPY --from=web /web/dist ./frontend/dist
RUN useradd --create-home app && mkdir -p /models data/cache data/feedback \
    && chown -R app /models data
USER app
EXPOSE 8000
HEALTHCHECK --start-period=10m --interval=30s --timeout=5s \
    CMD python -c "import urllib.request as u; u.urlopen('http://localhost:8000/health')"
CMD ["uvicorn", "musaid.api.app:app", "--host", "0.0.0.0", "--port", "8000"]
