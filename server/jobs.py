import json
import threading
from pathlib import Path

from server.commands import beet_import_new_args, config_for_new_import, yt_download_args
from server.paths import inbox_dir

DESTRUCTIVE = {"remove", "merge", "upgrade"}
ACTIVE = {"queued", "downloading", "aguardando_confirmacao", "importing"}
_TAG_KEYS = ("artist", "album", "albumartist", "title", "tracknumber", "date")
_AUDIO_SUFFIXES = {".flac", ".mp3", ".m4a", ".ogg", ".opus", ".wav", ".aac", ".webm"}


def _with_empty_parents(paths: list[str]) -> list[str]:
    # shortcut: only the matched file's parent, walk further when an emptied folder's parent should go too
    listed = list(paths)
    known = {Path(item) for item in listed}
    for raw in paths:
        parent = Path(raw).parent
        if parent == parent.parent or parent in known or not parent.is_dir():
            continue
        entries = list(parent.iterdir())
        if not entries or any(not entry.is_file() or entry not in known for entry in entries):
            continue
        known.add(parent)
        listed.append(str(parent))
    return listed


def _write_nothing(path, tags) -> None:
    return None


def _captured_text(run_command, local_name: str, attr: str) -> str:
    owner = getattr(run_command, "__self__", None)
    source = owner if owner is not None else run_command
    local = getattr(source, local_name, None)
    if local is not None:
        text = getattr(local, "text", None)
        if isinstance(text, str):
            return text
    for carrier in (source, run_command):
        value = getattr(carrier, attr, None)
        if isinstance(value, str):
            return value
    return ""


def _stderr_text(run_command) -> str:
    return _captured_text(run_command, "_stderr", "last_stderr")


def _stdout_text(run_command) -> str:
    return _captured_text(run_command, "_stdout", "last_stdout")


def _audio_paths(folder: Path) -> list[Path]:
    if not folder.is_dir():
        return []
    return [
        path for path in folder.iterdir() if path.is_file() and path.suffix.lower() in _AUDIO_SUFFIXES
    ]


def _command_tail(run_command) -> str:
    lines = []
    for text in (_stderr_text(run_command), _stdout_text(run_command)):
        kept = [line.strip() for line in text.splitlines() if line.strip()]
        lines.extend(kept[-6:])
    return "\n".join(lines)[:500]


def _left_behind_log(folder: Path, run_command, *, nothing: bool) -> str:
    if nothing:
        head = f"Nada foi importado. Os arquivos continuam em {folder}."
    else:
        head = f"Alguns arquivos não foram importados. Os que sobraram continuam em {folder}."
    tail = _command_tail(run_command)
    return f"{head}\n{tail}" if tail else head


def _download_error(run_command) -> str:
    lines = [line.strip() for line in _stderr_text(run_command).splitlines() if line.strip()]
    return (lines[-1] if lines else "")[:200]


class JobStore:
    def __init__(self, path: Path):
        self.path = path
        self._lock = threading.Lock()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        if not self.path.exists():
            self.path.write_text("[]")

    def _all(self) -> list[dict]:
        return json.loads(self.path.read_text())

    def _save(self, jobs: list[dict]) -> None:
        blob = json.dumps(jobs)
        temp = self.path.with_name(self.path.name + ".tmp")
        temp.write_text(blob)
        temp.replace(self.path)

    def list_jobs(self) -> list[dict]:
        return self._all()

    def get(self, job_id: str) -> dict:
        return next(job for job in self._all() if job["id"] == job_id)

    def _replace(self, job: dict) -> None:
        with self._lock:
            jobs = [job if item["id"] == job["id"] else item for item in self._all()]
            self._save(jobs)

    def create_job(self, release_mbid: str, tracks: list[dict], title: str = "", artist: str = "") -> dict:
        with self._lock:
            jobs = self._all()
            job = {
                "id": f"job-{len(jobs) + 1}",
                "release_mbid": release_mbid,
                "title": title or "",
                "artist": artist or "",
                "status": "queued",
                "tracks": [
                    {**track, "state": "queued" if track.get("selected") and track.get("url") else "skipped"}
                    for track in tracks
                ],
                "log": "",
                "deletion": [],
            }
            jobs.append(job)
            self._save(jobs)
            return job

    def warnings(self, catalog_done: bool) -> list[str]:
        notes = []
        if any(job["status"] in ACTIVE for job in self._all()):
            notes.append("Já existe um processo em andamento. Este também vai rodar.")
        if not catalog_done:
            notes.append("A catalogação inicial do beets ainda não terminou. A checagem de duplicata pode estar incompleta.")
        return notes

    def _download(
        self, job, track, folder: Path, run_command, tag, proxy: str, audio_format: str
    ) -> int:
        output = folder / f"{track['recording_id']}.%(ext)s"
        code = run_command(yt_download_args(track["url"], output, proxy, audio_format=audio_format))
        if code:
            track["state"] = "failed"
            track["error"] = _download_error(run_command)
            return code
        track["state"] = "downloaded"
        track.pop("error", None)
        tags = {key: track[key] for key in _TAG_KEYS if key in track}
        tags["musicbrainz_albumid"] = job["release_mbid"]
        tags["musicbrainz_trackid"] = track["recording_id"]
        tag(output, tags)
        return 0

    def run_job(
        self,
        job_id,
        run_command,
        existing_paths,
        duplicate_action,
        beets_text,
        write_tags=None,
        proxy: str = "",
        audio_format: str = "original",
    ) -> None:
        tag = write_tags or _write_nothing
        job = self.get(job_id)
        job["status"] = "downloading"
        self._replace(job)
        folder = inbox_dir() / job_id
        folder.mkdir(parents=True, exist_ok=True)
        failed = False
        succeeded = False
        for track in job["tracks"]:
            if track["state"] == "skipped":
                continue
            track["state"] = "downloading"
            self._replace(job)
            code = self._download(job, track, folder, run_command, tag, proxy, audio_format)
            self._replace(job)
            failed = failed or code != 0
            succeeded = succeeded or code == 0
        job["had_failure"] = failed
        if not succeeded:
            job["status"] = "failed"
            errors = [item["error"] for item in job["tracks"] if item.get("error")]
            if errors:
                job["log"] = "\n".join(errors)
            self._replace(job)
            return
        if duplicate_action in DESTRUCTIVE and existing_paths:
            job["status"] = "aguardando_confirmacao"
            job["deletion"] = _with_empty_parents(existing_paths)
            job["pending_action"] = duplicate_action
            job["beets_text"] = beets_text
            self._replace(job)
            return
        self._import(job, run_command, beets_text, duplicate_action, job["had_failure"])

    def confirm_delete(self, job_id, run_command, beets_text) -> None:
        job = self.get(job_id)
        self._import(
            job, run_command, beets_text,
            job.get("pending_action") or "skip", bool(job.get("had_failure")),
        )

    def skip_duplicates(self, job_id, run_command, beets_text) -> None:
        job = self.get(job_id)
        self._import(job, run_command, beets_text, "skip", bool(job.get("had_failure")))

    def retry_import(self, job_id, run_command, beets_text) -> None:
        job = self.get(job_id)
        self._import(job, run_command, beets_text, "skip", bool(job.get("had_failure")))

    def retry_track(
        self,
        job_id,
        recording_id,
        run_command,
        existing_paths,
        duplicate_action,
        beets_text,
        write_tags=None,
        proxy: str = "",
        audio_format: str = "original",
    ) -> None:
        tag = write_tags or _write_nothing
        job = self.get(job_id)
        track = next(
            (item for item in job["tracks"] if item.get("recording_id") == recording_id),
            None,
        )
        if track is None or not track.get("url"):
            raise KeyError(recording_id)
        track["state"] = "queued"
        track.pop("error", None)
        job["status"] = "downloading"
        job["log"] = ""
        self._replace(job)
        folder = inbox_dir() / job_id
        folder.mkdir(parents=True, exist_ok=True)
        code = self._download(job, track, folder, run_command, tag, proxy, audio_format)
        job["had_failure"] = any(item["state"] == "failed" for item in job["tracks"])
        self._replace(job)
        if code:
            imported = any(
                item["state"] == "downloaded" and item is not track for item in job["tracks"]
            )
            job["status"] = "done_with_failures" if imported else "failed"
            job["log"] = track.get("error") or "yt-dlp failed"
            self._replace(job)
            return
        if duplicate_action in DESTRUCTIVE and existing_paths:
            job["status"] = "aguardando_confirmacao"
            job["deletion"] = _with_empty_parents(existing_paths)
            job["pending_action"] = duplicate_action
            job["beets_text"] = beets_text
            self._replace(job)
            return
        self._import(job, run_command, beets_text, duplicate_action, job["had_failure"])

    def mark_interrupted(self) -> None:
        with self._lock:
            jobs = self._all()
            for job in jobs:
                if job["status"] not in ACTIVE:
                    continue
                job["status"] = "interrupted"
                for track in job.get("tracks") or []:
                    if track.get("state") in {"queued", "downloading"}:
                        track["state"] = "failed"
                        track["error"] = "Interrompido. Use Baixar de novo."
            self._save(jobs)

    def _import(self, job, run_command, beets_text, action, had_failure) -> None:
        folder = inbox_dir() / job["id"]
        folder.mkdir(parents=True, exist_ok=True)
        config = folder / "import-config.yaml"
        config.write_text(config_for_new_import(beets_text, action))
        job["status"] = "importing"
        self._replace(job)
        before = _audio_paths(folder)
        code = run_command(["beet", "--config", str(config), *beet_import_new_args(folder)[1:]])
        if code != 0:
            job["status"] = "failed"
            job["log"] = "beet import failed"
        else:
            remained = [path for path in before if path.exists()]
            if before and len(remained) == len(before):
                job["status"] = "failed"
                job["log"] = _left_behind_log(folder, run_command, nothing=True)
            elif remained:
                job["status"] = "done_with_failures"
                job["log"] = _left_behind_log(folder, run_command, nothing=False)
            else:
                job["status"] = "done_with_failures" if had_failure else "done"
        self._replace(job)
