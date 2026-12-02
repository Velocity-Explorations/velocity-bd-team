"use client";

// A draft's next blocker on Proposals, Drafting (RS1, PRO-895), for its owner: Enter, or leaving the box after a change,
// saves it; an empty box clears it.

import { useRef } from "react";
import { setBlockerAction } from "@/app/actions";
import { BLOCKER_MAX } from "@/lib/stages";

export function BlockerField({ callId, value, returnTo, title }: { callId: string; value: string; returnTo: string; title: string }) {
  const sent = useRef(false);
  return (
    <form action={setBlockerAction} className="blocker-form" onSubmit={() => { sent.current = true; }}>
      <input type="hidden" name="call_id" value={callId} />
      <input type="hidden" name="return_to" value={returnTo} />
      <label className="sr-only" htmlFor={`blocker-${callId}`}>Next blocker for {title}</label>
      <input
        id={`blocker-${callId}`}
        type="text"
        name="blocker"
        defaultValue={value}
        maxLength={BLOCKER_MAX}
        placeholder="What it waits on"
        onBlur={(event) => {
          if (!sent.current && event.currentTarget.value.trim() !== value) event.currentTarget.form?.requestSubmit();
        }}
      />
    </form>
  );
}
