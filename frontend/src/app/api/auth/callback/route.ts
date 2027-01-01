import { callback } from "@/lib/auth";
import { withConfig } from "@/lib/route-config";

export const dynamic = "force-dynamic";
// Room for the code exchange with a just-woken Keycloak (TOKEN_TIMEOUT_MS) and a little more.
export const maxDuration = 60; // the free plan's ceiling without Fluid compute

export const GET = (request: Request) => withConfig((c) => callback(request, c));
