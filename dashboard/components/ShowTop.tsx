"use client";

// Show top (RK3, PRO-894): how many of the live ranking show, 5, 10, 15 or 20, kept in the address (?top=). A choice
// applies at once; without scripts, Show applies it.

import { SHOW_TOP } from "@/lib/ranking";

export function ShowTop({ action, kept, top }: { action: string; kept: [string, string][]; top: number }) {
  return (
    <form action={action} method="get" className="show-top">
      {kept.map(([name, value], i) => <input key={`${name}-${i}`} type="hidden" name={name} value={value} />)}
      <label>
        Show top{" "}
        <select name="top" defaultValue={String(top)} aria-label="How many to rank" onChange={(event) => event.currentTarget.form?.requestSubmit()}>
          {SHOW_TOP.map((n) => <option key={n} value={n}>{n}</option>)}
        </select>
      </label>
      <noscript><button type="submit" className="btn">Show</button></noscript>
    </form>
  );
}
