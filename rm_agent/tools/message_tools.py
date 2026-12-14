"""WhatsApp message generation and the compliance check. Every message has to pass the check."""
import re

from .. import config
from .registry import tool

HOOKS = {  # opening line per spend category. medical is kept generic on purpose
    "en": {"travel": "Planning a trip?", "electronics": "Upgrading your gadgets?", "wedding": "Planning a celebration?",
           "education": "Investing in education?", "home_improvement": "Giving your home a makeover?",
           "medical": "Have upcoming expenses to manage?", "calc": "We noticed you were exploring EMI options.",
           None: "As a valued customer,"},
    "hi": {"travel": "यात्रा की योजना बना रहे हैं?", "electronics": "नए गैजेट्स लेने की सोच रहे हैं?",
           "wedding": "किसी समारोह की तैयारी कर रहे हैं?", "education": "शिक्षा में निवेश कर रहे हैं?",
           "home_improvement": "घर को नया रूप देना चाहते हैं?", "medical": "आगामी खर्चों के लिए तैयारी कर रहे हैं?",
           "calc": "हमने देखा कि आप EMI विकल्प देख रहे थे।", None: "हमारे सम्मानित ग्राहक के रूप में,"},
}
TEMPLATES = {
    "en": ("Hi {first}, {hook} {bank} has a pre-approved {product} offer for you: up to ₹{amount} at {rate}% p.a., "
           "EMI from about ₹{emi}/month for {tenor} months. Want me to start it? Just reply YES and I'll call you. "
           "- {rm}, {bank}. T&C apply. Reply STOP to opt out."),
    "hi": ("नमस्ते {first}, {hook} {bank} की ओर से आपके लिए प्री-अप्रूव्ड {product} ऑफर: ₹{amount} तक, {rate}% वार्षिक, "
           "{tenor} महीनों के लिए लगभग ₹{emi}/माह EMI। शुरू करना चाहेंगे? YES लिखें, मैं कॉल करूँगा। "
           "- {rm}, {bank}. शर्तें लागू। बंद करने के लिए STOP लिखें।"),
}
BANNED = re.compile(r"guarantee|100%|no documents|instant approval|assured|credit score|cibil|medical|hospital|health", re.I)


def fmt_inr(n: int) -> str:
    s = str(int(n))
    return s if len(s) <= 3 else re.sub(r"(\d+?)(?=(\d\d)+(\d)$)", r"\1,", s)


def compliance_check(msg: str, customer: dict, offer: dict) -> list[str]:
    issues = []
    if not customer["whatsapp_opt_in"]: issues.append("no WhatsApp consent")
    if customer["dnd"]: issues.append("customer on DND")
    if BANNED.search(msg): issues.append("contains prohibited/sensitive wording")
    if len(msg) > 700: issues.append("too long for WhatsApp outreach")
    if not re.search(r"STOP", msg): issues.append("missing opt-out")
    if not re.search(r"T&C|शर्तें", msg): issues.append("missing T&C disclaimer")
    if fmt_inr(offer["amount"]) not in msg: issues.append("offer amount not stated / mismatched")
    return issues


def _hook(f: dict, lang: str) -> str:
    """Recent big spend first, then calculator views, then a generic opener."""
    h = HOOKS[lang]
    if f["life_spend_ratio"] > 0.5 and f["top_life_category"]: return h[f["top_life_category"]]
    if f["calc_views_30d"] >= 2: return h["calc"]
    return h[None]


def template_message(c, f, offer, rec, lang, rm) -> str:
    return TEMPLATES[lang].format(first=c["name"].split()[0], hook=_hook(f, lang), bank=config.BANK_NAME,
                                  product=rec["product_name"], amount=fmt_inr(offer["amount"]), rate=offer["rate"],
                                  emi=fmt_inr(offer["emi"]), tenor=offer["tenor_months"], rm=rm)


def llm_message(ctx, c, f, offer, rec, lang, rm):
    sys = ("You write short, warm WhatsApp outreach for a bank Relationship Manager. Rules: max 70 words; use ONLY the "
           "facts given; never mention credit score, health/medical spending, or guarantee approval; state the exact "
           "offer amount; end with 'T&C apply. Reply STOP to opt out.' (Hindi: 'शर्तें लागू। बंद करने के लिए STOP लिखें।'); "
           f"language: {'Hindi' if lang == 'hi' else 'English'}. Output the message only.")
    hook = _hook(f, "en")
    usr = (f"Customer first name: {c['name'].split()[0]}\nContext hook: {hook}\nProduct: {rec['product_name']}\n"
           f"Offer: up to Rs {fmt_inr(offer['amount'])} at {offer['rate']}% p.a., EMI ~Rs {fmt_inr(offer['emi'])} for "
           f"{offer['tenor_months']} months\nSender: {rm}, {config.BANK_NAME}\nCall to action: reply YES for a call.")
    return ctx.llm.complete(sys, usr)


@tool("generate_messages", "Write WhatsApp messages (LLM or template), check each one, retry, then fall back to the template.")
def generate_messages(ctx, shortlist, features, recommendations, language=None, rm_name="Your Relationship Manager"):
    out = {}
    for r in shortlist:
        cid, c, f, rec = r["id"], r["customer"], features[r["id"]], recommendations[r["id"]]
        lang = language or c["language"]
        msg, source, issues = None, "template", []
        for _ in range(2):  # try the LLM twice, then use the template
            cand = llm_message(ctx, c, f, r["offer"], rec, lang, rm_name) if ctx.llm.enabled else None
            if cand and not (issues := compliance_check(cand, c, r["offer"])):
                msg, source = cand, "llm"; break
        if msg is None:
            msg = template_message(c, f, r["offer"], rec, lang, rm_name)
            issues = compliance_check(msg, c, r["offer"])
        out[cid] = {"message": msg, "language": lang, "source": source, "compliance_issues": issues,
                    "approved": not issues}
    return out
