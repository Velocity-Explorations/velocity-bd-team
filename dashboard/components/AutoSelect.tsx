"use client";

// A menu kept in the address that applies as soon as a choice is made (Results' period, OC1, PRO-896). Without
// scripts, its Show button applies it.

export function AutoSelect(props: {
  action: string;
  kept: [string, string][];
  name: string;
  label: string;
  value: string;
  options: { key: string; label: string }[];
  className?: string;
}) {
  return (
    <form action={props.action} method="get" className={props.className}>
      {props.kept.map(([name, value], i) => <input key={`${name}-${i}`} type="hidden" name={name} value={value} />)}
      <label>
        {props.label}{" "}
        <select name={props.name} defaultValue={props.value} onChange={(event) => event.currentTarget.form?.requestSubmit()}>
          {props.options.map((o) => <option key={o.key} value={o.key}>{o.label}</option>)}
        </select>
      </label>
      <noscript><button type="submit" className="btn">Show</button></noscript>
    </form>
  );
}
