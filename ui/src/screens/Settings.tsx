import { useEffect, useState } from "preact/hooks";
import { api, Dash, useAction, usePoll } from "../api";

type Upd = { current: string; mode: string; enabled: boolean; channel: string; checked: string | null; error: string | null;
  available: boolean; latest: { version: string } | null; notice?: string; can_install: boolean; releases_page: string };
type Disp = { id: string; label: string; name: string; width: number; height: number; connected: boolean; selected: boolean; address: string };
type Field = { key: string; label: string; value: string | number; default: string | number };
type Conn = { source: string; port: string; baud: string; url: string; home_grid: string; ports: { device: string; description?: string }[]; bauds: number[]; sources: [string, string][] };

function Updates() {
  const [u, setU] = useState<Upd | null>(null);
  const act = useAction();
  useEffect(() => { api<Upd>("/api/update").then(setU).catch(() => {}); }, []);
  const setCfg = (patch: object) => act.run(async () => setU(await api<Upd>("/api/update/settings", patch)));
  return (
    <div class="card">
      <h2>Updates</h2>
      {u ? (
        <>
          <p>Version {u.current}{u.available && u.latest ? `, ${u.latest.version} is available` : ", up to date"}.</p>
          {u.checked && <p class="muted small">Last checked {u.checked}</p>}
          {u.notice && <p class="muted">{u.notice}</p>}
          {u.error && <p class="err">{u.error}</p>}
          <div class="row wrap">
            <label class="chk"><input type="checkbox" checked={u.enabled} onChange={(e) => setCfg({ update_check: (e.target as HTMLInputElement).checked })} /> Check for updates</label>
            <select aria-label="Update channel" value={u.channel} onChange={(e) => setCfg({ update_channel: (e.target as HTMLSelectElement).value })}>
              <option value="stable">Stable</option><option value="beta">Beta</option>
            </select>
            <button class="ghost" disabled={act.busy} onClick={() => act.run(async () => setU(await api<Upd>("/api/update/check", {})))}>Check now</button>
            {u.can_install && (
              <button class="primary" disabled={act.busy}
                onClick={() => { if (confirm(`Install OrcPixels ${u.latest?.version} now? It restarts after the update.`)) act.run(() => api("/api/update/install", {})); }}>Update now</button>
            )}
          </div>
          <p class="muted small">Updates install only when you press Update now. <a href={u.releases_page} target="_blank" rel="noopener">Releases</a></p>
        </>
      ) : <p class="muted">Loading</p>}
      {act.err && <p class="err" role="alert">{act.err}</p>}
    </div>
  );
}

function Displays({ dash }: { dash: Dash | null }) {
  const [rev, setRev] = useState(0);
  const { data } = usePoll<{ displays: Disp[] }>("/api/displays", 5000, rev);
  const [found, setFound] = useState<{ name: string; address: string; known_as: string | null }[] | null>(null);
  const act = useAction();
  const [rot, setRot] = useState(false);
  useEffect(() => { if (dash) setRot(!!dash.rotate_180); }, [dash?.rotate_180]);
  return (
    <div class="card">
      <h2>Display</h2>
      <p class="muted">OrcPixels supports 64x64 displays only.</p>
      <ul class="list">
        {(data?.displays ?? []).map((d) => (
          <li key={d.id}>
            <span class={"dot " + (d.connected ? "ok" : "idle")} aria-hidden="true" />
            <span>{d.label || d.id} <span class="muted">{d.width}x{d.height}{d.width === 64 && d.height === 64 ? "" : " (not supported)"}</span></span>
            <button class="ghost" disabled={d.selected || act.busy}
              onClick={() => act.run(async () => { await api("/api/displays/select", { id: d.id }); location.reload(); })}>{d.selected ? "In use" : "Use"}</button>
          </li>
        ))}
      </ul>
      <div class="row wrap">
        <button class="ghost" disabled={act.busy} onClick={() => act.run(async () => setFound((await api<any>("/api/displays/scan", {})).found))}>Scan for displays</button>
        <label class="chk"><input type="checkbox" checked={rot} onChange={(e) => { const v = (e.target as HTMLInputElement).checked; setRot(v); act.run(() => api("/api/settings", { rotate_180: v })); }} /> Rotate 180 degrees</label>
      </div>
      {found && (found.length === 0 ? <p class="muted">No displays found.</p> : (
        <ul class="list">
          {found.map((f) => (
            <li key={f.address}><span>{f.name} <span class="muted mono">{f.address}</span></span>
              {f.known_as ? <span class="muted">Added</span> : (
                <button class="ghost" onClick={() => act.run(async () => { await api("/api/displays/add", { label: "64x64 matrix", name: f.name, address: f.address, width: 64, height: 64 }); setFound(null); setRev((n) => n + 1); })}>Add 64x64</button>
              )}
            </li>
          ))}
        </ul>
      ))}
      {act.err && <p class="err" role="alert">{act.err}</p>}
    </div>
  );
}

function Location() {
  const [fields, setFields] = useState<Field[]>([]);
  const [vals, setVals] = useState<Record<string, string>>({});
  const [msg, setMsg] = useState("");
  const act = useAction();
  const KEYS = ["home_lat", "home_lon", "home_label", "timezone"];
  useEffect(() => {
    api<{ fields: Field[] }>("/api/livedata/feed-config").then((r) => {
      const f = r.fields.filter((x) => KEYS.includes(x.key));
      setFields(f); setVals(Object.fromEntries(f.map((x) => [x.key, String(x.value ?? "")])));
    }).catch(() => {});
  }, []);
  return (
    <div class="card">
      <h2>Home location</h2>
      <p class="muted">Weather and local screens use this place.</p>
      <div class="form">
        {fields.map((f) => (
          <label key={f.key}><span>{f.label}</span>
            <input type="text" value={vals[f.key] ?? ""} placeholder={String(f.default)} onInput={(e) => setVals({ ...vals, [f.key]: (e.target as HTMLInputElement).value })} />
          </label>
        ))}
      </div>
      <div class="row">
        <button class="primary" disabled={act.busy} onClick={() => act.run(async () => { await api("/api/livedata/feed-config", { values: vals }); setMsg("Saved"); })}>Save</button>
        <span class="muted">{msg}</span>
        {act.err && <span class="err" role="alert">{act.err}</span>}
      </div>
    </div>
  );
}

function OrcSdrConn() {
  const [c, setC] = useState<Conn | null>(null);
  const [f, setF] = useState({ source: "auto", port: "", baud: "115200", url: "", grid: "" });
  const [out, setOut] = useState("");
  const act = useAction();
  const load = () => api<Conn>("/api/livedata/orcsdr").then((r) => { setC(r); setF({ source: r.source, port: r.port || "", baud: String(r.baud), url: r.url || "", grid: r.home_grid || "" }); }).catch(() => {});
  useEffect(() => { load(); }, []);
  const fixUrl = (u: string) => (u && !/^https?:\/\//i.test(u) ? "http://" + u : u);
  return (
    <div class="card">
      <h2>OrcSDR connection</h2>
      <p class="muted">Where the FT8 screens read decodes from. Auto tries the network, then USB.</p>
      {c && (
        <div class="form">
          <label><span>Source</span><select value={f.source} onChange={(e) => setF({ ...f, source: (e.target as HTMLSelectElement).value })}>
            {c.sources.map(([v, l]) => <option key={v} value={v}>{l}</option>)}</select></label>
          {(f.source === "serial" || f.source === "auto") && (
            <label><span>USB port</span><select value={f.port} onChange={(e) => setF({ ...f, port: (e.target as HTMLSelectElement).value })}>
              <option value="">Automatic</option>{c.ports.map((p) => <option key={p.device} value={p.device}>{p.device} {p.description ?? ""}</option>)}</select></label>
          )}
          {(f.source === "http" || f.source === "auto") && (
            <label><span>Address</span><input type="text" value={f.url} placeholder="http://orcsdr.local" onInput={(e) => setF({ ...f, url: (e.target as HTMLInputElement).value })} /></label>
          )}
          <label><span>Home grid</span><input type="text" value={f.grid} size={8} placeholder="CN85" onInput={(e) => setF({ ...f, grid: (e.target as HTMLInputElement).value })} /></label>
        </div>
      )}
      <div class="row">
        <button class="primary" disabled={act.busy || !c} onClick={() => act.run(async () => {
          if (f.url) await api("/api/orcsdr/config", { url: fixUrl(f.url.trim()) });
          await api("/api/livedata/feed-config", { values: { livedata_ft8_source: f.source, livedata_ft8_port: f.port, livedata_ft8_baud: f.baud, livedata_ft8_url: "", livedata_ft8_home_grid: f.grid.trim() } });
          setOut("Saved"); load();
        })}>Save</button>
        <button class="ghost" disabled={act.busy || !c} onClick={() => act.run(async () => {
          const r = await api<any>("/api/livedata/orcsdr/test", { source: f.source, port: f.port, baud: f.baud, url: fixUrl(f.url.trim()) });
          setOut((r.ok ? "Connected: " : "Failed: ") + r.message);
        })}>Test connection</button>
        <span class="muted">{out}</span>
      </div>
      {act.err && <p class="err" role="alert">{act.err}</p>}
    </div>
  );
}

function Link({ dash }: { dash: Dash | null }) {
  const [s, setS] = useState({ sign_stuck_timeout_s: 30, sign_idle_action: "play", ble_radio_reset: "off" });
  const [msg, setMsg] = useState("");
  const act = useAction();
  useEffect(() => {
    api<any>("/api/settings").then((r) => setS({
      sign_stuck_timeout_s: r.sign_stuck_timeout_s ?? 30, sign_idle_action: r.sign_idle_action ?? "play", ble_radio_reset: r.ble_radio_reset ?? "off" })).catch(() => {});
  }, []);
  return (
    <div class="card">
      <h2>Connection</h2>
      <div class="form">
        <label><span>If no content is received for (s)</span><input type="number" min="5" max="600" value={s.sign_stuck_timeout_s} onInput={(e) => setS({ ...s, sign_stuck_timeout_s: +(e.target as HTMLInputElement).value })} /></label>
        <label><span>Then</span><select value={s.sign_idle_action} onChange={(e) => setS({ ...s, sign_idle_action: (e.target as HTMLSelectElement).value })}>
          <option value="play">Play saved playlist</option><option value="disconnect">Disconnect</option></select></label>
        <label><span>Stuck Bluetooth link</span><select value={s.ble_radio_reset} onChange={(e) => setS({ ...s, ble_radio_reset: (e.target as HTMLSelectElement).value })}>
          <option value="off">Offer a Reset Bluetooth button</option><option value="auto">Reset automatically</option></select></label>
      </div>
      <div class="row wrap">
        <button class="primary" disabled={act.busy} onClick={() => act.run(async () => { await api("/api/settings", s); setMsg("Saved"); })}>Save</button>
        <button class="ghost" disabled={act.busy} onClick={() => act.run(() => api("/api/ble/reset-radio", {}))}>Reset Bluetooth</button>
        <span class="muted">{msg}</span>
      </div>
      {dash?.last_error && <p class="err">{dash.last_error}</p>}
      {act.err && <p class="err" role="alert">{act.err}</p>}
    </div>
  );
}

type Sched = { enabled: boolean; day_level: number; night_level: number; day_start: string; night_start: string; weekends: boolean };

function Schedule() {
  const [s, setS] = useState<Sched | null>(null);
  const [msg, setMsg] = useState("");
  const act = useAction();
  useEffect(() => { api<Sched>("/api/brightness-schedule").then(setS).catch(() => {}); }, []);
  if (!s) return <div class="card"><h2>Brightness schedule</h2><p class="muted">Loading</p></div>;
  const set = (patch: Partial<Sched>) => { setS({ ...s, ...patch }); setMsg(""); };
  const num = (e: Event) => Math.max(0, Math.min(100, +(e.target as HTMLInputElement).value || 0));
  return (
    <div class="card">
      <h2>Brightness schedule</h2>
      <p class="muted">Dims the display at night and brightens it by day, at your local time, while OrcPixels is running.</p>
      <label class="chk"><input type="checkbox" checked={s.enabled} onChange={(e) => set({ enabled: (e.target as HTMLInputElement).checked })} /> Use a schedule</label>
      <div class="form">
        <label><span>Day starts</span><input type="time" value={s.day_start} onInput={(e) => set({ day_start: (e.target as HTMLInputElement).value })} /></label>
        <label><span>Day brightness (%)</span><input type="number" min="0" max="100" value={s.day_level} onInput={(e) => set({ day_level: num(e) })} /></label>
        <label><span>Night starts</span><input type="time" value={s.night_start} onInput={(e) => set({ night_start: (e.target as HTMLInputElement).value })} /></label>
        <label><span>Night brightness (%)</span><input type="number" min="0" max="100" value={s.night_level} onInput={(e) => set({ night_level: num(e) })} /></label>
      </div>
      <label class="chk"><input type="checkbox" checked={s.weekends} onChange={(e) => set({ weekends: (e.target as HTMLInputElement).checked })} /> Also on weekends</label>
      <p class="muted small">A brightness change you make by hand stays until the next day or night start.</p>
      <div class="row">
        <button class="primary" disabled={act.busy || !s.day_start || !s.night_start}
          onClick={() => act.run(async () => { setS(await api<Sched>("/api/brightness-schedule", s)); setMsg("Saved"); })}>Save</button>
        <span class="muted">{msg}</span>
        {act.err && <span class="err" role="alert">{act.err}</span>}
      </div>
    </div>
  );
}

export function Settings({ dash }: { dash: Dash | null }) {
  return (
    <div class="grid">
      <Displays dash={dash} />
      <Schedule />
      <Location />
      <OrcSdrConn />
      <Link dash={dash} />
      <Updates />
    </div>
  );
}
