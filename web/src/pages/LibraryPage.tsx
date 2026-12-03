import { FormEvent, useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import * as api from "../api";
import { Cover } from "../components/Cover";
import { LibraryIcon, SearchIcon } from "../components/Icons";

type Album = {
  key: string;
  title: string;
  artist: string;
  cover: string | null;
  items: api.LibraryItem[];
};

function clock(seconds?: number | null) {
  if (seconds == null || !Number.isFinite(seconds)) return "";
  const total = Math.max(0, Math.round(seconds));
  return `${Math.floor(total / 60)}:${String(total % 60).padStart(2, "0")}`;
}

function groupAlbums(items: api.LibraryItem[]) {
  const albums = new Map<string, Album>();
  for (const item of items) {
    const artist = item.album_artist || item.artist || "";
    const key = `${artist}\u0000${item.album}`;
    let album = albums.get(key);
    if (!album) {
      album = { key, title: item.album || "Sem álbum", artist, cover: item.cover_url ?? null, items: [] };
      albums.set(key, album);
    }
    album.items.push(item);
    album.cover = album.cover ?? item.cover_url ?? null;
  }
  return [...albums.values()];
}

export function LibraryPage() {
  const [query, setQuery] = useState("");
  const [items, setItems] = useState<api.LibraryItem[]>([]);
  const [error, setError] = useState("");
  const [ready, setReady] = useState(false);
  const ticket = useRef(0);

  async function load(q: string) {
    const mine = ++ticket.current;
    try {
      const data = await api.library(q);
      if (mine !== ticket.current) return;
      setItems(data.items ?? []);
      setError("");
      setReady(true);
    } catch (err: unknown) {
      if (mine !== ticket.current) return;
      setError(err instanceof Error ? err.message : "Falha na API.");
      setReady(true);
    }
  }

  useEffect(() => {
    const timer = setTimeout(() => { void load(query); }, 250);
    return () => clearTimeout(timer);
  }, [query]);

  function onSubmit(event: FormEvent) {
    event.preventDefault();
    void load(query);
  }

  const albums = groupAlbums(items);

  return (
    <>
      <div className="page-head">
        <div>
          <p className="eyebrow">Coletânea em disco</p>
          <h1>Biblioteca</h1>
          <p className="lede">Tudo o que está na pasta de música, lido diretamente dos arquivos.</p>
        </div>
      </div>

      <form className="searchbar inline-search" onSubmit={onSubmit} role="search">
        <label className="search-field">
          <span className="sr-only">Buscar na biblioteca</span>
          <SearchIcon className="search-icon" />
          <input
            value={query}
            onChange={(event) => setQuery(event.target.value)}
            placeholder="Artista, álbum ou faixa…"
            autoComplete="off"
          />
        </label>
        <button className="ghost" type="submit">Buscar</button>
      </form>

      {error && <p className="alert" role="alert">{error}</p>}
      {ready && !error && items.length === 0 && (
        <div className="empty-state">
          <LibraryIcon />
          <p>
            {query ? "Nada corresponde à busca." : "A pasta da biblioteca está vazia."}
          </p>
          {!query && <Link className="button" to="/">Buscar e baixar uma faixa</Link>}
        </div>
      )}

      {items.length > 0 && (
        <>
          <p className="muted library-count">
            {items.length} {items.length === 1 ? "faixa" : "faixas"} em{" "}
            {albums.length} {albums.length === 1 ? "álbum" : "álbuns"}
          </p>
          <div className="album-groups">
            {albums.map((album) => (
              <section className="album-group" key={album.key}>
                <header className="album-head">
                  <Cover src={album.cover} name={album.title} size="md" />
                  <div>
                    <h2>{album.title}</h2>
                    <p className="muted">{album.artist || "Artista desconhecido"}</p>
                  </div>
                  <span className="badge">{album.items.length} {album.items.length === 1 ? "faixa" : "faixas"}</span>
                </header>
                <ul className="album-tracks">
                  {album.items.map((item, index) => (
                    <li key={`${item.path}-${index}`}>
                      <span className="pos">{item.track ? String(item.track).padStart(2, "0") : "—"}</span>
                      <span className="title">{item.title}</span>
                      {item.duration ? <span className="muted duration">{clock(item.duration)}</span> : null}
                    </li>
                  ))}
                </ul>
              </section>
            ))}
          </div>
        </>
      )}
    </>
  );
}
