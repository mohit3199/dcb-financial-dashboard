#!/usr/bin/env python3
"""
Generate synthetic financial data for a Direct Carrier Billing (DCB) business,
for a Power BI financial performance dashboard.

All figures are fake. Operators and services are invented.

Tables written (star schema):
  dim_date.csv            one row per day
  dim_operator.csv        operator, country, revenue-share %
  dim_service.csv         service, category
  fact_revenue_daily.csv  date x operator x service: billing, shares, payouts, refunds, fraud loss
  fact_opex_monthly.csv   month x cost centre: operating expenses
  fact_budget_monthly.csv month x metric: budget for revenue, gross margin, opex

Usage:
  python generate_finance_data.py --start 2025-01-01 --months 24 --out data
"""
import argparse
import logging
import sys
from pathlib import Path

import numpy as np
import pandas as pd


def setup_logging(log_file: Path) -> logging.Logger:
    log_file.parent.mkdir(parents=True, exist_ok=True)
    logger = logging.getLogger("generate_finance_data")
    logger.setLevel(logging.INFO)
    fmt = logging.Formatter("%(asctime)s | %(levelname)s | %(message)s")
    for h in (logging.StreamHandler(sys.stdout), logging.FileHandler(log_file, encoding="utf-8")):
        h.setFormatter(fmt)
        logger.addHandler(h)
    return logger


OPERATORS = pd.DataFrame([
    ("OP_GH1", "Ghana Operator A", "Ghana", "West Africa", 0.45, 9000),
    ("OP_NG1", "Nigeria Operator A", "Nigeria", "West Africa", 0.50, 16000),
    ("OP_NG2", "Nigeria Operator B", "Nigeria", "West Africa", 0.55, 7000),
    ("OP_KE1", "Kenya Operator A", "Kenya", "East Africa", 0.40, 11000),
    ("OP_PL1", "Poland Operator A", "Poland", "Europe", 0.35, 4000),
    ("OP_LA1", "LatAm Operator A", "Brazil", "Latin America", 0.45, 5000),
], columns=["operator_id", "operator_name", "country", "region", "operator_share_pct", "base_daily_billing_usd"])

SERVICES = pd.DataFrame([
    ("SVC01", "GameZone Daily", "Games", 0.28),
    ("SVC02", "Football Alerts", "Sports", 0.22),
    ("SVC03", "Faith Quotes", "Lifestyle", 0.10),
    ("SVC04", "Music Box", "Music", 0.18),
    ("SVC05", "Learn English", "Education", 0.12),
    ("SVC06", "Video Clips Plus", "Video", 0.10),
], columns=["service_id", "service_name", "category", "mix"])

COST_CENTRES = [  # cost centre, category, base monthly USD
    ("Operations", "People", 42000), ("Tech & Data", "People", 58000), ("Sales", "People", 30000),
    ("Cloud Hosting", "Infrastructure", 18000), ("Software Licences", "Infrastructure", 6000),
    ("Marketing", "Growth", 15000), ("Office & Admin", "G&A", 9000), ("Legal & Compliance", "G&A", 5000),
]


def main():
    ap = argparse.ArgumentParser(description="Generate synthetic DCB finance data for Power BI.")
    ap.add_argument("--start", default="2025-01-01")
    ap.add_argument("--months", type=int, default=24)
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--out", default="data")
    args = ap.parse_args()

    log = setup_logging(Path("logs") / "generate_finance_data.log")
    rng = np.random.default_rng(args.seed)
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)

    dates = pd.date_range(args.start, periods=args.months, freq="MS")
    days = pd.date_range(dates[0], dates[-1] + pd.offsets.MonthEnd(0), freq="D")

    dim_date = pd.DataFrame({"date": days})
    dim_date["year"] = dim_date.date.dt.year
    dim_date["quarter"] = "Q" + dim_date.date.dt.quarter.astype(str)
    dim_date["month_num"] = dim_date.date.dt.month
    dim_date["month"] = dim_date.date.dt.strftime("%b")
    dim_date["year_month"] = dim_date.date.dt.strftime("%Y-%m")
    dim_date["month_start"] = dim_date.date.dt.to_period("M").dt.to_timestamp()
    dim_date["weekday"] = dim_date.date.dt.strftime("%a")

    # ---- daily revenue
    rows = []
    t = np.arange(len(days))
    for op in OPERATORS.itertuples():
        growth = 1 + rng.uniform(0.004, 0.02) * t / 30           # monthly growth per operator
        season = 1 + 0.08 * np.sin(2 * np.pi * (days.dayofyear.to_numpy() / 365.25 - 0.2))  # festive/season effect
        weekend = np.where(days.dayofweek >= 5, 1.1, 1.0)
        # one operator has a fraud wave mid-period
        fraud_rate = np.full(len(days), 0.015)
        if op.operator_id == "OP_NG2":
            wave = (t > len(days) * 0.55) & (t < len(days) * 0.70)
            fraud_rate[wave] = 0.09
        for svc in SERVICES.itertuples():
            billing = op.base_daily_billing_usd * svc.mix * growth * season * weekend * rng.normal(1, 0.07, len(days))
            billing = billing.clip(min=0)
            refunds = billing * (0.02 + fraud_rate * 0.6) * rng.uniform(0.8, 1.2, len(days))
            fraud = billing * fraud_rate * rng.uniform(0.7, 1.3, len(days))
            op_share = billing * op.operator_share_pct
            net = billing - op_share - refunds
            payout = net * rng.uniform(0.35, 0.45, len(days))
            rows.append(pd.DataFrame({
                "date": days, "operator_id": op.operator_id, "service_id": svc.service_id,
                "gross_billing_usd": billing.round(2), "operator_share_usd": op_share.round(2),
                "refunds_usd": refunds.round(2), "net_revenue_usd": net.round(2),
                "publisher_payout_usd": payout.round(2), "fraud_loss_usd": fraud.round(2),
                "subscriptions": (billing / rng.uniform(0.15, 0.3)).astype(int),
            }))
    rev = pd.concat(rows, ignore_index=True)
    rev["gross_margin_usd"] = (rev.net_revenue_usd - rev.publisher_payout_usd).round(2)

    # ---- monthly opex
    opex = []
    for i, m in enumerate(dates):
        for cc, cat, base in COST_CENTRES:
            drift = 1 + 0.01 * i + (0.08 if cc == "Cloud Hosting" and i > args.months * 0.6 else 0)
            opex.append((m, cc, cat, round(base * drift * rng.normal(1, 0.05), 2)))
    opex = pd.DataFrame(opex, columns=["month_start", "cost_centre", "category", "opex_usd"])

    # ---- monthly budget (planned slightly above trend for revenue)
    monthly = rev.assign(month_start=rev.date.dt.to_period("M").dt.to_timestamp()).groupby("month_start")[
        ["net_revenue_usd", "gross_margin_usd"]].sum()
    opex_m = opex.groupby("month_start").opex_usd.sum()
    budget = []
    for m in dates:
        budget += [(m, "Net Revenue", round(monthly.loc[m, "net_revenue_usd"] * rng.uniform(0.97, 1.08), -2)),
                   (m, "Gross Margin", round(monthly.loc[m, "gross_margin_usd"] * rng.uniform(0.97, 1.08), -2)),
                   (m, "Opex", round(opex_m.loc[m] * rng.uniform(0.95, 1.02), -2))]
    budget = pd.DataFrame(budget, columns=["month_start", "metric", "budget_usd"])

    dim_date.to_csv(out / "dim_date.csv", index=False)
    OPERATORS.drop(columns=["base_daily_billing_usd"]).to_csv(out / "dim_operator.csv", index=False)
    SERVICES.drop(columns=["mix"]).to_csv(out / "dim_service.csv", index=False)
    rev.to_csv(out / "fact_revenue_daily.csv", index=False)
    opex.to_csv(out / "fact_opex_monthly.csv", index=False)
    budget.to_csv(out / "fact_budget_monthly.csv", index=False)

    tot = rev[["gross_billing_usd", "net_revenue_usd", "gross_margin_usd", "fraud_loss_usd"]].sum()
    log.info("Wrote %s revenue rows, %s opex rows, %s budget rows to %s", f"{len(rev):,}", len(opex), len(budget), out.resolve())
    log.info("Totals: billing $%s | net revenue $%s | gross margin $%s | fraud loss $%s | opex $%s",
             *(f"{v:,.0f}" for v in [*tot, opex.opex_usd.sum()]))


if __name__ == "__main__":
    main()
