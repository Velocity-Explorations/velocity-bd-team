"use server";

import { createHash } from "node:crypto";
import { revalidatePath } from "next/cache";
import { cookies } from "next/headers";
import { redirect } from "next/navigation";
import { addedNotice, callIdFor, readAdded, type AddErrors, type Added } from "@/lib/addcall";
import { COLUMNS, COLUMNS_COOKIE, hiddenFromForm, hideColumn, readHidden, type TablePage } from "@/lib/columns";
import { signIn, signOut } from "@/auth";
import { MAX_QUESTION, threadIdOk } from "@/lib/ask";
import { NOTICE_KEYS, readChoice, reasonNote, rowAnchor } from "@/lib/decide";
import { readListingChoice } from "@/lib/listing";
import { isRating, sectionOfKey } from "@/lib/fitratings";
import { FIT_NOTE_MAX, isFitChoice } from "@/lib/fitreview";
import { isoNow, zonedToIso } from "@/lib/format";
import { toMode } from "@/lib/modes";
import { safeFrom, SIGNED_IN_COOKIE } from "@/lib/signin";
import { timeZone } from "@/lib/me";
import { aliasesFor } from "@/lib/people";
import { BAR_THEMES, DEFAULT_BAR_THEME } from "@/lib/barthemes";
import { MAX_PICTURE_BYTES, PICTURE_SIZE, sniffImage } from "@/lib/picture";
import { profileFromForm } from "@/lib/profile";
import { FORMATS, startedNotice } from "@/lib/proposals";
import {
  acceptAllChanges,
  addCall,
  addMaterial,
  approveStep,
  askChanges,
  changeBuildsOn,
  askQuestion,
  checkAgain,
  decideChange,
  decideCall,
  decideRequest,
  setTeamListing,
  deleteProfile,
  deletePicture,
  savePicture,
  isChangeDecision,
  markSubmitted,
  noGoStep,
  noNewsYet,
  portals,
  raiseCap,
  removeMaterial,
  recordResult,
  refreshLibrary,
  retryStep,
  sendBack,
  saveProfile,
  setCollaborators,
  setDirection,
  setMode,
  startPursuit,
  tagOptions,
  tickChecklist,
  undoChange,
  workspace,
  type DecideRequestResult,
  type DecideResult,
  type StartResult,
  type WorkspaceResult,
  saveFitRating,
  saveNote,
  type NoteResult,
  hasChat,
  questionWaiting,
  askSuggestion,
  callExists,
  hasSuggestions,
  saveRankFeedback,
  saveFitReview,
  setReviewStage,
  setBlocker,
  closePursuit,
} from "@/lib/queries";
import { isRequestChoice } from "@/lib/requests";
import { decidedNotice, fromQueue, fromRanking, isNoteStamp, safeReturnTo } from "@/lib/text";
import { RANK_FEEDBACK_MAX, weekStart } from "@/lib/ranking";
import { BLOCKER_MAX, stageLabel } from "@/lib/stages";
import { displayTimeZone } from "@/lib/settings";
import { isDecision, isVote, STATUS_LABELS } from "@/lib/values";
import { allowlist, currentViewer, team, VIEWER_COOKIE } from "@/lib/viewer";
import { offeredAngle, parseJson, permissions, stepInfo } from "@/lib/workspace";

const MAX_NOTE_CHARS = 2000;
const MAX_CHANGE_CHARS = 8000;

export type AskResult = { ok: true; id: number; thread: string } | { ok: false; reason: string };

/** A question for Ask Grok (David, 7 Nov 2026), from the panel: it waits in the ledger for run.py --assistant. Called
 *  from the panel's script, so it returns what happened instead of redirecting. */
export async function askGrokAction(input: { question?: unknown; thread?: unknown; page?: unknown }): Promise<AskResult> {
  const viewer = await currentViewer();
  if (!viewer) return { ok: false, reason: "Log in (top right) to ask Grok." };
  const question = String(input?.question ?? "").trim().slice(0, MAX_QUESTION);
  if (!question) return { ok: false, reason: "Type a question first." };
  const thread = typeof input?.thread === "string" ? input.thread : "";
  if (!threadIdOk(thread)) return { ok: false, reason: "Start a new conversation and ask again." };
  const page = safeReturnTo(input?.page, "").slice(0, 300) || null;
  try {
    if (!(await hasChat())) return { ok: false, reason: "Ask Grok is not set up yet." };
    const names = aliasesFor(viewer, allowlist());
    if (await questionWaiting(names)) return { ok: false, reason: "Grok is still answering your last question." };
    return { ok: true, id: await askQuestion(thread, viewer, question, page), thread };
  } catch (err) {
    return { ok: false, reason: `The question did not reach the ledger: ${err instanceof Error ? err.message.slice(0, 160) : "unknown error"}` };
  }
}

export type SuggestResult = { ok: true; id: number } | { ok: false; reason: string };

/** Ask for Start the draft's suggestion for a call (David, 7 Nov 2026): it waits for run.py --assistant, where Claude
 *  makes it. Called from the dialog's script, so it returns what happened instead of redirecting. */
export async function suggestDraftAction(input: { callId?: unknown }): Promise<SuggestResult> {
  const viewer = await currentViewer();
  if (!viewer) return { ok: false, reason: "Log in (top right) to ask for a suggestion." };
  const callId = typeof input?.callId === "string" ? input.callId.trim().slice(0, 300) : "";
  if (!callId) return { ok: false, reason: "Choose a call first." };
  try {
    if (!(await hasSuggestions())) return { ok: false, reason: "Suggestions are not set up yet." };
    if (!(await callExists(callId))) return { ok: false, reason: "That call is not in the ledger." };
    return { ok: true, id: await askSuggestion(callId, viewer) };
  } catch (err) {
    return { ok: false, reason: `The request did not reach the ledger: ${err instanceof Error ? err.message.slice(0, 160) : "unknown error"}` };
  }
}

export type AddCallResult = { ok: true; href: string } | { ok: false; reason?: string; errors?: AddErrors; there?: { title: string; href: string } };

/**
 * Add a call nobody scanned (PRO-985): anyone logged in, from the form on the Calls pages. Called from the form's script, so
 * what was typed stays when something is missing or the call is listed already. It comes back with where the call is.
 */
export async function addCallAction(input: Partial<Record<keyof Added, unknown>>): Promise<AddCallResult> {
  const viewer = await currentViewer();
  if (!viewer) return { ok: false, reason: "Log in (top right) to add a call." };
  const read = readAdded(input ?? {});
  if (!read.ok) return { ok: false, errors: read.errors };
  const found = (title: string, notice = "") => `/calls?${new URLSearchParams({ q: title.slice(0, 120), state: "all", ...(notice ? { notice } : {}) })}`;
  try {
    const id = callIdFor(read.call, (text) => createHash("sha256").update(text).digest("hex"));
    const added = await addCall(id, read.call, viewer);
    if (!added.ok) return { ok: false, there: { title: added.there.title, href: found(added.there.title) } };
    revalidatePath("/", "layout");
    return { ok: true, href: found(added.title, addedNotice(added.title, added.seenAt)) };
  } catch (err) {
    return { ok: false, reason: `The call was not added: ${err instanceof Error ? err.message.slice(0, 160) : "unknown error"}` };
  }
}

function backTo(returnTo: string, key: "notice" | "error", message: string, voted?: string, anchor?: string, row?: string): never {
  const url = new URL(returnTo, "http://dashboard.local");
  for (const name of NOTICE_KEYS) url.searchParams.delete(name);
  url.searchParams.set(key, message);
  if (voted) url.searchParams.set("voted", voted);   // the queue links the notice to the call on All calls
  if (row) url.searchParams.set("row", row);   // the call whose Decide cell says what happened (Task 1, 18 Nov 2026)
  redirect(`${url.pathname}${url.search}${anchor ? `#${anchor}` : ""}`);
}

/** Back to the row a decision was made on (Task 1, 18 Nov 2026): the page scrolls to it and its Decide cell says what
 *  happened, since the notice at the top can be out of view. A call that left the list leaves only the notice. */
function backToRow(returnTo: string, key: "notice" | "error", message: string, id: string, voted?: string): never {
  backTo(returnTo, key, message, voted, rowAnchor(id), id);
}

/**
 * Give feedback on a call's rank (Calls, Top 10's row menu, RK5): a note kept per call and person in call_feedback,
 * dated to this week (a Monday in the dashboard's time zone), which the weekly review of the fit ratings reads. Saving
 * again replaces the person's note. Comes back to the row, which says feedback sent.
 */
export async function rankFeedbackAction(formData: FormData): Promise<void> {
  const returnTo = safeReturnTo(formData.get("return_to"), "/review?view=top10");
  const id = String(formData.get("id") ?? "").trim();
  const note = String(formData.get("note") ?? "").trim();
  if (!id) backTo(returnTo, "error", "Choose a call first.");
  if (!note) backToRow(returnTo, "error", "Write what is wrong with the rank first.", id);
  if (note.length > RANK_FEEDBACK_MAX) backToRow(returnTo, "error", `Feedback is at most ${RANK_FEEDBACK_MAX.toLocaleString("en-US")} characters.`, id);
  const viewer = await currentViewer();
  if (!viewer) backToRow(returnTo, "error", "Log in (top right) before giving feedback.", id);
  let result: Awaited<ReturnType<typeof saveRankFeedback>>;
  try {
    result = await saveRankFeedback({ callId: id, by: viewer, note, weekOf: weekStart(new Date(), displayTimeZone()).day });
  } catch (err) {
    const detail = err instanceof Error ? err.message.slice(0, 160) : "database error";
    backToRow(returnTo, "error", `Could not save the feedback: ${detail}`, id);
  }
  if (!result.ok) backToRow(returnTo, "error", result.reason, id);
  revalidatePath("/review");
  backToRow(returnTo, "notice", `Feedback saved on ${result.title}. The team reads it each week with the fit ratings.`, id);
}

/**
 * Record or change a decision (the review queue's buttons, and the change control on
 * /calls). Writes human_status, human_by and human_at, appends the optional note, and keeps
 * the person's decision in `decisions`. Choosing the decision a call already has, when it is
 * someone else's, adds the viewer's own; so does every queue button while everyone decides
 * every call ("keep"). Otherwise the form carries the decision the page showed ("expected",
 * empty for undecided); if the call changed since, nothing is written.
 */
export async function decide(formData: FormData): Promise<void> {
  const returnTo = safeReturnTo(formData.get("return_to"));
  const id = String(formData.get("id") ?? "").trim();
  const kind = readListingChoice(formData.get("status"));   // Umbrella announcement only, or This is a call (16 Nov 2026)
  if (kind) return tagListing(id, kind, returnTo);
  const choice = readChoice(formData.get("status"));   // Not relevant may carry its reason ("not_relevant:hardware")
  const thenDraft = choice.status === "pursue_draft";   // the Decide menu's Pursue and start the draft (Q9)
  const status = thenDraft ? "pursue" : choice.status;
  const expectedField = String(formData.get("expected") ?? "");
  const typed = String(formData.get("note") ?? "").slice(0, MAX_NOTE_CHARS);
  const words = choice.reason === "other" ? String(formData.get("reason_text") ?? "").trim() || typed : typed;
  const full = reasonNote(choice.reason, words);   // the reason is the note the judges learn from
  const note = full.slice(0, MAX_NOTE_CHARS);
  if (!id || !isVote(status)) backTo(returnTo, "error", "Choose a decision first.");
  if (expectedField && !isDecision(expectedField)) backTo(returnTo, "error", "That form is out of date. Reload and try again.");
  const expected = isDecision(expectedField) ? expectedField : null;
  const keepCallDecision = formData.get("keep") === "1";

  const viewer = await currentViewer();
  if (!viewer) backToRow(returnTo, "error", "Log in (top right) before deciding.", id);

  let result: DecideResult;
  try {
    // The note box saved what it holds as it was typed; when the decision's note carries all of it, that line gives way to the decision's.
    const carried = words === typed && full.length <= MAX_NOTE_CHARS ? typed : "";
    result = await decideCall({ id, status, expected, keepCallDecision, by: viewer, aliases: aliasesFor(viewer, allowlist()), note, typed: carried });
  } catch (err) {
    const detail = err instanceof Error ? err.message.slice(0, 160) : "database error";
    backToRow(returnTo, "error", `Could not save the decision: ${detail}`, id);
  }
  revalidatePath("/", "layout");
  if (result.ok) await rateFitWithDecision(formData, id, viewer, typed);
  if (result.ok) {
    const stays = result.callStatus && result.callStatus !== status ? ` The call stays ${STATUS_LABELS[result.callStatus]}.` : "";
    const ranking = fromRanking(returnTo);   // Calls, Top 10: the live ranking's row menu (RK5)
    const queue = fromQueue(returnTo) && !ranking;
    const notice = result.plan === "clear"   // Unsure on a call whose decision was the person's own
      ? `Unsure: ${result.title}. Your decision is off the call, which waits for the team under Unsure.`
      : ranking && result.plan === "decide"
        ? `${STATUS_LABELS[status]}: ${result.title}.${status === "pursue" ? " It moved to Proposals, To draft." : " It left the ranking."}`
        : decidedNotice(result.plan, STATUS_LABELS[status], result.title, stays, queue);
    if (thenDraft && result.callStatus === "pursue") backTo(`/proposals?start=${encodeURIComponent(id)}`, "notice", `${notice} Start the draft below.`);
    backToRow(returnTo, "notice", notice, id, queue && result.plan !== "note" && result.plan !== "already" ? result.title : undefined);
  }
  backToRow(returnTo, "error", result.reason, id);
}

/**
 * The Decide menu's Fit for Velocity (sitewide v2, CV4; David took B3's default on 9 Dec 2026: optional): saved beside the
 * decision as the week's fit review rating, with the note box's words. A rating left as it was, with no words, is not
 * written again, so an earlier reason stays. The decision stands even if this does not save; it can be given again.
 */
async function rateFitWithDecision(formData: FormData, id: string, by: string, typed: string): Promise<void> {
  const rating = String(formData.get("fit") ?? "").trim();
  const was = String(formData.get("fit_was") ?? "").trim();
  if (!isFitChoice(rating) || (rating === was && !typed.trim())) return;
  try {
    await saveFitReview({ callId: id, by, rating, note: typed.trim().slice(0, FIT_NOTE_MAX), weekOf: weekStart(new Date(), displayTimeZone()).day });
  } catch {
    // the decision is saved; the rating can be given again from the menu
  }
}

/** The Decide menu's listing item: a tag, not a decision, so nothing is voted and the judges learn nothing from it. */
async function tagListing(id: string, listing: "Umbrella" | "Call", returnTo: string): Promise<void> {
  if (!id) backTo(returnTo, "error", "Choose a call first.");
  if (!(await currentViewer())) backTo(returnTo, "error", "Log in (top right) before tagging a call.");
  let result: Awaited<ReturnType<typeof setTeamListing>>;
  try {
    result = await setTeamListing({ id, listing });
  } catch (err) {
    const detail = err instanceof Error ? err.message.slice(0, 160) : "database error";
    backTo(returnTo, "error", `Could not tag the call: ${detail}`);
  }
  revalidatePath("/", "layout");
  if (!result.ok) backTo(returnTo, "error", result.reason);
  backTo(returnTo, "notice", listing === "Umbrella"
    ? `Umbrella announcement only: ${result.title}. It has left Needs review.`
    : `This is a call: ${result.title}. It is back in Needs review if nobody has decided it.`);
}

/**
 * A call's note box (David, 16 Nov 2026): what is typed saves itself under the person signed in, with no decision
 * needed. `at` is the stamp an earlier save from the same box returned, so the box edits its own note. Called from the
 * box's script, so it returns what happened instead of redirecting, and nothing is revalidated: the page would be drawn
 * again at every pause in the typing, and the box already shows the note.
 */
export async function saveNoteAction(input: { callId?: unknown; at?: unknown; text?: unknown }): Promise<NoteResult> {
  const viewer = await currentViewer();
  if (!viewer) return { ok: false, reason: "Log in (top right) before adding a note." };
  const callId = typeof input?.callId === "string" ? input.callId.trim().slice(0, 300) : "";
  if (!callId) return { ok: false, reason: "Choose a call first." };
  const at = isNoteStamp(input?.at) ? input.at : null;
  const text = typeof input?.text === "string" ? input.text.slice(0, MAX_NOTE_CHARS) : "";
  try {
    return await saveNote({ id: callId, by: viewer, at, text });
  } catch (err) {
    return { ok: false, reason: `Could not save the note: ${err instanceof Error ? err.message.slice(0, 160) : "database error"}` };
  }
}

/**
 * Change a rating on the Fit ratings page, or its note, or clear it. The form stays where it is on the page, so a person
 * can work down the list: only a refusal comes back with a message. The worker scores every call again after a change.
 */
export async function saveFitRatingAction(formData: FormData): Promise<void> {
  const key = String(formData.get("key") ?? "").trim();
  const name = String(formData.get("name") ?? "").trim().slice(0, 200);
  const choice = String(formData.get("rating") ?? "");
  const note = String(formData.get("note") ?? "").trim().slice(0, 500);
  const section = sectionOfKey(key);
  if (!section || !name) backTo("/fit", "error", "That form is out of date. Reload and try again.");
  const back = section ? `/fit?section=${section}` : "/fit";   // the tab the row is on (David, 9 Nov 2026)
  if (choice !== "clear" && !isRating(choice)) backTo(back, "error", `Choose a rating for ${name} before saving its note.`, undefined, key, key);
  const viewer = await currentViewer();
  if (!viewer) backTo("/fit", "error", "Log in (top right) before changing a rating.");
  try {
    await saveFitRating({ key, section: section as string, name, rating: choice === "clear" ? null : choice, note, by: viewer });
  } catch (err) {
    const detail = err instanceof Error ? err.message.slice(0, 160) : "database error";
    backTo(back, "error", `Could not save the rating: ${detail}`, undefined, key, key);
  }
  revalidatePath("/fit");
}

/**
 * Approve or reject a change request on /requests. Writes status, decided_by, decided_at
 * and the optional note, only while the request is still proposed.
 */
export async function decideRequestAction(formData: FormData): Promise<void> {
  const returnTo = "/requests";
  const id = Number.parseInt(String(formData.get("id") ?? ""), 10);
  const choice = formData.get("choice");
  const note = String(formData.get("note") ?? "").slice(0, MAX_NOTE_CHARS);
  if (!Number.isInteger(id) || id <= 0 || !isRequestChoice(choice)) backTo(returnTo, "error", "Choose Approve or Reject first.");

  const viewer = await currentViewer();
  if (!viewer) backTo(returnTo, "error", "Log in (top right) before deciding.");

  let result: DecideRequestResult;
  try {
    result = await decideRequest({ id, choice, by: viewer, note });
  } catch (err) {
    const detail = err instanceof Error ? err.message.slice(0, 160) : "database error";
    backTo(returnTo, "error", `Could not save the decision: ${detail}`);
  }
  revalidatePath("/", "layout");
  if (result.ok) {
    backTo(returnTo, "notice", `${choice === "approve" ? "Approved" : "Rejected"} request #${id}: ${result.summary}`);
  }
  backTo(returnTo, "error", result.reason);
}

/** The account menu's Log in and Switch user lists, when DASHBOARD_USERS names more than one person. */
export async function setViewer(formData: FormData): Promise<void> {
  const name = String(formData.get("viewer") ?? "").trim();
  const store = await cookies();
  if (allowlist().some((person) => person.name === name)) {
    store.set(VIEWER_COOKIE, name, { httpOnly: true, sameSite: "lax", path: "/", maxAge: 60 * 60 * 24 * 365 });
  } else {
    store.delete(VIEWER_COOKIE);
  }
  revalidatePath("/", "layout");
}

/**
 * The account menu's Log out (V2): nobody is deciding until a name is chosen again. Until Google
 * sign-in it returns to Home with the sign-out notice.
 */
export async function clearViewer(): Promise<void> {
  (await cookies()).delete(VIEWER_COOKIE);
  revalidatePath("/", "layout");
  backTo("/", "notice", "You are logged out of BD Team.");
}

/** Table settings' Save: which columns each table shows, kept for this browser (PRO-555). */
export async function saveColumns(formData: FormData): Promise<void> {
  const hidden = hiddenFromForm(new Set(formData.keys()));
  (await cookies()).set(COLUMNS_COOKIE, JSON.stringify(hidden), { httpOnly: true, sameSite: "lax", path: "/", maxAge: 60 * 60 * 24 * 365 });
  revalidatePath("/", "layout");
}

/** A header menu's Hide column (PRO-572): one more column hidden on that table, for this browser. */
export async function hideColumnAction(formData: FormData): Promise<void> {
  const page = String(formData.get("page") ?? "");
  const key = String(formData.get("key") ?? "");
  if (!(page in COLUMNS)) return;
  const store = await cookies();
  const hidden = hideColumn(readHidden(store.get(COLUMNS_COOKIE)?.value), page as TablePage, key);
  store.set(COLUMNS_COOKIE, JSON.stringify(hidden), { httpOnly: true, sameSite: "lax", path: "/", maxAge: 60 * 60 * 24 * 365 });
  revalidatePath("/", "layout");
}

/** Table settings' Reset to defaults. */
export async function resetColumns(): Promise<void> {
  (await cookies()).delete(COLUMNS_COOKIE);
  revalidatePath("/", "layout");
}

export type ProfileSaveResult = { ok: boolean; message: string };

/**
 * Profile settings, saved as each change is made (PRO-574; David, 9 Nov 2026: no Save button). The viewer's own row,
 * checked against the portals and tags that exist. It answers rather than redirecting, so the page stays where it is.
 */
export async function autoSaveProfileAction(formData: FormData): Promise<ProfileSaveResult> {
  const viewer = await currentViewer();
  if (!viewer) return { ok: false, message: "Log in (top right) before changing your profile." };
  try {
    const [portalList, tagList] = await Promise.all([portals(), tagOptions()]);
    const form = new Map<string, string[]>();
    for (const key of new Set(formData.keys())) form.set(key, formData.getAll(key).map(String));
    await saveProfile(viewer, profileFromForm(form, viewer, {
      portals: portalList.map((p) => p.name),
      tags: tagList.map((t) => t.name),
      barThemes: BAR_THEMES.map((t) => t.id),   // the top bar's theme is checked here, on the server
      defaultBarTheme: DEFAULT_BAR_THEME,
    }));
  } catch (err) {
    return { ok: false, message: `Could not save: ${err instanceof Error ? err.message.slice(0, 160) : "database error"}` };
  }
  revalidatePath("/", "layout");
  return { ok: true, message: "Saved" };
}

/** Profile settings' Reset to defaults: the viewer's row goes, so every default applies again. */
export async function resetProfileAction(): Promise<void> {
  const viewer = await currentViewer();
  if (!viewer) backTo("/profile", "error", "Log in (top right) before changing your profile.");
  await deleteProfile(viewer);
  revalidatePath("/", "layout");
  // A fresh mark in the address makes the page draw its fields anew, showing the defaults in place of what was typed.
  backTo(`/profile?reset=${Date.now()}`, "notice", "Your profile is back to the defaults.");
}

export type PictureResult = { ok: boolean; message: string };

/**
 * Profile settings' picture (David, 9 Nov 2026), saved as soon as it is chosen. The file must be a JPEG, PNG, WebP or GIF
 * by its own first bytes; sharp then re-encodes it to a 256 by 256 WebP, turned upright, so nothing of the upload but
 * its pixels is kept: no script, no place or camera data. The viewer changes only their own.
 */
export async function savePictureAction(formData: FormData): Promise<PictureResult> {
  const viewer = await currentViewer();
  if (!viewer) return { ok: false, message: "Log in (top right) before changing your picture." };
  const file = formData.get("picture");
  if (!(file instanceof File) || file.size === 0) return { ok: false, message: "Choose a picture first." };
  if (file.size > MAX_PICTURE_BYTES) return { ok: false, message: "That picture is too large. Choose a smaller one." };
  const bytes = new Uint8Array(await file.arrayBuffer());
  if (!sniffImage(bytes)) return { ok: false, message: "Use a JPEG, PNG, WebP or GIF picture." };
  let webp: Buffer;
  try {
    const sharp = (await import("sharp")).default;
    webp = await sharp(bytes, { limitInputPixels: 40_000_000 })
      .rotate()
      .resize(PICTURE_SIZE, PICTURE_SIZE, { fit: "cover" })
      .webp({ quality: 85 })
      .toBuffer();
  } catch {
    return { ok: false, message: "That picture could not be read. Try another." };
  }
  try {
    await savePicture(viewer, webp.toString("base64"), "image/webp");
  } catch (err) {
    return { ok: false, message: `Could not save the picture: ${err instanceof Error ? err.message.slice(0, 160) : "database error"}` };
  }
  revalidatePath("/", "layout");
  return { ok: true, message: "Picture saved." };
}

/** Profile settings' Remove: the viewer's picture goes, and their initials show again. */
export async function removePictureAction(): Promise<PictureResult> {
  const viewer = await currentViewer();
  if (!viewer) return { ok: false, message: "Log in (top right) before changing your picture." };
  try {
    await deletePicture(viewer);
  } catch (err) {
    return { ok: false, message: `Could not remove the picture: ${err instanceof Error ? err.message.slice(0, 160) : "database error"}` };
  }
  revalidatePath("/", "layout");
  return { ok: true, message: "Picture removed." };
}

/**
 * Start the draft (P6, PRO-576): the viewer becomes the owner; the people working with them come from
 * DASHBOARD_USERS. Refusals come back as the page's notice.
 */
export async function startDraftAction(formData: FormData): Promise<void> {
  const returnTo = safeReturnTo(formData.get("return_to"), "/proposals");
  const viewer = await currentViewer();
  if (!viewer) backTo(returnTo, "error", "Log in (top right) before starting a draft.");
  const callId = String(formData.get("call_id") ?? "").trim();
  if (!callId) backTo(returnTo, "error", "Choose a call to draft first.");
  const asked = String(formData.get("format") ?? "");
  const names = (await team()).map((p) => p.name);
  let result: StartResult;
  try {
    result = await startPursuit({
      callId,
      owner: viewer,
      format: FORMATS.includes(asked) ? asked : FORMATS[0],
      mode: toMode(formData.get("mode")) ?? "manual",
      direction: String(formData.get("direction") ?? "").slice(0, MAX_NOTE_CHARS),
      collaborators: [...new Set(formData.getAll("with").map(String))].filter((name) => names.includes(name) && name !== viewer),
      buildsOn: [...new Set(formData.getAll("builds_on").map(String))].filter(Boolean).slice(0, 20),
    });
  } catch (err) {
    const detail = err instanceof Error ? err.message.slice(0, 160) : "database error";
    backTo(returnTo, "error", `Could not start the draft: ${detail}`);
  }
  revalidatePath("/", "layout");
  if (result.ok) backTo("/proposals?view=drafting", "notice", startedNotice(result.title));
  backTo(returnTo, "error", result.reason);
}

// ----------------------------------------------------------------- the proposal workspace

function workspaceHref(callId: string, step: string, view = ""): string {
  const query = new URLSearchParams();
  if (step) query.set("step", step);
  if (view) query.set("view", view);
  const search = query.toString();
  return `/proposals/${encodeURIComponent(callId)}${search ? `?${search}` : ""}`;
}

/**
 * Who is acting on a pursuit, and whether they may (PW17, PW24): logged in, and the owner to decide a step,
 * or anyone working on the draft to add material and tick items. A courtesy check until sign-in, since the
 * viewer is self-chosen until then.
 */
async function workspaceActor(formData: FormData, need: "decide" | "contribute") {
  const callId = String(formData.get("call_id") ?? "");
  const back = workspaceHref(callId, String(formData.get("step") ?? ""), formData.get("view") === "slop" ? "slop" : "");
  const viewer = await currentViewer();
  if (!viewer) backTo(back, "error", "Log in (top right) first.");
  const found = callId ? await workspace(callId) : null;
  const pursuit = found?.pursuit;
  if (!found || !pursuit) backTo("/proposals?view=drafting", "error", "That draft is no longer in the ledger.");
  const allowed = permissions(viewer, pursuit.owner, parseJson<string[]>(pursuit.collaborators, []));
  if (need === "decide" && !allowed.decide) backTo(back, "error", `Only the owner, ${pursuit.owner}, decides this step.`);
  if (need === "contribute" && !allowed.contribute) {
    backTo(back, "error", `Only ${pursuit.owner} and the people working with them can add to this draft.`);
  }
  return { viewer, back, found, pursuit };
}

/**
 * A Drafting row's draft and who acts on it (RS2, PRO-895): only the owner moves its stage, edits its blocker or stops it,
 * as with the workspace's other decisions (PW17). Comes back to the row on Proposals, Drafting.
 */
async function draftingActor(formData: FormData) {
  const callId = String(formData.get("call_id") ?? "");
  const back = safeReturnTo(formData.get("return_to"), "/proposals?view=drafting");
  const viewer = await currentViewer();
  if (!viewer) backToRow(back, "error", "Log in (top right) first.", callId);
  const found = callId ? await workspace(callId) : null;
  const pursuit = found?.pursuit;
  if (!found || !pursuit) backTo(back, "error", "That draft is no longer in the ledger.");
  if (!permissions(viewer, pursuit.owner, parseJson<string[]>(pursuit.collaborators, [])).decide) {
    backToRow(back, "error", `Only the owner, ${pursuit.owner}, changes this draft.`, callId);
  }
  return { viewer, back, callId, pursuit, title: found.call.title || callId };
}

/** Run a Drafting write and come back to its row with what happened. */
async function draftingWrite(back: string, callId: string, write: () => Promise<WorkspaceResult>, said: (notice: string) => string): Promise<never> {
  let result: WorkspaceResult;
  try {
    result = await write();
  } catch (err) {
    const detail = err instanceof Error ? err.message.slice(0, 160) : "database error";
    backToRow(back, "error", `Could not save: ${detail}`, callId);
  }
  revalidatePath("/", "layout");
  if (result.ok) backToRow(back, "notice", said(result.notice), callId);
  backToRow(back, "error", result.reason, callId);
}

/** Move to the next review stage (RS1, RS2): one gate at a time, from the stage the page showed. */
export async function moveStageAction(formData: FormData): Promise<void> {
  const { viewer, back, callId, pursuit, title } = await draftingActor(formData);
  const expected = String(formData.get("expected") ?? "") || null;
  const stage = String(formData.get("stage") ?? "");
  await draftingWrite(back, callId, () => setReviewStage({ pursuitId: pursuit.id, by: viewer, expected, stage }), () => `${stageLabel(stage)}: ${title}.`);
}

/** Set or clear the draft's next blocker (RS1). */
export async function setBlockerAction(formData: FormData): Promise<void> {
  const { viewer, back, callId, pursuit, title } = await draftingActor(formData);
  const text = String(formData.get("blocker") ?? "").slice(0, BLOCKER_MAX * 2);
  await draftingWrite(back, callId, () => setBlocker({ pursuitId: pursuit.id, by: viewer, text }), (notice) => `${notice} (${title})`);
}

/** Stop the draft (RS2): it closes and counts as started, not finished (OC1). */
export async function stopDraftAction(formData: FormData): Promise<void> {
  const { viewer, back, callId, pursuit, title } = await draftingActor(formData);
  await draftingWrite(back, callId, () => closePursuit({ pursuitId: pursuit.id, by: viewer }), () => `Stopped: ${title}. It counts as started, not finished.`);
}

/** Run a workspace write and return to the step with what happened; on success, to the anchor when one is given. */
async function workspaceWrite(back: string, write: () => Promise<WorkspaceResult>, anchor?: string): Promise<never> {
  let result: WorkspaceResult;
  try {
    result = await write();
  } catch (err) {
    const detail = err instanceof Error ? err.message.slice(0, 160) : "database error";
    backTo(back, "error", `Could not save: ${detail}`);
  }
  revalidatePath("/", "layout");
  if (result.ok) backTo(back, "notice", result.notice, undefined, anchor);
  backTo(back, "error", result.reason);
}

function stepFields(formData: FormData): { stepId: number; expected: string; note: string } {
  return {
    stepId: Number(formData.get("step_id")),
    expected: String(formData.get("expected") ?? ""),
    note: String(formData.get("note") ?? "").slice(0, MAX_NOTE_CHARS),
  };
}

/** Approve and continue (PW4), and Go or Go with conditions at the gate (PW10). */
export async function approveStepAction(formData: FormData): Promise<void> {
  const { viewer, back, found } = await workspaceActor(formData, "decide");
  const { stepId, expected, note } = stepFields(formData);
  const conditions = String(formData.get("conditions") ?? "").split(/\r?\n/).map((c) => c.trim().slice(0, 300)).filter(Boolean).slice(0, 20);
  const decision = String(formData.get("decision") ?? "") || undefined;
  // Alignment's choice (PW8): keep the owner's direction, take the Writer's angle, or write a new one.
  const choice = String(formData.get("direction_choice") ?? "");
  let direction: string | undefined;
  if (choice === "claude") {
    const step = found.steps.find((s) => s.id === stepId);
    direction = offeredAngle(parseJson<Record<string, unknown>>(step?.content, {})) || undefined;   // with what the Blue team cut named (PRO-965)
  } else if (choice === "new") {
    direction = String(formData.get("direction") ?? "").trim().slice(0, MAX_NOTE_CHARS);
    if (!direction) backTo(back, "error", "Write the new direction first, or keep yours.");
  }
  await workspaceWrite(back, () => approveStep({ stepId, by: viewer, expected, decision, note, conditions, direction }));
}

/** How far the draft runs before it stops for its owner (PRO-969): Manual, Semi-Auto or Auto, at any step. */
export async function setModeAction(formData: FormData): Promise<void> {
  const { viewer, back, pursuit } = await workspaceActor(formData, "decide");
  const mode = toMode(formData.get("mode"));
  if (!mode) backTo(back, "error", "Choose Manual, Semi-Auto or Auto.");
  await workspaceWrite(back, () => setMode({ pursuitId: pursuit.id, by: viewer, mode }));
}

/** The Outline's last chance to change the direction (PW11), until it is approved. */
export async function setDirectionAction(formData: FormData): Promise<void> {
  const { viewer, back, pursuit } = await workspaceActor(formData, "decide");
  const direction = String(formData.get("direction") ?? "").slice(0, MAX_NOTE_CHARS);
  await workspaceWrite(back, () => setDirection({ pursuitId: pursuit.id, by: viewer, direction }));
}

/** Past work to build on (PW11, PW24): the owner and the people working with them add or remove it until the Outline is approved. */
export async function changeBuildsOnAction(formData: FormData): Promise<void> {
  const { viewer, back, pursuit } = await workspaceActor(formData, "contribute");
  const add = String(formData.get("add") ?? "") || undefined;
  const addId = String(formData.get("add_id") ?? "") || undefined;
  const remove = String(formData.get("remove") ?? "") || undefined;
  if (!add && !addId && !remove) backTo(back, "error", "Name the past work to add: a past proposal, a project, or a link.");
  await workspaceWrite(back, () => changeBuildsOn({ pursuitId: pursuit.id, by: viewer, add, addId, remove }));
}

/** Who works with the owner (PW24): only the owner changes the list, from People. */
export async function setCollaboratorsAction(formData: FormData): Promise<void> {
  const { viewer, back, pursuit } = await workspaceActor(formData, "decide");
  const allowed = (await team()).map((p) => p.name);
  const names = formData.getAll("with").map(String).filter((name) => allowed.includes(name) && name !== pursuit.owner);
  await workspaceWrite(back, () => setCollaborators({ pursuitId: pursuit.id, by: viewer, names }));
}

/** Ask for changes (PW4): the step is redone with the note. */
export async function askChangesAction(formData: FormData): Promise<void> {
  const { viewer, back } = await workspaceActor(formData, "decide");
  const { stepId, expected, note } = stepFields(formData);
  await workspaceWrite(back, () => askChanges({ stepId, by: viewer, expected, note }));
}

/** Send the draft back to a step it has passed (PRO-976); the page opens on that step. */
export async function sendBackAction(formData: FormData): Promise<void> {
  const { viewer, back, pursuit } = await workspaceActor(formData, "decide");
  const { note } = stepFields(formData);
  const step = String(formData.get("to") ?? "");
  await workspaceWrite(stepInfo(step) ? workspaceHref(pursuit.call_id, step, "") : back, () =>
    sendBack({ pursuitId: pursuit.id, step, by: viewer, note, waitingId: Number(formData.get("waiting_id")) }));
}

/** Retry a failed step (PW15). */
export async function retryStepAction(formData: FormData): Promise<void> {
  const { viewer, back } = await workspaceActor(formData, "decide");
  await workspaceWrite(back, () => retryStep({ stepId: Number(formData.get("step_id")), by: viewer }));
}

/** Stop here, no-go (PW4) and No-go at the gate (PW10): the pursuit stops and the call is recorded Not relevant (P7). */
export async function noGoAction(formData: FormData): Promise<void> {
  const { viewer, back, found } = await workspaceActor(formData, "decide");
  const { stepId, expected, note } = stepFields(formData);
  await workspaceWrite(back, async () => {
    const stopped = await noGoStep({ stepId, by: viewer, expected, note });
    if (!stopped.ok) return stopped;
    const status = found.call.human_status;
    const call = await decideCall({
      id: found.call.id, status: "not_relevant", expected: isDecision(status) ? status : null, keepCallDecision: false,
      by: viewer, aliases: aliasesFor(viewer, allowlist()), note: `No-go: ${note.trim()}`,
    });
    return call.ok
      ? { ok: true, notice: "No-go recorded, and the call is marked Not relevant with your reason." }
      : { ok: true, notice: `No-go recorded. The call's decision was not changed: ${call.reason}` };
  });
}

/** Raise the cap (PW19): a higher budget, and the step that reached it queued again. */
export async function raiseCapAction(formData: FormData): Promise<void> {
  const { viewer, back, pursuit } = await workspaceActor(formData, "decide");
  const budget = Number(formData.get("budget"));
  if (!Number.isFinite(budget) || budget <= pursuit.budget_usd || budget > 10_000) {
    backTo(back, "error", `Choose a cap above the current ${pursuit.budget_usd.toFixed(2)} dollars, up to 10,000.`);
  }
  await workspaceWrite(back, () => raiseCap({ pursuitId: pursuit.id, by: viewer, budget: Math.round(budget * 100) / 100 }));
}

/** Add material (PW4, PW24): a note or a link for the Writer, from the owner or anyone working with them. */
export async function addMaterialAction(formData: FormData): Promise<void> {
  const { viewer, back, pursuit } = await workspaceActor(formData, "contribute");
  const stepId = Number(formData.get("step_id")) || null;
  const text = String(formData.get("material") ?? "").slice(0, MAX_NOTE_CHARS);
  await workspaceWrite(back, () => addMaterial({ pursuitId: pursuit.id, who: viewer, text, stepId }));
}

/** Take an added note or link back (PRO-971): its author, or the owner. */
export async function removeMaterialAction(formData: FormData): Promise<void> {
  const { viewer, back, pursuit } = await workspaceActor(formData, "contribute");
  await workspaceWrite(back, () => removeMaterial({ pursuitId: pursuit.id, eventId: Number(formData.get("event_id")), by: viewer }));
}

/** Tick or untick a checklist item (PW9, PW24). */
export async function tickChecklistAction(formData: FormData): Promise<void> {
  const { viewer, back } = await workspaceActor(formData, "contribute");
  await workspaceWrite(back, () => tickChecklist({
    itemId: Number(formData.get("item_id")), by: viewer, done: formData.get("done") === "1",
    expectedDone: formData.get("expected_done") === "1",
  }));
}

/** Accept, reject or edit one of the reviewers' changes (PW12): the owner decides each, back at the change. */
export async function decideChangeAction(formData: FormData): Promise<void> {
  const { viewer, back, pursuit } = await workspaceActor(formData, "decide");
  const changeId = Number(formData.get("change_id"));
  const decision = String(formData.get("decision") ?? "");
  if (!Number.isInteger(changeId) || !isChangeDecision(decision)) backTo(back, "error", "Choose Accept, Reject or Edit for the change.");
  const editedText = String(formData.get("edited_text") ?? "").slice(0, MAX_CHANGE_CHARS);
  await workspaceWrite(back, () => decideChange({ pursuitId: pursuit.id, changeId, by: viewer, decision, editedText }), `change-${changeId}`);
}

/** Undo a change's decision while Reviews is still ready (PW12). */
export async function undoChangeAction(formData: FormData): Promise<void> {
  const { back, pursuit } = await workspaceActor(formData, "decide");
  const changeId = Number(formData.get("change_id"));
  if (!Number.isInteger(changeId)) backTo(back, "error", "That change is no longer listed. Reload to see the changes.");
  const expected = String(formData.get("expected") ?? "");
  await workspaceWrite(back, () => undoChange({ pursuitId: pursuit.id, changeId, expected }), `change-${changeId}`);
}

/** Accept all of one reviewer's changes still to decide (PW12). */
export async function acceptAllAction(formData: FormData): Promise<void> {
  const { viewer, back, pursuit } = await workspaceActor(formData, "decide");
  const reviewer = String(formData.get("reviewer") ?? "");
  const stepId = Number(formData.get("step_id"));
  await workspaceWrite(back, () => acceptAllChanges({ pursuitId: pursuit.id, stepId, reviewer, by: viewer }), `changes-${reviewer}`);
}

/** Check again (PW22): the owner or anyone working with them queues a scan of the newest draft for the worker. */
export async function checkAgainAction(formData: FormData): Promise<void> {
  const { viewer, back, pursuit } = await workspaceActor(formData, "contribute");
  await workspaceWrite(back, () => checkAgain({ pursuitId: pursuit.id, by: viewer }));
}

/** Mark submitted at the Submit gate (PW14, P7): the owner records the submission, then the call is recorded Submitted. */
export async function markSubmittedAction(formData: FormData): Promise<void> {
  const { viewer, back, found } = await workspaceActor(formData, "decide");
  const { stepId, expected } = stepFields(formData);
  const tz = await timeZone();
  const submittedAt = zonedToIso(String(formData.get("submitted_at") ?? ""), tz);
  if (!submittedAt) backTo(back, "error", "Give the date and time it was submitted.");
  if (submittedAt > isoNow()) backTo(back, "error", "The submission time is in the future.");
  const resultBy = String(formData.get("result_by") ?? "");
  if (!/^\d{4}-\d{2}-\d{2}$/.test(resultBy)) backTo(back, "error", "Give the date the result is expected by.");
  const expectedCall = String(formData.get("expected_call") ?? "") || null;
  const confirmation = String(formData.get("confirmation") ?? "").slice(0, 200);
  // The date's source stays the default's when the owner kept the default, else it is theirs.
  const resultSource = resultBy === String(formData.get("default_result_by") ?? "")
    ? String(formData.get("result_source") ?? "").slice(0, 300)
    : `set at the Submit gate by ${viewer}`;
  await workspaceWrite(back, async () => {
    const marked = await markSubmitted({ stepId, by: viewer, expected, expectedCall, confirmation, submittedAt, resultBy, resultSource });
    if (!marked.ok) return marked;
    const call = await decideCall({
      id: found.call.id, status: "submitted", expected: isDecision(expectedCall) ? expectedCall : null, keepCallDecision: false,
      by: viewer, aliases: aliasesFor(viewer, allowlist()), note: `Submitted at the Submit gate${confirmation.trim() ? `; confirmation ${confirmation.trim()}` : ""}`,
    });
    return call.ok ? marked : { ok: true, notice: `${marked.notice} The call's decision was not changed: ${call.reason}` };
  });
}

/** No news yet and Record result on Submitted and waiting (P4): anyone logged in, back to the list. */
async function submittedActor(formData: FormData): Promise<{ viewer: string; callId: string }> {
  const viewer = await currentViewer();
  if (!viewer) backTo("/proposals/submitted", "error", "Log in (top right) first.");
  const callId = String(formData.get("call_id") ?? "");
  if (!callId) backTo("/proposals/submitted", "error", "That call is no longer listed. Reload to see the list.");
  return { viewer, callId };
}

export async function noNewsYetAction(formData: FormData): Promise<void> {
  const { viewer, callId } = await submittedActor(formData);
  const days = Number(formData.get("days"));
  await workspaceWrite("/proposals/submitted", () => noNewsYet({ callId, by: viewer, shown: String(formData.get("shown") ?? ""), days }));
}

export async function recordResultAction(formData: FormData): Promise<void> {
  const { viewer, callId } = await submittedActor(formData);
  await workspaceWrite("/proposals/submitted", () => recordResult({
    callId, by: viewer, result: String(formData.get("result") ?? ""),
    debrief: String(formData.get("debrief") ?? "").slice(0, MAX_NOTE_CHARS), nextTime: String(formData.get("next_time") ?? "").slice(0, MAX_NOTE_CHARS),
  }));
}

/** Refresh the list (phase 6b): the owner or anyone working with them asks the worker to index the Proposal Library again. */
export async function refreshLibraryAction(formData: FormData): Promise<void> {
  const { viewer, back } = await workspaceActor(formData, "contribute");
  await workspaceWrite(back, () => refreshLibrary({ by: viewer }));
}

/** Sign in with Google (U7): Auth.js sends the person to Google, then back to the page they asked for. */
export async function signInAction(formData: FormData): Promise<void> {
  await signIn("google", { redirectTo: safeFrom(String(formData.get("from") ?? "")) });
}

/** Log out (U7): the session ends and the sign-in page says so. */
export async function signOutAction(): Promise<void> {
  (await cookies()).delete(SIGNED_IN_COOKIE);
  await signOut({ redirectTo: "/login?reason=signed_out" });
}
