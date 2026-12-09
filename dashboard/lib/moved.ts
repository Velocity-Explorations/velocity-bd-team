// Where an old address now lives (sitewide v2; David took B4's default on 9 Dec 2026: permanent redirects, 308). The
// proxy answers with the new address before anything else runs. No imports, so `node --test` can load it directly.

/** Calls' old views, now quick filters on Needs review (CV1). */
const OLD_CALL_VIEWS = ["due-soon", "new", "judges-agree", "judges-disagree"];
/** The old header judges filter, now the Judges agree and Judges disagree quick filters (SV4). */
const JUDGES: Record<string, string> = { agree: "judges-agree", disagree: "judges-disagree" };

/** The address an old one moved to, path and query; null when the address is current. */
export function movedTo(path: string, search: string): string | null {
  const params = new URLSearchParams(search);
  let moved = false;
  const quick = (value: string) => {
    if (!params.getAll("quick").includes(value)) params.append("quick", value);
    moved = true;
  };
  if (path === "/review" || path === "/calls") {
    const view = params.get("view");
    if (path === "/review" && view && OLD_CALL_VIEWS.includes(view)) {
      params.delete("view");
      quick(view);
    }
    const judges = params.get("judges");
    if (judges !== null && JUDGES[judges]) {
      params.delete("judges");
      quick(JUDGES[judges]);
    }
  } else if (path === "/runs") {
    // AV1, AV3: Scans and Scan problems are Health's run history, open, with its Portals filter and Started sort.
    const kept = new URLSearchParams({ runs: params.get("view") === "problems" ? "problems" : "all" });
    for (const value of params.getAll("portal")) kept.append("portal", value);
    if (params.get("dir") === "asc") kept.set("dir", "asc");
    return `/health?${kept.toString()}#runs`;
  } else if (path === "/judges") {
    return "/health#judges";   // AV3: the judges' sections are folds on Health
  } else if (path === "/fit-review") {
    return "/review?quick=new";   // AV5: ratings come from the Decide menu; Needs review with New this week on
  } else if (path === "/top10-reviews") {
    return "/brief#pick-ratings";   // AV6: each week's pick ratings sit under its brief's Top 10
  } else if (path === "/proposals/results" && params.get("result") === "waiting") {
    // PV6: Waiting left Results for its own view, Submitted and waiting, which keeps the bar's filters.
    const kept = new URLSearchParams();
    for (const key of ["portal", "tag", "state"]) for (const value of params.getAll(key)) kept.append(key, value);
    const text = kept.toString();
    return text ? `/proposals/submitted?${text}` : "/proposals/submitted";
  } else if (path === "/proposals" && params.get("view") === "closing") {
    params.set("view", "drafting");   // PV1: Closing in 14 days is a quick filter on To draft and Drafting
    quick("closing");
  }
  if (!moved) return null;
  const text = params.toString();
  return text ? `${path}?${text}` : path;
}
