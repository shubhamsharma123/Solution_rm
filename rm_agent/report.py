"""Prints the result for the RM and dumps json."""
import json

from .config import OUTPUT_DIR
from .tools.message_tools import fmt_inr


def render(st) -> str:
    it, d, L = st.intent, st.data, []
    L.append(f"REQUEST : {st.request}")
    L.append(f"INTENT  : mode={it.mode} product={it.product} city={it.city or 'any'} top_n={it.top_n} (parsed by {it.source})")
    L.append("PLAN    : " + " -> ".join(s.name for s in st.plan))
    if "ranked" not in d:
        return "\n".join(L + ["", "No result: " + "; ".join(st.errors)])
    rk, el = d["ranked"], d.get("eligibility", {})
    L.append(f"FUNNEL  : {len(d['customers'])} retrieved -> {len(el.get('offers', {}))} eligible -> "
             f"{rk['passed_value_gate']} high-value -> {len(rk['shortlist'])} shortlisted\n")
    if it.mode == "explain":
        for cid in it.customer_ids:
            if cid in el.get("rejected", {}):
                L.append(f"[{cid}] rejected by policy: {', '.join(el['rejected'][cid])}")
            elif cid not in d["customers"]:
                L.append(f"[{cid}] not found")
    for i, r in enumerate(rk["shortlist"], 1):
        c, cv, o = r["customer"], r["conversion"], r["offer"]
        rec = d["recommendations"][r["id"]]
        L.append(f"{i}. {c['name']} ({r['id']}, {c['city']}, {c['segment']})  value={r['value_score']}  "
                 f"P(convert)={cv['prob']:.0%} [ml={cv['ml']}, rule={cv['rule']}]")
        L.append(f"   why   : {'; '.join(cv['reasons']) or 'n/a'}")
        L.append(f"   offer : {rec['product_name']} up to Rs {fmt_inr(o['amount'])} @ {o['rate']}% / {o['tenor_months']}m, EMI ~Rs {fmt_inr(o['emi'])}"
                 + (f"  (alt: {rec['alternative']})" if rec["alternative"] else ""))
        L.append(f"   fit   : {rec['rationale']}")
        if "messages" in d and r["id"] in d["messages"]:
            m = d["messages"][r["id"]]
            L.append(f"   WA[{m['language']},{m['source']},{'OK' if m['approved'] else 'BLOCKED ' + str(m['compliance_issues'])}]: {m['message']}")
        L.append("")
    if st.errors:
        L.append("ERRORS: " + "; ".join(st.errors))
    return "\n".join(L)


def render_trace(st) -> str:
    return "\n".join(f"  {i + 1}. {t['step']:<42} tool={t['tool']:<20} " + (f"{t['ms']}ms -> {t['output']}" if "ms" in t else f"ERROR {t['error']}")
                     for i, t in enumerate(st.trace))


def save_json(st, name="last_run.json") -> str:
    OUTPUT_DIR.mkdir(exist_ok=True)
    p = OUTPUT_DIR / name
    payload = {"request": st.request, "intent": st.intent.__dict__, "trace": st.trace, "errors": st.errors,
               "shortlist": [{**{k: v for k, v in r.items() if k != "customer"}, "customer": r["customer"]}
                             for r in st.data.get("ranked", {}).get("shortlist", [])],
               "recommendations": st.data.get("recommendations"), "messages": st.data.get("messages")}
    p.write_text(json.dumps(payload, indent=2, ensure_ascii=False))
    return str(p)
