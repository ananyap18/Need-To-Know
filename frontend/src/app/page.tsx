import { cookies } from "next/headers";
import { sessionFromCookie } from "@/lib/auth";
import { ConfigError, readConfig } from "@/lib/config";
import { SESSION_COOKIE } from "@/lib/cookies";
import { Chat } from "@/components/Chat";

export const dynamic = "force-dynamic";

export default async function Home({ searchParams }: { searchParams: Promise<{ error?: string }> }) {
  let user: string | null = null;
  let personas: string[] = [];
  let setupProblem = false;
  try {
    const config = readConfig();
    personas = config.viewAs;
    const sealed = (await cookies()).get(SESSION_COOKIE)?.value;
    user = sealed ? (sessionFromCookie(`${SESSION_COOKIE}=${sealed}`, config)?.user ?? null) : null;
  } catch (error) {
    setupProblem = error instanceof ConfigError;
    if (!setupProblem) throw error;
  }
  if (user) return <Chat user={user} personas={personas} />;

  const { error } = await searchParams;
  return (
    <main className="mx-auto flex max-w-2xl flex-col gap-4 px-6 py-24">
      <h1 className="text-3xl font-semibold tracking-tight">NeedToKnow</h1>
      <p className="text-stone-600">
        Ask questions about Acme&apos;s documents. Answers only come from what you&apos;re allowed to see.
      </p>
      {setupProblem ? (
        <p role="alert" className="text-red-700">
          Sign-in isn&apos;t set up on this server yet.
        </p>
      ) : (
        <>
          {error === "signin" && (
            <p role="alert" className="text-red-700">
              Sign-in didn&apos;t work. Please try again.
            </p>
          )}
          <a href="/api/auth/login" className="w-fit rounded bg-stone-900 px-4 py-2 text-white hover:bg-stone-700">
            Sign in
          </a>
        </>
      )}
    </main>
  );
}
