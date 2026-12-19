"""Draft three professional-profile searches. Behaviour is verified in the screener."""

import re

IDS = ("baseline", "interest", "comparison")
LIMITS = {"title": 80, "query": 600, "rationale": 360, "screen": 300, "signal": 160}
CONTACT = re.compile(r"@|https?://|(?:\+?\d[\s().-]*){9,}", re.I)
UNSUPPORTED = re.compile(
    r"\b(?:posts?|posted|posting|tweets?|comments?|likes|followers?|reddit|instagram|"
    r"emails?|phone numbers?|whatsapp|salary|income|lpa|lakhs?|aged?|years? old|"
    r"bought|purchased|repeat buyers?|customers?|consum(?:es?|ed))\b|₹",
    re.I,
)

# Use the topic before the rest of the brief so a passing comparison with
# another product does not override the actual category.
INTERESTS = [
    (r"protein|snack|nutrition|chocolate", "Fitness and nutrition", "fitness or sports nutrition"),
    (
        r"skincare|skin care|sunscreen|shampoo|cosmetic|beauty",
        "Beauty and personal care",
        "beauty or personal care",
    ),
    (r"coffee|cold brew", "Coffee and cafés", "coffee roasting or barista training"),
    (r"tea|beverage", "Beverage experience", "tea blending or specialty beverages"),
    (r"helmet|cycling|bicycle", "Cycling and safety", "cycling or road safety"),
    (r"shoe|sneaker|running", "Running and sportswear", "running or sportswear"),
    (r"clothing|apparel|fashion", "Fashion and apparel", "fashion retail or textile design"),
    (r"headphone|earbud|speaker", "Music and audio", "music production or audio engineering"),
    (r"furniture|home decor", "Home and interiors", "interior design or home furnishings"),
]
GENERIC_HYPOTHESES = {
    "Price affects repeat purchase",
    "Convenience shapes usage",
    "Product experience matters",
}


def validate(s, raw):
    """Reject the entire set if any path is missing, repeated or unsupported."""
    if not isinstance(raw, list) or len(raw) != 3:
        return []
    paths = {}
    queries = set()
    for item in raw:
        if not isinstance(item, dict) or item.get("id") not in IDS:
            return []
        path = {"id": item["id"]}
        for name, limit in LIMITS.items():
            value = item.get(name)
            if not isinstance(value, str) or len(value) > limit:
                return []
            value = " ".join(value.split())
            if not value or CONTACT.search(value):
                return []
            path[name] = value
        query = path["query"].casefold()
        if len(query) < 2 or query in queries or UNSUPPORTED.search(query):
            return []
        if UNSUPPORTED.search(path["signal"]):
            return []
        queries.add(query)
        paths[path["id"]] = path
    return [paths[key] for key in IDS] if len(paths) == 3 else []


def _interest(topic, brief):
    for text in (topic, brief):
        for pattern, title, keywords in INTERESTS:
            if re.search(r"\b(?:" + pattern + r")s?\b", text, re.I):
                return title, keywords
    if topic != "this product":
        return "Category experience", topic
    return "Retail experience", "consumer retail or merchandising"


def _screen(topic, brief):
    if re.search(r"\b(?:online|offline|shops?|stores?|e-commerce|marketplaces?)\b", brief, re.I):
        return f"When you last looked for {topic}, which sellers did you consider?"
    if re.search(r"\b(?:taste|flavou?r|sweet\w*)\b", brief, re.I):
        return f"What did you notice about the taste the last time you tried {topic}?"
    if re.search(
        r"\b(?:office|pantry|employer|subsid\w*|free|at work|who pa(?:id|ys?))\b", brief, re.I
    ):
        return f"Where did you last get {topic}, and who covered the cost?"
    if re.search(r"\b(?:habit|regular\w*|frequency|often|daily|week\w*)\b", brief, re.I):
        return f"On which days in the past week, if any, did you use {topic}?"
    if re.search(r"\b(?:repeat|repurchase\w*|reorder\w*|again)\b", brief, re.I):
        return f"After you last tried {topic}, what did you buy next, if anything?"
    if re.search(r"\b(?:price|cost|pay|expensive|discount\w*)\b", brief, re.I):
        return f"What did you last pay for {topic}, and what alternatives did you consider?"
    if re.search(r"\b(?:fit|size|comfort|safety|protection)\b", brief, re.I):
        return f"What did you check before choosing {topic} last time?"
    return ""


def _comparison(topic, brief, audience, place):
    if re.search(
        r"\b(?:skincare|skin care|beauty|sunscreen|shampoo|apparel|shopping|online|"
        r"offline|retail|e-commerce|stores?|marketplaces?)\b",
        brief,
        re.I,
    ):
        return dict(
            id="comparison",
            title="Online vs store retail",
            query=f"Retail professionals at e-commerce platforms or store chains in {place}",
            signal="Employer channel as a retail exposure proxy",
            rationale=f"Check whether working around a particular sales channel shapes where people choose to buy {topic}.",
            screen=f"Where did you last buy {topic}, and what led you to that channel?",
        )
    if re.search(r"\b(?:commut\w*|helmet\w*|cycl\w*|bicycle\w*)\b", brief, re.I):
        return dict(
            id="comparison",
            title="Field vs office roles",
            query=f"Field sales representatives or office administrators in {place}",
            signal="Job setting as a travel proxy",
            rationale=f"Check whether people who travel for work use {topic} differently.",
            screen=f"Tell me about your last trip for work. How did you travel, and did you use {topic}?",
        )
    if re.search(r"\b(?:coffee|cold brew|tea|beverages?)\b", brief, re.I):
        return dict(
            id="comparison",
            title="Hospitality vs other sectors",
            query=f"Operations staff in hospitality or business services in {place}",
            signal="Employer industry as a beverage exposure proxy",
            rationale=f"Check whether industry familiarity affects how people describe {topic}.",
            screen=f"When you last had {topic}, what stood out to you?",
        )
    return dict(
        id="comparison",
        title="Large companies vs startups",
        query=f"{audience} at large companies or startups in {place}",
        rationale=f"Compare similar roles across employers to test whether workplace access changes use of {topic}.",
        signal="Employer type as a workplace proxy",
        screen=f"How, if at all, did your workplace affect where you last got {topic}?",
    )


def strategies(s):
    saved = validate(s, s.get("strategies"))
    if saved:
        return saved

    topic = " ".join((s.get("topic") or "this product").split())[:65]
    if CONTACT.search(topic) or UNSUPPORTED.search(topic):
        topic = "this product"
    brief = " ".join([s.get("objective", ""), s.get("prompt", "")])
    hypotheses = " ".join(h for h in s.get("hypotheses", []) if h not in GENERIC_HYPOTHESES)
    cities = [
        city
        for city, weight in s.get("geo", {}).items()
        if weight and not CONTACT.search(city) and not UNSUPPORTED.search(city)
    ]
    place = ", ".join(cities + ["India"]) if len(", ".join(cities)) <= 180 else "India"
    roles = [
        r
        for r in s.get("roles", [])
        if len(r) <= 45 and not CONTACT.search(r) and not UNSUPPORTED.search(r)
    ]
    if not roles or roles == ["Software engineer", "Consultant", "Operations manager"]:
        roles = re.findall(
            r"\b(?:software engineers?|consultants?|designers?|architects?|teachers?|"
            r"doctors?|nurses?|college students?|founders?|analysts?|product managers?)\b",
            brief.casefold(),
        )
        defaults = ["Working professionals"]
        if re.search(
            r"\b(?:protein|office|tech|consulting|pantry|startup)\b", topic + " " + brief, re.I
        ):
            defaults = ["Software engineers", "management consultants"]
        roles = list(dict.fromkeys(roles)) or defaults
    audience = " or ".join(roles[:3])
    context = brief + " " + hypotheses
    title, keywords = _interest(topic, context)
    screen = _screen(topic, brief) or _screen(topic, hypotheses)
    return [
        dict(
            id="baseline",
            title="Core audience",
            query=f"{audience} in {place}",
            rationale=f"Start with a broad sample in {place} to learn how people use {topic} in their daily routines.",
            signal="Current role and city",
            screen=f"When did you last use {topic}, if ever? Walk me through that occasion.",
        ),
        dict(
            id="interest",
            title=title,
            query=f"Professionals in {place} mentioning {keywords} in their profile",
            rationale=f"Check whether people familiar with {keywords} describe a different experience with {topic}.",
            signal=f"Interest proxy from profile terms for {keywords}",
            screen=screen or f"Where did you last come across {topic}, if at all?",
        ),
        _comparison(topic, topic + " " + context, audience, place),
    ]
