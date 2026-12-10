// A draft's review stage (Shaun's round, spec RS1 and RS2, PRO-895): the seven gates of Shaun's color team white paper,
// in its order, set by hand on Proposals, Drafting for now and by the color team agents later. Submitted is not a stage:
// it is the pursuit's state, recorded by Mark submitted at the Submit gate. The list and the blocker's limit mirror
// ledger/queries.py (tests/test_review_stage.py holds them equal). No imports, so `node --test` can load it directly.

export const REVIEW_STAGES = ["blue", "black_hat", "pink", "red", "green", "gold", "white_glove"] as const;

export type ReviewStage = (typeof REVIEW_STAGES)[number];

const LABELS: Record<ReviewStage, [string, string]> = {
  blue: ["Blue team", "Blue"],
  black_hat: ["Black hat", "Black hat"],
  pink: ["Pink team", "Pink"],
  red: ["Red team", "Red"],
  green: ["Green team", "Green"],
  gold: ["Gold team", "Gold"],
  white_glove: ["White glove", "White glove"],
};

/** The most a blocker holds, as the ledger's set_blocker allows. */
export const BLOCKER_MAX = 300;

export function isStage(value: unknown): value is ReviewStage {
  return typeof value === "string" && (REVIEW_STAGES as readonly string[]).includes(value);
}

/** The stage's name in words; "Not started" before the first gate. */
export function stageLabel(stage: string | null | undefined): string {
  return isStage(stage) ? LABELS[stage][0] : "Not started";
}

/** The gate after this one, one at a time; null after the last, where Mark submitted takes over. */
export function nextStage(stage: string | null | undefined): ReviewStage | null {
  if (!isStage(stage)) return REVIEW_STAGES[0];
  const at = REVIEW_STAGES.indexOf(stage);
  return at + 1 < REVIEW_STAGES.length ? REVIEW_STAGES[at + 1] : null;
}

/** The owner's button: "Move to blue team", or "Mark submitted" after the last gate. */
export function nextStageLabel(stage: string | null | undefined): string {
  const next = nextStage(stage);
  return next ? `Move to ${LABELS[next][0].toLowerCase()}` : "Mark submitted";
}

export type TrackGate = { key: ReviewStage; label: string; short: string; done: boolean; now: boolean };

/** The track: every gate, filled up to the current one, which is marked. */
export function stageTrack(stage: string | null | undefined): TrackGate[] {
  const at = isStage(stage) ? REVIEW_STAGES.indexOf(stage) : -1;
  return REVIEW_STAGES.map((key, i) => ({ key, label: LABELS[key][0], short: LABELS[key][1], done: i <= at, now: i === at }));
}

/**
 * Where each gate sits in the workspace (PRO-926, David, 7 Dec 2026): the stage of the track, the step that runs it,
 * whether it is built, and its row in the step list (layout v2, WV8). Black hat and Green team wait on the open
 * questions in docs/plans/color-team.md, so they have no step yet and are not drawn until built.
 */
export const GATE_PLACES: Record<ReviewStage, { stage: string; step: string | null; built: boolean; where: string; row: string }> = {
  blue: { stage: "qualify", step: "alignment", built: true, where: "at the end of Alignment", row: "Blue team review" },
  black_hat: { stage: "qualify", step: null, built: false, where: "after Alignment and before Go or no-go", row: "Black hat review" },
  pink: { stage: "plan", step: "outline", built: true, where: "at the end of the Outline", row: "Pink team review" },
  red: { stage: "review", step: "reviews", built: true, where: "in Reviews, as the two evaluators", row: "Red team scoring" },
  green: { stage: "review", step: "reviews", built: false, where: "after the Red team and before the Gold team", row: "Green team review" },
  gold: { stage: "review", step: "reviews", built: true, where: "at the end of Reviews", row: "Gold team decision" },
  white_glove: { stage: "finalize", step: "final", built: true, where: "at the end of Final checks", row: "White glove review" },
};

export type GateState = "passed" | "next" | "later" | "not built";
export type GateTag = { key: ReviewStage; label: string; short: string; state: GateState; title: string };

const STATE_WORDS: Record<GateState, string> = { passed: "passed", next: "next", later: "later", "not built": "not built yet" };

/** Every gate with its state: passed up to the review stage, next for the first built gate after it, later for the rest;
 *  Black hat and Green team are not built yet whatever the stage. The title says where the gate runs. */
export function gateTags(stage: string | null | undefined): GateTag[] {
  const at = isStage(stage) ? REVIEW_STAGES.indexOf(stage) : -1;
  let nextFound = false;
  return REVIEW_STAGES.map((key, i) => {
    const place = GATE_PLACES[key];
    let state: GateState;
    if (!place.built) state = "not built";
    else if (i <= at) state = "passed";
    else if (!nextFound) {
      state = "next";
      nextFound = true;
    } else state = "later";
    const where = place.built ? place.where : `planned ${place.where}`;
    return { key, label: LABELS[key][0], short: LABELS[key][1], state, title: `${LABELS[key][0]}: ${STATE_WORDS[state]}, ${where}` };
  });
}

/** The state of a gate in words, for screen readers beside its colored dot. */
export function gateStateWords(state: GateState): string {
  return STATE_WORDS[state];
}

/** The gates under one stage of the track, in order, built or not. */
export function gatesOfStage(tags: GateTag[], stage: string): GateTag[] {
  return tags.filter((t) => GATE_PLACES[t.key].stage === stage);
}

/** The gates the step list's track draws under a stage (layout v2, WV6): the built ones; Black hat and Green team appear
 *  in their stage once built, with no other change. */
export function trackGates(tags: GateTag[], stage: string): GateTag[] {
  return gatesOfStage(tags, stage).filter((t) => t.state !== "not built");
}

/** What a step's gate found, as one sentence after Your call (layout v2, WV11): "The Pink team passed it." */
export function gateSentence(gate: ReviewStage, result: { word: string; unread: boolean }): string {
  const name = LABELS[gate][0];
  if (result.unread) return `Read the ${name}'s review.`;
  if (result.word === "passed") return `The ${name} passed it.`;
  return gate === "gold" ? `The ${name} recommends ${result.word}.` : `The ${name} found ${result.word}.`;
}

/** The review stage a draft returns to when it goes back to a step (PRO-976): the last built gate that runs before it, or
 *  null before the first; `steps` in their order. ledger/queries.py's send_back does the same. */
export function stageBefore(step: string, steps: string[]): ReviewStage | null {
  const at = steps.indexOf(step);
  return REVIEW_STAGES.filter((key) => GATE_PLACES[key].built && steps.indexOf(GATE_PLACES[key].step ?? "") < at).at(-1) ?? null;
}

/** The built gates a step runs, in order, each a row after the step in the step list (WV8). */
export function gateRowsAfter(step: string): ReviewStage[] {
  return REVIEW_STAGES.filter((key) => GATE_PLACES[key].built && GATE_PLACES[key].step === step);
}

/** Home's Drafting card (H2, PRO-899): how many drafts stand at each stage, Not started first, then the gates in order,
 *  leaving out the empty ones. */
export function stageCounts(stages: (string | null | undefined)[]): { key: string; label: string; count: number }[] {
  const out: { key: string; label: string; count: number }[] = [];
  const unstarted = stages.filter((s) => !isStage(s)).length;
  if (unstarted) out.push({ key: "not-started", label: "Not started", count: unstarted });
  for (const stage of REVIEW_STAGES) {
    const count = stages.filter((s) => s === stage).length;
    if (count) out.push({ key: stage, label: stageLabel(stage), count });
  }
  return out;
}
