"""Build next-cohort suggestions from verified, source-specific interview evidence.

Professional searches are candidate pools. Only the respondent can establish which
side of a behavioural comparison they belong to.
"""

import research


# A search contrast must be observable on a professional profile. The screening
# prompt is kept separate and never becomes part of the provider query.
_CONTRASTS = {
    "Office availability": (
        "The last time you got {topic}, who paid for it (you, your employer, someone else or nobody)? How many days were you in the office last week?",
        (
            "Larger employers",
            "at companies with 1,000 or more employees",
            "Ask about workplace access and who paid. Large employers may offer different facilities.",
        ),
        (
            "Smaller employers",
            "at companies with fewer than 50 employees",
            "Match office attendance across both groups. Check for self-funded and employer-funded access in each.",
        ),
    ),
    "Price": (
        "The last time you considered {topic}, what did you choose and what did you pay after any discounts?",
        (
            "Early career",
            "with up to 3 years of work experience",
            "Identify full-price purchases and switches by asking what they paid.",
        ),
        (
            "Established career",
            "with at least 8 years of work experience",
            "Compare purchases in the same city. Ask about budget directly in both groups.",
        ),
    ),
    "Availability": (
        "Where did you last look for {topic}? Was it available and what did you end up getting?",
        (
            "On-site work",
            "in on-site roles",
            "Check which shops or apps people used during a working day.",
        ),
        (
            "Remote work",
            "in fully remote roles",
            "Compare stock and substitutions near home, using the same cities.",
        ),
    ),
    "Taste": (
        "Think about the last serving of {topic}. How much did you finish and what influenced that?",
        (
            "Food industry",
            "working in food or beverage companies",
            "Ask about the last serving before asking about flavour.",
        ),
        (
            "Other industries",
            "working outside the food and beverage industry",
            "Check whether unfinished servings also occur outside the industry. Match the product and price.",
        ),
    ),
    "Product experience": (
        "When did you first try {topic}? How many times have you used it since then, and why?",
        (
            "Consumer brands",
            "working at consumer product companies",
            "Screen for people who stopped after one use and people who used it again.",
        ),
        (
            "Business services",
            "working at business services companies",
            "Check for the same pattern outside consumer brands, allowing equal time since first use.",
        ),
    ),
    "Habit": (
        "On which days in the past week did you use {topic}? What was different on the other days?",
        (
            "Recently changed jobs",
            "who started a new job in the past 3 months",
            "Ask whether a job change affected the weekly routine.",
        ),
        (
            "Longer tenure",
            "in the same role for at least 2 years",
            "Check actual weekly frequency among people with a longer-established role.",
        ),
    ),
}


def proposal(s, d):
    """Suggest two searches only when this review still has usable supporting evidence."""
    if not d or not d.get("pid") or not d.get("quote"):
        return None
    mode, theme = d.get("mode"), d.get("theme")
    if mode not in ("sim", "live") or theme not in _CONTRASTS or not s.get("sessions"):
        return None
    participants = [p for p in research._accepted(s, mode) if p["id"] == d["pid"]]
    if (d["pid"], d["quote"]) not in research._evidence(participants, theme)["support"]:
        return None

    # Bound lengths independently so long briefs cannot crowd out the contrast.
    roles = " or ".join(r.strip()[:70] for r in s.get("roles", [])[:3] if r.strip())
    cities = [city for city, share in s.get("geo", {}).items() if share > 0]
    area = ", ".join(city[:70] for city in cities[:3]) or "India"
    screen, *options = _CONTRASTS[theme]
    return {
        "screen": screen.format(topic=s.get("topic") or "this product"),
        "queries": [
            {
                "title": title,
                "query": f"{roles or 'Professionals'} in {area} {constraint}",
                "rationale": rationale,
            }
            for title, constraint, rationale in options
        ],
    }
