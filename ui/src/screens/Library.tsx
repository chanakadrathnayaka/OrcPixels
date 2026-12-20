import { useEffect, useState } from "preact/hooks";
import { api, useAction } from "../api";

type Preset = { name: string; title?: string; description?: string; kind?: string };

/** Browse the built-in 64x64 presets of one kind (animations are GIFs, images are stills) and send one. */
export function Library({ kind, noun, supported }: { kind: "gif" | "image"; noun: string; supported: boolean }) {
  const [items, setItems] = useState<Preset[] | null>(null);
  const [sent, setSent] = useState<string | null>(null);
  const [q, setQ] = useState("");
  const act = useAction();
  useEffect(() => {
    api<Preset[]>("/api/presets")
      .then((l) => setItems(l.filter((p) => (kind === "gif") === (p.kind === "gif"))))
      .catch((e) => act.run(async () => { throw e; }));
  }, [kind]);
  const shown = (items ?? []).filter((p) => `${p.title ?? ""} ${p.name}`.toLowerCase().includes(q.toLowerCase()));
  const label = (p: Preset) => p.title || p.name.replace(/_/g, " ");
  return (
    <section class="card">
      <div class="row">
        <input type="search" value={q} placeholder={`Search ${noun}s`} aria-label={`Search ${noun}s`}
          onInput={(e) => setQ((e.target as HTMLInputElement).value)} />
        {items && <span class="muted small">{shown.length} of {items.length}</span>}
      </div>
      {act.err && <p class="err" role="alert">{act.err}</p>}
      {items && shown.length === 0 && <p class="muted">No {noun}s match.</p>}
      <div class="tiles">
        {shown.map((p) => (
          <figure key={p.name} class={sent === p.name ? "tile sent" : "tile"}>
            <button class="thumb" disabled={!supported || act.busy} aria-label={`Show ${label(p)} on the display`}
              onClick={() => act.run(async () => { await api(`/api/presets/${p.name}/show`, {}); setSent(p.name); })}>
              <img width="128" height="128" loading="lazy" alt="" src={`/api/presets/${p.name}/preview.png?scale=2`} />
            </button>
            <figcaption>{label(p)}{sent === p.name && <span class="muted small"> · Showing</span>}</figcaption>
          </figure>
        ))}
      </div>
    </section>
  );
}
