import { FormEvent, useEffect, useRef, useState } from "react";
import { useNavigate, useParams, useSearchParams } from "react-router-dom";
import * as api from "../api";
import { Cover } from "../components/Cover";
import { TrackRow } from "../components/TrackRow";

type Row = {
  recording_id: string;
  position: number;
  title: string;
  artist: string;
  duration: number | null;
  inLibrary: boolean;
  candidates: api.Candidate[];
  chosen: number;
  status: "idle" | "loading" | "done" | "error";
  edited: boolean;
  selected: boolean;
  query: string;
  detail: string;
};

type Header = { title: string; artist: string; year: string; cover: string };

const EMPTY_HEADER: Header = { title: "", artist: "", year: "", cover: "" };

function clock(seconds: number | null) {
  if (seconds == null || !Number.isFinite(seconds)) return "";
  const total = Math.max(0, Math.round(seconds));
  return `${Math.floor(total / 60)}:${String(total % 60).padStart(2, "0")}`;
}

function yearFrom(date: string) {
  return /(\d{4})/.exec(date)?.[1] ?? "";
}

function chosenUrl(row: Row) {
  return row.candidates[row.chosen]?.url ?? "";
}

function formatCandidate(candidate: api.Candidate) {
  const length = clock(candidate.duration);
  return length ? `${candidate.title} — ${candidate.channel} · ${length}` : `${candidate.title} — ${candidate.channel}`;
}

function downloadLabel(count: number) {
  return count === 1 ? "Baixar 1 faixa" : `Baixar ${count} faixas`;
}

export function ReviewPage() {
  const { mbid = "" } = useParams();
  const [params] = useSearchParams();
  const faixa = params.get("faixa");
  const navigate = useNavigate();
  const queryKey = `${mbid}\n${faixa ?? ""}`;
  const [activeKey, setActiveKey] = useState(queryKey);
  const [header, setHeader] = useState<Header>(EMPTY_HEADER);
  const [rows, setRows] = useState<Row[]>([]);
  const [ready, setReady] = useState(false);
  const [error, setError] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [limit, setLimit] = useState<number | null>(null);
  const busy = useRef(false);
  const rowsRef = useRef(rows);
  const readyRef = useRef(ready);
  const generation = useRef(0);
  const started = useRef(new Set<string>());
  const flightToken = useRef(new Map<string, number>());
  const flightSeq = useRef(0);
  const limitRef = useRef(1);
  const settingsReady = useRef(false);
  rowsRef.current = rows;
  readyRef.current = ready;
  settingsReady.current = limit !== null;
  limitRef.current = limit ?? 1;

  if (activeKey !== queryKey) {
    setActiveKey(queryKey);
    generation.current += 1;
    started.current = new Set();
    flightToken.current = new Map();
    setRows([]);
    setHeader(EMPTY_HEADER);
    setReady(false);
    setSubmitting(false);
    setError("");
    busy.current = false;
  }

  useEffect(() => {
    if (!mbid) return;
    const gen = generation.current;
    let live = true;
    api.release(mbid)
      .then((album) => {
        if (!live || generation.current !== gen) return;
        const info = album.release ?? {};
        setHeader({
          title: info.title ?? "",
          artist: info.artist ?? "",
          year: yearFrom(info.date ?? ""),
          cover: info.cover_url ?? "",
        });
        const needle = faixa?.trim().toLowerCase() ?? null;
        setRows((album.tracks ?? []).map((track) => ({
          recording_id: track.recording_id,
          position: track.position,
          title: track.title,
          artist: track.artist,
          duration: track.length_seconds,
          inLibrary: Boolean(track.already_in_library),
          candidates: [],
          chosen: 0,
          status: "idle",
          edited: false,
          selected: needle !== null
            ? track.title.trim().toLowerCase() === needle
            : !track.already_in_library,
          query: "",
          detail: "",
        })));
        setReady(true);
      })
      .catch((err: unknown) => {
        if (!live || generation.current !== gen) return;
        setReady(true);
        setError(err instanceof Error ? err.message : "Falha na API.");
      });
    return () => {
      live = false;
    };
  }, [mbid, faixa]);

  useEffect(() => {
    let live = true;
    api.settings()
      .then((data) => { if (live) setLimit(api.searchConcurrency(data.search_concurrency)); })
      .catch(() => { if (live) setLimit(1); });
    return () => { live = false; };
  }, []);

  function schedule() {
    if (!readyRef.current || !settingsReady.current) return;
    const gen = generation.current;
    const requested = mbid;
    while (flightToken.current.size < limitRef.current) {
      const row = rowsRef.current.find((item) =>
        item.selected && item.status === "idle" && !flightToken.current.has(item.recording_id) && !started.current.has(item.recording_id));
      if (!row) return;
      const recordingId = row.recording_id;
      const token = ++flightSeq.current;
      flightToken.current.set(recordingId, token);
      started.current.add(recordingId);
      setRows((current) => current.map((item) =>
        item.recording_id === recordingId && item.status === "idle" ? { ...item, status: "loading" } : item));
      void fetchTrack(gen, requested, recordingId, token);
    }
  }

  async function fetchTrack(gen: number, requested: string, recordingId: string, token: number) {
    try {
      const found = await api.candidatesFor(requested, [recordingId]);
      if (generation.current !== gen) return;
      const candidates = found.tracks.find((item) => item.recording_id === recordingId)?.candidates ?? [];
      setRows((current) => current.map((item) => {
        if (item.recording_id !== recordingId) return item;
        if (item.edited) return item.status === "loading" ? { ...item, status: "done" } : item;
        return { ...item, candidates, chosen: 0, status: "done", detail: "" };
      }));
    } catch {
      if (generation.current !== gen) return;
      setRows((current) => current.map((item) => {
        if (item.recording_id !== recordingId || item.edited) return item;
        return { ...item, status: "error" };
      }));
    } finally {
      if (flightToken.current.get(recordingId) !== token) return;
      flightToken.current.delete(recordingId);
      if (generation.current !== gen) return;
      schedule();
    }
  }

  useEffect(() => {
    schedule();
  });

  function patch(recordingId: string, update: (row: Row) => Row) {
    setRows((current) => current.map((row) => (row.recording_id === recordingId ? update(row) : row)));
  }

  async function lookup(recordingId: string, query: string, row: Row) {
    const gen = generation.current;
    try {
      const found = await api.searchCandidate({
        query,
        artist: row.artist,
        title: row.title,
        duration: row.duration,
      });
      if (generation.current !== gen) return;
      patch(recordingId, (item) => ({
        ...item,
        candidates: found.candidates,
        chosen: 0,
        detail: "",
        status: "done",
        edited: true,
      }));
    } catch (err: unknown) {
      if (generation.current !== gen) return;
      const message = err instanceof Error ? err.message : "Falha na API.";
      patch(recordingId, (item) => ({ ...item, detail: message }));
    }
  }

  function onSearch(event: FormEvent, recordingId: string) {
    event.preventDefault();
    const row = rowsRef.current.find((item) => item.recording_id === recordingId);
    if (row) void lookup(recordingId, row.query, row);
  }

  async function confirm() {
    if (busy.current) return;
    const gen = generation.current;
    const requested = mbid;
    const current = rowsRef.current;
    const selectedRows = current.filter((row) => row.selected);
    const pending = selectedRows.some((row) => row.status === "idle" || row.status === "loading");
    const readyCount = selectedRows.filter((row) => chosenUrl(row)).length;
    if (pending || readyCount === 0) return;
    busy.current = true;
    setSubmitting(true);
    setError("");
    try {
      const result = await api.createJob({
        release_mbid: requested,
        release_title: header.title,
        release_artist: header.artist,
        tracks: current.map((row) => ({
          recording_id: row.recording_id,
          title: row.title,
          artist: row.artist,
          url: chosenUrl(row),
          selected: row.selected,
        })),
      });
      if (generation.current !== gen) return;
      navigate("/jobs", { state: { warnings: result.warnings } });
    } catch (err: unknown) {
      if (generation.current !== gen) return;
      setError(err instanceof Error ? err.message : "Falha na API.");
    } finally {
      if (generation.current !== gen) return;
      busy.current = false;
      setSubmitting(false);
    }
  }

  const selectedRows = rows.filter((row) => row.selected);
  const withUrl = selectedRows.filter((row) => chosenUrl(row));
  const searching = selectedRows.some((row) => row.status === "idle" || row.status === "loading");
  const missing = selectedRows.filter((row) => row.status === "done" && !chosenUrl(row)).length;
  const helper = searching
    ? "Aguarde a busca das faixas marcadas…"
    : withUrl.length === 0
      ? "Marque ao menos uma faixa encontrada."
      : missing > 0
        ? `${missing} sem faixa encontrada serão ignoradas`
        : "";
  const subtitle = [header.artist, header.year].filter(Boolean).join(" · ");

  return (
    <>
      <div className="release-hero">
        <Cover src={header.cover} name={header.title || "Álbum"} size="lg" />
        <div className="release-hero-body">
          <p className="eyebrow">Revisão do lançamento</p>
          <h1>{header.title || "Álbum"}</h1>
          {subtitle && <p className="subhead">{subtitle}</p>}
          <a
            className="source-link"
            href={`https://musicbrainz.org/release/${encodeURIComponent(mbid)}`}
            target="_blank"
            rel="noreferrer"
          >
            Ver no MusicBrainz
          </a>
        </div>
      </div>
      {error && (
        <div className="alert" role="alert">
          <p>{error}</p>
        </div>
      )}
      {rows.length > 0 && (
        <div className="toolbar">
          <button className="ghost tiny" type="button" onClick={() => setRows((current) => current.map((row) => ({ ...row, selected: true })))}>
            Marcar todas
          </button>
          <button className="ghost tiny" type="button" onClick={() => setRows((current) => current.map((row) => ({ ...row, selected: false })))}>
            Desmarcar todas
          </button>
          <span className="muted">{selectedRows.length} de {rows.length} faixas</span>
          <span className="muted">{withUrl.length} com candidato</span>
        </div>
      )}
      <div className="tracks">
        {rows.map((row) => {
          const chosen = row.candidates[row.chosen];
          return (
            <section className="track" key={`${row.recording_id}-${row.position}`}>
              <TrackRow
                track={{
                  position: row.position,
                  title: row.title,
                  length: clock(row.duration),
                  confidence: chosen && row.status === "done" ? chosen.confidence : null,
                  found: row.status === "done" && row.candidates.length > 0,
                  settled: row.status === "done",
                  searching: row.status === "loading",
                  waiting: row.status === "idle",
                  failed: row.status === "error",
                  candidate: chosen ? formatCandidate(chosen) : "",
                  alternatives: row.candidates
                    .filter((_, index) => index !== row.chosen)
                    .map((item) => ({ title: item.title, confidence: item.confidence })),
                  inLibrary: row.inLibrary,
                }}
                checked={row.selected}
                onChecked={(selected) => patch(row.recording_id, (item) => ({ ...item, selected }))}
                onRetry={() => {
                  started.current.delete(row.recording_id);
                  patch(row.recording_id, (item) => ({ ...item, status: "idle", edited: false, detail: "" }));
                }}
                onAlternative={(title) => patch(row.recording_id, (item) => {
                  const chosenIndex = item.candidates.findIndex((candidate, index) =>
                    index !== item.chosen && candidate.title === title);
                  return chosenIndex < 0 ? item : { ...item, chosen: chosenIndex, edited: true };
                })}
              >
                <form className="manual" onSubmit={(event) => onSearch(event, row.recording_id)}>
                  <input
                    aria-label={`Busca para ${row.title}`}
                    placeholder="Buscar no YouTube Music"
                    value={row.query}
                    onChange={(event) => patch(row.recording_id, (item) => ({ ...item, query: event.target.value }))}
                  />
                  <button className="ghost" type="submit">Buscar</button>
                </form>
                {row.detail && <p className="muted">{row.detail}</p>}
              </TrackRow>
            </section>
          );
        })}
      </div>
      {ready && (
        <div className="confirm">
          {helper && <p className="hint">{helper}</p>}
          <button
            type="button"
            disabled={searching || withUrl.length === 0 || submitting}
            onClick={() => void confirm()}
          >
            {downloadLabel(withUrl.length)}
          </button>
        </div>
      )}
    </>
  );
}
