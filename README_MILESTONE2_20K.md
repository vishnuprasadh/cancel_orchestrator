# Milestone 2 — 20,000-customer dataset and DynamoDB seeding

This bundle supersedes the earlier 100-customer Milestone 2 data bundle. It is intended to be copied into the existing `cancel_orchestrator` project. The generated records are synthetic.

## Dataset size and plan mix

- Customers: **20,000**
- Subscriptions: **20,000**
- Benefit usage rows: **20,000**
- Basic: **7,000**
- Premium: **7,000**
- Ultra: **6,000**
- Usage count range: **0–50 inclusive**

The 35/35/30 plan mix from the initial sample is preserved at scale.

## What "good spread" means here

The applicable benefit-usage counts are stratified, not left to a purely random sample. Within each plan/benefit population, the values 0 through 50 are represented as evenly as possible, then shuffled with a fixed random seed (`20261130`). This creates repeatable data with broad coverage of zero, low, medium and high consumption levels.

A companion `benefit_usage_distribution.csv` contains the frequency for every applicable plan/benefit/count combination. It can be used to inspect histograms or import into Excel.

At least two customers per benefit are explicitly guaranteed to have zero usage for that benefit while having positive usage in another applicable benefit.

## Files

```text
data/
  customers.csv                     # 20,000 rows
  subscriptions.csv                 # 20,000 rows; aligned to customer IDs
  benefit_usage.csv                 # 20,000 rows
  benefit_usage_distribution.csv    # count frequency by plan and benefit
  cancellation_reasons.csv
  refund_policy.json                # current course policy v1.1
  dataset_manifest.json
scripts/
  __init__.py
  seed_data.py                      # updated for 20,000 rows
tests/
  __init__.py
  test_milestone2_dataset.py        # updated for 20,000 rows and spread checks
```

## Policy interpretation

The current policy document is version `1.1`. The health consultation wording gives 50% when usage is less than 2 and 0% when usage is greater than 2, leaving exactly 2 unspecified. The machine-readable policy marks exactly 2 as `MANUAL_REVIEW`. Do not silently decide this boundary without Product confirmation.

A cancellation reason is stored separately from refund eligibility. No reason-specific refund override has been invented.

## Install into your project

Project root:

```bash
cd /Users/vphari/Documents/Personal/AwsLearning/cancel_orchestrator
source .venv/bin/activate
```

Copy/extract the bundle into the project root. To avoid replacing unrelated files, extract with no-overwrite behaviour:

```bash
unzip -n /path/to/cancel_orchestrator_milestone2_20k_bundle.zip -d .
```

If the command reports existing `seed_data.py` or test files, inspect them and merge the updated versions deliberately. Do not overwrite `cancelpolicy.md`, `requirements.txt`, `package.json`, `package-lock.json` or other application files.

Install/upgrade Boto3 with AWS CRT for the AWS CLI `aws login` profile:

```bash
python -m pip install --upgrade "boto3[crt]>=1.41.0"
```

## Validate dataset only

This does not connect to DynamoDB:

```bash
python -m scripts.seed_data --env local --validate-only
```

Expected summary:
- customers: 20,000
- subscriptions: 20,000
- benefit usage rows: 20,000
- plan mix: 7,000 / 7,000 / 6,000
- usage range: 0–50

## Seed local DynamoDB

Confirm DynamoDB Local is running and reachable at `http://localhost:8001`:

```bash
aws dynamodb list-tables \
  --profile cancel_orchestrator_local \
  --endpoint-url http://localhost:8001 \
  --region ap-southeast-2
```

Seed:

```bash
python -m scripts.seed_data --env local
```

Or, after merging the milestone Makefile target:

```bash
make seed-data ENV=local
```

The script creates/reuses these tables:
- customers
- subscriptions
- benefit_usage
- refund_policies
- cancellation_reasons
- cancellations (created empty)

It upserts 20,000 customer items, 20,000 subscription items, 20,000 benefit usage items, one policy item and four reason items. Re-running is safe because partition keys are deterministic.

## Verify row counts

```bash
aws dynamodb scan --table-name customers --select COUNT \
  --profile cancel_orchestrator_local --endpoint-url http://localhost:8001 --region ap-southeast-2

aws dynamodb scan --table-name subscriptions --select COUNT \
  --profile cancel_orchestrator_local --endpoint-url http://localhost:8001 --region ap-southeast-2

aws dynamodb scan --table-name benefit_usage --select COUNT \
  --profile cancel_orchestrator_local --endpoint-url http://localhost:8001 --region ap-southeast-2
```

Each should report `Count: 20000`. Note that DynamoDB `Scan --select COUNT` returns a page count and may return `LastEvaluatedKey` for large tables; the simple command may therefore show only the first page. For full-table verification, use the script's data validation plus paginated scan/count logic or the AWS SDK paginator. The local seed script validates source row counts before loading.

Run tests:

```bash
python -m pytest -q tests/test_milestone2_dataset.py
```

The tests include full 0–50 coverage checks for every applicable plan/benefit combination.

## Optional AWS development seed

Do not run this until local validation and local seeding pass. This creates or writes cloud DynamoDB tables and can consume Free Plan credits or incur charges.

Check account:

```bash
aws sts get-caller-identity --profile cancel_orchestrator_dev --region ap-southeast-2
```

Seed:

```bash
AWS_PROFILE=cancel_orchestrator_dev python -m scripts.seed_data --env aws
```

The script uses on-demand billing for cloud tables. The AWS identity needs the relevant DynamoDB create/describe/write permissions. Cloud reset is deliberately blocked.

## Important DynamoDB note

The loader uses `batch_writer()` to chunk writes. A 20,000-user load means 60,000 primary customer/subscription/usage writes plus small reference records. Local DynamoDB should handle this as a workshop dataset. Cloud writes can generate cost; seed only when you intend to use the AWS environment.
