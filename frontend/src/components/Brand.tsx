import Link from "next/link";
import type { ReactNode } from "react";

/** The mark: a document with a keyhole, in the accent colour. Decorative; the name is text. */
export function Mark({ className = "size-7" }: { className?: string }) {
  return (
    <svg viewBox="0 0 32 32" aria-hidden="true" className={className}>
      <rect x="4" y="2" width="24" height="28" rx="6" className="fill-emerald-700" />
      <circle cx="16" cy="13.5" r="4" className="fill-white" />
      <path d="M14.2 16.5h3.6l1.2 7h-6z" className="fill-white" />
    </svg>
  );
}

export function Wordmark() {
  return (
    <Link href="/" className="flex items-center gap-2.5 rounded-md focus-visible:outline-2 focus-visible:outline-emerald-600">
      <Mark />
      <span className="text-[1.05rem] font-semibold tracking-tight text-stone-900">NeedToKnow</span>
    </Link>
  );
}

/** Who is signed in: an initial and "Signed in as <name>" in one element (the e2e tests read it). */
export function Identity({ user }: { user: string }) {
  return (
    <span className="flex items-center gap-2 text-sm text-stone-500">
      <span
        aria-hidden="true"
        className="grid size-7 place-items-center rounded-full bg-emerald-100 text-xs font-semibold uppercase text-emerald-800"
      >
        {user.slice(0, 1)}
      </span>
      <span>
        Signed in as <strong className="font-medium text-stone-900">{user}</strong>
      </span>
    </span>
  );
}

export function AppHeader({ children }: { children?: ReactNode }) {
  return (
    <header className="sticky top-0 z-10 border-b border-stone-200/80 bg-stone-50/85 backdrop-blur">
      <div className="mx-auto flex h-16 max-w-6xl items-center justify-between gap-4 px-4 sm:px-6">
        <Wordmark />
        <div className="flex items-center gap-2 sm:gap-4">{children}</div>
      </div>
    </header>
  );
}

export const buttonSecondary =
  "rounded-lg border border-stone-300 bg-white px-3 py-1.5 text-sm font-medium text-stone-700 shadow-xs transition hover:border-stone-400 hover:text-stone-900 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-emerald-600";

export const buttonPrimary =
  "rounded-lg bg-stone-900 px-4 py-2 text-sm font-medium text-white shadow-sm transition hover:bg-stone-700 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-emerald-600 disabled:cursor-not-allowed disabled:opacity-50";
