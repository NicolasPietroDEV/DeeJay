import { FormEvent, useState } from "react";
import { Link } from "react-router-dom";
import * as api from "../api";
import { Cover } from "../components/Cover";
import { AlertIcon, SearchIcon } from "../components/Icons";

const PRIMARY_TYPE: Record<string, string> = {
  album: "álbum",
  single: "single",
  ep: "EP",
};

function releaseMeta(release: api.ReleaseHit) {
  const primary = PRIMARY_TYPE[release.primary_type.toLowerCase()] ?? release.primary_type;
  const types = [primary, ...release.secondary_types.map((type) => type.toLowerCase())].filter(Boolean).join(" · ");
  const count = `${release.track_count} ${release.track_count === 1 ? "faixa" : "faixas"}`;
  return [release.year, types, count].filter(Boolean).join(" · ");
}

export function SearchPage() {
  const [query, setQuery] = useState("");
  const [releases, setReleases] = useState<api.ReleaseHit[]>([]);
  const [hiddenByBan, setHiddenByBan] = useState(false);
  const [error, setError] = useState("");
  const [phase, setPhase] = useState<"idle" | "loading" | "done" | "error">("idle");

  async function runSearch(text: string) {
    if (!text.trim()) return;
    setPhase("loading");
    setError("");
    setReleases([]);
    setHiddenByBan(false);
    try {
      const data = await api.search(text);
      setReleases(data.releases);
      setHiddenByBan(data.hidden_by_ban);
      setPhase("done");
    } catch (err: unknown) {
      setPhase("error");
      setError(err instanceof Error ? err.message : "Falha na API.");
    }
  }

  function onSubmit(event: FormEvent) {
    event.preventDefault();
    void runSearch(query);
  }

  return (
    <>
      <div className="page-head">
        <div>
          <p className="eyebrow">MusicBrainz + YouTube Music</p>
          <h1>Encontre o lançamento certo</h1>
          <p className="lede">
            Digite artista, álbum ou música. O DeeJay cruza os resultados e mostra onde baixar cada faixa.
          </p>
        </div>
      </div>

      <form className="hero-search" onSubmit={onSubmit} role="search">
        <label className="search-field">
          <span className="sr-only">Artista, álbum ou música</span>
          <SearchIcon className="search-icon" />
          <input
            value={query}
            onChange={(event) => setQuery(event.target.value)}
            placeholder="Radiohead, OK Computer, Paranoid Android…"
            autoComplete="off"
            enterKeyHint="search"
          />
        </label>
        <button type="submit" disabled={phase === "loading" || !query.trim()}>Buscar</button>
      </form>

      <div aria-live="polite" className="results-status">
        {phase === "loading" && (
          <div className="loading-row">
            <span className="spinner" aria-hidden="true" />
            <span>Buscando…</span>
          </div>
        )}
        {hiddenByBan && <p className="banner">Só havia coletânea oculta pelo ajuste.</p>}
        {error && (
          <div className="alert" role="alert">
            <AlertIcon />
            <div>
              <p>{error}</p>
              <button className="ghost tiny" type="button" onClick={() => void runSearch(query)}>
                Tentar de novo
              </button>
            </div>
          </div>
        )}
      </div>

      {phase === "done" && releases.length === 0 && (
        <div className="empty-state">
          <SearchIcon />
          <p>Nada encontrado. Confira a grafia ou tente só o artista.</p>
        </div>
      )}

      {phase === "loading" && (
        <ul className="cards" aria-hidden="true">
          {[0, 1, 2].map((item) => <li className="release-card skeleton" key={item} />)}
        </ul>
      )}

      <ul className="cards">
        {releases.map((release) => (
          <li className="release-card" key={release.mbid}>
            <Cover src={release.cover_url} name={release.title} />
            <div className="release-body">
              <p className="release-artist">{release.artist}</p>
              <h2 className="release-title">{release.title}</h2>
              <p className="meta">{releaseMeta(release)}</p>
              <div className="release-flags">
                {release.matched_track && <p className="note">Inclui a faixa {release.matched_track}</p>}
                {release.already_cataloged && <span className="badge">Já catalogado</span>}
              </div>
              <div className="actions">
                {release.matched_track ? (
                  <>
                    <Link className="button" to={`/review/${release.mbid}?faixa=${encodeURIComponent(release.matched_track)}`}>
                      Baixar só esta faixa
                    </Link>
                    <Link className="button ghost" to={`/review/${release.mbid}`}>Ver álbum completo</Link>
                  </>
                ) : (
                  <Link className="button" to={`/review/${release.mbid}`}>Escolher faixas</Link>
                )}
              </div>
            </div>
          </li>
        ))}
      </ul>
    </>
  );
}
