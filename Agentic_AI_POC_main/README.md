# Dependency Upgrade Repair Crew (DURC)

Autonomous proof of concept that detects and repairs code broken by library API
changes. The project now uses a CrewAI hierarchical multi-agent system:

- DURC Master Agent coordinates the run and delegates work.
- Python Repair Agent fixes Python, pytest, pandas, and numpy issues.
- JavaScript Repair Agent fixes JavaScript/TypeScript, npm, and Node issues.

## Setup

CrewAI currently requires Python `>=3.10,<3.14`, so use Python 3.13 or 3.12.
Python 3.14 will fail during dependency installation.

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\Activate.ps1
python --version
pip install -r requirements.txt
aws configure --profile <name>
```

Create `.env` in the project root:

```env
AWS_PROFILE=your-profile-name
```

The selected AWS profile must be able to call `bedrock:InvokeModel` for the model
configured as `MODEL_ID` in `cra_poc.py`.

## Run the Crew

```powershell
python cra_poc.py
```

The runner scans `target_project/`, detects languages and test runners, starts a
CrewAI hierarchical process, lets the master agent delegate to language-specific
repair agents, verifies all test suites, writes `target_project/PR_SUMMARY.md`,
and prints a diff of changed files.

## Run Target Tests Directly

```powershell
cd target_project
python -m pytest test_data_science.py -v
```

## GitHub Actions Usage

In CI, DURC accesses a GitHub repository through the local checkout created by
`actions/checkout`. The agents do not need to call the GitHub API to read source
files; they read and write files on the runner filesystem, then Git commits can
push changes back to the pull request branch.

Basic Dependabot repair workflow:

```yaml
name: DURC Dependabot Repair

on:
  pull_request:
    types: [opened, synchronize, reopened]
    branches: [main]

permissions:
  contents: write
  pull-requests: write

jobs:
  durc:
    if: github.actor == 'dependabot[bot]'
    runs-on: ubuntu-latest

    steps:
      - name: Checkout PR branch
        uses: actions/checkout@v6
        with:
          ref: ${{ github.head_ref }}

      - name: Set up Python
        uses: actions/setup-python@v6
        with:
          python-version: '3.13'

      - name: Install dependencies
        run: pip install -r requirements.txt

      - name: Run DURC
        env:
          AWS_REGION_NAME: us-east-1
        run: python cra_poc.py

      - name: Commit DURC fixes
        run: |
          git config user.name "durc-bot"
          git config user.email "durc-bot@users.noreply.github.com"
          git add .
          git diff --cached --quiet || git commit -m "Apply DURC dependency repair"
          git push
```

Dependabot-triggered workflows have special permission and secret behavior. If
DURC needs AWS credentials for Bedrock, store them as Dependabot secrets or use a
least-privilege OIDC setup approved for Dependabot runs.

The current demo runner scans `target_project/`. For a production repository,
make `BASE_DIR` configurable before enabling this workflow across arbitrary
projects.

## Project Layout

| Path | Purpose |
|---|---|
| `cra_poc.py` | Main DURC runner. Builds the CrewAI agents, hierarchical crew, tools, and final diff. |
| `AGENTS.md` | Operating instructions and conventions for agents working in this repository. |
| `requirements.txt` | Runtime and demo dependencies. |
| `target_project/sales_analysis.py` | Demo pandas code with APIs the crew can repair. |
| `target_project/student_report.py` | Demo numpy/pandas code with APIs the crew can repair. |
| `target_project/test_data_science.py` | Pytest suite used to prove the repair. |

## Deprecated API Demo

The demo is built around APIs removed or deprecated in newer pandas and numpy
versions:

| File | Old API | Modern replacement |
|---|---|---|
| `sales_analysis.py` | `DataFrame.append()` | `pd.concat(...)` |
| `sales_analysis.py` | `DataFrame.iteritems()` | `DataFrame.items()` |
| `student_report.py` | `np.bool()` | `bool()` or `np.bool_()` |
| `student_report.py` | `DataFrame.swapaxes()` | `DataFrame.transpose()` or `.T` |

The active `target_project/` may already be in a repaired state after a demo run.
Use the reset notes in `AGENTS.md` when you want to reintroduce the breakages for
a fresh run.
