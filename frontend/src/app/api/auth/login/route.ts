import { login } from "@/lib/auth";
import { withConfig } from "@/lib/route-config";

export const dynamic = "force-dynamic";

export const GET = (request: Request) => withConfig((c) => login(request, c));
