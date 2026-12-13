# Herschel Drive Systems

A simulated manufacturer of actuators and small drives with one plant in Poland, about 250 employees and
about €40 million annual revenue. Customers, suppliers, products and figures are invented for the
simulation and describe no real business. The numbers live in [enterprise/](../enterprise/); run `uv run opslab summary`
for the figures they imply.

## Business

| Segment | Share | Products | How it is ordered | How it is produced |
|---|---|---|---|---|
| Automotive OEM (Hayashi Motor Europe) | 60% | HVAC flap, seat adjustment and tailgate actuators | Frame contract, weekly delivery schedules with short-notice changes | To schedule |
| Other B2B customers | 25% | Solenoid actuators, custom linear actuators, gear motor units | Purchase orders, 3 to 5 weeks ahead | To order |
| Own products (distributors, web shop) | 15% | Compact linear actuator, gear motor | Shipped from stock within days | To stock, from forecast |

## Organization

```mermaid
graph TD
    MD[Managing director] --> OPS[Operations director]
    MD --> FIN[Finance director]
    MD --> SAL[Sales and customer service]
    MD --> ENG[Product development]
    MD --> QM[Quality management]
    OPS --> MFG[Manufacturing]
    OPS --> PRC[Procurement]
    OPS --> LOG[Logistics]
    OPS --> MNT[Maintenance]
    FIN --> ACC[Finance]
    FIN --> SUP[HR and IT]
```

Headcount and roles are in [organization.yaml](../enterprise/organization.yaml).

## Plant

Four assembly lines. Most components are bought in; the plant winds, assembles and tests.

| Line | Products | Shifts |
|---|---|---|
| L1 HVAC actuator | HFA | 3 |
| L2 Gear motor | SAM, GMU, HD-GM | 3 |
| L3 Latch and solenoid | TLA, SOL | 2 |
| L4 Linear actuator | LAC, HD-LA | 2 |

## Accounting

The company follows Polish rules and keeps its books in PLN, while most prices are agreed in EUR. A foreign
currency invoice is converted at the average rate of the National Bank of Poland (NBP, table A) of the last business day before the tax point,
or before the issue date if the invoice is issued earlier. There is no fixed rate, so exchange differences
arise between invoicing and payment.

The [chart of accounts](../enterprise/chart_of_accounts.yaml) follows the Polish numbering groups 0 to 8 and contains only
what the company posts. Costs are collected by nature (group 4), with departments and lines as cost centres
instead of a group for costs by function.

KSeF, the Polish national e-invoicing system, which a real company of this size has to use, is not
simulated.

## Built-in tensions

These are deliberate, so that operational problems can arise from the model instead of being scripted.

- **Shared lines.** L2 and L3 build OEM and non-OEM products, so a late OEM schedule change takes
  capacity from someone else. L4 is contested between B2B orders and own stock.
- **Little spare capacity.** At average demand the lines are loaded 80 to 90%. A breakdown or a demand peak
  cannot be absorbed by all orders.
- **Margin against leverage.** The OEM brings the volume and can penalize hardest, but has the highest material
  share. Own products earn most per unit and are the easiest to postpone.
- **Long, unreliable supply.** Motors come from one supplier with a 70-day lead time, far longer than any
  customer waits.
- **Cash.** The OEM pays in 60 days; the motor supplier is paid in 30.

## Simplifications

One approved supplier per part, one-level bills of material, one line per product, and flat average demand.
Each will be relaxed when a scenario needs it.
