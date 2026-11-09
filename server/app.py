import shutil

from fastapi import FastAPI

from server.paths import ensure_directories


def create_app() -> FastAPI:
    missing = [name for name in ("beet", "yt-dlp") if shutil.which(name) is None]
    if missing:
        raise RuntimeError(f"missing tools: {', '.join(missing)}")
    ensure_directories()
    app = FastAPI()

    @app.get("/api/health")
    def health() -> dict:
        return {"ok": True}

    return app
