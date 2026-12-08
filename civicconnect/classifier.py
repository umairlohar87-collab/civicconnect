"""Rule-based transparent AI-assisted complaint category & priority suggestion."""

from __future__ import annotations

URGENT_WORDS = (
    "electrocut",
    "live wire",
    "exposed wire",
    "collapsed",
    "sinkhole",
    "fire",
    "gas leak",
    "sewage overflow into",
    "accident",
)

HIGH_WORDS = (
    "danger",
    "children",
    "school",
    "hospital",
    "flood",
    "burst",
    "overflow",
    "blocked road",
    "no water",
    "days",
)


def suggest_category(text: str, categories: list[dict]) -> dict | None:
    """Matches complaint text against category keyword rules; returns best match or None."""
    t = f" {text.lower()} "
    best: dict | None = None
    for cat in categories:
        raw_kws = cat.get("keywords", "") or ""
        kws = [k.strip().lower() for k in raw_kws.split(",") if k.strip()]
        score = 0
        for kw in kws:
            if kw in t:
                score += 2 if " " in kw else 1
        if score > 0 and (best is None or score > best["score"]):
            best = {"id": cat["id"], "name": cat["name"], "score": score}
    return best


def suggest_priority(text: str) -> str | None:
    """Detects hazard keywords to suggest URGENT or HIGH priority (human confirms)."""
    t = text.lower()
    if any(w in t for w in URGENT_WORDS):
        return "URGENT"
    if any(w in t for w in HIGH_WORDS):
        return "HIGH"
    return None
