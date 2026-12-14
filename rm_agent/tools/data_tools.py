"""Data retrieval. Parameterised SQL only."""
from datetime import date, timedelta

from .. import config
from .registry import tool


def _row_dict(cur, row):
    return {d[0]: row[i] for i, d in enumerate(cur.description)}


@tool("retrieve_customers", "Get customers from the CRM by city or ids. For outreach, only those opted in to WhatsApp and not on DND.")
def retrieve_customers(ctx, city=None, customer_ids=None, outreach=True):
    sql, args = "SELECT * FROM customers WHERE 1=1", []
    if city:
        sql += " AND city = ? COLLATE NOCASE"; args.append(city)
    if customer_ids:
        sql += f" AND id IN ({','.join('?' * len(customer_ids))})"; args += customer_ids
    if outreach:
        sql += " AND whatsapp_opt_in = 1 AND dnd = 0"
    cur = ctx.conn.execute(sql, args)
    return {r["id"]: r for r in (_row_dict(cur, x) for x in cur.fetchall())}


def compute_features(conn, c: dict) -> dict:
    cid, today = c["id"], date.today()
    d90, d30 = str(today - timedelta(days=90)), str(today - timedelta(days=30))
    ph = ",".join("?" * len(config.LIFE_EVENT_CATEGORIES))
    life = conn.execute(f"SELECT category, SUM(amount) FROM transactions WHERE customer_id=? AND type='debit' "
                        f"AND date>=? AND category IN ({ph}) GROUP BY category ORDER BY 2 DESC",
                        (cid, d90, *config.LIFE_EVENT_CATEGORIES)).fetchall()
    sal = conn.execute("SELECT COUNT(*) FROM transactions WHERE customer_id=? AND category='salary' AND date>=?",
                       (cid, d90)).fetchone()[0]
    spend = conn.execute("SELECT COALESCE(SUM(amount),0) FROM transactions WHERE customer_id=? AND type='debit' "
                         "AND date>=?", (cid, d90)).fetchone()[0]
    calc = conn.execute("SELECT COUNT(*) FROM events WHERE customer_id=? AND event_type='loan_calculator_view' "
                        "AND date>=?", (cid, d30)).fetchone()[0]
    inc = c["income_monthly"]
    return {
        "credit_score": c["credit_score"], "tenure": c["tenure_years"], "age": c["age"],
        "foir": c["existing_emi"] / inc, "balance_to_income": c["avg_balance"] / inc,
        "life_spend_ratio": sum(a for _, a in life) / inc, "top_life_category": life[0][0] if life else None,
        "calc_views_30d": calc, "salary_regular": int(sal >= 3), "has_active_loan": c["has_active_loan"],
        "monthly_spend": spend / 3,
    }


@tool("fetch_features", "Build per-customer features from the last 90 days of transactions and 30 days of app events.")
def fetch_features(ctx, customers):
    return {cid: compute_features(ctx.conn, c) for cid, c in customers.items()}
