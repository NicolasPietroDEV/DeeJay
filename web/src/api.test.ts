import { searchCandidate } from "./api";

function json(body: unknown, status = 200) {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

afterEach(() => {
  vi.unstubAllGlobals();
});

test("surfaces HTTP detail instead of the error code", async () => {
  vi.stubGlobal("fetch", vi.fn(async () => json({
    error: "proxy",
    detail: "Falha no proxy. Confira o campo em Ajustes.",
  }, 502)));
  await expect(searchCandidate({
    query: "airbag",
    artist: "Radiohead",
    title: "Airbag",
    duration: 180,
  })).rejects.toThrow(/^Falha no proxy\. Confira o campo em Ajustes\.$/);
});
