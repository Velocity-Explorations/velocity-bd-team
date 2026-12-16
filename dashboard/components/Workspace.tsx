import { Fragment, type ReactNode } from "react";
import { Check, ChevronRight, CircleX, ExternalLink, FileText, History, MessageSquare, Paperclip, RefreshCw, RotateCcw, Send, Undo2, Users, ArrowRight } from "lucide-react";
import { addMaterialAction, approveStepAction, askChangesAction, checkAgainAction, markSubmittedAction, noGoAction, raiseCapAction, removeMaterialAction, retryStepAction, sendBackAction, setCollaboratorsAction, moveStageAction, stopDraftAction } from "@/app/actions";
import { GateReviews } from "@/components/GateReview";
import { Diamond } from "@/components/bits";
import { HeaderActions, type HeaderAction } from "@/components/HeaderActions";
import { ModeSwitch } from "@/components/ModeSwitch";
import { NeedsYou } from "@/components/NeedsYou";
import { Notice } from "@/components/Notice";
import { PersonName } from "@/components/PersonName";
import { PortalLogo } from "@/components/PortalLogo";
import { ReviewHash } from "@/components/ReviewHash";
import { LiveCompact, LiveHeaderLine, LivePhases, LiveRowBar, LiveRowMeta, LiveTrackFill } from "@/components/WorkspaceLive";
import {
  AlignmentView,
  Checklist,
  ComplianceView,
  DirectionChoice,
  DiscoveryView,
  DraftView,
  FinalView,
  GateBrief,
  OutlineView,
  RequirementsView,
  ReviewsView,
  SubmitView,
  SummaryView,
} from "@/components/StepScreens";
import { callFiles, fileRows, filesCount, newSinceRequirements, type FolderFile } from "@/lib/callfiles";
import { formatDue, formatTime, isoNow, localDay, localInput } from "@/lib/format";
import { firstLine, materialNotes, mayRemove, readLine, withLinks } from "@/lib/material";
import { decidedByWorker, draftMode, goesOnIn } from "@/lib/modes";
import { nothingSent } from "@/lib/progress";
import type { ChecklistRow, EditsRow, EventRow, PursuitRow, WorkspaceCall } from "@/lib/queries";
import { draftLabel, finalGate, jobState, type ScanJob, type ScanRow } from "@/lib/slop";
import { editsCount, leftInWord, wordEdits, type WordChange } from "@/lib/wordedits";
import { GATE_PLACES, gateRowsAfter, gateSentence, gateStateWords, gateTags, trackGates, type GateTag, nextStage, nextStageLabel, stageLabel } from "@/lib/stages";
import { actionsFor, approveLabel, changeCounts, checklistProgress, cutThemes, driveFolderPath, expectedDefault, factsFormat, gateResult, headerChoices, isAhead, latestReport, latestSteps, locked, materialMenu, money, openChangesReason, openChecklistItems, parseJson, reachedSteps, runsAgain, sendBackSteps, shortDay, stageDate, stageFill, stageStates, STAGES, stateTone, stateWord, statusTag, stepInfo, STEPS, stillOpen, teamsLine, type ChangeRow, type GateResult, type StepRow, type Viewer, draftMoves } from "@/lib/workspace";

type Label = (name: string) => string;
type Can = { decide: boolean; contribute: boolean };
/** The Proposal Library's index as the Outline offers it (phase 6b). */
export type Library = { groups: { title: string; items: { id: string; label: string }[] }[]; indexed: string | null };

const STOPPED: Record<string, string> = { no_go: "No-go", submitted: "Submitted", closed: "Closed" };



/**
 * The workspace header (PW1, PW19, PW24; layout v2, WV2 and WV3): the logo, the breadcrumb with the stage, the title,
 * and the facts: the portal and format, the deadline, the owner, the people working with them, the Drive folder's
 * path, and the newest draft's Word file there, the first draft's final version once there is one (PRO-991). The
 * approval mode is in People, and the spend is not shown: the cap still stops a step (B2, B3). People and History open
 * panels under it; the checklist opens from the step list (WV10).
 */
export function WorkspaceHeader({ call, pursuit, draft, label, tz }: {
  call: WorkspaceCall;
  pursuit: PursuitRow;
  draft: { label: string; link: string } | null;
  label: Label;
  tz: string;
}) {
  const collaborators = parseJson<string[]>(pursuit.collaborators, []);
  const stage = STAGES.find((s) => s.name === stepInfo(pursuit.current_step)?.stage);
  const due = formatDue(call.due_date, tz);
  return (
    <header className="ws-head">
      <PortalLogo portal={call.portal} />
      <div className="ws-head-text">
        <nav className="ws-crumb" aria-label="Breadcrumb">
          <a href="/proposals?view=drafting">Proposals</a>
          <ChevronRight aria-hidden="true" />
          <span>{pursuit.state === "working" ? stage?.doing : (STOPPED[pursuit.state] ?? pursuit.state)}</span>
        </nav>
        <h1 className="ws-title">{call.title || call.id}</h1>
        <p className="ws-facts">
          <span>{factsFormat(call.portal, pursuit.format)}</span>
          {due ? (
            <span>
              Due <strong>{due}</strong>
              {call.days_left !== null && call.days_left >= 0 ? `, ${call.days_left} ${call.days_left === 1 ? "day" : "days"} left` : ""}
            </span>
          ) : null}
          <span>Owner: <PersonName by={pursuit.owner}>{label(pursuit.owner)}</PersonName></span>
          {collaborators.length ? <span>Working with: <PersonList names={collaborators} label={label} /></span> : null}
          <DriveFolder id={pursuit.drive_folder_id} name={pursuit.drive_folder_name} />
          {draft ? (   // the draft people fill in, one click from the top of the page (PRO-991)
            <a className="ws-draft-link" href={draft.link} target="_blank" rel="noreferrer" title="Open its Word file in Google Drive">
              <FileText aria-hidden="true" />
              {draft.label}
            </a>
          ) : null}
          {call.url ? (   // the call's page on its portal (PRO-955), as every table's title opens it
            <a className="ws-portal-link" href={call.url} target="_blank" rel="noreferrer">
              On {call.portal}
              <ExternalLink aria-hidden="true" />
            </a>
          ) : null}
        </p>
      </div>
      <div className="ws-tools">
        <button type="button" className="btn" data-panel="ws-people" aria-expanded="false">
          <Users aria-hidden="true" />
          People
        </button>
        <button type="button" className="btn" data-panel="ws-history" aria-expanded="false">
          <History aria-hidden="true" />
          History
        </button>
      </div>
    </header>
  );
}

/** The proposal's Drive folder (WV3): the Drive icon, then its path, one link opening the folder in a new tab. Google
 *  Drive and the parent folders are grey; the proposal's own folder is underlined and cut short with an ellipsis, so
 *  a long name never pushes the facts onto another line. Before Drive is set up, where the documents are instead. */
function DriveFolder({ id, name }: { id: string | null; name: string | null }) {
  if (!id) {
    return <span className="ws-folder" title="The documents stay on the scan PC until Drive is set up">On the scan PC until Drive is set up</span>;
  }
  const { parents, folder } = driveFolderPath(name);
  return (
    <a className="ws-drive" href={`https://drive.google.com/drive/folders/${encodeURIComponent(id)}`} target="_blank" rel="noreferrer"
      title="Open the proposal's folder in Google Drive">
      <img src="/logos/google-drive.png" alt="" width={16} height={14} />
      {parents.map((part, i) => (
        <Fragment key={i}>
          <span className="ws-drive-part">{part}</span>
          <span className="ws-drive-sep" aria-hidden="true">/</span>
        </Fragment>
      ))}
      <span className="ws-drive-part ws-drive-folder">{folder}</span>
    </a>
  );
}

/** The panels the header's buttons open (PW1, PW16, PW24): People, Checklist and History. */
export function WorkspacePanels({ call, pursuit, checklist, events, step, can, people, label, tz }: {
  call: WorkspaceCall;
  pursuit: PursuitRow;
  checklist: ChecklistRow[];
  events: EventRow[];
  step: string;
  can: Can;
  people: { name: string; label: string }[];
  label: Label;
  tz: string;
}) {
  const collaborators = parseJson<string[]>(pursuit.collaborators, []);
  const others = people.filter((person) => person.name !== pursuit.owner);
  return (
    <>
      <section id="ws-people" className="ws-panel" hidden aria-label="People">
        <div className="ws-panel-head">
          <h2>People</h2>
          <button type="button" className="btn-text" data-close-panel="ws-people">Close</button>
        </div>
        <p>
          <strong><PersonName by={pursuit.owner}>{label(pursuit.owner)}</PersonName></strong>, the owner
          {collaborators.length ? <>; working with <PersonList names={collaborators} label={label} /></> : "; nobody else is working on it yet"}.
        </p>
        <p className="hint">
          Only the owner approves steps and decides the gates. The people working with them add material and past work, and
          tick checklist items.
        </p>
        {can.decide && pursuit.state === "working" && others.length ? (
          <form action={setCollaboratorsAction} className="ws-more-form">
            <input type="hidden" name="call_id" value={call.id} />
            <input type="hidden" name="step" value={step} />
            <fieldset className="field">
              <legend className="field-label">Working with</legend>
              <div className="chip-checks">
                {others.map((person) => (
                  <label key={person.name} className="chip-check">
                    <input type="checkbox" name="with" value={person.name} defaultChecked={collaborators.includes(person.name)} />
                    <PersonName by={person.name}>{person.label}</PersonName>
                  </label>
                ))}
              </div>
            </fieldset>
            <button type="submit" className="btn ws-outline">Save who works on it</button>
          </form>
        ) : null}
      </section>
      {checklist.length ? (
        <section id="ws-checklist" className="ws-panel" hidden aria-label="Checklist">
          <div className="ws-panel-head">
            <h2>Submission checklist</h2>
            <button type="button" className="btn-text" data-close-panel="ws-checklist">Close</button>
          </div>
          <Checklist callId={call.id} step={step} items={checklist} editable={can.contribute && pursuit.state === "working"} label={label} />
        </section>
      ) : null}
      <section id="ws-history" className="ws-panel" hidden aria-label="History">
        <div className="ws-panel-head">
          <h2>History</h2>
          <button type="button" className="btn-text" data-close-panel="ws-history">Close</button>
        </div>
        <ol className="ws-history">
          {events.map((event) => (
            <li key={event.id}>
              <span className="when">{formatTime(event.at, tz)}</span>
              <span className="ws-history-who">{event.who === "worker" ? "Worker" : label(event.who)}</span>
              <span>{event.text}</span>
            </li>
          ))}
        </ol>
      </section>
    </>
  );
}

/** Names, each with their face, joined with commas (David, 9 Nov 2026). */
function PersonList({ names, label }: { names: string[]; label: Label }) {
  return (
    <>
      {names.map((who, i) => (
        <span key={who}>
          {i ? ", " : null}
          <PersonName by={who}>{label(who)}</PersonName>
        </span>
      ))}
    </>
  );
}

const TRACK_LABEL = "Stages. Diamonds are the color team gates: filled passed, hollow still to come. Black hat and Green team are not built yet.";

/** "8 Dec, 12:41": a time in the step list, short. */
function clock(iso: string | null, tz: string): string {
  return iso ? `${shortDay(iso, tz)}, ${formatTime(iso, tz).slice(11, 16)}` : "";
}

/** Who decided a step, in words: in Semi-Auto and Auto the worker goes on from some by itself (PRO-969). */
function decider(who: string | null, label: Label): string {
  return decidedByWorker(who) ? "the worker" : label(who ?? "");
}

/** Where the draft stands, beside Progress (WV6): the step's number, the gate it waits at, or how it ended. */
function progressLine(pursuit: PursuitRow): string {
  if (pursuit.state !== "working") return STOPPED[pursuit.state] ?? pursuit.state;
  const info = stepInfo(pursuit.current_step);
  if (!info) return "";
  return info.number !== null ? `Step ${info.number} of 9` : info.label;
}

/**
 * The step list (PW2, PW3; layout v2, WV6 to WV8 and WV10): where the draft stands and the way between its steps. The
 * stage track, then one group per stage with its steps and the gates it runs, each with its state in words, then the
 * submission checklist. A reached step opens; nothing in the list decides (PRO-925's row decisions left with layout v2,
 * David, 8 Dec 2026): the card does.
 */
export function StepList({ latest, open, reading, call, pursuit, checklist, events, steps, folder, edits, viewer: viewerName, can, label, tz, percent }: {
  latest: Map<string, StepRow>;
  open: string;
  reading: boolean;         // whether the Color Team Review is open in the card's place (PRO-975)
  call: WorkspaceCall;
  pursuit: PursuitRow;
  checklist: ChecklistRow[];
  events: EventRow[];       // the history, for the material people added (PRO-971)
  steps: StepRow[];         // every attempt, for what each read of it
  folder: FolderFile[];     // the call's files in the draft's folder, as the idle worker last saw them (PRO-959)
  edits: EditsRow[];        // what people changed in the drafts' Word files (PRO-983)
  viewer: string | null;
  can: Can;
  label: Label;
  tz: string;
  percent: number | null;   // a working step's share done when the page was drawn (PRO-927)
}) {
  const tags = gateTags(pursuit.review_stage ?? null);
  const states = stageStates(pursuit.current_step, pursuit.state);
  const targets = parseJson<Record<string, string>>(pursuit.target_dates, {});
  const viewer = { viewerIsOwner: can.decide, ownerLabel: label(pursuit.owner) };
  const today = localDay(isoNow(), tz);
  const live = new Set(STEPS.filter((s) => ["queued", "working"].includes(latest.get(s.name)?.state ?? "")).map((s) => s.stage));
  const opened = new Set([stepInfo(pursuit.current_step)?.stage, stepInfo(open)?.stage, ...live]);
  return (
    <nav className="ws-steps" aria-label="Progress and steps">
      <StageTrack latest={latest} pursuit={pursuit} call={call} states={states} tags={tags} tz={tz} percent={percent} open={open} can={can}>
        <ReportBar steps={steps} checklist={checklist} open={open} reading={reading} />
      </StageTrack>
      {STAGES.map((stage) => {
        const date = stageDate(stage.name, { state: states[stage.name], latest, targets, due: call.due_date });
        const late = date?.word === "target" && localDay(date.date, tz) < today;
        return (
          <details key={stage.name} className={`ws-group ${states[stage.name]}`} open={opened.has(stage.name)}>
            <summary>
              <ChevronRight className="ws-chev" aria-hidden="true" />
              <span className="ws-group-name">{stage.label}</span>
              <span className={`ws-group-date ${date?.word ?? ""}${late ? " late" : ""}`}>{date ? `${date.word} ${shortDay(date.date, tz)}` : ""}</span>
            </summary>
            <ol className="ws-rows">
              {STEPS.filter((s) => s.stage === stage.name).map((s) => (
                <Fragment key={s.name}>
                  <StepListRow step={s} row={latest.get(s.name)} open={s.name === open} pursuit={pursuit} viewer={viewer} can={can}
                    targets={targets} label={label} tz={tz} />
                  {gateRowsAfter(s.name).map((gate) => (
                    <GateListRow key={gate} gate={gate} tag={tags.find((t) => t.key === gate)} row={latest.get(s.name)} step={s.name} />
                  ))}
                </Fragment>
              ))}
            </ol>
          </details>
        );
      })}
      <ReportBlock steps={steps} open={open} tz={tz} />
      <ChecklistBlock checklist={checklist} label={label} tz={tz} today={today} />
      <FilesBlock pursuit={pursuit} steps={steps} inFolder={folder} />
      <MaterialBlock call={call} pursuit={pursuit} events={events} steps={steps} open={open} can={can} viewer={viewerName} label={label} tz={tz} />
      <WordEditsBlock rows={edits} tz={tz} />
    </nav>
  );
}

/** The track (WV6): six stages, each its name, a bar that fills as its steps finish, and its color team gates as
 *  diamonds; Go or no-go is a white diamond, and Submit shows the deadline. Under it, the way to the teams' report
 *  (PRO-975), then how far the draft runs before it stops for its owner (PRO-969). */
function StageTrack({ latest, pursuit, call, states, tags, tz, percent, open, can, children }: {
  latest: Map<string, StepRow>;
  pursuit: PursuitRow;
  call: WorkspaceCall;
  states: ReturnType<typeof stageStates>;
  tags: GateTag[];
  tz: string;
  percent: number | null;
  open: string;
  can: Can;
  children: ReactNode;
}) {
  const reached = reachedSteps(latest, pursuit.current_step);   // a draft sent back runs its later steps again (PRO-976)
  const go = reached.get("go_no_go")?.state === "approved";
  const current = latest.get(pursuit.current_step);
  const waiting = current?.state === "ready" ? { label: stepInfo(current.step)?.label ?? current.step, goesOn: goesOnIn(current) } : null;
  return (
    <div className="ws-progress">
      <div className="ws-progress-head">
        <span className="ws-label">Progress</span>
        <span>{progressLine(pursuit)}</span>
      </div>
      <ol className="ws-track" aria-label={TRACK_LABEL} title={TRACK_LABEL}>
        {STAGES.map((stage) => (
          <li key={stage.name} className={states[stage.name]} aria-current={states[stage.name] === "now" ? "step" : undefined}>
            <span className="ws-track-name">{stage.label}</span>
            <span className="ws-track-bar" aria-hidden="true">
              {stageFill(stage.name, reached, { pursuitState: pursuit.state, percent }).map((part, i) => (
                part.kind === "working" && part.step && part.full ? (
                  <LiveTrackFill key={i} step={part.step} full={part.full} initial={part.share} />
                ) : (
                  <span key={i} className={`fill-${part.kind}`} style={{ width: `${part.share * 100}%` }} />
                )
              ))}
            </span>
            <span className="ws-track-gates">
              {trackGates(tags, stage.name).map((tag) => (
                <span key={tag.key} className="ws-track-gate" title={tag.title}>
                  <Diamond gate={tag.key} passed={tag.state === "passed"} />
                  {tag.short}
                  <span className="sr-only">: {gateStateWords(tag.state)}</span>
                </span>
              ))}
              {stage.name === "qualify" ? (
                <span className="ws-track-gate" title={`Go or no-go: ${go ? "passed" : "still to come"}, after Requirements and checklist`}>
                  <Diamond gate={null} passed={go} />
                  Go
                  <span className="sr-only">: {go ? "passed" : "still to come"}</span>
                </span>
              ) : null}
              {stage.name === "submit" && call.due_date ? <span className="ws-track-gate">{shortDay(call.due_date, tz)}</span> : null}
            </span>
          </li>
        ))}
      </ol>
      {children}
      {pursuit.state === "working" ? (
        <ModeSwitch callId={call.id} step={open} mode={draftMode(pursuit)} waiting={waiting} canChange={can.decide} />
      ) : null}
    </div>
  );
}

/** A step's line of detail in the list (WV8, assumption A5): who approved it and its key result, when it waits on its
 *  owner, or its target. */
function stepDetail({ step, row, pursuit, viewer, can, targets, label, tz }: {
  step: string;
  row: StepRow | undefined;
  pursuit: PursuitRow;
  viewer: Viewer;
  can: Can;
  targets: Record<string, string>;
  label: Label;
  tz: string;
}): string {
  const target = targets[step] ? shortDay(targets[step], tz) : "";
  switch (row?.state) {
    case "approved": {
      const head = `Approved${row.decided_at ? ` ${shortDay(row.decided_at, tz)}` : ""}${row.decided_by ? ` by ${decider(row.decided_by, label)}` : ""}`;
      const content = parseJson<Record<string, unknown>>(row.content, {});
      const first = (row.decision_note ?? "").split("\n").map((line) => line.trim()).find(Boolean);
      const result = step === "alignment" && pursuit.direction?.trim() ? `Direction: ${pursuit.direction.trim()}`
        : step === "requirements" && typeof content.checklist_items === "number" ? `${content.checklist_items} checklist items`
        : step === "go_no_go" ? (row.decision === "go_with_conditions" ? `Go with conditions${first ? `: ${first}` : ""}` : "Go")
        : "";
      return result ? `${head}. ${result}` : head;
    }
    case "ready":
      if (step === "submit") return `Prepared ${row.finished_at ? clock(row.finished_at, tz) : ""}. Nothing is sent: ${can.decide ? "you submit" : `${viewer.ownerLabel} submits`} on the portal`;
      return `${row.finished_at ? `Prepared ${clock(row.finished_at, tz)}. ` : ""}Waiting on ${can.decide ? "you" : viewer.ownerLabel}${target ? `, target ${target}` : ""}`;
    case "working":
      return row.started_at ? `Started ${clock(row.started_at, tz)}` : "";
    case "queued":
      return `Waiting for the worker since ${clock(row.queued_at, tz)}`;
    case "failed":
      return `Failed: ${row.error || "no reason was recorded"}`;
    case "blocked":
      return "It would pass the budget cap";
    case "stopped":
      return row.decision === "no_go" ? `Stopped with a no-go${row.decision_note ? `: ${row.decision_note}` : ""}` : "Stopped: the draft was closed";
    default:
      return target ? `Target ${target}` : "";
  }
}

/** A step's row (WV8): its number, or a white diamond for Go or no-go and the submission packet, its name, its state in words,
 *  and its line of detail on the open row, a running one, and on hover or focus. A reached step is a link. */
function StepListRow({ step, row, open, pursuit, viewer, can, targets, label, tz }: {
  step: (typeof STEPS)[number];
  row: StepRow | undefined;
  open: boolean;
  pursuit: PursuitRow;
  viewer: Viewer;
  can: Can;
  targets: Record<string, string>;
  label: Label;
  tz: string;
}) {
  const decision = step.number === null;
  const again = Boolean(row) && isAhead(step.name, pursuit.current_step);   // from before the draft went back (PRO-976)
  const word = again ? "runs again" : step.name === "go_no_go" && row?.state === "approved" ? (row.decision === "go_with_conditions" ? "go with conditions" : "passed")
    : step.name === "go_no_go" && row?.state === "stopped" && row.decision === "no_go" ? "no-go"
    : step.name === "submit" && row?.state === "approved" ? "passed"
    : stateWord(row, viewer);
  const live = row?.state === "working" || row?.state === "queued";
  const quiet = !row || again || row.state === "approved" || row.state === "skipped";
  const className = `ws-row${open ? " open" : ""}${live ? " live" : ""}${quiet && !open ? " dim" : ""}`;
  const detail = again ? `Last run ${shortDay(row?.finished_at ?? row?.updated_at, tz)}, before the draft went back to ${stepInfo(pursuit.current_step)?.label}`
    : stepDetail({ step: step.name, row, pursuit, viewer, can, targets, label, tz });
  const inner = (
    <>
      <span className="ws-row-mark" aria-hidden="true">
        {decision ? <Diamond gate={null} passed={!again && row?.state === "approved"} /> : step.number}
      </span>
      <span className="ws-row-name">{step.label}</span>
      <span className={`ws-word tone-${stateTone(word)}`}>{word}</span>
      {live ? <LiveRowMeta step={step.name} fallback={detail} /> : detail ? <span className="ws-row-meta">{detail}</span> : null}
    </>
  );
  return (
    <li>
      {row ? <a className={className} href={`?step=${step.name}`} aria-current={open ? "page" : undefined}>{inner}</a> : <span className={className}>{inner}</span>}
      {row?.state === "working" ? <LiveRowBar step={step.name} /> : null}
    </li>
  );
}

/** A color team gate's row (WV8, WV16): its diamond, its name, "passed" once it ran clean or what it found in red, and
 *  its one-line result; still to come, where it runs. It opens the step that runs it at that gate's review. */
function GateListRow({ gate, tag, row, step }: { gate: string; tag: GateTag | undefined; row: StepRow | undefined; step: string }) {
  const passed = tag?.state === "passed";
  const result = passed && row ? gateResult(gate, parseJson<Record<string, unknown>>(row.content, {})) : null;
  const word = !passed ? "" : !result ? "passed" : result.unread ? "read the review" : result.problems ? result.word : "passed";
  const detail = passed ? (result?.line ?? "") : `Runs ${GATE_PLACES[gate as keyof typeof GATE_PLACES].where}`;
  const inner = (
    <>
      <span className="ws-row-mark" aria-hidden="true"><Diamond gate={gate} passed={passed} /></span>
      <span className="ws-row-name">{GATE_PLACES[gate as keyof typeof GATE_PLACES].row}</span>
      <span className={`ws-word tone-${result?.problems ? "conflict" : "grey"}`}>
        {word}
        {!passed && tag ? <span className="sr-only">{gateStateWords(tag.state)}</span> : null}
      </span>
      {detail ? <span className="ws-row-meta">{detail}</span> : null}
    </>
  );
  return (
    <li>
      {row ? (
        <a className="ws-row gate dim" href={`?step=${step}#review-${gate.replace("_", "-")}`} title={tag?.title}>{inner}</a>
      ) : (
        <span className="ws-row gate dim" title={tag?.title}>{inner}</span>
      )}
    </li>
  );
}

/** The submission checklist at the foot of the step list (WV10): how much is done, up to three items still open with
 *  late ones first, and All n items, which opens the Checklist panel where they are ticked. */
function ChecklistBlock({ checklist, label, tz, today }: { checklist: ChecklistRow[]; label: Label; tz: string; today: string }) {
  if (!checklist.length) return null;
  const { done, total } = checklistProgress(checklist);
  return (
    <section className="ws-check-block" aria-label="Submission checklist">
      <div className="ws-progress-head">
        <span className="ws-label">Submission checklist</span>
        <span>{done} of {total}</span>
      </div>
      <span className="ws-check-bar" aria-hidden="true"><span style={{ width: `${(done / total) * 100}%` }} /></span>
      <ul>
        {openChecklistItems(checklist, today).map((item) => (
          <li key={item.id}>
            <span>{item.text}</span>
            <span className={item.late ? "late" : undefined}>
              {item.due_date ? `due ${shortDay(item.due_date, tz)}${item.late ? ", late" : ""}` : item.owner ? label(item.owner) : ""}
            </span>
          </li>
        ))}
      </ul>
      <button type="button" className="btn-text" data-panel="ws-checklist" aria-expanded="false">All {total} items</button>
    </section>
  );
}

/** The Color Team Review under the stage track, whose diamonds it tells about (PRO-975; David, 10 Dec 2026: "somewhere closer
 *  to the top of the page"): where the teams stand, at every step and while the worker runs, the whole bar opening the full
 *  report. From the first team's review on. */
function ReportBar({ steps, checklist, open, reading }: { steps: StepRow[]; checklist: ChecklistRow[]; open: string; reading: boolean }) {
  const report = latestReport(steps);
  if (!report) return null;
  const looked = steps.filter((s) => s.content).sort((a, b) => b.id - a.id).flatMap((s) => {
    const gate = gateRowsAfter(s.step).at(-1);
    const result = gate ? gateResult(gate, parseJson<Record<string, unknown>>(s.content, {})) : null;
    return gate && result ? [{ name: stageLabel(gate), word: result.word }] : [];
  });
  const left = stillOpen(steps);
  const line = teamsLine({
    done: report.done, of: report.of, newest: looked[0] ?? null,
    open: steps.some((s) => s.step === "reviews" && s.content) ? left.findings.length + left.claims.length : null,
    tasks: checklist.filter((i) => !i.done && (i.origin === "outline" || i.origin === "reviews")).length,
  });
  return (
    <a className="ws-report-bar" href={`?step=${encodeURIComponent(open)}&view=review`} aria-current={reading ? "page" : undefined}>
      <FileText aria-hidden="true" />
      <span className="ws-report-bar-name">Color Team Review</span>
      <span className="ws-report-bar-go">Full report<ChevronRight aria-hidden="true" /></span>
      <span className="ws-report-bar-line">{line}</span>
    </a>
  );
}

/** The Color Team Review, above the checklist at every step (PRO-975): how many of the teams have finished, and the way to the
 *  full report. From the first team's review on. */
function ReportBlock({ steps, open, tz }: { steps: StepRow[]; open: string; tz: string }) {
  const report = latestReport(steps);
  if (!report) return null;
  return (
    <section className="ws-check-block ws-report-block" aria-label="Color Team Review">
      <div className="ws-progress-head">
        <span className="ws-label">Color Team Review</span>
        <span>{report.done} of {report.of} teams</span>
      </div>
      <a className="ws-report-link" href={`?step=${encodeURIComponent(open)}&view=review`}>
        <FileText aria-hidden="true" />
        <span>Read the full report</span>
        <span className="ws-report-meta">{report.at ? `Brought up to date ${clock(report.at, tz)}` : ""}</span>
      </a>
    </section>
  );
}

/** The call's own files, above what people added (PRO-959): each file in the draft's 00_solicitation folder, how the Writer
 *  read it or why it did not, or that the next step reads it, what is yours to fetch (PRO-958), and where to put one. */
function FilesBlock({ pursuit, steps, inFolder }: { pursuit: PursuitRow; steps: StepRow[]; inFolder: FolderFile[] }) {
  const found = callFiles(steps);
  const rows = fileRows(found, inFolder);
  const folder = found?.folder || (pursuit.drive_folder_id ? `https://drive.google.com/drive/folders/${encodeURIComponent(pursuit.drive_folder_id)}` : "");
  if (!rows.length && !folder) return null;
  const late = pursuit.state === "working" ? newSinceRequirements(steps, rows) : 0;
  return (
    <section className="ws-check-block ws-call-files" aria-label="The call's files">
      <div className="ws-progress-head">
        <span className="ws-label">The call&apos;s files</span>
        <span>{filesCount(rows)}</span>
      </div>
      {rows.length ? (
        <ul>
          {rows.map((f) => (
            <li key={f.id}>
              {f.link ? <a className="ws-call-file" href={f.link} target="_blank" rel="noreferrer" title={f.name}>{f.name}</a>
                : <span className="ws-call-file" title={f.name}>{f.name}</span>}
              <span className={f.state === "left" || f.state === "yours" ? "ws-call-file-meta left" : "ws-call-file-meta"}>
                {f.line}
                {f.transcript ? <> <a href={f.transcript} target="_blank" rel="noreferrer">Check the transcript</a></> : null}
              </span>
            </li>
          ))}
        </ul>
      ) : null}
      {found?.note ? <p className="hint">{found.note}</p> : null}
      {late ? (
        <p className="hint">
          Requirements and checklist was written without {late === rows.filter((r) => r.state === "read" || r.state === "next").length ? "these files" : `${late} of these files`}. To
          bring them in, send the draft back to that step.
        </p>
      ) : null}
      {pursuit.state === "working" && folder ? (
        <p className="hint">
          Put the solicitation, instructions, forms and amendments in{" "}
          <a href={folder} target="_blank" rel="noreferrer">{found?.folder ? "00_solicitation on Drive" : "the draft's folder on Drive, under 00_solicitation"}</a>.
          The next step reads them.{rows.some((r) => r.state === "yours") ? " One that is yours to fetch leaves this list once a file with its name is there." : ""}
        </p>
      ) : null}
    </section>
  );
}

/** What people added for the Writer, under the checklist (PRO-971): each note or link with who and when, the steps whose
 *  prompts held it, its full text, and Remove for the owner or the person who added it. */
function MaterialBlock({ call, pursuit, events, steps, open, can, viewer, label, tz }: {
  call: WorkspaceCall;
  pursuit: PursuitRow;
  events: EventRow[];
  steps: StepRow[];
  open: string;
  can: Can;
  viewer: string | null;
  label: Label;
  tz: string;
}) {
  const notes = materialNotes(events, steps);
  if (!notes.length) return null;
  const stepLabel = (step: string) => stepInfo(step)?.label ?? step;
  return (
    <section className="ws-check-block ws-material" aria-label="Added material">
      <div className="ws-progress-head">
        <span className="ws-label">Added material</span>
        <span>{notes.length} {notes.length === 1 ? "note" : "notes"}</span>
      </div>
      <ul>
        {notes.map((note) => (
          <li key={note.id}>
            <details>
              <summary>
                <ChevronRight className="ws-chev" aria-hidden="true" />
                <span className="ws-material-first">{firstLine(note.text)}</span>
                <span className="ws-material-meta">{label(note.who)}, {clock(note.at, tz)}. {readLine(note, stepLabel)}.</span>
              </summary>
              <p className="ws-material-text">
                {withLinks(note.text).map((part, i) => (part.href ? <a key={i} href={part.href} target="_blank" rel="noreferrer">{part.text}</a> : part.text))}
              </p>
              {can.contribute && pursuit.state === "working" && mayRemove(note, viewer, pursuit.owner) ? (
                <form action={removeMaterialAction}>
                  <input type="hidden" name="call_id" value={call.id} />
                  <input type="hidden" name="step" value={open} />
                  <input type="hidden" name="event_id" value={note.id} />
                  <button type="submit" className="btn-text">Remove</button>
                  <span className="hint">Later steps stop reading it. The history keeps it.</span>
                </form>
              ) : null}
            </details>
          </li>
        ))}
      </ul>
    </section>
  );
}

/** A change in a draft's Word file: its section, then its old words and its new ones. */
function WordChangeItem({ change }: { change: WordChange }) {
  return (
    <li>
      <strong>{change.section || "The draft"}</strong>
      <dl className="ws-change-text">
        <div><dt className="field-label">Before</dt><dd className="ws-passage-before">{change.before || "Nothing: this is new."}</dd></div>
        <div><dt className="field-label">Now</dt><dd>{change.after || "Nothing: this was taken out."}</dd></div>
      </dl>
    </li>
  );
}

/** What people changed in the drafts' Word files on Drive, under what they added (PRO-983): each reading of a file with who
 *  saved it and when, and each change with its old and new words. */
function WordEditsBlock({ rows, tz }: { rows: EditsRow[]; tz: string }) {
  const found = wordEdits(rows);
  if (!found.length) return null;
  return (
    <section className="ws-check-block ws-material" aria-label="Changes made in Word">
      <div className="ws-progress-head">
        <span className="ws-label">Changes made in Word</span>
        <span>{editsCount(found)}</span>
      </div>
      <ul>
        {found.map((edits) => (
          <li key={edits.id}>
            <details>
              <summary>
                <ChevronRight className="ws-chev" aria-hidden="true" />
                <span className="ws-material-first">{draftLabel(edits.draft)}, {editsCount([edits])}</span>
                <span className="ws-material-meta">{edits.who} saved it {clock(edits.savedAt, tz)}. Read {clock(edits.readAt, tz)}.</span>
              </summary>
              <ul className="ws-word-changes">{edits.changes.map((change, i) => <WordChangeItem key={i} change={change} />)}</ul>
              {leftInWord(edits) ? <p className="hint">{leftInWord(edits)}</p> : null}
              {edits.missed.length ? <ul className="ws-word-changes">{edits.missed.map((change, i) => <WordChangeItem key={i} change={change} />)}</ul> : null}
              {edits.link ? <p className="hint"><a href={edits.link} target="_blank" rel="noreferrer">Open the Word file in Drive</a></p> : null}
            </details>
          </li>
        ))}
      </ul>
    </section>
  );
}

/**
 * What a ready step's decisions need: the step's saved content, the changes made on it, why Approve waits (Reviews
 * until every change is decided, PW12; Final checks until the final version is Ready, PW13), and the result date's default.
 */
function decisionInputs({ call, pursuit, row, steps, changes, scan }: {
  call: WorkspaceCall;
  pursuit: PursuitRow;
  row: StepRow;
  steps: StepRow[];
  changes: ChangeRow[];
  scan: ScanRow | null;
}) {
  const content = parseJson<Record<string, unknown>>(row.content, {});
  const mine = changes.filter((c) => c.step_id === row.id);
  const waiting = row.step === "reviews" ? openChangesReason(changeCounts(mine).proposed) : row.step === "final" ? finalGate(scan) : null;
  const discovery = steps.filter((s) => s.step === "discovery" && s.content).at(-1);
  const expected = expectedDefault({
    pursuit: pursuit.result_expected_by, pursuitSource: pursuit.result_expected_source,
    discovery: parseJson<{ result_expected?: { date?: string | null; source?: string | null } }>(discovery?.content, {}).result_expected ?? null,
    due: call.due_date,
  });
  return { content, mine, waiting, expected };
}

/** Send back (PRO-976), for the owner while the draft is worked: on the card of a step it has passed, to that step; on the
 *  submission packet's card, to the step chosen, Reviews first. Disabled while the worker has a step, with the reason. */
function sendBackChoice({ call, pursuit, row, steps, can }: {
  call: WorkspaceCall;
  pursuit: PursuitRow;
  row: StepRow;
  steps: StepRow[];
  can: Can;
}): HeaderAction | null {
  const latest = latestSteps(steps);
  const here = row.state === "approved" && isAhead(pursuit.current_step, row.step);
  const choose = row.step === "submit" && row.state === "ready";
  if (!can.decide || pursuit.state !== "working" || !(here || choose)) return null;
  const offered = sendBackSteps(latest, pursuit);
  const current = latest.get(pursuit.current_step);
  const { labels, cost } = runsAgain(latest, row.step);
  return {
    kind: "toggle", key: "back", className: "btn ws-outline", label: <><Undo2 aria-hidden="true" />{here ? "Send back here" : "Send back"}</>,
    disabled: !offered.length,
    title: offered.length ? undefined : `The worker has ${stepInfo(pursuit.current_step)?.label ?? "a step"}. Send the draft back once that is saved.`,
    panel: (
      <form action={sendBackAction} className="ws-more-form">
        <Fields callId={call.id} row={row} />
        <input type="hidden" name="waiting_id" value={current?.id ?? ""} />
        {here ? <input type="hidden" name="to" value={row.step} /> : (
          <label className="field">
            <span className="field-label">The step it goes back to</span>
            <select name="to" defaultValue={offered.some((s) => s.name === "reviews") ? "reviews" : offered.at(-1)?.name}>
              {offered.map((s) => <option key={s.name} value={s.name}>{s.label}</option>)}
            </select>
          </label>
        )}
        <p className="hint">
          {here ? `Runs again: ${labels.join(", ")}.${cost ? ` They cost ${money(cost)} last time.` : ""} ` : "That step and the ones after it run again. "}
          They go on from the newest text of the draft, so nothing fixed or filled in since is lost, and every earlier version is kept.
          What people changed in the newest draft&apos;s Word file on Drive is read first. Put any new facts in Add material.
        </p>
        <label className="field">
          <span className="field-label">Why it goes back, and what to change</span>
          <textarea name="note" rows={3} required maxLength={2000} />
        </label>
        <button type="submit" className="btn ws-outline"><Undo2 aria-hidden="true" />Send it back</button>
      </form>
    ),
  };
}

/**
 * The header's decisions (PW4, PW10, PW14; layout v2, WV12), in decisionChoices' order: the primary choice filled in the
 * approve green (Approve and continue, Go, Mark submitted), then Go with conditions and Ask for changes as outline
 * buttons that open their forms under the header, Check again where Final checks waits, and Add material or stop.
 * Mark submitted and Alignment's Approve open their fields under the header too. The forms post as before.
 */
function headerActions({ call, pursuit, row, steps, content, waiting, expected, tz, can, checking }: {
  call: WorkspaceCall;
  pursuit: PursuitRow;
  row: StepRow;
  steps: StepRow[];
  content: Record<string, unknown>;
  waiting: string | null;
  expected: { date: string; note: string };
  tz: string;
  can: Can;
  checking: string | null;
}): HeaderAction[] {
  const acts = actionsFor(row, { pursuitState: pursuit.state, decide: can.decide });
  const conditions = Array.isArray(content.conditions) ? content.conditions.map(String).join("\n") : "";
  const actions: HeaderAction[] = [];
  for (const choice of headerChoices(acts)) {
    if (choice === "submit") {
      actions.push({
        kind: "toggle", key: "submit", className: "btn ws-go", label: <><Send aria-hidden="true" />Mark submitted</>,
        panel: (
          <form action={markSubmittedAction} className="ws-submit-form">
            <Fields callId={call.id} row={row} />
            <input type="hidden" name="expected_call" value={call.human_status ?? ""} />
            <input type="hidden" name="default_result_by" value={expected.date} />
            <input type="hidden" name="result_source" value={expected.note} />
            <div className="ws-submit-fields">
              <label className="field">
                <span className="field-label">Confirmation number from {call.portal}</span>
                <input type="text" name="confirmation" maxLength={200} />
              </label>
              <label className="field">
                <span className="field-label">Submitted at</span>
                <input type="datetime-local" name="submitted_at" required defaultValue={localInput(isoNow(), tz)} />
              </label>
              <label className="field">
                <span className="field-label">Result expected by</span>
                <input type="date" name="result_by" required defaultValue={expected.date} />
                {expected.note ? <span className="hint">{expected.note}</span> : null}
              </label>
            </div>
            <p className="hint">
              Mark submitted ends the workflow: the proposal waits in Proposals, Submitted and waiting, until its result is
              recorded, and the call is recorded as Submitted.
            </p>
            <button type="submit" className="btn ws-go"><Send aria-hidden="true" />Mark submitted</button>
          </form>
        ),
      });
    } else if (choice === "approve" && row.step === "alignment") {
      actions.push({
        kind: "toggle", key: "approve", className: "btn ws-go", label: <><Check aria-hidden="true" />{approveLabel(row.step)}</>,
        disabled: Boolean(waiting), title: waiting ?? undefined,
        panel: (
          <form action={approveStepAction} className="ws-approve-direction">
            <Fields callId={call.id} row={row} />
            <DirectionChoice content={content} />
            <button type="submit" className="btn ws-go"><Check aria-hidden="true" />{approveLabel(row.step)}</button>
          </form>
        ),
      });
    } else if (choice === "approve" || choice === "go") {
      actions.push({
        kind: "node", key: choice,
        node: (
          <form action={approveStepAction}>
            <Fields callId={call.id} row={row} />
            {choice === "go" ? <input type="hidden" name="decision" value="go" /> : null}
            <button type="submit" className="btn ws-go" disabled={Boolean(waiting)} title={waiting ?? undefined}>
              <Check aria-hidden="true" />{choice === "go" ? "Go" : approveLabel(row.step)}
            </button>
          </form>
        ),
      });
    } else if (choice === "go_with_conditions") {
      actions.push({
        kind: "toggle", key: "conditions", className: "btn ws-outline", label: "Go with conditions",
        panel: (
          <form action={approveStepAction} className="ws-more-form">
            <Fields callId={call.id} row={row} />
            <input type="hidden" name="decision" value="go_with_conditions" />
            <label className="field">
              <span className="field-label">Conditions, one per line. Each becomes a checklist item you own.</span>
              <textarea name="conditions" rows={3} required maxLength={2000} defaultValue={conditions} />
            </label>
            <button type="submit" className="btn ws-go">Go with conditions</button>
          </form>
        ),
      });
    } else if (choice === "ask_changes") {
      actions.push({
        kind: "toggle", key: "ask", className: "btn ws-outline", label: <><MessageSquare aria-hidden="true" />Ask for changes</>,
        panel: (
          <form action={askChangesAction} className="ws-more-form">
            <Fields callId={call.id} row={row} />
            <label className="field">
              <span className="field-label">What to change. The Writer redoes the step with your note.</span>
              <textarea name="note" rows={3} required maxLength={2000} />
            </label>
            <button type="submit" className="btn ws-outline">Send the note</button>
          </form>
        ),
      });
    }
  }
  if (row.step === "submit" && latestReport(steps)) {   // read before anyone submits (PRO-975)
    actions.push({ kind: "node", key: "report",
      node: <a className="btn ws-outline" href="?step=submit&view=review"><FileText aria-hidden="true" />Color Team Review</a> });
  }
  const back = sendBackChoice({ call, pursuit, row, steps, can });
  if (back) actions.push(back);
  if (row.step === "final" && waiting && can.contribute && pursuit.state === "working") {
    actions.push({
      kind: "node", key: "check",
      node: (
        <form action={checkAgainAction}>
          <Fields callId={call.id} row={row} />
          <button type="submit" className="btn ws-outline" disabled={checking === "queued" || checking === "working"}>
            <RefreshCw aria-hidden="true" />Check again
          </button>
        </form>
      ),
    });
  }
  const base = materialMenu(acts, { contribute: can.contribute, pursuitState: pursuit.state });
  const moves = draftMoves({ owner: can.decide, pursuitState: pursuit.state, nextGate: nextStage(pursuit.review_stage) });
  const menu = base ? { label: moves.length ? "Add material or stop" : base.label, items: [...base.items, ...moves] } : null;
  if (menu) {
    actions.push({ kind: "node", key: "menu", node: <MaterialMenu callId={call.id} row={row} menu={menu} reviewStage={pursuit.review_stage ?? null} /> });
  }
  return actions;
}

/** Add material or stop (WV12, B4): the app's menu with Add material for anyone working on the draft, and the stop the
 *  step allows its owner (Stop here, no-go) or the gate's No-go, each a form that opens inside it. */
type MenuItemKey = "material" | "stop_no_go" | "no_go" | "next_gate" | "stop_draft";

function MaterialMenu({ callId, row, menu, reviewStage }: {
  callId: string;
  row: StepRow;
  menu: { label: string; items: MenuItemKey[] };
  reviewStage: string | null;
}) {
  const here = `/proposals/${encodeURIComponent(callId)}`;
  const next = nextStage(reviewStage);
  // B2: the owner moves the draft past a gate by hand until that gate's agent exists.
  const nextGate = (
    <form action={moveStageAction} className="ws-more-form">
      <input type="hidden" name="call_id" value={callId} />
      <input type="hidden" name="expected" value={reviewStage ?? ""} />
      <input type="hidden" name="stage" value={next ?? ""} />
      <input type="hidden" name="return_to" value={here} />
      <p className="hint">Until the color team agents run this gate, its owner moves the draft past it.</p>
      <button type="submit" className="btn ws-outline">{nextStageLabel(reviewStage)}</button>
    </form>
  );
  const stopDraft = (
    <form action={stopDraftAction} className="ws-more-form">
      <input type="hidden" name="call_id" value={callId} />
      <input type="hidden" name="return_to" value={here} />
      <p className="hint">It closes and counts as started, not finished. The workspace keeps its history.</p>
      <button type="submit" className="btn btn-destructive">Stop the draft</button>
    </form>
  );
  const material = (
    <form action={addMaterialAction} className="ws-more-form">
      <Fields callId={callId} row={row} />
      <label className="field">
        <span className="field-label">A note, or a link to a page or file</span>
        <textarea name="material" rows={3} required maxLength={2000} />
      </label>
      <p className="hint">The Writer reads it from the next step on. It is listed under the steps, with the steps that read it.</p>
      <button type="submit" className="btn ws-outline">Add material</button>
    </form>
  );
  const stop = (gate: boolean) => (
    <form action={noGoAction} className="ws-more-form">
      <Fields callId={callId} row={row} />
      <label className="field">
        <span className="field-label">The reason, and what would change the answer</span>
        <textarea name="note" rows={3} required maxLength={2000} />
      </label>
      <p className="hint">{gate ? "The call is marked Not relevant with your reason." : "The draft stops and the call is marked Not relevant with your reason."}</p>
      <button type="submit" className="btn btn-destructive">{gate ? "Record the no-go" : "Stop here, no-go"}</button>
    </form>
  );
  return (
    <details className="menu ws-act-menu">
      <summary className="btn ws-outline" aria-haspopup="menu"><Paperclip aria-hidden="true" />{menu.label}</summary>
      <div className="menu-body">
        {menu.items.length === 1 ? material : menu.items.map((item) => (
          <details key={item} className={`reason-menu${item === "material" || item === "next_gate" ? "" : " ws-stop"}`}>
            <summary>
              {item === "material" ? <><Paperclip aria-hidden="true" />Add material</>
                : item === "next_gate" ? <><ArrowRight aria-hidden="true" />{nextStageLabel(reviewStage)}</>
                  : <><CircleX aria-hidden="true" />{item === "no_go" ? "No-go" : item === "stop_draft" ? "Stop the draft" : "Stop here, no-go"}</>}
            </summary>
            {item === "material" ? material : item === "next_gate" ? nextGate : item === "stop_draft" ? stopDraft : stop(item === "no_go")}
          </details>
        ))}
      </div>
    </details>
  );
}

function Fields({ callId, row }: { callId: string; row: StepRow }) {
  return (
    <>
      <input type="hidden" name="call_id" value={callId} />
      <input type="hidden" name="step" value={row.step} />
      <input type="hidden" name="step_id" value={row.id} />
      <input type="hidden" name="expected" value={row.updated_at} />
    </>
  );
}

/** The header's second line, by state (PW15, PW19; layout v2, WV11): Your call and the question for the owner, whom it
 *  waits on for anyone else, the worker's queue, the reason a step failed with Retry, the cap with Raise the cap, or who
 *  approved it. */
function HeaderLine({ callId, pursuit, row, content, waiting, can, worker, label, tz }: {
  callId: string;
  pursuit: PursuitRow;
  row: StepRow;
  content: Record<string, unknown>;
  waiting: string | null;
  can: Can;
  worker: { readiness: string; seenAt: string | null };
  label: Label;
  tz: string;
}) {
  const acts = actionsFor(row, { pursuitState: pursuit.state, decide: can.decide });
  switch (row.state) {
    case "ready": {
      if (!can.decide) return <p>Waiting on {label(pursuit.owner)} to decide.</p>;
      const question = typeof content.question === "string" ? content.question : "Approve it to continue, or ask for changes.";
      const found = gateRowsAfter(row.step)
        .map((gate) => ({ gate, result: gateResult(gate, content) }))
        .filter((g): g is { gate: (typeof g)["gate"]; result: NonNullable<GateResult> } => g.result !== null)
        .map((g) => gateSentence(g.gate, g.result));
      return (
        <>
          <p><span className="ws-yourcall">Your call:</span> {question}{found.length ? ` ${found.join(" ")}` : ""}</p>
          {waiting ? <p className="ws-head-wait">{waiting}</p> : null}
        </>
      );
    }
    case "queued":
      return (
        <LiveHeaderLine step={row.step} fallback={
          <p>
            Waiting for the worker since {formatTime(row.queued_at, tz)}.
            {worker.readiness === "offline" ? ` The worker was last seen ${worker.seenAt ? formatTime(worker.seenAt, tz) : "a while ago"}; the step starts when it is back.` : ""}
            {worker.readiness === "not set up" ? " Drafting is not set up yet: the worker has not run." : ""}
            {nothingSent(row.step)}
          </p>
        } />
      );
    case "working":
      return (
        <LiveHeaderLine step={row.step} fallback={
          <p>The Writer is working on this step and asks nothing until it is saved.{row.started_at ? ` Started ${formatTime(row.started_at, tz)}.` : ""}{nothingSent(row.step)}</p>
        } />
      );
    case "approved":
      return (
        <>
          <p>Approved{row.decided_at ? ` ${shortDay(row.decided_at, tz)}` : ""}{row.decided_by ? ` by ${decider(row.decided_by, label)}` : ""}. Read only.</p>
          <LiveCompact open={row.step} />
        </>
      );
    case "failed":
      return (
        <div className="ws-head-row">
          <p>This step failed: {row.error || "no reason was recorded"}</p>
          {acts.retry ? (
            <form action={retryStepAction}>
              <Fields callId={callId} row={row} />
              <button type="submit" className="btn ws-outline"><RotateCcw aria-hidden="true" />Retry</button>
            </form>
          ) : row.decision === "retried" ? <p className="meta">Retried by {label(row.decided_by ?? "")}.</p> : null}
        </div>
      );
    case "blocked":
      return (
        <div className="ws-head-row">
          <p>This step would pass the {money(pursuit.budget_usd)} cap. Spent so far: {money(pursuit.cost_usd)}.</p>
          {acts.raiseCap ? (
            <form action={raiseCapAction} className="ws-inline-form">
              <Fields callId={callId} row={row} />
              <label className="field">
                <span className="field-label">New cap, in dollars</span>
                <input type="number" name="budget" min={Math.ceil(pursuit.budget_usd) + 1} max={10000} step="1" defaultValue={Math.ceil(pursuit.budget_usd) + 100} required />
              </label>
              <button type="submit" className="btn ws-outline">Raise the cap</button>
            </form>
          ) : null}
        </div>
      );
    case "stopped":
      return <p>{row.decision === "no_go" ? `Stopped with a no-go: ${row.decision_note ?? ""}` : "Stopped: the draft was closed."}</p>;
    default:
      return <p>{statusTag(stateWord(row, { viewerIsOwner: can.decide, ownerLabel: label(pursuit.owner) })).text}.</p>;
  }
}

/** A step's own screen (PW6 to PW12), drawn from what the worker saved. */
function StepScreen({ call, pursuit, row, steps, checklist, changes, scan, library, content, can, label, tz }: {
  call: WorkspaceCall;
  pursuit: PursuitRow;
  row: StepRow;
  steps: StepRow[];
  checklist: ChecklistRow[];
  changes: ChangeRow[];
  scan: ScanRow | null;
  library: Library;
  content: Record<string, unknown>;
  can: Can;
  label: Label;
  tz: string;
}) {
  switch (row.step) {
    case "discovery":
      return <DiscoveryView row={row} content={content} call={call} />;
    case "summary":
      return <SummaryView call={call} content={content} tz={tz} />;
    case "alignment":
      return <AlignmentView pursuit={pursuit} content={content} label={label} tz={tz} />;
    case "requirements":
      return <RequirementsView callId={call.id} content={content} checklist={checklist}
        editable={can.contribute && pursuit.state === "working"} label={label} />;
    case "go_no_go":
      return <GateBrief content={content} />;
    case "outline":
      return <OutlineView call={call} pursuit={pursuit} content={content} row={row} canDecide={can.decide}
        cut={cutThemes(parseJson<Record<string, unknown>>(latestSteps(steps).get("alignment")?.content ?? null, {}))}
        canContribute={can.contribute} isLocked={locked(steps)} library={library} />;
    case "draft":
      return <DraftView step={row.step} content={content} />;
    case "compliance":
      return <ComplianceView step={row.step} content={content} />;
    case "reviews":
      return <ReviewsView callId={call.id} row={row} content={content} changes={changes} scan={scan}
        decidable={can.decide && row.state === "ready" && pursuit.state === "working"} label={label} tz={tz} />;
    case "final":
      return <FinalView callId={call.id} row={row} content={content} scan={scan} checklist={checklist}
        editable={can.contribute && pursuit.state === "working"} owner={pursuit.owner} label={label} />;
    case "submit":
      return <SubmitView call={call} row={row} steps={steps} content={content} scan={scan} checklist={checklist} tz={tz} />;
    default:
      return null;
  }
}

/**
 * The open step's card (PW4; layout v2, WV11 to WV12): its header, sticky, with the step's name, its state as a tag, the
 * decisions and the line that goes with them; then what the step is for, the files saved, its own screen, what the
 * Writer prepared and the full document. An action's error shows in the header, beside what failed.
 */
export function StepCard({ call, pursuit, row, steps, checklist, changes, scan, job, library, can, worker, label, tz, error }: {
  call: WorkspaceCall;
  pursuit: PursuitRow;
  row: StepRow;
  steps: StepRow[];
  checklist: ChecklistRow[];
  changes: ChangeRow[];
  scan: ScanRow | null;
  job: ScanJob | null;
  library: Library;
  can: Can;
  worker: { readiness: string; seenAt: string | null };
  label: Label;
  tz: string;
  error?: string;
}) {
  const again = isAhead(row.step, pursuit.current_step);   // from before the draft went back, and to run again (PRO-976)
  const tag = statusTag(again ? "runs again" : stateWord(row, { viewerIsOwner: can.decide, ownerLabel: label(pursuit.owner) }));
  // Reviews is approved once every change is decided (PW12); Final checks once the final version is Ready (PW13).
  const { content, mine, waiting, expected } = decisionInputs({ call, pursuit, row, steps, changes, scan });
  const shown = row.content !== null || (row.step === "discovery" && row.task_states !== null);
  const files = parseJson<{ name: string; local?: string; word?: string; link?: string }[]>(row.files, []);
  const points = (row.summary ?? "").split("\n").map((line) => line.replace(/^\s*-\s*/, "").trim()).filter(Boolean);
  const document = typeof content.document === "string" ? content.document : "";
  const checking = jobState(job, scan?.scanned_at ?? null);
  return (
    <section className="ws-card" aria-labelledby="ws-step-title">
      <div className="ws-step-head">
        <h2 id="ws-step-title">
          {stepInfo(row.step)?.label ?? row.step}
          {row.attempt > 1 ? <span className="ws-attempt">attempt {row.attempt}</span> : null}
          <span className={`ws-tag tone-${tag.tone}`}>{tag.text}</span>
        </h2>
        <HeaderActions actions={row.state === "ready" || can.contribute ? headerActions({ call, pursuit, row, steps, content, waiting, expected, tz, can, checking }) : []} />
        {error ? <div className="ws-head-error"><Notice key={error} tone="conflict">{error}</Notice></div> : null}
        <div className="ws-head-line">
          {again ? <p>From before the draft went back to {stepInfo(pursuit.current_step)?.label}. This step runs again after it.</p> : (
            <HeaderLine callId={call.id} pursuit={pursuit} row={row} content={content} waiting={waiting} can={can} worker={worker} label={label} tz={tz} />
          )}
        </div>
      </div>
      <div className="ws-card-body">
        <NeedsYou call={call} pursuit={pursuit} row={row} steps={steps} checklist={checklist} changes={mine} scan={scan} owner={can.decide} label={label} tz={tz} />
        <p className="ws-purpose">{stepInfo(row.step)?.purpose}</p>
        {row.state === "working" ? <LivePhases step={row.step} /> : null}
        {row.request_note ? <p className="ws-redo">{decidedByWorker(row.requested_by) ? "Redone by the worker" : `Redone after ${label(row.requested_by)} asked`}: {row.request_note}</p> : null}
        {row.state === "ready" && row.step === "reviews" ? (
          <p className="hint">
            Approving queues Final checks, which puts the changes you accepted or edited into the next draft; the AI slop check then
            runs on the final version on its own. Ask for changes does a round of fixes instead: the changes you decided go in, the
            Writer fixes what the Red and the Gold team found, and both score the new draft. A change still to decide is left out.
          </p>
        ) : null}
        {row.state === "ready" && row.step === "final" && waiting ? (
          <p className="hint">
            {pursuit.drive_folder_id
              ? "Fill in what is open in the final version's Word file on Drive. The worker reads what you saved about five minutes after you stop, or at once when you choose Check again."
              : "Until Drive is set up, the final version is on the scan PC. Check again scans it once more; the result here updates when the worker has run it."}
            {checking === "queued" || checking === "working" ? " A check is waiting for the worker now." : ""}
          </p>
        ) : null}
        {files.length ? (
          <ul className="ws-files">
            {files.map((file) => (
              <li key={file.name}>
                <FileText aria-hidden="true" />
                <span>
                  <strong>{file.name}</strong>
                  <span className="meta">
                    {file.link ? `Saved to the folder ${row.finished_at ? formatTime(row.finished_at, tz) : ""}` : `On the scan PC: data/drafting/pursuits/${file.word ?? file.local ?? ""}`}
                  </span>
                </span>
                {file.link ? <a href={file.link} target="_blank" rel="noreferrer">Open in Drive</a> : null}
              </li>
            ))}
          </ul>
        ) : null}
        <GateReviews row={row} content={content} tz={tz} />
        <ReviewHash />
        {shown ? (
          <StepScreen call={call} pursuit={pursuit} row={row} steps={steps} checklist={checklist} changes={mine} scan={scan}
            library={library} content={content} can={can} label={label} tz={tz} />
        ) : null}
        {points.length ? (
          <section className="ws-points" aria-label="What the Writer prepared">
            <h3 className="ws-heading">What the Writer prepared</h3>
            <ul>
              {points.map((point, i) => <li key={i}>{point}</li>)}
            </ul>
          </section>
        ) : null}
        {document ? (
          <details className="ws-document">
            <summary>The full document</summary>
            <div className="ws-doc">{document}</div>
          </details>
        ) : null}
      </div>
    </section>
  );
}
