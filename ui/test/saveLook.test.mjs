// Intent: "a click saves through POST /api/weather/look" - the picked look is sent once, the page
// takes the server's answer, and a rejected save leaves the page on the look that is saved.
import test from "node:test";
import assert from "node:assert/strict";
import { saveLook } from "../src/saveLook.ts";

// Same contract as useAction().run in src/api.ts: a failure is recorded, not thrown.
function makeRun() {
  const state = { err: null };
  const run = async (fn) => {
    try { const r = await fn(); state.err = null; return r; }
    catch (e) { state.err = e.message; return undefined; }
  };
  return { state, run };
}

test("sends the picked look and adopts the state the server answers with", async () => {
  const { run, state } = makeRun();
  const sent = [], adopted = [];
  await saveLook("glass", run, async (l) => { sent.push(l); return { look: l, running: true }; }, (s) => adopted.push(s));
  assert.deepEqual(sent, ["glass"]);
  assert.deepEqual(adopted, [{ look: "glass", running: true }]);
  assert.equal(state.err, null);
});

test("keeps the saved look and reports the error when the save is rejected", async () => {
  const { run, state } = makeRun();
  const adopted = [];
  await saveLook("nope", run, async () => { throw new Error("look must be one of classic, glass"); }, (s) => adopted.push(s));
  assert.deepEqual(adopted, []);
  assert.equal(state.err, "look must be one of classic, glass");
});
