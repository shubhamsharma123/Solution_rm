"""Eligibility, value score, conversion and ranking."""
import numpy as np

from .. import config
from .registry import tool


def _rate(credit: int) -> float:
    return 10.99 if credit >= 780 else 12.5 if credit >= 740 else 14.5


def emi(principal: float, rate_pct: float, months: int) -> float:
    r = rate_pct / 1200
    return principal * r * (1 + r) ** months / ((1 + r) ** months - 1)


def max_principal(max_emi: float, rate_pct: float, months: int) -> float:
    r = rate_pct / 1200
    return max_emi * ((1 + r) ** months - 1) / (r * (1 + r) ** months)


@tool("check_eligibility", "Apply credit policy (age, score, FOIR) and size an indicative offer. Returns offers and rejections with reasons.")
def check_eligibility(ctx, customers, features, product="personal_loan"):
    offers, rejected = {}, {}
    for cid, c in customers.items():
        f, why = features[cid], []
        if not (config.AGE_RANGE[0] <= c["age"] <= config.AGE_RANGE[1]): why.append("age outside policy")
        if c["credit_score"] < config.MIN_CREDIT_SCORE: why.append("credit score below policy")
        if product == "top_up_loan" and not c["has_active_loan"]: why.append("no active loan to top up")
        headroom = config.MAX_FOIR * c["income_monthly"] - c["existing_emi"]
        if headroom <= 0.05 * c["income_monthly"]: why.append("insufficient repayment headroom (FOIR)")
        if why:
            rejected[cid] = why; continue
        rate, tenor = _rate(c["credit_score"]), 36
        amt = min(max_principal(headroom, rate, tenor), 15 * c["income_monthly"], 2_500_000)
        amt = int(amt // 10000 * 10000)
        if amt < 50000:
            rejected[cid] = ["eligible amount below minimum ticket"]; continue
        offers[cid] = {"amount": amt, "rate": rate, "tenor_months": tenor, "emi": round(emi(amt, rate, tenor))}
    return {"offers": offers, "rejected": rejected}


@tool("score_value", "Value score from 0 to 100: income, balance, credit score, tenure, spend.")
def score_value(ctx, customers, features):
    out = {}
    for cid, c in customers.items():
        f = features[cid]
        s = (35 * min(c["income_monthly"] / 150000, 1) + 25 * min(c["avg_balance"] / 1_000_000, 1)
             + 20 * (c["credit_score"] - 300) / 600 + 10 * min(c["tenure_years"] / 10, 1)
             + 10 * min(f["monthly_spend"] / 60000, 1))
        out[cid] = round(float(s), 1)
    return out


@tool("predict_conversion", "30-day conversion probability (logistic regression plus rule score) with the main drivers.")
def predict_conversion(ctx, features):
    return {cid: ctx.model.predict(f) for cid, f in features.items()}


@tool("rank_shortlist", "Drop low-value customers, rank the rest by probability x offer amount.")
def rank_shortlist(ctx, customers, offers, value, conversion, top_n=5, min_value=None):
    thr = config.HIGH_VALUE_THRESHOLD if min_value is None else min_value
    rows = []
    for cid, o in offers.items():
        if value[cid] < thr:
            continue
        rows.append({"id": cid, "customer": customers[cid], "offer": o, "value_score": value[cid],
                     "conversion": conversion[cid], "expected_disbursal": round(conversion[cid]["prob"] * o["amount"])})
    rows.sort(key=lambda r: -r["expected_disbursal"])
    return {"shortlist": rows[:top_n], "considered": len(offers), "passed_value_gate": len(rows)}
