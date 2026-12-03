import { fireEvent, render, screen } from "@testing-library/react";
import { TrackRow } from "./TrackRow";

const base = {
  position: 2,
  title: "Paranoid Android",
  length: "6:23",
  confidence: 91,
  found: true,
  alternatives: [{ title: "ao vivo", confidence: 40 }, { title: "radio", confidence: null }],
  inLibrary: false,
  candidate: "Paranoid Android — Radiohead · 6:23",
};

test("shows confidence, a missing track, and the library flag", () => {
  const { rerender } = render(<TrackRow track={base} checked />);
  expect(screen.getByText("91%")).toHaveClass("score-high");
  expect(screen.getByText("6:23")).toBeInTheDocument();
  rerender(<TrackRow track={{ ...base, confidence: 50 }} checked />);
  expect(screen.getByText("50%")).toHaveClass("score-mid");
  rerender(<TrackRow track={{ ...base, confidence: 49 }} checked />);
  expect(screen.getByText("49%")).toHaveClass("score-low");
  render(<TrackRow track={{
    position: 3, title: "Fitter Happier", length: "", confidence: null, found: false, alternatives: [], inLibrary: false,
  }} />);
  expect(screen.getByText("Não encontrada")).toBeInTheDocument();
  render(<TrackRow track={{ ...base, inLibrary: true }} />);
  expect(screen.getByText("Já na biblioteca")).toBeInTheDocument();
  expect(screen.getAllByRole("checkbox", { name: "Paranoid Android" })[1]).not.toBeChecked();
});

test("Trocar reveals the alternative and the library checkbox stays unchecked", () => {
  const onAlternative = vi.fn();
  render(<TrackRow
    track={{ ...base, inLibrary: true, alternatives: [{ title: "ao vivo", confidence: 40 }] }}
    onAlternative={onAlternative}
  >
    <input aria-label="Busca para Paranoid Android" />
  </TrackRow>);
  expect(screen.getByRole("checkbox")).not.toBeChecked();
  expect(screen.queryByText("91%")).not.toBeInTheDocument();
  expect(screen.queryByText("ao vivo")).not.toBeInTheDocument();
  expect(screen.queryByLabelText("Busca para Paranoid Android")).not.toBeInTheDocument();
  fireEvent.click(screen.getByRole("button", { name: "Trocar" }));
  fireEvent.click(screen.getByRole("button", { name: /ao vivo/ }));
  expect(onAlternative).toHaveBeenCalledWith("ao vivo");
  expect(screen.getByLabelText("Busca para Paranoid Android")).toBeInTheDocument();
});
