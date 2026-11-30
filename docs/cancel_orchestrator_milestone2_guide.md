# Milestone 2 — Synthetic dataset and DynamoDB seeding

This bundle is designed to be copied into the existing `cancel_orchestrator` repository. It is additive: it does not replace `cancelpolicy.md`, `requirements.txt`, `package.json`, `package-lock.json`, your existing app files, or your complete Makefile.

## Files

```text
data/
  customers.csv
  subscriptions.csv
  benefit_usage.csv
  cancellation_reasons.csv
  refund_policy.json
  dataset_manifest.json
scripts/
  __init__.py
  seed_data.py
tests/
  test_milestone2_dataset.py
requirements-milestone2.txt
Makefile.milestone2.example
```

## Updated policy mapping

Policy version: `1.1`.

| Benefit | 0 usage | 50% refund | 0% refund |
|---|---|---|---|
| Shipping | no use | 1–3 | >3 |
| Health consultation | no use | 1 | >2 |
| Video | no use | 1 | >1 |
| Audio | no use | 1–3 | >3 |
| eBooks | no use | 1–3 | >3 |
| Photo storage | no use | 1–5 | >5 |

**Health edge case:** the supplied wording says partial refund when Health usage is `<2`, and no refund when usage is `>2`. Exactly `2` is not specified. The policy JSON therefore marks Health usage exactly `2` as `MANUAL_REVIEW`. A no-refund breach in another configured benefit still takes precedence. Please ask Product whether Health usage `2` should be partial or no refund before turning that edge case into an automatic decision.

**Decision precedence encoded for the later refund engine:**
1. Evaluate only benefits that are part of the selected plan.
2. If any configured benefit exceeds its no-refund threshold, refund is 0%.
3. Otherwise, if Health usage is exactly 2, return `MANUAL_REVIEW`.
4. Otherwise, if any applicable benefit has partial-range usage, refund is 50%.
5. If all applicable benefits have zero usage, refund is 100%.

Cancellation eligibility is separate from refund percentage: an ACTIVE subscription can be cancelled; the policy computes the refund percentage. A subscription not in ACTIVE status is not cancellation-eligible under this starter rule. This assumption is declared in the JSON and can be changed if Product specifies another cancellation eligibility rule.

The four cancellation reasons are included as reference data. No reason-specific refund override has been invented because the updated policy supplies no distinct refund rules for those reasons yet.

## Dataset contents

- 100 synthetic customers; email addresses use `example.com`.
- 35 Basic, 35 Premium, 30 Ultra.
- All applicable benefit counts are integers from 0 through 50.
- Non-applicable benefit columns are blank in CSV and omitted from DynamoDB usage maps.
- An applicable usage count of zero is explicitly `0`, not blank.
- At least two customers for each benefit have that benefit at zero while another benefit in their plan is positive.
- Random seed: `20261130`.

## 1. Copy bundle into your project

Project root:

```bash
cd /Users/vphari/Documents/Personal/AwsLearning/cancel_orchestrator
```

Extract the ZIP into this directory. The ZIP contains only the files listed above.

If using Terminal:

```bash
unzip -n /path/to/cancel_orchestrator_milestone2_bundle.zip -d .
```

`-n` prevents overwriting existing files. If it reports an existing `scripts/seed_data.py` or test file, inspect and merge rather than blindly overwrite.

## 2. Activate Python and install the Boto3 login-provider dependency

```bash
source .venv/bin/activate
python -m pip install --upgrade "boto3[crt]>=1.41.0"
```

AWS Boto3 console-login credentials require Boto3 1.41.0+ with AWS CRT. The local profile continues to use its local dummy credentials and local DynamoDB endpoint.

Do not replace the complete `requirements.txt`. Review it first, then add `boto3[crt]>=1.41.0` if it is not already covered. Keep compatible pins if your project has an existing dependency lock strategy.

## 3. Validate the dataset before connecting to any database

```bash
python -m scripts.seed_data --env local --validate-only
```

Expected summary should include:
- `customers`: 100
- `subscriptions`: 100
- `benefit_usage_records`: 100
- `cancellation_reasons`: 4
- `plan_distribution`: Basic 35, Premium 35, Ultra 30
- `health_usage_2`: `MANUAL_REVIEW`

This validates local files only. It does not contact DynamoDB.

## 4. Confirm DynamoDB Local is running

Start Docker Desktop first. Then:

```bash
docker compose ps
```

Check local connectivity:

```bash
aws dynamodb list-tables \
  --profile cancel_orchestrator_local \
  --endpoint-url http://localhost:8001 \
  --region ap-southeast-2
```

Do not pass `--no-sign-request`: DynamoDB Local commonly expects a signed request using dummy local credentials.

If your Compose host mapping differs from port 8001, set `DYNAMODB_LOCAL_ENDPOINT` to the actual host endpoint before running the script.

## 5. Seed local DynamoDB

```bash
python -m scripts.seed_data --env local
```

Or merge the `seed-data` target from `Makefile.milestone2.example` into your existing Makefile, then:

```bash
make seed-data ENV=local
```

The script uses the `cancel_orchestrator_local` profile and explicitly connects to `http://localhost:8001` by default. It creates or reuses these tables:

| Table | Partition key | Records after seed |
|---|---|---:|
| customers | customer_id | 100 |
| subscriptions | customer_id | 100 |
| benefit_usage | customer_id | 100 |
| refund_policies | policy_key | 1 |
| cancellation_reasons | reason_code | 4 |
| cancellations | cancellation_id | 0 |

The seed operation is repeatable: it upserts records using stable partition keys. It does not duplicate the customer or reference records.

The script uses provisioned throughput for DynamoDB Local to maximize compatibility, and on-demand billing for AWS tables.

## 6. Verify local table counts

```bash
aws dynamodb scan --table-name customers --select COUNT \
  --profile cancel_orchestrator_local --endpoint-url http://localhost:8001 --region ap-southeast-2

aws dynamodb scan --table-name subscriptions --select COUNT \
  --profile cancel_orchestrator_local --endpoint-url http://localhost:8001 --region ap-southeast-2

aws dynamodb scan --table-name benefit_usage --select COUNT \
  --profile cancel_orchestrator_local --endpoint-url http://localhost:8001 --region ap-southeast-2

aws dynamodb scan --table-name refund_policies --select COUNT \
  --profile cancel_orchestrator_local --endpoint-url http://localhost:8001 --region ap-southeast-2

aws dynamodb scan --table-name cancellation_reasons --select COUNT \
  --profile cancel_orchestrator_local --endpoint-url http://localhost:8001 --region ap-southeast-2
```

Expected counts are 100, 100, 100, 1 and 4. The `cancellations` table should have zero items.

## 7. Run dataset tests

```bash
python -m pytest -q tests/test_milestone2_dataset.py
```

These tests validate dataset counts, plan mapping, benefit applicability and the Health policy boundary. They do not require an AWS connection.

## 8. Optional: seed AWS development

Do not do this until the local seed and tests pass. AWS resources can create charges even within a Free Plan.

Re-authenticate if the console-login session expired:

```bash
aws login --profile cancel_orchestrator_dev --region ap-southeast-2
```

Verify the account first:

```bash
aws sts get-caller-identity --profile cancel_orchestrator_dev --region ap-southeast-2
```

Then seed AWS explicitly:

```bash
AWS_PROFILE=cancel_orchestrator_dev python -m scripts.seed_data --env aws
```

This creates six DynamoDB tables in `ap-southeast-2`. The role needs CreateTable, DescribeTable, PutItem, BatchWriteItem and DeleteTable only if local reset is used (cloud reset is blocked by the script). The script never permits `--reset` for AWS.

Review the Free Plan remaining credits, expiry and service restrictions before running cloud seed. The Free Plan is limited by credit balance and up to six months, whichever ends first; service availability does not mean unlimited usage.

## Troubleshooting

### Boto3 cannot use the `aws login` profile
```bash
python -m pip install --upgrade "boto3[crt]>=1.41.0"
aws login --profile cancel_orchestrator_dev --region ap-southeast-2
```

### Local DynamoDB connection refused
Check Docker Desktop, `docker compose ps`, and that the host port is 8001. Set `DYNAMODB_LOCAL_ENDPOINT` if you use a different port.

### `ProfileNotFound`
```bash
aws configure list-profiles
```
Expected names: `cancel_orchestrator_local`, `cancel_orchestrator_dev`.

### AWS AccessDenied
The AWS identity must be allowed to create/describe/write DynamoDB tables. Do not widen permissions blindly; inspect your account plan and role.

### Health usage exactly 2
This is intentionally not assigned an automatic percentage. Confirm the rule with Product before implementation of the refund engine.
