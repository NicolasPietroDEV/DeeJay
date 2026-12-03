import { ReactNode, useState } from "react";
import { ChevronIcon } from "./Icons";

export type TrackAlternative = {
  title: string;
  confidence: number | null;
};

export type TrackRowData = {
  position: number;
  title: string;
  length: string;
  confidence: number | null;
  found: boolean;
  alternatives: TrackAlternative[];
  inLibrary: boolean;
  settled?: boolean;
  searching?: boolean;
  waiting?: boolean;
  failed?: boolean;
  candidate?: string;
};

function scoreClass(confidence: number) {
  if (confidence >= 80) return "score score-high";
  if (confidence >= 50) return "score score-mid";
  return "score score-low";
}

export function TrackRow({
  track,
  checked,
  onChecked,
  onAlternative,
  onRetry,
  children,
}: {
  track: TrackRowData;
  checked?: boolean;
  onChecked?: (checked: boolean) => void;
  onAlternative?: (title: string) => void;
  onRetry?: () => void;
  children?: ReactNode;
}) {
  const [open, setOpen] = useState(false);
  const on = checked ?? !track.inLibrary;
  return (
    <div className={`track-row${track.inLibrary ? " is-in-library" : ""}`}>
      <div className="track-line">
        <label className="track-check">
          <input
            type="checkbox"
            checked={on}
            onChange={(event) => onChecked?.(event.target.checked)}
            aria-label={track.title}
          />
        </label>
        <span className="pos">{String(track.position).padStart(2, "0")}</span>
        <div className="track-name">
          <span className="title">{track.title}</span>
          {track.inLibrary && <span className="badge">Já na biblioteca</span>}
        </div>
        {track.length && <span className="muted duration">{track.length}</span>}
        {on && track.confidence != null && !track.searching && (
          <span className={scoreClass(track.confidence)}>{track.confidence}%</span>
        )}
        <button
          className="ghost tiny swap-toggle"
          type="button"
          aria-expanded={open}
          onClick={() => setOpen((value) => !value)}
        >
          Trocar
          <ChevronIcon className={open ? "chevron open" : "chevron"} />
        </button>
      </div>

      {on && track.waiting && !track.searching && <p className="muted note">Na fila para buscar…</p>}
      {on && track.searching && (
        <p className="note loading-row">
          <span className="spinner" aria-hidden="true" />
          Procurando no YouTube Music…
        </p>
      )}
      {on && !track.searching && track.failed && (
        <div className="note track-error">
          <p>Não foi possível buscar. Tente de novo.</p>
          <button className="ghost tiny" type="button" onClick={onRetry}>Tentar de novo</button>
        </div>
      )}
      {on && !track.searching && !track.failed && track.found && (
        <p className="note track-candidate">{track.candidate}</p>
      )}
      {on && !track.searching && !track.failed && !track.found && track.settled !== false && (
        <p className="muted note">Não encontrada</p>
      )}

      {open && (
        <div className="swap">
          {track.alternatives.length > 0 && (
            <div className="alts" role="group" aria-label={`Alternativas para ${track.title}`}>
              {track.alternatives.map((alternative, index) => (
                <button
                  key={`${alternative.title}-${index}`}
                  type="button"
                  onClick={() => onAlternative?.(alternative.title)}
                >
                  <span>{alternative.title}</span>
                  {alternative.confidence != null && (
                    <span className={scoreClass(alternative.confidence)}>{alternative.confidence}%</span>
                  )}
                </button>
              ))}
            </div>
          )}
          {children}
        </div>
      )}
    </div>
  );
}
