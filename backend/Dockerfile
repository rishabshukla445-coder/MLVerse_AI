FROM python:3.11-slim
COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv
WORKDIR /app
# Use the image's Python 3.11 (matches .python-version); never download another one.
ENV UV_PYTHON_DOWNLOADS=never
COPY pyproject.toml uv.lock .python-version* ./
RUN uv sync --frozen --no-dev
COPY . .
# Run as an unprivileged user.
RUN useradd --system --create-home --uid 10001 appuser && chown -R appuser:appuser /app
USER appuser
ENV PATH="/app/.venv/bin:$PATH"
CMD ["sh", "-c", "uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000}"]
