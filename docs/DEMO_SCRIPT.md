# Demo notes (about 8 minutes)

1. Intro and the diagram from the README. About a minute.
2. Main request: `python -m rm_agent.main --trace`. Show the funnel numbers, the reasons per customer,
   the offer and EMI, and the messages. Then the trace. About 2.5 minutes.
3. Different intent: `python -m rm_agent.main "Top 3 top-up loan prospects in Indore, just list them" --trace`.
   The plan has no messaging step and everyone listed already has a loan. About 2 minutes.
4. Explain mode: `python -m rm_agent.main "Why is C0211 a good personal loan lead?"`. About 1.5 minutes.
5. Hindi messages for Pune (optional extra). About 1 minute.
6. Open `compliance_check` in `tools/message_tools.py`, run `pytest -q`.
7. Trade-offs: synthetic data, rule planner vs LLM, sequential steps, how it would scale.
