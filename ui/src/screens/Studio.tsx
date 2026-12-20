import { useEffect, useState } from "preact/hooks";
import { api, useAction, usePoll } from "../api";

type Scene = { layout: string; widgets: string[] };
type StageState = {
  scenes: Scene[]; dwell_s: number; min_dwell_s: number; max_dwell_s: number; max_scenes: number;
  layouts: Record<string, string[]>; widgets: string[]; running: boolean; current: number | null; error: string | null;
};

const WIDGET_NAMES: Record<string, string> = { clock: "Clock", todo: "To-do", weather: "Weather", calendar: "Calendar" };
const LAYOUT_NAMES: Record<string, string> = {
  "full": "One full", "two-wide": "Two wide", "two-tall": "Two tall",
  "wide-over-two-small": "Wide over two small", "two-small-over-wide": "Two small over wide",
  "tall-beside-two-small": "Tall beside two small", "two-small-beside-tall": "Two small beside tall",
  "four-small": "Four small",
};
/** Each slot's [x, y] on the 64x64 canvas, in the order the stage lists the slots; the size comes from the server. */
const SLOT_AT: Record<string, [number, number][]> = {
  "full": [[0, 0]], "two-wide": [[0, 0], [0, 32]], "two-tall": [[0, 0], [32, 0]],
  "wide-over-two-small": [[0, 0], [0, 32], [32, 32]], "two-small-over-wide": [[0, 0], [32, 0], [0, 32]],
  "tall-beside-two-small": [[0, 0], [32, 0], [32, 32]], "two-small-beside-tall": [[0, 0], [0, 32], [32, 0]],
  "four-small": [[0, 0], [32, 0], [0, 32], [32, 32]],
};
const DIM: Record<string, [number, number]> = { small: [32, 32], wide: [64, 32], tall: [32, 64], full: [64, 64] };

function Schematic({ sizes, layout }: { sizes: string[]; layout: string }) {
  const at = SLOT_AT[layout] ?? [];
  return (
    <svg viewBox="0 0 64 64" width="40" height="40" aria-hidden="true">
      {sizes.map((s, i) => {
        const [x, y] = at[i] ?? [0, 0];
        const [w, h] = DIM[s];
        return <rect key={i} x={x + 1.5} y={y + 1.5} width={w - 3} height={h - 3} rx="3" fill="currentColor" opacity=".35" stroke="currentColor" stroke-width="2" />;
      })}
    </svg>
  );
}

/** Resize a scene's widget list to a new layout, keeping the widgets already chosen. */
function relayout(scene: Scene, layout: string, slots: number, pool: string[]): Scene {
  const widgets = scene.widgets.slice(0, slots);
  while (widgets.length < slots) widgets.push(pool[widgets.length % pool.length]);
  return { layout, widgets };
}

/** Scenes of widgets rotated on the sign. Every edit is saved at once; the previews are the
 *  pictures the sign gets. */
export function Studio({ supported }: { supported: boolean }) {
  const [tick, setTick] = useState(0);
  const { data: polled, error } = usePoll<StageState>("/api/stage", 3000, tick);
  const [saved, setSaved] = useState(0);          // bumps when scenes change, so the previews reload
  const [minute, setMinute] = useState(0);        // previews show live data, so reload them now and then
  const [dwell, setDwell] = useState<string | null>(null);
  const act = useAction();
  useEffect(() => { const t = window.setInterval(() => setMinute((m) => m + 1), 30000); return () => window.clearInterval(t); }, []);
  const st = polled;

  if (!st) return <section class="card"><p class="muted">{error ? `Could not load: ${error}` : "Loading"}</p></section>;

  const save = (scenes: Scene[], dwell_s = st.dwell_s) =>
    act.run(async () => { await api("/api/stage", { scenes, dwell_s }); setSaved((n) => n + 1); setTick((t) => t + 1); });
  const edit = (i: number, scene: Scene) => save(st.scenes.map((s, j) => (j === i ? scene : s)));
  const move = (i: number, by: number) => {
    const to = i + by;
    if (to < 0 || to >= st.scenes.length) return;
    const next = st.scenes.slice();
    [next[i], next[to]] = [next[to], next[i]];
    return save(next);
  };
  const remove = (i: number) => save(st.scenes.filter((_, j) => j !== i));
  const add = () => save([...st.scenes, { layout: "full", widgets: ["clock"] }]);
  const showNow = (i: number) => act.run(async () => { await api(`/api/stage/start?scene=${i}`, {}); setTick((t) => t + 1); });
  const commitDwell = () => {
    if (dwell === null) return;
    const n = Math.round(Number(dwell));
    setDwell(null);
    if (Number.isFinite(n) && n >= st.min_dwell_s && n <= st.max_dwell_s && n !== st.dwell_s) save(st.scenes, n);
  };
  const dwellText = dwell ?? String(st.dwell_s);
  const dwellBad = dwell !== null && !(Number(dwell) >= st.min_dwell_s && Number(dwell) <= st.max_dwell_s);

  return (
    <>
      <section class="card">
        <div class="row" style="margin-top:0">
          <button class={st.running ? "toggle on" : "toggle"} role="switch" aria-checked={st.running}
            disabled={!supported || act.busy || (!st.running && st.scenes.length === 0)}
            onClick={() => act.run(async () => { await api(st.running ? "/api/stage/stop" : "/api/stage/start", {}); setTick((t) => t + 1); })}>
            Rotation {st.running ? "on" : "off"}
          </button>
          <label class="chk">Change scene every
            <input class="num" type="number" min={st.min_dwell_s} max={st.max_dwell_s} value={dwellText} aria-invalid={dwellBad}
              onInput={(e) => setDwell((e.target as HTMLInputElement).value)} onBlur={commitDwell}
              onKeyDown={(e) => e.key === "Enter" && commitDwell()} /> seconds</label>
        </div>
        <p class="muted small">
          {dwellBad ? <span class="err">Use {st.min_dwell_s} to {st.max_dwell_s} seconds.</span> :
            st.running ? `Showing scene ${(st.current ?? 0) + 1} of ${st.scenes.length}. The display keeps its last scene if the PC or this app stops.`
              : st.scenes.length ? "Rotation is off. Press a scene's Show now, or turn rotation on to start at scene 1."
                : "Add a scene to begin."}
        </p>
        {(st.error || act.err) && <p class="err" role="alert">{act.err ?? st.error}</p>}
      </section>

      <ol class="scenes" aria-label="Scenes">
        {st.scenes.map((scene, i) => {
          const sizes = st.layouts[scene.layout] ?? [];
          return (
            <li key={i} class={st.running && st.current === i ? "card scene on" : "card scene"}>
              <img class="preview thumbprev" width="128" height="128" alt={`Scene ${i + 1} as it is drawn on the display`}
                src={`/api/stage/preview.png?scene=${i}&scale=2&v=${saved}.${minute}`} />
              <div class="stack">
                <h2>Scene {i + 1}{st.running && st.current === i && <span class="muted small"> · on the display</span>}</h2>
                <div class="field"><span class="muted small">Layout</span>
                  <div class="row wrap" role="group" aria-label={`Layout of scene ${i + 1}`} style="margin-top:0">
                    {Object.keys(st.layouts).map((l) => (
                      <button key={l} class={l === scene.layout ? "chip layout on" : "chip layout"} title={LAYOUT_NAMES[l] ?? l}
                        aria-label={LAYOUT_NAMES[l] ?? l} aria-pressed={l === scene.layout} disabled={act.busy}
                        onClick={() => l !== scene.layout && edit(i, relayout(scene, l, st.layouts[l].length, st.widgets))}>
                        <Schematic sizes={st.layouts[l]} layout={l} />
                      </button>
                    ))}
                  </div></div>
                <div class="row wrap" style="margin-top:0">
                  {sizes.map((size, k) => (
                    <label key={k} class="field"><span class="muted small">{sizes.length > 1 ? `Slot ${k + 1}, ${size}` : `Widget, ${size}`}</span>
                      <select value={scene.widgets[k]} disabled={act.busy}
                        onChange={(e) => edit(i, { ...scene, widgets: scene.widgets.map((w, j) => (j === k ? (e.target as HTMLSelectElement).value : w)) })}>
                        {st.widgets.map((w) => <option key={w} value={w}>{WIDGET_NAMES[w] ?? w}</option>)}
                      </select></label>
                  ))}
                </div>
                <div class="row wrap" style="margin-top:0">
                  <button class="primary" disabled={!supported || act.busy} onClick={() => showNow(i)}>Show now</button>
                  <button disabled={act.busy || i === 0} aria-label={`Move scene ${i + 1} up`} onClick={() => move(i, -1)}>Move up</button>
                  <button disabled={act.busy || i === st.scenes.length - 1} aria-label={`Move scene ${i + 1} down`} onClick={() => move(i, 1)}>Move down</button>
                  <button class="ghost" disabled={act.busy} aria-label={`Delete scene ${i + 1}`} onClick={() => remove(i)}>Delete</button>
                </div>
              </div>
            </li>
          );
        })}
      </ol>
      <div class="row"><button disabled={act.busy || st.scenes.length >= st.max_scenes} onClick={add}>Add a scene</button>
        <span class="muted small">{st.scenes.length} of {st.max_scenes}</span></div>
    </>
  );
}
