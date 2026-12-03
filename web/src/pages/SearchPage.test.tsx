import { fireEvent, render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { SearchPage } from "./SearchPage";

function json(body: unknown, status = 200) {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

const hit = {
  mbid: "abc",
  artist: "Radiohead",
  title: "OK Computer",
  year: "1997",
  primary_type: "album",
  secondary_types: [],
  track_count: 12,
  matched_track: "Paranoid Android",
  already_cataloged: true,
  cover_url: "https://coverartarchive.org/release/abc/front-250",
};

const QUERY_LABEL = "Artista, álbum ou música";

function type(value: string) {
  fireEvent.change(screen.getByLabelText(QUERY_LABEL), { target: { value } });
}

afterEach(() => {
  vi.unstubAllGlobals();
});

test("searches with one field, shows a matched track, a cover, and the ban message", async () => {
  vi.stubGlobal("fetch", vi.fn(async () => json({ releases: [hit], hidden_by_ban: true })));
  render(<MemoryRouter><SearchPage /></MemoryRouter>);
  expect(screen.getByText(/Digite artista, álbum ou música/)).toBeInTheDocument();
  type("Radiohead");
  fireEvent.click(screen.getByRole("button", { name: "Buscar" }));
  expect(await screen.findByText("Inclui a faixa Paranoid Android")).toBeInTheDocument();
  expect(vi.mocked(fetch).mock.calls[0][0]).toBe("/api/search?q=Radiohead");
  expect(screen.getByText("Já catalogado")).toBeInTheDocument();
  expect(screen.getByText("Só havia coletânea oculta pelo ajuste.")).toBeInTheDocument();
  expect(screen.getByText("1997 · álbum · 12 faixas")).toBeInTheDocument();
  expect(screen.getByRole("img", { name: "Capa de OK Computer" })).toHaveAttribute(
    "src",
    "https://coverartarchive.org/release/abc/front-250",
  );
});

test("keeps the query and shows the error when search fails", async () => {
  vi.stubGlobal("fetch", vi.fn(async () => json({ error: "MusicBrainz indisponível" }, 502)));
  render(<MemoryRouter><SearchPage /></MemoryRouter>);
  type("Radiohead");
  fireEvent.click(screen.getByRole("button", { name: "Buscar" }));
  expect(await screen.findByText("MusicBrainz indisponível")).toBeInTheDocument();
  expect(screen.getByLabelText(QUERY_LABEL)).toHaveValue("Radiohead");
});

test("a matched track offers the single download and the full album", async () => {
  vi.stubGlobal("fetch", vi.fn(async () => json({ releases: [hit], hidden_by_ban: false })));
  render(<MemoryRouter><SearchPage /></MemoryRouter>);
  type("Radiohead");
  fireEvent.click(screen.getByRole("button", { name: "Buscar" }));
  expect(await screen.findByRole("link", { name: "Baixar só esta faixa" })).toHaveAttribute(
    "href",
    "/review/abc?faixa=Paranoid%20Android",
  );
  expect(screen.getByRole("link", { name: "Ver álbum completo" })).toHaveAttribute("href", "/review/abc");
});

test("a release without a matched track only offers choosing tracks", async () => {
  vi.stubGlobal("fetch", vi.fn(async () => json({
    releases: [{
      ...hit,
      mbid: "def",
      title: "Amnesiac",
      year: "2001",
      primary_type: "ep",
      secondary_types: ["Compilation"],
      track_count: 1,
      matched_track: null,
      already_cataloged: false,
    }],
    hidden_by_ban: false,
  })));
  render(<MemoryRouter><SearchPage /></MemoryRouter>);
  type("Amnesiac");
  fireEvent.click(screen.getByRole("button", { name: "Buscar" }));
  expect(await screen.findByRole("link", { name: "Escolher faixas" })).toHaveAttribute("href", "/review/def");
  expect(screen.getByText("2001 · EP · compilation · 1 faixa")).toBeInTheDocument();
  expect(screen.queryByRole("link", { name: "Baixar só esta faixa" })).not.toBeInTheDocument();
  expect(screen.queryByText("Já catalogado")).not.toBeInTheDocument();
});

test("shows a loading state while the search is in flight", async () => {
  vi.stubGlobal("fetch", vi.fn(() => new Promise<Response>(() => {})));
  render(<MemoryRouter><SearchPage /></MemoryRouter>);
  type("Radiohead");
  fireEvent.click(screen.getByRole("button", { name: "Buscar" }));
  expect(screen.getByText("Buscando…")).toBeInTheDocument();
});

test("shows an empty state when nothing matches", async () => {
  vi.stubGlobal("fetch", vi.fn(async () => json({ releases: [], hidden_by_ban: false })));
  render(<MemoryRouter><SearchPage /></MemoryRouter>);
  type("Ninguem");
  fireEvent.click(screen.getByRole("button", { name: "Buscar" }));
  expect(await screen.findByText("Nada encontrado. Confira a grafia ou tente só o artista.")).toBeInTheDocument();
  expect(screen.queryByText("Buscando…")).not.toBeInTheDocument();
});
