FROM node:22-alpine AS web
WORKDIR /src
COPY web/package.json web/package-lock.json ./
RUN npm ci
COPY web/ ./
RUN npm run build

FROM python:3.12-slim
RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg nodejs \
 && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt beets "yt-dlp[default]"
COPY server ./server
COPY --from=web /src/dist ./web/dist
COPY web/public/Deejay.png ./web/dist/Deejay.png
RUN useradd --uid 1000 --create-home deejay
USER 1000
EXPOSE 4410
CMD ["uvicorn", "server.app:create_app", "--factory", "--host", "0.0.0.0", "--port", "4410"]
