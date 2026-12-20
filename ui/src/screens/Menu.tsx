import { useEffect, useState } from "preact/hooks";
import { api, Dash, useAction } from "../api";
import { Icon } from "../icons";
import { ClockTodo } from "./ClockTodo";
import { Library } from "./Library";
import { TextStyle } from "./TextStyle";

export const MENU_PAGES = [
  { id: "animations", title: "Animations", icon: "layers", blurb: "Built-in animations" },
  { id: "images", title: "Images", icon: "grid", blurb: "Built-in pictures" },
  { id: "text", title: "Text", icon: "text", blurb: "Font, size, colour" },
  { id: "clock", title: "Clock", icon: "clock", blurb: "The device clock" },
  { id: "todo", title: "To-do", icon: "list", blurb: "On the Clock screen" },
] as const;
export type MenuPage = (typeof MENU_PAGES)[number]["id"];

const LATER = [
  { title: "Calendar", icon: "calendar", note: "Version 2" },
  { title: "Studio", icon: "studio", note: "Rotation and widgets · version 3" },
];

type Preset = { name: string; title?: string; kind?: string };

export function Menu({ page, dash, supported }: { page: MenuPage | null; dash: Dash | null; supported: boolean }) {
  if (page === "animations") return <Library kind="gif" noun="animation" supported={supported} />;
  if (page === "images") return <Library kind="image" noun="image" supported={supported} />;
  if (page === "text") return <TextStyle supported={supported} />;
  if (page === "clock" || page === "todo") return <ClockTodo supported={supported} />;
  return <Tiles dash={dash} />;
}

function Tiles({ dash }: { dash: Dash | null }) {
  const [counts, setCounts] = useState<{ gif: number; image: number } | null>(null);
  const act = useAction();
  useEffect(() => {
    act.run(async () => {
      const l = await api<Preset[]>("/api/presets");
      setCounts({ gif: l.filter((p) => p.kind === "gif").length, image: l.filter((p) => p.kind !== "gif").length });
    });
  }, [dash?.display.id]);
  const note = (id: string, fallback: string) =>
    id === "animations" && counts ? `${counts.gif} built in` : id === "images" && counts ? `${counts.image} built in` : fallback;
  return (
    <>
      <div class="tilegrid">
        {MENU_PAGES.map((p) => (
          <a key={p.id} class="menutile" href={`#menu/${p.id}`}>
            <span class="ico"><Icon name={p.icon} /></span>
            <b>{p.title}</b>
            <span class="muted small">{note(p.id, p.blurb)}</span>
          </a>
        ))}
        {LATER.map((p) => (
          <div key={p.title} class="menutile later" aria-disabled="true">
            <span class="ico"><Icon name={p.icon} /></span>
            <b>{p.title}</b>
            <span class="muted small">{p.note}</span>
          </div>
        ))}
      </div>
      {act.err && <p class="err" role="alert">{act.err}</p>}
    </>
  );
}
