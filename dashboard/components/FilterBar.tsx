import type { ReactNode } from "react";
import { ChevronDown, Settings2 } from "lucide-react";
import { Kept, MenuLinks, type MenuGroup } from "@/components/HeaderCell";
import { choiceLinks, filterHref, stateParam, type CallState, type Chip, type Choice, type Params, type PortalOption } from "@/lib/filters";
import { optionGroups, type TagOption } from "@/lib/tags";
import type { QuickPill } from "@/lib/views";

const STATES: { value: CallState; label: string }[] = [
  { value: "all", label: "All" },
  { value: "open", label: "Open" },
  { value: "closed", label: "Closed" },
];

/** One of the view's own menus in the row (sitewide v2, SV4): Verdict, Decision, Filter result. */
export type BarMenu = { label: string; param: string; choices: Choice[]; value: string };

/**
 * Every filter in one row above the table (sitewide v2, SV4): title search on All calls, Portals, Tag, the view's own
 * menus and controls, its switch (Open, Closed, All; or Top 10's call types, Results' results), a divider, the quick
 * filters with their counts, then the count line and Table settings at the right. Under it, while any filter other than
 * the view's defaults is on, a "Filtered by" line with a chip for each, its x removing it, and Clear all. Choices apply
 * at once; the Portals menu applies when it closes (MenuController), or with its Apply button.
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
  menus?: BarMenu[];      // the view's own menus, after Tag
  controls?: ReactNode;   // the view's own controls among them (Show top, Period)
  switcher?: ReactNode;   // in place of Open, Closed, All (Top 10's call types)
  afterSwitch?: ReactNode;   // a second switch after it (Results' results)
  states?: boolean;       // false: no Open or closed choice (the live ranking holds open calls only)
  quick?: QuickPill[];
  chips?: Chip[];
  clearHref?: string;     // Clear all: the view with its defaults
  summary?: string;
  add?: ReactNode;        // Add a call, before Table settings (PRO-985)
  settings?: boolean;
}) {
  const chosen = props.selected.length === 0 ? "All" : props.selected.length === 1 ? props.selected[0] : `${props.selected.length} chosen`;
  const tagGroups: MenuGroup[] = [
    { items: choiceLinks(props.action, props.params, "tag", [{ value: "", label: "Any" }], props.tag) },
    ...optionGroups(props.tags).map((group) => ({
      title: group.label,
      items: choiceLinks(props.action, props.params, "tag", group.names.map((name) => ({ value: name, label: name })), props.tag),
    })),
  ];
  const states = props.states === false ? null : (
    <nav className="segmented" aria-label="Open or closed">
      {STATES.map((s) => (
        <a key={s.label} href={filterHref(props.action, { ...props.params, state: stateParam(s.value, props.defaultState) })}
          className={props.state === s.value ? "active" : undefined}>
          {s.label}
        </a>
      ))}
    </nav>
  );
  return (
    <div className="filter-area">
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
        {(props.menus ?? []).map((menu) => (
          <details key={menu.param} className="menu">
            <summary>
              {menu.label}: {menu.choices.find((c) => c.value === menu.value)?.label ?? menu.value}
              <ChevronDown aria-hidden="true" />
            </summary>
            <div className="menu-body">
              <MenuLinks groups={[{ items: choiceLinks(props.action, props.params, menu.param, menu.choices, menu.value) }]} />
            </div>
          </details>
        ))}
        {props.controls ?? null}
        {props.switcher ?? states}
        {props.afterSwitch ?? null}
        {props.quick?.length ? (
          <>
            <span className="bar-divider" aria-hidden="true" />
            <div className="quick-filters" role="group" aria-label="Quick filters">
              {props.quick.map((pill) => (
                <a key={pill.key} className="quick" role="button" aria-pressed={pill.pressed} href={pill.href}>
                  <span className="quick-name">{pill.label}</span>
                  <span className="quick-count">{pill.count}</span>
                </a>
              ))}
            </div>
          </>
        ) : null}
        <p className="bar-count">{props.summary ?? ""}</p>
        {props.add ?? null}
        {props.settings === false ? null : (
          <button type="button" className="bar-settings" data-opens="table-settings">
            <Settings2 aria-hidden="true" />
            Table settings
          </button>
        )}
      </div>
      {props.chips?.length ? (
        <div className="filter-chips" role="group" aria-label="Filtered by">
          <span className="filter-chips-label">Filtered by</span>
          {props.chips.map((chip) => (
            <span key={`${chip.kind}:${chip.value}`} className="chip">
              <span className="chip-text">
                <span className="chip-kind">{chip.kind}:</span> {chip.value}
              </span>
              <a className="chip-remove" href={chip.href} aria-label={`Remove ${chip.value}`}>
                {"\u00d7"}
              </a>
            </span>
          ))}
          <a className="chip-clear" href={props.clearHref ?? props.action}>
            Clear all
          </a>
        </div>
      ) : null}
    </div>
  );
}
