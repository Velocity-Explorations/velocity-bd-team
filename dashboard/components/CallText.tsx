"use client";

import { ChevronRight } from "lucide-react";
import { useState } from "react";
import { textLine } from "@/lib/description";

/** The call's whole text in its reasons panel (PRO-961), read from /api/calltext the first time it is opened. */
export function CallText({ callId }: { callId: string }) {
  const [text, setText] = useState<string | null>(null);
  const [state, setState] = useState<"" | "reading" | "failed">("");

  const read = async () => {
    if (text !== null || state === "reading") return;
    setState("reading");
    try {
      const reply = await fetch(`/api/calltext?call=${encodeURIComponent(callId)}`, { cache: "no-store" });
      if (!reply.ok) throw new Error(String(reply.status));
      setText(((await reply.json()) as { text?: string }).text ?? "");
      setState("");
    } catch {
      setState("failed");
    }
  };

  return (
    <details className="call-text" onToggle={(event) => (event.currentTarget.open ? void read() : undefined)}>
      <summary>
        <ChevronRight className="ws-chev" aria-hidden="true" />
        <span className="menu-title">The call&apos;s text</span>
        {text ? <span className="call-text-line">{textLine(text)}</span> : null}
      </summary>
      {state === "reading" ? <p className="muted" role="status">Reading the text.</p> : null}
      {state === "failed" ? (
        <p className="muted" role="status">
          The text could not be read. <button type="button" className="btn-text" onClick={() => void read()}>Try again</button>
        </p>
      ) : null}
      {text ? <div className="call-text-body" tabIndex={0} role="region" aria-label="The call's text">{text}</div> : null}
      {text === "" ? <p className="muted">The portal gives no text for this call.</p> : null}
    </details>
  );
}
