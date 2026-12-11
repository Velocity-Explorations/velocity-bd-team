import { NextResponse } from "next/server";
import { callText } from "@/lib/queries";

export const dynamic = "force-dynamic";

const NO_STORE = { "cache-control": "no-store" };

/**
 * A call's whole text as its scanner keeps it (PRO-961), read when someone opens it in the row's reasons panel: a page of
 * calls would otherwise carry each one's, up to 50,000 characters. Anyone who can open the page sees its start there.
 */
export async function GET(request: Request) {
  const callId = (new URL(request.url).searchParams.get("call") ?? "").slice(0, 300);
  const text = callId ? await callText(callId) : null;
  if (text === null) return NextResponse.json({ error: "No such call." }, { status: 404, headers: NO_STORE });
  return NextResponse.json({ text }, { headers: NO_STORE });
}
