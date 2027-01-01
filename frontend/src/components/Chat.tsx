"use client";

import Link from "next/link";
import { useEffect, useRef, useState, type FormEvent } from "react";
import { splitAnswer } from "@/lib/answer-text";
import { EventParser, type Citation, type Step } from "@/lib/sse";
import { AppHeader, Identity, Mark, buttonPrimary, buttonSecondary } from "@/components/Brand";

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

/** Questions to start with: two searches, and a pay question that needs the agent. */
const SUGGESTIONS: { text: string; agent: boolean; hint: string }[] = [
  { text: "hiring plan", agent: false, hint: "Only some people can see this one" },
  { text: "How many vacation days carry over?", agent: false, hint: "A policy everyone can read" },
  { text: "What is my base pay?", agent: true, hint: "Agent: asks HR live, as you" },
];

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

const stepOk = (step: Step) => step.outcome === "ok" || step.outcome === "answer";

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
  const [asking, setAsking] = useState(false);
  const end = useRef<HTMLDivElement>(null);

  useEffect(() => {
    end.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [turns]);

  function startOver() {
    conversation.current += 1;
    setHistory([]);
  }

  const update = (index: number, change: (turn: Turn) => Turn) =>
    setTurns((all) => all.map((turn, i) => (i === index ? change(turn) : turn)));

  async function send(asked: string, asAgent: boolean, past: string[]) {
    if (!asked || busy.current) return;
    busy.current = true;
    setAsking(true);
    setQuestion("");
    setSelected(null);
    const index = turns.length;
    setTurns((all) => [
      ...all,
      { question: asked, agent: asAgent, steps: [], text: "", citations: [], state: "streaming" },
    ]);
    const mine = conversation.current;
    const payload: Record<string, unknown> = { question: asked };
    if (viewAs) payload.view_as = viewAs;
    if (asAgent && past.length) payload.history = past;
    try {
      const response = await fetch(asAgent ? "/api/agent" : "/api/ask", {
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
      setAsking(false);
    }
  }

  function submit(event: FormEvent) {
    event.preventDefault();
    void send(question.trim(), agent, history);
  }

  function suggest(s: (typeof SUGGESTIONS)[number]) {
    const switching = s.agent !== agent;
    if (switching) {
      setAgent(s.agent);
      startOver();
    }
    void send(s.text, s.agent, switching ? [] : history);
  }

  const latest = turns.at(-1);
  const sources = latest?.citations ?? [];

  return (
    <div className="flex min-h-screen flex-col">
      <AppHeader>
        <Link href="/admin/explain" className="hidden text-sm text-stone-600 hover:text-stone-900 sm:inline">
          Why can X see Y?
        </Link>
        <Identity user={user} />
        <form action="/api/auth/logout" method="post">
          <button type="submit" className={buttonSecondary}>
            Sign out
          </button>
        </form>
      </AppHeader>

      <div className="mx-auto grid w-full max-w-6xl flex-1 gap-6 px-4 pt-6 sm:px-6 lg:grid-cols-[minmax(0,1fr)_20rem]">
        <div className="flex min-w-0 flex-col">
          {personas.length > 0 && (
            <div className="mb-4 flex flex-wrap items-center gap-2 rounded-xl border border-amber-200 bg-amber-50 px-4 py-3 text-sm">
              <label htmlFor="view-as" className="font-medium text-amber-950">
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
                className="rounded-lg border border-amber-300 bg-white px-2 py-1"
              >
                <option value="">myself ({user})</option>
                {personas.map((name) => (
                  <option key={name} value={name}>
                    {name}
                  </option>
                ))}
              </select>
              <span className="text-amber-900/80">
                {viewAs
                  ? `Questions are answered as ${viewAs} would see them, and recorded as asked by you.`
                  : "Pick an Acme employee to see how the same question is answered for them."}
              </span>
            </div>
          )}

          <section aria-label="Conversation" className="flex flex-1 flex-col gap-8 pb-6">
            {turns.length === 0 && <Welcome user={user} onPick={suggest} />}
            {turns.map((turn, index) => (
              <article key={index} className="flex flex-col gap-3">
                <p className="max-w-[85%] self-end rounded-2xl rounded-br-md bg-stone-900 px-4 py-2.5 text-white">
                  {turn.question}
                </p>
                <div className="flex gap-3">
                  <Mark className="mt-0.5 size-7 shrink-0" />
                  <div className="flex min-w-0 flex-1 flex-col gap-3">
                    {turn.agent && turn.steps.length > 0 && (
                      <ol aria-label="Agent steps" className="flex flex-col gap-1.5 border-l border-stone-200 pl-4 text-sm text-stone-500">
                        {turn.steps.map((step, i) => (
                          <li key={i} className="relative">
                            <span
                              aria-hidden="true"
                              className={`absolute top-1.5 -left-[1.3rem] size-2 rounded-full ring-4 ring-stone-50 ${
                                stepOk(step) ? "bg-emerald-600" : "bg-stone-300"
                              }`}
                            />
                            {i + 1}. {describeStep(step)}
                          </li>
                        ))}
                      </ol>
                    )}
                    <div
                      aria-live={turn.state === "streaming" ? "polite" : "off"}
                      className="leading-relaxed text-pretty text-stone-800"
                    >
                      {turn.state === "streaming" && !turn.text && (
                        <span className="text-sm text-stone-400">
                          {turn.agent ? "Working through it as you" : "Searching as you"}
                        </span>
                      )}
                      {splitAnswer(turn.text, turn.citations).map((segment, i) =>
                        segment.kind === "text" ? (
                          <span key={i}>{segment.text}</span>
                        ) : (
                          <button
                            key={i}
                            type="button"
                            onClick={() => setSelected(segment.id)}
                            className={`mx-0.5 rounded-md px-1.5 py-0.5 align-baseline text-[0.7rem] font-semibold transition ${
                              selected === segment.id
                                ? "bg-emerald-700 text-white"
                                : "bg-emerald-50 text-emerald-800 ring-1 ring-emerald-200 hover:bg-emerald-100"
                            }`}
                            aria-label={`Show source ${segment.id}`}
                          >
                            {segment.id}
                          </button>
                        ),
                      )}
                      {turn.state === "streaming" && (
                        <span className="ml-0.5 animate-pulse text-emerald-700">▍</span>
                      )}
                      {turn.state === "error" && (
                        <p className="mt-1 text-sm text-red-700">Something went wrong. Please try again.</p>
                      )}
                    </div>
                  </div>
                </div>
              </article>
            ))}
            <div ref={end} />
          </section>

          <form
            onSubmit={submit}
            className="sticky bottom-0 -mx-4 border-t border-stone-200 bg-stone-50/95 px-4 pt-3 pb-5 backdrop-blur sm:mx-0 sm:border-0 sm:bg-transparent sm:px-0"
          >
            <div className="flex items-center gap-2 rounded-2xl border border-stone-300 bg-white p-1.5 pl-4 shadow-sm focus-within:border-emerald-500 focus-within:ring-4 focus-within:ring-emerald-100">
              <label htmlFor="question" className="sr-only">
                Your question
              </label>
              <input
                id="question"
                value={question}
                onChange={(e) => setQuestion(e.target.value)}
                maxLength={MAX_QUESTION}
                placeholder={agent ? "Ask a harder question, or about pay…" : "Ask about policies, runbooks, contracts…"}
                className="min-w-0 flex-1 bg-transparent py-2 outline-none placeholder:text-stone-400"
                autoComplete="off"
              />
              <button type="submit" disabled={asking} className={`${buttonPrimary} rounded-xl`}>
                Ask
              </button>
            </div>
            <label className="mt-2.5 flex w-fit cursor-pointer items-center gap-2.5 text-sm text-stone-600 select-none">
              <span className="relative inline-flex">
                {/* The real checkbox lies invisibly over the track, so it can be clicked itself. */}
                <input
                  type="checkbox"
                  checked={agent}
                  onChange={(e) => {
                    setAgent(e.target.checked);
                    startOver();
                  }}
                  className="peer absolute inset-0 z-10 m-0 size-full cursor-pointer opacity-0"
                />
                <span
                  aria-hidden="true"
                className="relative h-5 w-9 rounded-full bg-stone-300 transition peer-checked:bg-emerald-600 peer-focus-visible:outline-2 peer-focus-visible:outline-offset-2 peer-focus-visible:outline-emerald-600 after:absolute after:top-0.5 after:left-0.5 after:size-4 after:rounded-full after:bg-white after:shadow after:transition peer-checked:after:translate-x-4"
                />
              </span>
              <span>
                <span className="font-medium text-stone-800">Agent</span>{" "}
                <span className="text-stone-500">(several steps, remembers this conversation)</span>
              </span>
            </label>
          </form>
        </div>

        <aside
          aria-label="Sources"
          className="mb-6 h-fit rounded-2xl border border-stone-200 bg-white p-4 shadow-xs lg:sticky lg:top-22"
        >
          <h2 className="mb-3 flex items-center justify-between text-xs font-semibold uppercase tracking-wide text-stone-500">
            Sources
            {sources.length > 0 && <span className="font-normal normal-case text-stone-400">{sources.length}</span>}
          </h2>
          {sources.length === 0 ? (
            <p className="text-sm leading-relaxed text-stone-500">
              The documents behind an answer appear here. Each one passed your permissions before the model saw it.
            </p>
          ) : (
            <ul className="flex flex-col gap-2">
              {sources.map((source) => (
                <li
                  key={source.id}
                  data-slug={source.slug}
                  className={`rounded-xl border p-3 text-sm transition ${
                    selected === source.id ? "border-emerald-400 bg-emerald-50/60" : "border-stone-200"
                  }`}
                >
                  <div className="flex items-start gap-2">
                    <span className="mt-0.5 rounded-md bg-emerald-50 px-1.5 py-0.5 text-[0.7rem] font-semibold text-emerald-800 ring-1 ring-emerald-200">
                      {source.id}
                    </span>
                    <div className="min-w-0">
                      <strong className="font-medium text-stone-900">{source.title}</strong>
                      {source.heading && <div className="text-stone-600">{source.heading}</div>}
                      <div className="mt-1 flex items-center gap-1 text-xs text-stone-500">
                        {source.private ? (
                          <>
                            <Lock />
                            Private: shown to you only, never kept in the conversation
                          </>
                        ) : source.lineStart === null ? (
                          <span className="truncate font-mono">{source.slug}</span>
                        ) : (
                          <span className="truncate font-mono">
                            {source.slug} · lines {source.lineStart}–{source.lineEnd}
                          </span>
                        )}
                      </div>
                    </div>
                  </div>
                </li>
              ))}
            </ul>
          )}
        </aside>
      </div>
    </div>
  );
}

function Welcome({ user, onPick }: { user: string; onPick: (s: (typeof SUGGESTIONS)[number]) => void }) {
  return (
    <div className="flex flex-col gap-6 py-10 sm:py-16">
      <div className="flex flex-col gap-2">
        <h1 className="text-2xl font-semibold tracking-tight text-stone-900">Hi {user}. What do you need to know?</h1>
        <p className="max-w-xl text-stone-600">
          Answers come only from documents, code and tickets you may see, with the lines they came from.
        </p>
      </div>
      <ul className="grid gap-3 sm:grid-cols-3">
        {SUGGESTIONS.map((s) => (
          <li key={s.text}>
            <button
              type="button"
              onClick={() => onPick(s)}
              className="flex h-full w-full flex-col gap-1 rounded-xl border border-stone-200 bg-white p-4 text-left shadow-xs transition hover:border-emerald-300 hover:shadow-sm focus-visible:outline-2 focus-visible:outline-emerald-600"
            >
              <span className="font-medium text-stone-900">{s.text}</span>
              <span className="text-xs text-stone-500">{s.hint}</span>
            </button>
          </li>
        ))}
      </ul>
    </div>
  );
}

function Lock() {
  return (
    <svg viewBox="0 0 16 16" aria-hidden="true" className="size-3.5 shrink-0 fill-current">
      <path d="M5 7V5a3 3 0 1 1 6 0v2h.5A1.5 1.5 0 0 1 13 8.5v5a1.5 1.5 0 0 1-1.5 1.5h-7A1.5 1.5 0 0 1 3 13.5v-5A1.5 1.5 0 0 1 4.5 7H5Zm1.5 0h3V5a1.5 1.5 0 0 0-3 0v2Z" />
    </svg>
  );
}
