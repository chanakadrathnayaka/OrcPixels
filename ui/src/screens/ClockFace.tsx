import { useEffect, useState } from "preact/hooks";
import { api, useAction } from "../api";

type Face = {
  kind: "digital" | "analog"; color: string; accent: string;
  shape: "plain" | "square" | "rounded" | "circle"; marks: "none" | "quarters" | "hours";
  format_24: boolean; show_date: boolean; weather: boolean;
  background: Background; layout: Layout; look?: string;
};
type Background = "black" | "night" | "gradient" | "grid" | "rain" | "dusk";
type Layout = "classic" | "stacked" | "bigdate" | "numerals" | "split";
type FaceState = { config: Face; running: boolean; error: string | null; weather_available: boolean; looks?: { id: string; name: string }[]; animated_looks?: string[]; blinking_layouts?: Layout[] };

const SHAPES = ["plain", "square", "rounded", "circle"] as const;
const BACKGROUNDS = ["black", "night", "gradient", "grid", "rain", "dusk"] as const;
const LAYOUT_NAMES: Record<Layout, string> = { classic: "classic", stacked: "stacked", bigdate: "big date", numerals: "numerals", split: "split" };
const LAYOUTS: Record<Face["kind"], readonly Layout[]> = {
  digital: ["classic", "stacked", "bigdate", "split"], analog: ["classic", "numerals", "bigdate"],
};
const MARKS = ["none", "quarters", "hours"] as const;

function Chips<T extends string>({ label, value, options, onPick, skip }:
  { label: string; value: T; options: readonly T[]; onPick: (v: T) => void; skip?: T }) {
  return (
    <fieldset>
      <legend class="small muted">{label}</legend>
      {options.filter((o) => o !== skip).map((o) => (
        <button key={o} class={value === o ? "chip on" : "chip"} aria-pressed={value === o} onClick={() => onPick(o)}>{o}</button>
      ))}
    </fieldset>
  );
}

/** The face's picture: a face that moves on the sign (a blinking colon, a moving look) is previewed as the same loop. */
const previewSrc = (q: string, moving: boolean) =>
  moving ? `/api/clockface/preview.gif?${q}` : `/api/clockface/preview.png?${q}`;

/** Options drawn as 64x64 thumbnails: each is the current face with only that one setting changed. */
function Thumbs<T extends string>({ label, value, options, names, query, onPick, moving }:
  { label: string; value: T; options: readonly T[]; names?: Record<string, string>; query: (o: T) => string; onPick: (v: T) => void; moving?: (o: T) => boolean }) {
  return (
    <fieldset>
      <legend class="small muted">{label}</legend>
      {options.map((o) => (
        <button key={o} class={value === o ? "thumb on" : "thumb"} aria-pressed={value === o} onClick={() => onPick(o)}>
          <img width="64" height="64" loading="lazy" alt="" src={previewSrc(`${query(o)}&scale=1`, moving?.(o) ?? false)} />
          <span class="small">{names?.[o] ?? o}</span>
        </button>
      ))}
    </fieldset>
  );
}

/** Drawn digital and analog faces: the server draws them and re-sends once a minute. */
export function ClockFace({ supported }: { supported: boolean }) {
  const [face, setFace] = useState<Face | null>(null);
  const [st, setSt] = useState<FaceState | null>(null);
  const act = useAction();
  useEffect(() => { api<FaceState>("/api/clockface").then((s) => { setSt(s); setFace(s.config); }).catch(() => {}); }, []);
  if (!face) return null;
  const set = (p: Partial<Face>) => {
    const next = { ...face, ...p };
    if (next.kind === "digital" && next.shape === "circle") next.shape = "plain";
    if (!LAYOUTS[next.kind].includes(next.layout)) next.layout = "classic";
    setFace(next);
  };
  const q = new URLSearchParams({
    kind: face.kind, color: face.color, accent: face.accent, shape: face.shape, marks: face.marks,
    format_24: String(face.format_24), show_date: String(face.show_date), weather: String(face.weather && !!st?.weather_available),
    background: face.background, layout: face.layout, look: face.look ?? "classic",
  }).toString();
  const classic = (face.look ?? "classic") === "classic";
  const moving = (look: string) => (st?.animated_looks ?? []).includes(look);
  const blinking = classic && face.kind === "digital" && (st?.blinking_layouts ?? []).includes(face.layout);
  const lookIds = (st?.looks ?? []).map((l) => l.id);
  const lookNames = Object.fromEntries((st?.looks ?? []).map((l) => [l.id, l.name]));
  const qWith = (p: Partial<Face>) => {
    const n = new URLSearchParams(q);
    for (const [k, v] of Object.entries(p)) n.set(k, String(v));
    return n.toString();
  };
  const show = () => act.run(async () => setSt(await api<FaceState>("/api/clockface", face)));
  const stop = () => act.run(async () => setSt(await api<FaceState>("/api/clockface/stop", {})));
  return (
    <div class="card">
      <h2>Clock face</h2>
      <p class="muted">Drawn by this app and refreshed every minute. The display's own clock is below.</p>
      <div class="split">
        <img class="preview" width="256" height="256" alt="Preview of the clock face" src={previewSrc(q, blinking || moving(face.look ?? "classic"))} />
        <div>
          {lookIds.length > 1 && <Thumbs label="Look" value={face.look ?? "classic"} options={lookIds} names={lookNames} query={(look) => qWith({ look })} onPick={(look) => set({ look })} moving={moving} />}
          {classic && <>
          <Chips label="Face" value={face.kind} options={["digital", "analog"] as const} onPick={(kind) => set({ kind })} />
          <Thumbs label="Layout" value={face.layout} options={LAYOUTS[face.kind]} names={LAYOUT_NAMES} query={(layout) => qWith({ layout })} onPick={(layout) => set({ layout })} />
          <Thumbs label="Background" value={face.background} options={BACKGROUNDS} query={(background) => qWith({ background })} onPick={(background) => set({ background })} />
          <Thumbs label="Shape" value={face.shape} options={SHAPES.filter((o) => face.kind !== "digital" || o !== "circle")} query={(shape) => qWith({ shape })} onPick={(shape) => set({ shape })} />
          {face.kind === "analog" && <Chips label="Marks" value={face.marks} options={MARKS} onPick={(marks) => set({ marks })} />}
          <div class="row">
            <label class="chk"><input type="color" value={face.color} onInput={(e) => set({ color: (e.target as HTMLInputElement).value.toUpperCase() })} /> {face.kind === "digital" ? "Digits" : "Hands"}</label>
            <label class="chk"><input type="color" value={face.accent} onInput={(e) => set({ accent: (e.target as HTMLInputElement).value.toUpperCase() })} /> Accent</label>
          </div>
          </>}
          <div class="row wrap">
            {(classic ? face.kind === "digital" : true) && <label class="chk"><input type="checkbox" checked={face.format_24} onChange={(e) => set({ format_24: (e.target as HTMLInputElement).checked })} /> 24-hour</label>}
            <label class="chk"><input type="checkbox" checked={face.show_date} onChange={(e) => set({ show_date: (e.target as HTMLInputElement).checked })} /> Date</label>
            <label class="chk"><input type="checkbox" disabled={!st?.weather_available} checked={face.weather && !!st?.weather_available} onChange={(e) => set({ weather: (e.target as HTMLInputElement).checked })} /> Weather</label>
          </div>
          {!st?.weather_available && <p class="muted small">Set your home location in <a href="#settings">Settings</a> to add weather.</p>}
        </div>
      </div>
      <div class="row">
        <button class="primary" disabled={!supported || act.busy} onClick={show}>Show on display</button>
        {st?.running && <button class="ghost" disabled={act.busy} onClick={stop}>Stop</button>}
        {st?.running && <span class="muted small">Showing now</span>}
        {(act.err || st?.error) && <span class="err" role="alert">{act.err || st?.error}</span>}
      </div>
    </div>
  );
}
