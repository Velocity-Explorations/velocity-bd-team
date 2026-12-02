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
