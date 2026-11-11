import { FormEvent, useState } from "react";
import { Link } from "react-router-dom";
import * as api from "../api";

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
  const [artist, setArtist] = useState("");
  const [track, setTrack] = useState("");
  const [album, setAlbum] = useState("");
  const [releases, setReleases] = useState<api.ReleaseHit[]>([]);
  const [hiddenByBan, setHiddenByBan] = useState(false);
  const [error, setError] = useState("");
  const [phase, setPhase] = useState<"idle" | "loading" | "done" | "error">("idle");

  async function onSubmit(event: FormEvent) {
    event.preventDefault();
    if (!artist.trim() && !track.trim() && !album.trim()) return;
    setPhase("loading");
    setError("");
    setReleases([]);
    setHiddenByBan(false);
    try {
      const data = await api.search({ artist, track, album });
      setReleases(data.releases);
      setHiddenByBan(data.hidden_by_ban);
      setPhase("done");
    } catch (err: unknown) {
      setPhase("error");
      setError(err instanceof Error ? err.message : "Falha na API.");
    }
  }

  return (
    <>
      <h1>Buscar</h1>
      <p className="lede">Preencha o que souber: artista, música ou álbum.</p>
      <form className="searchbar" onSubmit={(event) => void onSubmit(event)}>
        <label>
          Artista
          <input value={artist} onChange={(event) => setArtist(event.target.value)} />
        </label>
        <label>
          Música
          <input value={track} onChange={(event) => setTrack(event.target.value)} />
        </label>
        <label>
          Álbum
          <input value={album} onChange={(event) => setAlbum(event.target.value)} />
        </label>
        <button type="submit">Buscar</button>
      </form>
      {phase === "loading" && <p className="muted">Buscando…</p>}
      {error && <p className="alert" role="alert">{error}</p>}
      {hiddenByBan && <p>Só havia coletânea oculta pelo ajuste.</p>}
      {phase === "done" && releases.length === 0 && (
        <p className="empty">Nada encontrado. Confira a grafia ou tente só o artista.</p>
      )}
      <ul className="cards">
        {releases.map((release) => (
          <li className="card" key={release.mbid}>
            <p className="release-artist">{release.artist}</p>
            <h2 className="release-title">{release.title}</h2>
            <p className="meta">{releaseMeta(release)}</p>
            {release.matched_track && <p className="note">Inclui a faixa {release.matched_track}</p>}
            {release.already_cataloged && <span className="badge">Já catalogado</span>}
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
          </li>
        ))}
      </ul>
    </>
  );
}
