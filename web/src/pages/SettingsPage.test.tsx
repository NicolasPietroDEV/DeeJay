import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { SettingsPage } from "./SettingsPage";

function json(body: unknown, status = 200) {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

const saved = {
  music_dir: "/music",
  ytdlp_proxy: "",
  prefer_albums: false,
  ban_compilations: false,
  paths: { default: "a", singleton: "b", comp: "c" },
  duplicate_action: "skip",
  write: false,
  strong_rec_thresh: 0.8,
  medium_rec_thresh: 0.25,
  plugins: ["lyrics"],
  search_concurrency: 2,
  audio_format: "opus",
};

afterEach(() => {
  vi.unstubAllGlobals();
});

test("shows the saved search concurrency and saves it as a number", async () => {
  const calls: { url: string; body?: string }[] = [];
  vi.stubGlobal("fetch", vi.fn((url: string, init?: RequestInit) => {
    const path = String(url);
    calls.push({ url: path, body: init?.body ? String(init.body) : undefined });
    if (path === "/api/settings/beets") return Promise.resolve(json({ text: "plugins: []\n" }));
    if (path === "/api/settings" && init?.method === "PUT") return Promise.resolve(json({}));
    if (path === "/api/settings") return Promise.resolve(json(saved));
    return Promise.resolve(json({}));
  }));
  render(<SettingsPage />);
  const select = await screen.findByRole("combobox", { name: /Buscas simultâneas no YouTube Music/ });
  expect(select).toHaveValue("2");
  expect(screen.getByRole("option", { name: "1 (uma por vez)" })).toBeInTheDocument();
  expect(screen.getByRole("option", { name: "2" })).toBeInTheDocument();
  expect(screen.getByText("Quantas faixas o DeeJay procura ao mesmo tempo ao abrir um álbum. Mais rápido com 2, mais leve com 1.")).toBeInTheDocument();
  fireEvent.change(select, { target: { value: "1" } });
  fireEvent.click(screen.getByRole("button", { name: "Gravar ajustes" }));
  await waitFor(() => expect(calls.some((call) => call.url === "/api/settings" && call.body)).toBe(true));
  const body = JSON.parse(calls.find((call) => call.url === "/api/settings" && call.body)?.body || "{}");
  expect(body.search_concurrency).toBe(1);
});

test("shows and saves the chosen audio format", async () => {
  const calls: { url: string; body?: string }[] = [];
  vi.stubGlobal("fetch", vi.fn((url: string, init?: RequestInit) => {
    const path = String(url);
    calls.push({ url: path, body: init?.body ? String(init.body) : undefined });
    if (path === "/api/settings/beets") return Promise.resolve(json({ text: "plugins: []\n" }));
    if (path === "/api/settings" && init?.method === "PUT") return Promise.resolve(json({}));
    return Promise.resolve(json(saved));
  }));
  render(<SettingsPage />);
  const select = await screen.findByRole("combobox", { name: /Formato de download/ });
  expect(select).toHaveValue("opus");
  expect(screen.getByRole("option", { name: "Original (melhor disponível, sem converter)" })).toBeInTheDocument();
  fireEvent.change(select, { target: { value: "mp3" } });
  fireEvent.click(screen.getByRole("button", { name: "Gravar ajustes" }));
  await waitFor(() => expect(calls.some((call) => call.url === "/api/settings" && call.body)).toBe(true));
  const body = JSON.parse(calls.find((call) => call.url === "/api/settings" && call.body)?.body || "{}");
  expect(body.audio_format).toBe("mp3");
  expect(await screen.findByText("Ajustes gravados.")).toBeInTheDocument();
});
