-- 023_review_stage_and_feedback: Shaun's round (PRO-891, 2 Dec 2026). A draft's review stage, set by hand for now and
-- by the color team agents later, is one of the seven gates of Shaun's color team white paper, in its order: blue,
-- black_hat, pink, red, green, gold, white_glove; NULL until someone sets one. Submitted stays the pursuit's state, set
-- at the Submit gate. The next blocker is free text. call_feedback holds what people say about a call: a note on its
-- rank in Calls, Top 10 (kind rank), or a Good fit, Not a fit or Unsure rating with an optional reason in Automation,
-- Fit review (kind fit). One row per call, person and kind; giving it again replaces that row. Nothing changes a
-- score by it; the weekly review of the fit ratings reads it.

ALTER TABLE pursuits ADD COLUMN review_stage TEXT CHECK (review_stage IS NULL OR review_stage IN ('blue', 'black_hat', 'pink', 'red', 'green', 'gold', 'white_glove'));
ALTER TABLE pursuits ADD COLUMN blocker TEXT;

CREATE TABLE IF NOT EXISTS call_feedback (
  id         INTEGER PRIMARY KEY @@AUTOINCREMENT@@,
  call_id    TEXT NOT NULL REFERENCES calls (id),
  given_by   TEXT NOT NULL,
  kind       TEXT NOT NULL CHECK (kind IN ('rank', 'fit')),
  rating     TEXT CHECK (rating IS NULL OR rating IN ('good_fit', 'not_a_fit', 'unsure')),
  note       TEXT,
  week_of    TEXT NOT NULL,
  given_at   TEXT NOT NULL,
  CHECK ((kind = 'rank' AND rating IS NULL AND note IS NOT NULL) OR (kind = 'fit' AND rating IS NOT NULL)),
  UNIQUE (call_id, given_by, kind)
);

CREATE INDEX IF NOT EXISTS idx_call_feedback_week ON call_feedback (week_of, kind);
