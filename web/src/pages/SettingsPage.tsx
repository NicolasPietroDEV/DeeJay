import { FormEvent, useEffect, useState } from "react";
import * as api from "../api";

const PLUGINS = ["fetchart", "embedart", "lyrics", "lastgenre", "ftintitle"];
const ACTIONS = ["skip", "keep", "remove", "merge", "upgrade"];
const ACTION_LABEL: Record<string, string> = {
  skip: "Pular (padrão)",
  keep: "Manter os dois",
  remove: "Substituir pelo novo",
  merge: "Mesclar",
  upgrade: "Trocar se for melhor",
};
const AUDIO_FORMAT_LABEL: Record<string, string> = {
  original: "Original (melhor disponível, sem converter)",
  mp3: "MP3",
  m4a: "M4A (AAC)",
  opus: "Opus",
  flac: "FLAC",
  wav: "WAV",
};

type SettingsForm = {
  music_dir: string;
  ytdlp_proxy: string;
  prefer_albums: boolean;
  ban_compilations: boolean;
  paths: { default: string; singleton: string; comp: string };
  duplicate_action: string;
  write: boolean;
  strong_rec_thresh: string;
  medium_rec_thresh: string;
  plugins: string[];
  search_concurrency: number;
  audio_format: string;
};

type Tab = "general" | "library" | "duplicates" | "advanced";

function readSettings(data: unknown): SettingsForm {
  const raw = (data ?? {}) as Partial<Omit<SettingsForm, "strong_rec_thresh" | "medium_rec_thresh" | "plugins" | "search_concurrency">> & {
    strong_rec_thresh?: number | string;
    medium_rec_thresh?: number | string;
    plugins?: unknown;
    search_concurrency?: number | string;
    audio_format?: string;
  };
  const paths = raw.paths ?? { default: "", singleton: "", comp: "" };
  return {
    music_dir: raw.music_dir ?? "",
    ytdlp_proxy: raw.ytdlp_proxy ?? "",
    prefer_albums: raw.prefer_albums ?? false,
    ban_compilations: raw.ban_compilations ?? false,
    paths: {
      default: paths.default ?? "",
      singleton: paths.singleton ?? "",
      comp: paths.comp ?? "",
    },
    duplicate_action: raw.duplicate_action || "skip",
    write: raw.write ?? false,
    strong_rec_thresh: raw.strong_rec_thresh == null ? "" : String(raw.strong_rec_thresh),
    medium_rec_thresh: raw.medium_rec_thresh == null ? "" : String(raw.medium_rec_thresh),
    plugins: Array.isArray(raw.plugins) ? raw.plugins.filter((item): item is string => typeof item === "string") : [],
    search_concurrency: api.searchConcurrency(raw.search_concurrency),
    audio_format: raw.audio_format && raw.audio_format in AUDIO_FORMAT_LABEL ? raw.audio_format : "original",
  };
}

function threshold(value: string) {
  const text = value.trim().replace(",", ".");
  if (text === "" || !Number.isFinite(Number(text))) return undefined;
  return Number(text);
}

function message(err: unknown) {
  return err instanceof Error ? err.message : "Falha na API.";
}

export function SettingsPage() {
  const [form, setForm] = useState<SettingsForm | null>(null);
  const [yaml, setYaml] = useState<string | null>(null);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [tab, setTab] = useState<Tab>("general");

  useEffect(() => {
    let live = true;
    api.settings()
      .then((data) => { if (live) setForm(readSettings(data)); })
      .catch((err: unknown) => { if (live) setError(message(err)); });
    api.beetsConfig()
      .then((data) => { if (live) setYaml(data.text); })
      .catch((err: unknown) => { if (live) setError(message(err)); });
    return () => { live = false; };
  }, []);

  function patch(update: Partial<SettingsForm>) {
    setNotice("");
    setForm((current) => current ? { ...current, ...update } : current);
  }

  function togglePlugin(name: string, on: boolean) {
    setForm((current) => {
      if (!current) return current;
      const plugins = on
        ? current.plugins.includes(name) ? current.plugins : [...current.plugins, name]
        : current.plugins.filter((item) => item !== name);
      return { ...current, plugins };
    });
  }

  async function saveForm(event: FormEvent) {
    event.preventDefault();
    if (!form) return;
    const strong = threshold(form.strong_rec_thresh);
    const medium = threshold(form.medium_rec_thresh);
    if (strong === undefined || medium === undefined) {
      setError("Limiar inválido.");
      return;
    }
    setError("");
    setNotice("");
    try {
      await api.saveSettings({ ...form, strong_rec_thresh: strong, medium_rec_thresh: medium });
      setNotice("Ajustes gravados.");
    } catch (err: unknown) {
      setError(message(err));
    }
  }

  async function saveYaml(event: FormEvent) {
    event.preventDefault();
    if (yaml === null) return;
    setError("");
    setNotice("");
    try {
      await api.saveBeetsConfig(yaml);
      setNotice("config.yaml gravado.");
    } catch (err: unknown) {
      setError(message(err));
    }
  }

  const actions = form && ACTIONS.includes(form.duplicate_action)
    ? ACTIONS
    : [form?.duplicate_action ?? "skip", ...ACTIONS];

  return (
    <>
      <div className="page-head">
        <div>
          <p className="eyebrow">Preferências do DeeJay</p>
          <h1>Ajustes</h1>
          <p className="lede">O dia a dia fica no formulário. O arquivo completo do beets fica em Avançado.</p>
        </div>
      </div>

      {error && <p className="alert" role="alert">{error}</p>}
      {notice && <p className="banner" role="status">{notice}</p>}

      <div className="tabs" aria-label="Seções dos ajustes">
        {([
          ["general", "Geral"],
          ["library", "Biblioteca"],
          ["duplicates", "Duplicatas"],
          ["advanced", "Avançado"],
        ] as [Tab, string][]).map(([value, label]) => (
          <button
            key={value}
            type="button"
            aria-pressed={tab === value}
            className={tab === value ? "tab active" : "tab"}
            onClick={() => setTab(value)}
          >
            {label}
          </button>
        ))}
      </div>

      {form && tab !== "advanced" && (
        <form className="settings" onSubmit={(event) => void saveForm(event)}>
          {tab === "general" && (
            <section className="settings-section wide">
              <h2>Downloads e busca</h2>
              <div className="settings-grid">
                <label className="field">
                  Formato de download
                  <select
                    value={form.audio_format}
                    onChange={(event) => patch({ audio_format: event.target.value })}
                  >
                    {Object.entries(AUDIO_FORMAT_LABEL).map(([value, label]) => (
                      <option key={value} value={value}>{label}</option>
                    ))}
                  </select>
                  <span className="hint">
                    Original não reconverte o áudio do YouTube. MP3 e M4A convertem; FLAC e WAV aumentam o arquivo.
                  </span>
                </label>
                <label className="field">
                  Buscas simultâneas no YouTube Music
                  <select
                    value={form.search_concurrency}
                    onChange={(event) => patch({ search_concurrency: Number(event.target.value) })}
                  >
                    <option value={1}>1 (uma por vez)</option>
                    <option value={2}>2</option>
                  </select>
                  <span className="hint">Quantas faixas o DeeJay procura ao mesmo tempo ao abrir um álbum. Mais rápido com 2, mais leve com 1.</span>
                </label>
                <label className="field wide">
                  Proxy do yt-dlp
                  <input
                    value={form.ytdlp_proxy}
                    onChange={(event) => patch({ ytdlp_proxy: event.target.value })}
                  />
                  <span className="hint">Endereço do proxy. Vazio usa a conexão direta.</span>
                </label>
              </div>
              <div className="checks">
                <label className="check">
                  <input
                    type="checkbox"
                    checked={form.prefer_albums}
                    onChange={(event) => patch({ prefer_albums: event.target.checked })}
                  />
                  Preferir álbuns na busca
                </label>
                <label className="check">
                  <input
                    type="checkbox"
                    checked={form.ban_compilations}
                    onChange={(event) => patch({ ban_compilations: event.target.checked })}
                  />
                  Ocultar coletâneas
                </label>
              </div>
            </section>
          )}

          {tab === "library" && (
            <section className="settings-section wide">
              <h2>Biblioteca</h2>
              <label className="field wide">
                Pasta da música (MUSIC_DIR)
                <input value={form.music_dir} disabled />
                <span className="hint">A biblioteca é lida desta pasta. Para trocar, defina MUSIC_DIR no container.</span>
              </label>
              <div className="settings-grid">
                <label className="field wide">
                  Modelo de álbum
                  <input
                    value={form.paths.default}
                    onChange={(event) => patch({ paths: { ...form.paths, default: event.target.value } })}
                  />
                </label>
                <label className="field">
                  Modelo de faixa avulsa
                  <input
                    value={form.paths.singleton}
                    onChange={(event) => patch({ paths: { ...form.paths, singleton: event.target.value } })}
                  />
                </label>
                <label className="field">
                  Modelo de coletânea
                  <input
                    value={form.paths.comp}
                    onChange={(event) => patch({ paths: { ...form.paths, comp: event.target.value } })}
                  />
                </label>
              </div>
            </section>
          )}

          {tab === "duplicates" && (
            <section className="settings-section wide">
              <h2>Duplicatas</h2>
              <div className="settings-grid">
                <label className="field">
                  Ação de duplicata
                  <select
                    value={form.duplicate_action}
                    onChange={(event) => patch({ duplicate_action: event.target.value })}
                  >
                    {actions.map((action) => <option key={action} value={action}>{ACTION_LABEL[action] ?? action}</option>)}
                  </select>
                  <span className="hint">O que fazer quando a faixa já existe.</span>
                </label>
                <label className="field">
                  Limiar forte
                  <input
                    inputMode="decimal"
                    value={form.strong_rec_thresh}
                    onChange={(event) => patch({ strong_rec_thresh: event.target.value })}
                  />
                </label>
                <label className="field">
                  Limiar médio
                  <input
                    inputMode="decimal"
                    value={form.medium_rec_thresh}
                    onChange={(event) => patch({ medium_rec_thresh: event.target.value })}
                  />
                </label>
                <p className="hint wide">Quão parecida uma faixa precisa ser para contar como duplicata.</p>
              </div>
              <div className="checks">
                <label className="check">
                  <input
                    type="checkbox"
                    checked={form.write}
                    onChange={(event) => patch({ write: event.target.checked })}
                  />
                  Gravar tags nos arquivos novos
                </label>
              </div>
              <fieldset className="plugins">
                <legend>Plugins</legend>
                {PLUGINS.map((name) => (
                  <label className="check" key={name}>
                    <input
                      type="checkbox"
                      checked={form.plugins.includes(name)}
                      onChange={(event) => togglePlugin(name, event.target.checked)}
                    />
                    {name}
                  </label>
                ))}
              </fieldset>
            </section>
          )}

          <button type="submit">Gravar ajustes</button>
        </form>
      )}

      {tab === "advanced" && yaml !== null && (
        <form className="settings" onSubmit={(event) => void saveYaml(event)}>
          <section className="settings-section wide">
            <h2>config.yaml do beets</h2>
            <p className="hint">O arquivo inteiro é substituído. YAML inválido mantém a versão anterior.</p>
            <label className="field">
              config.yaml
              <textarea rows={20} spellCheck={false} value={yaml} onChange={(event) => setYaml(event.target.value)} />
            </label>
          </section>
          <button type="submit">Gravar config.yaml</button>
        </form>
      )}
    </>
  );
}
