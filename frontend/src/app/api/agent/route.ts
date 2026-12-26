import { askAgent } from "@/lib/ask";
import { withConfig } from "@/lib/route-config";

export const dynamic = "force-dynamic";

export const POST = (request: Request) => withConfig((c) => askAgent(request, c));
