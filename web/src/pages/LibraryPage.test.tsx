import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { LibraryPage } from "./LibraryPage";

function json(body: unknown, status = 200) {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

const item = {
  artist: "Radiohead",
  album_artist: "Radiohead",
  album: "OK Computer",
  title: "Airbag",
  path: "/music/Radiohead/OK Computer/01 Airbag.flac",
  track: "1",
  duration: 284,
  cover_url: "https://coverartarchive.org/release/ok/front-250",
};

afterEach(() => {
  vi.unstubAllGlobals();
});

test("groups the folder contents by album and filters by name", async () => {
  const calls: string[] = [];
  vi.stubGlobal("fetch", vi.fn(async (url: string) => {
    calls.push(String(url));
    const query = new URL(url, "http://localhost").searchParams.get("q") ?? "";
    if (query && !"ok computer airbag".includes(query.toLowerCase())) {
      return json({ items: [] });
    }
    return json({ items: [
      item,
      { ...item, title: "Paranoid Android", track: "2", duration: 383 },
    ] });
  }));
  render(<MemoryRouter><LibraryPage /></MemoryRouter>);
  expect(await screen.findByRole("heading", { name: "OK Computer" })).toBeInTheDocument();
  expect(screen.getByText("2 faixas em 1 álbum")).toBeInTheDocument();
  expect(screen.getByText("Airbag")).toBeInTheDocument();
  expect(screen.getByText("6:23")).toBeInTheDocument();
  expect(screen.getByRole("img", { name: "Capa de OK Computer" })).toHaveAttribute(
    "src",
    "https://coverartarchive.org/release/ok/front-250",
  );
  expect(calls[0]).toContain("/api/library?q=");

  fireEvent.change(screen.getByLabelText("Buscar na biblioteca"), { target: { value: "zzz" } });
  expect(await screen.findByText("Nada corresponde à busca.")).toBeInTheDocument();
  await waitFor(() => expect(calls.at(-1)).toContain("q=zzz"));
});

test("shows an empty state for an empty folder", async () => {
  vi.stubGlobal("fetch", vi.fn(async () => json({ items: [] })));
  render(<MemoryRouter><LibraryPage /></MemoryRouter>);
  expect(await screen.findByText("A pasta da biblioteca está vazia.")).toBeInTheDocument();
});
