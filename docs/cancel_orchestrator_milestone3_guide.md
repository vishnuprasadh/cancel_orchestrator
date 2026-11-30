# Milestone 3 — Deterministic refund engine

## Objective

Implement the cancellation eligibility and refund calculation as deterministic Python code before introducing LangChain, LangGraph, MCP or Bedrock. The future agents will call this engine as a business tool; they will not invent refund percentages.

## Files added

```text
app/services/
  __init__.py
  refund_engine.py
scripts/
  evaluate_customer.py
  evaluate_dataset.py
tests/
  test_refund_engine.py
```

The engine consumes the existing `data/refund_policy.json` and the customer subscription and benefit usage records.

## Policy behavior implemented

- Only benefits available in the customer's plan are evaluated.
- `ACTIVE` subscription status is treated as cancellation-eligible, as stated in the current course policy JSON. Other statuses return `NOT_ELIGIBLE`.
- Any benefit above its no-refund threshold produces 0%, even if another benefit is in manual review or partial refund.
- Health usage exactly 2 returns `MANUAL_REVIEW`, because the updated policy says `<2` for partial and `>2` for no refund, leaving `2` undefined.
- If no no-refund breach or manual-review item exists, any partial usage produces 50%.
- 100% is returned only when all applicable benefits have usage count 0.
- Missing usage for an applicable benefit raises `RefundInputError`; it is never interpreted as zero.
- A cancellation reason is captured in the result but does not change refund percentage because no reason-specific refund override is currently defined.
- Refund amounts are calculated from annual subscription price. This follows the current course assumption; no prorating rule was supplied.

## Step 1 — Copy files into the project

From your project root:

```bash
cd /Users/vphari/Documents/Personal/AwsLearning/cancel_orchestrator
```

Copy these files from the Milestone 3 bundle:
- `app/services/__init__.py`
- `app/services/refund_engine.py`
- `scripts/evaluate_customer.py`
- `scripts/evaluate_dataset.py`
- `tests/test_refund_engine.py`

If these files already exist, inspect them and merge intentionally. Do not overwrite unrelated application files.

## Step 2 — Run the unit tests

Activate the existing virtual environment:

```bash
source .venv/bin/activate
```

Run:

```bash
python -m pytest -q tests/test_refund_engine.py
```

Expected: all tests pass. Tests use the policy JSON and in-memory examples; they do not connect to DynamoDB or Bedrock.

## Step 3 — Evaluate one sample customer

```bash
python -m scripts.evaluate_customer C07001
```

Change the ID to any customer from `C00001` through `C20000`.

Try a different cancellation reason:

```bash
python -m scripts.evaluate_customer C07001 --reason DELAYED_SHIPMENT
```

The reason is recorded but does not override the benefit policy.

## Step 4 — Evaluate all 20,000 customers

```bash
python -m scripts.evaluate_dataset
```

This reads the CSV files, evaluates each customer against the current policy, prints counts by refund decision and plan, estimates the aggregate simulated refund liability, and writes:

```text
data/refund_evaluation_summary.json
```

This is an offline evaluation; it does not call DynamoDB or make payments.

## Step 5 — Understand the result contract

A successful eligible decision includes:
- `cancellation_eligible`
- `decision`: `FULL_REFUND`, `PARTIAL_REFUND`, `NO_REFUND` or `MANUAL_REVIEW`
- `refund_percentage`
- `refund_amount_inr`
- `policy_id` and `policy_version`
- `reason_code`
- per-benefit evaluations and explanation

For `MANUAL_REVIEW` or `NOT_ELIGIBLE`, refund percentage and refund amount are `null`; the engine does not guess an amount.

## Design boundary

The current application rule treats an ACTIVE subscription as cancellation-eligible. This is explicit in the current course policy companion JSON but should be confirmed with Product if subscription states or timing windows become more detailed.

The engine does not execute a payment refund or persist a cancellation. It only returns an auditable decision. Payment execution and cancellation persistence will be separate services later.

## Verified result against the current 20,000-row generated dataset

The implementation was exercised offline against the current synthetic dataset and policy v1.1. The 27 unit tests passed. The all-customer evaluation returned:

| Decision | Customers |
|---|---:|
| NO_REFUND | 19,448 |
| PARTIAL_REFUND | 413 |
| FULL_REFUND | 138 |
| MANUAL_REVIEW | 1 |
| **Total** | **20,000** |

The current dataset samples each applicable usage count broadly across 0–50. Because the refund thresholds are comparatively low and customers on Premium/Ultra have multiple benefits, this creates a strongly no-refund-heavy decision distribution. That is not an engine defect; it follows from the generated usage distribution and the policy thresholds. The unit tests separately exercise every refund boundary. If you want a more balanced business-outcome dataset, we should generate a second scenario-balanced dataset before calling the data representative of real customer behavior.

The simulated sum of refund amounts for decisions with a known percentage was ₹172,500. This is a synthetic evaluation metric, not a payment instruction or forecast.
