import { NextResponse } from "next/server";
import { liveWorkspace } from "@/lib/queries";

export const dynamic = "force-dynamic";

const NO_STORE = { "cache-control": "no-store" };

/**
 * The workspace's live view reads a draft's steps, the worker's queue and the usual times here every 10 seconds while a
 * step waits or runs (PRO-927). It says no more than the workspace page itself, which anyone who can open the page sees:
 * step names, states and times, never a call's title or a document.
 */
export async function GET(request: Request) {
  const callId = (new URL(request.url).searchParams.get("call") ?? "").slice(0, 300);
  const data = callId ? await liveWorkspace(callId) : null;
  if (!data) return NextResponse.json({ error: "No draft for that call." }, { status: 404, headers: NO_STORE });
  return NextResponse.json(data, { headers: NO_STORE });
}
