# Data contract: automotive process agents

Data as of: whenever the setup job last ran | Oldest input allowed: not set, because the data is a sample | Invented data: yes, see Sources

These are the main metrics. The full list and the exact formulas are in `sql/metric_views.yaml`. Owners are proposed roles and still need a yes from each department.

## metric: claim_count

- **Formula:** Number of claims
- **Counts:** Every claim, by claim date
- **Leaves out:** Nothing
- **Owner:** Warranty manager
- **Trap:** It rises when more vehicles are on the road. Use claims per 100 vehicles to compare programs.

## metric: claim_cost

- **Formula:** Sum of the approved amount
- **Counts:** All claims, held ones too
- **Leaves out:** Nothing
- **Owner:** Warranty manager
- **Trap:** Held claims are in here. Use held_cost to see them alone.

## metric: held_cost

- **Formula:** Sum of the approved amount where the audit result is a hold
- **Counts:** Held claims
- **Leaves out:** Paid and rejected claims
- **Owner:** Warranty manager
- **Trap:** A hold is a rule firing. It does not mean the claim is wrong.

## metric: recovery_rate

- **Formula:** Recovered total ÷ claimed amount
- **Counts:** All claims sent to suppliers
- **Leaves out:** Claims with no supplier link
- **Owner:** Supplier quality manager
- **Trap:** Pending claims count as not recovered, so a new month always looks low.

## metric: failed_per_1000

- **Formula:** 1,000 × failed readings ÷ readings
- **Counts:** One reading per bolt
- **Leaves out:** Nothing
- **Owner:** Plant quality manager
- **Trap:** The tolerance is not in the data. This is not Cpk.

## metric: open_requests

- **Formula:** Requests that are submitted, in review or scheduled for the board
- **Counts:** Change requests
- **Leaves out:** Released, rejected and withdrawn ones
- **Owner:** Change control lead
- **Trap:** It says nothing about how long they wait. See the open requests check.

## metric: mean_cycle_days

- **Formula:** Average days from raised to resolved
- **Counts:** Closed requests
- **Leaves out:** Open requests
- **Owner:** Change control lead
- **Trap:** Long waits are missing until they close, so the real figure is higher.

## Sources

| Source | Where it comes from | Whose | Grade |
|---|---|---|---|
| Vehicles, torque, claims, suppliers, changes | Simulator in `scripts/` | Made up | Ready |
| Field complaints | `data/nhtsa_odi_cache.json` plus made-up rows | 404 real public complaints from NHTSA | Partial: a saved copy, not a live feed |
| Torque tolerance | None | Not in the data | Missing |
| Odometer at failure, by part | `warranty_claims` has dates only | Not in the data | Missing for life curves |

Promised freshness and measured lag: not measured. No live system is connected.

## Keys

`sql/data_rules.yaml` lists every key that must match and every table that must have rows. The setup job stops if one fails, because a join on keys that do not match returns nothing and raises no error.

## When the data is bad

| Problem | How we notice | What happens |
|---|---|---|
| A table is empty | Setup job test | Stop |
| A key has no partner | Setup job test | Stop |
| A check finds no rows | Row count is zero | Shown as a gap in the data, never as zero |
| A value is missing | The rule skips it | It is not flagged, and it stays visible in the facts |
| Data is late | Not noticed today | See the first failure in `architecture.md` |

## People in the data

`cx_customers`, `cx_registrations` and `mkt_leads` hold made-up names, emails and phone numbers. `finance_credit_scores` holds made-up credit data. Vehicle numbers point to one owner in real life. The Genie Agents see views that leave out customers, but vehicle history does show a vehicle number.

## Gaps

| Gap | Owner | Next step |
|---|---|---|
| Torque tolerance is missing, so Cpk cannot be worked out | Plant quality manager | Add upper and lower limits to `mfg_torque_logs` |
| The battery temperature limit is an example | Battery safety owner | Set the real limit in `method/vehicles.yaml` |
| One table that an agent names does not exist | Whoever builds that agent | Create it or change the agent |
