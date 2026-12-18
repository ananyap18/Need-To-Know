import { logout } from "@/lib/auth";
import { withConfig } from "@/lib/route-config";

export const dynamic = "force-dynamic";

export const POST = (request: Request) => withConfig((c) => logout(request, c));
