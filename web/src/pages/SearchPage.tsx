import { FormEvent, useState } from "react";
import { Link } from "react-router-dom";
import * as api from "../api";

export function SearchPage() {
  const [query, setQuery] = useState("");
  const [releases, setReleases] = useState<api.ReleaseHit[]>([]);
  const [hiddenByBan, setHiddenByBan] = useState(false);
  const [error, setError] = useState("");

  async function onSubmit(event: FormEvent) {
    event.preventDefault();
    try {
      const data = await api.search(query);
      setReleases(data.releases);
      setHiddenByBan(data.hidden_by_ban);
      setError("");
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Falha na API.");
    }
  }

  return (
    <>
      <form onSubmit={(event) => void onSubmit(event)}>
        <label>
          Busca
          <input value={query} onChange={(event) => setQuery(event.target.value)} />
        </label>
        <button type="submit">Buscar</button>
      </form>
      {error && <p role="alert">{error}</p>}
      {hiddenByBan && <p>Só havia coletânea oculta pelo ajuste.</p>}
      <ul>
        {releases.map((release) => (
          <li key={release.mbid}>
            <Link to={`/review/${release.mbid}`}>
              <span>{release.artist}</span>
              <span>{release.title}</span>
              <span>{release.year}</span>
              <span>{[release.primary_type, ...release.secondary_types].filter(Boolean).join(" · ")}</span>
              <span>{release.track_count} {release.track_count === 1 ? "faixa" : "faixas"}</span>
            </Link>
            {release.matched_track && <span>Inclui a faixa {release.matched_track}</span>}
            {release.already_cataloged && <span>Já catalogado</span>}
          </li>
        ))}
      </ul>
    </>
  );
}
