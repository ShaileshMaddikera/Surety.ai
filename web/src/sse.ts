/** One parsed Server-Sent Event. */
export interface SSEEvent {
  event: string;
  data: unknown;
}

/**
 * Pull every complete event out of `buffer` and return them with whatever is
 * left over (a partial event still arriving).
 *
 * The API's sse-starlette ends lines with "\r\n", so line endings are
 * normalised first: a parser that only looks for "\n\n" never finds the end
 * of an event and the UI receives nothing until the stream closes.
 * Multiple `data:` lines join with "\n", as the SSE spec says, and comment
 * lines (": ping ...") are skipped.
 */
export function parseSSE(buffer: string): { events: SSEEvent[]; rest: string } {
  // A trailing "\r" may be the first half of a "\r\n" split across chunks;
  // hold it back so it isn't read as a line end of its own.
  const held = buffer.endsWith("\r") ? "\r" : "";
  const text = (held ? buffer.slice(0, -1) : buffer).replace(/\r\n?/g, "\n");
  const events: SSEEvent[] = [];
  let start = 0;
  let sep: number;
  while ((sep = text.indexOf("\n\n", start)) !== -1) {
    const block = text.slice(start, sep);
    start = sep + 2;
    let eventType = "message";
    const dataLines: string[] = [];
    for (const line of block.split("\n")) {
      if (line.startsWith(":")) continue;
      const colon = line.indexOf(":");
      const field = colon === -1 ? line : line.slice(0, colon);
      let value = colon === -1 ? "" : line.slice(colon + 1);
      if (value.startsWith(" ")) value = value.slice(1);
      if (field === "event") eventType = value;
      else if (field === "data") dataLines.push(value);
    }
    if (dataLines.length > 0) {
      events.push({ event: eventType, data: JSON.parse(dataLines.join("\n")) });
    }
  }
  return { events, rest: text.slice(start) + held };
}
