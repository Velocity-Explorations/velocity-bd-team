-- 025_draft_mode: how far a draft runs before it stops for its owner (PRO-969, David, 10 Dec 2026). manual stops after
-- every step; semi_auto after each color team review, at Go or no-go and at Submit; auto at Submit, and where the work
-- says not to bid. The owner sets it at Start the draft and changes it at any step. NULL on a draft started before this
-- migration, which keeps what its approval_mode meant: every_step is manual, key_gates is semi_auto.

ALTER TABLE pursuits ADD COLUMN mode TEXT CHECK (mode IS NULL OR mode IN ('manual', 'semi_auto', 'auto'));
