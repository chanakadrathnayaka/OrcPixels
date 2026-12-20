import { useEffect, useState } from "preact/hooks";
import { api, useAction } from "../api";

type Font = { id: string; label: string; sizes: number[] };
type Options = { fonts: Font[]; colours: string[]; motions: { id: string; label: string }[]; speeds: string[] };
const SPEED_NAMES: Record<string, string> = { slow: "Slow", medium: "Medium", fast: "Fast" };

/** Text with a chosen font, size, colours and motion. The preview is the exact frame or GIF sent to the display. */
export function TextStyle({ supported }: { supported: boolean }) {
  const [opts, setOpts] = useState<Options | null>(null);
  const fonts = opts?.fonts ?? [];
  const [bg, setBg] = useState("#000000");
  const [motion, setMotion] = useState("still");
  const [speed, setSpeed] = useState("medium");
  const [font, setFont] = useState("classic");
  const [size, setSize] = useState(1);
  const [color, setColor] = useState("#ffffff");
  const [text, setText] = useState("");
  const act = useAction();
  useEffect(() => { api<Options>("/api/text/fonts").then(setOpts).catch(() => {}); }, []);
  const sizes = fonts.find((f) => f.id === font)?.sizes ?? [1];
  // Switching to a font that lacks the current size would send a request the server rejects.
  const pick = (id: string) => {
    setFont(id);
    const s = fonts.find((f) => f.id === id)?.sizes ?? [1];
    if (!s.includes(size)) setSize(s[s.length - 1]);
  };
  const body = { text, color: color.slice(1), bg_color: bg.slice(1), font, size, motion, motion_speed: speed };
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
  }, [text, font, size, color, bg, motion, speed, fonts.length]);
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
              {sizes.map((s) => <button key={s} class={size === s ? "chip on" : "chip"} aria-pressed={size === s} onClick={() => setSize(s)}>{s}</button>)}
            </div></div>
          <div class="field"><span class="muted small">Colour</span>
            <div class="row wrap" role="group" aria-label="Colour">
              {(opts?.colours ?? []).map((c) => <button key={c} class={color === c ? "swatch on" : "swatch"} style={{ background: c }} aria-label={c} aria-pressed={color === c} onClick={() => setColor(c)} />)}
              <input type="color" value={color} aria-label="Custom colour" onInput={(e) => setColor((e.target as HTMLInputElement).value)} />
            </div></div>
          <div class="field"><span class="muted small">Background</span>
            <div class="row wrap" role="group" aria-label="Background colour">
              {(opts?.colours ?? []).map((c) => <button key={c} class={bg === c ? "swatch on" : "swatch"} style={{ background: c }} aria-label={`Background ${c}`} aria-pressed={bg === c} onClick={() => setBg(c)} />)}
              <input type="color" value={bg} aria-label="Custom background colour" onInput={(e) => setBg((e.target as HTMLInputElement).value)} />
            </div></div>
          <div class="field"><span class="muted small">Motion</span>
            <div class="row wrap" role="group" aria-label="Motion">
              {(opts?.motions ?? []).map((m) => <button key={m.id} class={motion === m.id ? "chip on" : "chip"} aria-pressed={motion === m.id} onClick={() => setMotion(m.id)}>{m.label}</button>)}
            </div></div>
          {motion !== "still" ? (
            <div class="field"><span class="muted small">Speed</span>
              <div class="row wrap" role="group" aria-label="Speed">
                {(opts?.speeds ?? []).map((v) => <button key={v} class={speed === v ? "chip on" : "chip"} aria-pressed={speed === v} onClick={() => setSpeed(v)}>{SPEED_NAMES[v] ?? v}</button>)}
              </div></div>
          ) : null}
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
