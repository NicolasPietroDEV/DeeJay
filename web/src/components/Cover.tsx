import { useEffect, useState } from "react";

function initials(text: string) {
  return text
    .split(/\s+/)
    .filter(Boolean)
    .slice(0, 2)
    .map((word) => word[0]?.toUpperCase() ?? "")
    .join("");
}

export function Cover({
  src,
  name,
  size = "md",
}: {
  src?: string | null;
  name: string;
  size?: "sm" | "md" | "lg";
}) {
  const [broken, setBroken] = useState(false);
  useEffect(() => setBroken(false), [src]);
  return (
    <div className={`cover cover-${size}`}>
      <span className="cover-initials" aria-hidden="true">{initials(name) || "♪"}</span>
      {src && !broken && (
        <img
          src={src}
          alt={`Capa de ${name}`}
          loading="lazy"
          onError={() => setBroken(true)}
        />
      )}
    </div>
  );
}
