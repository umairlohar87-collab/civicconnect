// Optional module 15: AI-assisted classification (rule-based, transparent).
// Produces SUGGESTIONS only; the citizen/staff member must confirm them.
// Safe to import from client components (pure function, no server deps).

export type CategoryLite = { id: string; name: string; keywords: string };

export function suggestCategory(text: string, categories: CategoryLite[]): { id: string; score: number } | null {
  const t = ` ${text.toLowerCase()} `;
  let best: { id: string; score: number } | null = null;
  for (const c of categories) {
    const kws = c.keywords
      .split(",")
      .map((k) => k.trim().toLowerCase())
      .filter(Boolean);
    let score = 0;
    for (const k of kws) if (t.includes(k)) score += k.includes(" ") ? 2 : 1;
    if (score > 0 && (!best || score > best.score)) best = { id: c.id, score };
  }
  return best;
}

const URGENT_WORDS = ["electrocut", "live wire", "exposed wire", "collapsed", "sinkhole", "fire", "gas leak", "sewage overflow into", "accident"];
const HIGH_WORDS = ["danger", "children", "school", "hospital", "flood", "burst", "overflow", "blocked road", "no water", "days"];

export function suggestPriority(text: string): "URGENT" | "HIGH" | null {
  const t = text.toLowerCase();
  if (URGENT_WORDS.some((w) => t.includes(w))) return "URGENT";
  if (HIGH_WORDS.some((w) => t.includes(w))) return "HIGH";
  return null;
}
