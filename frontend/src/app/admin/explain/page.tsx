import { redirect } from "next/navigation";
import { Explainer } from "@/components/Explainer";
import { currentVisitor } from "@/lib/current-user";

export const dynamic = "force-dynamic";

/** Anyone signed in may open the page; only search admins get answers (the API decides). */
export default async function ExplainPage({
  searchParams,
}: {
  searchParams: Promise<{ user?: string | string[]; doc?: string | string[] }>;
}) {
  const { user } = await currentVisitor();
  if (!user) redirect("/");
  const params = await searchParams;
  const first = (v: string | string[] | undefined) => (Array.isArray(v) ? v[0] : v) ?? "";
  return <Explainer user={user} initial={{ user: first(params.user), document: first(params.doc) }} />;
}
