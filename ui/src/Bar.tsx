import { useEffect, useState } from "preact/hooks";
import { api, Dash, Status, useAction } from "./api";
import { Icon } from "./icons";

/** The bottom bar: power, brightness and connection, visible on every screen. */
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
    <footer class="dock" aria-label="Display controls">
      {(act.err || dash?.last_error) && <div class="barerr" role="alert">{act.err || dash?.last_error}</div>}
      <div class="dockrow">
        <button class={power ? "power on" : "power"} aria-pressed={!!power} aria-label={power === false ? "Power: off" : power ? "Power: on" : "Power"}
          disabled={act.busy || !connected}
          onClick={() => act.run(async () => { await api("/api/power", { on: !power }); await refresh(); })}>
          <Icon name="power" />
        </button>
        <label class="bright">
          <Icon name="sun" />
          <input type="range" min="0" max="100" value={level} disabled={!connected} aria-label="Brightness"
            onInput={(e) => { setDragging(true); setLevel(+(e.target as HTMLInputElement).value); }}
            onChange={(e) => act.run(async () => {
              await api("/api/brightness", { level: +(e.target as HTMLInputElement).value });
              setDragging(false); refresh();
            }).finally(() => setDragging(false))} />
          <output>{level}%</output>
        </label>
        <button class="pill" role="status" disabled={act.busy || !!offline}
          title={connected ? "Disconnect" : "Connect"} aria-label={`${state}${dash?.name ? ` · ${dash.name}` : ""}. ${connected ? "Disconnect" : "Connect"}`}
          onClick={() => act.run(async () => { await api(connected ? "/api/disconnect" : "/api/connect", {}); refresh(); })}>
          <span class={"dot " + (connected ? "ok" : offline ? "bad" : "idle")} aria-hidden="true" />
          <span>{connected ? "Sign" : offline ? "Offline" : "Connect"}</span>
        </button>
      </div>
    </footer>
  );
}
