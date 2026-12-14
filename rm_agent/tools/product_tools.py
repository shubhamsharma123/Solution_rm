"""Product recommendation (plain rules)."""
from .registry import tool

CATALOG = {
    "personal_loan": "Instant Personal Loan",
    "top_up_loan": "Top-Up on your existing loan",
    "card_emi": "Credit-card EMI conversion",
}


@tool("recommend_product", "Pick a product for each shortlisted customer, with a short reason.")
def recommend_product(ctx, shortlist, features, requested_product="personal_loan"):
    recs = {}
    for r in shortlist:
        c, f = r["customer"], features[r["id"]]
        if c["has_active_loan"] and requested_product in ("personal_loan", "top_up_loan"):
            prod, why = "top_up_loan", "has an active loan with the bank: top-up is faster (no fresh KYC) and usually cheaper"
        else:
            prod, why = "personal_loan", "no active loan; unsecured personal loan fits the profile and headroom"
        alt = "card_emi" if f["top_life_category"] in ("electronics", "travel") and r["conversion"]["prob"] < 0.35 else None
        recs[r["id"]] = {"product": prod, "product_name": CATALOG[prod], "rationale": why,
                         "alternative": CATALOG.get(alt)}
    return recs
