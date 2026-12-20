import { useEffect, useState } from "preact/hooks";
import { api, useAction } from "../api";
import { submitTask } from "../todoAdd";

type Item = { id: string; text: string; done: boolean };
type Todos = { items: Item[]; showing: boolean; visible: number; max_chars: number; max_items: number };

/** To-do list kept on the PC; the sign shows a small clock on top and the first few open tasks. */
export function Todo({ supported }: { supported: boolean }) {
  const [t, setT] = useState<Todos | null>(null);
  const [text, setText] = useState("");
  const [rev, setRev] = useState(0);        // bumps the preview image after each change
  const act = useAction();

  useEffect(() => { act.run(async () => setT(await api<Todos>("/api/todos"))); }, []);

  const apply = (p: Promise<Todos>) =>
    act.run(async () => { setT(await p); setRev((r) => r + 1); });
  const add = (e: Event) => {
    e.preventDefault();
    submitTask(text, act.run, (v) => api<Todos>("/api/todos", { text: v }).then((n) => { setT(n); setRev((r) => r + 1); return n; }), setText);
  };

  const items = t?.items ?? [];
  return (
    <div class="card">
      <h2>To-do list</h2>
      <p class="muted">Saved on this PC. The sign shows the clock and the first {t?.visible ?? 5} open tasks. A task too long for the screen slides sideways.</p>
      <div class="split">
        <img class="preview" src={`/api/todos/preview.gif?scale=4&r=${rev}`} width={256} height={256}
          alt="Preview of the to-do screen as drawn on the sign" />
        <div style="flex:1;min-width:220px">
          <form class="row" onSubmit={add}>
            <input type="text" value={text} maxLength={40} placeholder="Add a task"
              aria-label="New task" onInput={(e) => setText((e.target as HTMLInputElement).value)} />
            <button class="primary" type="submit" disabled={!text.trim() || act.busy}>Add</button>
          </form>
          {act.err && <p class="err" role="alert">{act.err}</p>}
          {items.length === 0 && <p class="muted">No tasks yet.</p>}
          <ul class="list">
            {items.map((i) => (
              <li key={i.id}>
                <label class="chk">
                  <input type="checkbox" checked={i.done} disabled={act.busy}
                    onChange={() => apply(api<Todos>(`/api/todos/${i.id}`, { done: !i.done }, "PATCH"))} />
                  <span style={i.done ? "text-decoration:line-through;color:var(--mute)" : ""}>{i.text}</span>
                </label>
                <button class="ghost" disabled={act.busy} aria-label={`Delete ${i.text}`}
                  onClick={() => apply(api<Todos>(`/api/todos/${i.id}`, undefined, "DELETE"))}>Delete</button>
              </li>
            ))}
          </ul>
          <div class="row">
            <button class="primary" disabled={!supported || act.busy}
              onClick={() => apply(api<Todos>("/api/todos/show", {}))}>
              {t?.showing ? "Redraw on sign" : "Show on sign"}
            </button>
            {t?.showing && <span class="muted small">Showing now; edits update the sign.</span>}
          </div>
        </div>
      </div>
    </div>
  );
}
