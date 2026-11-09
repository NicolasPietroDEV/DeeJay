import { render, screen } from "@testing-library/react";
import { TrackRow } from "./TrackRow";

test("shows confidence, a missing track, and the library flag", () => {
  render(<TrackRow track={{
    position: 2,
    title: "Paranoid Android",
    confidence: 91,
    found: true,
    alternatives: ["ao vivo", "radio"],
    inLibrary: true,
  }} />);
  expect(screen.getByText("91%")).toBeInTheDocument();
  expect(screen.getByText("Já na biblioteca")).toBeInTheDocument();
  render(<TrackRow track={{
    position: 3, title: "Fitter Happier", confidence: null, found: false, alternatives: [], inLibrary: false,
  }} />);
  expect(screen.getByText("Não encontrada")).toBeInTheDocument();
});

test("shows the alternative and leaves the library checkbox unchecked", () => {
  render(<TrackRow track={{
    position: 2,
    title: "Paranoid Android",
    confidence: 91,
    found: true,
    alternatives: ["ao vivo"],
    inLibrary: true,
  }} />);
  expect(screen.getByText("ao vivo")).toBeInTheDocument();
  expect(screen.getByRole("checkbox")).not.toBeChecked();
});
