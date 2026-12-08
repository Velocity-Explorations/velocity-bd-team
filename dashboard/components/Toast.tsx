"use client";

import { X } from "lucide-react";
import { useState } from "react";

/**
 * A one-off confirmation after an action (layout v2, WV4): fixed at the bottom right, "Done" and the sentence, until
 * dismissed or the page is left. There is no timer, since people read at different speeds (assumption B8). Dismiss
 * also drops the notice from the address, so a reload does not bring it back. Key it by its text, so a new notice
 * opens again. Errors stay in the page, beside the action that failed.
 */
export function Toast({ text }: { text: string }) {
  const [open, setOpen] = useState(true);
  if (!open) return null;
  const dismiss = () => {
    setOpen(false);
    const url = new URL(window.location.href);
    url.searchParams.delete("notice");
    window.history.replaceState(window.history.state, "", url);
  };
  return (
    <div className="ws-toast" role="status">
      <span className="ws-toast-word">Done</span>
      <span className="ws-toast-text">{text}</span>
      <button type="button" className="ws-toast-close" aria-label="Dismiss" onClick={dismiss}>
        <X aria-hidden="true" />
      </button>
    </div>
  );
}
