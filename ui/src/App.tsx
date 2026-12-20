import { useEffect, useState } from "preact/hooks";
import { Dash, usePoll } from "./api";
import { Bar } from "./Bar";
import { Home } from "./screens/Home";
import { Menu, MENU_PAGES, MenuPage } from "./screens/Menu";
import { Settings } from "./screens/Settings";
import { Icon } from "./icons";

const TABS = [
  { id: "home", label: "Home", icon: "home" },
  { id: "menu", label: "Menu", icon: "grid" },
  { id: "settings", label: "Settings", icon: "sliders" },
] as const;
type Tab = (typeof TABS)[number]["id"];

/** The hash holds the tab, and for the Menu the page opened from it: #menu/text. */
export function parseHash(hash: string): { tab: Tab; page: MenuPage | null } {
  const [t, p] = hash.replace(/^#/, "").split("/");
  const tab = (TABS.find((x) => x.id === t)?.id ?? "home") as Tab;
  const page = tab === "menu" ? (MENU_PAGES.find((x) => x.id === p)?.id ?? null) : null;
  return { tab, page };
}

export function App() {
  const [loc, setLoc] = useState(parseHash(location.hash));
  useEffect(() => {
    const on = () => setLoc(parseHash(location.hash));
    window.addEventListener("hashchange", on);
    return () => window.removeEventListener("hashchange", on);
  }, []);
  const { data: dash, error } = usePoll<Dash>("/api/dash", 1500);
  const go = (hash: string) => { location.hash = hash; };
  const supported = !dash || (dash.display.width === 64 && dash.display.height === 64);
  const title = loc.page ? MENU_PAGES.find((p) => p.id === loc.page)!.title : TABS.find((t) => t.id === loc.tab)!.label;

  return (
    <div class="shell">
      <aside class="rail">
        <div class="brand"><img src="/logo.png" alt="" width="28" height="28" /><b>OrcPixels</b></div>
        <nav class="tabs" aria-label="Screens">
          {TABS.map((t) => (
            <button key={t.id} class={loc.tab === t.id ? "tab on" : "tab"} aria-current={loc.tab === t.id ? "page" : undefined}
              onClick={() => go(t.id)}>
              <Icon name={t.icon} /><span>{t.label}</span>
            </button>
          ))}
        </nav>
      </aside>
      <div class="content">
        <header class="top">
          <img class="logo-sm" src="/logo.png" alt="" width="28" height="28" />
          {loc.page && <button class="back" aria-label="Back to Menu" onClick={() => go("menu")}><Icon name="back" /></button>}
          <h1>{title}</h1>
        </header>
        <main>
          {!supported && dash && (
            <div class="notice" role="alert">
              This display is {dash.display.width}x{dash.display.height}. OrcPixels now supports 64x64 displays only,
              so sending content is turned off. Pick a 64x64 display in Settings.
            </div>
          )}
          {loc.tab === "home" && <Home dash={dash} supported={supported} />}
          {loc.tab === "menu" && <Menu page={loc.page} dash={dash} supported={supported} />}
          {loc.tab === "settings" && <Settings dash={dash} />}
        </main>
      </div>
      <Bar dash={dash} offline={error} />
    </div>
  );
}
