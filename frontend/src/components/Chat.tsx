"use client";

import Link from "next/link";
import { useRef, useState, type FormEvent } from "react";
import { splitAnswer } from "@/lib/answer-text";
import { EventParser, type Citation, type Step } from "@/lib/sse";

type Turn = {
  question: string;
  agent: boolean;
  steps: Step[];
  text: string;
  citations: Citation[];
  state: "streaming" | "done" | "error";
};

const MAX_QUESTION = 2000;
const MAX_HISTORY = 6;
const MAX_TURN_TOKEN = 20_000; // the server never signs longer; never send what it would refuse

/** How a step reads to a person: the tool, and anything other than plain success. */
const TOOL_NAMES: Record<string, string> = {
  search: "Searched the documents",
  read_document: "Read a document",
  list_related: "Looked for related documents",
  get_compensation: "Looked up pay",
};
const OUTCOMES: Record<string, string> = {
  not_found: "nothing found",
  no_pay: "no pay record you may see",
  signin: "needs you to sign in again",
  unavailable: "the HR service is unavailable",
  budget: "out of tool calls",
  invalid_arguments: "the model asked badly",
  bad_reply: "the model replied badly",
};

function describeStep(step: Step): string {
  if (step.action === "answer") return step.outcome === "answer" ? "Wrote the answer" : "Answered";
  const name = TOOL_NAMES[step.action] ?? step.action;
  if (step.outcome === "ok") return step.sources ? `${name} (${step.sources} sources)` : name;
  return `${name}: ${OUTCOMES[step.outcome] ?? step.outcome}`;
}

export function Chat({ user, personas }: { user: string; personas: string[] }) {
  const [turns, setTurns] = useState<Turn[]>([]);
  const [question, setQuestion] = useState("");
  const [selected, setSelected] = useState<string | null>(null);
  const [viewAs, setViewAs] = useState("");
  const [agent, setAgent] = useState(false);
  // The agent's signed turns, oldest first, kept in memory only. The API rechecks each against
  // what the user may see now; a new identity (view as) starts a new conversation.
  const [history, setHistory] = useState<string[]>([]);
  // Bumped on every reset, so a turn still streaming from before it is dropped, not kept.
  const conversation = useRef(0);
  const busy = useRef(false);

  function startOver() {
    conversation.current += 1;
    setHistory([]);
  }

  const update = (index: number, change: (turn: Turn) => Turn) =>
    setTurns((all) => all.map((turn, i) => (i === index ? change(turn) : turn)));

  async function submit(event: FormEvent) {
    event.preventDefault();
    const asked = question.trim();
    if (!asked || busy.current) return;
    busy.current = true;
    setQuestion("");
    setSelected(null);
    const index = turns.length;
    setTurns((all) => [
      ...all,
      { question: asked, agent, steps: [], text: "", citations: [], state: "streaming" },
    ]);
    const mine = conversation.current;
    const payload: Record<string, unknown> = { question: asked };
    if (viewAs) payload.view_as = viewAs;
    if (agent && history.length) payload.history = history;
    try {
      const response = await fetch(agent ? "/api/agent" : "/api/ask", {
        method: "POST",
        headers: { "content-type": "application/json" },
        body: JSON.stringify(payload),
      });
      if (response.status === 401) {
        window.location.reload();
        return;
      }
      if (!response.ok || !response.body) throw new Error("request failed");
      const parser = new EventParser();
      const decoder = new TextDecoder();
      const reader = response.body.getReader();
      for (;;) {
        const { done, value } = await reader.read();
        if (done) break;
        for (const message of parser.push(decoder.decode(value, { stream: true }))) {
          if (message.type === "step") {
            update(index, (turn) => ({ ...turn, steps: [...turn.steps, message.step] }));
          } else if (message.type === "turn") {
            const token = message.token;
            if (conversation.current === mine && token.length <= MAX_TURN_TOKEN) {
              setHistory((all) => [...all, token].slice(-MAX_HISTORY));
            }
          } else if (message.type === "answer") {
            update(index, (turn) => ({ ...turn, text: turn.text + message.text }));
          } else if (message.type === "citations") {
            update(index, (turn) => ({ ...turn, citations: message.citations }));
          } else {
            update(index, (turn) => ({ ...turn, state: "done" }));
          }
        }
      }
      update(index, (turn) => (turn.state === "streaming" ? { ...turn, state: "error" } : turn));
    } catch {
      update(index, (turn) => ({ ...turn, state: "error" }));
    } finally {
      busy.current = false;
    }
  }

  const latest = turns.at(-1);
  const sources = latest?.citations ?? [];

  return (
    <div className="mx-auto grid min-h-screen max-w-6xl grid-rows-[auto_1fr_auto] gap-4 px-4 py-6 lg:grid-cols-[1fr_20rem]">
      <header className="flex items-center justify-between lg:col-span-2">
        <h1 className="text-xl font-semibold tracking-tight">NeedToKnow</h1>
        <form action="/api/auth/logout" method="post" className="flex items-center gap-3 text-sm">
          <Link href="/admin/explain" className="text-stone-600 underline hover:text-stone-900">
            Why can X see Y?
          </Link>
          <span className="text-stone-600">
            Signed in as <strong>{user}</strong>
          </span>
          <button type="submit" className="rounded border border-stone-300 px-3 py-1 hover:bg-stone-100">
            Sign out
          </button>
        </form>
      </header>

      {personas.length > 0 && (
        <div className="flex flex-wrap items-center gap-2 rounded border border-amber-300 bg-amber-50 px-3 py-2 text-sm lg:col-span-2">
          <label htmlFor="view-as" className="font-medium">
            Demo: view as
          </label>
          <select
            id="view-as"
            value={viewAs}
            onChange={(e) => {
              setViewAs(e.target.value);
              setSelected(null);
              startOver();
            }}
            className="rounded border border-stone-300 bg-white px-2 py-1"
          >
            <option value="">myself ({user})</option>
            {personas.map((name) => (
              <option key={name} value={name}>
                {name}
              </option>
            ))}
          </select>
          <span className="text-stone-600">
            {viewAs
              ? `Questions are answered as ${viewAs} would see them, and recorded as asked by you.`
              : "Pick an Acme employee to see how the same question is answered for them."}
          </span>
        </div>
      )}

      <section aria-label="Conversation" className="flex flex-col gap-6 overflow-y-auto">
        {turns.length === 0 && (
          <p className="text-stone-500">Ask a question about Acme&apos;s documents.</p>
        )}
        {turns.map((turn, index) => (
          <article key={index} className="flex flex-col gap-2">
            <p className="self-end rounded-lg bg-stone-200 px-3 py-2">{turn.question}</p>
            {turn.agent && turn.steps.length > 0 && (
              <ol aria-label="Agent steps" className="flex flex-col gap-0.5 text-sm text-stone-500">
                {turn.steps.map((step, i) => (
                  <li key={i}>
                    {i + 1}. {describeStep(step)}
                  </li>
                ))}
              </ol>
            )}
            <div aria-live={turn.state === "streaming" ? "polite" : "off"} className="leading-relaxed">
              {splitAnswer(turn.text, turn.citations).map((segment, i) =>
                segment.kind === "text" ? (
                  <span key={i}>{segment.text}</span>
                ) : (
                  <button
                    key={i}
                    type="button"
                    onClick={() => setSelected(segment.id)}
                    className="mx-0.5 rounded bg-amber-100 px-1 text-xs font-medium text-amber-900 hover:bg-amber-200"
                    aria-label={`Show source ${segment.id}`}
                  >
                    {segment.id}
                  </button>
                ),
              )}
              {turn.state === "streaming" && <span className="animate-pulse">▍</span>}
              {turn.state === "error" && (
                <p className="text-red-700">Something went wrong. Please try again.</p>
              )}
            </div>
          </article>
        ))}
      </section>

      <aside aria-label="Sources" className="rounded-lg border border-stone-200 bg-white p-4 lg:row-span-2 lg:row-start-2 lg:col-start-2">
        <h2 className="mb-2 text-sm font-semibold uppercase tracking-wide text-stone-500">Sources</h2>
        {sources.length === 0 ? (
          <p className="text-sm text-stone-500">The documents behind an answer appear here.</p>
        ) : (
          <ul className="flex flex-col gap-2">
            {sources.map((source) => (
              <li
                key={source.id}
                data-slug={source.slug}
                className={`rounded border p-2 text-sm ${
                  selected === source.id ? "border-amber-400 bg-amber-50" : "border-stone-200"
                }`}
              >
                <span className="mr-2 rounded bg-amber-100 px-1 text-xs font-medium text-amber-900">{source.id}</span>
                <strong>{source.title}</strong>
                {source.heading && <div className="text-stone-600">{source.heading}</div>}
                <div className="text-xs text-stone-500">
                  {source.private
                    ? "Private: shown to you only, never kept in the conversation"
                    : source.lineStart === null
                      ? source.slug
                      : `${source.slug} · lines ${source.lineStart}–${source.lineEnd}`}
                </div>
              </li>
            ))}
          </ul>
        )}
      </aside>

      <form onSubmit={submit} className="flex flex-wrap items-center gap-2">
        <label className="flex items-center gap-1 text-sm text-stone-600">
          <input
            type="checkbox"
            checked={agent}
            onChange={(e) => {
              setAgent(e.target.checked);
              startOver();
            }}
          />
          Agent (several steps, remembers this conversation)
        </label>
        <label htmlFor="question" className="sr-only">
          Your question
        </label>
        <input
          id="question"
          value={question}
          onChange={(e) => setQuestion(e.target.value)}
          maxLength={MAX_QUESTION}
          placeholder="Ask about policies, runbooks, contracts…"
          className="flex-1 rounded border border-stone-300 px-3 py-2"
          autoComplete="off"
        />
        <button type="submit" className="rounded bg-stone-900 px-4 py-2 text-white hover:bg-stone-700">
          Ask
        </button>
      </form>
    </div>
  );
}
