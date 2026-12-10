import { blocks, type Block, type Span } from "@/lib/markdown";

function Spans({ of }: { of: Span[] }) {
  return (
    <>
      {of.map((span, i) => (span.style === "strong" ? <strong key={i}>{span.text}</strong> : span.style === "em" ? <em key={i}>{span.text}</em>
        : span.style === "code" ? <code key={i}>{span.text}</code> : <span key={i}>{span.text}</span>))}
    </>
  );
}

function Drawn({ block }: { block: Block }) {
  if (block.kind === "heading") {
    // The card's own title is the page's h2, so a report's headings start one level under it
    const Tag = block.level <= 2 ? "h3" : "h4";
    return <Tag id={block.id} className={`md-h${Math.min(block.level, 4)}`}>{block.text.replace(/\*\*/g, "")}</Tag>;
  }
  if (block.kind === "paragraph") return <p><Spans of={block.spans} /></p>;
  if (block.kind === "table") {
    return (
      <div className="table-wrap">
        <table className="md-table">
          <thead><tr>{block.head.map((cell, i) => <th key={i}><Spans of={cell} /></th>)}</tr></thead>
          <tbody>{block.rows.map((row, r) => <tr key={r}>{row.map((cell, c) => <td key={c}><Spans of={cell} /></td>)}</tr>)}</tbody>
        </table>
      </div>
    );
  }
  const List = block.ordered ? "ol" : "ul";
  return (
    <List>
      {block.items.map((item, i) => (
        <li key={i}>
          <Spans of={item.spans} />
          {item.items.length ? <ul>{item.items.map((inner, n) => <li key={n}><Spans of={inner} /></li>)}</ul> : null}
        </li>
      ))}
    </List>
  );
}

/** A report the worker wrote in Markdown, drawn as elements (PRO-975): what lib/markdown.ts reads, and never any HTML. The
 *  report's own title is left out, since the card has it. */
export function Markdown({ text }: { text: string }) {
  return (
    <div className="md">
      {blocks(text).filter((b) => !(b.kind === "heading" && b.level === 1)).map((block, i) => <Drawn key={i} block={block} />)}
    </div>
  );
}
