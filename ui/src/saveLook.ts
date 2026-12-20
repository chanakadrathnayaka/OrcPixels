/** Save a look the person picked. `run` is useAction's run: it swallows a failure and resolves
 *  undefined, so the page adopts the server's answer only when the save was accepted and otherwise
 *  keeps showing the look that is really saved. */
export async function saveLook<S>(
  look: string,
  run: (fn: () => Promise<S>) => Promise<S | undefined>,
  send: (look: string) => Promise<S>,
  adopt: (state: S) => void,
): Promise<void> {
  const saved = await run(() => send(look));
  if (saved !== undefined) adopt(saved);
}
