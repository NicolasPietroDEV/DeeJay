import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter, Route, Routes, useNavigate } from "react-router-dom";
import { JobsPage } from "./JobsPage";
import { ReviewPage } from "./ReviewPage";

const PROXY = "Falha no proxy. Confira o campo em Ajustes.";

function json(body: unknown, status = 200) {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

function album(title: string, recordingId: string, release?: { title?: string; artist?: string; date?: string }) {
  return {
    release,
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

function isCandidatePost(url: string, init?: RequestInit) {
  return url.includes("/releases/") && url.includes("/candidates") && init?.method === "POST";
}

function recordingId(url: string) {
  return new URL(url, "http://localhost").searchParams.get("recording_id") ?? "";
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

function renderReview(entry = "/review/mb1") {
  render(
    <MemoryRouter initialEntries={[entry]}>
      <Routes>
        <Route path="/review/:mbid" element={<ReviewHarness />} />
        <Route path="/jobs" element={<JobsPage />} />
      </Routes>
    </MemoryRouter>,
  );
}

afterEach(() => {
  vi.unstubAllGlobals();
});

test("shows the release track when candidate search fails", async () => {
  vi.stubGlobal("fetch", vi.fn((url: string, init?: RequestInit) => {
    if (isCandidatePost(String(url), init)) return Promise.resolve(json({ detail: PROXY }, 502));
    return Promise.resolve(json(album("Airbag", "r1")));
  }));
  renderReview();
  expect(await screen.findByText("Airbag")).toBeInTheDocument();
  expect(await screen.findByText("Não foi possível buscar. Tente de novo.")).toBeInTheDocument();
  expect(screen.getByRole("button", { name: "Tentar de novo" })).toBeInTheDocument();
  expect(screen.queryByText("Não encontrada")).not.toBeInTheDocument();
  expect(screen.queryByText(PROXY)).not.toBeInTheDocument();
  expect(screen.getByRole("button", { name: "Baixar 0 faixas" })).toBeDisabled();
});

test("an empty candidate list is Não encontrada", async () => {
  vi.stubGlobal("fetch", vi.fn((url: string, init?: RequestInit) => {
    if (isCandidatePost(String(url), init)) {
      return Promise.resolve(json({ tracks: [{ recording_id: "r1", candidates: [] }] }));
    }
    return Promise.resolve(json(album("Airbag", "r1")));
  }));
  renderReview();
  expect(await screen.findByText("Não encontrada")).toBeInTheDocument();
  expect(screen.getByText("Airbag")).toBeInTheDocument();
  expect(screen.getByText("Marque ao menos uma faixa encontrada.")).toBeInTheDocument();
});

test("choosing an alternative changes the confirmed URL and shows every warning", async () => {
  const calls: { url: string; body?: string }[] = [];
  vi.stubGlobal("fetch", vi.fn((url: string, init?: RequestInit) => {
    calls.push({ url: String(url), body: init?.body ? String(init.body) : undefined });
    if (isCandidatePost(String(url), init)) {
      return Promise.resolve(json({ tracks: [{ recording_id: "r1", candidates: [
        candidate("https://music.youtube.com/watch?v=studio", "Estúdio", 90),
        candidate("https://music.youtube.com/watch?v=live", "Ao vivo", 40),
      ] }] }));
    }
    if (String(url) === "/api/jobs" && init?.method === "POST") {
      return Promise.resolve(json({
        id: "job-1",
        warnings: [
          "Já existe um processo em andamento. Este também vai rodar.",
          "A catalogação inicial do beets ainda não terminou. A checagem de duplicata pode estar incompleta.",
        ],
      }));
    }
    if (String(url) === "/api/jobs") return Promise.resolve(json([]));
    return Promise.resolve(json(album("Airbag", "r1", { title: "OK Computer", artist: "Radiohead", date: "1997-05-21" })));
  }));
  renderReview();
  expect(await screen.findByRole("heading", { name: "OK Computer" })).toBeInTheDocument();
  expect(screen.getByText("Radiohead · 1997")).toBeInTheDocument();
  fireEvent.click(await screen.findByRole("button", { name: "Trocar" }));
  fireEvent.click(await screen.findByRole("button", { name: /Ao vivo/ }));
  fireEvent.click(screen.getByRole("button", { name: "Baixar 1 faixa" }));
  expect(await screen.findByText("Já existe um processo em andamento. Este também vai rodar.")).toBeInTheDocument();
  expect(screen.getByText("A catalogação inicial do beets ainda não terminou. A checagem de duplicata pode estar incompleta.")).toBeInTheDocument();
  expect(screen.getByRole("heading", { name: "Processos" })).toBeInTheDocument();
  const job = calls.find((call) => call.url === "/api/jobs" && call.body);
  expect(JSON.parse(job?.body || "{}").tracks[0].url).toBe("https://music.youtube.com/watch?v=live");
});

test("a late manual search does not alter the release that is open", async () => {
  let releaseSearch: ((value: Response) => void) | undefined;
  vi.stubGlobal("fetch", vi.fn((url: string, init?: RequestInit) => {
    const path = String(url);
    if (path.includes("/api/candidates/search")) {
      return new Promise<Response>((resolve) => { releaseSearch = resolve; });
    }
    if (isCandidatePost(path, init)) {
      const id = recordingId(path);
      const chosen = id === "new"
        ? candidate("https://music.youtube.com/watch?v=new", "New Hit", 80)
        : candidate("https://music.youtube.com/watch?v=old", "Old Hit", 70);
      return Promise.resolve(json({ tracks: [{ recording_id: id, candidates: [chosen] }] }));
    }
    if (path.endsWith("/new")) return Promise.resolve(json(album("New Title", "new")));
    return Promise.resolve(json(album("Old Title", "old")));
  }));
  renderReview("/review/old");
  fireEvent.click(await screen.findByRole("button", { name: "Trocar" }));
  fireEvent.change(screen.getByLabelText("Busca para Old Title"), { target: { value: "outra" } });
  fireEvent.click(screen.getByRole("button", { name: "Buscar" }));
  fireEvent.click(screen.getByRole("button", { name: "abrir novo" }));
  expect(await screen.findByText("New Title")).toBeInTheDocument();
  expect(await screen.findByText(/New Hit/)).toBeInTheDocument();
  await act(async () => {
    releaseSearch?.(json({ candidates: [candidate("https://music.youtube.com/watch?v=late", "LATE RESULT", 10)] }));
  });
  expect(screen.getByText("New Title")).toBeInTheDocument();
  expect(screen.getByText(/New Hit/)).toBeInTheDocument();
  expect(screen.queryByText(/LATE RESULT/)).not.toBeInTheDocument();
});

test("a late confirm does not show warnings on the next release", async () => {
  let releaseJob: ((value: Response) => void) | undefined;
  vi.stubGlobal("fetch", vi.fn((url: string, init?: RequestInit) => {
    const path = String(url);
    if (path === "/api/jobs" && init?.method === "POST") {
      return new Promise<Response>((resolve) => { releaseJob = resolve; });
    }
    if (isCandidatePost(path, init)) {
      const id = recordingId(path);
      return Promise.resolve(json({ tracks: [{ recording_id: id, candidates: [
        candidate("https://music.youtube.com/watch?v=one", "Uma", 80),
      ] }] }));
    }
    if (path.endsWith("/new")) return Promise.resolve(json(album("New Title", "new")));
    return Promise.resolve(json(album("Old Title", "old")));
  }));
  renderReview("/review/old");
  await waitFor(() => expect(screen.getByRole("button", { name: "Baixar 1 faixa" })).toBeEnabled());
  fireEvent.click(screen.getByRole("button", { name: "Baixar 1 faixa" }));
  fireEvent.click(screen.getByRole("button", { name: "abrir novo" }));
  expect(await screen.findByText("New Title")).toBeInTheDocument();
  await act(async () => {
    releaseJob?.(json({ id: "job-old", warnings: ["aviso tardio"] }));
  });
  expect(screen.queryByText("aviso tardio")).not.toBeInTheDocument();
  expect(screen.getByText("New Title")).toBeInTheDocument();
});

test("the download stays disabled until the candidate request settles", async () => {
  let releaseCandidates: ((value: Response) => void) | undefined;
  vi.stubGlobal("fetch", vi.fn((url: string, init?: RequestInit) => {
    if (isCandidatePost(String(url), init)) {
      return new Promise<Response>((resolve) => { releaseCandidates = resolve; });
    }
    return Promise.resolve(json(album("Airbag", "r1")));
  }));
  renderReview();
  expect(await screen.findByRole("button", { name: "Baixar 0 faixas" })).toBeDisabled();
  expect(screen.getByText("Aguarde a busca das faixas marcadas…")).toBeInTheDocument();
  await act(async () => {
    releaseCandidates?.(json({ tracks: [{ recording_id: "r1", candidates: [
      candidate("https://music.youtube.com/watch?v=one", "Uma", 88),
    ] }] }));
  });
  expect(screen.getByRole("button", { name: "Baixar 1 faixa" })).toBeEnabled();
  expect(screen.queryByText("Aguarde a busca das faixas marcadas…")).not.toBeInTheDocument();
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
    if (isCandidatePost(path, init)) {
      return new Promise<Response>((resolve) => { releaseCandidates = resolve; });
    }
    if (path === "/api/jobs" && init?.method === "POST") return Promise.resolve(json({ id: "job-2", warnings: [] }));
    if (path === "/api/jobs") return Promise.resolve(json([]));
    return Promise.resolve(json(album("Airbag", "r1")));
  }));
  renderReview();
  fireEvent.click(await screen.findByRole("button", { name: "Trocar" }));
  fireEvent.change(screen.getByLabelText("Busca para Airbag"), { target: { value: "ao vivo" } });
  fireEvent.click(screen.getByRole("button", { name: "Buscar" }));
  fireEvent.click(await screen.findByRole("button", { name: /Ao vivo/ }));
  await act(async () => {
    releaseCandidates?.(json({ tracks: [{ recording_id: "r1", candidates: [
      candidate("https://music.youtube.com/watch?v=initial", "Inicial", 99),
    ] }] }));
  });
  expect(screen.getByText(/Ao vivo/)).toBeInTheDocument();
  expect(screen.queryByText(/Inicial/)).not.toBeInTheDocument();
  await act(async () => {
    fireEvent.click(screen.getByRole("button", { name: "Baixar 1 faixa" }));
  });
  const job = calls.find((call) => call.url === "/api/jobs" && call.body);
  expect(JSON.parse(job?.body || "{}").tracks[0].url).toBe("https://music.youtube.com/watch?v=live");
});

test("?faixa= preselects only that track and fetches it alone", async () => {
  const calls: string[] = [];
  vi.stubGlobal("fetch", vi.fn((url: string, init?: RequestInit) => {
    const path = String(url);
    if (isCandidatePost(path, init)) {
      calls.push(recordingId(path));
      return Promise.resolve(json({ tracks: [{ recording_id: recordingId(path), candidates: [
        candidate("https://music.youtube.com/watch?v=one", "Uma", 90),
      ] }] }));
    }
    return Promise.resolve(json({
      release: { title: "OK Computer", artist: "Radiohead", date: "1997" },
      tracks: [
        { recording_id: "rec-air", position: 1, title: "Airbag", artist: "Radiohead", length_seconds: 180, already_in_library: null },
        { recording_id: "rec-para", position: 2, title: "Paranoid Android", artist: "Radiohead", length_seconds: 383, already_in_library: null },
      ],
    }));
  }));
  renderReview("/review/mb1?faixa=%20paranoid%20android%20");
  expect(await screen.findByRole("checkbox", { name: "Paranoid Android" })).toBeChecked();
  expect(screen.getByRole("checkbox", { name: "Airbag" })).not.toBeChecked();
  expect(screen.getByText("1 de 2 faixas")).toBeInTheDocument();
  expect(await screen.findByText(/Uma — c/)).toBeInTheDocument();
  expect(calls).toEqual(["rec-para"]);
  fireEvent.click(screen.getByRole("checkbox", { name: "Paranoid Android" }));
  fireEvent.click(screen.getByRole("checkbox", { name: "Paranoid Android" }));
  await act(async () => { await Promise.resolve(); });
  expect(calls).toEqual(["rec-para"]);
  fireEvent.click(screen.getByRole("checkbox", { name: "Airbag" }));
  await waitFor(() => expect(calls).toEqual(["rec-para", "rec-air"]));
});

test("keeps at most two candidate lookups in flight", async () => {
  const pending: { id: string; resolve: (value: Response) => void }[] = [];
  vi.stubGlobal("fetch", vi.fn((url: string, init?: RequestInit) => {
    const path = String(url);
    if (path === "/api/settings") return Promise.resolve(json({ search_concurrency: 2 }));
    if (isCandidatePost(path, init)) {
      const id = recordingId(path);
      return new Promise<Response>((resolve) => { pending.push({ id, resolve }); });
    }
    return Promise.resolve(json({
      release: { title: "OK", artist: "A", date: "1999" },
      tracks: ["r1", "r2", "r3"].map((id, index) => ({
        recording_id: id,
        position: index + 1,
        title: id,
        artist: "A",
        length_seconds: 60,
        already_in_library: null,
      })),
    }));
  }));
  renderReview();
  await waitFor(() => expect(pending).toHaveLength(2));
  expect(pending.map((item) => item.id)).toEqual(["r1", "r2"]);
  await act(async () => {
    pending[0].resolve(json({ tracks: [{ recording_id: "r1", candidates: [] }] }));
  });
  await waitFor(() => expect(pending).toHaveLength(3));
  expect(pending[2].id).toBe("r3");
});

test("Trocar reveals alternatives and the manual field", async () => {
  vi.stubGlobal("fetch", vi.fn((url: string, init?: RequestInit) => {
    if (isCandidatePost(String(url), init)) {
      return Promise.resolve(json({ tracks: [{ recording_id: "r1", candidates: [
        candidate("https://music.youtube.com/watch?v=studio", "Estúdio", 90),
        candidate("https://music.youtube.com/watch?v=live", "Ao vivo", 40),
      ] }] }));
    }
    return Promise.resolve(json(album("Airbag", "r1")));
  }));
  renderReview();
  expect(await screen.findByText("Airbag")).toBeInTheDocument();
  expect(screen.queryByLabelText("Busca para Airbag")).not.toBeInTheDocument();
  expect(screen.queryByPlaceholderText("Buscar no YouTube Music")).not.toBeInTheDocument();
  expect(screen.queryByRole("button", { name: /Ao vivo/ })).not.toBeInTheDocument();
  fireEvent.click(screen.getByRole("button", { name: "Trocar" }));
  expect(screen.getByLabelText("Busca para Airbag")).toHaveAttribute("placeholder", "Buscar no YouTube Music");
  expect(await screen.findByRole("button", { name: /Ao vivo/ })).toBeInTheDocument();
  expect(screen.getByRole("button", { name: "Buscar" })).toBeInTheDocument();
});

test("the download label counts only tracks that have a candidate", async () => {
  vi.stubGlobal("fetch", vi.fn((url: string, init?: RequestInit) => {
    const path = String(url);
    if (isCandidatePost(path, init)) {
      const id = recordingId(path);
      const candidates = id === "r2" ? [] : [candidate(`https://music.youtube.com/watch?v=${id}`, id, 91)];
      return Promise.resolve(json({ tracks: [{ recording_id: id, candidates }] }));
    }
    return Promise.resolve(json({
      release: { title: "OK Computer", artist: "Radiohead", date: "1997" },
      tracks: [
        { recording_id: "r1", position: 1, title: "Airbag", artist: "Radiohead", length_seconds: 180, already_in_library: null },
        { recording_id: "r2", position: 2, title: "Exit Music", artist: "Radiohead", length_seconds: 240, already_in_library: null },
        { recording_id: "r3", position: 3, title: "Let Down", artist: "Radiohead", length_seconds: 300, already_in_library: null },
      ],
    }));
  }));
  renderReview();
  expect(await screen.findByText("1 sem faixa encontrada serão ignoradas")).toBeInTheDocument();
  expect(screen.getByRole("button", { name: "Baixar 2 faixas" })).toBeEnabled();
  expect(screen.getByText(/r1 — c · 3:00/)).toBeInTheDocument();
  expect(screen.getAllByText("91%")).toHaveLength(2);
  expect(screen.getByText("Não encontrada")).toBeInTheDocument();
});

test("submit sends the release header and opens the jobs page", async () => {
  const calls: { url: string; body?: string }[] = [];
  vi.stubGlobal("fetch", vi.fn((url: string, init?: RequestInit) => {
    const path = String(url);
    calls.push({ url: path, body: init?.body ? String(init.body) : undefined });
    if (isCandidatePost(path, init)) {
      return Promise.resolve(json({ tracks: [{ recording_id: "r1", candidates: [
        candidate("https://music.youtube.com/watch?v=studio", "Estúdio", 90),
      ] }] }));
    }
    if (path === "/api/jobs" && init?.method === "POST") {
      return Promise.resolve(json({ id: "job-9", warnings: ["fila ocupada"] }));
    }
    if (path === "/api/jobs") return Promise.resolve(json([]));
    return Promise.resolve(json(album("Airbag", "r1", { title: "OK Computer", artist: "Radiohead", date: "1997-05-21" })));
  }));
  renderReview();
  fireEvent.click(await screen.findByRole("button", { name: "Baixar 1 faixa" }));
  expect(await screen.findByRole("heading", { name: "Processos" })).toBeInTheDocument();
  expect(screen.getByText("fila ocupada")).toBeInTheDocument();
  const body = JSON.parse(calls.find((call) => call.url === "/api/jobs" && call.body)?.body || "{}");
  expect(body.release_title).toBe("OK Computer");
  expect(body.release_artist).toBe("Radiohead");
  expect(body.release_mbid).toBe("mb1");
  expect(body.tracks[0]).toMatchObject({
    recording_id: "r1",
    title: "Airbag",
    artist: "Radiohead",
    url: "https://music.youtube.com/watch?v=studio",
    selected: true,
  });
});

test("a failed submit stays on the album", async () => {
  vi.stubGlobal("fetch", vi.fn((url: string, init?: RequestInit) => {
    const path = String(url);
    if (isCandidatePost(path, init)) {
      return Promise.resolve(json({ tracks: [{ recording_id: "r1", candidates: [
        candidate("https://music.youtube.com/watch?v=studio", "Estúdio", 90),
      ] }] }));
    }
    if (path === "/api/jobs") return Promise.resolve(json({ detail: "Fila indisponível" }, 503));
    return Promise.resolve(json(album("Airbag", "r1", { title: "OK Computer", artist: "Radiohead", date: "1997" })));
  }));
  renderReview();
  fireEvent.click(await screen.findByRole("button", { name: "Baixar 1 faixa" }));
  expect(await screen.findByRole("alert")).toHaveTextContent("Fila indisponível");
  expect(screen.getByRole("heading", { name: "OK Computer" })).toBeInTheDocument();
  expect(screen.queryByRole("heading", { name: "Processos" })).not.toBeInTheDocument();
});

function threeTracks() {
  return {
    release: { title: "OK", artist: "A", date: "1999" },
    tracks: ["r1", "r2", "r3"].map((id, index) => ({
      recording_id: id,
      position: index + 1,
      title: id,
      artist: "A",
      length_seconds: 60,
      already_in_library: null,
    })),
  };
}

test("concurrency 1 searches one ticked track at a time", async () => {
  const pending: { id: string; resolve: (value: Response) => void }[] = [];
  vi.stubGlobal("fetch", vi.fn((url: string, init?: RequestInit) => {
    const path = String(url);
    if (path === "/api/settings") return Promise.resolve(json({ search_concurrency: 1 }));
    if (isCandidatePost(path, init)) {
      const id = recordingId(path);
      return new Promise<Response>((resolve) => { pending.push({ id, resolve }); });
    }
    return Promise.resolve(json(threeTracks()));
  }));
  renderReview();
  await waitFor(() => expect(pending).toHaveLength(1));
  expect(pending.map((item) => item.id)).toEqual(["r1"]);
  await act(async () => {
    pending[0].resolve(json({ tracks: [{ recording_id: "r1", candidates: [] }] }));
  });
  await waitFor(() => expect(pending).toHaveLength(2));
  expect(pending[1].id).toBe("r2");
  expect(pending.map((item) => item.id)).not.toContain("r3");
});

test("concurrency 2 keeps two lookups in flight and never three", async () => {
  const pending: { id: string; resolve: (value: Response) => void }[] = [];
  vi.stubGlobal("fetch", vi.fn((url: string, init?: RequestInit) => {
    const path = String(url);
    if (path === "/api/settings") return Promise.resolve(json({ search_concurrency: 2 }));
    if (isCandidatePost(path, init)) {
      const id = recordingId(path);
      return new Promise<Response>((resolve) => { pending.push({ id, resolve }); });
    }
    return Promise.resolve(json(threeTracks()));
  }));
  renderReview();
  await waitFor(() => expect(pending).toHaveLength(2));
  expect(pending.map((item) => item.id)).toEqual(["r1", "r2"]);
  await act(async () => { await Promise.resolve(); });
  expect(pending).toHaveLength(2);
});

test("no candidate search starts before settings resolve", async () => {
  let releaseSettings: ((value: Response) => void) | undefined;
  const pending: string[] = [];
  vi.stubGlobal("fetch", vi.fn((url: string, init?: RequestInit) => {
    const path = String(url);
    if (path === "/api/settings") return new Promise<Response>((resolve) => { releaseSettings = resolve; });
    if (isCandidatePost(path, init)) {
      pending.push(recordingId(path));
      return new Promise<Response>(() => {});
    }
    return Promise.resolve(json(threeTracks()));
  }));
  renderReview();
  expect(await screen.findByRole("checkbox", { name: "r1" })).toBeChecked();
  await act(async () => { await Promise.resolve(); });
  expect(pending).toEqual([]);
  await act(async () => { releaseSettings?.(json({ search_concurrency: 2 })); });
  await waitFor(() => expect(pending).toEqual(["r1", "r2"]));
});

test("a failing settings request searches one track at a time", async () => {
  const pending: string[] = [];
  vi.stubGlobal("fetch", vi.fn((url: string, init?: RequestInit) => {
    const path = String(url);
    if (path === "/api/settings") return Promise.resolve(json({ detail: "falhou" }, 503));
    if (isCandidatePost(path, init)) {
      pending.push(recordingId(path));
      return new Promise<Response>(() => {});
    }
    return Promise.resolve(json(threeTracks()));
  }));
  renderReview();
  await waitFor(() => expect(pending).toEqual(["r1"]));
  await act(async () => { await Promise.resolve(); });
  expect(pending).toEqual(["r1"]);
});
