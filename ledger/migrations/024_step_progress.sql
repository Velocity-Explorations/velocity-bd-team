-- 024_step_progress: where a running step has got to (PRO-927, David, 7 Dec 2026). While the worker runs a step it
-- records the phase it is in (reading the record, each model call by its label, saving to Drive), its place among the
-- step's phases and when it began, what the step has spent so far, and each finished phase's label, seconds and cost
-- as JSON, which the workspace's estimates learn from. All NULL until the worker writes them; only shown, never used
-- to decide anything. cost_usd stays the step's cost, added when the step ends.

ALTER TABLE pursuit_steps ADD COLUMN phase TEXT;
ALTER TABLE pursuit_steps ADD COLUMN phase_index INTEGER;
ALTER TABLE pursuit_steps ADD COLUMN phase_count INTEGER;
ALTER TABLE pursuit_steps ADD COLUMN phase_at TEXT;
ALTER TABLE pursuit_steps ADD COLUMN spent_usd REAL;
ALTER TABLE pursuit_steps ADD COLUMN phases TEXT;
