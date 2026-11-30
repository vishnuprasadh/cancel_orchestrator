# Agentic AI Refund Application — Setup Guide

## Git → Mac local environment → AWS Free Plan (Sydney)

**Project:** `cancel_orchestrator`  
**Project root:** `/Users/vphari/Documents/Personal/AwsLearning/cancel_orchestrator`  
**AWS plan:** New AWS Free Plan / project-based AWS experience  
**AWS Region:** Asia Pacific (Sydney), `ap-southeast-2`  
**CLI profile:** `refund-course`

This is the revised setup guide for the actual project structure and AWS account type shown in the course conversation. It replaces the earlier Singapore / IAM Identity Center setup instructions.

> **Important:** Do not run `aws configure sso` for this new AWS project experience. Use the project sign-in flow with `aws login --profile refund-course`. Do not upgrade the account or activate Advanced Features just to complete this course.

---

# 0. Course architecture and setup choices

We will build one application and run it in two environments:

1. **Local:** Mac, Python virtual environment, Docker Compose, DynamoDB Local, mock LLM initially.
2. **AWS-hosted demo:** AWS Free Plan project in `ap-southeast-2`, using the services allowed by that plan.

The application code and business logic should remain the same. Environment variables select local or AWS infrastructure.

## 0.1 AWS Free Plan facts to understand

AWS's current new-account experience provisions project resources in one home Region based on the country in the AWS contact address. AWS's published region table maps **India to Asia Pacific (Sydney), `ap-southeast-2`**. Confirm the Region on your own project before creating resources:

1. Open <https://settings.aws.com>.
2. Select **Project** in the navigation.
3. Select your project.
4. Open **Overview → Additional Info**.
5. Confirm that **Region** is `ap-southeast-2`.

The new AWS experience is project-based. IAM Identity Center is not supported for this new experience, so the earlier instructions to find an AWS access portal URL and run `aws configure sso` do not apply.

AWS documents these services as included in the Free Plan for the new experience: API Gateway, Bedrock, DynamoDB, EC2, ECR, ECS, SageMaker, S3, VPC, Lambda, CloudWatch and others. The Free Plan does **not** support multi-Region or cross-Region features. A service being included does not mean unlimited compute or unlimited model inference. Stay within the plan, watch credit and plan expiry information in AWS Settings, and stop resources that are not being used.

The Free Plan is time- and credit-limited. AWS says it ends after six months or when credits are depleted, whichever occurs first. The account closes automatically when the Free Plan ends unless upgraded; resources and data are retained for a limited period before deletion. We are deliberately keeping this course on the Free Plan and treating AWS deployment as a **single-Region learning/demo deployment**, not a long-lived production service.

**ECS note:** Amazon ECS is listed as an included Free Plan service. We will validate that the Fargate launch mode, task execution role, networking and task permissions work in this particular project before making Fargate the required deployment path. If account guardrails block any part of that configuration, we will use an AWS-supported fallback for the workshop rather than upgrade the account.

**Bedrock note:** Amazon Bedrock is listed as included, but model availability and access vary by Region and model. We will check for a model available in Sydney when we integrate Bedrock. The local application will use a mock LLM first, so the refund engine and agent workflow can be developed without consuming model credits.

**Langfuse note:** Langfuse is not an AWS Free Plan service. We will keep tracing optional during local setup. We can connect a Langfuse Cloud project under its own plan/terms, or use a local self-hosted setup later. Do not assume AWS Free Plan credits cover an external Langfuse service.

Official AWS references:

- Free Plan and Paid Plan comparison: <https://docs.aws.amazon.com/awsaccountbilling/latest/aboutv2/free-tier-plans.html>
- Regions for AWS projects: <https://docs.aws.amazon.com/accounts/latest/reference/project-regions.html>
- Services supported in the new AWS experience: <https://docs.aws.amazon.com/accounts/latest/reference/supported-services-sign-up-new.html>
- CLI sign-in for the new AWS experience: <https://docs.aws.amazon.com/accounts/latest/reference/connect-ai-coding-tool.html>

---

# 1. Confirm the project root — do not create `~/workspace`

We will keep using your existing Desktop/Documents project. You do **not** need a separate `~/workspace` directory.

Open Terminal or the VS Code integrated terminal and run:

```bash
cd /Users/vphari/Documents/Personal/AwsLearning/cancel_orchestrator
pwd
ls -la
```

The `pwd` output must be:

```text
/Users/vphari/Documents/Personal/AwsLearning/cancel_orchestrator
```

Your screenshot showed this existing structure:

```text
cancel_orchestrator/
├── app/
├── data/
├── deployment/
├── infrastructure/
│   └── cdk/
├── node_modules/
├── scripts/
├── tests/
├── .gitignore
├── cancelpolicy.md
├── package-lock.json
├── package.json
└── requirements.txt
```

We will preserve this structure and your existing `cancelpolicy.md`. It will be our starting refund-policy source document; we will not create a competing policy document unless the implementation needs a generated policy JSON representation.

---

# 2. Git and GitHub

## 2.1 Verify Git

```bash
git --version
```

If macOS asks to install Command Line Developer Tools, accept and retry.

Set your Git identity if it is not already set:

```bash
git config --global user.name "Your Name"
git config --global user.email "you@example.com"
```

Set useful defaults:

```bash
git config --global init.defaultBranch main
git config --global pull.rebase false
git config --global core.autocrlf input
```

## 2.2 Check whether this folder is already a Git repository

Run from the project root:

```bash
git rev-parse --show-toplevel
git status
 git remote -v
```

- If `git rev-parse` returns the `cancel_orchestrator` path, this folder is already a Git repository. Keep using it; do not initialize another repository.
- If Git says this is not a repository, initialize it once:

```bash
git init -b main
git status
```

## 2.3 Connect to GitHub only if no remote exists

Create a **private** GitHub repository named `cancel_orchestrator` (or use the existing intended repository). Do not initialize the GitHub repository with another README if the local project already has files.

Authenticate with GitHub CLI if needed:

```bash
brew install gh
gh auth login
gh auth status
```

If `git remote -v` showed no remote, add the repository URL supplied by GitHub:

```bash
git remote add origin https://github.com/YOUR_GITHUB_USERNAME/cancel_orchestrator.git
git remote -v
```

If a remote already exists, do not replace it without checking where it points.

## 2.4 Branch and initial commit

Use the existing branch if one is already in active use. Otherwise:

```bash
git switch -c workshop/local-mvp
```

After checking the files to be committed:

```bash
git status
git add .
git status
git commit -m "chore: prepare local refund application environment"
```

Push only after confirming the remote is correct:

```bash
git push -u origin workshop/local-mvp
```

Later we will create/use `workshop/aws-deployment` for the AWS deployment work.

**Never commit** `.venv`, `node_modules`, `.env` files, AWS credentials, Langfuse secret keys, or real customer personal information.

---

# 3. Keep or remove `node_modules`?

Your existing `package.json` contains:

```json
{
  "dependencies": {
    "aws-cdk": "^2.1149.0"
  }
}
```

Keep these files:

- `package.json` — declares the Node.js AWS CDK CLI dependency.
- `package-lock.json` — locks the npm dependency tree.
- `node_modules/` — installed local npm dependencies.

`node_modules/` is generated content and should not be committed to Git. If it is missing in the future, restore it from the lock file using:

```bash
npm ci
```

Verify the local CDK executable:

```bash
./node_modules/.bin/cdk --version
npm list --depth=0
```

The application itself will be Python. The Python CDK libraries will be declared separately under `infrastructure/cdk/requirements.txt` when we implement the CDK app. That file does not exist in your current structure, and that is okay for now.

---

# 4. Install and verify the development tools

## 4.1 Homebrew

Check:

```bash
brew --version
```

If Homebrew is not installed, follow <https://brew.sh/>.

## 4.2 Python 3.12

Install if needed:

```bash
brew install python@3.12
```

Verify:

```bash
python3.12 --version
```

Expected: `Python 3.12.x`.

## 4.3 Docker Desktop

Install Docker Desktop for Mac from <https://www.docker.com/products/docker-desktop/>. Choose the Apple Silicon or Intel build that matches your Mac.

1. Open Docker Desktop.
2. Wait until the Docker engine is running.
3. Keep Docker Desktop as the single container runtime for this course. Do not switch between Docker Desktop and Colima during the workshops.

Verify:

```bash
docker --version
docker compose version
docker info
```

If `docker info` cannot connect to the daemon, Docker Desktop is not running yet.

## 4.4 AWS CLI

Install or update the CLI:

```bash
brew install awscli
```

If it is already installed through Homebrew:

```bash
brew upgrade awscli
```

Verify:

```bash
aws --version
```

For the browser-based `aws login` command, the AWS CLI must be version **2.32.0 or later**. The newer `aws signup` command requires 2.41.0 or later, but you already have an AWS project, so we will use `aws login`, not `aws signup`.

## 4.5 Node.js and AWS CDK CLI

You already have `package.json` and `node_modules`. Check:

```bash
node --version
npm --version
./node_modules/.bin/cdk --version
```

If Node.js is missing:

```bash
brew install node
```

Do not install a second global CDK CLI unless we later find a specific reason. We can use the project's local CDK executable.

## 4.6 Visual Studio Code

Recommended editor: <https://code.visualstudio.com/>.

Useful extensions:

- Python
- Pylance
- Docker
- YAML
- AWS Toolkit (optional)
- GitLens (optional)

---

# 5. Create and activate the project Python virtual environment

Your Terminal prompt previously showed `(base)`, which indicates that Conda's base environment was active. For this course, use the project's own `.venv` so the dependencies remain isolated to `cancel_orchestrator`.

From the project root:

```bash
conda deactivate
cd /Users/vphari/Documents/Personal/AwsLearning/cancel_orchestrator
python3.12 -m venv .venv
source .venv/bin/activate
```

If `conda deactivate` says that Conda is not active, continue with the remaining commands.

Verify:

```bash
pwd
which python
python --version
```

Expected Python path:

```text
/Users/vphari/Documents/Personal/AwsLearning/cancel_orchestrator/.venv/bin/python
```

Whenever you open a new Terminal window:

```bash
cd /Users/vphari/Documents/Personal/AwsLearning/cancel_orchestrator
source .venv/bin/activate
```

To leave the virtual environment:

```bash
deactivate
```

Do not create `.venv` in `AwsLearning` or your home directory. It belongs inside `cancel_orchestrator`.

---

# 6. Inspect and install Python dependencies

You already have a `requirements.txt`. Inspect it before changing it:

```bash
cat requirements.txt
```

Install exactly what the current project declares:

```bash
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

Verify the important imports after we confirm those packages are present in the requirements file. Do not blindly replace the existing file with a new dependency list; we will reconcile it with the actual code as the application is implemented.

When we pin dependencies for the final course repository, we will test compatible versions together and create a reproducible lock/constraints file.

---

# 7. Check and update `.gitignore`

Inspect your existing file:

```bash
cat .gitignore
```

Make sure it includes these entries. Add any missing lines; do not overwrite other useful rules already present:

```gitignore
# Python
__pycache__/
*.py[cod]
.venv/
.pytest_cache/
.mypy_cache/
.ruff_cache/

# Node
node_modules/

# Secrets and local configuration
.env
.env.*
!.env.example
!.env.local.example
!.env.aws.example
.aws/
*.pem
*.key

# Editor / OS
.DS_Store
.vscode/
.idea/

# Build and test output
build/
dist/
*.egg-info/
.coverage
htmlcov/

# Local service data
.local-data/
langfuse-data/
```

If `.venv` or `node_modules` was accidentally committed earlier, adding it to `.gitignore` alone does not remove it from Git tracking. We will inspect `git status` and handle that separately if necessary.

---

# 8. Environment configuration

Create local and AWS example files only if they do not already exist. Do not overwrite working configuration without inspecting it first.

## 8.1 `.env.local.example`

```dotenv
APP_ENV=local
AWS_REGION=ap-southeast-2
AWS_PROFILE=refund-course

DYNAMODB_ENDPOINT=http://localhost:8000
CUSTOMERS_TABLE=customers
SUBSCRIPTIONS_TABLE=subscriptions
USAGE_TABLE=benefit_usage
CANCELLATIONS_TABLE=cancellations

POLICY_SOURCE=local
LLM_PROVIDER=mock
BEDROCK_MODEL_ID=
LANGFUSE_ENABLED=false
LANGFUSE_HOST=
LANGFUSE_PUBLIC_KEY=
LANGFUSE_SECRET_KEY=
```

Copy it to `.env.local` if needed:

```bash
cp .env.local.example .env.local
```

## 8.2 `.env.aws.example`

```dotenv
APP_ENV=aws-demo
AWS_REGION=ap-southeast-2
AWS_PROFILE=refund-course

DYNAMODB_ENDPOINT=
CUSTOMERS_TABLE=customers
SUBSCRIPTIONS_TABLE=subscriptions
USAGE_TABLE=benefit_usage
CANCELLATIONS_TABLE=cancellations

POLICY_SOURCE=s3
POLICY_BUCKET=
LLM_PROVIDER=bedrock
BEDROCK_MODEL_ID=
LANGFUSE_ENABLED=false
LANGFUSE_HOST=
LANGFUSE_PUBLIC_KEY=
LANGFUSE_SECRET_KEY=
```

The actual `.env` files must stay out of Git. For AWS resources, the deployed application will use its ECS task role or Lambda execution role; it must not contain developer access keys. The local `AWS_PROFILE` is for commands run from your Mac.

---

# 9. Configure AWS CLI for the new AWS Free Plan project

**Do not run `aws configure sso`.** The new AWS experience uses project-specific temporary credentials, not the traditional IAM Identity Center access portal flow.

## 9.1 Confirm the project Region in AWS Settings

1. Open <https://settings.aws.com>.
2. Select **Project**.
3. Select the project you will use for this course.
4. Open **Overview → Additional Info**.
5. Confirm **Region = Asia Pacific (Sydney) / `ap-southeast-2`**.
6. Note the project/account ID for your own records. Do not paste credentials or secrets into chat.

AWS's published region table maps India to Sydney for the new project experience. The project display is the authoritative check for your actual account.

## 9.2 Authenticate using `aws login`

First verify the CLI version:

```bash
aws --version
```

It must be AWS CLI v2.32.0 or later. If it is older and installed through Homebrew:

```bash
brew update
brew upgrade awscli
aws --version
```

Now sign in with a named profile:

```bash
aws login --profile refund-course
```

What should happen:

1. The CLI opens a browser-based AWS sign-in page.
2. Sign in using the same identity used for your AWS Builder ID / new AWS experience.
3. On the AWS sessions page, choose the project intended for this course. Make sure it is the correct project.
4. Return to Terminal and let the command finish.

The generated credentials are temporary. AWS documents a 12-hour session duration. Renew when needed with:

```bash
aws login --profile refund-course
```

Do not create IAM access keys for this workshop and do not place keys in `.env` files.

## 9.3 Set the default Region for the profile

Only after confirming the project Region is Sydney, run:

```bash
aws configure set region ap-southeast-2 --profile refund-course
aws configure get region --profile refund-course
```

Expected:

```text
ap-southeast-2
```

## 9.4 Verify the profile and account

```bash
aws sts get-caller-identity --profile refund-course
```

The returned account ID must match the project/account ID shown in AWS Settings. If it does not, stop and sign in again, choosing the correct project session.

For the current Terminal session, set:

```bash
export AWS_PROFILE=refund-course
export AWS_REGION=ap-southeast-2
```

Verify:

```bash
aws configure list
aws sts get-caller-identity
```

**Never share the contents of `~/.aws/credentials`, browser session files, tokens, or secret keys.** The `aws sts get-caller-identity` output is suitable for checking the account, but redact the account ID if sharing it publicly.

---

# 10. Local DynamoDB using Docker Compose

We will run DynamoDB Local on the Mac so Workshop 1 does not need AWS credentials or paid cloud services for database tests.

Create or inspect `docker-compose.yml` in the project root. For the first local database service, use:

```yaml
services:
  dynamodb-local:
    image: amazon/dynamodb-local:latest
    container_name: refund-dynamodb-local
    command: "-jar DynamoDBLocal.jar -sharedDb -inMemory"
    ports:
      - "8000:8000"
    working_dir: /home/dynamodblocal
```

Start it:

```bash
docker compose up -d dynamodb-local
docker compose ps
```

If AWS CLI is installed, test the local endpoint:

```bash
aws dynamodb list-tables \
  --endpoint-url http://localhost:8000 \
  --region ap-southeast-2 \
  --no-sign-request
```

A JSON response containing `TableNames` means the local endpoint is reachable. An empty list is expected before the seed script creates tables.

This first configuration uses in-memory storage. Recreating the container resets its data; that is acceptable for a repeatable workshop. We will add `seed_data.py` to create the tables and load the prepared 100-customer dataset with one command.

---

# 11. Data preparation will be automated

We will not spend workshop time generating or manually entering customer records.

The repository will contain prepared synthetic data:

```text
data/
├── customers.csv
├── subscriptions.csv
├── benefit_usage.csv
├── cancellation_reasons.csv
└── refund_policy.json
```

Planned sample distribution:

| Dataset | Records |
|---|---:|
| Basic customers | 35 |
| Premium customers | 35 |
| Ultra customers | 30 |
| **Total customers** | **100** |

The setup script will:

1. Read the prepared CSV and JSON files.
2. Validate customer counts, plan distribution, usage fields and policy structure.
3. Create the required DynamoDB tables.
4. Load customers, subscriptions and benefit usage.
5. Load the policy metadata/document.
6. Check the inserted record counts.

The target commands will be:

```bash
# Local data
make seed-data ENV=local

# AWS project data (after deployment configuration exists)
make seed-data ENV=aws
```

We will also provide `make reset-data` for local reset/reload. These commands become executable when we add the seed script; they are not expected to work before that lesson.

---

# 12. AWS Free Plan deployment strategy

We will deploy only to `ap-southeast-2`. The Free Plan does not support multi-Region or cross-Region features.

| Technology | Course use | Free Plan status / treatment |
|---|---|---|
| DynamoDB | Customers, subscriptions, usage, cancellations | Listed as included; create in Sydney |
| S3 | Refund policy document | Listed as included; create in Sydney |
| Lambda | Seed/setup or event helper | Listed as included; create in Sydney |
| API Gateway | REST entry point if useful | Listed as included; create in Sydney |
| Bedrock | LLM inference | Listed as included; check Sydney model availability and account access |
| ECS | Container orchestration | Listed as included; validate Fargate task path and IAM/network permissions |
| Fargate | Run API/agent container | Validate as the ECS launch mode in this project before depending on it |
| ECR | Store the container image | Listed as included; create in Sydney |
| EC2 | Alternative deployment and comparison | Listed as included; use only when needed and stop instances after the exercise |
| SageMaker | Optional reason-classification extension | Listed as included; do not create an always-on endpoint for this course |
| Langfuse | Agent tracing | Not an AWS service; use a separate Langfuse setup and keep it optional |
| AWS CDK | Infrastructure as Code | Use the local CDK CLI and Python CDK libraries |

## 12.1 Keep the first AWS deployment small

- Use the default project networking unless the task requires a change and the account permits it.
- Avoid NAT Gateways and always-on load balancers for the first demo unless necessary; they add complexity and ongoing resource usage.
- Use a short-lived Fargate task or a minimal service for the first deployment and verify the endpoint before leaving resources running.
- Do not keep SageMaker endpoints running. SageMaker is an optional lesson, not a dependency for refund decisions.
- Use a mocked LLM in automated tests. Make a small number of deliberate Bedrock calls during the integration exercise.
- Check AWS Settings for Free Plan status and remaining credits before and after cloud exercises.

If Fargate networking or task-role setup is blocked by project guardrails, we will not upgrade the account as a workaround. We will demonstrate the production container locally and deploy the API using a supported serverless path (for example Lambda + API Gateway) while keeping the Fargate deployment as a separately documented advanced-account exercise.

## 12.2 What “production” means in this course

The second workshop will create an AWS-hosted, production-shaped demo with real AWS services. It is not a recommendation to run a business-critical production workload on a temporary Free Plan project. Real production requires a durable paid account, reviewed security/IAM/network design, monitoring, backups, support arrangements and cost controls.

---

# 13. Useful project commands

We will maintain a `Makefile` at the project root. Planned commands:

```bash
make setup-local
make docker-up
make seed-data ENV=local
make run-local
make test
make docker-down
make reset-data
```

AWS commands will be profile-aware:

```bash
aws sts get-caller-identity --profile refund-course
aws configure get region --profile refund-course
aws login --profile refund-course
```

When we add the CDK application, we will use the project's local CLI:

```bash
./node_modules/.bin/cdk --version
./node_modules/.bin/cdk synth
```

CDK bootstrap/deploy commands will be introduced only after confirming the project account, Sydney Region, credentials and required permissions.

---

# 14. Troubleshooting

| Symptom | Check / action |
|---|---|
| Terminal shows `(base)` | Run `conda deactivate`, then activate `cancel_orchestrator/.venv` |
| `which python` points to Conda | Activate `.venv` from the project root and check again |
| Git says not a repository | Check `pwd`; initialize Git only if this folder truly has no `.git` directory |
| Git remote already exists | Inspect `git remote -v`; do not add a second `origin` |
| `cdk` command not found | Use `./node_modules/.bin/cdk` from project root |
| `npm ci` fails | Check Node.js/npm versions and keep `package-lock.json` |
| Docker daemon unavailable | Open Docker Desktop and wait for the engine to start |
| Port 8000 is already in use | Inspect the process using port 8000 or change the local host port mapping |
| `aws configure sso` asks for portal URL | Stop; this is not the sign-in flow for the new project experience |
| `aws login` is not recognized | Update AWS CLI to v2.32.0 or later |
| CLI signs into the wrong project | Run `aws login --profile refund-course` again and select the intended project session |
| CLI reports the wrong Region | Confirm AWS Settings → Project → Overview → Additional Info, then set the profile Region to the assigned Region |
| AccessDenied during CDK/ECS setup | Capture the exact action and resource from the error; do not attach broad administrator permissions or upgrade immediately |
| Bedrock model not available | Check model availability and access in `ap-southeast-2`; use mock LLM until resolved |

Useful diagnostics:

```bash
pwd
which python
python --version
git status
git remote -v
docker compose ps
aws --version
aws configure list --profile refund-course
aws sts get-caller-identity --profile refund-course
```

---

# 15. Setup completion checklist

## Local development

- [ ] Project root confirmed as `/Users/vphari/Documents/Personal/AwsLearning/cancel_orchestrator`
- [ ] Git repository status checked
- [ ] GitHub remote checked or connected
- [ ] Existing `package.json` and `package-lock.json` retained
- [ ] `node_modules/` retained locally and excluded from Git
- [ ] Python 3.12 installed
- [ ] `.venv` created inside `cancel_orchestrator`
- [ ] `.venv` activated; `which python` points to `.venv/bin/python`
- [ ] Existing `requirements.txt` inspected and installed
- [ ] `.gitignore` excludes `.venv`, `node_modules` and secrets
- [ ] Docker Desktop running
- [ ] DynamoDB Local starts with Docker Compose

## AWS Free Plan

- [ ] AWS Settings project selected
- [ ] Project Region confirmed as `ap-southeast-2`
- [ ] AWS CLI version is 2.32.0 or later
- [ ] `aws login --profile refund-course` completed
- [ ] `aws configure get region --profile refund-course` returns `ap-southeast-2`
- [ ] `aws sts get-caller-identity --profile refund-course` returns the intended project account
- [ ] No IAM Identity Center setup or account upgrade performed
- [ ] Free Plan status and credits reviewed

---

# 16. Official documentation links

- Git: <https://git-scm.com/doc>
- GitHub repositories: <https://docs.github.com/en/repositories>
- Homebrew: <https://brew.sh/>
- Python virtual environments: <https://docs.python.org/3/library/venv.html>
- Docker Desktop for Mac: <https://docs.docker.com/desktop/setup/install/mac-install/>
- Docker Compose: <https://docs.docker.com/compose/>
- AWS CLI install/update: <https://docs.aws.amazon.com/cli/latest/userguide/getting-started-install.html>
- AWS CLI sign-in: <https://docs.aws.amazon.com/signin/latest/userguide/command-line-sign-in.html>
- New AWS experience CLI login: <https://docs.aws.amazon.com/accounts/latest/reference/connect-ai-coding-tool.html>
- Free Plan / Paid Plan: <https://docs.aws.amazon.com/awsaccountbilling/latest/aboutv2/free-tier-plans.html>
- AWS project Regions: <https://docs.aws.amazon.com/accounts/latest/reference/project-regions.html>
- Supported services for the new AWS experience: <https://docs.aws.amazon.com/accounts/latest/reference/supported-services-sign-up-new.html>
- Amazon DynamoDB Local: <https://docs.aws.amazon.com/amazondynamodb/latest/developerguide/DynamoDBLocal.html>
- Amazon Bedrock: <https://docs.aws.amazon.com/bedrock/>
- AWS CDK v2: <https://docs.aws.amazon.com/cdk/v2/guide/getting_started.html>
- LangGraph: <https://docs.langchain.com/oss/python/langgraph/overview>
- MCP Python SDK: <https://github.com/modelcontextprotocol/python-sdk>
- Langfuse: <https://langfuse.com/docs>

---

## Next milestone

Complete the local setup and verify the AWS profile. Then we will inspect the existing `requirements.txt`, `cancelpolicy.md`, `package.json` and current source files before changing anything. The next implementation step will add the prepared 100-customer dataset and a single seed command, then build and test the deterministic refund engine before adding LangGraph agents and MCP tools.
