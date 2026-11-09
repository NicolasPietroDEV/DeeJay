import { FormEvent, useEffect, useRef, useState } from "react";
import { useParams } from "react-router-dom";
import * as api from "../api";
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
  settled: boolean;
  edited: boolean;
  selected: boolean;
  query: string;
  detail: string;
};

export function ReviewPage() {
  const { mbid = "" } = useParams();
  const [rows, setRows] = useState<Row[]>([]);
  const [ready, setReady] = useState(false);
  const [candidatesSettled, setCandidatesSettled] = useState(false);
  const [warnings, setWarnings] = useState<string[]>([]);
  const [error, setError] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const busy = useRef(false);
  const openMbid = useRef(mbid);
  openMbid.current = mbid;

  useEffect(() => {
    if (!mbid) return;
    let live = true;
    setReady(false);
    setCandidatesSettled(false);
    setRows([]);
    setWarnings([]);
    setError("");
    busy.current = false;
    setSubmitting(false);
    api.release(mbid)
      .then(async (album) => {
        if (!live) return;
        setRows(album.tracks.map((track) => ({
          recording_id: track.recording_id,
          position: track.position,
          title: track.title,
          artist: track.artist,
          duration: track.length_seconds,
          inLibrary: Boolean(track.already_in_library),
          candidates: [],
          chosen: 0,
          settled: false,
          edited: false,
          selected: !track.already_in_library,
          query: "",
          detail: "",
        })));
        setReady(true);
        const found = await api.candidates(mbid);
        if (!live) return;
        const byId = new Map(found.tracks.map((item) => [item.recording_id, item.candidates]));
        setRows((current) => current.map((row) => row.edited ? row : {
          ...row,
          candidates: byId.get(row.recording_id) ?? [],
          chosen: 0,
          settled: true,
        }));
        setCandidatesSettled(true);
      })
      .catch((err: unknown) => {
        if (!live) return;
        setCandidatesSettled(true);
        setError(err instanceof Error ? err.message : "Falha na API.");
      });
    return () => {
      live = false;
    };
  }, [mbid]);

  function patch(index: number, update: (row: Row) => Row) {
    setRows((current) => current.map((row, i) => (i === index ? update(row) : row)));
  }

  async function lookup(index: number, query: string, row: Row) {
    const requested = mbid;
    try {
      const found = await api.searchCandidate({
        query,
        artist: row.artist,
        title: row.title,
        duration: row.duration,
      });
      if (openMbid.current !== requested) return;
      patch(index, (item) => ({
        ...item,
        candidates: found.candidates,
        chosen: 0,
        detail: "",
        settled: true,
        edited: true,
      }));
    } catch (err: unknown) {
      if (openMbid.current !== requested) return;
      const message = err instanceof Error ? err.message : "Falha na API.";
      patch(index, (item) => ({ ...item, detail: message }));
    }
  }

  function onSearch(event: FormEvent, index: number) {
    event.preventDefault();
    const row = rows[index];
    if (row) void lookup(index, row.query, row);
  }

  async function confirm() {
    if (busy.current) return;
    const requested = mbid;
    const tracks = rows.map((row) => ({
      recording_id: row.recording_id,
      title: row.title,
      artist: row.artist,
      url: row.candidates[row.chosen]?.url ?? "",
      selected: row.selected,
    }));
    busy.current = true;
    setSubmitting(true);
    try {
      const result = await api.createJob({ release_mbid: requested, tracks });
      if (openMbid.current !== requested) return;
      setWarnings(result.warnings);
      setError("");
    } catch (err: unknown) {
      if (openMbid.current !== requested) return;
      setError(err instanceof Error ? err.message : "Falha na API.");
    } finally {
      busy.current = false;
      if (openMbid.current === requested) setSubmitting(false);
    }
  }

  return (
    <>
      {error && <p role="alert">{error}</p>}
      {rows.map((row, index) => {
        const chosen = row.candidates[row.chosen];
        return (
          <section key={`${row.recording_id}-${row.position}`}>
            <TrackRow
              track={{
                position: row.position,
                title: row.title,
                confidence: chosen ? chosen.confidence : null,
                found: row.settled && row.candidates.length > 0,
                settled: row.settled,
                alternatives: row.candidates.filter((_, i) => i !== row.chosen).map((item) => item.title),
                inLibrary: row.inLibrary,
              }}
              checked={row.selected}
              onChecked={(selected) => patch(index, (item) => ({ ...item, selected }))}
              onAlternative={(title) => patch(index, (item) => {
                const chosenIndex = item.candidates.findIndex((candidate, i) =>
                  i !== item.chosen && candidate.title === title);
                return chosenIndex < 0 ? item : { ...item, chosen: chosenIndex, edited: true };
              })}
            />
            {chosen && <p>{chosen.title}</p>}
            {row.detail && <p>{row.detail}</p>}
            <form onSubmit={(event) => onSearch(event, index)}>
              <input
                aria-label={`Busca para ${row.title}`}
                value={row.query}
                onChange={(event) => patch(index, (item) => ({ ...item, query: event.target.value }))}
              />
              <button type="submit">Buscar</button>
            </form>
          </section>
        );
      })}
      {ready && (
        <button type="button" disabled={!candidatesSettled || submitting} onClick={() => void confirm()}>Confirmar</button>
      )}
      {warnings.map((warning, index) => <p key={index}>{warning}</p>)}
    </>
  );
}
