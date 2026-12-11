# -------- BASE IMAGE --------

FROM python:3.14-slim


# -------- INSTALL UV --------

COPY --from=ghcr.io/astral-sh/uv:latest \
    /uv /uvx /usr/local/bin/


# -------- ENVIRONMENT --------

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUTF8=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never \
    COACH_CRAM_DATA_DIR=/data \
    TZ=America/Chicago


# -------- SYSTEM DEPENDENCIES --------

RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        ca-certificates \
        tzdata \
    && rm -rf /var/lib/apt/lists/*


# -------- NON-ROOT USER --------

RUN groupadd --gid 10001 coach \
    && useradd --uid 10001 --gid 10001 \
        --create-home coach \
    && mkdir -p /app /data \
    && chown -R coach:coach /app /data


# -------- APPLICATION DIRECTORY --------

WORKDIR /app

COPY --chown=coach:coach . /app

USER coach

ENV HOME=/home/coach


# -------- INSTALL PYTHON DEPENDENCIES --------

RUN uv sync --locked --no-install-project --python /usr/local/bin/python


# -------- INSTALL TIME MCP SERVER --------

RUN uv tool install \
    --python /usr/local/bin/python \
    mcp-server-time


# -------- EXECUTION PATH --------

ENV PATH="/app/.venv/bin:/home/coach/.local/bin:${PATH}"


# -------- APPLICATION PORT --------

EXPOSE 8000


# -------- START APPLICATION --------

CMD ["sh", "-c", "exec python -m uvicorn server:app --host 0.0.0.0 --port \"${PORT:-8000}\" --workers 1"]