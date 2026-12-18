import { callback } from "@/lib/auth";
import { withConfig } from "@/lib/route-config";

export const dynamic = "force-dynamic";

export const GET = (request: Request) => withConfig((c) => callback(request, c));
