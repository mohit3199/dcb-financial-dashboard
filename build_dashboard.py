#!/usr/bin/env python3
"""
Build the web financial performance dashboard (docs/index.html) from the generated finance data.
The page is static and is published with GitHub Pages.

Usage:
  python build_dashboard.py --data data --out docs/index.html
"""
import argparse
import logging
import sys
from pathlib import Path

import pandas as pd

from dashboard_template import render


def setup_logging(log_file: Path) -> logging.Logger:
    log_file.parent.mkdir(parents=True, exist_ok=True)
    logger = logging.getLogger("build_dashboard")
    logger.setLevel(logging.INFO)
    fmt = logging.Formatter("%(asctime)s | %(levelname)s | %(message)s")
    for h in (logging.StreamHandler(sys.stdout), logging.FileHandler(log_file, encoding="utf-8")):
        h.setFormatter(fmt)
        logger.addHandler(h)
    return logger


def main():
    ap = argparse.ArgumentParser(description="Build the static finance dashboard.")
    ap.add_argument("--data", default="data")
    ap.add_argument("--out", default="docs/index.html")
    args = ap.parse_args()
    log = setup_logging(Path("logs") / "build_dashboard.log")
    d = Path(args.data)

    rev = pd.read_csv(d / "fact_revenue_daily.csv", parse_dates=["date"])
    opex = pd.read_csv(d / "fact_opex_monthly.csv", parse_dates=["month_start"])
    bud = pd.read_csv(d / "fact_budget_monthly.csv", parse_dates=["month_start"])
    ops = pd.read_csv(d / "dim_operator.csv")
    svc = pd.read_csv(d / "dim_service.csv")
    rev = rev.merge(ops, on="operator_id").merge(svc, on="service_id")
    rev["m"] = rev.date.dt.to_period("M").dt.to_timestamp()
    rev["year"] = rev.date.dt.year

    money = ["gross_billing_usd", "operator_share_usd", "refunds_usd", "net_revenue_usd",
             "publisher_payout_usd", "gross_margin_usd", "fraud_loss_usd"]
    mon = rev.groupby("m")[money].sum()
    mon["opex"] = opex.groupby("month_start").opex_usd.sum()
    mon["ebitda"] = mon.gross_margin_usd - mon.opex
    b = bud.pivot(index="month_start", columns="metric", values="budget_usd")
    mon["bud_rev"] = b["Net Revenue"]
    mon["bud_opex"] = b["Opex"]
    labels = [x.strftime("%b %y") for x in mon.index]

    last_year = rev.year.max()
    ly = rev[rev.year == last_year]
    py = rev[rev.year == last_year - 1]
    ly_m = mon[mon.index.year == last_year]
    tot = ly[money].sum()
    k = {
        "year": int(last_year),
        "net": float(tot.net_revenue_usd),
        "yoy": float(tot.net_revenue_usd / py.net_revenue_usd.sum() - 1),
        "vs_bud": float(ly_m.net_revenue_usd.sum() / ly_m.bud_rev.sum() - 1),
        "gm": float(tot.gross_margin_usd / tot.net_revenue_usd),
        "ebitda": float(ly_m.ebitda.sum()),
        "ebitda_m": float(ly_m.ebitda.sum() / ly_m.net_revenue_usd.sum()),
        "fraud": float(tot.fraud_loss_usd),
        "fraud_pct": float(tot.fraud_loss_usd / tot.gross_billing_usd),
    }
    bridge = [("Gross billing", tot.gross_billing_usd), ("Operator share", -tot.operator_share_usd),
              ("Refunds", -tot.refunds_usd), ("Publisher payouts", -tot.publisher_payout_usd)]

    reg = rev.pivot_table(index="m", columns="region", values="net_revenue_usd", aggfunc="sum")
    fr = rev.pivot_table(index="m", columns="operator_name", values=["fraud_loss_usd", "gross_billing_usd"], aggfunc="sum")
    fraud_pct = (fr["fraud_loss_usd"] / fr["gross_billing_usd"]).round(4)
    svc_t = ly.groupby(["service_name", "category"]).agg(net=("net_revenue_usd", "sum"), gm=("gross_margin_usd", "sum")).reset_index()
    svc_py = py.groupby("service_name").net_revenue_usd.sum()
    svc_t["yoy"] = svc_t.net / svc_t.service_name.map(svc_py) - 1
    svc_t = svc_t.sort_values("net", ascending=False)
    oc = opex[opex.month_start.dt.year == last_year].groupby("cost_centre").opex_usd.sum()
    oc_py = opex[opex.month_start.dt.year == last_year - 1].groupby("cost_centre").opex_usd.sum()
    oc_t = pd.DataFrame({"cc": oc.index, "opex": oc.values, "yoy": (oc / oc_py - 1).values}).sort_values("opex", ascending=False)

    data = {
        "k": k, "labels": labels,
        "rev": mon.net_revenue_usd.round(0).tolist(), "bud": mon.bud_rev.round(0).tolist(),
        "ebitda": mon.ebitda.round(0).tolist(), "opex": mon.opex.round(0).tolist(),
        "ebitda_m": (mon.ebitda / mon.net_revenue_usd).round(4).tolist(),
        "bridge": [[n, round(float(v), 0)] for n, v in bridge],
        "reg": {c: reg[c].round(0).tolist() for c in reg.columns},
        "fraud": {c: fraud_pct[c].tolist() for c in fraud_pct.columns},
        "svc": svc_t.round(4).to_dict("records"), "oc": oc_t.round(4).to_dict("records"),
    }

    body = """
<div class="kpis">
 <div class="kpi"><div class="l" id="ky">Net revenue</div><div class="v" id="k1"></div><div class="s" id="k1s"></div></div>
 <div class="kpi"><div class="l">vs budget</div><div class="v" id="k2"></div><div class="s">net revenue, full year</div></div>
 <div class="kpi"><div class="l">Gross margin</div><div class="v" id="k3"></div><div class="s">after publisher payouts</div></div>
 <div class="kpi"><div class="l">EBITDA</div><div class="v" id="k4"></div><div class="s" id="k4s"></div></div>
 <div class="kpi"><div class="l">Fraud loss</div><div class="v" id="k5"></div><div class="s" id="k5s"></div></div>
</div>
<div class="grid">
 <div class="card wide"><h2>Net revenue vs budget</h2><p class="sub">Monthly, 24 months. Dashed line = budget</p><div class="chart"><canvas id="c1"></canvas></div></div>
 <div class="card"><h2 id="h2"></h2><p class="sub">How billing turns into gross margin</p><div class="chart"><canvas id="c2"></canvas></div></div>
 <div class="card"><h2>Net revenue by region</h2><p class="sub">West Africa drives most of the business</p><div class="chart"><canvas id="c3"></canvas></div></div>
 <div class="card"><h2>EBITDA and margin</h2><p class="sub">Bars = EBITDA, line = EBITDA margin (right axis)</p><div class="chart"><canvas id="c4"></canvas></div></div>
 <div class="card"><h2>Fraud loss as % of billing, by operator</h2><p class="sub">Nigeria Operator B had a fraud wave from Feb to May 2026, about 6x its normal rate</p><div class="chart"><canvas id="c5"></canvas></div></div>
 <div class="card"><h2 id="h6"></h2><p class="sub">Net revenue and growth vs previous year</p><table id="t1"></table></div>
 <div class="card"><h2 id="h7"></h2><p class="sub">Operating expenses and growth vs previous year</p><table id="t2"></table></div>
</div>"""

    script = """
const K=D.k;ky.textContent='Net revenue '+K.year;k1.textContent=kfmt(K.net);k1s.textContent=(K.yoy>=0?'+':'')+pct(K.yoy)+' vs '+(K.year-1);
k2.textContent=(K.vs_bud>=0?'+':'')+pct(K.vs_bud);k2.style.color=K.vs_bud>=0?'var(--ok)':'var(--bad)';k3.textContent=pct(K.gm);
k4.textContent=kfmt(K.ebitda);k4s.textContent=pct(K.ebitda_m)+' margin';k5.textContent=kfmt(K.fraud);k5s.textContent=pct(K.fraud_pct)+' of billing';
h2.textContent='Billing to margin, '+K.year;h6.textContent='Services, '+K.year;h7.textContent='Opex by cost centre, '+K.year;
const ax={x:{ticks:{maxRotation:0,autoSkip:true,maxTicksLimit:12}}};
mk('c1',{type:'line',data:{labels:D.labels,datasets:[{label:'Net revenue',data:D.rev,borderColor:C[0],backgroundColor:C[0]+'22',fill:true,tension:.3,pointRadius:2},
 {label:'Budget',data:D.bud,borderColor:'#9ca3af',borderDash:[6,4],pointRadius:0,tension:.3}]},options:{interaction:{mode:'index',intersect:false},scales:{...ax,y:{ticks:{callback:kfmt}}},plugins:{tooltip:{callbacks:{label:c=>c.dataset.label+': '+usd(c.raw)}}}}});
let run=0;const wf=D.bridge.map(([n,v],i)=>{const s=i==0?0:run;run+=v;return[n,[Math.min(s,run),Math.max(s,run)],v]});wf.push(['Gross margin',[0,run],run]);
mk('c2',{type:'bar',data:{labels:wf.map(w=>w[0]),datasets:[{data:wf.map(w=>w[1]),backgroundColor:wf.map((w,i)=>i==0||i==wf.length-1?C[0]:C[1])}]},
 options:{plugins:{legend:{display:false},tooltip:{callbacks:{label:c=>usd(wf[c.dataIndex][2])}}},scales:{y:{ticks:{callback:kfmt}}}}});
mk('c3',{type:'bar',data:{labels:D.labels,datasets:Object.keys(D.reg).map((r,i)=>({label:r,data:D.reg[r],backgroundColor:C[i]}))},options:{scales:{...ax,x:{...ax.x,stacked:true},y:{stacked:true,ticks:{callback:kfmt}}}}});
mk('c4',{data:{labels:D.labels,datasets:[{type:'bar',label:'EBITDA',data:D.ebitda,backgroundColor:C[3]},{type:'line',label:'EBITDA margin',data:D.ebitda_m,borderColor:C[2],yAxisID:'y2',pointRadius:0,tension:.3}]},
 options:{scales:{...ax,y:{ticks:{callback:kfmt}},y2:{position:'right',grid:{display:false},ticks:{callback:v=>pct(v)}}}}});
mk('c5',{type:'line',data:{labels:D.labels,datasets:Object.keys(D.fraud).map((o,i)=>({label:o,data:D.fraud[o],borderColor:C[i],pointRadius:0,tension:.3,borderWidth:o.includes('Nigeria Operator B')?3:1.5}))},
 options:{interaction:{mode:'index',intersect:false},scales:{...ax,y:{ticks:{callback:v=>pct(v)}}},plugins:{tooltip:{callbacks:{label:c=>c.dataset.label+': '+pct(c.raw)}}}}});
const g=v=>`<span style="color:${v>=0?'var(--ok)':'var(--bad)'}">${v>=0?'+':''}${pct(v)}</span>`;
t1.innerHTML='<tr><th>Service</th><th>Category</th><th class=n>Net revenue</th><th class=n>Gross margin</th><th class=n>YoY</th></tr>'+D.svc.map(r=>`<tr><td>${r.service_name}</td><td>${r.category}</td><td class=n>${usd(r.net)}</td><td class=n>${usd(r.gm)}</td><td class=n>${g(r.yoy)}</td></tr>`).join('');
t2.innerHTML='<tr><th>Cost centre</th><th class=n>Opex</th><th class=n>YoY</th></tr>'+D.oc.map(r=>`<tr><td>${r.cc}</td><td class=n>${usd(r.opex)}</td><td class=n><span style="color:${r.yoy>0.1?'var(--bad)':'inherit'}">${r.yoy>=0?'+':''}${pct(r.yoy)}</span></td></tr>`).join('');
"""
    html = render("DCB Financial Performance",
                  "Direct Carrier Billing business across 6 operators in Africa, Europe and Latin America · 24 months · synthetic data",
                  body, data, script,
                  'All data is synthetic, generated by <code>generate_finance_data.py</code>. Source: '
                  '<a href="https://github.com/mohit3199/dcb-financial-dashboard">github.com/mohit3199/dcb-financial-dashboard</a>')
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(html, encoding="utf-8")
    log.info("Dashboard written to %s (%d KB)", out.resolve(), out.stat().st_size // 1024)


if __name__ == "__main__":
    main()
