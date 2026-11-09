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
};

afterEach(() => {
  vi.unstubAllGlobals();
});

test("shows a matched track, a cataloged release, and the ban message", async () => {
  vi.stubGlobal("fetch", vi.fn(async () => json({ releases: [hit], hidden_by_ban: true })));
  render(<MemoryRouter><SearchPage /></MemoryRouter>);
  fireEvent.change(screen.getByLabelText("Busca"), { target: { value: "radiohead" } });
  fireEvent.click(screen.getByRole("button", { name: "Buscar" }));
  expect(await screen.findByText("Inclui a faixa Paranoid Android")).toBeInTheDocument();
  expect(screen.getByText("Já catalogado")).toBeInTheDocument();
  expect(screen.getByText("Só havia coletânea oculta pelo ajuste.")).toBeInTheDocument();
});

test("keeps the query and shows the error when search fails", async () => {
  vi.stubGlobal("fetch", vi.fn(async () => json({ error: "MusicBrainz indisponível" }, 502)));
  render(<MemoryRouter><SearchPage /></MemoryRouter>);
  const input = screen.getByLabelText("Busca");
  fireEvent.change(input, { target: { value: "radiohead" } });
  fireEvent.click(screen.getByRole("button", { name: "Buscar" }));
  expect(await screen.findByText("MusicBrainz indisponível")).toBeInTheDocument();
  expect(input).toHaveValue("radiohead");
});
