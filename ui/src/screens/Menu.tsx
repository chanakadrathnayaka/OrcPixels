import { Dash } from "../api";
import { Icon } from "../icons";
import { Calendar } from "./Calendar";
import { ClockTodo } from "./ClockTodo";
import { Studio } from "./Studio";
import { Todo } from "./Todo";
import { TextStyle } from "./TextStyle";
import { Weather } from "./Weather";

export const MENU_PAGES = [
  { id: "text", title: "Text", icon: "text", blurb: "Font, size, colour" },
  { id: "clock", title: "Clock", icon: "clock", blurb: "The device clock" },
  { id: "todo", title: "To-do", icon: "list", blurb: "Tasks on the sign" },
  { id: "weather", title: "Weather", icon: "cloud", blurb: "Environment Canada" },
  { id: "calendar", title: "Calendar", icon: "calendar", blurb: "This month, today boxed" },
  { id: "studio", title: "Studio", icon: "studio", blurb: "Rotating scenes of widgets" },
] as const;
export type MenuPage = (typeof MENU_PAGES)[number]["id"];

const LATER = [
  { title: "Animations", icon: "layers", note: "Later, until new art exists" },
  { title: "Images", icon: "grid", note: "Later, until new art exists" },
];

export function Menu({ page, dash, supported }: { page: MenuPage | null; dash: Dash | null; supported: boolean }) {
  if (page === "text") return <TextStyle supported={supported} />;
  if (page === "calendar") return <Calendar supported={supported} />;
  if (page === "weather") return <Weather supported={supported} />;
  if (page === "clock") return <ClockTodo supported={supported} />;
  if (page === "studio") return <Studio supported={supported} />;
  if (page === "todo") return <section class="grid"><Todo supported={supported} /></section>;
  return <Tiles />;
}

function Tiles() {
  return (
    <>
      <div class="tilegrid">
        {MENU_PAGES.map((p) => (
          <a key={p.id} class="menutile" href={`#menu/${p.id}`}>
            <span class="ico"><Icon name={p.icon} /></span>
            <b>{p.title}</b>
            <span class="muted small">{p.blurb}</span>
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
    </>
  );
}
