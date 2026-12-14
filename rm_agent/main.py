"""CLI entry point. python -m rm_agent.main "<request>" [--trace] [--json]"""
import argparse
import os
import sqlite3

from . import config, orchestrator, report
from .seed import seed_db


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("request", nargs="?", default="Find high-value customers likely to convert for a personal loan "
                    "this month and generate personalized WhatsApp messages.")
    ap.add_argument("--trace", action="store_true", help="print execution trace")
    ap.add_argument("--json", action="store_true", help="save output/last_run.json")
    ap.add_argument("--no-llm", action="store_true", help="force rules/templates")
    ap.add_argument("--reseed", action="store_true")
    a = ap.parse_args()
    if a.no_llm:
        os.environ["RM_NO_LLM"] = "1"; config.USE_LLM = False
    if a.reseed or not config.DB_PATH.exists():
        seed_db(config.DB_PATH)
    agent = orchestrator.Agent(sqlite3.connect(config.DB_PATH))
    st = agent.run(a.request)
    print(report.render(st))
    if agent.llm.enabled and agent.llm.last_error:
        print(f"\nNOTE: LLM call failed ({agent.llm.last_error}); rules/templates were used instead.")
    if a.trace:
        print("\nEXECUTION TRACE\n" + report.render_trace(st))
    if a.json:
        print("\nsaved:", report.save_json(st))


if __name__ == "__main__":
    main()
