import { FormEvent, useEffect, useRef, useState } from "react";
import * as api from "../api";

type Item = { artist: string; album: string; title: string; path: string };

export function LibraryPage() {
  const [query, setQuery] = useState("");
  const [items, setItems] = useState<Item[]>([]);
  const [error, setError] = useState("");
  const ticket = useRef(0);

  async function load(q: string) {
    const mine = ++ticket.current;
    try {
      const data = await api.library(q);
      if (mine !== ticket.current) return;
      setItems(data.items ?? []);
      setError("");
    } catch (err: unknown) {
      if (mine !== ticket.current) return;
      setError(err instanceof Error ? err.message : "Falha na API.");
    }
  }

  useEffect(() => { void load(""); }, []);

  function onSubmit(event: FormEvent) {
    event.preventDefault();
    void load(query);
  }

  return (
    <>
      <h1>Biblioteca</h1>
      <form onSubmit={onSubmit}>
        <label>
          Busca
          <input value={query} onChange={(event) => setQuery(event.target.value)} />
        </label>
        <button type="submit">Buscar</button>
      </form>
      {error && <p role="alert">{error}</p>}
      <ul>
        {items.map((item, index) => (
          <li key={`${item.path}-${index}`}>
            <span>{item.artist}</span>
            <span>{item.album}</span>
            <span>{item.title}</span>
          </li>
        ))}
      </ul>
    </>
  );
}
