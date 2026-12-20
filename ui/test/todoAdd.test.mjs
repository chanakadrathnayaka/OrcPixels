// Intent: "to-do list not adding new tasks" - a rejected add must keep the typed text (and surface
// the error) instead of clearing the box as if the task had been added.
import test from "node:test";
import assert from "node:assert/strict";
import { submitTask } from "../src/todoAdd.ts";

// Same contract as useAction().run in src/api.ts: a failure is recorded, not thrown.
function makeRun() {
  const state = { err: null };
  const run = async (fn) => {
    try { const r = await fn(); state.err = null; return r; }
    catch (e) { state.err = e.message; return undefined; }
  };
  return { state, run };
}

test("clears the box once the server accepted the task", async () => {
  const { run, state } = makeRun();
  const sent = [], box = [];
  await submitTask("  buy milk ", run, async (t) => { sent.push(t); return { items: [t] }; }, (t) => box.push(t));
  assert.deepEqual(sent, ["buy milk"]);
  assert.deepEqual(box, [""]);
  assert.equal(state.err, null);
});

test("keeps the typed text and reports the error when the add fails", async () => {
  const { run, state } = makeRun();
  const box = [];
  await submitTask("buy milk", run, async () => { throw new Error("Not Found"); }, (t) => box.push(t));
  assert.deepEqual(box, []);
  assert.equal(state.err, "Not Found");
});

test("sends nothing for a blank entry", async () => {
  const { run } = makeRun();
  let calls = 0;
  await submitTask("   ", run, async () => { calls++; return {}; }, () => {});
  assert.equal(calls, 0);
});
