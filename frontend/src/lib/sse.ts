/**
 * Reads the server-sent events that `POST /ask` streams: `answer` pieces, then `citations`,
 * then `done`. Input arrives in arbitrary chunks, so the parser keeps the unfinished tail.
 * Events with an unknown name or a malformed body are dropped, never guessed at.
 */

export type Citation = {
  id: string;
  chunkId: string;
  slug: string;
  title: string;
  heading: string | null;
  lineStart: number;
  lineEnd: number;
};

export type AskEvent =
  | { type: "answer"; text: string }
  | { type: "citations"; citations: Citation[] }
  | { type: "done"; found: boolean };

type Json = unknown;

function isRecord(value: Json): value is Record<string, Json> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function toCitation(value: Json): Citation | null {
  if (!isRecord(value)) return null;
  const { id, chunk_id, slug, title, heading, line_start, line_end } = value;
  if (
    typeof id !== "string" ||
    typeof chunk_id !== "string" ||
    typeof slug !== "string" ||
    typeof title !== "string" ||
    (heading !== null && typeof heading !== "string") ||
    !Number.isInteger(line_start) ||
    !Number.isInteger(line_end)
  ) {
    return null;
  }
  return {
    id,
    chunkId: chunk_id,
    slug,
    title,
    heading,
    lineStart: line_start as number,
    lineEnd: line_end as number,
  };
}

/** One event block (`event:` and `data:` lines) to a typed event, or null. */
export function toEvent(block: string): AskEvent | null {
  let name = "message";
  const data: string[] = [];
  for (const line of block.split("\n")) {
    if (line.startsWith("event:")) name = line.slice(6).trim();
    else if (line.startsWith("data:")) data.push(line.slice(5).replace(/^ /, ""));
  }
  let body: Json;
  try {
    body = JSON.parse(data.join("\n"));
  } catch {
    return null;
  }
  if (name === "answer" && isRecord(body) && typeof body.text === "string") {
    return { type: "answer", text: body.text };
  }
  if (name === "citations" && Array.isArray(body)) {
    const citations = body.map(toCitation);
    if (citations.every((c): c is Citation => c !== null)) return { type: "citations", citations };
    return null;
  }
  if (name === "done" && isRecord(body) && typeof body.found === "boolean") {
    return { type: "done", found: body.found };
  }
  return null;
}

/** Feed text as it arrives; each call returns the events completed so far. */
export class EventParser {
  private buffer = "";

  push(text: string): AskEvent[] {
    this.buffer += text.replace(/\r\n?/g, "\n");
    const blocks = this.buffer.split("\n\n");
    this.buffer = blocks.pop() ?? "";
    return blocks.map(toEvent).filter((e): e is AskEvent => e !== null);
  }
}
