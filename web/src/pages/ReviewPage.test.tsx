import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter, Route, Routes, useNavigate } from "react-router-dom";
import { ReviewPage } from "./ReviewPage";

const PROXY = "Falha no proxy. Confira o campo em Ajustes.";

function json(body: unknown, status = 200) {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

function album(title: string, recordingId: string) {
  return {
    tracks: [{
      recording_id: recordingId,
      position: 1,
      title,
      artist: "Radiohead",
      length_seconds: 180,
      already_in_library: null,
    }],
  };
}

function candidate(url: string, title: string, confidence: number) {
  return { video_id: url, url, title, channel: "c", duration: 180, confidence };
}

function ReviewHarness() {
  const navigate = useNavigate();
  return (
    <>
      <button type="button" onClick={() => navigate("/review/new")}>abrir novo</button>
      <ReviewPage />
    </>
  );
}

function renderReview(mbid: string) {
  render(
    <MemoryRouter initialEntries={[`/review/${mbid}`]}>
      <Routes>
        <Route path="/review/:mbid" element={<ReviewHarness />} />
      </Routes>
    </MemoryRouter>,
  );
}

afterEach(() => {
  vi.unstubAllGlobals();
});

test("shows the release track when candidate search fails", async () => {
  vi.stubGlobal("fetch", vi.fn((url: string, init?: RequestInit) => {
    if (String(url).endsWith("/candidates") && init?.method === "POST") {
      return Promise.resolve(json({ error: "proxy", detail: PROXY }, 502));
    }
    return Promise.resolve(json(album("Airbag", "r1")));
  }));
  renderReview("mb1");
  expect(await screen.findByText("Airbag")).toBeInTheDocument();
  expect(await screen.findByText(PROXY)).toBeInTheDocument();
  expect(screen.queryByText("Não encontrada")).not.toBeInTheDocument();
  expect(screen.getByRole("button", { name: "Confirmar" })).toBeEnabled();
});

test("an empty candidate list is Não encontrada", async () => {
  vi.stubGlobal("fetch", vi.fn((url: string, init?: RequestInit) => {
    if (String(url).endsWith("/candidates") && init?.method === "POST") {
      return Promise.resolve(json({ tracks: [{ recording_id: "r1", candidates: [] }] }));
    }
    return Promise.resolve(json(album("Airbag", "r1")));
  }));
  renderReview("mb1");
  expect(await screen.findByText("Não encontrada")).toBeInTheDocument();
  expect(screen.getByText("Airbag")).toBeInTheDocument();
});

test("choosing an alternative changes the confirmed URL and shows every warning", async () => {
  const calls: { url: string; body?: string }[] = [];
  vi.stubGlobal("fetch", vi.fn((url: string, init?: RequestInit) => {
    calls.push({ url: String(url), body: init?.body ? String(init.body) : undefined });
    if (String(url).endsWith("/candidates") && init?.method === "POST") {
      return Promise.resolve(json({ tracks: [{ recording_id: "r1", candidates: [
        candidate("https://music.youtube.com/watch?v=studio", "Estúdio", 90),
        candidate("https://music.youtube.com/watch?v=live", "Ao vivo", 40),
      ] }] }));
    }
    if (String(url) === "/api/jobs") {
      return Promise.resolve(json({
        id: "job-1",
        warnings: [
          "Já existe um processo em andamento. Este também vai rodar.",
          "A leitura da coletânea ainda não terminou. A checagem de duplicata pode estar incompleta.",
        ],
      }));
    }
    return Promise.resolve(json(album("Airbag", "r1")));
  }));
  renderReview("mb1");
  fireEvent.click(await screen.findByRole("button", { name: "Ao vivo" }));
  fireEvent.click(screen.getByRole("button", { name: "Confirmar" }));
  expect(await screen.findByText("Já existe um processo em andamento. Este também vai rodar.")).toBeInTheDocument();
  expect(screen.getByText("A leitura da coletânea ainda não terminou. A checagem de duplicata pode estar incompleta.")).toBeInTheDocument();
  const job = calls.find((call) => call.url === "/api/jobs");
  expect(JSON.parse(job?.body || "{}").tracks[0].url).toBe("https://music.youtube.com/watch?v=live");
});

test("a late manual search does not alter the release that is open", async () => {
  let releaseSearch: ((value: Response) => void) | undefined;
  vi.stubGlobal("fetch", vi.fn((url: string, init?: RequestInit) => {
    const path = String(url);
    if (path.includes("/api/candidates/search")) {
      return new Promise<Response>((resolve) => { releaseSearch = resolve; });
    }
    if (path.endsWith("/candidates") && init?.method === "POST") {
      const id = path.split("/")[3];
      const chosen = id === "new"
        ? candidate("https://music.youtube.com/watch?v=new", "New Hit", 80)
        : candidate("https://music.youtube.com/watch?v=old", "Old Hit", 70);
      return Promise.resolve(json({ tracks: [{ recording_id: id, candidates: [chosen] }] }));
    }
    if (path.endsWith("/new")) return Promise.resolve(json(album("New Title", "new")));
    return Promise.resolve(json(album("Old Title", "old")));
  }));
  renderReview("old");
  fireEvent.change(await screen.findByLabelText("Busca para Old Title"), { target: { value: "outra" } });
  fireEvent.click(screen.getByRole("button", { name: "Buscar" }));
  fireEvent.click(screen.getByRole("button", { name: "abrir novo" }));
  expect(await screen.findByText("New Title")).toBeInTheDocument();
  expect(await screen.findByText("New Hit")).toBeInTheDocument();
  await act(async () => {
    releaseSearch?.(json({ candidates: [candidate("https://music.youtube.com/watch?v=late", "LATE RESULT", 10)] }));
  });
  expect(screen.getByText("New Title")).toBeInTheDocument();
  expect(screen.getByText("New Hit")).toBeInTheDocument();
  expect(screen.queryByText("LATE RESULT")).not.toBeInTheDocument();
});

test("a late confirm does not show warnings on the next release", async () => {
  let releaseJob: ((value: Response) => void) | undefined;
  vi.stubGlobal("fetch", vi.fn((url: string, init?: RequestInit) => {
    const path = String(url);
    if (path === "/api/jobs") {
      return new Promise<Response>((resolve) => { releaseJob = resolve; });
    }
    if (path.endsWith("/candidates") && init?.method === "POST") {
      return Promise.resolve(json({ tracks: [{ recording_id: path.split("/")[3], candidates: [] }] }));
    }
    if (path.endsWith("/new")) return Promise.resolve(json(album("New Title", "new")));
    return Promise.resolve(json(album("Old Title", "old")));
  }));
  renderReview("old");
  await waitFor(() => expect(screen.getByRole("button", { name: "Confirmar" })).toBeEnabled());
  fireEvent.click(screen.getByRole("button", { name: "Confirmar" }));
  fireEvent.click(screen.getByRole("button", { name: "abrir novo" }));
  expect(await screen.findByText("New Title")).toBeInTheDocument();
  await act(async () => {
    releaseJob?.(json({ id: "job-old", warnings: ["aviso tardio"] }));
  });
  expect(screen.queryByText("aviso tardio")).not.toBeInTheDocument();
  expect(screen.getByText("New Title")).toBeInTheDocument();
});

test("Confirmar stays disabled until the candidate request settles", async () => {
  let releaseCandidates: ((value: Response) => void) | undefined;
  vi.stubGlobal("fetch", vi.fn((url: string, init?: RequestInit) => {
    if (String(url).endsWith("/candidates") && init?.method === "POST") {
      return new Promise<Response>((resolve) => { releaseCandidates = resolve; });
    }
    return Promise.resolve(json(album("Airbag", "r1")));
  }));
  renderReview("mb1");
  expect(await screen.findByRole("button", { name: "Confirmar" })).toBeDisabled();
  await act(async () => {
    releaseCandidates?.(json({ tracks: [{ recording_id: "r1", candidates: [] }] }));
  });
  expect(screen.getByRole("button", { name: "Confirmar" })).toBeEnabled();
});

test("a manual alternative chosen before candidates arrive is the submitted URL", async () => {
  let releaseCandidates: ((value: Response) => void) | undefined;
  const calls: { url: string; body?: string }[] = [];
  vi.stubGlobal("fetch", vi.fn((url: string, init?: RequestInit) => {
    const path = String(url);
    calls.push({ url: path, body: init?.body ? String(init.body) : undefined });
    if (path.includes("/api/candidates/search")) {
      return Promise.resolve(json({ candidates: [
        candidate("https://music.youtube.com/watch?v=studio", "Estúdio", 90),
        candidate("https://music.youtube.com/watch?v=live", "Ao vivo", 40),
      ] }));
    }
    if (path.endsWith("/candidates") && init?.method === "POST") {
      return new Promise<Response>((resolve) => { releaseCandidates = resolve; });
    }
    if (path === "/api/jobs") return Promise.resolve(json({ id: "job-2", warnings: [] }));
    return Promise.resolve(json(album("Airbag", "r1")));
  }));
  renderReview("mb1");
  fireEvent.change(await screen.findByLabelText("Busca para Airbag"), { target: { value: "ao vivo" } });
  fireEvent.click(screen.getByRole("button", { name: "Buscar" }));
  fireEvent.click(await screen.findByRole("button", { name: "Ao vivo" }));
  await act(async () => {
    releaseCandidates?.(json({ tracks: [{ recording_id: "r1", candidates: [
      candidate("https://music.youtube.com/watch?v=initial", "Inicial", 99),
    ] }] }));
  });
  expect(screen.getByText("Ao vivo")).toBeInTheDocument();
  expect(screen.queryByText("Inicial")).not.toBeInTheDocument();
  await act(async () => {
    fireEvent.click(screen.getByRole("button", { name: "Confirmar" }));
  });
  const job = calls.find((call) => call.url === "/api/jobs");
  expect(JSON.parse(job?.body || "{}").tracks[0].url).toBe("https://music.youtube.com/watch?v=live");
});
