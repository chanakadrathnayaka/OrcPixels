import { useState } from "preact/hooks";
import { api, useAction, usePoll } from "../api";
import { saveLook } from "../saveLook";

type Reading = { temp_c: number; feels_c: number; condition: string; text: string; name: string };
type WeatherState = { reading: Reading | null; running: boolean; error: string | null; location_set: boolean; source: string; conditions: string[]; looks?: { id: string; name: string }[]; look?: string };

const LOOKS: Record<string, string> = { sunny: "Sunny", cloudy: "Cloudy", rain: "Rain", snow: "Snow" };

/** Environment Canada weather drawn on the sign as one of four looping animations. The preview
 *  is the same picture the display gets; the look buttons only change the preview. */
export function Weather({ supported }: { supported: boolean }) {
  const [tick, setTick] = useState(0);
  const { data: polled } = usePoll<WeatherState>("/api/weather", 30000, tick);
  const [saved, setSaved] = useState<WeatherState | null>(null);
  const w = saved ?? polled;
  const [look, setLook] = useState<string | null>(null);
  const act = useAction();
  const r = w?.reading ?? null;
  const q = `/api/weather/preview.gif?scale=4${look ? `&condition=${look}` : ""}&t=${r ? `${r.temp_c}.${r.feels_c}.${r.condition}` : ""}.${w?.look ?? ""}`;
  return (
    <section class="card">
      <div class="split">
        <div class="previewbox">
          {r ? <img class="preview" width="256" height="256" alt="Preview of the weather on the display" src={q} />
             : <div class="preview empty muted">{w ? "No reading yet" : "Loading"}</div>}
        </div>
        <div class="stack">
          {r ? (
            <p class="readout"><b>{r.name}</b><br />
              <span class="big">{r.temp_c}°C</span> <span class="muted">feels like {r.feels_c}°C</span><br />
              <span class="muted small">{r.text || LOOKS[r.condition]}</span></p>
          ) : (
            <p class="muted">{w && !w.location_set ? "Set your home location in Settings to see the weather." : "Waiting for Environment Canada."}</p>
          )}
          {w && !w.location_set && <p class="warn">Set your home location in <a href="#settings">Settings</a>.</p>}
          {w?.error && <p class="err" role="alert">{w.error}</p>}
          {w?.looks && w.looks.length > 0 && (
            <fieldset>
              <legend class="small muted">Look</legend>
              {w.looks.map((l) => (
                <button key={l.id} class={w.look === l.id ? "thumb on" : "thumb"} aria-pressed={w.look === l.id} disabled={act.busy}
                  onClick={() => saveLook<WeatherState>(l.id, act.run, (id) => api<WeatherState>("/api/weather/look", { look: id }), (s) => { setSaved(s); setTick((t) => t + 1); })}>
                  <img width="64" height="64" loading="lazy" alt="" src={`/api/weather/preview.png?look=${l.id}&scale=1&t=${r ? `${r.temp_c}.${r.condition}` : ""}`} />
                  <span class="small">{l.name}</span>
                </button>
              ))}
            </fieldset>
          )}
          <div class="field"><span class="muted small">Preview weather</span>
            <div class="row wrap" role="group" aria-label="Preview weather">
              <button class={look === null ? "chip on" : "chip"} aria-pressed={look === null} onClick={() => setLook(null)}>Live</button>
              {(w?.conditions ?? Object.keys(LOOKS)).map((c) => (
                <button key={c} class={look === c ? "chip on" : "chip"} aria-pressed={look === c} onClick={() => setLook(c)}>{LOOKS[c] ?? c}</button>
              ))}
            </div></div>
          <div class="row">
            <button class="primary" disabled={!supported || act.busy || !w?.location_set}
              onClick={() => act.run(async () => { await api("/api/weather/show", {}); setTick((t) => t + 1); })}>Show on display</button>
            <button class="ghost" disabled={!supported || act.busy || !w?.running}
              onClick={() => act.run(async () => { await api("/api/weather/stop", {}); setTick((t) => t + 1); })}>Stop updating</button>
          </div>
          {w?.running && <p class="muted small">On the display. It changes by itself when the weather does.</p>}
          {act.err && <p class="err" role="alert">{act.err}</p>}
          <p class="muted small">Source: {w?.source ?? "Environment Canada"}.</p>
        </div>
      </div>
    </section>
  );
}
