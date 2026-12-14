"""Fake bank data in sqlite. Same seed gives the same data."""
import sqlite3
from datetime import date, timedelta
from pathlib import Path

import numpy as np

CITIES = ["Indore", "Bhopal", "Mumbai", "Pune", "Delhi", "Bengaluru"]
FIRST = ["Aarav", "Priya", "Rohan", "Sneha", "Vikram", "Anjali", "Karan", "Neha", "Amit", "Pooja",
         "Rahul", "Divya", "Suresh", "Kavita", "Arjun", "Meera", "Nikhil", "Riya", "Manish", "Isha"]
LAST = ["Sharma", "Verma", "Patel", "Gupta", "Joshi", "Singh", "Mehta", "Iyer", "Reddy", "Jain"]
LIFE = ("travel", "electronics", "wedding", "education", "medical", "home_improvement")
ROUTINE = ("groceries", "dining", "utilities", "fuel", "shopping")

SCHEMA = """
DROP TABLE IF EXISTS customers; DROP TABLE IF EXISTS transactions;
DROP TABLE IF EXISTS events;    DROP TABLE IF EXISTS offer_history;
CREATE TABLE customers(id TEXT PRIMARY KEY, name TEXT, age INT, city TEXT, segment TEXT, occupation TEXT,
  income_monthly REAL, credit_score INT, tenure_years REAL, avg_balance REAL, existing_emi REAL,
  has_active_loan INT, whatsapp_opt_in INT, dnd INT, last_contacted_days INT, language TEXT);
CREATE TABLE transactions(id INTEGER PRIMARY KEY, customer_id TEXT, date TEXT, amount REAL, category TEXT, type TEXT);
CREATE TABLE events(id INTEGER PRIMARY KEY, customer_id TEXT, date TEXT, event_type TEXT);
CREATE TABLE offer_history(customer_id TEXT, product TEXT, converted INT);
CREATE INDEX ix_txn ON transactions(customer_id, date); CREATE INDEX ix_ev ON events(customer_id, date);
"""


def sigmoid(x):
    return 1 / (1 + np.exp(-x))


def seed_db(path: Path, n: int = 600, seed: int = 42) -> None:
    rng = np.random.default_rng(seed)
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path)
    conn.executescript(SCHEMA)
    today = date.today()
    for i in range(n):
        cid = f"C{i + 1:04d}"
        income = float(np.clip(rng.lognormal(np.log(65000), 0.5), 20000, 400000))
        credit = int(np.clip(rng.normal(730, 60), 550, 900))
        age = int(rng.integers(23, 59))
        tenure = float(rng.uniform(0.5, 15))
        has_loan = int(rng.random() < 0.3)
        emi = income * (rng.uniform(0.05, 0.35) if has_loan else rng.uniform(0, 0.1))
        salaried = rng.random() > 0.3
        segment = "premium" if income > 150000 else "affluent" if income > 80000 else "mass"
        conn.execute("INSERT INTO customers VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", (
            cid, f"{rng.choice(FIRST)} {rng.choice(LAST)}", age, str(rng.choice(CITIES)), segment,
            "salaried" if salaried else "self_employed", round(income), credit, round(tenure, 1),
            round(income * rng.uniform(0.5, 8)), round(emi), has_loan, int(rng.random() < 0.8),
            int(rng.random() < 0.08), int(rng.integers(1, 120)), "hi" if rng.random() < 0.25 else "en"))

        need = float(rng.beta(2, 5))  # hidden "need" that drives both behaviour and past outcomes
        rows = []
        for m in range(3):  # last 3 salary credits
            if salaried or rng.random() < 0.4:
                rows.append((cid, str(today - timedelta(days=15 + 30 * m)), round(income), "salary", "credit"))
        for _ in range(int(rng.integers(20, 35))):
            rows.append((cid, str(today - timedelta(days=int(rng.integers(0, 90)))),
                         round(income * rng.uniform(0.005, 0.08)), str(rng.choice(ROUTINE)), "debit"))
        for _ in range(rng.poisson(0.5 + 6 * need)):
            rows.append((cid, str(today - timedelta(days=int(rng.integers(0, 90)))),
                         round(income * rng.uniform(0.3, 1.5)), str(rng.choice(LIFE)), "debit"))
        conn.executemany("INSERT INTO transactions(customer_id,date,amount,category,type) VALUES (?,?,?,?,?)", rows)
        conn.executemany("INSERT INTO events(customer_id,date,event_type) VALUES (?,?,?)",
                         [(cid, str(today - timedelta(days=int(rng.integers(0, 30)))), "loan_calculator_view")
                          for _ in range(rng.poisson(6 * need))])
        if rng.random() < 0.65:  # some customers got an offer in the past
            foir = emi / income
            p = sigmoid(-3.0 + 5.5 * need + 1.0 * (credit - 730) / 60 - 3.0 * foir + (0.4 if salaried else 0))
            conn.execute("INSERT INTO offer_history VALUES (?,?,?)", (cid, "personal_loan", int(rng.random() < p)))
    conn.commit()
    conn.close()
