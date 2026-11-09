export type TrackRowData = {
  position: number;
  title: string;
  confidence: number | null;
  found: boolean;
  alternatives: string[];
  inLibrary: boolean;
  settled?: boolean;
};

export function TrackRow({
  track,
  checked,
  onChecked,
  onAlternative,
}: {
  track: TrackRowData;
  checked?: boolean;
  onChecked?: (checked: boolean) => void;
  onAlternative?: (title: string) => void;
}) {
  return (
    <div>
      <input
        type="checkbox"
        checked={checked ?? !track.inLibrary}
        onChange={(event) => onChecked?.(event.target.checked)}
        aria-label={track.title}
      />
      <span>{track.position}</span>
      <span>{track.title}</span>
      {track.found ? <span>{track.confidence}%</span> : track.settled !== false && <span>Não encontrada</span>}
      {track.alternatives.map((title, index) => (
        <button key={`${title}-${index}`} type="button" onClick={() => onAlternative?.(title)}>
          {title}
        </button>
      ))}
      {track.inLibrary && <span>Já na biblioteca</span>}
    </div>
  );
}
