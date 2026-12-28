# NeedToKnow API image. Build from backend/: docker build -t ntk-api .
FROM ghcr.io/astral-sh/uv:0.11.7@sha256:240fb85ab0f263ef12f492d8476aa3a2e4e1e333f7d67fbdd923d00a506a516a AS uv

FROM python:3.12.13-slim@sha256:229a2c5bfa27522db7815ea81f9bed70af17ccb9de9fc7ad142b1877b5830d36

COPY --from=uv /uv /usr/local/bin/uv
ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never \
    PYTHONUNBUFFERED=1

WORKDIR /app

# Dependencies first (cached until the lockfile changes), then the code.
COPY pyproject.toml uv.lock README.md ./
RUN uv sync --locked --no-dev --no-install-project
COPY src ./src
RUN uv sync --locked --no-dev

ENV PATH="/app/.venv/bin:$PATH" \
    PORT=8000 \
    NTK_MODEL_CACHE=/app/.cache/fastembed \
    HF_HOME=/app/.cache/huggingface

# Run as an unprivileged user, who also downloads the models (so it can read every cache file).
RUN useradd --system --uid 10001 ntk && mkdir -p /app/.cache && chown ntk /app/.cache
USER ntk

# The search models (embedding and reranker) are part of the image: a host that sleeps, like
# Render's free plan, wakes without downloading them.
RUN python -c "from ntk.ingest.embedding import DEFAULT_MODEL, make_embedder; \
from ntk.search.rerank import DEFAULT_RERANKER, make_reranker; \
make_embedder(DEFAULT_MODEL).embed_query('warm up'); make_reranker(DEFAULT_RERANKER)"

EXPOSE 8000
# Hosts like Render set PORT; locally it defaults to 8000.
CMD ["sh", "-c", "exec uvicorn ntk.api.app:app --host 0.0.0.0 --port \"$PORT\" --proxy-headers"]
