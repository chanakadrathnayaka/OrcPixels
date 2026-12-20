import { useState } from "preact/hooks";
import { api, useAction, usePoll } from "../api";

type Next = { line: string; title: string; start: number; allday: boolean };
type CalendarState = {
  configured: boolean; host: string; ready: boolean; next: Next[]; running: boolean;
  error: string | null; refresh_minutes: number; updated: number | null;
};

/** Month grid and the next two events from one calendar link (ICS), drawn on the sign. The link
 *  is a secret, so the server never sends it back: the box stays empty once saved. */
export function Calendar({ supported }: { supported: boolean }) {
  const [tick, setTick] = useState(0);
  const { data: c } = usePoll<CalendarState>("/api/calendar", 30000, tick);
  const [link, setLink] = useState("");
  const save = useAction();
  const act = useAction();
  const q = `/api/calendar/preview.png?scale=4&t=${c?.updated ?? 0}.${new Date().toDateString()}`;
  const refresh = () => setTick((t) => t + 1);
  return (
    <section class="card">
      <div class="split">
        <div class="previewbox">
          {c?.ready ? <img class="preview" width="256" height="256" alt="Preview of the calendar on the display" src={q} />
            : <div class="preview empty muted">{c ? (c.configured ? "Reading your calendar" : "No calendar link yet") : "Loading"}</div>}
        </div>
        <div class="stack">
          <form class="field" onSubmit={(e) => { e.preventDefault(); save.run(async () => { await api("/api/calendar/source", { url: link }); setLink(""); refresh(); }); }}>
            <label for="ics-link" class="muted small">{c?.configured ? `Calendar link saved (${c.host}). Paste a new one to replace it.` : "Calendar link (ICS)"}</label>
            <div class="row">
              <input id="ics-link" type="text" inputMode="url" autocomplete="off" spellcheck={false} placeholder="https://… or webcal://…"
                value={link} onInput={(e) => setLink((e.target as HTMLInputElement).value)} />
              <button class="primary" disabled={save.busy || !link.trim()}>Save link</button>
              {c?.configured && <button type="button" class="ghost" disabled={save.busy}
                onClick={() => save.run(async () => { await api("/api/calendar/source", { url: "" }); refresh(); })}>Remove</button>}
            </div>
            {save.err && <p class="err" role="alert">{save.err}</p>}
          </form>
          {c?.next && c.next.length > 0 && (
            <ul class="readout muted" aria-label="Next events">{c.next.map((n, i) => <li key={i}>{n.title}</li>)}</ul>
          )}
          {c?.ready && c.next.length === 0 && <p class="muted">No upcoming events.</p>}
          {c?.error && c.configured && <p class="err" role="alert">{c.error}</p>}
          <div class="row">
            <button class="primary" disabled={!supported || act.busy || !c?.configured}
              onClick={() => act.run(async () => { await api("/api/calendar/show", {}); refresh(); })}>Show on display</button>
            <button class="ghost" disabled={!supported || act.busy || !c?.running}
              onClick={() => act.run(async () => { await api("/api/calendar/stop", {}); refresh(); })}>Stop updating</button>
          </div>
          {c?.running && <p class="muted small">On the display. It checks your calendar every {c.refresh_minutes} minutes.</p>}
          {act.err && <p class="err" role="alert">{act.err}</p>}
          <details class="small muted"><summary>Where to find the link</summary>
            <p>Google: Settings, your calendar, Integrate calendar, Secret address in iCal format.<br />
              Outlook: Settings, Calendar, Shared calendars, Publish a calendar, copy the ICS link.<br />
              Apple: Calendar, right-click a calendar, Share Calendar, Public Calendar, copy the link.<br />
              Anyone with the link can read the calendar, so keep it private.</p>
          </details>
        </div>
      </div>
    </section>
  );
}
