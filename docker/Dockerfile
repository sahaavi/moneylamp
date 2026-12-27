# Node 22 and Python 3.12, pinned by digest
FROM node:22.23.2-slim@sha256:d649c27dae7ba0137b3cef5dd75baa422c08dc3d9e3fc0c23dfb172dc3cc6436 AS web
WORKDIR /web
COPY web/package*.json ./
RUN npm ci
COPY web ./
RUN npm run build

FROM python@sha256:2c941e860699f878900b0edc2403613c234d4b32eda3cc9fa7036991a2a63c4a
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy \
    UV_NO_CACHE=1 PATH="/app/.venv/bin:$PATH" DJANGO_SETTINGS_MODULE=moneylamp.settings \
    DATA_DIR=/data WEB_DIR=/app/web/dist
WORKDIR /app
RUN pip install --no-cache-dir uv==0.11.3
COPY pyproject.toml uv.lock README.md LICENSE ./
RUN uv sync --locked --no-dev --no-install-project
COPY manage.py docker/gunicorn.conf.py ./
COPY src ./src
COPY --from=web /web/dist ./web/dist
RUN uv sync --locked --no-dev --no-editable \
    && python -m whitenoise.compress -q web/dist \
    && useradd --system --create-home app && install -d -o app -g app /data
USER app
VOLUME /data
EXPOSE 8000
CMD ["sh", "-c", "python manage.py prepare && exec gunicorn moneylamp.wsgi"]
