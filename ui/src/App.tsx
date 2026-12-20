import { useEffect, useState } from "preact/hooks";
import { Dash, usePoll } from "./api";
import { Bar } from "./Bar";
import { Home } from "./screens/Home";
import { ClockTodo } from "./screens/ClockTodo";
import { Settings } from "./screens/Settings";

const TABS = [
  { id: "home", label: "Home" },
  { id: "clock", label: "Clock and to-do" },
  { id: "settings", label: "Settings" },
] as const;
type Tab = (typeof TABS)[number]["id"];

function initialTab(): Tab {
  const h = location.hash.slice(1);
  return (TABS.find((t) => t.id === h)?.id ?? "home") as Tab;
}

export function App() {
  const [tab, setTab] = useState<Tab>(initialTab());
  useEffect(() => {
    const on = () => setTab(initialTab());
    window.addEventListener("hashchange", on);
    return () => window.removeEventListener("hashchange", on);
  }, []);
  const { data: dash, error } = usePoll<Dash>("/api/dash", 1500);
  const go = (t: Tab) => { setTab(t); history.replaceState(null, "", "#" + t); };
  const supported = !dash || (dash.display.width === 64 && dash.display.height === 64);

  return (
    <div class="shell">
      <Bar dash={dash} offline={error} />
      <nav class="tabs" aria-label="Screens">
        {TABS.map((t) => (
          <button key={t.id} class={tab === t.id ? "tab on" : "tab"} aria-current={tab === t.id ? "page" : undefined}
            onClick={() => go(t.id)}>{t.label}</button>
        ))}
      </nav>
      <main>
        {!supported && dash && (
          <div class="notice" role="alert">
            This display is {dash.display.width}x{dash.display.height}. OrcPixels now supports 64x64 displays only,
            so sending content is turned off. Pick a 64x64 display in Settings.
          </div>
        )}
        {tab === "home" && <Home dash={dash} supported={supported} />}
        {tab === "clock" && <ClockTodo supported={supported} />}
        {tab === "settings" && <Settings dash={dash} />}
      </main>
    </div>
  );
}
