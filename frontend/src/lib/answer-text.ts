import type { Citation } from "./sse";

export type Segment = { kind: "text"; text: string } | { kind: "source"; id: string };

/**
 * Splits an answer into plain text and source markers such as [S1] (or [P1], the agent's pay records). A marker only becomes a
 * link when the API cited that source; anything else stays as the text it came as.
 */
export function splitAnswer(text: string, citations: Citation[]): Segment[] {
  const known = new Set(citations.map((c) => c.id));
  const segments: Segment[] = [];
  let plain = "";
  for (const part of text.split(/(\[[SP]\d+\])/)) {
    const id = /^\[([SP]\d+)\]$/.exec(part)?.[1];
    if (id !== undefined && known.has(id)) {
      if (plain) segments.push({ kind: "text", text: plain });
      plain = "";
      segments.push({ kind: "source", id });
    } else {
      plain += part;
    }
  }
  if (plain) segments.push({ kind: "text", text: plain });
  return segments;
}
