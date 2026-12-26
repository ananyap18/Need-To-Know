/**
 * Reads the server-sent events that `POST /ask` and `POST /agent` stream: the agent's `step`s,
 * `answer` pieces, `citations`, the agent's signed `turn`, then `done`. Input arrives in
 * arbitrary chunks, so the parser keeps the unfinished tail. Events with an unknown name or a
 * malformed body are dropped, never guessed at.
 */

/** A cited source. `/ask` names the exact passage; the agent names the document (or `private`
 * pay record) only, so those fields are null there. */
export type Citation = {
  id: string;
  slug: string;
  title: string;
  private: boolean;
  chunkId: string | null;
  heading: string | null;
  lineStart: number | null;
  lineEnd: number | null;
};

/** One thing the agent did: a tool's name, how it went, and how many sources it returned. */
export type Step = { action: string; outcome: string; sources: number };

export type AskEvent =
  | { type: "step"; step: Step }
  | { type: "answer"; text: string }
  | { type: "citations"; citations: Citation[] }
  | { type: "turn"; token: string }
  | { type: "done"; found: boolean };

type Json = unknown;

function isRecord(value: Json): value is Record<string, Json> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function toCitation(value: Json): Citation | null {
  if (!isRecord(value)) return null;
  const { id, chunk_id, slug, title, heading, line_start, line_end } = value;
  if (chunk_id === undefined) {
    // The agent's shape: the document only.
    if (typeof id !== "string" || typeof slug !== "string" || typeof title !== "string") return null;
    if (typeof value.private !== "boolean") return null;
    return {
      id,
      slug,
      title,
      private: value.private,
      chunkId: null,
      heading: null,
      lineStart: null,
      lineEnd: null,
    };
  }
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
    slug,
    title,
    private: false,
    chunkId: chunk_id,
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
  if (name === "step" && isRecord(body)) {
    const { action, outcome, sources } = body;
    if (typeof action === "string" && typeof outcome === "string" && Number.isInteger(sources)) {
      return { type: "step", step: { action, outcome, sources: sources as number } };
    }
    return null;
  }
  if (name === "turn" && isRecord(body) && typeof body.token === "string") {
    return { type: "turn", token: body.token };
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
