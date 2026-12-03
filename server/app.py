import json
import os
import random
import shutil
import subprocess
import tempfile
import threading
import time
from pathlib import Path
from urllib.parse import quote, urlencode

import httpx
import yaml
from mutagen import File as MutagenFile
from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException as StarletteHTTPException

from server.commands import beet_catalog_args, config_for_catalog, yt_search_args
from server.confidence import confidence
from server.domain import Candidate, DeejaySettings, Release, Track
from server.jobs import JobStore
from server.library import LibraryIndex
from server.library_index import already_in_library, mark_cataloged
from server.musicbrainz import release_detail, search_releases
from server.paths import beets_dir, ensure_directories, music_dir
from server.settings_store import (
    AUDIO_FORMATS,
    apply_form,
    checked_audio_format,
    checked_search_concurrency,
    ensure_config_files,
    load_beets_text,
    load_deejay,
    save_beets_text,
    save_deejay,
)

_USER_AGENT = "DeeJay/0.1 (homelab music importer)"
_PROXY_BODY = {"error": "proxy", "detail": "Falha no proxy. Confira o campo em Ajustes."}
_EDITOR_DETAIL = "O config.yaml está inválido. Corrija no editor."
_CONFIG_LOG = "O config.yaml não pôde ser lido."
_AUDIO_SUFFIXES = {".flac", ".mp3", ".m4a", ".ogg", ".opus", ".wav", ".aac", ".webm"}
_ROOT = Path(__file__).resolve().parents[1]
_YTDLP_SLOTS = threading.BoundedSemaphore(2)
_RETRY_STATUS = {429, 500, 502, 503, 504}
_MB_CACHE: dict[tuple, tuple[float, dict]] = {}
_MB_CACHE_LOCK = threading.Lock()
_MB_CACHE_TTL = 600
_MB_ATTEMPTS = 6
_MB_BASE_DELAY = 1.5


class ProxyError(Exception):
    pass


def _retry_after(value: str | None) -> float | None:
    if not value:
        return None
    try:
        return min(30.0, max(0.0, float(value)))
    except ValueError:
        return None


def _mb_get(url: str, params: dict):
    """MusicBrainz answers 503 when its global or per-IP budget is busy.

    One request per second is the documented average, so the caller already
    throttles. A 503 still happens under load: retry with exponential backoff
    and honour Retry-After instead of failing the whole search.
    """
    key = (url, tuple(sorted((name, str(value)) for name, value in params.items())))
    with _MB_CACHE_LOCK:
        cached = _MB_CACHE.get(key)
        if cached is not None and cached[0] > time.monotonic():
            return cached[1]
    delay = _MB_BASE_DELAY
    last_error: Exception | None = None
    for attempt in range(_MB_ATTEMPTS):
        try:
            # MusicBrainz treats "+" and "%20" differently in search queries.
            target = f"{url}?{urlencode(params, quote_via=quote)}"
            response = httpx.get(
                target,
                headers={"User-Agent": _USER_AGENT},
                timeout=30,
                follow_redirects=True,
            )
        except (httpx.TimeoutException, httpx.TransportError) as exc:
            last_error = exc
        else:
            if response.status_code < 400:
                payload = response.json()
                with _MB_CACHE_LOCK:
                    if len(_MB_CACHE) > 256:
                        _MB_CACHE.pop(next(iter(_MB_CACHE)))
                    _MB_CACHE[key] = (time.monotonic() + _MB_CACHE_TTL, payload)
                return payload
            if response.status_code not in _RETRY_STATUS:
                response.raise_for_status()
            wait = _retry_after(response.headers.get("Retry-After"))
            last_error = httpx.HTTPStatusError(
                f"MusicBrainz respondeu {response.status_code}",
                request=response.request,
                response=response,
            )
            if attempt + 1 < _MB_ATTEMPTS:
                # global overload usually sends Retry-After: 1; retry quickly
                time.sleep(min(wait, 5.0) if wait is not None else delay + random.uniform(0, 0.4))
            delay = min(delay * 1.8, 12.0)
            continue
        if attempt + 1 < _MB_ATTEMPTS:
            time.sleep(delay + random.uniform(0, 0.4))
        delay = min(delay * 1.8, 12.0)
    raise last_error or RuntimeError("MusicBrainz indisponível")


def _release_json(item: Release) -> dict:
    return {
        "mbid": item.mbid,
        "artist": item.artist,
        "title": item.title,
        "year": item.year,
        "primary_type": item.primary_type,
        "secondary_types": list(item.secondary_types),
        "track_count": item.track_count,
        "matched_track": item.matched_track,
        "already_cataloged": item.already_cataloged,
        "cover_url": f"https://coverartarchive.org/release/{item.mbid}/front-250",
    }


def _names(value) -> list[str]:
    if isinstance(value, str):
        return [value] if value else []
    if isinstance(value, dict):
        name = value.get("name") or ""
        return [name] if name else []
    if isinstance(value, list):
        names = []
        for item in value:
            names.extend(_names(item))
        return names
    return []


def _artist_signal(entry: dict, channel: str) -> str:
    return " ".join(part for part in [channel, *_names(entry.get("artists")), *_names(entry.get("artist"))] if part)


def _candidate_json(item) -> dict:
    if isinstance(item, Candidate):
        return {
            "video_id": item.video_id,
            "url": item.url,
            "title": item.title,
            "channel": item.channel,
            "duration": item.duration,
            "confidence": item.confidence,
        }
    return item


def _downloaded_file(path: Path) -> Path | None:
    path = Path(path)
    if path.is_file():
        return path
    marker = ".%(ext)s"
    if marker not in path.name or not path.parent.is_dir():
        return None
    prefix = path.name.split(marker, 1)[0]
    found = [item for item in path.parent.iterdir() if item.is_file() and item.name.startswith(prefix + ".")]
    audio = [item for item in found if item.suffix.lower() in _AUDIO_SUFFIXES]
    chosen = audio or found
    return sorted(chosen)[0] if chosen else None


def write_download_tags(path, tags: dict) -> None:
    target = _downloaded_file(path)
    if target is None:
        return
    audio = MutagenFile(target, easy=True)
    if audio is None:
        return
    for key, value in tags.items():
        if value is None:
            continue
        audio[key] = str(value)
    audio.save()


def _temp_yaml(text: str) -> Path:
    handle = tempfile.NamedTemporaryFile("w", suffix=".yaml", delete=False)
    try:
        handle.write(text)
    finally:
        handle.close()
    return Path(handle.name)


def _beets_document(text: str) -> dict:
    try:
        parsed = yaml.safe_load(text)
    except yaml.YAMLError as exc:
        raise ValueError("invalid yaml") from exc
    if parsed is None:
        return {}
    if not isinstance(parsed, dict):
        raise ValueError("invalid yaml")
    return parsed


def _checked_beets(text: str, form: dict) -> str:
    _beets_document(text)
    updated = apply_form(text, form)
    _beets_document(updated)
    return updated


def _editor_error() -> JSONResponse:
    return JSONResponse(status_code=400, content={"error": "invalid yaml", "detail": _EDITOR_DETAIL})


def _run(args: list[str], env=None) -> subprocess.CompletedProcess:
    slot = bool(args) and args[0] == "yt-dlp"
    if slot:
        _YTDLP_SLOTS.acquire()
    try:
        return subprocess.run(
            args,
            capture_output=True,
            text=True,
            check=False,
            stdin=subprocess.DEVNULL,
            env=env,
        )
    finally:
        if slot:
            _YTDLP_SLOTS.release()


def _stamp_release(store: JobStore, job_id: str, header: dict, found: list) -> None:
    positions: dict[str, int] = {}
    artists: dict[str, str] = {}
    for track in found:
        positions.setdefault(track.recording_id, track.position)
        artists.setdefault(track.recording_id, track.artist)
    job = store.get(job_id)
    for track in job["tracks"]:
        track["album"] = header["title"]
        track["albumartist"] = header["artist"]
        track["date"] = header["date"]
        if not track.get("artist"):
            track["artist"] = artists.get(track.get("recording_id") or "") or header["artist"]
        position = positions.get(track.get("recording_id") or "")
        if position is not None:
            track["tracknumber"] = str(position)
    store._replace(job)


class _Spa(StaticFiles):
    async def get_response(self, path: str, scope):
        try:
            return await super().get_response(path, scope)
        except StarletteHTTPException as exc:
            if exc.status_code != 404 or scope["path"].startswith("/api"):
                raise
            return await super().get_response("index.html", scope)


class Deps:
    def __init__(self):
        self.beets = beets_dir()
        self.index = LibraryIndex(music_dir())
        self._stderr = threading.local()
        self._stdout = threading.local()

    def search(self, query, artist="", track="", album=""):
        releases, hidden = search_releases(
            query, _mb_get, self.settings(), artist=artist, track=track, album=album,
        )
        return mark_cataloged(releases, self.album_ids()), hidden

    def tracks(self, mbid):
        return self.release(mbid)[1]

    def release(self, mbid):
        return release_detail(mbid, _mb_get)

    def candidates(self, track, query, proxy):
        result = _run(yt_search_args(query, proxy or ""))
        stderr = result.stderr or ""
        if result.returncode != 0 and "proxy" in stderr.lower():
            raise ProxyError(stderr)
        if result.returncode != 0 or not result.stdout:
            return []
        try:
            entries = json.loads(result.stdout).get("entries") or []
        except json.JSONDecodeError:
            return []
        found = []
        seen: set[str] = set()
        for entry in entries:
            if not entry:
                continue
            if len(found) == 5:
                break
            video_id = str(entry.get("id") or "")
            raw = str(entry.get("webpage_url") or entry.get("url") or "")
            if raw.startswith("http"):
                url = raw
            elif video_id:
                url = f"https://music.youtube.com/watch?v={video_id}"
            else:
                continue
            if video_id and video_id in seen:
                continue
            if video_id:
                seen.add(video_id)
            title = entry.get("title") or ""
            channel = entry.get("channel") or entry.get("uploader") or ""
            duration = entry.get("duration")
            duration = None if duration is None else float(duration)
            found.append(Candidate(
                video_id=video_id,
                url=url,
                title=title,
                channel=channel,
                duration=duration,
                confidence=confidence(
                    track.title,
                    track.artist,
                    track.length_seconds,
                    title,
                    _artist_signal(entry, channel),
                    duration,
                ),
            ))
        return found

    def library_lines(self):
        return self.index.lines()

    def library_items(self, query: str = ""):
        return self.index.items(query)

    def track_lines(self):
        return self.index.mark_lines()

    def album_ids(self):
        return self.index.album_ids()

    def settings(self):
        return load_deejay(self.beets)

    def save_settings(self, settings: DeejaySettings):
        save_deejay(self.beets, settings)

    def beets_text(self):
        return load_beets_text(self.beets)

    def save_beets_text(self, text: str):
        save_beets_text(self.beets, text)

    def run_command(self, args):
        completed = _run(args)
        self._stderr.text = completed.stderr or ""
        self._stdout.text = completed.stdout or ""
        return completed.returncode

    def catalog_done(self):
        return (self.beets / "catalog.done").is_file()


def create_app(deps=None) -> FastAPI:
    missing = [name for name in ("beet", "yt-dlp") if shutil.which(name) is None]
    if missing:
        raise RuntimeError(f"missing tools: {', '.join(missing)}")
    music = music_dir()
    beets = beets_dir()
    ensure_directories()
    ensure_config_files(music, beets)
    store = JobStore(beets / "jobs.json")
    store.mark_interrupted()
    default_deps = deps is None
    if deps is None:
        deps = Deps()
    lock = threading.Lock()
    # Job ids only. The import lock stays held for the whole download, so the next POST can still return.
    ids = threading.Lock()
    app = FastAPI()

    @app.exception_handler(ProxyError)
    async def proxy_failed(_request, _exc):
        return JSONResponse(status_code=502, content=dict(_PROXY_BODY))

    def job_or_404(job_id: str) -> dict:
        try:
            return store.get(job_id)
        except StopIteration:
            raise HTTPException(status_code=404, detail="job not found") from None

    def settings_payload() -> dict:
        saved = deps.settings()
        data = _beets_document(deps.beets_text())
        paths = data.get("paths") or {}
        imported = data.get("import") or {}
        match = data.get("match") or {}
        return {
            "music_dir": str(music),
            "ytdlp_proxy": saved.ytdlp_proxy,
            "prefer_albums": saved.prefer_albums,
            "ban_compilations": saved.ban_compilations,
            "search_concurrency": saved.search_concurrency,
            "audio_format": saved.audio_format,
            "audio_formats": list(AUDIO_FORMATS),
            "paths": {
                "default": paths.get("default") or "",
                "singleton": paths.get("singleton") or "",
                "comp": paths.get("comp") or "",
            },
            "duplicate_action": imported.get("duplicate_action") or "skip",
            "write": imported.get("write", True),
            "strong_rec_thresh": match.get("strong_rec_thresh"),
            "medium_rec_thresh": match.get("medium_rec_thresh"),
            "plugins": data.get("plugins") or [],
        }

    def mark_lines() -> list[str]:
        track_lines = getattr(deps, "track_lines", None)
        return track_lines() if track_lines else deps.library_lines()

    def existing_paths(tracks: list[dict]) -> list[str]:
        lines = mark_lines()
        found = []
        for track in tracks:
            if not (track.get("selected") and track.get("url")):
                continue
            hit = already_in_library(
                lines,
                track.get("recording_id") or "",
                track.get("artist") or "",
                track.get("title") or "",
            )
            if hit and hit not in found:
                found.append(hit)
        return found

    def duplicate_action() -> str:
        data = _beets_document(deps.beets_text())
        return str((data.get("import") or {}).get("duplicate_action") or "skip")

    def fail_job(job_id: str, message: str) -> None:
        try:
            job = store.get(job_id)
        except StopIteration:
            return
        job["status"] = "failed"
        job["log"] = message[:500]
        for track in job.get("tracks") or []:
            if track.get("state") in {"queued", "downloading"}:
                track["state"] = "failed"
                track["error"] = message[:200]
        store._replace(job)

    def start_job(job_id: str, tracks: list[dict]) -> None:
        writer = write_download_tags if default_deps else None

        def run():
            with lock:
                try:
                    action = duplicate_action()
                    text = deps.beets_text()
                except ValueError:
                    failed = store.get(job_id)
                    failed["status"] = "failed"
                    failed["log"] = _CONFIG_LOG
                    store._replace(failed)
                    return
                try:
                    lookup = getattr(deps, "release", None)
                    if lookup is not None:
                        header, found = lookup(store.get(job_id)["release_mbid"])
                        _stamp_release(store, job_id, header, found)
                    settings = deps.settings()
                    store.run_job(
                        job_id,
                        deps.run_command,
                        existing_paths(tracks),
                        action,
                        text,
                        write_tags=writer,
                        proxy=settings.ytdlp_proxy,
                        audio_format=settings.audio_format,
                    )
                except Exception as exc:
                    fail_job(job_id, f"Erro inesperado: {exc}")

        threading.Thread(target=run, daemon=True).start()

    @app.get("/api/health")
    def health() -> dict:
        return {"ok": True}

    @app.get("/api/search")
    def search(q: str = "", artist: str = "", track: str = "", album: str = ""):
        try:
            releases, hidden = deps.search(q, artist, track, album)
        except Exception:
            return JSONResponse(status_code=502, content={
                "error": "musicbrainz",
                "detail": "O MusicBrainz não respondeu. Tente de novo em alguns segundos.",
            })
        return {
            "releases": [_release_json(item) for item in releases],
            "hidden_by_ban": hidden,
        }

    @app.get("/api/releases/{mbid}")
    def get_release(mbid: str):
        lines = mark_lines()
        lookup = getattr(deps, "release", None)
        if lookup is not None:
            header, found = lookup(mbid)
        else:
            header, found = {"title": "", "artist": "", "date": ""}, deps.tracks(mbid)
        return {
            "release": {
                "title": header.get("title") or "",
                "artist": header.get("artist") or "",
                "date": header.get("date") or "",
                "cover_url": f"https://coverartarchive.org/release/{mbid}/front-500",
            },
            "tracks": [
                {
                    "recording_id": track.recording_id,
                    "position": track.position,
                    "title": track.title,
                    "artist": track.artist,
                    "length_seconds": track.length_seconds,
                    "already_in_library": already_in_library(
                        lines, track.recording_id, track.artist, track.title,
                    ),
                }
                for track in found
            ],
        }

    @app.post("/api/releases/{mbid}/candidates")
    def release_candidates(mbid: str, recording_id: list[str] | None = Query(default=None)):
        wanted = set(recording_id or [])
        proxy = deps.settings().ytdlp_proxy
        grouped = []
        for track in deps.tracks(mbid):
            if wanted and track.recording_id not in wanted:
                continue
            found = list(deps.candidates(track, f"{track.artist} {track.title}".strip(), proxy))[:5]
            grouped.append({
                "recording_id": track.recording_id,
                "candidates": [_candidate_json(item) for item in found],
            })
        return {"tracks": grouped}

    @app.post("/api/candidates/search")
    def search_candidates(body: dict):
        track = Track(
            recording_id=body.get("recording_id") or "",
            position=int(body.get("position") or 0),
            title=body.get("title") or "",
            artist=body.get("artist") or "",
            length_seconds=body.get("duration", body.get("length_seconds")),
        )
        found = list(deps.candidates(track, body.get("query") or "", deps.settings().ytdlp_proxy))[:5]
        return {"candidates": [_candidate_json(item) for item in found]}

    @app.post("/api/jobs")
    def create_job(body: dict):
        tracks = body.get("tracks") or []
        warnings = store.warnings(deps.catalog_done())
        with ids:
            job = store.create_job(
                body.get("release_mbid") or "",
                tracks,
                str(body.get("release_title") or ""),
                str(body.get("release_artist") or ""),
            )
        start_job(job["id"], tracks)
        return {"id": job["id"], "warnings": warnings}

    @app.get("/api/jobs")
    def list_jobs():
        return store.list_jobs()

    @app.get("/api/jobs/{job_id}")
    def get_job(job_id: str):
        return job_or_404(job_id)

    def guarded(job_id: str, method):
        job_or_404(job_id)
        with lock:
            method(job_id, deps.run_command, deps.beets_text())
        return store.get(job_id)

    @app.post("/api/jobs/{job_id}/confirm-delete")
    def confirm_delete(job_id: str):
        return guarded(job_id, store.confirm_delete)

    @app.post("/api/jobs/{job_id}/skip-duplicates")
    def skip_duplicates(job_id: str):
        return guarded(job_id, store.skip_duplicates)

    @app.post("/api/jobs/{job_id}/retry-import")
    def retry_import(job_id: str):
        return guarded(job_id, store.retry_import)

    @app.post("/api/jobs/{job_id}/retry-track")
    def retry_track(job_id: str, body: dict):
        job = job_or_404(job_id)
        recording_id = str(body.get("recording_id") or "")
        track = next(
            (item for item in job["tracks"] if item.get("recording_id") == recording_id),
            None,
        )
        if track is None or not track.get("url"):
            raise HTTPException(status_code=404, detail="track not found")
        if job["status"] in {"queued", "downloading", "aguardando_confirmacao", "importing"}:
            raise HTTPException(status_code=409, detail="job is still running")
        pending = [
            item for item in job["tracks"]
            if item is track or item.get("state") == "downloaded"
        ]
        track["state"] = "queued"
        track.pop("error", None)
        job["status"] = "queued"
        job["log"] = ""
        store._replace(job)

        def run():
            with lock:
                try:
                    action = duplicate_action()
                    text = deps.beets_text()
                    settings = deps.settings()
                except ValueError:
                    failed = store.get(job_id)
                    failed["status"] = "failed"
                    failed["log"] = _CONFIG_LOG
                    store._replace(failed)
                    return
                writer = write_download_tags if default_deps else None
                try:
                    store.retry_track(
                        job_id,
                        recording_id,
                        deps.run_command,
                        existing_paths(pending),
                        action,
                        text,
                        write_tags=writer,
                        proxy=settings.ytdlp_proxy,
                        audio_format=settings.audio_format,
                    )
                except Exception as exc:
                    fail_job(job_id, f"Erro inesperado: {exc}")

        threading.Thread(target=run, daemon=True).start()
        return store.get(job_id)

    @app.get("/api/library")
    def library(q: str = ""):
        items = getattr(deps, "library_items", None)
        if items is not None:
            found = items(q)
        else:
            needle = q.casefold()
            found = []
            for line in deps.library_lines():
                parts = line.split("\t")
                if len(parts) < 4:
                    continue
                item = {
                    "artist": parts[0],
                    "album": parts[1],
                    "title": parts[2],
                    "path": "\t".join(parts[3:]),
                }
                if needle and needle not in " ".join(item.values()).casefold():
                    continue
                found.append(item)
        return {"items": found}

    @app.get("/api/settings")
    def get_settings():
        try:
            return settings_payload()
        except ValueError:
            return _editor_error()

    @app.put("/api/settings")
    def put_settings(body: dict):
        try:
            updated = _checked_beets(deps.beets_text(), body)
        except ValueError:
            return _editor_error()
        current = deps.settings()
        if "search_concurrency" in body:
            try:
                concurrency = checked_search_concurrency(body["search_concurrency"])
            except ValueError as exc:
                return JSONResponse(status_code=400, content={"error": "invalid", "detail": str(exc)})
        else:
            concurrency = current.search_concurrency
        if "audio_format" in body:
            try:
                audio_format = checked_audio_format(body["audio_format"])
            except ValueError as exc:
                return JSONResponse(status_code=400, content={"error": "invalid", "detail": str(exc)})
        else:
            audio_format = current.audio_format
        deps.save_settings(DeejaySettings(
            ytdlp_proxy=str(body.get("ytdlp_proxy", current.ytdlp_proxy)),
            prefer_albums=bool(body.get("prefer_albums", current.prefer_albums)),
            ban_compilations=bool(body.get("ban_compilations", current.ban_compilations)),
            search_concurrency=concurrency,
            audio_format=audio_format,
        ))
        deps.save_beets_text(updated)
        return settings_payload()

    @app.get("/api/settings/beets")
    def get_beets():
        return {"text": deps.beets_text()}

    @app.put("/api/settings/beets")
    def put_beets(body: dict):
        text = body.get("text") if isinstance(body.get("text"), str) else ""
        temp = _temp_yaml(text)
        try:
            code = deps.run_command(["beet", "--config", str(temp), "config"])
        finally:
            temp.unlink(missing_ok=True)
        if code != 0:
            return _editor_error()
        try:
            deps.save_beets_text(text)
        except ValueError:
            return _editor_error()
        return {"text": text}

    if default_deps and not (beets / "catalog.done").exists():
        catalog_env = os.environ.copy()
        catalog_env["BEETSDIR"] = str(beets)
        catalog_env["MUSIC_DIR"] = str(music)

        def catalog():
            with lock:
                with ids:
                    job = store.create_job("catalog", [])
                    job["status"] = "importing"
                    store._replace(job)
                code = 1
                log = ""
                temp_config = None
                try:
                    # read-only: do not move, copy, rewrite, or apply remove/merge/upgrade
                    rewritten = config_for_catalog((beets / "config.yaml").read_text())
                    temp_config = _temp_yaml(rewritten)
                    completed = _run(
                        ["beet", "--config", str(temp_config), *beet_catalog_args(music)[1:]],
                        catalog_env,
                    )
                    code = completed.returncode
                    log = completed.stderr or ""
                    if code == 0:
                        (beets / "catalog.done").write_text("done\n")
                except Exception as exc:
                    code = 1
                    log = str(exc)
                finally:
                    if temp_config is not None:
                        temp_config.unlink(missing_ok=True)
                if code == 0 and (beets / "catalog.done").is_file():
                    job["status"] = "done"
                else:
                    job["status"] = "failed"
                    job["log"] = log
                store._replace(job)

        threading.Thread(target=catalog, daemon=True).start()

    dist = _ROOT / "web" / "dist"
    public = _ROOT / "web" / "public"
    if dist.is_dir():
        app.mount("/", _Spa(directory=dist, html=True), name="web")
    elif public.is_dir():
        app.mount("/", _Spa(directory=public, html=True), name="web")
    return app
