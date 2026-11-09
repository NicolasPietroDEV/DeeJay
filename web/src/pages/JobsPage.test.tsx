import { render, screen } from "@testing-library/react";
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
