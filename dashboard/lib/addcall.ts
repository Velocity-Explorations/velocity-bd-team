// A call a person adds on the dashboard (PRO-985): one no scan reads, such as a Vulcan SOF call while its scan is paused, or
// one that came by email. Reading the form, the id the call gets, and what the page says after. No imports, so
// `node --test` can load it directly.

export const MAX_TEXT = 50_000;        // as portals/shared/text.py keeps at most
const MIN_TEXT = 40;
const MAX_TITLE = 300;
const ONLINE_MS = 2 * 60 * 1000;       // the assistant beats every 30 seconds
/** The portals the form offers first; anything else can be typed. */
export const ADD_PORTALS = ["Vulcan SOF", "SAM.gov", "NSTXL", "DSIP", "DIU", "SSC Front Door", "AFWERX", "SpaceWERX", "DOE SBIR", "Space Florida", "GovTribe", "Email"];
/** Kinds the rules tag from (review/tags.py TYPE_BY_KIND), as the portals write them. */
export const ADD_TYPES = ["RFI", "Sources sought", "Solicitation", "White paper", "CSO", "OTA Prototype", "SBIR Phase I", "SBIR Direct to Phase II", "STTR Phase I",
  "Prize Challenge", "Tech Experimentation", "Capability Demonstration", "Industry day"];

export type Added = { title: string; url: string; portal: string; type: string; agency: string; due: string; text: string };
export type AddErrors = Partial<Record<keyof Added, string>>;

const UUID = "[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}";
const VULCAN = new RegExp(`(?:collectionUuid=|/call/)(${UUID})`, "i");
const SAM = /\/opp\/([0-9a-f]{32})(?:\/|$)/i;
const DIU = /\/submit-solution\/([A-Za-z0-9_-]+)/;
const TOPIC = /\b([A-Z]{3}\d{2}[A-Z]{2}\d{2}-[A-Z]{2}\d{3})\b/i;   // as portals/dsip/topics.py reads a topic number

function link(url: string): URL | null {
  try {
    const found = new URL(url);
    return found.protocol === "https:" || found.protocol === "http:" ? found : null;
  } catch {
    return null;
  }
}

/** The portal a link or a DSIP topic number names, with the id that portal's scan gives the call, so a later scan updates
 *  it rather than adding it twice; null for any other. */
export function portalOf(url: string, title: string): { portal: string; id: string } | null {
  const at = link(url);
  const on = (site: string) => Boolean(at) && (at?.hostname === site || Boolean(at?.hostname.endsWith(`.${site}`)));
  const vulcan = on("vulcan-sof.com") ? VULCAN.exec(url) : null;
  if (vulcan) return { portal: "Vulcan SOF", id: `vulcan-${vulcan[1].toLowerCase()}` };
  const sam = on("sam.gov") ? SAM.exec(at?.pathname ?? "") : null;
  if (sam) return { portal: "SAM.gov", id: `samgov-${sam[1].toLowerCase()}` };
  const diu = on("diu.mil") ? DIU.exec(at?.pathname ?? "") : null;
  if (diu) return { portal: "DIU", id: `diu-${diu[1]}` };
  const topic = TOPIC.exec(title);
  return topic ? { portal: "DSIP", id: `dsip-${topic[1].toLowerCase()}` } : null;
}

/** A link as two people would each paste it: no scheme, fragment or closing slash, the host in lower case. */
export function sameLink(url: string): string {
  const at = link(url);
  return at ? `${at.host.toLowerCase()}${at.pathname.replace(/\/+$/, "")}${at.search}` : "";
}

/** The call's id: its portal's own when a scan would know it, else one made from its link, or its title and portal. */
export function callIdFor(call: { title: string; url: string; portal: string }, hash: (text: string) => string): string {
  const known = portalOf(call.url, call.title);
  if (known) return known.id;
  const words = (text: string) => text.trim().replace(/\s+/g, " ").toLowerCase();
  return `added-${hash(sameLink(call.url) || `${words(call.portal)}|${words(call.title)}`).slice(0, 16)}`;
}

/** The form, read and tidied, or what is wrong with each field. */
export function readAdded(input: Partial<Record<keyof Added, unknown>>): { ok: true; call: Added } | { ok: false; errors: AddErrors } {
  const line = (value: unknown, most: number) => (typeof value === "string" ? value.trim().replace(/\s+/g, " ").slice(0, most) : "");
  const call: Added = {
    title: line(input.title, MAX_TITLE), url: line(input.url, 2_000), portal: line(input.portal, 60), type: line(input.type, 60),
    agency: line(input.agency, 200), due: line(input.due, 10), text: typeof input.text === "string" ? input.text.replace(/\r\n?/g, "\n").trim() : "",
  };
  const errors: AddErrors = {};
  if (!call.title) errors.title = "Give the call a title.";
  if (!call.portal) errors.portal = "Say where it was posted.";
  if (call.url && !link(call.url)) errors.url = "Give a full link, starting with https://, or leave it empty.";
  if (call.due && !isDay(call.due)) errors.due = "That is not a date.";
  if (call.text.length < MIN_TEXT) errors.text = "Paste the call's text: the judges rate what they can read.";
  else if (call.text.length > MAX_TEXT) errors.text = `The text is ${call.text.length.toLocaleString("en-US")} characters; keep it under ${MAX_TEXT.toLocaleString("en-US")}.`;
  return Object.keys(errors).length ? { ok: false, errors } : { ok: true, call };
}

function isDay(text: string): boolean {
  const day = new Date(`${text}T00:00:00Z`);
  return /^\d{4}-\d{2}-\d{2}$/.test(text) && !Number.isNaN(day.getTime()) && day.toISOString().startsWith(text);
}

/** What the page says once a call is added: the judges run in Ask Grok's assistant, on the scan PC. */
export function addedNotice(title: string, assistantSeenAt: string | null, now: number = Date.now()): string {
  const online = assistantSeenAt !== null && now - Date.parse(assistantSeenAt) <= ONLINE_MS;
  return `Added ${title}. Claude and Grok ${online ? "are rating it; reload in a minute or two for their verdicts" : "will rate it when the scan PC is back on"}.`;
}
