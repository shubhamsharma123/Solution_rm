# RM Copilot

A small agent that helps a Relationship Manager find loan leads and draft WhatsApp messages for them.
You type a request like

> Find high-value customers likely to convert for a personal loan this month and generate personalized WhatsApp messages.

and it works out a plan, calls a set of tools (CRM queries, credit policy, a scoring model, a message writer)
and prints a ranked shortlist with the reasons, an offer and a ready-to-send message for each customer.

## How it fits together

```mermaid
flowchart LR
    RM[RM request] --> P[Planner]
    P --> O[Orchestrator]
    O <--> S[(State)]
    O --> D[data tools]
    O --> SC[scoring tools]
    O --> PR[product tool]
    O --> M[message tool + compliance check]
    D --> DB[(SQLite CRM)]
    SC --> ML[logreg + rules]
    M --> L{{LLM, optional}}
    O --> R[Report / JSON]
```

Roughly: request, then planner, then orchestrator calling tools, then a report.

```
rm_agent/
  planner.py        request -> intent -> list of steps
  orchestrator.py   runs the steps, keeps state, retries, records a trace
  state.py          Intent, Step, AgentState
  model.py          conversion model
  llm.py            optional Groq client
  seed.py           makes the fake data
  report.py         output formatting
  tools/            data, scoring, product, message tools
tests/
```

## What happens on a request

1. The planner works out what the RM wants: find only, find and write messages, or explain a customer. It also picks up
   the product, city, how many customers, and the language. It asks Groq if a key is set, otherwise it uses regexes.
2. It builds the steps for that intent. A "just list them" request has no messaging step, for example.
3. The orchestrator runs them in order. Each step reads from and writes to a shared state dict.
4. The tool order is: retrieve customers, build features, check eligibility, score value, estimate conversion,
   rank, recommend a product, write and check messages.
5. The report shows how many customers survived each stage, why each one was picked, the offer and the message.
   `--trace` also prints every step with timings.

## Tools

- `retrieve_customers`: CRM lookup. For outreach it only returns people who opted in to WhatsApp and aren't on DND,
  so a non-consented customer can't reach the message step at all.
- `fetch_features`: spend on big-ticket categories, loan calculator views, existing obligations, balance vs income,
  whether salary arrives regularly.
- `check_eligibility`: age, credit score and obligations-to-income rules. Sizes the offer from the EMI headroom and
  gives a rejection reason when someone fails.
- `score_value`: 0 to 100 from income, balance, credit score, tenure and spend.
- `predict_conversion`: 70% logistic regression, 30% a hand-written score. Also returns the top reasons.
- `rank_shortlist`: drops anyone under the value cutoff (55) and ranks by probability times offer amount.
- `recommend_product`: top-up if the customer already has a loan with us, personal loan otherwise.
- `generate_messages`: asks Groq if a key is set, otherwise fills a template (English or Hindi). Every message goes
  through `compliance_check` and falls back to the template if it fails twice.

Tools are plain functions registered in `tools/registry.py`, so adding one means writing the function and adding a step.

## Decisions I made

- Eligibility runs before scoring. There's no point pitching someone the bank would decline.
- The model is blended with rules so there's something sensible when training data is thin, and so I can show reasons.
- Consent and compliance are code, not prompt instructions. The LLM only writes text; it doesn't decide who gets contacted,
  how much they're offered, or whether a message goes out.
- Medical spending can raise someone's rank internally but customer messages only say something generic like
  "have upcoming expenses to manage?".
- The app works fully without an API key.

## Limitations

- All data is synthetic. The same hidden variable generates both the behaviour and the past outcomes, so the
  probabilities look better than they would on real data. I haven't reported AUC or calibration for that reason.
- I couldn't test the LLM path against the live API. The tests and demo runs use the rules and template path.
- Steps run one after another. That's fine for a few hundred customers; a real bank would need batch retrieval and a feature store.
- Top-up eligibility reuses the personal loan headroom because there's no outstanding principal in the data.
- "This month" just means the model's 30-day window, there's no date parsing.
- Rule-based parsing is simple: a city name, "top N", a few keywords. Odd phrasing needs the LLM.
- Nothing is sent. Messages are drafts for the RM to review.

## Running it

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

python -m rm_agent.main
python -m rm_agent.main "Top 3 top-up loan prospects in Indore, just list them" --trace
python -m rm_agent.main "Why is C0211 a good personal loan lead?"
python -m rm_agent.main "personal loan leads in Pune, top 3, messages in Hindi" --json

pytest -q
```

The database is created on the first run. For LLM mode, copy `.env.example` to `.env` and put your Groq key
in it (keys are created at https://console.groq.com/keys). `.env` is git-ignored, so the key never gets committed.
`RM_LLM_MODEL` changes the model (default `llama-3.3-70b-versatile`). `--no-llm` forces templates.
If a Groq call fails, the run falls back to templates and prints a note saying why.

Demo outline is in `docs/DEMO_SCRIPT.md`.
# Solution_rm
