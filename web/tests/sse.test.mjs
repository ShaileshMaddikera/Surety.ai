// Run with: npm test   (Node 22.6+, no extra packages)
import { test } from "node:test";
import assert from "node:assert/strict";
import { parseSSE } from "../src/sse.ts";

// Exactly what sse-starlette 2.2.1 sends for {"event": "round", "data": ...}.
const crlf = (event, data) => `event: ${event}\r\ndata: ${JSON.stringify(data)}\r\n\r\n`;

test("parses CRLF events from sse-starlette", () => {
  const { events, rest } = parseSSE(crlf("round_started", { n: 1 }) + crlf("final", { ok: true }));
  assert.deepEqual(events, [
    { event: "round_started", data: { n: 1 } },
    { event: "final", data: { ok: true } },
  ]);
  assert.equal(rest, "");
});

test("keeps a partial event for the next chunk", () => {
  const whole = crlf("round", { n: 2 });
  const first = parseSSE(whole.slice(0, 15));
  assert.deepEqual(first.events, []);
  const second = parseSSE(first.rest + whole.slice(15));
  assert.deepEqual(second.events, [{ event: "round", data: { n: 2 } }]);
});

test("a CR/LF pair split across chunks still works", () => {
  const whole = crlf("round", { n: 3 });
  const cut = whole.indexOf("\r\n\r\n") + 1; // between \r and \n
  const first = parseSSE(whole.slice(0, cut));
  const second = parseSSE(first.rest + whole.slice(cut));
  assert.deepEqual([...first.events, ...second.events], [{ event: "round", data: { n: 3 } }]);
});

test("LF-only streams still parse", () => {
  assert.deepEqual(parseSSE('event: x\ndata: {"a":1}\n\n').events, [{ event: "x", data: { a: 1 } }]);
});

test("ping comments are skipped", () => {
  assert.deepEqual(parseSSE(": ping - 2026-12-17\r\n\r\n").events, []);
});

test("multiple data lines join with a newline", () => {
  const { events } = parseSSE('data: {"a":\r\ndata: 1}\r\n\r\n');
  assert.deepEqual(events, [{ event: "message", data: { a: 1 } }]);
});

test("a CRLF split inside an event is not read as an event end", () => {
  const whole = crlf("round", { n: 4 });
  const cut = whole.indexOf("\r\n") + 1; // between \r and \n after the event line
  const first = parseSSE(whole.slice(0, cut));
  const second = parseSSE(first.rest + whole.slice(cut));
  assert.deepEqual([...first.events, ...second.events], [{ event: "round", data: { n: 4 } }]);
});

test("any chunking gives the same events", () => {
  const stream = crlf("a", { i: 1 }) + ": ping\r\n\r\n" + crlf("b", { i: 2 });
  for (let size = 1; size <= stream.length; size++) {
    let rest = "";
    const got = [];
    for (let i = 0; i < stream.length; i += size) {
      const r = parseSSE(rest + stream.slice(i, i + size));
      got.push(...r.events);
      rest = r.rest;
    }
    assert.deepEqual(got.map((e) => e.event), ["a", "b"], `chunk size ${size}`);
  }
});
