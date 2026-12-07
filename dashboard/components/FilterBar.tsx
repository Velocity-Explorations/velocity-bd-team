import type { ReactNode } from "react";
import { ChevronDown, Settings2 } from "lucide-react";
import { Kept, MenuLinks, type MenuGroup } from "@/components/HeaderCell";
import { choiceLinks, filterHref, stateParam, type CallState, type Params, type PortalOption } from "@/lib/filters";
import { optionGroups, type TagOption } from "@/lib/tags";

const STATES: { value: CallState; label: string }[] = [
  { value: "all", label: "All" },
  { value: "open", label: "Open" },
  { value: "closed", label: "Closed" },
];

/**
 * The filters that span the whole table, in a row above it (PRO-558): title search on All calls,
 * portals, tag, and open or closed. Choices apply at once; the Portals menu applies when it closes
 * (MenuController), or with its Apply button. Column filters live in the column headers. At the right,
 * the count line and Table settings (PRO-570).
 */
export function FilterBar(props: {
  action: string;
  params: Params;
  portals: PortalOption[];
  selected: string[];
  tags: TagOption[];
  tag: string;
  state: CallState;
  defaultState?: CallState;   // the page's state with none in the address: Open, or All on Proposals (PRO-923)
  search?: string;
  filtered: boolean;
  clearHref?: string;
  summary?: string;
  settings?: boolean;
  states?: boolean;    // false: no Open or closed choice (the live ranking holds open calls only)
  extra?: ReactNode;   // a control of the view's own, before Clear filters (Show top on Calls, Top 10)
}) {
  const chosen = props.selected.length === 0 ? "All" : props.selected.length === 1 ? props.selected[0] : `${props.selected.length} chosen`;
  const tagGroups: MenuGroup[] = [
    { items: choiceLinks(props.action, props.params, "tag", [{ value: "", label: "Any" }], props.tag) },
    ...optionGroups(props.tags).map((group) => ({
      title: group.label,
      items: choiceLinks(props.action, props.params, "tag", group.names.map((name) => ({ value: name, label: name })), props.tag),
    })),
  ];
  return (
    <div className="filter-bar" role="search" aria-label="Filters">
      {props.search !== undefined ? (
        <form action={props.action}>
          <Kept params={props.params} except="q" />
          <input type="search" name="q" defaultValue={props.search} placeholder="Search titles, Enter to apply" aria-label="Search titles" />
        </form>
      ) : null}
      <details className="menu" data-apply-on-close="">
        <summary>
          Portals: {chosen}
          <ChevronDown aria-hidden="true" />
        </summary>
        <div className="menu-body">
          <form action={props.action}>
            <Kept params={props.params} except="portal" />
            {props.portals.length === 0 ? <p className="hint">No portals scanned yet.</p> : null}
            {props.portals.map(({ name, calls }) => (
              <label key={name} className={calls === 0 ? "check no-calls" : "check"} title={calls === 0 ? "Scanned, but nothing is stored yet" : undefined}>
                <input type="checkbox" name="portal" value={name} defaultChecked={props.selected.includes(name)} /> {name}
                <span className="count" aria-label={`${calls} calls`}>{calls}</span>
              </label>
            ))}
            <p className="hint">None ticked shows every portal. Applies when this menu closes.</p>
            <button type="submit" className="btn-primary">
              Apply
            </button>
          </form>
        </div>
      </details>
      {props.tags.length ? (
        <details className="menu">
          <summary>
            Tag: {props.tag || "Any"}
            <ChevronDown aria-hidden="true" />
          </summary>
          <div className="menu-body">
            <MenuLinks groups={tagGroups} />
          </div>
        </details>
      ) : null}
      {props.states === false ? null : (
        <nav className="segmented" aria-label="Open or closed">
          {STATES.map((s) => (
            <a key={s.label} href={filterHref(props.action, { ...props.params, state: stateParam(s.value, props.defaultState) })}
              className={props.state === s.value ? "active" : undefined}>
              {s.label}
            </a>
          ))}
        </nav>
      )}
      {props.extra ?? null}
      {props.filtered ? (
        <a href={props.clearHref ?? props.action} className="reset btn-text">
          Clear filters
        </a>
      ) : null}
      <p className="bar-count">{props.summary ?? ""}</p>
      {props.settings === false ? null : (
        <button type="button" className="bar-settings" data-opens="table-settings">
          <Settings2 aria-hidden="true" />
          Table settings
        </button>
      )}
    </div>
  );
}
