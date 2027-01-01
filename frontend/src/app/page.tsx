import { currentVisitor } from "@/lib/current-user";
import { Chat } from "@/components/Chat";
import { AppHeader, Mark, buttonPrimary, buttonSecondary } from "@/components/Brand";

export const dynamic = "force-dynamic";

const REPO = "https://github.com/ananyap18/Need-To-Know";

// Shared demo accounts (D-070): shown only where NTK_DEMO_PASSWORD is set, i.e. the hosted demo.
const DEMO_LOGINS = [
  ["bob", "Engineering manager"],
  ["alice", "HR business partner"],
] as const;

const STATS = [
  ["0 leaks", "across 4,160 attacks"],
  ["99%", "right doc in the top 5"],
  ["$0", "to run, on free tiers"],
] as const;

const HOW = [
  [
    "The database decides",
    "Every row of document text carries its access list. The app connects as a role that can't bypass Row-Level Security, so a forgotten filter still can't leak.",
  ],
  [
    "The model only sees what you may",
    "Search runs as you. The AI gets just those passages and must cite them. A hidden document gets the same reply as one that doesn't exist.",
  ],
  [
    "Then it gets attacked",
    "Thousands of attacks per release: rephrasings, existence probes, prompt injection, multi-turn tricks, other people's pay. One leak fails the build.",
  ],
] as const;

export default async function Home({ searchParams }: { searchParams: Promise<{ error?: string }> }) {
  const { config, user, setupProblem } = await currentVisitor();
  const demoPassword = process.env.NTK_DEMO_PASSWORD;
  if (user) return <Chat user={user} personas={config?.viewAs ?? []} />;

  const { error } = await searchParams;
  return (
    <>
      <AppHeader>
        <a href={REPO} className="text-sm text-stone-600 hover:text-stone-900">
          GitHub
        </a>
      </AppHeader>
      <main className="mx-auto grid max-w-6xl gap-14 px-4 pt-14 pb-20 sm:px-6 lg:grid-cols-[1.05fr_1fr] lg:items-center lg:pt-24">
        <section className="flex flex-col gap-6">
          <p className="w-fit rounded-full border border-emerald-200 bg-emerald-50 px-3 py-1 text-xs font-medium text-emerald-800">
            Permission-aware AI search · open source
          </p>
          <h1 className="text-4xl font-semibold tracking-tight text-balance text-stone-900 sm:text-5xl">
            Ask the company anything. Hear only what you&apos;re cleared to know.
          </h1>
          <p className="max-w-xl text-lg text-pretty text-stone-600">
            NeedToKnow answers questions from Acme&apos;s documents, code and tickets. Postgres
            Row-Level Security decides what each person may read before any AI model sees a word,
            and a built-in leak tester attacks it to prove nothing slips through.
          </p>

          {setupProblem ? (
            <p role="alert" className="text-red-700">
              Sign-in isn&apos;t set up on this server yet.
            </p>
          ) : (
            <div className="flex flex-col gap-3">
              {error === "signin" && (
                <p role="alert" className="w-fit rounded-lg bg-red-50 px-3 py-2 text-sm text-red-800">
                  Sign-in didn&apos;t work. Please try again.
                </p>
              )}
              <div className="flex flex-wrap items-center gap-3">
                <a href="/api/auth/login" className={`${buttonPrimary} px-5 py-2.5`}>
                  Sign in
                </a>
                <a href={REPO} className={`${buttonSecondary} px-4 py-2.5`}>
                  Read the code
                </a>
              </div>
              {demoPassword && (
                <div aria-label="Demo logins" className="w-fit rounded-xl border border-stone-200 bg-white px-4 py-3 text-sm text-stone-600">
                  <p className="font-medium text-stone-900">Try it as two different people</p>
                  <ul className="mt-1.5 flex flex-col gap-1">
                    {DEMO_LOGINS.map(([name, role]) => (
                      <li key={name}>
                        <code className="rounded bg-stone-100 px-1.5 py-0.5 text-stone-900">{name}</code>{" "}
                        <span className="text-stone-500">({role})</span>
                      </li>
                    ))}
                  </ul>
                  <p className="mt-1.5">
                    Password for both:{" "}
                    <code className="rounded bg-stone-100 px-1.5 py-0.5 text-stone-900">{demoPassword}</code>
                  </p>
                </div>
              )}
              <p className="text-xs text-stone-500">
                Free hosting: after a quiet spell, the first request can take a few minutes while the servers wake.
              </p>
            </div>
          )}

          <dl className="mt-2 grid max-w-xl grid-cols-3 gap-4 border-t border-stone-200 pt-6">
            {STATS.map(([value, label]) => (
              <div key={label} className="flex flex-col-reverse">
                <dt className="text-sm text-stone-500">{label}</dt>
                <dd className="text-2xl font-semibold tracking-tight text-stone-900">{value}</dd>
              </div>
            ))}
          </dl>
        </section>

        <SameQuestion />
      </main>

      <section className="border-t border-stone-200 bg-white">
        <div className="mx-auto grid max-w-6xl gap-10 px-4 py-14 sm:grid-cols-3 sm:px-6">
          {HOW.map(([title, text], i) => (
            <div key={title} className="flex flex-col gap-2">
              <span className="text-sm font-semibold text-emerald-700">0{i + 1}</span>
              <h2 className="font-semibold text-stone-900">{title}</h2>
              <p className="text-sm leading-relaxed text-stone-600">{text}</p>
            </div>
          ))}
        </div>
      </section>
    </>
  );
}

/** The idea at a glance: one search, two people, two different sets of sources (from a real run). */
function SameQuestion() {
  const people = [
    {
      name: "bob",
      role: "Engineering Manager, Platform",
      sources: ["All-hands notes, April 2025", "All-hands notes, February 2026", "All-hands notes, October 2025"],
      note: "The hiring plan never reaches the model.",
    },
    {
      name: "alice",
      role: "HR Business Partner",
      sources: ["Hiring plan 2027"],
      note: "Answered from the plan, with citations.",
    },
  ];
  return (
    <figure className="flex flex-col gap-3">
      <div className="rounded-2xl border border-stone-200 bg-white p-5 shadow-sm sm:p-6">
        <div className="flex items-center gap-2 border-b border-stone-100 pb-4">
          <Mark className="size-5" />
          <span className="text-sm text-stone-500">One search, two people</span>
        </div>
        <p className="mt-4 ml-auto w-fit rounded-2xl rounded-br-md bg-stone-900 px-4 py-2 text-sm text-white">
          hiring plan
        </p>
        <div className="mt-5 grid gap-3 sm:grid-cols-2">
          {people.map((p) => (
            <div key={p.name} className="rounded-xl border border-stone-200 bg-stone-50 p-4">
              <div className="flex items-center gap-2">
                <span
                  aria-hidden="true"
                  className="grid size-7 place-items-center rounded-full bg-emerald-100 text-xs font-semibold uppercase text-emerald-800"
                >
                  {p.name[0]}
                </span>
                <div className="leading-tight">
                  <div className="text-sm font-medium text-stone-900">{p.name}</div>
                  <div className="text-xs text-stone-500">{p.role}</div>
                </div>
              </div>
              <p className="mt-3 text-[0.7rem] font-semibold uppercase tracking-wide text-stone-400">Sources</p>
              <ul className="mt-1.5 flex flex-col gap-1.5">
                {p.sources.map((s) => (
                  <li key={s} className="flex items-center gap-2 text-xs text-stone-700">
                    <span className="size-1.5 shrink-0 rounded-full bg-emerald-600" aria-hidden="true" />
                    {s}
                  </li>
                ))}
              </ul>
              <p className="mt-3 border-t border-stone-200 pt-3 text-xs text-stone-500">{p.note}</p>
            </div>
          ))}
        </div>
      </div>
      <figcaption className="text-center text-xs text-stone-500">
        From a real run of this demo: bob&apos;s sources never include the plan.
      </figcaption>
    </figure>
  );
}
