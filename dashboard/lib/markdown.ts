// The part of Markdown the worker's reports use (PRO-975), read into blocks for components/Markdown.tsx to draw as
// elements: headings, paragraphs, bulleted and numbered lists two levels deep, tables, and bold, italics and code in a
// line. Anything else stays the text it is, and no HTML is ever passed through. No imports, so `node --test` can load it.

export type Span = { text: string; style?: "strong" | "em" | "code" };
export type Item = { spans: Span[]; items: Span[][] };
export type Block =
  | { kind: "heading"; level: number; text: string; id: string }
  | { kind: "paragraph"; spans: Span[] }
  | { kind: "list"; ordered: boolean; items: Item[] }
  | { kind: "table"; head: Span[][]; rows: Span[][][] };

const HEADING = /^(#{1,6})\s+(.+?)\s*#*$/;
const ITEM = /^(\s*)(?:[-*+]|(\d+)[.)])\s+(.*)$/;
const DIVIDER = /^\s*\|?\s*:?-{2,}:?\s*(\|\s*:?-{2,}:?\s*)*\|?\s*$/;

/** A line's bold, italic and code runs. A mark without its partner stays in the text. */
export function spans(text: string): Span[] {
  return text.split(/(\*\*[^*]+\*\*|`[^`]+`|(?<![\w*])\*[^*\s][^*]*\*(?![\w*]))/).filter(Boolean).map((part): Span => {
    if (part.length > 4 && part.startsWith("**") && part.endsWith("**")) return { text: part.slice(2, -2), style: "strong" };
    if (part.length > 2 && part.startsWith("`") && part.endsWith("`")) return { text: part.slice(1, -1), style: "code" };
    if (part.length > 2 && part.startsWith("*") && part.endsWith("*") && !part.startsWith("**")) return { text: part.slice(1, -1), style: "em" };
    return { text: part };
  });
}

/** A heading's anchor: its words in lower case, joined by hyphens. */
export function anchor(text: string): string {
  return text.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "");
}

function cells(line: string): Span[][] {
  return line.trim().replace(/^\||\|$/g, "").split("|").map((cell) => spans(cell.trim()));
}

/** A report's text as blocks, in order. */
export function blocks(markdown: string): Block[] {
  const lines = markdown.replace(/\r\n?/g, "\n").split("\n");
  const out: Block[] = [];
  let prose: string[] = [];
  const flush = () => {
    if (prose.length) out.push({ kind: "paragraph", spans: spans(prose.join(" ")) });
    prose = [];
  };
  for (let i = 0; i < lines.length; i++) {
    const line = lines[i];
    const heading = HEADING.exec(line);
    const item = ITEM.exec(line);
    if (!line.trim()) {
      flush();
    } else if (heading) {
      flush();
      out.push({ kind: "heading", level: heading[1].length, text: heading[2], id: anchor(heading[2]) });
    } else if (line.trim().startsWith("|") && DIVIDER.test(lines[i + 1] ?? "")) {
      flush();
      const rows: Span[][][] = [];
      let at = i + 2;
      for (; at < lines.length && lines[at].trim().startsWith("|"); at++) rows.push(cells(lines[at]));
      out.push({ kind: "table", head: cells(line), rows });
      i = at - 1;
    } else if (item) {
      flush();
      const ordered = item[2] !== undefined;
      const last = out.at(-1);
      const inside = item[1].replace(/\t/g, "    ").length >= 2;
      if (last?.kind === "list" && (inside || last.ordered === ordered)) {   // the list goes on until something else comes between
        if (inside) last.items[last.items.length - 1].items.push(spans(item[3]));
        else last.items.push({ spans: spans(item[3]), items: [] });
      } else {
        out.push({ kind: "list", ordered, items: [{ spans: spans(item[3]), items: [] }] });
      }
    } else {
      prose.push(line.trim());
    }
  }
  flush();
  return out;
}

/** The report's parts for its list of contents: every second-level heading with its anchor. */
export function contents(found: Block[]): { text: string; id: string }[] {
  return found.flatMap((b) => (b.kind === "heading" && b.level === 2 ? [{ text: b.text, id: b.id }] : []));
}
