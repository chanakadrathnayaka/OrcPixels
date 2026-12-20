import { useState } from "preact/hooks";
import { api, useAction, usePoll } from "../api";

type CalendarState = { running: boolean; error: string | null };

/** A plain calendar of days: the month with today boxed, drawn on the sign. It reads no
 *  calendar account and shows no appointments. */
export function Calendar({ supported }: { supported: boolean }) {
  const [tick, setTick] = useState(0);
  const { data: c } = usePoll<CalendarState>("/api/calendar", 30000, tick);
  const act = useAction();
  const q = `/api/calendar/preview.png?scale=4&t=${new Date().toDateString()}`;
  const refresh = () => setTick((t) => t + 1);
  return (
    <section class="card">
      <div class="split">
        <div class="previewbox">
          <img class="preview" width="256" height="256" alt="Preview of the calendar on the display" src={q} />
        </div>
        <div class="stack">
          <p class="muted">This month, with today boxed. It does not show appointments or events.</p>
          {c?.error && <p class="err" role="alert">{c.error}</p>}
          <div class="row">
            <button class="primary" disabled={!supported || act.busy}
              onClick={() => act.run(async () => { await api("/api/calendar/show", {}); refresh(); })}>Show on display</button>
            <button class="ghost" disabled={!supported || act.busy || !c?.running}
              onClick={() => act.run(async () => { await api("/api/calendar/stop", {}); refresh(); })}>Stop updating</button>
          </div>
          {c?.running && <p class="muted small">On the display. It changes when the date does.</p>}
          {act.err && <p class="err" role="alert">{act.err}</p>}
        </div>
      </div>
    </section>
  );
}
