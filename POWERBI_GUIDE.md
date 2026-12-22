# Power BI build guide: DCB Financial Performance Dashboard

Build time: about 1.5–2 hours in Power BI Desktop (free, Windows). Data comes from `generate_finance_data.py` (24 months, 6 operators, 6 services, all synthetic).

## 1. Load the data

1. **Home → Get data → Text/CSV** and load all six files from `data/`.
2. In **Power Query (Transform data)**, check the types:
   - `date` and `month_start` columns → **Date**
   - all `_usd` columns → **Fixed decimal number**
   - `operator_share_pct` → **Decimal number**
3. **Close & Apply**.

## 2. Data model (Model view)

Star schema. Every relationship is one-to-many, single direction.

| From (one) | To (many) |
| --- | --- |
| `dim_date[date]` | `fact_revenue_daily[date]` |
| `dim_date[date]` | `fact_opex_monthly[month_start]` |
| `dim_date[date]` | `fact_budget_monthly[month_start]` |
| `dim_operator[operator_id]` | `fact_revenue_daily[operator_id]` |
| `dim_service[service_id]` | `fact_revenue_daily[service_id]` |

Then:
- Select `dim_date` → **Table tools → Mark as date table** → column `date`.
- `dim_date[month]` → **Sort by column** → `month_num`.
- Hide the ID and key columns in the fact tables (right-click → Hide in report view).

## 3. Measures

Create a blank table called `_Measures` (**Home → Enter data**, name it, delete the column later), then add these with **New measure**:

```DAX
Gross Billing = SUM ( fact_revenue_daily[gross_billing_usd] )
Operator Share = SUM ( fact_revenue_daily[operator_share_usd] )
Refunds = SUM ( fact_revenue_daily[refunds_usd] )
Net Revenue = SUM ( fact_revenue_daily[net_revenue_usd] )
Publisher Payout = SUM ( fact_revenue_daily[publisher_payout_usd] )
Gross Margin = SUM ( fact_revenue_daily[gross_margin_usd] )
Gross Margin % = DIVIDE ( [Gross Margin], [Net Revenue] )
Opex = SUM ( fact_opex_monthly[opex_usd] )
EBITDA = [Gross Margin] - [Opex]
EBITDA % = DIVIDE ( [EBITDA], [Net Revenue] )
Fraud Loss = SUM ( fact_revenue_daily[fraud_loss_usd] )
Fraud Loss % = DIVIDE ( [Fraud Loss], [Gross Billing] )
Refund Rate = DIVIDE ( [Refunds], [Gross Billing] )
Subscriptions = SUM ( fact_revenue_daily[subscriptions] )

Budget Net Revenue =
CALCULATE ( SUM ( fact_budget_monthly[budget_usd] ), fact_budget_monthly[metric] = "Net Revenue" )
Budget Opex =
CALCULATE ( SUM ( fact_budget_monthly[budget_usd] ), fact_budget_monthly[metric] = "Opex" )
Revenue vs Budget = [Net Revenue] - [Budget Net Revenue]
Revenue vs Budget % = DIVIDE ( [Revenue vs Budget], [Budget Net Revenue] )
Opex vs Budget = [Opex] - [Budget Opex]

Net Revenue LY = CALCULATE ( [Net Revenue], SAMEPERIODLASTYEAR ( dim_date[date] ) )
Net Revenue YoY % = DIVIDE ( [Net Revenue] - [Net Revenue LY], [Net Revenue LY] )
Net Revenue YTD = TOTALYTD ( [Net Revenue], dim_date[date] )
```

Formats: `_usd` measures → Currency, 0 decimals; `%` measures → Percentage, 1 decimal.

### Revenue bridge (for the waterfall chart)

**Home → Enter data**, table `Bridge`:

| Step | Order |
| --- | --- |
| Gross Billing | 1 |
| Operator Share | 2 |
| Refunds | 3 |
| Publisher Payout | 4 |

Sort `Step` by `Order`, then add:

```DAX
Bridge Value =
SWITCH (
    SELECTEDVALUE ( Bridge[Step] ),
    "Gross Billing", [Gross Billing],
    "Operator Share", - [Operator Share],
    "Refunds", - [Refunds],
    "Publisher Payout", - [Publisher Payout]
)
```

In the waterfall: Category = `Bridge[Step]`, Y = `Bridge Value`, and turn **Total** on (label it "Gross Margin").

## 4. Report pages

Use one theme (**View → Themes**, e.g. "Executive") and a 1280×720 canvas.

**Page 1: Executive Summary**
- Slicers along the top: `dim_date[year]`, `dim_operator[region]`.
- 5 KPI cards: Net Revenue, Revenue vs Budget %, Gross Margin %, EBITDA, Fraud Loss %.
- Line chart: X = `dim_date[month_start]`, lines = Net Revenue and Budget Net Revenue.
- Clustered bar: Net Revenue by `dim_operator[region]`.
- Card with Net Revenue YoY %.

**Page 2: Revenue**
- Waterfall: the revenue bridge above.
- Matrix: rows = `operator_name`, columns = `year_month`, values = Net Revenue. Add conditional formatting background colour scale.
- Stacked column: Net Revenue by month, legend = `dim_service[category]`.
- Bar: top services by Net Revenue.

**Page 3: Profitability & Opex**
- Line: EBITDA and EBITDA % (secondary axis) by month.
- Stacked column: Opex by month, legend = `cost_centre`.
- Table: `cost_centre`, Opex, Budget Opex, Opex vs Budget, with red/green icons on the variance.
- Card: Gross Margin %.

**Page 4: Fraud Impact**
- Line: Fraud Loss % by month, legend = `operator_name`. The Feb–May 2026 wave on Nigeria Operator B should stand out.
- Bar: Fraud Loss by operator.
- Scatter: X = Refund Rate, Y = Fraud Loss %, details = `operator_name`, size = Gross Billing.
- Text box with the insight, e.g. "One operator's fraud rate rose about 6x for roughly 3 months, costing $X in losses."

## 5. Finishing touches

- Add a title bar and the last-refresh date on every page.
- Add tooltips (Format → Tooltips) showing Net Revenue, Gross Margin % and Fraud Loss %.
- Sync the slicers across pages (**View → Sync slicers**).
- Take a screenshot of each page and save them to `screenshots/` (e.g. `executive_summary.png`) for the README.
- Optional: **Publish → My workspace**, then **File → Embed report → Publish to web** for a public link. Only do this with synthetic data like this.

## 6. Interview talking points

- Why a star schema, and why the date table is marked.
- `SAMEPERIODLASTYEAR` and `TOTALYTD` for time intelligence.
- The bridge table trick for a P&L waterfall.
- How you would spot the fraud wave and size its revenue impact.
