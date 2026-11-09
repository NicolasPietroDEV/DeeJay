import { render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { App } from "./App";

test("shell shows the DeeJay logo", () => {
  render(<MemoryRouter><App /></MemoryRouter>);
  const logo = screen.getByAltText("DeeJay");
  expect(logo).toHaveAttribute("src", "/Deejay.png");
});
