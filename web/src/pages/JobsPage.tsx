import { useEffect, useRef, useState } from "react";
import { useLocation } from "react-router-dom";
import * as api from "../api";

type Job = {
  id: string;
  status: string;
  title?: string;
  artist?: string;
  tracks?: { title: string; state: string; error?: string }[];
  deletion?: string[];
  log?: string;
};

const ACTIVE = new Set(["queued", "downloading", "aguardando_confirmacao", "importing"]);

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
};

function jobName(job: Job) {
  const title = job.title?.trim() ?? "";
  const artist = job.artist?.trim() ?? "";
  if (title && artist) return `${title} — ${artist}`;
  return title || artist || `Processo ${job.id}`;
}

function JobsList({
  jobs,
  warnings = [],
  ready = true,
  onConfirm,
  onSkip,
  onRetry,
}: {
  jobs: Job[];
  warnings?: string[];
  ready?: boolean;
  onConfirm: (id: string) => void;
  onSkip: (id: string) => void;
  onRetry: (id: string) => void;
}) {
  return (
    <>
      <h1>Processos</h1>
      {warnings.map((warning, index) => <p className="note" key={index}>{warning}</p>)}
      {ready && jobs.length === 0 && <p className="empty">Nenhum processo ainda. Busque uma faixa para começar.</p>}
      <ul className="jobs">
        {jobs.map((job) => (
          <li className="job" key={job.id}>
            <div className="job-head">
              <h2>{jobName(job)}</h2>
              <p className={`status status-${job.status}`}>{STATUS_LABEL[job.status] ?? job.status}</p>
            </div>
            {(job.tracks ?? []).map((track, index) => (
              <div key={`${track.title}-${index}`}>
                <p>{track.title} · {TRACK_STATE[track.state] ?? track.state}</p>
                {track.state === "failed" && track.error ? <p className="muted">{track.error}</p> : null}
              </div>
            ))}
            {job.log ? <pre>{job.log}</pre> : null}
            {job.status === "aguardando_confirmacao" && (
              <>
                <ul>
                  {(job.deletion ?? []).map((path) => <li key={path}>{path}</li>)}
                </ul>
                <div className="actions">
                  <button type="button" onClick={() => onConfirm(job.id)}>Excluir estes arquivos e importar</button>
                  <button className="ghost" type="button" onClick={() => onSkip(job.id)}>Manter os arquivos atuais</button>
                </div>
              </>
            )}
            {job.status === "failed" && (
              <div className="actions">
                <button type="button" onClick={() => onRetry(job.id)}>Tentar importar de novo</button>
              </div>
            )}
          </li>
        ))}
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
        if (list.some((job) => ACTIVE.has(job.status))) {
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
      />
    </>
  );
}

export function JobsPage({
  jobs,
  onConfirm,
  onSkip,
  onRetry,
}: {
  jobs?: Job[];
  onConfirm?: (id: string) => void;
  onSkip?: (id: string) => void;
  onRetry?: (id: string) => void;
} = {}) {
  if (jobs && onConfirm && onSkip) {
    return (
      <JobsList
        jobs={jobs}
        onConfirm={onConfirm}
        onSkip={onSkip}
        onRetry={onRetry ?? ((id) => void api.retryImport(id))}
      />
    );
  }
  return <JobsRoute />;
}
