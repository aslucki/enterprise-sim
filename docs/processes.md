# Core business processes

"System" is where the authoritative record is meant to live. ERP is the business system, MES the shop-floor
system; the products filling these roles are not final. Measures marked in **bold** are the ones experiments
will be compared on.
There is no MES yet: until there is one, inspections, nonconformities and downtime are recorded in the ERP.

## 1. Order to delivery

| Step | Owner | System |
|---|---|---|
| Take the demand: OEM schedule release, B2B order, or stock order | Sales | ERP |
| Check stock and capacity, confirm a date (B2B only; OEM dates are binding) | Sales with production planner | ERP |
| Produce, or pick from stock | Manufacturing, Logistics | MES, ERP |
| Final inspection and release | Quality | MES |
| Pick, pack, ship | Logistics | ERP |
| Invoice and collect payment | Finance | ERP |

Measures: **on-time in full**, order lead time, penalty cost, days sales outstanding.

The OEM differs from the others: it sends a rolling schedule with a firm window of one week and a forecast
beyond it. There is nothing to quote per order, and missing a delivery can stop the customer's line.

## 2. Quotation and contract

Request → feasibility (Engineering) → cost and price (Finance) → capacity and material check → quote → order or
contract. Applies to new B2B business and to OEM annual price reviews. Feasibility, costing and the capacity and material check are not simulated as steps yet: the offered lead time follows the line's backlog. Measures: win rate, **margin of
accepted business**.

## 3. Production planning and execution

| Step | Owner | System |
|---|---|---|
| Monthly: match forecast to capacity and long-lead parts | Operations director with Sales, Procurement, Finance | ERP |
| Weekly: release work orders per line | Production planner | ERP → MES |
| Daily: sequence orders, handle shortages and breakdowns | Shift supervisor | MES |
| Report quantities, scrap and downtime | Operators, machines | MES → ERP |

When capacity or material is short, the current policy is: OEM schedule first, then confirmed B2B orders by due
date, then stock replenishment. Policies like this one are meant to be changed and measured.

Measures: **OEE**, schedule adherence, **inventory value**.

## 4. Procure to pay

Material requirements from the forecast → purchase order → supplier confirmation → follow-up of late deliveries →
goods receipt → incoming inspection → supplier invoice matched to order and receipt → payment.
Owner: Procurement; receipt by Logistics, inspection by Quality, payment by Finance. System: ERP.

Measures: supplier on-time delivery, line stops caused by shortages, **cash tied up in stock**.

## 5. Quality

- **Inspection** at goods receipt, in process and at end of line (MES).
- **Nonconformity:** block the lot → decide to scrap, rework, return or accept by concession → record the cause.
- **Customer complaint:** contain within 24 hours → trace affected lots → 8D report → corrective action.
- **Corrective action:** find the cause on the line or at the supplier and remove it. In the ERP as a Quality Action.
- **Traceability:** every shipped lot links to its work order, line, shift and component lots.

Measures: **first-pass yield**, defective parts per million at the customer, **cost of poor quality**.

## 6. Maintenance

Preventive work by calendar or running hours; breakdowns reported from the line → work order → repair →
restart. Maintenance competes with production for line time. Owner: Maintenance. System: MES.

Measures: **line availability**, mean time between failures, mean time to repair.

## 7. Finance

Revenue on shipment, material and labor cost by order, monthly close, cash forecast.

Measures: **operating profit**, contribution margin by customer and product, **cash flow**.
