import { describe, expect, it } from "vitest";
import { EventParser, toEvent } from "./sse";

const citation = {
  id: "S1",
  chunk_id: "6f1c0a52-8d0e-4c7e-9a52-3f1d2b8c4e10",
  slug: "hr-pto-policy",
  title: "PTO policy",
  heading: "Carry-over",
  line_start: 3,
  line_end: 9,
};

const stream =
  'event: answer\ndata: {"text": "Up to 5 days"}\n\n' +
  'event: answer\ndata: {"text": " carry over [S1]."}\n\n' +
  `event: citations\ndata: ${JSON.stringify([citation])}\n\n` +
  'event: done\ndata: {"found": true}\n\n';

describe("EventParser", () => {
  it("reads a whole stream in order", () => {
    expect(new EventParser().push(stream)).toEqual([
      { type: "answer", text: "Up to 5 days" },
      { type: "answer", text: " carry over [S1]." },
      {
        type: "citations",
        citations: [
          {
            id: "S1",
            chunkId: citation.chunk_id,
            slug: "hr-pto-policy",
            title: "PTO policy",
            private: false,
            heading: "Carry-over",
            lineStart: 3,
            lineEnd: 9,
          },
        ],
      },
      { type: "done", found: true },
    ]);
  });

  it.each([1, 2, 7, 50])("gives the same events when chunks are %i characters", (size) => {
    const parser = new EventParser();
    const events = [];
    for (let i = 0; i < stream.length; i += size) events.push(...parser.push(stream.slice(i, i + size)));
    expect(events).toEqual(new EventParser().push(stream));
  });

  it("holds back an unfinished event", () => {
    const parser = new EventParser();
    expect(parser.push('event: done\ndata: {"found": false}')).toEqual([]);
    expect(parser.push("\n\n")).toEqual([{ type: "done", found: false }]);
  });

  it("accepts CRLF line endings", () => {
    expect(new EventParser().push('event: done\r\ndata: {"found": true}\r\n\r\n')).toEqual([
      { type: "done", found: true },
    ]);
  });
});

describe("agent events", () => {
  const agentStream =
    'event: step\ndata: {"action": "search", "outcome": "ok", "sources": 3}\n\n' +
    'event: step\ndata: {"action": "get_compensation", "outcome": "signin", "sources": 0}\n\n' +
    'event: answer\ndata: {"text": "Yes [S1], and your pay [P1]."}\n\n' +
    'event: citations\ndata: [{"id": "S1", "slug": "hr-pto-policy", "title": "PTO policy", "private": false},' +
    ' {"id": "P1", "slug": "pay-bob", "title": "Pay record", "private": true}]\n\n' +
    'event: turn\ndata: {"token": "payload.mac"}\n\n' +
    'event: done\ndata: {"found": true}\n\n';

  it("reads steps, document-only citations and the signed turn", () => {
    const events = new EventParser().push(agentStream);
    expect(events.map((e) => e.type)).toEqual(["step", "step", "answer", "citations", "turn", "done"]);
    expect(events[0]).toEqual({ type: "step", step: { action: "search", outcome: "ok", sources: 3 } });
    expect(events[3]).toEqual({
      type: "citations",
      citations: [
        expect.objectContaining({ id: "S1", private: false, chunkId: null, lineStart: null }),
        expect.objectContaining({ id: "P1", slug: "pay-bob", private: true }),
      ],
    });
    expect(events[4]).toEqual({ type: "turn", token: "payload.mac" });
  });
});

describe("toEvent", () => {
  it.each([
    ["step without a count", 'event: step\ndata: {"action": "search", "outcome": "ok"}'],
    ["step with a fractional count", 'event: step\ndata: {"action": "search", "outcome": "ok", "sources": 1.5}'],
    ["turn without a token", 'event: turn\ndata: {"token": 7}'],
    ["agent citation without private", 'event: citations\ndata: [{"id": "S1", "slug": "a", "title": "b"}]'],
    ["unknown name", 'event: secret\ndata: {"text": "x"}'],
    ["broken JSON", "event: answer\ndata: {text"],
    ["answer without text", 'event: answer\ndata: {"found": true}'],
    ["done without a boolean", 'event: done\ndata: {"found": "yes"}'],
    ["citation missing a field", 'event: citations\ndata: [{"id": "S1"}]'],
    ["citations not a list", 'event: citations\ndata: {"id": "S1"}'],
  ])("drops %s", (_, block) => {
    expect(toEvent(block)).toBeNull();
  });
});
