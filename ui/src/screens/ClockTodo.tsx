import { useState } from "preact/hooks";
import { api, useAction } from "../api";
import { ClockFace } from "./ClockFace";

const STYLES = ["Style 0", "Style 1", "Style 2", "Style 3", "Style 4", "Style 5", "Style 6", "Style 7", "Style 8"];

/** Clock and to-do screen. The device clock lives here today; drawn faces and the to-do
 *  list arrive as their own cards on this screen. */
export function ClockTodo({ supported }: { supported: boolean }) {
  const [style, setStyle] = useState(1);
  const [h24, setH24] = useState(true);
  const [date, setDate] = useState(true);
  const act = useAction();
  return (
    <section class="grid">
      <ClockFace supported={supported} />
      <div class="card">
        <h2>Device clock</h2>
        <p class="muted">The display draws its own clock, so nothing is sent while it runs.</p>
        <div class="row wrap">
          {STYLES.map((s, i) => (
            <button key={i} class={style === i ? "chip on" : "chip"} onClick={() => setStyle(i)}>{s}</button>
          ))}
        </div>
        <div class="row">
          <label class="chk"><input type="checkbox" checked={h24} onChange={(e) => setH24((e.target as HTMLInputElement).checked)} /> 24-hour</label>
          <label class="chk"><input type="checkbox" checked={date} onChange={(e) => setDate((e.target as HTMLInputElement).checked)} /> Show date</label>
        </div>
        <div class="row">
          <button class="primary" disabled={!supported || act.busy}
            onClick={() => act.run(() => api("/api/clock", { style, format_24: h24, show_date: date }))}>Show clock</button>
          {act.err && <span class="err" role="alert">{act.err}</span>}
        </div>
      </div>
    </section>
  );
}
