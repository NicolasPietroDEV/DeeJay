import { ReactNode, useState } from "react";

export type TrackRowData = {
  position: number;
  title: string;
  length: string;
  confidence: number | null;
  found: boolean;
  alternatives: string[];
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
    <div>
      <div className="track-line">
        <input
          type="checkbox"
          checked={on}
          onChange={(event) => onChecked?.(event.target.checked)}
          aria-label={track.title}
        />
        <span className="pos">{track.position}</span>
        <span className="title">{track.title}</span>
        {track.length && <span className="muted">{track.length}</span>}
        {track.inLibrary && <span className="badge">Já na biblioteca</span>}
        <button className="ghost tiny" type="button" onClick={() => setOpen((value) => !value)}>Trocar</button>
      </div>
      {on && track.waiting && !track.searching && <p className="muted note">Na fila para buscar…</p>}
      {on && track.searching && <p className="note">Procurando no YouTube Music…</p>}
      {on && !track.searching && track.failed && (
        <div className="note">
          <p>Não foi possível buscar. Tente de novo.</p>
          <button className="ghost tiny" type="button" onClick={onRetry}>Tentar de novo</button>
        </div>
      )}
      {on && !track.searching && !track.failed && track.found && (
        <p className="note">
          {track.candidate}
          {track.confidence != null && <span className={scoreClass(track.confidence)}>{track.confidence}%</span>}
        </p>
      )}
      {on && !track.searching && !track.failed && !track.found && track.settled !== false && (
        <p className="muted">Não encontrada</p>
      )}
      {open && (
        <div className="swap">
          {track.alternatives.length > 0 && (
            <div className="alts">
              {track.alternatives.map((title, index) => (
                <button key={`${title}-${index}`} type="button" onClick={() => onAlternative?.(title)}>
                  {title}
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
