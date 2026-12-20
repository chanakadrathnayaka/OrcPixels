/** Add a task. `run` is useAction's run: it swallows a failure and resolves undefined, so the
 *  typed text is cleared only when the server accepted the task; otherwise it stays for a retry. */
export async function submitTask<T>(
  raw: string,
  run: (fn: () => Promise<T>) => Promise<T | undefined>,
  send: (text: string) => Promise<T>,
  setText: (text: string) => void,
): Promise<void> {
  const text = raw.trim();
  if (!text) return;
  const saved = await run(() => send(text));
  if (saved !== undefined) setText("");
}
