# Milestone 4 — FastAPI REST and Strawberry GraphQL

## What this milestone adds

- REST APIs to retrieve customer, subscription, usage and active policy.
- Cancellation refund preview.
- Cancellation submission with an idempotency key.
- GraphQL queries and mutation over the same application service.
- DynamoDB repository for local DynamoDB and AWS DynamoDB.
- API tests using a fake in-memory repository; tests do not require an AWS connection.

The existing deterministic refund engine is imported from `app.services.refund_engine`. This bundle does not replace it.

## Before installing

Project root:

```bash
cd /Users/vphari/Documents/Personal/AwsLearning/cancel_orchestrator
source .venv/bin/activate
```

Back up your project or commit the current working state to Git first.

Extract this bundle into the project root. If any target files already exist, compare and merge rather than overwrite. This bundle adds `app/config.py`, `app/api/*`, `app/database/repository.py`, `app/services/cancellation_service.py`, `app/main.py`, and `tests/test_api.py`.

## Dependencies

Inspect the existing `requirements.txt` first. Add missing dependencies from `requirements-milestone4.txt`, then install:

```bash
python -m pip install -r requirements.txt
```

If you prefer to install only the Milestone 4 dependencies without editing the existing file:

```bash
python -m pip install -r requirements-milestone4.txt
```

For local and AWS CLI login profiles, use a Boto3 build with CRT support as installed in Milestone 2:

```bash
python -m pip install --upgrade "boto3[crt]>=1.41.0"
```

## Configuration

The API reads `.env.local` when `APP_ENV=local` (default), `.env.aws` when `APP_ENV=aws`, and uses the ECS task role when `APP_ENV=production`.

For local execution on your Mac, create `.env.local` from `.env.local.example` if it does not exist, then ensure it has:

```dotenv
APP_ENV=local
AWS_REGION=ap-southeast-2
AWS_PROFILE=cancel_orchestrator_local
DYNAMODB_ENDPOINT=http://localhost:8001
CUSTOMERS_TABLE=customers
SUBSCRIPTIONS_TABLE=subscriptions
USAGE_TABLE=benefit_usage
POLICIES_TABLE=refund_policies
REASONS_TABLE=cancellation_reasons
CANCELLATIONS_TABLE=cancellations
```

If `.env.local` contains `DYNAMODB_ENDPOINT=http://dynamodb-local:8000`, change it to `http://localhost:8001` when running Uvicorn directly on the Mac host. The Docker service hostname is only resolvable between containers on the Docker network.

For AWS development on your Mac, create `.env.aws` based on `.env.aws.example` or set:
```bash
APP_ENV=aws AWS_PROFILE=cancel_orchestrator_dev AWS_REGION=ap-southeast-2
```
There must be no DynamoDB endpoint override for AWS. The AWS profile must be authenticated:
```bash
aws login --profile cancel_orchestrator_dev --region ap-southeast-2
```

For ECS production, set `APP_ENV=production` and do not set `AWS_PROFILE`; the application uses the ECS task role.

## Important: data must already be seeded

Milestone 4 uses these DynamoDB tables created by the Milestone 2 seeder:
- customers
- subscriptions
- benefit_usage
- refund_policies
- cancellation_reasons
- cancellations

Confirm local tables exist:
```bash
aws dynamodb list-tables --profile cancel_orchestrator_local \
  --endpoint-url http://localhost:8001 --region ap-southeast-2
```

Confirm the active policy row exists in `refund_policies` and contains:
- `policy_key`
- `status = ACTIVE`
- `policy_document` (the current `refund_policy.json` object)

## Start the local API

Start DynamoDB Local if not running:
```bash
docker compose up -d
```

Start FastAPI:
```bash
APP_ENV=local python -m uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

The existing `make run-local` target can also be used if it points to `app.main:app`.

Open:
- Health: http://localhost:8000/health
- Swagger / REST docs: http://localhost:8000/docs
- GraphQL IDE: http://localhost:8000/graphql

## REST examples

### Health
```bash
curl http://localhost:8000/health
```

### Get customer
```bash
curl http://localhost:8000/api/v1/customers/C00001
```

### Get subscription
```bash
curl http://localhost:8000/api/v1/customers/C00001/subscription
```

### Get benefit usage
```bash
curl http://localhost:8000/api/v1/customers/C00001/usage
```

### Get active refund policy
```bash
curl http://localhost:8000/api/v1/policies/active
```

### Preview refund
```bash
curl -X POST http://localhost:8000/api/v1/cancellations/preview \
  -H 'Content-Type: application/json' \
  -d '{
    "customer_id": "C00001",
    "reason_code": "UNSATISFIED_SERVICE",
    "context": {"customer_comment": "Service did not meet expectations"}
  }'
```

### Submit cancellation (records request; no payment refund is executed)
```bash
curl -X POST http://localhost:8000/api/v1/cancellations \
  -H 'Content-Type: application/json' \
  -d '{
    "customer_id": "C00001",
    "reason_code": "DELAYED_SHIPMENT",
    "idempotency_key": "workshop-cancel-C00001-001",
    "context": {"customer_comment": "Shipment took too long"}
  }'
```

Use a new idempotency key for a genuinely new cancellation request. Repeating the same key and same customer/reason returns the original record. Reusing that key for a different request returns HTTP 409.

The response contains `refund_execution: NOT_EXECUTED`. This application records the decision only; it does not call a payment provider.

### Retrieve cancellation
Use the `cancellation_id` returned by submit:
```bash
curl http://localhost:8000/api/v1/cancellations/CAN_REPLACE_WITH_RETURNED_ID
```

## GraphQL examples

Endpoint: `http://localhost:8000/graphql`

### Query cancellation preview
```graphql
query {
  cancellationPreview(
    customerId: "C00001"
    reasonCode: "UNSATISFIED_SERVICE"
    context: {customer_comment: "Service did not meet expectations"}
  ) {
    customerId
    planId
    cancellationEligible
    decision
    refundPercentage
    refundAmountInr
    policyVersion
    explanation
  }
}
```

### Query customer and usage
```graphql
query {
  customer(customerId: "C00001") {
    customerId
    firstName
    lastName
    email
  }
  benefitUsage(customerId: "C00001") {
    customerId
    applicableBenefits
    usageCounts
  }
}
```

### Submit cancellation
```graphql
mutation {
  submitCancellation(
    customerId: "C00001"
    reasonCode: "UNSATISFIED_SERVICE"
    idempotencyKey: "graphql-C00001-001"
    context: {customer_comment: "Service did not meet expectations"}
  ) {
    cancellationId
    status
    decision
    refundPercentage
    refundExecution
    replayed
  }
}
```

Strawberry's FastAPI `GraphQLRouter` is used to mount the schema at `/graphql`. Synchronous DynamoDB calls from GraphQL resolvers are run in Starlette's thread pool so the async resolver does not block the event loop.

## Run API tests

Tests use a fake repository and do not make DynamoDB calls:

```bash
python -m pytest -q tests/test_api.py
```

Run both Milestone 3 and 4 tests:
```bash
python -m pytest -q tests/test_refund_engine.py tests/test_api.py
```

## REST vs GraphQL learning

REST is useful for straightforward resource operations and explicit action endpoints. GraphQL is useful when a client needs to request a combination of customer, subscription, benefit usage and refund preview fields in one query. Both interfaces call the same `CancellationService`; business logic is not duplicated.

## Current limitations and explicit assumptions

- Cancellation reason is validated and stored, but it does not change refund percentage because the current Product policy defines no reason-specific override.
- An ACTIVE subscription is considered cancellation-eligible by the current course assumption. Confirm with Product before production.
- Health usage exactly 2 remains MANUAL_REVIEW according to the current policy interpretation.
- Refund amount is computed from the annual plan price, not prorated.
- No payment is issued.
- No authentication/authorization for end users is implemented yet. Do not expose this API publicly until authentication, authorization, rate limits, TLS and audit controls are added.
- DynamoDB active policy lookup scans the small policy table and requires exactly one `ACTIVE` record. This is acceptable for the workshop; a production policy pointer/table design can avoid scans.

## Troubleshooting

### `ResourceNotFoundException`
The table may not have been seeded, or your API is reading a different endpoint/profile/table name. Check `.env.local`, Docker and Milestone 2 seed result.

### Cannot connect to localhost:8001
Check DynamoDB Local's Docker host port mapping:
```bash
docker compose ps
docker compose port dynamodb-local 8000
```

### Boto3 cannot load console-login profile
Ensure Boto3 1.41.0+ with AWS CRT:
```bash
python -m pip install --upgrade "boto3[crt]>=1.41.0"
aws login --profile cancel_orchestrator_dev --region ap-southeast-2
```

### GraphQL IDE unavailable
The GraphQL HTTP endpoint may still work with POST requests. Check installed `strawberry-graphql[fastapi]` version and the API startup logs.


## Cancellation reason context

The `context` request field captures reason-specific information using the `required_context` metadata already loaded into `cancellation_reasons`. For example:
- `UNSATISFIED_SERVICE`: `customer_comment`
- `BAD_QUALITY_PRODUCT`: `product_or_order_reference`, `customer_comment`
- `DELAYED_SHIPMENT`: `shipment_reference`, `customer_comment`
- `TECHNICAL_ISSUE`: `affected_benefit`, `customer_comment`

This milestone stores the supplied context and returns the reason metadata so a future UI can render the appropriate form fields. It does not yet enforce mandatory context keys or create reason-specific refund overrides; those need product-approved validation and policy rules.
