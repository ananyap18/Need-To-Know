import { explain } from "@/lib/explain";
import { withConfig } from "@/lib/route-config";

export const dynamic = "force-dynamic";

export const POST = (request: Request) => withConfig((c) => explain(request, c));
