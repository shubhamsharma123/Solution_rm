import sqlite3

import pytest

from rm_agent import config, orchestrator, planner
from rm_agent.seed import seed_db
from rm_agent.tools.message_tools import compliance_check, fmt_inr
from rm_agent.tools.scoring_tools import check_eligibility


@pytest.fixture(scope="module")
def agent(tmp_path_factory):
    p = tmp_path_factory.mktemp("db") / "t.db"
    seed_db(p, n=300)
    return orchestrator.Agent(sqlite3.connect(p))


def test_fmt_inr():
    assert fmt_inr(1250000) == "12,50,000" and fmt_inr(999) == "999"


def test_intent_rules():
    it = planner.parse_intent_rules("Top 3 top-up loan prospects in Indore, no messages", ["Indore", "Pune"])
    assert (it.product, it.city, it.top_n, it.mode) == ("top_up_loan", "Indore", 3, "find_only")
    assert planner.parse_intent_rules("why is C0012 a good lead", []).mode == "explain"


def test_plan_shape_depends_on_intent():
    full = planner.build_plan(planner.parse_intent_rules("personal loan leads + whatsapp", []))
    only = planner.build_plan(planner.parse_intent_rules("just find personal loan leads", []))
    assert full[-1].tool == "generate_messages" and only[-1].tool != "generate_messages"


def test_full_run_respects_policy_and_consent(agent):
    st = agent.run("Find high-value customers likely to convert for a personal loan this month and generate messages")
    assert not st.errors and st.data["ranked"]["shortlist"]
    for r in st.data["ranked"]["shortlist"]:
        c, m = r["customer"], st.data["messages"][r["id"]]
        assert c["whatsapp_opt_in"] == 1 and c["dnd"] == 0                      # consent gate
        assert c["credit_score"] >= config.MIN_CREDIT_SCORE                     # policy gate
        assert r["value_score"] >= config.HIGH_VALUE_THRESHOLD                  # value gate
        assert m["approved"] and not m["compliance_issues"]


def test_top_up_only_for_active_loan_holders(agent):
    st = agent.run("top 5 top-up loan customers, just list them")
    assert "messages" not in st.data
    assert all(r["customer"]["has_active_loan"] for r in st.data["ranked"]["shortlist"])


def test_compliance_blocks_bad_copy():
    c = {"whatsapp_opt_in": 1, "dnd": 0}
    bad = "Guaranteed approval! Your credit score is great. Loan Rs 5,00,000"
    issues = compliance_check(bad, c, {"amount": 500000})
    assert "contains prohibited/sensitive wording" in issues and "missing opt-out" in issues
    assert "customer on DND" in compliance_check("x", {"whatsapp_opt_in": 1, "dnd": 1}, {"amount": 1})


def test_ineligible_gets_reason(agent):
    c = {"X": {"id": "X", "age": 30, "credit_score": 600, "income_monthly": 50000, "existing_emi": 0, "has_active_loan": 0}}
    out = check_eligibility(None, c, {"X": {}}, "personal_loan")
    assert "credit score below policy" in out["rejected"]["X"]
