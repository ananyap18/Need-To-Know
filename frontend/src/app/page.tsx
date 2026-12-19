import { currentVisitor } from "@/lib/current-user";
import { Chat } from "@/components/Chat";

export const dynamic = "force-dynamic";

export default async function Home({ searchParams }: { searchParams: Promise<{ error?: string }> }) {
  const { config, user, setupProblem } = await currentVisitor();
  if (user) return <Chat user={user} personas={config?.viewAs ?? []} />;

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
