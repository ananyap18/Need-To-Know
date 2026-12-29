# The mock HR service for the hosted demo (Render, free plan). Build from the repo root:
#   docker build -f infra/mockhr/Dockerfile .
# It needs only four packages, installed at the versions in backend/uv.lock (used as
# constraints), and Acme's org file for its employee directory. It never imports ntk.
FROM ghcr.io/astral-sh/uv:0.11.7@sha256:240fb85ab0f263ef12f492d8476aa3a2e4e1e333f7d67fbdd923d00a506a516a AS uv

FROM python:3.12.13-slim@sha256:229a2c5bfa27522db7815ea81f9bed70af17ccb9de9fc7ad142b1877b5830d36
COPY --from=uv /uv /usr/local/bin/uv
ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never \
    PYTHONUNBUFFERED=1

WORKDIR /app
COPY backend/pyproject.toml backend/uv.lock /tmp/lock/
RUN uv export --project /tmp/lock --locked --no-dev --no-emit-project --no-hashes \
        --format requirements.txt -o /tmp/lock/constraints.txt && \
    uv venv /app/.venv && \
    uv pip install --python /app/.venv/bin/python -c /tmp/lock/constraints.txt \
        fastapi "pyjwt[crypto]" pydantic-settings uvicorn && \
    rm -rf /tmp/lock

# The repo's own layout, so mockhr finds data/acme/org.toml where it looks by default.
COPY backend/src/mockhr ./backend/src/mockhr
COPY data/acme/org.toml ./data/acme/org.toml
ENV PATH="/app/.venv/bin:$PATH" \
    PYTHONPATH=/app/backend/src \
    PORT=8100

RUN useradd --system --uid 10001 hr
USER hr
EXPOSE 8100
CMD ["sh", "-c", "exec uvicorn mockhr.app:app --host 0.0.0.0 --port \"$PORT\" --proxy-headers"]
