"""Turns the request into an intent and then a list of steps.
Intent comes from the LLM if configured, otherwise from regexes. The steps depend on the intent
(find_only has no messaging, explain looks at specific customer ids)."""
import re

from .state import Intent, Step

PRODUCT_KW = {"top_up_loan": r"top[- ]?up", "personal_loan": r"personal loan|\bloan\b"}


def parse_intent_rules(request: str, known_cities: list[str]) -> Intent:
    q, it = request.lower(), Intent()
    for prod, pat in PRODUCT_KW.items():
        if re.search(pat, q):
            it.product = prod; break
    it.city = next((c for c in known_cities if c.lower() in q), None)
    if m := re.search(r"top\s+(\d+)", q): it.top_n = int(m.group(1))
    it.customer_ids = [x.upper() for x in re.findall(r"\bc\d{4}\b", q)]
    if it.customer_ids and re.search(r"why|explain|reason|tell me about", q):
        it.mode = "explain"
    elif re.search(r"(no|without|don'?t).{0,15}(message|outreach|whatsapp)|only (find|identify|list)|just (find|list)", q):
        it.mode = "find_only"
    if re.search(r"hindi", q): it.language = "hi"
    elif re.search(r"english", q): it.language = "en"
    return it


def parse_intent(request: str, known_cities: list[str], llm) -> Intent:
    it = parse_intent_rules(request, known_cities)
    if llm.enabled:
        schema = ("Extract JSON {mode: find_and_outreach|find_only|explain, product: personal_loan|top_up_loan, "
                  "city: one of " + str(known_cities) + " or null, top_n: int, language: en|hi|null, "
                  "customer_ids: [Cxxxx]} from the RM request. Output JSON only.")
        d = llm.json(schema, request)
        if d:
            try:
                it = Intent(mode=d.get("mode") or it.mode, product=d.get("product") or it.product,
                            city=d.get("city") or it.city, top_n=int(d.get("top_n") or it.top_n),
                            language=d.get("language") or it.language,
                            customer_ids=d.get("customer_ids") or it.customer_ids, source="llm")
            except (TypeError, ValueError):
                pass
    return it


def build_plan(it: Intent) -> list[Step]:
    outreach = it.mode == "find_and_outreach"
    steps = [
        Step("Retrieve customers", "retrieve_customers",
             {"city": it.city, "customer_ids": it.customer_ids or None, "outreach": outreach}, "customers",
             why="Pull candidate pool; outreach runs are consent-gated (opt-in, not DND) at the data layer"),
        Step("Build behavioural features", "fetch_features", {"customers": "$customers"}, "features",
             why="Aggregate 90d transactions + 30d app events into model inputs"),
        Step("Check eligibility & pre-approved offer", "check_eligibility",
             {"customers": "$customers", "features": "$features", "product": it.product}, "eligibility",
             why="Credit policy first: never pitch someone who would be declined"),
        Step("Score customer value", "score_value", {"customers": "$customers", "features": "$features"}, "value",
             why="Define 'high-value' objectively (0-100)"),
        Step("Estimate conversion likelihood", "predict_conversion", {"features": "$features"}, "conversion",
             why="ML + rule blend with drivers for explainability"),
        Step("Rank shortlist", "rank_shortlist",
             {"customers": "$customers", "offers": "$eligibility.offers", "value": "$value",
              "conversion": "$conversion", "top_n": it.top_n if it.mode != "explain" else 50,
              "min_value": -1 if it.mode == "explain" else None}, "ranked",
             why="High-value gate, then rank by expected disbursal"),
        Step("Recommend product", "recommend_product",
             {"shortlist": "$ranked.shortlist", "features": "$features", "requested_product": it.product},
             "recommendations", why="Match product to customer situation"),
    ]
    if outreach:
        steps.append(Step("Generate & validate WhatsApp messages", "generate_messages",
                          {"shortlist": "$ranked.shortlist", "features": "$features",
                           "recommendations": "$recommendations", "language": it.language}, "messages",
                          critical=False, why="Personalise, then compliance-gate every message"))
    return steps
