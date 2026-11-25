# Operating cost estimate (PROJECTED, not measured)

All figures below are **projected** from AWS public on-demand list prices for us-east-1 as I understand them
(verify against the AWS pricing page before quoting externally). Real prototype spend is **not yet measured**:
the Users permission set cannot read Cost Explorer or Budgets, and under the Admins permission set Cost
Explorer reports $0 for this account (spend appears to be tracked by the Hub's billing account), so the actual
number must be read from the Billing console or asked of the Hub (see "Prototype spend" below). A budget,
`deeptrace-credits`, emails alerts at $100 and $500 of actual spend and $800 forecast per month (gross of
credits; created 2026-11-25); it only fires if this account's spend is visible to Budgets.

## Assumed DPS usage (assumption, to be replaced with DPS numbers)
- 20 authorised users, ~200 media items/month (about 10 per working day), average 2 minutes of video or audio.
- Reports retained 90 days; originals retained per DPS policy (assumed 12 months, ~50 GB average).
- 1 analysis takes ~20-60 s on CPU (c6i.xlarge), ~5-10 s on a GPU; the demo currently runs CPU-only (estimate, to be timed).

## Monthly cost drivers (list price, projected)
| Item | Basis | Per month |
|---|---|---|
| App server, always-on (c6i.xlarge, 4 vCPU) | ~$0.17/h x 730 h | ~$124 |
| Same, DPS-grade with 2 AZs (2 instances) | 2 x above | ~$248 |
| Load balancer (ALB) for private deployment | ~$16 fixed + small usage | ~$20-30 |
| NAT / VPC endpoints for private subnets | endpoints ~$7/month each, a few needed | ~$30-60 |
| S3 + KMS (encrypted, 50 GB + reports) | storage + requests | ~$2-10 |
| CloudTrail / CloudWatch logs | org trail exists; log storage | ~$5-20 |
| WAF + GuardDuty (DPS-grade) | fixed + usage | ~$15-40 |
| GPU on demand (g5.xlarge ~$1.01/h), only for batch/retraining | e.g. 10 h/month | ~$10 |
| GPU always-on (not recommended at this volume) | $1.01/h x 730 | ~$735 |

## Totals (projected)
- **Demo as built** (CloudFront + one c6i.xlarge + S3): about **$130-150/month**, roughly **$1,600-1,800/year**.
- **DPS-grade private deployment** (2 AZ, ALB, endpoints, KMS, WAF, GuardDuty, logs): about **$330-600/month**,
  roughly **$4,000-7,200/year**, plus staff time for identity integration, monitoring and patching (not costed here).
- Cheapest honest option for ~200 items/month: one small CPU instance, scheduled on/off during work hours (cuts the
  compute line by about 60%), no always-on GPU.

## Prototype spend (to be filled from billing, NOT estimated here)
Work so far used: multiple g5.xlarge training/feature runs (one at a time), one audio g5 run (finished 2026-11-25),
the demo c6i.xlarge since 2026-11-24, CloudFront, S3 (crops and artifacts), SSM. Read the actual total from the
Billing console > Bills / Cost Explorer under the account owner's login; I cannot read it with the current IAM
permissions and will not bypass that restriction.

## What would change these numbers
Heavier video lengths, more users, GPU for latency, retention rules, DPS identity/MFA integration, and any
managed-service requirements from DPS security review.
