FROM python:3.12-slim-bookworm AS build
RUN pip install --no-cache-dir uv==0.14.0
WORKDIR /app
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never
COPY pyproject.toml uv.lock README.md LICENSE ./
COPY packages packages
COPY services services
COPY apps/api apps/api
RUN uv sync --frozen --no-dev --no-editable --no-cache

FROM python:3.12-slim-bookworm
RUN useradd --system --uid 10001 searchtrace
COPY --from=build /app/.venv /app/.venv
ENV PATH="/app/.venv/bin:$PATH" PYTHONUNBUFFERED=1
WORKDIR /home/searchtrace
USER searchtrace
EXPOSE 8000
HEALTHCHECK --interval=10s --timeout=3s --start-period=30s CMD ["python", "-c", "import urllib.request as u; u.urlopen('http://127.0.0.1:8000/health', timeout=2)"]
CMD ["searchtrace-api", "serve", "--host", "0.0.0.0", "--port", "8000"]
