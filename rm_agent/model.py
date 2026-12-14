"""Conversion model: logistic regression on past offer outcomes, mixed with a simple rule score."""
import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.preprocessing import StandardScaler

from .tools.data_tools import compute_features

FEATS = ["credit_score", "foir", "balance_to_income", "life_spend_ratio", "calc_views_30d",
         "salary_regular", "has_active_loan", "tenure"]
REASON_TEXT = {
    "calc_views_30d": "recently explored loan calculators",
    "life_spend_ratio": "recent large planned-type spends ({cat})",
    "credit_score": "strong credit profile",
    "foir": "low existing obligations",
    "salary_regular": "regular salary credits",
    "balance_to_income": "healthy balance relative to income",
    "tenure": "long relationship with the bank",
    "has_active_loan": "already a borrowing customer",
}


def rule_score(f: dict) -> float:
    """Hand-written score in [0,1]. Also the fallback when there is too little training data."""
    s = 0.05 + 0.07 * min(f["calc_views_30d"], 6) + 0.20 * min(f["life_spend_ratio"], 1.5) / 1.5
    s += 0.10 * (f["credit_score"] >= 750) + 0.05 * f["salary_regular"] - 0.15 * max(f["foir"] - 0.3, 0)
    return float(np.clip(s, 0, 1))


class ConversionModel:
    def __init__(self, conn):
        rows = conn.execute("SELECT c.*, h.converted FROM customers c JOIN offer_history h ON h.customer_id=c.id").fetchall()
        cols = [d[0] for d in conn.execute("SELECT c.*, h.converted FROM customers c JOIN offer_history h "
                                           "ON h.customer_id=c.id LIMIT 1").description]
        X, y = [], []
        for r in rows:
            c = dict(zip(cols, r)); f = compute_features(conn, c)
            X.append([f[k] for k in FEATS]); y.append(c["converted"])
        self.ready = len(set(y)) == 2 and len(y) >= 50
        if self.ready:
            self.scaler = StandardScaler().fit(X)
            self.clf = LogisticRegression(max_iter=1000).fit(self.scaler.transform(X), y)
        self.n_train = len(y)

    def predict(self, f: dict) -> dict:
        r = rule_score(f)
        if not self.ready:
            return {"prob": round(r, 3), "ml": None, "rule": round(r, 3), "reasons": []}
        z = self.scaler.transform([[f[k] for k in FEATS]])[0]
        ml = float(self.clf.predict_proba([z])[0][1])
        contrib = sorted(zip(FEATS, self.clf.coef_[0] * z), key=lambda t: -t[1])
        reasons = [REASON_TEXT[k].format(cat=f.get("top_life_category") or "n/a")
                   for k, v in contrib if v > 0.15][:3]
        return {"prob": round(0.7 * ml + 0.3 * r, 3), "ml": round(ml, 3), "rule": round(r, 3), "reasons": reasons}
