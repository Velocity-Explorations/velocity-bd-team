// What a draft that has stopped needs from its owner (PRO-974, David, 10 Dec 2026: "tell them where everything is at and what
// needs their attention, approval, feedback"): where it got to and why it stopped, what to decide, what to supply, the next
// tasks, what is still wrong after the rounds, and the dates. slack/workspace.py says the short version in #bd-team. No
// imports, so `node --test` can load it directly; components/NeedsYou.tsx gathers what it takes.

const TASKS = 4;
const WRONG = 4;

export type NeedsInput = {
  step: { name: string; label: string; state: string; error: string | null };
  gate: { name: string; word: string; unread: boolean } | null;   // what the last color team of the step found
  brief: string | null;                                           // what the Go or no-go brief recommends, in words
  mode: string;
  budget: number;
  proposed: number;                                        // the reviewers' changes still to decide
  open: { findings: string[]; claims: string[]; placeholders: Record<string, number> };   // lib/workspace.ts stillOpen
  checklist: { id: number; text: string; owner: string | null; due_date: string | null; done: number; origin: string }[];
  submitBy: string | null;
  due: string | null;
  today: string;
};

export type Needs = {
  why: string;
  decide: string[];
  supply: string[];
  wrong: { items: string[]; more: number };
  tasks: { items: { id: number; text: string; who: string | null; due: string | null; late: boolean }[]; more: number };
  dates: { label: string; date: string }[];
};

/** Each kind of placeholder as what a person gives for it: one, several. */
const KINDS: [string, string, string][] = [
  ["NEEDS INPUT", "input", "inputs"], ["NEEDS FACT", "company fact", "company facts"], ["NEEDS EVIDENCE", "source for a claim", "sources for claims"],
  ["PERSON WRITES", "passage in a person's own words", "passages in a person's own words"], ["other", "other note to clear", "other notes to clear"]];

function why(input: NeedsInput): { why: string; decide: string[] } {
  const { step, gate, brief, mode } = input;
  const label = step.label;
  if (step.state === "failed") return { why: `${label} failed: ${step.error || "no reason was recorded"}`, decide: ["Retry it, once the reason is dealt with."] };
  if (step.state === "blocked") {
    return { why: `It has reached its $${Math.round(input.budget).toLocaleString("en-US")} cap at ${label}.`, decide: ["Raise the cap, or stop the draft."] };
  }
  if (step.name === "submit") {
    return { why: "It has reached its submission packet. Nothing has been sent: only its owner can submit it.",
      decide: ["Submit it on the portal, or send it back to a step to use what has been added since."] };
  }
  if (step.name === "go_no_go") {
    const stopped = mode === "auto" ? (brief ? `Auto stopped here, since the brief recommends ${brief}.` : "Auto stopped here, since nobody could read what the brief recommends.")
      : `Go or no-go is ready.${brief ? ` The brief recommends ${brief}.` : ""}`;
    return { why: stopped, decide: ["Go, Go with conditions, or No-go."] };
  }
  const reviews = step.name === "reviews";
  const ready = `${step.name === "outline" ? "The " : ""}${label} ${label.endsWith("s") ? "are" : "is"} ready`;
  const decide = [reviews ? "Approve the draft, or ask for changes." : "Approve it, or ask for changes."];
  if (reviews && gate?.word === "no-bid" && mode === "auto") return { why: `Auto stopped here, since the ${gate.name} says no-bid.`, decide };
  if (reviews && input.proposed) {
    decide[0] = `Accept, reject or edit the ${input.proposed} ${input.proposed === 1 ? "change" : "changes"} still to decide, then approve the draft or ask for changes.`;
  }
  if (!gate || gate.unread) return { why: `${ready}.`, decide };
  const found = gate.word === "passed" ? "passed it" : reviews ? `recommends ${gate.word}` : `found ${gate.word}`;
  return { why: `${ready}, and the ${gate.name} ${found}.`, decide };
}

/** What a draft that waits for its owner needs from people, most pressing first in each part. */
export function needsYou(input: NeedsInput): Needs {
  const left = input.open.placeholders;
  const wrong = [...input.open.claims.map((c) => `No fact behind it: ${c}`), ...input.open.findings];
  // Final checks' own items only count the placeholders, which are under what to supply
  const open = input.checklist.filter((i) => !i.done && i.origin !== "final");
  const sorted = [...open].sort((a, b) => (a.due_date ?? "9999").localeCompare(b.due_date ?? "9999") || a.id - b.id);
  return {
    ...why(input),
    supply: KINDS.flatMap(([kind, one, several]) => (left[kind] ? [`${left[kind]} ${left[kind] === 1 ? one : several}`] : [])),
    wrong: { items: wrong.slice(0, WRONG), more: Math.max(0, wrong.length - WRONG) },
    tasks: {
      items: sorted.filter((i) => i.due_date).slice(0, TASKS).map((i) => ({ id: i.id, text: i.text, who: i.owner, due: i.due_date, late: (i.due_date ?? "") < input.today })),
      more: Math.max(0, open.length - Math.min(TASKS, open.filter((i) => i.due_date).length)),
    },
    dates: [...(input.submitBy ? [{ label: "Submit by", date: input.submitBy }] : []), ...(input.due ? [{ label: "Due", date: input.due }] : [])],
  };
}
