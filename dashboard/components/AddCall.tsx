"use client";

import { LoaderCircle, Plus } from "lucide-react";
import { useRouter } from "next/navigation";
import { useId, useRef, useState, type FormEvent } from "react";
import { addCallAction, type AddCallResult } from "@/app/actions";
import { ADD_PORTALS, ADD_TYPES, portalOf, type Added, type AddErrors } from "@/lib/addcall";

const EMPTY: Added = { title: "", url: "", portal: "", type: "", agency: "", due: "", text: "" };

/**
 * Add a call (PRO-985), in the Calls pages' filter row: a form for one no scan reads, such as a Vulcan SOF call while its
 * scan is paused. What was typed stays until the call is added, so a field left out, or a call that is listed already, costs
 * nothing. A link to a portal the scans know fills the portal in.
 */
export function AddCall({ canAdd }: { canAdd: boolean }) {
  const dialog = useRef<HTMLDialogElement>(null);
  const opener = useRef<HTMLButtonElement>(null);
  const router = useRouter();
  const ids = useId();
  const [call, setCall] = useState<Added>(EMPTY);
  const [result, setResult] = useState<Exclude<AddCallResult, { ok: true }> | null>(null);
  const [sending, setSending] = useState(false);

  const set = (field: keyof Added) => (event: { target: { value: string } }) => {
    const value = event.target.value;
    setCall((now) => {
      const next = { ...now, [field]: value };
      const known = field === "url" || field === "title" ? portalOf(next.url.trim(), next.title) : null;
      return known ? { ...next, portal: known.portal } : next;
    });
  };
  const send = async (event: FormEvent) => {
    event.preventDefault();
    if (sending) return;
    setSending(true);
    setResult(null);
    try {
      const said = await addCallAction(call);
      if (said.ok) {
        dialog.current?.close();
        setCall(EMPTY);
        router.push(said.href);
        return;
      }
      setResult(said);
    } catch {
      setResult({ ok: false, reason: "The call did not reach the dashboard. Try again." });
    } finally {
      setSending(false);
    }
  };
  const errors: AddErrors = result?.errors ?? {};
  const wrong = (field: keyof Added) => (errors[field] ? { "aria-invalid": true, "aria-describedby": `${ids}-${field}` } : {});
  const said = (field: keyof Added) => (errors[field] ? <span className="error-text" id={`${ids}-${field}`} role="alert">{errors[field]}</span> : null);

  return (
    <>
      <button ref={opener} type="button" className="bar-settings bar-add" onClick={() => dialog.current?.showModal()}>
        <Plus aria-hidden="true" />
        Add a call
      </button>
      <dialog ref={dialog} className="settings start-draft add-call" aria-labelledby={`${ids}-title`} onClose={() => opener.current?.focus()}>
        <form onSubmit={(event) => void send(event)} noValidate>
          <h2 id={`${ids}-title`}>Add a call</h2>
          <p className="lead">For one the scans do not read. Claude and Grok rate it, and it is decided and drafted like any other.</p>
          <div className="draft-groups">
            <label className="field">
              <span className="field-label">Title</span>
              <input type="text" value={call.title} onChange={set("title")} maxLength={300} {...wrong("title")} />
              {said("title")}
            </label>
            <label className="field">
              <span className="field-label">Link (optional)</span>
              <input type="url" value={call.url} onChange={set("url")} placeholder="https://" {...wrong("url")} />
              {said("url")}
            </label>
            <div className="add-call-row">
              <label className="field">
                <span className="field-label">Portal or source</span>
                <input type="text" value={call.portal} onChange={set("portal")} list={`${ids}-portals`} maxLength={60} {...wrong("portal")} />
                {said("portal")}
              </label>
              <label className="field">
                <span className="field-label">Deadline (optional)</span>
                <input type="date" value={call.due} onChange={set("due")} {...wrong("due")} />
                {said("due")}
              </label>
            </div>
            <div className="add-call-row">
              <label className="field">
                <span className="field-label">Type (optional)</span>
                <input type="text" value={call.type} onChange={set("type")} list={`${ids}-types`} maxLength={60} />
              </label>
              <label className="field">
                <span className="field-label">Agency (optional)</span>
                <input type="text" value={call.agency} onChange={set("agency")} maxLength={200} />
              </label>
            </div>
            <label className="field">
              <span className="field-label">The call&apos;s text</span>
              <textarea rows={10} value={call.text} onChange={set("text")} placeholder="Paste the whole description: the judges and the Writer read what is here" {...wrong("text")} />
              {said("text")}
            </label>
            <datalist id={`${ids}-portals`}>{ADD_PORTALS.map((name) => <option key={name} value={name} />)}</datalist>
            <datalist id={`${ids}-types`}>{ADD_TYPES.map((name) => <option key={name} value={name} />)}</datalist>
            {result?.there ? (
              <p role="alert">
                Already listed: <a href={result.there.href}>{result.there.title}</a>.
              </p>
            ) : null}
            {result?.reason ? <p className="error-text" role="alert">{result.reason}</p> : null}
          </div>
          <div className="settings-actions">
            {canAdd ? <span /> : <span className="hint">Log in (top right) to add a call.</span>}
            <button type="button" onClick={() => dialog.current?.close()}>
              Cancel
            </button>
            <button type="submit" className="btn-primary" disabled={!canAdd || sending}>
              {sending ? (
                <>
                  <LoaderCircle className="spin" aria-hidden="true" />
                  Adding...
                </>
              ) : (
                "Add the call"
              )}
            </button>
          </div>
        </form>
      </dialog>
    </>
  );
}
