import { act, fireEvent, render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { JobsPage } from "./JobsPage";

function json(body: unknown, status = 200) {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

afterEach(() => {
  vi.unstubAllGlobals();
  vi.useRealTimers();
});

test("names the files before deletion", () => {
  render(<JobsPage jobs={[{
    id: "job-1",
    status: "aguardando_confirmacao",
    deletion: ["/music/Various Artists/Hits/01 Song.m4a"],
    tracks: [],
  }]} onConfirm={() => {}} onSkip={() => {}} />);
  expect(screen.getByText("/music/Various Artists/Hits/01 Song.m4a")).toBeInTheDocument();
  expect(screen.getByRole("button", { name: "Excluir estes arquivos e importar" })).toBeInTheDocument();
  expect(screen.getByRole("button", { name: "Manter os arquivos atuais" })).toBeInTheDocument();
  expect(screen.getByText("Aguardando confirmação")).toBeInTheDocument();
});

test("shows track states in Portuguese", () => {
  render(<JobsPage jobs={[{
    id: "job-2",
    status: "done",
    tracks: [
      { title: "A", state: "queued" },
      { title: "B", state: "skipped" },
      { title: "C", state: "failed" },
      { title: "D", state: "downloaded" },
    ],
  }]} onConfirm={() => {}} onSkip={() => {}} />);
  expect(screen.getByText("A · Na fila")).toBeInTheDocument();
  expect(screen.getByText("B · Ignorada")).toBeInTheDocument();
  expect(screen.getByText("C · Falha")).toBeInTheDocument();
  expect(screen.getByText("D · Baixada")).toBeInTheDocument();
  expect(screen.getByText("Concluído")).toBeInTheDocument();
});

test("shows a failed track error on its own line", () => {
  render(<JobsPage jobs={[{
    id: "job-4",
    status: "done_with_failures",
    title: "OK Computer",
    artist: "Radiohead",
    tracks: [{ title: "C", state: "failed", error: "formato recusado" }],
  }]} onConfirm={() => {}} onSkip={() => {}} />);
  expect(screen.getByText("C · Falha")).toBeInTheDocument();
  expect(screen.getByText("formato recusado")).toBeInTheDocument();
  expect(screen.getByRole("heading", { name: "OK Computer — Radiohead" })).toBeInTheDocument();
});

test("retries a failed import", () => {
  const onRetry = vi.fn();
  render(<JobsPage jobs={[{
    id: "job-3",
    status: "failed",
    tracks: [],
  }]} onConfirm={() => {}} onSkip={() => {}} onRetry={onRetry} />);
  fireEvent.click(screen.getByRole("button", { name: "Tentar importar de novo" }));
  expect(onRetry).toHaveBeenCalledWith("job-3");
  expect(screen.getByText("Falha")).toBeInTheDocument();
});

test("retries a single failed track", () => {
  const onRetryTrack = vi.fn();
  render(<JobsPage jobs={[{
    id: "job-5",
    status: "done_with_failures",
    tracks: [
      { recording_id: "r1", title: "A", state: "downloaded" },
      { recording_id: "r2", title: "C", state: "failed", error: "formato recusado" },
    ],
  }]} onConfirm={() => {}} onSkip={() => {}} onRetry={() => {}} onRetryTrack={onRetryTrack} />);
  fireEvent.click(screen.getByRole("button", { name: "Baixar de novo" }));
  expect(onRetryTrack).toHaveBeenCalledWith("job-5", "r2");
});

test("shows warnings from the router above an empty list", async () => {
  vi.stubGlobal("fetch", vi.fn(async () => json([])));
  render(
    <MemoryRouter initialEntries={[{ pathname: "/jobs", state: { warnings: ["Já existe um processo em andamento. Este também vai rodar."] } }]}>
      <JobsPage />
    </MemoryRouter>,
  );
  expect(await screen.findByText("Já existe um processo em andamento. Este também vai rodar.")).toBeInTheDocument();
  expect(screen.getByText("Nenhum processo ainda. Busque uma faixa para começar.")).toBeInTheDocument();
});

test("lists the newest job first", async () => {
  vi.stubGlobal("fetch", vi.fn(async () => json([
    { id: "old", status: "done", title: "Old", artist: "A", tracks: [] },
    { id: "new", status: "done", title: "New", artist: "B", tracks: [] },
  ])));
  render(<MemoryRouter><JobsPage /></MemoryRouter>);
  const headings = await screen.findAllByRole("heading", { level: 2 });
  expect(headings.map((heading) => heading.textContent)).toEqual(["New — B", "Old — A"]);
});

test("refetches while a job is active and stops when it finishes", async () => {
  vi.useFakeTimers();
  const bodies = [
    [{ id: "j1", status: "downloading", title: "OK Computer", artist: "Radiohead", tracks: [{ title: "A", state: "queued" }] }],
    [{ id: "j1", status: "downloading", title: "OK Computer", artist: "Radiohead", tracks: [{ title: "A", state: "queued" }] }],
    [{ id: "j1", status: "done", title: "OK Computer", artist: "Radiohead", tracks: [{ title: "A", state: "downloaded" }] }],
  ];
  let call = 0;
  vi.stubGlobal("fetch", vi.fn(() => Promise.resolve(json(bodies[Math.min(call++, bodies.length - 1)]))));
  const view = render(<MemoryRouter><JobsPage /></MemoryRouter>);
  await act(async () => { await vi.advanceTimersByTimeAsync(0); });
  expect(screen.getByText("A · Na fila")).toBeInTheDocument();
  expect(screen.getByText("Baixando")).toBeInTheDocument();
  expect(call).toBe(1);
  await act(async () => { await vi.advanceTimersByTimeAsync(3000); });
  expect(call).toBe(2);
  expect(screen.getByText("A · Na fila")).toBeInTheDocument();
  await act(async () => { await vi.advanceTimersByTimeAsync(3000); });
  expect(call).toBe(3);
  expect(screen.getByText("A · Baixada")).toBeInTheDocument();
  expect(screen.getByText("Concluído")).toBeInTheDocument();
  await act(async () => { await vi.advanceTimersByTimeAsync(9000); });
  expect(call).toBe(3);
  view.unmount();
});
