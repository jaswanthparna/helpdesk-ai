FROM python:3.12-slim

COPY --from=ghcr.io/astral-sh/uv:0.9 /uv /bin/uv

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    UV_LINK_MODE=copy \
    HF_HOME=/models/huggingface \
    PIPER_VOICE_DIR=/models/piper \
    PATH="/app/.venv/bin:$PATH"

WORKDIR /app

COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-cache

# Speech models are part of the image, so voice works offline.
COPY src/helpdesk/__init__.py src/helpdesk/__init__.py
COPY src/helpdesk/voice src/helpdesk/voice
RUN python -m src.helpdesk.voice.preload

COPY . .

RUN useradd --create-home helpdesk && chown -R helpdesk /models
USER helpdesk

EXPOSE 8501

HEALTHCHECK --interval=10s --timeout=5s --start-period=90s \
    CMD python -c "import urllib.request as u; u.urlopen('http://127.0.0.1:8501/_stcore/health')"

CMD ["sh", "-c", "python -m src.helpdesk.bootstrap && exec streamlit run app.py --server.address=0.0.0.0 --server.port=8501 --server.headless=true"]
