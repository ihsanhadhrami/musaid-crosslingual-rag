/** Mark in an English source passage the figures that an answer used. */

interface Node {
  type: string;
  tagName?: string;
  value?: string;
  properties?: Record<string, unknown>;
  children?: Node[];
}

const ARABIC_DIGITS = "٠١٢٣٤٥٦٧٨٩";
const NUMBER = /\d+(?:,\d{3})*(?:\.\d+)?/g;
// A figure as the help center writes it: "SAR 20,000", "1.5%", "45 calendar days", "16".
const FIGURE =
  /(?:\b(?:SAR|AED|EGP)\s)?(?<![\d.,])\d+(?:,\d{3})*(?:\.\d+)?(?![\d])(?:%|\s(?:(?:business|calendar)\s)?(?:day|hour|minute|month|year|time)s?\b)?/g;

const CURRENCIES: [string, RegExp][] = [
  ["SAR", /SAR|riyal|ريال/i],
  ["AED", /AED|dirham|درهم|دراهم/i],
  ["EGP", /EGP|pound|جنيه/i],
];

const plain = (n: string) => n.replaceAll(",", "");

export interface Figures {
  percents: Set<string>;
  others: Set<string>;
  currencies: Set<string>;
}

/** Percentages are kept apart: "15%" in an answer is no evidence for "SAR 15", or the reverse. */
export function figuresIn(answer: string): Figures {
  const text = answer
    .replace(/[٠-٩]/g, (d) => String(ARABIC_DIGITS.indexOf(d)))
    .replaceAll("٬", ",")
    .replaceAll("٫", ".")
    .replaceAll("٪", "%");
  const out: Figures = { percents: new Set(), others: new Set(), currencies: new Set() };
  for (const m of text.matchAll(NUMBER)) {
    const percent = /^\s*(?:%|per ?cent|في الم|بالم)/i.test(text.slice(m.index + m[0].length));
    (percent ? out.percents : out.others).add(plain(m[0]));
  }
  for (const [code, name] of CURRENCIES) if (name.test(text)) out.currencies.add(code);
  return out;
}

function supports(figure: string, { percents, others, currencies }: Figures): boolean {
  // A bare single digit is too common to be evidence; with a unit it is.
  if (/^\d$/.test(figure)) return false;
  const currency = figure.match(/^[A-Z]{3}(?=\s)/)?.[0];
  if (currency && currencies.size && !currencies.has(currency)) return false;
  const value = plain(figure.match(NUMBER)![0]);
  return (figure.endsWith("%") ? percents : others).has(value);
}

export function split(text: string, figures: Figures): Node[] {
  const out: Node[] = [];
  let from = 0;
  for (const m of text.matchAll(FIGURE)) {
    if (!supports(m[0], figures)) continue;
    out.push({ type: "text", value: text.slice(from, m.index) });
    out.push({
      type: "element",
      tagName: "mark",
      properties: {},
      children: [{ type: "text", value: m[0] }],
    });
    from = m.index + m[0].length;
  }
  out.push({ type: "text", value: text.slice(from) });
  return out;
}

/** Rehype plugin for react-markdown. */
export function markFigures(figures: Figures) {
  const walk = (node: Node) => {
    node.children = node.children?.flatMap((child) => {
      if (child.type === "text") return split(child.value ?? "", figures);
      walk(child);
      return [child];
    });
  };
  return () => walk;
}
