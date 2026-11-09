import { useEffect, useRef, useState } from "react";
import * as api from "../api";

type Job = {
  id: string;
  status: string;
  tracks?: { title: string; state: string }[];
  deletion?: string[];
  log?: string;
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
};

function JobsList({
  jobs,
  onConfirm,
  onSkip,
  onRetry,
}: {
  jobs: Job[];
  onConfirm: (id: string) => void;
  onSkip: (id: string) => void;
  onRetry: (id: string) => void;
}) {
  return (
    <>
      <h1>Processos</h1>
      <ul>
        {jobs.map((job) => (
          <li key={job.id}>
            <p>{STATUS_LABEL[job.status] ?? job.status}</p>
            {(job.tracks ?? []).map((track, index) => (
              <p key={`${track.title}-${index}`}>{track.title} · {TRACK_STATE[track.state] ?? track.state}</p>
            ))}
            {job.log ? <pre>{job.log}</pre> : null}
            {job.status === "aguardando_confirmacao" && (
              <>
                <ul>
                  {(job.deletion ?? []).map((path) => <li key={path}>{path}</li>)}
                </ul>
                <button type="button" onClick={() => onConfirm(job.id)}>Excluir estes arquivos e importar</button>
                <button type="button" onClick={() => onSkip(job.id)}>Manter os arquivos atuais</button>
              </>
            )}
            {job.status === "failed" && (
              <button type="button" onClick={() => onRetry(job.id)}>Tentar importar de novo</button>
            )}
          </li>
        ))}
      </ul>
    </>
  );
}

function JobsRoute() {
  const [jobs, setJobs] = useState<Job[]>([]);
  const [error, setError] = useState("");
  const ticket = useRef(0);

  async function load() {
    const mine = ++ticket.current;
    try {
      const data = await api.jobs();
      if (mine !== ticket.current) return;
      setJobs(Array.isArray(data) ? data as Job[] : []);
      setError("");
    } catch (err: unknown) {
      if (mine !== ticket.current) return;
      setError(err instanceof Error ? err.message : "Falha na API.");
    }
  }

  useEffect(() => { void load(); }, []);

  async function run(action: (id: string) => Promise<unknown>, id: string) {
    try {
      await action(id);
      await load();
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Falha na API.");
    }
  }

  return (
    <>
      {error && <p role="alert">{error}</p>}
      <JobsList
        jobs={jobs}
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
