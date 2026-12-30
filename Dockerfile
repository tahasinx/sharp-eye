FROM node:22-alpine AS web
WORKDIR /web
COPY web/package.json web/package-lock.json ./
RUN npm ci
COPY web/ ./
RUN npx vite build

FROM python:3.13-slim
WORKDIR /app
COPY pyproject.toml ./
COPY sharp_eye/ sharp_eye/
RUN pip install --no-cache-dir ".[postgres]"
COPY --from=web /web/dist /app/web
RUN useradd --create-home app
USER app
ENV WEB_FOLDER=/app/web PYTHONUNBUFFERED=1
EXPOSE 8000
CMD ["uvicorn", "--factory", "sharp_eye.app:create_app", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers"]
