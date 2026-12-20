import { useEffect, useState } from "preact/hooks";
import { api, Dash, Status, useAction } from "./api";

/** Always-visible controls: power, brightness, connection. */
export function Bar({ dash, offline }: { dash: Dash | null; offline: string | null }) {
  const [st, setSt] = useState<Status | null>(null);
  const [level, setLevel] = useState(60);
  const [dragging, setDragging] = useState(false);
  const act = useAction();

  const refresh = () => api<Status>("/api/status").then(setSt).catch(() => {});
  useEffect(() => { refresh(); }, [dash?.connected]);
  useEffect(() => {
    if (st?.brightness != null && !dragging) setLevel(st.brightness);
  }, [st?.brightness, dragging]);

  const connected = !!dash?.connected;
  const state = offline ? "Server unreachable" : !dash ? "Connecting to OrcPixels" : connected ? "Connected" : "Not connected";
  const power = st?.power;

  return (
    <header class="bar">
      <div class="brand"><img src="/logo.png" alt="" width="24" height="24" /><b>OrcPixels</b></div>
      <div class="conn" role="status">
        <span class={"dot " + (connected ? "ok" : offline ? "bad" : "idle")} aria-hidden="true" />
        <span>{state}{dash?.name ? ` · ${dash.name}` : ""}</span>
        <button class="ghost" disabled={act.busy || !!offline}
          onClick={() => act.run(async () => { await api(connected ? "/api/disconnect" : "/api/connect", {}); refresh(); })}>
          {connected ? "Disconnect" : "Connect"}
        </button>
      </div>
      <div class="power">
        <button class={power ? "toggle on" : "toggle"} aria-pressed={!!power} disabled={act.busy || !connected}
          onClick={() => act.run(async () => { await api("/api/power", { on: !power }); await refresh(); })}>
          {power === false ? "Power: off" : power ? "Power: on" : "Power"}
        </button>
      </div>
      <label class="bright">
        <span>Brightness</span>
        <input type="range" min="0" max="100" value={level} disabled={!connected} aria-label="Brightness"
          onInput={(e) => { setDragging(true); setLevel(+(e.target as HTMLInputElement).value); }}
          onChange={(e) => act.run(async () => {
            await api("/api/brightness", { level: +(e.target as HTMLInputElement).value });
            setDragging(false); refresh();
          }).finally(() => setDragging(false))} />
        <output>{level}</output>
      </label>
      {(act.err || dash?.last_error) && <div class="barerr" role="alert">{act.err || dash?.last_error}</div>}
    </header>
  );
}
