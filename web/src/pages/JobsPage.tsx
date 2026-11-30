import { useEffect, useRef, useState } from "react";
import { useLocation } from "react-router-dom";
import * as api from "../api";
import { Cover } from "../components/Cover";
import { RetryIcon } from "../components/Icons";

type Track = {
  recording_id?: string;
  title: string;
  state: string;
  error?: string;
};

type Job = {
  id: string;
  status: string;
  title?: string;
  artist?: string;
  release_mbid?: string;
  tracks?: Track[];
  deletion?: string[];
  log?: string;
};

const ACTIVE: Record<string, true> = {
  queued: true,
  downloading: true,
  aguardando_confirmacao: true,
  importing: true,
};

const STATUS_LABEL: Record<string, string> = {
  queued: "Na fila",
  downloading: "Baixando",
  aguardando_confirmacao: "Aguardando confirmação",
  importing: "Importando",
  done: "Concluído",
  done_with_failures: "Concluído com falhas",
  failed: "Falha",
  interrupted: "Interrompido",
};

const TRACK_STATE: Record<string, string> = {
  queued: "Na fila",
  skipped: "Ignorada",
  failed: "Falha",
  downloaded: "Baixada",
  downloading: "Baixando",
};

function jobName(job: Job) {
  const title = job.title?.trim() ?? "";
  const artist = job.artist?.trim() ?? "";
  if (title && artist) return `${title} — ${artist}`;
  return title || artist || `Processo ${job.id}`;
}

function progress(job: Job) {
  const tracks = (job.tracks ?? []).filter((track) => track.state !== "skipped");
  const done = tracks.filter((track) => track.state === "downloaded").length;
  const failed = tracks.filter((track) => track.state === "failed").length;
  return { total: tracks.length, done, failed, percent: tracks.length ? Math.round((done / tracks.length) * 100) : 0 };
}

function JobsList({
  jobs,
  warnings = [],
  ready = true,
  onConfirm,
  onSkip,
  onRetry,
  onRetryTrack,
}: {
  jobs: Job[];
  warnings?: string[];
  ready?: boolean;
  onConfirm: (id: string) => void;
  onSkip: (id: string) => void;
  onRetry: (id: string) => void;
  onRetryTrack?: (id: string, recordingId: string) => void;
}) {
  return (
    <>
      <div className="page-head">
        <div>
          <p className="eyebrow">Fila de downloads</p>
          <h1>Processos</h1>
          <p className="lede">Acompanhe o download e a importação. Pode sair desta tela e voltar depois.</p>
        </div>
      </div>
      {warnings.map((warning, index) => (
        <p className="banner" role="status" key={index}>{warning}</p>
      ))}
      {ready && jobs.length === 0 && (
        <div className="empty-state">
          <p>Nenhum processo ainda. Busque uma faixa para começar.</p>
        </div>
      )}
      <ul className="jobs">
        {jobs.map((job) => {
          const counts = progress(job);
          return (
            <li className="job" key={job.id}>
              <div className="job-head">
                <Cover
                  src={job.release_mbid ? `https://coverartarchive.org/release/${job.release_mbid}/front-250` : null}
                  name={job.title || job.id}
                  size="sm"
                />
                <div className="job-title">
                  <h2>{jobName(job)}</h2>
                  {counts.total > 0 && (
                    <p className="muted">
                      {counts.done} de {counts.total} faixas baixadas
                      {counts.failed > 0 ? ` · ${counts.failed} com falha` : ""}
                    </p>
                  )}
                </div>
                <p className={`status status-${job.status}`}>{STATUS_LABEL[job.status] ?? job.status}</p>
              </div>
              {counts.total > 0 && (
                <progress
                  className="job-progress"
                  max={counts.total}
                  value={counts.done}
                  aria-label={`${counts.done} de ${counts.total} faixas baixadas`}
                >
                  {counts.percent}%
                </progress>
              )}
              <ul className="job-tracks">
                {(job.tracks ?? []).map((track, index) => (
                  <li key={`${track.title}-${index}`} className={`job-track state-${track.state}`}>
                    <span>{track.title} · {TRACK_STATE[track.state] ?? track.state}</span>
                    {track.state === "failed" && track.recording_id && onRetryTrack && (
                      <button
                        className="ghost tiny retry-track"
                        type="button"
                        onClick={() => onRetryTrack(job.id, track.recording_id!)}
                      >
                        <RetryIcon />
                        Baixar de novo
                      </button>
                    )}
                  </li>
                ))}
              </ul>
              {job.tracks?.some((track) => track.state === "failed" && track.error) && (
                <div className="track-errors">
                  {job.tracks.filter((track) => track.state === "failed" && track.error).map((track, index) => (
                    <p className="muted" key={`${track.title}-error-${index}`}>{track.error}</p>
                  ))}
                </div>
              )}
              {job.status === "aguardando_confirmacao" && (
                <div className="danger-zone">
                  <p>A importação vai apagar os itens abaixo. Nada é excluído sem o seu aceite.</p>
                  <ul>
                    {(job.deletion ?? []).map((path) => <li key={path}>{path}</li>)}
                  </ul>
                  <div className="actions">
                    <button type="button" onClick={() => onConfirm(job.id)}>Excluir estes arquivos e importar</button>
                    <button className="ghost" type="button" onClick={() => onSkip(job.id)}>Manter os arquivos atuais</button>
                  </div>
                </div>
              )}
              {(job.status === "failed" || job.status === "interrupted") && job.release_mbid !== "catalog" && (
                <div className="actions">
                  <button type="button" onClick={() => onRetry(job.id)}>Tentar importar de novo</button>
                </div>
              )}
              {job.log ? (
                <details className="job-log">
                  <summary>Detalhes do processo</summary>
                  <pre>{job.log}</pre>
                </details>
              ) : null}
            </li>
          );
        })}
      </ul>
    </>
  );
}

function JobsRoute() {
  const location = useLocation();
  const warnings = ((location.state as { warnings?: string[] } | null)?.warnings) ?? [];
  const [jobs, setJobs] = useState<Job[]>([]);
  const [error, setError] = useState("");
  const [ready, setReady] = useState(false);
  const ticket = useRef(0);
  const reload = useRef<() => Promise<void>>(async () => {});

  useEffect(() => {
    let live = true;
    let timer: ReturnType<typeof setTimeout> | undefined;

    async function load() {
      clearTimeout(timer);
      const mine = ++ticket.current;
      try {
        const data = await api.jobs();
        if (!live || mine !== ticket.current) return;
        // shortcut: list is oldest-first; stop reversing if the API returns newest-first.
        const list = Array.isArray(data) ? [...(data as Job[])].reverse() : [];
        setJobs(list);
        setError("");
        setReady(true);
        if (list.some((job) => ACTIVE[job.status])) {
          timer = setTimeout(() => { void load(); }, 3000);
        }
      } catch (err: unknown) {
        if (!live || mine !== ticket.current) return;
        setError(err instanceof Error ? err.message : "Falha na API.");
        setReady(true);
      }
    }

    reload.current = load;
    void load();
    return () => {
      live = false;
      clearTimeout(timer);
    };
  }, []);

  async function run(action: (id: string) => Promise<unknown>, id: string) {
    try {
      await action(id);
      await reload.current();
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Falha na API.");
    }
  }

  async function retryOne(id: string, recordingId: string) {
    try {
      await api.retryTrack(id, recordingId);
      await reload.current();
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Falha na API.");
    }
  }

  return (
    <>
      {error && <p className="alert" role="alert">{error}</p>}
      <JobsList
        jobs={jobs}
        warnings={warnings}
        ready={ready}
        onConfirm={(id) => void run(api.confirmDelete, id)}
        onSkip={(id) => void run(api.skipDuplicates, id)}
        onRetry={(id) => void run(api.retryImport, id)}
        onRetryTrack={(id, recordingId) => void retryOne(id, recordingId)}
      />
    </>
  );
}

export function JobsPage({
  jobs,
  onConfirm,
  onSkip,
  onRetry,
  onRetryTrack,
}: {
  jobs?: Job[];
  onConfirm?: (id: string) => void;
  onSkip?: (id: string) => void;
  onRetry?: (id: string) => void;
  onRetryTrack?: (id: string, recordingId: string) => void;
} = {}) {
  if (jobs && onConfirm && onSkip) {
    return (
      <JobsList
        jobs={jobs}
        onConfirm={onConfirm}
        onSkip={onSkip}
        onRetry={onRetry ?? ((id) => void api.retryImport(id))}
        onRetryTrack={onRetryTrack}
      />
    );
  }
  return <JobsRoute />;
}
