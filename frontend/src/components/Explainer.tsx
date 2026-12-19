"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState, type FormEvent } from "react";
import type { Explanation, Principal } from "@/lib/explain";

const MESSAGES: Record<string, string> = {
  "admins-only": "Only search admins can see why someone can or can't see a document.",
  unknown: "There is no user or document by that name.",
  input: "Enter a username and a document slug.",
  unavailable: "Explanations are unavailable right now. Please try again.",
};

const chain = (p: Principal) => p.via.join(" → ");

type State =
  | { kind: "idle" }
  | { kind: "busy" }
  | { kind: "done"; result: Explanation }
  | { kind: "error"; message: string };

export function Explainer({ user, initial }: { user: string; initial: { user: string; document: string } }) {
  const [subject, setSubject] = useState(initial.user);
  const [document, setDocument] = useState(initial.document);
  const [state, setState] = useState<State>({ kind: "idle" });
  const router = useRouter();

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (state.kind === "busy") return;
    setState({ kind: "busy" });
    try {
      const response = await fetch("/api/admin/explain", {
        method: "POST",
        headers: { "content-type": "application/json" },
        body: JSON.stringify({ user: subject.trim(), document: document.trim() }),
      });
      if (response.status === 401) {
        router.push("/");
        return;
      }
      const data = (await response.json()) as Explanation | { error?: string };
      if (!response.ok || !("allowed" in data)) {
        const error = "error" in data ? (data.error ?? "") : "";
        setState({ kind: "error", message: MESSAGES[error] ?? MESSAGES.unavailable! });
        return;
      }
      setState({ kind: "done", result: data });
    } catch {
      setState({ kind: "error", message: MESSAGES.unavailable! });
    }
  }

  return (
    <main className="mx-auto flex max-w-3xl flex-col gap-6 px-4 py-6">
      <header className="flex items-center justify-between">
        <h1 className="text-xl font-semibold tracking-tight">Why can X see Y?</h1>
        <nav className="flex items-center gap-3 text-sm">
          <span className="text-stone-600">
            Signed in as <strong>{user}</strong>
          </span>
          <Link href="/" className="rounded border border-stone-300 px-3 py-1 hover:bg-stone-100">
            Back to chat
          </Link>
        </nav>
      </header>

      <p role="note" className="rounded border border-amber-300 bg-amber-50 px-3 py-2 text-sm">
        Admin view: this shows who a document is shared with, even when the person asked about
        can&apos;t see it. Every lookup is recorded in the audit log under your name.
      </p>

      <form onSubmit={submit} className="flex flex-wrap items-end gap-3">
        <label className="flex flex-col gap-1 text-sm">
          Username
          <input
            value={subject}
            onChange={(e) => setSubject(e.target.value)}
            maxLength={64}
            placeholder="bob"
            autoComplete="off"
            className="rounded border border-stone-300 px-3 py-2"
          />
        </label>
        <label className="flex flex-1 flex-col gap-1 text-sm">
          Document slug
          <input
            value={document}
            onChange={(e) => setDocument(e.target.value)}
            maxLength={200}
            placeholder="hr-hiring-plan"
            autoComplete="off"
            className="rounded border border-stone-300 px-3 py-2"
          />
        </label>
        <button
          type="submit"
          disabled={state.kind === "busy"}
          className="rounded bg-stone-900 px-4 py-2 text-white hover:bg-stone-700 disabled:opacity-50"
        >
          Explain
        </button>
      </form>

      <section aria-live="polite" aria-label="Explanation">
        {state.kind === "error" && (
          <p role="alert" className="text-red-700">
            {state.message}
          </p>
        )}
        {state.kind === "done" && <Result result={state.result} />}
      </section>
    </main>
  );
}

function Result({ result }: { result: Explanation }) {
  const onList = new Set(result.shared_with);
  return (
    <div className="flex flex-col gap-4 rounded-lg border border-stone-200 bg-white p-4">
      <p className="text-lg">
        <strong>{result.user}</strong> → <code>{result.document}</code>:{" "}
        <span className={result.allowed ? "font-semibold text-green-800" : "font-semibold text-red-800"}>
          {result.allowed ? "can see it" : "can't see it"}
        </span>
      </p>

      <div>
        <h2 className="text-sm font-semibold uppercase tracking-wide text-stone-500">Shared with</h2>
        <p>{result.shared_with.length ? result.shared_with.join(", ") : "nobody"}</p>
      </div>

      <div>
        <h2 className="text-sm font-semibold uppercase tracking-wide text-stone-500">Because</h2>
        {result.allowed ? (
          <ul className="list-disc pl-5">
            {result.matches.map((m) => (
              <li key={m.name}>
                {chain(m)} <span className="text-stone-500">(on the access list)</span>
              </li>
            ))}
          </ul>
        ) : (
          <p>{result.reason}</p>
        )}
      </div>

      <div>
        <h2 className="text-sm font-semibold uppercase tracking-wide text-stone-500">
          {result.user} acts as
        </h2>
        <ul className="flex flex-col gap-1 text-sm">
          {result.acts_as.map((p) => (
            <li key={p.name} className={onList.has(p.name) ? "font-semibold text-green-800" : ""}>
              {p.name} <span className="text-stone-500">({p.kind === "user" ? "the user" : chain(p)})</span>
            </li>
          ))}
        </ul>
      </div>
    </div>
  );
}
