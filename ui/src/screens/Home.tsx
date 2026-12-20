import { useEffect, useState } from "preact/hooks";
import { api, Dash, useAction, usePoll } from "../api";

type Screen = { key: string; title: string; category: string; selected: boolean; usable?: boolean; error?: string | null; setup_card?: string | null };
type LiveData = { live: { enabled: boolean; state: string; label: string }; screens: Screen[] };
type Sdr = { reachable: boolean; device_error: string | null; live: { enabled: boolean; state: string; label: string } };

/** Live frame of the display, refreshed every few seconds and whenever what is showing changes. */
function Preview({ dash }: { dash: Dash | null }) {
  const [tick, setTick] = useState(0);
  useEffect(() => { const t = window.setInterval(() => setTick((n) => n + 1), 4000); return () => clearInterval(t); }, []);
  const sig = `${dash?.now.kind}|${dash?.now.name}`;
  return (
    <img class="preview" width="256" height="256" alt="What the display is showing"
      src={`/api/device/frame.png?scale=4&t=${tick}&s=${encodeURIComponent(sig)}`}
      onError={(e) => ((e.target as HTMLImageElement).style.visibility = "hidden")}
      onLoad={(e) => ((e.target as HTMLImageElement).style.visibility = "visible")} />
  );
}

function NowShowing({ dash }: { dash: Dash | null }) {
  const now = dash?.now;
  return (
    <div class="card">
      <h2>Showing now</h2>
      <div class="split">
        <Preview dash={dash} />
        <div>
          <p class="big">{now?.name || (now?.kind && now.kind !== "unknown" ? now.kind : "Nothing sent yet")}</p>
          <p class="muted">{now?.detail || now?.kind || ""}</p>
          {now?.offline && <p class="warn">{now.offline}</p>}
          {dash?.live?.enabled && <p class="muted">Live: {dash.live.label} ({dash.live.state})</p>}
        </div>
      </div>
    </div>
  );
}

function Say({ supported }: { supported: boolean }) {
  const [text, setText] = useState("");
  const [color, setColor] = useState("#ffffff");
  const act = useAction();
  const send = () => act.run(() => api("/api/text", { text, color: color.slice(1), mode: "native", animation: 1, speed: 60 }));
  return (
    <div class="card">
      <h2>Text</h2>
      <div class="row">
        <input type="text" value={text} maxLength={255} placeholder="Type a message" aria-label="Message"
          onInput={(e) => setText((e.target as HTMLInputElement).value)}
          onKeyDown={(e) => { if (e.key === "Enter" && text && supported) send(); }} />
        <input type="color" value={color} aria-label="Text colour" onInput={(e) => setColor((e.target as HTMLInputElement).value)} />
        <button class="primary" disabled={!text || !supported || act.busy} onClick={send}>Show</button>
        <button class="ghost" disabled={!supported || act.busy} onClick={() => act.run(() => api("/api/clear", {}))}>Blank</button>
      </div>
      {act.err && <p class="err" role="alert">{act.err}</p>}
    </div>
  );
}

function Weather({ data, error, supported, onChange }: { data: LiveData | null; error: string | null; supported: boolean; onChange: () => void }) {
  const act = useAction();
  const wx = (data?.screens ?? []).filter((s) => s.category === "weather" || s.key.startsWith("wxw_")).slice(0, 4);
  const [t, setT] = useState(0);
  useEffect(() => { const i = window.setInterval(() => setT((n) => n + 1), 60000); return () => clearInterval(i); }, []);
  return (
    <div class="card">
      <h2>Weather</h2>
      <p class="muted">Uses your home location from Settings. The same screens run in Live.</p>
      {error && <p class="err" role="alert">{error}</p>}
      {wx.some((s) => /NotConfigured/i.test(s.error ?? "")) && (
        <p class="warn">Set your home location in <a href="#settings">Settings</a> to see weather.</p>
      )}
      {data && wx.length === 0 && <p class="muted">No weather screens are available.</p>}
      <div class="tiles">
        {wx.map((s) => (
          <figure key={s.key} class="tile">
            <img width="128" height="128" alt={s.title} src={`/api/livedata/screens/${s.key}/led.png?scale=2&t=${t}`} />
            <figcaption>{s.title}</figcaption>
            <button class="ghost" disabled={!supported || act.busy}
              onClick={() => act.run(async () => { await api("/api/livedata/live", { action: "start", screens: [s.key], rotate: false }); onChange(); })}>
              Show on display
            </button>
          </figure>
        ))}
      </div>
      {act.err && <p class="err" role="alert">{act.err}</p>}
    </div>
  );
}

function LiveCard({ data, supported, onChange }: { data: LiveData | null; supported: boolean; onChange: () => void }) {
  const act = useAction();
  const [pick, setPick] = useState<Set<string>>(new Set());
  const [rotateS, setRotateS] = useState(20);
  useEffect(() => { if (data) setPick(new Set(data.screens.filter((s) => s.selected).map((s) => s.key))); }, [data === null]);
  const on = !!data?.live.enabled;
  const cats = new Map<string, Screen[]>();
  (data?.screens ?? []).forEach((s) => cats.set(s.category, [...(cats.get(s.category) ?? []), s]));
  const toggle = (k: string) => setPick((p) => { const n = new Set(p); n.has(k) ? n.delete(k) : n.add(k); return n; });
  return (
    <div class="card">
      <h2>Live</h2>
      <div class="row">
        <button class={on ? "ghost" : "primary"} disabled={!supported || act.busy || (!on && pick.size === 0)}
          onClick={() => act.run(async () => {
            await api("/api/livedata/live", on ? { action: "stop" } : { action: "start", screens: [...pick], rotate: pick.size > 1, rotate_s: rotateS });
            onChange();
          })}>{on ? "Stop Live" : "Start Live"}</button>
        <span class="muted">{data ? (data.live.label === data.live.state ? data.live.label : `${data.live.label} (${data.live.state})`) : "Loading"}</span>
        {pick.size > 1 && (
          <label class="chk">rotate every <input class="num" type="number" min="5" max="3600" value={rotateS}
            onInput={(e) => setRotateS(+(e.target as HTMLInputElement).value)} /> s</label>
        )}
      </div>
      {act.err && <p class="err" role="alert">{act.err}</p>}
      <details>
        <summary>Choose screens ({pick.size} selected)</summary>
        {[...cats.entries()].map(([c, list]) => (
          <fieldset key={c}>
            <legend>{c}</legend>
            {list.map((s) => (
              <label key={s.key} class="chk"><input type="checkbox" checked={pick.has(s.key)} onChange={() => toggle(s.key)} /> {s.title}</label>
            ))}
          </fieldset>
        ))}
      </details>
    </div>
  );
}

function OrcSdr({ supported }: { supported: boolean }) {
  const [rev, setRev] = useState(0);
  const { data, error } = usePoll<Sdr>("/api/orcsdr/status", 4000, rev);
  const act = useAction();
  const on = !!data?.live.enabled;
  return (
    <div class="card">
      <h2>OrcSDR</h2>
      <div class="row">
        <button class={on ? "ghost" : "primary"} disabled={!supported || act.busy}
          onClick={() => act.run(async () => { await api("/api/orcsdr/live", { action: on ? "stop" : "start" }); setRev((n) => n + 1); })}>
          {on ? "Stop OrcSDR Live" : "Start OrcSDR Live"}
        </button>
        <span class="muted">{error ? error : data ? (data.reachable ? "Device reachable" : data.device_error || "Device not reachable") : "Checking"}</span>
      </div>
      {act.err && <p class="err" role="alert">{act.err}</p>}
    </div>
  );
}

export function Home({ dash, supported }: { dash: Dash | null; supported: boolean }) {
  const [rev, setRev] = useState(0);
  const { data, error } = usePoll<LiveData>("/api/livedata/screens", 15000, rev);
  const bump = () => setRev((n) => n + 1);
  return (
    <div class="grid">
      <NowShowing dash={dash} />
      <Say supported={supported} />
      <Weather data={data} error={error} supported={supported} onChange={bump} />
      <LiveCard data={data} supported={supported} onChange={bump} />
      <OrcSdr supported={supported} />
    </div>
  );
}
