export type ReleaseHit = {
  mbid: string;
  artist: string;
  title: string;
  year: string;
  primary_type: string;
  secondary_types: string[];
  track_count: number;
  matched_track: string | null;
  already_cataloged: boolean;
};

export type ReleaseTrack = {
  recording_id: string;
  position: number;
  title: string;
  artist: string;
  length_seconds: number | null;
  already_in_library: string | null;
};

export type Candidate = {
  video_id: string;
  url: string;
  title: string;
  channel: string;
  duration: number | null;
  confidence: number;
};

export type JobTrack = {
  recording_id: string;
  title: string;
  artist: string;
  url: string;
  selected: boolean;
};

async function request<T = unknown>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(path, init);
  const body = (await response.json().catch(() => ({}))) as T & { error?: string; detail?: string };
  if (!response.ok) throw new Error(body.detail || body.error || "Falha na API.");
  return body;
}

function send(method: "POST" | "PUT", payload?: unknown): RequestInit {
  return {
    method,
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload ?? {}),
  };
}

export function search(query: string) {
  return request<{ releases: ReleaseHit[]; hidden_by_ban: boolean }>(
    `/api/search?q=${encodeURIComponent(query)}`,
  );
}

export function release(mbid: string) {
  return request<{ tracks: ReleaseTrack[] }>(`/api/releases/${encodeURIComponent(mbid)}`);
}

export function candidates(mbid: string) {
  return request<{ tracks: { recording_id: string; candidates: Candidate[] }[] }>(
    `/api/releases/${encodeURIComponent(mbid)}/candidates`,
    { method: "POST" },
  );
}

export function searchCandidate(body: {
  query: string;
  artist: string;
  title: string;
  duration: number | null;
}) {
  return request<{ candidates: Candidate[] }>("/api/candidates/search", send("POST", body));
}

export function createJob(body: { release_mbid: string; tracks: JobTrack[] }) {
  return request<{ id: string; warnings: string[] }>("/api/jobs", send("POST", body));
}

export function jobs() {
  return request<unknown[]>("/api/jobs");
}

export function job(id: string) {
  return request(`/api/jobs/${encodeURIComponent(id)}`);
}

export function library(query = "") {
  return request<{ items: { artist: string; album: string; title: string; path: string }[] }>(
    `/api/library?q=${encodeURIComponent(query)}`,
  );
}

export function settings() {
  return request("/api/settings");
}

export function saveSettings(body: unknown) {
  return request("/api/settings", send("PUT", body));
}

export function beetsConfig() {
  return request<{ text: string }>("/api/settings/beets");
}

export function saveBeetsConfig(text: string) {
  return request<{ text: string }>("/api/settings/beets", send("PUT", { text }));
}

export function confirmDelete(id: string) {
  return request(`/api/jobs/${encodeURIComponent(id)}/confirm-delete`, { method: "POST" });
}

export function skipDuplicates(id: string) {
  return request(`/api/jobs/${encodeURIComponent(id)}/skip-duplicates`, { method: "POST" });
}

export function retryImport(id: string) {
  return request(`/api/jobs/${encodeURIComponent(id)}/retry-import`, { method: "POST" });
}
