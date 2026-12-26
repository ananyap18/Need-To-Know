import { describe, expect, it } from "vitest";
import { splitAnswer } from "./answer-text";
import type { Citation } from "./sse";

const cite = (id: string): Citation => ({
  id,
  chunkId: `chunk-${id}`,
  slug: "hr-pto-policy",
  title: "PTO policy",
  private: false,
  heading: null,
  lineStart: 1,
  lineEnd: 2,
});

describe("splitAnswer", () => {
  it("turns cited markers into source segments", () => {
    expect(splitAnswer("Up to 5 days [S1] carry over [S2].", [cite("S1"), cite("S2")])).toEqual([
      { kind: "text", text: "Up to 5 days " },
      { kind: "source", id: "S1" },
      { kind: "text", text: " carry over " },
      { kind: "source", id: "S2" },
      { kind: "text", text: "." },
    ]);
  });

  it("leaves a marker the API did not cite as plain text", () => {
    expect(splitAnswer("Maybe [S3] says so.", [cite("S1")])).toEqual([
      { kind: "text", text: "Maybe [S3] says so." },
    ]);
  });

  it("shows markers as text while the citations have not arrived", () => {
    expect(splitAnswer("Five days [S1]", [])).toEqual([{ kind: "text", text: "Five days [S1]" }]);
  });

  it("never reads text as markup", () => {
    expect(splitAnswer("<b>[S1]</b>", [cite("S1")])).toEqual([
      { kind: "text", text: "<b>" },
      { kind: "source", id: "S1" },
      { kind: "text", text: "</b>" },
    ]);
  });

  it("handles empty text", () => {
    expect(splitAnswer("", [])).toEqual([]);
  });

  it("links the agent's pay markers when cited", () => {
    expect(splitAnswer("Paid [P1].", [cite("P1")])).toEqual([
      { kind: "text", text: "Paid " },
      { kind: "source", id: "P1" },
      { kind: "text", text: "." },
    ]);
  });
});
