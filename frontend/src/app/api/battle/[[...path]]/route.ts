import { NextRequest, NextResponse } from "next/server";

export const dynamic = "force-dynamic";

const CONTROL_URL = (process.env.SIMULATOR_CONTROL_URL ?? "http://localhost:8000").replace(/\/$/, "");
const ADMIN_API_KEY = process.env.WARGAME_ADMIN_API_KEY ?? "admin-secret-token";

type RouteContext = { params: { path?: string[] } };

/** Forwards battle commands to the simulator control service with the administrator key. */
async function proxyToSimulators(request: NextRequest, { params }: RouteContext) {
  const suffix = (params.path ?? []).map(encodeURIComponent).join("/");
  const target = `${CONTROL_URL}/battle${suffix ? `/${suffix}` : ""}`;
  const body = request.method === "GET" ? undefined : (await request.text()) || undefined;

  try {
    const response = await fetch(target, {
      method: request.method,
      headers: { "X-API-KEY": ADMIN_API_KEY, "Content-Type": "application/json" },
      body,
      cache: "no-store",
    });
    return new NextResponse(await response.text(), {
      status: response.status,
      headers: { "Content-Type": response.headers.get("Content-Type") ?? "application/json" },
    });
  } catch {
    return NextResponse.json({ message: "Сервіс симуляторів недоступний" }, { status: 502 });
  }
}

export { proxyToSimulators as GET, proxyToSimulators as POST };
