import { useEffect, useState } from "preact/hooks";
import { api, useAction } from "../api";

type Font = { id: string; label: string; sizes: number[] };
const SIZE_NAMES: Record<number, string> = { 1: "Small", 2: "Medium", 3: "Large" };
const SWATCHES = ["#ffffff", "#35d07f", "#ffb020", "#6ec8ff", "#ff6b81"];

/** Text with a chosen font, size and colour. The preview is the exact frame sent to the display. */
export function TextStyle({ supported }: { supported: boolean }) {
  const [fonts, setFonts] = useState<Font[]>([]);
  const [font, setFont] = useState("classic");
  const [size, setSize] = useState(1);
  const [color, setColor] = useState("#ffffff");
  const [text, setText] = useState("");
  const act = useAction();
  useEffect(() => { api<Font[]>("/api/text/fonts").then(setFonts).catch(() => {}); }, []);
  const sizes = fonts.find((f) => f.id === font)?.sizes ?? [1];
  // Switching to a font that lacks the current size would send a request the server rejects.
  const pick = (id: string) => {
    setFont(id);
    const s = fonts.find((f) => f.id === id)?.sizes ?? [1];
    if (!s.includes(size)) setSize(s[s.length - 1]);
  };
  const body = { text, color: color.slice(1), font, size };
  const preview = text ? `/api/preview/text?scale=4` : null;
  const [img, setImg] = useState<string | null>(null);
  useEffect(() => {
    if (!text || !fonts.length) { setImg(null); return; }
    let url: string | null = null;
    let stop = false;
    const t = window.setTimeout(async () => {
      try {
        const r = await fetch(preview!, { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify(body) });
        if (!r.ok || stop) return;
        url = URL.createObjectURL(await r.blob());
        setImg(url);
      } catch { /* preview is best effort */ }
    }, 200);
    return () => { stop = true; window.clearTimeout(t); if (url) URL.revokeObjectURL(url); };
  }, [text, font, size, color, fonts.length]);
  const send = () => act.run(() => api("/api/text", body));
  return (
    <section class="card">
      <div class="split">
        <div class="previewbox">{img ? <img class="preview" width="256" height="256" alt="Preview of the text on the display" src={img} /> : <div class="preview empty muted">Preview</div>}</div>
        <div class="stack">
          <input type="text" value={text} maxLength={255} placeholder="Type a message" aria-label="Message"
            onInput={(e) => setText((e.target as HTMLInputElement).value)}
            onKeyDown={(e) => { if (e.key === "Enter" && text && supported) send(); }} />
          <div class="field"><span class="muted small">Font</span>
            <div class="row wrap" role="group" aria-label="Font">
              {fonts.map((f) => <button key={f.id} class={font === f.id ? "chip on" : "chip"} aria-pressed={font === f.id} onClick={() => pick(f.id)}>{f.label}</button>)}
            </div></div>
          <div class="field"><span class="muted small">Size</span>
            <div class="row wrap" role="group" aria-label="Size">
              {sizes.map((s) => <button key={s} class={size === s ? "chip on" : "chip"} aria-pressed={size === s} onClick={() => setSize(s)}>{SIZE_NAMES[s]}</button>)}
            </div></div>
          <div class="field"><span class="muted small">Colour</span>
            <div class="row wrap" role="group" aria-label="Colour">
              {SWATCHES.map((c) => <button key={c} class={color === c ? "swatch on" : "swatch"} style={{ background: c }} aria-label={c} aria-pressed={color === c} onClick={() => setColor(c)} />)}
              <input type="color" value={color} aria-label="Custom colour" onInput={(e) => setColor((e.target as HTMLInputElement).value)} />
            </div></div>
          <div class="row">
            <button class="primary" disabled={!text || !supported || act.busy} onClick={send}>Show on display</button>
            <button class="ghost" disabled={!supported || act.busy} onClick={() => act.run(() => api("/api/clear", {}))}>Blank</button>
          </div>
          {act.err && <p class="err" role="alert">{act.err}</p>}
        </div>
      </div>
    </section>
  );
}
