import { fireEvent, render, screen } from "@testing-library/react";
import { JobsPage } from "./JobsPage";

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
});
