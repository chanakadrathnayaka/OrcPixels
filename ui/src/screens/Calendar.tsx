import { useEffect, useState } from "preact/hooks";
import { api, useAction, usePoll } from "../api";
import { saveLook } from "../saveLook";

type CalendarState = { running: boolean; error: string | null; looks?: { id: string; name: string }[]; look?: string };

/** A calendar drawn on the sign: the month grid with today boxed, or the Moon page. It reads no
 *  calendar account and shows no appointments. */
export function Calendar({ supported }: { supported: boolean }) {
  const [tick, setTick] = useState(0);
  const { data: polled } = usePoll<CalendarState>("/api/calendar", 30000, tick);
  const [saved, setSaved] = useState<CalendarState | null>(null);
  useEffect(() => setSaved(null), [polled]);        // the next poll is as new as the saved answer
  const c = saved ?? polled;
  const act = useAction();
  const day = new Date().toDateString();
  const q = `/api/calendar/preview.png?scale=4&t=${day}.${c?.look ?? ""}`;
  const refresh = () => setTick((t) => t + 1);
  return (
    <section class="card">
      <div class="split">
        <div class="previewbox">
          <img class="preview" width="256" height="256" alt="Preview of the calendar on the display" src={q} />
        </div>
        <div class="stack">
          <p class="muted">{c?.look && c.look !== "classic" ? "The moon's phase on a tear-off page for today's date." : "This month, with today boxed."} It does not show appointments or events.</p>
          {c?.looks && c.looks.length > 1 && (
            <fieldset>
              <legend class="small muted">Look</legend>
              {c.looks.map((l) => (
                <button key={l.id} class={c.look === l.id ? "thumb on" : "thumb"} aria-pressed={c.look === l.id} disabled={act.busy}
                  onClick={() => saveLook<CalendarState>(l.id, act.run, (id) => api<CalendarState>("/api/calendar/look", { look: id }), (st) => { setSaved(st); refresh(); })}>
                  <img width="64" height="64" loading="lazy" alt="" src={`/api/calendar/preview.png?look=${l.id}&scale=1&t=${day}`} />
                  <span class="small">{l.name}</span>
                </button>
              ))}
            </fieldset>
          )}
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
